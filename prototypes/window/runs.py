"""What runs without me. Each one says how long it has left, judged by the times before."""

from __future__ import annotations

from dataclasses import dataclass
from functools import partial

from canvas import Canvas, Surface
from desk import Run, ago
from look import BODY, GUTTER, HEAD, INSET, MEDIUM, NEXT, SEMI, SMALL
from PySide6.QtCore import QRectF

LIST = INSET + GUTTER
TITLE = LIST + 28
TALL, LOG = 36, 20


@dataclass(frozen=True)
class Row:
    label: str
    run: Run | None
    command: tuple[str, float] = ("", 0)


class Runs(Surface):
    def rows(self) -> list[Row]:
        desk = self.session.desk
        kinds: dict[str, list[Run]] = {
            "Failed": [run for run in desk.runs if run.failed and run.ended],
            "Running": [run for run in desk.runs if not run.ended],
            "Passed": [run for run in desk.runs if run.ended and not run.failed],
        }
        made = [
            Row("" if i else label, run)
            for label, runs in kinds.items()
            for i, run in enumerate(runs)
        ]
        starts = [Row("" if i else "Start", None, c) for i, c in enumerate(desk.commands)]
        return made + starts

    def select(self, index: int) -> None:
        self.session.run = max(0, min(index, len(self.rows()) - 1))
        self.session.message = ""
        self.session.changed.emit()

    def arrow(self, by: int) -> None:
        self.select(self.session.run + by) if by else self.begin()

    def begin(self) -> None:
        session, rows = self.session, self.rows()
        if not rows:
            return
        title = rows[session.run].command[0]
        if title:
            session.type(title)
            session.enter()
        else:
            session.message = "The real one opens it in the browser"
            session.changed.emit()

    def draw(self, c: Canvas) -> None:
        c.text(INSET, 32, "Runs", c.theme.ink, NEXT, SEMI)
        y = float(HEAD)
        for i, row in enumerate(self.rows()):
            y += 18 if row.label and i else 0
            log = row.run.log if row.run and row.run.failed else ()
            tall = TALL + (len(log) * LOG + 10 if log else 0)
            self.draw_row(c, row, QRectF(LIST - 10, y, self.width() - INSET - LIST + 18, tall), i)
            y += tall

    def draw_row(self, c: Canvas, row: Row, area: QRectF, index: int) -> None:
        theme, middle, run = c.theme, area.top() + TALL / 2, row.run
        over = self.hit(area, partial(self.select, index), self.begin)
        if index == self.session.run or over:
            c.box(area, theme.chosen if index == self.session.run else theme.hover)
        c.text(INSET, middle, row.label, theme.faint, SMALL)
        right = self.width() - INSET
        if not run:
            title, usual = row.command
            c.ring(LIST + 7, middle, 0, theme.edge)
            c.text(TITLE, middle, title, theme.text, BODY)
            c.text(right, middle, f"about {length(usual)}", theme.faint, BODY, align=1)
            return
        moment = self.session.desk.moment
        if run.failed:
            c.cross(LIST + 7, middle, theme.alert, theme.page)
        elif run.ended:
            c.tick(LIST + 7, middle, theme.chip, theme.soft)
        else:
            c.ring(LIST + 7, middle, run.share(moment), theme.now)
        shade = theme.soft if run.ended and not run.failed else theme.ink
        c.text(TITLE, middle, run.title, shade, BODY, MEDIUM, room=right - 280 - TITLE)
        if run.ended:
            words = f"{ago(moment - run.ended)}, took {length(run.ended - run.began)}"
        else:
            left = max(0, run.began + run.usual - moment)
            words = f"about {length(left)} left"
        c.text(right, middle, words, theme.soft if run.ended else theme.now, BODY, align=1)
        self.draw_past(c, run, right - 200, middle)
        for i, text in enumerate(run.log if run.failed else ()):
            shade = theme.soft if i else theme.ink
            y = area.top() + TALL + 6 + i * LOG
            c.text(TITLE, y, text, shade, SMALL, room=right - TITLE, mono=True)

    def draw_past(self, c: Canvas, run: Run, right: float, middle: float) -> None:
        """The last runs, as tall as they were long. Orange ones failed."""
        most = max((abs(seconds) for seconds in run.past), default=1)
        x = right - len(run.past) * 6
        for seconds in run.past:
            tall = max(3.0, 16 * abs(seconds) / most)
            shade = c.theme.alert if seconds < 0 else c.theme.edge
            c.p.fillRect(QRectF(x, middle + 8 - tall, 4, tall), shade)
            x += 6


def length(seconds: float) -> str:
    return f"{seconds:.0f}s" if seconds < 60 else f"{round(seconds / 60)} min"
