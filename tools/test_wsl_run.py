"""wsl_run.ps1 통합 시험 (실제 WSL을 부른다. WSL·가상환경이 없으면 건너뛴다).

실행: python -X utf8 -I tools/test_wsl_run.py   (실패가 있으면 종료 코드 1, 건너뛰면 0)
시험용 스크립트는 임시 폴더에 만들고 끝나면 지운다. DB·네트워크·GPU를 쓰지 않는다.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TOOLS = Path(os.path.dirname(os.path.abspath(__file__)))
ROOT = TOOLS.parent
BACKEND = ROOT / "clip-app" / "backend"
WSL_RUN = TOOLS / "wsl_run.ps1"

failures = []


def check(name, condition, detail=""):
    print(("PASS " if condition else "FAIL ") + name + (f"  — {detail}" if detail and not condition else ""))
    if not condition:
        failures.append(name)


def available():
    if not shutil.which("wsl.exe"):
        return "wsl.exe가 없다"
    try:
        probe = subprocess.run(["wsl.exe", "-d", "Ubuntu", "--cd", str(BACKEND), "-e", "test", "-x", ".venv/bin/python"], capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as error:
        return f"WSL을 부를 수 없다: {error}"
    return None if probe.returncode == 0 else "Ubuntu 배포판 또는 clip-app/backend/.venv가 없다"


def run(shell, *args):
    """(종료 코드, stdout, stderr). 출력은 UTF-8로 읽고 앞의 BOM은 뗀다."""
    command = [shell, "-NoProfile", "-NonInteractive", "-File", str(WSL_RUN), *args]
    result = subprocess.run(command, capture_output=True, timeout=300)
    return (result.returncode, result.stdout.decode("utf-8", "replace").lstrip("﻿"), result.stderr.decode("utf-8", "replace").lstrip("﻿"))


reason = available()
if reason:
    print(f"SKIP 전체: {reason}")
    sys.exit(0)

shells = [s for s in ("pwsh.exe", "powershell.exe") if shutil.which(s)]
with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)

    def script(name, body):
        path = work / name
        path.write_bytes(body.encode("utf-8"))
        return str(path)

    exit7 = script("exit7.py", "import sys\nsys.exit(7)\n")
    exit0 = script("exit0.py", "print('ok')\n")
    argv_py = script("argv.py", "import json, sys\nprint(json.dumps(sys.argv[1:], ensure_ascii=False))\n")
    korean = script("korean.py", "print('한글 출력 ✓ 정상')\n")
    err_py = script("err.py", "import sys\nprint('to-stdout')\nprint('에러 줄', file=sys.stderr)\n")
    ten = script("ten.py", "import sys\nfor i in range(1, 11):\n    print(f'line {i}')\nsys.exit(3)\n")
    marker = work / "marker.txt"
    # WSL 안의 파이썬은 Windows 경로를 모른다(역슬래시가 글자로 남아 작업 폴더에 엉뚱한 파일이 생긴다). wslpath로 바꾼 경로를 쓴다.
    marker_wsl = subprocess.run(["wsl.exe", "-d", "Ubuntu", "-e", "wslpath", "-a", str(marker)], capture_output=True, text=True, encoding="utf-8").stdout.strip()
    assert marker_wsl.startswith("/mnt/"), marker_wsl
    marker_py = script("marker.py", f"open({marker_wsl!r}, 'w').write('ran')\n")
    (work / "sib.py").write_bytes("VALUE = 41\n".encode("utf-8"))
    sib_py = script("usesib.py", "import sib\nprint('sibling', sib.VALUE + 1)\n")

    for shell in shells:
        label = "5.1" if shell == "powershell.exe" else "7"
        code, out, _ = run(shell, exit7)
        check(f"[{label}] 종료 코드 7이 그대로 나온다", code == 7, f"{code} {out!r}")
        code, out, _ = run(shell, exit0)
        check(f"[{label}] 종료 코드 0과 출력", code == 0 and out.strip() == "ok", f"{code} {out!r}")
        code, out, _ = run(shell, argv_py, "--name", "공백 있는 값", "plain", "--flag")
        check(f"[{label}] 공백·한글 인자가 그대로 전달된다(--옵션 포함)", code == 0 and json.loads(out.strip()) == ["--name", "공백 있는 값", "plain", "--flag"], out)
        code, out, _ = run(shell, argv_py)
        check(f"[{label}] 인자가 없으면 빈 인자가 끼지 않는다", code == 0 and json.loads(out.strip()) == [], out)
        code, out, _ = run(shell, korean)
        check(f"[{label}] 한글 출력이 깨지지 않는다", code == 0 and "한글 출력 ✓ 정상" in out, repr(out))
        code, out, _ = run(shell, "-Tail", "3", ten)
        lines = [l for l in out.splitlines() if l.strip()]
        check(f"[{label}] -Tail은 마지막 줄만 보이고 종료 코드(3)는 그대로", code == 3 and lines[-3:] == ["line 8", "line 9", "line 10"] and "line 1" not in out.replace("line 10", "") and "생략" in out, f"{code} {out!r}")
        log = work / f"log_{label}.txt"
        code, out, _ = run(shell, "-LogFile", str(log), ten)
        logged = log.read_bytes().decode("utf-8") if log.exists() else ""
        check(f"[{label}] -LogFile에 전체 출력이 UTF-8로 저장되고 종료 코드(3)는 그대로", code == 3 and logged.splitlines() == [f"line {i}" for i in range(1, 11)], f"{code} {logged!r}")

    if "pwsh.exe" in shells:
        shell = "pwsh.exe"
        code, out, err = run(shell, err_py)
        check("[7] stderr 줄도 보인다(종료 코드 0)", code == 0 and "to-stdout" in out + err and "에러 줄" in out + err, f"{out!r} {err!r}")
        code, out, err = run(shell, "-Tail", "5", err_py)
        check("[7] -Tail에서도 stderr 줄이 합쳐져 보인다", code == 0 and "에러 줄" in out + err, f"{out!r} {err!r}")
        code, out, err = run(shell, str(work / "없는스크립트.py"))
        check("[7] 스크립트가 없으면 종료 코드 2", code == 2 and "스크립트 파일이 없다" in err, f"{code} {err!r}")
        code, out, err = run(shell, exit0, "-Dir", str(work / "없는폴더"))
        check("[7] 작업 폴더가 없으면 종료 코드 2", code == 2 and "작업 폴더가 없다" in err, f"{code} {err!r}")
        code, out, err = run(shell, exit0, "-Dir", str(work))
        check("[7] 작업 폴더에 .venv가 없으면 종료 코드 2", code == 2 and ".venv" in err, f"{code} {err!r}")
        code, out, err = run(shell, marker_py, "-DryRun")
        check("[7] -DryRun은 실행하지 않고 부를 명령만 보여 준다", code == 0 and out.startswith("wsl.exe -d Ubuntu") and not marker.exists(), f"{code} {out!r}")
        code, out, err = run(shell, marker_py)
        check("[7] 실제로 실행하면 파일이 만들어진다", code == 0 and marker.exists())
        code, out, err = run(shell, sib_py)
        check("[7] 기본은 같은 폴더의 모듈을 가져올 수 있다", code == 0 and "sibling 42" in out, f"{code} {out!r} {err!r}")
        code, out, err = run(shell, sib_py, "-Isolated")
        check("[7] -Isolated는 같은 폴더 모듈을 못 가져온다(종료 코드 1)", code == 1 and "ModuleNotFoundError" in out + err, f"{code} {out!r} {err!r}")
        relative = os.path.relpath(exit7, BACKEND)
        code, out, err = run(shell, relative)
        check("[7] -Dir 기준 상대 경로 스크립트도 된다", code == 7, f"{code} {relative} {err!r}")
        code, out, err = run(shell, exit0, "-Distro", "없는배포판")
        check("[7] 없는 배포판이면 종료 코드 2", code == 2, f"{code} {out!r} {err!r}")

print()
print(f"{len(failures)} failure(s)" if failures else "ALL PASSED")
sys.exit(1 if failures else 0)
