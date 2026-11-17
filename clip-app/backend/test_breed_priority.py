"""breed_priority.py 단위 시험 (DB·모델·네트워크 없음).

실행: cd clip-app/backend && .venv/bin/python test_breed_priority.py   (실패가 있으면 종료 코드 1)
"""
import sys

import breed_priority as bp

failures = []


def check(name, condition, detail=""):
    print(("PASS " if condition else "FAIL ") + name + (f"  — {detail}" if detail and not condition else ""))
    if not condition:
        failures.append(name)


def raises(function, *args):
    try:
        function(*args)
    except ValueError as error:
        return str(error)
    return None


# 손으로 만든 작은 표: kindcd → 묶음, 품종 코드 → 묶음·축종
TABLES = bp.GroupTables(
    group_by_kindcd={"K1": "G_POODLE", "K2": "G_POODLE", "K3": "G_MIXED", "K4": "G_MALTESE", "K5": "G_OTHER", "K9": "G_CAT"},
    group_by_breed_code={"POODLE_TOY": "G_POODLE", "POODLE_STD": "G_POODLE", "MIXED": "G_MIXED", "MALTESE": "G_MALTESE", "OTHER": "G_OTHER", "CAT_X": "G_CAT"},
    animal_type_by_breed_code={"POODLE_TOY": "dog", "POODLE_STD": "dog", "MIXED": "dog", "MALTESE": "dog", "OTHER": "dog", "CAT_X": "cat"},
)
G = TABLES.group_by_kindcd


def row(kindcd, similarity, rid):
    return {"kindcd": kindcd, "similarity": similarity, "desertionno": rid}


ROWS = [  # RPC가 주는 모양: 유사도 내림차순
    row("K5", 0.90, "a"),  # 그 밖
    row("K3", 0.85, "b"),  # 믹스
    row("K1", 0.80, "c"),  # 푸들
    row("K4", 0.75, "d"),  # 말티즈
    row("K3", 0.70, "e"),  # 믹스
    row("K2", 0.65, "f"),  # 푸들(다른 크기 코드)
    row("K5", 0.60, "g"),  # 그 밖
]
ids = lambda rows: [r["desertionno"] for r in rows]

# ---- 정렬
ordered, counts = bp.prioritize_by_breed_groups(ROWS, ["G_POODLE", "G_MIXED", "G_MALTESE"], G)
check("그룹 순서대로: 푸들 → 믹스 → 말티즈 → 그 밖", ids(ordered) == ["c", "f", "b", "e", "d", "a", "g"], ids(ordered))
check("그룹별 행 수", counts == [2, 2, 1], counts)
check("행을 빼거나 늘리지 않는다", sorted(ids(ordered)) == sorted(ids(ROWS)) and len(ordered) == len(ROWS))
check("입력 목록을 바꾸지 않는다", ids(ROWS) == ["a", "b", "c", "d", "e", "f", "g"])

ordered, counts = bp.prioritize_by_breed_groups(ROWS, ["G_MALTESE"], G)
check("그룹 하나: 말티즈가 맨 앞, 나머지는 유사도순", ids(ordered) == ["d", "a", "b", "c", "e", "f", "g"], ids(ordered))

ordered, counts = bp.prioritize_by_breed_groups(ROWS, ["G_POODLE", "G_MIXED"], G)
check("그룹 안은 유사도 내림차순", [r["similarity"] for r in ordered[:4]] == [0.80, 0.65, 0.85, 0.70])
check("그 밖의 행은 맨 뒤에서 유사도순", ids(ordered)[4:] == ["a", "d", "g"], ids(ordered))

