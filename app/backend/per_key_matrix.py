"""
SteelSeries GameSense 22x6 (132-Cell) Per-Key RGB Matrix Mapper.

In the SteelSeries GameSense SDK (`rgb-per-key-zones`, mode `bitmap`), keyboards
are represented as a 22-column by 6-row virtual grid (132 total linear cells):
    Linear Index = (row * 22) + col

All spatial waves interpolate smoothly in perceptual OKLab space.
"""

import math
from typing import Dict, List, Tuple

from app.backend.color_math import lerp_rgb_oklab_int

MATRIX_ROWS: int = 6
MATRIX_COLS: int = 22
MATRIX_SIZE: int = MATRIX_ROWS * MATRIX_COLS  # 132 cells

# Precomputed fixed spatial polar geometry for every cell (idx, row, col, dist, angle)
_MATRIX_GEOM: Tuple[Tuple[int, int, int, float, float], ...] = tuple(
    (
        row * MATRIX_COLS + col,
        row,
        col,
        math.sqrt((col - 10.5) ** 2 + ((row - 2.5) * 2.2) ** 2),
        math.atan2((row - 2.5) * 2.2, col - 10.5),
    )
    for row in range(MATRIX_ROWS)
    for col in range(MATRIX_COLS)
)

# Standard key coordinates on the 22x6 TKL grid
KEY_MATRIX_MAP: Dict[str, Dict[str, int]] = {
    "ESC": {"row": 0, "col": 0, "index": 0},
    "F1": {"row": 0, "col": 2, "index": 2},
    "F2": {"row": 0, "col": 3, "index": 3},
    "F3": {"row": 0, "col": 4, "index": 4},
    "F4": {"row": 0, "col": 5, "index": 5},
    "F5": {"row": 0, "col": 6, "index": 6},
    "F6": {"row": 0, "col": 7, "index": 7},
    "F7": {"row": 0, "col": 8, "index": 8},
    "F8": {"row": 0, "col": 9, "index": 9},
    "F9": {"row": 0, "col": 10, "index": 10},
    "F10": {"row": 0, "col": 11, "index": 11},
    "F11": {"row": 0, "col": 12, "index": 12},
    "F12": {"row": 0, "col": 13, "index": 13},
    "TAB": {"row": 2, "col": 0, "index": 44},
    "Q": {"row": 2, "col": 1, "index": 45},
    "W": {"row": 2, "col": 2, "index": 46},
    "E": {"row": 2, "col": 3, "index": 47},
    "R": {"row": 2, "col": 4, "index": 48},
    "T": {"row": 2, "col": 5, "index": 49},
    "Y": {"row": 2, "col": 6, "index": 50},
    "U": {"row": 2, "col": 7, "index": 51},
    "I": {"row": 2, "col": 8, "index": 52},
    "O": {"row": 2, "col": 9, "index": 53},
    "P": {"row": 2, "col": 10, "index": 54},
    "CAPS": {"row": 3, "col": 0, "index": 66},
    "A": {"row": 3, "col": 1, "index": 67},
    "S": {"row": 3, "col": 2, "index": 68},
    "D": {"row": 3, "col": 3, "index": 69},
    "F": {"row": 3, "col": 4, "index": 70},
    "G": {"row": 3, "col": 5, "index": 71},
    "H": {"row": 3, "col": 6, "index": 72},
    "J": {"row": 3, "col": 7, "index": 73},
    "K": {"row": 3, "col": 8, "index": 74},
    "L": {"row": 3, "col": 9, "index": 75},
    "SEMICOLON": {"row": 3, "col": 10, "index": 76},
    "QUOTE": {"row": 3, "col": 11, "index": 77},
    "ENTER": {"row": 3, "col": 13, "index": 79},
    "LSHIFT": {"row": 4, "col": 0, "index": 88},
    "Z": {"row": 4, "col": 1, "index": 89},
    "X": {"row": 4, "col": 2, "index": 90},
    "C": {"row": 4, "col": 3, "index": 91},
    "V": {"row": 4, "col": 4, "index": 92},
    "B": {"row": 4, "col": 5, "index": 93},
    "N": {"row": 4, "col": 6, "index": 94},
    "M": {"row": 4, "col": 7, "index": 95},
    "SPACE": {"row": 5, "col": 5, "index": 115},
}


