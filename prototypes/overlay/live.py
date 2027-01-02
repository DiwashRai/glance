"""The overlay over the owner's own desktop, as real windows.

A small ordinary window says which shortcut it got, picks the design and the made-up day, and
quits the whole thing when it's closed. It isn't part of any design.
"""

from __future__ import annotations

from bench import Bench
from overlay import Overlay
from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QCloseEvent, QCursor, QGuiApplication
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)
from reused import STATES, Session
from winkey import WinKey

KIND = Qt.WindowType
OVER = KIND.FramelessWindowHint | KIND.WindowStaysOnTopHint | KIND.Tool  # no taskbar button


def work() -> QRect:
    """The screen the mouse is on, without its taskbar."""
    screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
    return screen.availableGeometry()


def float_over(widget: QWidget, extra: Qt.WindowType = KIND.Widget) -> None:
    widget.setWindowFlags(OVER | extra)
    widget.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    widget.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)  # a held look takes nothing
    widget.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)


class Live(QWidget):
    def __init__(self, session: Session, overlays: list[Overlay]) -> None:
        super().__init__()
        self.setWindowTitle("Glance overlay prototype")
        for overlay in overlays:
            float_over(overlay)
        self.bench = Bench(session, overlays, work)
        float_over(
            self.bench.receipt, KIND.WindowTransparentForInput | KIND.WindowDoesNotAcceptFocus
        )
        self.key = WinKey(lambda: self.bench.summon.pressed(), lambda: self.bench.summon.released())
        app = QApplication.instance()
        assert app
        app.installNativeEventFilter(self.key)
        self.lay_out(self.key.claim())

    def lay_out(self, key: str) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 16, 20, 16)
        outer.setSpacing(12)
        words = f"{key} opens and closes the overlay. Hold it for a look."
        if key and key != "Ctrl+Space":
            words += "\nCtrl+Space is taken, most likely by the glance that's running."
        if not key:
            words = "No shortcut was free. Use the button, or Ctrl+Space while this window is open."
        outer.addWidget(QLabel(words))
        row, self.group = QHBoxLayout(), QButtonGroup(self)
        for i, overlay in enumerate(self.bench.overlays):
            button = QRadioButton(f"{i + 1}  {overlay.name}")
            button.setChecked(not i)
            self.group.addButton(button, i)
            row.addWidget(button)
        self.group.idClicked.connect(self.bench.pick)
        self.bench.switched = self.follow
        outer.addLayout(row)
        row, self.days = QHBoxLayout(), QComboBox()
        self.days.addItems(list(STATES))
        self.days.textActivated.connect(self.bench.set_day)
        row.addWidget(QLabel("Made-up day"))
        row.addWidget(self.days)
        row.addStretch()
        opens, quits = QPushButton("Open"), QPushButton("Quit")
        opens.clicked.connect(self.bench.tap)
        quits.clicked.connect(self.close)
        row.addWidget(opens)
        row.addWidget(quits)
        outer.addLayout(row)
        outer.addWidget(QLabel("The tasks and notes are made up, and nothing is saved."))

    def follow(self) -> None:
        """Ctrl+1 and F7 work in the overlay too, so this may be behind."""
        self.group.button(self.bench.overlays.index(self.bench.overlay)).setChecked(True)
        self.days.setCurrentText(self.bench.day)

    def closeEvent(self, event: QCloseEvent) -> None:
        self.key.give_back()
        super().closeEvent(event)
        QApplication.quit()
