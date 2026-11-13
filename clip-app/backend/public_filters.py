"""공공 검색 결과에서 종료된 동물과 공고 기간이 지난 동물을 거른다 (2026-11-07, 2026-11-14 DB 요청 조건으로 옮김).

검색 RPC 함수(match_api_animal_data_siglip2)는 처리 상태·공고일로 거르지 않는다. 그래서 백엔드가 RPC 요청에
PostgREST 조건(postgrest_filter_groups)을 붙여 DB가 먼저 거르게 하고, 받은 결과를 품종 우선순위 정렬 앞에서
파이썬(filter_public_results)으로 한 번 더 거른다(두 번째 안전장치). DB 함수·스키마는 바꾸지 않는다.

- 종료: processstate가 "종료"로 시작(반환·자연사·안락사·기증·입양 등).
- 기간 지남: noticeedt(공고 종료일, YYYYMMDD)가 오늘(한국 날짜)보다 앞. 값이 없거나 형식이 이상하면 거르지 않는다.
- 환경 변수 PUBLIC_SEARCH_HIDE_ENDED, PUBLIC_SEARCH_HIDE_NOTICE_ENDED(기본 1). 0·false·off·no면 그 기준을 끈다.

2026-11-14 추가(기획 `참고 문서/261114_검색_거르기_DB이동_기획.md`): 같은 기준을 검색 RPC 요청의 PostgREST 조건으로
만들어 DB가 먼저 거르게 한다(postgrest_filter_groups). 받을 칸도 줄인다(PUBLIC_SEARCH_RESULT_COLUMNS).
filter_public_results는 두 번째 안전장치로 남는다. 두 쪽이 다르게 판정할 수 있는 값(processstate 앞뒤 공백,
noticeedt가 빈 문자열이거나 8자리 숫자가 아님)은 public_data_format_check.py로 찾는다.
"""
from __future__ import annotations

import datetime
import os
import re

KOREA_TZ = datetime.timezone(datetime.timedelta(hours=9))
HIDE_ENDED_ENV = "PUBLIC_SEARCH_HIDE_ENDED"
HIDE_NOTICE_ENDED_ENV = "PUBLIC_SEARCH_HIDE_NOTICE_ENDED"
OFF_VALUES = {"0", "false", "off", "no"}
_EIGHT_DIGITS = re.compile(r"[0-9]{8}")

# 공공 검색 RPC(match_api_animal_data_siglip2, 35칸)에서 받을 칸(2026-11-14, 25칸).
# 프론트엔드(clip-app/frontend/src 비시험 코드)가 공공 결과 행에서 읽는 칸:
#   App.js 34·35·71(matched_image_url, popfile1, desertionno),
#   components/ResultView.js 45~67(similarity, age, colorcd, desertionno, kindnm, sexcd, specialmark, upkindnm, weight),
#   components/PublicApiResultDetails.js 18·19·146~161(popfile1·2, happendt, happenplace, upkindnm, age, colorcd, kindnm,
#   sexcd, neuteryn, weight, specialmark, noticesdt, noticeedt, processstate, carenm, caretel, careaddr).
# 서버가 쓰는 칸: kindcd(breed_priority.py 품종 우선순위), processstate·noticeedt(filter_public_results 안전장치),
#   similarity·desertionno(쪽 받기 순서). noticeno·orgnm·upkindcd는 화면이 지금 읽지 않지만 빠질 위험을 피하려고 넣는다.
# 빠지는 10칸: kindfullnm, rfidcd, careregno, careownernm, etcbigo, updtm, api_data_retrieved_at, db_created_at,
#   db_updated_at, matched_image_slot (프론트엔드 src 비시험 코드에서 읽는 곳 없음, 2026-11-14 grep).
PUBLIC_SEARCH_RESULT_COLUMNS = (
    "desertionno", "happendt", "happenplace", "upkindnm", "kindnm", "colorcd", "age", "weight",
    "noticeno", "noticesdt", "noticeedt", "popfile1", "popfile2", "processstate", "sexcd", "neuteryn",
    "specialmark", "carenm", "caretel", "careaddr", "orgnm", "similarity", "matched_image_url", "kindcd",
    "upkindcd",
)


