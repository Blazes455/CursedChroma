"""OLED 128x40 1-bit bitmap renderer for SteelSeries Apex Pro & live Qt UI preview.

Generates crisp pure black-and-white 1-bit bitmaps packed into 640-byte big-endian
payloads (128 * 40 // 8 = 640 bytes) across:
- 22 canonical action animations (16 JJK/Frieren/Demon Slayer + 6 Blood Angels)
- AI Forge arcane mandala animation
- Domain Seal cards with Japanese Kanji glyphs
- 16-band Audio EQ analyzer
- Generic Multi-Rig Live Telemetry dashboard
- Hakari 777 Pachinko Slot Machine animation
"""

from __future__ import annotations

import math
import os
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

from app.jjk_standalone.presets import JJK_PRESETS

OLED_WIDTH = 128
OLED_HEIGHT = 40
OLED_BYTES = 640

_OLED_FONTS: Dict[str, Any] = {}

_DIGIT_5X7: Dict[int, Tuple[str, ...]] = {
    0: ("01110", "10001", "10011", "10101", "11001", "10001", "01110"),
    1: ("00100", "01100", "00100", "00100", "00100", "00100", "01110"),
    2: ("01110", "10001", "00001", "00110", "01000", "10000", "11111"),
    3: ("11110", "00001", "00001", "01110", "00001", "00001", "11110"),
    4: ("00010", "00110", "01010", "10010", "11111", "00010", "00010"),
    5: ("11111", "10000", "11110", "00001", "00001", "10001", "01110"),
    6: ("01110", "10000", "10000", "11110", "10001", "10001", "01110"),
    7: ("11111", "00001", "00010", "00100", "01000", "01000", "01000"),
    8: ("01110", "10001", "10001", "01110", "10001", "10001", "01110"),
    9: ("01110", "10001", "10001", "01111", "00001", "00001", "01110"),
}

_FONT_5X7: Dict[str, Tuple[str, ...]] = {
    " ": ("00", "00", "00", "00", "00", "00", "00"),
    "A": ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    "B": ("11110", "10001", "10001", "11110", "10001", "10001", "11110"),
    "C": ("01110", "10001", "10000", "10000", "10000", "10001", "01110"),
    "D": ("11100", "10010", "10001", "10001", "10001", "10010", "11100"),
    "E": ("1111", "1000", "1000", "1110", "1000", "1000", "1111"),
    "F": ("1111", "1000", "1000", "1110", "1000", "1000", "1000"),
    "G": ("01110", "10001", "10000", "10111", "10001", "10001", "01110"),
    "H": ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    "I": ("111", "010", "010", "010", "010", "010", "111"),
    "J": ("0011", "0001", "0001", "0001", "1001", "1001", "0110"),
    "K": ("10001", "10010", "10100", "11000", "10100", "10010", "10001"),
    "L": ("1000", "1000", "1000", "1000", "1000", "1000", "1111"),
    "M": ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    "N": ("10001", "11001", "10101", "10011", "10001", "10001", "10001"),
    "O": ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    "P": ("11110", "10001", "10001", "11110", "10000", "10000", "10000"),
    "Q": ("01110", "10001", "10001", "10001", "10101", "10010", "01101"),
    "R": ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    "S": ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    "T": ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    "U": ("10001", "10001", "10001", "10001", "10001", "10001", "01110"),
    "V": ("10001", "10001", "10001", "10001", "01010", "01010", "00100"),
    "W": ("10001", "10001", "10001", "10101", "10101", "11011", "10001"),
    "X": ("10001", "01010", "00100", "00100", "00100", "01010", "10001"),
    "Y": ("10001", "10001", "01010", "00100", "00100", "00100", "00100"),
    "Z": ("11111", "00001", "00010", "00100", "01000", "10000", "11111"),
    **{str(k): v for k, v in _DIGIT_5X7.items()},
    ".": ("00", "00", "00", "00", "00", "11", "11"),
    ",": ("00", "00", "00", "00", "00", "01", "10"),
    "'": ("1", "1", "0", "0", "0", "0", "0"),
    ":": ("0", "1", "1", "0", "1", "1", "0"),
    "-": ("000", "000", "000", "111", "000", "000", "000"),
    "!": ("1", "1", "1", "1", "0", "0", "1"),
    "/": ("0001", "0001", "0010", "0010", "0100", "1000", "1000"),
    "%": ("11001", "11010", "00010", "00100", "01000", "01011", "10011"),
    "[": ("11", "10", "10", "10", "10", "10", "11"),
    "]": ("11", "01", "01", "01", "01", "01", "11"),
    "(": ("01", "10", "10", "10", "10", "10", "01"),
    ")": ("10", "01", "01", "01", "01", "01", "10"),
    "&": ("0110", "1001", "1001", "0110", "1001", "1010", "0101"),
    "+": ("000", "010", "010", "111", "010", "010", "000"),
    "_": ("0000", "0000", "0000", "0000", "0000", "0000", "1111"),
    "?": ("0110", "1001", "0001", "0010", "0100", "0000", "0100"),
    "*": ("000", "101", "010", "111", "010", "101", "000"),
    "#": ("01010", "11111", "01010", "01010", "11111", "01010", "00000"),
}

_FONT_4X6: Dict[str, Tuple[str, ...]] = {
    " ": ("00", "00", "00", "00", "00", "00"),
    "A": ("0110", "1001", "1001", "1111", "1001", "1001"),
    "B": ("1110", "1001", "1110", "1001", "1001", "1110"),
    "C": ("0111", "1000", "1000", "1000", "1000", "0111"),
    "D": ("1110", "1001", "1001", "1001", "1001", "1110"),
    "E": ("1111", "1000", "1110", "1000", "1000", "1111"),
    "F": ("1111", "1000", "1110", "1000", "1000", "1000"),
    "G": ("0111", "1000", "1011", "1001", "1001", "0111"),
    "H": ("1001", "1001", "1111", "1001", "1001", "1001"),
    "I": ("111", "010", "010", "010", "010", "111"),
    "J": ("0011", "0001", "0001", "1001", "1001", "0110"),
    "K": ("1001", "1010", "1100", "1010", "1001", "1001"),
    "L": ("1000", "1000", "1000", "1000", "1000", "1111"),
    "M": ("10001", "11011", "10101", "10001", "10001", "10001"),
    "N": ("1001", "1101", "1011", "1001", "1001", "1001"),
    "O": ("0110", "1001", "1001", "1001", "1001", "0110"),
    "P": ("1110", "1001", "1110", "1000", "1000", "1000"),
    "Q": ("0110", "1001", "1001", "1011", "0110", "0001"),
    "R": ("1110", "1001", "1110", "1010", "1001", "1001"),
    "S": ("0111", "1000", "0110", "0001", "0001", "1110"),
    "T": ("111", "010", "010", "010", "010", "010"),
    "U": ("1001", "1001", "1001", "1001", "1001", "0110"),
    "V": ("10001", "10001", "10001", "01010", "01010", "00100"),
    "W": ("10001", "10001", "10001", "10101", "11011", "10001"),
    "X": ("1001", "1001", "0110", "0110", "1001", "1001"),
    "Y": ("101", "101", "010", "010", "010", "010"),
    "Z": ("1111", "0001", "0010", "0100", "1000", "1111"),
    "0": ("0110", "1001", "1011", "1101", "1001", "0110"),
    "1": ("010", "110", "010", "010", "010", "111"),
    "2": ("0110", "1001", "0010", "0100", "1000", "1111"),
    "3": ("1110", "0001", "0110", "0001", "0001", "1110"),
    "4": ("1001", "1001", "1111", "0001", "0001", "0001"),
    "5": ("1111", "1000", "1110", "0001", "0001", "1110"),
    "6": ("0111", "1000", "1110", "1001", "1001", "0110"),
    "7": ("1111", "0001", "0010", "0100", "0100", "0100"),
    "8": ("0110", "1001", "0110", "1001", "1001", "0110"),
    "9": ("0110", "1001", "1001", "0111", "0001", "1110"),
    ".": ("0", "0", "0", "0", "0", "1"),
    ",": ("00", "00", "00", "00", "01", "10"),
    "'": ("1", "1", "0", "0", "0", "0"),
    ":": ("0", "1", "0", "0", "1", "0"),
    "-": ("000", "000", "111", "000", "000", "000"),
    "!": ("1", "1", "1", "1", "0", "1"),
    "%": ("101", "001", "010", "010", "100", "101"),
    "[": ("11", "10", "10", "10", "10", "11"),
    "]": ("11", "01", "01", "01", "01", "11"),
    "(": ("01", "10", "10", "10", "10", "01"),
    ")": ("10", "01", "01", "01", "01", "10"),
    "&": ("010", "101", "010", "101", "101", "011"),
    "/": ("001", "001", "010", "010", "100", "100"),
    "+": ("000", "010", "111", "010", "000", "000"),
    "_": ("000", "000", "000", "000", "000", "111"),
    "?": ("110", "001", "010", "010", "000", "010"),
}

_PRESET_KANJI_FALLBACK: Dict[str, str] = {
    "unlimited_void": "無量",
    "malevolent_shrine": "伏魔",
    "hollow_purple": "虚式",
    "black_flash": "黒閃",
    "domain_clash": "領域",
    "divergent_fist": "逕庭",
    "chimera_shadow": "嵌合",
    "idle_death_gamble": "坐殺",
    "frieren_zoltraak": "葬送",
    "frieren_barrier": "防御",
    "frieren_flowers": "蒼月",
    "frieren_stealth": "魔力",
    "demon_sun": "神楽",
    "demon_water": "凪",
    "demon_thunder": "霹靂",
    "demon_beast": "獣",
}


def _glyph_table(font: str = "5x7") -> Dict[str, Tuple[str, ...]]:
    return _FONT_4X6 if font == "4x6" else _FONT_5X7


def _measure_px(text: str, font: str = "5x7") -> int:
    table = _glyph_table(font)
    s = (text or "").upper()
    if not s:
        return 0
    total = 0
    for ch in s:
        glyph = table.get(ch) or table.get(" ")
        w = len(glyph[0]) if glyph else 3
        total += w + 1
    return max(0, total - 1)


def _fit_word_safe(text: str, max_px: int, font: str = "5x7") -> str:
    clean = " ".join((text or "").upper().split())
    if not clean or _measure_px(clean, font=font) <= max_px:
        return clean
    words = clean.split(" ")
    if len(words) > 1:
        kept: List[str] = []
        for w in words:
            cand = " ".join(kept + [w])
            if _measure_px(cand, font=font) <= max_px:
                kept.append(w)
            else:
                break
        if kept:
            return " ".join(kept)
    s = clean
    while len(s) > 1 and _measure_px(s, font=font) > max_px:
        s = s[:-1].rstrip()
    return s


def _draw_px_text(draw: ImageDraw.ImageDraw, x: int, y: int, text: str, font: str = "5x7", fill: int = 1) -> int:
    table = _glyph_table(font)
    cursor_x = int(x)
    for ch in (text or "").upper():
        glyph = table.get(ch) or table.get(" ")
        if not glyph:
            continue
        gw = len(glyph[0])
        for row_idx, row_str in enumerate(glyph):
            py = int(y) + row_idx
            if not (0 <= py < OLED_HEIGHT):
                continue
            for col_idx, bit in enumerate(row_str):
                if bit == "1":
                    px = cursor_x + col_idx
                    if 0 <= px < OLED_WIDTH:
                        draw.point((px, py), fill=fill)
        cursor_x += gw + 1
    return cursor_x


