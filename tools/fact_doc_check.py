"""사실 기반 글(초안·수정판·최종본)의 기계 점검 도구 (표준 라이브러리만 사용, 읽기 전용: 아무 파일도 고치지 않는다).

왜 만들었나(2026-11-08 시행착오 분석): 사람이 눈으로 하던 일 때문에 되풀이된 실수를 기계가 잡게 한다.
 - 사실 시트 파일 하나를 빠뜨려 "ID가 없다"는 거짓 경보를 낸 일 → 같은 폴더의 `facts*.md`가 목록에서 빠지면 알려 준다.
 - 수정 담당이 목록 밖 줄을 바꾸거나, 변경 내역 표와 실제 변경이 어긋난 일 → 이전 판과 줄 단위로 비교해 목록과 맞춰 본다.
 - 마지막 라운드에 바뀐 줄을 다시 검증하지 않고 넘어간 일 → 바뀐 줄이 이번 검증 보고에 모두 있는지 확인한다.
 - 부정·전수 서술("없다", "모두", "한 번도")의 검색 범위를 안 적어 틀린 일 → 그런 줄을 모두 뽑아 준다.
 - 최종본에 근거 표시·ID가 남거나 비밀 값·임시 주소가 들어가는 일 → 표시 남음, 비밀 패턴, 제어 문자를 잡는다.

사용법(경로는 편집 도구로 만든 파일이나 인자로 준다. 셸 인용 안에 긴 내용을 넣지 않는다):
    python -X utf8 -I tools/fact_doc_check.py --new draft_7.md --old draft_6.md --changes changes_7.md \\
        --facts facts.md facts_add.md facts_add2.md ... [--recheck-report verify_12.md]
    python -X utf8 -I tools/fact_doc_check.py --new 최종본.md --final --facts "facts*.md"
    --claimed 181,310,323   (변경 내역 파일이 없거나 표를 못 읽을 때 목록을 직접 준다)
    --banned 단어 ...  --banned-file 파일(줄마다 한 단어)  --require-scope  --strict  --json 결과.json  --limit 40

확인하는 것(수준: ERROR는 고쳐야 함, WARN은 확인 필요, INFO는 사람이 볼 목록):
  글자·형식   제어 문자(줄바꿈·탭 외)·깨진 글자 U+FFFD(ERROR), 줄바꿈 혼용(WARN), 표 열 수(ERROR), 근거 표시 짝(ERROR)
  ID         사실 시트에 없는 ID(ERROR), "쓰지 말 것" ID(ERROR), "부족" ID(WARN), "섞어 쓰지 말 것" ID 둘 이상이 한 줄에(WARN),
             같은 ID 이중 정의·빠진 시트 파일(WARN), ID 없는 줄·마지막 문장·표 행(WARN, 근거 표시가 있는 초안만)
  변경       이전 판 대비 바뀐 줄 = 변경 내역의 줄 목록인지(ERROR), 변경 내역의 이전·새 구절이 실제 줄에 있는지(WARN),
             바뀐 줄이 검증 보고에 모두 있는지(ERROR)
  표현       금지어(ERROR), 부정·전수·최상급 표현 줄 목록(INFO; --require-scope면 근거 사실에 '검색 범위'가 없으면 WARN)
  비밀       키·토큰·비밀번호 URL·임시 터널 주소 패턴(ERROR, 값은 출력하지 않고 종류와 줄만)
  최종본     --final: 근거 표시·ID·"근거" 열이 남았는지(ERROR), 상태 줄 보여 주기(INFO)
확인하지 못하는 것: 문장 내용이 사실과 맞는지, 숫자에 대상·설정·측정일이 붙었는지, 사실 시트 자체의 정확성. 이것은 독립 검증 담당과 사람이 한다.
종료 코드: 0 ERROR 없음(--strict면 WARN도 없음), 1 점검 결과 있음, 2 사용법·파일 오류.
"""
from __future__ import annotations

import argparse
import difflib
import glob
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

ERROR, WARN, INFO = "ERROR", "WARN", "INFO"

CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")  # 줄바꿈(\n)·탭(\t)·\r 제외
MARKER_RE = re.compile(r"⟦([^⟦⟧]*)⟧")
TAGS = ("비유", "판단")
# 사실 ID: 영문 대문자나 한글로 시작하고 마지막은 -숫자 (예: PROC-OLD-1, ADD-81, 부족-1)
ID_FULL_RE = re.compile(r"[A-Z가-힣][A-Z0-9가-힣]*(?:-[A-Z][A-Z0-9]*)*-\d+[a-z]?")
ID_IN_TEXT_RE = re.compile(r"(?<![A-Za-z0-9가-힣-])([A-Z][A-Z0-9]*(?:-[A-Z][A-Z0-9]*)*)-(\d+[a-z]?)(?![A-Za-z0-9])")
USE_TOKENS = ("섞어 쓰지 말 것", "쓰지 말 것", "써도 됨", "부족")  # 긴 것부터 비교한다
META_RE = re.compile(r"^\s*[-*]\s*(상태|기준일|만든 이|작성|읽은 날짜)\s*[:：]")

