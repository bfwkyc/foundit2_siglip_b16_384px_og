"""public_data_format_check.py 시험 (DB·네트워크 없음. 가짜 클라이언트를 쓴다).

실행: cd clip-app/backend && .venv/bin/python test_public_data_format_check.py   (실패가 있으면 종료 코드 1)
"""
import json
import os
import sys
import tempfile

import public_data_format_check as fc
import public_filters as pf

failures = []


def check(name, condition, detail=""):
    print(("PASS " if condition else "FAIL ") + name + (f"  — {detail}" if detail and not condition else ""))
    if not condition:
        failures.append(name)


# ---- 한 행 판정
check("정상 행은 문제 없음", fc.row_issues({"processstate": "보호중", "noticeedt": "20261120"}) == [])
check("NULL은 문제 아님", fc.row_issues({"processstate": None, "noticeedt": None}) == [] and fc.row_issues({}) == [])
check("종료 상태 자체는 문제 아님", fc.row_issues({"processstate": "종료(반환)", "noticeedt": "20200101"}) == [])
check("앞 공백 '종료'는 문제(옛 스위치를 켜면 DB는 남기고 파이썬은 거름)", fc.row_issues({"processstate": " 종료(입양)"}) == ["processstate_ended_after_strip"])
check("탭·줄바꿈 앞 '종료'도 문제", fc.row_issues({"processstate": "\t종료"}) == ["processstate_ended_after_strip"]
      and fc.row_issues({"processstate": "\n종료(입양)"}) == ["processstate_ended_after_strip"])
for label, value in (("뒤 공백 종료(숨길 값 아님)", "종료(입양) "), ("앞 공백 보호중", " 보호중"), ("뒤 공백 보호중", "보호중 "), ("탭 보호중", "\t보호중")):
    check(f"판정이 같은 공백은 문제가 아니고 참고 개수: {label}",
          fc.row_issues({"processstate": value}) == [] and fc.row_info({"processstate": value}) == ["processstate_other_outer_space"])
check("공백 없는 값은 참고 항목도 없음", fc.row_info({"processstate": "보호중"}) == [] and fc.row_info({"processstate": None}) == []
      and fc.row_info({"processstate": "종료(반환)"}) == [])
check("문제로 센 처리 상태 공백은 참고 공백으로 다시 세지 않는다",
      "processstate_other_outer_space" not in fc.row_info({"processstate": " 종료"})
      and "processstate_other_outer_space" not in fc.row_info({"processstate": "종료(반환) "}))

# ---- 숨길 상태 목록과 갈라지는 값 (2026-11-15)
check("뒤 공백 '종료(반환)'은 문제(DB not.in은 남기고 파이썬은 숨김)",
      fc.row_issues({"processstate": "종료(반환) "}) == ["processstate_hidden_after_strip"])
check("앞 공백 '종료(반환)'은 두 문제(옛 종료 검사와 숨길 상태 검사)",
      fc.row_issues({"processstate": " 종료(반환)"}) == ["processstate_ended_after_strip", "processstate_hidden_after_strip"])
check("숨길 목록을 넘기면 그 목록으로 본다", fc.row_issues({"processstate": "종료(자연사) "}, ["종료(자연사)"]) == ["processstate_hidden_after_strip"]
      and fc.row_issues({"processstate": "종료(반환) "}, ["종료(자연사)"]) == [])
check("숨길 목록이 비면 숨길 상태 문제는 없다", fc.row_issues({"processstate": "종료(반환) "}, []) == [])
check("숨길 값 그대로는 문제 아님", fc.row_issues({"processstate": "종료(반환)"}) == [])

# ---- 상태 코드 표에 없는 값(참고)
for value in ("공고중", "종료", "종료(기타)", " 반환 "):
    check(f"모르는 처리 상태는 참고 processstate_unknown: {value!r}", "processstate_unknown" in fc.row_info({"processstate": value})
          and fc.row_issues({"processstate": value}) == [], fc.row_info({"processstate": value}))
