"""Compare the pinned versions in the dependency files with what the backend venv has installed (read-only).

Declared versions = requirements.txt, overridden by requirements-wsl-gpu.txt. The GPU file is installed
second, so its torch/torchvision/torchaudio/protobuf pins win; installing requirements.txt alone would
replace torch 2.11.0+cu128 with 2.6.0. Only `name==version` lines are compared; other lines are listed
but not checked.

Usage (WSL, from clip-app/backend):
    .venv/bin/python requirements_check.py

Exit status: 0 = every pin matches, 1 = a pin differs or is not installed,
2 = not run with this directory's .venv (the answer would be meaningless).
"""

import re
import sys
from importlib import metadata
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEPENDENCY_FILES = ["requirements.txt", "requirements-wsl-gpu.txt"]  # a later file wins
PIN = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)\s*==\s*([^\s;#]+)")


def read_text(path: Path) -> str:
    raw = path.read_bytes()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):  # requirements.txt is UTF-16 with a BOM
        return raw.decode("utf-16")
    return raw.decode("utf-8-sig")


def canonical(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def read_pins() -> tuple[dict[str, tuple[str, str, str]], list[str]]:
    """Return ({canonical name: (name, version, file)}, lines that are not `name==version` pins)."""
    pins: dict[str, tuple[str, str, str]] = {}
    not_compared: list[str] = []
    for filename in DEPENDENCY_FILES:
        for line in read_text(HERE / filename).splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            match = PIN.match(line)
            if match:
                pins[canonical(match.group(1))] = (match.group(1), match.group(2), filename)
            else:
                not_compared.append(f"{filename}: {line}")
    return pins, not_compared


def main() -> int:
    venv = HERE / ".venv"
    if Path(sys.prefix).resolve() != venv.resolve():
        print(f"Run this with {venv / 'bin' / 'python'}. It is running under {sys.prefix}, so the result would be meaningless.")
        return 2

    pins, not_compared = read_pins()
    differences = []
    for key, (name, declared, filename) in sorted(pins.items()):
        try:
            installed = metadata.version(key)
        except metadata.PackageNotFoundError:
            installed = "(not installed)"
        if installed != declared:
            differences.append((name, declared, installed, filename))

    print(f"{len(pins)} pins from {' + '.join(DEPENDENCY_FILES)}; {len(differences)} differ")
    if differences:
        width = max(len(name) for name, *_ in differences)
        print(f"  {'package':<{width}}  {'declared':<16}  {'installed':<16}  declared in")
        for name, declared, installed, filename in differences:
            print(f"  {name:<{width}}  {declared:<16}  {installed:<16}  {filename}")
    for line in not_compared:
        print(f"  not compared: {line}")
    if differences:
        print("Do not downgrade the venv to match the file, and do not edit the file silently: report it (see 2. 프로젝트 가이드라인.mdc).")
        return 1
    print("OK: the installed versions match the dependency files.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
