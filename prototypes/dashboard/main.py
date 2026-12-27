"""The Ctrl+Space dashboard in ten arrangements, to click through. A throwaway: nothing
in `app` uses it.

    uv run prototypes/dashboard/main.py

It opens a pretend desktop, so it runs beside the real glance. The tasks are made up, and the notes
are samples in your temp folder. The keys are listed on the pretend taskbar.

`--shots <folder>` saves a picture of each and quits. To change an arrangement, or add one, edit
`VARIATIONS`.
"""

from __future__ import annotations

import shutil
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from pathlib import Path

from desk import (
    COMMANDS,
    DAYS,
    NOW,
    STALE,
    TODAY,
    DayGoal,
    Desk,
    Goal,
    Meeting,
    Task,
    Watch,
    sample,
)
from divide import Node, Part, Placed, Side, Stack, divide, tall
from look import THEMES, Theme, font
from PySide6.QtCore import QEvent, QPointF, QRectF, QSaveFile, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QCursor,
    QFont,
    QFontMetricsF,
    QKeySequence,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPalette,
    QPen,
    QResizeEvent,
    QShortcut,
    QSyntaxHighlighter,
    QTextCharFormat,
    QTextDocument,
    QWheelEvent,
)
from PySide6.QtWidgets import QApplication, QMenu, QPlainTextEdit, QWidget

BAR = 48  # the pretend taskbar
ROW = 34
PAD = 20
MEDIUM, BOLD = QFont.Weight.Medium, QFont.Weight.DemiBold
RIGHT = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
type Draw = Callable[[QPainter, QRectF], None]
LEFT = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter


def notes_folder() -> Path:
    folder = Path(tempfile.gettempdir()) / "glance-worktop-notes"
    folder.mkdir(exist_ok=True)
    for file in (Path(__file__).parent.parent / "worktop" / "samples").iterdir():
        if not (folder / file.name).exists():
            shutil.copyfile(file, folder / file.name)
    return folder


def nothing(_painter: QPainter, _place: QRectF) -> None:
    """The right side of a row with nothing to show there."""


@dataclass(frozen=True)
class Row:
    """One line of any list: a mark or a time, a title, a note, and a measure on the right."""

    key: str
    title: str
    colour: QColor
    mark: Callable[[QPainter, QPointF], None] | None = None
    side: Callable[[QPainter, QRectF], None] = nothing
    side_wide: float = 72
    clock: str = ""
    note: str = ""
    note_colour: QColor | None = None
    weight: QFont.Weight = QFont.Weight.Normal
    struck: bool = False
    act: Callable[[], None] | None = None
    tip: str = ""


@dataclass(frozen=True)
class Variation:
    name: str
    arrange: Callable[[Board], Node]
    wide: float = 1200
    row: int = 34
    close: bool = False  # a row's note sits beside its title, not under it
    tiles: bool = False  # each part on its own tile, with no lines
    docked: bool = False  # down the right edge of the screen


class Marks(QSyntaxHighlighter):
    """Headings stand out and finished lines step back. Greys only."""

    def __init__(self, document: QTextDocument, look: Theme) -> None:
        super().__init__(document)
        self.look = look

    def highlightBlock(self, text: str) -> None:
        style = QTextCharFormat()
        if text.startswith("#"):
            style.setForeground(self.look.ink)
            style.setFontWeight(BOLD)
        elif text.lstrip().startswith("- [x]"):
            style.setForeground(self.look.faint)
            style.setFontStrikeOut(True)
        else:
            return
        self.setFormat(0, len(text), style)


