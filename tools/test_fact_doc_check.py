"""fact_doc_check.py 단위·통합 시험 (임시 폴더만 쓴다. DB·네트워크 없음).

실행: python -X utf8 -I tools/test_fact_doc_check.py   (실패가 있으면 종료 코드 1)
"""
import contextlib
import io
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fact_doc_check as fc  # noqa: E402

failures = []


def check(name, condition, detail=""):
    print(("PASS " if condition else "FAIL ") + name + (f"  — {detail}" if detail and not condition else ""))
    if not condition:
        failures.append(name)


def has(findings, level, check_name, fragment="", line=None):
    return any(f.level == level and f.check == check_name and fragment in f.message and (line is None or f.line == line) for f in findings)


def count(findings, level, check_name=None):
    return sum(1 for f in findings if f.level == level and (check_name is None or f.check == check_name))


def prep(text):
    lines = fc.split_lines(text)
    fenced = fc.fence_mask(lines)
    return lines, fenced, fc.find_tables(lines, fenced)


def _raises(fn):
    try:
        fn()
    except ValueError:
        return True
    return False


def run_main(argv):
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = fc.main(argv)
    return code, buffer.getvalue()


# ---- 줄·칸 나누기
check("split_lines: 끝 줄바꿈은 줄로 세지 않는다·CRLF 처리", fc.split_lines("a\r\nb\n") == ["a", "b"] and fc.split_lines("a") == ["a"] and fc.split_lines("") == [])
check("fence_mask: 코드 울타리 안과 울타리 줄", fc.fence_mask(["a", "```", "b", "```", "c"]) == [False, True, True, True, False])
check("split_row: 바깥 세로선 제거", fc.split_row("| a | b | c |") == ["a", "b", "c"])
check("split_row: 백틱 안 |는 칸 경계가 아니다", fc.split_row("| `a|b` | c |") == ["`a|b`", "c"])
check("split_row: \\|는 글자 |", fc.split_row("| a \\| b | c |") == ["a | b", "c"])
check("split_row: 빈 칸 유지", fc.split_row("| a | | c |") == ["a", "", "c"])
check("is_separator", fc.is_separator(["---", ":--:", "---:"]) and not fc.is_separator(["a", "---"]))

# ---- 표
lines, fenced, tables = prep("| 가 | 나 |\n|---|---|\n| 1 | 2 |\n| 3 |\n| 4 | 5 | 6 |\n\n| x | y |\n| 1 | 2 |\n")
findings = fc.check_tables(tables, "t.md")
check("표: 열 수가 다른 행을 줄 번호와 함께 ERROR", has(findings, fc.ERROR, "표", "1칸", 4) and has(findings, fc.ERROR, "표", "3칸", 5) and count(findings, fc.ERROR) == 2)
check("표: 구분 행이 없으면 WARN", has(findings, fc.WARN, "표", "구분 행", 7))
check("표: 표 둘을 따로 센다", len(tables) == 2 and tables[0].start == 1 and tables[1].start == 7)
lines, fenced, tables = prep("```\n| a | b |\n| 1 |\n```\n")
check("표: 코드 울타리 안은 표로 보지 않는다", tables == [])

# ---- 근거 표시
text = ("# 제목 ⟦PROC-OLD-1⟧\n"
        "문장 하나입니다. ⟦PROC-OLD-1, PROC-NEW-25⟧ 비유 문장입니다. ⟦비유⟧ 판단 문장입니다. ⟦판단: STACK-27, 부족-1⟧\n"
        "빈 표시입니다. ⟦⟧\n"
        "짝이 안 맞습니다. ⟦ADD-1\n"
        "닫는 것만 있습니다. ADD-2⟧\n"
        "형식이 아닙니다. ⟦나쁜표시, ADD-3⟧\n")
