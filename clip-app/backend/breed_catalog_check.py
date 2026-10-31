"""Check data/breed_catalog.json against the public breed source lists (read-only).

Usage:
    python breed_catalog_check.py                 # source + catalog checks
    python breed_catalog_check.py --write-issues  # also write data/breed_source_issues.md
    python breed_catalog_check.py --db            # also map every live kindcd (reads the DB only)
    python breed_catalog_check.py --db --write-prior VERSION
                                                  # also write data/breed_prior.json from the live labels,
                                                  # then pin VERSION and the printed sha256 in prompt_catalog.json

Exits with status 1 when any check fails.
"""

import argparse
import datetime
import hashlib
import json
import logging
import os
import re
import sys
from collections import Counter, defaultdict
from urllib.parse import urlparse

import prompt_catalog


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
SOURCE_DIR = os.path.join(DATA_DIR, "breed_source")
CATALOG_PATH = os.path.join(DATA_DIR, "breed_catalog.json")
ISSUES_PATH = os.path.join(DATA_DIR, "breed_source_issues.md")
TABLE_NAME = "api_animal_data_siglip_b_16_384px"
DB_PAGE_SIZE = 1000

KIND_API_FILES = (
    ("dog", "kinds_dog.json"),
    ("cat", "kinds_cat.json"),
    ("other", "kinds_other.json"),
)
WEBSITE_FILE = "website_kind_options_20260927.txt"
# The website snapshot keeps one <select> per line in this order.
WEBSITE_LINE_ANIMAL_TYPES = ("dog", "cat", "other")
OPTION_PATTERN = re.compile(r'<option value="(\d+)">([^<]*)</option>')
UPKIND_TO_ANIMAL_TYPE = {"417000": "dog", "422400": "cat", "429900": "other"}

STATUSES = {"confirmed", "probable", "uncertain", "literal_translation_only"}
ELIGIBLE_STATUSES = {"confirmed", "probable"}
CODE_PATTERN = re.compile(r"^(DOG|CAT|OTHER|UNMAPPED)(_[A-Z0-9]+)+$")
URL_PATTERN = re.compile(r"^https?://\S+$")
CODE_PREFIXES = {
    "dog": ("DOG_", "UNMAPPED_"),
    "cat": ("CAT_", "UNMAPPED_"),
    "other": ("OTHER_", "UNMAPPED_"),
}
OFFICIAL_HOST_SUFFIXES = (
    "fci.be",
    "akc.org",
    "royalkennelclub.com",
    "thekennelclub.org.uk",
    "ukcdogs.com",
    "cfa.org",
    "tica.org",
    "fifeweb.org",
    "wcf-online.de",
    "wcf.de",
    "go.kr",
    "korea.kr",
    "korea.net",
)
# Archived copies count when the archived page itself is on an official host.
ARCHIVE_PATTERN = re.compile(r"^https?://web\.archive\.org/web/[^/]+/(https?://.+)$")
TOP_LEVEL_KEYS = (
    "catalog_version",
    "breed_mapping_version",
    "prompt_catalog_version",
    "sources",
    "entries",
)
ENTRY_KEYS = (
    "source_code",
    "source_name_ko",
    "source_list",
    "animal_type",
    "normalized_breed_code",
    "normalized_name_ko",
    "canonical_english_name",
    "english_aliases",
    "normalized_breed_group_code",
    "classification_status",
    "is_mixed",
    "is_umbrella",
    "ai_prompt_eligible",
    "evidence_urls",
    "evidence_notes",
    "source_anomalies",
)
# Every entry that shares a normalized_breed_code must agree on these fields.
SHARED_BREED_FIELDS = (
    "animal_type",
    "normalized_name_ko",
    "canonical_english_name",
    "english_aliases",
    "normalized_breed_group_code",
    "is_mixed",
    "is_umbrella",
    "ai_prompt_eligible",
)
ANIMAL_TYPE_KO = {"dog": "개", "cat": "고양이", "other": "기타축종"}

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


def sha256_of(path: str) -> str:
    with open(path, "rb") as file:
        return hashlib.sha256(file.read()).hexdigest()


