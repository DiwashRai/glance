"""The window: a dim sidebar, and one raised panel with the open view in it."""

from __future__ import annotations

from board import Board
from canvas import Canvas, Surface
from notes import Notes
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QKeyEvent, QResizeEvent
from PySide6.QtWidgets import QWidget
from runs import Runs
from session import VIEWS, Session
from settings import Settings
from sidebar import WIDTH, Sidebar

SHADOW = 28
RADIUS = 10
EDGE = 7  # how much of the sidebar's colour frames the panel


class Window(Surface):
    def __init__(self, session: Session, parent: QWidget | None = None) -> None:
        super().__init__(session, parent)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.side = Sidebar(session, self)
        self.board = Board(session, self)
        self.notes = Notes(session, self)
        self.runs = Runs(session, self)
        self.settings = Settings(session, self)
        self.shown = ""
        session.changed.connect(self.follow)
        self.follow()

    def views(self) -> dict[str, QWidget]:
        return {
            "Work": self.board,
            "Plan": self.board,
            "Notes": self.notes,
            "Runs": self.runs,
            "Settings": self.settings,
        }

    def follow(self) -> None:
        """Show the view the session is on. Work always opens fresh, on what I'm doing."""
        view = self.session.view
        if view == self.shown:
            return
        if self.shown == "Notes":
            self.notes.save()
        self.shown = view
        now = self.views()[view]
        for widget in {self.board, self.notes, self.runs, self.settings}:
            widget.setVisible(widget is now)
        if now is self.board:
            self.board.show_default()
        (self if view == "Settings" else now).setFocus()

    def open(self) -> None:
        self.session.message = ""
        self.session.show("Work")
        self.board.show_default()
        self.show()
        self.board.setFocus()

    def close_window(self) -> None:
        self.notes.save()
        self.hide()

    def draw(self, c: Canvas) -> None:
        body = QRectF(self.rect()).adjusted(SHADOW, SHADOW, -SHADOW, -SHADOW)
        for i in range(SHADOW, 0, -2):
            shade = QColor(0, 0, 0, round(9 * (1 - i / SHADOW)) + 1)
            c.box(body.adjusted(-i, -i + 8, i, i + 8), shade, RADIUS + i)
        c.box(body.adjusted(-0.5, -0.5, 0.5, 0.5), c.theme.side, RADIUS, c.theme.line)
        panel = QRectF(self.board.geometry()).adjusted(-0.5, -4.5, 0.5, 0.5)
        c.box(panel, c.theme.page, 7, c.theme.line)

    def resizeEvent(self, event: QResizeEvent) -> None:
        del event
        body = self.rect().adjusted(SHADOW, SHADOW, -SHADOW, -SHADOW)
        self.side.setGeometry(body.x(), body.y(), WIDTH, body.height())
        panel = body.adjusted(WIDTH, EDGE + 4, -EDGE, -EDGE)
        for widget in (self.board, self.notes, self.runs, self.settings):
            widget.setGeometry(panel)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """What works in every view. The views pass on the keys they don't use."""
        session, key = self.session, event.key()
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            if key == Qt.Key.Key_Z:
                session.undo()
            elif key == Qt.Key.Key_N:
                session.add_note()
            elif key == Qt.Key.Key_Comma:
                session.show("Settings")
            elif Qt.Key.Key_1 <= key <= Qt.Key.Key_4:
                session.show(VIEWS[key - Qt.Key.Key_1])
            else:
                event.ignore()
        elif key == Qt.Key.Key_Escape and session.view == "Work":
            session.closed.emit()
        elif key == Qt.Key.Key_Escape:
            session.show("Work")
        elif key == Qt.Key.Key_P:
            session.show("Work" if session.view == "Plan" else "Plan")
        elif key == Qt.Key.Key_T:
            session.toggle_timer()
        else:
            event.ignore()