lines, fenced, tables = prep(text)
ids, findings, n = fc.parse_markers(lines, fenced, tables, "t.md")
check("마커: ID와 부족-1 같은 한글 접두 ID를 읽는다", ids[2] == ["PROC-OLD-1", "PROC-NEW-25", "STACK-27", "부족-1"], str(ids))
check("마커: ⟦비유⟧와 ⟦판단: …⟧는 태그로 받는다(ID 형식 경고 없음)", not any(f.line == 2 for f in findings))
check("마커: 빈 표시는 ERROR", has(findings, fc.ERROR, "근거 표시", "빈 표시", 3))
check("마커: 짝이 안 맞는 ⟦, ⟧는 ERROR", has(findings, fc.ERROR, "근거 표시", "짝", 4) and has(findings, fc.ERROR, "근거 표시", "짝", 5))
check("마커: ID 형식이 아닌 값은 WARN, 나머지 ID는 읽는다", has(findings, fc.WARN, "근거 표시", "'나쁜표시'", 6) and ids[6] == ["ADD-3"])
check("마커: 짝이 맞는 표시만 센다(1+3+1+1)", n == 6, str(n))

text = ("| 단계 | 내용 | 근거 |\n|---|---|---|\n"
        "| 1 | 가 | PROC-OLD-7, PROC-NEW-7 |\n"
        "| 2 | 나 | ⟦ADD-4, ADD-5⟧ |\n"
        "| 3 | 다 | - |\n"
        "| 4 | 라 | 메모 ADD-6 |\n")
lines, fenced, tables = prep(text)
ids, findings, n = fc.parse_markers(lines, fenced, tables, "t.md")
check("마커: 표의 근거 열 ID를 읽는다", ids[3] == ["PROC-OLD-7", "PROC-NEW-7"], str(ids))
check("마커: 근거 칸 안의 ⟦⟧는 한 번만 읽는다(이중 계산 없음)", ids[4] == ["ADD-4", "ADD-5"] and n == 1, str(ids))
check("마커: 비어 있는 근거 칸은 WARN", has(findings, fc.WARN, "ID 없음", "비어", 5))
check("마커: 근거 칸의 ID 아닌 값은 WARN, ID는 읽는다", has(findings, fc.WARN, "근거 표시", "'메모'", 6) and ids[6] == ["ADD-6"])

