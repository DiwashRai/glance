"""The way around, dimmer than the work, and the runs that need a look."""

from __future__ import annotations

from functools import partial

from canvas import Canvas, Surface
from desk import Run
from look import BODY, MEDIUM, SMALL, TINY, metrics
from PySide6.QtCore import QRectF

WIDTH = 188
TEXT = 20
LINE = 30
KEYS = {
    "Home": "Ctrl 1",
    "Notes": "Ctrl 2",
    "Runs": "Ctrl 3",
    "Config": "Ctrl ,",
}


class Sidebar(Surface):
    def draw(self, c: Canvas) -> None:
        session, y = self.session, 14.0
        for name in ("Home", "Notes", "Runs"):
            self.item(c, name, y)
            y += LINE
            if name == "Notes" and session.view == "Notes":
                y = self.notes(c, y)
            if name == "Runs":
                y = self.runs(c, y)
        self.item(c, "Config", self.height() - 12 - LINE)

    def area(self, y: float) -> QRectF:
        return QRectF(8, y, self.width() - 14, LINE - 2)

    def item(self, c: Canvas, name: str, y: float) -> None:
        theme, area = c.theme, self.area(y)
        here = self.session.view == name
        over = self.hit(area, partial(self.session.show, name))
        if here or over:
            c.box(area, theme.chosen if here else theme.hover)
        shade = theme.ink if here or over else theme.soft
        c.text(TEXT, area.center().y(), name, shade, BODY, MEDIUM)
        if over:
            c.text(area.right() - 10, area.center().y(), KEYS[name], theme.faint, TINY, align=1)

    def notes(self, c: Canvas, y: float) -> float:
        theme, session = c.theme, self.session
        names = list(session.listed)
        room = max(1, int((self.height() - y - 7 * LINE) // LINE))
        if session.note in names[room:]:
            names.insert(room - 1, names.pop(names.index(session.note)))
        for name in names[:room]:
            area = self.area(y)
            here = name == session.note
            over = self.hit(area, partial(session.open_note, name))
            if over and not here:
                c.box(area, theme.hover)
            shade = theme.ink if here else theme.soft if over else theme.faint
            words = name.removesuffix(".md")
            c.text(TEXT + 14, area.center().y(), words, shade, BODY, room=area.right() - TEXT - 22)
            if here:
                c.box(QRectF(TEXT + 2, area.center().y() - 7, 2, 14), theme.ink, 1)
            y += LINE
        return y + 6

    def runs(self, c: Canvas, y: float) -> float:
        """Only what is going on or has gone wrong. A run that passed has nothing to tell me."""
        theme, session = c.theme, self.session
        shown = [run for run in session.desk.runs if run.failed]
        shown += [run for run in session.desk.runs if not run.ended]
        for run in shown[:6]:
            area = self.area(y)
            middle = area.center().y()
            over = self.hit(area, partial(self.show_run, run))
            if over:
                c.box(area, theme.hover)
            shade = theme.ink if over else theme.soft
            words, right = self.state(run), area.right() - 10
            color = theme.alert if run.failed else theme.now
            left = right - metrics(TINY).horizontalAdvance(words)
            c.text(right, middle, words, color, TINY, align=1)
            c.text(TEXT + 14, middle, run.title, shade, SMALL, room=left - TEXT - 22)
            y += LINE
        return y

    def show_run(self, run: Run) -> None:
        """Failed and running ones come first in Runs, in the order they have here."""
        self.session.show("Runs")
        runs = self.session.desk.runs
        first = [r for r in runs if r.failed] + [r for r in runs if not r.ended]
        self.session.run = next(i for i, r in enumerate(first) if r is run)

    def state(self, run: Run) -> str:
        return "failed" if run.failed else f"{run.share(self.session.desk.moment):.0%}"
