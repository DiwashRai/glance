"""The colours, made from a few numbers per theme, as Linear does it.

Each theme is a base grey, how far text stands off it, and two signals. OKLCH is used because equal
steps in its lightness look equal, so every grey keeps its place in the order in every theme.

The rule for colour: grey for everything, `now` only for what is happening now, `alert` only for
what needs me: it has waited too long, or it failed. With nothing like that there is no `alert` on the screen at all.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from PySide6.QtGui import QColor, QFont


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
    name: str
    page: QColor  # a panel
    hover: QColor  # the row under the pointer
    line: QColor  # a divider: felt, not seen
    edge: QColor  # a shape that is empty
    ink: QColor  # what I'm doing, and what I can act on
    soft: QColor  # the rest of the text
    faint: QColor  # headings and notes
    now: QColor
    alert: QColor


def theme(name: str, base: tuple[float, float, float], now: QColor, alert: QColor) -> Theme:
    """`base` is the panel's lightness, chroma and hue. Everything else steps away from it."""
    lightness, chroma, hue = base
    away = 1 if lightness < 0.5 else -1

    def step(distance: float) -> QColor:
        return oklch(lightness + away * distance, chroma, hue)

    dark = away == 1
    return Theme(
        name,
        page=step(0),
        hover=step(0.045 if dark else 0.035),
        line=step(0.075),
        edge=step(0.23),
        ink=step(0.77 if dark else 0.78),
        soft=step(0.57 if dark else 0.52),
        faint=step(0.43 if dark else 0.44),
        now=now,
        alert=alert,
    )


THEMES = (
    theme("Graphite", (0.195, 0.004, 80), oklch(0.77, 0.12, 235), oklch(0.77, 0.16, 58)),
    theme("Mono", (0.165, 0.0, 0), oklch(0.97, 0.0, 0), oklch(0.77, 0.16, 58)),
    theme("Paper", (0.985, 0.003, 90), oklch(0.52, 0.17, 255), oklch(0.56, 0.17, 45)),
)


def font(size: int, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    made = QFont()
    made.setFamilies(["Inter", "Segoe UI Variable Text", "Segoe UI"])
    made.setPixelSize(size)
    made.setWeight(weight)
    made.setFeature(QFont.Tag("tnum"), 1)  # digits don't shift as the clock counts
    return made