SECRET_PATTERNS = [
    ("JWT 형태 토큰", re.compile(r"eyJ[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{10,}")),
    ("Supabase 키", re.compile(r"sb_(?:secret|publishable)_[A-Za-z0-9_-]{8,}")),
    ("sk- 키", re.compile(r"sk-[A-Za-z0-9_-]{20,}")),
    ("AWS 액세스 키", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("Hugging Face 토큰", re.compile(r"hf_[A-Za-z0-9]{20,}")),
    ("키=값 형태", re.compile(r"(?i)(?:api[_-]?key|secret|token|password|passwd)\s*[:=]\s*['\"]?[A-Za-z0-9_\-]{16,}")),
    ("비밀번호가 든 DB 주소", re.compile(r"postgres(?:ql)?://[^:\s/]+:[^@\s]+@")),
    ("임시 터널 주소", re.compile(r"https?://[A-Za-z0-9-]+\.trycloudflare\.com")),
]

NEGATIVE_EXHAUSTIVE = [
    ("부정", re.compile(r"없(?:습니다|다|었|음|으며)|않(?:습니다|았)|못(?:했|한)|아닙니다|한 번도|어디에도|아무도|하나도|전혀")),
    ("전수", re.compile(r"모두|전부|모든|항상|언제나|빠짐없이|유일|오직|절대")),
    ("최상급·최초", re.compile(r"가장|최고|최초|처음으로|세계 최|업계 최")),
]


@dataclass
class Finding:
    level: str
    check: str
    message: str
    file: str = ""
    line: int = 0


USE_RANK = {"쓰지 말 것": 0, "부족": 1, "섞어 쓰지 말 것": 2, "써도 됨": 3, None: 4}


@dataclass
class Fact:
    """사실 ID 하나. 같은 ID가 여러 행(보충 시트의 추가 행)에 있으면 rows에 모두 담고, use는 가장 엄격한 사용 구분이다."""
    id: str
    file: str
    line: int
    cells: list          # 가장 엄격한 행의 칸
    use: str | None
    rows: list = field(default_factory=list)   # [(파일, 줄, 칸 목록, 사용 구분)]


@dataclass
class DiffResult:
    changed_old: set = field(default_factory=set)
    changed_new: set = field(default_factory=set)
    inserted_new: set = field(default_factory=set)
    deleted_old: set = field(default_factory=set)
    pairs: list = field(default_factory=list)  # (옛 줄, 새 줄), 같은 길이로 바뀐 구간만


# ---------------------------------------------------------------- 읽기·줄 나누기
def split_lines(text: str) -> list[str]:
    lines = text.replace("\r\n", "\n").split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return lines


def fence_mask(lines: list[str]) -> list[bool]:
    mask, inside = [], False
    for line in lines:
        if line.lstrip().startswith("```"):
            mask.append(True)
            inside = not inside
        else:
            mask.append(inside)
    return mask


def split_row(line: str) -> list[str]:
    """표 행을 칸으로 나눈다. 백틱 안의 `|`와 `\\|`는 칸 경계가 아니다. 바깥 세로선은 뺀다."""
    cells, current, in_code, i = [], [], False, 0
    text = line.strip()
    while i < len(text):
        ch = text[i]
        if ch == "\\" and i + 1 < len(text) and text[i + 1] == "|":
            current.append("|")
            i += 2
            continue
        if ch == "`":
            in_code = not in_code
        if ch == "|" and not in_code:
            cells.append("".join(current).strip())
            current = []
        else:
            current.append(ch)
        i += 1
    cells.append("".join(current).strip())
    if text.startswith("|") and cells:
        cells = cells[1:]
    if text.endswith("|") and not text.endswith("\\|") and cells:
        cells = cells[:-1]
    return cells


def is_separator(cells: list[str]) -> bool:
    return bool(cells) and all(re.fullmatch(r":?-{1,}:?", c.replace(" ", "")) for c in cells if c != "") and any(c for c in cells)


@dataclass
class Table:
    start: int                       # 첫 줄 번호(1부터)
    rows: list = field(default_factory=list)   # (줄 번호, 칸 목록)


def find_tables(lines: list[str], fenced: list[bool]) -> list[Table]:
    tables, current = [], None
    for number, line in enumerate(lines, 1):
        if not fenced[number - 1] and line.strip().startswith("|"):
            if current is None:
                current = Table(number)
                tables.append(current)
            current.rows.append((number, split_row(line)))
        else:
            current = None
    return tables


# ---------------------------------------------------------------- 점검 함수
def check_characters(text: str, name: str) -> list[Finding]:
    findings = []
    if text.startswith("﻿"):
        findings.append(Finding(WARN, "글자", "파일 앞에 BOM이 있다", name, 1))
    crlf = text.count("\r\n")
    bare = text.count("\n") - crlf
    if crlf and bare:
        findings.append(Finding(WARN, "글자", f"줄바꿈이 섞여 있다(CRLF {crlf}줄, LF {bare}줄)", name))
    for number, line in enumerate(text.replace("\r\n", "\n").split("\n"), 1):
        for match in CONTROL_RE.finditer(line):
            findings.append(Finding(ERROR, "글자", f"제어 문자 U+{ord(match.group()):04X}가 있다(앞뒤: {line[max(0, match.start() - 8):match.start()]!r})", name, number))
        if "�" in line:
            findings.append(Finding(ERROR, "글자", "깨진 글자 U+FFFD가 있다", name, number))
    return findings


def check_tables(tables: list[Table], name: str) -> list[Finding]:
    findings = []
    for table in tables:
        header_no, header = table.rows[0]
        if len(table.rows) < 2 or not is_separator(table.rows[1][1]):
            findings.append(Finding(WARN, "표", "머리 행 다음에 구분 행(|---|)이 없다", name, header_no))
        expected = len(header)
        for number, cells in table.rows:
            if len(cells) != expected:
                findings.append(Finding(ERROR, "표", f"열 수가 머리 행({expected}칸)과 다르다({len(cells)}칸)", name, number))
    return findings


def basis_column(table: Table) -> int | None:
    for index, cell in enumerate(table.rows[0][1]):
        if cell.strip().strip("*") in ("근거", "근거 ID", "사실 ID", "근거(사실 ID)"):
            return index
    return None


def parse_markers(lines: list[str], fenced: list[bool], tables: list[Table], name: str):
    """⟦…⟧ 표시와 표의 '근거' 칸에서 ID를 모은다. (줄 번호 → ID 목록, 점검 결과, 표시 개수)."""
    ids_by_line: dict[int, list[str]] = {}
    findings: list[Finding] = []
    marker_count = 0
    for number, line in enumerate(lines, 1):
        if fenced[number - 1]:
            continue
        for match in MARKER_RE.finditer(line):
            marker_count += 1
            content = match.group(1).strip()
            tag = None
            for candidate in TAGS:
                if content == candidate or re.match(rf"^{candidate}\s*[:：]", content):
                    tag = candidate
                    content = content[len(candidate):].lstrip(" :：").strip()
                    break
            if not content and tag is None:
                findings.append(Finding(ERROR, "근거 표시", "빈 표시 ⟦⟧가 있다", name, number))
                continue
            for token in [t for t in re.split(r"[,\s]+", content) if t]:
                if ID_FULL_RE.fullmatch(token):
                    ids_by_line.setdefault(number, []).append(token)
                else:
                    findings.append(Finding(WARN, "근거 표시", f"ID 형식이 아닌 값 {token!r}", name, number))
        leftover = MARKER_RE.sub("", line)
        if "⟦" in leftover or "⟧" in leftover:
            findings.append(Finding(ERROR, "근거 표시", "짝이 맞지 않는 ⟦ 또는 ⟧가 있다", name, number))
    for table in tables:
        column = basis_column(table)
        if column is None:
            continue
        for number, cells in table.rows[2:]:
            if len(cells) <= column:
                continue
            cell = cells[column]
            if "⟦" in cell or "⟧" in cell:
                continue  # 칸 안의 ⟦…⟧는 위의 표시 점검이 이미 읽었다
            if cell in ("", "-", "없음", "—"):
                findings.append(Finding(WARN, "ID 없음", "표 행의 근거 칸이 비어 있다", name, number))
                continue
            for token in [t for t in re.split(r"[,\s]+", cell) if t]:
                if ID_FULL_RE.fullmatch(token):
                    ids_by_line.setdefault(number, []).append(token)
                else:
                    findings.append(Finding(WARN, "근거 표시", f"근거 칸에 ID가 아닌 값 {token!r}", name, number))
    return ids_by_line, findings, marker_count


def parse_facts(paths: list[str]) -> tuple[dict, list[Finding]]:
    facts: dict[str, Fact] = {}
    findings: list[Finding] = []
    for path in paths:
        text = Path(path).read_text(encoding="utf-8")
        lines = split_lines(text)
        fenced = fence_mask(lines)
        for number, line in enumerate(lines, 1):
            if fenced[number - 1] or not line.strip().startswith("|"):
                continue
            cells = split_row(line)
            if not cells or not ID_FULL_RE.fullmatch(cells[0]):
                continue
            use = None
            for cell in reversed(cells[1:]):
                token = next((t for t in USE_TOKENS if cell.startswith(t)), None)
                if token:
                    use = token
                    break
            row = (Path(path).name, number, cells, use)
            fact = facts.get(cells[0])
            if fact is None:
                facts[cells[0]] = Fact(cells[0], row[0], number, cells, use, [row])
                continue
            fact.rows.append(row)
            if USE_RANK[use] < USE_RANK[fact.use]:
                fact.file, fact.line, fact.cells, fact.use = row[0], number, cells, use
    multi = sorted(i for i, f in facts.items() if len(f.rows) > 1)
    if multi:
        findings.append(Finding(INFO, "사실 시트", f"여러 행으로 정의된 ID {len(multi)}개(보충 시트의 추가 행. 같은 ID의 행은 모두 근거 후보로 보고 사용 구분은 가장 엄격한 행을 따른다): {', '.join(multi[:8])}{' …' if len(multi) > 8 else ''}"))
    for fact_id in multi:
        uses = {r[3] for r in facts[fact_id].rows}
        if facts[fact_id].use in ("쓰지 말 것", "부족") and "써도 됨" in uses:
            findings.append(Finding(WARN, "사실 시트", f"ID {fact_id}의 행들이 서로 어긋난다('{facts[fact_id].use}' 행과 '써도 됨' 행이 같이 있다): {facts[fact_id].file}:{facts[fact_id].line}", facts[fact_id].file, facts[fact_id].line))
    given = {str(Path(p).resolve()) for p in paths}
    for directory in {str(Path(p).resolve().parent) for p in paths}:
        for sibling in sorted(Path(directory).glob("facts*.md")):
            if str(sibling.resolve()) not in given:
                findings.append(Finding(WARN, "사실 시트", f"같은 폴더의 사실 시트가 목록에서 빠졌다: {sibling.name}(ID가 없다는 거짓 경보가 날 수 있다)", str(sibling.parent)))
    return facts, findings


def check_ids(ids_by_line: dict[int, list[str]], facts: dict, name: str, check_mixed: bool = False, allow_ids: frozenset = frozenset()) -> list[Finding]:
    findings = []
    for number in sorted(ids_by_line):
        ids = ids_by_line[number]
        mixed = []
        for id_ in dict.fromkeys(ids):
            fact = facts.get(id_)
            if fact is None:
                findings.append(Finding(ERROR, "ID", f"사실 시트에 없는 ID {id_}", name, number))
            elif fact.use == "쓰지 말 것" and id_ in allow_ids:
                findings.append(Finding(INFO, "ID", f"'쓰지 말 것' ID {id_}({fact.file}:{fact.line})를 근거로 썼다 — --allow-ids로 알고 허용한 예외", name, number))
            elif fact.use == "쓰지 말 것":
                findings.append(Finding(ERROR, "ID", f"'쓰지 말 것' ID {id_}({fact.file}:{fact.line})를 근거로 썼다", name, number))
            elif fact.use == "부족":
                findings.append(Finding(WARN, "ID", f"'부족' ID {id_}({fact.file}:{fact.line})를 근거로 썼다", name, number))
            elif fact.use == "섞어 쓰지 말 것":
                mixed.append(id_)
        if check_mixed and len(mixed) >= 2:
            findings.append(Finding(WARN, "ID", f"'섞어 쓰지 말 것' ID가 한 줄에 둘 이상 있다: {', '.join(mixed)}", name, number))
    return findings


def prose_lines(lines: list[str], fenced: list[bool]):
    for number, line in enumerate(lines, 1):
        stripped = line.strip()
        if fenced[number - 1] or not stripped or stripped.startswith(("#", "|")) or re.fullmatch(r"[-*_\s]{3,}", stripped) or META_RE.match(line):
            continue
        yield number, line


def check_unmarked(lines: list[str], fenced: list[bool], name: str) -> list[Finding]:
    findings = []
    for number, line in prose_lines(lines, fenced):
        bare = MARKER_RE.sub("", line)
        visible = re.sub(r"\s+", "", bare.strip("-*>#` "))
        if len(visible) < 15:
            continue
        matches = list(MARKER_RE.finditer(line))
        if not matches:
            findings.append(Finding(WARN, "ID 없음", f"근거 표시가 없는 문장 줄: {line.strip()[:50]}…", name, number))
            continue
        tail = line[matches[-1].end():].strip()
        if len(tail) >= 10 and (re.search(r"[.?!。]", tail) or len(tail) >= 15):
            findings.append(Finding(WARN, "ID 없음", f"마지막 문장에 근거 표시가 없다: …{tail[:40]}", name, number))
    return findings


def check_secrets(lines: list[str], name: str) -> list[Finding]:
    findings = []
    for number, line in enumerate(lines, 1):
        for kind, pattern in SECRET_PATTERNS:
            if pattern.search(line):
                findings.append(Finding(ERROR, "비밀", f"{kind} 패턴이 있다(값은 출력하지 않는다)", name, number))
    return findings


def check_banned(lines: list[str], words: list[str], name: str) -> list[Finding]:
    findings = []
    for number, line in enumerate(lines, 1):
        for word in words:
            if word and word in line:
                findings.append(Finding(ERROR, "금지어", f"금지어 {word!r}가 있다", name, number))
    return findings


def negative_exhaustive(lines: list[str], fenced: list[bool], ids_by_line: dict, facts: dict, require_scope: bool, name: str) -> list[Finding]:
    findings = []
    for number, line in prose_lines(lines, fenced):
        bare = MARKER_RE.sub("", line)
        kinds = [label for label, pattern in NEGATIVE_EXHAUSTIVE if pattern.search(bare)]
        if not kinds:
            continue
        findings.append(Finding(INFO, "부정·전수 표현", f"[{'/'.join(kinds)}] {bare.strip()[:70]}…", name, number))
        if require_scope:
            for id_ in dict.fromkeys(ids_by_line.get(number, [])):
                fact = facts.get(id_)
                if fact and not any("검색 범위" in cell for row in fact.rows for cell in row[2]):
                    findings.append(Finding(WARN, "부정·전수 표현", f"근거 사실 {id_}에 '검색 범위'가 적혀 있지 않다", name, number))
    return findings


# ---------------------------------------------------------------- 이전 판 비교
def diff_versions(old: list[str], new: list[str]) -> DiffResult:
    result = DiffResult()
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        if tag in ("replace", "delete"):
            result.changed_old.update(range(i1 + 1, i2 + 1))
        if tag in ("replace", "insert"):
            result.changed_new.update(range(j1 + 1, j2 + 1))
        if tag == "insert":
            result.inserted_new.update(range(j1 + 1, j2 + 1))
        if tag == "delete":
            result.deleted_old.update(range(i1 + 1, i2 + 1))
        if tag == "replace" and (i2 - i1) == (j2 - j1):
            result.pairs.extend(zip(range(i1 + 1, i2 + 1), range(j1 + 1, j2 + 1)))
    return result


def expand_numbers(text: str) -> set[int]:
    numbers: set[int] = set()
    for part in re.split(r"\s*,\s*", text.strip()):
        match = re.fullmatch(r"(\d+)(?:\s*[-~]\s*(\d+))?", part)
        if not match:
            raise ValueError(f"줄 번호를 읽을 수 없다: {part!r}")
        low, high = int(match.group(1)), int(match.group(2) or match.group(1))
        numbers.update(range(min(low, high), max(low, high) + 1))
    return numbers


def heading_path(lines: list[str], fenced: list[bool], line_no: int) -> list[tuple[int, str]]:
    """줄 번호 앞쪽의 제목 사슬(바깥 제목부터). 예: [(2, '1. 변경 표'), (3, '1-1. 긴 문서 …')]."""
    stack: list[tuple[int, str]] = []
    for number in range(1, line_no):
        if fenced[number - 1]:
            continue
        match = re.match(r"^(#{1,6})\s+(.*\S)\s*$", lines[number - 1])
        if match:
            level = len(match.group(1))
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, match.group(2)))
    return stack