# ---- 사실 시트
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    (root / "facts.md").write_text(
        "# 시트\n\n| 사실 ID | 사실 | 값 | 출처 | 태그 | 사용 구분 |\n|---|---|---|---|---|---|\n"
        "| A-1 | 가 | 1 | x | [관찰] | 써도 됨 |\n"
        "| B-2 | 나 | 2 | x | [관찰] | 쓰지 말 것(비밀) |\n"
        "| C-3 | 다 | 3 | x | [관찰] | 부족 |\n"
        "| D-4 | 라 | 4 | x | [관찰] | 섞어 쓰지 말 것 |\n"
        "| E-5 | 마 | 5 | x | [관찰] | 섞어 쓰지 말 것 |\n"
        "| F-6 | 바 | 6 | x | [관찰] | 써도 됨 |\n"
        "| 부족-1 | 사 | 7 | x | [관찰] | 부족 |\n", encoding="utf-8")
    (root / "facts_add.md").write_text(
        "| 사실 ID | 사실 | 값 | 출처 | 태그 | 사용 구분 |\n|---|---|---|---|---|---|\n"
        "| A-1 | 가(추가 행) | 1 | x | [관찰] | 써도 됨 |\n"
        "| F-6 | 바(추가) | 6 | x | [관찰] | 쓰지 말 것 |\n"
        "| G-7 | 아 | 7 | x | [관찰] | 써도 됨 |\n", encoding="utf-8")
    (root / "facts_add2.md").write_text("| G-8 | 자 | 8 | x | [관찰] | 써도 됨 |\n", encoding="utf-8")
    (root / "notes.md").write_text("| H-9 | 차 | 9 | x | [공식] |\n", encoding="utf-8")

    facts, ff = fc.parse_facts([str(root / "facts.md"), str(root / "facts_add.md")])
    check("시트: ID와 사용 구분을 읽는다", facts["A-1"].use == "써도 됨" and facts["B-2"].use == "쓰지 말 것" and facts["C-3"].use == "부족"
          and facts["D-4"].use == "섞어 쓰지 말 것" and facts["부족-1"].use == "부족", str({k: v.use for k, v in facts.items()}))
    check("시트: 같은 ID의 여러 행은 모두 담고 가장 엄격한 사용 구분을 쓴다", len(facts["A-1"].rows) == 2 and facts["F-6"].use == "쓰지 말 것" and len(facts["F-6"].rows) == 2)
    check("시트: 여러 행 ID는 INFO 한 줄", count(ff, fc.INFO, "사실 시트") == 1 and has(ff, fc.INFO, "사실 시트", "A-1"))
    check("시트: '쓰지 말 것' 행과 '써도 됨' 행이 같은 ID에 있으면 WARN", has(ff, fc.WARN, "사실 시트", "어긋난다") and "F-6" in next(f.message for f in ff if "어긋난다" in f.message))
    check("시트: 같은 폴더의 빠진 facts*.md를 WARN(facts_add2.md)", has(ff, fc.WARN, "사실 시트", "facts_add2.md") and not has(ff, fc.WARN, "사실 시트", "notes.md"))
    facts3, ff3 = fc.parse_facts([str(root / "facts.md"), str(root / "facts_add.md"), str(root / "facts_add2.md"), str(root / "notes.md")])
    check("시트: 모두 주면 빠졌다는 경고가 없고 notes.md(사용 구분 없음)도 읽는다", not has(ff3, fc.WARN, "사실 시트", "빠졌다") and "H-9" in facts3 and facts3["H-9"].use is None)

    # ---- check_ids
    ids = {1: ["A-1"], 2: ["B-2"], 3: ["C-3"], 4: ["Z-9"], 5: ["D-4", "E-5"], 6: ["F-6"], 7: ["B-2"]}
    findings = fc.check_ids(ids, facts, "d.md")
    check("ID: 없는 ID는 ERROR", has(findings, fc.ERROR, "ID", "Z-9", 4))
    check("ID: '쓰지 말 것'은 ERROR, '부족'은 WARN, 써도 됨은 통과", has(findings, fc.ERROR, "ID", "B-2", 2) and has(findings, fc.WARN, "ID", "C-3", 3) and not any(f.line == 1 for f in findings))
    check("ID: 여러 행 중 하나라도 '쓰지 말 것'이면 ERROR", has(findings, fc.ERROR, "ID", "F-6", 6))
    check("ID: '섞어 쓰지 말 것' 둘이 한 줄에 있어도 기본은 조용하다", not any(f.line == 5 for f in findings))
    findings = fc.check_ids(ids, facts, "d.md", check_mixed=True)
    check("ID: --check-mixed면 WARN", has(findings, fc.WARN, "ID", "D-4, E-5", 5))
    findings = fc.check_ids(ids, facts, "d.md", allow_ids=frozenset({"B-2"}))
    check("ID: --allow-ids는 ERROR를 INFO로 바꾼다(다른 ID는 그대로)", has(findings, fc.INFO, "ID", "B-2", 2) and has(findings, fc.INFO, "ID", "B-2", 7)
          and not has(findings, fc.ERROR, "ID", "B-2") and has(findings, fc.ERROR, "ID", "F-6", 6))

# ---- ID 없는 문장
text = ("# 제목\n"
        "- 상태: 초안(사용자 확인 전) 그리고 아주 길게 이어지는 상태 설명 문장입니다 하나 둘\n"
        "근거 표시가 없는 아주 긴 설명 문장이 여기에 있습니다. 확인이 필요합니다.\n"
        "근거 표시가 있는 긴 문장입니다. ⟦A-1⟧ 그런데 뒤에 근거 없는 마지막 문장이 이어집니다.\n"
        "짧은 줄 ⟦A-1⟧\n"
        "짧음\n"
        "| 표 | 행 |\n"
        "|---|---|\n"
        "```\n코드 울타리 안의 아주 긴 줄은 건너뜁니다 아주아주 길게 써도 건너뜁니다\n```\n"
        "정상인 문장입니다. ⟦A-1⟧ 둘째 문장도 정상입니다. ⟦A-1⟧\n")
lines, fenced, tables = prep(text)
findings = fc.check_unmarked(lines, fenced, "d.md")
check("ID 없는 줄: 근거 표시가 없는 문장 줄은 WARN", has(findings, fc.WARN, "ID 없음", "근거 표시가 없는 문장 줄", 3))
check("ID 없는 줄: 마지막 문장에 표시가 없으면 WARN", has(findings, fc.WARN, "ID 없음", "마지막 문장", 4))
check("ID 없는 줄: 제목·상태·짧은 줄·표·코드·정상 줄은 조용하다", {f.line for f in findings} == {3, 4}, str({f.line for f in findings}))

