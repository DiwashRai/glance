"""The few things worth changing, and how "next" is worked out, in words."""

from __future__ import annotations

from functools import partial

from canvas import Act, Canvas, Surface
from look import BODY, INSET, LIGHT, MEDIUM, NEXT, SEMI, SMALL, metrics
from PySide6.QtCore import QRectF

RULES = (
    "The one you put next yourself",
    "What you left today for something else",
    "Late, then due today",
    "What was waiting and no longer is",
    "The nearest deadline",
    "The rest, last touched first",
)
VALUE = 200


class Settings(Surface):
    def draw(self, c: Canvas) -> None:
        theme, session = c.theme, self.session
        c.text(INSET, 32, "Settings", theme.ink, NEXT, SEMI)
        y = 84.0
        light = session.theme is LIGHT
        self.name(c, "Theme", y)
        x = self.choice(c, "Dark", not light, y, VALUE, session.toggle_theme if light else None)
        self.choice(c, "Light", light, y, x + 4, None if light else session.toggle_theme)
        y += 40
        self.name(c, "Timer", y)
        x = float(VALUE)
        for minutes in (10, 15, 25, 45):
            on = session.desk.timer_minutes == minutes
            x = self.choice(c, f"{minutes} min", on, y, x, partial(self.set_timer, minutes)) + 4
        y += 40
        for name, words in (
            ("Tasks", "Todoist, not connected in this prototype"),
            ("Meetings", "Made up in this prototype"),
            ("Notes folder", str(session.notes)),
            ("Opens with", "Ctrl Space, or a click on the task in the taskbar"),
            (
                "Keys everywhere",
                "Ctrl 1 to 4 views    P plan    T timer    Ctrl N note    Ctrl Z undo",
            ),
        ):
            self.name(c, name, y)
            c.text(VALUE, y, words, theme.ink, BODY, room=self.width() - VALUE - INSET)
            y += 40
        y += 12
        c.rule(INSET, self.width() - INSET, y)
        y += 36
        self.name(c, "What comes next", y)
        for i, rule in enumerate(RULES):
            c.text(VALUE, y, str(i + 1), theme.faint, BODY)
            c.text(VALUE + 20, y, rule, theme.ink, BODY)
            y += 28
        words = "The first rule that fits decides. The reason is always shown beside the task."
        c.text(VALUE, y + 8, words, theme.faint, SMALL)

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
