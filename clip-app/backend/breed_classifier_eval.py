"""Measure the stage 2 breed classifier (read-only: database reads and public image downloads only).

Usage:
    python breed_classifier_eval.py --local                 # images in "Local images/"
    python breed_classifier_eval.py --db                    # stored public vectors against shelter labels
    python breed_classifier_eval.py --db --variants         # also compare configurations with a paired bootstrap
    python breed_classifier_eval.py --consistency 50        # re-embed 50 public images and compare with stored vectors
    python breed_classifier_eval.py ... --out DIR           # write results.json and summary.md to DIR

Shelter labels are noisy and unbalanced, so these numbers help choose defaults; they are not the stage 6 evaluation.
--db cross-fits the shelter-label prior: rows are split in two halves by desertionno and each half is scored
with prior counts from the other half only. --local and --consistency use data/breed_prior.json as is.
"""

import argparse
import copy
import hashlib
import io
import json
import logging
import os
import random
import ssl
import sys
import time
from collections import Counter, defaultdict

import numpy as np
import requests
from dotenv import load_dotenv
from PIL import Image
from requests.adapters import HTTPAdapter
from urllib3.poolmanager import PoolManager

import prompt_catalog as pc
from breed_catalog_check import TABLE_NAME as PUBLIC_TABLE
from breed_classifier import BreedClassifier
from siglip2_service import get_siglip2_service


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOCAL_IMAGES_DIR = os.environ.get("LOCAL_IMAGE_DIR") or os.path.join(BASE_DIR, "Local images")
USER_TABLE = "upload_user_siglip_b_16_384px"
DB_PAGE_SIZE = 500
SEED = 20261101
BOOTSTRAP_ROUNDS = 1000
MAJORITY_GROUPS = ("DOG_MIXED", "CAT_KOREAN_DSH", "CAT_MIXED")
MAJORITY_BY_TYPE = {"dog": "DOG_MIXED", "cat": "CAT_KOREAN_DSH"}
# Taken out of AI recommendations at decision B (2026-11-01); the variants can put them back.
NATIVE_BREEDS = ["DOG_DONGGYEONGI", "DOG_JEJU_DOG", "DOG_PUNGSAN", "DOG_SAPSAREE"]
# colorcd values of all-white coats in the public table (2026-11-01); two-colour coats such as "갈색&흰색" are left out.
WHITE_COAT_COLORS = ("흰색", "기타(백)", "기타(흰색)")
# Per-row metrics compared with the paired bootstrap; True when higher is better.
BOOTSTRAP_METRICS = {
    "specific_top3": True,
    "majority_top3": True,
    "type_correct": True,
    "stability_top1": True,
    "majority_in_specific_top3": False,
}
# Fixed before measuring (stage 2 plan, 2026-11-01): fresh vs stored vector tolerance.
CONSISTENCY_MIN_COSINE = 0.999
CONSISTENCY_MAX_LOGIT_DIFF = 0.5
CONSISTENCY_NEAR_TIE = 0.5
# Added at implementation: a pass needs most of the sample to download.
CONSISTENCY_MIN_COMPARED = 30
# Labeled local images: file name -> accepted search groups.
LOCAL_LABELS = {
    "Abyssinian_152.jpg": ["CAT_ABYSSINIAN"],
    "Bombay_120.jpg": ["CAT_BOMBAY"],
    "Bombay_210.jpg": ["CAT_BOMBAY"],
    "British_Shorthair_169.jpg": ["CAT_BRITISH"],
    "american_pit_bull_terrier_204.jpg": ["DOG_PIT_BULL_TERRIER"],
    "american_pit_bull_terrier_87.jpg": ["DOG_PIT_BULL_TERRIER"],
    "골든 리트리버 1_1.png": ["DOG_GOLDEN_RETRIEVER"],
    "골든 리트리버 1_2.png": ["DOG_GOLDEN_RETRIEVER"],
    "말티즈 1_1.png": ["DOG_MALTESE"],
    "말티즈 1_2.png": ["DOG_MALTESE"],
    "미니어쳐 핀셔.png": ["DOG_MINIATURE_PINSCHER"],
    "비숑 1_1.png": ["DOG_BICHON_FRISE"],
    "요크셔 테리어.png": ["DOG_YORKSHIRE_TERRIER"],
    "웰시코기.png": ["DOG_WELSH_CORGI_PEMBROKE", "DOG_WELSH_CORGI_CARDIGAN"],
    "치와와.png": ["DOG_CHIHUAHUA"],
    "포메라니안 1_1.png": ["DOG_POMERANIAN"],
    "포메라니안 1_2.png": ["DOG_POMERANIAN"],
    "푸들1_1.png": ["DOG_POODLE"],
    "푸들1_2.png": ["DOG_POODLE"],
}
LOCAL_UNLABELED = [
    "api 1.jpg",
    "api 5_1.jpeg",
    "api 5_2.jpeg",
    "api 7_1.jpg",
    "api 7_2.jpg",
    "api 9.png",
    "보호소 성체 강아지 1.jpg",
    "상근이 1.png",
    "성체 개 2.png",
]

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)


