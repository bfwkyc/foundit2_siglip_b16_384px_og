"""/api/search_public_animals의 품종 우선순위 라우트 시험 (Flask 테스트 클라이언트).

검색 함수를 가짜 행으로 바꿔서 DB·모델·네트워크를 부르지 않는다. 다만 app을 불러오려면 backend/.env가 있어야 한다.
실행: cd clip-app/backend && .venv/bin/python test_search_priority_route.py   (실패가 있으면 종료 코드 1)
"""
import json
import sys

import app as backend
import prompt_catalog as pc

catalog = pc.load_json(pc.BREED_CATALOG_PATH)
by_group = {}
for entry in catalog["entries"]:
    by_group.setdefault(entry["normalized_breed_group_code"], []).append(entry["source_code"])
kind = lambda group: by_group[group][0]
poodle_codes = sorted({e["normalized_breed_code"] for e in catalog["entries"] if e["normalized_breed_code"].startswith("DOG_POODLE")})

# 가짜 검색 결과(유사도 내림차순): 시츄, 믹스, 푸들, 믹스, 말티즈, 말티즈
FAKE_ROWS = [
    {"desertionno": "r1", "kindcd": kind("DOG_SHIH_TZU"), "similarity": 0.95, "upkindnm": "개"},
    {"desertionno": "r2", "kindcd": kind("DOG_MIXED"), "similarity": 0.90, "upkindnm": "개"},
    {"desertionno": "r3", "kindcd": kind("DOG_POODLE"), "similarity": 0.85, "upkindnm": "개"},
    {"desertionno": "r4", "kindcd": kind("DOG_MIXED"), "similarity": 0.80, "upkindnm": "개"},
    {"desertionno": "r5", "kindcd": kind("DOG_MALTESE"), "similarity": 0.70, "upkindnm": "개"},
    {"desertionno": "r6", "kindcd": kind("DOG_MALTESE"), "similarity": 0.60, "upkindnm": "개"},
]
calls = []
rows_to_return = FAKE_ROWS


def fake_search(**kwargs):
    calls.append(kwargs)
    rows = [dict(r) for r in rows_to_return]
    return rows, {"match_count": kwargs["match_count"], "results_count": len(rows)}


backend.clip_service.search_public_api_by_embedding_siglip2 = fake_search
client = backend.app.test_client()
EMB = [0.01] * 1152
failures = []


def check(name, condition, detail=""):
    print(("PASS " if condition else "FAIL ") + name + (f"  — {detail}" if detail and not condition else ""))
    if not condition:
        failures.append(name)


def post(payload):
    calls.clear()
    response = client.post("/api/search_public_animals", json=payload)
    return response.status_code, response.get_json(silent=True)


ids = lambda body: [row["desertionno"] for row in body["results"]]
ORIGINAL = ["r1", "r2", "r3", "r4", "r5", "r6"]

# 1. breed_codes가 없으면 지금과 같다(옛 호출과 호환)
code, body = post({"embedding": EMB, "animal_type": "개", "match_count": 50})
check("breed_codes 없음: 200, 입력 순서 그대로", code == 200 and ids(body) == ORIGINAL, (code, body))
check("breed_codes 없음: 클라이언트 match_count를 그대로 쓴다", calls[0]["match_count"] == 50, calls[0]["match_count"])
check("breed_codes 없음: query_info 표시", body["query_info"]["breed_priority_applied"] is False and body["query_info"]["breed_priority_counts"] == [])
code, body = post({"embedding": EMB, "animal_type": "개", "breed_codes": []})
check("빈 목록: 우선순위 없음", code == 200 and ids(body) == ORIGINAL and body["query_info"]["breed_priority_applied"] is False)
code, body = post({"embedding": EMB, "animal_type": "개", "breed_codes": None})
check("null: 우선순위 없음", code == 200 and ids(body) == ORIGINAL)

