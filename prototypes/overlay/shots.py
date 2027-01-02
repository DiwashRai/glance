"""Pictures of each design, reached with real key presses on the pretend desktop."""

from __future__ import annotations

from pathlib import Path

from desktop import STRIP, Desktop
from overlay import HOLD_MS
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

Key, Mod = Qt.Key, Qt.KeyboardModifier
SMALL, LARGE = (1440, 900), (1920, 1080)


def focused() -> QWidget:
    widget = QApplication.focusWidget()
    assert widget, "nothing has the focus, so keys go nowhere"
    return widget


class Camera:
    def __init__(self, desktop: Desktop, folder: Path) -> None:
        self.desktop, self.folder = desktop, folder

    def begin(
        self,
        design: int = 1,
        under: str = "editor",
        day: str = "wednesday",
        size: tuple[int, int] = SMALL,
    ) -> None:
        """Nothing open, and the keyboard with the app underneath."""
        desktop, bench = self.desktop, self.desktop.bench
        bench.overlay.leave()
        bench.receipt.hide()
        desktop.resize(size[0], size[1] + STRIP)
        desktop.screen_.app = under
        bench.set_day(day)
        QApplication.processEvents()
        desktop.screen_.setFocus()
        QTest.keyClick(focused(), Key(Key.Key_0 + design), Mod.ControlModifier)

    def space(self) -> None:
        """Ctrl+Space goes down. Ctrl stays down until it's let go."""
        QTest.keyPress(focused(), Key.Key_Space, Mod.ControlModifier)

    def let_go(self) -> None:
        QTest.keyRelease(focused(), Key.Key_Control)

    def tap(self) -> None:
        self.space()
        self.let_go()

    def hold(self) -> None:
        self.space()
        QTest.qWait(HOLD_MS + 50)

    def type(self, *lines: str) -> None:
        """Each line but the last is followed by Enter."""
        for line in lines[:-1]:
            QTest.keyClicks(focused(), line)
            self.press(Key.Key_Return)
        QTest.keyClicks(focused(), lines[-1])

    def press(self, *keys: Qt.Key) -> None:
        for key in keys:
            QTest.keyClick(focused(), key)

    def save(self, name: str) -> None:
        QApplication.processEvents()
        self.desktop.screen_.grab().save(str(self.folder / f"{name}.png"))


def take(desktop: Desktop, folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    QApplication.processEvents()
    camera = Camera(desktop, folder)
    camera.begin()
    camera.save("0-before-it-is-summoned")
    pause(camera)
    switcher(camera)
    caption(camera)


def pause(camera: Camera) -> None:
    camera.begin(1)
    camera.tap()
    camera.save("1-pause-a-open")
    camera.begin(1, "document")
    camera.tap()
    camera.save("1-pause-b-over-a-white-page")
    camera.begin(1, "busy page", "friday")
    camera.tap()
    camera.type("Wording agreed next thu")
    camera.save("1-pause-c-typing-a-deadline")
    camera.begin(1)
    camera.tap()
    camera.type("steps 4", "Ask Tom which tables", "Export a small copy", "Strip the names out")
    camera.save("1-pause-d-breaking-a-task-down")
    camera.begin(1, "editor", "messy", LARGE)
    camera.tap()
    camera.type("top 12")
    camera.save("1-pause-e-long-queue-1080p")
    camera.begin(1, "document")
    camera.tap()
    camera.type("notes scratch")
    camera.press(Key.Key_Return)
    camera.save("1-pause-f-a-note")


def switcher(camera: Camera) -> None:
    camera.begin(2)
    camera.hold()
    camera.save("2-switcher-a-open-held")
    camera.let_go()
    camera.begin(2, "document")
    for _ in range(4):
        camera.space()
    camera.save("2-switcher-b-three-taps-along-white-page")
    camera.let_go()
    camera.save("2-switcher-c-let-go")
    camera.begin(2, "busy page")
    camera.tap()
    camera.type("Wording signed off by fri")
    camera.save("2-switcher-d-typing-a-deadline")
    camera.begin(2, "editor", "messy", LARGE)
    camera.tap()
    camera.press(Key.Key_Right, Key.Key_Right, Key.Key_Right)
    camera.save("2-switcher-e-long-queue-1080p")


def caption(camera: Camera) -> None:
    camera.begin(3)
    camera.tap()
    camera.save("3-caption-a-open")
    camera.begin(3, "document")
    camera.tap()
    camera.type("switch 3")
    camera.save("3-caption-b-typing-switch-white-page")
    camera.begin(3, "busy page")
    camera.tap()
    camera.type("Wording signed off by fri")
    camera.save("3-caption-c-typing-a-deadline")
    camera.begin(3, "document")
    camera.hold()
    camera.save("3-caption-d-held-shows-everything")
    camera.let_go()
    camera.begin(3)
    camera.tap()
    camera.type("note ask Priya who signs off the wording")
    camera.save("3-caption-e-typing-a-note")
    camera.begin(3, "busy page", "messy", LARGE)
    camera.tap()
    camera.press(Key.Key_Down, Key.Key_Down, Key.Key_Down)
    camera.save("3-caption-f-long-queue-1080p")
