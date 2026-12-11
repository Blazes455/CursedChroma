"""
Perceptual OKLab Color Space Math & Channel Byte-Order Remapper.

Eliminates muddy desaturated gray midpoints when interpolating between
complementary hues across motherboard ARGB headers, cooler fans,
and SteelSeries 22x6 per-key RGB matrices.
"""

from functools import lru_cache
import math
from typing import Tuple

CHANNEL_ORDERS: Tuple[str, ...] = ("RGB", "GRB", "BRG", "RBG", "GBR", "BGR")

# Precomputed 0..255 sRGB -> linear float LUT for fast inner-loop evaluation
_SRGB_TO_LINEAR_LUT: Tuple[float, ...] = tuple(
    ((i / 255.0) / 12.92)
    if (i / 255.0) <= 0.04045
    else ((((i / 255.0) + 0.055) / 1.055) ** 2.4)
    for i in range(256)
)

_CBRT = getattr(math, "cbrt", lambda x: math.copysign(abs(x) ** (1.0 / 3.0), x))


def remap_rgb(r: int, g: int, b: int, order: str = "RGB") -> Tuple[int, int, int]:
    """Remap logical (R, G, B) tuple to physical hardware channel byte order."""
    rc = max(0, min(255, int(r)))
    gc = max(0, min(255, int(g)))
    bc = max(0, min(255, int(b)))
    channels = {"R": rc, "G": gc, "B": bc}
    norm = str(order or "RGB").upper()
    if norm not in CHANNEL_ORDERS:
        norm = "RGB"
    return (channels[norm[0]], channels[norm[1]], channels[norm[2]])


def srgb_to_linear(v: float) -> float:
    """Convert an sRGB channel value (0..255) to linear light (0..1)."""
    if 0.0 <= v <= 255.0:
        iv = int(v)
        if iv == v:
            return _SRGB_TO_LINEAR_LUT[iv]
    c = max(0.0, min(1.0, v / 255.0))
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def linear_to_srgb(c: float) -> float:
    """Convert a linear light value (0..1) back to sRGB (0..255)."""
    c = max(0.0, min(1.0, c))
    s = 12.92 * c if c <= 0.0031308 else 1.055 * (c ** (1.0 / 2.4)) - 0.055
    return max(0.0, min(255.0, s * 255.0))


@lru_cache(maxsize=2048)
def rgb_to_oklab(r: float, g: float, b: float) -> Tuple[float, float, float]:
    """Convert sRGB (0..255) to perceptual OKLab (L, a, b)."""
    lr = srgb_to_linear(r)
    lg = srgb_to_linear(g)
    lb = srgb_to_linear(b)

    l_val = 0.4122214708 * lr + 0.5363325363 * lg + 0.0514459929 * lb
    m_val = 0.2119034982 * lr + 0.6806995451 * lg + 0.1073969566 * lb
    s_val = 0.0883024619 * lr + 0.2817188376 * lg + 0.6299787005 * lb

    l_ = _CBRT(l_val) if l_val > 0.0 else 0.0
    m_ = _CBRT(m_val) if m_val > 0.0 else 0.0
    s_ = _CBRT(s_val) if s_val > 0.0 else 0.0

    return (
        0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_,
        1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_,
        0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_,
    )


def oklab_to_rgb(L: float, a: float, b: float) -> Tuple[float, float, float]:
    """Convert perceptual OKLab (L, a, b) back to float sRGB (0..255)."""
    l_ = L + 0.3963377774 * a + 0.2158037573 * b
    m_ = L - 0.1055613458 * a - 0.0638541728 * b
    s_ = L - 0.0894841775 * a - 1.2914855480 * b

    l_cub = l_ * l_ * l_
    m_cub = m_ * m_ * m_
    s_cub = s_ * s_ * s_

    lr = +4.0767416621 * l_cub - 3.3077115913 * m_cub + 0.2309699292 * s_cub
    lg = -1.2684380046 * l_cub + 2.6097574011 * m_cub - 0.3413193965 * s_cub
    lb = -0.0041960863 * l_cub - 0.7034186147 * m_cub + 1.7076147010 * s_cub

    return (linear_to_srgb(lr), linear_to_srgb(lg), linear_to_srgb(lb))


def lerp_rgb_oklab(
    c1: Tuple[float, float, float],
    c2: Tuple[float, float, float],
    t: float,
) -> Tuple[float, float, float]:
    """Interpolate smoothly between two RGB colors in perceptual OKLab space."""
    t = max(0.0, min(1.0, t))
    if t <= 0.0:
        return (float(c1[0]), float(c1[1]), float(c1[2]))
    if t >= 1.0:
        return (float(c2[0]), float(c2[1]), float(c2[2]))
    if c1[0] == c2[0] and c1[1] == c2[1] and c1[2] == c2[2]:
        return (float(c1[0]), float(c1[1]), float(c1[2]))
    L1, a1, b1 = rgb_to_oklab(c1[0], c1[1], c1[2])
    L2, a2, b2 = rgb_to_oklab(c2[0], c2[1], c2[2])
    return oklab_to_rgb(
        L1 + (L2 - L1) * t,
        a1 + (a2 - a1) * t,
        b1 + (b2 - b1) * t,
    )


def lerp_rgb_oklab_int(
    c1: Tuple[float, float, float],
    c2: Tuple[float, float, float],
    t: float,
) -> Tuple[int, int, int]:
    """Interpolate in OKLab and return clamped integer (R, G, B) tuple."""
    if t <= 0.001:
        return (
            int(max(0, min(255, round(c1[0])))),
            int(max(0, min(255, round(c1[1])))),
            int(max(0, min(255, round(c1[2])))),
        )
    if t >= 0.999:
        return (
            int(max(0, min(255, round(c2[0])))),
            int(max(0, min(255, round(c2[1])))),
            int(max(0, min(255, round(c2[2])))),
        )
    r, g, b = lerp_rgb_oklab(c1, c2, t)
    return (
        int(max(0, min(255, round(r)))),
        int(max(0, min(255, round(g)))),
        int(max(0, min(255, round(b)))),
    )
