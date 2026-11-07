"""api_to_db.py 순수 함수 단위 시험 (DB·GPU·네트워크 없음).

실행: cd clip-app/backend && .venv/bin/python test_api_to_db.py   (실패가 있으면 종료 코드 1)
"""
import sys

import api_to_db as a
import backfill_siglip2_embeddings as bf

failures = []


def check(name, condition, detail=""):
    print(("PASS " if condition else "FAIL ") + name + (f"  — {detail}" if detail and not condition else ""))
    if not condition:
        failures.append(name)


def raises(function, *args, error=Exception, **kwargs):
    try:
        function(*args, **kwargs)
    except error:
        return True
    except Exception:
        return False
    return False


# ---- 메타데이터 매핑
api_item = {
    "desertionNo": "411302202600489", "happenDt": "20260907", "happenPlace": "서울", "kindCd": "[개] 믹스견",
    "upKindCd": "417000", "upKindNm": "개", "kindNm": "믹스견", "colorCd": "흰색", "age": "2025(년생)", "weight": "5(Kg)",
    "noticeNo": "경기-2026-01", "noticeSdt": "20260908", "noticeEdt": "20260918",
    "popfile1": "http://x/1.jpg", "popfile2": "http://x/2.jpg", "rfidCd": "", "processState": "보호중",
    "sexCd": "M", "neuterYn": "N", "specialMark": "순함", "careRegNo": "1", "careNm": "보호소", "careTel": "02",
    "careAddr": "주소", "careOwnerNm": "소장", "orgNm": "서울특별시", "etcBigo": "", "updTm": "2026-09-07 17:00:00.0",
}
mapped = a.map_api_item(api_item)
check("매핑: desertion_no", mapped["desertion_no"] == "411302202600489")
check("매핑: kind_full_nm은 kindFullNm이 없으면 kindCd", mapped["kind_full_nm"] == "[개] 믹스견")
check("매핑: kind_full_nm은 kindFullNm이 있으면 그 값", a.map_api_item({**api_item, "kindFullNm": "전체"})["kind_full_nm"] == "전체")
check("매핑: up_kind_cd는 upKindCd, 없으면 upkindCd",
      mapped["up_kind_cd"] == "417000"
      and a.map_api_item({"desertionNo": "1", "upkindCd": "422400"})["up_kind_cd"] == "422400")
check("매핑: 숫자 desertionNo도 문자열로", a.map_api_item({"desertionNo": 123})["desertion_no"] == "123")
check("매핑: desertionNo가 없거나 빈 문자열이면 None",
      a.map_api_item({})["desertion_no"] is None and a.map_api_item({"desertionNo": ""})["desertion_no"] is None)
check("매핑: 빠진 항목은 None", a.map_api_item({"desertionNo": "1"})["popfile1"] is None)
check("db_column 규칙", a.db_column("happen_dt") == "happendt" and a.db_column("care_owner_nm") == "careownernm"
      and a.db_column("popfile1") == "popfile1")

row = a.to_db_columns(mapped)
check("DB 열: desertionno와 메타데이터 27개", row["desertionno"] == "411302202600489" and len(row) == 1 + len(a.METADATA_KEYS))
check("DB 열: kind_full_nm은 넣지 않는다", "kindfullnm" not in row and "kind_full_nm" not in row)
check("DB 열: 이름 변환(processstate, noticeedt, updtm)", row["processstate"] == "보호중" and row["noticeedt"] == "20260918"
      and row["updtm"] == "2026-09-07 17:00:00.0")
check("DB 열: SigLIP 1 칸이 없다", "image_embedding" not in row and "image_embedding_2" not in row)

# ---- API 응답 해석
ok_body = {"response": {"header": {"resultCode": "00", "resultMsg": "NORMAL SERVICE."},
                        "body": {"items": {"item": [{"desertionNo": "1"}, {"desertionNo": "2"}]}, "totalCount": 25}}}
