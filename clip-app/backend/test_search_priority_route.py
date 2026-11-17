"""/api/search_public_animals의 품종 우선순위 라우트 시험 (Flask 테스트 클라이언트).

검색 함수를 가짜 행으로 바꿔서 DB·모델·네트워크를 부르지 않는다. 다만 app을 불러오려면 backend/.env가 있어야 한다.
실행: cd clip-app/backend && .venv/bin/python test_search_priority_route.py   (실패가 있으면 종료 코드 1)
"""
import json
import os
import sys

import app as backend
import prompt_catalog as pc

# 그룹 안 최근 발견순 행 수(2026-11-15). .env에 값이 있어도 이 시험은 기본값(2026-11-17부터 None = 그룹 전체)에서 시작한다.
RECENT_ENV = "PUBLIC_SEARCH_GROUP_RECENT_TOP"
os.environ.pop(RECENT_ENV, None)
# 더 불러오기 결과 기억(2026-11-18)도 기본값(600초, 10개)에서 시작하고 기억을 비운다.
CACHE_TTL_ENV = "PUBLIC_SEARCH_RESULT_CACHE_TTL_SECONDS"
CACHE_MAX_ENV = "PUBLIC_SEARCH_RESULT_CACHE_MAX_ENTRIES"
os.environ.pop(CACHE_TTL_ENV, None)
os.environ.pop(CACHE_MAX_ENV, None)
backend.reset_public_search_result_cache()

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
# "emulate": 가짜 DB가 or_filters를 PostgREST처럼 적용한다. "ignore": 조건을 무시하고 다 돌려준다(안전장치 시험용).
db_mode = "emulate"
ENDED_GROUP = "processstate.is.null,processstate.not.like.종료*"
NOTICE_GROUP_PREFIX = "noticeedt.is.null,noticeedt.gte."
HIDDEN_GROUP = 'processstate.is.null,processstate.not.in.("종료(반환)")'  # 2026-11-15 기본 조건(값은 큰따옴표)
HIDDEN_GROUP_PREFIX = "processstate.is.null,processstate.not.in.("


def quoted_values(group):
    """`...not.in.("a","b")`의 값 목록. 값마다 큰따옴표가 없으면 실패한다(PostgREST는 따옴표 없는 괄호 값을 오류 없이 무시한다)."""
    parts = group[len(HIDDEN_GROUP_PREFIX):-1].split(",")
    if not group.endswith(")") or not all(len(p) >= 2 and p[0] == p[-1] == '"' for p in parts):
        raise AssertionError("따옴표 없는 not.in 값: " + group)
    return [p[1:-1] for p in parts]


def emulate_db_filter(rows, or_filters):
    """PostgREST가 조건을 해석하는 방식을 흉내 낸다: NULL이면 남김, 아니면 문자열 그대로(공백을 지우지 않고) 비교."""
    kept = []
    for row in rows:
        keep = True
        for group in or_filters or []:
            if group.startswith(HIDDEN_GROUP_PREFIX):
                value = row.get("processstate")
                keep = keep and (value is None or str(value) not in quoted_values(group))
            elif group == ENDED_GROUP:
                value = row.get("processstate")
                keep = keep and (value is None or not str(value).startswith("종료"))
            elif group.startswith(NOTICE_GROUP_PREFIX):
                today = group[len(NOTICE_GROUP_PREFIX):]
                value = row.get("noticeedt")
                keep = keep and (value is None or str(value) >= today)
            else:
                raise AssertionError("모르는 조건: " + group)
        if keep:
            kept.append(row)
    return kept


def fake_search(**kwargs):
    calls.append(kwargs)
    rows = [dict(r) for r in rows_to_return]
    if db_mode == "emulate":
        rows = emulate_db_filter(rows, kwargs.get("or_filters"))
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
check("처리 상태 칸이 없는 행도 public_status가 붙는다(unknown), 다른 칸은 그대로",
      all(row.get("public_status") == "unknown" for row in body["results"])
      and [{k: v for k, v in row.items() if k != "public_status"} for row in body["results"]] == FAKE_ROWS, body["results"][:1])

# 1-1. match_count 상한(2026-11-18 독립 검토): 결과 기억이 행을 10분 들고 있으므로 요청 값이 메모리를 정하지 못하게 자른다.
code, body = post({"embedding": EMB, "animal_type": "개", "match_count": 100000000})
check("match_count가 상한보다 크면 10000으로 자른다", code == 200 and calls[0]["match_count"] == backend.PUBLIC_SEARCH_MAX_MATCH_COUNT == 10000,
      (code, calls[0]["match_count"] if calls else None))
for bad_count in (0, -5, True, 1.5, "50", None, [10]):
    code, body = post({"embedding": EMB, "animal_type": "개", "match_count": bad_count})
    check(f"match_count={bad_count!r} → 400, 검색 안 함", code == 400 and not calls, (code, body))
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
check("우선순위: 정렬 뒤에도 행마다 public_status", all("public_status" in row for row in body["results"]))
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
#    (보낼 행 수를 2000으로 올려 전체를 받아 본다. 기본 1000행 자르기는 7-1에서 본다.)
import os

MAX_ENV = "PUBLIC_SEARCH_MAX_RESULTS"
os.environ.pop(MAX_ENV, None)  # .env에 값이 있어도 이 시험은 기본값에서 시작한다
BIG_ROWS = [{"desertionno": f"x{i:05d}", "kindcd": kind("DOG_MALTESE") if i % 3 == 0 else kind("DOG_MIXED"), "similarity": 1 - i / 10000, "upkindnm": "개"}
            for i in range(1200)]
BIG_IDS = [r["desertionno"] for r in BIG_ROWS]
rows_to_return = BIG_ROWS
maltese_expected = sum(1 for i in range(1200) if i % 3 == 0)
try:
    os.environ[MAX_ENV] = "2000"
    code, body = post({"embedding": EMB, "animal_type": "개", "breed_codes": ["DOG_MALTESE"]})
    check("1200행도 행을 잃지 않고 말티즈가 앞에 온다(보낼 행 수 2000)",
          code == 200 and len(body["results"]) == 1200 and len({r["desertionno"] for r in body["results"]}) == 1200
          and body["query_info"]["breed_priority_counts"] == [maltese_expected]
          and all(r["kindcd"] == kind("DOG_MALTESE") for r in body["results"][:maltese_expected]),
          body["query_info"])
    check("보낼 행 수보다 적으면 자르지 않는다: 전체 = 보낸 개수, results_truncated 거짓",
          body["query_info"]["results_count"] == 1200 and body["query_info"]["returned_count"] == 1200
          and body["query_info"]["results_truncated"] is False, body["query_info"])

    # 7-1. 기본값(1000): 우선순위 정렬과 상태 코드를 붙인 뒤 앞 1000행만 보낸다(기획 5절 (c), 2026-11-15)
    os.environ.pop(MAX_ENV, None)
    code, body = post({"embedding": EMB, "animal_type": "개", "breed_codes": ["DOG_MALTESE"]})
    info = body["query_info"]
    sent = ids(body)
    expected_order = [r["desertionno"] for r in BIG_ROWS if r["kindcd"] == kind("DOG_MALTESE")] + \
                     [r["desertionno"] for r in BIG_ROWS if r["kindcd"] != kind("DOG_MALTESE")]
    check("기본값: 1200행 중 앞 1000행만 보낸다", code == 200 and len(sent) == 1000 and sent == expected_order[:1000], (code, len(sent)))
    check("기본값: results_count는 자르기 전 전체(1200), returned_count 1000, results_truncated 참",
          info["results_count"] == 1200 and info["returned_count"] == 1000 and info["results_truncated"] is True, info)
    check("기본값: 품종 묶음 개수는 전체 목록 기준", info["breed_priority_counts"] == [maltese_expected], info)
    beyond = [f"x{i:05d}" for i in range(1000, 1200) if i % 3 == 0]  # 유사도로는 1000등 밖인 말티즈 행
    check("유사도 1000등 밖의 말티즈 행도 우선순위 덕분에 보낸 1000행 안에 있다",
          beyond and all(x in sent for x in beyond) and sent.index(beyond[-1]) < maltese_expected, beyond[:3])
    check("자른 뒤에도 보낸 행마다 public_status", all("public_status" in row for row in body["results"]))
    check("query_info 새 키는 returned_count·results_truncated뿐(묶음 이름·점수 없음)",
          "DOG_" not in json.dumps(info, ensure_ascii=False) and "score" not in json.dumps(info).lower(), info)

    code, body = post({"embedding": EMB, "animal_type": "개"})
    check("우선순위 없이도 유사도 앞 1000행만, 전체 1200",
          code == 200 and ids(body) == BIG_IDS[:1000] and body["query_info"]["results_count"] == 1200
          and body["query_info"]["returned_count"] == 1000 and body["query_info"]["results_truncated"] is True,
          body["query_info"])

    for label, value in (("빈 값", ""), ("공백", "  "), ("0", "0")):
        os.environ[MAX_ENV] = value
        code, body = post({"embedding": EMB, "animal_type": "개"})
        check(f"{label} → 기본 1000", code == 200 and len(body["results"]) == 1000 and body["query_info"]["returned_count"] == 1000,
              (code, body.get("query_info") if isinstance(body, dict) else body))

    os.environ[MAX_ENV] = " 5 "
    code, body = post({"embedding": EMB, "animal_type": "개"})
    check("보낼 행 수 5: 앞 5행, 전체 1200", code == 200 and ids(body) == BIG_IDS[:5] and body["query_info"]["results_count"] == 1200
          and body["query_info"]["returned_count"] == 5 and body["query_info"]["results_truncated"] is True, body["query_info"])
    os.environ[MAX_ENV] = "1200"
    code, body = post({"embedding": EMB, "animal_type": "개"})
    check("행 수와 보낼 행 수가 같으면 자르지 않음", code == 200 and len(body["results"]) == 1200
          and body["query_info"]["results_truncated"] is False, body["query_info"])

    for label, value in (("숫자 아님", "abc"), ("음수", "-1"), ("소수", "1.5"), ("상한 초과", "100001"), ("밑줄", "1_000"),
                         ("전각 숫자", "１０００")):
        os.environ[MAX_ENV] = value
        code, body = post({"embedding": EMB, "animal_type": "개"})
        check(f"보낼 행 수 설정 오류 500, 검색 안 함: {label}", code == 500 and not calls and isinstance(body, dict)
              and "error" in body and value not in body["error"], (code, body, len(calls)))
    os.environ[MAX_ENV] = "100000"
    code, body = post({"embedding": EMB, "animal_type": "개"})
    check("상한 100000은 허용", code == 200 and len(body["results"]) == 1200)
