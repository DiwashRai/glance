"""What the views share: the desk, which view is open, undo, and the folder of notes."""

from __future__ import annotations

import copy
import time
from collections.abc import Callable
from pathlib import Path

from desk import NUMBER, Desk, Task
from look import DARK, LIGHT, Theme
from PySide6.QtCore import QObject, Signal

VIEWS = ("Work", "Plan", "Notes", "Runs", "Settings")


class Session(QObject):
    changed = Signal()
    note_opened = Signal()
    closed = Signal()

    def __init__(self, desk: Desk, notes: Path) -> None:
        super().__init__()
        self.notes = notes
        self.theme: Theme = DARK
        self.view = "Work"
        self.note = ""  # the open note's file name
        self.message = ""
        self.listed: list[str] = []
        self.list_notes()
        self.picked = 0  # the run a click in the sidebar asked for
        self.load(desk)

    def load(self, desk: Desk) -> None:
        self.desk = desk
        self.before: list[Desk] = []
        self.message = ""
        self.zero = time.monotonic() - desk.moment
        self.changed.emit()

    def tick(self) -> None:
        minute, seconds = int(self.desk.moment // 60), self.desk.seconds_left()
        self.desk.advance(time.monotonic() - self.zero)
        moving = any(not run.ended for run in self.desk.runs)
        if moving or seconds or minute != int(self.desk.moment // 60):
            self.changed.emit()

    def act(self, message: str, change: Callable[[], object]) -> None:
        self.before.append(copy.deepcopy(self.desk))
        self.message = message
        change()
        self.changed.emit()

    def can_undo(self) -> bool:
        return bool(self.before)

    def undo(self) -> None:
        if self.before:
            self.desk = self.before.pop()
            self.message = "Undone" if self.before else ""
            self.desk.advance(time.monotonic() - self.zero)
            self.changed.emit()

    def show(self, view: str) -> None:
        if view != self.view:
            self.list_notes()
        self.view = view
        if view == "Notes" and self.note not in self.listed:
            self.note = next(iter(self.listed), "")
        if view == "Notes":
            self.note_opened.emit()
        self.changed.emit()

    def toggle_theme(self) -> None:
        self.theme = LIGHT if self.theme is DARK else DARK
        self.changed.emit()

    def toggle_timer(self) -> None:
        desk = self.desk
        desk.timer_ends = 0 if desk.timer_ends else desk.moment + desk.timer_minutes * 60
        self.changed.emit()

    # Notes

    def list_notes(self) -> None:
        """The .md files in the folder, the last changed first. Read when a view opens, not as I
        type, so the list doesn't reorder under the pointer."""
        files = [path for path in self.notes.glob("*.md") if path.is_file()]
        self.listed = [p.name for p in sorted(files, key=lambda p: (-p.stat().st_mtime, p.name))]

    def open_note(self, name: str) -> None:
        self.note = name
        self.show("Notes")

    def add_note(self) -> None:
        """An empty note, named so that nothing has to be decided before typing."""
        self.list_notes()
        taken = set(self.listed)
        name = next(n for i in range(1, 1000) if (n := f"note {i}.md") not in taken)
        (self.notes / name).touch()
        self.list_notes()
        self.open_note(name)

    def note_for(self, task: Task) -> str:
        """The note whose name has the task's number in it, so nothing has to be linked by hand."""
        numbers = set(NUMBER.findall(task.title))
        return next((n for n in self.listed if numbers & set(NUMBER.findall(n))), "")
