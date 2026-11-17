"""공공 검색 결과의 숨기기 규칙과 상태 코드 (2026-11-07, 2026-11-14 DB 요청 조건으로 옮김, 2026-11-15 숨길 상태 목록·상태 코드).

검색 RPC 함수(match_api_animal_data_siglip2)는 처리 상태·공고일로 거르지 않는다. 그래서 백엔드가 RPC 요청에
PostgREST 조건(postgrest_filter_groups)을 붙여 DB가 먼저 거르게 하고, 받은 결과를 품종 우선순위 정렬 앞에서
파이썬(filter_public_results)으로 한 번 더 거른다(두 번째 안전장치). DB 함수·스키마는 바꾸지 않는다.

숨기기 규칙(기획 `참고 문서/261115_검색범위_상태표시_속도_기획.md` 3절, 2026-11-15부터). 셋 중 하나라도 걸리면 숨긴다(합집합).
- 숨길 상태 목록: 환경 변수 PUBLIC_SEARCH_HIDDEN_STATES(쉼표로 나눈 처리 상태, 기본 `종료(반환)`).
  processstate의 앞뒤 공백을 지운 값이 목록 값과 정확히 같으면 숨긴다. 키가 있고 값이 비면 아무것도 숨기지 않는다.
  값에 큰따옴표·역슬래시·제어 문자가 있으면 설정 오류(FilterConfigError)다. 검색 라우트는 500으로 답한다.
- 종료 전부: processstate가 "종료"로 시작(반환·자연사·안락사·기증·입양 등). PUBLIC_SEARCH_HIDE_ENDED(기본 0, 1이면 켬).
- 기간 지남: noticeedt(공고 종료일, YYYYMMDD)가 오늘(한국 날짜)보다 앞. 값이 없거나 형식이 이상하면 거르지 않는다.
  PUBLIC_SEARCH_HIDE_NOTICE_ENDED(기본 0, 1이면 켬).
- 옛 동작(2026-11-14까지, 종료·기간 지남 모두 숨김)은 두 스위치를 1로 두면 돌아온다.

DB 조건과 파이썬 안전장치가 다르게 판정할 수 있는 값(processstate 앞뒤 공백, noticeedt가 빈 문자열이거나 8자리 숫자가
아님)은 public_data_format_check.py로 찾는다.

상태 코드(기획 4.1·4.2·4.5): public_status(row, today, stale_cutoff)가 검색 응답 각 행의 `public_status` 칸 값을 정한다
(DB 칸이 아니라 응답에서만 더한다). 글자·색은 프론트엔드가 정한다.

보낼 행 수(기획 5절 (c), 2026-11-15): read_max_results()가 PUBLIC_SEARCH_MAX_RESULTS(기본 1000)를 읽는다.
검색 라우트는 숨기기·품종 우선순위 정렬·상태 코드를 마친 뒤 앞에서부터 이 수만큼만 보낸다.

그룹 안 최근 발견순 행 수(2026-11-15, 2026-11-17 기본값 바꿈): read_group_recent_top()이
PUBLIC_SEARCH_GROUP_RECENT_TOP을 읽는다. 없거나 비면 None(그룹 전체를 발견일(happendt) 최근순, 새 기본값),
N이면 유사도 앞 N행만 최근순(2026-11-15 동작), 0이면 끈다(breed_priority.py).

더 불러오기 결과 기억(2026-11-18): read_result_cache_ttl_seconds()·read_result_cache_max_entries()가
PUBLIC_SEARCH_RESULT_CACHE_TTL_SECONDS(기본 600, 0이면 끔)·PUBLIC_SEARCH_RESULT_CACHE_MAX_ENTRIES(기본 10)를 읽는다
(search_result_cache.py).
"""
from __future__ import annotations

import datetime
import math
import os
import re
import unicodedata

