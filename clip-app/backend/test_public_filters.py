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
check("둘 다 켬: 숨긴 개수(종료 2, 기간 지남 1)", hidden == {"hidden_ended": 2, "hidden_state": 0, "hidden_notice_ended": 1}, hidden)
kept, hidden = pf.filter_public_results(ROWS, True, False, TODAY)
check("종료만 거름", [r["desertionno"] for r in kept] == ["a", "c", "e", "f", "g"] and hidden == {"hidden_ended": 2, "hidden_state": 0, "hidden_notice_ended": 0}, hidden)
kept, hidden = pf.filter_public_results(ROWS, False, True, TODAY)
check("기간 지남만 거름(종료+기간 지남 행도 기간 지남으로 센다)",
      [r["desertionno"] for r in kept] == ["a", "b", "e", "f", "g"] and hidden == {"hidden_ended": 0, "hidden_state": 0, "hidden_notice_ended": 2}, hidden)
kept, hidden = pf.filter_public_results(ROWS, False, False, TODAY)
check("둘 다 끔: 그대로", kept == ROWS and hidden == {"hidden_ended": 0, "hidden_state": 0, "hidden_notice_ended": 0})
check("빈 목록", pf.filter_public_results([], True, True, TODAY) == ([], {"hidden_ended": 0, "hidden_state": 0, "hidden_notice_ended": 0}))
kept, hidden = pf.filter_public_results(ROWS, True, True, TODAY)
check("행 내용은 바꾸지 않는다(같은 객체)", all(any(row is original for original in ROWS) for row in kept))
check("숨긴 개수 + 남은 개수 = 전체", hidden["hidden_ended"] + hidden["hidden_notice_ended"] + len(kept) == len(ROWS))

# ---- 환경 변수 (2026-11-15: 옛 두 스위치 기본 끔, 숨길 상태 목록 기본 `종료(반환)`)
check("환경 변수가 없으면 옛 스위치는 끔, 숨길 목록은 종료(반환)",
      pf.read_filter_settings({}) == {"hide_ended": False, "hide_notice_ended": False, "hidden_states": ["종료(반환)"]},
      pf.read_filter_settings({}))
check("1이면 종료 기준을 켬", pf.read_filter_settings({"PUBLIC_SEARCH_HIDE_ENDED": "1"})
      == {"hide_ended": True, "hide_notice_ended": False, "hidden_states": ["종료(반환)"]})
check("1·true·ON·yes(공백 포함)는 켬", all(
    pf.read_filter_settings({"PUBLIC_SEARCH_HIDE_NOTICE_ENDED": value})["hide_notice_ended"] is True for value in ("1", "true", "ON", " yes ", "True")))
check("0·false·빈 문자열·알 수 없는 값은 끔", all(
    pf.read_filter_settings({"PUBLIC_SEARCH_HIDE_ENDED": value})["hide_ended"] is False for value in ("0", "false", "", "maybe", "off")))
check("둘 다 켤 수 있다(옛 동작)", pf.read_filter_settings({"PUBLIC_SEARCH_HIDE_ENDED": "1", "PUBLIC_SEARCH_HIDE_NOTICE_ENDED": "1"})
      == {"hide_ended": True, "hide_notice_ended": True, "hidden_states": ["종료(반환)"]})
check("os.environ을 읽는다(인자 없음)", set(pf.read_filter_settings()) == {"hide_ended", "hide_notice_ended", "hidden_states"})

# ---- 숨길 상태 목록 읽기
HS = "PUBLIC_SEARCH_HIDDEN_STATES"
check("키 없음 → 기본 목록", pf.parse_hidden_states(None) == ["종료(반환)"])
check("빈 값 → 빈 목록(아무것도 숨기지 않음)", pf.read_filter_settings({HS: ""})["hidden_states"] == [])
check("공백만·쉼표만 → 빈 목록", pf.parse_hidden_states("   ") == [] and pf.parse_hidden_states(" , ,") == [])
check("여러 값·앞뒤 공백을 지운다", pf.parse_hidden_states(" 종료(반환) ,종료(자연사),  종료(안락사)")
      == ["종료(반환)", "종료(자연사)", "종료(안락사)"])
