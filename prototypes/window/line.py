"""The command line: the same place in every view. Under it, what Enter will do."""

from __future__ import annotations

from canvas import Canvas, Surface
from commands import Reading
from desk import Task
from look import BODY, INSET, NEXT, SMALL, font, metrics
from PySide6.QtCore import QEvent, QObject, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QKeyEvent, QPalette, QResizeEvent
from PySide6.QtWidgets import QLineEdit, QWidget
from session import Session

ALT = Qt.KeyboardModifier.AltModifier
CTRL = Qt.KeyboardModifier.ControlModifier
FIELD = 48
LEFT = INSET + 22
HINTS = {
    "Home": (("↑ ↓", "pick a row"), ("?", "what you can type")),
    "Notes": (("↑", "back to the note"), ("notes demo", "opens that one"), ("Esc", "home")),
    "Runs": (("↑ ↓", "pick a run"), ("run unit", "starts one"), ("Esc", "home")),
    "Config": (("Esc", "home"),),
}
PICKED = (
    ("↵", "start it"),
    ("done", ""),
    ("top", ""),
    ("by fri", ""),
    ("drop", ""),
    ("→", "steps"),
)
DUE = (("↵", "start it"), ("done", ""), ("to mon", "moves it"), ("drop", ""))

BREAKING = (("↵", "that's all"), ("↑ ↓", "pick a step"), ("Ctrl Z", "undo"))
STEP = (
    ("Space", "tick it"),
    ("Del", "drop it"),
    ("Alt ↑ ↓", "move it"),
    ("type", "add one below"),
    ("↵", "that's all"),
)


class Line(Surface):
    arrow = Signal(int)

    def __init__(self, session: Session, parent: QWidget | None = None) -> None:
        super().__init__(session, parent)
        self.field = QLineEdit(self)
        self.field.setFrame(False)
        self.field.setFont(font(NEXT))
        self.field.setTextMargins(0, 0, 0, 0)
        self.field.installEventFilter(self)
        self.field.textChanged.connect(self.typed)
        self.field.cursorPositionChanged.connect(self.update)
        self.setFocusProxy(self.field)
        session.changed.connect(self.follow)
        self.follow()

    def typed(self, text: str) -> None:
        if text != self.session.text:
            self.session.type(text)

    def follow(self) -> None:
        if self.field.text() != self.session.text:
            self.field.setText(self.session.text)
        theme, palette = self.session.theme, QPalette()
        if self.field.palette().color(QPalette.ColorRole.Text) != theme.ink:
            palette.setColor(QPalette.ColorRole.Base, QColor(0, 0, 0, 0))
            palette.setColor(QPalette.ColorRole.Text, theme.ink)
            palette.setColor(QPalette.ColorRole.Highlight, theme.chip)
            palette.setColor(QPalette.ColorRole.HighlightedText, theme.ink)
            self.field.setPalette(palette)

    def resizeEvent(self, event: QResizeEvent) -> None:
        del event
        self.field.setGeometry(LEFT, 1, self.width() - LEFT - INSET, FIELD - 1)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is not self.field:
            return False
        if event.type() in (QEvent.Type.FocusIn, QEvent.Type.FocusOut):
            self.update()
        if not isinstance(event, QKeyEvent) or event.type() != QEvent.Type.KeyPress:
            return False
        key, typed = event.key(), bool(self.field.text())
        if self.step_key(event, typed):
            return True
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.session.enter() if typed or self.session.view == "Home" else self.arrow.emit(0)
        elif key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            self.arrow.emit(1 if key == Qt.Key.Key_Down else -1)
        elif key == Qt.Key.Key_Escape and typed:
            self.session.type("")
        elif key == Qt.Key.Key_Escape and self.session.chosen():
            self.session.choose(None)
        elif key == Qt.Key.Key_Z and not typed and event.modifiers() == CTRL:
            self.session.undo()
        else:
            return False
        return True

    def step_key(self, event: QKeyEvent, typed: bool) -> bool:
        """The keys that open a task's steps, and work on them once it's open."""
        session, key = self.session, event.key()
        task = session.breaking()
        if task and event.modifiers() & ALT and key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            session.shift_step(1 if key == Qt.Key.Key_Down else -1)
        elif typed or session.view != "Home":
            return False
        elif not task:
            item = session.chosen() or session.desk.active
            if key != Qt.Key.Key_Right or not isinstance(item, Task):
                return False
            session.break_down(item)
        elif key in (Qt.Key.Key_Left, Qt.Key.Key_Escape):
            session.stop_breaking()
        elif key == Qt.Key.Key_Space and session.step >= 0:
            session.tick_step(task, session.step)
        elif key == Qt.Key.Key_Delete:
            session.drop_step()
        else:
            return False
        return True

    def draw(self, c: Canvas) -> None:
        theme, session = c.theme, self.session
        c.rule(0, self.width(), 0)
        middle = FIELD / 2
        here = self.field.hasFocus()
        c.text(INSET, middle, "›", theme.ink if here else theme.faint, NEXT)
        made = session.reading
        if session.text:
            if made:
                self.mark(c, made, middle)
        else:
            c.text(
                LEFT + 3, middle, self.asks(), theme.faint, NEXT, room=self.width() - LEFT - INSET
            )
        self.answer(c, made, FIELD + 10)

    def asks(self) -> str:
        task, chosen = self.session.breaking(), self.session.chosen()
        if task:
            return f"{'Next' if task.steps else 'First'} step for “{task.title}”"
        if chosen:
            return f"What about “{chosen.title}”?"
        away = "" if self.field.hasFocus() else "Ctrl K   "
        return away + "Add a task, or say what to do"

    def mark(self, c: Canvas, made: Reading, middle: float) -> None:
        """A box behind the words it took as a command or a day. The rest is the title."""
        text, measure = self.session.text, metrics(NEXT)
        lead = len(text) - len(text.lstrip())
        at = self.field.cursorRect().center().x() + self.field.x()
        zero = at - measure.horizontalAdvance(text[: self.field.cursorPosition()])
        for start, end in made.words:
            left = zero + measure.horizontalAdvance(text[: start + lead])
            wide = measure.horizontalAdvance(text[start + lead : end + lead])
            c.box(QRectF(left - 3, middle - 12, wide + 7, 24), c.theme.chosen, 4)

    def answer(self, c: Canvas, made: Reading | None, y: float) -> None:
        """What Enter will do, else what it just did, else what there is to press."""
        theme, session, right = c.theme, self.session, self.width() - INSET
        if made:
            works = made.works()
            x = c.key(LEFT, y, "↵") + 8 if works else float(LEFT)
            c.text(x, y, made.says, theme.ink if works else theme.soft, BODY, room=right - x)
        elif session.message and not session.breaking():
            x = c.text(LEFT, y, session.message, theme.soft, BODY, room=right - LEFT - 130)
            if session.before and session.message != "Undone":
                spot = QRectF(x + 10, y - 13, 100, 26)
                over = self.hit(spot, session.undo)
                end = c.key(x + 16, y, "Ctrl Z")
                c.text(end + 6, y, "undo", theme.ink if over else theme.faint, SMALL)
        else:
            item = session.chosen()
            hints = HINTS[session.view]
            if item:
                hints = DUE if item in session.desk.deadlines else PICKED
            if session.breaking():
                hints = STEP if session.step >= 0 else BREAKING
            x = float(LEFT)
            for word, name in hints:
                x = c.key(x, y, word) + 6
                x = c.text(x, y, name, theme.faint, SMALL) + 16 if name else x