# 2. 우선순위: 말티즈 → 믹스 → 푸들
code, body = post({"embedding": EMB, "animal_type": "개", "match_count": 20, "breed_codes": ["DOG_MALTESE", "DOG_MIXED", poodle_codes[0]]})
check("우선순위: 200", code == 200, (code, body))
check("우선순위: 말티즈 → 믹스 → 푸들 → 그 밖, 그룹 안 유사도순", ids(body) == ["r5", "r6", "r2", "r4", "r3", "r1"], ids(body))
check("우선순위: 행을 빼거나 늘리지 않는다", sorted(ids(body)) == ORIGINAL)
check("우선순위: 검색 함수에 match_count 10000을 쓴다(클라이언트 20은 무시)", calls[0]["match_count"] == backend.PUBLIC_SEARCH_MAX_MATCH_COUNT == 10000, calls[0]["match_count"])
check("우선순위: query_info 표시", body["query_info"]["breed_priority_applied"] is True and body["query_info"]["breed_priority_counts"] == [2, 2, 1], body["query_info"])
text = json.dumps(body["query_info"], ensure_ascii=False)
check("query_info에 묶음 이름·점수가 없다", "DOG_" not in text and "score" not in text.lower() and "group" not in text.lower(), text)

# 3. 우선순위 그룹에 행이 하나도 없으면 전체 유사도순 그대로
dog_groups_in_rows = {"DOG_SHIH_TZU", "DOG_MIXED", "DOG_POODLE", "DOG_MALTESE"}
free_code = next(e["normalized_breed_code"] for e in catalog["entries"] if e["animal_type"] == "dog" and e["normalized_breed_group_code"] not in dog_groups_in_rows)
code, body = post({"embedding": EMB, "animal_type": "개", "breed_codes": [free_code]})
check("그룹 구성원이 없으면 전체 유사도순 그대로, 개수 0", code == 200 and ids(body) == ORIGINAL and body["query_info"]["breed_priority_counts"] == [0], (ids(body), body["query_info"]))

# 4. 400
cases = {
    "목록이 아님": {"embedding": EMB, "animal_type": "개", "breed_codes": "DOG_MIXED"},
    "9개": {"embedding": EMB, "animal_type": "개", "breed_codes": ["DOG_MIXED"] * 9},
    "문자열이 아닌 값": {"embedding": EMB, "animal_type": "개", "breed_codes": [1]},
    "모르는 코드": {"embedding": EMB, "animal_type": "개", "breed_codes": ["NO_SUCH"]},
    "고양이 검색에 개 코드": {"embedding": EMB, "animal_type": "고양이", "breed_codes": ["DOG_MIXED"]},
    "모르는 축종 이름": {"embedding": EMB, "animal_type": "새", "breed_codes": ["DOG_MIXED"]},
    "숫자 0": {"embedding": EMB, "animal_type": "개", "breed_codes": 0},
    "축종이 목록(500이 아니라 400)": {"embedding": EMB, "animal_type": ["개"], "breed_codes": ["DOG_MIXED"]},
    "축종이 사전": {"embedding": EMB, "animal_type": {"a": 1}, "breed_codes": ["DOG_MIXED"]},
}
for name, payload in cases.items():
    code, body = post(payload)
    check(f"400: {name}", code == 400 and not calls and isinstance(body, dict) and "error" in body, (code, body, len(calls)))

# 5. 기존 검증은 그대로
code, _ = post({"embedding": [0.1] * 10, "animal_type": "개", "breed_codes": ["DOG_MIXED"]})
check("임베딩 차원이 틀리면 여전히 400", code == 400)

# 6. 고양이 검색
code, body = post({"embedding": EMB, "animal_type": "고양이", "breed_codes": ["CAT_MIXED"]})
check("고양이 검색 + 고양이 품종 코드: 200", code == 200 and body["query_info"]["breed_priority_applied"] is True, (code, body))

# 7. 결과가 1,000행을 넘어도(쪽 단위로 받은 뒤) 우선순위 정렬이 행을 잃지 않는다
rows_to_return = [{"desertionno": f"x{i:05d}", "kindcd": kind("DOG_MALTESE") if i % 3 == 0 else kind("DOG_MIXED"), "similarity": 1 - i / 10000, "upkindnm": "개"}
                  for i in range(1200)]
code, body = post({"embedding": EMB, "animal_type": "개", "breed_codes": ["DOG_MALTESE"]})
maltese_expected = sum(1 for i in range(1200) if i % 3 == 0)
check("1200행도 행을 잃지 않고 말티즈가 앞에 온다",
      code == 200 and len(body["results"]) == 1200 and len({r["desertionno"] for r in body["results"]}) == 1200
      and body["query_info"]["breed_priority_counts"] == [maltese_expected]
      and all(r["kindcd"] == kind("DOG_MALTESE") for r in body["results"][:maltese_expected]),
      body["query_info"])
rows_to_return = FAKE_ROWS

