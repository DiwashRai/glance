"""The work list with the week beside it. Planning is the same list with the week opened wide.

Position in the week columns says how soon something is due, and the chip says the day in words, so
the list can be read either way. The same columns set a deadline: click one, or press its number.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import partial

from canvas import Action, Canvas, Surface
from desk import DAY, FIRST_DATE, FULL, HOUR, Step, Task, ago, clock, read_line
from look import (
    BAR,
    BODY,
    GUTTER,
    HEAD,
    INSET,
    MEDIUM,
    NEXT,
    NOW,
    REGULAR,
    SEMI,
    SMALL,
    TINY,
    font,
    metrics,
)
from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QKeyEvent, QPalette, QPen, QResizeEvent, QWheelEvent
from PySide6.QtWidgets import QLineEdit, QWidget
from rows import GROUP_GAP, Column, Row, plan_rows, undecided, week, work_rows
from session import Session

LIST = INSET + GUTTER  # the left edge of every circle
TITLE = LIST + 28  # and of every title
PLAN_HEAD = 92
HINTS = {
    "add": "What needs doing? End with a day to give it a deadline: demo 11345 fri",
    "step": "First small step",
    "left": "Where did you stop?",
    "wait": "What is it waiting on? A build number links to that run",
}


def tint(color: QColor, alpha: float) -> QColor:
    made = QColor(color)
    made.setAlphaF(alpha)
    return made


class Board(Surface):
    def __init__(self, session: Session, parent: QWidget | None = None) -> None:
        super().__init__(session, parent)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.opened: set[int] = set()  # tasks whose steps show
        self.unfolded = False
        self.chosen: tuple[str, int, int] = ("", 0, 0)
        self.index = 0
        self.offset = 0.0
        self.mode = ""  # what the text field is for, "" when it's closed
        self.target = 0
        self.field = QLineEdit(self)
        self.field.setFrame(False)
        self.field.hide()
        self.field.installEventFilter(self)
        self.field.textChanged.connect(self.update)
        self.show_default()

    # Rows and selection

    @property
    def planning(self) -> bool:
        return self.session.view == "Plan"

    def rows(self) -> list[Row]:
        desk = self.session.desk
        made = (
            plan_rows(desk, self.opened)
            if self.planning
            else work_rows(desk, self.opened, self.unfolded)
        )
        if not self.mode:
            return made
        entry = Row("field", task=self.target, height=36)
        if self.mode == "add":
            entry = Row("field", "Add", height=36, gap=0 if self.planning else 4)
            if self.planning or made[0].kind == "blank":
                return [entry, *made[1:]]
            spot = [i for i, r in enumerate(made) if r.kind in ("now", "idle", "next")][-1] + 1
            while 0 < spot < len(made) and made[spot].kind == "step":
                spot += 1
            return [*made[:spot], entry, *made[spot:]]
        after = [i for i, row in enumerate(made) if row.task == self.target]
        spot = (after[-1] if self.mode == "step" else after[0]) + 1 if after else 0
        return [*made[:spot], entry, *made[spot:]]

    def show_default(self) -> None:
        """Open on what I'm doing, or on what's next, so Enter is always the obvious move."""
        self.close_field()
        self.opened.clear()
        self.unfolded = False
        self.offset, self.index = 0, 0
        rows = [row for row in self.rows() if row.stops]
        self.chosen = rows[0].id if rows else ("", 0, 0)
        if self.planning and (open_ := undecided(self.session.desk)):
            self.chosen = ("task", open_[0], 0)
        self.reveal()
        self.update()

    def settle(self, rows: list[Row]) -> int:
        """The selected row's place. If it has gone, the row that took its place is selected."""
        for i, row in enumerate(rows):
            if row.id == self.chosen and row.stops:
                self.index = i
                return i
        stops = [i for i, row in enumerate(rows) if row.stops]
        if not stops:
            return -1
        self.index = min(stops, key=lambda i: (abs(i - self.index), i))
        self.chosen = rows[self.index].id
        return self.index

    def task(self) -> Task | None:
        self.settle(self.rows())
        kind, id, _ = self.chosen
        return self.session.desk.find(id) if kind in ("task", "step") else None

    def step_by(self, by: int) -> None:
        rows = self.rows()
        spot = self.settle(rows) + by
        while 0 <= spot < len(rows) and not rows[spot].stops:
            spot += by
        if 0 <= spot < len(rows):
            self.select(rows[spot])

    def select(self, row: Row) -> None:
        self.chosen = row.id
        self.session.message = ""
        self.reveal()
        self.session.changed.emit()

    def reveal(self) -> None:
        rows, y = self.rows(), 0
        spot = self.settle(rows)
        for i, row in enumerate(rows):
            y += row.gap
            if i == spot or (self.mode and row.kind == "field"):
                low, high = y + row.height + 12 - self.view_height(), y - GROUP_GAP
                self.offset = max(0.0, low, min(self.offset, high))
            y += row.height
        self.offset = min(self.offset, self.most())

    def most(self) -> float:
        tall = sum(row.gap + row.height for row in self.rows()) + 24
        return max(0.0, tall - self.view_height())

    def head(self) -> int:
        return PLAN_HEAD if self.planning else HEAD

    def view_height(self) -> float:
        return self.height() - self.head() - BAR

    # What the keys and clicks do

    def begin(self) -> None:
        """Enter. On what I'm doing it means "back to it", so the window goes away."""
        task, session = self.task(), self.session
        if self.chosen[0] == "fold":
            self.unfolded = not self.unfolded
            self.update()
        elif self.chosen[0] == "step":
            self.tick_step()
        elif task and task.id == session.desk.now:
            session.closed.emit()
        elif task:
            before = session.desk.active()
            words = f"Left “{before.title}”" if before else f"Started “{task.title}”"
            session.act(words, lambda: session.desk.start(task))
            self.offset = 0

    def finish(self) -> None:
        task = self.task()
        if task:
            was_now = task.id == self.session.desk.now
            self.session.act(f"Done: {task.title}", lambda: self.session.desk.done(task))
            if was_now and not self.planning:
                self.show_default()

    def drop(self) -> None:
        task = self.task()
        if task:
            self.session.act(f"Dropped “{task.title}”", lambda: self.session.desk.drop(task))

    def pin(self) -> None:
        task, desk = self.task(), self.session.desk
        if task and task.id != desk.now:
            self.session.act("Put next", lambda: setattr(desk, "pinned", task.id))

    def wait(self) -> None:
        task = self.task()
        if task and task.waits_on:
            self.session.act("No longer waiting", lambda: setattr(task, "waits_on", ""))
        elif task:
            self.ask("wait")

    def tick_step(self, task: Task | None = None, index: int = -1) -> None:
        kind, _, chosen = self.chosen
        task = task or self.task()
        if not task:
            return
        if index < 0:
            index = chosen if kind == "step" else task.finished()
            if kind != "step" and (current := task.current()):
                index = task.steps.index(current)
        if index < len(task.steps):
            step = task.steps[index]
            words = f"{'Reopened' if step.done else 'Step done'}: {step.title}"
            self.session.act(words, lambda: setattr(step, "done", not step.done))

    def set_day(self, weekday: int) -> None:
        task, desk = self.task(), self.session.desk
        if not task:
            return
        waiting = undecided(desk)
        if weekday < 0:
            self.session.act("Deadline removed", lambda: setattr(task, "due", None))
        else:
            self.session.act("", lambda: desk.pick_day(task, weekday))
            self.session.message = f"Due {desk.day_name(task.due or 0)}"
        self.after_day(task, waiting)

    def place(self, id: int, day: int) -> None:
        """A click in the week."""
        task = self.session.desk.find(id)
        if task:
            due = None if task.due == day else day
            waiting = undecided(self.session.desk)
            self.session.act("Deadline changed", lambda: setattr(task, "due", due))
            self.after_day(task, waiting)

    def after_day(self, task: Task, waiting: list[int]) -> None:
        """Planning goes on to the next undecided task. Otherwise the selection stays with it."""
        self.chosen = ("task", task.id, 0)
        if self.planning and task.id in waiting and task.due is not None:
            spot = waiting.index(task.id)
            left = undecided(self.session.desk)
            following = [id for id in waiting[spot + 1 :] + waiting[:spot] if id in left]
            self.chosen = ("task", following[0] if following else task.id, 0)
        self.reveal()

    def unfold(self, wide: bool) -> None:
        task = self.task()
        if task and wide and task.steps:
            self.opened.add(task.id)
        elif task:
            self.opened.discard(task.id)
            self.chosen = ("task", task.id, 0)
        self.update()

    def open_note(self) -> None:
        task = self.task()
        name = self.session.note_for(task) if task else ""
        if name:
            self.session.open_note(name)

    # The text field

    def ask(self, mode: str) -> None:
        task = self.task()
        if mode != "add" and not task:
            return
        self.mode, self.target = mode, task.id if task and mode != "add" else 0
        if mode == "step" and task and task.steps:
            self.opened.add(task.id)
        self.session.message = ""
        self.field.setText(task.left_off if task and mode == "left" else "")
        more = mode == "step" and task and task.steps
        self.field.setPlaceholderText("Another step" if more else HINTS[mode])
        self.reveal()
        self.field.show()
        self.field.setFocus()
        self.session.changed.emit()

    def close_field(self) -> None:
        self.mode = ""
        self.field.hide()
        self.setFocus()
        self.update()

    def accept(self, start: bool) -> None:
        session, desk = self.session, self.session.desk
        words, task = self.field.text().strip(), desk.find(self.target)
        if self.mode == "add" and words:
            title, due = read_line(words, desk.today)
            session.act(f"Added “{title}”", lambda: self.add(title, due, start))
            if not start and not self.planning:
                self.field.clear()
                self.reveal()
                return
        elif self.mode == "step" and task and words:
            session.act("Step added", lambda: self.add_step(task, words))
            self.field.clear()
            self.field.setPlaceholderText("Another step")
            self.opened.add(task.id)
            self.reveal()
            return
        elif self.mode == "left" and task:
            session.act("Noted where you stopped", lambda: setattr(task, "left_off", words))
        elif self.mode == "wait" and task:
            session.act(f"Waiting on {words or 'someone'}", lambda: desk.wait(task, words))
        self.close_field()
        session.changed.emit()

    def add(self, title: str, due: int | None, start: bool) -> None:
        made = self.session.desk.add(title, due)
        self.chosen = ("task", made.id, 0)
        if start:
            self.session.desk.start(made)

    def add_step(self, task: Task, words: str) -> None:
        task.steps.append(Step(words))

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self.field and isinstance(event, QKeyEvent):
            if event.type() != QEvent.Type.KeyPress:
                return False
            if event.key() == Qt.Key.Key_Escape:
                self.close_field()
                return True
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.accept(bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier))
                return True
        return False

    # Keys

    def keyPressEvent(self, event: QKeyEvent) -> None:
        plain: dict[int, Callable[[], None]] = {
            Qt.Key.Key_Down: partial(self.step_by, 1),
            Qt.Key.Key_J: partial(self.step_by, 1),
            Qt.Key.Key_Up: partial(self.step_by, -1),
            Qt.Key.Key_K: partial(self.step_by, -1),
            Qt.Key.Key_Right: partial(self.unfold, True),
            Qt.Key.Key_Left: partial(self.unfold, False),
            Qt.Key.Key_Return: self.begin,
            Qt.Key.Key_Enter: self.begin,
            Qt.Key.Key_Space: self.tick_step,
            Qt.Key.Key_A: partial(self.ask, "add"),
            Qt.Key.Key_S: partial(self.ask, "step"),
            Qt.Key.Key_L: partial(self.ask, "left"),
            Qt.Key.Key_W: self.wait,
            Qt.Key.Key_N: self.pin,
            Qt.Key.Key_D: self.finish,
            Qt.Key.Key_X: self.drop,
            Qt.Key.Key_O: self.open_note,
            Qt.Key.Key_0: partial(self.set_day, -1),
        }
        plain |= {Qt.Key.Key_1 + i: partial(self.set_day, i) for i in range(7)}
        held = event.modifiers() & Qt.KeyboardModifier.ControlModifier
        act = None if held else plain.get(event.key())
        if act:
            act()
            self.reveal()
            self.update()
        else:
            event.ignore()

    def wheelEvent(self, event: QWheelEvent) -> None:
        self.offset = min(self.most(), max(0.0, self.offset - event.angleDelta().y() / 2))
        self.update()

    def resizeEvent(self, event: QResizeEvent) -> None:
        del event
        self.reveal()

    def offered(self) -> list[Action]:
        if self.mode:
            extra = [Action("Ctrl ↵", "Start it now", partial(self.accept, True))]
            return [
                Action("↵", "Save", partial(self.accept, False)),
                *(extra if self.mode == "add" else []),
                Action("Esc", "Close", self.close_field),
            ]
        add = Action("A", "Add", partial(self.ask, "add"))
        task, desk = self.task(), self.session.desk
        if self.chosen[0] == "fold":
            return [Action("↵", "Hide" if self.unfolded else "Show", self.begin), add]
        if not task:
            return [add]
        steps = Action("S", "Add step" if task.steps else "Break down", partial(self.ask, "step"))
        done, drop = Action("D", "Done", self.finish), Action("X", "Drop", self.drop)
        days = Action("1–7", "Deadline", partial(self.session.show, "Plan"))
        if self.planning:
            clear = Action("0", "No date", partial(self.set_day, -1))
            return [days, clear, done, drop, steps, add]
        if self.chosen[0] == "step":
            return [Action("Space", "Tick", self.tick_step), steps, add]
        if task.id == desk.now:
            left = Action("L", "Where I stopped", partial(self.ask, "left"))
            tick = [Action("Space", "Tick step", self.tick_step)] if task.current() else []
            back = Action("↵", "Back to it", self.begin)
            return [back, *tick, done, left, steps, add, drop]
        wait = Action("W", "Stop waiting" if task.waits_on else "Waiting", self.wait)
        start = Action("↵", "Start", self.begin)
        if task.left_for:
            left = Action("L", "Where I stopped", partial(self.ask, "left"))
            return [start, done, left, drop, wait, days, add]
        pin = [] if desk.up_next() is task else [Action("N", "Put next", self.pin)]
        return [start, *pin, done, drop, wait, days, steps, add]

    # Drawing

    def draw(self, c: Canvas) -> None:
        theme, desk = c.theme, self.session.desk
        columns = week(desk, self.width() - INSET, self.planning)
        head, bottom = self.head(), self.height() - BAR
        today = columns[desk.today]
        if any(row.kind != "blank" for row in self.rows()) or self.planning:
            band = QRectF(today.left, 12, today.width, bottom - 12)
            c.p.save()
            c.p.setClipRect(QRectF(0, 0, self.width(), bottom))
            c.box(band.adjusted(0, 0, 0, 10), theme.band, 7)
            c.p.restore()
            self.draw_week_head(c, columns)
        self.draw_head(c, columns[0].left - 24)

        rows = self.rows()
        spot = self.settle(rows)
        c.p.save()
        c.p.setClipRect(QRectF(0, head, self.width(), bottom - head))
        y = head - self.offset
        for i, row in enumerate(rows):
            y += row.gap
            if y + row.height > head and y < bottom:
                self.draw_row(c, row, y, columns, i == spot and not self.mode)
            y += row.height
        c.p.restore()
        if self.offset > 0:
            c.rule(INSET, self.width() - INSET, head)
        area = QRectF(0, bottom, self.width(), BAR)
        self.draw_actions(c, area, self.offered())

    def draw_head(self, c: Canvas, right: float) -> None:
        """The meetings, answered as "how long have I got?"."""
        theme, desk = c.theme, self.session.desk
        if self.planning:
            groups = [r for r in self.rows() if r.kind == "task"]
            tasks = [t for r in groups if (t := desk.find(r.task))]
            late = sum(t.due is not None and t.due < desk.today for t in tasks)
            loose = sum(t.due is None for t in tasks)
            c.text(INSET, 30, "Plan the week", theme.ink, NEXT, SEMI)
            words = f"{late} late, {loose} without a date" if late else f"{loose} without a date"
            c.text(INSET, 54, words, theme.soft, SMALL)
            c.text(right + 12, 52, "Deadlines", theme.faint, TINY, align=1)
            c.text(right + 12, 72, "Meetings", theme.faint, TINY, align=1)
            return
        meetings, hour = desk.meetings_left(), desk.moment % DAY / HOUR
        middle = 27.0
        if not desk.meetings:
            return  # no calendar, so nothing is known
        if not meetings:
            c.text(INSET, middle, "No more meetings today", theme.faint, BODY)
            return
        first, *others = meetings
        minutes = round((first.start - hour) * 60)
        soon = minutes <= 10
        if minutes <= 0:
            lead, rest = f"{first.title} until {clock(first.end)}", ""
        elif soon:
            lead, rest = f"{first.title} in {minutes} min", clock(first.start)
        else:
            lead, rest = f"Free until {clock(first.start)}", first.title
        color = theme.alert if soon and minutes > 0 else theme.ink
        x = c.text(INSET, middle, lead, color, BODY, MEDIUM, room=right - INSET)
        x = c.text(x + 8, middle, rest, theme.soft, BODY, room=max(0, right - x - 8))
        for meeting in others:
            words = f"{clock(meeting.start)} {meeting.title}"
            wide = metrics(BODY).horizontalAdvance(words)
            if x + 20 + wide > right:
                break
            x = c.text(x + 20, middle, words, theme.faint, BODY)

    def draw_week_head(self, c: Canvas, columns: list[Column]) -> None:
        theme, desk = c.theme, self.session.desk
        name_y, pips_y = (30.0, 52.0) if self.planning else (27.0, 44.0)
        for column in columns:
            is_today = column.day == desk.today
            color = theme.ink if is_today else theme.faint if column.gone else theme.soft
            words = column.name
            if self.planning and not column.gone:
                words = f"{column.name} {FIRST_DATE + column.day}"
            weight = SEMI if is_today else REGULAR
            c.text(column.middle, name_y, words, color, TINY, weight, align=0.5)
            met, left = desk.load(column.day)
            left = 0 if column.gone else left
            over = self.planning and left > 3
            x = column.middle - (met + left - 1) * 3.5
            for i in range(met + left):
                filled = i < met
                shade = theme.alert if over else theme.soft
                if filled:
                    c.dot(x + i * 7, pips_y, 2.5, theme.faint)
                else:
                    c.box(QRectF(x + i * 7 - 2, pips_y - 2, 4, 4), None, 2, shade)
            hours = desk.meeting_hours(column.day)
            if self.planning and hours >= 1 and not column.gone:
                heavy = hours >= 3
                words = f"{hours:.0f}h"
                shade = theme.ink if heavy else theme.faint
                weight = MEDIUM if heavy else REGULAR
                c.text(column.middle, 72, words, shade, TINY, weight, align=0.5)
        if self.planning:
            c.rule(INSET, self.width() - INSET, PLAN_HEAD - 8)

    def draw_row(self, c: Canvas, row: Row, y: float, columns: list[Column], chosen: bool) -> None:
        theme = c.theme
        middle = y + row.height / 2
        if row.label:
            baseline = y + (21 if row.kind == "now" else row.height / 2)
            shade = theme.alert if row.label == "Late" else theme.faint
            c.text(INSET, baseline, row.label, shade, SMALL)
        area = QRectF(LIST - 10, y, self.width() - INSET - LIST + 18, row.height)
        if row.stops:
            click = partial(self.select, row)
            over = self.hit(area, click, partial(self.open_row, row))
            if chosen or over:
                c.box(area.adjusted(0, 0.5, 0, -0.5), theme.chosen if chosen else theme.hover)
        room = columns[0].left - 16 - TITLE
        draw = {
            "now": self.draw_now,
            "next": self.draw_task,
            "task": self.draw_task,
            "step": self.draw_step,
        }.get(row.kind)
        if draw:
            draw(c, row, y, room, columns, chosen)
        elif row.kind == "field":
            self.draw_field(c, area, columns)
        elif row.kind == "fold":
            c.text(TITLE, middle, row.words, theme.faint, BODY, room=room)
            self.chevron(c, LIST + 7, middle, self.unfolded)
        elif row.kind == "done":
            c.text(TITLE, middle, row.words, theme.faint, BODY, room=room)
            c.tick(LIST + 7, middle, theme.line, theme.faint)
        elif row.kind == "idle":
            c.ring(LIST + 7, middle, 0, theme.edge)
            c.text(TITLE, middle, "Nothing started", theme.faint, BODY, room=room)
        elif row.kind == "unplanned":
            self.draw_invitation(c, area, row.words, "P", partial(self.session.show, "Plan"))
        elif row.kind == "ghost":
            c.box(area.adjusted(0.5, 1.5, -0.5, -1.5), None, 6, theme.line)
            self.draw_invitation(c, area, "What has to be done, and by when?", "A",
                                 partial(self.ask, "add"))  # fmt: skip
        elif row.kind == "blank":
            self.draw_blank(c, y)

    def draw_invitation(
        self, c: Canvas, area: QRectF, words: str, key: str, act: Callable[[], None]
    ) -> None:
        over = self.hit(area, act)
        if over:
            c.box(area.adjusted(1, 2, -1, -2), c.theme.hover, 5)
        c.key(LIST - 2, area.center().y(), key)
        c.text(TITLE, area.center().y(), words, c.theme.soft if over else c.theme.faint, BODY)

    def open_row(self, row: Row) -> None:
        self.chosen = row.id
        self.begin()

    def draw_blank(self, c: Canvas, y: float) -> None:
        c.text(INSET, y + 20, "Nothing to do yet", c.theme.ink, NEXT, MEDIUM)
        words = "Press A and type the first thing. It becomes what's next."
        c.text(INSET, y + 46, words, c.theme.soft, BODY)

    def draw_now(
        self, c: Canvas, row: Row, y: float, room: float, columns: list[Column], chosen: bool
    ) -> None:
        """What I was doing, and under it the exact place to pick it up."""
        theme, task = c.theme, self.session.desk.find(row.task)
        if not task:
            return
        first, second = y + 21, y + 43
        self.circle(c, task, LIST + 7, first, theme.now)
        c.text(TITLE, first, task.title, theme.ink, NOW, SEMI, room=room)
        x, end = float(TITLE), TITLE + room
        right = self.width() - INSET - 3
        note = self.session.note_for(task)
        if note:
            wide = metrics(BODY).horizontalAdvance(note)
            spot = QRectF(right - wide - 8, second - 11, wide + 16, 22)
            over = self.hit(spot, partial(self.session.open_note, note))
            shade = theme.ink if over else theme.soft
            c.text(right, second, note, shade, BODY, align=1)
            c.p.fillRect(QRectF(right - wide, second + 7, wide, 1), theme.edge)
        step = task.current()
        if step:
            count = f"{task.steps.index(step) + 1} of {len(task.steps)}"
            x = c.text(x, second, step.title, theme.ink, BODY, room=end - x)
            x = c.text(x + 8, second, count, theme.faint, SMALL, room=max(0, end - x - 8)) + 16
        if task.left_off and end - x > 60:
            c.text(x, second, f"Stopped: {task.left_off}", theme.soft, BODY, room=end - x)
        elif not step and not task.left_off:
            c.text(x, second, f"Started {ago(self.session.desk.moment - task.touched)}",
                   theme.faint, BODY, room=end - x)  # fmt: skip
        self.draw_due(c, task, first, columns, chosen)

    def draw_task(
        self, c: Canvas, row: Row, y: float, room: float, columns: list[Column], chosen: bool
    ) -> None:
        theme, desk = c.theme, self.session.desk
        task, middle = desk.find(row.task), y + row.height / 2
        if not task:
            return
        is_next, is_now = row.kind == "next", task.id == desk.now
        size, weight = (NEXT, MEDIUM) if is_next else (BODY, REGULAR)
        shade = theme.soft if task.waits_on else theme.ink if is_next or is_now else theme.text
        self.circle(c, task, LIST + 7, middle, theme.now if is_now else theme.faint)
        x, end = float(TITLE), TITLE + room
        x = c.text(x, middle, task.title, shade, size, weight, room=room)
        if task.steps and end - x > 40:
            x = c.text(x + 8, middle, f"{task.finished()}/{len(task.steps)}", theme.faint, TINY)
        x += 14
        if end - x > 50 and (task.waits_on or not self.planning):
            words, color = self.aside(task, is_next, theme.faint, theme.alert)
            c.text(x, middle, words, color, BODY, room=end - x)
        self.draw_due(c, task, middle, columns, chosen)

    def aside(self, task: Task, is_next: bool, quiet: QColor, loud: QColor) -> tuple[str, QColor]:
        """The few words after a title: why it's next, what it waits on, or where I stopped."""
        desk = self.session.desk
        if is_next:
            reason = desk.reason(task)
            return reason.words, quiet
        if task.waits_on:
            run = desk.run_for(task)
            if run and not run.ended:
                gone, usual = (desk.moment - run.began) // 60, round(run.usual / 60)
                return f"{run.title}, {gone:.0f} of about {usual} min", quiet
            return task.waits_on, quiet
        if task.freed:
            return task.freed, loud if "failed" in task.freed else quiet
        if task.left_off:
            return task.left_off, quiet
        if task.due is not None:
            late = task.due < desk.today
            return (f"was due {desk.day_name(task.due)}" if late else ""), quiet
        return desk.last_touched(task), quiet

    def draw_step(
        self, c: Canvas, row: Row, y: float, room: float, columns: list[Column], chosen: bool
    ) -> None:
        del columns, chosen
        theme, task = c.theme, self.session.desk.find(row.task)
        if not task or row.step >= len(task.steps):
            return
        step, middle = task.steps[row.step], y + row.height / 2
        x = TITLE + 7
        if step.done:
            c.tick(x, middle, theme.chip, theme.soft)
        else:
            c.ring(x, middle, 0, theme.now if task.current() is step else theme.edge)
        self.hit(QRectF(x - 12, y, 24, row.height), partial(self.tick_step, task, row.step))
        shade = theme.faint if step.done else theme.ink
        c.text(x + 18, middle, step.title, shade, BODY, room=room - 26)

    def draw_field(self, c: Canvas, area: QRectF, columns: list[Column]) -> None:
        theme, desk = c.theme, self.session.desk
        c.box(area.adjusted(0.5, 1.5, -0.5, -1.5), theme.band, 6, theme.edge)
        middle = area.center().y()
        width = columns[0].left - 16 - TITLE
        if self.mode == "add":
            c.ring(LIST + 7, middle, 0, theme.faint)
            _, due = read_line(self.field.text(), desk.today)
            column = next((col for col in columns if col.day == due), None)
            if column:
                self.chip(c, column, middle, FULL[column.day % 7][:3], theme.chip, theme.ink)
            elif due is not None:
                c.text(area.right() - 12, middle, desk.day_name(due), theme.soft, SMALL, align=1)
        else:
            width = area.right() - TITLE - 12
        palette = QPalette()
        palette.setColor(QPalette.ColorRole.Base, QColor(0, 0, 0, 0))
        palette.setColor(QPalette.ColorRole.Text, theme.ink)
        palette.setColor(QPalette.ColorRole.PlaceholderText, theme.faint)
        palette.setColor(QPalette.ColorRole.Highlight, theme.chip)
        if self.field.palette() != palette:
            self.field.setPalette(palette)
        self.field.setFont(font(BODY))
        self.field.setGeometry(TITLE - 2, round(area.top()) + 4, round(width), 28)

    def circle(self, c: Canvas, task: Task, x: float, y: float, color: QColor) -> None:
        """The task's state. Clicking it means done."""
        spot = QRectF(x - 13, y - 13, 26, 26)
        over = self.hit(spot, partial(self.finish_one, task.id))
        if over:
            c.tick(x, y, c.theme.soft, c.theme.page)
            return
        share = task.finished() / len(task.steps) if task.steps else 0
        c.ring(x, y, share, color, dashed=bool(task.waits_on))

    def finish_one(self, id: int) -> None:
        self.chosen = ("task", id, 0)
        self.finish()

    def draw_due(
        self, c: Canvas, task: Task, middle: float, columns: list[Column], chosen: bool
    ) -> None:
        theme, desk = c.theme, self.session.desk
        late = task.due is not None and task.due < desk.today
        for column in columns:
            if column.gone:
                continue
            spot = QRectF(column.left, middle - 15, column.width, 30)
            here = task.due == column.day or (late and column.day == desk.today)
            over = (chosen or self.planning) and self.hit(
                spot, partial(self.place, task.id, column.day)
            )
            if here and late:
                self.chip(c, column, middle, "Late", tint(theme.alert, 0.16), theme.alert)
            elif here and task.id == desk.now:
                self.chip(c, column, middle, column.name, tint(theme.now, 0.18), theme.now)
            elif here:
                self.chip(c, column, middle, column.name, theme.chip, theme.ink)
            elif over:
                self.chip(c, column, middle, column.name, theme.hover, theme.soft)
            elif chosen:
                c.dot(column.middle, middle, 1.5, theme.edge)
            elif self.planning:
                c.dot(column.middle, middle, 1, theme.chip)

    def chip(
        self, c: Canvas, column: Column, middle: float, words: str, fill: QColor, ink: QColor
    ) -> None:
        wide = 34.0
        c.box(QRectF(column.middle - wide / 2, middle - 10, wide, 20), fill, 5)
        c.text(column.middle, middle, words, ink, TINY, MEDIUM, align=0.5)

    def chevron(self, c: Canvas, x: float, y: float, down: bool) -> None:
        c.p.setPen(QPen(c.theme.faint, 1.5, c=Qt.PenCapStyle.RoundCap))
        points = [(-3, -1.5), (0, 1.5), (3, -1.5)] if down else [(-1.5, -3), (1.5, 0), (-1.5, 3)]
        c.p.setBrush(Qt.BrushStyle.NoBrush)
        c.p.drawPolyline([QPointF(x + dx, y + dy) for dx, dy in points])