KOREA_TZ = datetime.timezone(datetime.timedelta(hours=9))
HIDE_ENDED_ENV = "PUBLIC_SEARCH_HIDE_ENDED"
HIDE_NOTICE_ENDED_ENV = "PUBLIC_SEARCH_HIDE_NOTICE_ENDED"
HIDDEN_STATES_ENV = "PUBLIC_SEARCH_HIDDEN_STATES"
STALE_DAYS_ENV = "PUBLIC_SEARCH_STALE_DAYS"
DEFAULT_HIDDEN_STATES = ("종료(반환)",)
DEFAULT_STALE_DAYS = 3.0
# 검색 응답으로 보낼 최대 행 수(2026-11-15). 우선순위 정렬·상태 코드 뒤에 앞에서부터 자른다.
MAX_RESULTS_ENV = "PUBLIC_SEARCH_MAX_RESULTS"
DEFAULT_MAX_RESULTS = 1000
MAX_RESULTS_LIMIT = 100000
# 품종 우선순위 그룹마다 발견일 최근순으로 다시 놓는 유사도 앞쪽 행 수(2026-11-15). 0이면 끈다(그룹 안 유사도순만).
# 기본값은 None = 그룹 전체(2026-11-17 사용자 결정, 전에는 100).
GROUP_RECENT_TOP_ENV = "PUBLIC_SEARCH_GROUP_RECENT_TOP"
DEFAULT_GROUP_RECENT_TOP = None
GROUP_RECENT_TOP_LIMIT = 10000
# 더 불러오기 결과 기억(2026-11-18, 기획 261118_더불러오기_결과기억_기획.md 2절). 만료 초(0이면 끔)와 기억할 검색 개수.
RESULT_CACHE_TTL_ENV = "PUBLIC_SEARCH_RESULT_CACHE_TTL_SECONDS"
DEFAULT_RESULT_CACHE_TTL_SECONDS = 600
RESULT_CACHE_TTL_LIMIT = 86400
RESULT_CACHE_MAX_ENTRIES_ENV = "PUBLIC_SEARCH_RESULT_CACHE_MAX_ENTRIES"
DEFAULT_RESULT_CACHE_MAX_ENTRIES = 10  # 2026-11-18: 5,047행 한 개 약 13.6 MiB(실측). 행은 많아야 10,000(match_count 상한)이라 최악 약 270 MiB
RESULT_CACHE_MAX_ENTRIES_LIMIT = 1000
# 옛 두 스위치는 2026-11-15부터 기본 끔. 이 값이면 켠다(앞뒤 공백·대소문자 무시). 그 밖의 값(빈 값 포함)은 끔.
ON_VALUES = {"1", "true", "on", "yes"}
OFF_VALUES = {"0", "false", "off", "no"}  # 예전 이름 유지(다른 곳에서 읽을 수 있어 남김)
_EIGHT_DIGITS = re.compile(r"[0-9]{8}")
_FORBIDDEN_STATE_CHARS = {'"', "\\"}

# 상태 코드(기획 4.2). 처리 상태(공백 지운 값) → 코드. 보호중은 공고일·마지막 확인일에 따라 셋으로 나뉜다.
PROTECTING_STATE = "보호중"
ENDED_STATE_CODES = {
    "종료(입양)": "adopted",
    "종료(기증)": "donated",
    "종료(방사)": "released",
    "종료(자연사)": "died",
    "종료(안락사)": "euthanized",
    "종료(반환)": "returned",
}
KNOWN_PROCESS_STATES = frozenset({PROTECTING_STATE, *ENDED_STATE_CODES})
PUBLIC_STATUS_CODES = (
    "protecting", "protecting_notice_ended", "stale", "adopted", "donated", "released", "died", "euthanized",
    "returned", "other", "unknown",
)