def _draw_kanji_crisp(img_1bit: Image.Image, x: int, y: int, text: str, font_obj: Any, fill: int = 1):
    """Renders CJK glyphs via grayscale scratch buffer & hard luminance threshold to keep 1-bit strokes crisp."""
    if not text or font_obj is None:
        return
    scratch = Image.new("L", (48, 28), 0)
    sdraw = ImageDraw.Draw(scratch)
    sdraw.text((0, 0), text, font=font_obj, fill=255)
    bbox = scratch.getbbox()
    if not bbox:
        return
    w = min(48, bbox[2] + 1)
    h = min(28, bbox[3] + 1)
    for sy in range(h):
        dy = y + sy
        if not (0 <= dy < OLED_HEIGHT):
            continue
        for sx in range(w):
            dx = x + sx
            if 0 <= dx < OLED_WIDTH and scratch.getpixel((sx, sy)) >= 105:
                img_1bit.putpixel((dx, dy), fill)


def _draw_ba_heraldry_badge(
    draw: ImageDraw.ImageDraw,
    preset_id: str,
    cx: int,
    cy: int,
    pulse_on: bool = True,
):
    """Draws bespoke 1-bit Blood Angels IX Legion heraldry sprites instead of CJK kanji."""
    drop = (
        "0001000",
        "0011100",
        "0011100",
        "0111110",
        "0111110",
        "1111111",
        "1110111",
        "0111110",
        "0011100",
    )

    def _blit_drop(dx_center: int, dy_center: int):
        x0 = dx_center - 3
        y0 = dy_center - 4
        for r_i, row_s in enumerate(drop):
            for c_i, ch in enumerate(row_s):
                if ch == "1":
                    draw.point((x0 + c_i, y0 + r_i), fill=1)

    def _wings(wx: int, wy: int):
        for side in (-1, 1):
            draw.line((wx + side * 4, wy - 2, wx + side * 14, wy - 7), fill=1)
            draw.line((wx + side * 5, wy, wx + side * 12, wy - 3), fill=1)
            draw.line((wx + side * 5, wy + 2, wx + side * 10, wy + 1), fill=1)
            draw.line((wx + side * 4, wy + 4, wx + side * 8, wy + 4), fill=1)

    if preset_id == "ba_radiance":
        _wings(cx, cy)
        _blit_drop(cx, cy + 1)
        if pulse_on:
            _draw_star4(draw, cx, cy - 7, r=2, fill=1)
        else:
            draw.line((cx - 3, cy - 7, cx + 3, cy - 7), fill=1)
    elif preset_id == "ba_sanguinary":
        draw.ellipse((cx - 8, cy - 8, cx + 8, cy + 8), outline=1)
        _wings(cx, cy + 1)
        _blit_drop(cx, cy + 1)
        draw.line((cx - 4, cy - 9, cx, cy - 11), fill=1)
        draw.line((cx + 4, cy - 9, cx, cy - 11), fill=1)
    elif preset_id == "ba_black_rage":
        draw.line((cx - 13, cy - 8, cx + 13, cy + 8), fill=1, width=2)
        draw.line((cx - 13, cy + 8, cx + 13, cy - 8), fill=1, width=2)
        draw.rectangle((cx - 4, cy - 5, cx + 4, cy + 5), fill=0)
        _blit_drop(cx, cy)
    elif preset_id == "ba_red_thirst":
        _wings(cx, cy)
        # Blood Chalice bowl, stem, base + descending drop
        draw.line((cx - 5, cy - 2, cx + 5, cy - 2), fill=1)
        draw.polygon([(cx - 4, cy - 1), (cx + 4, cy - 1), (cx + 2, cy + 4), (cx - 2, cy + 4)], fill=1)
        draw.line((cx, cy + 4, cx, cy + 7), fill=1)
        draw.line((cx - 4, cy + 8, cx + 4, cy + 8), fill=1)
        draw.rectangle((cx - 1, cy - 7, cx + 1, cy - 4), fill=1)
        draw.point((cx, cy - 8), fill=1)
    elif preset_id == "ba_mephiston":
        # Librarius horned hood & psychic diamond
        draw.arc((cx - 6, cy - 5, cx + 6, cy + 7), 180, 360, fill=1)
        draw.line((cx - 6, cy + 1, cx - 10, cy - 7), fill=1)
        draw.line((cx + 6, cy + 1, cx + 10, cy - 7), fill=1)
        draw.polygon([(cx, cy - 4), (cx + 4, cy + 1), (cx, cy + 6), (cx - 4, cy + 1)], outline=1)
        draw.point((cx, cy + 1), fill=1)
        if pulse_on:
            draw.line((cx - 13, cy + 2, cx - 8, cy + 4), fill=1)
            draw.line((cx + 13, cy + 2, cx + 8, cy + 4), fill=1)
    else:  # ba_wrath (Baal Predator cannons + promethium flame)
        draw.rectangle((cx - 11, cy + 3, cx + 11, cy + 8), outline=1)
        draw.line((cx - 12, cy + 5, cx - 7, cy + 5), fill=1)
        draw.line((cx + 7, cy + 5, cx + 12, cy + 5), fill=1)
        draw.line((cx - 4, cy + 2, cx - 4, cy - 5), fill=1)
        draw.line((cx - 2, cy + 2, cx - 2, cy - 6), fill=1)
        draw.polygon([(cx + 1, cy + 2), (cx + 5, cy - 7), (cx + 8, cy + 2)], fill=1)
        if pulse_on:
            _draw_star4(draw, cx - 3, cy - 8, r=2, fill=1)


def _load_first_font(paths: List[str], size: int) -> Any:
    for p in paths:
        if p and os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                continue
    return ImageFont.load_default()


def _get_oled_fonts() -> Tuple[Any, Any, Any]:
    global _OLED_FONTS
    if _OLED_FONTS:
        return _OLED_FONTS["title"], _OLED_FONTS["sub"], _OLED_FONTS["kanji"]

    latin_candidates = [
        r"C:\Windows\Fonts\consolab.ttf",
        r"C:\Windows\Fonts\lucon.ttf",
        r"C:\Windows\Fonts\segoeui.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf",
    ]
    cjk_candidates = [
        r"C:\Windows\Fonts\msgothic.ttc",
        r"C:\Windows\Fonts\meiryo.ttc",
        r"C:\Windows\Fonts\YuGothB.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/truetype/fonts-japanese-gothic.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
    ]
    f_title = _load_first_font(latin_candidates, 10)
    f_sub = _load_first_font(latin_candidates, 9)
    f_kanji = _load_first_font(cjk_candidates, 14)
    f_kanji_lg = _load_first_font(cjk_candidates, 18)
    _OLED_FONTS = {
        "title": f_title,
        "sub": f_sub,
        "kanji": f_kanji,
        "kanji_lg": f_kanji_lg,
    }
    return f_title, f_sub, f_kanji


def pack_1bit_bitmap_640(img: Image.Image) -> List[int]:
    """Packs a 128x40 PIL Image into 640 MSB-first bytes for SteelSeries OLED."""
    if img.size != (OLED_WIDTH, OLED_HEIGHT):
        img = img.resize((OLED_WIDTH, OLED_HEIGHT))
    if img.mode != "1":
        img = img.convert("1", dither=Image.Dither.NONE)
    raw = img.tobytes()
    if len(raw) != OLED_BYTES:
        return list(raw[:OLED_BYTES]) + [0] * max(0, OLED_BYTES - len(raw))
    return list(raw)


def _pack_crisp_640(img: Image.Image, invert: bool = False) -> List[int]:
    packed = pack_1bit_bitmap_640(img)
    if invert:
        return [b ^ 0xFF for b in packed]
    return packed


def _extract_kanji_pair(kanji: str, preset_id: str = "") -> str:
    if str(preset_id or "").startswith("ba_"):
        return ""
    clean = "".join(ch for ch in (kanji or "") if "\u4e00" <= ch <= "\u9fff")
    if len(clean) >= 2:
        return clean[:2]
    if clean:
        return clean
    return _PRESET_KANJI_FALLBACK.get(preset_id, "呪術")[:2]


def _draw_big_digit(draw: ImageDraw.ImageDraw, x: int, y: int, digit: int, scale: int = 2, fill: int = 1):
    pattern = _DIGIT_5X7.get(int(digit) % 10, _DIGIT_5X7[7])
    for r, row_str in enumerate(pattern):
        for c, ch in enumerate(row_str):
            if ch == "1":
                px = x + c * scale
                py = y + r * scale
                draw.rectangle((px, py, px + scale - 1, py + scale - 1), fill=fill)


def _draw_star4(draw: ImageDraw.ImageDraw, cx: int, cy: int, r: int = 2, fill: int = 1):
    draw.line((cx - r, cy, cx + r, cy), fill=fill)
    draw.line((cx, cy - r, cx, cy + r), fill=fill)
    if r >= 3:
        d = max(1, r // 2)
        draw.line((cx - d, cy - d, cx + d, cy + d), fill=fill)
        draw.line((cx - d, cy + d, cx + d, cy - d), fill=fill)


def _draw_knockout_line(
    draw: ImageDraw.ImageDraw,
    pts: List[Tuple[int, int]],
    width: int = 1,
    ko_width: int = 3,
    fill: int = 1,
):
    bg = 0 if fill else 1
    if len(pts) >= 2:
        draw.line(pts, fill=bg, width=ko_width)
        draw.line(pts, fill=fill, width=width)


def _draw_diamond(
    draw: ImageDraw.ImageDraw,
    cx: int,
    cy: int,
    r: int = 2,
    fill: Optional[int] = 1,
    outline: Optional[int] = 1,
):
    pts = [(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)]
    draw.polygon(pts, fill=fill, outline=outline)


def _draw_crescent_moon(draw: ImageDraw.ImageDraw, cx: int, cy: int, r: int = 7):
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=1)
    draw.ellipse((cx - r + 3, cy - r - 1, cx + r + 3, cy + r - 1), fill=0)


def _draw_hexagon(
    draw: ImageDraw.ImageDraw,
    cx: int,
    cy: int,
    r: float,
    angle_offset: float = 0.0,
    fill: Optional[int] = 0,
    outline: Optional[int] = 1,
):
    pts = [
        (
            cx + int(round(r * math.cos(angle_offset + k * (math.pi / 3.0)))),
            cy + int(round(r * math.sin(angle_offset + k * (math.pi / 3.0)))),
        )
        for k in range(6)
    ]
    draw.polygon(pts, fill=fill, outline=outline)


def _draw_oled_header_and_seal(
    img: Image.Image,
    header_text: str,
    kanji_pair: str = "",
    pulse_on: bool = True,
    preset_id: str = "",
):
    """Draws the inverted 128x13 header bar, outer border, and right-side Kanji or Blood Angels heraldry box."""
    _, _, f_kanji = _get_oled_fonts()
    draw = ImageDraw.Draw(img)
    draw.rectangle((0, 0, 127, 12), fill=1)
    clean_hdr = _fit_word_safe(header_text.upper(), 115, font="5x7")
    _draw_px_text(draw, 3, 3, clean_hdr, font="5x7", fill=0)
    if pulse_on:
        draw.rectangle((121, 4, 124, 7), fill=0)
    else:
        draw.rectangle((121, 4, 124, 7), outline=0)

    is_ba = str(preset_id or "").startswith("ba_")
    if is_ba or kanji_pair:
        draw.rectangle((86, 13, 127, 39), fill=0)
        draw.line((86, 13, 86, 39), fill=1)
        draw.line((88, 13, 88, 39), fill=1)
        if is_ba:
            _draw_ba_heraldry_badge(draw, preset_id, 108, 26, pulse_on=pulse_on)
        else:
            _draw_kanji_crisp(img, 93, 18, kanji_pair[:2], f_kanji, fill=1)

    draw.rectangle((0, 0, 127, 39), outline=1)


