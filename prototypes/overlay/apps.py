"""The pretend apps underneath: a dark editor, a white document, and a busy, colourful web page.

They're pictures, painted once for each size. What matters is that they hold real text, real
contrast and real colour, because that's what an overlay has to stay readable over.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QLinearGradient,
    QPainter,
    QPixmap,
    QPolygonF,
    QRadialGradient,
)

MONO = ("Cascadia Code", "JetBrains Mono", "Consolas")
SANS = ("Segoe UI Variable Text", "Inter", "Segoe UI")
SERIF = ("Georgia", "DejaVu Serif")

WORDS = re.compile(
    r"(?P<comment>#.*)|(?P<string>f?\"[^\"]*\"?)"
    r"|(?P<keyword>\b(?:from|import|class|def|for|in|if|is|or|and|not|raise|return|yield|continue"
    r"|None)\b)|(?P<self>\bself\b)|(?P<number>\b\d[\d.]*\b)|(?P<deco>@\w+)"
    r"|(?P<call>\b[a-z_]\w*(?=\())|(?P<type>\b[A-Z][a-z]\w*|\b(?:str|int|float|list)\b)"
    r"|(?P<constant>\b[A-Z_]{3,}\b)"
)
SHADES = {
    "comment": "#6a9955",
    "string": "#ce9178",
    "keyword": "#c586c0",
    "self": "#569cd6",
    "number": "#b5cea8",
    "deco": "#dcdcaa",
    "call": "#dcdcaa",
    "type": "#4ec9b0",
    "constant": "#4fc1ff",
}


def made(families: tuple[str, ...], size: int, weight: int = 400) -> QFont:
    font = QFont()
    font.setFamilies(families)
    font.setPixelSize(size)
    font.setWeight(QFont.Weight(weight))
    return font


class Brush:
    """A painter with the few calls these pictures need."""

    def __init__(self, painter: QPainter) -> None:
        self.p = painter

    def fill(self, x: float, y: float, w: float, h: float, color: str, radius: float = 0) -> None:
        self.p.setPen(Qt.PenStyle.NoPen)
        self.p.setBrush(QColor(color))
        self.p.drawRoundedRect(QRectF(x, y, w, h), radius, radius)

    def text(self, x: float, y: float, words: str, color: str, font: QFont) -> float:
        """`y` is the baseline. Returns where the words end."""
        self.p.setFont(font)
        self.p.setPen(QColor(color))
        self.p.drawText(QPointF(x, y), words)
        return x + QFontMetricsF(font).horizontalAdvance(words)

    def wrapped(
        self, x: float, y: float, wide: float, words: str, color: str, font: QFont, step: float
    ) -> float:
        """A paragraph. Returns the baseline after its last line."""
        measure, line = QFontMetricsF(font), ""
        for word in words.split():
            if line and measure.horizontalAdvance(f"{line} {word}") > wide:
                self.text(x, y, line, color, font)
                line, y = word, y + step
            else:
                line = f"{line} {word}".strip()
        self.text(x, y, line, color, font)
        return y + step


def window_buttons(b: Brush, right: float, middle: float, color: str) -> None:
    b.p.setPen(QColor(color))
    b.p.setBrush(Qt.BrushStyle.NoBrush)
    b.p.drawLine(QPointF(right - 118, middle), QPointF(right - 108, middle))
    b.p.drawRect(QRectF(right - 73, middle - 5, 10, 10))
    b.p.drawLine(QPointF(right - 28, middle - 5), QPointF(right - 18, middle + 5))
    b.p.drawLine(QPointF(right - 28, middle + 5), QPointF(right - 18, middle - 5))


# The editor

FILES = (
    (0, "v  sign-in", "#cccccc"),
    (1, "v  accounts", "#cccccc"),
    (2, "errors.py", "#cccccc"),
    (2, "sign_in.py", "#ffffff"),
    (2, "store.py", "#e2c08d"),
    (2, "wording.py", "#cccccc"),
    (1, ">  migrations", "#cccccc"),
    (1, "v  tests", "#cccccc"),
    (2, "conftest.py", "#cccccc"),
    (2, "test_backoff.py", "#73c991"),
    (2, "test_login.py", "#e2c08d"),
    (2, "test_store.py", "#cccccc"),
    (1, ".gitignore", "#8c8c8c"),
    (1, "pyproject.toml", "#cccccc"),
    (1, "README.md", "#cccccc"),
    (1, "uv.lock", "#8c8c8c"),
)
TERMINAL = (
    ("$ uv run pytest tests/test_login.py -q", "#cccccc"),
    ("..F.........                                                       [100%]", "#cccccc"),
    ("FAILED tests/test_login.py::test_retry_limit", "#f14c4c"),
    ("AssertionError: expected 3 attempts, got 4", "#cccccc"),
    ("1 failed, 11 passed in 0.84s", "#f14c4c"),
    ("$ ", "#cccccc"),
)

FIRST = 20  # the editor is scrolled to here


def editor(b: Brush, w: float, h: float) -> None:
    small, code = made(SANS, 12), made(MONO, 14)
    b.fill(0, 0, w, h, "#1f1f1f")
    b.fill(0, 0, w, 35, "#181818")
    x = 44.0
    for name in ("File", "Edit", "Selection", "View", "Go", "Run"):
        x = b.text(x, 22, name, "#cccccc", small) + 16
    b.fill(12, 11, 14, 14, "#2489ca", 3)
    b.fill(w / 2 - 190, 6, 380, 23, "#242424", 5)
    b.text(w / 2 - 22, 22, "sign-in", "#9d9d9d", small)
    window_buttons(b, w, 17, "#cccccc")
    b.fill(0, 35, 48, h, "#181818")
    for i in range(5):
        b.fill(14, 51 + i * 46, 20, 20, "#d7d7d7" if i == 0 else "#454545", 4)
    b.fill(0, 47, 2, 30, "#0078d4")
    b.fill(48, 35, 232, h, "#181818")
    b.text(68, 58, "EXPLORER", "#9d9d9d", made(SANS, 11))
    for i, (depth, name, color) in enumerate(FILES):
        y = 74 + i * 24
        if name == "sign_in.py":
            b.fill(48, y, 232, 24, "#37373d")
        b.text(64 + depth * 14, y + 17, name, color, made(SANS, 13))
    b.fill(280, 35, w, 36, "#181818")
    x = 280.0
    for name in ("sign_in.py", "test_login.py", "store.py"):
        here = name == "sign_in.py"
        b.fill(x, 35, 142, 36, "#1f1f1f" if here else "#181818")
        b.fill(x, 35, 142, 1, "#0078d4" if here else "#181818")
        b.text(x + 18, 58, name, "#ffffff" if here else "#9d9d9d", made(SANS, 13))
        x += 143
    b.text(298, 88, "accounts  ›  sign_in.py  ›  SignIn  ›  run", "#9d9d9d", small)
    floor = h - 22 - 176
    lines = (Path(__file__).parent / "samples" / "sign_in.txt").read_text("utf-8").split("\n")
    b.p.save()
    b.p.setClipRect(QRectF(280, 96, w, floor - 96))
    for i, line in enumerate(lines[FIRST:], FIRST):
        y = 114 + (i - FIRST) * 20
        if i == 37:
            b.fill(330, y - 15, w, 20, "#282828")
        number = str(i + 1)
        wide = QFontMetricsF(code).horizontalAdvance(number)
        b.text(318 - wide, y, number, "#cccccc" if i == 37 else "#6e7681", code)
        code_line(b, 346, y, line, code)
    b.p.restore()
    minimap(b, w - 92, 100, lines)
    b.fill(280, floor, w, 1, "#2b2b2b")
    x = 300.0
    for name in ("PROBLEMS", "OUTPUT", "TERMINAL", "PORTS"):
        here = name == "TERMINAL"
        end = b.text(x, floor + 24, name, "#e7e7e7" if here else "#9d9d9d", made(SANS, 11))
        if here:
            b.fill(x, floor + 31, end - x, 1, "#0078d4")
        x = end + 24
    for i, (words, color) in enumerate(TERMINAL):
        b.text(300, floor + 56 + i * 20, words, color, made(MONO, 13))
    b.fill(0, h - 22, w, 22, "#181818")
    b.fill(0, h - 22, 40, 22, "#0078d4")
    b.text(52, h - 7, "login-rework*   0 errors   1 warning", "#cccccc", small)
    b.text(w - 300, h - 7, "Ln 38, Col 21    Spaces: 4    UTF-8    Python 3.12", "#cccccc", small)


def code_line(b: Brush, x: float, y: float, line: str, font: QFont) -> None:
    """Coloured by a few patterns. A docstring's lines have no quote of their own to go by, but
    the sample keeps each on one line."""
    measure, at = QFontMetricsF(font), 0
    spots = [(0, len(line), "string")] if line.strip().startswith('"""') else None
    if spots is None:
        spots = [(m.start(), m.end(), m.lastgroup or "") for m in WORDS.finditer(line)]
    for start, end, kind in spots:
        b.text(x + measure.horizontalAdvance(line[:at]), y, line[at:start], "#d4d4d4", font)
        b.text(x + measure.horizontalAdvance(line[:start]), y, line[start:end], SHADES[kind], font)
        at = end
    b.text(x + measure.horizontalAdvance(line[:at]), y, line[at:], "#d4d4d4", font)


