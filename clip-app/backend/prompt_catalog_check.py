"""Check data/prompt_catalog.json and data/breed_prior.json against data/breed_catalog.json (read-only).

Usage:
    python prompt_catalog_check.py                 # structure, names, coverage and the prior file (no GPU)
    python prompt_catalog_check.py --write-review  # also write data/prompt_catalog_review.md
    python prompt_catalog_check.py --tokenizer     # also check token lengths with the cached tokenizer (CPU)
    python prompt_catalog_check.py --model         # also build the text cache with SigLIP 2 on the GPU

Exits with status 1 when any check fails.
"""

import argparse
import dataclasses
import logging
import os
import sys
from collections import Counter

import prompt_catalog as pc


REVIEW_PATH = os.path.join(pc.DATA_DIR, "prompt_catalog_review.md")
ANIMAL_TYPE_KO = {"dog": "개", "cat": "고양이", "other": "기타축종"}

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


def text_variants(breed_catalog: dict, prompt_catalog: dict) -> list[tuple[str, dict]]:
    """Every combination of template set and normalization that the classifier can be asked to use."""
    variants = []
    for normalization in pc.NORMALIZATIONS:
        for breed_set in prompt_catalog["templates"]["breed"]["sets"]:
            for animal_set in prompt_catalog["templates"]["animal_type"]["sets"]:
                texts = pc.build_prompt_texts(breed_catalog, prompt_catalog, breed_set, animal_set, normalization)
                variants.append((f"{normalization}/{breed_set}/{animal_set}", texts))
    return variants


def flatten_texts(texts: dict) -> list[str]:
    flat = [text for spec in texts["breeds"].values() for item in spec["names"] for text in item["texts"]]
    flat += [text for spec in texts["animal_types"].values() for item in spec["names"] for text in item["texts"]]
    return flat


def check_tokenizer(breed_catalog: dict, prompt_catalog: dict) -> list[str]:
    """Check that every prompt fits in max_length tokens and pads the way the model was trained."""
    from transformers import AutoTokenizer

    model = prompt_catalog["model"]
    max_length = prompt_catalog["text"]["max_length"]
    tokenizer = AutoTokenizer.from_pretrained(model["name"], revision=model["revision"], local_files_only=True)
    errors = []

    texts = sorted({text for _, variant in text_variants(breed_catalog, prompt_catalog) for text in flatten_texts(variant)})
    lengths = [len(ids) for ids in tokenizer(texts)["input_ids"]]
    for text, length in zip(texts, lengths):
        if length > max_length:
            errors.append(f"{length} tokens exceed max_length {max_length}: {text!r}")

    encoded = tokenizer(texts, padding="max_length", max_length=max_length, truncation=True, return_tensors="np")
    if set(encoded.keys()) != {"input_ids"}:
        errors.append(f"tokenizer returned {sorted(encoded.keys())}; only input_ids are expected (no attention mask)")
    ids = encoded["input_ids"]
    if ids.shape != (len(texts), max_length):
        errors.append(f"padded shape {ids.shape} is not ({len(texts)}, {max_length})")
    for text, row in zip(texts, ids.tolist()):
        content = [token for token in row if token != tokenizer.pad_token_id]
        if not content or content[-1] != tokenizer.eos_token_id or row[len(content):] != [tokenizer.pad_token_id] * (max_length - len(content)):
            errors.append(f"unexpected token layout (EOS then padding) for {text!r}")
            break
    upper, lower = tokenizer(["A dog", "a dog"])["input_ids"]
    logger.info(
        "Tokenizer %s: %d distinct texts, longest %d tokens, lowercase applied by tokenizer: %s",
        type(tokenizer).__name__,
        len(texts),
        max(lengths),
        upper == lower,
    )
    return errors


def find_keys(value, names: set[str]) -> list[str]:
    """Return every key in a nested dict/list structure whose name is in names."""
    found = []
    if isinstance(value, dict):
        for key, item in value.items():
            if key in names:
                found.append(key)
            found += find_keys(item, names)
    elif isinstance(value, list):
        for item in value:
            found += find_keys(item, names)
    return found


