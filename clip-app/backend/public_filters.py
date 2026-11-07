"""공공 검색 결과에서 종료된 동물과 공고 기간이 지난 동물을 거른다 (2026-11-07).

검색 RPC(match_api_animal_data_siglip2)는 처리 상태·공고일로 거르지 않으므로, 백엔드가 RPC 결과를 받은 뒤
품종 우선순위 정렬 앞에서 거른다. DB는 바꾸지 않는다.

- 종료: processstate가 "종료"로 시작(반환·자연사·안락사·기증·입양 등).
- 기간 지남: noticeedt(공고 종료일, YYYYMMDD)가 오늘(한국 날짜)보다 앞. 값이 없거나 형식이 이상하면 거르지 않는다.
- 환경 변수 PUBLIC_SEARCH_HIDE_ENDED, PUBLIC_SEARCH_HIDE_NOTICE_ENDED(기본 1). 0·false·off·no면 그 기준을 끈다.
"""
from __future__ import annotations

import datetime
import os

KOREA_TZ = datetime.timezone(datetime.timedelta(hours=9))
HIDE_ENDED_ENV = "PUBLIC_SEARCH_HIDE_ENDED"
HIDE_NOTICE_ENDED_ENV = "PUBLIC_SEARCH_HIDE_NOTICE_ENDED"
OFF_VALUES = {"0", "false", "off", "no"}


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
