"""What the views share: the desk, the view that's open, the typed line, undo, and the notes."""

from __future__ import annotations

import copy
import time
from collections.abc import Callable
from pathlib import Path

from commands import Reading, read, read_step
from desk import Desk, Item, Task
from look import DARK, LIGHT, Theme
from PySide6.QtCore import QObject, Signal

VIEWS = ("Home", "Notes", "Runs", "Config")
SCRATCH = "scratch.md"


class Session(QObject):
    changed = Signal()
    opened = Signal()  # a view was asked for, even if it's the one that's open
    note_opened = Signal()
    note_leaving = Signal()  # the file is about to change under the editor
    note_changed = Signal()
    closed = Signal()

    def __init__(self, desk: Desk, notes: Path) -> None:
        super().__init__()
        self.notes = notes
        self.theme: Theme = DARK
        self.view = "Home"
        self.note = ""  # the open note's file name
        self.listed: list[str] = []
        self.list_notes()
        self.run = 0  # the selected row in Runs
        self.load(desk)

    def load(self, desk: Desk) -> None:
        self.desk = desk
        self.before: list[Desk] = []
        self.message, self.text, self.picked = "", "", 0
        self.close_steps()
        self.reading: Reading | None = None
        self.zero = time.monotonic() - desk.moment
        self.changed.emit()

    def tick(self) -> None:
        minute, seconds = int(self.desk.moment // 60), self.desk.seconds_left()
        self.desk.advance(time.monotonic() - self.zero)
        moving = any(not run.ended for run in self.desk.runs)
        if moving or seconds or minute != int(self.desk.moment // 60):
            self.changed.emit()

    # The command line

    def chosen(self) -> Item | None:
        """The row picked with the arrows or the mouse. Only Home has rows to pick."""
        if self.view != "Home":
            return None
        return next((item for item in self.desk.items() if item.id == self.picked), None)

    def choose(self, item: Item | None) -> None:
        self.picked = item.id if item else 0
        self.type(self.text)

    def move_choice(self, by: int) -> None:
        """Down from nothing is the first row, and up from the first row is nothing again."""
        task = self.breaking()
        if task:
            self.pick_step(max(-1, min(self.step + by, len(task.steps) - 1)))
            return
        items = self.desk.items()
        at = next((i for i, item in enumerate(items) if item.id == self.picked), -1)
        to = min(at + by, len(items) - 1)
        self.choose(items[to] if to >= 0 else None)

    def type(self, text: str) -> None:
        self.text = text
        if text:
            self.message = ""
        task = self.breaking()
        if task:
            self.step = min(self.step, len(task.steps) - 1)
            self.reading = read_step(text, task, self.step)
        else:
            self.reading = read(text, self.desk, self.chosen(), self.listed)
        self.changed.emit()

    def enter(self) -> None:
        """Do what the reading says. A line that can't be done stays, to be put right."""
        if self.breaking() and not self.reading:
            self.stop_breaking()
            return
        chosen = self.chosen()
        made = self.reading or (read("switch", self.desk, chosen) if chosen else None)
        if not made or not made.works():
            return
        if made.step and self.breaking() and self.step >= 0:
            self.step = made.step_at  # the next one goes under this one
        self.text = ""
        if made.open:
            self.break_down(made.open)
        elif made.undo:
            self.undo()
        elif made.note:
            self.jot(made.note)
        elif made.go:
            view, _, note = made.go.partition("/")
            self.open_note(note) if note else self.show(view)
        elif made.act:
            self.act(made.said, made.act)

    def act(self, message: str, change: Callable[[], object]) -> None:
        self.before.append(copy.deepcopy(self.desk))
        change()
        self.message = message
        self.choose(self.chosen())

    def undo(self) -> None:
        if self.before:
            self.desk = self.before.pop()
            self.desk.advance(time.monotonic() - self.zero)
            self.message = "Undone"
        else:
            self.message = "Nothing to undo"
        self.choose(self.chosen())

    # Breaking a task down: the line takes one step after another until I say that's all

    def close_steps(self) -> None:
        self.unfolded, self.step = 0, -1  # the task that's open, and the step picked in it

    def breaking(self) -> Task | None:
        desk = self.desk
        tasks = [*([desk.active] if desk.active else []), *desk.queue]
        return next((task for task in tasks if task.id == self.unfolded), None)

    def break_down(self, task: Task, step: int = -1) -> None:
        self.unfolded, self.step, self.picked = task.id, step, task.id
        self.message = ""
        self.type(self.text)

    def stop_breaking(self) -> None:
        self.close_steps()
        self.message = ""
        self.type("")

    def pick_step(self, step: int) -> None:
        self.step = step
        self.type(self.text)

    def tick_step(self, task: Task, at: int) -> None:
        step = task.steps[at]
        said = "Step open again" if step.done else "Step done"
        self.act(said, lambda: setattr(step, "done", not step.done))

    def drop_step(self) -> None:
        task, at = self.breaking(), self.step
        if task and at >= 0:
            self.act("Step dropped", lambda: task.steps.pop(at))

    def shift_step(self, by: int) -> None:
        task, at = self.breaking(), self.step
        if task and at >= 0 and 0 <= at + by < len(task.steps):
            self.step = at + by
            self.act("Step moved", lambda: task.steps.insert(at + by, task.steps.pop(at)))

    # The views

    def show(self, view: str) -> None:
        if view != self.view:
            self.list_notes()
        self.view, self.message, self.run = view, "", 0
        self.close_steps()
        if view == "Notes":
            if self.note not in self.listed:
                self.note = next(iter(self.listed), "")
            self.note_opened.emit()
        self.type(self.text)
        self.opened.emit()

    def toggle_theme(self) -> None:
        self.theme = LIGHT if self.theme is DARK else DARK
        self.changed.emit()

    # Notes

    def list_notes(self) -> None:
        """The .md files in the folder, the last changed first. Read when a view opens, not as I
        type, so the list doesn't reorder under the pointer."""
        files = [path for path in self.notes.glob("*.md") if path.is_file()]
        self.listed = [p.name for p in sorted(files, key=lambda p: (-p.stat().st_mtime, p.name))]

    def open_note(self, name: str) -> None:
        path = self.notes / name
        if not path.exists():
            path.touch()
        self.list_notes()
        self.note = name
        self.show("Notes")

    def add_note(self) -> None:
        """An empty note, named so that nothing has to be decided before typing."""
        self.list_notes()
        taken = set(self.listed)
        self.open_note(next(n for i in range(1, 1000) if (n := f"note {i}.md") not in taken))

    def jot(self, words: str) -> None:
        """Add a line to the scratch note without leaving the view."""
        self.note_leaving.emit()
        path = self.notes / SCRATCH
        old = path.read_bytes().decode("utf-8") if path.is_file() else ""
        end = "\r\n" if "\r\n" in old else "\n"
        path.write_bytes(
            f"{old}{end if old and not old.endswith(end) else ''}{words}{end}".encode()
        )
        self.note_changed.emit()
        self.message = f"Added to {SCRATCH}"
        self.changed.emit()