# ---- 그룹 없음 / 그룹이 모두 비어 있음
ordered, counts = bp.prioritize_by_breed_groups(ROWS, [], G)
check("그룹이 없으면 입력 그대로", ids(ordered) == ids(ROWS) and counts == [])
ordered, counts = bp.prioritize_by_breed_groups(ROWS, ["G_NOBODY", "G_ALSO_NOBODY"], G)
check("우선순위 그룹에 행이 하나도 없으면 입력 그대로(전체 유사도순)", ids(ordered) == ids(ROWS) and counts == [0, 0], (ids(ordered), counts))
ordered, counts = bp.prioritize_by_breed_groups(ROWS, ["G_NOBODY", "G_MALTESE"], G)
check("비어 있는 그룹은 건너뛴다", ids(ordered)[0] == "d" and counts == [0, 1])
ordered, counts = bp.prioritize_by_breed_groups([], ["G_POODLE"], G)
check("결과가 없으면 빈 목록", ordered == [] and counts == [0])

# ---- 같은 유사도·결측
tie_rows = [row("K1", 0.5, "t1"), row("K2", 0.5, "t2"), row("K3", 0.5, "t3")]
ordered, _ = bp.prioritize_by_breed_groups(tie_rows, ["G_MIXED", "G_POODLE"], G)
check("같은 유사도면 입력 순서를 지킨다", ids(ordered) == ["t3", "t1", "t2"], ids(ordered))
missing = [row("K1", None, "m1"), row("K1", 0.4, "m2"), {"desertionno": "m3", "similarity": 0.9}]
ordered, _ = bp.prioritize_by_breed_groups(missing, ["G_POODLE"], G)
check("유사도가 없는 행은 그룹 안에서 맨 뒤, kindcd가 없는 행은 그 밖", ids(ordered) == ["m2", "m1", "m3"], ids(ordered))

nan = float("nan")
odd = [row("K1", nan, "n1"), row("K1", 0.5, "n2"), row("K1", "abc", "n3"), row("K1", 0.9, "n4"), row("K1", float("inf"), "n5"), row("K1", "NaN", "n6")]
ordered, counts = bp.prioritize_by_breed_groups(odd, ["G_POODLE"], G)
check("NaN·무한대·숫자가 아닌 유사도는 예외 없이 그룹 안 맨 뒤(입력 순서), 정상 값은 내림차순",
      ids(ordered) == ["n4", "n2", "n1", "n3", "n5", "n6"] and counts == [6], (ids(ordered), counts))

# ---- 그룹 안 발견일 최근순 (2026-11-15 앞 recent_top행만, 2026-11-17부터 기본은 그룹 전체)
def drow(kindcd, similarity, rid, happendt):
    return {"kindcd": kindcd, "similarity": similarity, "desertionno": rid, "happendt": happendt}


import public_filters as pf  # noqa: E402

check("기본값은 None(그룹 전체, 2026-11-17)", bp.DEFAULT_RECENT_TOP is None and pf.DEFAULT_GROUP_RECENT_TOP is None,
      (bp.DEFAULT_RECENT_TOP, pf.DEFAULT_GROUP_RECENT_TOP))
check("위 시험 행(발견일 없음)은 기본값에서도 유사도순 그대로(옛 결과와 같다)",
      ids(bp.prioritize_by_breed_groups(ROWS, ["G_POODLE", "G_MIXED", "G_MALTESE"], G)[0])
      == ids(bp.prioritize_by_breed_groups(ROWS, ["G_POODLE", "G_MIXED", "G_MALTESE"], G, recent_top=0)[0])
      == ["c", "f", "b", "e", "d", "a", "g"])

# 믹스 그룹 5행(유사도순 m1..m5) + 그 밖 2행 + 푸들 2행. recent_top=3이면 믹스는 m1~m3만 날짜순.
DATED = [
    drow("K5", 0.99, "o1", "20260101"),  # 그 밖(가장 닮음, 오래됨)
    drow("K3", 0.95, "m1", "20261001"),
    drow("K3", 0.90, "m2", "20261110"),
    drow("K5", 0.88, "o2", "20261114"),  # 그 밖(최근) — 그 밖 행은 날짜와 관계없이 유사도순
    drow("K3", 0.85, "m3", "20261105"),
    drow("K3", 0.80, "m4", "20261115"),  # 4번째: 가장 최근이지만 앞 3행 밖이라 뒤에 남는다
    drow("K1", 0.75, "p1", "20250101"),
    drow("K3", 0.70, "m5", "20260505"),
    drow("K1", 0.65, "p2", "20261112"),
]
ordered, counts = bp.prioritize_by_breed_groups(DATED, ["G_MIXED", "G_POODLE"], G, recent_top=3)
check("앞 3행만 날짜순(m2→m3→m1), 4번째부터 유사도순(m4→m5): 가장 최근인 m4도 앞 3행 뒤",
      ids(ordered)[:5] == ["m2", "m3", "m1", "m4", "m5"], ids(ordered))