finally:
    os.environ.pop(MAX_ENV, None)
rows_to_return = FAKE_ROWS

code, body = post({"embedding": EMB, "animal_type": "개"})
check("행이 적으면(6행) 자르지 않음: 전체 6 = 보낸 6, results_truncated 거짓",
      ids(body) == ORIGINAL and body["query_info"]["results_count"] == 6 and body["query_info"]["returned_count"] == 6
      and body["query_info"]["results_truncated"] is False, body["query_info"])

# 7-2. 그룹 안 발견일 최근순, 그 뒤 1000행 자르기
#      2026-11-17부터 기본은 그룹 전체가 최근순이다. 2026-11-15 동작(앞 100행만)은 설정 100을 직접 줘서 본다.
#      1200행: 말티즈 400(i%3==0), 믹스 800. 발견일은 행마다 다르게, 101번째 말티즈(x00300)는 가장 최근 날짜.
RT_ROWS = [{"desertionno": f"x{i:05d}", "kindcd": kind("DOG_MALTESE") if i % 3 == 0 else kind("DOG_MIXED"),
            "similarity": 1 - i / 10000, "upkindnm": "개",
            "happendt": "20261231" if i == 300 else f"2026{1 + (i * 5) % 12:02d}{1 + (i * 7) % 28:02d}"}
           for i in range(1200)]
RT_IDS = [r["desertionno"] for r in RT_ROWS]


def expected_recent(rows, group_kinds, top):
    """시험용 독립 구현: 그룹마다 (입력 = 유사도순) 앞 top행(None이면 전체)만 발견일 내림차순(안정), 나머지 그대로,
    그 밖은 입력 순서. 시험 행의 발견일은 모두 읽을 수 있는 날짜다."""
    out = []
    for kindcd in group_kinds:
        members = [r for r in rows if r["kindcd"] == kindcd]
        n = len(members) if top is None else top
        head = sorted(members[:n], key=lambda r: r["happendt"], reverse=True) if n else members[:n]
        out += head + members[n:]
    out += [r for r in rows if r["kindcd"] not in group_kinds]
    return [r["desertionno"] for r in out]


rows_to_return = RT_ROWS
os.environ.pop(MAX_ENV, None)
try:
    maltese_rows = [r for r in RT_ROWS if r["kindcd"] == kind("DOG_MALTESE")]
    os.environ.pop(RECENT_ENV, None)
    code, body = post({"embedding": EMB, "animal_type": "개", "breed_codes": ["DOG_MALTESE", "DOG_MIXED"]})
    sent, info = ids(body), body["query_info"]
    want = expected_recent(RT_ROWS, [kind("DOG_MALTESE"), kind("DOG_MIXED")], None)
    check("최근순 기본(그룹 전체): 그룹마다 전체가 날짜순, 뒤 1000행 자르기", code == 200 and sent == want[:1000], (code, sent[:5], want[:5]))
    check("최근순 기본: 101번째 말티즈(가장 최근 날짜)가 맨 앞", sent[0] == "x00300", sent[:3])
    check("최근순 기본: 말티즈 400행 전체가 발견일 내림차순",
          [r["happendt"] for r in body["results"][:400]] == sorted((r["happendt"] for r in maltese_rows), reverse=True)
          and set(sent[:400]) == {r["desertionno"] for r in maltese_rows}, sent[:3])
    same_day = {}
    for r in maltese_rows:  # 유사도순
        same_day.setdefault(r["happendt"], []).append(r["desertionno"])
    date_of = {r["desertionno"]: r["happendt"] for r in RT_ROWS}
    check("최근순 기본: 같은 발견일끼리는 유사도순(같은 날짜가 실제로 있다)",
          any(len(v) > 1 for v in same_day.values())
          and all([x for x in sent[:400] if date_of[x] == d] == v for d, v in same_day.items()))
    check("최근순 기본: 개수·자르기 정보 그대로", info["breed_priority_counts"] == [400, 800] and info["results_count"] == 1200
          and info["returned_count"] == 1000 and info["results_truncated"] is True and all("public_status" in r for r in body["results"]), info)

    code, body = post({"embedding": EMB, "animal_type": "개", "breed_codes": ["DOG_MALTESE"]})
    sent = ids(body)
    check("최근순: 그 밖의 품종(믹스) 행은 날짜와 관계없이 유사도순",
          code == 200 and sent == expected_recent(RT_ROWS, [kind("DOG_MALTESE")], None)[:1000]
          and sent[400:] == [r["desertionno"] for r in RT_ROWS if r["kindcd"] == kind("DOG_MIXED")][:600], sent[400:403])

    # 2026-11-15 동작(유사도 앞 100행만)은 설정 100으로 되돌릴 수 있다
    os.environ[RECENT_ENV] = "100"
    code, body = post({"embedding": EMB, "animal_type": "개", "breed_codes": ["DOG_MALTESE", "DOG_MIXED"]})
    sent, info = ids(body), body["query_info"]
    want100 = expected_recent(RT_ROWS, [kind("DOG_MALTESE"), kind("DOG_MIXED")], 100)
    check("최근순 100: 그룹마다 앞 100행만 날짜순, 뒤 1000행 자르기", code == 200 and sent == want100[:1000] and want100 != want,
          (code, sent[:5], want100[:5]))
    check("최근순 100: 101번째 말티즈(가장 최근 날짜)는 앞 100행 뒤(101번째 자리)", sent.index("x00300") == 100,
          sent.index("x00300") if "x00300" in sent else None)
    check("최근순 100: 첫 행은 앞 100 말티즈 중 가장 최근",
          body["results"][0]["happendt"] == max(r["happendt"] for r in maltese_rows[:100]), body["results"][0])
    check("최근순 100: 말티즈 101번째부터는 유사도순", sent[100:400] == [r["desertionno"] for r in maltese_rows][100:], sent[100:103])
    check("최근순 100: 개수·자르기 정보 그대로", info["breed_priority_counts"] == [400, 800] and info["results_count"] == 1200
          and info["returned_count"] == 1000 and info["results_truncated"] is True, info)
    os.environ.pop(RECENT_ENV, None)

    code, body = post({"embedding": EMB, "animal_type": "개"})
    check("최근순: 품종 우선순위가 없으면 날짜가 있어도 유사도순 그대로", code == 200 and ids(body) == RT_IDS[:1000])

    os.environ[RECENT_ENV] = "0"
    code, body = post({"embedding": EMB, "animal_type": "개", "breed_codes": ["DOG_MALTESE", "DOG_MIXED"]})
    old_order = [r["desertionno"] for r in RT_ROWS if r["kindcd"] == kind("DOG_MALTESE")] + \
                [r["desertionno"] for r in RT_ROWS if r["kindcd"] == kind("DOG_MIXED")]
    check("최근순 0: 끔(그룹 안 유사도순만, 옛 동작)", code == 200 and ids(body) == old_order[:1000]
          and body["query_info"]["breed_priority_counts"] == [400, 800], ids(body)[:3])

    for label, value in (("빈 값", ""), ("공백", "  ")):
        os.environ[RECENT_ENV] = value
        code, body = post({"embedding": EMB, "animal_type": "개", "breed_codes": ["DOG_MALTESE", "DOG_MIXED"]})
        check(f"최근순 {label} → 기본(그룹 전체)", code == 200 and ids(body) == want[:1000])

    os.environ[RECENT_ENV] = " 3 "
    code, body = post({"embedding": EMB, "animal_type": "개", "breed_codes": ["DOG_MALTESE", "DOG_MIXED"]})
    check("최근순 3: 앞 3행만 날짜순", code == 200
          and ids(body) == expected_recent(RT_ROWS, [kind("DOG_MALTESE"), kind("DOG_MIXED")], 3)[:1000], ids(body)[:4])

    for label, value in (("숫자 아님", "abc"), ("음수", "-1"), ("소수", "1.5"), ("상한 초과", "10001"), ("밑줄", "1_0"),
                         ("전각 숫자", "１００")):
        os.environ[RECENT_ENV] = value
        code, body = post({"embedding": EMB, "animal_type": "개", "breed_codes": ["DOG_MALTESE"]})
        check(f"최근순 설정 오류 500, 검색 안 함: {label}", code == 500 and not calls and isinstance(body, dict)
              and "error" in body and value not in body["error"], (code, body, len(calls)))
    os.environ[RECENT_ENV] = "abc"
    code, body = post({"embedding": EMB, "animal_type": "개"})
    check("최근순 설정 오류는 품종 우선순위가 없어도 500(다른 검색 설정과 같다)", code == 500 and not calls)