class PublicImageTLSAdapter(HTTPAdapter):
    """Same cipher setting as api_to_db.CustomTLSAdapter, so images download the way the stored vectors did."""

    def init_poolmanager(self, connections, maxsize, block=False):
        context = ssl.create_default_context()
        context.set_ciphers("DEFAULT@SECLEVEL=1")
        self.poolmanager = PoolManager(num_pools=connections, maxsize=maxsize, block=block, ssl_context=context)


def supabase_client():
    from supabase import create_client

    load_dotenv(os.path.join(BASE_DIR, ".env"))
    supabase_url = os.getenv("SUPABASE_URL")
    supabase_key = os.getenv("SUPABASE_KEY")
    if not supabase_url or not supabase_key:
        raise RuntimeError("SUPABASE_URL and SUPABASE_KEY must be set in .env")
    return create_client(supabase_url, supabase_key)


def parse_vector(value) -> np.ndarray | None:
    """pgvector values arrive as '[...]' strings through PostgREST."""
    if value is None:
        return None
    parsed = json.loads(value) if isinstance(value, str) else value
    return np.asarray(parsed, dtype=np.float32)


def embed_bytes(service, content: bytes) -> np.ndarray:
    with Image.open(io.BytesIO(content)) as image:
        return service.generate_image_embedding_from_image(image.convert("RGB"))


def load_public_rows(breed_catalog: dict) -> list[dict]:
    """Public rows with a stored SigLIP 2 vector, labeled through the breed catalog."""
    supabase = supabase_client()
    group_by_source = {entry["source_code"]: entry["normalized_breed_group_code"] for entry in breed_catalog["entries"]}
    rows = []
    while True:
        page = (
            supabase.table(PUBLIC_TABLE)
            .select("desertionno, kindcd, upkindcd, colorcd, popfile1, db_created_at, image_embedding_siglip2, image_embedding_2_siglip2")
            .not_.is_("image_embedding_siglip2", "null")
            .order("desertionno")
            .range(len(rows), len(rows) + DB_PAGE_SIZE - 1)
            .execute()
            .data
            or []
        )
        rows.extend(page)
        if len(page) < DB_PAGE_SIZE:
            break
    labeled = [
        {
            "desertionno": row["desertionno"],
            "kindcd": row["kindcd"],
            "db_created_at": row.get("db_created_at"),  # 6단계: 새로 쌓인 행만 따로 떼어 재는 데 쓴다
            "animal_type": pc.UPKIND_TO_ANIMAL_TYPE.get(row["upkindcd"]),
            "group": group_by_source[row["kindcd"]],
            "colorcd": row.get("colorcd") or "",
            "popfile1": row.get("popfile1"),
            "vector1": parse_vector(row["image_embedding_siglip2"]),
            "vector2": parse_vector(row.get("image_embedding_2_siglip2")),
        }
        for row in rows
        if row["kindcd"] in group_by_source
    ]
    logger.info("Loaded %d public rows with SigLIP 2 vectors (%d labeled through the catalog)", len(rows), len(labeled))
    return labeled


def eligible_groups(classifier: BreedClassifier) -> dict[str, set]:
    """Search groups with at least one AI-eligible breed, per animal type."""
    return {
        animal_type: {classifier.texts["breeds"][code]["group"] for code in codes}
        for animal_type, codes in classifier.breed_codes.items()
    }


def fold_of(row: dict) -> int:
    return int(hashlib.sha256(str(row["desertionno"]).encode("utf-8")).hexdigest(), 16) % 2


def fold_classifiers(classifier: BreedClassifier, rows: list[dict]) -> dict[int, BreedClassifier]:
    """One classifier per half whose prior counts come only from the other half."""
    classifiers = {}
    for fold in (0, 1):
        counts = {animal_type: Counter() for animal_type in pc.ANIMAL_TYPES}
        for row in rows:
            if fold_of(row) != fold and row["animal_type"] in counts:
                counts[row["animal_type"]][row["group"]] += 1
        prior = {**classifier.breed_prior, "counts": {animal_type: dict(c) for animal_type, c in counts.items()}}
        classifiers[fold] = classifier.with_group_prior(prior)
    return classifiers


