"""Load data/prompt_catalog.json and derive the prompt texts for each class (standard library only).

Breed names come only from data/breed_catalog.json (canonical_english_name and english_aliases).
The prompt catalog adds the rules, templates, special-class phrases and animal-type prompts.
data/breed_prior.json holds the shelter-label counts per search group that the classifier uses as a prior.
"""

import hashlib
import json
import math
import os
import re
import string
import unicodedata
from collections import defaultdict


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
PROMPT_CATALOG_PATH = os.path.join(DATA_DIR, "prompt_catalog.json")
BREED_CATALOG_PATH = os.path.join(DATA_DIR, "breed_catalog.json")
BREED_PRIOR_PATH = os.path.join(DATA_DIR, "breed_prior.json")

ANIMAL_TYPES = ("dog", "cat", "other")
BREED_ANIMAL_TYPES = ("dog", "cat")
# Public API upkindcd codes (the frontend sends the same codes) -> classifier animal types.
UPKIND_TO_ANIMAL_TYPE = {"417000": "dog", "422400": "cat", "429900": "other"}
NORMALIZATIONS = ("punctuation", "lowercase_only")
BREED_AGGREGATIONS = ("prototype", "max", "mean", "topk_mean", "log_mean_exp", "plan")
ANIMAL_TYPE_AGGREGATIONS = ("max", "mean", "topk_mean", "log_mean_exp")
# SigLIP 2 was trained on text padded to 64 tokens.
TEXT_MAX_LENGTH = 64
NEGATION_PATTERN = re.compile(r"\b(not|no|non|without|other than)\b")
# Fields of breed_catalog.json that the prompts depend on; their hash is pinned in the prompt catalog.
BREED_SOURCE_FIELDS = (
    "animal_type",
    "normalized_breed_group_code",
    "normalized_name_ko",
    "canonical_english_name",
    "english_aliases",
    "ai_prompt_eligible",
)


def load_json(path: str) -> dict:
    with open(path, encoding="utf-8") as file:
        return json.load(file)


def normalize_text(text: str, mode: str) -> str:
    """Lowercase (SigLIP 2 was trained on lowercased text) and optionally drop punctuation."""
    text = text.lower()
    if mode == "punctuation":
        text = re.sub(r"[-/_]", " ", text)
        text = "".join(
            " " if ch in string.punctuation or unicodedata.category(ch).startswith("P") else ch
            for ch in text
        )
    elif mode != "lowercase_only":
        raise ValueError(f"unknown normalization {mode!r}")
    return re.sub(r"\s+", " ", text).strip()


def word_set(name: str) -> tuple[str, ...]:
    return tuple(sorted(normalize_text(name, "punctuation").split()))


def breed_classes(breed_catalog: dict) -> dict[str, dict]:
    """One record per normalized_breed_code (entries sharing a code agree on these fields)."""
    classes = {}
    for entry in breed_catalog["entries"]:
        classes.setdefault(
            entry["normalized_breed_code"],
            {field: entry[field] for field in BREED_SOURCE_FIELDS},
        )
    return classes


