"""public_filters.py 단위 시험 (DB·모델·네트워크 없음).

실행: cd clip-app/backend && .venv/bin/python test_public_filters.py   (실패가 있으면 종료 코드 1)
"""
import datetime as dt
import sys

import public_filters as pf

failures = []


def check(name, condition, detail=""):
    print(("PASS " if condition else "FAIL ") + name + (f"  — {detail}" if detail and not condition else ""))
    if not condition:
        failures.append(name)


# ---- 종료 판정
check("종료(반환) → 종료", pf.is_ended({"processstate": "종료(반환)"}))
check("종료 → 종료", pf.is_ended({"processstate": "종료"}))
check("앞 공백이 있어도 종료(입양)", pf.is_ended({"processstate": " 종료(입양)"}))
check("종료(자연사)·종료(안락사)·종료(기증)", all(pf.is_ended({"processstate": f"종료({kind})"}) for kind in ("자연사", "안락사", "기증")))
check("보호중은 종료가 아니다", not pf.is_ended({"processstate": "보호중"}))
check("공고중은 종료가 아니다", not pf.is_ended({"processstate": "공고중"}))
check("값이 없거나 문자열이 아니면 종료가 아니다", not pf.is_ended({}) and not pf.is_ended({"processstate": None}) and not pf.is_ended({"processstate": 123}))

# ---- 공고 기간 지남
TODAY = "20261107"
check("어제까지면 기간 지남", pf.is_notice_ended({"noticeedt": "20261106"}, TODAY))
check("오늘까지면 아직 지나지 않음", not pf.is_notice_ended({"noticeedt": "20261107"}, TODAY))
check("내일 이후는 지나지 않음", not pf.is_notice_ended({"noticeedt": "20261108"}, TODAY))
check("숫자(int)도 비교", pf.is_notice_ended({"noticeedt": 20261106}, TODAY) and not pf.is_notice_ended({"noticeedt": 20261108}, TODAY))
check("앞뒤 공백을 지우고 비교", pf.is_notice_ended({"noticeedt": " 20261106 "}, TODAY))
for label, value in (("None", None), ("빈 문자열", ""), ("하이픈 형식", "2026-11-06"), ("7자리", "2026110"), ("숫자 아님", "2026110a"),
                     ("bool", True), ("리스트", ["20261106"])):
    check(f"형식이 이상하면(거르지 않음): {label}", not pf.is_notice_ended({"noticeedt": value}, TODAY))
check("칸이 없으면 거르지 않음", not pf.is_notice_ended({}, TODAY))

# ---- 한국 날짜
utc = dt.timezone.utc
check("UTC 14:59:59는 아직 같은 한국 날짜", pf.korea_today(dt.datetime(2026, 11, 6, 14, 59, 59, tzinfo=utc)) == "20261106")
check("UTC 15:00는 한국 날짜가 다음 날", pf.korea_today(dt.datetime(2026, 11, 6, 15, 0, 0, tzinfo=utc)) == "20261107")
check("시간대 없는 값은 UTC로 본다", pf.korea_today(dt.datetime(2026, 11, 6, 15, 0)) == "20261107")
check("한국 시각 그대로(+09:00)", pf.korea_today(dt.datetime(2026, 11, 7, 0, 30, tzinfo=dt.timezone(dt.timedelta(hours=9)))) == "20261107")
check("다른 시간대(-05:00)도 바꿔서 계산", pf.korea_today(dt.datetime(2026, 11, 6, 12, 0, tzinfo=dt.timezone(dt.timedelta(hours=-5)))) == "20261107")
check("now를 안 주면 8자리 숫자", len(pf.korea_today()) == 8 and pf.korea_today().isdigit())

# ---- 거르기
ROWS = [
    {"desertionno": "a", "processstate": "보호중", "noticeedt": "20261120"},      # 남음
    {"desertionno": "b", "processstate": "종료(반환)", "noticeedt": "20261120"},   # 종료
    {"desertionno": "c", "processstate": "보호중", "noticeedt": "20261001"},      # 기간 지남
    {"desertionno": "d", "processstate": "종료(자연사)", "noticeedt": "20261001"},  # 종료 + 기간 지남 → 종료로만 센다
    {"desertionno": "e", "processstate": "보호중", "noticeedt": None},            # 값 없음 → 남음
    {"desertionno": "f", "noticeedt": "bad"},                                     # 칸 없음·형식 이상 → 남음
    {"desertionno": "g", "processstate": "보호중", "noticeedt": "20261107"},      # 오늘까지 → 남음
]
kept, hidden = pf.filter_public_results(ROWS, True, True, TODAY)
check("둘 다 켬: 남는 행과 순서", [r["desertionno"] for r in kept] == ["a", "e", "f", "g"], [r["desertionno"] for r in kept])
check("둘 다 켬: 숨긴 개수(종료 2, 기간 지남 1)", hidden == {"hidden_ended": 2, "hidden_notice_ended": 1}, hidden)
kept, hidden = pf.filter_public_results(ROWS, True, False, TODAY)
check("종료만 거름", [r["desertionno"] for r in kept] == ["a", "c", "e", "f", "g"] and hidden == {"hidden_ended": 2, "hidden_notice_ended": 0}, hidden)
kept, hidden = pf.filter_public_results(ROWS, False, True, TODAY)
check("기간 지남만 거름(종료+기간 지남 행도 기간 지남으로 센다)",
      [r["desertionno"] for r in kept] == ["a", "b", "e", "f", "g"] and hidden == {"hidden_ended": 0, "hidden_notice_ended": 2}, hidden)