# 8. 종료된 동물·공고 기간이 지난 동물 거르기 (2026-11-07)
import os

FILTER_ROWS = [
    {"desertionno": "f1", "kindcd": kind("DOG_MIXED"), "similarity": 0.95, "upkindnm": "개", "processstate": "보호중", "noticeedt": "99991231"},       # 남음
    {"desertionno": "f2", "kindcd": kind("DOG_MIXED"), "similarity": 0.90, "upkindnm": "개", "processstate": "종료(반환)", "noticeedt": "99991231"},    # 종료
    {"desertionno": "f3", "kindcd": kind("DOG_MIXED"), "similarity": 0.85, "upkindnm": "개", "processstate": "보호중", "noticeedt": "20200101"},       # 기간 지남
    {"desertionno": "f4", "kindcd": kind("DOG_MIXED"), "similarity": 0.80, "upkindnm": "개", "processstate": "종료(자연사)", "noticeedt": "20200101"},  # 종료 + 기간 지남
    {"desertionno": "f5", "kindcd": kind("DOG_MALTESE"), "similarity": 0.70, "upkindnm": "개", "processstate": "보호중", "noticeedt": None},          # 값 없음 → 남음
    {"desertionno": "f6", "kindcd": kind("DOG_MALTESE"), "similarity": 0.60, "upkindnm": "개", "processstate": None, "noticeedt": "bad"},            # 남음
]
rows_to_return = FILTER_ROWS
for name in ("PUBLIC_SEARCH_HIDE_ENDED", "PUBLIC_SEARCH_HIDE_NOTICE_ENDED"):
    os.environ.pop(name, None)
try:
    code, body = post({"embedding": EMB, "animal_type": "개"})
    info = body["query_info"]
    check("거르기 기본값: 종료·기간 지난 행이 빠지고 값이 없는 행은 남는다", code == 200 and ids(body) == ["f1", "f5", "f6"], ids(body))
    check("거르기 기본값: query_info 개수", info["results_count"] == 3 and info["results_count_before_filter"] == 6
          and info["hidden_ended"] == 2 and info["hidden_notice_ended"] == 1, info)
    check("거르기 기본값: 행 내용은 그대로", body["results"][0] == FILTER_ROWS[0])

    code, body = post({"embedding": EMB, "animal_type": "개", "breed_codes": ["DOG_MALTESE"]})
    check("거른 뒤 품종 우선순위 정렬(말티즈 먼저)과 묶음 개수", code == 200 and ids(body) == ["f5", "f6", "f1"]
          and body["query_info"]["breed_priority_counts"] == [2], (ids(body), body["query_info"]))

    os.environ["PUBLIC_SEARCH_HIDE_NOTICE_ENDED"] = "0"
    code, body = post({"embedding": EMB, "animal_type": "개"})
    check("공고 기간 기준만 끄면 종료만 빠진다", ids(body) == ["f1", "f3", "f5", "f6"]
          and body["query_info"]["hidden_ended"] == 2 and body["query_info"]["hidden_notice_ended"] == 0, (ids(body), body["query_info"]))

    os.environ["PUBLIC_SEARCH_HIDE_ENDED"] = "off"
    code, body = post({"embedding": EMB, "animal_type": "개"})
    check("둘 다 끄면 그대로(순서도)", ids(body) == [r["desertionno"] for r in FILTER_ROWS]
          and body["query_info"]["results_count"] == 6 and body["query_info"]["hidden_ended"] == 0
          and body["query_info"]["hidden_notice_ended"] == 0, (ids(body), body["query_info"]))
finally:
    for name in ("PUBLIC_SEARCH_HIDE_ENDED", "PUBLIC_SEARCH_HIDE_NOTICE_ENDED"):
        os.environ.pop(name, None)
rows_to_return = FAKE_ROWS

# 기존 가짜 행(처리 상태·공고일 칸 없음)은 기본값에서도 하나도 빠지지 않는다
code, body = post({"embedding": EMB, "animal_type": "개"})
check("칸이 없는 행은 거르지 않는다(기존 동작 유지)", ids(body) == ORIGINAL and body["query_info"]["hidden_ended"] == 0
      and body["query_info"]["hidden_notice_ended"] == 0 and body["query_info"]["results_count_before_filter"] == 6, body["query_info"])

print(f"\n결과: {'모두 통과' if not failures else 'FAIL ' + str(failures)}")
sys.exit(1 if failures else 0)