def predict_rows(classifiers: dict[int, BreedClassifier], rows: list[dict]) -> list[dict]:
    groups = eligible_groups(classifiers[0])
    predictions = []
    for index, row in enumerate(rows):
        classifier = classifiers[fold_of(row)]
        prediction = {
            "index": index,
            "type_true": row["animal_type"],
            "type_pred": classifier.classify_animal_type(row["vector1"]).predicted,
            "group": row["group"],
            "colorcd": row["colorcd"],
        }
        if row["group"] in groups.get(row["animal_type"], ()):
            first = classifier.recommend_breeds(row["vector1"], row["animal_type"], top_k=5)
            prediction["groups"] = [item["breed_group_code"] for item in first.items]
            if row["vector2"] is not None:
                second = classifier.recommend_breeds(row["vector2"], row["animal_type"], top_k=3)
                prediction["groups2"] = [item["breed_group_code"] for item in second.items]
        predictions.append(prediction)
    return predictions


def hit(prediction: dict, k: int) -> float:
    return float(prediction["group"] in prediction["groups"][:k])


def mean(values: list[float]) -> float | None:
    return round(float(np.mean(values)), 4) if values else None


def summarize(predictions: list[dict], confusion_codes: dict) -> tuple[dict, dict]:
    """All metrics for one configuration, and the per-row values the bootstrap resamples."""
    types = ("dog", "cat", "other")
    matrix = {true: Counter() for true in types}
    for p in predictions:
        if p["type_true"] in matrix:
            matrix[p["type_true"]][p["type_pred"]] += 1
    total = sum(sum(counter.values()) for counter in matrix.values())
    not_other = sum(sum(matrix[t].values()) for t in ("dog", "cat"))
    summary = {
        "rows": len(predictions),
        "animal_type": {
            "confusion": {t: dict(matrix[t]) for t in types},
            "accuracy": round(sum(matrix[t][t] for t in types) / total, 4) if total else None,
            "other_recall": round(matrix["other"]["other"] / max(1, sum(matrix["other"].values())), 4),
            "false_other_rate": round((matrix["dog"]["other"] + matrix["cat"]["other"]) / max(1, not_other), 4),
        },
    }

    scored = [p for p in predictions if "groups" in p]
    specific = [p for p in scored if p["group"] not in MAJORITY_GROUPS]
    majority = [p for p in scored if p["group"] in MAJORITY_GROUPS]
    breed = {
        "scored_rows": len(scored),
        "unscored_dog_cat_rows": sum(1 for p in predictions if "groups" not in p and p["type_true"] in ("dog", "cat")),
        "specific_rows": len(specific),
        "majority_rows": len(majority),
    }
    for name, subset in (("specific", specific), ("majority", majority), ("all", scored)):
        for k in (1, 3, 5):
            breed[f"{name}_top{k}"] = mean([hit(p, k) for p in subset])

    # Frequency baseline: always recommend the most common labeled groups of the animal type.
    frequency = {
        animal_type: [group for group, _ in Counter(p["group"] for p in scored if p["type_true"] == animal_type).most_common()]
        for animal_type in ("dog", "cat")
    }
    for name, subset in (("specific", specific), ("all", scored)):
        for k in (1, 3, 5):
            breed[f"baseline_{name}_top{k}"] = mean([float(p["group"] in frequency[p["type_true"]][:k]) for p in subset])

    per_group = defaultdict(list)
    for p in scored:
        per_group[p["group"]].append(hit(p, 3))
    recall3 = {group: mean(values) for group, values in per_group.items() if len(values) >= 5}
    breed["recall3_groups_ge5"] = {
        group: {"rows": len(per_group[group]), "recall3": value}
        for group, value in sorted(recall3.items(), key=lambda pair: -len(per_group[pair[0]]))
    }
    breed["macro_recall3_groups_ge5"] = mean(list(recall3.values()))

    majority_in_specific = {p["index"]: float(MAJORITY_BY_TYPE[p["type_true"]] in p["groups"][:3]) for p in specific}
    breed["majority_in_specific_top3"] = mean(list(majority_in_specific.values()))
    for animal_type in ("dog", "cat"):
        of_type = [p for p in scored if p["type_true"] == animal_type]
        tops = Counter(p["groups"][0] for p in of_type)
        if tops:
            group, count = tops.most_common(1)[0]
            breed[f"{animal_type}_top1_distinct_groups"] = len(tops)
            breed[f"{animal_type}_top1_most_common"] = {"group": group, "share": round(count / len(of_type), 4)}
            # Hub check: share of rows whose top 3 contains the group, whatever the label.
            in_top3 = Counter(group for p in of_type for group in p["groups"][:3])
            breed[f"{animal_type}_top3_frequent_groups"] = {
                group: round(count / len(of_type), 4) for group, count in in_top3.most_common(8)
            }
    summary["breed"] = breed

    pairs = [p for p in scored if "groups2" in p]
    summary["stability"] = {
        "rows_with_two_photos": len(pairs),
        "top1_agreement": mean([float(p["groups"][0] == p["groups2"][0]) for p in pairs]),
        "top3_overlap": mean([len(set(p["groups"][:3]) & set(p["groups2"][:3])) / 3 for p in pairs]),
    }

    confusions = {}
    for label, (true_group, confused_group) in confusion_codes.items():
        subset = [p for p in scored if p["group"] == true_group]
        confusions[label] = {
            "rows": len(subset),
            "top1_is_confused_group": mean([float(p["groups"][0] == confused_group) for p in subset]),
            "top3_has_true_group": mean([hit(p, 3) for p in subset]),
        }
    white_mixed = [p for p in scored if p["group"] == "DOG_MIXED" and p["colorcd"] in WHITE_COAT_COLORS]
    confusions["white_DOG_MIXED_top1"] = {
        "rows": len(white_mixed),
        "top1_groups": dict(Counter(p["groups"][0] for p in white_mixed).most_common(6)),
    }
    summary["confusion_groups"] = confusions

    # Keyed by row index so that variants scoring a different set of rows are compared on the rows they share.
    per_row = {
        "specific_top3": {p["index"]: hit(p, 3) for p in specific},
        "majority_top3": {p["index"]: hit(p, 3) for p in majority},
        "type_correct": {p["index"]: float(p["type_pred"] == p["type_true"]) for p in predictions if p["type_true"] in matrix},
        "stability_top1": {p["index"]: float(p["groups"][0] == p["groups2"][0]) for p in pairs},
        "majority_in_specific_top3": majority_in_specific,
    }
    return summary, per_row