def minimap(b: Brush, x: float, y: float, lines: list[str]) -> None:
    for i, line in enumerate(lines):
        for word in re.finditer(r"\S+", line):
            shade = "#5b7a52" if line.strip().startswith(("#", '"""')) else "#5f6672"
            b.fill(x + word.start() * 1.1, y + i * 3, len(word[0]) * 1.1, 1.6, shade)


# The browser, around both pages


def browser(b: Brush, w: float, tabs: tuple[str, ...], address: str) -> float:
    """Returns where the page starts."""
    small = made(SANS, 12)
    b.fill(0, 0, w, 42, "#dfe3e8")
    x = 12.0
    for i, name in enumerate(tabs):
        b.fill(x, 8, 218, 40, "#ffffff" if i == 0 else "#dfe3e8", 8)
        b.fill(x + 14, 19, 14, 14, ("#0b6bcb", "#e8590c", "#2b8a3e")[i % 3], 3)
        b.text(x + 36, 30, name, "#1f2328" if i == 0 else "#57606a", small)
        x += 224
    window_buttons(b, w, 20, "#1f2328")
    b.fill(0, 42, w, 44, "#ffffff")
    for i, mark in enumerate(("←", "→", "↻")):
        b.text(20 + i * 34, 69, mark, "#57606a", made(SANS, 16))
    b.fill(122, 49, w - 220, 30, "#eef1f4", 15)
    b.text(142, 68, address, "#1f2328", made(SANS, 13))
    b.fill(0, 85, w, 1, "#d0d7de")
    return 86