check("빈 항목은 버리고 같은 값은 한 번만", pf.parse_hidden_states("종료(반환),,종료(반환), ") == ["종료(반환)"])
check("값 안의 공백은 그대로 둔다", pf.parse_hidden_states("기타 종료") == ["기타 종료"])
for label, raw in (("큰따옴표", '종료"(반환)'), ("따옴표로 감싼 값", '"종료(반환)"'), ("역슬래시", "종료\\(반환)"),
                   ("탭", "종료\t(반환)"), ("줄바꿈", "종료(반환)\n종료(입양)"), ("NUL", "종료\x00"), ("DEL", "종료\x7f"),
                   ("C1 제어 문자(가운데)", "종\x85료"), ("두 번째 값만 잘못", "종료(반환),종료\"")):
    try:
        pf.read_filter_settings({HS: raw})
        check(f"설정 오류: {label}", False)
    except pf.FilterConfigError:
        check(f"설정 오류: {label}", True)
check("FilterConfigError는 ValueError의 한 종류", issubclass(pf.FilterConfigError, ValueError))
try:
    pf.parse_hidden_states(123)
    check("문자열이 아니면 설정 오류", False)
except pf.FilterConfigError:
    check("문자열이 아니면 설정 오류", True)

# ---- 오래된 행 기준 일수
check("일수: 키 없음·빈 값 → 3", pf.read_stale_days({}) == 3.0 and pf.read_stale_days({"PUBLIC_SEARCH_STALE_DAYS": " "}) == 3.0)
check("일수: 정수·소수", pf.read_stale_days({"PUBLIC_SEARCH_STALE_DAYS": "7"}) == 7.0
      and pf.read_stale_days({"PUBLIC_SEARCH_STALE_DAYS": " 1.5 "}) == 1.5)
for bad in ("abc", "0", "-1", "nan", "inf", "3651", "3일"):
    try:
        pf.read_stale_days({"PUBLIC_SEARCH_STALE_DAYS": bad})
        check(f"일수 설정 오류: {bad!r}", False)
    except pf.FilterConfigError:
        check(f"일수 설정 오류: {bad!r}", True)

# ---- 보낼 행 수 (2026-11-15, 기획 5절 (c))
MR = "PUBLIC_SEARCH_MAX_RESULTS"
check("보낼 행 수: 기본 1000, 상한 100000", pf.DEFAULT_MAX_RESULTS == 1000 and pf.MAX_RESULTS_LIMIT == 100000 and pf.MAX_RESULTS_ENV == MR)
check("보낼 행 수: 키 없음·빈 값·공백·0 → 1000", all(pf.read_max_results(env) == 1000 for env in ({}, {MR: ""}, {MR: "  "}, {MR: "0"}, {MR: "000"})))
check("보낼 행 수: 정수(앞뒤 공백 지움)·1·상한", pf.read_max_results({MR: " 50 "}) == 50 and pf.read_max_results({MR: "1"}) == 1
      and pf.read_max_results({MR: "100000"}) == 100000)
check("보낼 행 수: 결과는 int", isinstance(pf.read_max_results({MR: "20"}), int))
for bad in ("abc", "-1", "+5", "1.5", "1e3", "100001", "1_000", "1,000", "１０００", "5개"):
    try:
        pf.read_max_results({MR: bad})
        check(f"보낼 행 수 설정 오류: {bad!r}", False)
    except pf.FilterConfigError:
        check(f"보낼 행 수 설정 오류: {bad!r}", True)
check("보낼 행 수: os.environ을 읽는다(인자 없음)", isinstance(pf.read_max_results(), int))

# ---- PostgREST 조건 (2026-11-14)
ON = {"hide_ended": True, "hide_notice_ended": True}
check("둘 다 켬: 종료·기간 조건 2개, 오늘 날짜가 들어간다", pf.postgrest_filter_groups(ON, "20261114") == [
    "processstate.is.null,processstate.not.like.종료*", "noticeedt.is.null,noticeedt.gte.20261114"])
check("종료만 켬", pf.postgrest_filter_groups({"hide_ended": True, "hide_notice_ended": False}, "20261114") == [
    "processstate.is.null,processstate.not.like.종료*"])
check("기간만 켬", pf.postgrest_filter_groups({"hide_ended": False, "hide_notice_ended": True}, "20261114") == [
    "noticeedt.is.null,noticeedt.gte.20261114"])