def bootstrap_diff(variant: dict[int, float], default: dict[int, float], rng: np.random.Generator) -> dict:
    """Paired bootstrap of mean(variant - default) over the rows both configurations scored."""
    shared = sorted(set(variant) & set(default))
    a = np.asarray([variant[index] for index in shared])
    b = np.asarray([default[index] for index in shared])
    if len(a) == 0:
        return {"diff": None, "ci95": None}
    index = rng.integers(0, len(a), size=(BOOTSTRAP_ROUNDS, len(a)))
    diffs = (a[index] - b[index]).mean(axis=1)
    return {
        "diff": round(float((a - b).mean()), 4),
        "ci95": [round(float(np.percentile(diffs, 2.5)), 4), round(float(np.percentile(diffs, 97.5)), 4)],
    }


def verdict(comparison: dict) -> str:
    """Plan rule: change the default only when a 95% interval clears zero and no other metric gets worse."""
    better = worse = False
    for metric, higher_is_better in BOOTSTRAP_METRICS.items():
        ci = comparison[metric]["ci95"]
        if ci is None:
            continue
        low, high = ci if higher_is_better else (-ci[1], -ci[0])
        better |= low > 0
        worse |= high < 0
    if better and worse:
        return "mixed"
    return "better" if better else "worse" if worse else "tie"


def variant_configs() -> list[tuple[str, dict, dict]]:
    """(name, classifier keyword overrides, catalog edits). The first entry is the default."""
    return [
        ("default", {}, {}),
        (
            "previous_default",
            {"breed_template_set": "pets", "group_prior_weight": 0.0},
            {"ai_eligible": NATIVE_BREEDS, "extra_names": [("CAT_MIXED", "mixed-breed cat", True)]},
        ),
        ("group_prior=off", {"group_prior_weight": 0.0}, {}),
        ("native_breeds=on", {}, {"ai_eligible": NATIVE_BREEDS}),
        ("templates=pets", {"breed_template_set": "pets"}, {}),
        ("templates=cond", {"breed_template_set": "cond"}, {}),
        ("animal_templates=cond", {"animal_type_template_set": "cond"}, {}),
        ("normalization=lowercase_only", {"normalization": "lowercase_only"}, {}),
        ("aggregation=max", {"aggregation": "max"}, {}),
        ("aggregation=mean", {"aggregation": "mean"}, {}),
        ("aggregation=topk_mean", {"aggregation": "topk_mean"}, {}),
        ("aggregation=log_mean_exp", {"aggregation": "log_mean_exp"}, {}),
        ("aggregation=plan", {"aggregation": "plan"}, {}),
        ("group_score=group_prototype", {"group_score": "group_prototype"}, {}),
        ("korean_village_dog=off", {}, {"extra_names": [("DOG_MIXED", "korean village dog", False)]}),
        ("mixed_breed_cat=on", {}, {"extra_names": [("CAT_MIXED", "mixed-breed cat", True)]}),
        ("korean_cat_colours=off", {}, {"extra_names": [("CAT_KOREAN_DSH", None, False)]}),
    ]