for value in ("보호중", "종료(입양)", "종료(기증)", "종료(방사)", "종료(자연사)", "종료(안락사)", "종료(반환)", " 보호중", None, "", "  ", 1):
    check(f"아는 값·NULL·빈 값·문자열 아님은 processstate_unknown 아님: {value!r}", "processstate_unknown" not in fc.row_info({"processstate": value}))
check("처리 상태가 문자열이 아님", fc.row_issues({"processstate": 1}) == ["processstate_not_text"])
check("빈 처리 상태는 문제 아님(두 쪽 모두 남김)", fc.row_issues({"processstate": ""}) == [])
check("공고일 빈 문자열", fc.row_issues({"noticeedt": ""}) == ["noticeedt_empty"])
check("공고일 공백만", fc.row_issues({"noticeedt": "   "}) == ["noticeedt_empty"])
check("공고일 앞 공백", fc.row_issues({"noticeedt": " 20261120"}) == ["noticeedt_outer_space"])
check("공고일 뒤 공백", fc.row_issues({"noticeedt": "20261120 "}) == ["noticeedt_outer_space"])
for label, value in (("하이픈", "2026-11-20"), ("7자리", "2026112"), ("9자리", "202611200"), ("글자", "2026112a"),
                     ("전각 숫자", "２０２６１１２０"), ("공백 낀 7자리", " 2026112")):
    check(f"공고일 8자리 숫자 아님: {label}", fc.row_issues({"noticeedt": value}) == ["noticeedt_not_8_digits"], fc.row_issues({"noticeedt": value}))
check("공고일이 문자열이 아님", fc.row_issues({"noticeedt": 20261120}) == ["noticeedt_not_text"])
check("한 행에 두 문제", fc.row_issues({"processstate": " 종료", "noticeedt": ""}) == ["processstate_ended_after_strip", "noticeedt_empty"])


# ---- 문제 없다고 판정한 값은 PostgREST 조건과 파이썬 거르기가 같은 행을 남긴다(도구의 존재 이유)
def postgrest_keeps(row, today):
    state, notice = row.get("processstate"), row.get("noticeedt")
    if state is not None and state.startswith("종료"):
        return False
    if notice is not None and not notice >= today:
        return False
    return True


STATES = [None, "", "보호중", "종료(반환)", "종료", " 종료(반환)", "종료 ", "\t종료", "공고중 "]
DATES = [None, "", " ", "20261113", "20261114", "20261115", " 20261120", "20261120 ", " 20200101", "2026-11-20",
         "99991231", "2026112", "２０２６１１２０", "abcdefgh"]
TODAY = "20261114"
mismatch_flagged, mismatch_unflagged, unflagged = 0, [], 0
for state in STATES:
    for date in DATES:
        row = {"processstate": state, "noticeedt": date}
        python_keeps = bool(pf.filter_public_results([row], True, True, TODAY)[0])
        differs = python_keeps != postgrest_keeps(row, TODAY)
        if fc.row_issues(row):
            mismatch_flagged += differs
        else:
            unflagged += 1
            if differs:
                mismatch_unflagged.append(row)
check("문제 없다고 본 값에서는 두 거르기가 항상 같다", unflagged > 0 and mismatch_unflagged == [], mismatch_unflagged)
check("갈라지는 값은 모두 문제로 잡힌다(갈라지는 예가 실제로 있음)", mismatch_flagged > 0, mismatch_flagged)
# 처리 상태 쪽 문제는 거짓 경보가 아니다: 문제로 센 값은 공고일이 정상이어도 실제로 갈라진다
ps_flagged = [s for s in STATES if s is not None and fc.row_issues({"processstate": s})]
check("처리 상태 문제 값은 모두 실제로 갈라진다", ps_flagged and all(
    bool(pf.filter_public_results([{"processstate": s, "noticeedt": "20261120"}], True, True, TODAY)[0])
    != postgrest_keeps({"processstate": s, "noticeedt": "20261120"}, TODAY) for s in ps_flagged), ps_flagged)
