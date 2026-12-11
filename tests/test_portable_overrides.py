import json
import os
import tempfile
import unittest
from unittest.mock import patch

from app.backend.color_math import remap_rgb
from app.backend.config import ConfigManager, normalize_device_override
from app.jjk_standalone.engine import JJKHardwareEngine


class TestPortableOverrides(unittest.TestCase):
    def test_config_precedence_defaults_file_env_cli(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg_path = os.path.join(tmp_dir, "config.json")
            with open(cfg_path, "w", encoding="utf-8") as f:
                json.dump({"backends": {"openrgb": {"host": "10.0.0.5", "port": 7000}}}, f)

            env_patch = {
                "CURSEDCHROMA_OPENRGB_HOST": "192.168.1.50",
                "CURSEDCHROMA_OPENRGB_PORT": "7100",
                "CURSEDCHROMA_STEELSERIES_OLED": "off",
            }
            cli_patch = {"backends": {"openrgb": {"port": 7200}}}

            with patch.dict(os.environ, env_patch, clear=False):
                cm = ConfigManager(
                    data_dir=tmp_dir,
                    config_path=cfg_path,
                    cli_overrides=cli_patch,
                )
                cfg = cm.get()
                self.assertEqual(cfg["backends"]["openrgb"]["host"], "192.168.1.50")
                self.assertEqual(cfg["backends"]["openrgb"]["port"], 7200)
                self.assertEqual(cfg["backends"]["steelseries"]["oled_enabled"], "off")

    def test_device_overrides_routing_exclusion_cap_and_channel_order(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            engine = JJKHardwareEngine(async_hardware_init=False, mock_mode=True, data_dir=tmp_dir)
            try:
                engine.activate_preset("unlimited_void", play_sound=False)
                mock = engine.mock_adapter
                self.assertIsNotNone(mock)

                # Exclude Cooler and configure RAM with standalone GRB @ 50% cap
                engine.update_device_override("openrgb_corsair_commander_core_0", {"enabled": False, "zone": "excluded"})
                engine.update_device_override(
                    "openrgb_gskill_trident_z_0",
                    {
                        "enabled": True,
                        "alias": "My RAM",
                        "zone": "zone_a",
                        "follow_preset": False,
                        "mode": "static",
                        "color": {"r": 200, "g": 40, "b": 100},
                        "brightness": 100,
                        "brightness_scale": 50,
                        "channel_order": "GRB",
                    },
                )
                # Clear prior frames safely under lock/sync and verify excluded device never receives new draws
                mock.last_colors.clear()
                cooler_before = mock.apply_counts.get("openrgb_corsair_commander_core_0", 0)
                engine.set_brightness(100)
                engine._effects.step_once(dt=0.05)

                self.assertEqual(mock.apply_counts.get("openrgb_corsair_commander_core_0", 0), cooler_before)
                expected = remap_rgb(100, 20, 50, order="GRB")
                self.assertEqual(mock.last_colors["openrgb_gskill_trident_z_0"], expected)

                # Confirm OLED 'off' gating suppresses OLED hardware writes even in mock mode
                engine.update_portable_config({"backends": {"steelseries": {"oled_enabled": "off"}}})
                self.assertFalse(engine.stream_oled_bitmap([255] * 640))
                self.assertFalse(engine.oled_hardware_active)
            finally:
                engine.shutdown()

    def test_sanitized_bundle_export_strips_local_paths_and_backup_roundtrips(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            engine = JJKHardwareEngine(async_hardware_init=False, mock_mode=True, data_dir=tmp_dir)
            try:
                engine.update_portable_config(
                    {
                        "backends": {
                            "openrgb": {"exe_path": r"C:\Secret\OpenRGB\OpenRGB.exe"},
                            "steelseries": {"core_props_path": r"C:\Users\Alice\coreProps.json"},
                        },
                        "telemetry": {"lhm_dll_path": r"C:\Secret\LHM.dll"},
                    }
                )
                engine.update_device_override("openrgb_gskill_trident_z_0", {"alias": "Friend RAM", "channel_order": "BGR"})

                # Sanitized friend share strips hardware/local paths & API keys cleanly
                shared = engine.export_portable_bundle(sanitize=True)
                self.assertEqual(shared["config"]["backends"]["openrgb"]["exe_path"], "")
                self.assertEqual(shared["config"]["backends"]["steelseries"]["core_props_path"], "")
                self.assertEqual(shared["config"]["telemetry"]["lhm_dll_path"], "")
                self.assertEqual(shared["config"]["device_overrides"], {})
                self.assertNotIn("gemini_api_key", json.dumps(shared).lower())

                # Full backup preserves device overrides across export/import round-trip
                backup = engine.export_portable_bundle(sanitize=False)
                self.assertEqual(backup["config"]["device_overrides"]["openrgb_gskill_trident_z_0"]["alias"], "Friend RAM")
                engine.reset_device_overrides()
                engine.import_portable_bundle(backup)
                ov = normalize_device_override(
                    engine.get_portable_config()["device_overrides"].get("openrgb_gskill_trident_z_0")
                )
                self.assertEqual(ov["alias"], "Friend RAM")
                self.assertEqual(ov["channel_order"], "BGR")
            finally:
                engine.shutdown()


if __name__ == "__main__":
    unittest.main()