check("둘 다 끔: 조건 없음", pf.postgrest_filter_groups({"hide_ended": False, "hide_notice_ended": False}, "20261114") == [])
check("read_filter_settings 기본값: 반환만 숨기는 조건 하나(값은 큰따옴표로 감쌈)",
      pf.postgrest_filter_groups(pf.read_filter_settings({}), "20261114")
      == ['processstate.is.null,processstate.not.in.("종료(반환)")'], pf.postgrest_filter_groups(pf.read_filter_settings({}), "20261114"))
check("숨길 값 여러 개: 쉼표로 이어 각각 큰따옴표",
      pf.postgrest_filter_groups(pf.read_filter_settings({HS: "종료(반환), 종료(자연사)"}), "20261114")
      == ['processstate.is.null,processstate.not.in.("종료(반환)","종료(자연사)")'])
check("숨길 목록이 비면 조건 없음", pf.postgrest_filter_groups(pf.read_filter_settings({HS: ""}), "20261114") == [])
check("옛 스위치 둘 다 켬 + 기본 목록: 세 조건(합집합으로 숨김, 숨길 상태 → 종료 → 기간 순)",
      pf.postgrest_filter_groups(pf.read_filter_settings({"PUBLIC_SEARCH_HIDE_ENDED": "1", "PUBLIC_SEARCH_HIDE_NOTICE_ENDED": "1"}), "20261114")
      == ['processstate.is.null,processstate.not.in.("종료(반환)")', "processstate.is.null,processstate.not.like.종료*",
          "noticeedt.is.null,noticeedt.gte.20261114"])
check("옛 스위치 둘 다 켬 + 빈 목록: 옛 조건 두 개와 똑같다",
      pf.postgrest_filter_groups(pf.read_filter_settings({"PUBLIC_SEARCH_HIDE_ENDED": "1", "PUBLIC_SEARCH_HIDE_NOTICE_ENDED": "1", HS: ""}), "20261114")
      == ["processstate.is.null,processstate.not.like.종료*", "noticeedt.is.null,noticeedt.gte.20261114"])
for label, bad_states in (("큰따옴표", ['종료"']), ("역슬래시", ["a\\b"]), ("앞뒤 공백", [" 종료(반환)"]), ("빈 값", [""]), ("문자열 아님", [1])):
    try:
        pf.postgrest_filter_groups({"hidden_states": bad_states}, "20261114")
        check(f"조건 만들기도 잘못된 숨길 값을 거부: {label}", False)
    except pf.FilterConfigError:
        check(f"조건 만들기도 잘못된 숨길 값을 거부: {label}", True)
for label, bad_today in (("하이픈", "2026-11-14"), ("7자리", "2026111"), ("공백", " 20261114"), ("숫자형", 20261114),
                         ("None", None), ("전각 숫자", "２０２６１１１４"), ("조건 주입", "20261114),or(a.eq.1")):
    try:
        pf.postgrest_filter_groups(ON, bad_today)
        check(f"오늘 날짜가 8자리 숫자가 아니면 거부: {label}", False)
    except ValueError:
        check(f"오늘 날짜가 8자리 숫자가 아니면 거부: {label}", True)
check("korea_today 결과는 그대로 받는다", len(pf.postgrest_filter_groups(ON, pf.korea_today())) == 2)


NOT_IN_PREFIX = "processstate.is.null,processstate.not.in.("


def postgrest_keeps(row, groups):
    """PostgREST가 두 조건을 해석하는 방식: NULL이면 남김, 아니면 문자열 그대로(공백을 지우지 않고) 비교."""
    for group in groups:
        if group.startswith(NOT_IN_PREFIX):
            # processstate.not.in.("a","b"): 원래 값이 목록과 정확히 같으면 거른다(공백을 지우지 않음)
            listed = group[len(NOT_IN_PREFIX):-1]
            values = [part[1:-1] for part in listed.split(",")]
            assert all(part.startswith('"') and part.endswith('"') for part in listed.split(",")), group
            value = row.get("processstate")
            if value is not None and value in values:
                return False
        elif group.startswith("processstate."):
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