items, total = a.parse_api_response(ok_body)
check("응답: 항목 리스트와 전체 개수", len(items) == 2 and total == 25)
single = {"response": {"header": {"resultCode": "00"}, "body": {"items": {"item": {"desertionNo": "9"}}, "totalCount": "1"}}}
items, total = a.parse_api_response(single)
check("응답: 항목이 하나(dict)면 리스트로", items == [{"desertionNo": "9"}] and total == 1)
empty = {"response": {"header": {"resultCode": "00"}, "body": {"items": "", "totalCount": 0}}}
check("응답: items가 빈 문자열이면 빈 리스트", a.parse_api_response(empty) == ([], 0))
check("응답: 결과 코드가 00이 아니면 ApiError",
      raises(a.parse_api_response, {"response": {"header": {"resultCode": "30", "resultMsg": "KEY ERROR"}}}, error=a.ApiError))
check("응답: totalCount가 숫자가 아니면 None",
      a.parse_api_response({"response": {"header": {"resultCode": "00"}, "body": {"items": "", "totalCount": "abc"}}})[1] is None)
check("응답: 형식이 이상해도 ApiError(KeyError 아님)", raises(a.parse_api_response, {}, error=a.ApiError))

# ---- 중복 제거
dup = a.dedupe_items([{"desertion_no": "1", "x": 1}, {"desertion_no": "1", "x": 2}, {"desertion_no": None}, {"desertion_no": None}, {"desertion_no": "2"}])
check("중복 제거: 같은 번호는 처음 것만, 번호 없는 항목은 그대로", [d.get("x") for d in dup[:1]] == [1] and len(dup) == 4)


# ---- 처리 계획
def existing_row(url1="http://x/1.jpg", url2="http://x/2.jpg", status1="completed", status2="completed"):
    return {"desertionno": "1", "popfile1": url1, "popfile2": url2,
            "image_embedding_siglip2_status": status1, "image_embedding_2_siglip2_status": status2}


new_both = a.plan_item({"desertion_no": "1", "popfile1": "http://x/1.jpg", "popfile2": "http://x/2.jpg"}, None)
check("계획: 새 행은 insert, 사진 1·2 모두", new_both["action"] == "insert" and [e["slot"] for e in new_both["embed"]] == [1, 2])
new_one = a.plan_item({"desertion_no": "1", "popfile1": "http://x/1.jpg", "popfile2": ""}, None)
check("계획: 사진 2 주소가 없으면 사진 1만", new_one["action"] == "insert" and [e["slot"] for e in new_one["embed"]] == [1])
check("계획: 사진 1이 없으면 저장 안 함", a.plan_item({"desertion_no": "1", "popfile1": " ", "popfile2": "http://x/2.jpg"}, None)["action"] == "skip_no_photo")
check("계획: 번호가 없으면 건너뜀", a.plan_item({"desertion_no": None, "popfile1": "http://x/1.jpg"}, None)["action"] == "skip_invalid")

same = a.plan_item({"desertion_no": "1", "popfile1": "http://x/1.jpg", "popfile2": "http://x/2.jpg"}, existing_row())
check("계획: 주소 같고 completed면 메타만 갱신(사진 안 받음)", same["action"] == "refresh" and same["embed"] == [])
changed = a.plan_item({"desertion_no": "1", "popfile1": "http://x/NEW.jpg", "popfile2": "http://x/2.jpg"}, existing_row())
check("계획: 사진 1 주소가 바뀌면 사진 1만 다시", [(e["slot"], e["url_changed"]) for e in changed["embed"]] == [(1, True)])
pending = a.plan_item({"desertion_no": "1", "popfile1": "http://x/1.jpg", "popfile2": "http://x/2.jpg"}, existing_row(status2="pending"))
check("계획: 사진 2가 pending이면 사진 2를 계산", [(e["slot"], e["url_changed"]) for e in pending["embed"]] == [(2, False)])
failed_same = a.plan_item({"desertion_no": "1", "popfile1": "http://x/1.jpg", "popfile2": "http://x/2.jpg"}, existing_row(status2="failed"))
check("계획: 같은 주소에서 이미 failed면 다시 시도하지 않음", failed_same["embed"] == [])
failed_changed = a.plan_item({"desertion_no": "1", "popfile1": "http://x/1.jpg", "popfile2": "http://x/NEW2.jpg"}, existing_row(status2="failed"))
check("계획: failed였어도 주소가 바뀌면 다시", [e["slot"] for e in failed_changed["embed"]] == [2])
no_url = a.plan_item({"desertion_no": "1", "popfile1": "http://x/1.jpg", "popfile2": None}, existing_row(status2="pending"))
check("계획: API에 사진 2 주소가 없으면 사진 2는 건드리지 않음", no_url["embed"] == [])