# 공공 검색 RPC(match_api_animal_data_siglip2, 35칸)에서 받을 칸(2026-11-14 25칸, 2026-11-15 26칸).
# 프론트엔드(clip-app/frontend/src 비시험 코드)가 공공 결과 행에서 읽는 칸:
#   App.js 34·35·71(matched_image_url, popfile1, desertionno),
#   components/ResultView.js 45~67(similarity, age, colorcd, desertionno, kindnm, sexcd, specialmark, upkindnm, weight),
#   components/PublicApiResultDetails.js 18·19·146~161(popfile1·2, happendt, happenplace, upkindnm, age, colorcd, kindnm,
#   sexcd, neuteryn, weight, specialmark, noticesdt, noticeedt, processstate, carenm, caretel, careaddr).
# 서버가 쓰는 칸: kindcd(breed_priority.py 품종 우선순위), processstate·noticeedt(filter_public_results 안전장치, public_status),
#   api_data_retrieved_at(public_status의 stale 판정, 상세 화면의 "마지막 확인" 날짜, 2026-11-15 추가),
#   similarity·desertionno(쪽 받기 순서). noticeno·orgnm·upkindcd는 화면이 지금 읽지 않지만 빠질 위험을 피하려고 넣는다.
# 빠지는 9칸: kindfullnm, rfidcd, careregno, careownernm, etcbigo, updtm, db_created_at, db_updated_at,
#   matched_image_slot (프론트엔드 src 비시험 코드에서 읽는 곳 없음, 2026-11-14 grep).
PUBLIC_SEARCH_RESULT_COLUMNS = (
    "desertionno", "happendt", "happenplace", "upkindnm", "kindnm", "colorcd", "age", "weight",
    "noticeno", "noticesdt", "noticeedt", "popfile1", "popfile2", "processstate", "sexcd", "neuteryn",
    "specialmark", "carenm", "caretel", "careaddr", "orgnm", "similarity", "matched_image_url", "kindcd",
    "upkindcd", "api_data_retrieved_at",
)


class FilterConfigError(ValueError):
    """숨기기·상태 설정(환경 변수) 값이 올바르지 않다. 검색 라우트는 검색하지 않고 500으로 답한다."""


def korea_today(now: datetime.datetime | None = None) -> str:
    """한국 날짜(YYYYMMDD). now가 시간대 없는 값이면 UTC로 본다."""
    moment = now if now is not None else datetime.datetime.now(datetime.timezone.utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=datetime.timezone.utc)
    return moment.astimezone(KOREA_TZ).strftime("%Y%m%d")


def is_ended(row: dict) -> bool:
    state = row.get("processstate")
    return isinstance(state, str) and state.strip().startswith("종료")


def is_hidden_state(row: dict, hidden_states) -> bool:
    """공백을 지운 processstate가 숨길 목록에 정확히 있으면 True. NULL·문자열 아님은 False."""
    state = row.get("processstate")
    return bool(hidden_states) and isinstance(state, str) and state.strip() in hidden_states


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


def filter_public_results(rows: list[dict], hide_ended: bool, hide_notice_ended: bool, today: str,
                          hidden_states=()) -> tuple[list[dict], dict]:
    """(남은 행, 숨긴 개수). 순서는 그대로 두고, 한 행은 한 번만 센다(종료 전부 → 숨길 상태 → 기간 지남 순)."""
    hidden_set = frozenset(hidden_states or ())
    kept, hidden_ended, hidden_state, hidden_notice_ended = [], 0, 0, 0
    for row in rows:
        if hide_ended and is_ended(row):
            hidden_ended += 1
            continue
        if is_hidden_state(row, hidden_set):
            hidden_state += 1
            continue
        if hide_notice_ended and is_notice_ended(row, today):
            hidden_notice_ended += 1
            continue
        kept.append(row)
    return kept, {"hidden_ended": hidden_ended, "hidden_state": hidden_state, "hidden_notice_ended": hidden_notice_ended}


def validate_hidden_state(value: str) -> None:
    """숨길 상태 값 하나를 검사한다. PostgREST 조건에 큰따옴표로 감싸 넣으므로 따옴표·역슬래시·제어 문자를 막는다."""
    if not isinstance(value, str) or not value or value != value.strip():
        raise FilterConfigError(f"{HIDDEN_STATES_ENV}: each value must be a non-empty string without outer spaces")
    for char in value:
        if char in _FORBIDDEN_STATE_CHARS or unicodedata.category(char) == "Cc":
            raise FilterConfigError(
                f"{HIDDEN_STATES_ENV}: values must not contain double quotes, backslashes or control characters")


