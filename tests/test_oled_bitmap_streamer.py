import unittest

from PIL import Image

from app.jjk_standalone.oled_renderer import (
    OLED_BYTES,
    OLED_HEIGHT,
    OLED_WIDTH,
    _extract_kanji_pair,
    _fit_word_safe,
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
                preset.get("oled_subtitle") or preset["character"],
                preset.get("oled_badge") or preset.get("badge", ""),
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

    def test_blood_angels_heraldry_and_word_safe_fitting(self):
        ba_ids = ("ba_radiance", "ba_sanguinary", "ba_black_rage", "ba_red_thirst", "ba_mephiston", "ba_wrath")
        seals = set()
        for pid in ba_ids:
            self.assertEqual(_extract_kanji_pair("聖血天使", pid), "")
            p = JJK_PRESETS[pid]
            seal = render_oled_domain_seal(
                p["name"],
                p.get("oled_subtitle") or p["character"],
                p.get("oled_badge") or p["badge"],
                p.get("kanji", ""),
                preset_id=pid,
                pulse_on=True,
            )
            cutin = render_oled_action_frame(pid, t=0.45, include_cutin=True)
            self.assertGreater(sum(cutin), 0)
            seals.add(tuple(seal))
        self.assertEqual(len(seals), len(ba_ids))

        # Word-safe fitting never leaves a trailing truncated single word when whole words fit
        fitted = _fit_word_safe("CHIEF LIBRARIAN MEPHISTON", 80, font="4x6")
        self.assertEqual(fitted, "CHIEF LIBRARIAN")


if __name__ == "__main__":
    unittest.main()