kept, hidden = pf.filter_public_results(ROWS, False, False, TODAY)
check("둘 다 끔: 그대로", kept == ROWS and hidden == {"hidden_ended": 0, "hidden_notice_ended": 0})
check("빈 목록", pf.filter_public_results([], True, True, TODAY) == ([], {"hidden_ended": 0, "hidden_notice_ended": 0}))
kept, hidden = pf.filter_public_results(ROWS, True, True, TODAY)
check("행 내용은 바꾸지 않는다(같은 객체)", all(any(row is original for original in ROWS) for row in kept))
check("숨긴 개수 + 남은 개수 = 전체", hidden["hidden_ended"] + hidden["hidden_notice_ended"] + len(kept) == len(ROWS))

# ---- 환경 변수
check("환경 변수가 없으면 둘 다 켬", pf.read_filter_settings({}) == {"hide_ended": True, "hide_notice_ended": True})
check("0이면 종료 기준을 끔", pf.read_filter_settings({"PUBLIC_SEARCH_HIDE_ENDED": "0"}) == {"hide_ended": False, "hide_notice_ended": True})
check("false·OFF·no(공백 포함)도 끔", all(
    pf.read_filter_settings({"PUBLIC_SEARCH_HIDE_NOTICE_ENDED": value})["hide_notice_ended"] is False for value in ("false", "OFF", " no ", "False")))
check("1·true·빈 문자열·알 수 없는 값은 켬", all(
    pf.read_filter_settings({"PUBLIC_SEARCH_HIDE_ENDED": value})["hide_ended"] is True for value in ("1", "true", "", "maybe")))
check("둘 다 끌 수 있다", pf.read_filter_settings({"PUBLIC_SEARCH_HIDE_ENDED": "0", "PUBLIC_SEARCH_HIDE_NOTICE_ENDED": "0"})
      == {"hide_ended": False, "hide_notice_ended": False})

# ---- PostgREST 조건 (2026-11-14)
ON = {"hide_ended": True, "hide_notice_ended": True}
check("둘 다 켬: 종료·기간 조건 2개, 오늘 날짜가 들어간다", pf.postgrest_filter_groups(ON, "20261114") == [
    "processstate.is.null,processstate.not.like.종료*", "noticeedt.is.null,noticeedt.gte.20261114"])
check("종료만 켬", pf.postgrest_filter_groups({"hide_ended": True, "hide_notice_ended": False}, "20261114") == [
    "processstate.is.null,processstate.not.like.종료*"])
check("기간만 켬", pf.postgrest_filter_groups({"hide_ended": False, "hide_notice_ended": True}, "20261114") == [
    "noticeedt.is.null,noticeedt.gte.20261114"])
check("둘 다 끔: 조건 없음", pf.postgrest_filter_groups({"hide_ended": False, "hide_notice_ended": False}, "20261114") == [])
check("read_filter_settings 결과를 그대로 받는다(환경 변수로 끄기 유지)",
      pf.postgrest_filter_groups(pf.read_filter_settings({"PUBLIC_SEARCH_HIDE_NOTICE_ENDED": "0"}), "20261114")
      == ["processstate.is.null,processstate.not.like.종료*"])
for label, bad_today in (("하이픈", "2026-11-14"), ("7자리", "2026111"), ("공백", " 20261114"), ("숫자형", 20261114),
                         ("None", None), ("전각 숫자", "２０２６１１１４"), ("조건 주입", "20261114),or(a.eq.1")):
    try:
        pf.postgrest_filter_groups(ON, bad_today)
        check(f"오늘 날짜가 8자리 숫자가 아니면 거부: {label}", False)
    except ValueError:
        check(f"오늘 날짜가 8자리 숫자가 아니면 거부: {label}", True)
check("korea_today 결과는 그대로 받는다", len(pf.postgrest_filter_groups(ON, pf.korea_today())) == 2)


def postgrest_keeps(row, groups):
    """PostgREST가 두 조건을 해석하는 방식: NULL이면 남김, 아니면 문자열 그대로(공백을 지우지 않고) 비교."""
    for group in groups:
        if group.startswith("processstate."):
            value = row.get("processstate")
            if value is not None and value.startswith("종료"):
                return False
        elif group.startswith("noticeedt."):
            today = group.rsplit(".", 1)[1]
            value = row.get("noticeedt")
            if value is not None and not value >= today:
                return False
    return True


