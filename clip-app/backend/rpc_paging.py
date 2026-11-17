"""결과가 많을 수 있는 Supabase RPC를 쪽 단위로 모두 받는다 (DB·네트워크를 직접 부르지 않는 순수 함수).

시간 초과(57014)면 같은 요청을 한 번 다시 부르는 도우미(call_with_timeout_retry)도 여기 둔다(2026-11-17).

Supabase(PostgREST)는 한 번에 'Max Rows'(기본 1000)행까지만 돌려준다(2026-11-07 실제로 확인: 1,234행 중 1,000행).
RPC가 그보다 많은 행을 줄 수 있으면 뒤쪽 행이 말없이 잘리므로, 쪽(.range)을 이어서 받는다.
"""
from __future__ import annotations

from typing import Any, Callable, Optional, Tuple, Type

DEFAULT_PAGE_SIZE = 1000

# PostgreSQL "canceling statement due to statement timeout". PostgREST는 이 코드를 오류 본문의 code에 문자열로 넣는다.
STATEMENT_TIMEOUT_CODE = "57014"


def is_statement_timeout(exc: BaseException) -> bool:
    """오류의 code 속성이 57014(문장 시간 초과)이면 True. 숫자로 와도 문자열로 바꿔 비교한다."""
    code = getattr(exc, "code", None)
    return code is not None and str(code) == STATEMENT_TIMEOUT_CODE


def call_with_timeout_retry(
    fn: Callable[[], Any],
    retries: int = 1,
    exc_types: Tuple[Type[BaseException], ...] = (Exception,),
    logger: Any = None,
    label: str = "RPC",
) -> Any:
    """fn()을 부르고, exc_types 오류 중 시간 초과(57014)일 때만 최대 retries번 같은 호출을 다시 한다.

    - 첫 시도가 DB 캐시를 데우므로 바로 다시 부르면 대개 빨리 끝난다(기획 261117_검색_시간초과_기획.md 1단계).
    - 다른 오류(코드가 다르거나 exc_types가 아닌 오류)는 다시 시도하지 않고 그대로 낸다.
    - 다시 시도도 실패하면 마지막 오류를 그대로 낸다.
    - 다시 시도할 때 logger.warning을 남긴다(오류 코드와 횟수만. 요청 내용·벡터·키는 남기지 않는다).
    """
    retries = max(0, int(retries))
    attempt = 0
    while True:
        try:
            return fn()
        except exc_types as exc:
            if attempt >= retries or not is_statement_timeout(exc):
                raise
            attempt += 1
            if logger is not None:
                logger.warning(
                    "%s hit statement timeout (%s); retrying (%d/%d)",
                    label,
                    STATEMENT_TIMEOUT_CODE,
                    attempt,
                    retries,
                )


def fetch_all_pages(
    fetch_page: Callable[[int, int], Optional[list]],
    limit: int,
    page_size: int = DEFAULT_PAGE_SIZE,
) -> list:
    """fetch_page(start, end)(둘 다 포함하는 위치 범위)를 이어서 불러 최대 limit행을 모은다.

    - 쪽이 요청한 크기보다 적게 오면 끝난 것으로 본다. 정확히 쪽 크기만큼 오면 다음 쪽을 한 번 더 부른다.
    - page_size는 서버의 Max Rows 이하여야 한다. 서버 값이 더 작으면 첫 쪽이 작게 와서 거기서 멈추므로 환경 변수로 맞춘다.
    - fetch_page가 None을 주면 빈 쪽으로 본다.
    """
    if limit <= 0 or page_size <= 0:
        return []
    rows: list = []
    start = 0
    while len(rows) < limit:
        size = min(page_size, limit - len(rows))
        page = fetch_page(start, start + size - 1) or []
        rows.extend(page)
        if len(page) < size:
            break
        start += len(page)
    return rows