def apply_edits(breed_catalog: dict, prompt_catalog: dict, edits: dict) -> tuple[dict, dict]:
    """Copies of both catalogs with a variant's edits; the prompt catalog's pin follows the edited breed catalog."""
    breed_copy = copy.deepcopy(breed_catalog)
    prompt_copy = copy.deepcopy(prompt_catalog)
    for code, name, enabled in edits.get("extra_names", []):
        extras = prompt_copy["special_classes"][code]["extra_names"]
        matched = [extra for extra in extras if name is None or extra["name"] == name]
        if not matched:
            raise ValueError(f"no extra name {name!r} in {code}")
        for extra in matched:
            extra["enabled"] = enabled
    if edits.get("ai_eligible"):
        for entry in breed_copy["entries"]:
            if entry["normalized_breed_code"] in edits["ai_eligible"]:
                entry["ai_prompt_eligible"] = True
        prompt_copy["breed_source_sha256"] = pc.breed_source_sha256(breed_copy)
    return breed_copy, prompt_copy


def run_db(service, breed_catalog: dict, prompt_catalog: dict, variants: bool) -> dict:
    rows = load_public_rows(breed_catalog)
    group_by_source = {entry["source_code"]: entry["normalized_breed_group_code"] for entry in breed_catalog["entries"]}
    # Plan §15 confusion pairs: (labeled group, group it is confused with).
    confusion_codes = {
        "maltese_top1_bichon": ("DOG_MALTESE", "DOG_BICHON_FRISE"),
        "bichon_top1_maltese": ("DOG_BICHON_FRISE", "DOG_MALTESE"),
        "korean_cat_top1_american_shorthair": ("CAT_KOREAN_DSH", group_by_source["000192"]),
        "mixed_cat_top1_persian": ("CAT_MIXED", group_by_source["00214"]),
        "jindo_top1_shiba": (group_by_source["000067"], group_by_source["000100"]),
        "samoyed_top1_samoyed": (group_by_source["000096"], group_by_source["000096"]),
    }
    configs = variant_configs() if variants else variant_configs()[:1]
    rng = np.random.default_rng(SEED)
    results = {}
    default_per_row = None
    for name, overrides, edits in configs:
        classifier = BreedClassifier(service, *apply_edits(breed_catalog, prompt_catalog, edits), **overrides)
        started = time.perf_counter()
        summary, per_row = summarize(predict_rows(fold_classifiers(classifier, rows), rows), confusion_codes)
        summary["config"] = {**classifier.info(), "edits": edits}
        summary["seconds"] = round(time.perf_counter() - started, 2)
        if default_per_row is None:
            default_per_row = per_row
        else:
            comparison = {metric: bootstrap_diff(per_row[metric], default_per_row[metric], rng) for metric in BOOTSTRAP_METRICS}
            summary["vs_default"] = comparison
            summary["verdict"] = verdict(comparison)
        results[name] = summary
        logger.info(
            "%s: type acc=%s specific top3=%s majority top3=%s stability=%s verdict=%s (%.1fs)",
            name,
            summary["animal_type"]["accuracy"],
            summary["breed"]["specific_top3"],
            summary["breed"]["majority_top3"],
            summary["stability"]["top1_agreement"],
            summary.get("verdict", "-"),
            summary["seconds"],
        )
    return results


def run_local(service, classifier: BreedClassifier) -> dict:
    labeled = []
    for file_name, groups in LOCAL_LABELS.items():
        vector = service.generate_image_embedding(os.path.join(LOCAL_IMAGES_DIR, file_name))
        expected_type = "cat" if groups[0].startswith("CAT_") else "dog"
        animal_type = classifier.classify_animal_type(vector).predicted
        recommendation = classifier.recommend_breeds(vector, expected_type)
        top3 = [item["breed_group_code"] for item in recommendation.items]
        public_view = json.dumps(recommendation.public_dict())
        labeled.append(
            {
                "file": file_name,
                "expected_groups": groups,
                "animal_type": animal_type,
                "animal_type_ok": animal_type == expected_type,
                "top3": [f"{item['breed_group_code']} ({item['name_ko']})" for item in recommendation.items],
                "hit_top1": top3[0] in groups,
                "hit_top3": any(group in groups for group in top3),
                "public_view_has_scores": "score" in public_view or "logit" in public_view,
            }
        )
    unlabeled = []
    for file_name in LOCAL_UNLABELED:
        vector = service.generate_image_embedding(os.path.join(LOCAL_IMAGES_DIR, file_name))
        animal_type = classifier.classify_animal_type(vector).predicted
        recommendation = classifier.recommend_breeds(vector, animal_type)
        unlabeled.append(
            {
                "file": file_name,
                "animal_type": animal_type,
                "top3": [f"{item['breed_group_code']} ({item['name_ko']})" for item in recommendation.items],
            }
        )
    return {
        "summary": {
            "labeled_images": len(labeled),
            "animal_type_correct": sum(item["animal_type_ok"] for item in labeled),
            "top1_hits": sum(item["hit_top1"] for item in labeled),
            "top3_hits": sum(item["hit_top3"] for item in labeled),
            "public_views_with_scores": sum(item["public_view_has_scores"] for item in labeled),
            "unlabeled_images": len(unlabeled),
            "unlabeled_animal_types": dict(Counter(item["animal_type"] for item in unlabeled)),
        },
        "labeled": labeled,
        "unlabeled": unlabeled,
    }