def parse_hidden_states(raw) -> list[str]:
    """PUBLIC_SEARCH_HIDDEN_STATES 값을 목록으로 바꾼다.

    None(키 없음) → 기본 목록. 쉼표로 나누고 앞뒤 공백을 지운다. 빈 항목은 버리고 같은 값은 한 번만 둔다.
    빈 값·공백만이면 빈 목록(아무것도 숨기지 않음). 잘못된 글자가 있으면 FilterConfigError.
    """
    if raw is None:
        return list(DEFAULT_HIDDEN_STATES)
    if not isinstance(raw, str):
        raise FilterConfigError(f"{HIDDEN_STATES_ENV} must be a string")
    states = []
    for part in raw.split(","):
        value = part.strip()
        if not value:
            continue
        validate_hidden_state(value)
        if value not in states:
            states.append(value)
    return states


def read_filter_settings(environ=None) -> dict:
    """환경 변수에서 숨기기 기준을 읽는다. 옛 두 스위치는 기본 끔, 숨길 상태 목록은 기본 `종료(반환)`.

    숨길 상태 목록 값이 잘못되면 FilterConfigError.
    """
    source = os.environ if environ is None else environ

    def enabled(name: str) -> bool:
        return str(source.get(name, "0")).strip().lower() in ON_VALUES

    return {
        "hide_ended": enabled(HIDE_ENDED_ENV),
        "hide_notice_ended": enabled(HIDE_NOTICE_ENDED_ENV),
        "hidden_states": parse_hidden_states(source.get(HIDDEN_STATES_ENV)),
    }


def read_stale_days(environ=None) -> float:
    """PUBLIC_SEARCH_STALE_DAYS(기본 3일). 키가 없거나 빈 값이면 기본값. 0보다 큰 유한한 수(소수 가능)가 아니면 FilterConfigError."""
    source = os.environ if environ is None else environ
    raw = source.get(STALE_DAYS_ENV)
    if raw is None or not str(raw).strip():
        return DEFAULT_STALE_DAYS
    try:
        days = float(str(raw).strip())
    except ValueError:
        raise FilterConfigError(f"{STALE_DAYS_ENV} must be a number of days") from None
    if not math.isfinite(days) or days <= 0 or days > 3650:
        raise FilterConfigError(f"{STALE_DAYS_ENV} must be greater than 0 and at most 3650")
    return days


def read_max_results(environ=None) -> int:
    """PUBLIC_SEARCH_MAX_RESULTS(기본 1000): 검색 응답으로 브라우저에 보낼 최대 행 수(2026-11-15, 기획 5절 (c)).

    키가 없거나 빈 값이거나 0이면 기본값. 1~100000의 정수(숫자만, 부호·소수·밑줄 없음)가 아니면 FilterConfigError.
    """
    source = os.environ if environ is None else environ
    raw = source.get(MAX_RESULTS_ENV)
    text = "" if raw is None else str(raw).strip()
    if not text:
        return DEFAULT_MAX_RESULTS
    if not (text.isascii() and text.isdigit()):
        raise FilterConfigError(f"{MAX_RESULTS_ENV} must be a whole number")
    value = int(text)
    if value == 0:
        return DEFAULT_MAX_RESULTS
    if value > MAX_RESULTS_LIMIT:
        raise FilterConfigError(f"{MAX_RESULTS_ENV} must be at most {MAX_RESULTS_LIMIT}")
    return value