# 새 기본 규칙(숨길 상태 목록)도 정상 형식 값에서는 PostgREST 조건과 파이썬 거르기가 같다. 설정 조합 네 가지 모두.
STATE_VALUES = NORMAL_STATES + ["종료(자연사)", "종료(기증)", "종료(반환)x", "보호중(반환)"]
for env in ({}, {HS: "종료(반환),종료(자연사)"}, {"PUBLIC_SEARCH_HIDE_ENDED": "1"},
            {"PUBLIC_SEARCH_HIDE_ENDED": "1", "PUBLIC_SEARCH_HIDE_NOTICE_ENDED": "1"}, {HS: ""}):
    settings = pf.read_filter_settings(env)
    env_groups = pf.postgrest_filter_groups(settings, "20261114")
    same = all(
        postgrest_keeps({"processstate": state, "noticeedt": date}, env_groups)
        == bool(pf.filter_public_results([{"processstate": state, "noticeedt": date}], settings["hide_ended"],
                                         settings["hide_notice_ended"], "20261114", hidden_states=settings["hidden_states"])[0])
        for state in STATE_VALUES for date in NORMAL_DATES)
    check(f"정상 형식 값 전부, 설정 {env}: DB 조건과 파이썬 거르기가 같은 행을 남긴다", same)
default_groups = pf.postgrest_filter_groups(pf.read_filter_settings({}), "20261114")
check("갈라지는 예: 앞뒤 공백 낀 '종료(반환)'은 PostgREST가 남기고 파이썬은 거른다(경고 대상)",
      all(postgrest_keeps({"processstate": v}, default_groups) and pf.is_hidden_state({"processstate": v}, ["종료(반환)"])
          for v in (" 종료(반환)", "종료(반환) ", "\t종료(반환)")))

# ---- 숨길 상태 판정·거르기
check("숨길 상태: 정확히 같으면 숨김, 공백 지운 값으로 비교", pf.is_hidden_state({"processstate": "종료(반환)"}, ["종료(반환)"])
      and pf.is_hidden_state({"processstate": " 종료(반환) "}, ["종료(반환)"]))
check("숨길 상태: 다른 값·NULL·문자열 아님·빈 목록은 숨기지 않음",
      not pf.is_hidden_state({"processstate": "종료(입양)"}, ["종료(반환)"]) and not pf.is_hidden_state({}, ["종료(반환)"])
      and not pf.is_hidden_state({"processstate": None}, ["종료(반환)"]) and not pf.is_hidden_state({"processstate": 1}, ["종료(반환)"])
      and not pf.is_hidden_state({"processstate": "종료(반환)"}, []) and not pf.is_hidden_state({"processstate": "종료"}, ["종료(반환)"]))
kept, hidden = pf.filter_public_results(ROWS, False, False, TODAY, hidden_states=["종료(반환)"])
check("새 기본값: 반환만 빠지고 나머지(자연사·기간 지남 포함)는 남는다",
      [r["desertionno"] for r in kept] == ["a", "c", "d", "e", "f", "g"]
      and hidden == {"hidden_ended": 0, "hidden_state": 1, "hidden_notice_ended": 0}, (kept, hidden))
kept, hidden = pf.filter_public_results(ROWS, True, True, TODAY, hidden_states=["종료(반환)"])
check("옛 스위치 + 기본 목록: 옛 동작과 같은 행, 한 행은 한 번만(종료가 먼저)",
      [r["desertionno"] for r in kept] == ["a", "e", "f", "g"]
      and hidden == {"hidden_ended": 2, "hidden_state": 0, "hidden_notice_ended": 1}, hidden)
kept, hidden = pf.filter_public_results(ROWS, False, True, TODAY, hidden_states=["종료(반환)"])
check("기간 스위치 + 기본 목록: 합집합, 반환은 숨길 상태로 센다",
      [r["desertionno"] for r in kept] == ["a", "e", "f", "g"]
      and hidden == {"hidden_ended": 0, "hidden_state": 1, "hidden_notice_ended": 2}, hidden)


# ---- 받을 칸 목록 (2026-11-15 26칸)
cols = pf.PUBLIC_SEARCH_RESULT_COLUMNS
check("받을 칸은 26칸, 중복 없음", len(cols) == 26 and len(set(cols)) == 26, len(cols))
check("서버가 쓰는 칸이 들어 있다(kindcd·processstate·noticeedt·similarity·desertionno·api_data_retrieved_at)",
      {"kindcd", "processstate", "noticeedt", "similarity", "desertionno", "api_data_retrieved_at"} <= set(cols))
check("앞 25칸은 2026-11-14 목록 그대로, 마지막에 api_data_retrieved_at", cols[-1] == "api_data_retrieved_at" and cols[:25] == (
    "desertionno", "happendt", "happenplace", "upkindnm", "kindnm", "colorcd", "age", "weight",
    "noticeno", "noticesdt", "noticeedt", "popfile1", "popfile2", "processstate", "sexcd", "neuteryn",
    "specialmark", "carenm", "caretel", "careaddr", "orgnm", "similarity", "matched_image_url", "kindcd", "upkindcd"))