# ---- 비밀·금지어·제어 문자
fake_jwt = "eyJ" + "a" * 20 + "." + "b" * 12
fake_sb = "sb_secret_" + "Q" * 12
fake_tunnel = "https://quiet-sample-words." + "trycloudflare" + ".com"
text = f"키는 {fake_jwt} 입니다\n터널 {fake_tunnel}/api 입니다\n{fake_sb}\n평범한 줄\nposgres 아님\n"
lines = fc.split_lines(text)
findings = fc.check_secrets(lines, "d.md")
check("비밀: JWT·Supabase 키·임시 터널 주소 패턴을 ERROR", {f.line for f in findings} == {1, 2, 3} and count(findings, fc.ERROR, "비밀") == 3)
check("비밀: 값은 메시지에 나오지 않는다", all(s not in f.message for f in findings for s in (fake_jwt, fake_sb, fake_tunnel, "quiet-sample-words", "QQQQ")))
check("비밀: 평범한 줄은 조용하다", fc.check_secrets(["SigLIP 2는 1,152개 숫자로 바꿉니다", "token을 줄입니다"], "d.md") == [])
check("금지어: 있는 줄에 ERROR", has(fc.check_banned(["가 최고의 서비스", "나"], ["최고", "홍보"], "d.md"), fc.ERROR, "금지어", "최고", 1)
      and fc.check_banned(["나"], ["최고", ""], "d.md") == [])
findings = fc.check_characters("가\x0c나\n다�\r\n라\n", "d.md")
check("글자: 제어 문자(\\f)·U+FFFD는 ERROR, 줄바꿈 혼용은 WARN", has(findings, fc.ERROR, "글자", "U+000C", 1) and has(findings, fc.ERROR, "글자", "U+FFFD", 2)
      and has(findings, fc.WARN, "글자", "섞여"))
check("글자: 탭·CRLF는 정상, BOM은 WARN", fc.check_characters("a\tb\r\nc\r\n", "d.md") == [] and has(fc.check_characters("﻿a\n", "d.md"), fc.WARN, "글자", "BOM", 1))

# ---- 부정·전수 표현
text = ("이 앱에는 품종 기능이 없었습니다. ⟦A-1⟧\n"
        "모든 측정은 보호소 사진입니다. ⟦A-1⟧\n"
        "가장 좋은 서비스입니다.\n"
        "평범한 설명 문장이 여기에 길게 있습니다.\n"
        "```\n없습니다 모두\n```\n"
        "| 표 | 없습니다 |\n")
lines, fenced, tables = prep(text)
facts_for_scope = {"A-1": fc.Fact("A-1", "f.md", 1, ["A-1", "가"], "써도 됨", [("f.md", 1, ["A-1", "가"], "써도 됨")])}
findings = fc.negative_exhaustive(lines, fenced, {1: ["A-1"], 2: ["A-1"]}, facts_for_scope, False, "d.md")
check("부정·전수: 부정·전수·최상급 줄만 INFO로 뽑는다(코드·표 제외)", {f.line for f in findings} == {1, 2, 3} and count(findings, fc.INFO) == 3 and count(findings, fc.WARN) == 0)
check("부정·전수: 종류 표시", has(findings, fc.INFO, "부정·전수 표현", "[부정]", 1) and has(findings, fc.INFO, "부정·전수 표현", "[전수]", 2) and has(findings, fc.INFO, "부정·전수 표현", "최상급", 3))
findings = fc.negative_exhaustive(lines, fenced, {1: ["A-1"], 2: ["A-1"]}, facts_for_scope, True, "d.md")
check("부정·전수: --require-scope면 근거 사실에 '검색 범위'가 없을 때 WARN", count(findings, fc.WARN) == 2)
scoped = {"A-1": fc.Fact("A-1", "f.md", 1, ["A-1", "가"], "써도 됨", [("f.md", 1, ["A-1", "가"], "써도 됨"), ("f.md", 2, ["A-1", "검색 범위: 노트 8개"], "써도 됨")])}
check("부정·전수: 추가 행에 '검색 범위'가 있으면 통과", count(fc.negative_exhaustive(lines, fenced, {1: ["A-1"], 2: ["A-1"]}, scoped, True, "d.md"), fc.WARN) == 0)

