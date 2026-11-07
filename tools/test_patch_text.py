"""patch_text.py 단위·통합 시험 (임시 폴더만 쓴다. DB·네트워크 없음).

실행: python -X utf8 tools/test_patch_text.py   (실패가 있으면 종료 코드 1)
"""
import contextlib
import io
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import patch_text as pt  # noqa: E402

failures = []


def check(name, condition, detail=""):
    print(("PASS " if condition else "FAIL ") + name + (f"  — {detail}" if detail and not condition else ""))
    if not condition:
        failures.append(name)


def run_main(argv):
    """main을 돌려 (종료 코드, 출력)을 돌려준다."""
    buffer = io.StringIO()
    original = sys.stdout
    sys.stdout = buffer
    try:
        buffer.reconfigure = lambda **kwargs: None  # main이 reconfigure를 부른다
        code = pt.main(argv)
    finally:
        sys.stdout = original
    return code, buffer.getvalue()


def spec_error(text):
    try:
        pt.parse_spec(text)
    except pt.SpecError as error:
        return str(error)
    return None


# ---- parse_spec
specs = pt.parse_spec("# 주석\nFILE: a.md\n<<<<\n옛 문장\n====\n새 문장\n>>>>\n")
check("parse_spec: 기본 블록", len(specs) == 1 and specs[0].path == "a.md" and specs[0].blocks[0].old == "옛 문장"
      and specs[0].blocks[0].new == "새 문장" and specs[0].blocks[0].count == 1)
specs = pt.parse_spec("FILE: a.md\nCOUNT: 2\n<<<<\nx\ny\n====\nz\n>>>>\n<<<<\nq\n====\nr\n>>>>\nFILE: b.md\n<<<<\nm\n====\nn\n>>>>")
check("parse_spec: COUNT는 다음 블록에만 적용된다", specs[0].blocks[0].count == 2 and specs[0].blocks[1].count == 1)
check("parse_spec: 여러 줄 원문·FILE 여러 개", specs[0].blocks[0].old == "x\ny" and [s.path for s in specs] == ["a.md", "b.md"])
specs = pt.parse_spec("FILE: a.md\r\n<<<<\r\nx\r\n====\r\ny\r\n>>>>\r\n")
check("parse_spec: 패치파일이 CRLF여도 같은 결과", specs[0].blocks[0].old == "x" and specs[0].blocks[0].new == "y")
specs = pt.parse_spec("FILE: a.md\n<<<<\nx\n====\n>>>>\n")
check("parse_spec: 새 문장이 비면 삭제", specs[0].blocks[0].new == "")
check("parse_spec: 블록 안의 # 줄은 주석이 아니다",
      pt.parse_spec("FILE: a\n<<<<\n# 제목\n====\n## 제목\n>>>>")[0].blocks[0].old == "# 제목")
check("parse_spec: FILE 없는 블록은 오류", "FILE:" in (spec_error("<<<<\nx\n====\ny\n>>>>") or ""))
check("parse_spec: 끝나지 않은 블록은 오류", "끝나지 않았다" in (spec_error("FILE: a\n<<<<\nx\n====\ny") or ""))
check("parse_spec: ====가 없는 블록은 오류", "끝나지 않았다" in (spec_error("FILE: a\n<<<<\nx\n") or ""))
check("parse_spec: 빈 원문은 오류", "비어" in (spec_error("FILE: a\n<<<<\n====\ny\n>>>>") or ""))
check("parse_spec: 알 수 없는 줄은 오류", "알 수 없는" in (spec_error("FILE: a\n바보\n") or ""))
check("parse_spec: COUNT가 정수가 아니면 오류", "정수" in (spec_error("FILE: a\nCOUNT: x\n") or ""))
check("parse_spec: COUNT 0은 오류", "1 이상" in (spec_error("FILE: a\nCOUNT: 0\n") or ""))
check("parse_spec: 블록 없는 FILE은 오류", "블록이 하나도" in (spec_error("FILE: a\n") or ""))
check("parse_spec: 빈 패치파일은 오류", "FILE:이 없다" in (spec_error("") or ""))

