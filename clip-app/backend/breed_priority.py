"""공공 검색 결과를 품종 그룹 우선순위로 다시 정렬한다 (기획 §10.2~10.3, §12.4, §13, 5단계).

DB·모델을 부르지 않는 순수 함수만 둔다. 검색 RPC가 임계값을 넘는 행을 모두 유사도 내림차순으로 돌려주므로,
그룹별로 RPC를 따로 부르는 것과 같은 결과를 서버에서 다시 정렬해 얻는다.

- 우선순위 묶음: 사용자가 고른 품종의 묶음 → AI 후보의 묶음(고른 품종과 같은 묶음은 건너뜀). 앞에서 MAX_PRIORITY_GROUPS개까지.
- 정렬: [그룹1 행…, 그룹2…, 그룹3…, 그 밖의 행(유사도순)]. 행을 빼거나 늘리지 않는다.
- 그룹 안 순서(2026-11-17 사용자 결정, 2026-11-15 결정을 넓힘): 기본은 그룹 **전체**를 발견일(happendt)이 최근인
  순으로 놓는다(같은 날은 유사도순). 환경 변수 PUBLIC_SEARCH_GROUP_RECENT_TOP으로 0(끔)이나 N(유사도 앞 N행만,
  2026-11-15 동작)을 고를 수 있다. 자세한 규칙은 prioritize_by_breed_groups 설명에 있다.
- 묶음은 카탈로그의 normalized_breed_group_code이고, 공공 행은 kindcd(= 카탈로그의 source_code)로 묶음을 찾는다.
"""
from __future__ import annotations

import datetime
import functools
import math
from typing import Iterable

import prompt_catalog as pc
from public_filters import DEFAULT_GROUP_RECENT_TOP

MAX_PRIORITY_GROUPS = 3
MAX_BREED_CODES = 8
# 그룹마다 발견일순으로 다시 놓는 앞쪽 행 수의 기본값. None은 그룹 전체(2026-11-17).
# 설정 읽기는 public_filters.read_group_recent_top.
DEFAULT_RECENT_TOP = DEFAULT_GROUP_RECENT_TOP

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


def similarity_sort_key(row: dict) -> float:
    """유사도 내림차순 정렬 키. similarity가 없거나 숫자가 아니거나 NaN·무한대이면 맨 뒤(inf).

    NaN은 크기 비교가 안 돼 정렬 순서를 망가뜨리고, 숫자가 아닌 문자열은 float()에서 예외가 나므로 여기서 걸러 둔다.
    """
    try:
        similarity = float(row.get("similarity"))
    except (TypeError, ValueError):
        return float("inf")
    if not math.isfinite(similarity):
        return float("inf")
    return -similarity


def found_date_ordinal(value) -> int | None:
    """happendt(발견일, 'YYYYMMDD')를 날짜 번호(date.toordinal)로 바꾼다. 읽지 못하면 None.

    문자열만 받는다. 앞뒤 공백은 지우고(처리 상태·공고일 다루는 방식과 같다), 남은 글자가 ASCII 숫자 8자리이고
    실제 있는 날짜(예: 20261131은 아님)여야 한다. 숫자형·빈 값·하이픈 든 날짜(2026-11-15)·전각 숫자는 None.
    """
    if not isinstance(value, str):
        return None
    text = value.strip()
    if len(text) != 8 or not (text.isascii() and text.isdigit()):
        return None
    try:
        return datetime.date(int(text[:4]), int(text[4:6]), int(text[6:])).toordinal()
    except ValueError:
        return None


def _recent_first_key(row: dict):
    """발견일이 최근인 행 먼저. 날짜를 읽지 못한 행은 날짜가 있는 행 뒤. 같은 키끼리는 안정 정렬로 유사도순을 지킨다."""
    ordinal = found_date_ordinal(row.get("happendt"))
    return (1, 0) if ordinal is None else (0, -ordinal)


def prioritize_by_breed_groups(
    rows: Iterable[dict],
    priority_groups: list[str],
    group_by_kindcd: dict[str, str],
    recent_top: int | None = DEFAULT_RECENT_TOP,
) -> tuple[list[dict], list[int]]:
    """rows를 [그룹1, 그룹2, …, 그 밖(유사도순)] 순서로 다시 정렬한다.

    돌려주는 값: (다시 정렬한 행 목록, 우선순위 그룹별 행 수). 행은 빼거나 늘리지 않고, 받은 행 사전도 바꾸지 않는다.
    우선순위 그룹이 없으면 입력 순서 그대로(RPC가 준 유사도순) 돌려준다(recent_top과 관계없음).

    각 우선순위 그룹 안의 순서:
    1. 그룹 행을 유사도 내림차순으로 늘어놓는다(similarity_sort_key, 결측·NaN은 맨 뒤, 같은 값은 입력 순서).
    2. 그 앞 recent_top행(None이면 그룹 전체)을 발견일(happendt) 최근순으로 다시 놓는다(안정 정렬). 발견일을 읽지
       못한 행은 날짜 정렬 대상 안에서 날짜가 있는 행 뒤에 유사도순으로 놓는다. 같은 날짜끼리는 유사도순이다.
    3. recent_top이 정수 N이면 그룹의 나머지 행(N+1번째부터)은 유사도순 그대로 뒤에 붙인다(더 최근이어도 앞으로 오지 않는다).
    그 밖의 품종 행은 언제나 유사도순이다.

    까닭: 2026-11-15에는 사진 닮음을 살리려고 유사도 앞 100행만 날짜순으로 두었다. 2026-11-17 사용자 결정으로
    "유사도는 순서를 정할 만큼 정확하지 않고 품종 판별은 믿고 쓴다"는 판단에 따라 그룹 전체를 날짜순으로 바꿨다.

    recent_top: None(기본, 그룹 전체) 또는 0 이상의 정수. 0이면 이 기능을 끄고 그룹 안을 유사도순으로만 둔다.
    양의 정수 N이면 유사도 앞 N행만 날짜순(2026-11-15 동작). None이 아닌데 정수가 아니거나(bool 포함) 음수이면 ValueError.
    """
    if recent_top is not None and (isinstance(recent_top, bool) or not isinstance(recent_top, int) or recent_top < 0):
        raise ValueError("recent_top은 None이거나 0 이상의 정수여야 합니다.")
    rows = list(rows)
    if not priority_groups:
        return rows, []

    rank_of_group = {group: rank for rank, group in enumerate(priority_groups)}
    outside_rank = len(priority_groups)
    buckets: list[list[dict]] = [[] for _ in range(outside_rank + 1)]
    for row in rows:
        rank = rank_of_group.get(group_by_kindcd.get(row.get("kindcd")), outside_rank)
        buckets[rank].append(row)

    ordered: list[dict] = []
    for rank, bucket in enumerate(buckets):
        by_similarity = sorted(bucket, key=similarity_sort_key)  # 안정 정렬: 같은 유사도는 입력 순서
        if rank < outside_rank and recent_top is None:
            by_similarity = sorted(by_similarity, key=_recent_first_key)  # 그룹 전체를 날짜순(같은 날은 유사도순)
        elif rank < outside_rank and recent_top:
            head = sorted(by_similarity[:recent_top], key=_recent_first_key)
            by_similarity = head + by_similarity[recent_top:]
        ordered.extend(by_similarity)
    counts = [len(bucket) for bucket in buckets[:outside_rank]]
    return ordered, counts
