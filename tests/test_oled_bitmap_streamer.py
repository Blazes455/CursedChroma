import unittest

from PIL import Image

from app.jjk_standalone.oled_renderer import (
    OLED_BYTES,
    OLED_HEIGHT,
    OLED_WIDTH,
    pack_1bit_bitmap_640,
    render_oled_action_frame,
    render_oled_domain_seal,
    render_oled_eq_bars,
    render_oled_rig_telemetry,
    render_oled_slot_reel,
)
from app.jjk_standalone.presets import JJK_PRESETS


class TestOledBitmapStreamer(unittest.TestCase):
    def test_pack_1bit_bitmap_exact_640_msb_format(self):
        black = Image.new("1", (OLED_WIDTH, OLED_HEIGHT), color=0)
        white = Image.new("1", (OLED_WIDTH, OLED_HEIGHT), color=1)
        b_bytes = pack_1bit_bitmap_640(black)
        w_bytes = pack_1bit_bitmap_640(white)
        self.assertEqual(len(b_bytes), OLED_BYTES)
        self.assertEqual(len(w_bytes), OLED_BYTES)
        self.assertTrue(all(v == 0 for v in b_bytes))
        self.assertTrue(all(v == 255 for v in w_bytes))

    def test_all_22_action_frames_and_cutins_render_non_empty_bitmaps(self):
        for pid, preset in JJK_PRESETS.items():
            if preset.get("is_custom"):
                continue
            frame = render_oled_action_frame(pid, t=1.25, include_cutin=False)
            cutin = render_oled_action_frame(pid, t=0.28, include_cutin=True)
            seal = render_oled_domain_seal(
                preset["name"],
                preset["character"],
                preset.get("badge", ""),
                preset.get("kanji", ""),
                preset_id=pid,
                pulse_on=True,
            )
            self.assertEqual(len(frame), OLED_BYTES, pid)
            self.assertEqual(len(cutin), OLED_BYTES, pid)
            self.assertEqual(len(seal), OLED_BYTES, pid)
            self.assertGreater(sum(frame), 0, f"Action frame blank for {pid}")
            self.assertGreater(sum(seal), 0, f"Domain seal blank for {pid}")

        custom_frame = render_oled_action_frame("ai_nonexistent_custom", t=0.9)
        self.assertEqual(len(custom_frame), OLED_BYTES)
        self.assertGreater(sum(custom_frame), 0)

    def test_slot_reel_eq_and_generic_telemetry_bitmaps(self):
        slot_roll = render_oled_slot_reel(3, 5, 8, is_jackpot=False, t=0.4)
        slot_777 = render_oled_slot_reel(7, 7, 7, is_jackpot=True, t=0.0)
        self.assertEqual(len(slot_roll), OLED_BYTES)
        self.assertEqual(len(slot_777), OLED_BYTES)
        self.assertNotEqual(slot_roll, slot_777)

        eq_frame = render_oled_eq_bars([0.8, 0.4, 0.9, 0.2] * 4, label="BAALS RADIANCE", t=0.5)
        self.assertEqual(len(eq_frame), OLED_BYTES)
        self.assertGreater(sum(eq_frame), 0)

        tel_frame = render_oled_rig_telemetry(
            {
                "primary_temp": 58.0,
                "cpu": {"load": 35.0, "temp": 52.0},
                "gpu": {"load_core": 70.0, "temp_core": 58.0},
                "ram": {"percent": 44.0},
                "history": {"cpu_load": [20.0, 35.0], "gpu_load": [60.0, 70.0]},
            },
            t=1.0,
        )
        self.assertEqual(len(tel_frame), OLED_BYTES)
        self.assertGreater(sum(tel_frame), 0)


if __name__ == "__main__":
    unittest.main()