class SteelSeriesMatrixMapper:
    """Manages 22x6 (132-cell) per-key RGB bitmap construction and OKLab spatial animations."""

    @staticmethod
    def coords_to_index(row: int, col: int) -> int:
        if not (0 <= row < MATRIX_ROWS and 0 <= col < MATRIX_COLS):
            raise ValueError(f"Matrix coordinates ({row}, {col}) out of 6x22 bounds.")
        return (row * MATRIX_COLS) + col

    @staticmethod
    def index_to_coords(index: int) -> Tuple[int, int]:
        if not (0 <= index < MATRIX_SIZE):
            raise ValueError(f"Linear index {index} out of 0..{MATRIX_SIZE - 1} bounds.")
        return divmod(index, MATRIX_COLS)

    @classmethod
    def get_key_index(cls, key_name: str) -> int:
        key_upper = key_name.strip().upper()
        if key_upper not in KEY_MATRIX_MAP:
            raise KeyError(f"Key '{key_name}' not found in KEY_MATRIX_MAP.")
        return KEY_MATRIX_MAP[key_upper]["index"]

    @staticmethod
    def build_uniform_bitmap(r: int, g: int, b: int) -> List[List[int]]:
        """Construct a clean uniform 132-cell bitmap."""
        cell = [max(0, min(255, int(r))), max(0, min(255, int(g))), max(0, min(255, int(b)))]
        return [list(cell) for _ in range(MATRIX_SIZE)]

    @staticmethod
    def _mix_rgb(
        c1: Tuple[float, float, float],
        c2: Tuple[float, float, float],
        t: float,
    ) -> Tuple[int, int, int]:
        return lerp_rgb_oklab_int(c1, c2, t)

    @classmethod
    def build_spatial_bitmap(
        cls,
        r: int,
        g: int,
        b: int,
        sec_r: int = 0,
        sec_g: int = 0,
        sec_b: int = 0,
        mode: str = "static",
        phase: float = 0.0,
        brightness_scale: float = 1.0,
    ) -> List[List[int]]:
        """Construct a 22x6 (132-key) spatial animated bitmap for all 22 canon presets & AI Forge."""
        if mode in ("static", "breathing", "rainbow", "thermal_reactive", "off") or brightness_scale <= 0.001:
            return cls.build_uniform_bitmap(r, g, b)

        c_pri = (float(r), float(g), float(b))
        c_sec = (
            float(sec_r) * brightness_scale,
            float(sec_g) * brightness_scale,
            float(sec_b) * brightness_scale,
        )
        c_white = (255.0 * brightness_scale, 255.0 * brightness_scale, 255.0 * brightness_scale)
        bitmap: List[List[int]] = [[r, g, b] for _ in range(MATRIX_SIZE)]

        for idx, row, col, dist, angle in _MATRIX_GEOM:
            cr, cg, cb = r, g, b

            if mode == "unlimited_void":
                ring = 0.5 * (1.0 + math.sin(dist * 0.75 - phase * 2.0))
                star = max(0.0, math.sin(col * 1.9 + row * 3.1 + phase * 3.0)) ** 10
                c_void = (18.0 * brightness_scale, 8.0 * brightness_scale, 68.0 * brightness_scale)
                c_cyan = (0.0, 225.0 * brightness_scale, 255.0 * brightness_scale)
                base_c = cls._mix_rgb(c_void, c_cyan, ring)
                cr, cg, cb = cls._mix_rgb(base_c, c_white, star * 0.85)

            elif mode == "malevolent_shrine":
                slash1 = max(0.0, math.sin((col + row * 2.3) * 0.65 - phase * 3.0)) ** 8
                slash2 = max(0.0, math.sin((col - row * 2.3) * 0.65 + phase * 2.4)) ** 10
                c_blood = (195.0 * brightness_scale, 0.0, 18.0 * brightness_scale)
                c_abyss = (24.0 * brightness_scale, 0.0, 4.0 * brightness_scale)
                c_bone = (255.0 * brightness_scale, 215.0 * brightness_scale, 215.0 * brightness_scale)
                pulse = 0.5 * (1.0 + math.sin(col * 0.3 - phase))
                base_c = cls._mix_rgb(c_abyss, c_blood, 0.35 + 0.65 * pulse)
                cr, cg, cb = cls._mix_rgb(base_c, c_bone, min(1.0, slash1 + slash2))

            elif mode == "hollow_purple":
                collide = 0.5 * (1.0 - math.cos(phase * 1.5))
                center_radius = 2.5 + collide * 9.5
                c_blue = (0.0, 130.0 * brightness_scale, 255.0 * brightness_scale)
                c_red = (255.0 * brightness_scale, 15.0 * brightness_scale, 55.0 * brightness_scale)
                c_purple = (190.0 * brightness_scale, 0.0, 255.0 * brightness_scale)
                if dist <= center_radius:
                    core_glow = max(0.0, 1.0 - (dist / max(1.0, center_radius))) ** 2
                    cr, cg, cb = cls._mix_rgb(c_purple, c_white, core_glow * 0.55 * collide)
                elif col < 10.5:
                    w = 0.5 * (1.0 + math.sin(col * 0.5 + phase * 2.0))
                    cr, cg, cb = cls._mix_rgb(c_blue, c_purple, w * 0.35)
                else:
                    w = 0.5 * (1.0 + math.sin((21 - col) * 0.5 + phase * 2.0))
                    cr, cg, cb = cls._mix_rgb(c_red, c_purple, w * 0.35)

            elif mode == "black_flash":
                bolt = max(0.0, math.sin(angle * 4.0 + dist * 0.5 - phase * 4.0)) ** 10
                shock = max(0.0, math.sin(dist * 0.9 - phase * 3.5)) ** 6
                c_crimson = (255.0 * brightness_scale, 0.0, 42.0 * brightness_scale)
                c_coal = (18.0 * brightness_scale, 0.0, 6.0 * brightness_scale)
                base_c = cls._mix_rgb(c_coal, c_crimson, max(bolt, shock * 0.85))
                cr, cg, cb = cls._mix_rgb(base_c, c_white, (bolt * shock) * 0.9)

            elif mode == "domain_clash":
                boundary = 10.5 + 4.2 * math.sin(phase * 1.6) + 1.2 * math.sin(row * 1.1 + phase * 3.0)
                c_sukuna = (255.0 * brightness_scale, 0.0, 48.0 * brightness_scale)
                c_gojo = (0.0, 225.0 * brightness_scale, 255.0 * brightness_scale)
                c_clash = (225.0 * brightness_scale, 160.0 * brightness_scale, 255.0 * brightness_scale)
                diff = col - boundary
                if abs(diff) < 1.6:
                    spark = max(0.0, 1.0 - abs(diff) / 1.6)
                    cr, cg, cb = cls._mix_rgb(c_clash, c_white, spark * 0.7)
                elif diff < 0:
                    cr, cg, cb = c_sukuna
                else:
                    cr, cg, cb = c_gojo

            elif mode == "divergent_fist":
                wave1 = max(0.0, math.sin(dist * 0.7 - phase * 2.5)) ** 6
                wave2 = max(0.0, math.sin(dist * 0.7 - (phase * 2.5 - 1.15))) ** 6
                c_teal = (0.0, 215.0 * brightness_scale, 255.0 * brightness_scale)
                c_amber = (255.0 * brightness_scale, 135.0 * brightness_scale, 0.0)
                c_dark = (8.0 * brightness_scale, 24.0 * brightness_scale, 42.0 * brightness_scale)
                base_c = cls._mix_rgb(c_dark, c_teal, wave1)
                cr, cg, cb = cls._mix_rgb(base_c, c_amber, wave2)

            elif mode == "chimera_shadow":
                spoke = max(0.0, math.cos(angle * 4.0 - phase * 1.5)) ** 6
                shadow_wave = 0.5 * (1.0 + math.sin(col * 0.45 + row * 0.8 + phase * 1.8))
                c_abyss = (18.0 * brightness_scale, 6.0 * brightness_scale, 38.0 * brightness_scale)
                c_violet = (118.0 * brightness_scale, 35.0 * brightness_scale, 205.0 * brightness_scale)
                c_wheel = (45.0 * brightness_scale, 215.0 * brightness_scale, 145.0 * brightness_scale)
                base_c = cls._mix_rgb(c_abyss, c_violet, shadow_wave * 0.75)
                ring_mask = 1.0 if 2.0 <= dist <= 8.5 else 0.25
                cr, cg, cb = cls._mix_rgb(base_c, c_wheel, spoke * ring_mask * 0.85)

            elif mode == "idle_death_gamble":
                reel_band = (col // 3) % 3
                scroll = 0.5 * (1.0 + math.sin(row * 0.9 - phase * (2.5 + reel_band * 0.6) + col * 0.35))
                c_emerald = (0.0, 255.0 * brightness_scale, 136.0 * brightness_scale)
                c_gold = (255.0 * brightness_scale, 215.0 * brightness_scale, 0.0)
                c_magenta = (255.0 * brightness_scale, 40.0 * brightness_scale, 175.0 * brightness_scale)
                if reel_band == 0:
                    cr, cg, cb = cls._mix_rgb(c_emerald, c_gold, scroll)
                elif reel_band == 1:
                    cr, cg, cb = cls._mix_rgb(c_gold, c_magenta, scroll)
                else:
                    cr, cg, cb = cls._mix_rgb(c_magenta, c_emerald, scroll)

            elif mode == "frieren_zoltraak":
                c_sky = (110.0 * brightness_scale, 205.0 * brightness_scale, 255.0 * brightness_scale)
                c_deep = (18.0 * brightness_scale, 55.0 * brightness_scale, 120.0 * brightness_scale)
                beam_front = (phase * 7.0) % 26.0
                if col <= 4:
                    rune = 0.5 * (1.0 + math.sin(dist * 1.2 - phase * 3.0))
                    cr, cg, cb = cls._mix_rgb(c_sky, c_white, rune * 0.8)
                elif row in (2, 3) and col <= beam_front:
                    core = 1.0 if abs(col - beam_front) < 3.5 else 0.55
                    cr, cg, cb = cls._mix_rgb(c_sky, c_white, core)
                else:
                    wake = 0.5 * (1.0 + math.sin(col * 0.4 - phase * 2.5))
                    cr, cg, cb = cls._mix_rgb(c_deep, c_sky, wake * 0.65)

            elif mode == "frieren_barrier":
                hex_cell = ((row + col) % 3) / 2.0
                shimmer = 0.5 * (1.0 + math.sin(dist * 0.6 - phase * 2.2 + hex_cell * 2.1))
                impact = max(0.0, math.sin(col * 0.5 - row * 0.7 + phase * 3.2)) ** 10
                c_violet = (145.0 * brightness_scale, 90.0 * brightness_scale, 255.0 * brightness_scale)
                c_cyan = (64.0 * brightness_scale, 224.0 * brightness_scale, 255.0 * brightness_scale)
                base_c = cls._mix_rgb(c_violet, c_cyan, shimmer)
                cr, cg, cb = cls._mix_rgb(base_c, c_white, impact * 0.8)

            elif mode == "frieren_flowers":
                sway = 0.5 * (1.0 + math.sin(col * 0.35 + phase * 1.5 + row * 0.5))
                pollen = max(0.0, math.sin(col * 1.3 - row * 1.7 + phase * 2.2)) ** 8
                c_blue = (100.0 * brightness_scale, 215.0 * brightness_scale, 255.0 * brightness_scale)
                c_petal = (248.0 * brightness_scale, 180.0 * brightness_scale, 212.0 * brightness_scale)
                c_gold = (255.0 * brightness_scale, 238.0 * brightness_scale, 130.0 * brightness_scale)
                if row >= 3:
                    base_c = cls._mix_rgb(c_blue, c_petal, sway * 0.55)
                else:
                    base_c = cls._mix_rgb(c_petal, c_blue, sway * 0.7)
                cr, cg, cb = cls._mix_rgb(base_c, c_gold, pollen * 0.75)

            elif mode == "frieren_stealth":
                sweep_col = (phase / (2.0 * math.pi)) * 22.0
                radar = max(0.0, 1.0 - abs(col - sweep_col) / 2.5)
                star = max(0.0, math.sin(col * 2.7 + row * 4.1 + phase * 1.5)) ** 14
                c_abyss = (18.0 * brightness_scale, 38.0 * brightness_scale, 98.0 * brightness_scale)
                c_sapphire = (56.0 * brightness_scale, 189.0 * brightness_scale, 248.0 * brightness_scale)
                base_c = cls._mix_rgb(c_abyss, c_sapphire, radar * 0.75)
                cr, cg, cb = cls._mix_rgb(base_c, c_white, star * 0.65)

            elif mode == "demon_sun":
                wheel = 0.5 * (1.0 + math.sin(angle * 3.0 - phase * 2.2 + dist * 0.35))
                flame = max(0.0, (5 - row) / 5.0) * (0.5 * (1.0 + math.sin(col * 0.6 + phase * 3.0)))
                c_crimson = (225.0 * brightness_scale, 25.0 * brightness_scale, 20.0 * brightness_scale)
                c_amber = (255.0 * brightness_scale, 125.0 * brightness_scale, 0.0)
                c_solar = (255.0 * brightness_scale, 225.0 * brightness_scale, 45.0 * brightness_scale)
                base_c = cls._mix_rgb(c_crimson, c_amber, wheel)
                cr, cg, cb = cls._mix_rgb(base_c, c_solar, flame * 0.85)

            elif mode == "demon_water":
                d1 = math.sqrt((col - 6.0) ** 2 + ((row - 2.0) * 2.0) ** 2)
                d2 = math.sqrt((col - 15.5) ** 2 + ((row - 3.0) * 2.0) ** 2)
                rip1 = max(0.0, math.sin(d1 * 0.85 - phase * 2.2)) ** 6 * max(0.0, 1.0 - d1 / 12.0)
                rip2 = max(0.0, math.sin(d2 * 0.85 - (phase * 2.2 - 2.1))) ** 6 * max(0.0, 1.0 - d2 / 12.0)
                c_deep = (0.0, 32.0 * brightness_scale, 95.0 * brightness_scale)
                c_azure = (15.0 * brightness_scale, 145.0 * brightness_scale, 255.0 * brightness_scale)
                c_foam = (195.0 * brightness_scale, 240.0 * brightness_scale, 255.0 * brightness_scale)
                ripple = min(1.0, rip1 + rip2)
                base_c = cls._mix_rgb(c_deep, c_azure, 0.35 + 0.65 * ripple)
                cr, cg, cb = cls._mix_rgb(base_c, c_foam, (ripple ** 2) * 0.75)

            elif mode == "demon_thunder":
                zig_row = 2.5 + 1.8 * math.sin(col * 0.75 - phase * 4.5)
                bolt = max(0.0, 1.0 - abs(row - zig_row) / 1.35) ** 3
                flash = (0.5 * (1.0 + math.sin(phase * 2.0 - col * 0.18))) ** 6
                c_dark = (22.0 * brightness_scale, 18.0 * brightness_scale, 0.0)
                c_yellow = (255.0 * brightness_scale, 230.0 * brightness_scale, 0.0)
                base_c = cls._mix_rgb(c_dark, c_yellow, max(bolt, flash * 0.8))
                cr, cg, cb = cls._mix_rgb(base_c, c_white, (bolt * flash) * 0.9)

            elif mode == "demon_beast":
                x1 = max(0.0, math.sin((col - row * 2.5) * 0.55 - phase * 2.6)) ** 6
                x2 = max(0.0, math.sin((col - (5 - row) * 2.5) * 0.55 + phase * 2.6)) ** 6
                c_indigo = (67.0 * brightness_scale, 56.0 * brightness_scale, 202.0 * brightness_scale)
                c_teal = (0.0, 190.0 * brightness_scale, 225.0 * brightness_scale)
                base_c = cls._mix_rgb(c_indigo, c_teal, max(x1, x2))
                cr, cg, cb = cls._mix_rgb(base_c, c_white, (x1 * x2) * 0.85)

            # -----------------------------------------------------------------
            # Blood Angels IX Legion (Warhammer 40K) 22x6 Spatial Effects
            # -----------------------------------------------------------------
            elif mode == "ba_radiance":
                # Angelic feather-wing radiance sweeping symmetrically outward from keyboard center
                wing = 0.5 * (1.0 + math.sin(abs(col - 10.5) * 0.65 - phase * 2.0 - row * 0.35))
                halo = max(0.0, 1.0 - abs(dist - 4.0) / 3.0) * (0.5 * (1.0 + math.sin(phase * 2.2)))
                c_gold = (255.0 * brightness_scale, 195.0 * brightness_scale, 20.0 * brightness_scale)
                c_ivory = (255.0 * brightness_scale, 244.0 * brightness_scale, 204.0 * brightness_scale)
                c_warm = (140.0 * brightness_scale, 65.0 * brightness_scale, 0.0)
                base_c = cls._mix_rgb(c_warm, c_gold, 0.4 + 0.6 * wing)
                cr, cg, cb = cls._mix_rgb(base_c, c_ivory, halo * 0.85)

            elif mode == "ba_sanguinary":
                # Sweeping auramite gold & encarmine crimson chevron blade wave
                chev = 0.5 * (1.0 + math.sin((abs(col - 10.5) + row * 1.4) * 0.7 - phase * 2.4))
                c_auramite = (245.0 * brightness_scale, 185.0 * brightness_scale, 12.0 * brightness_scale)
                c_encarmine = (210.0 * brightness_scale, 18.0 * brightness_scale, 24.0 * brightness_scale)
                cr, cg, cb = cls._mix_rgb(c_encarmine, c_auramite, chev)

            elif mode == "ba_black_rage":
                # Death Company pitch obsidian crossed by blazing crimson X saltire + lightning arcs
                d1 = abs((col / 21.0) - (row / 5.0))
                d2 = abs((col / 21.0) - (1.0 - row / 5.0))
                saltire = max(0.0, 1.0 - min(d1, d2) * 5.2)
                surge = 0.55 + 0.45 * math.sin(phase * 3.2 + dist * 0.4)
                spark = max(0.0, math.sin(col * 1.9 - row * 2.7 + phase * 4.5)) ** 10
                c_obs = (16.0 * brightness_scale, 3.0 * brightness_scale, 6.0 * brightness_scale)
                c_rage = (230.0 * brightness_scale, 8.0 * brightness_scale, 18.0 * brightness_scale)
                base_c = cls._mix_rgb(c_obs, c_rage, min(1.0, saltire * surge + spark * 0.6))
                cr, cg, cb = cls._mix_rgb(base_c, c_white, spark * saltire * 0.55)

            elif mode == "ba_red_thirst":
                # Arterial Blood Angels crimson pulse with glowing emerald eye-visor crest on top row
                beat = (0.5 * (1.0 + math.sin(phase * 2.0 - dist * 0.4))) ** 2
                c_deep = (58.0 * brightness_scale, 0.0, 4.0 * brightness_scale)
                c_carmine = (205.0 * brightness_scale, 10.0 * brightness_scale, 14.0 * brightness_scale)
                c_emerald = (16.0 * brightness_scale, 235.0 * brightness_scale, 120.0 * brightness_scale)
                if row == 1 and col in (8, 9, 12, 13):
                    cr, cg, cb = cls._mix_rgb(c_carmine, c_emerald, 0.65 + 0.35 * beat)
                else:
                    cr, cg, cb = cls._mix_rgb(c_deep, c_carmine, 0.28 + 0.72 * beat)

            elif mode == "ba_mephiston":
                # Psychic vortex swirling crimson blood-warp and arcane amethyst
                vortex = 0.5 * (1.0 + math.sin(angle * 3.0 + dist * 0.55 - phase * 2.8))
                c_blood = (190.0 * brightness_scale, 12.0 * brightness_scale, 28.0 * brightness_scale)
                c_warp = (147.0 * brightness_scale, 51.0 * brightness_scale, 234.0 * brightness_scale)
                base_c = cls._mix_rgb(c_blood, c_warp, vortex)
                cr, cg, cb = cls._mix_rgb(base_c, c_white, (vortex ** 6) * 0.45)

            elif mode == "ba_wrath":
                # Roaring Promethium flame wall sweeping upward from bottom row 5 -> top row 0
                height_norm = (5.0 - row) / 5.0
                flicker = 0.5 * (1.0 + math.sin(col * 0.85 + phase * 4.2 + row * 0.7))
                intensity = max(0.0, min(1.0, (1.0 - height_norm * 0.65) * (0.45 + 0.55 * flicker)))
                c_char = (45.0 * brightness_scale, 6.0 * brightness_scale, 0.0)
                c_inferno = (255.0 * brightness_scale, 65.0 * brightness_scale, 0.0)
                c_promethium = (255.0 * brightness_scale, 215.0 * brightness_scale, 45.0 * brightness_scale)
                if intensity < 0.55:
                    cr, cg, cb = cls._mix_rgb(c_char, c_inferno, intensity / 0.55)
                else:
                    cr, cg, cb = cls._mix_rgb(c_inferno, c_promethium, (intensity - 0.55) / 0.45)

            elif mode in ("curse_wave", "wave"):
                w = 0.5 * (1.0 + math.sin(col * 0.32 - phase * 1.8 + row * 0.2))
                cr, cg, cb = cls._mix_rgb(c_pri, c_sec, w)

            elif mode in ("curse_pulse", "pulse"):
                w = 0.5 * (1.0 + math.sin(dist * 0.55 - phase * 2.0))
                cr, cg, cb = cls._mix_rgb(c_pri, c_sec, w)

            elif mode in ("curse_sparkle", "sparkle"):
                sp = max(0.0, math.sin(col * 1.7 + row * 2.9 + phase * 3.0)) ** 8
                cr, cg, cb = cls._mix_rgb(c_pri, c_sec, sp)

            elif mode in ("curse_split", "split"):
                boundary = 10.5 + 2.5 * math.sin(phase)
                t_split = max(0.0, min(1.0, 0.5 + (col - boundary) * 0.35))
                cr, cg, cb = cls._mix_rgb(c_pri, c_sec, t_split)

            elif mode in ("curse_chaos", "chaos"):
                w = 0.5 * (1.0 + math.sin(col * 0.5 + phase * 2.1) * math.cos(row * 0.8 - phase * 1.7))
                cr, cg, cb = cls._mix_rgb(c_pri, c_sec, w)

            else:
                w = 0.5 * (1.0 + math.sin(col * 0.35 - phase * 1.6 + row * 0.3))
                cr, cg, cb = cls._mix_rgb(c_pri, c_sec, w)

            bitmap[idx] = [cr, cg, cb]

        return bitmap

    @classmethod
    def build_audio_spectrum_bitmap(
        cls,
        peaks: List[float],
        r: int,
        g: int,
        b: int,
        sec_r: int = 0,
        sec_g: int = 240,
        sec_b: int = 255,
        bass: float = 0.0,
        beat_pulse: float = 0.0,
        brightness_scale: float = 1.0,
    ) -> List[List[int]]:
        """Maps live 16-band FFT spectrum into rising 22x6 equalizer bars + ambient beat glow across keys."""
        bitmap = [[0, 0, 0] for _ in range(MATRIX_SIZE)]
        src_peaks = [max(0.0, min(1.0, float(v))) for v in (peaks or [])[:16]]
        if len(src_peaks) < 16:
            src_peaks.extend([0.0] * (16 - len(src_peaks)))

        # Linearly resample 16 logarithmic FFT bands across 22 keyboard columns
        col_levels: List[float] = []
        for col in range(MATRIX_COLS):
            pos = (col / float(MATRIX_COLS - 1)) * 15.0
            i0 = min(15, int(math.floor(pos)))
            i1 = min(15, i0 + 1)
            frac = pos - i0
            col_levels.append(src_peaks[i0] * (1.0 - frac) + src_peaks[i1] * frac)

        b_scale = max(0.0, min(1.0, float(brightness_scale)))
        c_pri = (float(r) * b_scale, float(g) * b_scale, float(b) * b_scale)
        c_sec = (float(sec_r) * b_scale, float(sec_g) * b_scale, float(sec_b) * b_scale)
        c_white = (255.0 * b_scale, 255.0 * b_scale, 255.0 * b_scale)
        pulse = max(0.0, min(1.0, float(beat_pulse)))
        ambient_floor = min(0.32, 0.06 + 0.16 * max(float(bass), pulse))

        for idx, row, col, _dist, _angle in _MATRIX_GEOM:
            lvl = col_levels[col]
            bar_h = lvl * float(MATRIX_ROWS)
            row_from_bottom = float((MATRIX_ROWS - 1) - row)
            fill_amt = max(0.0, min(1.0, bar_h - row_from_bottom))

            if fill_amt > 0.01:
                height_t = row_from_bottom / float(MATRIX_ROWS - 1)
                bar_rgb = cls._mix_rgb(c_pri, c_sec, min(1.0, height_t * 0.85 + pulse * 0.25))
                if pulse > 0.25 and height_t > 0.65:
                    bar_rgb = cls._mix_rgb(bar_rgb, c_white, (pulse - 0.25) * 0.5)
                cr, cg, cb = cls._mix_rgb((c_pri[0] * ambient_floor, c_pri[1] * ambient_floor, c_pri[2] * ambient_floor), bar_rgb, fill_amt)
            else:
                cr = max(0, min(255, int(round(c_pri[0] * ambient_floor))))
                cg = max(0, min(255, int(round(c_pri[1] * ambient_floor))))
                cb = max(0, min(255, int(round(c_pri[2] * ambient_floor))))
            bitmap[idx] = [cr, cg, cb]

        return bitmap