def korea_today(now: datetime.datetime | None = None) -> str:
    """한국 날짜(YYYYMMDD). now가 시간대 없는 값이면 UTC로 본다."""
    moment = now if now is not None else datetime.datetime.now(datetime.timezone.utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=datetime.timezone.utc)
    return moment.astimezone(KOREA_TZ).strftime("%Y%m%d")


def is_ended(row: dict) -> bool:
    state = row.get("processstate")
    return isinstance(state, str) and state.strip().startswith("종료")


def is_notice_ended(row: dict, today: str) -> bool:
    """공고 종료일이 today(YYYYMMDD)보다 앞이면 True. 값이 없거나 8자리 숫자가 아니면 False."""
    value = row.get("noticeedt")
    if isinstance(value, int) and not isinstance(value, bool):
        value = str(value)
    if not isinstance(value, str):
        return False
    value = value.strip()
    if len(value) != 8 or not value.isdigit():
        return False
    return value < today


def filter_public_results(rows: list[dict], hide_ended: bool, hide_notice_ended: bool, today: str) -> tuple[list[dict], dict]:
    """(남은 행, 숨긴 개수). 순서는 그대로 두고, 한 행은 한 번만 세며 종료가 먼저다."""
    kept, hidden_ended, hidden_notice_ended = [], 0, 0
    for row in rows:
        if hide_ended and is_ended(row):
            hidden_ended += 1
            continue
        if hide_notice_ended and is_notice_ended(row, today):
            hidden_notice_ended += 1
            continue
        kept.append(row)
    return kept, {"hidden_ended": hidden_ended, "hidden_notice_ended": hidden_notice_ended}


def read_filter_settings(environ=None) -> dict:
    """환경 변수에서 두 기준을 읽는다(기본 켬)."""
    source = os.environ if environ is None else environ

    def enabled(name: str) -> bool:
        return str(source.get(name, "1")).strip().lower() not in OFF_VALUES

    return {"hide_ended": enabled(HIDE_ENDED_ENV), "hide_notice_ended": enabled(HIDE_NOTICE_ENDED_ENV)}


def postgrest_filter_groups(settings: dict, today: str) -> list[str]:
    """설정(read_filter_settings)과 오늘(YYYYMMDD)로 검색 RPC 요청에 붙일 PostgREST `or` 조건 목록을 만든다.

    각 항목은 바깥 괄호 없는 `or` 내용이다(빌더의 `.or_(항목)`이 `or=(항목)`으로 보낸다). 항목끼리는 AND로 묶인다.
    꺼진 기준은 넣지 않는다. 둘 다 꺼져 있으면 빈 목록이다.
    - 종료 거르기: processstate가 NULL이거나 "종료"로 시작하지 않으면 남긴다.
    - 기간 거르기: noticeedt가 NULL이거나 오늘 이상(문자열 비교)이면 남긴다.
    """
    if not isinstance(today, str) or not _EIGHT_DIGITS.fullmatch(today):
        raise ValueError("today must be an 8-digit YYYYMMDD string")
    groups = []
    if settings.get("hide_ended"):
        groups.append("processstate.is.null,processstate.not.like.종료*")
    if settings.get("hide_notice_ended"):
        groups.append(f"noticeedt.is.null,noticeedt.gte.{today}")
    return groups


def apply_search_request_options(builder, or_filters=None, select_columns=None):
    """검색 RPC 빌더(postgrest SyncRPCFilterRequestBuilder)에 받을 칸과 `or` 조건을 붙여 돌려준다.

    둘 다 없으면 빌더를 건드리지 않는다(지금까지와 같은 요청).
    """
    if select_columns:
        columns = list(select_columns)
        if not all(isinstance(column, str) and column.strip() for column in columns):
            raise ValueError("select_columns must be non-empty strings")
        builder = builder.select(",".join(columns))
    for group in or_filters or ():
        if not isinstance(group, str) or not group.strip():
            raise ValueError("or_filters must be non-empty strings")
        builder = builder.or_(group)
    return builder
