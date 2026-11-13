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
# "emulate": 가짜 DB가 or_filters를 PostgREST처럼 적용한다. "ignore": 조건을 무시하고 다 돌려준다(안전장치 시험용).
db_mode = "emulate"
ENDED_GROUP = "processstate.is.null,processstate.not.like.종료*"
NOTICE_GROUP_PREFIX = "noticeedt.is.null,noticeedt.gte."


def emulate_db_filter(rows, or_filters):
    """PostgREST가 두 조건을 해석하는 방식을 흉내 낸다: NULL이면 남김, 아니면 문자열 그대로(공백을 지우지 않고) 비교."""
    kept = []
    for row in rows:
        keep = True
        for group in or_filters or []:
            if group == ENDED_GROUP:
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

# 8. 종료된 동물·공고 기간이 지난 동물 거르기 (2026-11-07, 2026-11-14 DB 조건으로 옮김)
#    DB(가짜)가 먼저 거르고, 파이썬 거르기는 두 번째 안전장치로 남는다. query_info에는 숨긴 개수를 넣지 않는다.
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
REMOVED_INFO_KEYS = ("results_count_before_filter", "hidden_ended", "hidden_notice_ended")
no_removed_keys = lambda info: not any(key in info for key in REMOVED_INFO_KEYS)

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
    warning_capture.messages.clear()
    code, body = post({"embedding": EMB, "animal_type": "개"})
    info = body["query_info"]
    today = pf.korea_today()
    check("거르기 기본값: 검색 함수에 DB 조건 2개(종료·기간, 오늘 날짜)를 넘긴다",
          calls[0]["or_filters"] == [ENDED_GROUP, NOTICE_GROUP_PREFIX + today], calls[0].get("or_filters"))
    check("받을 칸 목록(25칸)을 넘긴다",
          calls[0]["select_columns"] == list(pf.PUBLIC_SEARCH_RESULT_COLUMNS) and len(calls[0]["select_columns"]) == 25,
          calls[0].get("select_columns"))
    check("거르기 기본값: 종료·기간 지난 행이 빠지고 값이 없는 행은 남는다", code == 200 and ids(body) == ["f1", "f5", "f6"], ids(body))
    check("거르기 기본값: query_info는 남은 개수만, 숨긴 개수·거르기 전 개수는 없다",
          info["results_count"] == 3 and no_removed_keys(info), info)
    check("DB가 다 걸렀으면 안전장치 경고 로그가 없다", warning_capture.messages == [], warning_capture.messages)
    check("거르기 기본값: 행 내용은 그대로", body["results"][0] == FILTER_ROWS[0])

    code, body = post({"embedding": EMB, "animal_type": "개", "breed_codes": ["DOG_MALTESE"]})
    check("거른 뒤 품종 우선순위 정렬(말티즈 먼저)과 묶음 개수", code == 200 and ids(body) == ["f5", "f6", "f1"]
          and body["query_info"]["breed_priority_counts"] == [2], (ids(body), body["query_info"]))
    check("품종 우선순위 검색에도 DB 조건과 칸 목록을 넘긴다",
          calls[0]["or_filters"] == [ENDED_GROUP, NOTICE_GROUP_PREFIX + today]
          and calls[0]["select_columns"] == list(pf.PUBLIC_SEARCH_RESULT_COLUMNS))

    # 경계 값 두 개:
    # - b1(앞 공백 낀 '종료'): DB 조건(not.like.종료*)은 통과하고 파이썬 안전장치가 거른다 → 경고 로그.
    # - b2(뒤 공백 낀 지난 날짜 "20200101 "): DB 조건(글자 비교 "20200101 " < 오늘)이 이미 거르므로 안전장치까지 오지 않는다.
    # 안전장치가 실제로 일하는 예는 종료 방향(b1)뿐이다. 공고일 쪽은 앞·뒤 공백, 빈 문자열 모두 글자 비교에서
    # 오늘보다 작아 DB가 먼저 거르거나(파이썬은 남김: 반대 방향 차이) 같게 판정해, "DB 통과 + 파이썬이 거름" 경우가 없다.
    B1 = {"desertionno": "b1", "kindcd": kind("DOG_MIXED"), "similarity": 0.55, "upkindnm": "개", "processstate": " 종료(반환)", "noticeedt": "99991231"}
    B2 = {"desertionno": "b2", "kindcd": kind("DOG_MIXED"), "similarity": 0.50, "upkindnm": "개", "processstate": "보호중", "noticeedt": "20200101 "}
    check("b2(뒤 공백 낀 지난 날짜)는 DB 조건이 거른다(안전장치까지 오지 않음)",
          emulate_db_filter([B2], [ENDED_GROUP, NOTICE_GROUP_PREFIX + today]) == [])
    check("b1(앞 공백 '종료')은 DB 조건을 통과한다",
          emulate_db_filter([B1], [ENDED_GROUP, NOTICE_GROUP_PREFIX + today]) == [B1])
    rows_to_return = FILTER_ROWS + [B1, B2]
    warning_capture.messages.clear()
    code, body = post({"embedding": EMB, "animal_type": "개"})
    check("경계 값: 가짜 DB가 앞 공백 '종료'를 통과시켜도 안전장치가 거른다", code == 200 and ids(body) == ["f1", "f5", "f6"], ids(body))
    check("경계 값: 안전장치가 걸렀으면 경고 로그 1건(종료 1)", len(warning_capture.messages) == 1
          and "ended=1 notice_ended=0" in warning_capture.messages[0], warning_capture.messages)
    check("경계 값: query_info에 숨긴 개수가 없다", body["query_info"]["results_count"] == 3 and no_removed_keys(body["query_info"]), body["query_info"])

    # DB가 조건을 무시해도(옛 DB 동작) 결과는 같다
    rows_to_return = FILTER_ROWS
    db_mode = "ignore"
    warning_capture.messages.clear()
    code, body = post({"embedding": EMB, "animal_type": "개"})
    check("DB가 거르지 않아도 안전장치로 같은 결과", ids(body) == ["f1", "f5", "f6"], ids(body))
    check("DB가 거르지 않으면 경고(종료 2, 기간 1)", len(warning_capture.messages) == 1
          and "ended=2 notice_ended=1 rows_from_db=6" in warning_capture.messages[0], warning_capture.messages)
    db_mode = "emulate"

    os.environ["PUBLIC_SEARCH_HIDE_NOTICE_ENDED"] = "0"
    code, body = post({"embedding": EMB, "animal_type": "개"})
    check("공고 기간 기준만 끄면 DB 조건은 종료 하나, 종료만 빠진다", ids(body) == ["f1", "f3", "f5", "f6"]
          and calls[0]["or_filters"] == [ENDED_GROUP] and body["query_info"]["results_count"] == 4,
          (ids(body), calls[0].get("or_filters"), body["query_info"]))

    os.environ["PUBLIC_SEARCH_HIDE_ENDED"] = "off"
    code, body = post({"embedding": EMB, "animal_type": "개"})
    check("둘 다 끄면 DB 조건 없음, 그대로(순서도)", ids(body) == [r["desertionno"] for r in FILTER_ROWS]
          and calls[0]["or_filters"] == [] and body["query_info"]["results_count"] == 6
          and no_removed_keys(body["query_info"]), (ids(body), calls[0].get("or_filters"), body["query_info"]))
    check("둘 다 꺼도 받을 칸 목록은 넘긴다", calls[0]["select_columns"] == list(pf.PUBLIC_SEARCH_RESULT_COLUMNS))
