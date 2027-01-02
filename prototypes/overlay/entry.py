"""The command line, and what happens when Enter is pressed: the line is done and the overlay goes.

The keys and the typing are the current design's (`Line`). What's new is here: an overlay leaves
once it has done what I came for, and Shift+Enter keeps it, for when I'm planning.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from PySide6.QtCore import QEvent, QObject, QRectF, Qt, Signal
from PySide6.QtGui import QKeyEvent, QResizeEvent
from PySide6.QtWidgets import QWidget
from reused import (
    BREAKING,
    DUE,
    PICKED,
    STEP,
    Canvas,
    Deadline,
    Line,
    Session,
    Task,
    font,
    metrics,
    read,
)

Key, Mod = Qt.Key, Qt.KeyboardModifier
ENTERS = (Key.Key_Return, Key.Key_Enter)
TEXT = 24  # from the prompt sign to the text
HELP_WORDS = ("?", "help")
IN_A_NOTE = (("Ctrl K", "to this line"), ("Ctrl ↵", "ticks a box"), ("Esc", "back to the tasks"))
IN_RUNS = (("run unit", "starts one"), ("clear", "the finished ones"), ("Esc", "back to the tasks"))

type Hints = tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class Keys:
    """The keys worth showing under the line, for each thing I can be in the middle of."""

    idle: Hints
    picked: Hints = (*PICKED, ("Alt ↑ ↓", "move it"))
    breaking: Hints = BREAKING
    step: Hints = STEP

    def sideways(self) -> Keys:
        """The same, in a design whose steps run from left to right."""
        return replace(self, breaking=turned(self.breaking), step=turned(self.step))


def turned(hints: Hints) -> Hints:
    return tuple((key.replace("↑ ↓", "← →"), name) for key, name in hints)


class Entry(Line):
    went = Signal(str)  # the line was carried out, and this is what it did
    tab = Signal()
    sideways = Signal(int)

    def __init__(self, session: Session, size: int, parent: QWidget | None = None) -> None:
        super().__init__(session, parent)
        self.size_ = size
        self.field.setFont(font(size))
        self.across = ""  # what runs from left to right here: "steps", or "tasks" and steps too

    def resizeEvent(self, event: QResizeEvent) -> None:
        del event
        self.field.setGeometry(TEXT, 0, self.width() - TEXT, self.height())

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        pressed = isinstance(event, QKeyEvent) and event.type() == QEvent.Type.KeyPress
        if watched is self.field and isinstance(event, QKeyEvent) and pressed and self.took(event):
            return True
        return super().eventFilter(watched, event)

    def took(self, event: QKeyEvent) -> bool:
        session, key, typed = self.session, Key(event.key()), bool(self.field.text())
        by = {Key.Key_Up: -1, Key.Key_Left: -1, Key.Key_Down: 1, Key.Key_Right: 1}.get(key, 0)
        if key in ENTERS:
            self.enter(stay=bool(event.modifiers() & Mod.ShiftModifier))
        elif self.took_across(key, by, typed, bool(event.modifiers() & Mod.AltModifier)):
            return True
        elif key == Key.Key_Tab and not typed:
            self.tab.emit()
        elif key in (Key.Key_Up, Key.Key_Down) and event.modifiers() & Mod.AltModifier:
            if session.breaking():
                return False
            self.shift_row(by)
        else:
            return False
        return True

    def took_across(self, key: Qt.Key, by: int, typed: bool, alt: bool) -> bool:
        """Left and Right over what's drawn left to right. In typed words they're the cursor's."""
        session = self.session
        if key not in (Key.Key_Left, Key.Key_Right) or typed and not alt:
            return False
        if session.breaking() and self.across:
            session.shift_step(by) if alt else session.move_choice(by)
        elif self.across != "tasks":
            return False
        elif alt:
            self.shift_row(by)
        else:
            self.sideways.emit(by)
        return True

    def shift_row(self, by: int) -> None:
        """Alt+Up and Alt+Down move the picked task in the queue."""
        desk, task = self.session.desk, self.session.chosen()
        if isinstance(task, Task) and task in desk.queue:
            to = max(0, min(desk.queue.index(task) + by, len(desk.queue) - 1))
            self.session.act(f"Now row {to + 1}", lambda: desk.move(task, to))

    def enter(self, stay: bool = False) -> None:
        session = self.session
        if session.breaking() or session.view != "Home" and not session.text:
            session.enter()
            return
        chosen = session.chosen()
        made = session.reading or (read("switch", session.desk, chosen) if chosen else None)
        if session.text.strip() in HELP_WORDS:
            return  # the words are showing already
        session.enter()
        if made and (made.act or made.note or made.undo) and not stay:
            self.went.emit(session.message)

    def draw(self, c: Canvas) -> None:
        theme, session, middle = c.theme, self.session, self.height() / 2
        here = self.field.hasFocus()
        c.text(2, middle, "›", theme.ink if here else theme.soft, self.size_)
        if not session.text:
            words = self.asks() if here else "Add a task, or say what to do"
            room = self.width() - TEXT
            c.text(TEXT + 3, middle, words, theme.faint, self.size_, room=room)
        elif session.reading:
            text, measure = session.text, metrics(self.size_)
            lead = len(text) - len(text.lstrip())
            zero = self.field.cursorRect().center().x() + self.field.x()
            zero -= measure.horizontalAdvance(text[: self.field.cursorPosition()])
            for start, end in session.reading.words:
                left = zero + measure.horizontalAdvance(text[: start + lead])
                wide = measure.horizontalAdvance(text[start + lead : end + lead])
                box = QRectF(left - 3, middle - self.size_ * 0.8, wide + 7, self.size_ * 1.6)
                c.box(box, theme.chip, 4)