# ---- 새 행·갱신 값
vec = [0.0] * bf.EMBEDDING_DIM
vec[0] = 1.0
slot1 = bf.build_success_update(1, vec, "2026-11-07T00:00:00+00:00")
slot2_failed = bf.build_failure_update(2, "HTTPError: 404")
insert_row = a.build_insert_row(mapped, {1: slot1, 2: slot2_failed}, "2026-11-07T00:00:00+00:00")
check("새 행: 수집 시각과 SigLIP 2 사진 1 칸", insert_row["api_data_retrieved_at"] == "2026-11-07T00:00:00+00:00"
      and insert_row["image_embedding_siglip2_status"] == "completed" and len(insert_row["image_embedding_siglip2"]) == 1152)
check("새 행: 사진 2 실패 기록", insert_row["image_embedding_2_siglip2_status"] == "failed"
      and insert_row["image_embedding_2_siglip2_error"] == "HTTPError: 404")
check("새 행: SigLIP 1 칸과 db_created_at이 없다", all(key not in insert_row for key in
      ("image_embedding", "image_embedding_2", "image_embedding_2_status", "db_created_at", "db_updated_at")))
insert_one = a.build_insert_row(mapped, {1: slot1}, "t")
check("새 행: 사진 2 결과가 없으면(일시 오류) SigLIP 2 사진 2 칸을 쓰지 않는다(DB 기본값 pending)",
      "image_embedding_2_siglip2_status" not in insert_one and "image_embedding_2_siglip2" not in insert_one)

update = a.build_existing_update(mapped, {}, "2026-11-07T00:00:00+00:00")
check("갱신: 메타데이터와 시각만, desertionno는 없다", "desertionno" not in update and update["processstate"] == "보호중"
      and update["db_updated_at"] == "2026-11-07T00:00:00+00:00" and update["api_data_retrieved_at"] == "2026-11-07T00:00:00+00:00")
check("갱신: 사진 주소는 API 값이 있을 때 갱신", update["popfile1"] == "http://x/1.jpg" and update["popfile2"] == "http://x/2.jpg")
no_photo_map = {**mapped, "popfile1": "", "popfile2": None}
update2 = a.build_existing_update(no_photo_map, {}, "t")
check("갱신: API 사진 주소가 비면 기존 주소를 지우지 않는다", "popfile1" not in update2 and "popfile2" not in update2)
update3 = a.build_existing_update(mapped, {1: slot1}, "t")
check("갱신: 슬롯 값 합침", update3["image_embedding_siglip2_status"] == "completed")
check("갱신: SigLIP 1 칸을 건드리지 않는다", all(key not in update3 for key in ("image_embedding", "image_embedding_2")))

old = {"processstate": "보호중", "noticeedt": "20260918", "image_embedding_siglip2": "[1,2]", "api_data_retrieved_at": "x", "extra": 1}
before = a.before_values(old, {"processstate": "종료", "image_embedding_siglip2": [1], "api_data_retrieved_at": "y", "other": 1})
check("되돌리기 값: 갱신하는 칸의 옛 값만, 벡터 칸은 뺀다",
      before == {"processstate": "보호중", "api_data_retrieved_at": "x"}, before)

# ---- 비밀값 가리기
secret = "ab+/cd==Zz"
text = f"HTTPError for url: https://x?serviceKey={secret}&a=1 and https://x?serviceKey=ab%2B%2FcdZz"
check("비밀값 가리기: 원문", "ab+/cd" not in a.redact_secret(f"key={secret}", secret))
from urllib.parse import quote, quote_plus
check("비밀값 가리기: URL 인코딩형", secret not in a.redact_secret(f"url?k={quote(secret, safe='')}", secret)
      and quote(secret, safe="") not in a.redact_secret(f"url?k={quote(secret, safe='')}", secret))
check("비밀값 가리기: quote_plus형", quote_plus(secret) not in a.redact_secret(f"url?k={quote_plus(secret)}", secret))
check("비밀값 가리기: 비밀값이 없으면 그대로", a.redact_secret("abc", None) == "abc" and a.redact_secret("abc", "") == "abc")