# The white document

PAGE = (
    (
        "Why the limit exists",
        "A sign-in that keeps trying after the server has said no does two kinds of harm. It "
        "hides the real problem from the person in front of the screen, who sees a spinner "
        "instead of an answer, and it adds load at exactly the moment the service can least take "
        "it. Three attempts is enough to ride out a dropped connection and few enough that "
        "somebody who has mistyped their password finds out within two seconds.",
    ),
    (
        "What happens to sessions that are already open",
        "Nothing changes for them on the day of the release. A session that was issued by the "
        "old flow keeps working until it expires, which is at most fourteen days, and is then "
        "replaced by one from the new flow without the user being asked to sign in again. We "
        "looked at ending every session on release day and decided against it: support would see "
        "four thousand password resets in one morning for no gain in safety.",
    ),
    (
        "Wording",
        "The message names what to do next before it says what went wrong. It does not mention "
        "attempts, limits or codes. Legal has asked to read the final text, and a translation "
        "takes three working days once the English is agreed.",
    ),
    (
        "Rollout",
        "The change ships behind a flag that is off by default. It goes to staging first, then to "
        "one customer in twenty for two days, then to everyone. Each step needs the error rate to "
        "stay under one in a thousand sign-ins for a full working day before the next one starts.",
    ),
)
NAV = (
    "Overview",
    "Sign-in",
    "    Password",
    "    Retry limit",
    "    Single sign-on",
    "Sessions",
    "    Expiry",
    "    Devices",
    "Audit trail",
    "Errors",
    "Changelog",
)


def document(b: Brush, w: float, h: float) -> None:
    b.fill(0, 0, w, h, "#ffffff")
    top = browser(
        b, w, ("Retry limit | Handbook", "Pull request 415", "Calendar"), "handbook.example/limits"
    )
    left = max(40.0, w / 2 - 600)
    for i, name in enumerate(NAV):
        here = "Retry" in name
        if here:
            b.fill(left - 12, top + 30 + i * 30, 200, 28, "#e7f1fb", 6)
        color = "#0b6bcb" if here else "#424a53"
        b.text(
            left + (18 if name[0] == " " else 0),
            top + 49 + i * 30,
            name.strip(),
            color,
            made(SANS, 14, 600 if here else 400),
        )
    b.fill(left + 212, top, 1, h, "#e6e9ec")
    x, y, wide = left + 260, top + 62.0, min(760.0, w - left - 320)
    b.text(x, y, "Retry limit for sign-in", "#111418", made(SANS, 34, 700))
    y += 30
    b.text(x, y, "Last changed by Priya on 4 January. 6 min read.", "#57606a", made(SANS, 14))
    y += 44
    for heading, words in PAGE:
        b.text(x, y, heading, "#111418", made(SANS, 21, 650))
        y = b.wrapped(x, y + 30, wide, words, "#24292f", made(SANS, 16), 26) + 16


# The busy page


