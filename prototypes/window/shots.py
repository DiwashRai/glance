"""Pictures of every view and the states worth looking at, reached with real key presses."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget
from sample import STATES

if TYPE_CHECKING:
    from main import Desktop

Key = Qt.Key


def focused() -> QWidget:
    widget = QApplication.focusWidget()
    assert widget, "nothing has the focus, so keys go nowhere"
    return widget


def press(*keys: Key, held: Qt.KeyboardModifier = Qt.KeyboardModifier.NoModifier) -> None:
    for key in keys:
        QTest.keyClick(focused(), key, held)


def type_text(words: str) -> None:
    QTest.keyClicks(focused(), words)


def take(desktop: Desktop, folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    session = desktop.session

    def begin(day: str) -> None:
        session.load(STATES[day]())
        desktop.window_.open()

    def save(name: str) -> None:
        QApplication.processEvents()
        desktop.grab().save(str(folder / f"{name}.png"))

    begin("wednesday")
    save("01-home")
    type_text("switch 3")
    save("02-switching")
    press(Key.Key_Return)
    save("03-switched")
    begin("wednesday")
    type_text("Wording signed off by fri")
    save("04-adding-a-deadline")
    begin("wednesday")
    type_text("Ask Mia about the logs")
    save("05-adding-a-task")
    begin("wednesday")
    type_text("done tom")
    save("06-two-fit")
    begin("wednesday")
    press(Key.Key_Down, Key.Key_Down, Key.Key_Down)
    save("07-row-picked")
    begin("wednesday")
    type_text("steps 4")
    press(Key.Key_Return)
    for words in ("Ask Tom which tables", "Export a small copy"):
        type_text(words)
        press(Key.Key_Return)
    type_text("Strip the names out")
    save("07b-breaking-down-a-queued-task")
    press(Key.Key_Return, Key.Key_Return)
    save("07c-folded-again")
    begin("wednesday")
    press(Key.Key_Right, Key.Key_Down, Key.Key_Down, Key.Key_Down)
    save("07d-changing-the-active-tasks-steps")
    begin("morning")
    save("08-nothing-active")
    begin("friday")
    save("09-friday")
    begin("messy")
    save("10-long-queue")
    begin("monday")
    save("11-monday")
    begin("empty")
    save("12-empty")
    begin("wednesday")
    type_text("notes scratch")
    press(Key.Key_Return)
    save("13-notes")
    press(Key.Key_K, held=Qt.KeyboardModifier.ControlModifier)
    type_text("run unit")
    save("14-command-from-notes")
    press(Key.Key_Return)
    type_text("runs")
    press(Key.Key_Return)
    save("15-runs")
    type_text("config")
    press(Key.Key_Return)
    save("16-config")
    session.toggle_theme()
    begin("wednesday")
    save("17-home-light")
    session.toggle_theme()