finally:
    os.environ.pop(RECENT_ENV, None)
rows_to_return = FAKE_ROWS

# 7-3. offset: 같은 검색을 다시 하고 정렬 뒤 offset번째 행부터 보낸다 (2026-11-17, 기획 261116_결과순서_발견일_기획.md 8절)
#      1200행(RT_ROWS), 말티즈·믹스 우선순위, 기본 설정(그룹 전체 최근순, 보낼 행 수 1000).
rows_to_return = RT_ROWS
os.environ.pop(MAX_ENV, None)
os.environ.pop(RECENT_ENV, None)
PRIO = {"embedding": EMB, "animal_type": "개", "breed_codes": ["DOG_MALTESE", "DOG_MIXED"]}
try:
    code, first = post(PRIO)
    info = first["query_info"]
    check("offset 없음 → 0: 앞 1000행, offset 0, next_offset 1000, 남은 행 있음",
          code == 200 and ids(first) == want[:1000] and info["offset"] == 0 and info["next_offset"] == 1000
          and info["results_truncated"] is True and info["returned_count"] == 1000 and info["results_count"] == 1200, info)
    code, body = post({**PRIO, "offset": None})
    check("offset null → 0과 같다", code == 200 and ids(body) == ids(first) and body["query_info"]["offset"] == 0
          and body["query_info"]["next_offset"] == 1000)
    code, body = post({**PRIO, "offset": 0})
    check("offset 0 → 같은 결과", code == 200 and ids(body) == ids(first) and body["query_info"]["offset"] == 0)

    code, second = post({**PRIO, "offset": 1000})
    info = second["query_info"]
    check("offset 1000: 1001번째부터 남은 200행(마지막 묶음)", code == 200 and ids(second) == want[1000:1200], (code, ids(second)[:3]))
    check("offset 1000: offset 1000, next_offset null, 남은 행 없음, results_count는 전체 1200",
          info["offset"] == 1000 and info["next_offset"] is None and info["results_truncated"] is False
          and info["returned_count"] == 200 and info["results_count"] == 1200, info)
    check("offset 1000: 품종 묶음 개수는 전체 목록 기준, 행마다 public_status",
          info["breed_priority_counts"] == [400, 800] and all("public_status" in r for r in second["results"]), info)
    check("offset 0 + offset 1000 = 정렬된 전체 1200행, 겹침·빠짐 없음",
          ids(first) + ids(second) == want and len(set(ids(first)) | set(ids(second))) == 1200)
    check("검색 함수에는 offset을 넘기지 않는다(같은 검색을 다시 한다)", "offset" not in calls[0] and calls[0]["match_count"] == 10000, calls[0].keys())

    # 가운데 묶음: 보낼 행 수 500이면 0 → 500 → 1000 → 끝
    os.environ[MAX_ENV] = "500"
    chunks, next_offsets, offset = [], [], 0
    while offset is not None and len(chunks) < 5:
        code, body = post({**PRIO, "offset": offset})
        chunks.append(ids(body))
        next_offsets.append(body["query_info"]["next_offset"])
        check(f"보낼 행 수 500, offset {offset}: 응답 200, offset 그대로, 남은 행 여부와 next_offset이 맞다",
              code == 200 and body["query_info"]["offset"] == offset
              and body["query_info"]["results_truncated"] is (body["query_info"]["next_offset"] is not None), body["query_info"])
        offset = body["query_info"]["next_offset"]
    check("보낼 행 수 500: next_offset 500 → 1000 → null, 묶음 크기 500·500·200",
          next_offsets == [500, 1000, None] and [len(c) for c in chunks] == [500, 500, 200], (next_offsets, [len(c) for c in chunks]))
    check("보낼 행 수 500: 묶음을 이으면 정렬된 전체", sum(chunks, []) == want)
    code, body = post({**PRIO, "offset": 1100})
    check("offset 1100(보낼 행 수 500): 남은 100행, next_offset null",
          code == 200 and ids(body) == want[1100:] and body["query_info"]["next_offset"] is None
          and body["query_info"]["results_truncated"] is False and body["query_info"]["returned_count"] == 100, body["query_info"])
    code, body = post({**PRIO, "offset": 700})
    check("offset 700(보낼 행 수 500): 500행으로 딱 끝까지 받으면 next_offset null",
          code == 200 and ids(body) == want[700:1200] and body["query_info"]["next_offset"] is None
          and body["query_info"]["results_truncated"] is False, body["query_info"])
    code, body = post({**PRIO, "offset": 699})
    check("offset 699(보낼 행 수 500): 1행 남아 next_offset 1199",
          code == 200 and ids(body) == want[699:1199] and body["query_info"]["next_offset"] == 1199
          and body["query_info"]["results_truncated"] is True, body["query_info"])
    os.environ.pop(MAX_ENV, None)

    # 전체보다 큰 offset: 빈 결과
    for value in (1200, 5000, 100000):
        code, body = post({**PRIO, "offset": value})
        info = body["query_info"] if isinstance(body, dict) else {}
        check(f"offset {value}(전체 1200 이상): 200, 빈 결과, next_offset null, 남은 행 없음",
              code == 200 and body["results"] == [] and info["offset"] == value and info["next_offset"] is None
              and info["results_truncated"] is False and info["returned_count"] == 0 and info["results_count"] == 1200, (code, info))

    # 품종 우선순위 없이도 offset이 같다(유사도순)
    code, body = post({"embedding": EMB, "animal_type": "개", "offset": 1000})
    check("우선순위 없음 + offset 1000: 유사도 1001번째부터", code == 200 and ids(body) == RT_IDS[1000:]
          and body["query_info"]["next_offset"] is None and body["query_info"]["breed_priority_applied"] is False, body["query_info"])

    # 잘못된 offset → 400, 검색 함수를 부르지 않는다
    for label, value in (("음수", -1), ("true", True), ("false", False), ("소수", 1.5), ("1000.0", 1000.0), ("문자열", "10"),
                         ("상한 초과", 100001), ("목록", [0]), ("사전", {"a": 1})):
        code, body = post({**PRIO, "offset": value})
        check(f"offset 400, 검색 안 함: {label}", code == 400 and not calls and isinstance(body, dict)
              and "offset" in body.get("error", ""), (code, body, len(calls)))
    code, body = post({"embedding": EMB, "animal_type": "개", "offset": -5})
    check("offset 400은 품종 우선순위가 없어도 같다", code == 400 and not calls)
finally:
    os.environ.pop(MAX_ENV, None)
rows_to_return = FAKE_ROWS

# 7-4. 더 불러오기 결과 기억 (2026-11-18, 기획 261118_더불러오기_결과기억_기획.md 2절)
#      첫 검색이 정렬된 전체 행을 기억하고 page_token을 준다. 같은 조건 + page_token이면 DB(가짜 검색 함수)를 부르지 않는다.
import logging  # noqa: E402


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


class InfoCapture(logging.Handler):
    def __init__(self):
        super().__init__(level=logging.INFO)
        self.messages = []

    def emit(self, record):
        self.messages.append(record.getMessage())