# 공고일 문제 값은 날짜에 따라(오늘이 언제냐에 따라) 갈라질 수 있다: 빈 문자열·앞 공백 미래 날짜·하이픈 날짜
for value in ("", " ", " 20261120", "2026-11-20"):
    row = {"processstate": "보호중", "noticeedt": value}
    check(f"공고일 문제 값 {value!r}은 실제로 갈라지는 오늘 날짜가 있다",
          bool(pf.filter_public_results([row], True, True, TODAY)[0]) != postgrest_keeps(row, TODAY))


# 새 기본 규칙(숨길 상태 목록만, 2026-11-15): DB는 processstate.not.in.("종료(반환)")로 원래 값을 정확히 비교한다.
def postgrest_keeps_hidden(row, hidden_states):
    state = row.get("processstate")
    return state is None or state not in hidden_states


HIDDEN = ["종료(반환)"]
STATES_NEW = STATES + ["종료(반환) ", "\t종료(반환)", "종료(입양)", "종료(반환)x"]
mismatch_unflagged, flagged_and_differs, flagged = [], 0, 0
for state in STATES_NEW:
    row = {"processstate": state, "noticeedt": "20200101"}
    python_keeps = bool(pf.filter_public_results([row], False, False, TODAY, hidden_states=HIDDEN)[0])
    differs = python_keeps != postgrest_keeps_hidden(row, HIDDEN)
    if "processstate_hidden_after_strip" in fc.row_issues(row, HIDDEN):
        flagged += 1
        flagged_and_differs += differs
    elif differs:
        mismatch_unflagged.append(state)
check("새 기본 규칙: processstate_hidden_after_strip가 아닌 값에서는 두 거르기가 같다", mismatch_unflagged == [], mismatch_unflagged)
check("새 기본 규칙: processstate_hidden_after_strip로 센 값은 모두 실제로 갈라진다(거짓 경보 없음)",
      flagged > 0 and flagged_and_differs == flagged, (flagged, flagged_and_differs))

# ---- 묶어 세기
ROWS = [
    {"desertionno": "a", "processstate": "보호중", "noticeedt": "20261120"},
    {"desertionno": "b", "processstate": " 종료(반환)", "noticeedt": "20261120"},
    {"desertionno": "c", "processstate": "보호중", "noticeedt": ""},
    {"desertionno": "d", "processstate": None, "noticeedt": None},
    {"desertionno": "e", "processstate": "보호중 ", "noticeedt": " 20261120"},
    {"desertionno": "f", "processstate": "보호중", "noticeedt": "2026-11-20"},
]
summary = fc.summarize(ROWS, sample_limit=1)
check("검사 행 수", summary["rows_checked"] == 6)
check("문제 행 수(한 행 여러 문제는 한 번)", summary["rows_with_issues"] == 4, summary["rows_with_issues"])
check("종류별 개수(e의 '보호중 '은 문제가 아님, b는 옛 종료·숨길 상태 두 문제)", summary["counts"] == {
    "processstate_ended_after_strip": 1, "processstate_hidden_after_strip": 1, "processstate_not_text": 0, "noticeedt_empty": 1,
    "noticeedt_outer_space": 1, "noticeedt_not_8_digits": 1, "noticeedt_not_text": 0}, summary["counts"])
check("참고 개수: 판정이 같은 처리 상태 공백 1(e), 모르는 상태 0", summary["info_counts"] == {
    "processstate_other_outer_space": 1, "processstate_unknown": 0}, summary["info_counts"])
check("예시는 종류별 sample_limit개까지, 없는 종류는 뺀다", summary["samples"] == {
    "processstate_ended_after_strip": ["b"], "processstate_hidden_after_strip": ["b"], "noticeedt_empty": ["c"],
    "noticeedt_outer_space": ["e"], "noticeedt_not_8_digits": ["f"], "processstate_other_outer_space": ["e"]}, summary["samples"])
check("요약에 쓴 숨길 목록을 남긴다(기본값)", summary["hidden_states"] == ["종료(반환)"] and summary["processstate_unknown_values"] == {})
UNKNOWN_ROWS = [{"desertionno": "u1", "processstate": "공고중"}, {"desertionno": "u2", "processstate": " 공고중"},
                {"desertionno": "u3", "processstate": "종료(기타)"}, {"desertionno": "u4", "processstate": "보호중"},
                {"desertionno": "u5", "processstate": "종료(반환) "}]
