"""Settings: an ordinary window with a title bar. It's the one part that is an application."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeyEvent
from reused import Canvas, Config, Session


class Settings(Config):
    def __init__(self, session: Session) -> None:
        super().__init__(session)
        self.setWindowTitle("Glance settings")
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.resize(960, 660)

    def present(self) -> None:
        self.show()
        self.raise_()
        self.activateWindow()

    def draw(self, c: Canvas) -> None:
        c.p.fillRect(self.rect(), c.theme.page)
        super().draw(c)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.close()
