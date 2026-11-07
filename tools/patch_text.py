"""여러 줄 텍스트 치환 도구 (표준 라이브러리만 사용). 쓰기 전에 모두 확인하고, 하나라도 어긋나면 아무것도 쓰지 않는다.

왜 만들었나(2026-11-08 시행착오 분석): 인라인 셸 인용 때문에 치환이 깨지고, 앵커가 없거나(count=0) 둘 이상(count=2)인데
쓰기를 시도해 4번 실패했고, 파이썬 `write_text`가 Windows에서 줄바꿈을 CRLF로 바꾼 일이 있었다.

사용법:
    python tools/patch_text.py 패치파일.txt                 # 미리보기(기본). 아무것도 쓰지 않는다.
    python tools/patch_text.py 패치파일.txt --apply         # 모두 맞을 때만 쓴다(백업 먼저)
    python tools/patch_text.py 패치파일.txt --apply --backup-dir C:/백업/폴더 --root C:/code/프로젝트

패치파일(편집 도구로 쓴 UTF-8 텍스트. 셸 인용을 쓰지 않는다):
    FILE: 상대경로나 절대경로
    COUNT: 1            (선택. 다음 블록의 기대 일치 횟수. 기본 1)
    <<<<
    바꿀 원문(여러 줄 가능, 줄바꿈은 파일에 맞춰 자동 변환)
    ====
    새 문장
    >>>>
    (한 FILE 아래 블록을 여러 개, FILE을 여러 번 쓸 수 있다. `#`로 시작하는 줄은 블록 밖에서만 주석)

확인하는 것: 각 블록의 원문이 파일에서 정확히 COUNT번 나오는지(0번이면 첫 줄이 있는 곳을 알려 줌, 많으면 줄 번호), 한 파일 안에서 앞 블록의
결과 위에 다음 블록이 적용되는지, 쓴 뒤에도 줄바꿈 방식(CRLF/LF)과 인코딩(UTF-8, UTF-8 BOM, UTF-16)이 같은지, 제어 문자(줄바꿈·탭 외)가
늘지 않았는지. 심볼릭 링크는 링크가 아니라 원본 파일을 고친다(링크를 일반 파일로 바꾸지 않는다).
종료 코드: 0 성공(또는 미리보기 통과), 2 쓰기 전 확인 실패(아무것도 안 씀), 3 쓰기 전 사후 점검 실패(아무것도 안 씀), 4 패치파일 오류.
"""
from __future__ import annotations

import argparse
import datetime
import os
import re
import shutil
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")  # 줄바꿈(\n, \r)·탭(\t) 제외


@dataclass
class Block:
    old: str
    new: str
    count: int = 1
    line_in_spec: int = 0


@dataclass
class FilePatch:
    path: str
    blocks: list[Block] = field(default_factory=list)


class SpecError(ValueError):
    pass


def parse_spec(text: str) -> list[FilePatch]:
    """패치파일 텍스트를 FilePatch 목록으로. 형식이 틀리면 줄 번호와 함께 SpecError."""
    lines = text.replace("\r\n", "\n").split("\n")
    patches: list[FilePatch] = []
    current: FilePatch | None = None
    pending_count = 1
    state = "outside"      # outside | old | new
    old_lines: list[str] = []
    new_lines: list[str] = []
    start_line = 0
    for number, line in enumerate(lines, 1):
        if state == "outside":
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if stripped.startswith("FILE:"):
                path = stripped[len("FILE:"):].strip()
                if not path:
                    raise SpecError(f"{number}줄: FILE: 뒤에 경로가 없다")
                current = FilePatch(path)
                patches.append(current)
                pending_count = 1
            elif stripped.startswith("COUNT:"):
                try:
                    pending_count = int(stripped[len("COUNT:"):].strip())
                except ValueError as error:
                    raise SpecError(f"{number}줄: COUNT는 정수여야 한다") from error
                if pending_count < 1:
                    raise SpecError(f"{number}줄: COUNT는 1 이상이어야 한다")
            elif stripped == "<<<<":
                if current is None:
                    raise SpecError(f"{number}줄: 블록 앞에 FILE:이 없다")
                state, old_lines, new_lines, start_line = "old", [], [], number
            else:
                raise SpecError(f"{number}줄: 알 수 없는 줄 {stripped[:40]!r} (FILE:, COUNT:, <<<<, # 주석만 쓸 수 있다)")
        elif state == "old":
            if line.strip() == "====":
                state = "new"
            else:
                old_lines.append(line)
        else:  # new
            if line.strip() == ">>>>":
                old = "\n".join(old_lines)
                if not old:
                    raise SpecError(f"{start_line}줄 블록: 바꿀 원문이 비어 있다")
                assert current is not None
                current.blocks.append(Block(old=old, new="\n".join(new_lines), count=pending_count, line_in_spec=start_line))
                pending_count = 1
                state = "outside"
            else:
                new_lines.append(line)
    if state != "outside":
        raise SpecError(f"{start_line}줄 블록이 끝나지 않았다(`{'====' if state == 'old' else '>>>>'}`가 없다)")
    for patch in patches:
        if not patch.blocks:
            raise SpecError(f"FILE: {patch.path} 아래 블록이 하나도 없다")
    if not patches:
        raise SpecError("패치파일에 FILE:이 없다")
    return patches