# ---- apply_blocks
text = "첫째 줄\n둘째 줄\n셋째 줄\n"
new, results = pt.apply_blocks(text, [pt.Block("둘째 줄", "2번째 줄")])
check("apply_blocks: 1곳 일치 치환", new == "첫째 줄\n2번째 줄\n셋째 줄\n" and results[0].ok and results[0].lines == [2])
new, results = pt.apply_blocks(text, [pt.Block("없는 문장", "x")])
check("apply_blocks: 0곳이면 본문 그대로·실패", new == text and not results[0].ok and results[0].found == 0
      and "첫 줄도 파일에 없다" in results[0].hint)
new, results = pt.apply_blocks(text, [pt.Block("둘째 줄\n넷째 줄", "x")])
check("apply_blocks: 첫 줄만 있는 곳을 알려 준다", not results[0].ok and "[2]" in results[0].hint, results[0].hint)
dup = "같은 줄\n다른 줄\n같은 줄\n"
new, results = pt.apply_blocks(dup, [pt.Block("같은 줄", "x")])
check("apply_blocks: 2곳이면 쓰지 않고 줄 번호를 알려 준다", new == dup and not results[0].ok and results[0].found == 2
      and results[0].lines == [1, 3] and "COUNT:를 2" in results[0].hint, results[0].hint)
new, results = pt.apply_blocks(dup, [pt.Block("같은 줄", "x", count=2)])
check("apply_blocks: COUNT 2이면 둘 다 치환", new == "x\n다른 줄\nx\n" and results[0].ok)
new, results = pt.apply_blocks(dup, [pt.Block("같은 줄", "x", count=3)])
check("apply_blocks: COUNT가 실제와 다르면 실패", new == dup and not results[0].ok)
new, results = pt.apply_blocks("a\nb\n", [pt.Block("a", "b"), pt.Block("b", "c", count=2)])
check("apply_blocks: 앞 블록의 결과 위에 다음 블록이 적용된다", new == "c\nc\n" and all(r.ok for r in results))
new, results = pt.apply_blocks("a\nb\n", [pt.Block("a", "A"), pt.Block("없음", "x")])
check("apply_blocks: 뒤 블록이 실패하면 앞 블록의 결과도 버린다", new == "a\nb\n" and results[0].ok and not results[1].ok)
crlf_text = "가\r\n나\r\n다\r\n"
new, results = pt.apply_blocks(crlf_text, [pt.Block("가\n나", "A\nB\nC")])
check("apply_blocks: CRLF 파일에서 LF로 쓴 여러 줄 블록이 맞고, 새 문장도 CRLF가 된다",
      new == "A\r\nB\r\nC\r\n다\r\n" and results[0].ok, repr(new))
check("apply_blocks: CRLF 파일 결과에 LF만 있는 줄이 없다", new.count("\n") == new.count("\r\n"))

# ---- 줄바꿈·인코딩·사후 점검
check("newline_style: CRLF 다수", pt.newline_style("a\r\nb\r\nc\n") == "\r\n")
check("newline_style: LF 다수·줄바꿈 없음", pt.newline_style("a\nb\r\n") == "\n" and pt.newline_style("abc") == "\n")
check("detect_encoding: BOM", pt.detect_encoding(b"\xff\xfea\x00") == "utf-16" and pt.detect_encoding(b"\xef\xbb\xbfab") == "utf-8-sig"
      and pt.detect_encoding("가".encode()) == "utf-8")
check("encode: utf-16은 LE BOM을 붙이고 되읽힌다", pt.encode("가나\r\n", "utf-16").decode("utf-16") == "가나\r\n")
check("post_check: 정상", pt.post_check("a\r\nb\r\n", "a\r\nc\r\n") == [])
check("post_check: CRLF 파일에 LF 줄이 늘면 잡는다", any("CRLF" in p for p in pt.post_check("a\r\nb\r\n", "a\r\nb\r\nc\n")))
check("post_check: LF 파일에 CRLF가 생기면 잡는다", any("LF 파일" in p for p in pt.post_check("a\nb\n", "a\r\nb\r\n")))
check("post_check: 제어 문자가 늘면 잡는다(\\f)", any("제어 문자" in p for p in pt.post_check("a\n", "a\x0c\n")))
check("post_check: 줄바꿈·탭 외 제어 문자는 \\x0b, \\x00도 잡는다", len(pt.post_check("a", "a\x0b")) == 1 and len(pt.post_check("a", "a\x00")) == 1)
check("post_check: 원래 있던 제어 문자는 늘지 않으면 통과", pt.post_check("a\x0c\n", "b\x0c\n") == [])
check("post_check: 탭은 제어 문자가 아니다", pt.post_check("a\n", "a\t\n") == [])

