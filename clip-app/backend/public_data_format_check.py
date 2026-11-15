"""공공 표의 처리 상태·공고 종료일 형식 검사 (읽기 전용, 2026-11-14).

공공 검색은 숨길 행(2026-11-15부터 기본은 숨길 상태 목록만, 옛 스위치를 켜면 종료·공고 기간 지남도)을 검색 RPC 요청의
PostgREST 조건으로 거르고(public_filters.postgrest_filter_groups),
파이썬 거르기(public_filters.filter_public_results)를 두 번째 안전장치로 둔다. 두 쪽은 형식이 정상인 값에서는 같은 행을
남기지만, 아래 값에서는 다르게 판정할 수 있다. 이 도구는 그런 행을 미리 센다(문제 행이 있으면 종료 코드 1).

- processstate: 파이썬은 공백을 지운 뒤 "종료"로 시작하면 거르고, PostgREST `not.like.종료*`는 원래 값 그대로 본다.
  그래서 갈라지는 값은 "공백을 지우면 '종료'로 시작하는데 원래 값은 '종료'로 시작하지 않는" 값뿐이다(앞 공백 '종료').
  그 밖의 공백(뒤 공백, '종료'가 아닌 값의 앞 공백)은 두 쪽 판정이 같으므로 참고 개수로만 따로 센다(종료 코드에 영향 없음).
- noticeedt: 파이썬은 공백을 지워 8자리 숫자일 때만 오늘과 비교해 거르고, 그 밖의 값은 남긴다. PostgREST
  `gte.<오늘>`은 원래 값을 DB 정렬 규칙(collation, 이 도구로 확인하지 않음)으로 글자 비교한다. 두 쪽이 확실히 같은 값은
  NULL과 "정확히 8자리 ASCII 숫자"뿐이다. 빈 문자열·공백만(C 정렬에서 DB는 거르고 파이썬은 남김), 앞 공백(미래 날짜면
  DB는 거르고 파이썬은 남김), 하이픈 등 8자리 숫자가 아닌 값(파이썬은 남기고 DB는 값에 따라 거름)은 갈라질 수 있어 문제로 센다.
  뒤 공백("20261120 ")은 C 정렬에서는 같게 판정하지만 정렬 규칙에 따라 달라질 수 있어(확인 안 함) 문제로 센다.
- 숨길 상태 목록(2026-11-15, PUBLIC_SEARCH_HIDDEN_STATES, 기본 `종료(반환)`): 파이썬은 공백을 지운 값이 목록에 있으면 거르고,
  PostgREST `not.in.("...")`은 원래 값을 정확히 비교한다. 그래서 "공백을 지우면 목록에 있는데 원래 값은 목록에 없는" 값
  (예: " 종료(반환)")을 문제 `processstate_hidden_after_strip`으로 센다. 목록은 public_filters.read_filter_settings로 읽는다.
  옛 스위치(PUBLIC_SEARCH_HIDE_ENDED·PUBLIC_SEARCH_HIDE_NOTICE_ENDED)를 켤 때를 위해 위 검사들은 스위치와 관계없이 그대로 센다.
- 참고 `processstate_unknown`: 상태 코드 표(public_filters.KNOWN_PROCESS_STATES)에 없는 새 처리 상태 값(공백 지운 값,
  빈 값·NULL 제외). 개수와 값 종류(processstate_unknown_values)를 보인다. 화면 글자표를 고칠 때를 알려 준다.

DB는 읽기만 한다(공공 표 select, 쪽 단위). SUPABASE_URL·SUPABASE_KEY 값은 출력하지 않는다.

실행: cd clip-app/backend && .venv/bin/python public_data_format_check.py [--json 결과.json] [--samples 20]
종료 코드: 0 문제 행 없음, 1 문제 행 있음, 2 설정·연결 오류 또는 읽은 행 수가 전체 행 수와 다름.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter

import public_filters as pf
from rpc_paging import DEFAULT_PAGE_SIZE, fetch_all_pages

BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
TABLE = "api_animal_data_siglip_b_16_384px"
COLUMNS = "desertionno,processstate,noticeedt"
READ_LIMIT = 10_000_000  # 쪽 단위로 끝까지 읽는다(fetch_all_pages의 상한일 뿐)
EIGHT_DIGITS = re.compile(r"[0-9]{8}")

# 문제 종류(두 거르기가 갈라질 수 있음, 종료 코드에 반영. 출력 순서)
ISSUE_KINDS = (
    "processstate_ended_after_strip",  # 공백을 지우면 '종료'로 시작하지만 원래 값은 아님(앞 공백 '종료')
    "processstate_hidden_after_strip",  # 공백을 지우면 숨길 상태 목록에 있지만 원래 값은 아님(2026-11-15)
    "processstate_not_text",           # 문자열이 아님
    "noticeedt_empty",                 # 빈 문자열(또는 공백만)
    "noticeedt_outer_space",           # 공백을 지우면 8자리 숫자
    "noticeedt_not_8_digits",          # 그 밖에 8자리 숫자가 아님
    "noticeedt_not_text",              # 문자열이 아님
)
PROCESSSTATE_ISSUE_KINDS = ("processstate_ended_after_strip", "processstate_hidden_after_strip", "processstate_not_text")
# 참고 개수(두 거르기가 같게 판정하거나 거르기와 무관, 종료 코드에 영향 없음)
INFO_KINDS = (
    "processstate_other_outer_space",  # 뒤 공백, 또는 '종료'·숨길 값이 아닌 값의 앞뒤 공백
    "processstate_unknown",            # 상태 코드 표에 없는 처리 상태 값(2026-11-15)
)


def row_info(row: dict, hidden_states=pf.DEFAULT_HIDDEN_STATES) -> list[str]:
    """한 행의 참고 항목 목록(문제는 아니지만 형식이 지저분하거나 화면 글자표에 없는 값)."""
    info = []
    state = row.get("processstate")
    if isinstance(state, str):
        issues = row_issues(row, hidden_states)
        if state != state.strip() and not any(kind in issues for kind in PROCESSSTATE_ISSUE_KINDS):
            info.append("processstate_other_outer_space")
        if state.strip() and state.strip() not in pf.KNOWN_PROCESS_STATES:
            info.append("processstate_unknown")
    return info


def row_issues(row: dict, hidden_states=pf.DEFAULT_HIDDEN_STATES) -> list[str]:
    """한 행의 문제 종류 목록(없으면 빈 목록). NULL(None)은 문제가 아니다(두 쪽 모두 남긴다).

    hidden_states: 숨길 상태 목록(public_filters.read_filter_settings의 hidden_states). 기본은 코드 기본값.
    """
    issues = []
    state = row.get("processstate")
    if state is not None:
        if not isinstance(state, str):
            issues.append("processstate_not_text")
        else:
            if state.strip().startswith("종료") and not state.startswith("종료"):
                issues.append("processstate_ended_after_strip")
            if state.strip() in hidden_states and state not in hidden_states:
                issues.append("processstate_hidden_after_strip")
    notice = row.get("noticeedt")
    if notice is not None:
        if not isinstance(notice, str):
            issues.append("noticeedt_not_text")
        elif notice.strip() == "":
            issues.append("noticeedt_empty")
        elif not EIGHT_DIGITS.fullmatch(notice):
            if EIGHT_DIGITS.fullmatch(notice.strip()):
                issues.append("noticeedt_outer_space")
            else:
                issues.append("noticeedt_not_8_digits")
    return issues


def summarize(rows: list[dict], sample_limit: int = 20, hidden_states=pf.DEFAULT_HIDDEN_STATES) -> dict:
    """행 목록을 검사해 종류별 개수와 예시 desertionno를 모은다."""
    hidden_states = tuple(hidden_states)
    counts = Counter()
    info_counts = Counter()
    unknown_values = Counter()
    samples = {kind: [] for kind in ISSUE_KINDS + INFO_KINDS}
    rows_with_issues = 0
    for row in rows:
        issues = row_issues(row, hidden_states)
        if issues:
            rows_with_issues += 1
        for kind in issues:
            counts[kind] += 1
            if len(samples[kind]) < sample_limit:
                samples[kind].append(row.get("desertionno"))
        for kind in row_info(row, hidden_states):
            info_counts[kind] += 1
            if kind == "processstate_unknown":
                unknown_values[row["processstate"].strip()] += 1
            if len(samples[kind]) < sample_limit:
                samples[kind].append(row.get("desertionno"))
    return {
        "table": TABLE,
        "hidden_states": list(hidden_states),
        "rows_checked": len(rows),
        "rows_with_issues": rows_with_issues,
        "counts": {kind: counts.get(kind, 0) for kind in ISSUE_KINDS},
        "info_counts": {kind: info_counts.get(kind, 0) for kind in INFO_KINDS},
        "processstate_unknown_values": dict(unknown_values.most_common()),
        "samples": {kind: ids for kind, ids in samples.items() if ids},
        "processstate_null": sum(1 for row in rows if row.get("processstate") is None),
        "noticeedt_null": sum(1 for row in rows if row.get("noticeedt") is None),
    }


def exit_code(summary: dict) -> int:
    if summary.get("error"):
        return 2
    return 1 if summary["rows_with_issues"] else 0


def fetch_rows(client, page_size: int) -> list[dict]:
    """공공 표 전체를 desertionno 순서로 쪽 단위(page_size행, Max Rows 이하)로 읽는다."""

    def fetch_page(start: int, end: int):
        return (
            client.table(TABLE)
            .select(COLUMNS)
            .order("desertionno")
            .range(start, end)
            .execute()
            .data
        )

    return fetch_all_pages(fetch_page, READ_LIMIT, page_size)


def count_rows(client) -> int | None:
    """전체 행 수(exact). 읽은 행 수와 맞는지 보려고 쓴다(쪽 크기가 서버 Max Rows보다 커서 잘리는 것을 잡는다)."""
    response = client.table(TABLE).select("desertionno", count="exact").limit(1).execute()
    return response.count


def run(client, page_size: int = DEFAULT_PAGE_SIZE, sample_limit: int = 20,
        hidden_states=pf.DEFAULT_HIDDEN_STATES) -> dict:
    rows = fetch_rows(client, page_size)
    summary = summarize(rows, sample_limit, hidden_states)
    total = count_rows(client)
    summary["table_row_count"] = total
    if total is None or total != len(rows):
        summary["error"] = f"read {len(rows)} rows but the table count is {total} (page size {page_size}; check SUPABASE_API_MAX_ROWS)"
    return summary


def make_client():
    """backend/.env를 python-dotenv로 읽어 supabase 클라이언트를 만든다. 값은 출력하지 않는다."""
    from dotenv import load_dotenv
    from supabase import create_client

    load_dotenv(os.path.join(BACKEND_DIR, ".env"))
    url = os.getenv("SUPABASE_URL")
    key = os.getenv("SUPABASE_KEY")
    if not url or not key:
        raise RuntimeError("SUPABASE_URL and SUPABASE_KEY must be set in clip-app/backend/.env")
    return create_client(url, key)


def scrub(text: str) -> str:
    """오류 문장에 비밀 값이 섞이면 지운다."""
    text = str(text)
    for name in ("SUPABASE_URL", "SUPABASE_KEY"):
        secret = os.getenv(name)
        if secret:
            text = text.replace(secret, "<redacted>")
    return text


def print_summary(summary: dict) -> None:
    print(f"table: {summary['table']}")
    print(f"hidden states (PUBLIC_SEARCH_HIDDEN_STATES): {summary.get('hidden_states')}")
    print(f"rows checked: {summary['rows_checked']} (table count: {summary.get('table_row_count')})")
    print(f"processstate NULL: {summary['processstate_null']}, noticeedt NULL: {summary['noticeedt_null']} (NULL은 문제 아님)")
    print("issues (두 거르기가 갈라질 수 있음):")
    for kind in ISSUE_KINDS:
        line = f"  {kind}: {summary['counts'][kind]}"
        if kind in summary["samples"]:
            line += "  e.g. " + ", ".join(str(x) for x in summary["samples"][kind])
        print(line)
    print("info (종료 코드에 영향 없음):")
    for kind in INFO_KINDS:
        line = f"  {kind}: {summary['info_counts'][kind]}"
        if kind in summary["samples"]:
            line += "  e.g. " + ", ".join(str(x) for x in summary["samples"][kind])
        print(line)
    unknown_values = summary.get("processstate_unknown_values") or {}
    if unknown_values:
        print("  processstate_unknown values: " + ", ".join(f"{value!r}={count}" for value, count in unknown_values.items()))
    print(f"rows with issues: {summary['rows_with_issues']}")
    if summary.get("error"):
        print("ERROR: " + summary["error"])


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="공공 표 processstate·noticeedt 형식 검사(읽기 전용)")
    parser.add_argument("--json", dest="json_path", help="결과를 JSON 파일로도 저장")
    parser.add_argument("--samples", type=int, default=20, help="종류별 예시 desertionno 개수(기본 20)")
    args = parser.parse_args(argv)
    try:
        client = make_client()  # .env를 읽은 뒤에 쪽 크기를 정한다(SUPABASE_API_MAX_ROWS가 .env에 있을 수 있음)
        page_size = int(os.getenv("SUPABASE_API_MAX_ROWS", str(DEFAULT_PAGE_SIZE)))
        hidden_states = pf.read_filter_settings()["hidden_states"]  # 검색과 같은 목록(설정 오류면 종료 코드 2)
        summary = run(client, page_size, args.samples, hidden_states)
    except Exception as error:  # noqa: BLE001
        print(f"ERROR: {type(error).__name__}: {scrub(error)}")
        return 2
    print_summary(summary)
    if args.json_path:
        try:
            with open(args.json_path, "w", encoding="utf-8", newline="\n") as file:
                json.dump(summary, file, ensure_ascii=False, indent=1)
        except OSError as error:
            print(f"ERROR: could not write --json file: {type(error).__name__}: {error}")
            return 2
    return exit_code(summary)


if __name__ == "__main__":
    sys.exit(main())
