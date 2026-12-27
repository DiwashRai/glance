"""The Ctrl+Space dashboard in two layouts and three themes, to click through. A throwaway: nothing
in `app` uses it.

    uv run prototypes/dashboard/main.py

It opens a pretend desktop, so it runs beside the real glance. The tasks are made up, and the notes
are samples in your temp folder. The keys are listed on the pretend taskbar.

`--shots <folder>` saves a picture of each and quits.
"""

from __future__ import annotations

import shutil
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

from desk import DAYS, STALE, TODAY, Desk, Task, sample
from look import THEMES, Theme, font
from PySide6.QtCore import QEvent, QPointF, QRectF, QSaveFile, Qt, QTimer
from PySide6.QtGui import (
    QColor,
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
from PySide6.QtWidgets import QApplication, QPlainTextEdit, QWidget

BAR = 48  # the pretend taskbar
ROW = 34
PAD = 20
MEDIUM, BOLD = QFont.Weight.Medium, QFont.Weight.DemiBold
RIGHT = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
LEFT = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter


def notes_folder() -> Path:
    folder = Path(tempfile.gettempdir()) / "glance-worktop-notes"
    folder.mkdir(exist_ok=True)
    for file in (Path(__file__).parent.parent / "worktop" / "samples").iterdir():
        if not (folder / file.name).exists():
            shutil.copyfile(file, folder / file.name)
    return folder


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
        self.panels = False  # separate panels, or one dialog
        self.week = False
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
        self.clock.timeout.connect(self.update)
        self.show_note("scratch")
        for keys, act in (
            ("Ctrl+Space", self.toggle_open),
            ("Ctrl+1", lambda: self.arrange(False)),
            ("Ctrl+2", lambda: self.arrange(True)),
            ("Ctrl+T", self.next_theme),
            ("Ctrl+W", self.toggle_week),
        ):
            QShortcut(QKeySequence(keys), self, act)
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
        self.edit.setVisible(self.open)
        self.edit.setGeometry(self.places()["note"].adjusted(PAD, 52, -PAD, -16).toRect())
        self.update()

    def toggle_open(self) -> None:
        self.open = not self.open
        self.refresh()

    def toggle_week(self) -> None:
        self.week = not self.week
        self.refresh()

    def arrange(self, panels: bool) -> None:
        self.panels, self.open = panels, True
        self.refresh()

    def next_theme(self) -> None:
        self.theme = THEMES[(THEMES.index(self.theme) + 1) % len(THEMES)]
        self.refresh()

    def toggle_timer(self) -> None:
        self.desk.toggle_timer()
        self.clock.start() if self.desk.ends else self.clock.stop()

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

    def places(self) -> dict[str, QRectF]:
        middle = self.width() / 2
        week = 138.0 if self.week else 52.0
        if self.panels:
            x, y, gap, tall = middle - 610, 60.0, 14.0, 470.0
            return {
                "parked": QRectF(x, y, 380, tall),
                "now": QRectF(x + 380 + gap, y, 452, 176),
                "note": QRectF(x + 380 + gap, y + 176 + gap, 452, tall - 176 - gap),
                "today": QRectF(x + 832 + 2 * gap, y, 360, 176),
                "focus": QRectF(x + 832 + 2 * gap, y + 176 + gap, 360, tall - 176 - gap),
                "week": QRectF(x, y + tall + gap, 1220, week),
            }
        x, y, wide = middle - 600, 60.0, 1200.0
        return {
            "all": QRectF(x, y, wide, 536 + week),
            "now": QRectF(x, y, 780, 160),
            "today": QRectF(x + 780, y, 420, 160),
            "parked": QRectF(x, y + 160, 420, 376),
            "focus": QRectF(x + 420, y + 160, 360, 376),
            "note": QRectF(x + 780, y + 160, 420, 376),
            "week": QRectF(x, y + 536, wide, week),
        }

    # Painting

    def paintEvent(self, _event: QPaintEvent) -> None:
        self.spots = []
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.desktop(painter)
        if self.open:
            places = self.places()
            self.surfaces(painter, places)
            self.now(painter, places["now"])
            self.today(painter, places["today"])
            self.parked(painter, places["parked"])
            self.focus(painter, places["focus"])
            self.tabs(painter, places["note"])
            self.days(painter, places["week"])
        painter.end()

    def surfaces(self, painter: QPainter, places: dict[str, QRectF]) -> None:
        painter.fillRect(QRectF(0, 0, self.width(), self.height() - BAR), QColor(0, 0, 0, 110))
        painter.setPen(QPen(self.theme.line, 1))
        painter.setBrush(self.theme.page)
        if self.panels:
            for place in places.values():
                painter.drawRoundedRect(place, 10, 10)
            return
        whole = places["all"]
        painter.drawRoundedRect(whole, 12, 12)
        for name in ("today", "focus", "note"):  # dividers stop short of the edges
            place = places[name]
            painter.drawLine(place.topLeft() + QPointF(0, 18), place.bottomLeft() - QPointF(0, 18))
        for y in (places["parked"].top(), places["week"].top()):
            painter.drawLine(QPointF(whole.left() + PAD, y), QPointF(whole.right() - PAD, y))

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
        look, task = self.theme, self.desk.active
        x, wide = place.left() + PAD, place.width() - 2 * PAD
        self.heading(painter, place, "Now")
        self.timer(painter, QRectF(place.right() - PAD - 116, place.top() + 10, 124, 28))
        line = QRectF(x, place.top() + 42, wide, 36)
        if not task:
            self.text(painter, line, "Nothing active", look.soft, 25, MEDIUM)
            return
        self.text(painter, line, task.title, look.ink, 25, BOLD)
        if not task.steps:
            return
        # The steps as one bar: finished, the one I'm on, still to come
        gap, top = 4.0, place.top() + 94
        each = (wide - gap * (len(task.steps) - 1)) / len(task.steps)
        self.spot(painter, QRectF(x - 6, top - 10, wide + 12, 60), "step", self.desk.step)
        painter.setPen(Qt.PenStyle.NoPen)
        for n in range(len(task.steps)):
            colour = look.soft if n < task.done else look.now if n == task.done else look.edge
            painter.setBrush(colour)
            painter.drawRoundedRect(QRectF(x + n * (each + gap), top, each, 5), 2.5, 2.5)
        words = task.steps[task.done] if task.done < len(task.steps) else "Every step is done"
        # The step sits under its own piece of the bar, unless it would run off the end
        at = min(task.done, len(task.steps) - 1) * (each + gap)
        needs = QFontMetricsF(font(15)).horizontalAdvance(words) + 2
        self.text(
            painter,
            QRectF(x + max(0.0, min(at, wide - needs)), top + 16, needs, 24),
            words,
            look.ink,
            15,
        )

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

    def today(self, painter: QPainter, place: QRectF) -> None:
        look = self.theme
        goals = [goal for goal in self.desk.goals if goal.day == TODAY]
        self.heading(painter, place, "Today's goals" if len(goals) > 1 else "Today's goal")
        y = place.top() + 44
        for goal in goals:
            row = QRectF(place.left() + PAD - 8, y, place.width() - 2 * PAD + 16, ROW)

            def flip(goal: object = goal) -> None:
                for each in self.desk.goals:
                    if each is goal:
                        each.done = not each.done

            self.spot(painter, row, f"goal {goal.title}", flip)
            colour = look.faint if goal.done else look.ink
            self.ring(painter, QPointF(row.left() + 16, row.center().y()), goal.done, colour, 7)
            self.text(
                painter, row.adjusted(34, 0, -8, 0), goal.title, colour, 17, MEDIUM, LEFT, goal.done
            )
            y += ROW

    def parked(self, painter: QPainter, place: QRectF) -> None:
        look = self.theme
        self.heading(painter, place, "Parked")
        y = place.top() + 42
        for place_in_list, task in enumerate(self.desk.parked):
            tall = 48 if task.note else ROW
            if y + tall > place.bottom() - 30:  # say so, never drop one in silence
                more = QRectF(place.left() + PAD + 26, y + 2, 200, 22)
                hidden = len(self.desk.parked) - place_in_list
                self.text(painter, more, f"and {hidden} more", look.faint, 13)
                break
            row = QRectF(place.left() + PAD - 8, y, place.width() - 2 * PAD + 16, tall)

            def start(task: Task = task) -> None:
                self.desk.start(task)

            tip = f"Parked for {task.days} working days" if task.days else "Parked today"
            lit = self.spot(painter, row, f"task {task.title}", start, tip)
            line = QRectF(row.left() + 34, y, row.width() - 34 - 72, ROW)
            mark = QPointF(row.left() + 16, line.center().y())
            if task.waiting:
                painter.setPen(QPen(look.faint, 2.5, c=Qt.PenCapStyle.RoundCap))
                for dx in (-3, 3):
                    painter.drawLine(mark + QPointF(dx, -4), mark + QPointF(dx, 4))
            else:
                share = task.done / len(task.steps) if task.steps else 0
                self.ring(painter, mark, share, look.soft, 7)
            colour = look.faint if task.waiting else look.soft
            self.text(painter, line, task.title, look.ink if lit else colour)
            if task.note:
                under = QRectF(line.left(), y + 25, line.width() + 60, 18)
                self.text(painter, under, task.note, look.faint, 13)
            # One tick for each day it's been parked
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(look.alert if task.days > STALE else look.faint)
            for n in range(min(task.days, 10)):
                painter.drawRoundedRect(
                    QRectF(row.right() - 10 - n * 6, line.center().y() - 5, 2, 10), 1, 1
                )
            y += tall

    def focus(self, painter: QPainter, place: QRectF) -> None:
        look = self.theme
        self.heading(painter, place, "Focus")
        y = place.top() + 42
        size, gap = 10.0, 4.0
        strip = 5 * size + 4 * gap
        for goal in self.desk.focus:
            row = QRectF(place.left() + PAD, y, place.width() - 2 * PAD, ROW)
            self.text(painter, row.adjusted(0, 0, -strip - 16, 0), goal.title, look.soft)
            for day in range(5):
                left = row.right() - strip + day * (size + gap)
                box = QRectF(left, y + (ROW - size) / 2, size, size)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(look.now if day == TODAY else look.faint)
                if day in goal.worked:
                    painter.drawRoundedRect(box, 2.5, 2.5)
                elif day > TODAY:  # still to come: only a dot
                    painter.setBrush(look.edge)
                    painter.drawEllipse(box.center(), 1.5, 1.5)
                else:
                    painter.setPen(QPen(look.edge, 1.5))
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.drawRoundedRect(box, 2.5, 2.5)
            y += ROW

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

    def days(self, painter: QPainter, place: QRectF) -> None:
        """Closed: a name and a pip for each goal. Open: the goals in words."""
        look = self.theme
        self.spot(painter, place.adjusted(8, 8, -8, -8), "week", self.toggle_week)
        each = (place.width() - 2 * PAD) / 5
        for day, name in enumerate(DAYS):
            x, y = place.left() + PAD + day * each, place.top() + 14
            colour = look.now if day == TODAY else look.faint
            weight = BOLD if day == TODAY else QFont.Weight.Normal
            used = self.text(painter, QRectF(x, y, 80, 24), name, colour, 13, weight)
            for n, goal in enumerate(goal for goal in self.desk.goals if goal.day == day):
                late = day < TODAY and not goal.done
                shade = look.alert if late else look.faint if goal.done else look.soft
                if self.week:
                    line = QRectF(x, y + 28 + n * 24, each - 20, 24)
                    self.text(painter, line, goal.title, shade, 14, struck=goal.done)
                else:
                    at = QPointF(x + used + 18 + n * 16, y + 12)
                    self.ring(painter, at, float(goal.done), shade, 5)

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
        keys = f"Ctrl+1 One dialog   Ctrl+2 Panels   Ctrl+T {name}   Ctrl+W Week   Ctrl+Space"
        self.text(painter, QRectF(20, y, 640, BAR), keys, soft, 13)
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
                self.update()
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


def take_shots(board: Board, folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for look in THEMES:
        for panels in (False, True):
            board.theme, board.week = look, False
            board.arrange(panels)
            board.grab().save(str(folder / f"{'panels' if panels else 'dialog'}-{look.name}.png"))
    board.theme, board.week = THEMES[0], True
    board.toggle_timer()
    board.desk.ends -= 7.3 * 60
    for panels in (False, True):
        board.arrange(panels)
        board.grab().save(str(folder / f"{'panels' if panels else 'dialog'}-week.png"))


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