cache_clock = FakeClock()
original_cache_clock = backend._public_search_result_cache_clock
backend._public_search_result_cache_clock = cache_clock
backend.reset_public_search_result_cache()
info_capture = InfoCapture()
backend.logger.addHandler(info_capture)
CACHE_ENVS = (MAX_ENV, RECENT_ENV, CACHE_TTL_ENV, CACHE_MAX_ENV)
for name in CACHE_ENVS:
    os.environ.pop(name, None)
rows_to_return = RT_ROWS
try:
    code, first = post(PRIO)
    info = first["query_info"]
    token = info.get("page_token")
    check("결과 기억: 첫 검색은 DB를 부르고 result_cache miss, 43글자 page_token",
          code == 200 and len(calls) == 1 and info["result_cache"] == "miss" and isinstance(token, str) and len(token) == 43, info)
    check("결과 기억: 첫 검색의 행·나머지 query_info는 전과 같다", ids(first) == want[:1000] and info["next_offset"] == 1000
          and info["results_count"] == 1200 and info["breed_priority_counts"] == [400, 800])

    # DB가 이제 다른 행을 준다고 해도 기억에서 자르므로 첫 검색 순서의 1001~1200번째가 나온다.
    rows_to_return = FAKE_ROWS
    info_capture.messages.clear()
    code, second = post({**PRIO, "offset": 1000, "page_token": token})
    info2 = second["query_info"]
    check("결과 기억 hit: 검색 함수를 부르지 않는다", code == 200 and calls == [], (code, len(calls)))
    check("결과 기억 hit: DB 쪽 수 칸이 있으면 0(가짜 검색에는 칸이 없어 없음 그대로)",
          info2.get("rpc_pages_fetched") in (0, None) and ("rpc_pages_fetched" in info2) == ("rpc_pages_fetched" in first["query_info"]),
          info2.get("rpc_pages_fetched"))
    check("결과 기억 hit: 첫 검색 전체 순서의 1001~1200번째", ids(second) == want[1000:1200], ids(second)[:3])
    check("결과 기억 hit: result_cache hit, 마지막 묶음이라 page_token null, next_offset null",
          info2["result_cache"] == "hit" and info2["page_token"] is None and info2["next_offset"] is None
          and info2["results_truncated"] is False and info2["offset"] == 1000 and info2["returned_count"] == 200, info2)
    check("결과 기억 hit: 전체 개수·품종 묶음 정보는 첫 검색 그대로, 행마다 public_status",
          info2["results_count"] == 1200 and info2["breed_priority_applied"] is True
          and info2["breed_priority_counts"] == [400, 800] and all("public_status" in r for r in second["results"]), info2)
    check("결과 기억 hit: query_info 키는 DB 검색 때와 같다", set(info2) == set(info), set(info) ^ set(info2))
    check("결과 기억 hit: 로그에 hit와 offset이 있고 쪽 표 값은 없다(앞 6글자도 없음)",
          any("result_cache=hit" in m and "offset=1000" in m for m in info_capture.messages)
          and not any(token[:6] in m for m in info_capture.messages), info_capture.messages)
    rows_to_return = RT_ROWS
    code, again = post({**PRIO, "offset": 1000, "page_token": token})
    check("결과 기억 hit: 같은 표를 다시 써도 된다(마지막 묶음 뒤에도 기억은 남는다)",
          code == 200 and calls == [] and again["query_info"]["result_cache"] == "hit")
    code, body = post({**PRIO, "offset": 0, "page_token": token})
    check("결과 기억 hit: offset 0이면 첫 묶음, 남은 행이 있어 같은 표를 다시 준다",
          code == 200 and calls == [] and ids(body) == want[:1000] and body["query_info"]["page_token"] == token
          and body["query_info"]["next_offset"] == 1000, body["query_info"])
    code, body = post({**PRIO, "offset": 5000, "page_token": token})
    check("결과 기억 hit: 전체보다 큰 offset은 빈 결과, page_token null",
          code == 200 and calls == [] and body["results"] == [] and body["query_info"]["page_token"] is None
          and body["query_info"]["results_count"] == 1200, body["query_info"])

    # 보낼 행 수 500: 0 → 500(hit, 같은 표) → 1000(hit, 표 null)
    os.environ[MAX_ENV] = "500"
    code, body = post(PRIO)
    t500 = body["query_info"]["page_token"]
    chunks = [ids(body)]
    code, body = post({**PRIO, "offset": 500, "page_token": t500})
    chunks.append(ids(body))
    check("보낼 행 수 500, offset 500: hit, 남은 행이 있어 같은 표, next_offset 1000",
          code == 200 and calls == [] and body["query_info"]["result_cache"] == "hit"
          and body["query_info"]["page_token"] == t500 and body["query_info"]["next_offset"] == 1000, body["query_info"])
    code, body = post({**PRIO, "offset": 1000, "page_token": t500})
    chunks.append(ids(body))
    check("보낼 행 수 500, offset 1000: hit, 마지막 200행, 표 null", code == 200 and calls == []
          and body["query_info"]["page_token"] is None and len(chunks[-1]) == 200, body["query_info"])
    check("보낼 행 수 500: 묶음을 이으면 정렬된 전체", sum(chunks, []) == want)
    os.environ.pop(MAX_ENV, None)

    # 조건이 다르면 같은 표라도 다시 검색(miss)하고 새 표를 준다
    code, first = post(PRIO)
    token = first["query_info"]["page_token"]
    other_emb = list(EMB)
    other_emb[7] = 0.02
    for label, payload in (
            ("임베딩 값 하나", {**PRIO, "embedding": other_emb}),
            ("지역", {**PRIO, "sido": "6110000"}),
            ("품종 코드 순서", {**PRIO, "breed_codes": ["DOG_MIXED", "DOG_MALTESE"]}),
            ("품종 코드 없음", {"embedding": EMB, "animal_type": "개"}),
            ("축종", {"embedding": EMB, "animal_type": "고양이", "breed_codes": ["CAT_MIXED"]}),
            ("검색 개수(match_count)", {"embedding": EMB, "animal_type": "개", "match_count": 50})):
        code, body = post({**payload, "offset": 1000, "page_token": token})
        q = body["query_info"] if isinstance(body, dict) else {}
        check(f"조건이 다르면 miss: {label} → 검색 함수를 부르고 result_cache miss",
              code == 200 and len(calls) == 1 and q.get("result_cache") == "miss", (code, len(calls), q))
        check(f"조건이 다르면 miss: {label} → 남은 행이 있으면 새 표, 없으면 null",
              (q.get("page_token") not in (None, token)) if q.get("results_truncated") else q.get("page_token") is None, q)
    code, body = post({**PRIO, "offset": 1000, "page_token": token})
    check("조건이 다른 요청 뒤에도 원래 조건 + 원래 표는 hit", code == 200 and calls == [] and body["query_info"]["result_cache"] == "hit")
    code, body = post({**PRIO, "sido": "", "offset": 1000, "page_token": token})
    check("지역 빈 문자열은 지역 없음과 같은 조건(hit)", code == 200 and calls == [] and body["query_info"]["result_cache"] == "hit")
    os.environ[RECENT_ENV] = "0"
    code, body = post({**PRIO, "offset": 1000, "page_token": token})
    check("결과를 바꾸는 서버 설정(그룹 최근순)이 바뀌면 miss", code == 200 and len(calls) == 1
          and body["query_info"]["result_cache"] == "miss", body["query_info"])
    os.environ.pop(RECENT_ENV, None)

    # 모르는 표 → miss, 다시 검색해서 그 offset부터 준다. 남은 행이 없으면 표 null.
    code, body = post({**PRIO, "offset": 1000, "page_token": "x" * 43})
    check("모르는 표: miss, 검색 함수를 부른다, offset 1000부터, 마지막이라 표 null",
          code == 200 and len(calls) == 1 and body["query_info"]["result_cache"] == "miss"
          and ids(body) == want[1000:1200] and body["query_info"]["page_token"] is None, body["query_info"])
    code, body = post({**PRIO, "offset": 0, "page_token": "y" * 200})
    check("모르는 표(200글자) offset 0: miss, 남은 행이 있어 새 표", code == 200 and len(calls) == 1
          and body["query_info"]["result_cache"] == "miss" and isinstance(body["query_info"]["page_token"], str)
          and body["query_info"]["page_token"] != "y" * 200, body["query_info"])
    code, body = post({**PRIO, "page_token": None})
    check("page_token null은 없는 것과 같다(miss, 새 표)", code == 200 and len(calls) == 1
          and body["query_info"]["result_cache"] == "miss" and body["query_info"]["page_token"])

    # 만료(가짜 시계): 넣은 때부터 600초
    cache_clock.now = 10000.0
    code, body = post(PRIO)
    token = body["query_info"]["page_token"]
    cache_clock.now = 10599.0
    code, body = post({**PRIO, "offset": 1000, "page_token": token})
    check("만료 전(599초): hit", code == 200 and calls == [] and body["query_info"]["result_cache"] == "hit")
    cache_clock.now = 10600.0
    code, body = post({**PRIO, "offset": 1000, "page_token": token})
    check("만료(600초): miss, 검색 함수를 부른다, 같은 행", code == 200 and len(calls) == 1
          and body["query_info"]["result_cache"] == "miss" and ids(body) == want[1000:1200], body["query_info"])
    os.environ[CACHE_TTL_ENV] = "30"
    code, body = post(PRIO)
    token = body["query_info"]["page_token"]
    cache_clock.now += 31
    code, body = post({**PRIO, "offset": 1000, "page_token": token})
    check("만료 설정 30초: 31초 뒤 miss", code == 200 and len(calls) == 1 and body["query_info"]["result_cache"] == "miss")
    os.environ.pop(CACHE_TTL_ENV, None)

    # 개수 한도 1: 다른 검색을 하나 더 기억하면 앞의 것이 밀려난다
    os.environ[CACHE_MAX_ENV] = "1"
    code, body = post(PRIO)
    token_a = body["query_info"]["page_token"]
    code, body = post({"embedding": EMB, "animal_type": "개"})
    token_b = body["query_info"]["page_token"]
    code, body = post({**PRIO, "offset": 1000, "page_token": token_a})
    check("한도 1: 밀려난 표는 miss", code == 200 and len(calls) == 1 and body["query_info"]["result_cache"] == "miss")
    check("한도 1: 마지막 묶음 miss는 새로 기억하지 않는다(표 null)", body["query_info"]["page_token"] is None)
    code, body = post({"embedding": EMB, "animal_type": "개", "offset": 1000, "page_token": token_b})
    check("한도 1: 마지막에 기억한 표는 hit", code == 200 and calls == [] and body["query_info"]["result_cache"] == "hit"
          and ids(body) == RT_IDS[1000:], body["query_info"])
    os.environ.pop(CACHE_MAX_ENV, None)

    # 남은 행이 없으면 기억하지 않는다: 행이 6개인 검색은 표 null
    rows_to_return = FAKE_ROWS
    code, body = post({"embedding": EMB, "animal_type": "개"})
    check("남은 행이 없으면 표 null, result_cache miss", code == 200 and body["query_info"]["page_token"] is None
          and body["query_info"]["result_cache"] == "miss", body["query_info"])
    rows_to_return = RT_ROWS

    # 잘못된 page_token → 400, 검색 함수를 부르지 않는다
    for label, value in (("숫자", 123), ("빈 문자열", ""), ("201글자", "x" * 201), ("목록", ["a"]), ("true", True),
                         ("사전", {"a": 1})):
        code, body = post({**PRIO, "offset": 1000, "page_token": value})
        check(f"page_token 400, 검색 안 함: {label}", code == 400 and not calls and isinstance(body, dict)
              and body.get("error") == "page_token 형식이 올바르지 않습니다.", (code, body, len(calls)))
    code, body = post({**PRIO, "embedding": [0.1] * 10, "page_token": "x" * 43})
    check("표가 있어도 임베딩 검사는 그대로(400)", code == 400 and not calls)
    code, body = post({**PRIO, "offset": -1, "page_token": "x" * 43})
    check("표가 있어도 offset 검사는 그대로(400)", code == 400 and not calls)

    # 만료 0 → 기능 끔: 표 null, result_cache off, 표를 보내도 검색한다
    code, body = post(PRIO)
    live_token = body["query_info"]["page_token"]
    os.environ[CACHE_TTL_ENV] = "0"
    code, body = post(PRIO)
    check("만료 0: result_cache off, 표 null, 결과는 같다", code == 200 and len(calls) == 1
          and body["query_info"]["result_cache"] == "off" and body["query_info"]["page_token"] is None
          and ids(body) == want[:1000], body["query_info"])
    code, body = post({**PRIO, "offset": 1000, "page_token": live_token})
    check("만료 0: 표를 보내도 검색한다(off)", code == 200 and len(calls) == 1 and body["query_info"]["result_cache"] == "off"
          and ids(body) == want[1000:1200] and body["query_info"]["page_token"] is None, body["query_info"])
    os.environ.pop(CACHE_TTL_ENV, None)

    # 설정 오류 → 500, 검색 안 함 (응답에 설정 값을 넣지 않는다)
    for label, name, value in (("만료 숫자 아님", CACHE_TTL_ENV, "abc"), ("만료 음수", CACHE_TTL_ENV, "-1"),
                               ("만료 소수", CACHE_TTL_ENV, "1.5"), ("만료 상한 초과", CACHE_TTL_ENV, "86401"),
                               ("만료 전각 숫자", CACHE_TTL_ENV, "６００"),
                               ("개수 0", CACHE_MAX_ENV, "0"), ("개수 상한 초과", CACHE_MAX_ENV, "1001"),
                               ("개수 숫자 아님", CACHE_MAX_ENV, "many")):
        for other in (CACHE_TTL_ENV, CACHE_MAX_ENV):
            os.environ.pop(other, None)
        os.environ[name] = value
        for payload in (PRIO, {**PRIO, "offset": 1000, "page_token": "x" * 43}):
            code, body = post(payload)
            check(f"결과 기억 설정 오류 500, 검색 안 함: {label}{' (표 있음)' if 'page_token' in payload else ''}",
                  code == 500 and not calls and isinstance(body, dict) and "error" in body and value not in body["error"],
                  (code, body, len(calls)))
    for other in (CACHE_TTL_ENV, CACHE_MAX_ENV):
        os.environ.pop(other, None)
    for label, name, value in (("만료 상한 86400", CACHE_TTL_ENV, "86400"), ("만료 공백", CACHE_TTL_ENV, "  "),
                               ("개수 1000", CACHE_MAX_ENV, "1000"), ("개수 빈 값", CACHE_MAX_ENV, "")):
        os.environ[name] = value
        code, body = post(PRIO)
        check(f"결과 기억 설정 허용: {label}", code == 200 and body["query_info"]["result_cache"] == "miss"
              and body["query_info"]["page_token"], body.get("query_info") if isinstance(body, dict) else body)
        os.environ.pop(name, None)

    # 검색이 오류로 끝나면 기억하지 않는다
    def failing_search(**kwargs):
        calls.append(kwargs)
        raise RuntimeError("db down")

    backend.reset_public_search_result_cache()
    backend.clip_service.search_public_api_by_embedding_siglip2 = failing_search
    code, body = post(PRIO)
    backend.clip_service.search_public_api_by_embedding_siglip2 = fake_search
    check("검색 오류: 500, 아무것도 기억하지 않는다", code == 500 and len(backend._public_search_result_cache) == 0,
          (code, body))