def check_model() -> list[str]:
    """Build the classifier on the GPU and check its text vectors and result views."""
    import numpy as np
    import torch

    from breed_classifier import BreedClassifier

    classifier = BreedClassifier()
    errors = []
    for animal_type, codes in classifier.breed_codes.items():
        prototypes = np.stack([classifier.breed_prototypes[code] for code in codes])
        if not np.allclose(np.linalg.norm(prototypes, axis=1), 1.0, atol=1e-4):
            errors.append(f"{animal_type}: prototypes are not unit length")
        similarity = prototypes @ prototypes.T
        for i, j in zip(*np.triu_indices(len(codes), k=1)):
            if similarity[i, j] > 0.98:
                logger.warning("Very similar %s prototypes %s / %s (cos %.4f)", animal_type, codes[i], codes[j], similarity[i, j])

    probe = classifier.breed_prototypes[classifier.breed_codes["dog"][0]]
    public_views = [
        classifier.classify_animal_type(probe).public_dict(),
        classifier.recommend_breeds(probe, "dog").public_dict(),
        classifier.recommend_breeds(probe, "cat").public_dict(),
        classifier.recommend_breeds(probe, "other").public_dict(),
    ]
    leaked = find_keys(public_views, {"score", "logit", "logits", "scores", "ai_breed_score", "prior", "rank_score"})
    if leaked:
        errors.append(f"public results contain internal score keys: {sorted(set(leaked))}")
    # Flask's JSON provider serializes dataclasses whole, so result objects must not be dataclasses.
    results = [classifier.classify_animal_type(probe), classifier.recommend_breeds(probe, "dog")]
    if any(dataclasses.is_dataclass(result) for result in results):
        errors.append("result objects are dataclasses: jsonify(result) would expose internal scores")
    logger.info(
        "Model check: %s logit_scale=%.3f logit_bias=%.3f peak_gpu_mb=%d",
        classifier.info(),
        classifier.logit_scale,
        classifier.logit_bias,
        torch.cuda.max_memory_allocated() // 2**20,
    )
    return errors


def write_review(breed_catalog: dict, prompt_catalog: dict, prior: dict) -> None:
    names_by_code, dropped = pc.derive_breed_names(breed_catalog, prompt_catalog)
    texts = pc.build_prompt_texts(breed_catalog, prompt_catalog)
    classes = pc.breed_classes(breed_catalog)
    name_counts = Counter(len(names) for names in names_by_code.values())
    type_counts = Counter(classes[code]["animal_type"] for code in names_by_code)

    lines = [
        "# 프롬프트 목록 검토표",
        "",
        "`prompt_catalog_check.py --write-review`로 만든다. 직접 고치지 않는다.",
        "",
        f"- 프롬프트 목록 버전 `{prompt_catalog['prompt_catalog_version']}` ({prompt_catalog['status']}), "
        f"품종 매핑 버전 `{prompt_catalog['breed_mapping_version']}`",
        f"- 모델 `{prompt_catalog['model']['name']}` (revision `{prompt_catalog['model']['revision'][:12]}`)",
        f"- AI 추천 대상 품종 {len(names_by_code)}개: 개 {type_counts['dog']}, 고양이 {type_counts['cat']}",
        "- 품종별 이름 수: "
        + ", ".join(f"{count}개 {name_counts[count]}품종" for count in sorted(name_counts)),
        f"- 기본 문장 틀: `{pc.template_list(prompt_catalog, 'breed', None, 'dog')[0]}`, "
        f"정규화 `{texts['normalization']}` (예: `{texts['breeds']['DOG_MALTESE']['names'][0]['texts'][0]}`)",
        "",
        "## 1. 축종 프롬프트",
        "",
        "| 축종 | 이름 | 문장(기본 틀) |",
        "|---|---|---|",
    ]
    for animal_type, spec in texts["animal_types"].items():
        for item in spec["names"]:
            lines.append(f"| {ANIMAL_TYPE_KO[animal_type]} | {item['name']} | `{item['texts'][0]}` |")

    lines += ["", "## 2. 쓰지 않는 이름", "", "| 코드 | 한국어 이름 | 이름 | 이유 |", "|---|---|---|---|"]
    for item in sorted(dropped, key=lambda row: row["code"]):
        lines.append(f"| `{item['code']}` | {classes[item['code']]['normalized_name_ko']} | {item['name']} | {item['reason']} |")

    lines += ["", "## 3. 어순만 바꿔 더한 이름", "", "| 코드 | 카탈로그 이름 | 더한 이름 |", "|---|---|---|"]
    for item in prompt_catalog["name_rules"]["reorder"]:
        lines.append(f"| `{item['normalized_breed_code']}` | {item['from']} | {item['name']} |")

    lines += ["", "## 4. 특수 분류에 더한 문구", ""]
    for code, special in prompt_catalog["special_classes"].items():
        enabled = [extra["name"] for extra in special["extra_names"] if extra["enabled"]]
        disabled = [extra["name"] for extra in special["extra_names"] if not extra["enabled"]]
        lines.append(f"- `{code}` {classes[code]['normalized_name_ko']}: 사용 {enabled or '-'}, 꺼 둠 {disabled or '-'}")
        lines.append(f"  - 근거: {special['source']}")

    lines += [
        "",
        "## 5. 품종별 프롬프트 이름",
        "",
        "| 축종 | 코드 | 한국어 이름 | 검색 그룹 | 프롬프트 이름 |",
        "|---|---|---|---|---|",
    ]
    for code in sorted(texts["breeds"], key=lambda key: (texts["breeds"][key]["animal_type"], key)):
        spec = texts["breeds"][code]
        names = "; ".join(item["name"] for item in spec["names"])
        lines.append(f"| {ANIMAL_TYPE_KO[spec['animal_type']]} | `{code}` | {spec['name_ko']} | `{spec['group']}` | {names} |")

    prior_spec = prompt_catalog["aggregation"]["group_prior"]
    alpha, weight = prior_spec["smoothing_alpha"], prior_spec["weight"]
    lines += [
        "",
        "## 6. 보호소 빈도 (그룹 점수에 더하는 값)",
        "",
        f"- `breed_prior.json` 버전 `{prior['breed_prior_version']}`, 공공 테이블 {prior['source']['rows']}행, "
        f"만든 때 {prior['source']['created_at']}",
        f"- 더하는 값 = {weight} × log((행 수 + {alpha}) / (축종 합 + {alpha} × AI 추천 그룹 수))",
        "",
        "| 축종 | 검색 그룹 | 행 수 | 더하는 값 |",
        "|---|---|---|---|",
    ]
    for animal_type in pc.BREED_ANIMAL_TYPES:
        groups = sorted({spec["group"] for spec in texts["breeds"].values() if spec["animal_type"] == animal_type})
        counts = prior["counts"][animal_type]
        values = pc.group_log_prior(counts, groups, alpha, weight)
        unseen = [group for group in groups if not counts.get(group)]
        for group in sorted(set(groups) - set(unseen), key=lambda key: -counts[key]):
            lines.append(f"| {ANIMAL_TYPE_KO[animal_type]} | `{group}` | {counts[group]} | {values[group]:.2f} |")
        if unseen:
            lines.append(f"| {ANIMAL_TYPE_KO[animal_type]} | 나머지 {len(unseen)}개 그룹 | 0 | {values[unseen[0]]:.2f} |")

    with open(REVIEW_PATH, "w", encoding="utf-8", newline="\n") as file:
        file.write("\n".join(lines) + "\n")
    logger.info("Wrote %s", REVIEW_PATH)


