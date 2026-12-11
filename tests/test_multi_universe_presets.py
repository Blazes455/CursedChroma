import os
import unittest

from app.backend.paths import get_chars_dir, get_sounds_dir
from app.jjk_standalone.presets import JJK_PRESETS, UNIVERSES, get_presets_by_universe


class TestMultiUniversePresets(unittest.TestCase):
    def test_four_canonical_universes_and_counts(self):
        for uid in ("jujutsu_kaisen", "frieren", "demon_slayer", "blood_angels"):
            self.assertIn(uid, UNIVERSES)

        self.assertEqual(len(get_presets_by_universe("jujutsu_kaisen")), 8)
        self.assertEqual(len(get_presets_by_universe("frieren")), 4)
        self.assertEqual(len(get_presets_by_universe("demon_slayer")), 4)
        self.assertEqual(len(get_presets_by_universe("blood_angels")), 6)
        self.assertGreaterEqual(len(JJK_PRESETS), 22)

    def test_pure_blood_angels_presets_no_ultramarines(self):
        expected_ba = {
            "ba_radiance",
            "ba_sanguinary",
            "ba_black_rage",
            "ba_red_thirst",
            "ba_mephiston",
            "ba_wrath",
        }
        ba_ids = {p["id"] for p in get_presets_by_universe("blood_angels")}
        self.assertEqual(ba_ids, expected_ba)

        for pid, p in JJK_PRESETS.items():
            blob = f"{pid} {p.get('name', '')} {p.get('character', '')} {p.get('description', '')}".lower()
            self.assertNotIn("ultramarine", blob)
            self.assertNotIn("titus", blob)

    def test_assets_and_schemas_valid_for_all_presets(self):
        chars_dir = get_chars_dir()
        sounds_dir = get_sounds_dir()

        for pid, p in JJK_PRESETS.items():
            if p.get("is_custom"):
                continue
            self.assertIn("color", p)
            self.assertIn("secondary_color", p)
            self.assertIn("accent_hex", p)
            self.assertIn("kanji", p)
            img_path = os.path.join(chars_dir, p["image"])
            self.assertTrue(os.path.exists(img_path), f"Missing portrait image for {pid}: {img_path}")
            sfx = p.get("sound")
            if sfx:
                has_sfx = any(os.path.exists(os.path.join(sounds_dir, f"{sfx}{ext}")) for ext in (".mp3", ".wav"))
                self.assertTrue(has_sfx, f"Missing sound file for {pid}: {sfx}")

    def test_universe_favorites_filter(self):
        favs = ["ba_radiance", "unlimited_void"]
        res = get_presets_by_universe("favorites", favs)
        self.assertEqual({p["id"] for p in res}, set(favs))
        all_res = get_presets_by_universe("all")
        self.assertEqual(len(all_res), len(JJK_PRESETS))


if __name__ == "__main__":
    unittest.main()
