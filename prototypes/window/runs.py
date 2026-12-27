"""What runs without me. Each one says how long it has left, judged by the times before."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import partial

from canvas import Action, Canvas, Surface
from desk import NUMBER, Run, ago
from look import BAR, BODY, GUTTER, HEAD, INSET, MEDIUM, NEXT, SEMI, SMALL
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QWidget
from session import Session

LIST = INSET + GUTTER
TITLE = LIST + 28
TALL, LOG = 36, 20


@dataclass(frozen=True)
class Line:
    label: str
    run: Run | None
    command: tuple[str, float] = ("", 0)


class Runs(Surface):
    def __init__(self, session: Session, parent: QWidget | None = None) -> None:
        super().__init__(session, parent)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.index = 0

    def lines(self) -> list[Line]:
        desk = self.session.desk
        kinds: dict[str, list[Run]] = {
            "Failed": [run for run in desk.runs if run.failed and run.ended],
            "Running": [run for run in desk.runs if not run.ended],
            "Passed": [run for run in desk.runs if run.ended and not run.failed],
        }
        made = [
            Line("" if i else label, run)
            for label, runs in kinds.items()
            for i, run in enumerate(runs)
        ]
        starts = [Line("" if i else "Start", None, c) for i, c in enumerate(desk.commands)]
        return made + starts

    def chosen(self) -> Line | None:
        lines = self.lines()
        for i, line in enumerate(lines):
            if line.run and id(line.run) == self.session.picked:
                self.index, self.session.picked = i, 0
        self.index = max(0, min(self.index, len(lines) - 1))
        return lines[self.index] if lines else None

    def select(self, index: int) -> None:
        self.index = index
        self.session.message = ""
        self.session.changed.emit()

    def begin(self) -> None:
        line, session = self.chosen(), self.session
        if not line:
            return
        if line.run:
            session.message = "The real one opens it in the browser"
            session.changed.emit()
            return
        title, usual = line.command
        self.launch(title, usual, ())

    def launch(self, title: str, usual: float, past: tuple[float, ...]) -> None:
        desk = self.session.desk
        run = Run(title, desk.moment, usual, past=past or (usual,))
        self.session.act(f"Started {title}", lambda: desk.runs.insert(0, run))
        self.index = next(i for i, line in enumerate(self.lines()) if line.run is run)

    def again(self) -> None:
        line = self.chosen()
        if line and line.run and line.run.ended:
            run, desk = line.run, self.session.desk
            self.session.act("", lambda: desk.runs.remove(run))
            self.launch(run.title, run.usual, run.past)

    def clear(self) -> None:
        line = self.chosen()
        if line and line.run and line.run.ended:
            run, desk = line.run, self.session.desk
            self.session.act(f"Cleared {run.title}", lambda: desk.runs.remove(run))

    def offered(self) -> list[Action]:
        line = self.chosen()
        if not line:
            return []
        if not line.run:
            return [Action("↵", "Start", self.begin)]
        watch = [Action("↵", "Open", self.begin)]
        if line.run.ended:
            watch += [Action("R", "Run again", self.again), Action("X", "Clear", self.clear)]
        return watch

    def keyPressEvent(self, event: QKeyEvent) -> None:
        plain: dict[int, Callable[[], None]] = {
            Qt.Key.Key_Down: lambda: self.select(self.index + 1),
            Qt.Key.Key_J: lambda: self.select(self.index + 1),
            Qt.Key.Key_Up: lambda: self.select(self.index - 1),
            Qt.Key.Key_K: lambda: self.select(self.index - 1),
            Qt.Key.Key_Return: self.begin,
            Qt.Key.Key_Enter: self.begin,
            Qt.Key.Key_R: self.again,
            Qt.Key.Key_X: self.clear,
        }
        act = plain.get(event.key())
        if act and not event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            act()
        else:
            event.ignore()

    def draw(self, c: Canvas) -> None:
        self.chosen()
        c.text(INSET, 32, "Runs", c.theme.ink, NEXT, SEMI)
        y, lines = float(HEAD), self.lines()
        for i, line in enumerate(lines):
            y += 18 if line.label and i else 0
            log = line.run.log if line.run and line.run.failed else ()
            tall = TALL + (len(log) * LOG + 10 if log else 0)
            self.draw_line(c, line, QRectF(LIST - 10, y, self.width() - INSET - LIST + 18, tall), i)
            y += tall
        self.draw_actions(c, QRectF(0, self.height() - BAR, self.width(), BAR), self.offered())

    def draw_line(self, c: Canvas, line: Line, area: QRectF, index: int) -> None:
        theme, middle, run = c.theme, area.top() + TALL / 2, line.run
        over = self.hit(area, partial(self.select, index), self.begin)
        if index == self.index or over:
            c.box(area, theme.chosen if index == self.index else theme.hover)
        c.text(INSET, middle, line.label, theme.faint, SMALL)
        right = self.width() - INSET
        if not run:
            title, usual = line.command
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
        x = c.text(TITLE, middle, run.title, shade, BODY, MEDIUM)
        held = self.holds_up(run)
        if held:
            c.text(x + 14, middle, held, theme.faint, BODY, room=right - 280 - x)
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

    def holds_up(self, run: Run) -> str:
        """The task waiting on this, found by the number they share."""
        numbers = set(NUMBER.findall(run.title))
        waiting = [t for t in self.session.desk.open() if t.waits_on]
        task = next(
            (t for t in waiting if numbers & set(NUMBER.findall(t.title + t.waits_on))), None
        )
        return f"holds up “{task.title}”" if task else ""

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
