"""Glance's window on a pretend desktop.

uv run prototypes/window/main.py                 try it; Ctrl+Space opens and closes the window
uv run prototypes/window/main.py --day friday    another made-up day
uv run prototypes/window/main.py --shots <dir>   save a picture of every view and state
"""

from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
from pathlib import Path

from canvas import Canvas, Surface
from desk import DAY, HOUR, MINUTE, clock, countdown
from look import BODY, INSET, MEDIUM, SMALL, TINY, metrics, oklch
from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QKeyEvent, QKeySequence, QResizeEvent, QShortcut
from PySide6.QtWidgets import QApplication, QWidget
from sample import STATES
from session import Session
from window import SHADOW, Window

TASKBAR = 48
SIZE = (1148, 744)
COUNTS = (("Mail", 4), ("Reviews", 2), ("Chat", 1))


class Desktop(Surface):
    """The screen behind, and the part of glance that's always in view."""

    def __init__(self, session: Session, parent: QWidget | None = None) -> None:
        super().__init__(session, parent)
        self.setWindowTitle("Glance prototype")
        self.window_ = Window(session, self)
        session.closed.connect(self.window_.close_window)
        session.closed.connect(self.setFocus)
        QShortcut(QKeySequence("Ctrl+Space"), self, self.toggle)
        self.clock = QTimer(self, interval=1000)
        self.clock.timeout.connect(session.tick)
        self.clock.start()

    def toggle(self) -> None:
        if self.window_.isVisible():
            self.session.closed.emit()
        else:
            self.window_.open()

    def resizeEvent(self, event: QResizeEvent) -> None:
        del event
        wide = min(SIZE[0], self.width() - 40) + 2 * SHADOW
        tall = min(SIZE[1], self.height() - TASKBAR - 40) + 2 * SHADOW
        left = (self.width() - wide) // 2
        self.window_.setGeometry(left, (self.height() - TASKBAR - tall) // 2, wide, tall)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        event.ignore()

    def draw(self, c: Canvas) -> None:
        theme, desk = c.theme, self.session.desk
        c.p.fillRect(self.rect(), oklch(0.32, 0.018, 245))
        top = self.height() - TASKBAR
        c.p.fillRect(QRectF(0, top, self.width(), TASKBAR), theme.side)
        c.rule(0, self.width(), top)
        middle = top + TASKBAR / 2
        now = desk.active
        words = now.title if now else "Nothing active"
        wide = metrics(BODY, MEDIUM).horizontalAdvance(words)
        spot = QRectF(INSET - 12, top + 6, wide + 44, TASKBAR - 12)
        if self.hit(spot, self.toggle):
            c.box(spot, theme.hover)
        c.dot(INSET + 4, middle, 3.5, theme.now if now else theme.edge)
        x = c.text(INSET + 18, middle, words, theme.ink if now else theme.faint, BODY, MEDIUM)
        if desk.timer_ends:
            left = desk.seconds_left()
            words = countdown(left) if left else "Time's up"
            c.text(x + 24, middle, words, theme.now, BODY)
        x = c.text(
            self.width() - INSET,
            middle,
            clock(desk.moment % DAY // MINUTE * MINUTE / HOUR),
            theme.ink,
            SMALL,
            align=1,
        ) - metrics(SMALL).horizontalAdvance("00:00") - 40  # fmt: skip
        for name, count in reversed(COUNTS):
            c.text(x, middle, str(count), theme.ink, BODY, MEDIUM, align=1)
            left = x - metrics(BODY, MEDIUM).horizontalAdvance(str(count)) - 6
            c.text(left, middle, name, theme.faint, TINY, align=1)
            x = left - metrics(TINY).horizontalAdvance(name) - 22


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shots", type=Path)
    parser.add_argument("--day", choices=list(STATES), default="wednesday")
    parser.add_argument("--notes", type=Path, help="a folder of .md files to edit for real")
    chosen = parser.parse_args()
    app = QApplication(sys.argv[:1])
    with tempfile.TemporaryDirectory(prefix="glance-notes-") as made:
        notes: Path = chosen.notes or Path(made)
        if not chosen.notes:
            shutil.copytree(Path(__file__).parent / "samples", notes, dirs_exist_ok=True)
        session = Session(STATES[chosen.day](), notes)
        desktop = Desktop(session)
        desktop.resize(1440, 900)
        desktop.show()
        desktop.window_.open()
        if chosen.shots:
            from shots import take

            take(desktop, chosen.shots)
            return 0
        desktop.setWindowState(Qt.WindowState.WindowNoState)
        ended = app.exec()
        desktop.window_.notes.save()
        return ended


if __name__ == "__main__":
    sys.exit(main())