# ---- 환경 변수·명령줄
check("행 수: 1000", a.get_public_api_num_rows("1000") == 1000)
check("행 수: 정수가 아니면 ValueError", raises(a.get_public_api_num_rows, "abc", error=ValueError))
check("행 수: 0이면 ValueError", raises(a.get_public_api_num_rows, "0", error=ValueError))
check("key_range", a.key_range(["20260909", None, "20260901"]) == ("20260901", "20260909") and a.key_range([None]) == (None, None))
args = a.parse_args([])
check("명령줄 기본값: 점검 모드, 1쪽", not args.apply and args.page == 1 and args.num_rows is None and args.limit is None)
args = a.parse_args(["--apply", "--limit", "10", "--num-rows", "500", "--page", "2"])
check("명령줄: --apply --limit 10 --num-rows 500 --page 2", args.apply and args.limit == 10 and args.num_rows == 500 and args.page == 2)
check("명령줄: --num-rows 1001은 오류", raises(a.parse_args, ["--num-rows", "1001"], error=SystemExit))
check("명령줄: --page 0은 오류", raises(a.parse_args, ["--page", "0"], error=SystemExit))
check("명령줄: --limit 0은 오류", raises(a.parse_args, ["--limit", "0"], error=SystemExit))

# ---- 검토 지적 반영: 주소 변경 보호, None 덮어쓰기 방지, 되돌리기 값
import json
import os
import tempfile
import types
from pathlib import Path

import numpy as np
import requests


def http_error(status):
    response = requests.Response()
    response.status_code = status
    return requests.HTTPError(response=response)


check("주소가 바뀌었는데 결과가 없는 칸은 hold(사진 1)", a.held_photo_slots(
    [{"slot": 1, "url_changed": True}, {"slot": 2, "url_changed": False}], {}) == {1})
check("주소가 바뀌고 결과(성공·영구 실패)가 있으면 hold 안 함", a.held_photo_slots(
    [{"slot": 1, "url_changed": True}], {1: {"x": 1}}) == set())
check("주소가 안 바뀐 pending 칸은 hold 대상이 아님", a.held_photo_slots([{"slot": 2, "url_changed": False}], {}) == set())
held_update = a.build_existing_update(mapped, {}, "t", {1})
check("hold된 칸의 사진 주소는 갱신하지 않는다(사진 2는 갱신)", "popfile1" not in held_update and held_update["popfile2"] == "http://x/2.jpg")
none_update = a.build_existing_update({**mapped, "rfid_cd": None, "etc_bigo": "", "org_nm": None}, {}, "t")
check("API 값이 None인 메타데이터는 갱신하지 않는다", "rfidcd" not in none_update and "orgnm" not in none_update)
check("빈 문자열은 그대로 쓴다(값이 비었다는 뜻)", none_update["etcbigo"] == "")
columns = set(a.existing_select_columns().split(","))
check("되돌리기용 읽기 칸에 상태·오류·시각이 있고 벡터 칸은 없다",
      {"image_embedding_siglip2_status", "image_embedding_siglip2_error", "image_embedding_siglip2_created_at",
       "image_embedding_2_siglip2_status", "image_embedding_2_siglip2_error", "image_embedding_2_siglip2_created_at"} <= columns
      and "image_embedding_siglip2" not in columns and "image_embedding_2_siglip2" not in columns and "image_embedding" not in columns)

# ---- embed_slots (가짜 사진 받기)
bf.REQUEST_PAUSE_SECONDS = 0
UNIT = np.zeros(bf.EMBEDDING_DIM, dtype=np.float32)
UNIT[0] = 1.0


def fake_embed(session, service, url):
    if "ok" in url:
        return UNIT
    if "404" in url:
        raise http_error(404)
    if "429" in url:
        raise http_error(429)
    if "interrupt" in url:
        raise KeyboardInterrupt()
    raise requests.Timeout("slow")


