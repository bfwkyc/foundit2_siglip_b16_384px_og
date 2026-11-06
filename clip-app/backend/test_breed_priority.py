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
