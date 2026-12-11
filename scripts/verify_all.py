"""Master verification script for CursedChroma v2 (PySide6 Edition)."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _run_step(name: str, cmd: list[str], env: dict[str, str] | None = None):
    print(f"\n=== [{name}] ===")
    full_env = os.environ.copy()
    if env:
        full_env.update(env)
    proc = subprocess.run(cmd, cwd=ROOT_DIR, env=full_env)
    if proc.returncode != 0:
        raise SystemExit(f"Verification step failed ({name}) with code {proc.returncode}")


def _offscreen_qt_smoke():
    print("\n=== [PySide6 Offscreen UI Smoke Test] ===")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    if ROOT_DIR not in sys.path:
        sys.path.insert(0, ROOT_DIR)

    from PySide6.QtWidgets import QApplication
    from app.jjk_standalone.engine import JJKHardwareEngine
    from app.ui_qt.main_window import CursedChromaWindow

    app = QApplication.instance() or QApplication(["cursed_chroma_smoke"])
    with tempfile.TemporaryDirectory(prefix="cursed_qt_smoke_") as tmp_dir:
        engine = JJKHardwareEngine(async_hardware_init=False, mock_mode=True, data_dir=tmp_dir)
        win = CursedChromaWindow(engine, start_minimized=False)
        try:
            engine.activate_preset("ba_radiance", play_sound=False)
            win.sync_now(force_grid=True)
            win.studio_drawer.setVisible(True)
            for tab_idx in range(win.studio_drawer.tabs.count()):
                win.studio_drawer.tabs.setCurrentIndex(tab_idx)
                app.processEvents()
            pix = win.grab()
            assert not pix.isNull() and pix.width() >= 900 and pix.height() >= 600
            print(f"[Offscreen UI Smoke] Rendered main window cleanly ({pix.width()}x{pix.height()}).")
        finally:
            win._force_quit_requested = True
            win.close()
            engine.shutdown()


def main() -> int:
    _run_step("pyflakes", [sys.executable, "-m", "pyflakes", "jjk_rgb_app.py", "app", "scripts", "tests"])
    _run_step("unittest", [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"])
    _run_step("headless-check", [sys.executable, "jjk_rgb_app.py", "--headless-check", "--mock"])
    _offscreen_qt_smoke()
    print("\nALL CURSEDCHROMA VERIFICATION GATES PASSED!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