def load_kind_api_items() -> tuple[list[dict], list[str]]:
    """Load the kind API responses in file order, keeping codes and names verbatim."""
    items = []
    errors = []
    for animal_type, file_name in KIND_API_FILES:
        with open(os.path.join(SOURCE_DIR, file_name), encoding="utf-8") as file:
            response = json.load(file)["response"]

        raw_items = response["body"]["items"]["item"]
        if isinstance(raw_items, dict):
            raw_items = [raw_items]
        if response["header"]["resultCode"] != "00":
            errors.append(f"{file_name}: resultCode is {response['header']['resultCode']}")
        if len(raw_items) != response["body"]["totalCount"]:
            errors.append(
                f"{file_name}: {len(raw_items)} items but totalCount is "
                f"{response['body']['totalCount']}"
            )

        for raw_item in raw_items:
            items.append(
                {
                    "source_code": raw_item["kindCd"],
                    "source_name_ko": raw_item["kindNm"],
                    "animal_type": animal_type,
                    "source_list": "kind_api",
                }
            )
    return items, errors


def load_website_items() -> tuple[list[dict], list[str]]:
    """Parse the website <option> snapshot. The empty "전체" options are skipped."""
    with open(os.path.join(SOURCE_DIR, WEBSITE_FILE), encoding="utf-8") as file:
        lines = file.read().splitlines()

    errors = []
    if len(lines) != len(WEBSITE_LINE_ANIMAL_TYPES):
        errors.append(f"{WEBSITE_FILE}: expected 3 lines (dog, cat, other), got {len(lines)}")

    items = []
    for animal_type, line in zip(WEBSITE_LINE_ANIMAL_TYPES, lines):
        for code, name in OPTION_PATTERN.findall(line):
            items.append(
                {
                    "source_code": code,
                    "source_name_ko": name,
                    "animal_type": animal_type,
                    "source_list": "website_only",
                }
            )
    return items, errors


def combine_sources(
    kind_items: list[dict],
    website_items: list[dict],
) -> tuple[list[dict], list[str]]:
    """Return kind API items followed by the website-only codes."""
    errors = []
    kind_by_code = {}
    for item in kind_items:
        if item["source_code"] in kind_by_code:
            errors.append(f"{item['source_code']}: duplicated in the kind API lists")
        kind_by_code[item["source_code"]] = item

    website_only = []
    for item in website_items:
        kind_item = kind_by_code.get(item["source_code"])
        if kind_item is None:
            website_only.append(item)
        elif kind_item["source_name_ko"] != item["source_name_ko"]:
            logger.warning(
                "%s: website name %r differs from kind API name %r",
                item["source_code"],
                item["source_name_ko"],
                kind_item["source_name_ko"],
            )

    missing_on_website = kind_by_code.keys() - {item["source_code"] for item in website_items}
    if missing_on_website:
        logger.warning("Kind API codes missing from the website snapshot: %s", sorted(missing_on_website))
    return kind_items + website_only, errors


def compute_anomalies(source_items: list[dict]) -> dict[str, list[str]]:
    """Tag source quirks per code. Names are compared within the same animal type."""
    codes = {item["source_code"] for item in source_items}
    name_counts = defaultdict(Counter)
    names_by_compact = defaultdict(lambda: defaultdict(set))
    for item in source_items:
        name = item["source_name_ko"]
        name_counts[item["animal_type"]][name] += 1
        names_by_compact[item["animal_type"]][re.sub(r"\s+", "", name)].add(name)

    anomalies = {}
    for item in source_items:
        code = item["source_code"]
        name = item["source_name_ko"]
        animal_type = item["animal_type"]
        tags = []
        if len(code) != 6:
            tags.append("non_6_digit_code")
            if code.zfill(6) in codes:
                tags.append("collides_when_zero_padded")
        if name_counts[animal_type][name] > 1:
            tags.append("duplicate_name")
        if len(names_by_compact[animal_type][re.sub(r"\s+", "", name)]) > 1:
            tags.append("spacing_variant")
        if name != name.strip():
            tags.append("surrounding_whitespace")
        anomalies[code] = tags
    return anomalies