finally:
    for name in ("PUBLIC_SEARCH_HIDE_ENDED", "PUBLIC_SEARCH_HIDE_NOTICE_ENDED"):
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


class FakeRpcServer:
    def __init__(self, total):
        self.rows = [{"desertionno": f"d{i:05d}", "similarity": 1 - i / 100000} for i in range(total)]
        self.requests = []

    def handle(self, request):
        self.requests.append(request)
        offset = int(request.url.params["offset"])
        limit = int(request.url.params["limit"])
        return httpx.Response(200, json=self.rows[offset:offset + limit])


def run_real_search(total, **options):
    server = FakeRpcServer(total)
    postgrest_client = SyncPostgrestClient("http://fake.local/rest/v1")
    postgrest_client.session = httpx.Client(base_url="http://fake.local/rest/v1", transport=httpx.MockTransport(server.handle))
    fake_service = types.SimpleNamespace(supabase=postgrest_client, sido_map={})
    real_search = type(backend.clip_service).search_public_api_by_embedding_siglip2
    rows, info = real_search(fake_service, query_embedding=EMB, animal_type="개", match_threshold=0.1, match_count=10000, **options)
    return rows, info, server.requests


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
    check(f"조건·칸 지정 {page_no + 1}쪽: select는 25칸", params.get("select") == ",".join(columns), params.get("select"))
    check(f"조건·칸 지정 {page_no + 1}쪽: or 조건 2개(AND로 묶임)", params.get_list("or") == [
        "(processstate.is.null,processstate.not.like.종료*)", "(noticeedt.is.null,noticeedt.gte.20261114)"], params.get_list("or"))
    check(f"조건·칸 지정 {page_no + 1}쪽: 순서와 쪽 범위는 그대로", params.get("order") == "similarity.desc,desertionno.asc"
          and params.get("offset") == str(page_no * 1000) and params.get("limit") == "1000", dict(params))
    check(f"조건·칸 지정 {page_no + 1}쪽: 한글 조건은 퍼센트 인코딩으로 보낸다", "종료" not in request.url.query.decode("ascii", "replace")
          and "%EC%A2%85%EB%A3%8C" in request.url.query.decode("ascii").upper(), request.url.query)
check("조건·칸 지정: 행 순서 유지", [r["desertionno"] for r in rows] == [f"d{i:05d}" for i in range(1500)])

rows, info, requests_sent = run_real_search(3, or_filters=[], select_columns=None)
check("빈 조건 목록·칸 없음은 기본값과 같은 요청",
      list(requests_sent[0].url.params.multi_items()) == [("order", "similarity.desc,desertionno.asc"), ("offset", "0"), ("limit", "1000")])
try:
    run_real_search(3, select_columns=["desertionno", ""])
    check("빈 칸 이름은 거부", False)
except ValueError:
    check("빈 칸 이름은 거부", True)

print(f"\n결과: {'모두 통과' if not failures else 'FAIL ' + str(failures)}")
sys.exit(1 if failures else 0)