def read_group_recent_top(environ=None) -> int | None:
    """PUBLIC_SEARCH_GROUP_RECENT_TOP: 품종 우선순위 그룹마다 발견일 최근순으로 다시 놓을 유사도 앞쪽 행 수.

    키가 없거나 빈 값(공백만)이면 None = 그룹 전체를 최근순(2026-11-17 새 기본값, 전에는 100).
    `0`이면 0을 돌려주고 기능을 끈다(그룹 안은 유사도순만). 1~10000이면 유사도 앞 그 수만큼만 최근순(2026-11-15 동작).
    read_max_results와 달리 0은 기본값이 아니라 "끔"이다. 0~10000의 정수(ASCII 숫자만, 부호·소수·밑줄 없음)가
    아니면 FilterConfigError(검색 라우트는 500).
    """
    source = os.environ if environ is None else environ
    raw = source.get(GROUP_RECENT_TOP_ENV)
    text = "" if raw is None else str(raw).strip()
    if not text:
        return DEFAULT_GROUP_RECENT_TOP
    if not (text.isascii() and text.isdigit()):
        raise FilterConfigError(f"{GROUP_RECENT_TOP_ENV} must be a whole number")
    value = int(text)
    if value > GROUP_RECENT_TOP_LIMIT:
        raise FilterConfigError(f"{GROUP_RECENT_TOP_ENV} must be at most {GROUP_RECENT_TOP_LIMIT}")
    return value


def _read_whole_number(environ, name: str, default: int, minimum: int, maximum: int) -> int:
    """키가 없거나 빈 값(공백만)이면 default. minimum~maximum의 정수(ASCII 숫자만, 부호·소수·밑줄 없음)가 아니면 FilterConfigError."""
    source = os.environ if environ is None else environ
    raw = source.get(name)
    text = "" if raw is None else str(raw).strip()
    if not text:
        return default
    if not (text.isascii() and text.isdigit()):
        raise FilterConfigError(f"{name} must be a whole number")
    value = int(text)
    if not minimum <= value <= maximum:
        raise FilterConfigError(f"{name} must be between {minimum} and {maximum}")
    return value


def read_result_cache_ttl_seconds(environ=None) -> int:
    """PUBLIC_SEARCH_RESULT_CACHE_TTL_SECONDS(기본 600초 = 10분): 더 불러오기용 결과 기억의 만료(2026-11-18).

    없거나 빈 값이면 600. `0`이면 기능을 끈다(기본값이 아니라 "끔"). 0~86400의 정수가 아니면 FilterConfigError(검색 라우트는 500).
    """
    return _read_whole_number(environ, RESULT_CACHE_TTL_ENV, DEFAULT_RESULT_CACHE_TTL_SECONDS, 0, RESULT_CACHE_TTL_LIMIT)


def read_result_cache_max_entries(environ=None) -> int:
    """PUBLIC_SEARCH_RESULT_CACHE_MAX_ENTRIES(기본 10): 한꺼번에 기억할 검색 개수(2026-11-18). 넘치면 오래 안 쓴 것부터 버린다.

    없거나 빈 값이면 10. 1~1000의 정수가 아니면 FilterConfigError(검색 라우트는 500). 끄려면 만료를 0으로 둔다.
    """
    return _read_whole_number(environ, RESULT_CACHE_MAX_ENTRIES_ENV, DEFAULT_RESULT_CACHE_MAX_ENTRIES, 1,
                              RESULT_CACHE_MAX_ENTRIES_LIMIT)


def postgrest_filter_groups(settings: dict, today: str) -> list[str]:
    """설정(read_filter_settings)과 오늘(YYYYMMDD)로 검색 RPC 요청에 붙일 PostgREST `or` 조건 목록을 만든다.

    각 항목은 바깥 괄호 없는 `or` 내용이다(빌더의 `.or_(항목)`이 `or=(항목)`으로 보낸다). 항목끼리는 AND로 묶인다.
    꺼진 기준은 넣지 않는다. 모두 꺼져 있으면(숨길 목록도 비면) 빈 목록이다. 순서: 숨길 상태, 종료 전부, 기간 지남.
    - 숨길 상태: processstate가 NULL이거나 목록에 없으면 남긴다. 값은 반드시 큰따옴표로 감싼다
      (`processstate.not.in.("종료(반환)")`). 따옴표 없이 괄호 든 값을 `or` 안에 넣으면 PostgREST가 오류 없이
      조건을 무시한다(기획 3.2, 2026-11-15 실제 DB로 확인).
    - 종료 거르기: processstate가 NULL이거나 "종료"로 시작하지 않으면 남긴다.
    - 기간 거르기: noticeedt가 NULL이거나 오늘 이상(문자열 비교)이면 남긴다.
    """
    if not isinstance(today, str) or not _EIGHT_DIGITS.fullmatch(today):
        raise ValueError("today must be an 8-digit YYYYMMDD string")
    groups = []
    hidden_states = list(settings.get("hidden_states") or ())
    if hidden_states:
        for value in hidden_states:
            validate_hidden_state(value)
        quoted = ",".join(f'"{value}"' for value in hidden_states)
        groups.append(f"processstate.is.null,processstate.not.in.({quoted})")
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