finally:
    for name in CACHE_ENVS:
        os.environ.pop(name, None)
    backend.clip_service.search_public_api_by_embedding_siglip2 = fake_search
    backend._public_search_result_cache_clock = original_cache_clock
    backend.reset_public_search_result_cache()
    backend.logger.removeHandler(info_capture)
rows_to_return = FAKE_ROWS

code, body = post({"embedding": EMB, "animal_type": "개"})
check("행이 적으면(6행): offset 0, next_offset null, 남은 행 없음",
      code == 200 and body["query_info"]["offset"] == 0 and body["query_info"]["next_offset"] is None
      and body["query_info"]["results_truncated"] is False, body["query_info"])
code, body = post({"embedding": EMB, "animal_type": "개", "offset": 3})
check("행이 적으면(6행) offset 3: 뒤 3행", code == 200 and ids(body) == ORIGINAL[3:] and body["query_info"]["returned_count"] == 3
      and body["query_info"]["results_count"] == 6 and body["query_info"]["next_offset"] is None, body["query_info"])

# 8. 숨기기 규칙 (2026-11-07, 2026-11-14 DB 조건으로 옮김, 2026-11-15 기본은 `종료(반환)`만 숨김 + 상태 코드)
#    DB(가짜)가 먼저 거르고, 파이썬 거르기는 두 번째 안전장치로 남는다. query_info에는 숨긴 개수를 넣지 않는다.
import datetime as dt
import logging
import os

import public_filters as pf


class WarningCapture(logging.Handler):
    def __init__(self):
        super().__init__(level=logging.WARNING)
        self.messages = []

    def emit(self, record):
        if "safety filter" in record.getMessage():
            self.messages.append(record.getMessage())


warning_capture = WarningCapture()
backend.logger.addHandler(warning_capture)
REMOVED_INFO_KEYS = ("results_count_before_filter", "hidden_ended", "hidden_notice_ended", "hidden_state")
no_removed_keys = lambda info: not any(key in info for key in REMOVED_INFO_KEYS)
statuses = lambda body: [row["public_status"] for row in body["results"]]
FILTER_ENV = ("PUBLIC_SEARCH_HIDE_ENDED", "PUBLIC_SEARCH_HIDE_NOTICE_ENDED", "PUBLIC_SEARCH_HIDDEN_STATES", "PUBLIC_SEARCH_STALE_DAYS")
FRESH = dt.datetime.now(dt.timezone.utc).isoformat()  # 지금 확인한 행(stale 아님)
OLD = "2026-09-26T03:00:00+00:00"                      # 9월에 마지막으로 확인한 행