check("두 번째 그룹(2행 ≤ 3)은 전부 날짜순", ids(ordered)[5:7] == ["p2", "p1"], ids(ordered))
check("그 밖의 행은 유사도순(날짜 무시)", ids(ordered)[7:] == ["o1", "o2"], ids(ordered))
check("날짜 정렬 뒤에도 개수 그대로", counts == [5, 2], counts)
check("행을 빼거나 늘리지 않는다(날짜 정렬)", sorted(ids(ordered)) == sorted(ids(DATED)) and len(ordered) == len(DATED))
check("입력 목록과 행 사전을 바꾸지 않는다", ids(DATED)[:3] == ["o1", "m1", "m2"] and all(set(r) == {"kindcd", "similarity", "desertionno", "happendt"} for r in DATED))

old, old_counts = bp.prioritize_by_breed_groups(DATED, ["G_MIXED", "G_POODLE"], G, recent_top=0)
check("recent_top=0이면 옛 동작(그룹 안 유사도순만)", ids(old) == ["m1", "m2", "m3", "m4", "m5", "p1", "p2", "o1", "o2"] and old_counts == [5, 2], ids(old))
WHOLE = ["m4", "m2", "m3", "m1", "m5", "p2", "p1", "o1", "o2"]
ordered, counts = bp.prioritize_by_breed_groups(DATED, ["G_MIXED", "G_POODLE"], G)
check("기본값(None)이면 그룹 전체가 날짜순, 그 밖은 유사도순", ids(ordered) == WHOLE and counts == [5, 2], ids(ordered))
ordered, _ = bp.prioritize_by_breed_groups(DATED, ["G_MIXED", "G_POODLE"], G, recent_top=None)
check("recent_top=None을 직접 넘겨도 그룹 전체가 날짜순", ids(ordered) == WHOLE, ids(ordered))
ordered, _ = bp.prioritize_by_breed_groups(DATED, ["G_MIXED", "G_POODLE"], G, recent_top=100)
check("recent_top=100: 그룹 행이 100보다 적으면 전체와 같다", ids(ordered) == WHOLE, ids(ordered))
ordered, _ = bp.prioritize_by_breed_groups(DATED, ["G_MIXED"], G, recent_top=1)
check("recent_top=1이면 순서가 옛 동작과 같다(1행 정렬은 그대로)", ids(ordered) == ids(bp.prioritize_by_breed_groups(DATED, ["G_MIXED"], G, recent_top=0)[0]))

# 입력이 유사도순이 아니어도 '앞 N행'은 유사도로 고른다
shuffled = list(reversed(DATED))
ordered, _ = bp.prioritize_by_breed_groups(shuffled, ["G_MIXED"], G, recent_top=3)
check("입력이 뒤섞여도 앞 3행은 유사도로 고른다(m1~m3)", ids(ordered)[:5] == ["m2", "m3", "m1", "m4", "m5"], ids(ordered))

# 그룹 없음은 recent_top과 관계없이 입력 그대로
ordered, counts = bp.prioritize_by_breed_groups(shuffled, [], G, recent_top=3)
check("그룹 없음: 날짜가 있어도 입력 순서 그대로", ids(ordered) == ids(shuffled) and counts == [])
ordered, counts = bp.prioritize_by_breed_groups(DATED, ["G_NOBODY"], G, recent_top=3)
check("그룹에 행이 없으면 그 밖 행만 유사도순(날짜 무시)", ids(ordered) == ids(DATED) and counts == [0], ids(ordered))