# 형식이 정상인 값(NULL, 앞뒤 공백 없는 처리 상태, 8자리 숫자 공고일)에서는 PostgREST 조건과 파이썬 거르기가 같다
NORMAL_STATES = [None, "보호중", "공고중", "종료(반환)", "종료(입양)", "종료", "", "기타 종료"]
NORMAL_DATES = [None, "20261113", "20261114", "20261115", "20200101", "99991231"]
groups = pf.postgrest_filter_groups(ON, "20261114")
same = all(
    postgrest_keeps({"processstate": state, "noticeedt": date}, groups)
    == bool(pf.filter_public_results([{"processstate": state, "noticeedt": date}], True, True, "20261114")[0])
    for state in NORMAL_STATES for date in NORMAL_DATES)
check("정상 형식 값 전부: PostgREST 조건과 파이썬 거르기가 같은 행을 남긴다", same)
# 형식이 이상한 값에서는 갈라질 수 있다(public_data_format_check.py가 찾는 값)
check("갈라지는 예: 앞 공백 '종료'는 PostgREST가 남기고 파이썬은 거른다",
      postgrest_keeps({"processstate": " 종료(반환)"}, groups) and pf.is_ended({"processstate": " 종료(반환)"}))
check("갈라지는 예: 빈 문자열 공고일은 PostgREST가 거르고 파이썬은 남긴다",
      not postgrest_keeps({"noticeedt": ""}, groups) and not pf.is_notice_ended({"noticeedt": ""}, "20261114"))
check("갈라지는 예: 앞 공백 미래 날짜는 PostgREST가 거르고 파이썬은 남긴다",
      not postgrest_keeps({"noticeedt": " 20261120"}, groups) and not pf.is_notice_ended({"noticeedt": " 20261120"}, "20261114"))


# ---- 받을 칸 목록
cols = pf.PUBLIC_SEARCH_RESULT_COLUMNS
check("받을 칸은 25칸, 중복 없음", len(cols) == 25 and len(set(cols)) == 25, len(cols))
check("서버가 쓰는 칸이 들어 있다(kindcd·processstate·noticeedt·similarity·desertionno)",
      {"kindcd", "processstate", "noticeedt", "similarity", "desertionno"} <= set(cols))
FRONTEND_READS = {"desertionno", "similarity", "age", "colorcd", "kindnm", "sexcd", "specialmark", "upkindnm", "weight",
                  "matched_image_url", "popfile1", "popfile2", "happendt", "happenplace", "neuteryn", "noticesdt",
                  "noticeedt", "processstate", "carenm", "caretel", "careaddr"}
check("프론트엔드가 읽는 칸이 모두 들어 있다", FRONTEND_READS <= set(cols), FRONTEND_READS - set(cols))
check("빠지는 칸은 화면이 쓰지 않는 10칸", not ({"kindfullnm", "rfidcd", "careregno", "careownernm", "etcbigo", "updtm",
                                            "api_data_retrieved_at", "db_created_at", "db_updated_at", "matched_image_slot"} & set(cols)))


# ---- 빌더에 붙이기 (가짜 빌더)
class FakeBuilder:
    def __init__(self):
        self.ops = []

    def select(self, columns):
        self.ops.append(("select", columns))
        return self

    def or_(self, group):
        self.ops.append(("or", group))
        return self


builder = FakeBuilder()
check("옵션이 없으면 빌더를 건드리지 않는다", pf.apply_search_request_options(builder) is builder and builder.ops == [])
builder = FakeBuilder()
pf.apply_search_request_options(builder, or_filters=[], select_columns=[])
check("빈 목록도 건드리지 않는다", builder.ops == [])
builder = FakeBuilder()
pf.apply_search_request_options(builder, or_filters=["a.is.null,a.eq.1", "b.is.null"], select_columns=("x", "y"))
check("칸은 쉼표로 한 번, 조건은 하나씩", builder.ops == [("select", "x,y"), ("or", "a.is.null,a.eq.1"), ("or", "b.is.null")], builder.ops)
for label, kwargs in (("빈 칸 이름", {"select_columns": ["x", " "]}), ("문자열 아닌 칸", {"select_columns": ["x", 1]}),
                      ("빈 조건", {"or_filters": [""]}), ("문자열 아닌 조건", {"or_filters": [None]})):
    try:
        pf.apply_search_request_options(FakeBuilder(), **kwargs)
        check(f"잘못된 옵션 거부: {label}", False)
    except ValueError:
        check(f"잘못된 옵션 거부: {label}", True)

print()
if failures:
    print(f"실패 {len(failures)}개: {failures}")
    sys.exit(1)
print("모두 통과")