def photo(b: Brush, area: QRectF, sky: tuple[str, str, str], hills: tuple[str, ...]) -> None:
    """Something with the tones of a photograph: a sky, a sun, and hills going back."""
    b.p.save()
    b.p.setClipRect(area)
    air = QLinearGradient(area.topLeft(), area.bottomLeft())
    for at, color in zip((0.0, 0.5, 1.0), sky, strict=True):
        air.setColorAt(at, QColor(color))
    b.p.fillRect(area, air)
    sun = QPointF(area.left() + area.width() * 0.68, area.top() + area.height() * 0.42)
    glow = QRadialGradient(sun, area.height() * 0.5)
    for at, color in ((0, "#fff6d8"), (0.16, "#ffedb0"), (0.2, "#90ffd27a"), (1, "#00ffd27a")):
        glow.setColorAt(at, QColor(color))
    b.p.fillRect(area, glow)
    for i, color in enumerate(hills):
        base, tall = area.top() + area.height() * (0.5 + 0.15 * i), area.height() * 0.16
        line = [QPointF(area.left(), area.bottom())]
        for step in range(13):
            lift = ((step * 7 + i * 5) % 11) / 11
            line.append(QPointF(area.left() + area.width() * step / 12, base - tall * lift))
        line.append(area.bottomRight())
        b.p.setPen(Qt.PenStyle.NoPen)
        b.p.setBrush(QColor(color))
        b.p.drawPolygon(QPolygonF(line))
    b.p.restore()


DUSK = (("#2b2d6e", "#e2557b", "#ffb46b"), ("#8d3f72", "#55305f", "#241a3a"))
NOON = (("#3aa0e8", "#a5dcf7", "#f3fbff"), ("#79b374", "#3f8f57", "#1f5f3f"))
SAND = (("#f0a04b", "#f8d06b", "#fff0c2"), ("#d9793d", "#a94b2c", "#5e2a22"))
MIST = (("#a9c7c9", "#dfe9e4", "#ffffff"), ("#86a8a2", "#4e7c7a", "#234a52"))
CARDS = (
    (MIST, "WALKS", "Six hours above the tree line, and a hut with one good stove"),
    (SAND, "FOOD", "The bakery that only opens when the wind drops"),
    (NOON, "RAIL", "By night train to the lakes, for less than the flight"),
    (DUSK, "CITIES", "A harbour town that keeps its best cafés underground"),
)


def busy(b: Brush, w: float, h: float) -> None:
    b.fill(0, 0, w, h, "#ffffff")
    top = browser(b, w, ("Far & Near: weekend", "Night trains", "Weather"), "farandnear.example")
    b.fill(0, top, w, 40, "#d6263c")
    b.text(40, top + 27, "FAR & NEAR", "#ffffff", made(SANS, 19, 800))
    x = 220.0
    for name in ("Weekends", "Walks", "Food", "Rail", "Cities", "Shop"):
        x = b.text(x, top + 26, name, "#ffffff", made(SANS, 14, 600)) + 28
    b.fill(w - 170, top + 7, 130, 26, "#ffd43b", 13)
    b.text(w - 146, top + 25, "Join for £3", "#1f2328", made(SANS, 13, 700))
    y, side = top + 40, 372.0
    hero = QRectF(0, y, w - side, 420)
    photo(b, hero, *DUSK)
    b.text(44, y + 300, "The last light", "#ffffff", made(SERIF, 52, 700))
    b.text(44, y + 356, "on the west coast", "#ffffff", made(SERIF, 52, 700))
    b.text(46, y + 392, "Photographs by our readers, from 2,140 sent in", "#ffffff", made(SANS, 16))
    b.fill(w - side, y, side, 420, "#fff3bf")
    b.text(w - side + 28, y + 42, "MOST READ", "#d6263c", made(SANS, 14, 800))
    spot = y + 84
    for i, words in enumerate(
        (
            "Nine islands you can reach before lunch",
            "What the ferry crews eat",
            "A tent for the price of a good dinner",
            "How to read a storm from the beach",
            "The ticket that covers four countries",
        )
    ):
        b.text(w - side + 28, spot + 6, str(i + 1), "#d6263c", made(SERIF, 30, 700))
        spot = b.wrapped(w - side + 64, spot, side - 96, words, "#1f2328", made(SANS, 16, 600), 22)
        spot += 22
    y += 420
    each = (w - 40 * 2 - 24 * 3) / 4
    for i, ((sky, hills), kind, words) in enumerate(CARDS):
        x = 40 + i * (each + 24)
        photo(b, QRectF(x, y + 28, each, 190), sky, hills)
        b.text(x, y + 246, kind, "#d6263c", made(SANS, 12, 800))
        b.wrapped(x, y + 272, each, words, "#111418", made(SANS, 18, 700), 24)
    b.fill(0, y + 340, w, h, "#12355b")
    b.text(40, y + 400, "Get the Friday letter", "#ffffff", made(SERIF, 32, 700))


APPS: dict[str, Callable[[Brush, float, float], None]] = {
    "editor": editor,
    "document": document,
    "busy page": busy,
}


def picture(name: str, size: QSize, scale: float) -> QPixmap:
    sheet = QPixmap(size * scale)
    sheet.setDevicePixelRatio(scale)
    painter = QPainter(sheet)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    APPS[name](Brush(painter), size.width(), size.height())
    painter.end()
    return sheet