# 같은 날짜·잘못된 날짜
TIES = [
    drow("K3", 0.9, "s1", "20261101"),
    drow("K3", 0.8, "s2", "20261110"),
    drow("K3", 0.7, "s3", "20261101"),
    drow("K3", 0.6, "s4", "20261110"),
]
ordered, _ = bp.prioritize_by_breed_groups(TIES, ["G_MIXED"], G)
check("같은 날짜끼리는 유사도순", ids(ordered) == ["s2", "s4", "s1", "s3"], ids(ordered))
BAD = [
    drow("K3", 0.99, "v1", None),
    drow("K3", 0.98, "v2", "2026-11-14"),
    drow("K3", 0.97, "v3", "20261131"),      # 없는 날짜
    drow("K3", 0.96, "v4", "20250101"),
    drow("K3", 0.95, "v5", 20261115),        # 숫자형
    drow("K3", 0.94, "v6", ""),
    drow("K3", 0.93, "v7", "２０２６１１１５"),  # 전각 숫자
    drow("K3", 0.92, "v8", " 20261113 "),    # 앞뒤 공백은 지우고 읽는다
    drow("K3", 0.91, "v9", "2026111"),
    {"kindcd": "K3", "similarity": 0.90, "desertionno": "v10"},  # 칸 없음
]
ordered, counts = bp.prioritize_by_breed_groups(BAD, ["G_MIXED"], G)
check("잘못된·없는 날짜는 날짜 있는 행 뒤에 유사도순, 예외 없음",
      ids(ordered) == ["v8", "v4", "v1", "v2", "v3", "v5", "v6", "v7", "v9", "v10"] and counts == [10], ids(ordered))
check("발견일 읽기", bp.found_date_ordinal("20261115") == __import__("datetime").date(2026, 11, 15).toordinal()
      and bp.found_date_ordinal("20240229") is not None and bp.found_date_ordinal("20250229") is None
      and bp.found_date_ordinal("00000101") is None and bp.found_date_ordinal(None) is None)

# 날짜 정렬 대상은 앞 N행: 날짜 없는 행이 앞 N행 안에 있으면 그 안의 맨 뒤, N행 밖의 날짜 있는 행보다는 앞
MIX = [drow("K3", 0.9, "q1", None), drow("K3", 0.8, "q2", "20260101"), drow("K3", 0.7, "q3", "20261115")]
ordered, _ = bp.prioritize_by_breed_groups(MIX, ["G_MIXED"], G, recent_top=2)
check("앞 N행 안의 날짜 없는 행은 N행 끝, N행 밖의 최근 행보다 앞", ids(ordered) == ["q2", "q1", "q3"], ids(ordered))
ordered, _ = bp.prioritize_by_breed_groups(MIX, ["G_MIXED"], G)
check("그룹 전체(기본): 날짜 없는 행은 그룹 끝", ids(ordered) == ["q3", "q2", "q1"], ids(ordered))

# NaN 유사도와 날짜: 유사도 결측 행은 앞 N행을 고를 때 맨 뒤
NANROWS = [drow("K3", float("nan"), "z1", "20261115"), drow("K3", 0.5, "z2", "20260101"), drow("K3", 0.4, "z3", "20260601")]
ordered, _ = bp.prioritize_by_breed_groups(NANROWS, ["G_MIXED"], G, recent_top=2)
check("유사도 NaN 행은 앞 N행 선택에서 맨 뒤라 날짜가 최근이어도 뒤", ids(ordered) == ["z3", "z2", "z1"], ids(ordered))
ordered, _ = bp.prioritize_by_breed_groups(NANROWS, ["G_MIXED"], G)
check("그룹 전체(기본): 유사도 NaN 행도 날짜가 가장 최근이면 맨 앞", ids(ordered) == ["z1", "z3", "z2"], ids(ordered))

# 그룹이 100행보다 클 때: 기본(None)은 그룹 전체, 100을 직접 주면 옛 동작(유사도 앞 100행만)
# 믹스 150행(유사도순 b000..b149), 날짜는 행마다 다르고 121번째(b120)가 가장 최근, 같은 날짜도 섞는다. 그 밖 2행.
BIG = [drow("K3", 1 - i / 1000, f"b{i:03d}", "20261231" if i == 120 else f"2026{1 + (i * 5) % 12:02d}{1 + (i * 7) % 28:02d}")
       for i in range(150)]