def adjacent_gaps(recommendation) -> list[float]:
    """Ranking-score gaps between neighbouring ranks (1-2, 2-3, 3-4)."""
    scores = [item["rank_score"] for item in recommendation.items]
    return [scores[index] - scores[index + 1] for index in range(len(scores) - 1)]


def compare_vectors(classifier: BreedClassifier, fresh: np.ndarray, stored: np.ndarray, animal_type: str | None = None) -> dict:
    """Compare a freshly computed vector with the stored one: cosine, logits, animal type and top-3 groups."""
    fresh_unit = classifier._as_unit_vector(fresh)
    stored_unit = classifier._as_unit_vector(stored)
    fresh_type = classifier.classify_animal_type(fresh_unit)
    stored_type = dict(classifier.classify_animal_type(stored_unit).ranked)
    logit_diffs = [abs(logit - stored_type[name]) for name, logit in fresh_type.ranked]
    result = {
        "cosine": round(float(fresh_unit @ stored_unit), 6),
        "animal_type_equal": fresh_type.predicted == max(stored_type, key=stored_type.get),
    }
    animal_type = animal_type or fresh_type.predicted
    if animal_type in pc.BREED_ANIMAL_TYPES:
        logit_diffs += [
            abs(classifier._class_logit(code, fresh_unit) - classifier._class_logit(code, stored_unit))
            for code in classifier.breed_codes[animal_type]
        ]
        fresh_top = classifier.recommend_breeds(fresh_unit, animal_type, top_k=4)
        stored_top = classifier.recommend_breeds(stored_unit, animal_type, top_k=4)
        # The search order follows the ranks, so the top 3 must match in order; a near tie between
        # neighbouring ranks (including 3-4) may swap them without counting as a failure.
        result["top3_equal"] = [item["breed_group_code"] for item in fresh_top.items[:3]] == [
            item["breed_group_code"] for item in stored_top.items[:3]
        ]
        result["top3_near_tie"] = any(
            gap < CONSISTENCY_NEAR_TIE for gap in adjacent_gaps(fresh_top) + adjacent_gaps(stored_top)
        )
    result["max_logit_diff"] = round(max(logit_diffs), 4)
    return result


def consistency_failed(check: dict) -> bool:
    return (
        check["cosine"] < CONSISTENCY_MIN_COSINE
        or check["max_logit_diff"] > CONSISTENCY_MAX_LOGIT_DIFF
        or not check["animal_type_equal"]
        or not (check.get("top3_equal", True) or check.get("top3_near_tie", False))
    )