def breed_source_sha256(breed_catalog: dict) -> str:
    """Hash of the prompt fields of every entry, so a change in any entry of a code shows, not only the first."""
    rows = sorted(
        (
            {"source_code": entry["source_code"], "normalized_breed_code": entry["normalized_breed_code"],
             **{field: entry[field] for field in BREED_SOURCE_FIELDS}}
            for entry in breed_catalog["entries"]
        ),
        key=lambda row: row["source_code"],
    )
    payload = json.dumps(rows, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def breed_prior_sha256(prior: dict) -> str:
    payload = json.dumps(prior["counts"], ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def derive_breed_names(breed_catalog: dict, prompt_catalog: dict) -> tuple[dict[str, list[dict]], list[dict]]:
    """Return usable names per AI-eligible breed code, and the names that were dropped (with reasons)."""
    rules = prompt_catalog["name_rules"]
    classes = breed_classes(breed_catalog)
    eligible = {code: info for code, info in classes.items() if info["ai_prompt_eligible"]}
    excluded = {(item["normalized_breed_code"], item["name"]): item["reason"] for item in rules["exclude"]}

    candidates = defaultdict(list)
    dropped = []
    for code, info in eligible.items():
        for field in rules["fields"]:
            values = info[field] if isinstance(info[field], list) else [info[field]]
            for value in values:
                if any(token in value for token in rules["drop_if_contains"]):
                    dropped.append({"code": code, "name": value, "reason": "괄호·대시가 든 이름(자동으로 고쳐 쓰지 않음)"})
                    continue
                for part in (piece.strip() for piece in value.split(rules["split_on"])):
                    if not part:
                        continue
                    if (code, part) in excluded:
                        dropped.append({"code": code, "name": part, "reason": excluded[(code, part)]})
                    else:
                        candidates[code].append({"name": part, "origin": field})

    owners = defaultdict(set)
    for code, names in candidates.items():
        for item in names:
            owners[(eligible[code]["animal_type"], word_set(item["name"]))].add(code)

    names_by_code = {}
    for code in eligible:
        kept = []
        for item in candidates.get(code, []):
            sharing = owners[(eligible[code]["animal_type"], word_set(item["name"]))]
            if rules["drop_names_shared_within_animal_type"] and len(sharing) > 1:
                dropped.append({"code": code, "name": item["name"], "reason": f"같은 축종의 다른 코드와 겹침: {sorted(sharing - {code})}"})
            else:
                kept.append(item)
        names_by_code[code] = kept

    for item in rules["reorder"]:
        names_by_code[item["normalized_breed_code"]].append({"name": item["name"], "origin": f"reorder:{item['from']}"})
    for code, special in prompt_catalog["special_classes"].items():
        for extra in special["extra_names"]:
            if extra["enabled"]:
                names_by_code[code].append({"name": extra["name"], "origin": "special_class"})

    for code, names in names_by_code.items():
        seen = set()
        unique = []
        for item in names:
            key = normalize_text(item["name"], "punctuation")
            if key not in seen:
                seen.add(key)
                unique.append(item)
        names_by_code[code] = unique
    return names_by_code, dropped


def template_list(prompt_catalog: dict, kind: str, set_name: str | None, animal_type: str) -> list[str]:
    sets = prompt_catalog["templates"][kind]["sets"]
    chosen = sets[set_name or prompt_catalog["templates"][kind]["default"]]
    if "templates_by_animal_type" in chosen:
        return chosen["templates_by_animal_type"][animal_type]
    return chosen["templates"]


def build_prompt_texts(
    breed_catalog: dict,
    prompt_catalog: dict,
    breed_template_set: str | None = None,
    animal_type_template_set: str | None = None,
    normalization: str | None = None,
) -> dict:
    """Expand every class name with its templates. Texts are grouped per name for template averaging."""
    mode = normalization or prompt_catalog["text"]["normalization"]
    names_by_code, _ = derive_breed_names(breed_catalog, prompt_catalog)
    classes = breed_classes(breed_catalog)

    breeds = {}
    for code, names in names_by_code.items():
        info = classes[code]
        templates = template_list(prompt_catalog, "breed", breed_template_set, info["animal_type"])
        breeds[code] = {
            "animal_type": info["animal_type"],
            "group": info["normalized_breed_group_code"],
            "name_ko": info["normalized_name_ko"],
            "names": [
                {
                    "name": item["name"],
                    "origin": item["origin"],
                    "texts": [normalize_text(template.format(item["name"]), mode) for template in templates],
                }
                for item in names
            ],
        }

    animal_types = {}
    for animal_type, spec in prompt_catalog["animal_types"]["classes"].items():
        templates = template_list(prompt_catalog, "animal_type", animal_type_template_set, animal_type)
        animal_types[animal_type] = {
            "names": [
                {"name": name, "texts": [normalize_text(template.format(name), mode) for template in templates]}
                for name in spec["names"]
            ]
        }
    return {"normalization": mode, "breeds": breeds, "animal_types": animal_types}


def check_prompt_catalog(prompt_catalog: dict, breed_catalog: dict) -> list[str]:
    """Structural checks that need no model or tokenizer."""
    errors = []
    for key in ("prompt_catalog_version", "breed_mapping_version", "breed_source_sha256", "model", "text",
                "templates", "animal_types", "name_rules", "special_classes", "aggregation"):
        if key not in prompt_catalog:
            errors.append(f"prompt catalog: missing key {key}")
    if errors:
        return errors

    if breed_catalog.get("prompt_catalog_version") != prompt_catalog["prompt_catalog_version"]:
        errors.append(
            f"breed catalog points to prompt_catalog_version {breed_catalog.get('prompt_catalog_version')}, "
            f"not {prompt_catalog['prompt_catalog_version']}"
        )
    if prompt_catalog["breed_mapping_version"] != breed_catalog["breed_mapping_version"]:
        errors.append(
            f"breed_mapping_version {prompt_catalog['breed_mapping_version']} != breed catalog "
            f"{breed_catalog['breed_mapping_version']}"
        )
    if prompt_catalog["breed_source_sha256"] != breed_source_sha256(breed_catalog):
        errors.append("breed_source_sha256 differs: the breed catalog fields used by prompts have changed")
    first_fields = {}
    for entry in breed_catalog["entries"]:
        fields = {field: entry[field] for field in BREED_SOURCE_FIELDS}
        if first_fields.setdefault(entry["normalized_breed_code"], fields) != fields:
            errors.append(f"{entry['source_code']}: entries of {entry['normalized_breed_code']} disagree on prompt fields")
    if prompt_catalog["text"]["normalization"] not in NORMALIZATIONS:
        errors.append(f"text.normalization must be one of {NORMALIZATIONS}")
    if not prompt_catalog["text"].get("lowercase"):
        errors.append("text.lowercase must be true (SigLIP 2 was trained on lowercased text)")
    if prompt_catalog["text"].get("max_length") != TEXT_MAX_LENGTH:
        errors.append(f"text.max_length must be {TEXT_MAX_LENGTH} (the SigLIP 2 training length)")
    if set(prompt_catalog["animal_types"]["classes"]) != set(ANIMAL_TYPES):
        errors.append(f"animal_types.classes must be exactly {ANIMAL_TYPES}")

    aggregation = prompt_catalog["aggregation"]
    if aggregation.get("breed") not in BREED_AGGREGATIONS:
        errors.append(f"aggregation.breed must be one of {BREED_AGGREGATIONS}")
    if aggregation.get("animal_type") not in ANIMAL_TYPE_AGGREGATIONS:
        errors.append(f"aggregation.animal_type must be one of {ANIMAL_TYPE_AGGREGATIONS}")
    for key in ("topk", "top_k"):
        if not isinstance(aggregation.get(key), int) or aggregation[key] < 1:
            errors.append(f"aggregation.{key} must be a positive integer")
    prior_spec = aggregation.get("group_prior")
    if not isinstance(prior_spec, dict) or not isinstance(prior_spec.get("breed_prior_version"), str):
        errors.append("aggregation.group_prior.breed_prior_version is required")
    elif not (
        isinstance(prior_spec.get("weight"), (int, float)) and prior_spec["weight"] >= 0
        and isinstance(prior_spec.get("smoothing_alpha"), (int, float)) and prior_spec["smoothing_alpha"] > 0
    ):
        errors.append("aggregation.group_prior needs weight >= 0 and smoothing_alpha > 0")
    elif not re.fullmatch(r"[0-9a-f]{64}", str(prior_spec.get("counts_sha256"))):
        errors.append("aggregation.group_prior.counts_sha256 must pin breed_prior.json")

    for kind in ("breed", "animal_type"):
        spec = prompt_catalog["templates"][kind]
        if spec["default"] not in spec["sets"]:
            errors.append(f"templates.{kind}.default {spec['default']!r} is not a defined set")
        for set_name, template_set in spec["sets"].items():
            groups = template_set.get("templates_by_animal_type", {"*": template_set.get("templates", [])})
            for templates in groups.values():
                if not templates:
                    errors.append(f"templates.{kind}.{set_name} has no templates")
                for template in templates:
                    if template.count("{}") != 1:
                        errors.append(f"template {template!r} must contain exactly one {{}}")

    classes = breed_classes(breed_catalog)
    eligible = {code for code, info in classes.items() if info["ai_prompt_eligible"] and info["animal_type"] in BREED_ANIMAL_TYPES}
    for item in prompt_catalog["name_rules"]["reorder"]:
        code = item["normalized_breed_code"]
        if code not in eligible:
            errors.append(f"reorder {code}: not an AI-eligible dog/cat code")
            continue
        source_names = [classes[code]["canonical_english_name"], *classes[code]["english_aliases"]]
        if item["from"] not in source_names:
            errors.append(f"reorder {code}: {item['from']!r} is not a catalog name of this code")
        elif word_set(item["from"]) != word_set(item["name"]):
            errors.append(f"reorder {code}: {item['name']!r} must use exactly the words of {item['from']!r}")
    for item in prompt_catalog["name_rules"]["exclude"]:
        code = item["normalized_breed_code"]
        if code not in classes or item["name"] not in [classes[code]["canonical_english_name"], *classes[code]["english_aliases"]]:
            errors.append(f"exclude {code}: {item['name']!r} is not a catalog name of this code")
    for code in prompt_catalog["special_classes"]:
        if code not in eligible:
            errors.append(f"special class {code}: not an AI-eligible dog/cat code")
    if errors:
        # The prompt texts cannot be built from an inconsistent catalog pair.
        return errors

    texts = build_prompt_texts(breed_catalog, prompt_catalog)
    breeds = texts["breeds"]
    for code in sorted(eligible - set(breeds)):
        errors.append(f"{code}: AI-eligible code has no prompts")
    for code in sorted(set(breeds) - eligible):
        errors.append(f"{code}: prompts exist for a code that is not AI-eligible")
    for code, spec in breeds.items():
        if not spec["names"]:
            errors.append(f"{code}: no usable name after the name rules")

    owners = defaultdict(set)
    for code, spec in breeds.items():
        for item in spec["names"]:
            for text in item["texts"]:
                owners[text].add(code)
    for text, codes in owners.items():
        if len(codes) > 1:
            errors.append(f"the same prompt text belongs to several classes {sorted(codes)}: {text!r}")

    mode = texts["normalization"]
    all_texts = [text for spec in breeds.values() for item in spec["names"] for text in item["texts"]]
    all_texts += [text for spec in texts["animal_types"].values() for item in spec["names"] for text in item["texts"]]
    for text in all_texts:
        if normalize_text(text, mode) != text:
            errors.append(f"normalization is not idempotent for {text!r}")
        if NEGATION_PATTERN.search(text):
            errors.append(f"negation wording is not allowed: {text!r}")
    return errors


def group_log_prior(counts: dict[str, int], groups: list[str], alpha: float, weight: float) -> dict[str, float]:
    """weight * log((count + alpha) / (total + alpha * len(groups))) for the ranked groups of one animal type."""
    total = sum(counts.get(group, 0) for group in groups)
    return {group: weight * math.log((counts.get(group, 0) + alpha) / (total + alpha * len(groups))) for group in groups}


def check_breed_prior(prior: dict, prompt_catalog: dict, breed_catalog: dict, check_counts_pin: bool = True) -> list[str]:
    """The prior file must be the pinned version and counts, built from this breed mapping, per known group.

    check_counts_pin=False is only for evaluation, which scores with counts from part of the rows.
    """
    errors = []
    spec = prompt_catalog["aggregation"]["group_prior"]
    if prior.get("breed_prior_version") != spec["breed_prior_version"]:
        errors.append(f"breed_prior_version {prior.get('breed_prior_version')} != pinned {spec['breed_prior_version']}")
    if prior.get("breed_mapping_version") != breed_catalog["breed_mapping_version"]:
        errors.append(
            f"breed prior was built from mapping {prior.get('breed_mapping_version')}, "
            f"not {breed_catalog['breed_mapping_version']}: rebuild it with breed_catalog_check.py --db --write-prior"
        )
    group_types = {entry["normalized_breed_group_code"]: entry["animal_type"] for entry in breed_catalog["entries"]}
    counts = prior.get("counts")
    if not isinstance(counts, dict) or set(counts) != set(ANIMAL_TYPES):
        return errors + [f"breed prior counts must have exactly {ANIMAL_TYPES}"]
    for animal_type, by_group in counts.items():
        for group, count in by_group.items():
            if group_types.get(group) != animal_type:
                errors.append(f"breed prior {animal_type}: {group} is not a {animal_type} search group")
            if not isinstance(count, int) or count < 0:
                errors.append(f"breed prior {animal_type}: {group} count {count!r} must be a non-negative integer")
    if check_counts_pin and breed_prior_sha256(prior) != spec.get("counts_sha256"):
        errors.append(
            "breed_prior.json counts differ from aggregation.group_prior.counts_sha256: "
            "if the file was rebuilt on purpose, pin its new version and sha256"
        )
    return errors