# ---- 이전 판 비교
old = ["하나", "둘", "셋", "넷", "다섯"]
new = ["하나", "둘(수정)", "셋", "넷", "다섯(수정)"]
diff = fc.diff_versions(old, new)
check("diff: 같은 길이로 바뀐 줄은 쌍으로 묶는다", diff.changed_old == {2, 5} and diff.changed_new == {2, 5} and diff.pairs == [(2, 2), (5, 5)] and not diff.inserted_new)
diff = fc.diff_versions(old, ["하나", "둘", "새줄", "셋", "넷"])
check("diff: 삽입·삭제를 구분한다", diff.inserted_new == {3} and diff.deleted_old == {5} and diff.changed_old == {5})
findings, diff = fc.check_changes(old, new, {2, 5}, [], "o.md", "n.md")
check("변경: 목록과 실제가 같으면 ERROR 없음", count(findings, fc.ERROR) == 0 and has(findings, fc.INFO, "변경", "2개"))
findings, _ = fc.check_changes(old, new, {2}, [], "o.md", "n.md")
check("변경: 목록 밖에서 바뀐 줄은 ERROR", has(findings, fc.ERROR, "변경", "목록에 없는데", 5) and count(findings, fc.ERROR) == 1)
findings, _ = fc.check_changes(old, new, {2, 3, 5}, [], "o.md", "n.md")
check("변경: 목록에 있는데 바뀌지 않은 줄은 ERROR", has(findings, fc.ERROR, "변경", "이전 판과 같다", 3) and count(findings, fc.ERROR) == 1)
findings, _ = fc.check_changes(old, ["하나", "둘", "새줄", "셋", "넷", "다섯"], {3}, [], "o.md", "n.md")
check("변경: 줄 수가 달라지면 WARN", has(findings, fc.WARN, "변경", "줄 수가 달라졌다"))
findings, _ = fc.check_changes(old, new, {2, 5}, [(2, "둘", "둘(수정)"), (5, "없는옛구절", "다섯(수정)"), (5, "다섯", "엉뚱한새구절")], "o.md", "n.md")
check("변경: 변경 내역의 이전·새 구절이 실제 줄에 없으면 WARN", has(findings, fc.WARN, "변경", "이전 구절", 5) and has(findings, fc.WARN, "변경", "새 구절", 5) and count(findings, fc.WARN) == 2)