def is_official_url(url: str) -> bool:
    archived = ARCHIVE_PATTERN.match(url)
    if archived:
        url = archived.group(1)
    host = (urlparse(url).hostname or "").lower()
    return any(host == suffix or host.endswith("." + suffix) for suffix in OFFICIAL_HOST_SUFFIXES)


def check_entry(entry: dict, source_item: dict | None, anomalies: list[str]) -> list[str]:
    """Check one catalog entry on its own."""
    code = entry.get("source_code")
    missing = [key for key in ENTRY_KEYS if key not in entry]
    if missing:
        return [f"{code}: missing keys {missing}"]

    errors = []
    if source_item is not None:
        for key in ("source_name_ko", "animal_type", "source_list"):
            if entry[key] != source_item[key]:
                errors.append(f"{code}: {key} {entry[key]!r} differs from source {source_item[key]!r}")
    if sorted(entry["source_anomalies"]) != sorted(anomalies):
        errors.append(f"{code}: source_anomalies {entry['source_anomalies']} should be {anomalies}")

    status = entry["classification_status"]
    if status not in STATUSES:
        errors.append(f"{code}: unknown classification_status {status!r}")
    for key in ("is_mixed", "is_umbrella", "ai_prompt_eligible"):
        if not isinstance(entry[key], bool):
            errors.append(f"{code}: {key} must be true or false")
    for key in ("normalized_breed_code", "normalized_breed_group_code"):
        value = entry[key]
        if not isinstance(value, str) or not CODE_PATTERN.match(value):
            errors.append(f"{code}: {key} {value!r} is not UPPER_SNAKE with a DOG_/CAT_/OTHER_/UNMAPPED_ prefix")
        elif not value.startswith(CODE_PREFIXES.get(entry["animal_type"], ())):
            errors.append(f"{code}: {key} {value!r} does not match animal_type {entry['animal_type']!r}")

    if status in ELIGIBLE_STATUSES and not entry["canonical_english_name"]:
        errors.append(f"{code}: {status} needs a canonical_english_name")
    aliases = entry["english_aliases"]
    if not isinstance(aliases, list) or not all(isinstance(alias, str) and alias for alias in aliases):
        errors.append(f"{code}: english_aliases must be a list of names")
    elif entry["canonical_english_name"] in aliases:
        errors.append(f"{code}: english_aliases repeats canonical_english_name")
    if entry["ai_prompt_eligible"] is True:
        if status not in ELIGIBLE_STATUSES:
            errors.append(f"{code}: AI-eligible entries must be confirmed or probable, not {status}")
        if entry["is_umbrella"] is True:
            errors.append(f"{code}: umbrella names cannot be AI-eligible")
        if str(entry["normalized_breed_code"]).startswith("UNMAPPED_"):
            errors.append(f"{code}: UNMAPPED codes cannot be AI-eligible")

    urls = entry["evidence_urls"]
    if not isinstance(urls, list) or not all(
        isinstance(url, str) and URL_PATTERN.match(url) for url in urls
    ):
        errors.append(f"{code}: evidence_urls must be a list of bare http(s) URLs")
    elif status == "confirmed" and not any(is_official_url(url) for url in urls):
        errors.append(f"{code}: confirmed needs at least one official evidence URL")
    return errors


