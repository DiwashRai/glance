"""The Ctrl+Space dashboard as a main view with a side panel, to click through. A throwaway:
nothing in `app` uses it.

    uv run prototypes/dashboard/main.py

It opens a pretend desktop, so it runs beside the real glance. The tasks are made up, and the notes
are samples in your temp folder. The keys are listed on the pretend taskbar.

The main view holds what is worth seeing on every opening. The side panel holds what is fetched now
and then: notes, and what is running. `DESIGNS` lists the ways of showing the deadlines ahead.

`--shots <folder>` saves a picture of each and quits.
"""

from __future__ import annotations

import shutil
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from pathlib import Path

from desk import COMMANDS, DAYS, STALE, DayGoal, Desk, Task, Watch, friday, sample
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
MAIN = 760.0  # wide
MEDIUM, BOLD = QFont.Weight.Medium, QFont.Weight.DemiBold
RIGHT = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
WRAP = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap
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
    note: str = ""
    note_colour: QColor | None = None
    weight: QFont.Weight = QFont.Weight.Normal
    act: Callable[[], None] | None = None
    tip: str = ""


@dataclass(frozen=True)
class Design:
    name: str
    arrange: Callable[[Board], Node]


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
        self.design = DESIGNS[0]
        self.side = False
        self.open = True
        self.spots: list[tuple[QRectF, str, Callable[[], None], str]] = []
        self.hovered = ""
        self.sheets: list[QRectF] = []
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
            ("Ctrl+J", self.toggle_side),
            ("Ctrl+D", self.next_day),
            ("Ctrl+T", self.next_theme),
        ):
            QShortcut(QKeySequence(keys), self, act)
        for n, design in enumerate(DESIGNS, 1):
            QShortcut(QKeySequence(f"Ctrl+{n}"), self, partial(self.show_as, design))
        self.refresh()

    # What a click or a key does

    def refresh(self) -> None:
        look = self.edit.palette()
        look.setColor(QPalette.ColorRole.Base, self.theme.page)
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
        self.edit.setVisible(self.open and self.side)
        for part, room in self.places().parts:
            if part.grows:  # only the scratchpad does
                self.edit.setGeometry(room.adjusted(PAD, 48, -PAD, -12).toRect())
        self.update()

    def toggle_open(self) -> None:
        self.open = not self.open
        self.refresh()

    def show_as(self, design: Design) -> None:
        self.design = design
        self.refresh()

    def toggle_side(self) -> None:
        """Opening it puts the cursor in the notes, so one key is enough to jot something down."""
        self.side = not self.side
        self.refresh()
        if self.side:
            self.edit.setFocus()

    def next_day(self) -> None:
        self.desk = sample() if self.desk.today == 4 else friday()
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

    def places(self) -> Placed:
        """The main view never moves. The side panel opens in the space beside it."""
        node = self.design.arrange(self)
        room = self.height() - BAR - 68.0
        main = QRectF((self.width() - MAIN) / 2, 44, MAIN, min(room, tall(node)))
        placed = divide(node, main, PAD, Placed())
        self.sheets = [main]
        if self.side:
            wide = min(440.0, self.width() - main.right() - 20)
            side = Stack((self.running_part(), Part(self.tabs, 260, gives=False, grows=True)), True)
            high = min(room, max(main.height(), tall(side)))
            sheet = QRectF(main.right() + 8, main.top(), wide, high)
            self.sheets.append(sheet)
            divide(side, sheet, PAD, placed)
        return placed

    # What the main view is made of. Each part's height is what it takes to show everything

    def list_part(self, draw: Draw, rows: list[Row]) -> Part:
        return Part(draw, 42 + sum(self.row_height(row) for row in rows) + 14)

    def row_height(self, row: Row) -> float:
        return ROW + (13 if row.note else 0)

    def now_part(self) -> Part:
        return Part(self.now, 48, gives=False)

    def parked_part(self) -> Part:
        return self.list_part(self.parked, self.parked_rows())

    def running_part(self) -> Part:
        return self.list_part(self.running, self.running_rows())

    # Painting

    def paintEvent(self, _event: QPaintEvent) -> None:
        self.spots = []
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.desktop(painter)
        if self.open:
            placed = self.places()
            painter.fillRect(QRectF(0, 0, self.width(), self.height() - BAR), QColor(0, 0, 0, 110))
            painter.setPen(QPen(self.theme.line, 1))
            painter.setBrush(self.theme.page)
            for sheet in self.sheets:
                painter.drawRoundedRect(sheet, 12, 12)
            painter.drawLines(placed.lines)
            for part, room in placed.parts:
                part.draw(painter, room)
        painter.end()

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
        """The task, its steps as a short bar with the one I'm on in words, and the timer."""
        look, task = self.theme, self.desk.active
        right = place.right() - PAD
        self.timer(painter, QRectF(right - 116, place.top() + 10, 124, 28))
        edge = self.handle(painter, QPointF(right - 124, place.center().y()))
        line = QRectF(place.left() + PAD, place.top(), place.width() * 0.4, place.height())
        if not task:
            self.text(painter, line, "Nothing active", look.soft, 16, MEDIUM)
            return
        used = self.text(painter, line, task.title, look.ink, 16, BOLD)
        self.steps(painter, task, QPointF(line.left() + used + 24, line.center().y()), edge - 24)

    def handle(self, painter: QPainter, at: QPointF) -> float:
        """The way into the side panel. An orange dot if something failed, and a blue circle, as
        full as the average, if anything is running. Which one it is can wait until it's open."""
        going = [watch.share for watch in self.desk.watches if not watch.ended]
        marks: list[tuple[float, QColor]] = []
        if any(watch.ended == "failed" for watch in self.desk.watches):
            marks.append((1.0, self.theme.alert))
        if going:
            marks.append((sum(going) / len(going), self.theme.now))
        wide = 20.0 * len(marks) + 58
        place = QRectF(at.x() - wide, at.y() - 14, wide, 28)
        lit = self.spot(painter, place, "side", self.toggle_side, "Notes, and what is running")
        for n, (share, colour) in enumerate(marks):
            self.ring(painter, QPointF(place.left() + 14 + n * 20, at.y()), share, colour, 6)
        colour = self.theme.ink if lit or self.side else self.theme.soft
        self.text(painter, place.adjusted(0, 0, -8, 0), "Notes", colour, 14, align=RIGHT)
        return place.left()

    def steps(self, painter: QPainter, task: Task, at: QPointF, right: float) -> None:
        look, x, y = self.theme, at.x(), at.y()
        if not task.steps:
            return
        each, gap = 22.0, 3.0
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
        look, y = self.theme, place.top() + 42
        for n, row in enumerate(rows):
            tall = self.row_height(row)
            spare = 0 if n == len(rows) - 1 else 24
            if y + tall + spare > place.bottom():
                more = QRectF(place.left() + PAD + 26, y, 200, 24)
                self.text(painter, more, f"and {len(rows) - n} more", look.faint, 13)
                return
            box = QRectF(place.left() + PAD - 8, y, place.width() - 2 * PAD + 16, tall)
            lit = bool(row.act) and self.spot(
                painter, box, row.key, row.act or self.update, row.tip
            )
            left, right = box.left() + 8, box.right() - 8
            line = QRectF(left + 26, y, right - left - 26 - row.side_wide, ROW)
            if row.mark:
                row.mark(painter, QPointF(left + 8, line.center().y()))
            colour = look.ink if lit else row.colour
            self.text(painter, line, row.title, colour, 14, row.weight)
            if row.note:
                under = QRectF(line.left(), y + ROW - 10, right - line.left(), 18)
                self.text(painter, under, row.note, row.note_colour or look.faint, 13)
            row.side(painter, QRectF(right - row.side_wide, y, row.side_wide, ROW))
            y += tall

    def parked(self, painter: QPainter, place: QRectF) -> None:
        self.heading(painter, place, "Parked")
        self.rows(painter, place, self.parked_rows())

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

    # Deadlines. They wrap instead of being cut, and days without any give up their room

    def goals_on(self, day: int) -> list[DayGoal]:
        return [goal for goal in self.desk.goals if goal.day == day]

    def missed(self) -> list[DayGoal]:
        return [goal for goal in self.desk.goals if goal.day < self.desk.today and not goal.done]

    def day_name(self, painter: QPainter, place: QRectF, day: int) -> None:
        here = day == self.desk.today
        colour = self.theme.now if here else self.theme.faint
        self.text(painter, place, DAYS[day], colour, 13, BOLD if here else QFont.Weight.Normal)

    def goal_height(self, goal: DayGoal, wide: float) -> float:
        room = QRectF(0, 0, wide - 20, 999)
        words = QFontMetricsF(font(14)).boundingRect(room, int(WRAP), goal.title)
        return words.height() + 7

    def goal(self, painter: QPainter, goal: DayGoal, at: QPointF, wide: float) -> float:
        """One deadline with its circle to tick. Returns its height."""
        look, high = self.theme, self.goal_height(goal, wide)
        late = goal.day < self.desk.today and not goal.done
        here = goal.day == self.desk.today
        shade = look.faint if goal.done else look.alert if late else look.ink if here else look.soft
        place = QRectF(at.x(), at.y(), wide, high)

        def flip() -> None:
            goal.done = not goal.done

        self.spot(painter, place.adjusted(-5, 0, -1, -1), f"goal {goal.title}", flip)
        self.ring(painter, at + QPointF(6, 12), float(goal.done), shade, 5)
        chosen = font(14)
        chosen.setStrikeOut(goal.done)
        painter.setFont(chosen)
        painter.setPen(shade)
        painter.drawText(place.adjusted(20, 3, 0, 0), int(WRAP), goal.title)
        return high

    def strip_widths(self, columns: list[list[DayGoal]], today: int, room: float) -> list[float]:
        """A day with nothing due is only as wide as its name."""
        shares = [
            0.0 if not goals else 1.35 if n == today else 1.0 for n, goals in enumerate(columns)
        ]
        bare = 58.0
        spare = room - bare * shares.count(0)
        return [spare * share / (sum(shares) or 1) if share else bare for share in shares]

    def strip_part(self, columns: list[list[DayGoal]], first: int, widths: list[float]) -> Part:
        """Seven days across, from `first`."""

        def draw(painter: QPainter, place: QRectF) -> None:
            x, y = place.left() + PAD, place.top() + 12
            for n, goals in enumerate(columns):
                self.day_name(painter, QRectF(x, y, widths[n], 24), first + n)
                top = y + 28
                for goal in goals:
                    top += self.goal(painter, goal, QPointF(x, top), widths[n] - 10)
                x += widths[n]

        heights = [
            sum(self.goal_height(goal, wide - 10) for goal in goals)
            for goals, wide in zip(columns, widths, strict=True)
        ]
        return Part(draw, 12 + 28 + max(24.0, *heights) + 12, gives=False)

    def weeks(self) -> tuple[Part, ...]:
        """This week, and the next one once it has a deadline. Both share their column widths."""
        one, two = ([self.goals_on(day) for day in range(n, n + 7)] for n in (0, 7))
        shown = [one, two] if any(two) else [one]
        both = [[goal for week in shown for goal in week[n]] for n in range(7)]
        widths = self.strip_widths(both, self.desk.today, MAIN - 2 * PAD)
        return tuple(self.strip_part(week, n * 7, widths) for n, week in enumerate(shown))

    def seven_days(self) -> Part:
        """From today on, whatever day it is. What was missed comes along, in orange."""
        today = self.desk.today
        columns = [self.goals_on(day) for day in range(today, today + 7)]
        columns[0] = self.missed() + columns[0]
        return self.strip_part(columns, today, self.strip_widths(columns, 0, MAIN - 2 * PAD))

    def coming_up(self, wide: float) -> Part:
        """Only the days with something due, down the page."""
        today = self.desk.today
        days = [
            day for day in range(len(DAYS)) if day == today or self.goals_on(day) and day > today
        ]
        missed = {goal.day for goal in self.missed()}
        days = sorted(missed) + days
        room = wide - 2 * PAD - 60

        def due(day: int) -> list[DayGoal]:
            return [g for g in self.goals_on(day) if day >= today or not g.done]

        def height(day: int) -> float:
            return max(24.0, sum(self.goal_height(goal, room) for goal in due(day))) + 6

        def draw(painter: QPainter, place: QRectF) -> None:
            self.heading(painter, place, "Due")
            x, y = place.left() + PAD, place.top() + 42
            for n, day in enumerate(days):
                if y + height(day) + (24 if n < len(days) - 1 else 0) > place.bottom():
                    count = sum(len(due(later)) for later in days[n:])
                    words = f"and {count} more"
                    self.text(painter, QRectF(x + 60, y, room, 24), words, self.theme.faint, 13)
                    return
                self.day_name(painter, QRectF(x, y, 60, 24), day)
                top = y
                for goal in due(day):
                    top += self.goal(painter, goal, QPointF(x + 60, top), room)
                y += height(day)

        return Part(draw, 42 + sum(map(height, days)) + 10)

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
        which = f"{DESIGNS.index(self.design) + 1}. {self.design.name}"
        day = DAYS[self.desk.today].split()[0]
        keys = (
            f"{which}   Ctrl+1 to 3   Ctrl+J Side panel   Ctrl+D {day}   Ctrl+T {self.theme.name}"
        )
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


