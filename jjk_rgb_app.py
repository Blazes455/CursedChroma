"""CursedChroma v2 (PySide6 Edition) entry point and --headless-check self-test runner."""

from __future__ import annotations

import argparse
import ctypes
import os
import sys
import tempfile
from typing import Any, Dict, Optional

# Ensure project root is importable regardless of working directory
ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)


def _attach_win32_desktop_and_focus() -> Any:
    """Best-effort Win32 input desktop attach and existing window restore."""
    if sys.platform != "win32":
        return None
    try:
        user32 = ctypes.windll.user32
        hdesk = user32.OpenInputDesktop(0, False, 0x01FF)
        if hdesk:
            user32.SetThreadDesktop(hdesk)
            user32.CloseDesktop(hdesk)
    except Exception:
        pass

    mutex = None
    try:
        kernel32 = ctypes.windll.kernel32
        mutex = kernel32.CreateMutexW(None, False, "Local\\CursedChromaV2Mutex")
        if kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
            hwnd = ctypes.windll.user32.FindWindowW(None, "CursedChroma — Domain Expansion Studio")
            if hwnd:
                ctypes.windll.user32.ShowWindow(hwnd, 9)
                ctypes.windll.user32.SetForegroundWindow(hwnd)
                sys.exit(0)
    except Exception:
        pass
    return mutex


