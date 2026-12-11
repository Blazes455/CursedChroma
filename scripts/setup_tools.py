"""Helper script to inspect portable OpenRGB / LibreHardwareMonitor / SteelSeries paths."""

from __future__ import annotations

import os
import sys

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from app.backend.paths import (
    find_lhm_dll,
    find_openrgb_exe,
    find_steelseries_core_props,
    get_tools_dir,
    get_user_data_dir,
)


def main() -> int:
    print("=== CursedChroma Portable Environment Audit ===")
    print(f"Data Dir        : {get_user_data_dir()}")
    print(f"Tools Dir       : {get_tools_dir()}")
    print(f"OpenRGB Exe     : {find_openrgb_exe() or '(Not found — place in tools/OpenRGB/ or install globally)'}")
    print(f"LHM DLL         : {find_lhm_dll() or '(Not found — optional, psutil/sysfs fallback active)'}")
    print(f"SteelSeries GG  : {find_steelseries_core_props() or '(Not found — auto-disables cleanly if not installed)'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