DEFAULT_CHANGES_SECTION = r"변경 표|변경 내역|변경 목록"


def parse_claimed(changes_text: str, section: str | None = None):
    """변경 내역의 '변경 표' 절에서 첫 칸의 줄 번호를 읽는다. 다른 절(반영하지 않은 주의 등)의 표는 읽지 않는다.

    반환: (줄 번호 집합, [(번호, 이전 구절, 새 구절)], 문제 목록[(수준, 메시지)]).
    변경 표 절이 여러 묶음(예: 1-1, 1-2)이면 어느 쪽인지 알 수 없으므로 문제로 알리고 section으로 고르게 한다.
    절 제목에 "바뀐 줄 N개: 목록"이 있으면 표의 목록과 맞춰 본다.
    """
    lines = split_lines(changes_text)
    fenced = fence_mask(lines)
    claimed: set[int] = set()
    fragments = []
    problems: list[tuple[str, str]] = []
    section_re = re.compile(section or DEFAULT_CHANGES_SECTION)
    list_re = re.compile(r"\d+(?:\s*[-~]\s*\d+)?(?:\s*,\s*\d+(?:\s*[-~]\s*\d+)?)*")
    eligible: list[tuple[Table, list]] = []
    for table in find_tables(lines, fenced):
        path = heading_path(lines, fenced, table.start)
        if any(section_re.search(text) for _, text in path):
            eligible.append((table, path))
    if not eligible:
        problems.append((ERROR, f"변경 내역에서 '{section_re.pattern}'에 맞는 절의 표를 찾지 못했다. --changes-section으로 절 제목을 주거나 --claimed를 쓴다"))
        return claimed, fragments, problems
    groups = {path[-1][1] if path else "" for _, path in eligible}
    if len(groups) > 1:
        problems.append((ERROR, f"변경 표가 여러 묶음이다({sorted(groups)}). --changes-section으로 하나를 고른다(예: 1-1)"))
        return claimed, fragments, problems
    heading_text = next(iter(groups))
    heading_match = re.search(r"바뀐 줄\s*(\d+)\s*개\s*[:：]\s*([\d,\s~-]+)", " ".join(text for _, text in eligible[0][1]))
    for table, _ in eligible:
        # 줄 번호 칸: 머리 행에서 '줄'이 든 첫 칸(예: 'draft_6 줄', '이전 줄'). 없으면 첫 칸
        line_col = next((i for i, cell in enumerate(table.rows[0][1]) if "줄" in cell), 0)
        for number, cells in table.rows[2:]:
            if len(cells) <= line_col or not list_re.fullmatch(cells[line_col].strip()):
                continue
            row_numbers = expand_numbers(cells[line_col])
            claimed.update(row_numbers)
            row_text = " | ".join(cells[:line_col] + cells[line_col + 1:])
            match = re.search(r"이전\s*[:：](.*?)→\s*새\s*[:：](.*)$", row_text)
            if match and len(row_numbers) == 1:
                quote = re.compile(r"[\"“”]([^\"“”]+)[\"“”]")
                old_quote, new_quote = quote.search(match.group(1)), quote.search(match.group(2))
                if old_quote and new_quote:
                    fragments.append((next(iter(row_numbers)), old_quote.group(1), new_quote.group(1)))
    if heading_match:
        try:
            listed = expand_numbers(heading_match.group(2))
            if listed != claimed or len(listed) != int(heading_match.group(1)):
                problems.append((WARN, f"절 제목의 '바뀐 줄 {heading_match.group(1)}개: {heading_match.group(2).strip()}'와 표의 줄 목록 {sorted(claimed)}이 다르다({heading_text[:30]})"))
        except ValueError:
            pass
    return claimed, fragments, problems


