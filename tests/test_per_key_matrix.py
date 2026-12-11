import unittest

from app.backend.per_key_matrix import KEY_MATRIX_MAP, MATRIX_SIZE, SteelSeriesMatrixMapper
from app.jjk_standalone.presets import JJK_PRESETS


class TestPerKeyMatrix(unittest.TestCase):
    def test_matrix_geometry_and_zero_diode_distortion(self):
        self.assertEqual(MATRIX_SIZE, 132)
        for name, coords in KEY_MATRIX_MAP.items():
            idx = SteelSeriesMatrixMapper.get_key_index(name)
            self.assertEqual(idx, coords["row"] * 22 + coords["col"])
            self.assertEqual(idx, coords["index"])
            self.assertGreaterEqual(idx, 0)
            self.assertLess(idx, MATRIX_SIZE)

        # Explicitly verify key index 75 ('L' key) receives pure unmodified color (no diode compensation!)
        bmp = SteelSeriesMatrixMapper.build_uniform_bitmap(0, 128, 255)
        self.assertEqual(len(bmp), MATRIX_SIZE)
        self.assertEqual(bmp[0], [0, 128, 255])
        self.assertEqual(bmp[75], [0, 128, 255])
        self.assertEqual(bmp[131], [0, 128, 255])

    def test_spatial_bitmaps_for_all_22_presets_and_ai_modes(self):
        for pid, p in JJK_PRESETS.items():
            if p.get("is_custom"):
                continue
            bmp = SteelSeriesMatrixMapper.build_spatial_bitmap(
                p["color"]["r"],
                p["color"]["g"],
                p["color"]["b"],
                sec_r=p["secondary_color"]["r"],
                sec_g=p["secondary_color"]["g"],
                sec_b=p["secondary_color"]["b"],
                mode=p["mode"],
                phase=1.35,
                brightness_scale=0.85,
            )
            self.assertEqual(len(bmp), MATRIX_SIZE, pid)
            for px in bmp:
                self.assertEqual(len(px), 3)
                for c in px:
                    self.assertGreaterEqual(c, 0)
                    self.assertLessEqual(c, 255)

        for ai_mode in ("plasma_surge", "void_rift", "crimson_slash", "aurora_bloom", "thunder_arc"):
            bmp = SteelSeriesMatrixMapper.build_spatial_bitmap(
                168, 85, 247, sec_r=0, sec_g=240, sec_b=255, mode=ai_mode, phase=0.8
            )
            self.assertEqual(len(bmp), MATRIX_SIZE)

    def test_audio_spectrum_bitmap(self):
        peaks = [0.5] * 16
        bmp = SteelSeriesMatrixMapper.build_audio_spectrum_bitmap(
            peaks,
            255, 0, 80,
            sec_r=0, sec_g=240, sec_b=255,
            bass=0.45,
            beat_pulse=0.35,
            brightness_scale=1.0,
        )
        self.assertEqual(len(bmp), MATRIX_SIZE)
        for px in bmp:
            self.assertEqual(len(px), 3)
            for c in px:
                self.assertGreaterEqual(c, 0)
                self.assertLessEqual(c, 255)

        # Row 5 (bottom) should be brighter than unlit row 0 (top) at mid-level 0.5
        bottom_sum = sum(bmp[5 * 22 + 10])
        top_sum = sum(bmp[0 * 22 + 10])
        self.assertGreater(bottom_sum, top_sum)


if __name__ == "__main__":
    unittest.main()