real_embed = bf.embed_from_url
bf.embed_from_url = fake_embed
try:
    updates, outcomes, stop = a.embed_slots(None, None, [{"slot": 1, "url": "http://x/ok1", "url_changed": False}], bf.BlockedGuard())
    check("embed_slots: 성공 값", updates[1]["image_embedding_siglip2_status"] == "completed" and outcomes[1] == "completed" and not stop)
    updates, outcomes, stop = a.embed_slots(None, None, [{"slot": 1, "url": "http://x/404", "url_changed": True}], bf.BlockedGuard())
    check("embed_slots: 주소가 바뀐 칸의 영구 실패는 옛 벡터를 지운다(None)",
          updates[1]["image_embedding_siglip2_status"] == "failed" and updates[1]["image_embedding_siglip2"] is None)
    updates, _, _ = a.embed_slots(None, None, [{"slot": 2, "url": "http://x/404", "url_changed": False}], bf.BlockedGuard())
    check("embed_slots: 주소가 같은 칸의 영구 실패는 벡터 칸을 건드리지 않는다",
          updates[2]["image_embedding_2_siglip2_status"] == "failed" and "image_embedding_2_siglip2" not in updates[2])
    updates, outcomes, _ = a.embed_slots(None, None, [{"slot": 1, "url": "http://x/slow", "url_changed": True}], bf.BlockedGuard())
    check("embed_slots: 일시 오류는 기록하지 않는다", updates == {} and outcomes[1] == bf.RETRY)
    guard = bf.BlockedGuard(3)
    stops = [a.embed_slots(None, None, [{"slot": 1, "url": "http://x/429", "url_changed": False}], guard)[2] for _ in range(3)]
    check("embed_slots: 403/429 연속 3번째에 멈춤 신호", stops == [False, False, True] and
          a.embed_slots(None, None, [{"slot": 1, "url": "http://x/429", "url_changed": True}], bf.BlockedGuard())[0] == {})
finally:
    bf.embed_from_url = real_embed

# ---- run() 전체 흐름 (가짜 API·DB·사진·GPU)


class FakeTable:
    def __init__(self, calls):
        self.calls = calls
        self.pending = None

    def insert(self, row):
        self.pending = ("insert", row, None)
        return self

    def update(self, row):
        self.pending = ("update", row, None)
        return self

    def eq(self, column, value):
        if self.pending:
            self.pending = (self.pending[0], self.pending[1], (column, value))
        return self

    def execute(self):
        if self.pending:
            self.calls.append(self.pending)
        return types.SimpleNamespace(data=[{"ok": 1}], count=0)


class FakeClient:
    def __init__(self):
        self.calls = []

    def table(self, name):
        assert name == a.TARGET_TABLE_NAME, name
        return FakeTable(self.calls)


def api_item_for(number, photo1=None, photo2=None, **extra):
    return {"desertionNo": number, "popfile1": photo1, "popfile2": photo2, "processState": "보호중", "kindCd": "[개] 믹스견", **extra}


def existing_for(number, url1, url2, status1="completed", status2="completed"):
    return {"desertionno": number, "popfile1": url1, "popfile2": url2, "processstate": "보호중",
            "image_embedding_siglip2_status": status1, "image_embedding_2_siglip2_status": status2}


def run_scenario(api_items, existing_map, argv, behavior=fake_embed):
    client, loads, embeds = FakeClient(), [], []
    originals = (bf.get_client, a.fetch_page, a.fetch_existing, a.count_table_rows, bf.embed_from_url, a.make_session,
                 sys.modules.get("siglip2_service"))
    fake_module = types.ModuleType("siglip2_service")
    fake_module.get_siglip2_service = lambda: (loads.append(1) or object())
    bf.get_client = lambda: client
    a.fetch_page = lambda session, key, rows, page: (api_items, len(api_items))
    a.fetch_existing = lambda c, ids: {k: v for k, v in existing_map.items() if k in ids}
    a.count_table_rows = lambda c: 1234
    bf.embed_from_url = lambda session, service, url: (embeds.append(url) or behavior(session, service, url))
    a.make_session = lambda: object()
    sys.modules["siglip2_service"] = fake_module
    os.environ["PUBLIC_API_SERVICE_KEY"] = "test-key"
    log_path = Path(tempfile.mkdtemp()) / "log.json"
    code, error = None, None
    try:
        code = a.run(a.parse_args(argv + ["--log", str(log_path)]))
    except BaseException as caught:
        error = caught
    finally:
        bf.get_client, a.fetch_page, a.fetch_existing, a.count_table_rows, bf.embed_from_url, a.make_session = originals[:6]
        if originals[6] is None:
            sys.modules.pop("siglip2_service", None)
        else:
            sys.modules["siglip2_service"] = originals[6]
    log = json.loads(log_path.read_text(encoding="utf-8")) if log_path.exists() else None
    return {"code": code, "error": error, "client": client, "loads": loads, "embeds": embeds, "log": log}