def check_catalog(
    catalog: dict,
    source_items: list[dict],
    anomalies: dict[str, list[str]],
) -> list[str]:
    """Check the catalog against the sources and its own consistency rules."""
    errors = [f"catalog: missing top-level key {key}" for key in TOP_LEVEL_KEYS if key not in catalog]

    for source in catalog.get("sources", []):
        path = os.path.join(DATA_DIR, source.get("file", ""))
        if not os.path.isfile(path):
            errors.append(f"catalog sources: {source.get('file')!r} not found")
        elif sha256_of(path) != source.get("sha256"):
            errors.append(f"catalog sources: sha256 of {source['file']} has changed")

    entries = catalog.get("entries", [])
    source_by_code = {item["source_code"]: item for item in source_items}
    code_counts = Counter(entry.get("source_code") for entry in entries)
    for code, count in code_counts.items():
        if count > 1:
            errors.append(f"{code}: appears {count} times in the catalog")
    for code in sorted(source_by_code.keys() - code_counts.keys()):
        errors.append(f"{code}: source item is missing from the catalog")
    for code in sorted(code_counts.keys() - source_by_code.keys(), key=str):
        errors.append(f"{code}: catalog entry is not in the source lists")

    valid_entries = []
    for entry in entries:
        code = entry.get("source_code")
        entry_errors = check_entry(entry, source_by_code.get(code), anomalies.get(code, []))
        errors.extend(entry_errors)
        if not any(error.startswith(f"{code}: missing keys") for error in entry_errors):
            valid_entries.append(entry)

    entries_by_breed = defaultdict(list)
    animal_types_by_group = defaultdict(set)
    for entry in valid_entries:
        entries_by_breed[entry["normalized_breed_code"]].append(entry)
        animal_types_by_group[entry["normalized_breed_group_code"]].add(entry["animal_type"])

    for breed_code, breed_entries in entries_by_breed.items():
        member_codes = [entry["source_code"] for entry in breed_entries]
        for field in SHARED_BREED_FIELDS:
            values = {json.dumps(entry[field], ensure_ascii=False) for entry in breed_entries}
            if len(values) > 1:
                errors.append(f"{breed_code}: {field} differs across {member_codes}")
        only_website = all(entry["source_list"] == "website_only" for entry in breed_entries)
        if only_website and any(entry["ai_prompt_eligible"] is True for entry in breed_entries):
            errors.append(f"{breed_code}: a code that only website-only entries use cannot be AI-eligible")

    for group_code, animal_types in animal_types_by_group.items():
        if len(animal_types) > 1:
            errors.append(f"{group_code}: one search group mixes animal types {sorted(animal_types)}")
    return errors


def check_prompt_pin(catalog: dict, check_prior: bool = True) -> list[str]:
    """Once the catalog names a prompt catalog version, that prompt catalog must match this mapping.

    check_prior=False skips the stale-prior check while --write-prior is about to rebuild the prior.
    """
    version = catalog.get("prompt_catalog_version")
    if version is None:
        return []
    if not os.path.isfile(prompt_catalog.PROMPT_CATALOG_PATH):
        return [f"prompt_catalog_version {version} is set but data/prompt_catalog.json is missing"]
    prompts = prompt_catalog.load_json(prompt_catalog.PROMPT_CATALOG_PATH)
    errors = []
    if prompts.get("prompt_catalog_version") != version:
        errors.append(f"prompt_catalog_version {version} != prompt catalog {prompts.get('prompt_catalog_version')}")
    if prompts.get("breed_mapping_version") != catalog.get("breed_mapping_version"):
        errors.append("prompt catalog breed_mapping_version differs from this catalog")
    if prompts.get("breed_source_sha256") != prompt_catalog.breed_source_sha256(catalog):
        errors.append("prompt catalog breed_source_sha256 differs: rerun prompt_catalog_check.py and update the pin")
    if check_prior and os.path.isfile(prompt_catalog.BREED_PRIOR_PATH):
        prior = prompt_catalog.load_json(prompt_catalog.BREED_PRIOR_PATH)
        if prior.get("breed_mapping_version") != catalog.get("breed_mapping_version"):
            errors.append("data/breed_prior.json was built from another breed_mapping_version: rerun --db --write-prior")
    return errors


def quote(name: str) -> str:
    """Show a name with its exact spacing."""
    return json.dumps(name, ensure_ascii=False)