def run_consistency(service, classifier: BreedClassifier, breed_catalog: dict, count: int) -> dict:
    rows = [row for row in load_public_rows(breed_catalog) if row["popfile1"]]
    by_type = defaultdict(list)
    for row in rows:
        by_type[row["animal_type"]].append(row)
    quota = {"other": min(5, count // 10, len(by_type["other"])), "cat": count * 3 // 10}
    quota["dog"] = count - quota["other"] - quota["cat"]
    rng = random.Random(SEED)
    sample = []
    for animal_type, size in quota.items():
        sample += rng.sample(by_type[animal_type], min(size, len(by_type[animal_type])))

    session = requests.Session()
    session.mount("https://", PublicImageTLSAdapter())
    session.mount("http://", PublicImageTLSAdapter())
    checks = []
    for row in sample:
        time.sleep(1.0)
        try:
            response = session.get(row["popfile1"], timeout=30)
            response.raise_for_status()
            fresh = embed_bytes(service, response.content)
        except Exception as error:
            checks.append({"desertionno": row["desertionno"], "skipped": type(error).__name__})
            continue
        checks.append(
            {
                "desertionno": row["desertionno"],
                "animal_type": row["animal_type"],
                "group": row["group"],
                "sha256": hashlib.sha256(response.content).hexdigest(),
                "bytes": len(response.content),
                **compare_vectors(classifier, fresh, row["vector1"], row["animal_type"]),
            }
        )

    supabase = supabase_client()
    user_checks = []
    for file_name in sorted(LOCAL_LABELS) + LOCAL_UNLABELED:
        with open(os.path.join(LOCAL_IMAGES_DIR, file_name), "rb") as file:
            content = file.read()
        found = (
            supabase.table(USER_TABLE)
            .select("image_embedding_siglip2")
            .eq("image_hash", hashlib.sha256(content).hexdigest())
            .execute()
            .data
            or []
        )
        stored = parse_vector(found[0]["image_embedding_siglip2"]) if found else None
        if stored is not None:
            user_checks.append({"file": file_name, **compare_vectors(classifier, embed_bytes(service, content), stored)})

    done = [check for check in checks if "skipped" not in check]
    compared = done + user_checks
    failures = [check for check in compared if consistency_failed(check)]
    summary = {
        "requested": len(sample),
        "compared": len(done),
        "skipped": len(checks) - len(done),
        "user_table_matches": len(user_checks),
        "min_cosine": min((check["cosine"] for check in compared), default=None),
        "max_logit_diff": max((check["max_logit_diff"] for check in compared), default=None),
        "animal_type_equal": sum(check["animal_type_equal"] for check in compared),
        "top3_unequal": sum(not check.get("top3_equal", True) for check in compared),
        "top3_unequal_near_tie": sum(not check.get("top3_equal", True) and check.get("top3_near_tie", False) for check in compared),
        "failures": len(failures),
        "passed": len(done) >= CONSISTENCY_MIN_COMPARED and not failures,
    }
    return {"summary": summary, "public": checks, "user_table": user_checks}


def write_summary(path: str, results: dict) -> None:
    """Short Korean summary of results.json for the stage 2 report."""
    info = results["classifier"]
    lines = [
        "# 품종 분류 2단계 측정 요약",
        "",
        "`breed_classifier_eval.py --out`으로 만든다. 직접 고치지 않는다.",
        "",
        f"- 프롬프트 목록 `{info['prompt_catalog_version']}`, 품종 매핑 `{info['breed_mapping_version']}`, "
        f"텍스트 캐시 키 `{info['text_cache_key']}`, 문장 {info['text_count']}개",
        f"- 기본 설정: 집계 `{info['aggregation']}`, 그룹 점수 `{info['group_score']}`, 문장 틀 {info['template_sets']}, "
        f"정규화 `{info['normalization']}`",
        f"- 보호소 빈도 `{info['breed_prior_version']}`, 가중치 {info['group_prior_weight']}",
        f"- seed {SEED}, 부트스트랩 {BOOTSTRAP_ROUNDS}회. 저장 벡터 표는 보호소 빈도를 2겹 교차 적합해 잰다"
        "(행을 desertionno로 둘로 나눠 한쪽 빈도로 다른 쪽을 채점). 로컬 사진은 breed_prior.json을 그대로 쓴다.",
    ]
    if "local" in results:
        local = results["local"]
        lines += [
            "",
            "## 로컬 사진",
            "",
            f"- 요약: {local['summary']}",
            "",
            "| 파일 | 정답 그룹 | 축종 | 상위 3 | 1위 | 3위 안 |",
            "|---|---|---|---|---|---|",
        ]
        for item in local["labeled"]:
            lines.append(
                f"| {item['file']} | {', '.join(item['expected_groups'])} | {item['animal_type']} | "
                f"{'; '.join(item['top3'])} | {'O' if item['hit_top1'] else 'X'} | {'O' if item['hit_top3'] else 'X'} |"
            )
        lines += ["", "| 라벨 없는 파일 | 축종 | 상위 3 |", "|---|---|---|"]
        for item in local["unlabeled"]:
            lines.append(f"| {item['file']} | {item['animal_type']} | {'; '.join(item['top3']) or '-'} |")
    if "db" in results:
        db = results["db"]
        default = db["default"]
        breed = default["breed"]
        lines += [
            "",
            "## 저장 벡터 (공공 테이블, 보호소 라벨)",
            "",
            f"- 행 {default['rows']}, 품종 채점 {breed['scored_rows']} (특정 품종 {breed['specific_rows']}, "
            f"다수 분류 {breed['majority_rows']}), 채점하지 않은 개·고양이 {breed['unscored_dog_cat_rows']}",
            f"- 축종 3×3 (행=라벨, 열=예측): {default['animal_type']['confusion']}",
            "- 설정마다 채점한 행이 조금 다를 수 있다(AI 추천 대상 그룹이 다르면). 같은 행끼리 비교한 것은 아래 부트스트랩 표다.",
            f"- 빈도 기준선(교차 적합 아님, 같은 행으로 계산): 특정 품종 top1/3/5 {breed['baseline_specific_top1']}/{breed['baseline_specific_top3']}/"
            f"{breed['baseline_specific_top5']}, 전체 top1/3/5 {breed['baseline_all_top1']}/{breed['baseline_all_top3']}/"
            f"{breed['baseline_all_top5']}",
            "",
            "| 설정 | 축종 정확도 | 기타 재현율 | 기타 오판율 | 특정 top1 | 특정 top3 | 특정 top5 | 다수 top3 | "
            "그룹 평균 r@3 | 사진1·2 1위 일치 | 특정 행 상위3에 다수 분류 | 판정 |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|",
        ]
        for name, summary in db.items():
            animal, metrics = summary["animal_type"], summary["breed"]
            lines.append(
                f"| {name} | {animal['accuracy']} | {animal['other_recall']} | {animal['false_other_rate']} | "
                f"{metrics['specific_top1']} | {metrics['specific_top3']} | {metrics['specific_top5']} | "
                f"{metrics['majority_top3']} | {metrics['macro_recall3_groups_ge5']} | "
                f"{summary['stability']['top1_agreement']} | {metrics['majority_in_specific_top3']} | "
                f"{summary.get('verdict', '기본')} |"
            )
        compared = {name: summary for name, summary in db.items() if "vs_default" in summary}
        if compared:
            lines += [
                "",
                "### 기본안과의 차이 (짝지은 부트스트랩 95% 구간)",
                "",
                "| 설정 | " + " | ".join(BOOTSTRAP_METRICS) + " |",
                "|---|" + "---|" * len(BOOTSTRAP_METRICS),
            ]
            for name, summary in compared.items():
                cells = [f"{summary['vs_default'][m]['diff']} {summary['vs_default'][m]['ci95']}" for m in BOOTSTRAP_METRICS]
                lines.append(f"| {name} | " + " | ".join(cells) + " |")
        lines += ["", "### 상위 3에 자주 나오는 그룹 (기본안, 라벨과 무관하게 그 축종 행 중 비율)", ""]
        for animal_type in ("dog", "cat"):
            lines.append(f"- {animal_type}: {breed.get(f'{animal_type}_top3_frequent_groups')}")
        lines += ["", "### 그룹별 상위 3 재현율 (기본안, 5행 이상)", "", "| 그룹 | 행 | r@3 |", "|---|---|---|"]
        for group, value in breed["recall3_groups_ge5"].items():
            lines.append(f"| {group} | {value['rows']} | {value['recall3']} |")
        lines += ["", "### 혼동군 (기본안, 10행 미만은 참고만)", ""]
        for label, value in default["confusion_groups"].items():
            lines.append(f"- {label}: {value}")
    if "consistency" in results:
        lines += [
            "",
            "## 새로 만든 벡터와 저장 벡터",
            "",
            f"- {results['consistency']['summary']}",
            f"- 기준: 코사인 ≥ {CONSISTENCY_MIN_COSINE}, logit 차이 ≤ {CONSISTENCY_MAX_LOGIT_DIFF}, 축종 일치, "
            f"상위 3 그룹이 순서까지 일치(이웃한 순위의 점수 차이 < {CONSISTENCY_NEAR_TIE}이면 예외), "
            f"비교 {CONSISTENCY_MIN_COMPARED}장 이상",
        ]
    with open(path, "w", encoding="utf-8", newline="\n") as file:
        file.write("\n".join(lines) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description="Measure the stage 2 breed classifier (read-only).")
    parser.add_argument("--local", action="store_true", help='images in "Local images/"')
    parser.add_argument("--db", action="store_true", help="stored public vectors against shelter labels")
    parser.add_argument("--variants", action="store_true", help="with --db: compare configurations")
    parser.add_argument("--consistency", type=int, default=0, metavar="N", help="re-embed N public images")
    parser.add_argument("--out", help="directory for results.json and summary.md")
    args = parser.parse_args()
    if args.variants and not args.db:
        parser.error("--variants needs --db")
    if args.consistency < 0:
        parser.error("--consistency must be 0 or more")

    breed_catalog = pc.load_json(pc.BREED_CATALOG_PATH)
    prompt_catalog = pc.load_json(pc.PROMPT_CATALOG_PATH)
    service = get_siglip2_service()
    classifier = BreedClassifier(service, breed_catalog, prompt_catalog)
    results = {"classifier": classifier.info()}

    if args.local:
        results["local"] = run_local(service, classifier)
        logger.info("Local: %s", results["local"]["summary"])
    if args.db:
        results["db"] = run_db(service, breed_catalog, prompt_catalog, args.variants)
    if args.consistency:
        results["consistency"] = run_consistency(service, classifier, breed_catalog, args.consistency)
        logger.info("Consistency: %s", results["consistency"]["summary"])
    if args.out:
        os.makedirs(args.out, exist_ok=True)
        with open(os.path.join(args.out, "results.json"), "w", encoding="utf-8", newline="\n") as file:
            json.dump(results, file, ensure_ascii=False, indent=2)
        write_summary(os.path.join(args.out, "summary.md"), results)
        logger.info("Wrote results.json and summary.md to %s", args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
