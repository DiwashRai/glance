"""The few things worth changing, with the mouse, and every word the command line knows."""

from __future__ import annotations

from functools import partial

from canvas import Act, Canvas, Surface
from commands import HELP, Group
from look import BODY, INSET, LIGHT, MEDIUM, NEXT, SEMI, SMALL, metrics
from PySide6.QtCore import QRectF

VALUE = 160
EXAMPLE = 188  # the examples' column, before what they do


class Config(Surface):
    def draw(self, c: Canvas) -> None:
        theme, session = c.theme, self.session
        c.text(INSET, 32, "Config", theme.ink, NEXT, SEMI)
        y, light = 76.0, session.theme is LIGHT
        self.name(c, "Theme", y)
        x = self.choice(c, "Dark", not light, y, VALUE, session.toggle_theme if light else None)
        self.choice(c, "Light", light, y, x + 4, None if light else session.toggle_theme)
        y += 34
        self.name(c, "Timer length", y)
        x = float(VALUE)
        for minutes in (10, 15, 25, 45):
            on = session.desk.timer_minutes == minutes
            x = self.choice(c, f"{minutes} min", on, y, x, partial(self.set_timer, minutes)) + 4
        for name, words in (
            ("Notes folder", str(session.notes)),
            ("Tasks", "Todoist, not connected in this prototype"),
        ):
            y += 34
            self.name(c, name, y)
            c.text(VALUE, y, words, theme.ink, BODY, room=self.width() - VALUE - INSET)
        y += 34
        c.rule(INSET, self.width() - INSET, y)
        y += 32
        c.text(INSET, y, "What you can type", theme.ink, BODY, SEMI)
        half = (self.width() - 2 * INSET + 24) / 2
        for column, groups in enumerate((HELP[:1] + HELP[2:3], HELP[1:2] + HELP[3:])):
            self.words(c, INSET + column * half, y + 34, half - 24, groups)

    def words(
        self, c: Canvas, left: float, y: float, wide: float, groups: tuple[Group, ...]
    ) -> None:
        for name, examples in groups:
            c.text(left, y, name, c.theme.faint, SMALL)
            y += 26
            for example, does in examples:
                c.text(left, y, example, c.theme.ink, BODY)
                c.text(left + EXAMPLE, y, does, c.theme.soft, SMALL, room=wide - EXAMPLE)
                y += 25
            y += 14

    def name(self, c: Canvas, words: str, y: float) -> None:
        c.text(INSET, y, words, c.theme.soft, BODY)

    def choice(self, c: Canvas, words: str, on: bool, y: float, x: float, act: Act | None) -> float:
        """One of a few. The box lines up on its text, so the first one sits on the column."""
        wide = metrics(BODY, MEDIUM).horizontalAdvance(words) + 20
        area = QRectF(x - 10, y - 14, wide, 28)
        over = act is not None and self.hit(area, act)
        if on or over:
            c.box(area, c.theme.chosen if on else c.theme.hover)
        shade = c.theme.ink if on or over else c.theme.soft
        c.text(x, y, words, shade, BODY, MEDIUM)
        return x + wide

    def set_timer(self, minutes: int) -> None:
        self.session.desk.timer_minutes = minutes
        self.session.changed.emit()
