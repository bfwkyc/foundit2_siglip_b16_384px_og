"""결과가 많을 수 있는 Supabase RPC를 쪽 단위로 모두 받는다 (DB·네트워크를 직접 부르지 않는 순수 함수).

Supabase(PostgREST)는 한 번에 'Max Rows'(기본 1000)행까지만 돌려준다(2026-11-07 실제로 확인: 1,234행 중 1,000행).
RPC가 그보다 많은 행을 줄 수 있으면 뒤쪽 행이 말없이 잘리므로, 쪽(.range)을 이어서 받는다.
"""
from __future__ import annotations

from typing import Callable, Optional

DEFAULT_PAGE_SIZE = 1000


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