def write_issues(source_items: list[dict], anomalies: dict[str, list[str]], entries: list[dict]) -> None:
    """Write the duplicate and typo list. It is generated, so it is never edited by hand."""
    source_by_code = {item["source_code"]: item for item in source_items}

    def describe(code: str) -> str:
        item = source_by_code[code]
        return f"`{code}` {quote(item['source_name_ko'])}"

    lines = [
        "# 품종 원본 목록의 중복·오탈자 목록",
        "",
        "`breed_catalog_check.py --write-issues`로 만든다. 직접 고치지 않는다.",
        "",
        "- 원본: `breed_source/`의 품종 API 응답 3개와 누리집 품종 선택 목록 스냅샷",
        "- 원본 코드와 이름은 고치지 않고 그대로 보존한다(가이드라인 §6.2). 이름은 앞뒤 공백까지 보이도록 큰따옴표로 감쌌다.",
        f"- 원본 항목 {len(source_items)}개: 품종 API "
        f"{sum(item['source_list'] == 'kind_api' for item in source_items)}개, 누리집 목록에만 있는 코드 "
        f"{sum(item['source_list'] == 'website_only' for item in source_items)}개",
        "",
        "## 1. 6자리가 아닌 코드",
        "",
        "코드를 숫자로 바꾸거나 앞에 0을 채우지 않는다. 채우면 다른 코드와 겹치는 것이 있다.",
        "",
        "| 코드 | 이름 | 축종 | 앞에 0을 채우면 |",
        "|---|---|---|---|",
    ]
    for item in source_items:
        code = item["source_code"]
        if "non_6_digit_code" not in anomalies[code]:
            continue
        padded = code.zfill(6)
        note = f"`{padded}`"
        if padded in source_by_code:
            other = source_by_code[padded]
            note += f": {quote(other['source_name_ko'])}({ANIMAL_TYPE_KO[other['animal_type']]})와 겹침"
        lines.append(
            f"| `{code}` | {quote(item['source_name_ko'])} | {ANIMAL_TYPE_KO[item['animal_type']]} | {note} |"
        )

    lines += ["", "## 2. 같은 축종 안에서 이름이 같은 코드", "", "| 축종 | 이름 | 코드 |", "|---|---|---|"]
    codes_by_name = defaultdict(list)
    for item in source_items:
        codes_by_name[(item["animal_type"], item["source_name_ko"])].append(item["source_code"])
    for (animal_type, name), codes in codes_by_name.items():
        if len(codes) > 1:
            lines.append(f"| {ANIMAL_TYPE_KO[animal_type]} | {quote(name)} | {', '.join(f'`{c}`' for c in codes)} |")

    lines += ["", "## 3. 띄어쓰기만 다른 이름", "", "| 축종 | 원본 |", "|---|---|"]
    codes_by_compact = defaultdict(list)
    for item in source_items:
        codes_by_compact[(item["animal_type"], re.sub(r"\s+", "", item["source_name_ko"]))].append(
            item["source_code"]
        )
    for (animal_type, _), codes in codes_by_compact.items():
        if len({source_by_code[code]["source_name_ko"] for code in codes}) > 1:
            lines.append(f"| {ANIMAL_TYPE_KO[animal_type]} | {', '.join(describe(code) for code in codes)} |")

    lines += ["", "## 4. 앞뒤에 공백이 있는 이름", "", "| 코드 | 이름 |", "|---|---|"]
    for item in source_items:
        if "surrounding_whitespace" in anomalies[item["source_code"]]:
            lines.append(f"| `{item['source_code']}` | {quote(item['source_name_ko'])} |")

    lines += ["", "## 5. 같은 품종으로 합친 코드", ""]
    if entries:
        lines += [
            "표기 변형·중복 코드처럼 한 품종을 가리키는 원본 코드를 정규화 코드 하나로 묶은 것이다. 원본 항목은 그대로 남긴다.",
            "",
            "| 정규화 코드 | 영어명 | 상태 | 원본 |",
            "|---|---|---|---|",
        ]
        entries_by_breed = defaultdict(list)
        for entry in entries:
            entries_by_breed[entry["normalized_breed_code"]].append(entry)
        for breed_code, breed_entries in entries_by_breed.items():
            if len(breed_entries) < 2:
                continue
            statuses = sorted({entry["classification_status"] for entry in breed_entries})
            members = ", ".join(
                f"{describe(entry['source_code'])}({entry['classification_status']})" for entry in breed_entries
            )
            lines.append(
                f"| `{breed_code}` | {breed_entries[0]['canonical_english_name'] or '-'} | "
                f"{'/'.join(statuses)} | {members} |"
            )
    else:
        lines.append("카탈로그가 없어 비워 두었다.")

    lines += ["", "## 6. 같은 검색 그룹으로 묶은 품종", ""]
    if entries:
        lines += [
            "정규화 코드는 따로 두고 검색 그룹만 같게 한 것이다.",
            "",
            "| 그룹 코드 | 정규화 코드(원본 코드) |",
            "|---|---|",
        ]
        breeds_by_group = defaultdict(lambda: defaultdict(list))
        for entry in entries:
            breeds_by_group[entry["normalized_breed_group_code"]][entry["normalized_breed_code"]].append(
                entry["source_code"]
            )
        for group_code, breeds in breeds_by_group.items():
            if len(breeds) < 2:
                continue
            members = ", ".join(
                f"`{breed_code}`({', '.join(codes)})" for breed_code, codes in breeds.items()
            )
            lines.append(f"| `{group_code}` | {members} |")
    else:
        lines.append("카탈로그가 없어 비워 두었다.")

    lines += [
        "",
        "## 7. 누리집 목록에만 있는 코드",
        "",
        "품종 API 목록에는 없지만 누리집 품종 선택 목록에는 있는 코드다. 실제 공공 데이터에 쓰이는 것이 있어 "
        "카탈로그에 보조 항목으로 넣는다(2026-10-31 사용자 결정). 이 항목만으로 생긴 정규화 코드는 AI 추천 대상이 아니다.",
        "",
        "| 코드 | 이름 | 정규화 코드 | 그룹 코드 |",
        "|---|---|---|---|",
    ]
    entry_by_code = {entry["source_code"]: entry for entry in entries}
    for item in source_items:
        if item["source_list"] != "website_only":
            continue
        entry = entry_by_code.get(item["source_code"], {})
        lines.append(
            f"| `{item['source_code']}` | {quote(item['source_name_ko'])} | "
            f"{entry.get('normalized_breed_code', '-')} | {entry.get('normalized_breed_group_code', '-')} |"
        )

    with open(ISSUES_PATH, "w", encoding="utf-8", newline="\n") as file:
        file.write("\n".join(lines) + "\n")
    logger.info("Wrote %s", ISSUES_PATH)


