import time
import unittest

import numpy as np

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

    def test_pcm_fft_int16_agc_beat_and_silence_decay(self):
        eng = AudioReactiveEngine(mock_mode=False)
        eng.running = True
        sr = 48000
        t = np.arange(2048, dtype=np.float32) / float(sr)

        # Quiet 65 Hz bass sine in int16 stereo interleaved format tests AGC + stereo mean + int16 scaling
        low_sine = (0.045 * np.sin(2.0 * np.pi * 65.0 * t))
        stereo_i16 = (np.repeat(low_sine, 2) * 32767.0).astype(np.int16)
        bass_q, mid_q, _high_q = eng.process_pcm_chunk(stereo_i16, sample_rate=sr, channels=2)
        self.assertGreater(bass_q, 0.15)
        self.assertGreater(bass_q, mid_q)

        # Transient beat spike (float32 60 Hz drop + treble shimmer) should trigger beat_pulse > 0.35
        drop = (0.85 * np.sin(2.0 * np.pi * 60.0 * t) + 0.35 * np.sin(2.0 * np.pi * 6500.0 * t)).astype(np.float32)
        bass_drop, _, high_drop = eng.process_pcm_chunk(drop, sample_rate=sr, channels=1)
        self.assertGreater(bass_drop, bass_q)
        self.assertGreater(high_drop, 0.1)
        self.assertGreater(eng.get_beat_pulse(), 0.35)
        self.assertEqual(len(eng.get_peaks()), 16)
        status = eng.get_status()
        self.assertTrue(status["signal_active"])
        self.assertEqual(status["callbacks"], 2)

        # Simulate stream pause (>140ms with no new packets) -> levels decay smoothly toward zero
        eng._last_packet_t -= 0.45
        eng._last_decay_t = eng._last_packet_t
        decayed_b, _, _ = eng.get_levels()
        self.assertLess(decayed_b, bass_drop)


if __name__ == "__main__":
    unittest.main()