def _draw_title_cutin(title: str, kanji: str, t: float, preset_id: str = "") -> List[int]:
    """Razor-sharp 1-bit title cut-in card (t in [0.0, 0.85s])."""
    _, _, _ = _get_oled_fonts()
    f_kanji_lg = _OLED_FONTS.get("kanji_lg")
    img = Image.new("1", (128, 40), 0)
    draw = ImageDraw.Draw(img)

    for i in range(10):
        y = (i * 4 + int(t * 75)) % 40
        length = 10 + (i * 9) % 22
        draw.line((0, y, length, y), fill=1)
        draw.line((127, 39 - y, 127 - length, 39 - y), fill=1)

    open_frac = min(1.0, t / 0.22)
    band_h = max(4, int(16 * open_frac))
    cy = 20
    draw.rectangle((0, cy - band_h - 1, 127, cy + band_h + 1), fill=0)
    draw.rectangle((0, cy - band_h, 127, cy + band_h), fill=1)
    draw.rectangle((0, cy - band_h + 2, 127, cy + band_h - 2), fill=0)

    is_ba = str(preset_id or "").startswith("ba_")
    if open_frac >= 0.7:
        raw_up = title.upper().replace(":", " ").strip()
        if "(" in raw_up:
            head, tail = raw_up.split("(", 1)
            line1_raw = head.strip()
            line2_raw = tail.rstrip(")").strip()
        else:
            words = raw_up.split()
            line1_raw = words[0] if words else raw_up
            line2_raw = " ".join(words[1:]) if len(words) > 1 else ""

        if is_ba or kanji:
            if is_ba:
                _draw_ba_heraldry_badge(draw, preset_id, 22, 20, pulse_on=True)
            else:
                _draw_kanji_crisp(img, 6, 10, kanji[:2], f_kanji_lg, fill=1)
            draw.line((44, 7, 44, 32), fill=1)
            draw.line((46, 9, 46, 30), fill=1)
            if line2_raw:
                l1 = _fit_word_safe(line1_raw, 76, font="4x6")
                l2 = _fit_word_safe(line2_raw, 76, font="4x6")
                _draw_px_text(draw, 50, 12, l1, font="4x6", fill=1)
                _draw_px_text(draw, 50, 22, l2, font="4x6", fill=1)
            else:
                l1 = _fit_word_safe(line1_raw, 76, font="5x7")
                _draw_px_text(draw, 50, 16, l1, font="5x7", fill=1)
        else:
            l1 = _fit_word_safe(raw_up, 110, font="5x7")
            if _measure_px(raw_up, font="5x7") <= 110:
                tx = max(6, (128 - _measure_px(l1, font="5x7")) // 2)
                _draw_px_text(draw, tx, 16, l1, font="5x7", fill=1)
            else:
                _draw_px_text(draw, 10, 12, _fit_word_safe(line1_raw, 108, font="4x6"), font="4x6", fill=1)
                if line2_raw:
                    _draw_px_text(draw, 10, 22, _fit_word_safe(line2_raw, 108, font="4x6"), font="4x6", fill=1)

    invert = (0.18 <= t <= 0.25)
    return _pack_crisp_640(img, invert=invert)


def render_oled_domain_seal(
    title: str,
    subtitle: str,
    extra: str = "",
    kanji: str = "",
    preset_id: str = "",
    pulse_on: bool = True,
) -> List[int]:
    """Renders a pixel-crisp technical domain seal with inverted title bar & right-side seal/heraldry."""
    img = Image.new("1", (128, 40), color=0)
    draw = ImageDraw.Draw(img)

    kanji_pair = _extract_kanji_pair(kanji, preset_id)
    has_right_box = bool(kanji_pair or str(preset_id or "").startswith("ba_"))
    max_body_px = 80 if has_right_box else 120

    sub_clean = _fit_word_safe((subtitle or "").upper(), max_body_px, font="4x6")
    badge_raw = (extra or "DOMAIN ACTIVE").upper()
    badge_clean = _fit_word_safe(badge_raw, max_body_px, font="4x6")

    _draw_px_text(draw, 4, 16, sub_clean, font="4x6", fill=1)
    _draw_px_text(draw, 4, 24, badge_clean, font="4x6", fill=1)

    seg_count = 7 if has_right_box else 10
    for seg in range(seg_count):
        sx = 4 + seg * 11
        lit = ((seg % 2 == 0) == pulse_on)
        if lit:
            draw.rectangle((sx, 34, sx + 7, 35), fill=1)
        else:
            draw.point((sx + 3, 34), fill=1)

    _draw_oled_header_and_seal(
        img,
        title,
        kanji_pair=kanji_pair,
        pulse_on=pulse_on,
        preset_id=preset_id,
    )
    return pack_1bit_bitmap_640(img)


def render_oled_slot_reel(r1: int, r2: int, r3: int, is_jackpot: bool = False, t: float = 0.0) -> List[int]:
    """Renders an ultra-crisp 1-bit pachinko slot machine with custom arcade pixel numerals."""
    _, _, f_kanji = _get_oled_fonts()
    img = Image.new("1", (128, 40), color=0)
    draw = ImageDraw.Draw(img)

    draw.line((0, 0, 127, 0), fill=1)
    draw.line((0, 39, 127, 39), fill=1)
    phase = int(t * 10) % 2
    for idx, x in enumerate(range(3, 125, 6)):
        if (idx + phase) % 2 == 0:
            draw.rectangle((x, 2, x + 2, 3), fill=1)
            draw.rectangle((x, 36, x + 2, 37), fill=1)
        else:
            draw.point((x + 1, 2), fill=1)
            draw.point((x + 1, 37), fill=1)

    boxes = [(5, 6, 33, 33), (37, 6, 65, 33), (69, 6, 97, 33)]
    for reel_i, ((x0, y0, x1, y1), num) in enumerate(zip(boxes, (r1, r2, r3))):
        bg = 1 if is_jackpot else 0
        fg = 0 if is_jackpot else 1
        draw.rectangle((x0, y0, x1, y1), fill=bg, outline=1)
        draw.line((x0 + 2, y0 + 2, x0 + 4, y0 + 2), fill=fg)
        draw.line((x1 - 4, y0 + 2, x1 - 2, y0 + 2), fill=fg)
        draw.line((x0 + 2, y1 - 2, x0 + 4, y1 - 2), fill=fg)
        draw.line((x1 - 4, y1 - 2, x1 - 2, y1 - 2), fill=fg)
        y_off = 0 if (is_jackpot or num == 7) else (int(t * 24 + reel_i * 3) % 3 - 1)
        _draw_big_digit(draw, x0 + 9, y0 + 7 + y_off, num, scale=2, fill=fg)

    if is_jackpot:
        draw.rectangle((101, 6, 124, 33), fill=1, outline=1)
        _draw_px_text(draw, 104, 9, "777", font="5x7", fill=0)
        draw.line((103, 19, 122, 19), fill=0)
        _draw_px_text(draw, 105, 22, "FVR", font="5x7", fill=0)
    else:
        draw.rectangle((101, 6, 124, 33), fill=0, outline=1)
        _draw_kanji_crisp(img, 106, 12, "坐", f_kanji, fill=1)
        _draw_star4(draw, 105, 10, r=1, fill=1)
        _draw_star4(draw, 120, 29, r=1, fill=1)

    invert = is_jackpot and (int(t * 6) % 2 == 0)
    return _pack_crisp_640(img, invert=invert)


def render_oled_six_eyes(t: float, header: str = "SIX EYES", kanji_pair: str = "無量") -> List[int]:
    """Crisp 1-bit anime Gojo Six Eyes: sculpted lashes, radial iris filigree, catchlights & Infinity."""
    img = Image.new("1", (128, 40), color=0)
    draw = ImageDraw.Draw(img)
    cx, cy = 64, 20

    star_coords = [
        (7, 5), (14, 32), (22, 9), (106, 7), (118, 12), (114, 33),
        (5, 22), (122, 24), (28, 35), (99, 34), (16, 17), (110, 19),
    ]
    for idx, (sx, sy) in enumerate(star_coords):
        twinkle = math.sin(t * 3.5 + idx * 1.3)
        if twinkle > 0.35:
            _draw_star4(draw, sx, sy, r=2 if idx % 3 == 0 else 1, fill=1)
        elif twinkle > -0.4:
            draw.point((sx, sy), fill=1)

    for side in (-1, 1):
        for k in range(4):
            prog = (t * 0.75 + k * 0.25) % 1.0
            r0 = 42 + int(prog * 18)
            r1 = min(63, r0 + 5)
            ang = (k - 1.5) * 0.24
            x0 = cx + side * int(r0 * math.cos(ang))
            y0 = cy + int(r0 * 0.48 * math.sin(ang))
            x1 = cx + side * int(r1 * math.cos(ang))
            y1 = cy + int(r1 * 0.48 * math.sin(ang))
            draw.line((x0, y0, x1, y1), fill=1)

    eye_poly_upper = [(x, cy - int(round(13.5 * math.sin((x - 22) * math.pi / 84.0)))) for x in range(22, 107, 2)]
    eye_poly_lower = [(x, cy + int(round(12.5 * math.sin((x - 22) * math.pi / 84.0)))) for x in range(106, 21, -2)]
    draw.polygon(eye_poly_upper + eye_poly_lower, fill=0)

    crease = [(x, cy - 3 - int(round(14.5 * math.sin((x - 26) * math.pi / 76.0)))) for x in range(30, 99, 3)]
    draw.line(crease, fill=1, width=1)

    iris_r = 12
    draw.ellipse((cx - iris_r, cy - iris_r, cx + iris_r, cy + iris_r), fill=0, outline=1)
    draw.ellipse((cx - iris_r + 1, cy - iris_r + 1, cx + iris_r - 1, cy + iris_r - 1), outline=1)
    for k in range(12):
        ang = t * 1.1 + k * (math.pi / 6.0)
        r_in = 5 if k % 2 == 0 else 7
        x0 = cx + int(round(r_in * math.cos(ang)))
        y0 = cy + int(round(r_in * math.sin(ang)))
        x1 = cx + int(round((iris_r - 2) * math.cos(ang)))
        y1 = cy + int(round((iris_r - 2) * math.sin(ang)))
        draw.line((x0, y0, x1, y1), fill=1)

    pupil_r = 4 + (1 if math.sin(t * 2.8) > 0.6 else 0)
    draw.ellipse((cx - pupil_r - 1, cy - pupil_r - 1, cx + pupil_r + 1, cy + pupil_r + 1), fill=0, outline=1)
    draw.ellipse((cx - pupil_r + 1, cy - pupil_r + 1, cx + pupil_r - 1, cy + pupil_r - 1), fill=0)
    draw.rectangle((cx - 5, cy - 5, cx - 3, cy - 3), fill=1)
    draw.point((cx + 3, cy + 3), fill=1)
    draw.point((cx, cy), fill=1)

    top_clip = [(20, 0), (108, 0)] + list(reversed(eye_poly_upper))
    bot_clip = [(20, 39), (108, 39)] + eye_poly_lower
    draw.polygon(top_clip, fill=0)
    draw.polygon(bot_clip, fill=0)
    draw.line(crease, fill=1, width=1)
    draw.line(eye_poly_upper, fill=1, width=2)
    draw.line([(x, y - 1) for x, y in eye_poly_upper[6:-6]], fill=1, width=1)
    draw.line(eye_poly_lower, fill=1, width=1)
    draw.line((104, 19, 111, 14), fill=1, width=1)
    draw.line((102, 16, 108, 11), fill=1, width=1)
    draw.line((24, 19, 17, 15), fill=1, width=1)
    draw.line((26, 16, 20, 12), fill=1, width=1)

    inf_ang = t * 2.6
    ix = cx + int(round(32 * math.sin(inf_ang)))
    iy = cy + int(round(5 * math.sin(2.0 * inf_ang)))
    if abs(ix - cx) > 14:
        _draw_star4(draw, ix, iy, r=2, fill=1)

    return _pack_crisp_640(img)


def render_oled_thunderclap(t: float, header: str = "GODSPEED", kanji_pair: str = "霹靂") -> List[int]:
    """Crisp 1-bit Zenitsu Thunderclap & Flash."""
    img = Image.new("1", (128, 40), color=0)
    draw = ImageDraw.Draw(img)
    cycle = (t * 0.65) % 1.0
    invert = False

    if cycle < 0.28:
        prog = cycle / 0.28
        cx, cy = 22, 22
        r_ring = max(3, int(13 * (1.0 - prog * 0.65)))
        draw.ellipse((cx - r_ring, cy - r_ring, cx + r_ring, cy + r_ring), outline=1)
        _draw_star4(draw, cx, cy, r=3 + int(prog * 3), fill=1)
        for i in range(6):
            ang = t * 14.0 + i * (math.pi / 3.0)
            r_out = int(20 * (1.0 - prog * 0.5))
            mx = cx + int(r_out * 0.55 * math.cos(ang + 0.25))
            my = cy + int(r_out * 0.45 * math.sin(ang + 0.25))
            ex = cx + int(r_out * math.cos(ang))
            ey = cy + int(r_out * 0.65 * math.sin(ang))
            draw.line([(cx, cy), (mx, my), (ex, ey)], fill=1)
        for idx, y in enumerate((7, 14, 21, 28, 34)):
            x0 = 42 + (idx % 2) * 10
            x1 = min(126, x0 + int(76 * prog))
            draw.line((x0, y, x1, y), fill=1)
    elif cycle < 0.40:
        prog = (cycle - 0.28) / 0.12
        tip_x = int(128 * min(1.0, prog * 1.35))
        draw.polygon([(0, 16), (tip_x, 20), (0, 24)], fill=1)
        draw.line((0, 20, tip_x, 20), fill=0)
        for y in (4, 10, 30, 36):
            seg_x = max(0, tip_x - 36 - (y % 11) * 3)
            draw.line((seg_x, y, tip_x, y), fill=1)
        invert = (prog < 0.40)
    else:
        s1 = int(math.sin(t * 26.0) * 9)
        s2 = int(math.cos(t * 33.0) * 10)
        main_bolt = [
            (0, 21),
            (18, max(4, min(35, 16 + s1))),
            (37, max(4, min(35, 25 - s2))),
            (58, max(4, min(35, 11 + s2))),
            (79, max(4, min(35, 29 - s1))),
            (103, max(4, min(35, 14 + s1))),
            (127, 19),
        ]
        draw.line((0, 20, 127, 20), fill=1)
        _draw_knockout_line(draw, main_bolt, width=2, ko_width=4, fill=1)
        for br in (
            [main_bolt[1], (25, 4), (34, 2)],
            [main_bolt[2], (46, 36), (56, 38)],
            [main_bolt[3], (67, 3), (78, 6)],
            [main_bolt[4], (91, 36), (105, 32)],
        ):
            _draw_knockout_line(draw, br, width=1, ko_width=3, fill=1)
        for k in range(6):
            sx = int((k * 23 + t * 95) % 122) + 3
            sy = int(20 + math.sin(k * 2.1 + t * 18) * 15)
            _draw_star4(draw, sx, sy, r=1, fill=1)

    return _pack_crisp_640(img, invert=invert)


def render_oled_hinokami(t: float, header: str = "HINOKAMI", kanji_pair: str = "神楽") -> List[int]:
    """Crisp ukiyo-e 1-bit Tanjiro Hinokami Kagura solar flame wheel."""
    img = Image.new("1", (128, 40), color=0)
    draw = ImageDraw.Draw(img)
    cx, cy = 64, 20

    for rib in range(2):
        p_off = rib * math.pi
        pts_top = []
        pts_bot = []
        for x in range(0, 129, 3):
            wave = math.sin(x * 0.075 - t * 5.5 + p_off) * 10.5
            thick = 2.8 + 1.5 * math.sin(x * 0.14 - t * 7.0 + p_off)
            pts_top.append((x, int(round(cy + wave - thick))))
            pts_bot.append((x, int(round(cy + wave + thick))))
        draw.line(pts_top, fill=1, width=1)
        draw.line(pts_bot, fill=1, width=1)
        for x in range(8, 122, 22):
            wv = math.sin(x * 0.075 - t * 5.5 + p_off)
            if abs(wv) > 0.55:
                fy = int(round(cy + wv * 10.5))
                d_y = -5 if wv < 0 else 5
                draw.line([(x, fy), (x + 4, fy + d_y), (x + 8, fy + d_y // 2)], fill=1)

    draw.ellipse((cx - 18, cy - 17, cx + 18, cy + 17), fill=0)

    ang0 = t * 3.4
    for i in range(12):
        th = ang0 + i * (math.pi / 6.0)
        x0 = cx + int(round(7 * math.cos(th)))
        y0 = cy + int(round(7 * math.sin(th)))
        xm = cx + int(round(13 * math.cos(th + 0.22)))
        ym = cy + int(round(12 * math.sin(th + 0.22)))
        x1 = cx + int(round(18 * math.cos(th + 0.52)))
        y1 = cy + int(round(16 * math.sin(th + 0.52)))
        xb = cx + int(round(10 * math.cos(th + 0.34)))
        yb = cy + int(round(9 * math.sin(th + 0.34)))
        if i % 2 == 0:
            draw.polygon([(x0, y0), (xm, ym), (x1, y1), (xb, yb)], fill=1, outline=1)
        else:
            draw.line([(x0, y0), (xm, ym), (x1, y1)], fill=1, width=1)

    draw.ellipse((cx - 8, cy - 8, cx + 8, cy + 8), fill=0, outline=1)
    draw.ellipse((cx - 6, cy - 6, cx + 6, cy + 6), fill=1)
    draw.ellipse((cx - 3, cy - 3, cx + 3, cy + 3), fill=0)
    draw.point((cx, cy), fill=1)

    for e in range(10):
        ex = int((e * 13 + math.sin(t * 3.5 + e) * 5 + t * 11) % 124) + 2
        ey = 37 - int((t * 20 + e * 8) % 35)
        if abs(ex - cx) > 19 or abs(ey - cy) > 16:
            if e % 3 == 0:
                _draw_diamond(draw, ex, ey, r=2, fill=0, outline=1)
            else:
                draw.rectangle((ex, ey, ex + 1, ey + 1), fill=1)

    return _pack_crisp_640(img)


def render_oled_eq_bars(peaks: List[float], label: str = "AUDIO SYNC", t: float = 0.0) -> List[int]:
    """Crisp 16-band audio spectrum visualizer for OLED 128x40."""
    img = Image.new("1", (128, 40), color=0)
    draw = ImageDraw.Draw(img)

    # Top title rail (11px tall, 7px crisp pixel font vertically centered at y=2)
    draw.rectangle((0, 0, 127, 10), fill=1)
    clean = _fit_word_safe((label or "AUDIO SYNC").upper(), 114, font="5x7")
    _draw_px_text(draw, 3, 2, clean, font="5x7", fill=0)
    pulse = int(t * 8) % 2
    if pulse == 0:
        draw.rectangle((120, 3, 124, 7), fill=0)

    bars = list(peaks[:16]) + [0.0] * max(0, 16 - len(peaks))
    for i, val in enumerate(bars):
        lvl = max(0.0, min(1.0, float(val)))
        x0 = 4 + i * 7 + (i // 4) * 2
        bar_h = int(round(lvl * 23))
        if bar_h > 0:
            y0 = 37 - bar_h
            draw.rectangle((x0, y0, x0 + 4, 37), fill=1)
        # Floating peak cap
        cap_y = max(12, 36 - int(round(min(1.0, lvl + 0.12) * 24)))
        draw.line((x0, cap_y, x0 + 4, cap_y), fill=1)

    draw.line((0, 38, 127, 38), fill=1)
    return _pack_crisp_640(img)


def render_oled_rig_telemetry(stats: Dict[str, Any], t: float = 0.0) -> List[int]:
    """Generic multi-rig telemetry OLED display (no hardcoded CPU/GPU branding)."""
    img = Image.new("1", (128, 40), color=0)
    draw = ImageDraw.Draw(img)

    cpu = stats.get("cpu") or {}
    gpu = stats.get("gpu") or {}
    ram = stats.get("ram") or {}
    history = stats.get("history") or {}

    cpu_load = float(cpu.get("load", 0.0) or 0.0)
    cpu_temp = cpu.get("temp")
    gpu_temp = gpu.get("temp_core")
    gpu_load = float(gpu.get("load_core", 0.0) or 0.0)
    ram_pct = float(ram.get("percent", 0.0) or 0.0)

    cpu_t_str = f"{int(round(cpu_temp))}C" if cpu_temp is not None else "--C"
    gpu_t_str = f"{int(round(gpu_temp))}C" if gpu_temp is not None else "--C"

    # Header bar
    draw.rectangle((0, 0, 127, 10), fill=1)
    _draw_px_text(draw, 3, 2, "RIG TELEMETRY", font="5x7", fill=0)
    if int(t * 2) % 2 == 0:
        draw.rectangle((121, 3, 124, 7), fill=0)

    # Metrics row (crisp 4x6 pixel glyphs)
    _draw_px_text(draw, 3, 13, f"CPU {int(round(cpu_load)):d}% {cpu_t_str}", font="4x6", fill=1)
    _draw_px_text(draw, 68, 13, f"GPU {int(round(gpu_load)):d}% {gpu_t_str}", font="4x6", fill=1)

    # Sparkline history for CPU & GPU load (bottom 15px split left/right)
    cpu_hist = list(history.get("cpu_load", [cpu_load]))[-28:]
    gpu_hist = list(history.get("gpu_load", [gpu_load]))[-28:]

    for offset_x, series in ((3, cpu_hist), (68, gpu_hist)):
        draw.rectangle((offset_x, 22, offset_x + 56, 38), outline=1)
        if len(series) >= 2:
            pts = []
            step = 54.0 / max(1, len(series) - 1)
            for idx, v in enumerate(series):
                px = offset_x + 1 + int(round(idx * step))
                py = 37 - int(round(max(0.0, min(100.0, float(v))) / 100.0 * 13.0))
                pts.append((px, py))
            draw.line(pts, fill=1)
        else:
            fill_w = int(round(max(0.0, min(100.0, float(series[0]))) / 100.0 * 54.0))
            if fill_w > 0:
                draw.rectangle((offset_x + 1, 29, offset_x + 1 + fill_w, 33), fill=1)

    # Subtle RAM fill indicator along divider
    ram_h = int(round(max(0.0, min(100.0, ram_pct)) / 100.0 * 16.0))
    draw.line((63, 22, 63, 38), fill=1)
    if ram_h > 0:
        draw.rectangle((62, 38 - ram_h, 64, 38), fill=1)

    return _pack_crisp_640(img)


def render_oled_action_frame(preset_id: str, t: float, include_cutin: bool = False) -> List[int]:
    """Dispatches 22 bespoke full-bleed 128x40 crisp 1-bit animations + AI Forge mandala."""
    preset = JJK_PRESETS.get(preset_id, {})
    full_title = preset.get("name", "CURSED TECHNIQUE").upper()
    kanji_pair = _extract_kanji_pair(preset.get("kanji", ""), preset_id)

    if include_cutin and 0.0 <= t < 0.85:
        return _draw_title_cutin(full_title, kanji_pair, t, preset_id=preset_id)

    # =========================================================================
    # JUJUTSU KAISEN (8)
    # =========================================================================
    if preset_id == "unlimited_void":
        return render_oled_six_eyes(t, header="SIX EYES", kanji_pair=kanji_pair)

    if preset_id == "malevolent_shrine":
        img = Image.new("1", (128, 40), color=0)
        draw = ImageDraw.Draw(img)
        cx = 64
        shake = int(round(math.sin(t * 28.0)))
        draw.line((0, 38, 127, 38), fill=1)

        phase = int(t * 85) % 32
        for x in range(-24 + phase, 152, 32):
            draw.line((x, 0, x + 22, 37), fill=1, width=1)
        for x in range(-10 + (32 - phase), 146, 36):
            draw.line((x + 18, 0, x, 37), fill=1, width=1)

        sx = cx + shake
        draw.polygon(
            [(sx - 44, 4), (sx - 30, 14), (sx - 28, 38), (sx + 28, 38), (sx + 30, 14), (sx + 44, 4), (sx, 2)],
            fill=0,
        )
        draw.polygon(
            [
                (sx - 40, 4), (sx - 31, 8), (sx - 12, 6), (sx, 3),
                (sx + 12, 6), (sx + 31, 8), (sx + 40, 4),
                (sx + 34, 12), (sx - 34, 12),
            ],
            fill=1,
            outline=1,
        )
        draw.line((sx - 30, 9, sx + 30, 9), fill=0)
        draw.polygon([(sx - 30, 15), (sx + 30, 15), (sx + 26, 18), (sx - 26, 18)], fill=1)
        draw.line((sx - 24, 16, sx + 24, 16), fill=0)

        for col_x in (sx - 21, sx + 16):
            draw.rectangle((col_x, 18, col_x + 5, 37), fill=1)
            draw.line((col_x + 2, 19, col_x + 2, 36), fill=0)

        draw.rectangle((sx - 14, 19, sx + 14, 37), fill=0, outline=1)
        draw.polygon([(sx - 6, 19), (sx - 10, 15), (sx - 4, 17)], fill=1)
        draw.polygon([(sx + 6, 19), (sx + 10, 15), (sx + 4, 17)], fill=1)
        draw.polygon([(sx - 9, 25), (sx - 3, 27), (sx - 7, 29)], fill=1)
        draw.polygon([(sx + 9, 25), (sx + 3, 27), (sx + 7, 29)], fill=1)
        for tx in range(sx - 9, sx + 10, 4):
            draw.line((tx, 34, tx + 1, 36), fill=1)

        flank_y = int((t * 58) % 26) + 5
        _draw_knockout_line(draw, [(1, flank_y), (sx - 31, max(3, flank_y - 4))], width=1, ko_width=3, fill=1)
        _draw_knockout_line(draw, [(sx + 31, min(36, flank_y + 4)), (126, flank_y)], width=1, ko_width=3, fill=1)
        return _pack_crisp_640(img, invert=(int(t * 14) % 23 == 0))

    if preset_id == "hollow_purple":
        img = Image.new("1", (128, 40), color=0)
        draw = ImageDraw.Draw(img)
        cx, cy = 64, 20
        cycle = (t * 0.55) % 1.0
        invert = False

        if cycle < 0.55:
            prog = cycle / 0.55
            sep = int((1.0 - prog ** 1.35) * 44)
            wobble = int(math.sin(prog * 12.0) * 5 * (1.0 - prog))
            lx, ly = cx - sep, cy - wobble
            rx, ry = cx + sep, cy + wobble

            if sep > 8:
                draw.ellipse((cx - sep, cy - 8, cx + sep, cy + 8), outline=1)
                for deg_i in range(0, 128, 6):
                    draw.line((deg_i, 0, deg_i + 1, 39), fill=0)

            draw.ellipse((lx - 13, ly - 13, lx + 13, ly + 13), fill=0, outline=1)
            draw.ellipse((lx - 9, ly - 9, lx + 9, ly + 9), fill=0, outline=1)
            draw.ellipse((lx - 5, ly - 5, lx + 5, ly + 5), fill=1)
            draw.ellipse((lx - 2, ly - 2, lx + 2, ly + 2), fill=0)
            for k in range(4):
                a = t * 5.0 + k * (math.pi / 2.0)
                draw.line(
                    (lx + int(12 * math.cos(a)), ly + int(12 * math.sin(a)),
                     lx + int(7 * math.cos(a + 0.5)), ly + int(7 * math.sin(a + 0.5))),
                    fill=1,
                )

            draw.ellipse((rx - 12, ry - 12, rx + 12, ry + 12), fill=0)
            for k in range(8):
                a = -t * 4.0 + k * (math.pi / 4.0)
                r_len = 13 if k % 2 == 0 else 8
                draw.line((rx, ry, rx + int(r_len * math.cos(a)), ry + int(r_len * math.sin(a))), fill=1)
            draw.ellipse((rx - 6, ry - 6, rx + 6, ry + 6), fill=0, outline=1)
            draw.ellipse((rx - 3, ry - 3, rx + 3, ry + 3), fill=1)

            if sep > 4:
                mid_x = (lx + rx) // 2
                mid_y = cy + int(math.sin(t * 28.0) * 5)
                _draw_knockout_line(draw, [(lx + 6, ly), (mid_x, mid_y), (rx - 6, ry)], width=1, ko_width=3, fill=1)
        elif cycle < 0.65:
            draw.ellipse((cx - 26, cy - 17, cx + 26, cy + 17), outline=1)
            draw.ellipse((cx - 16, cy - 13, cx + 16, cy + 13), fill=1)
            draw.ellipse((cx - 8, cy - 8, cx + 8, cy + 8), fill=0, outline=1)
            draw.line((0, cy, 127, cy), fill=1, width=2)
            draw.line((cx, 0, cx, 39), fill=1, width=2)
            invert = True
        else:
            burst = (cycle - 0.65) / 0.35
            orb_x = int(cx + (burst - 0.2) * 76)
            for i in range(9):
                ty = 3 + i * 4
                tx = max(0, orb_x - 22 - ((i * 17 + int(t * 105)) % 78))
                draw.line((tx, ty, min(127, tx + 16 + (i % 3) * 6), ty), fill=1)
            tail_x = max(4, orb_x - 18)
            for sign in (-1, 1):
                rift = [
                    (tail_x, cy + sign * 7),
                    (max(2, tail_x - 18), cy + sign * (12 + int(math.sin(t * 28 + sign) * 3))),
                    (max(2, tail_x - 36), cy + sign * 5),
                    (max(2, tail_x - 54), cy + sign * 11),
                ]
                _draw_knockout_line(draw, rift, width=1, ko_width=3, fill=1)
            draw.ellipse((orb_x - 21, cy - 17, orb_x + 21, cy + 17), fill=0)
            draw.ellipse((orb_x - 19, cy - 15, orb_x + 19, cy + 15), outline=1)
            draw.ellipse((orb_x - 15, cy - 12, orb_x + 15, cy + 12), fill=1)
            draw.ellipse((orb_x - 10, cy - 8, orb_x + 10, cy + 8), fill=0)
            draw.ellipse((orb_x - 6, cy - 5, orb_x + 6, cy + 5), outline=1)
            _draw_diamond(draw, orb_x, cy, r=2, fill=1, outline=1)
            ang_o = int((t * 220) % 360)
            draw.arc((orb_x - 24, cy - 8, orb_x + 24, cy + 8), start=ang_o, end=ang_o + 120, fill=1)
            draw.arc((orb_x - 24, cy - 8, orb_x + 24, cy + 8), start=ang_o + 180, end=ang_o + 300, fill=1)

        return _pack_crisp_640(img, invert=invert)

    if preset_id == "black_flash":
        img = Image.new("1", (128, 40), color=0)
        draw = ImageDraw.Draw(img)
        cx, cy = 64, 20
        pulse = (t * 1.35) % 1.0

        for base in (0.0, 0.5):
            p = (pulse + base) % 1.0
            rx = int(10 + p * 56)
            ry = int(5 + p * 18)
            draw.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), outline=1)

        for i in range(8):
            ang = i * (math.pi / 4.0) + 0.14 * math.sin(t * 16.0 + i)
            r1 = 15 + int(4 * math.sin(t * 22 + i))
            r2 = 34 + int(7 * math.cos(t * 19 + i * 2))
            r3 = 63
            p0 = (cx + int(7 * math.cos(ang)), cy + int(6 * math.sin(ang)))
            p1 = (cx + int(r1 * math.cos(ang + 0.24)), cy + int(r1 * 0.48 * math.sin(ang + 0.24)))
            p2 = (cx + int(r2 * math.cos(ang - 0.20)), cy + int(r2 * 0.48 * math.sin(ang - 0.20)))
            p3 = (cx + int(r3 * math.cos(ang + 0.10)), cy + int(r3 * 0.45 * math.sin(ang + 0.10)))
            _draw_knockout_line(draw, [p0, p1, p2, p3], width=2 if i % 2 == 0 else 1, ko_width=4, fill=1)
            if i % 2 == 0:
                pb = (p2[0] + int(8 * math.cos(ang + 0.7)), p2[1] + int(6 * math.sin(ang + 0.7)))
                draw.line((p2, pb), fill=1)

        draw.ellipse((cx - 10, cy - 9, cx + 10, cy + 9), fill=1)
        draw.ellipse((cx - 7, cy - 6, cx + 7, cy + 6), fill=0)
        _draw_diamond(draw, cx, cy, r=3, fill=1, outline=1)
        draw.point((cx, cy), fill=0)
        return _pack_crisp_640(img, invert=(pulse < 0.10))

    if preset_id == "domain_clash":
        img = Image.new("1", (128, 40), color=0)
        draw = ImageDraw.Draw(img)
        clash_x = 64 + int(math.sin(t * 4.8) * 16 + math.sin(t * 15.0) * 2)

        for r in range(8, 68, 13):
            rad = (r + int(t * 22)) % 68 + 6
            if rad < clash_x + 4:
                draw.arc((-rad, 20 - int(rad * 0.56), rad, 20 + int(rad * 0.56)), start=-78, end=78, fill=1, width=1)
        draw.ellipse((-6, 11, 12, 29), fill=1)
        draw.ellipse((-3, 14, 9, 26), fill=0)
        for sx, sy in [(20, 7), (32, 31), (14, 33), (38, 10)]:
            if sx < clash_x - 8:
                _draw_star4(draw, sx, sy, r=1, fill=1)

        for i in range(5):
            sx = clash_x + 8 + ((i * 13 - int(t * 48)) % max(12, 122 - clash_x))
            draw.line((sx, 1, min(127, sx + 14), 38), fill=1, width=1)
        if clash_x < 94:
            draw.polygon([(104, 14), (127, 10), (127, 17), (108, 17)], fill=1)
            draw.rectangle((114, 17, 118, 38), fill=1)
            draw.line((100, 38, 127, 38), fill=1)

        fault = [(clash_x + int(math.sin(y * 0.55 + t * 24.0) * 3), y) for y in range(0, 41, 4)]
        _draw_knockout_line(draw, fault, width=2, ko_width=7, fill=1)
        for k in range(8):
            side = -1 if k % 2 == 0 else 1
            dist = 5 + int((t * 50 + k * 9) % 18)
            px = max(2, min(125, clash_x + side * dist))
            py = int((k * 13 + t * 32) % 36) + 2
            draw.line((px, py, px + side * 4, py), fill=1)
        return _pack_crisp_640(img)

    if preset_id == "divergent_fist":
        img = Image.new("1", (128, 40), color=0)
        draw = ImageDraw.Draw(img)
        cycle = (t * 0.88) % 1.0

        draw.ellipse((-8, 8, 16, 32), fill=0, outline=1)
        draw.ellipse((-4, 12, 12, 28), fill=1)
        draw.ellipse((-1, 15, 9, 25), fill=0)
        _draw_star4(draw, 4, 20, r=3, fill=1)
        for k in range(5):
            a = -0.9 + k * 0.45
            draw.line((10, 20, 10 + int(13 * math.cos(a)), 20 + int(13 * math.sin(a))), fill=1)

        for i in range(6):
            sy = 5 + i * 6
            sx = 18 + ((i * 21 + int(t * 95)) % 92)
            draw.line((sx, sy, min(125, sx + 12), sy), fill=1)

        w1 = int(16 + cycle * 116)
        draw.arc((w1 - 22, 3, w1 + 12, 37), start=-72, end=72, fill=0, width=4)
        draw.arc((w1 - 22, 3, w1 + 12, 37), start=-72, end=72, fill=1, width=2)

        c2 = (cycle - 0.28) % 1.0
        w2 = int(14 + c2 * 116)
        draw.arc((w2 - 28, 1, w2 + 16, 39), start=-76, end=76, fill=0, width=5)
        draw.arc((w2 - 26, 2, w2 + 14, 38), start=-76, end=76, fill=1, width=2)
        draw.arc((w2 - 31, 5, w2 + 9, 35), start=-68, end=68, fill=1, width=1)
        for i in range(7):
            y = 5 + i * 5
            tx = max(14, (w2 - 12 - (i * 9) % 28))
            if tx < 122:
                draw.line((tx, y, min(126, tx + 9), y), fill=1)
                if i % 3 == 0 and tx > 20:
                    _draw_diamond(draw, tx - 3, y, r=1, fill=1, outline=1)
        return _pack_crisp_640(img, invert=(0.27 <= cycle <= 0.32))

    if preset_id == "chimera_shadow":
        img = Image.new("1", (128, 40), color=0)
        draw = ImageDraw.Draw(img)
        cx, cy = 64, 17
        rx, ry = 26, 11

        wave1 = [(x, 33 - int(round(3.5 * math.sin(x * 0.10 + t * 4.2)))) for x in range(0, 129, 3)]
        wave2 = [(x, 36 - int(round(2.5 * math.cos(x * 0.14 - t * 5.2)))) for x in range(0, 129, 3)]
        draw.line(wave1, fill=1, width=1)
        draw.line(wave2, fill=1, width=1)

        for ex, flip, phase_e in [(15, 1, 0.0), (112, -1, 1.7)]:
            if math.sin(t * 2.2 + phase_e) > -0.55:
                draw.polygon([(ex - 5 * flip, 12), (ex - 1 * flip, 15), (ex - 4 * flip, 16)], fill=1)
                draw.polygon([(ex + 5 * flip, 13), (ex + 1 * flip, 15), (ex + 4 * flip, 16)], fill=1)

        draw.ellipse((cx - rx - 7, cy - ry - 5, cx + rx + 7, cy + ry + 5), fill=0)
        draw.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=0, outline=1)
        draw.ellipse((cx - rx + 3, cy - ry + 2, cx + rx - 3, cy + ry - 2), fill=0, outline=1)

        for i in range(8):
            ang = t * 1.45 + i * (math.pi / 4.0)
            ix = cx + int(round(5 * math.cos(ang)))
            iy = cy + int(round(3 * math.sin(ang)))
            sx = cx + int(round((rx + 5) * math.cos(ang)))
            sy = cy + int(round((ry + 3) * math.sin(ang)))
            draw.line((ix, iy, sx, sy), fill=1, width=1)
            draw.ellipse((sx - 2, sy - 2, sx + 2, sy + 2), fill=1)
            draw.point((sx, sy), fill=0)

        draw.ellipse((cx - 6, cy - 3, cx + 6, cy + 3), fill=0, outline=1)
        draw.ellipse((cx - 2, cy - 1, cx + 2, cy + 1), fill=1)
        return _pack_crisp_640(img)

    if preset_id == "idle_death_gamble":
        cycle = (t * 0.45) % 1.0
        r1 = 7 if cycle >= 0.25 else (int(t * 16) % 9 + 1)
        r2 = 7 if cycle >= 0.45 else (int(t * 19 + 3) % 9 + 1)
        r3 = 7 if cycle >= 0.65 else (int(t * 23 + 6) % 9 + 1)
        return render_oled_slot_reel(r1, r2, r3, is_jackpot=(cycle >= 0.65), t=t)

    # =========================================================================
    # FRIEREN (4)
    # =========================================================================
    if preset_id == "frieren_zoltraak":
        img = Image.new("1", (128, 40), color=0)
        draw = ImageDraw.Draw(img)
        rcx, rcy = 19, 20

        draw.ellipse((rcx - 17, rcy - 17, rcx + 17, rcy + 17), fill=0, outline=1)
        draw.ellipse((rcx - 14, rcy - 14, rcx + 14, rcy + 14), fill=0, outline=1)
        for k in range(8):
            a = -t * 1.4 + k * (math.pi / 4.0)
            draw.line(
                (rcx + int(14 * math.cos(a)), rcy + int(14 * math.sin(a)),
                 rcx + int(17 * math.cos(a)), rcy + int(17 * math.sin(a))),
                fill=1,
            )
        for tri in (0.0, math.pi):
            pts = [
                (rcx + int(round(13 * math.cos(t * 2.2 + tri + k * 2.0944))),
                 rcy + int(round(13 * math.sin(t * 2.2 + tri + k * 2.0944))))
                for k in range(3)
            ]
            draw.polygon(pts, outline=1)
        _draw_star4(draw, rcx, rcy, r=3, fill=1)

        beam_half = 4 + (1 if math.sin(t * 18.0) > 0.3 else 0)
        draw.line((35, rcy - beam_half - 2, 127, rcy - beam_half - 2), fill=1)
        draw.line((35, rcy + beam_half + 2, 127, rcy + beam_half + 2), fill=1)
        draw.rectangle((36, rcy - beam_half + 1, 127, rcy + beam_half - 1), fill=1)
        for p in range(4):
            px = 38 + int((t * 115 + p * 24) % 86)
            draw.line((px, rcy, min(126, px + 9), rcy), fill=0)

        for i in range(5):
            rx = 40 + int((t * 85 + i * 18) % 86)
            draw.arc((rx - 4, rcy - 14, rx + 4, rcy + 14), start=-80, end=80, fill=1)
            draw.arc((rx - 4, rcy - 14, rx + 4, rcy + 14), start=100, end=260, fill=1)

        for k in range(6):
            sx = 40 + int((t * 100 + k * 21) % 82)
            sy = 3 + (k % 2) * 32 + (k % 3)
            draw.line((sx, sy, sx + 5, sy), fill=1)
        return _pack_crisp_640(img)

    if preset_id == "frieren_barrier":
        img = Image.new("1", (128, 40), color=0)
        draw = ImageDraw.Draw(img)
        hex_centers = [
            (13, 10), (13, 30),
            (29, 20), (29, 0), (29, 40),
            (45, 10), (45, 30),
            (61, 20), (61, 0), (61, 40),
            (77, 10), (77, 30),
        ]
        proj_prog = (t * 1.35) % 1.0
        proj_x = int(126 - proj_prog * 40)
        impact = proj_prog > 0.72
        ripple_r = (t * 58) % 84

        for hx, hy in hex_centers:
            dist_hit = math.hypot(hx - 77, hy - 20)
            active_wave = abs(dist_hit - ripple_r) < 16.0 or (impact and dist_hit < 34.0)
            _draw_hexagon(draw, hx, hy, 10, angle_offset=0.0, fill=0, outline=1)
            if active_wave:
                _draw_hexagon(draw, hx, hy, 6, angle_offset=0.0, fill=0, outline=1)
                if impact and dist_hit < 20.0:
                    _draw_hexagon(draw, hx, hy, 3, angle_offset=0.0, fill=1, outline=1)
                else:
                    draw.point((hx, hy), fill=1)

        if not impact:
            draw.polygon([(proj_x, 20), (proj_x + 7, 17), (proj_x + 7, 23)], fill=1)
            draw.line((proj_x + 7, 20, min(127, proj_x + 22), 20), fill=1, width=2)
            draw.line((proj_x + 10, 16, min(127, proj_x + 18), 16), fill=1)
            draw.line((proj_x + 10, 24, min(127, proj_x + 18), 24), fill=1)
        else:
            for a_i in range(-3, 4):
                ang = a_i * 0.36
                r_s = 12 + (abs(a_i) % 2) * 10
                _draw_knockout_line(
                    draw,
                    [(86, 20), (86 + int(r_s * math.cos(ang)), 20 + int(r_s * 0.75 * math.sin(ang)))],
                    width=1,
                    ko_width=3,
                    fill=1,
                )
            _draw_star4(draw, 86, 20, r=4, fill=1)
        return _pack_crisp_640(img)

    if preset_id == "frieren_flowers":
        img = Image.new("1", (128, 40), color=0)
        draw = ImageDraw.Draw(img)
        _draw_crescent_moon(draw, 112, 10, r=7)
        for idx, (sx, sy) in enumerate([(14, 5), (34, 7), (56, 4), (78, 8), (94, 5)]):
            if math.sin(t * 2.8 + idx * 1.4) > -0.2:
                _draw_star4(draw, sx, sy, r=1 if idx % 2 else 2, fill=1)
            else:
                draw.point((sx, sy), fill=1)

        hill = [(x, 35 + int(round(2.0 * math.sin(x * 0.055)))) for x in range(0, 129, 3)]
        draw.line(hill, fill=1, width=1)
        for gx in range(4, 125, 9):
            gy = 35 + int(round(2.0 * math.sin(gx * 0.055)))
            draw.line((gx, gy, gx + 1, gy - 2), fill=1)

        for i, bx in enumerate((12, 32, 52, 72, 92, 112)):
            sway = int(round(math.sin(t * 2.0 + i * 0.9) * 3.0))
            fx = bx + sway
            fy = 19 + (i % 2) * 4
            gy = 35 + int(round(2.0 * math.sin(bx * 0.055)))
            mx = (bx + fx) // 2
            my = (gy + fy) // 2
            draw.line([(bx, gy), (mx, my), (fx, fy)], fill=1)
            draw.line((mx, my + 2, mx - 3, my), fill=1)
            draw.line((mx, my + 1, mx + 3, my - 1), fill=1)
            draw.ellipse((fx - 6, fy - 6, fx + 6, fy + 6), fill=0)
            for p in range(5):
                pang = t * 0.7 + p * (2.0 * math.pi / 5.0)
                px = fx + int(round(4.0 * math.cos(pang)))
                py = fy + int(round(4.0 * math.sin(pang)))
                draw.ellipse((px - 1, py - 1, px + 1, py + 1), fill=1)
                draw.line((fx, fy, px, py), fill=1)
            draw.point((fx, fy), fill=0)

        for k in range(6):
            px = int((t * 15 + k * 23) % 124) + 2
            py = int((24 - ((t * 7 + k * 6) % 21) + math.sin(t * 2.5 + k) * 2))
            draw.line((px, py, px + 2, py - 1), fill=1)
        return _pack_crisp_640(img)

    if preset_id == "frieren_stealth":
        img = Image.new("1", (128, 40), color=0)
        draw = ImageDraw.Draw(img)
        draw.rectangle((0, 0, 127, 11), fill=1)
        _draw_px_text(draw, 3, 3, "MANA 0.0%", font="4x6", fill=0)
        tag = "[CONCEALED]"
        tag_w = _measure_px(tag, font="4x6")
        _draw_px_text(draw, 125 - tag_w, 3, tag, font="4x6", fill=0)

        for gx in range(8, 124, 12):
            draw.line((gx, 14, gx, 15), fill=1)
            draw.line((gx, 36, gx, 37), fill=1)
        draw.rectangle((0, 0, 127, 39), outline=1)

        blip_x = int((t * 44) % 116) + 6
        pts = []
        for x in range(3, 125, 2):
            d = x - blip_x
            if d == 0:
                y = 17
            elif d == 2:
                y = 34
            elif d == -2:
                y = 29
            elif d == 4:
                y = 23
            else:
                y = 26
            pts.append((x, y))
        draw.line(pts, fill=1, width=1)
        draw.ellipse((blip_x - 2, 24, blip_x + 2, 28), fill=0, outline=1)
        draw.point((blip_x, 26), fill=1)
        for s in range(4):
            sx = int((s * 31 + t * 6) % 118) + 5
            sy = 16 + (s % 2) * 18
            if math.sin(t * 2.5 + s) > 0.2:
                draw.point((sx, sy), fill=1)
        return _pack_crisp_640(img)

    # =========================================================================
    # DEMON SLAYER (4)
    # =========================================================================
    if preset_id == "demon_sun":
        return render_oled_hinokami(t, header="HINOKAMI", kanji_pair=kanji_pair)

    if preset_id == "demon_water":
        img = Image.new("1", (128, 40), color=0)
        draw = ImageDraw.Draw(img)
        cy = 23

        draw.ellipse((104, 3, 116, 15), fill=1)
        draw.ellipse((107, 5, 110, 8), fill=0)
        cloud_x = 96 + int(math.sin(t * 0.9) * 5)
        draw.line((cloud_x, 12, cloud_x + 14, 12), fill=0)
        draw.line((cloud_x - 3, 13, cloud_x + 11, 13), fill=1)

        for row_i, (ry, half_w) in enumerate([(26, 8), (29, 6), (32, 4), (35, 2)]):
            sh = int(round(math.sin(t * 3.5 + row_i * 1.1) * 2))
            draw.line((110 - half_w + sh, ry, 110 + half_w + sh, ry), fill=1)

        draw.line((0, cy, 127, cy), fill=1)
        crest_sway = int(round(math.sin(t * 2.4) * 2))
        draw.arc((-10, cy - 19 + crest_sway, 38, cy + 11 + crest_sway), start=210, end=20, fill=1, width=2)
        draw.arc((-4, cy - 15 + crest_sway, 32, cy + 8 + crest_sway), start=220, end=15, fill=1, width=1)
        draw.arc((2, cy - 11 + crest_sway, 26, cy + 5 + crest_sway), start=235, end=10, fill=1, width=1)
        for fx, fy in [(35, cy - 15 + crest_sway), (39, cy - 11 + crest_sway), (42, cy - 14 + crest_sway), (31, cy - 18 + crest_sway)]:
            draw.rectangle((fx, fy, fx + 1, fy + 1), fill=1)
        ribbon = [
            (36 + x_off, 14 + int(round(math.sin(x_off * 0.14 - t * 3.0) * 3)))
            for x_off in range(0, 56, 3)
        ]
        draw.line(ribbon, fill=1, width=1)
        for sx, sy in [(56, 6), (76, 4), (88, 9)]:
            _draw_star4(draw, sx, sy, r=1, fill=1)

        for dx, phase_off in [(42, 0.0), (80, 0.5)]:
            cycle = (t * 0.62 + phase_off) % 1.0
            if cycle < 0.22:
                dy = int((cycle / 0.22) * (cy - 2))
                draw.line((dx, max(1, dy - 4), dx, dy), fill=1)
                draw.point((dx, dy), fill=1)
            else:
                rp = (cycle - 0.22) / 0.78
                for ring_i in (0.0, 0.38):
                    p = (rp + ring_i) % 1.0
                    rx = int(4 + p * 46)
                    ry = max(2, int(rx * 0.22))
                    if p < 0.85:
                        draw.ellipse((dx - rx, cy + 6 - ry, dx + rx, cy + 6 + ry), outline=1)
        return _pack_crisp_640(img)

    if preset_id == "demon_thunder":
        return render_oled_thunderclap(t, header="GODSPEED", kanji_pair=kanji_pair)

    if preset_id == "demon_beast":
        img = Image.new("1", (128, 40), color=0)
        draw = ImageDraw.Draw(img)
        cycle = (t * 1.05) % 1.0
        jaw = int(round(abs(math.sin(t * 6.5)) * 3))
        draw.polygon([(2, 36), (14, 34 - jaw), (22, 22 - jaw), (11, 28 - jaw), (2, 26)], fill=0, outline=1)
        draw.polygon([(125, 36), (113, 34 - jaw), (105, 22 - jaw), (116, 28 - jaw), (125, 26)], fill=0, outline=1)
        draw.polygon([(2, 3), (12, 5 + jaw), (18, 13 + jaw), (9, 10 + jaw), (2, 11)], fill=0, outline=1)
        draw.polygon([(125, 3), (115, 5 + jaw), (109, 13 + jaw), (118, 10 + jaw), (125, 11)], fill=0, outline=1)

        slash_prog = min(1.0, cycle / 0.45)
        x_end = int(16 + slash_prog * 96)
        y1_end = int(4 + slash_prog * 32)
        y2_end = int(36 - slash_prog * 32)
        _draw_knockout_line(draw, [(16, 4), (x_end, y1_end)], width=2, ko_width=4, fill=1)
        _draw_knockout_line(draw, [(16, 36), (x_end, y2_end)], width=2, ko_width=4, fill=1)
        for step in range(24, max(25, x_end - 4), 10):
            f_step = (step - 16) / 96.0
            yn1 = int(4 + f_step * 32)
            yn2 = int(36 - f_step * 32)
            draw.polygon([(step - 2, yn1 - 1), (step + 3, yn1 + 1), (step + 1, yn1 - 4)], fill=1)
            draw.polygon([(step - 2, yn2 + 1), (step + 3, yn2 - 1), (step + 1, yn2 + 4)], fill=1)
        if slash_prog >= 0.5:
            _draw_star4(draw, 64, 20, r=7, fill=1)
            for k in range(6):
                ang = k * (math.pi / 3.0) + t * 4.5
                r_sp = 8 + int((t * 36 + k * 6) % 16)
                draw.line(
                    (64 + int(6 * math.cos(ang)), 20 + int(4 * math.sin(ang)),
                     64 + int(r_sp * math.cos(ang)), 20 + int(r_sp * 0.65 * math.sin(ang))),
                    fill=1,
                )
        return _pack_crisp_640(img, invert=(0.43 <= cycle <= 0.48))

    # =========================================================================
    # 4TH UNIVERSE: PURE BLOOD ANGELS — IX LEGION (6 BESPOKE ANIMATIONS)
    # =========================================================================

    # 17. BAAL'S RADIANCE (Primarch Sanguinius — Symmetrical Angel Wings + Sacred Blood Drop + Halo)
    if preset_id == "ba_radiance":
        img = Image.new("1", (128, 40), color=0)
        draw = ImageDraw.Draw(img)
        cx, cy = 64, 20
        flap = math.sin(t * 2.2)

        # Symmetrical triple-tier feathered wings fanning out from the Blood Drop
        for side in (-1, 1):
            for tier, (dx1, dy1, dx2, dy2) in enumerate([
                (14, -10, 56, -15),
                (15, -4, 52, -7),
                (14, 2, 46, 2),
                (12, 7, 38, 10),
                (10, 12, 28, 16),
            ]):
                lift = int(round(flap * (3.5 - tier * 0.5)))
                p0 = (cx + side * dx1, max(2, min(37, cy + dy1)))
                p1 = (cx + side * ((dx1 + dx2) // 2), max(2, min(37, cy + (dy1 + dy2) // 2 - 2 + lift)))
                p2 = (cx + side * dx2, max(2, min(37, cy + dy2 + lift)))
                draw.line([p0, p1, p2], fill=1, width=2 if tier < 2 else 1)

        # Halo behind sacred Blood Drop
        draw.ellipse((cx - 14, cy - 14, cx + 14, cy + 14), fill=0)
        draw.ellipse((cx - 12, cy - 12, cx + 12, cy + 12), outline=1)
        # Primarch Halo rays
        for k in range(8):
            ang = t * 0.9 + k * (math.pi / 4.0)
            draw.line(
                (cx + int(12 * math.cos(ang)), cy + int(12 * math.sin(ang)),
                 cx + int(17 * math.cos(ang)), cy + int(17 * math.sin(ang))),
                fill=1,
            )

        # Iconic Blood Drop centerpiece
        draw.polygon([(cx, cy - 9), (cx + 6, cy + 2), (cx, cy + 8), (cx - 6, cy + 2)], fill=1)
        draw.ellipse((cx - 6, cy - 1, cx + 6, cy + 9), fill=1)
        draw.point((cx - 2, cy + 2), fill=0)
        draw.line((cx - 3, cy + 3, cx - 2, cy + 5), fill=0)

        # Drifting celestial golden motes
        for k in range(6):
            ang = t * 1.4 + k * (math.pi / 3.0)
            mx = cx + int(round(52 * math.cos(ang)))
            my = 20 + int(round(14 * math.sin(ang * 1.3)))
            if 2 <= mx <= 125 and 2 <= my <= 37:
                _draw_star4(draw, mx, my, r=1, fill=1)

        return _pack_crisp_640(img)

    # 18. SANGUINARY GUARD (Commander Dante — Death Mask Aureole + Winged Chalice + Sword)
    if preset_id == "ba_sanguinary":
        img = Image.new("1", (128, 40), color=0)
        draw = ImageDraw.Draw(img)
        cx, cy = 64, 20

        # Gleaming Gilded Aureole rays radiating behind Dante's Death Mask
        ray_rot = t * 1.1
        for k in range(16):
            ang = ray_rot + k * (math.pi / 8.0)
            r_in = 16
            r_out = 26 + (5 if k % 2 == 0 else 0)
            draw.line(
                (cx + int(round(r_in * math.cos(ang))), cy + int(round(r_in * 0.72 * math.sin(ang))),
                 cx + int(round(r_out * math.cos(ang))), cy + int(round(r_out * 0.72 * math.sin(ang)))),
                fill=1,
            )

        # Winged Guard Pinions left & right
        for side in (-1, 1):
            for y_off, tip_x in [(-9, 54), (-3, 50), (3, 44), (9, 36)]:
                bx = cx + side * 16
                ex = cx + side * tip_x
                ey = cy + y_off + int(round(math.sin(t * 3.0 + y_off) * 2))
                draw.line([(bx, cy + y_off // 2), (ex, ey)], fill=1, width=1)

        # Stylized Sanguinary Death Mask silhouette & twin blazing eye slits
        draw.ellipse((cx - 12, cy - 13, cx + 12, cy + 13), fill=0, outline=1)
        draw.polygon([(cx - 9, cy - 8), (cx, cy - 14), (cx + 9, cy - 8), (cx + 8, cy + 8), (cx, cy + 13), (cx - 8, cy + 8)], fill=1)
        # Crown spike spikes
        for dx in (-7, -3, 0, 3, 7):
            draw.line((cx + dx, cy - 11, cx + dx, cy - 16 - (2 if dx == 0 else 0)), fill=1)
        # Carved dark mask visor eyes & sculpted cheek ridges
        draw.polygon([(cx - 7, cy - 3), (cx - 2, cy - 1), (cx - 6, cy + 1)], fill=0)
        draw.polygon([(cx + 7, cy - 3), (cx + 2, cy - 1), (cx + 6, cy + 1)], fill=0)
        draw.line((cx, cy + 1, cx, cy + 8), fill=0)
        draw.line((cx - 4, cy + 7, cx + 4, cy + 7), fill=0)

        # Traveling specular shimmer sweep across bezel
        sx = int((t * 72) % 128)
        draw.line((sx, 2, min(127, sx + 8), 2), fill=1)
        draw.line((127 - sx, 37, max(0, 119 - sx), 37), fill=1)
        return _pack_crisp_640(img)

    # 19. THE BLACK RAGE (High Chaplain Lemartes — Death Company Saltire X & Jagged Rage Lightning)
    if preset_id == "ba_black_rage":
        img = Image.new("1", (128, 40), color=0)
        draw = ImageDraw.Draw(img)
        cycle = (t * 1.45) % 1.0
        jitter = int(round(math.sin(t * 36.0) * 2))

        # Violent Death Company Crimson Saltire ("X") spanning corners with knockout outline
        sal1 = [(4, 2 + jitter), (64, 20), (123, 37 - jitter)]
        sal2 = [(4, 37 - jitter), (64, 20), (123, 2 + jitter)]
        _draw_knockout_line(draw, sal1, width=4, ko_width=7, fill=1)
        _draw_knockout_line(draw, sal2, width=4, ko_width=7, fill=1)

        # Fractured jagged lightning radiating off the Saltire
        for i in range(6):
            sx = int((i * 21 + t * 110) % 120) + 4
            sy = 20 + int(round(math.sin(t * 25.0 + i * 1.7) * 14))
            draw.line([(sx - 6, sy), (sx, sy + (4 if i % 2 else -4)), (sx + 6, sy)], fill=1)

        # Central Death Company Skull / Saltire Crosshair seal
        draw.ellipse((55, 11, 73, 29), fill=0, outline=1)
        draw.ellipse((58, 14, 70, 26), fill=1)
        draw.rectangle((60, 18, 62, 20), fill=0)
        draw.rectangle((66, 18, 68, 20), fill=0)
        for tx in (61, 64, 67):
            draw.line((tx, 23, tx, 25), fill=0)

        invert = (cycle < 0.09)
        return _pack_crisp_640(img, invert=invert)

    # 20. THE RED THIRST (IX Legion — Dual Systolic Arterial ECG Pulse + Sacred Blood Chalice)
    if preset_id == "ba_red_thirst":
        img = Image.new("1", (128, 40), color=0)
        draw = ImageDraw.Draw(img)
        cx, cy = 64, 20

        # Twin-beat heartbeat ECG waveform scrolling across full 128px width
        pts = []
        for x in range(0, 128, 2):
            phase = ((x / 128.0) - t * 0.72) % 1.0
            dy = 0.0
            if 0.12 < phase < 0.17:
                dy = -14.0 * math.sin((phase - 0.12) / 0.05 * math.pi)
            elif 0.17 <= phase < 0.21:
                dy = 9.0 * math.sin((phase - 0.17) / 0.04 * math.pi)
            elif 0.27 < phase < 0.32:
                dy = -10.0 * math.sin((phase - 0.27) / 0.05 * math.pi)
            elif 0.32 <= phase < 0.36:
                dy = 6.0 * math.sin((phase - 0.32) / 0.04 * math.pi)
            pts.append((x, int(round(cy + dy))))
        draw.line(pts, fill=1, width=1)

        # Central pulsing Sanguinary Chalice silhouette with black knockout
        pulse_r = 1 if math.sin(t * 9.0) > 0.3 else 0
        draw.ellipse((cx - 14 - pulse_r, cy - 14 - pulse_r, cx + 14 + pulse_r, cy + 14 + pulse_r), fill=0, outline=1)
        # Goblet bowl + stem + base
        draw.polygon([(cx - 8, cy - 8), (cx + 8, cy - 8), (cx + 4, cy + 1), (cx - 4, cy + 1)], fill=1)
        draw.rectangle((cx - 2, cy + 1, cx + 2, cy + 7), fill=1)
        draw.polygon([(cx - 6, cy + 10), (cx + 6, cy + 10), (cx + 3, cy + 7), (cx - 3, cy + 7)], fill=1)
        # Rising blood drop inside cup
        drop_y = cy - 4 - int((t * 8) % 5)
        draw.point((cx, drop_y), fill=0)

        return _pack_crisp_640(img)

    # 21. LORD OF DEATH (Chief Librarian Mephiston — Psychic Warp Hood & Sanguinarian Lightning)
    if preset_id == "ba_mephiston":
        img = Image.new("1", (128, 40), color=0)
        draw = ImageDraw.Draw(img)
        cx, cy = 64, 20

        # Sweeping Sanguinarian Psychic Warp vortex ellipses tilting around center
        for k in range(3):
            rx = 18 + k * 14
            ry = 6 + k * 5
            draw.arc((cx - rx, cy - ry, cx + rx, cy + ry), start=int((t * 140 + k * 65) % 360), end=int((t * 140 + k * 65 + 140) % 360), fill=1)
            draw.arc((cx - rx, cy - ry, cx + rx, cy + ry), start=int((t * 140 + k * 65 + 180) % 360), end=int((t * 140 + k * 65 + 320) % 360), fill=1)

        # Crackling crimson & violet Warp arcs streaming off left & right
        for side in (-1, 1):
            p0 = (cx + side * 12, cy)
            p1 = (cx + side * 28, cy + int(math.sin(t * 21.0 + side) * 9))
            p2 = (cx + side * 44, cy - int(math.cos(t * 24.0 + side) * 8))
            p3 = (cx + side * 62, cy + int(math.sin(t * 17.0) * 6))
            _draw_knockout_line(draw, [p0, p1, p2, p3], width=1, ko_width=3, fill=1)

        # Iconic Psychic Hood arc & Mephiston glowing piercing gaze
        draw.ellipse((cx - 15, cy - 15, cx + 15, cy + 15), fill=0)
        draw.arc((cx - 14, cy - 14, cx + 14, cy + 14), start=175, end=5, fill=1, width=2)
        draw.arc((cx - 11, cy - 11, cx + 11, cy + 11), start=190, end=350, fill=1, width=1)
        # Blazing psychic crimson eyes + center skull fang badge
        draw.polygon([(cx - 8, cy - 1), (cx - 2, cy + 1), (cx - 6, cy + 3)], fill=1)
        draw.polygon([(cx + 8, cy - 1), (cx + 2, cy + 1), (cx + 6, cy + 3)], fill=1)
        _draw_diamond(draw, cx, cy + 8, r=3, fill=1, outline=1)
        draw.point((cx, cy + 8), fill=0)

        return _pack_crisp_640(img)

    # 22. WRATH OF BAAL (Baal Predator — Twin Assault Cannon Tracer Volley + Flamestorm Promethium)
    if preset_id == "ba_wrath":
        img = Image.new("1", (128, 40), color=0)
        draw = ImageDraw.Draw(img)

        # Heavy Predator Turret barrel silhouette anchored left
        draw.polygon([(0, 8), (24, 11), (28, 20), (24, 29), (0, 32)], fill=1)
        draw.rectangle((26, 13, 42, 17), fill=1)
        draw.rectangle((26, 23, 42, 27), fill=1)
        # Gun cooling vents
        draw.line((30, 15, 40, 15), fill=0)
        draw.line((30, 25, 40, 25), fill=0)

        # High-velocity twin-linked Assault Cannon tracer rounds + muzzle flash
        for b in range(5):
            bx = 44 + int((t * 165 + b * 20) % 84)
            by = 15 if (b % 2 == 0) else 25
            draw.line((bx, by, min(127, bx + 11), by), fill=1, width=2)
            draw.line((bx + 2, by - 1, min(127, bx + 9), by - 1), fill=1)

        # Roaring Flamestorm promethium blast arcs sweeping right
        for flame_row in range(3):
            pts = []
            for x in range(44, 128, 4):
                env = (x - 44) / 84.0
                wave = math.sin(x * 0.14 - t * 11.0 + flame_row * 2.1) * (4.0 + env * 11.0)
                pts.append((x, int(round(20 + wave))))
            draw.line(pts, fill=1, width=1)

        # Swirling incendiary sparks
        for e in range(7):
            ex = 48 + int((t * 95 + e * 15) % 78)
            ey = 4 + int((e * 11 + math.sin(t * 9 + e) * 6) % 32)
            _draw_diamond(draw, ex, ey, r=2, fill=0, outline=1)

        return _pack_crisp_640(img, invert=(int(t * 20) % 29 == 0))

    # =========================================================================
    # AI FORGE / CUSTOM TECHNIQUE FALLBACK — ORNATE ROTATING ARCANE MANDALA
    # =========================================================================
    img = Image.new("1", (128, 40), color=0)
    draw = ImageDraw.Draw(img)
    cx, cy = 64, 20
    draw.ellipse((cx - 17, cy - 17, cx + 17, cy + 17), outline=1)
    draw.ellipse((cx - 12, cy - 12, cx + 12, cy + 12), outline=1)
    for tri in (0.0, math.pi / 3.0):
        pts = [
            (cx + int(round(16 * math.cos(t * 2.0 + tri + k * 2.0944))),
             cy + int(round(16 * math.sin(t * 2.0 + tri + k * 2.0944))))
            for k in range(3)
        ]
        draw.polygon(pts, outline=1)
    _draw_star4(draw, cx, cy, r=5, fill=1)
    for k in range(8):
        ang = -t * 1.4 + k * (math.pi / 4.0)
        sx = cx + int(round(46 * math.cos(ang)))
        sy = cy + int(round(15 * math.sin(ang)))
        _draw_diamond(draw, sx, sy, r=2, fill=0, outline=1)
    return _pack_crisp_640(img)