FILTER_ROWS = [
    {"desertionno": "f1", "kindcd": kind("DOG_MIXED"), "similarity": 0.95, "upkindnm": "개", "processstate": "보호중", "noticeedt": "99991231", "api_data_retrieved_at": FRESH},       # 보호중
    {"desertionno": "f2", "kindcd": kind("DOG_MIXED"), "similarity": 0.90, "upkindnm": "개", "processstate": "종료(반환)", "noticeedt": "99991231", "api_data_retrieved_at": FRESH},    # 반환 → 숨김
    {"desertionno": "f3", "kindcd": kind("DOG_MIXED"), "similarity": 0.85, "upkindnm": "개", "processstate": "보호중", "noticeedt": "20200101", "api_data_retrieved_at": FRESH},       # 보호중 · 공고 끝남
    {"desertionno": "f4", "kindcd": kind("DOG_MIXED"), "similarity": 0.80, "upkindnm": "개", "processstate": "종료(자연사)", "noticeedt": "20200101", "api_data_retrieved_at": FRESH},  # 자연사
    {"desertionno": "f5", "kindcd": kind("DOG_MALTESE"), "similarity": 0.70, "upkindnm": "개", "processstate": "보호중", "noticeedt": None, "api_data_retrieved_at": FRESH},          # 값 없음 → 보호중
    {"desertionno": "f6", "kindcd": kind("DOG_MALTESE"), "similarity": 0.60, "upkindnm": "개", "processstate": None, "noticeedt": "bad"},                                           # 상태 없음
    {"desertionno": "f7", "kindcd": kind("DOG_MALTESE"), "similarity": 0.58, "upkindnm": "개", "processstate": "보호중", "noticeedt": "20260930", "api_data_retrieved_at": OLD},       # 오래된 행 → stale
    {"desertionno": "f8", "kindcd": kind("DOG_MIXED"), "similarity": 0.57, "upkindnm": "개", "processstate": "종료(입양)", "noticeedt": "20200101", "api_data_retrieved_at": OLD},     # 입양
]
ALL_IDS = [r["desertionno"] for r in FILTER_ROWS]
rows_to_return = FILTER_ROWS
for name in FILTER_ENV:
    os.environ.pop(name, None)
try:
    warning_capture.messages.clear()
    code, body = post({"embedding": EMB, "animal_type": "개"})
    info = body["query_info"]
    today = pf.korea_today()
    check("새 기본값: 검색 함수에 DB 조건 하나(반환 숨김, 값은 큰따옴표)를 넘긴다",
          calls[0]["or_filters"] == [HIDDEN_GROUP], calls[0].get("or_filters"))
    check("받을 칸 목록(26칸, api_data_retrieved_at 포함)을 넘긴다",
          calls[0]["select_columns"] == list(pf.PUBLIC_SEARCH_RESULT_COLUMNS) and len(calls[0]["select_columns"]) == 26
          and "api_data_retrieved_at" in calls[0]["select_columns"], calls[0].get("select_columns"))
    check("새 기본값: 반환만 빠지고 끝난 동물·공고 끝난 동물은 유사도순 그대로 남는다",
          code == 200 and ids(body) == ["f1", "f3", "f4", "f5", "f6", "f7", "f8"], ids(body))
    check("새 기본값: 행마다 상태 코드", statuses(body) == [
        "protecting", "protecting_notice_ended", "died", "protecting", "unknown", "stale", "adopted"], statuses(body))
    check("새 기본값: query_info는 남은 개수만, 숨긴 개수·거르기 전 개수는 없다",
          info["results_count"] == 7 and no_removed_keys(info), info)
    check("DB가 다 걸렀으면 안전장치 경고 로그가 없다", warning_capture.messages == [], warning_capture.messages)
    check("행 내용은 그대로이고 public_status만 더한다", body["results"][0] == {**FILTER_ROWS[0], "public_status": "protecting"}
          and all("public_status" not in row for row in FILTER_ROWS), body["results"][0])
    check("public_status는 응답에만 있고 검색 함수에 칸으로 요청하지 않는다", "public_status" not in calls[0]["select_columns"])

    code, body = post({"embedding": EMB, "animal_type": "개", "breed_codes": ["DOG_MALTESE"]})
    check("거른 뒤 품종 우선순위 정렬(말티즈 먼저)과 묶음 개수, 상태 코드는 행을 따라간다",
          code == 200 and ids(body) == ["f5", "f6", "f7", "f1", "f3", "f4", "f8"]
          and statuses(body) == ["protecting", "unknown", "stale", "protecting", "protecting_notice_ended", "died", "adopted"]
          and body["query_info"]["breed_priority_counts"] == [3], (ids(body), statuses(body), body["query_info"]))
    check("품종 우선순위 검색에도 DB 조건과 칸 목록을 넘긴다",
          calls[0]["or_filters"] == [HIDDEN_GROUP] and calls[0]["select_columns"] == list(pf.PUBLIC_SEARCH_RESULT_COLUMNS))

    # 경계 값(새 기본값):
    # - b1(앞 공백 낀 '종료(반환)'): DB 조건(not.in, 정확히 비교)은 통과하고 파이썬 안전장치(공백 지움)가 거른다 → 경고 로그.
    # - b2(뒤 공백 낀 지난 날짜): 새 기본값은 공고일로 거르지 않으므로 남고, 상태는 공백을 지워 '공고 끝남'으로 본다.
    B1 = {"desertionno": "b1", "kindcd": kind("DOG_MIXED"), "similarity": 0.55, "upkindnm": "개", "processstate": " 종료(반환)", "noticeedt": "99991231"}
    B2 = {"desertionno": "b2", "kindcd": kind("DOG_MIXED"), "similarity": 0.50, "upkindnm": "개", "processstate": "보호중", "noticeedt": "20200101 "}
    check("b1(앞 공백 '종료(반환)')은 DB 조건을 통과한다", emulate_db_filter([B1], [HIDDEN_GROUP]) == [B1])
    rows_to_return = FILTER_ROWS + [B1, B2]
    warning_capture.messages.clear()
    code, body = post({"embedding": EMB, "animal_type": "개"})
    check("경계 값: 가짜 DB가 앞 공백 '종료(반환)'을 통과시켜도 안전장치가 거른다",
          code == 200 and ids(body) == ["f1", "f3", "f4", "f5", "f6", "f7", "f8", "b2"], ids(body))
    check("경계 값: 안전장치가 걸렀으면 경고 로그 1건(숨길 상태 1)", len(warning_capture.messages) == 1
          and "ended=0 state=1 notice_ended=0" in warning_capture.messages[0], warning_capture.messages)
    check("경계 값: 뒤 공백 낀 지난 공고일은 공고 끝남", body["results"][-1]["public_status"] == "protecting_notice_ended")
    check("경계 값: query_info에 숨긴 개수가 없다", body["query_info"]["results_count"] == 8 and no_removed_keys(body["query_info"]), body["query_info"])

    # DB가 조건을 무시해도 결과는 같다
    rows_to_return = FILTER_ROWS
    db_mode = "ignore"
    warning_capture.messages.clear()
    code, body = post({"embedding": EMB, "animal_type": "개"})
    check("DB가 거르지 않아도 안전장치로 같은 결과", ids(body) == ["f1", "f3", "f4", "f5", "f6", "f7", "f8"], ids(body))
    check("DB가 거르지 않으면 경고(숨길 상태 1)", len(warning_capture.messages) == 1
          and "ended=0 state=1 notice_ended=0 rows_from_db=8" in warning_capture.messages[0], warning_capture.messages)
    db_mode = "emulate"

    # 옛 스위치 둘 다 1 → 옛 동작(종료 전부·공고 기간 지남 숨김)과 같은 행. 숨길 목록 조건은 합집합으로 같이 간다.
    os.environ["PUBLIC_SEARCH_HIDE_ENDED"] = "1"
    os.environ["PUBLIC_SEARCH_HIDE_NOTICE_ENDED"] = "1"
    code, body = post({"embedding": EMB, "animal_type": "개"})
    check("옛 스위치 둘 다 1: DB 조건 세 개(숨길 상태·종료·기간, 오늘 날짜)",
          calls[0]["or_filters"] == [HIDDEN_GROUP, ENDED_GROUP, NOTICE_GROUP_PREFIX + today], calls[0].get("or_filters"))
    check("옛 스위치 둘 다 1: 옛 결과(보호중이고 공고 남은 행·값 없는 행만)", code == 200 and ids(body) == ["f1", "f5", "f6"]
          and statuses(body) == ["protecting", "protecting", "unknown"] and body["query_info"]["results_count"] == 3, ids(body))
    rows_to_return = FILTER_ROWS + [B1]
    db_mode = "ignore"
    warning_capture.messages.clear()
    code, body = post({"embedding": EMB, "animal_type": "개"})
    check("옛 스위치 둘 다 1 + DB가 거르지 않음: 안전장치로 같은 결과, 한 행은 한 번만(종료가 먼저)",
          ids(body) == ["f1", "f5", "f6"] and len(warning_capture.messages) == 1
          and "ended=4 state=0 notice_ended=2 rows_from_db=9" in warning_capture.messages[0], (ids(body), warning_capture.messages))
    db_mode = "emulate"
    rows_to_return = FILTER_ROWS
    os.environ["PUBLIC_SEARCH_HIDDEN_STATES"] = ""
    code, body = post({"embedding": EMB, "animal_type": "개"})
    check("옛 스위치 둘 다 1 + 빈 숨길 목록: 2026-11-14와 똑같은 DB 조건 두 개, 같은 결과",
          calls[0]["or_filters"] == [ENDED_GROUP, NOTICE_GROUP_PREFIX + today] and ids(body) == ["f1", "f5", "f6"],
          (calls[0].get("or_filters"), ids(body)))
    os.environ.pop("PUBLIC_SEARCH_HIDDEN_STATES")
    os.environ["PUBLIC_SEARCH_HIDE_ENDED"] = "0"
    code, body = post({"embedding": EMB, "animal_type": "개"})
    check("공고 기간 스위치만 1: 반환 + 기간 지남 숨김(합집합)", calls[0]["or_filters"] == [HIDDEN_GROUP, NOTICE_GROUP_PREFIX + today]
          and ids(body) == ["f1", "f5", "f6"], (calls[0].get("or_filters"), ids(body)))
    os.environ["PUBLIC_SEARCH_HIDE_NOTICE_ENDED"] = "0"
    os.environ["PUBLIC_SEARCH_HIDE_ENDED"] = "1"
    code, body = post({"embedding": EMB, "animal_type": "개"})
    check("종료 스위치만 1: 종료 전부 숨김, 공고 끝난 보호중·오래된 행은 남는다",
          calls[0]["or_filters"] == [HIDDEN_GROUP, ENDED_GROUP] and ids(body) == ["f1", "f3", "f5", "f6", "f7"], (calls[0].get("or_filters"), ids(body)))
    for name in FILTER_ENV:
        os.environ.pop(name, None)

    os.environ["PUBLIC_SEARCH_HIDDEN_STATES"] = ""
    code, body = post({"embedding": EMB, "animal_type": "개"})
    check("숨길 목록이 비면 DB 조건 없음, 그대로(순서도), 반환 행은 returned",
          ids(body) == ALL_IDS and calls[0]["or_filters"] == [] and body["query_info"]["results_count"] == 8
          and body["results"][1]["public_status"] == "returned" and no_removed_keys(body["query_info"]),
          (ids(body), calls[0].get("or_filters"), body["query_info"]))
    check("조건이 없어도 받을 칸 목록은 넘긴다", calls[0]["select_columns"] == list(pf.PUBLIC_SEARCH_RESULT_COLUMNS))

    os.environ["PUBLIC_SEARCH_HIDDEN_STATES"] = " 종료(반환) , 종료(자연사) "
    code, body = post({"embedding": EMB, "animal_type": "개"})
    check("숨길 값 두 개: 조건 하나에 두 값 모두 큰따옴표, 두 상태가 빠진다",
          calls[0]["or_filters"] == ['processstate.is.null,processstate.not.in.("종료(반환)","종료(자연사)")']
          and ids(body) == ["f1", "f3", "f5", "f6", "f7", "f8"], (calls[0].get("or_filters"), ids(body)))

    # 설정 오류 → 검색하지 않고 500 (임계값 규칙과 같음). 응답에 설정 값을 넣지 않는다.
    for label, name, value in (("숨길 값에 큰따옴표", "PUBLIC_SEARCH_HIDDEN_STATES", '종료"(반환)'),
                               ("숨길 값에 역슬래시", "PUBLIC_SEARCH_HIDDEN_STATES", "종료\\(반환)"),
                               ("숨길 값에 제어 문자", "PUBLIC_SEARCH_HIDDEN_STATES", "종\x01료"),
                               ("오래된 행 일수가 숫자 아님", "PUBLIC_SEARCH_STALE_DAYS", "abc"),
                               ("오래된 행 일수가 0", "PUBLIC_SEARCH_STALE_DAYS", "0")):
        for other in FILTER_ENV:
            os.environ.pop(other, None)
        os.environ[name] = value
        code, body = post({"embedding": EMB, "animal_type": "개"})
        check(f"설정 오류 500, 검색 안 함: {label}", code == 500 and not calls and isinstance(body, dict) and "error" in body
              and value not in body["error"], (code, body, len(calls)))
    for name in FILTER_ENV:
        os.environ.pop(name, None)

    # 오래된 행 기준 일수 바꾸기: 300일이면 9월 행도 stale이 아니다(공고일 20260930이 지났으므로 공고 끝남)
    os.environ["PUBLIC_SEARCH_STALE_DAYS"] = "300"
    code, body = post({"embedding": EMB, "animal_type": "개"})
    check("일수 300: 9월 확인 행은 stale이 아니라 공고 끝남", code == 200
          and body["results"][ids(body).index("f7")]["public_status"] == "protecting_notice_ended", statuses(body))
