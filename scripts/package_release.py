"""Release packaging script for building CursedChroma.exe with PyInstaller + CursedChroma.spec."""

from __future__ import annotations

import os
import subprocess
import sys

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main() -> int:
    spec_path = os.path.join(ROOT_DIR, "CursedChroma.spec")
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", spec_path]
    print(f"Building CursedChroma release using {spec_path}...")
    proc = subprocess.run(cmd, cwd=ROOT_DIR)
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