E1 = existing_for("E1", "http://x/E1_ok_1.jpg", "http://x/E1_ok_2.jpg")
E2 = existing_for("E2", "http://x/E2_ok_1.jpg", "http://x/E2_ok_2.jpg", status2="pending")
check_items = [api_item_for("N1", "http://x/N1_ok_1.jpg", "http://x/N1_ok_2.jpg"),
               api_item_for("E1", "http://x/E1_ok_1.jpg", "http://x/E1_ok_2.jpg", processState="종료(반환)"),
               api_item_for("E2", "http://x/E2_ok_1.jpg", "http://x/E2_ok_2.jpg")]

result = run_scenario(check_items, {"E1": E1, "E2": E2}, [])
check("점검 모드: DB 쓰기 호출 0번", result["client"].calls == [] and result["code"] == 0, result["client"].calls)
check("점검 모드: 사진 받기 0번, GPU 모델 안 올림", result["embeds"] == [] and result["loads"] == [])
check("점검 모드: 계획 요약(새 1, 있음 2)과 로그 완료 표시", result["log"]["plan_summary"]["insert"] == 1
      and result["log"]["plan_summary"]["refresh"] == 2 and result["log"]["finished"] is True and result["log"]["photos_planned"] == 3)

apply_items = [
    api_item_for("N1", "http://x/N1_ok_1.jpg", "http://x/N1_ok_2.jpg"),                  # 새 행: 둘 다 성공 → INSERT
    api_item_for("N2", "http://x/N2_404_1.jpg", None),                                    # 새 행: 사진 1 영구 실패 → 저장 안 함
    api_item_for("N3", "http://x/N3_slow_1.jpg", None),                                   # 새 행: 사진 1 일시 오류 → 저장 안 함
    api_item_for("N4", "http://x/N4_ok_1.jpg", "http://x/N4_404_2.jpg"),                  # 새 행: 사진 2 실패 → 저장하고 failed 기록
    api_item_for("E1", "http://x/E1_ok_1.jpg", "http://x/E1_ok_2.jpg", processState="종료(반환)"),  # 있는 행: 메타만 갱신
    api_item_for("E3", "http://x/E3_slow_NEW.jpg", "http://x/E3_ok_2.jpg"),               # 있는 행: 사진 1 주소 바뀜 + 일시 오류
]
E3 = existing_for("E3", "http://x/E3_ok_OLD.jpg", "http://x/E3_ok_2.jpg")
result = run_scenario(apply_items, {"E1": E1, "E3": E3}, ["--apply"])
calls = result["client"].calls
inserts = [c for c in calls if c[0] == "insert"]
updates_made = [c for c in calls if c[0] == "update"]
check("apply: INSERT는 N1·N4 두 행뿐", sorted(c[1]["desertionno"] for c in inserts) == ["N1", "N4"], [c[1]["desertionno"] for c in inserts])
n1 = next(c[1] for c in inserts if c[1]["desertionno"] == "N1")
check("apply: 새 행에 SigLIP 2 벡터 1152·completed, SigLIP 1 칸 없음",
      len(n1["image_embedding_siglip2"]) == 1152 and n1["image_embedding_siglip2_status"] == "completed"
      and len(n1["image_embedding_2_siglip2"]) == 1152 and all(key not in n1 for key in
      ("image_embedding", "image_embedding_2", "image_embedding_2_status", "db_created_at")))
n4 = next(c[1] for c in inserts if c[1]["desertionno"] == "N4")
check("apply: 사진 2 영구 실패는 저장하고 failed 기록", n4["image_embedding_2_siglip2_status"] == "failed"
      and "image_embedding_2_siglip2" not in n4 and n4["image_embedding_siglip2_status"] == "completed")