BIG += [drow("K5", 0.999, "o_big1", "20261231"), drow("K5", 0.0001, "o_big2", "20200101")]
by_date = lambda rows: [r["desertionno"] for r in sorted(rows, key=lambda r: r["happendt"], reverse=True)]  # 안정 정렬
mixed_big = [r for r in BIG if r["kindcd"] == "K3"]
ordered, counts = bp.prioritize_by_breed_groups(BIG, ["G_MIXED"], G)
check("150행 그룹, 기본: 그룹 전체가 날짜순(같은 날은 유사도순), 그 밖은 유사도순 뒤",
      ids(ordered) == by_date(mixed_big) + ["o_big1", "o_big2"] and counts == [150], ids(ordered)[:3])
check("150행 그룹, 기본: 유사도 121번째인 가장 최근 행이 맨 앞", ids(ordered)[0] == "b120", ids(ordered)[:3])
ordered, counts = bp.prioritize_by_breed_groups(BIG, ["G_MIXED"], G, recent_top=100)
check("150행 그룹, recent_top=100: 앞 100행만 날짜순, 101번째부터 유사도순(옛 동작)",
      ids(ordered) == by_date(mixed_big[:100]) + ids(mixed_big[100:]) + ["o_big1", "o_big2"] and counts == [150], ids(ordered)[:3])
check("150행 그룹, recent_top=100: 가장 최근 b120은 101번째 자리부터 유사도순(121번째 자리)", ids(ordered).index("b120") == 120)
ordered, _ = bp.prioritize_by_breed_groups(BIG, ["G_MIXED"], G, recent_top=0)
check("150행 그룹, recent_top=0: 끔(그룹 안 유사도순)", ids(ordered) == ids(mixed_big) + ["o_big1", "o_big2"])
ordered, _ = bp.prioritize_by_breed_groups(BIG, [], G)
check("150행, 그룹 없음: 기본값이어도 입력 순서 그대로", ids(ordered) == ids(BIG))

for bad_top in (-1, 1.5, "3", True, False, "", []):
    try:
        bp.prioritize_by_breed_groups(DATED, ["G_MIXED"], G, recent_top=bad_top)
        check(f"recent_top={bad_top!r} 거부", False)
    except ValueError:
        check(f"recent_top={bad_top!r} 거부", True)
try:
    bp.prioritize_by_breed_groups(DATED, ["G_MIXED"], G, recent_top=None)
    check("recent_top=None 허용(그룹 전체)", True)
except ValueError as error:
    check("recent_top=None 허용(그룹 전체)", False, str(error))

# 설정 읽기(public_filters.read_group_recent_top)
RT = "PUBLIC_SEARCH_GROUP_RECENT_TOP"
check("설정: 키 없음·빈 값·공백 → None(그룹 전체, 2026-11-17)", pf.read_group_recent_top({}) is None
      and pf.read_group_recent_top({RT: ""}) is None and pf.read_group_recent_top({RT: "  "}) is None)
check("설정: 0 → 0(끔), '000' → 0, ' 5 ' → 5, 100 → 100(옛 동작), 1 → 1, 10000 허용",
      pf.read_group_recent_top({RT: "0"}) == 0 and pf.read_group_recent_top({RT: "000"}) == 0
      and pf.read_group_recent_top({RT: " 5 "}) == 5 and pf.read_group_recent_top({RT: "100"}) == 100
      and pf.read_group_recent_top({RT: "1"}) == 1 and pf.read_group_recent_top({RT: "10000"}) == 10000)
for bad in ("abc", "-1", "1.5", "10001", "1_000", "１００", "+5", "None", "all"):
    try:
        pf.read_group_recent_top({RT: bad})
        check(f"설정 오류: {bad!r}", False)
    except pf.FilterConfigError:
        check(f"설정 오류: {bad!r}", True)

