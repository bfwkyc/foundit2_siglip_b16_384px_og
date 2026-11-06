"""공공 검색 결과를 품종 그룹 우선순위로 다시 정렬한다 (기획 §10.2~10.3, §12.4, §13, 5단계).

DB·모델을 부르지 않는 순수 함수만 둔다. 검색 RPC가 임계값을 넘는 행을 모두 유사도 내림차순으로 돌려주므로,
그룹별로 RPC를 따로 부르는 것과 같은 결과를 서버에서 다시 정렬해 얻는다.

- 우선순위 묶음: 사용자가 고른 품종의 묶음 → AI 후보의 묶음(고른 품종과 같은 묶음은 건너뜀). 앞에서 MAX_PRIORITY_GROUPS개까지.
- 정렬: [그룹1 행(유사도순)…, 그룹2…, 그룹3…, 그 밖의 행(유사도순)]. 행을 빼거나 늘리지 않는다.
- 묶음은 카탈로그의 normalized_breed_group_code이고, 공공 행은 kindcd(= 카탈로그의 source_code)로 묶음을 찾는다.
"""
from __future__ import annotations

import functools
import math
from typing import Iterable

import prompt_catalog as pc

MAX_PRIORITY_GROUPS = 3
MAX_BREED_CODES = 8

# 공공 검색의 축종 필터(upkindnm)와 서버 축종 이름. 영문 키도 받는다.
SEARCH_ANIMAL_TYPES = {
    "개": "dog",
    "고양이": "cat",
    "기타": "other",
    "dog": "dog",
    "cat": "cat",
    "other": "other",
}


class GroupTables:
    """카탈로그에서 만든 조회표."""

    __slots__ = ("group_by_kindcd", "group_by_breed_code", "animal_type_by_breed_code")

    def __init__(self, group_by_kindcd, group_by_breed_code, animal_type_by_breed_code):
        self.group_by_kindcd = group_by_kindcd
        self.group_by_breed_code = group_by_breed_code
        self.animal_type_by_breed_code = animal_type_by_breed_code


def build_group_tables(catalog: dict) -> GroupTables:
    group_by_kindcd: dict[str, str] = {}
    group_by_breed_code: dict[str, str] = {}
    animal_type_by_breed_code: dict[str, str] = {}
    for entry in catalog["entries"]:
        group = entry["normalized_breed_group_code"]
        group_by_kindcd[entry["source_code"]] = group
        # 같은 정규화 코드의 entry는 묶음과 축종이 같다(카탈로그 검사가 보장한다).
        group_by_breed_code.setdefault(entry["normalized_breed_code"], group)
        animal_type_by_breed_code.setdefault(entry["normalized_breed_code"], entry["animal_type"])
    return GroupTables(group_by_kindcd, group_by_breed_code, animal_type_by_breed_code)


@functools.lru_cache(maxsize=1)
def get_group_tables() -> GroupTables:
    return build_group_tables(pc.load_json(pc.BREED_CATALOG_PATH))


def priority_groups_from_request(
    breed_codes,
    search_animal_type,
    tables: GroupTables,
) -> list[str]:
    """요청의 breed_codes(고른 품종, 그 뒤에 AI 후보 순)를 우선순위 묶음 목록으로 바꾼다.

    - None, 빈 목록: 그룹 없음([]). 지금 방식(축종 전체 유사도순)과 같다.
    - 잘못된 값은 ValueError(한국어 문장)를 낸다. 호출한 쪽이 400으로 바꾼다.
    - 같은 묶음은 한 번만 남기고 앞에서 MAX_PRIORITY_GROUPS개까지 쓴다.
    """
    if breed_codes is None:
        return []
    if not isinstance(breed_codes, list):
        raise ValueError("breed_codes는 목록이어야 합니다.")
    if not breed_codes:
        return []
    if len(breed_codes) > MAX_BREED_CODES:
        raise ValueError(f"breed_codes는 {MAX_BREED_CODES}개 이하여야 합니다.")

    expected_type = None
    if search_animal_type not in (None, ""):
        # 목록·사전 같은 값은 사전 조회에서 TypeError가 나므로 문자열인지 먼저 본다.
        expected_type = SEARCH_ANIMAL_TYPES.get(search_animal_type) if isinstance(search_animal_type, str) else None
        if expected_type is None:
            raise ValueError("animal_type은 개, 고양이, 기타 중 하나여야 합니다.")

    groups: list[str] = []
    for code in breed_codes:
        if not isinstance(code, str) or not code:
            raise ValueError("breed_codes의 각 값은 품종 코드 문자열이어야 합니다.")
        group = tables.group_by_breed_code.get(code)
        if group is None:
            raise ValueError("알 수 없는 품종 코드가 있습니다.")
        code_type = tables.animal_type_by_breed_code[code]
        if expected_type is None:
            expected_type = code_type  # animal_type이 없으면 첫 코드의 축종으로 정한다.
        if code_type != expected_type:
            raise ValueError("breed_codes의 품종이 검색 축종과 맞지 않습니다.")
        if group not in groups:
            groups.append(group)
    return groups[:MAX_PRIORITY_GROUPS]


def prioritize_by_breed_groups(
    rows: Iterable[dict],
    priority_groups: list[str],
    group_by_kindcd: dict[str, str],
) -> tuple[list[dict], list[int]]:
    """rows를 [그룹1(유사도순), 그룹2, …, 그 밖(유사도순)] 순서로 다시 정렬한다.

    돌려주는 값: (다시 정렬한 행 목록, 우선순위 그룹별 행 수). 행은 빼거나 늘리지 않는다.
    우선순위 그룹이 없으면 입력 순서 그대로(RPC가 준 유사도순) 돌려준다.
    """
    rows = list(rows)
    if not priority_groups:
        return rows, []

    rank_of_group = {group: rank for rank, group in enumerate(priority_groups)}
    outside_rank = len(priority_groups)
    counts = [0] * len(priority_groups)

    def sort_key(row: dict):
        group = group_by_kindcd.get(row.get("kindcd"))
        rank = rank_of_group.get(group, outside_rank)
        # similarity가 없거나 숫자가 아니거나 NaN·무한대이면 그룹 안에서 맨 뒤. 같은 값이면 입력 순서를 지킨다(sorted는 안정 정렬).
        # (NaN은 크기 비교가 안 돼 정렬 순서를 망가뜨리고, 숫자가 아닌 문자열은 float()에서 예외가 난다.)
        try:
            similarity = float(row.get("similarity"))
        except (TypeError, ValueError):
            similarity = None
        if similarity is None or not math.isfinite(similarity):
            return (rank, float("inf"))
        return (rank, -similarity)

    ordered = sorted(rows, key=sort_key)
    for row in rows:
        rank = rank_of_group.get(group_by_kindcd.get(row.get("kindcd")))
        if rank is not None:
            counts[rank] += 1
    return ordered, counts