def check_changes(old_lines: list[str], new_lines: list[str], claimed: set[int], fragments: list, old_name: str, new_name: str) -> tuple[list[Finding], DiffResult]:
    findings = []
    diff = diff_versions(old_lines, new_lines)
    shown = diff.changed_old | diff.inserted_new
    if len(old_lines) != len(new_lines):
        findings.append(Finding(WARN, "변경", f"줄 수가 달라졌다({len(old_lines)}→{len(new_lines)}). 줄 번호 비교가 어긋날 수 있다", new_name))
    findings.append(Finding(INFO, "변경", f"이전 판 대비 바뀐 줄 {len(shown)}개: {sorted(shown)}", new_name))
    for number in sorted(shown - claimed):
        findings.append(Finding(ERROR, "변경", "변경 내역의 목록에 없는데 바뀌었다(목록 밖 줄은 바꾸면 안 된다)", new_name, number))
    for number in sorted(claimed - shown):
        findings.append(Finding(ERROR, "변경", "변경 내역의 목록에 있는데 이전 판과 같다(고쳤다고 적었지만 바뀌지 않았다)", new_name, number))
    for number, old_text, new_text in fragments:
        if 1 <= number <= len(old_lines) and old_text not in old_lines[number - 1]:
            findings.append(Finding(WARN, "변경", f"변경 내역의 이전 구절이 {old_name}의 이 줄에 없다: {old_text[:40]!r}", old_name, number))
        if 1 <= number <= len(new_lines) and new_text not in new_lines[number - 1]:
            findings.append(Finding(WARN, "변경", f"변경 내역의 새 구절이 {new_name}의 이 줄에 없다: {new_text[:40]!r}", new_name, number))
    return findings, diff