# ---- 상태 코드 (2026-11-15)

def parse_timestamp(value) -> datetime.datetime | None:
    """api_data_retrieved_at 값(ISO 8601 글자 또는 datetime)을 시간대 있는 datetime으로. 시간대 없으면 UTC. 못 읽으면 None."""
    if isinstance(value, datetime.datetime):
        moment = value
    elif isinstance(value, str) and value.strip():
        text = value.strip()
        if text.endswith(("Z", "z")):
            text = text[:-1] + "+00:00"
        try:
            moment = datetime.datetime.fromisoformat(text)
        except ValueError:
            return None
    else:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=datetime.timezone.utc)
    return moment


def stale_cutoff(now: datetime.datetime, stale_days: float = DEFAULT_STALE_DAYS) -> datetime.datetime:
    """이 시각보다 앞에 마지막으로 확인한 보호중 행은 stale이다(now - stale_days일). now가 시간대 없으면 UTC로 본다."""
    if now.tzinfo is None:
        now = now.replace(tzinfo=datetime.timezone.utc)
    return now.astimezone(KOREA_TZ) - datetime.timedelta(days=stale_days)


def is_stale(row: dict, cutoff: datetime.datetime | None) -> bool:
    """api_data_retrieved_at이 cutoff보다 앞이면 True. cutoff가 없거나 값이 없거나 못 읽으면 False."""
    if cutoff is None:
        return False
    retrieved = parse_timestamp(row.get("api_data_retrieved_at"))
    return retrieved is not None and retrieved < cutoff


def public_status(row: dict, today: str, cutoff: datetime.datetime | None = None) -> str:
    """검색 결과 한 행의 상태 코드(PUBLIC_STATUS_CODES 중 하나). 순수 함수(시각은 인자로만 받는다).

    cutoff는 stale_cutoff(now, 일수)로 만든다. None이면 stale 판정을 하지 않는다.
    - processstate가 NULL·문자열 아님·빈 값(공백만) → unknown
    - 보호중(공백 지운 값): 마지막 확인(api_data_retrieved_at)이 cutoff보다 앞 → stale,
      아니면 공고 종료일이 today보다 앞(is_notice_ended, 숨기기 규칙과 같은 함수) → protecting_notice_ended, 아니면 protecting
    - 종료(입양·기증·방사·자연사·안락사·반환) → adopted·donated·released·died·euthanized·returned
    - 그 밖의 값 → other (화면은 processstate 원문을 보인다)
    """
    state = row.get("processstate")
    if not isinstance(state, str) or not state.strip():
        return "unknown"
    state = state.strip()
    if state == PROTECTING_STATE:
        if is_stale(row, cutoff):
            return "stale"
        if is_notice_ended(row, today):
            return "protecting_notice_ended"
        return "protecting"
    return ENDED_STATE_CODES.get(state, "other")


def with_public_status(rows: list[dict], today: str, cutoff: datetime.datetime | None = None) -> list[dict]:
    """각 행에 `public_status` 칸을 더한 새 사전 목록(순서·다른 칸은 그대로, 받은 행은 바꾸지 않는다)."""
    return [{**row, "public_status": public_status(row, today, cutoff)} for row in rows]