finally:
    for name in FILTER_ENV:
        os.environ.pop(name, None)
    db_mode = "emulate"
rows_to_return = FAKE_ROWS

# 기존 가짜 행(처리 상태·공고일 칸 없음)은 기본값에서도 하나도 빠지지 않는다
warning_capture.messages.clear()
code, body = post({"embedding": EMB, "animal_type": "개"})
check("칸이 없는 행은 거르지 않는다(기존 동작 유지)", ids(body) == ORIGINAL and body["query_info"]["results_count"] == 6
      and no_removed_keys(body["query_info"]) and warning_capture.messages == [], body["query_info"])

# 9. 실제 검색 함수(clip_service)가 만드는 RPC 요청 (2026-11-14)
#    supabase 대신 실제 postgrest 빌더에 가짜 HTTP 전송(httpx.MockTransport)을 붙여 보낸 요청을 그대로 본다. 네트워크 없음.
import types

import httpx
from postgrest import SyncPostgrestClient

RPC_PATH = "/rest/v1/rpc/match_api_animal_data_siglip2"

# 이 절은 쪽 크기 1,000(기본값)을 가정한다. 2026-11-15부터 운영 `.env`에 SUPABASE_API_MAX_ROWS=10000이 있어
# 모듈이 10,000으로 읽으므로, 시험이 `.env`에 따라 달라지지 않게 여기서 1,000으로 고정한다.
import clip_service as clip_service_module  # noqa: E402

clip_service_module.PUBLIC_SEARCH_PAGE_SIZE = 1000


class FakeRpcServer:
    def __init__(self, total, error_codes=None):
        self.rows = [{"desertionno": f"d{i:05d}", "similarity": 1 - i / 100000} for i in range(total)]
        self.requests = []
        # 쪽 시작 위치(offset) → 차례로 낼 PostgreSQL 오류 코드 목록. 다 쓰면 정상 응답.
        self.error_codes = {offset: list(codes) for offset, codes in (error_codes or {}).items()}

    def handle(self, request):
        self.requests.append(request)
        offset = int(request.url.params["offset"])
        limit = int(request.url.params["limit"])
        pending = self.error_codes.get(offset)
        if pending:
            code = pending.pop(0)
            # PostgREST 오류 본문 모양(네 칸 모두 있음). 57014는 HTTP 500으로 온다.
            return httpx.Response(500, json={"code": code, "details": None, "hint": None,
                                             "message": "canceling statement due to statement timeout"})
        return httpx.Response(200, json=self.rows[offset:offset + limit])


def run_real_search(total, error_codes=None, **options):
    server = FakeRpcServer(total, error_codes)
    rows, info = call_real_search(server, **options)
    return rows, info, server.requests


def call_real_search(server, **options):
    postgrest_client = SyncPostgrestClient("http://fake.local/rest/v1")
    postgrest_client.session = httpx.Client(base_url="http://fake.local/rest/v1", transport=httpx.MockTransport(server.handle))
    fake_service = types.SimpleNamespace(supabase=postgrest_client, sido_map={})
    real_search = type(backend.clip_service).search_public_api_by_embedding_siglip2
    return real_search(fake_service, query_embedding=EMB, animal_type="개", match_threshold=0.1, match_count=10000, **options)