def detect_encoding(data: bytes) -> str:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return "utf-16"
    if data.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    return "utf-8"


def newline_style(text: str) -> str:
    crlf = text.count("\r\n")
    lf = text.count("\n") - crlf
    return "\r\n" if crlf > lf else "\n"


def encode(text: str, encoding: str) -> bytes:
    if encoding == "utf-16":
        return b"\xff\xfe" + text.encode("utf-16-le")
    return text.encode(encoding)


def match_lines(text: str, needle: str, limit: int = 10) -> list[int]:
    return [text.count("\n", 0, m.start()) + 1 for m in re.finditer(re.escape(needle), text)][:limit]


@dataclass
class BlockResult:
    index: int
    ok: bool
    found: int
    expected: int
    lines: list[int]
    hint: str = ""


def apply_blocks(text: str, blocks: list[Block]) -> tuple[str, list[BlockResult]]:
    """블록을 차례로 적용한다. 앞 블록의 결과 위에 다음 블록이 적용된다. 하나라도 어긋나면 text는 바뀌지 않은 채로 돌려준다."""
    style = newline_style(text)
    working = text
    results: list[BlockResult] = []
    for index, block in enumerate(blocks, 1):
        old = block.old.replace("\n", style)
        new = block.new.replace("\n", style)
        found = working.count(old)
        lines = match_lines(working, old)
        hint = ""
        if found != block.count:
            if found == 0:
                first = next((l for l in block.old.split("\n") if l.strip()), "")
                first_n = first.replace("\n", style)
                where = match_lines(working, first_n) if first_n else []
                hint = (f"원문 첫 줄은 {where}줄에 있다(앞뒤 공백·줄바꿈·글자가 다를 수 있다)" if where
                        else "원문의 첫 줄도 파일에 없다")
            else:
                hint = f"{found}곳에서 나온다(줄 {lines}). 앵커를 더 길게 하거나 COUNT:를 {found}로 한다"
        results.append(BlockResult(index, found == block.count, found, block.count, lines, hint))
        if found == block.count:
            working = working.replace(old, new)
    if not all(r.ok for r in results):
        return text, results
    return working, results


def post_check(old_text: str, new_text: str) -> list[str]:
    """쓰기 전 사후 점검: 줄바꿈 방식 유지, 제어 문자 증가 없음."""
    problems = []
    old_crlf, new_crlf = old_text.count("\r\n"), new_text.count("\r\n")
    old_bare, new_bare = old_text.count("\n") - old_crlf, new_text.count("\n") - new_crlf
    if new_bare > old_bare and old_crlf > 0:
        problems.append(f"CRLF 파일에 LF만 있는 줄이 늘었다({old_bare}→{new_bare})")
    if new_crlf > old_crlf and old_bare > 0 and old_crlf == 0:
        problems.append(f"LF 파일에 CRLF가 생겼다({old_crlf}→{new_crlf})")
    old_ctl, new_ctl = len(CONTROL.findall(old_text)), len(CONTROL.findall(new_text))
    if new_ctl > old_ctl:
        problems.append(f"제어 문자가 늘었다({old_ctl}→{new_ctl})")
    return problems


def resolve_path(raw: str, root: Path) -> Path:
    p = Path(raw)
    if not p.is_absolute():
        p = root / p
    return p