def check_recheck(changed: set[int], report_text: str, report_name: str) -> list[Finding]:
    """바뀐 줄이 검증 보고의 표에 모두 있는지(첫 칸이 `181`이나 `181-a` 꼴)."""
    lines = split_lines(report_text)
    fenced = fence_mask(lines)
    covered: set[int] = set()
    for table in find_tables(lines, fenced):
        for _, cells in table.rows[2:]:
            if cells:
                match = re.fullmatch(r"(\d+)(?:-[A-Za-z0-9]+)?", cells[0].strip())
                if match:
                    covered.add(int(match.group(1)))
    return [Finding(ERROR, "재검증", f"바뀐 줄이 검증 보고({report_name})의 표에 없다: 마지막 라운드에 바뀐 줄도 다시 검증해야 한다", "", number)
            for number in sorted(changed - covered)]


def check_final(lines: list[str], fenced: list[bool], text: str, facts: dict, name: str) -> list[Finding]:
    findings = []
    prefixes = {fact_id.rsplit("-", 1)[0] for fact_id in facts if re.fullmatch(r"[A-Z][A-Z0-9]*(?:-[A-Z][A-Z0-9]*)*-\d+[a-z]?", fact_id)}
    for number, line in enumerate(lines, 1):
        if "⟦" in line or "⟧" in line:
            findings.append(Finding(ERROR, "최종본", "근거 표시 ⟦ ⟧가 남아 있다", name, number))
        for match in ID_IN_TEXT_RE.finditer(line):
            if match.group(1) in prefixes or not prefixes:
                findings.append(Finding(ERROR, "최종본", f"사실 ID {match.group(1)}-{match.group(2)}가 남아 있다", name, number))
        if line.strip().startswith("|") and not fenced[number - 1]:
            if any(cell.strip("* ") in ("근거", "근거 ID") for cell in split_row(line)):
                findings.append(Finding(ERROR, "최종본", "'근거' 열이 남아 있다", name, number))
        if re.match(r"^\s*[-*]\s*상태\s*[:：]", line):
            level = WARN if "초안" in line else INFO
            findings.append(Finding(level, "최종본", f"상태 줄: {line.strip()[:60]}", name, number))
        if "[미검증]" in line:
            findings.append(Finding(INFO, "최종본", "[미검증] 표시가 있다(사용자가 직접 확인할 링크가 있어야 한다)", name, number))
    return findings