class Board(QWidget):
    """Everything is painted here except the note, which is a real text box. A paint also records
    what can be clicked and where."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Glance dashboard designs")
        self.resize(1440, 900)
        self.setMouseTracking(True)
        self.desk: Desk = sample()
        self.theme: Theme = THEMES[0]
        self.look = VARIATIONS[0]
        self.week = True
        self.extras = False  # meetings, and what is running
        self.open = True
        self.spots: list[tuple[QRectF, str, Callable[[], None], str]] = []
        self.hovered = ""
        self.folder = notes_folder()
        self.note = "scratch"
        self.edit = QPlainTextEdit(self)
        self.edit.setFrameShape(QPlainTextEdit.Shape.NoFrame)
        self.edit.setFont(font(14))
        self.edit.document().setDocumentMargin(0)
        self.edit.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.marks = Marks(self.edit.document(), self.theme)
        self.saver = QTimer(self, interval=500, singleShot=True)
        self.saver.timeout.connect(self.save)
        self.edit.textChanged.connect(self.saver.start)
        self.clock = QTimer(self, interval=1000)
        self.clock.timeout.connect(self.tick)
        self.show_note("scratch")
        for keys, act in (
            ("Ctrl+Space", self.toggle_open),
            ("Ctrl+E", self.toggle_extras),
            ("Ctrl+T", self.next_theme),
            ("Ctrl+W", self.toggle_week),
        ):
            QShortcut(QKeySequence(keys), self, act)
        for n, look in enumerate(VARIATIONS):
            QShortcut(QKeySequence(f"Ctrl+{(n + 1) % 10}"), self, partial(self.show_as, look))
        self.refresh()

    # What a click or a key does

    def refresh(self) -> None:
        look = self.edit.palette()
        look.setColor(QPalette.ColorRole.Base, self.tile() if self.look.tiles else self.theme.page)
        look.setColor(QPalette.ColorRole.Text, self.theme.soft)
        look.setColor(QPalette.ColorRole.Highlight, self.theme.line)
        look.setColor(QPalette.ColorRole.HighlightedText, self.theme.ink)
        self.edit.setPalette(look)
        if self.marks.look is not self.theme:
            self.marks.look = self.theme
            waiting = self.saver.isActive()
            self.marks.rehighlight()
            if not waiting:  # only colours changed, so there's nothing to save
                self.saver.stop()
        self.edit.setVisible(self.open)
        for part, room in self.places()[1].parts:
            if part.grows:  # only the scratchpad does
                self.edit.setGeometry(room.adjusted(PAD, 48, -PAD, -12).toRect())
        self.update()

    def toggle_open(self) -> None:
        self.open = not self.open
        self.refresh()

    def show_as(self, look: Variation) -> None:
        self.look = look
        self.refresh()

    def toggle_week(self) -> None:
        self.week = not self.week
        self.refresh()

    def toggle_extras(self) -> None:
        self.extras = not self.extras
        self.refresh()

    def next_theme(self) -> None:
        self.theme = THEMES[(THEMES.index(self.theme) + 1) % len(THEMES)]
        self.refresh()

    def toggle_timer(self) -> None:
        self.desk.toggle_timer()
        self.clock.start()

    def tick(self) -> None:
        """Once a second, and only while something is counting."""
        self.update()
        if not self.desk.ends and not any(w.started and not w.ended for w in self.desk.watches):
            self.clock.stop()

    def show_note(self, name: str) -> None:
        if self.saver.isActive():
            self.save()
        self.note = name
        self.edit.setPlainText((self.folder / f"{name}.md").read_text(encoding="utf-8"))
        self.saver.stop()

    def save(self) -> None:
        self.saver.stop()
        file = QSaveFile(str(self.folder / f"{self.note}.md"))
        if file.open(QSaveFile.OpenModeFlag.WriteOnly):
            file.write(self.edit.toPlainText().encode("utf-8"))
            file.commit()

    # Where things go

    def places(self) -> tuple[QRectF, Placed]:
        """The whole dialog, and each part of it. It is as tall as it needs to be, within limits."""
        node, wide = self.look.arrange(self), self.look.wide
        if self.look.docked:
            whole = QRectF(self.width() - wide - 12, 12, wide, self.height() - BAR - 24)
        else:
            high = max(360.0, min(self.height() - BAR - 68, tall(node)))
            whole = QRectF((self.width() - wide) / 2, 44, wide, high)
        return whole, divide(node, whole, PAD, Placed())

    # What an arrangement is made of. Each part's height is what it takes to show everything

    def list_part(self, draw: Draw, rows: list[Row]) -> Part:
        return Part(draw, 42 + sum(self.row_height(row) for row in rows) + 14)

    def row_height(self, row: Row) -> float:
        return self.look.row + (13 if row.note and not self.look.close else 0)

    def now_part(self) -> Part:
        return Part(self.now, 76, gives=False)

    def now_line_part(self) -> Part:
        return Part(self.now_line, 48, gives=False)

    def parked_part(self) -> Part:
        return self.list_part(self.parked, self.parked_rows())

    def tasks_part(self) -> Part:
        return self.list_part(self.tasks, self.task_rows())

    def focus_part(self) -> Part:
        return self.list_part(self.focus, self.focus_rows())

    def note_part(self, high: float = 230) -> Part:
        return Part(self.tabs, high, gives=False, grows=True)

    def week_part(self) -> Part:
        return Part(self.days, 50 + 24 * self.most_goals() + 8, gives=False)

    def week_list_part(self) -> Part:
        high = 42 + sum(self.day_height(day) for day in self.days_listed()) + 8
        return Part(self.day_list, high, gives=False)

    def days_listed(self) -> list[int]:
        """Only today when the rail also has meetings and builds, since there's no room for both."""
        crowded = self.look.docked and self.extras
        return list(range(7)) if self.week and not crowded else [TODAY]

    def grid_part(self) -> Part:
        high = 44 + 24 * self.most_goals() + 16 + 30 * len(self.desk.focus) + 10
        return Part(self.grid, high, gives=False)

    def meetings_parts(self) -> tuple[Part, ...]:
        shown = self.extras and self.desk.meetings
        return (self.list_part(self.meetings, self.meeting_rows()),) if shown else ()

    def running_parts(self) -> tuple[Part, ...]:
        return (self.list_part(self.running, self.running_rows()),) if self.extras else ()

    # Painting

    def paintEvent(self, _event: QPaintEvent) -> None:
        self.spots = []
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.desktop(painter)
        if self.open:
            whole, placed = self.places()
            painter.fillRect(QRectF(0, 0, self.width(), self.height() - BAR), QColor(0, 0, 0, 110))
            painter.setPen(QPen(self.theme.line, 1))
            painter.setBrush(self.theme.page)
            painter.drawRoundedRect(
                whole.adjusted(-4, -4, 4, 4) if self.look.tiles else whole, 12, 12
            )
            if self.look.tiles:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(self.tile())
                for _, room in placed.parts:
                    painter.drawRoundedRect(room.adjusted(4, 4, -4, -4), 8, 8)
            else:
                painter.drawLines(placed.lines)
            for part, room in placed.parts:
                part.draw(painter, room)
        painter.end()

    def tile(self) -> QColor:
        """Half way from the page to a lit row, so a lit row still shows on it."""
        a, b = self.theme.page, self.theme.hover
        return QColor(
            (a.red() + b.red()) // 2, (a.green() + b.green()) // 2, (a.blue() + b.blue()) // 2
        )

    def text(
        self,
        painter: QPainter,
        place: QRectF,
        words: str,
        colour: QColor,
        size: int = 14,
        weight: QFont.Weight = QFont.Weight.Normal,
        align: Qt.AlignmentFlag = LEFT,
        struck: bool = False,
    ) -> float:
        """Draws one line, cut with "…" to fit, and returns how wide it came out."""
        chosen = font(size, weight)
        chosen.setStrikeOut(struck)
        painter.setFont(chosen)
        painter.setPen(colour)
        metrics = QFontMetricsF(chosen)
        cut = metrics.elidedText(words, Qt.TextElideMode.ElideRight, place.width())
        painter.drawText(place, int(align), cut)
        return metrics.horizontalAdvance(cut)

    def heading(self, painter: QPainter, place: QRectF, words: str) -> None:
        line = QRectF(place.left() + PAD, place.top() + 14, place.width() - 2 * PAD, 20)
        self.text(painter, line, words, self.theme.faint, 13)

    def spot(
        self, painter: QPainter, place: QRectF, key: str, act: Callable[[], None], tip: str = ""
    ) -> bool:
        """Something to click, lit while the pointer is on it."""
        self.spots.append((place, key, act, tip))
        if self.hovered != key:
            return False
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self.theme.hover)
        painter.drawRoundedRect(place, 6, 6)
        return True

    def ring(self, painter: QPainter, at: QPointF, share: float, colour: QColor, r: float) -> None:
        """A circle filled like a pie by how much is done."""
        painter.setPen(QPen(colour, 1.5))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(at, r, r)
        if share >= 1:
            painter.setBrush(colour)
            painter.drawEllipse(at, r, r)
        elif share:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(colour)
            inner = r - 2.5
            box = QRectF(at.x() - inner, at.y() - inner, 2 * inner, 2 * inner)
            painter.drawPie(box, 90 * 16, -int(share * 360 * 16))

    def now(self, painter: QPainter, place: QRectF) -> None:
        """Two lines: the task, then its steps as a short bar with the one I'm on in words."""
        look, task = self.theme, self.desk.active
        x = place.left() + PAD
        self.timer(painter, QRectF(place.right() - PAD - 116, place.top() + 12, 124, 28))
        line = QRectF(x, place.top() + 12, place.width() - 2 * PAD - 140, 28)
        if not task:
            self.text(painter, line, "Nothing active", look.soft, 18, MEDIUM)
            return
        self.text(painter, line, task.title, look.ink, 18, BOLD)
        self.steps(painter, task, QPointF(x, place.top() + 52), place.right() - PAD)

    def now_line(self, painter: QPainter, place: QRectF) -> None:
        """The same on one line."""
        look, task = self.theme, self.desk.active
        self.timer(painter, QRectF(place.right() - PAD - 116, place.top() + 10, 124, 28))
        line = QRectF(place.left() + PAD, place.top(), place.width() / 2, place.height())
        if not task:
            self.text(painter, line, "Nothing active", look.soft, 16, MEDIUM)
            return
        used = self.text(painter, line, task.title, look.ink, 16, BOLD)
        at = QPointF(line.left() + used + 28, line.center().y())
        self.steps(painter, task, at, place.right() - PAD - 140)

    def steps(self, painter: QPainter, task: Task, at: QPointF, right: float) -> None:
        look, x, y = self.theme, at.x(), at.y()
        if not task.steps:
            return
        each, gap = 26.0, 3.0
        words = task.steps[task.done] if task.done < len(task.steps) else "Every step is done"
        bar = len(task.steps) * (each + gap)
        used = min(QFontMetricsF(font(14)).horizontalAdvance(words), right - x - bar - 10)
        self.spot(painter, QRectF(x - 8, y - 12, bar + used + 24, 26), "step", self.desk.step)
        painter.setPen(Qt.PenStyle.NoPen)
        for n in range(len(task.steps)):
            colour = look.soft if n < task.done else look.now if n == task.done else look.edge
            painter.setBrush(colour)
            painter.drawRoundedRect(QRectF(x + n * (each + gap), y - 2, each, 4), 2, 2)
        self.text(painter, QRectF(x + bar + 8, y - 13, used + 2, 26), words, look.soft, 14)

    def timer(self, painter: QPainter, place: QRectF) -> None:
        look, desk = self.theme, self.desk
        lit = self.spot(painter, place, "timer", self.toggle_timer)
        inside = place.adjusted(8, 0, -8, 0)
        if not desk.ends:
            words = f"Start {desk.minutes} min"
            self.text(painter, inside, words, look.ink if lit else look.soft, 14, align=RIGHT)
            return
        left = desk.left()
        colour = look.now if left else look.alert
        words = f"{left // 60}:{left % 60:02}" if left else "Time's up"
        used = self.text(painter, inside, words, colour, 16, BOLD, RIGHT)
        self.ring(
            painter,
            QPointF(inside.right() - used - 16, place.center().y()),
            left / (desk.minutes * 60),
            colour,
            8,
        )

    def rows(self, painter: QPainter, place: QRectF, rows: list[Row]) -> None:
        """What every list is made of. When they don't all fit it says how many are missing."""
        look, y, high = self.theme, place.top() + 42, self.look.row
        size = 13 if self.look.close else 14
        for n, row in enumerate(rows):
            tall = self.row_height(row)
            spare = 0 if n == len(rows) - 1 else 24
            lead = 26 if row.mark else 58 if row.clock else 0
            if y + tall + spare > place.bottom():
                more = QRectF(place.left() + PAD + lead, y, 200, 24)
                self.text(painter, more, f"and {len(rows) - n} more", look.faint, 13)
                return
            box = QRectF(place.left() + PAD - 8, y, place.width() - 2 * PAD + 16, tall)
            lit = bool(row.act) and self.spot(
                painter, box, row.key, row.act or self.update, row.tip
            )
            left, right = box.left() + 8, box.right() - 8
            line = QRectF(left + lead, y, right - left - lead - row.side_wide, high)
            if row.mark:
                row.mark(painter, QPointF(left + 8, line.center().y()))
            elif row.clock:
                clock = QRectF(left, y, 44, high)
                self.text(painter, clock, row.clock, look.faint, size, align=RIGHT)
            colour = look.ink if lit else row.colour
            used = self.text(painter, line, row.title, colour, size, row.weight, struck=row.struck)
            if row.note:
                beside = line.adjusted(used + 10, 0, 0, 0)
                under = QRectF(line.left(), y + high - 10, right - line.left(), 18)
                where = beside if self.look.close else under
                self.text(painter, where, row.note, row.note_colour or look.faint, 13)
            row.side(painter, QRectF(right - row.side_wide, y, row.side_wide, high))
            y += tall

    def parked(self, painter: QPainter, place: QRectF) -> None:
        self.heading(painter, place, "Parked")
        self.rows(painter, place, self.parked_rows())

    def tasks(self, painter: QPainter, place: QRectF) -> None:
        """The current task as the first row of the list, so it takes one row."""
        self.heading(painter, place, "Tasks")
        self.timer(painter, QRectF(place.right() - PAD - 116, place.top() + 10, 124, 28))
        self.rows(painter, place, self.task_rows())

    def task_rows(self) -> list[Row]:
        look, task = self.theme, self.desk.active
        if not task:
            return self.parked_rows()
        share = task.done / len(task.steps) if task.steps else 0
        row = Row(
            key="step",
            title=task.title,
            colour=look.ink,
            weight=BOLD,
            note=task.steps[task.done] if task.done < len(task.steps) else "",
            note_colour=look.now,
            mark=lambda painter, at: self.ring(painter, at, share, look.now, 7),
            act=self.desk.step,
        )
        return [row, *self.parked_rows()]

    def parked_rows(self) -> list[Row]:
        look = self.theme

        def row(task: Task) -> Row:
            share = task.done / len(task.steps) if task.steps else 0

            def mark(painter: QPainter, at: QPointF) -> None:
                if not task.waiting:
                    self.ring(painter, at, share, look.soft, 7)
                    return
                painter.setPen(QPen(look.faint, 2.5, c=Qt.PenCapStyle.RoundCap))
                for dx in (-3, 3):
                    painter.drawLine(at + QPointF(dx, -4), at + QPointF(dx, 4))

            def side(painter: QPainter, place: QRectF) -> None:  # a tick for each day parked
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(look.alert if task.days > STALE else look.faint)
                for n in range(min(task.days, 10)):
                    tick = QRectF(place.right() - 2 - n * 6, place.center().y() - 5, 2, 10)
                    painter.drawRoundedRect(tick, 1, 1)

            return Row(
                key=f"task {task.title}",
                title=task.title,
                colour=look.faint if task.waiting else look.soft,
                note=task.note,
                mark=mark,
                side=side,
                side_wide=6 * min(task.days, 10) + 8,
                act=lambda: self.desk.start(task),
                tip=f"Parked for {task.days} working days" if task.days else "Parked today",
            )

        return [row(task) for task in self.desk.parked]

    def running(self, painter: QPainter, place: QRectF) -> None:
        """Builds, PR checks and my own commands: running, over, or needing me."""
        self.heading(painter, place, "Running")
        button = QRectF(place.right() - PAD - 44, place.top() + 12, 52, 24)
        lit = self.spot(painter, button, "run", self.pick_command)
        colour = self.theme.ink if lit else self.theme.soft
        self.text(painter, button.adjusted(8, 0, -8, 0), "Run", colour, 13, align=RIGHT)
        self.rows(painter, place, self.running_rows())

    def running_rows(self) -> list[Row]:
        look = self.theme

        def row(watch: Watch) -> Row:
            watch.tick()
            failed = watch.ended == "failed"
            colour = look.alert if failed else look.faint if watch.ended else look.now

            def side(painter: QPainter, place: QRectF) -> None:
                words = f"{watch.minutes}m" if watch.minutes else "" if watch.ended else "now"
                self.text(painter, place, words, look.faint, 13, align=RIGHT)

            return Row(
                key=f"watch {watch.title}",
                title=watch.title,
                colour=look.ink if failed else look.faint if watch.ended else look.soft,
                note=watch.note,
                note_colour=look.alert if failed else None,
                mark=lambda painter, at: self.ring(painter, at, watch.share, colour, 7),
                side=side,
                act=lambda: self.desk.watches.remove(watch),
                tip="Would open it. Here, it clears the row",
            )

        return [row(w) for w in sorted(self.desk.watches, key=lambda w: w.ended != "failed")]

    def pick_command(self) -> None:
        menu = QMenu(self)
        for command in COMMANDS:
            menu.addAction(command, lambda command=command: self.run_command(command))
        menu.popup(QCursor.pos())

    def run_command(self, command: str) -> None:
        self.desk.run(command)
        self.clock.start()
        self.refresh()

    def meetings(self, painter: QPainter, place: QRectF) -> None:
        self.heading(painter, place, "Meetings")
        self.rows(painter, place, self.meeting_rows())

    def meeting_rows(self) -> list[Row]:
        look = self.theme
        following = next((m for m in self.desk.meetings if m.at > NOW), None)

        def row(meeting: Meeting) -> Row:
            on = meeting.at <= NOW < meeting.at + meeting.length
            coming = meeting is following

            def side(painter: QPainter, place: QRectF) -> None:
                words = f"in {meeting.at - NOW} min" if coming else ""
                self.text(painter, place, words, look.soft, 13, align=RIGHT)

            return Row(
                key=f"meeting {meeting.title}",
                title=meeting.title,
                colour=look.now if on else look.ink if coming else look.soft,
                clock=f"{meeting.at // 60}:{meeting.at % 60:02}",
                side=side,
            )

        return [row(m) for m in self.desk.meetings if m.at + m.length > NOW]

    def focus(self, painter: QPainter, place: QRectF) -> None:
        self.heading(painter, place, "Focus")
        self.rows(painter, place, self.focus_rows())

    def focus_rows(self) -> list[Row]:
        size, gap = 10.0, 4.0
        strip = 7 * size + 6 * gap

        def row(goal: Goal) -> Row:
            def side(painter: QPainter, place: QRectF) -> None:
                for day in range(7):
                    left = place.right() - strip + day * (size + gap)
                    box = QRectF(left, place.center().y() - size / 2, size, size)
                    self.worked(painter, box, goal, day)

            return Row(f"focus {goal.title}", goal.title, self.theme.soft, None, side, strip + 16)

        return [row(goal) for goal in self.desk.focus]

    def worked(self, painter: QPainter, box: QRectF, goal: Goal, day: int) -> None:
        """Filled if the goal moved forward that day, empty if not, a dot if it's still to come."""
        look = self.theme
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(look.now if day == TODAY else look.faint)
        if day in goal.worked:
            painter.drawRoundedRect(box, 2.5, 2.5)
        elif day > TODAY:
            painter.setBrush(look.edge)
            painter.drawEllipse(box.center(), 1.5, 1.5)
        else:
            painter.setPen(QPen(look.edge, 1.5))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(box, 2.5, 2.5)

    def tabs(self, painter: QPainter, place: QRectF) -> None:
        look, x = self.theme, place.left() + PAD
        names = sorted(p.stem for p in self.folder.glob("*.md") if p.is_file())
        for name in sorted(names, key=lambda name: name != "scratch"):
            wide = QFontMetricsF(font(13)).horizontalAdvance(name)
            if x + wide > place.right() - PAD:
                break
            tab = QRectF(x - 6, place.top() + 12, wide + 12, 24)

            def choose(name: str = name) -> None:
                self.show_note(name)

            lit = self.spot(painter, tab, f"note {name}", choose)
            colour = look.ink if name == self.note or lit else look.faint
            self.text(painter, QRectF(x, tab.top(), wide + 2, 24), name, colour, 13)
            x += wide + 18

    # The week. Open, every goal is in words. Closed, only today's are, the rest are circles

    def goals_on(self, day: int) -> list[DayGoal]:
        return [goal for goal in self.desk.goals if goal.day == day]

    def most_goals(self) -> int:
        shown = range(7) if self.week else [TODAY]
        return max(1, *(len(self.goals_on(day)) for day in shown), 1)

    def day_height(self, day: int) -> float:
        return 24 * max(1, len(self.goals_on(day))) + 5

    def day_name(self, painter: QPainter, place: QRectF, day: int) -> None:
        here = day == TODAY
        colour = self.theme.now if here else self.theme.faint
        self.text(painter, place, DAYS[day], colour, 13, BOLD if here else QFont.Weight.Normal)

    def day_goals(self, painter: QPainter, place: QRectF, day: int) -> None:
        look, here = self.theme, day == TODAY
        for n, goal in enumerate(self.goals_on(day)):
            late = day < TODAY and not goal.done
            shade = look.alert if late else look.faint if goal.done else look.soft
            if not self.week and not here:
                at = QPointF(place.left() + 6 + n * 17, place.top() + 12)
                self.ring(painter, at, float(goal.done), shade, 5)
                continue
            line = QRectF(place.left(), place.top() + n * 24, place.width(), 24)

            def flip(goal: DayGoal = goal) -> None:
                goal.done = not goal.done

            self.spot(painter, line.adjusted(-6, 0, 0, 0), f"goal {goal.title}", flip, goal.title)
            if here:
                shade = look.faint if goal.done else look.ink
                self.ring(painter, line.topLeft() + QPointF(7, 12), goal.done, shade, 6)
                line = line.adjusted(22, 0, 0, 0)
            self.text(painter, line, goal.title, shade, 14, struck=goal.done)

    def days(self, painter: QPainter, place: QRectF) -> None:
        """Across the dialog, with today a little wider."""
        x, y = place.left() + PAD, place.top() + 12
        self.spot(painter, place.adjusted(8, 6, -8, -6), "week", self.toggle_week)
        for day in range(7):
            wide = (place.width() - 2 * PAD) * (1.6 if day == TODAY else 1) / 7.6
            self.day_name(painter, QRectF(x, y, wide, 24), day)
            self.day_goals(painter, QRectF(x, y + 28, wide - 10, 0), day)
            x += wide

    def day_list(self, painter: QPainter, place: QRectF) -> None:
        """A row for each day."""
        self.heading(painter, place, "Week")
        head = QRectF(place.left() + PAD - 8, place.top() + 12, 60, 24)
        self.spot(painter, head, "week", self.toggle_week)
        self.heading(painter, place, "Week")
        x, y = place.left() + PAD, place.top() + 42
        for day in self.days_listed():
            self.day_name(painter, QRectF(x, y, 60, 24), day)
            self.day_goals(painter, QRectF(x + 64, y, place.width() - 2 * PAD - 64, 0), day)
            y += self.day_height(day)

    def grid(self, painter: QPainter, place: QRectF) -> None:
        """The week's goals and the focus goals share the same seven columns."""
        x, y = place.left() + PAD, place.top() + 12
        names = 230.0
        self.spot(painter, place.adjusted(8, 6, -8, -6), "week", self.toggle_week)
        lower = y + 28 + 24 * self.most_goals() + 14
        self.text(painter, QRectF(x, y, names, 24), "Week", self.theme.faint, 13)
        for n, goal in enumerate(self.desk.focus):
            line = QRectF(x, lower + n * 30, names - 12, 30)
            self.text(painter, line, goal.title, self.theme.soft)
        left = x + names
        for day in range(7):
            wide = (place.width() - 2 * PAD - names) * (1.7 if day == TODAY else 1) / 7.7
            self.day_name(painter, QRectF(left, y, wide, 24), day)
            self.day_goals(painter, QRectF(left, y + 28, wide - 8, 0), day)
            for n, goal in enumerate(self.desk.focus):
                bar = QRectF(left, lower + n * 30 + 10, wide - 8, 10)
                self.worked(painter, bar, goal, day)
            left += wide

    def desktop(self, painter: QPainter) -> None:
        """The pretend one, with the taskbar as glance would show it."""
        painter.fillRect(self.rect(), QColor("#4b5b66"))
        window = QRectF(90, 40, self.width() - 180, self.height() - BAR - 80)
        painter.fillRect(window, QColor("#f4f4f2"))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#cfd2d4"))
        for n in range(int(window.height() // 26) - 2):
            painter.drawRect(
                QRectF(window.left() + 60, window.top() + 40 + n * 26, 260 + n * 197 % 700, 9)
            )
        y = self.height() - BAR
        painter.fillRect(QRectF(0, y, self.width(), BAR), QColor("#1b1b1c"))
        ink, soft = QColor("#f2f2f2"), QColor("#a3a3a3")
        name = self.theme.name
        which = f"{VARIATIONS.index(self.look) + 1}. {self.look.name}"
        keys = f"{which}   Ctrl+0 to 9   Ctrl+E Extras   Ctrl+W Week   Ctrl+T {name}   Ctrl+Space"
        self.text(painter, QRectF(20, y, 680, BAR), keys, soft, 13)
        right = self.width() - 20.0
        self.text(
            painter,
            QRectF(right - 260, y, 260, BAR),
            "mail 4    reviews 3    10:42",
            soft,
            13,
            align=RIGHT,
        )
        words = self.desk.active.title if self.desk.active else ""
        wide = QFontMetricsF(font(14, MEDIUM)).horizontalAdvance(words) + 2
        at = right - 190 - wide
        self.text(painter, QRectF(at, y, wide, BAR), words, ink, 14, MEDIUM)
        if self.desk.ends:
            left = self.desk.left()
            clock = f"{left // 60}:{left % 60:02}" if left else "Time's up"
            colour = THEMES[0].now if left else THEMES[0].alert
            self.text(painter, QRectF(at - 100, y, 84, BAR), clock, colour, 14, BOLD, RIGHT)

    # Events

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        self.hover(event.position())

    def leaveEvent(self, _event: QEvent) -> None:
        self.hover(QPointF(-1, -1))

    def hover(self, at: QPointF) -> None:
        hits = [(key, tip) for place, key, _, tip in self.spots if place.contains(at)]
        under, tip = hits[-1] if hits else ("", "")
        if under != self.hovered:
            self.hovered = under
            self.setToolTip(tip)
            self.setCursor(
                Qt.CursorShape.PointingHandCursor if under else Qt.CursorShape.ArrowCursor
            )
            self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        for place, _, act, _ in reversed(self.spots):
            if place.contains(event.position()):
                act()
                self.refresh()
                return
        self.edit.clearFocus()

    def wheelEvent(self, event: QWheelEvent) -> None:
        """Over the timer, before it starts: 5 minutes more or less."""
        if self.hovered == "timer" and not self.desk.ends:
            change = 5 if event.angleDelta().y() > 0 else -5
            self.desk.minutes = max(5, min(120, self.desk.minutes + change))
            self.update()

    def resizeEvent(self, _event: QResizeEvent) -> None:
        self.refresh()


def across(board: Board) -> Side:
    """Three columns, the way most of them hold their lists."""
    return Side(
        (
            board.parked_part(),
            Stack((board.focus_part(), *board.meetings_parts())),
            Stack((*board.running_parts(), board.note_part())),
        ),
        (410, 360, 430),
    )


def week_below(board: Board) -> Node:
    return Stack((board.now_part(), across(board), board.week_part()), ruled=True)


def week_first(board: Board) -> Node:
    return Stack((board.now_part(), board.week_part(), across(board)), ruled=True)


def one_line(board: Board) -> Node:
    return Stack((board.now_line_part(), across(board), board.week_part()), ruled=True)


def in_the_list(board: Board) -> Node:
    lists = Side(
        (
            board.tasks_part(),
            Stack((board.focus_part(), *board.meetings_parts())),
            Stack((*board.running_parts(), board.note_part())),
        ),
        (410, 360, 430),
    )
    return Stack((lists, board.week_part()), ruled=True)


def week_column(board: Board) -> Node:
    middle = Stack((board.focus_part(), *board.running_parts(), board.note_part()))
    right = Stack((board.week_list_part(), *board.meetings_parts()))
    lists = Side((board.parked_part(), middle, right), (400, 430, 370))
    return Stack((board.now_line_part(), lists), ruled=True)


def one_grid(board: Board) -> Node:
    left = Stack((board.parked_part(), *board.meetings_parts()))
    right = Stack((*board.running_parts(), board.note_part()))
    lists = Side((left, right), (1, 1))
    return Stack((board.now_line_part(), board.grid_part(), lists), ruled=True)


def notes_first(board: Board) -> Node:
    lists = Stack(
        (board.parked_part(), board.focus_part(), *board.meetings_parts(), *board.running_parts())
    )
    middle = Side((board.note_part(), lists), (720, 480))
    return Stack((board.now_line_part(), middle, board.week_part()), ruled=True)


def rail(board: Board) -> Node:
    return Stack(
        (
            board.now_part(),
            board.week_list_part(),
            board.parked_part(),
            board.focus_part(),
            *board.meetings_parts(),
            *board.running_parts(),
            board.note_part(140),
        ),
        ruled=True,
    )


VARIATIONS = (
    Variation("Week below", week_below),
    Variation("Week first", week_first),
    Variation("One line", one_line),
    Variation("In the list", in_the_list),
    Variation("Week column", week_column),
    Variation("One grid", one_grid),
    Variation("Notes first", notes_first),
    Variation("Compact", one_line, wide=1080, row=27, close=True),
    Variation("Tiles", one_line, tiles=True),
    Variation("Side rail", rail, wide=460, row=28, close=True, docked=True),
)


def take_shots(board: Board, folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)

    def shots(kind: str) -> None:
        for n, look in enumerate(VARIATIONS, 1):
            board.show_as(look)
            name = look.name.lower().replace(" ", "-")
            board.grab().save(str(folder / f"{kind}{n:02}-{name}.png"))

    board.toggle_timer()
    board.desk.ends -= 7.3 * 60
    shots("")
    board.week = False
    shots("closed-")
    board.week = board.extras = True
    shots("extras-")
    board.desk.parked += [Task(f"Another parked task {n}", days=n) for n in range(1, 7)]
    board.desk.watches += [Watch(f"PR {n} checks", "unit tests", 0.4, minutes=n) for n in range(5)]
    board.desk.goals += [DayGoal(f"Another goal {n}", day) for n in range(2) for day in range(2, 4)]
    shots("full-")
    board.desk = Desk(None, [], board.desk.focus[:1], [], [], [])
    shots("empty-")


def main() -> int:
    app = QApplication(sys.argv)
    board = Board()
    if "--shots" in sys.argv:
        take_shots(board, Path(sys.argv[sys.argv.index("--shots") + 1]))
        return 0
    board.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
