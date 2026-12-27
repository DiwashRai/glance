"""The visual rules: colours, type and spacing. Nothing else in the prototype picks its own.

Every grey is a step in OKLCH lightness away from one base, so the order of importance survives a
change of theme. Two hues exist. `now` marks what is happening at this moment. `alert` marks what
won't get better until I act. If neither is true, the screen is grey.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import cache

from PySide6.QtGui import QColor, QFont, QFontMetricsF

TEXT = ("Segoe UI Variable Text", "Inter", "Segoe UI")
DISPLAY = ("Segoe UI Variable Display", "Inter Display", "Inter", "Segoe UI")
MONO = ("Cascadia Mono", "JetBrains Mono", "Consolas")

REGULAR, MEDIUM, SEMI = QFont.Weight.Normal, QFont.Weight.Medium, QFont.Weight.DemiBold

# The type scale. One size per rank, never two ranks in one size.
NOW, NEXT, BODY, SMALL, TINY = 19, 15, 13, 12, 11

# Spacing. Everything sits on a 4 px step.
INSET = 24  # a panel's edge to its text
GUTTER = 80  # the column that names each group of runs
ROW = 32
BAR = 80  # the command line along the bottom, and its answer
HEAD = 64  # the strip along the top


def oklch(lightness: float, chroma: float, hue: float) -> QColor:
    a, b = chroma * math.cos(math.radians(hue)), chroma * math.sin(math.radians(hue))
    long = (lightness + 0.3963377774 * a + 0.2158037573 * b) ** 3
    medium = (lightness - 0.1055613458 * a - 0.0638541728 * b) ** 3
    short = (lightness - 0.0894841775 * a - 1.2914855480 * b) ** 3
    linear = (
        4.0767416621 * long - 3.3077115913 * medium + 0.2309699292 * short,
        -1.2684380046 * long + 2.6097574011 * medium - 0.3413193965 * short,
        -0.0041960863 * long - 0.7034186147 * medium + 1.7076147010 * short,
    )
    lit = [min(1.0, max(0.0, c)) for c in linear]
    return QColor.fromRgbF(
        *(12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055 for c in lit)
    )


@dataclass(frozen=True)
class Theme:
    side: QColor  # behind everything, and the sidebar
    page: QColor  # the panel I work in
    band: QColor  # today's column
    hover: QColor
    chosen: QColor  # the selected row
    chip: QColor  # a deadline
    line: QColor  # a divider: felt, not seen
    rim: QColor  # around a key cap or a field
    edge: QColor  # an empty shape
    ink: QColor  # what I came to read
    text: QColor  # the other rows
    soft: QColor
    faint: QColor
    now: QColor
    alert: QColor


def theme(base: tuple[float, float, float], now: QColor, alert: QColor) -> Theme:
    lightness, chroma, hue = base
    dark = lightness < 0.5
    away = 1 if dark else -1

    def step(distance: float) -> QColor:
        return oklch(lightness + away * distance, chroma, hue)

    return Theme(
        side=oklch(lightness - (0.032 if dark else 0.03), chroma, hue),
        page=step(0),
        band=step(0.022 if dark else 0.018),
        hover=step(0.03 if dark else 0.025),
        chosen=step(0.065 if dark else 0.055),
        chip=step(0.14 if dark else 0.1),
        line=step(0.06),
        rim=step(0.12 if dark else 0.14),
        edge=step(0.3),
        ink=step(0.76 if dark else 0.8),
        text=step(0.67 if dark else 0.68),
        soft=step(0.57 if dark else 0.58),
        faint=step(0.44 if dark else 0.47),
        now=now,
        alert=alert,
    )


DARK = theme((0.225, 0.004, 75), oklch(0.75, 0.125, 238), oklch(0.77, 0.15, 58))
LIGHT = theme((0.99, 0.002, 90), oklch(0.53, 0.17, 252), oklch(0.55, 0.16, 45))


@cache
def font(size: int, weight: QFont.Weight = REGULAR, mono: bool = False) -> QFont:
    made = QFont()
    made.setFamilies(MONO if mono else DISPLAY if size >= NOW else TEXT)
    made.setPixelSize(size)
    made.setWeight(weight)
    if not mono:
        made.setFeature(QFont.Tag("tnum"), 1)  # digits stay put as the clock counts
    return made


@cache
def metrics(size: int, weight: QFont.Weight = REGULAR, mono: bool = False) -> QFontMetricsF:
    return QFontMetricsF(font(size, weight, mono))