unknown_summary = fc.summarize(UNKNOWN_ROWS, sample_limit=5)
check("모르는 상태: 개수 3, 값 종류별 개수(공백 지운 값), 많은 순",
      unknown_summary["info_counts"]["processstate_unknown"] == 3
      and unknown_summary["processstate_unknown_values"] == {"공고중": 2, "종료(기타)": 1}
      and list(unknown_summary["processstate_unknown_values"]) == ["공고중", "종료(기타)"]
      and unknown_summary["samples"]["processstate_unknown"] == ["u1", "u2", "u3"], unknown_summary)
check("모르는 상태만 있으면 종료 코드 0, 뒤 공백 '종료(반환)'은 문제로 1",
      fc.exit_code(fc.summarize(UNKNOWN_ROWS[:4])) == 0 and fc.exit_code(unknown_summary) == 1
      and unknown_summary["counts"]["processstate_hidden_after_strip"] == 1)
custom = fc.summarize(UNKNOWN_ROWS, hidden_states=[])
check("숨길 목록이 비면 뒤 공백 '종료(반환)'은 문제가 아니다", custom["counts"]["processstate_hidden_after_strip"] == 0
      and custom["hidden_states"] == [] and fc.exit_code(custom) == 0, custom["counts"])
only_info = fc.summarize([{"desertionno": "x", "processstate": "보호중 ", "noticeedt": "20261120"}])
check("참고 항목만 있으면 종료 코드 0", only_info["rows_with_issues"] == 0 and only_info["info_counts"]["processstate_other_outer_space"] == 1
      and fc.exit_code(only_info) == 0)
check("NULL 개수", summary["processstate_null"] == 1 and summary["noticeedt_null"] == 1)
check("문제 있으면 종료 코드 1", fc.exit_code(summary) == 1)
check("문제 없으면 종료 코드 0", fc.exit_code(fc.summarize(ROWS[:1] + ROWS[3:4])) == 0)
check("빈 표는 0", fc.exit_code(fc.summarize([])) == 0)
check("오류가 있으면 종료 코드 2", fc.exit_code({**fc.summarize([]), "error": "x"}) == 2)
check("요약은 JSON으로 바꿀 수 있다", isinstance(json.dumps(summary, ensure_ascii=False), str))


# ---- 쪽 단위 읽기 (가짜 supabase 클라이언트: 읽기만, Max Rows로 자름)
class FakeQuery:
    def __init__(self, client):
        self.client = client
        self.ops = []
        self.range_args = None
        self.count_mode = None

    def select(self, columns, count=None):
        self.ops.append(("select", columns))
        self.count_mode = count
        return self

    def order(self, column, desc=False):
        self.ops.append(("order", column, desc))
        return self

    def range(self, start, end):
        self.range_args = (start, end)
        return self

    def limit(self, n):
        self.ops.append(("limit", n))
        return self

    def execute(self):
        self.client.queries.append(self)
        class Response:
            pass
        response = Response()
        if self.count_mode == "exact":
            response.data = self.client.rows[:1]
            response.count = self.client.reported_count if self.client.reported_count is not None else len(self.client.rows)
        else:
            start, end = self.range_args
            response.data = self.client.rows[start:end + 1][: self.client.max_rows]
            response.count = None
        return response


class FakeClient:
    def __init__(self, rows, max_rows=1000, reported_count=None):
        self.rows = rows
        self.max_rows = max_rows
        self.reported_count = reported_count
        self.queries = []
        self.tables = []

    def table(self, name):
        self.tables.append(name)
        return FakeQuery(self)


many = [{"desertionno": f"{i:06d}", "processstate": "보호중", "noticeedt": "20261120"} for i in range(2226)]
many[1500]["processstate"] = " 종료(반환)"
client = FakeClient(many)
summary = fc.run(client, page_size=1000)
page_queries = [q for q in client.queries if q.count_mode is None]
check("2,226행을 1000행 쪽 3번으로 모두 읽는다", summary["rows_checked"] == 2226 and [q.range_args for q in page_queries]
      == [(0, 999), (1000, 1999), (2000, 2999)], [q.range_args for q in page_queries])