# ---- 변경 내역 읽기
CHANGES = """# 수정 판 변경 기록

## 1. 변경 표 (바뀐 줄 3개: 181, 310, 323)

| draft_6 줄 | 반영한 지적 | 이전 문장 → 새 문장 | 새로 단 ID |
|---|---|---|---|
| 181 | 지적 | 이전: 앞 "① 처음 설정" → 새: "① 초안 설정" | 없음 |
| 310 | 지적 | 이전: 따옴표 없는 이전 → 새: 따옴표 없는 새 | 없음 |
| 323 | 지적 | 이전: 근거 "A-1" → 새: "A-1, A-2" | A-2 |

## 3. 반영하지 않은 주의

| 줄 | 출처 | 이유 |
|---|---|---|
| 213 | 주의 | 지시 목록 밖 |
| 254 | 주의 | 지시 목록 밖 |
"""
claimed, fragments, problems = fc.parse_claimed(CHANGES)
check("변경 내역: 변경 표 절의 줄만 읽고 '반영하지 않은 주의' 표는 읽지 않는다", claimed == {181, 310, 323}, str(claimed))
check("변경 내역: 따옴표로 된 이전·새 구절만 뽑는다", fragments == [(181, "① 처음 설정", "① 초안 설정"), (323, "A-1", "A-1, A-2")], str(fragments))
check("변경 내역: 제목의 줄 목록과 표가 같으면 문제 없음", problems == [], str(problems))
claimed, _, problems = fc.parse_claimed(CHANGES.replace("181, 310, 323", "181, 310, 999"))
check("변경 내역: 제목의 줄 목록이 표와 다르면 WARN", len(problems) == 1 and problems[0][0] == fc.WARN and "999" in problems[0][1], str(problems))
claimed, _, problems = fc.parse_claimed(CHANGES.replace("(바뀐 줄 3개: 181, 310, 323)", "(바뀐 줄 4개: 181, 310, 323)"))
check("변경 내역: 제목의 개수가 틀려도 WARN", len(problems) == 1 and problems[0][0] == fc.WARN, str(problems))
claimed, _, problems = fc.parse_claimed("# 제목\n\n## 요약\n\n| 줄 | 내용 |\n|---|---|\n| 1 | a |\n")
check("변경 내역: 변경 표 절이 없으면 ERROR", claimed == set() and problems and problems[0][0] == fc.ERROR)
MULTI = """## 1. 변경 표

### 1-1. 긴 문서 (바뀐 줄 2개: 10, 12)

| 문서 | 이전 줄 | 지적 | 이전 문장 → 새 문장 |
|---|---|---|---|
| draft | 10 | a | b |
| draft | 12 | a | b |

### 1-2. 요약판 (바뀐 줄 1개: 5)

| 문서 | 이전 줄 | 지적 | 이전 문장 → 새 문장 |
|---|---|---|---|
| short | 5 | a | b |
"""
claimed, _, problems = fc.parse_claimed(MULTI)
check("변경 내역: 변경 표가 여러 묶음이면 ERROR로 고르게 한다", claimed == set() and problems and problems[0][0] == fc.ERROR and "1-1" in problems[0][1])
claimed, _, problems = fc.parse_claimed(MULTI, "1-1")
check("변경 내역: --changes-section으로 묶음을 고르고 '이전 줄' 열에서 번호를 읽는다", claimed == {10, 12} and problems == [], f"{claimed} {problems}")
claimed, _, problems = fc.parse_claimed(MULTI, "1-2")
check("변경 내역: 다른 묶음", claimed == {5})
RANGE = "## 1. 변경 표\n\n| 줄 | 지적 |\n|---|---|\n| 10-12 | a |\n| 20, 22 | b |\n| 30~31 | c |\n"
check("변경 내역: 범위(10-12, 30~31)와 목록(20, 22)을 펼친다", fc.parse_claimed(RANGE)[0] == {10, 11, 12, 20, 22, 30, 31})
check("expand_numbers: 범위·목록을 펼치고 잘못된 값은 ValueError", fc.expand_numbers("1-3, 7") == {1, 2, 3, 7} and fc.expand_numbers("5~3") == {3, 4, 5} and _raises(lambda: fc.expand_numbers("a")))

# ---- 재검증 보고
REPORT = "## 1. 줄별 판정\n\n| 줄 | 문장 | 판정 |\n|---|---|---|\n| 181-a | x | 일치 |\n| 181-b | y | 일치 |\n| 310 | z | 일치 |\n"
findings = fc.check_recheck({181, 310, 323}, REPORT, "v.md")
check("재검증: 검증 보고 표에 없는 바뀐 줄을 ERROR(181-a 꼴은 181로 센다)", count(findings, fc.ERROR, "재검증") == 1 and findings[0].line == 323)
check("재검증: 모두 있으면 통과", fc.check_recheck({181, 310}, REPORT, "v.md") == [])

# ---- 최종본
facts_final = {"PROC-OLD-1": fc.Fact("PROC-OLD-1", "f", 1, [], None), "ADD-81": fc.Fact("ADD-81", "f", 2, [], None), "부족-1": fc.Fact("부족-1", "f", 3, [], None)}
text = ("# 제목\n- 상태: 초안(사용자 확인 전)\n\n본문입니다 PROC-OLD-1 이 남았습니다. ADD-81을 보세요. SigLIP-2와 GPT-4는 그대로입니다.\n"
        "| 단계 | 근거 |\n|---|---|\n| 1 | x |\n마커 ⟦A-1⟧ 남음. 못 읽음 [미검증]\n")
lines, fenced, _ = prep(text)
findings = fc.check_final(lines, fenced, text, facts_final, "f.md")
check("최종본: 남은 ID(시트 접두어)를 ERROR, SigLIP-2·GPT-4는 아니다", has(findings, fc.ERROR, "최종본", "PROC-OLD-1", 4) and has(findings, fc.ERROR, "최종본", "ADD-81", 4)
      and not has(findings, fc.ERROR, "최종본", "GPT") and not has(findings, fc.ERROR, "최종본", "SigLIP"))