FRONTEND_READS = {"desertionno", "similarity", "age", "colorcd", "kindnm", "sexcd", "specialmark", "upkindnm", "weight",
                  "matched_image_url", "popfile1", "popfile2", "happendt", "happenplace", "neuteryn", "noticesdt",
                  "noticeedt", "processstate", "carenm", "caretel", "careaddr"}
check("프론트엔드가 읽는 칸이 모두 들어 있다", FRONTEND_READS <= set(cols), FRONTEND_READS - set(cols))
check("빠지는 칸은 화면이 쓰지 않는 9칸", not ({"kindfullnm", "rfidcd", "careregno", "careownernm", "etcbigo", "updtm",
                                           "db_created_at", "db_updated_at", "matched_image_slot"} & set(cols)))
check("public_status는 DB에서 받는 칸이 아니다", "public_status" not in cols)


# ---- 상태 코드 (기획 4.2·4.5)
KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime(2026, 11, 15, 10, 0, tzinfo=KST)
CUT = pf.stale_cutoff(NOW, 3)
check("기준 시각: 지금 - 3일", CUT == dt.datetime(2026, 11, 12, 10, 0, tzinfo=KST) and CUT.utcoffset() == dt.timedelta(hours=9))
check("기준 시각: 시간대 없는 now는 UTC", pf.stale_cutoff(dt.datetime(2026, 11, 15, 1, 0), 3) == dt.datetime(2026, 11, 12, 1, 0, tzinfo=utc))
check("기준 시각: 기본 일수 3", pf.stale_cutoff(NOW) == CUT and pf.DEFAULT_STALE_DAYS == 3)
FRESH = "2026-11-15T04:31:00.123456+00:00"
T = "20261115"
status = lambda row, cutoff=CUT: pf.public_status(row, T, cutoff)
cases = [
    ("보호중, 공고 끝나지 않음", {"processstate": "보호중", "noticeedt": "20261120", "api_data_retrieved_at": FRESH}, "protecting"),
    ("보호중, 공고 종료일이 오늘", {"processstate": "보호중", "noticeedt": "20261115", "api_data_retrieved_at": FRESH}, "protecting"),
    ("보호중, 공고 종료일이 어제", {"processstate": "보호중", "noticeedt": "20261114", "api_data_retrieved_at": FRESH}, "protecting_notice_ended"),
    ("보호중, 공고일 없음", {"processstate": "보호중", "noticeedt": None, "api_data_retrieved_at": FRESH}, "protecting"),
    ("보호중, 공고일 형식 이상(하이픈)", {"processstate": "보호중", "noticeedt": "2026-11-01", "api_data_retrieved_at": FRESH}, "protecting"),
    ("보호중, 공고일 빈 문자열", {"processstate": "보호중", "noticeedt": "", "api_data_retrieved_at": FRESH}, "protecting"),
    ("보호중, 공고일 숫자형 어제", {"processstate": "보호중", "noticeedt": 20261114, "api_data_retrieved_at": FRESH}, "protecting_notice_ended"),
    ("보호중 앞뒤 공백", {"processstate": " 보호중 ", "noticeedt": "20261114", "api_data_retrieved_at": FRESH}, "protecting_notice_ended"),
    ("종료(입양)", {"processstate": "종료(입양)"}, "adopted"),
    ("종료(기증)", {"processstate": "종료(기증)"}, "donated"),
    ("종료(방사)", {"processstate": "종료(방사)"}, "released"),
    ("종료(자연사)", {"processstate": "종료(자연사)"}, "died"),
    ("종료(안락사)", {"processstate": "종료(안락사)"}, "euthanized"),
    ("종료(반환)", {"processstate": "종료(반환)"}, "returned"),
    ("앞 공백 종료(입양)", {"processstate": " 종료(입양)"}, "adopted"),
    ("모르는 값: 종료", {"processstate": "종료"}, "other"),
    ("모르는 값: 공고중", {"processstate": "공고중"}, "other"),
    ("NULL", {"processstate": None}, "unknown"),
    ("칸 없음", {}, "unknown"),
    ("빈 문자열", {"processstate": ""}, "unknown"),
    ("공백만", {"processstate": "  "}, "unknown"),
    ("문자열 아님", {"processstate": 3}, "unknown"),
    # 오래된 행(4.5, 10절 1번): 보호중이고 마지막 확인이 3일 넘게 지남
    ("오래된 보호중(9월 확인)", {"processstate": "보호중", "noticeedt": "20260930", "api_data_retrieved_at": "2026-09-26T03:00:00+00:00"}, "stale"),
    ("오래된 보호중은 공고가 남아 있어도 stale", {"processstate": "보호중", "noticeedt": "99991231", "api_data_retrieved_at": "2026-09-26T03:00:00+00:00"}, "stale"),
    ("기준 시각과 같으면 stale 아님", {"processstate": "보호중", "noticeedt": "99991231", "api_data_retrieved_at": "2026-11-12T01:00:00+00:00"}, "protecting"),
    ("기준 시각보다 1초 앞이면 stale", {"processstate": "보호중", "noticeedt": "99991231", "api_data_retrieved_at": "2026-11-12T00:59:59+00:00"}, "stale"),
    ("Z 표기도 읽는다", {"processstate": "보호중", "api_data_retrieved_at": "2026-09-26T03:00:00Z"}, "stale"),
    ("시간대 없는 값은 UTC로 본다", {"processstate": "보호중", "api_data_retrieved_at": "2026-11-12T00:59:59"}, "stale"),
    ("datetime 값도 받는다", {"processstate": "보호중", "api_data_retrieved_at": dt.datetime(2026, 9, 26, tzinfo=utc)}, "stale"),
    ("마지막 확인 없음 → stale 아님", {"processstate": "보호중", "noticeedt": "20261114"}, "protecting_notice_ended"),
    ("마지막 확인 None → stale 아님", {"processstate": "보호중", "api_data_retrieved_at": None}, "protecting"),
    ("마지막 확인 못 읽음 → stale 아님", {"processstate": "보호중", "api_data_retrieved_at": "어제"}, "protecting"),
    ("마지막 확인 숫자 → stale 아님", {"processstate": "보호중", "api_data_retrieved_at": 12345}, "protecting"),
    ("오래돼도 종료 행은 그 상태 그대로", {"processstate": "종료(입양)", "api_data_retrieved_at": "2026-09-26T03:00:00+00:00"}, "adopted"),
]
for label, row, expected in cases:
    got = status(row)
    check(f"상태 코드: {label} → {expected}", got == expected, got)