# ---- 통합(임시 폴더)
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    backup = root / "backup"
    lf = root / "lf.md"
    crlf = root / "crlf.md"
    lf.write_bytes("머리\n본문 하나\n본문 둘\n".encode("utf-8"))
    crlf.write_bytes("머리\r\n본문 하나\r\n본문 둘\r\n".encode("utf-8"))
    spec = root / "spec.txt"

    def write_spec(body):
        spec.write_bytes(body.encode("utf-8"))

    write_spec("FILE: lf.md\n<<<<\n본문 하나\n====\n수정 하나\n>>>>\nFILE: crlf.md\n<<<<\n본문 하나\n본문 둘\n====\n수정 하나\n수정 둘\n수정 셋\n>>>>\n")
    before_lf, before_crlf = lf.read_bytes(), crlf.read_bytes()
    code, out = run_main([str(spec), "--root", str(root)])
    check("통합: 미리보기는 0을 돌려주고 아무것도 쓰지 않는다", code == 0 and lf.read_bytes() == before_lf and crlf.read_bytes() == before_crlf
          and "미리보기 통과" in out, out)
    code, out = run_main([str(spec), "--root", str(root), "--apply", "--backup-dir", str(backup)])
    check("통합: --apply는 0을 돌려준다", code == 0, out)
    check("통합: LF 파일은 LF 그대로", lf.read_bytes() == "머리\n수정 하나\n본문 둘\n".encode("utf-8"), repr(lf.read_bytes()))
    check("통합: CRLF 파일은 CRLF 그대로(바이트)", crlf.read_bytes() == "머리\r\n수정 하나\r\n수정 둘\r\n수정 셋\r\n".encode("utf-8"), repr(crlf.read_bytes()))
    backups = sorted(p.name for p in backup.iterdir()) if backup.exists() else []
    check("통합: 백업이 원본 바이트 그대로 있다", backups == ["01_lf.md", "02_crlf.md"]
          and (backup / "01_lf.md").read_bytes() == before_lf and (backup / "02_crlf.md").read_bytes() == before_crlf, str(backups))

    # 한 파일이라도 어긋나면 아무것도 쓰지 않는다
    before_lf, before_crlf = lf.read_bytes(), crlf.read_bytes()
    write_spec("FILE: lf.md\n<<<<\n수정 하나\n====\n또 수정\n>>>>\nFILE: crlf.md\n<<<<\n없는 문장\n====\nx\n>>>>\n")
    code, out = run_main([str(spec), "--root", str(root), "--apply", "--backup-dir", str(root / "backup2")])
    check("통합: 둘째 파일이 어긋나면 종료 코드 2, 첫 파일도 쓰지 않는다", code == 2 and lf.read_bytes() == before_lf and crlf.read_bytes() == before_crlf
          and not (root / "backup2").exists(), out)
    check("통합: 실패 출력에 어느 블록이 왜 틀렸는지 나온다", "FAIL 블록 1" in out and "아무것도 쓰지 않았다" in out, out)

    # 중복 앵커
    lf.write_bytes("같은\n사이\n같은\n".encode("utf-8"))
    before_lf = lf.read_bytes()
    write_spec("FILE: lf.md\n<<<<\n같은\n====\n다른\n>>>>\n")
    code, out = run_main([str(spec), "--root", str(root), "--apply", "--backup-dir", str(root / "backup3")])
    check("통합: 앵커가 2곳이면 쓰지 않고 줄 번호를 보여 준다", code == 2 and lf.read_bytes() == before_lf and "[1, 3]" in out, out)

    # 없는 파일
    write_spec("FILE: nofile.md\n<<<<\nx\n====\ny\n>>>>\n")
    code, out = run_main([str(spec), "--root", str(root), "--apply"])
    check("통합: 없는 파일은 종료 코드 2", code == 2 and "파일이 없다" in out, out)

    # 패치파일 오류
    write_spec("FILE: lf.md\n<<<<\nx\n")
    code, out = run_main([str(spec), "--root", str(root), "--apply"])
    check("통합: 패치파일 형식 오류는 종료 코드 4", code == 4 and "패치파일 오류" in out, out)
    code, out = run_main([str(root / "nospec.txt"), "--root", str(root)])
    check("통합: 패치파일이 없으면 종료 코드 4", code == 4, out)

    # 사후 점검 실패(제어 문자를 넣는 새 문장)
    lf.write_bytes("머리\n본문\n".encode("utf-8"))
    before_lf = lf.read_bytes()
    spec.write_bytes("FILE: lf.md\n<<<<\n본문\n====\nC:\\code\\0_rules\f\n>>>>\n".encode("utf-8"))
    code, out = run_main([str(spec), "--root", str(root), "--apply", "--backup-dir", str(root / "backup4")])
    check("통합: 새 문장에 제어 문자가 있으면 종료 코드 3, 쓰지 않는다", code == 3 and lf.read_bytes() == before_lf and "제어 문자가 늘었다" in out, out)

    # 역슬래시 경로는 그대로 들어간다(셸을 거치지 않으므로 \0, \f, \n이 글자로 남는다)
    spec.write_bytes("FILE: lf.md\n<<<<\n본문\n====\nC:\\code\\0_rules\\foo\\new.md\n>>>>\n".encode("utf-8"))
    code, out = run_main([str(spec), "--root", str(root), "--apply", "--backup-dir", str(root / "backup5")])
    data = lf.read_bytes().decode("utf-8")
    check("통합: Windows 경로(역슬래시)가 글자 그대로 들어가고 제어 문자는 없다",
          code == 0 and "C:\\code\\0_rules\\foo\\new.md" in data and not pt.CONTROL.search(data), repr(data))

    # UTF-16(BOM) 파일
    u16 = root / "u16.txt"
    u16.write_bytes(b"\xff\xfe" + "가\r\n나\r\n".encode("utf-16-le"))
    before = u16.read_bytes()
    spec.write_bytes("FILE: u16.txt\n<<<<\n나\n====\n다\n>>>>\n".encode("utf-8"))
    code, out = run_main([str(spec), "--root", str(root), "--apply", "--backup-dir", str(root / "backup6")])
    check("통합: UTF-16 파일의 인코딩·BOM·CRLF를 유지한다", code == 0 and u16.read_bytes() == b"\xff\xfe" + "가\r\n다\r\n".encode("utf-16-le")
          and (root / "backup6" / "01_u16.txt").read_bytes() == before, repr(u16.read_bytes()))

    # UTF-8 BOM 파일
    bom = root / "bom.txt"
    bom.write_bytes(b"\xef\xbb\xbf" + "가\n나\n".encode("utf-8"))
    spec.write_bytes("FILE: bom.txt\n<<<<\n나\n====\n다\n>>>>\n".encode("utf-8"))
    code, out = run_main([str(spec), "--root", str(root), "--apply", "--backup-dir", str(root / "backup7")])
    check("통합: UTF-8 BOM 파일의 BOM을 유지한다", code == 0 and bom.read_bytes() == b"\xef\xbb\xbf" + "가\n다\n".encode("utf-8"), repr(bom.read_bytes()))

    # 심볼릭 링크는 링크가 아니라 원본을 고친다
    original = root / "original.md"
    original.write_bytes("원본 문장\n".encode("utf-8"))
    link = root / "link.md"
    try:
        os.symlink(original, link)
        linked = True
    except (OSError, NotImplementedError):
        linked = False
    if linked:
        spec.write_bytes("FILE: link.md\n<<<<\n원본 문장\n====\n고친 문장\n>>>>\n".encode("utf-8"))
        code, out = run_main([str(spec), "--root", str(root), "--apply", "--backup-dir", str(root / "backup8")])
        check("통합: 심볼릭 링크 경로로 고쳐도 링크가 유지되고 원본이 바뀐다",
              code == 0 and link.is_symlink() and original.read_bytes() == "고친 문장\n".encode("utf-8") and "심볼릭 링크" in out, out)
    else:
        print("SKIP 심볼릭 링크 시험(이 환경에서는 링크를 만들 수 없다)")

    # 절대경로
    abs_file = root / "abs.md"
    abs_file.write_bytes("절대\n".encode("utf-8"))
    spec.write_bytes(f"FILE: {abs_file}\n<<<<\n절대\n====\n상대\n>>>>\n".encode("utf-8"))
    code, out = run_main([str(spec), "--apply", "--backup-dir", str(root / "backup9")])
    check("통합: 절대경로 FILE도 된다", code == 0 and abs_file.read_bytes() == "상대\n".encode("utf-8"), out)

print()
print(f"{len(failures)} failure(s)" if failures else "ALL PASSED")
sys.exit(1 if failures else 0)
