import tempfile
import unittest
from unittest.mock import MagicMock, patch

from app.backend.hardware_monitor import HardwareMonitor
from app.jjk_standalone.engine import JJKHardwareEngine
from app.jjk_standalone.presets import JJK_PRESETS


class TestEngineFeatures(unittest.TestCase):
    def _make_isolated_engine(self, tmp_dir: str) -> JJKHardwareEngine:
        with (
            patch.object(JJKHardwareEngine, "init_steelseries", return_value=False),
            patch.object(JJKHardwareEngine, "init_openrgb", return_value=False),
            patch.object(JJKHardwareEngine, "_start_oled_worker", return_value=None),
        ):
            return JJKHardwareEngine(async_hardware_init=False, mock_mode=False, data_dir=tmp_dir)

    def test_steelseries_dirty_frame_diffing_and_15s_heartbeat(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            engine = self._make_isolated_engine(tmp_dir)
            try:
                mock_sess = MagicMock()
                resp = MagicMock()
                resp.status_code = 200
                mock_sess.post.return_value = resp

                engine.http_session = mock_sess
                engine._ss_bound = True
                engine.mode = "static"
                engine._last_sent_ss_bitmap = None
                engine._last_sent_ss_rgb = None
                engine.ss_frames_sent = 0
                engine.ss_frames_skipped = 0

                base = "http://127.0.0.1:59999"
                self.assertTrue(engine._dispatch_steelseries_rgb(base, (0, 240, 255), now=200.0))
                self.assertEqual(engine.ss_frames_sent, 1)
                self.assertEqual(mock_sess.post.call_count, 1)
                self.assertTrue(mock_sess.post.call_args[0][0].endswith("/game_event"))

                # Identical frame within 15s is skipped cleanly
                self.assertFalse(engine._dispatch_steelseries_rgb(base, (0, 240, 255), now=205.0))
                self.assertEqual(engine.ss_frames_skipped, 1)
                self.assertEqual(mock_sess.post.call_count, 1)

                # Identical frame past 15s dispatches /game_heartbeat
                self.assertFalse(engine._dispatch_steelseries_rgb(base, (0, 240, 255), now=216.0))
                self.assertEqual(engine.ss_frames_skipped, 2)
                self.assertEqual(mock_sess.post.call_count, 2)
                self.assertTrue(mock_sess.post.call_args[0][0].endswith("/game_heartbeat"))

                # Distinct color dispatches /game_event immediately
                self.assertTrue(engine._dispatch_steelseries_rgb(base, (255, 0, 40), now=217.0))
                self.assertEqual(engine.ss_frames_sent, 2)
                self.assertEqual(mock_sess.post.call_count, 3)
                self.assertTrue(mock_sess.post.call_args[0][0].endswith("/game_event"))
            finally:
                engine.shutdown()

    def test_gamesense_circuit_breaker_and_shared_session(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            engine = self._make_isolated_engine(tmp_dir)
            try:
                self.assertIs(engine.oled_http_session, engine.http_session)

                bad_sess = MagicMock()
                bad_sess.post.side_effect = TimeoutError("Read timed out")
                engine.http_session = bad_sess
                engine.steelseries_connected = True
                engine.steelseries_address = "127.0.0.1:59999"
                engine._ss_oled_bound = True
                frame_a = [0xAA] * 640

                self.assertFalse(engine.stream_oled_bitmap(frame_a, now=100.0))
                self.assertFalse(engine.ss_circuit_open)
                self.assertFalse(engine.stream_oled_bitmap(frame_a, now=100.5))
                self.assertTrue(engine.ss_circuit_open)
                self.assertFalse(engine.oled_hardware_active)
                self.assertEqual(bad_sess.close.call_count, 1)
                self.assertIsNot(engine.http_session, bad_sess)

                fresh_mock = MagicMock()
                engine.http_session = fresh_mock
                self.assertFalse(engine.stream_oled_bitmap(frame_a, now=101.0))
                self.assertFalse(engine._dispatch_steelseries_rgb("http://127.0.0.1:59999", (0, 240, 255), now=101.5))
                self.assertEqual(fresh_mock.post.call_count, 0)
            finally:
                engine.shutdown()

    def test_wireless_mouse_sleep_backoff_isolated_from_main_breaker(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            engine = self._make_isolated_engine(tmp_dir)
            try:
                mock_sess = MagicMock()
                resp = MagicMock()
                resp.status_code = 200
                mock_sess.post.return_value = resp
                engine.http_session = mock_sess
                engine._ss_mouse_bound = True

                with patch.object(JJKHardwareEngine, "_get_user_idle_seconds", return_value=60.0):
                    self.assertFalse(engine._dispatch_steelseries_mouse("http://127.0.0.1:59999", (0, 240, 255), now=300.0))
                self.assertEqual(mock_sess.post.call_count, 0)

                with patch.object(JJKHardwareEngine, "_get_user_idle_seconds", return_value=1.0):
                    self.assertTrue(engine._dispatch_steelseries_mouse("http://127.0.0.1:59999", (0, 240, 255), now=301.0))
                    self.assertEqual(mock_sess.post.call_count, 1)
                    self.assertFalse(engine._dispatch_steelseries_mouse("http://127.0.0.1:59999", (255, 0, 40), now=301.2))
                    self.assertEqual(mock_sess.post.call_count, 1)

                    mock_sess.post.side_effect = TimeoutError("Wireless RF timeout")
                    self.assertFalse(engine._dispatch_steelseries_mouse("http://127.0.0.1:59999", (255, 0, 40), now=302.0))
                    self.assertTrue(engine.mouse_sleep_backoff_active)
                    self.assertFalse(engine.ss_circuit_open)

                    mock_sess.post.reset_mock()
                    self.assertFalse(engine._dispatch_steelseries_mouse("http://127.0.0.1:59999", (10, 255, 10), now=310.0))
                    self.assertEqual(mock_sess.post.call_count, 0)
            finally:
                engine.shutdown()

    def test_hardware_monitor_returns_isolated_snapshot(self):
        hm = HardwareMonitor(mock_mode=True)
        self.assertFalse(hm._enable_motherboard)
        self.assertFalse(hm._enable_controllers)

        snap1 = hm.get_stats(min_interval=0.0)
        snap1["history"]["cpu_load"].append(999.0)
        snap1["cpu"]["core_loads"].append(999.0)

        snap2 = hm.get_stats(min_interval=60.0)
        self.assertNotIn(999.0, snap2["history"]["cpu_load"])
        self.assertNotIn(999.0, snap2["cpu"]["core_loads"])
        self.assertNotIn(999.0, hm.history["cpu_load"])

    def test_dojo_ai_forge_and_leave_leds_lit_on_exit(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            engine = JJKHardwareEngine(async_hardware_init=False, mock_mode=True, data_dir=tmp_dir)
            try:
                for _ in range(5):
                    wpm, apm, _ = engine.record_keystroke()
                self.assertGreater(wpm, 0.0)
                self.assertGreater(apm, 0.0)

                pid = engine.register_technique({
                    "name": "Test Crimson Star",
                    "character": "Tester",
                    "badge": "CUSTOM",
                    "kanji": "紅星",
                    "universe": "blood_angels",
                    "primary_hex": "#FF1133",
                    "secondary_hex": "#FFD700",
                    "mode": "plasma_surge",
                    "speed": 60,
                    "sound": "warhorn",
                })
                self.assertIn(pid, JJK_PRESETS)
                engine.activate_preset(pid, play_sound=False)
                engine._effects.step_once(dt=0.05)
                self.assertTrue(engine.delete_technique(pid))
                self.assertNotIn(pid, JJK_PRESETS)
            finally:
                engine.shutdown()

            self.assertIsNotNone(engine.mock_adapter)
            self.assertTrue(engine.mock_adapter.shutdown_called)
            self.assertGreaterEqual(len(engine.mock_adapter.last_colors), 4)
            # Confirm lights were NOT zeroed out on shutdown
            non_zero = [c for c in engine.mock_adapter.last_colors.values() if sum(c) > 0]
            self.assertGreaterEqual(len(non_zero), 1)


if __name__ == "__main__":
    unittest.main()