def check_database(entries: list[dict]) -> tuple[list[str], dict]:
    """Read every kindcd from the public table, report rows the catalog cannot map, and count rows per search group."""
    from dotenv import load_dotenv
    from supabase import create_client

    load_dotenv(os.path.join(BASE_DIR, ".env"))
    supabase_url = os.getenv("SUPABASE_URL")
    supabase_key = os.getenv("SUPABASE_KEY")
    if not supabase_url or not supabase_key:
        return ["SUPABASE_URL and SUPABASE_KEY must be set in .env to use --db"], {}
    supabase = create_client(supabase_url, supabase_key)

    rows = []
    while True:
        response = (
            supabase.table(TABLE_NAME)
            .select("desertionno, kindcd, upkindcd")
            .order("desertionno")
            .range(len(rows), len(rows) + DB_PAGE_SIZE - 1)
            .execute()
        )
        page = response.data or []
        rows.extend(page)
        if len(page) < DB_PAGE_SIZE:
            break

    entry_by_code = {entry["source_code"]: entry for entry in entries}
    kind_counts = Counter(row.get("kindcd") for row in rows)
    errors = []
    type_mismatches = Counter()
    group_counts = Counter()
    counts_by_type = {animal_type: Counter() for animal_type in ANIMAL_TYPE_KO}
    mapped_rows = 0
    for row in rows:
        entry = entry_by_code.get(row.get("kindcd"))
        if entry is None:
            continue
        mapped_rows += 1
        group_counts[entry["normalized_breed_group_code"]] += 1
        counts_by_type[entry["animal_type"]][entry["normalized_breed_group_code"]] += 1
        row_type = UPKIND_TO_ANIMAL_TYPE.get(row.get("upkindcd"))
        if row_type != entry["animal_type"]:
            type_mismatches[(row.get("kindcd"), row.get("upkindcd"))] += 1

    logger.info(
        "DB rows=%d distinct kindcd=%d mapped rows=%d",
        len(rows),
        len(kind_counts),
        mapped_rows,
    )
    for kindcd, count in sorted(kind_counts.items(), key=lambda pair: str(pair[0])):
        if kindcd not in entry_by_code:
            errors.append(f"DB: kindcd {kindcd!r} is not in the catalog ({count} rows)")
    for (kindcd, upkindcd), count in sorted(type_mismatches.items(), key=str):
        errors.append(f"DB: kindcd {kindcd!r} with upkindcd {upkindcd!r} disagrees with the catalog animal_type ({count} rows)")
    for group_code, count in group_counts.most_common():
        logger.info("DB group %s: %d rows", group_code, count)
    stats = {
        "rows": len(rows),
        "mapped_rows": mapped_rows,
        "counts": {animal_type: dict(counts.most_common()) for animal_type, counts in counts_by_type.items()},
    }
    return errors, stats