def answer(session: Session, keys: Keys) -> tuple[str, bool, Hints]:
    """What Enter will do, whether it can, and the keys worth knowing right now."""
    made, item = session.reading, session.chosen()
    if session.text.strip() in HELP_WORDS:
        return "", False, ()
    if made:
        keeps = made.act or made.note or made.undo
        stays = session.breaking() or not keeps
        return made.says, made.works(), () if stays else (("⇧ ↵", "and stay"),)
    if session.message and not session.breaking():
        return session.message, False, (("Ctrl Z", "undo"),) if session.before else ()
    if session.breaking():
        return "", False, keys.step if session.step >= 0 else keys.breaking
    if item:
        return "", False, DUE if isinstance(item, Deadline) else keys.picked
    hints = {"Notes": IN_A_NOTE, "Runs": IN_RUNS}.get(session.view, keys.idle)
    return "", False, (*hints, ("Ctrl Z", "undo")) if session.before else hints


def hints_wide(hints: Hints, size: int) -> float:
    wide = 0.0
    for key, name in hints:
        wide += max(18.0, metrics(11).horizontalAdvance(key) + 10) + 6
        wide += metrics(size).horizontalAdvance(name) + 16 if name else 0
    return wide


def draw_hints(c: Canvas, x: float, middle: float, hints: Hints, size: int) -> float:
    for key, name in hints:
        x = c.key(x, middle, key) + 6
        x = c.text(x, middle, name, c.theme.faint, size) + 16 if name else x
    return x


def draw_answer(
    c: Canvas, session: Session, x: float, middle: float, right: float, keys: Keys, size: int = 15
) -> None:
    says, works, hints = answer(session, keys)
    if works:
        x = c.key(x, middle, "↵") + 9
    if says:
        shade = c.theme.ink if works else c.theme.text
        room = right - x - hints_wide(hints, size - 2) - 20
        x = c.text(x, middle, says, shade, size, room=room) + 20
    draw_hints(c, x, middle, hints, size - 2)