def two_weeks(board: Board) -> Node:
    return Stack((board.now_part(), board.parked_part(), *board.weeks()), ruled=True)


def next_seven_days(board: Board) -> Node:
    return Stack((board.now_part(), board.parked_part(), board.seven_days()), ruled=True)


def due_list(board: Board) -> Node:
    lists = Side((board.parked_part(), board.coming_up(340)), (MAIN - 340, 340))
    return Stack((board.now_part(), lists), ruled=True)


DESIGNS = (
    Design("Two weeks", two_weeks),
    Design("Next seven days", next_seven_days),
    Design("Due list", due_list),
)


def take_shots(board: Board, folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)

    def shots(kind: str) -> None:
        for n, design in enumerate(DESIGNS, 1):
            board.show_as(design)
            name = design.name.lower().replace(" ", "-")
            board.grab().save(str(folder / f"{n}-{name}-{kind}.png"))

    shots("wednesday")
    board.desk = friday()
    shots("friday")
    board.toggle_side()
    shots("side")
    board.desk = sample()
    board.desk.parked += [Task(f"Another parked task {n}", days=n) for n in range(1, 9)]
    board.desk.goals += [
        DayGoal(f"Another goal {n}", day) for n in range(3) for day in range(2, 12)
    ]
    board.desk.watches += [Watch(f"PR {n} checks", "unit tests", 0.4, minutes=n) for n in range(5)]
    shots("full")
    board.desk = Desk(None, [], [], [])
    shots("empty")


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