# ---------------------------------------------------------------- 실행
def expand_args(values: list[str]) -> list[str]:
    paths: list[str] = []
    for value in values:
        matches = sorted(glob.glob(value)) if any(ch in value for ch in "*?[") else [value]
        paths.extend(matches or [value])
    return list(dict.fromkeys(paths))


def run(args) -> tuple[list[Finding], dict]:
    findings: list[Finding] = []
    summary: dict = {}
    new_path = Path(args.new)
    new_text = new_path.read_text(encoding="utf-8")
    name = new_path.name
    lines = split_lines(new_text)
    fenced = fence_mask(lines)
    tables = find_tables(lines, fenced)

    findings += check_characters(new_text, name)
    findings += check_tables(tables, name)
    findings += check_secrets(lines, name)
    if args.banned or args.banned_file:
        words = list(args.banned or [])
        if args.banned_file:
            words += [w.strip() for w in Path(args.banned_file).read_text(encoding="utf-8").splitlines() if w.strip()]
        findings += check_banned(lines, words, name)

    facts: dict = {}
    if args.facts:
        fact_paths = expand_args(args.facts)
        facts, fact_findings = parse_facts(fact_paths)
        findings += fact_findings
        summary["facts"] = len(facts)
    ids_by_line, marker_findings, marker_count = parse_markers(lines, fenced, tables, name)
    findings += marker_findings
    summary["markers"] = marker_count
    summary["lines"] = len(lines)
    if args.facts:
        findings += check_ids(ids_by_line, facts, name, args.check_mixed, frozenset(args.allow_ids))
    elif ids_by_line:
        findings.append(Finding(WARN, "ID", "--facts가 없어 ID가 사실 시트에 있는지 확인하지 못했다"))
    if marker_count and not args.final:
        findings += check_unmarked(lines, fenced, name)
    findings += negative_exhaustive(lines, fenced, ids_by_line, facts, args.require_scope, name)

    if args.final:
        findings += check_final(lines, fenced, new_text, facts, name)

    if args.old:
        old_path = Path(args.old)
        old_lines = split_lines(old_path.read_text(encoding="utf-8"))
        claimed: set[int] | None = None
        fragments: list = []
        if args.claimed:
            claimed = expand_numbers(args.claimed)
        elif args.changes:
            claimed, fragments, problems = parse_claimed(Path(args.changes).read_text(encoding="utf-8"), args.changes_section)
            findings += [Finding(level, "변경", message, Path(args.changes).name) for level, message in problems]
            if not claimed:
                if not problems:
                    findings.append(Finding(ERROR, "변경", f"변경 내역({Path(args.changes).name})의 변경 표에서 줄 번호를 읽지 못했다. --claimed로 직접 주세요", name))
                claimed = None
        else:
            findings.append(Finding(ERROR, "변경", "--old에는 --changes 또는 --claimed가 필요하다(바뀐 줄을 무엇과 비교할지 모른다)", name))
        if claimed is not None:
            change_findings, diff = check_changes(old_lines, lines, claimed, fragments, old_path.name, name)
            findings += change_findings
            summary["changed"] = sorted(diff.changed_old | diff.inserted_new)
            if args.recheck_report:
                report = Path(args.recheck_report)
                findings += check_recheck(diff.changed_old | diff.inserted_new, report.read_text(encoding="utf-8"), report.name)
    elif args.changes or args.claimed or args.recheck_report:
        findings.append(Finding(ERROR, "변경", "--changes, --claimed, --recheck-report는 --old와 함께 써야 한다"))
    return findings, summary