def write_prior(catalog: dict, stats: dict, version: str) -> list[str]:
    """Write the shelter-label counts that breed_classifier.py turns into a per-group log prior."""
    if os.path.isfile(prompt_catalog.BREED_PRIOR_PATH):
        existing = prompt_catalog.load_json(prompt_catalog.BREED_PRIOR_PATH)
        if existing.get("breed_prior_version") == version and existing.get("counts") != stats["counts"]:
            return [f"breed prior {version} already exists with other counts: choose a new version"]
    prior = {
        "breed_prior_version": version,
        "description": (
            "공공 테이블의 보호소 품종 라벨(kindcd)을 검색 그룹별로 센 수. breed_classifier.py가 축종마다 "
            "log((수+α)/(합+α×그룹 수))에 가중치를 곱해 품종 그룹 점수에 더한다(prompt_catalog.json의 "
            "aggregation.group_prior). breed_catalog_check.py --db --write-prior로 만든다. 직접 고치지 않는다."
        ),
        "breed_mapping_version": catalog["breed_mapping_version"],
        "source": {
            "table": TABLE_NAME,
            "rows": stats["rows"],
            "mapped_rows": stats["mapped_rows"],
            "created_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        },
        "counts": stats["counts"],
    }
    with open(prompt_catalog.BREED_PRIOR_PATH, "w", encoding="utf-8", newline="\n") as file:
        json.dump(prior, file, ensure_ascii=False, indent=2)
        file.write("\n")
    logger.info(
        "Wrote %s (version %s, %d rows). Pin it in prompt_catalog.json aggregation.group_prior: "
        "breed_prior_version=%s counts_sha256=%s",
        prompt_catalog.BREED_PRIOR_PATH,
        version,
        stats["rows"],
        version,
        prompt_catalog.breed_prior_sha256(prior),
    )
    return []


def main() -> int:
    parser = argparse.ArgumentParser(description="Check data/breed_catalog.json (read-only).")
    parser.add_argument("--catalog", default=CATALOG_PATH, help="catalog path")
    parser.add_argument("--write-issues", action="store_true", help="write data/breed_source_issues.md")
    parser.add_argument("--db", action="store_true", help="map every live kindcd (reads the DB only)")
    parser.add_argument("--write-prior", metavar="VERSION", help="with --db: write data/breed_prior.json")
    args = parser.parse_args()
    if args.write_prior and not args.db:
        parser.error("--write-prior needs --db")

    kind_items, errors = load_kind_api_items()
    website_items, website_errors = load_website_items()
    source_items, combine_errors = combine_sources(kind_items, website_items)
    errors += website_errors + combine_errors
    anomalies = compute_anomalies(source_items)

    entries = []
    if os.path.isfile(args.catalog):
        with open(args.catalog, encoding="utf-8") as file:
            catalog = json.load(file)
        entries = catalog.get("entries", [])
        errors += check_catalog(catalog, source_items, anomalies)
        errors += check_prompt_pin(catalog, check_prior=not args.write_prior)
    else:
        errors.append(f"Catalog not found: {args.catalog}")

    if args.write_issues:
        write_issues(source_items, anomalies, entries)
    if args.db:
        db_errors, stats = check_database(entries)
        errors += db_errors
        if args.write_prior:
            if errors:
                logger.error("Not writing the breed prior: fix the errors first")
            else:
                errors += write_prior(catalog, stats, args.write_prior)

    for error in errors:
        logger.error(error)
    logger.info(
        "Check summary: kind_api=%d website_only=%d catalog_entries=%d errors=%d",
        len(kind_items),
        len(source_items) - len(kind_items),
        len(entries),
        len(errors),
    )
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
