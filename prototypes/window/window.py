"""The window: a dim sidebar, one raised panel with the open view, and the command line under it."""

from __future__ import annotations

from canvas import Canvas, Surface
from config import Config
from home import Home
from line import Line
from look import BAR
from notes import Notes
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QKeyEvent, QResizeEvent
from PySide6.QtWidgets import QWidget
from runs import Runs
from session import VIEWS, Session
from sidebar import WIDTH, Sidebar

SHADOW = 28
RADIUS = 10
EDGE = 7  # how much of the sidebar's colour frames the panel


class Window(Surface):
    def __init__(self, session: Session, parent: QWidget | None = None) -> None:
        super().__init__(session, parent)
        self.side = Sidebar(session, self)
        self.home = Home(session, self)
        self.notes = Notes(session, self)
        self.runs = Runs(session, self)
        self.views: dict[str, QWidget] = {
            "Home": self.home,
            "Notes": self.notes,
            "Runs": self.runs,
            "Config": Config(session, self),
        }
        self.line = Line(session, self)
        self.line.arrow.connect(self.arrow)
        self.setFocusProxy(self.line)
        session.opened.connect(self.follow)
        self.follow()

    def follow(self) -> None:
        """Show the view the session is on. The command line has the keys, except in a note."""
        view = self.session.view
        if view != "Notes":
            self.notes.save()
        for name, widget in self.views.items():
            widget.setVisible(name == view)
        (self.notes if view == "Notes" and self.session.note else self.line).setFocus()

    def arrow(self, by: int) -> None:
        """Up, down, or Enter on an empty line (0). What they move over depends on the view."""
        view = self.session.view
        if view == "Home" and by:
            self.session.move_choice(by)
        elif view == "Runs":
            self.runs.arrow(by)
        elif view == "Notes" and by < 0:
            self.notes.setFocus()

    def open(self) -> None:
        """Always on Home, with nothing picked. A half-typed line is still there."""
        self.session.picked = 0
        self.show()
        self.session.show("Home")

    def close_window(self) -> None:
        self.notes.save()
        self.hide()

    def draw(self, c: Canvas) -> None:
        body = QRectF(self.rect()).adjusted(SHADOW, SHADOW, -SHADOW, -SHADOW)
        for i in range(SHADOW, 0, -2):
            shade = QColor(0, 0, 0, round(9 * (1 - i / SHADOW)) + 1)
            c.box(body.adjusted(-i, -i + 8, i, i + 8), shade, RADIUS + i)
        c.box(body.adjusted(-0.5, -0.5, 0.5, 0.5), c.theme.side, RADIUS, c.theme.line)
        c.box(self.panel().adjusted(-0.5, -4.5, 0.5, 0.5), c.theme.page, 7, c.theme.line)

    def panel(self) -> QRectF:
        edge = SHADOW + EDGE
        return QRectF(self.rect()).adjusted(SHADOW + WIDTH, edge + 4, -edge, -edge)

    def resizeEvent(self, event: QResizeEvent) -> None:
        del event
        body, panel = self.rect().adjusted(SHADOW, SHADOW, -SHADOW, -SHADOW), self.panel()
        self.side.setGeometry(body.x(), body.y(), WIDTH, body.height())
        for widget in self.views.values():
            widget.setGeometry(panel.adjusted(0, 0, 0, -BAR).toRect())
        self.line.setGeometry(panel.adjusted(0, panel.height() - BAR, 0, 0).toRect())

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """What works in every view. The widgets pass on the keys they don't use."""
        session, key = self.session, event.key()
        if key == Qt.Key.Key_Escape:
            if session.view == "Home":
                session.closed.emit()
            else:
                session.show("Home")
        elif not event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            event.ignore()
        elif key == Qt.Key.Key_K:
            self.line.setFocus()
        elif key == Qt.Key.Key_N:
            session.add_note()
        elif key == Qt.Key.Key_Comma:
            session.show("Config")
        elif Qt.Key.Key_1 <= key <= Qt.Key.Key_3:
            session.show(VIEWS[key - Qt.Key.Key_1])
        else:
            event.ignore()