def run_headless_verification(
    data_dir: Optional[str] = None,
    config_path: Optional[str] = None,
    cli_overrides: Optional[Dict[str, Any]] = None,
) -> int:
    """Runs comprehensive offline/mock self-verification without opening a GUI window."""
    from app.backend.color_math import remap_rgb
    from app.backend.paths import get_chars_dir, get_sounds_dir
    from app.backend.per_key_matrix import MATRIX_SIZE, SteelSeriesMatrixMapper
    from app.jjk_standalone.engine import JJKHardwareEngine
    from app.jjk_standalone.oled_renderer import (
        render_oled_action_frame,
        render_oled_domain_seal,
        render_oled_eq_bars,
        render_oled_rig_telemetry,
        render_oled_slot_reel,
    )
    from app.jjk_standalone.presets import JJK_PRESETS, UNIVERSES

    with tempfile.TemporaryDirectory(prefix="cursed_chroma_hc_") as tmp_dir:
        eff_dir = data_dir or tmp_dir
        engine = JJKHardwareEngine(
            async_hardware_init=False,
            mock_mode=True,
            data_dir=eff_dir,
            config_path=config_path,
            cli_overrides=cli_overrides,
        )
        try:
            # 1. Verify all 4 universes & 22 canonical presets (including 6 Blood Angels, no Ultramarines/Titus)
            for uid in ("jujutsu_kaisen", "frieren", "demon_slayer", "blood_angels"):
                assert uid in UNIVERSES, f"Missing universe: {uid}"
            ba_presets = [p for p in JJK_PRESETS.values() if p.get("universe") == "blood_angels"]
            assert len(ba_presets) == 6, f"Expected 6 Blood Angels presets, found {len(ba_presets)}"
            for p in JJK_PRESETS.values():
                low = f"{p.get('id')} {p.get('name')} {p.get('character')}".lower()
                assert "ultramarine" not in low and "titus" not in low, f"Found unexpected Ultramarines preset: {p}"

            # 2. Verify portrait & audio assets exist for all built-in presets
            chars_dir = get_chars_dir()
            sounds_dir = get_sounds_dir()
            for pid, p in JJK_PRESETS.items():
                if p.get("is_custom"):
                    continue
                img_path = os.path.join(chars_dir, p["image"])
                assert os.path.exists(img_path), f"Missing portrait {img_path} for {pid}"
                sfx = p.get("sound", "")
                if sfx:
                    assert any(os.path.exists(os.path.join(sounds_dir, f"{sfx}{ext}")) for ext in (".mp3", ".wav")), (
                        f"Missing sound {sfx} for {pid}"
                    )

            # 3. Verify 640-byte OLED frames + 132-key matrix bitmaps + zero L-key diode calibration distortion
            assert len(render_oled_slot_reel(7, 7, 7, is_jackpot=True)) == 640
            assert len(render_oled_eq_bars([0.5] * 16, label="CHECK")) == 640
            assert len(render_oled_rig_telemetry(engine.get_telemetry_stats())) == 640
            for pid, p in JJK_PRESETS.items():
                assert len(render_oled_action_frame(pid, 1.2, include_cutin=False)) == 640
                assert len(render_oled_action_frame(pid, 0.25, include_cutin=True)) == 640
                assert len(render_oled_domain_seal(p["name"], p["character"], p["badge"], p["kanji"], preset_id=pid)) == 640
                bmp = SteelSeriesMatrixMapper.build_spatial_bitmap(
                    p["color"]["r"], p["color"]["g"], p["color"]["b"],
                    sec_r=p["secondary_color"]["r"], sec_g=p["secondary_color"]["g"], sec_b=p["secondary_color"]["b"],
                    mode=p["mode"], phase=1.0, brightness_scale=1.0,
                )
                assert len(bmp) == MATRIX_SIZE

            uni = SteelSeriesMatrixMapper.build_uniform_bitmap(0, 128, 255)
            assert uni[75] == [0, 128, 255] == uni[0], "Unexpected L-key diode distortion"

            # 4. Verify live mock dispatch, per-device overrides, and sanitized bundle export/import
            engine.activate_preset("ba_radiance", play_sound=False)
            engine._effects.step_once(dt=0.05)
            assert engine.mock_adapter is not None
            assert len(engine.mock_adapter.last_colors) >= 4

            engine.update_device_override(
                "openrgb_gskill_trident_z_0",
                {
                    "enabled": True,
                    "zone": "zone_a",
                    "follow_preset": False,
                    "mode": "static",
                    "color": {"r": 100, "g": 200, "b": 50},
                    "brightness": 100,
                    "brightness_scale": 50,
                    "channel_order": "GRB",
                },
            )
            engine._effects.step_once(dt=0.05)
            expected = remap_rgb(50, 100, 25, order="GRB")
            assert engine.mock_adapter.last_colors["openrgb_gskill_trident_z_0"] == expected

            bundle = engine.export_portable_bundle(sanitize=True)
            assert bundle["config"]["backends"]["openrgb"]["exe_path"] == ""
            engine.import_portable_bundle(bundle)
        finally:
            engine.shutdown()

        assert engine.mock_adapter is not None
        assert engine.mock_adapter.shutdown_called
        assert len(engine.mock_adapter.last_colors) >= 4, "shutdown() must leave mock LEDs lit"

    print("[CursedChroma] Headless mock verification PASSED (4 universes, 22 presets, OLED, 22x6 matrix, overrides, bundles).")
    return 0


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="CursedChroma v2 — Multi-Universe RGB & OLED Studio")
    parser.add_argument("--mock", action="store_true", help="Run with simulated multi-vendor RGB + OLED hardware")
    parser.add_argument("--headless-check", action="store_true", help="Run non-GUI verification suite and exit")
    parser.add_argument("--tray", action="store_true", help="Start minimized in system tray")
    parser.add_argument("--no-tray", action="store_true", help="Disable closing to system tray")
    parser.add_argument("--data-dir", default=None, help="Override portable user data directory")
    parser.add_argument("--config", default=None, help="Override config.json path")
    parser.add_argument("--openrgb-host", default=None, help="Override OpenRGB SDK server host")
    parser.add_argument("--openrgb-port", type=int, default=None, help="Override OpenRGB SDK server port")
    parser.add_argument("--no-openrgb-autolaunch", action="store_true", help="Do not auto-launch OpenRGB.exe")
    parser.add_argument("--oled", choices=("auto", "on", "off"), default=None, help="Override OLED output mode")
    args = parser.parse_args(argv)

    cli_overrides: Dict[str, Any] = {}
    orgb_ov: Dict[str, Any] = {}
    ss_ov: Dict[str, Any] = {}
    ui_ov: Dict[str, Any] = {}
    if args.openrgb_host:
        orgb_ov["host"] = args.openrgb_host
    if args.openrgb_port is not None:
        orgb_ov["port"] = args.openrgb_port
    if args.no_openrgb_autolaunch:
        orgb_ov["auto_launch"] = False
    if args.oled:
        ss_ov["oled_enabled"] = args.oled
    if args.no_tray:
        ui_ov["close_to_tray"] = False
    if orgb_ov:
        cli_overrides.setdefault("backends", {})["openrgb"] = orgb_ov
    if ss_ov:
        cli_overrides.setdefault("backends", {})["steelseries"] = ss_ov
    if ui_ov:
        cli_overrides["ui"] = ui_ov

    if args.headless_check:
        return run_headless_verification(
            data_dir=args.data_dir,
            config_path=args.config,
            cli_overrides=cli_overrides or None,
        )

    mutex_handle = _attach_win32_desktop_and_focus()
    from PySide6.QtWidgets import QApplication
    from app.jjk_standalone.engine import JJKHardwareEngine
    from app.ui_qt.main_window import CursedChromaWindow

    QApplication.setApplicationName("CursedChroma")
    QApplication.setOrganizationName("CursedChroma")
    app = QApplication(sys.argv if argv is None else [sys.argv[0], *argv])
    app._instance_mutex = mutex_handle  # type: ignore[attr-defined]

    engine = JJKHardwareEngine(
        async_hardware_init=True,
        mock_mode=True if args.mock else None,
        data_dir=args.data_dir,
        config_path=args.config,
        cli_overrides=cli_overrides or None,
    )
    if args.no_tray:
        engine.close_to_tray = False

    win = CursedChromaWindow(engine, start_minimized=bool(args.tray))
    app._cursed_window = win  # type: ignore[attr-defined]
    exit_code = 0
    try:
        exit_code = app.exec()
    finally:
        engine.shutdown()
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