rows, info, requests_sent = run_real_search(5)
request = requests_sent[0] if requests_sent else None
check("기본값: 요청 1번, POST, RPC 경로", len(requests_sent) == 1 and request.method == "POST" and request.url.path == RPC_PATH,
      [(r.method, r.url.path) for r in requests_sent])
check("기본값: 쿼리는 지금과 같다(order, offset, limit만. select·or 없음)",
      list(request.url.params.multi_items()) == [("order", "similarity.desc,desertionno.asc"), ("offset", "0"), ("limit", "1000")],
      list(request.url.params.multi_items()))
check("기본값: Prefer 헤더 없음", request.headers.get("prefer") is None, request.headers.get("prefer"))
check("기본값: RPC 인자(본문)는 그대로", json.loads(request.content) == {
    "query_embedding": EMB, "match_threshold": 0.1, "match_count": 10000, "p_org_name_prefix": None, "p_animal_type": "개"})
check("기본값: 행·쪽 수", len(rows) == 5 and info["rpc_pages_fetched"] == 1 and info["results_count"] == 5, info)

groups = pf.postgrest_filter_groups({"hide_ended": True, "hide_notice_ended": True}, "20261114")
columns = list(pf.PUBLIC_SEARCH_RESULT_COLUMNS)
rows, info, requests_sent = run_real_search(1500, or_filters=groups, select_columns=columns)
check("조건·칸 지정: 1500행을 2쪽으로 받는다", len(rows) == 1500 and len(requests_sent) == 2 and info["rpc_pages_fetched"] == 2, (len(rows), len(requests_sent)))
for page_no, request in enumerate(requests_sent):
    params = request.url.params
    check(f"조건·칸 지정 {page_no + 1}쪽: postgrest .select()가 Prefer: return=representation을 붙인다",
          request.headers.get("prefer") == "return=representation", request.headers.get("prefer"))
    check(f"조건·칸 지정 {page_no + 1}쪽: select는 26칸", params.get("select") == ",".join(columns) and len(columns) == 26, params.get("select"))
    check(f"조건·칸 지정 {page_no + 1}쪽: or 조건 2개(AND로 묶임)", params.get_list("or") == [
        "(processstate.is.null,processstate.not.like.종료*)", "(noticeedt.is.null,noticeedt.gte.20261114)"], params.get_list("or"))
    check(f"조건·칸 지정 {page_no + 1}쪽: 순서와 쪽 범위는 그대로", params.get("order") == "similarity.desc,desertionno.asc"
          and params.get("offset") == str(page_no * 1000) and params.get("limit") == "1000", dict(params))
    check(f"조건·칸 지정 {page_no + 1}쪽: 한글 조건은 퍼센트 인코딩으로 보낸다", "종료" not in request.url.query.decode("ascii", "replace")
          and "%EC%A2%85%EB%A3%8C" in request.url.query.decode("ascii").upper(), request.url.query)
check("조건·칸 지정: 행 순서 유지", [r["desertionno"] for r in rows] == [f"d{i:05d}" for i in range(1500)])

# 새 기본 조건(2026-11-15): 실제 postgrest 빌더가 보내는 or 값에 큰따옴표가 그대로 들어가야 한다.
# 따옴표 없이 괄호 든 값을 or 안에 넣으면 PostgREST가 오류 없이 조건을 무시한다(기획 3.2, 실제 DB로 확인).
from urllib.parse import unquote as url_unquote

for label, env, expected_or in (
        ("기본 목록", {}, '(processstate.is.null,processstate.not.in.("종료(반환)"))'),
        ("두 값", {"PUBLIC_SEARCH_HIDDEN_STATES": "종료(반환),종료(자연사)"},
         '(processstate.is.null,processstate.not.in.("종료(반환)","종료(자연사)"))')):
    groups = pf.postgrest_filter_groups(pf.read_filter_settings(env), "20261115")
    rows, info, requests_sent = run_real_search(3, or_filters=groups, select_columns=columns)
    params = requests_sent[0].url.params
    raw_query = requests_sent[0].url.query.decode("ascii")
    raw_or = [part.split("=", 1)[1] for part in raw_query.split("&") if part.startswith("or=")]
    check(f"실제 요청({label}): or 값이 정확히 {expected_or}", params.get_list("or") == [expected_or], params.get_list("or"))
    check(f"실제 요청({label}): 보낸 주소를 퍼센트 디코딩해도 같은 값(따옴표 %22로 인코딩)",
          len(raw_or) == 1 and url_unquote(raw_or[0]) == expected_or and "%22" in raw_or[0].upper(), raw_or)
    check(f"실제 요청({label}): 26칸 select, 순서·쪽 범위 그대로", params.get("select") == ",".join(columns)
          and params.get("order") == "similarity.desc,desertionno.asc" and params.get("offset") == "0" and params.get("limit") == "1000")

rows, info, requests_sent = run_real_search(3, or_filters=[], select_columns=None)
check("빈 조건 목록·칸 없음은 기본값과 같은 요청",
      list(requests_sent[0].url.params.multi_items()) == [("order", "similarity.desc,desertionno.asc"), ("offset", "0"), ("limit", "1000")])
try:
    run_real_search(3, select_columns=["desertionno", ""])
    check("빈 칸 이름은 거부", False)
except ValueError:
    check("빈 칸 이름은 거부", True)

# 9-1. 시간 초과(57014)면 같은 쪽을 한 번 다시 부른다 (2026-11-17, 기획 261117_검색_시간초과_기획.md 1단계)
from postgrest.exceptions import APIError  # noqa: E402

class RetryWarningCapture(logging.Handler):
    def __init__(self):
        super().__init__(level=logging.WARNING)
        self.messages = []

    def emit(self, record):
        if "statement timeout" in record.getMessage():
            self.messages.append(record.getMessage())


service_warnings = RetryWarningCapture()
clip_service_module.logger.addHandler(service_warnings)


def run_expecting(total, error_codes, **options):
    """(행, query_info, 요청들, 오류)를 돌려준다. 오류가 나면 행·query_info는 None."""
    server = FakeRpcServer(total, error_codes)
    try:
        rows, info = call_real_search(server, **options)
        return rows, info, server.requests, None
    except APIError as exc:
        return None, None, server.requests, exc


service_warnings.messages.clear()
rows, info, requests_sent, error = run_expecting(5, {0: ["57014"]}, or_filters=groups, select_columns=columns)
check("57014 한 번 뒤 성공: 결과를 돌려준다", error is None and rows is not None and len(rows) == 5
      and info["results_count"] == 5 and info["rpc_pages_fetched"] == 1, (error, info))
check("57014 한 번 뒤 성공: 그 쪽 요청은 정확히 2번", len(requests_sent) == 2, len(requests_sent))
check("다시 보낸 요청은 첫 요청과 같다(주소·본문·Prefer)", len(requests_sent) == 2
      and str(requests_sent[0].url) == str(requests_sent[1].url) and requests_sent[0].content == requests_sent[1].content
      and requests_sent[0].headers.get("prefer") == requests_sent[1].headers.get("prefer"))
check("다시 시도 경고 1건, 벡터 값이 들어 있지 않다", len(service_warnings.messages) == 1
      and "57014" in service_warnings.messages[0] and "Public search RPC" in service_warnings.messages[0]
      and str(EMB[0]) not in service_warnings.messages[0], service_warnings.messages)

service_warnings.messages.clear()
rows, info, requests_sent, error = run_expecting(1500, {1000: ["57014"]})
check("둘째 쪽만 57014 한 번: 1500행 모두, 요청 3번(둘째 쪽 2번)", error is None and len(rows) == 1500
      and [r.url.params["offset"] for r in requests_sent] == ["0", "1000", "1000"] and info["rpc_pages_fetched"] == 2,
      [r.url.params["offset"] for r in requests_sent])
check("둘째 쪽 다시 시도: 행 순서·중복 없음", rows is not None and [r["desertionno"] for r in rows] == [f"d{i:05d}" for i in range(1500)])

service_warnings.messages.clear()
rows, info, requests_sent, error = run_expecting(5, {0: ["57014", "57014"]})
check("57014 두 번: APIError(57014)를 낸다", isinstance(error, APIError) and str(error.code) == "57014", error)
check("57014 두 번: 요청은 2번에서 멈춘다", len(requests_sent) == 2, len(requests_sent))
check("57014 두 번: 경고는 다시 시도할 때 1건만", len(service_warnings.messages) == 1, service_warnings.messages)

service_warnings.messages.clear()
rows, info, requests_sent, error = run_expecting(5, {0: ["42883"]})
check("다른 코드(42883): 다시 시도하지 않고 오류를 낸다", isinstance(error, APIError) and error.code == "42883"
      and len(requests_sent) == 1 and service_warnings.messages == [], (error, len(requests_sent)))

clip_service_module.logger.removeHandler(service_warnings)

print(f"\n결과: {'모두 통과' if not failures else 'FAIL ' + str(failures)}")
sys.exit(1 if failures else 0)