check("최종본: 남은 ⟦⟧·'근거' 열을 ERROR", has(findings, fc.ERROR, "최종본", "⟦", 8) and has(findings, fc.ERROR, "최종본", "'근거' 열", 5))
check("최종본: 상태 줄에 초안이 있으면 WARN, [미검증]은 INFO", has(findings, fc.WARN, "최종본", "상태 줄", 2) and has(findings, fc.INFO, "최종본", "[미검증]", 8))
lines, fenced, _ = prep("# 제목\n- 상태: 사용자 확인됨(2026-11-08)\n\n깨끗한 본문입니다.\n")
findings = fc.check_final(lines, fenced, "", facts_final, "f.md")
check("최종본: 깨끗하면 ERROR·WARN 없음(상태 줄은 INFO)", count(findings, fc.ERROR) == 0 and count(findings, fc.WARN) == 0 and has(findings, fc.INFO, "최종본", "상태 줄", 2))

# ---- 실행(main)
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    (root / "facts.md").write_text("| 사실 ID | 사실 | 사용 구분 |\n|---|---|---|\n| A-1 | 가 | 써도 됨 |\n| B-2 | 나 | 쓰지 말 것 |\n", encoding="utf-8")
    (root / "facts_add.md").write_text("| A-3 | 다 | 써도 됨 |\n", encoding="utf-8")
    good = root / "good.md"
    good.write_text("# 제목\n\n정상인 문장이 여기에 있습니다. ⟦A-1⟧ 두 번째 문장도 있습니다. ⟦A-1, A-3⟧\n", encoding="utf-8")
    facts_args = ["--facts", str(root / "facts.md"), str(root / "facts_add.md")]

    code, out = run_main(["--new", str(good)] + facts_args)
    check("실행: 정상 글은 종료 코드 0, ERROR 0", code == 0 and "ERROR 0" in out, out)
    code, out = run_main(["--new", str(good), "--facts", str(root / "facts.md")])
    check("실행: 시트 목록에서 facts_add.md가 빠지면 경고하고 A-3을 못 찾아 종료 코드 1", code == 1 and "facts_add.md" in out and "A-3" in out, out)
    code, out = run_main(["--new", str(good), "--facts", str(root / "facts*.md")])
    check("실행: 시트 인자의 *는 풀린다", code == 0 and "facts 3" in out, out)

    bad = root / "bad.md"
    bad.write_text("# 제목\n\n쓰면 안 되는 근거입니다. ⟦B-2⟧ 없는 근거입니다. ⟦Z-9⟧\n", encoding="utf-8")
    code, out = run_main(["--new", str(bad)] + facts_args)
    check("실행: '쓰지 말 것'·없는 ID가 있으면 종료 코드 1", code == 1 and "B-2" in out and "Z-9" in out, out)
    code, out = run_main(["--new", str(bad)] + facts_args + ["--allow-ids", "B-2"])
    check("실행: --allow-ids로 B-2를 허용해도 Z-9 때문에 종료 코드 1", code == 1 and "알고 허용한" in out, out)

    warn_only = root / "warn.md"
    warn_only.write_text("# 제목\n\n근거 표시가 없는 아주 긴 설명 문장이 여기에 있습니다. 확인이 필요합니다.\n정상인 문장이 여기에 있습니다. ⟦A-1⟧\n", encoding="utf-8")
    code, out = run_main(["--new", str(warn_only)] + facts_args)
    check("실행: WARN만 있으면 종료 코드 0", code == 0 and "WARN 1" in out, out)
    code, out = run_main(["--new", str(warn_only), "--strict"] + facts_args)
    check("실행: --strict면 WARN도 종료 코드 1", code == 1, out)

    old = root / "old.md"
    old.write_text("# 제목\n\n정상인 문장이 여기에 있습니다. ⟦A-1⟧ 두 번째 문장도 있습니다. ⟦A-1⟧\n", encoding="utf-8")
    changes = root / "changes.md"
    changes.write_text("# 변경\n\n## 1. 변경 표\n\n| 줄 | 지적 |\n|---|---|\n| 3 | 지적 |\n", encoding="utf-8")
    code, out = run_main(["--new", str(good), "--old", str(old), "--changes", str(changes)] + facts_args)
    check("실행: 목록(3줄)과 실제 변경(3줄)이 같으면 종료 코드 0", code == 0 and "바뀐 줄 1개: [3]" in out, out)
    changes.write_text("# 변경\n\n## 1. 변경 표\n\n| 줄 | 지적 |\n|---|---|\n| 1 | 지적 |\n", encoding="utf-8")
    code, out = run_main(["--new", str(good), "--old", str(old), "--changes", str(changes)] + facts_args)
    check("실행: 목록이 실제와 다르면 종료 코드 1(목록 밖 3줄, 바뀌지 않은 1줄)", code == 1 and "목록에 없는데" in out and "이전 판과 같다" in out, out)
    code, out = run_main(["--new", str(good), "--old", str(old), "--claimed", "3"] + facts_args)
    check("실행: --claimed로 목록을 직접 줘도 된다", code == 0, out)
    code, out = run_main(["--new", str(good), "--old", str(old)] + facts_args)
    check("실행: --old만 주면 비교 기준이 없다고 ERROR", code == 1 and "--changes 또는 --claimed" in out, out)
    code, out = run_main(["--new", str(good), "--changes", str(changes)] + facts_args)
    check("실행: --old 없이 --changes만 주면 ERROR", code == 1 and "--old와 함께" in out, out)
    report = root / "report.md"
    report.write_text("| 줄 | 판정 |\n|---|---|\n| 3-a | 일치 |\n", encoding="utf-8")
    code, out = run_main(["--new", str(good), "--old", str(old), "--claimed", "3", "--recheck-report", str(report)] + facts_args)
    check("실행: 검증 보고에 바뀐 줄이 있으면 통과", code == 0, out)
    report.write_text("| 줄 | 판정 |\n|---|---|\n| 7 | 일치 |\n", encoding="utf-8")
    code, out = run_main(["--new", str(good), "--old", str(old), "--claimed", "3", "--recheck-report", str(report)] + facts_args)
    check("실행: 검증 보고에 바뀐 줄이 없으면 종료 코드 1", code == 1 and "재검증" in out, out)

    final = root / "final.md"
    final.write_text("# 제목\n- 상태: 사용자 확인됨\n\n최종 문장입니다 A-1 이 남았습니다.\n", encoding="utf-8")
    code, out = run_main(["--new", str(final), "--final"] + facts_args)
    check("실행: --final에서 ID가 남으면 종료 코드 1", code == 1 and "A-1" in out, out)

    code, out = run_main(["--new", str(root / "없는파일.md")])
    check("실행: 없는 파일은 종료 코드 2", code == 2 and "입력 오류" in out, out)
    broken = root / "broken.md"
    broken.write_bytes(b"\xff\xfe\x00bad")
    code, out = run_main(["--new", str(broken)])
    check("실행: 읽을 수 없는 인코딩은 종료 코드 2", code == 2, out)
    ctl = root / "ctl.md"
    ctl.write_bytes("# 제목\n\n제어 문자\x0c가 들어 있습니다.\n".encode("utf-8"))
    code, out = run_main(["--new", str(ctl)])
    check("실행: 제어 문자가 있으면 종료 코드 1", code == 1 and "U+000C" in out, out)
    sec = root / "sec.md"
    sec.write_text(f"# 제목\n\n주소 {fake_tunnel} 와 키 {fake_sb} 가 있습니다.\n", encoding="utf-8")
    code, out = run_main(["--new", str(sec)])
    check("실행: 비밀 패턴은 종료 코드 1이고 출력에 값이 없다", code == 1 and "임시 터널 주소" in out and fake_tunnel not in out and fake_sb not in out and "quiet-sample" not in out, out)
    out_json = root / "result.json"
    code, out = run_main(["--new", str(bad)] + facts_args + ["--json", str(out_json)])
    data = json.loads(out_json.read_text(encoding="utf-8"))
    check("실행: --json 결과", data["summary"]["markers"] == 2 and any(f["check"] == "ID" and f["level"] == "ERROR" for f in data["findings"]), str(data["summary"]))
    before = good.read_bytes()
    run_main(["--new", str(good)] + facts_args)
    check("실행: 입력 파일은 고치지 않는다(읽기 전용)", good.read_bytes() == before)

print()
print(f"{len(failures)} failure(s)" if failures else "ALL PASSED")
sys.exit(1 if failures else 0)