def main() -> int:
    parser = argparse.ArgumentParser(description="Check data/prompt_catalog.json (read-only).")
    parser.add_argument("--write-review", action="store_true", help="write data/prompt_catalog_review.md")
    parser.add_argument("--tokenizer", action="store_true", help="check token lengths with the cached tokenizer")
    parser.add_argument("--model", action="store_true", help="build the text cache with SigLIP 2 on the GPU")
    args = parser.parse_args()

    breed_catalog = pc.load_json(pc.BREED_CATALOG_PATH)
    prompt_catalog = pc.load_json(pc.PROMPT_CATALOG_PATH)
    errors = pc.check_prompt_catalog(prompt_catalog, breed_catalog)
    prior = None
    if not errors:
        for name, variant in text_variants(breed_catalog, prompt_catalog):
            logger.info("Variant %s: %d texts", name, len(flatten_texts(variant)))
        if os.path.isfile(pc.BREED_PRIOR_PATH):
            prior = pc.load_json(pc.BREED_PRIOR_PATH)
            errors += pc.check_breed_prior(prior, prompt_catalog, breed_catalog)
        else:
            errors.append("data/breed_prior.json is missing: run breed_catalog_check.py --db --write-prior VERSION")
    if args.tokenizer and not errors:
        errors += check_tokenizer(breed_catalog, prompt_catalog)
    if args.model and not errors:
        errors += check_model()
    if args.write_review and not errors:
        write_review(breed_catalog, prompt_catalog, prior)

    for error in errors:
        logger.error(error)
    logger.info(
        "Check summary: prompt_catalog_version=%s errors=%d",
        prompt_catalog.get("prompt_catalog_version"),
        len(errors),
    )
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
