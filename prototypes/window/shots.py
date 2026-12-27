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
    save("01-work")
    press(Key.Key_Down, Key.Key_Down)
    save("02-work-row-selected")
    press(Key.Key_Up, Key.Key_Up, Key.Key_Right)
    save("03-work-steps-open")
    begin("wednesday")
    press(Key.Key_A)
    type_text("get the wording signed off fri")
    save("04-work-adding")
    begin("interrupted")
    save("05-work-after-interruption")
    begin("morning")
    save("06-work-morning")
    begin("friday")
    save("07-work-friday")
    begin("messy")
    save("08-work-messy")
    begin("empty")
    save("09-work-empty")
    begin("monday")
    press(Key.Key_P)
    save("10-plan-monday")
    press(Key.Key_3, Key.Key_5, Key.Key_X, Key.Key_4)
    save("11-plan-monday-part-done")
    begin("friday")
    press(Key.Key_P)
    save("12-plan-friday")
    begin("wednesday")
    session.show("Notes")
    session.open_note("scratch.md")
    save("13-notes")
    session.show("Runs")
    save("14-runs")
    session.show("Settings")
    save("15-settings")
    session.toggle_theme()
    session.show("Work")
    save("16-work-light")
    session.toggle_theme()