check("cutoff가 없으면 stale 판정을 하지 않는다",
      pf.public_status({"processstate": "보호중", "noticeedt": "20200101", "api_data_retrieved_at": "2020-01-01T00:00:00+00:00"}, T)
      == "protecting_notice_ended")
check("모든 결과 코드는 정해진 11개 안", all(status(row) in pf.PUBLIC_STATUS_CODES for _, row, _ in cases)
      and len(pf.PUBLIC_STATUS_CODES) == 11 and {expected for _, _, expected in cases} == set(pf.PUBLIC_STATUS_CODES))
check("공고 끝남 판정은 숨기기 규칙과 같은 함수(is_notice_ended)", all(
    (status({"processstate": "보호중", "noticeedt": d}) == "protecting_notice_ended") == pf.is_notice_ended({"noticeedt": d}, T)
    for d in NORMAL_DATES + ["", " 20261101", "2026-11-01", 20261101, None]))
check("알려진 처리 상태 7개", pf.KNOWN_PROCESS_STATES == {"보호중", "종료(입양)", "종료(기증)", "종료(방사)", "종료(자연사)", "종료(안락사)", "종료(반환)"})
source_rows = [{"desertionno": "x", "processstate": "보호중", "noticeedt": "20261120"}, {"desertionno": "y", "processstate": "종료(입양)"}]
copied = pf.with_public_status(source_rows, T, CUT)
check("with_public_status: 순서·칸 그대로, public_status만 더함, 받은 행은 바꾸지 않는다",
      [r["public_status"] for r in copied] == ["protecting", "adopted"]
      and all({k: v for k, v in c.items() if k != "public_status"} == s for c, s in zip(copied, source_rows))
      and all("public_status" not in s for s in source_rows))
check("parse_timestamp: 마이크로초·+09:00", pf.parse_timestamp("2026-11-15T13:31:00.5+09:00") == dt.datetime(2026, 11, 15, 4, 31, 0, 500000, tzinfo=utc))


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