check("apply: 사진 1이 실패·일시 오류인 새 행은 저장하지 않는다", all(c[1]["desertionno"] not in ("N2", "N3") for c in inserts))
check("apply: UPDATE는 E1·E3 두 행뿐, 조건은 desertionno",
      sorted(c[2][1] for c in updates_made) == ["E1", "E3"] and all(c[2][0] == "desertionno" for c in updates_made))
e1_update = next(c[1] for c in updates_made if c[2][1] == "E1")
check("apply: E1은 사진을 다시 받지 않고 처리 상태만 갱신", "http://x/E1_ok_1.jpg" not in result["embeds"]
      and e1_update["processstate"] == "종료(반환)" and "image_embedding_siglip2" not in e1_update)
e3_update = next(c[1] for c in updates_made if c[2][1] == "E3")
check("apply: 주소가 바뀌었는데 일시 오류면 사진 1 주소와 벡터를 건드리지 않는다(검토 지적 1)",
      "popfile1" not in e3_update and "image_embedding_siglip2" not in e3_update
      and "image_embedding_siglip2_status" not in e3_update and e3_update["popfile2"] == "http://x/E3_ok_2.jpg")
e3_event = next(e for e in result["log"]["events"] if e["desertionno"] == "E3")
check("apply: 로그에 hold 기록과 갱신 전 값", e3_event.get("photo_url_held_slots") == [1] and e3_event["before"]["popfile2"] == "http://x/E3_ok_2.jpg")
check("apply: GPU 모델을 한 번 올림, 로그 완료 표시, 종료 코드 0", result["loads"] == [1] and result["log"]["finished"] is True and result["code"] == 0)
check("apply: 요약 숫자", result["log"]["counts"]["inserted"] == 2 and result["log"]["counts"]["refreshed"] == 2
      and result["log"]["counts"]["photo1_failed"] == 1 and result["log"]["counts"]["photo1_retry"] == 1, result["log"]["counts"])

only_refresh = run_scenario([api_item_for("E1", "http://x/E1_ok_1.jpg", "http://x/E1_ok_2.jpg")], {"E1": E1}, ["--apply"])
check("apply: 사진이 필요 없으면 GPU 모델을 올리지 않고 메타데이터만 갱신(검토 지적 4)",
      only_refresh["loads"] == [] and only_refresh["embeds"] == [] and len(only_refresh["client"].calls) == 1 and only_refresh["code"] == 0)

limited = run_scenario(apply_items, {"E1": E1, "E3": E3}, ["--apply", "--limit", "1"])
check("--limit 1: 처음 항목(N1)만 처리", [c[1]["desertionno"] for c in limited["client"].calls if c[0] == "insert"] == ["N1"]
      and len(limited["client"].calls) == 1)

interrupted = run_scenario([api_item_for("N1", "http://x/N1_ok_1.jpg", "http://x/N1_ok_2.jpg"),
                            api_item_for("N9", "http://x/N9_interrupt_1.jpg", None)], {}, ["--apply"])
check("중간에 끊겨도 로그가 남고 끝나지 않았다고 표시(검토 지적 3)", isinstance(interrupted["error"], KeyboardInterrupt)
      and interrupted["log"] is not None and interrupted["log"]["finished"] is False
      and [e["desertionno"] for e in interrupted["log"]["events"]] == ["N1"] and interrupted["log"]["counts"]["inserted"] == 1)

blocked_items = [api_item_for(f"B{i}", f"http://x/B{i}_429_1.jpg", None) for i in range(5)]
blocked = run_scenario(blocked_items, {}, ["--apply"])
check("403/429가 연속 3번이면 멈추고 종료 코드 2, 저장 없음", blocked["code"] == 2 and blocked["client"].calls == []
      and len(blocked["embeds"]) == 3 and blocked["log"]["stopped"] is True)

# ---- SigLIP 1이 코드에서 빠졌는지(소스 검사)
source = open(a.__file__, encoding="utf-8").read()
check("소스: SigLIP 1 모델 로딩이 없다", "AutoModel" not in source and "clip_model" not in source and "clip_processor" not in source)
check("소스: torch를 직접 쓰지 않는다(SigLIP 2는 siglip2_service가 맡는다)", "import torch" not in source and "from transformers" not in source)

print()
if failures:
    print(f"실패 {len(failures)}개: {failures}")
    sys.exit(1)
print("모두 통과")