check("공공 표만 읽는다", set(client.tables) == {fc.TABLE} and fc.TABLE == "api_animal_data_siglip_b_16_384px")
check("필요한 세 칸만, desertionno 순서로", all(q.ops == [("select", "desertionno,processstate,noticeedt"), ("order", "desertionno", False)]
                                          for q in page_queries), page_queries[0].ops)
check("1000번째 뒤의 문제 행도 찾는다", summary["counts"]["processstate_ended_after_strip"] == 1
      and summary["samples"]["processstate_ended_after_strip"] == ["001500"])
check("전체 행 수와 같으면 오류 없음, 종료 코드 1(문제 행 있음)", "error" not in summary and summary["table_row_count"] == 2226 and fc.exit_code(summary) == 1)

client = FakeClient(many, max_rows=500)
summary = fc.run(client, page_size=1000)
check("서버 Max Rows가 쪽 크기보다 작아 잘리면 오류(종료 코드 2)", summary["rows_checked"] == 500 and "error" in summary and fc.exit_code(summary) == 2, summary.get("error"))
summary = fc.run(FakeClient(many, max_rows=500), page_size=500)
check("쪽 크기를 맞추면 모두 읽는다", summary["rows_checked"] == 2226 and "error" not in summary)
summary = fc.run(FakeClient(many[:10], reported_count=None))
check("정상 10행", summary["rows_checked"] == 10 and fc.exit_code(summary) == 0)


# ---- main: .env를 읽지 않도록 클라이언트 만들기를 바꿔서 흐름만 본다
original_make_client = fc.make_client
try:
    fc.make_client = lambda: FakeClient(many)
    with tempfile.TemporaryDirectory() as folder:
        out = os.path.join(folder, "result.json")
        code = fc.main(["--json", out, "--samples", "3"])
        with open(out, encoding="utf-8") as file:
            saved = json.load(file)
    check("main: 문제 행이 있으면 1, JSON 저장", code == 1 and saved["rows_checked"] == 2226 and saved["rows_with_issues"] == 1, (code, saved.get("rows_with_issues")))
    with tempfile.TemporaryDirectory() as folder:
        code = fc.main(["--json", os.path.join(folder, "no_such_dir", "result.json")])
    check("main: --json 파일을 쓰지 못하면 2", code == 2, code)
    check("main: 기본 숨길 목록을 요약에 남긴다", saved["hidden_states"] == ["종료(반환)"]
          and saved["counts"]["processstate_hidden_after_strip"] == 1, saved.get("hidden_states"))

    saved_env = os.environ.get("PUBLIC_SEARCH_HIDDEN_STATES")
    try:
        os.environ["PUBLIC_SEARCH_HIDDEN_STATES"] = "종료(자연사)"
        with tempfile.TemporaryDirectory() as folder:
            out = os.path.join(folder, "result.json")
            code = fc.main(["--json", out])
            with open(out, encoding="utf-8") as file:
                saved = json.load(file)
        check("main: 숨길 목록을 read_filter_settings(환경 변수)로 읽는다", saved["hidden_states"] == ["종료(자연사)"]
              and saved["counts"]["processstate_hidden_after_strip"] == 0 and code == 1, (code, saved.get("hidden_states")))
        os.environ["PUBLIC_SEARCH_HIDDEN_STATES"] = '종료"(반환)'
        check("main: 숨길 목록 설정 오류는 2", fc.main([]) == 2)
    finally:
        if saved_env is None:
            os.environ.pop("PUBLIC_SEARCH_HIDDEN_STATES", None)
        else:
            os.environ["PUBLIC_SEARCH_HIDDEN_STATES"] = saved_env

    def broken():
        raise RuntimeError("connection failed")

    fc.make_client = broken
    check("main: 연결 오류는 2", fc.main([]) == 2)
finally:
    fc.make_client = original_make_client

print(f"\n결과: {'모두 통과' if not failures else 'FAIL ' + str(failures)}")
sys.exit(1 if failures else 0)
