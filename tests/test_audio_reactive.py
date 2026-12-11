import time
import unittest

from app.backend.audio_reactive import AudioReactiveEngine


class TestAudioReactive(unittest.TestCase):
    def test_mock_mode_levels_eq_and_configuration(self):
        eng = AudioReactiveEngine(mock_mode=True)
        try:
            eng.configure(device_id="loopback_0", sensitivity=1.8, decay=0.75)
            self.assertEqual(eng.device_id, "loopback_0")
            self.assertAlmostEqual(eng.sensitivity, 1.8)
            self.assertAlmostEqual(eng.decay, 0.75)

            devs = eng.list_loopback_devices()
            self.assertIsInstance(devs, list)
            self.assertGreaterEqual(len(devs), 1)

            eng.start()
            time.sleep(0.12)
            bass, mid, high = eng.get_levels()
            self.assertGreaterEqual(bass, 0.0)
            self.assertGreaterEqual(mid, 0.0)
            self.assertGreaterEqual(high, 0.0)
            self.assertTrue((bass + mid + high) > 0.0)

            self.assertEqual(len(eng.peaks), 16)
            for pk in eng.peaks:
                self.assertGreaterEqual(pk, 0.0)
                self.assertLessEqual(pk, 1.0)

            m_a, m_b, m_p = eng.get_hardware_multipliers()
            self.assertGreater(m_a, 0.0)
            self.assertGreater(m_b, 0.0)
            self.assertGreater(m_p, 0.0)
        finally:
            eng.stop()


if __name__ == "__main__":
    unittest.main()