# ---- 요청 해석
pg = lambda codes, animal=None: bp.priority_groups_from_request(codes, animal, TABLES)
check("None·빈 목록은 그룹 없음", pg(None) == [] and pg([]) == [])
check("선택 → AI 후보 순서", pg(["MALTESE", "MIXED", "POODLE_TOY"], "개") == ["G_MALTESE", "G_MIXED", "G_POODLE"])
check("같은 묶음은 한 번만(푸들 크기 변종)", pg(["POODLE_TOY", "POODLE_STD", "MIXED"], "개") == ["G_POODLE", "G_MIXED"])
check("앞에서 3개 묶음까지", pg(["MALTESE", "MIXED", "POODLE_TOY", "OTHER"], "개") == ["G_MALTESE", "G_MIXED", "G_POODLE"])
check("영문 축종 이름도 받는다", pg(["MIXED"], "dog") == ["G_MIXED"])
check("animal_type이 없으면 첫 코드의 축종으로 정한다", pg(["CAT_X"]) == ["G_CAT"])
check("animal_type이 빈 문자열이어도 같다", pg(["MIXED"], "") == ["G_MIXED"])

for name, args in {
    "목록이 아님": ("MIXED", "개"),
    "9개": (["MIXED"] * 9, "개"),
    "문자열이 아닌 값": ([1], "개"),
    "빈 문자열 코드": ([""], "개"),
    "모르는 코드": (["NO_SUCH_CODE"], "개"),
    "다른 축종의 코드": (["CAT_X"], "개"),
    "고양이 검색에 개 코드": (["MIXED"], "고양이"),
    "모르는 축종 이름": (["MIXED"], "새"),
    "축종이 목록": (["MIXED"], ["개"]),
    "축종이 사전": (["MIXED"], {"a": 1}),
    "축종이 숫자": (["MIXED"], 7),
    "섞인 축종": (["MIXED", "CAT_X"], None),
}.items():
    message = raises(pg, *args)
    check(f"400 대상: {name}", message is not None, "예외가 나지 않음")
check("8개까지는 허용", pg(["MIXED"] * 8, "개") == ["G_MIXED"])

# ---- 실제 카탈로그
real = bp.get_group_tables()
import prompt_catalog as pc  # noqa: E402

catalog = pc.load_json(pc.BREED_CATALOG_PATH)
check("카탈로그의 모든 entry가 kindcd로 묶음에 연결된다(source_code가 겹치지 않는다)",
      len(real.group_by_kindcd) == len(catalog["entries"])
      and all(real.group_by_kindcd[e["source_code"]] == e["normalized_breed_group_code"] and e["normalized_breed_group_code"] for e in catalog["entries"]))
check("카탈로그의 모든 품종 코드가 묶음과 축종에 연결된다",
      {e["normalized_breed_code"] for e in catalog["entries"]} == set(real.group_by_breed_code) == set(real.animal_type_by_breed_code))
check("믹스견 코드가 믹스견 묶음", real.group_by_breed_code.get("DOG_MIXED") == "DOG_MIXED")
poodle_codes = [c for c in real.group_by_breed_code if c.startswith("DOG_POODLE")]
check("푸들 품종 코드가 여러 개이고 한 묶음으로 모인다", len(poodle_codes) >= 2 and len({real.group_by_breed_code[c] for c in poodle_codes}) == 1, poodle_codes)
check("개 코드는 개, 고양이 코드는 고양이", real.animal_type_by_breed_code["DOG_MIXED"] == "dog" and real.animal_type_by_breed_code["CAT_MIXED"] == "cat")
check("실제 카탈로그로 요청 해석: 선택 → 후보, 같은 푸들 묶음은 한 번",
      bp.priority_groups_from_request(["DOG_MIXED", poodle_codes[0], poodle_codes[1]], "개", real) == ["DOG_MIXED", real.group_by_breed_code[poodle_codes[0]]])

print(f"\n결과: {'모두 통과' if not failures else 'FAIL ' + str(failures)}")
sys.exit(1 if failures else 0)