def plan(patches: list[FilePatch], root: Path) -> tuple[list[dict], bool]:
    """모든 파일을 읽어 계산만 한다(쓰지 않는다). (파일별 계획, 전체 통과 여부)."""
    plans = []
    all_ok = True
    for patch in patches:
        path = resolve_path(patch.path, root)
        entry: dict = {"spec_path": patch.path, "path": path, "ok": False, "errors": [], "results": []}
        plans.append(entry)
        if not path.exists():
            entry["errors"].append("파일이 없다")
            all_ok = False
            continue
        target = path.resolve()
        data = target.read_bytes()
        encoding = detect_encoding(data)
        try:
            text = data.decode(encoding)
        except UnicodeDecodeError as error:
            entry["errors"].append(f"{encoding}로 읽을 수 없다: {error}")
            all_ok = False
            continue
        new_text, results = apply_blocks(text, patch.blocks)
        entry.update(target=target, symlink=path.is_symlink(), encoding=encoding, newline=newline_style(text),
                     old_text=text, new_text=new_text, results=results, original_bytes=data)
        if not all(r.ok for r in results):
            all_ok = False
            continue
        problems = post_check(text, new_text)
        if problems:
            entry["errors"].extend(problems)
            entry["post_check_failed"] = True
            all_ok = False
            continue
        entry["ok"] = True
    return plans, all_ok


def backup_file(target: Path, backup_dir: Path, index: int) -> Path:
    backup_dir.mkdir(parents=True, exist_ok=True)
    destination = backup_dir / f"{index:02d}_{target.name}"
    shutil.copy2(target, destination)
    if destination.read_bytes() != target.read_bytes():
        raise RuntimeError(f"백업이 원본과 다르다: {destination}")
    return destination


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="여러 줄 텍스트 치환(쓰기 전에 모두 확인, 하나라도 어긋나면 아무것도 안 씀)")
    parser.add_argument("spec", help="패치파일(FILE:, <<<<, ====, >>>> 형식)")
    parser.add_argument("--apply", action="store_true", help="실제로 쓴다(기본은 미리보기)")
    parser.add_argument("--root", default=".", help="상대경로의 기준 폴더(기본: 현재 폴더)")
    parser.add_argument("--backup-dir", default=None, help="백업 폴더(기본: 임시 폴더 아래 patch_text_backup/시각)")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]

    try:
        patches = parse_spec(Path(args.spec).read_text(encoding="utf-8"))
    except (SpecError, OSError) as error:
        print(f"패치파일 오류: {error}")
        return 4
    root = Path(args.root).resolve()
    plans, all_ok = plan(patches, root)

    for entry in plans:
        print(f"== {entry['spec_path']}" + (" (심볼릭 링크: 원본을 고친다)" if entry.get("symlink") else ""))
        for error in entry["errors"]:
            print(f"   오류: {error}")
        for r in entry["results"]:
            status = "OK  " if r.ok else "FAIL"
            print(f"   {status} 블록 {r.index}: {r.found}곳(기대 {r.expected}) 줄 {r.lines}" + (f" | {r.hint}" if r.hint else ""))
        if entry["ok"]:
            old_lines, new_lines = entry["old_text"].count("\n"), entry["new_text"].count("\n")
            print(f"   줄바꿈 {'CRLF' if entry['newline'] == chr(13) + chr(10) else 'LF'}, 인코딩 {entry['encoding']}, 줄 수 {old_lines}→{new_lines}")

    if not all_ok:
        print("\n쓰기 전 확인에 실패했다. 아무것도 쓰지 않았다.")
        return 3 if any(e.get("post_check_failed") for e in plans) and not any(not r.ok for e in plans for r in e["results"]) else 2
    if not args.apply:
        print("\n미리보기 통과(아무것도 쓰지 않았다). 쓰려면 --apply.")
        return 0

    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_dir = Path(args.backup_dir) if args.backup_dir else Path(tempfile.gettempdir()) / "patch_text_backup" / stamp
    written = []
    for index, entry in enumerate(plans, 1):
        target: Path = entry["target"]
        backup = backup_file(target, backup_dir, index)
        data = encode(entry["new_text"], entry["encoding"])
        target.write_bytes(data)
        if target.read_bytes() != data:
            print(f"쓴 뒤 읽은 내용이 다르다: {target}. 백업: {backup}")
            return 3
        written.append((entry["spec_path"], backup))
    print("\n적용했다:")
    for spec_path, backup in written:
        print(f"   {spec_path}  (백업: {backup})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