def print_report(findings: list[Finding], summary: dict, limit: int) -> None:
    order = {ERROR: 0, WARN: 1, INFO: 2}
    groups: dict[tuple, list[Finding]] = {}
    for finding in findings:
        groups.setdefault((order[finding.level], finding.check), []).append(finding)
    for (rank, check), items in sorted(groups.items()):
        level = items[0].level
        print(f"\n[{level}] {check} — {len(items)}건")
        for item in items[:limit]:
            where = f"{item.file}:{item.line}" if item.line else item.file
            print(f"   {where + '  ' if where else ''}{item.message}")
        if len(items) > limit:
            print(f"   … 외 {len(items) - limit}건 (--limit으로 늘린다)")
    counts = {level: sum(1 for f in findings if f.level == level) for level in (ERROR, WARN, INFO)}
    extra = ", ".join(f"{k} {v}" for k, v in summary.items() if k != "changed")
    print(f"\n요약: ERROR {counts[ERROR]}, WARN {counts[WARN]}, INFO {counts[INFO]}" + (f"  ({extra})" if extra else ""))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="사실 기반 글 기계 점검(읽기 전용)")
    parser.add_argument("--new", required=True, help="점검할 글(초안·수정판·최종본)")
    parser.add_argument("--old", help="이전 판(바뀐 줄 비교)")
    parser.add_argument("--changes", help="변경 내역 파일(표의 첫 칸이 줄 번호)")
    parser.add_argument("--claimed", help="바뀐 줄 목록을 직접 준다(예: 181,310,323 또는 10-12)")
    parser.add_argument("--recheck-report", help="검증 보고 파일(바뀐 줄이 모두 있는지 확인)")
    parser.add_argument("--facts", nargs="+", help="사실 시트 파일들(* 사용 가능)")
    parser.add_argument("--final", action="store_true", help="최종본 점검(근거 표시·ID·근거 열이 남았는지)")
    parser.add_argument("--banned", nargs="+", help="금지어 목록")
    parser.add_argument("--banned-file", help="금지어 파일(줄마다 한 단어)")
    parser.add_argument("--require-scope", action="store_true", help="부정·전수 표현 줄의 근거 사실에 '검색 범위'가 있어야 한다")
    parser.add_argument("--check-mixed", action="store_true", help="'섞어 쓰지 말 것' ID가 한 줄에 둘 이상이면 WARN(소음이 많아 기본은 끔)")
    parser.add_argument("--allow-ids", nargs="+", default=[], help="'쓰지 말 것'이지만 알고 쓴 ID(예: 못 읽었다는 서술의 근거). ERROR 대신 INFO로 남긴다")
    parser.add_argument("--changes-section", default=None, help="변경 내역에서 표를 읽을 절 제목(정규식, 기본: 변경 표|변경 내역|변경 목록)")
    parser.add_argument("--strict", action="store_true", help="WARN도 실패로 본다")
    parser.add_argument("--json", help="결과를 JSON으로 저장할 경로")
    parser.add_argument("--limit", type=int, default=40, help="점검 종류마다 출력할 최대 건수")
    args = parser.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except (AttributeError, ValueError):
        pass
    try:
        findings, summary = run(args)
    except (OSError, UnicodeDecodeError, ValueError) as error:
        print(f"입력 오류: {error}")
        return 2
    print_report(findings, summary, args.limit)
    if args.json:
        Path(args.json).write_text(json.dumps({"summary": summary, "findings": [asdict(f) for f in findings]}, ensure_ascii=False, indent=1), encoding="utf-8")
    has_error = any(f.level == ERROR for f in findings)
    has_warn = any(f.level == WARN for f in findings)
    return 1 if has_error or (args.strict and has_warn) else 0


if __name__ == "__main__":
    sys.exit(main())
