"""Switcher: Alt+Tab, for tasks.

Hold Ctrl and tap Space: the task I'm on and the ones after it, left to right, on a thin ribbon
across the screen. Each tap moves along one, and letting go starts the one that's lit. Letting go
without moving changes nothing. Parking puts a task at the front of the queue, so one tap always
goes back to what I was on before, the way Alt+Tab does.
"""

from __future__ import annotations

from functools import partial

from entry import HELP_WORDS, Hints, Keys, draw_answer, draw_hints
from overlay import Overlay
from pieces import (
    around,
    bar_width,
    day_words,
    draw_bar,
    draw_help,
    draw_run_words,
    draw_runs,
    fit,
    help_height,
    meetings,
    runs_height,
    step_lines,
)
from PySide6.QtCore import QRect, QRectF, Qt
from PySide6.QtWidgets import QWidget
from reused import MEDIUM, REGULAR, SEMI, Canvas, Deadline, Item, Session, Task, metrics, read

NOW = 336  # the active task's card
CARD = (164, 232)  # the narrowest and the widest the others get
GAP = 6
TALL = 108  # a card
DETAIL = 54  # the lit task's steps
DUE = 38
FOOT = 94
PAD = 18
NOTE = 352
HOLDING: Hints = (("Space", "next"), ("D", "done"), ("T", "to the front"), ("Del", "drop"))
HELD = {Qt.Key.Key_D: "done", Qt.Key.Key_T: "top", Qt.Key.Key_Delete: "drop"}


class Switcher(Overlay):
    name = "Switcher"
    keys = Keys(
        (("← →", "pick"), ("↓", "deadlines"), ("?", "what you can type"), ("Esc", "back")),
        (
            ("↵", "start it"),
            *((word, "") for word in ("done", "top", "by fri", "drop")),
            ("steps", ""),
            ("Alt ← →", "move it"),
        ),
    ).sideways()

    def __init__(self, session: Session, parent: QWidget | None = None) -> None:
        super().__init__(session, parent)
        self.entry.across = "tasks"
        self.entry.sideways.connect(self.sideways)
        self.walking = False  # Ctrl is down and Space has been tapped again
        self.bottom = self.under_card = 0.0

    def area(self, screen: QRect) -> QRect:
        """A band across the middle. Its top stays where it is; what's in it grows downwards."""
        tall = min(screen.height(), 560)
        top = max(0, min(screen.height() // 2 - 190, screen.height() - tall))
        return QRect(screen.x(), screen.y() + top, screen.width(), tall)

    def covers(self, y: float) -> bool:
        return y <= self.bottom

    def margin(self) -> float:
        return max(36.0, self.width() * 0.025, (self.width() - 2000) / 2)

    # Holding, tapping and letting go

    def appear(self, screen: QRect) -> None:
        self.walking = False
        super().appear(screen)

    def walk(self) -> bool:
        """One along, and round to the active task again. From here it needs the keyboard, for
        the other keys that work while Ctrl is down."""
        session, queue = self.session, self.session.desk.queue
        if not self.walking:
            self.walking = True
            self.activateWindow()
            self.setFocus()
            self.place()
            session.type("")
        at = next((i for i, task in enumerate(queue) if task.id == session.picked), -1)
        session.choose(queue[at + 1] if at + 1 < len(queue) else None)
        return True

    def let_go(self) -> None:
        self.walking = self.looking = False
        if not self.isVisible():  # Esc, or another window, put it away before I let go
            return
        if self.session.chosen():
            self.entry.enter()
        else:
            self.leave()

    def held_key(self, key: Qt.Key) -> bool:
        """Ctrl is still down. D, T and Delete act on the lit card, and the arrows move too.
        Esc changes nothing, though Windows opens Start on Ctrl+Esc too."""
        session, by = self.session, {Qt.Key.Key_Right: 1, Qt.Key.Key_Left: -1}.get(key, 0)
        if not self.walking:
            return False
        if by:
            self.sideways(by)
        elif key == Qt.Key.Key_Escape:
            self.leave()
        elif key in HELD:
            made = read(HELD[key], session.desk, session.chosen())
            if made and made.act:
                session.act(made.said, made.act)
                session.choose(None)  # dealt with, so letting go doesn't start it as well
        return True

    def sideways(self, by: int) -> None:
        """Left and Right, along the cards, the deadlines, or an open task's steps."""
        session, desk = self.session, self.session.desk
        row: list[Item] = [*desk.queue]
        if isinstance(session.chosen(), Deadline):
            row = [*desk.open_deadlines()]
        at = next((i for i, item in enumerate(row) if item.id == session.picked), -1) + by
        session.choose(row[min(at, len(row) - 1)] if at >= 0 and row else None)

    def arrow(self, by: int) -> None:
        """Down to the deadlines and back up."""
        session, desk = self.session, self.session.desk
        if session.breaking() or session.view != "Home":
            super().arrow(by)
        elif by > 0 and desk.open_deadlines():
            session.choose(desk.open_deadlines()[0])
        elif by < 0:
            session.choose(desk.queue[0] if isinstance(session.chosen(), Deadline) else None)

    def lit(self) -> Item | None:
        """What a command that names nothing is about: the picked card, or the active task."""
        made = self.session.reading
        if made and made.target:
            return made.target
        return self.session.chosen() or self.session.desk.active

    # Drawing

    def view(self) -> str:
        return "Help" if self.session.text.strip() in HELP_WORDS else self.session.view

    def foot(self) -> float:
        """Where the command line's part starts."""
        inside = {
            "Help": help_height(3),
            "Notes": float(NOTE),
            "Runs": runs_height(self.session.desk),
        }.get(self.view(), float(TALL + DETAIL + DUE))
        return PAD + inside + 10

    def place(self) -> None:
        left, wide = round(self.margin()) + 16, round(self.width() - 2 * self.margin()) - 32
        self.entry.setGeometry(left, round(self.foot()) + 8, wide - 320, 40)
        self.entry.setVisible(not self.walking and not self.looking)
        if self.pad:
            self.pad.setGeometry(left, PAD, wide, NOTE)

    def draw(self, c: Canvas) -> None:
        session, theme = self.session, c.theme
        view = self.view()
        left, right = self.margin(), self.width() - self.margin()
        text, end = left + 16, right - 16
        self.bottom = self.foot() + FOOT
        c.p.fillRect(QRectF(0, 0, self.width(), self.bottom), c.theme.side)
        for y in (0, self.bottom - 1):
            c.p.fillRect(QRectF(0, y, self.width(), 1), theme.rim)
        if view == "Help":
            draw_help(c, text, PAD, end, 3)
        elif view == "Runs":
            draw_runs(c, session.desk, text, PAD, end)
        elif view == "Home":
            self.draw_now(c, QRectF(left, PAD, NOW, TALL))
            self.draw_queue(c, left + NOW + GAP, PAD)
            self.draw_detail(c, text, PAD + TALL, end)
            self.draw_due(c, left, PAD + TALL + DETAIL, right)
        self.draw_foot(c, text, self.foot(), end)

    def draw_foot(self, c: Canvas, left: float, y: float, right: float) -> None:
        """The command line. While the keys are held, it's what letting go will do."""
        theme, session = c.theme, self.session
        c.p.fillRect(QRectF(0, y, self.width(), 1), theme.line)
        if self.walking or self.looking:
            item, active = session.chosen(), session.desk.active
            made = read("switch", session.desk, item) if item else None
            words = made.says if made else f"Stays on “{active.title}”" if active else "Goes back"
            x = c.text(left, y + 28, "Let go", theme.faint, 20) + 12
            c.text(x, y + 28, words, theme.ink, 20, room=right - x)
            draw_hints(c, left, y + 68, HOLDING if self.walking else HOLDING[:1], 13)
            return
        draw_run_words(c, self, session, right, y + 28)
        draw_answer(c, session, left + 27, y + 68, right, self.keys)

    def card(self, c: Canvas, item: Item | None, area: QRectF) -> bool:
        """The lit one is white, and the only thing on the ribbon with an edge."""
        over = item is not None and self.hit(
            area, partial(self.session.choose, item), self.entry.enter
        )
        lit = item is not None and item is self.lit()
        if lit:
            self.under_card = area.left() + 14
        if lit or over:
            c.box(area, c.theme.ink if lit else c.theme.hover, 8)
        return lit

    def draw_now(self, c: Canvas, area: QRectF) -> None:
        theme, desk, task = c.theme, self.session.desk, self.session.desk.active
        lit = self.card(c, task, area)
        x, y, room = area.left() + 16, area.top(), area.width() - 30
        if not task:
            c.text(x, y + 20, "Now", theme.faint, 13)
            c.text(x, y + 48, "Nothing active", theme.soft, 20, SEMI)
            words = "Enter on a card starts it" if desk.queue else "Type a task to start the list"
            c.text(x, y + 78, words, theme.faint, 14)
            return
        ink, quiet = (theme.side, theme.chip) if lit else (theme.ink, theme.faint)
        c.dot(x + 4, y + 20, 4, theme.now)
        c.text(x + 16, y + 20, "Now", quiet, 13)
        lines = fit(task.title, 21, room, 2, SEMI)
        for i, line in enumerate(lines):
            c.text(x, y + 48 + i * 25, line, ink, 21, SEMI)
        if task.steps and len(lines) == 1:
            draw_bar(c, task, True, x, y + 84, room, lit)

    def draw_queue(self, c: Canvas, left: float, y: float) -> None:
        """What's next, as many as fit. The rest go off the edge of the screen."""
        theme, session, queue = c.theme, self.session, self.session.desk.queue
        made = session.reading
        ghost = made.ghost if made and made.day is None else ""
        entries: list[Task | str] = [*queue, *([ghost] if ghost else [])]
        if not entries:
            c.text(left + 16, y + 20, "Next", theme.faint, 13)
            c.text(left + 16, y + 48, "Nothing is waiting", theme.soft, 16)
            return
        room = self.width() - self.margin() - left
        most = int((room + GAP) // (CARD[0] + GAP))
        over = len(entries) > most
        lit = next((i for i, entry in enumerate(entries) if entry is self.lit()), 0)
        shown = around(len(entries), len(entries) - 1 if ghost else lit, most)
        wide = min(CARD[1], (room + GAP) / len(shown) - GAP)
        for spot, i in enumerate(shown):
            area = QRectF(left + spot * (wide + GAP), y, wide, TALL)
            self.draw_card(c, entries[i], i + 1, area)
        if over and shown.stop < len(entries):
            words = f"+{len(entries) - shown.stop}"
            c.text(self.width() - 8, y + 20, words, theme.soft, 13, align=1)
        if shown.start:
            c.text(left - 2, y + 20, f"{shown.start} ‹", theme.soft, 13, align=1)

    def draw_card(self, c: Canvas, entry: Task | str, number: int, area: QRectF) -> None:
        theme, desk = c.theme, self.session.desk
        x, y, room = area.left() + 14, area.top(), area.width() - 24
        label = f"{number}   Next" if number == 1 else str(number)
        if isinstance(entry, str):
            c.box(area.adjusted(1, 1, -1, -1), theme.hover, 8, theme.edge)
            c.text(x, y + 20, label, theme.faint, 13)
            for i, line in enumerate(fit(entry, 15, room, 3, MEDIUM)):
                c.text(x, y + 46 + i * 20, line, theme.text, 15, MEDIUM)
            return
        lit = self.card(c, entry, area)
        ink, quiet = (theme.side, theme.chip) if lit else (theme.ink, theme.faint)
        c.text(x, y + 20, label, quiet, 13)
        due = desk.deadline_of(entry)
        if due:
            late = due.day < desk.today
            shade = theme.alert if late and not lit else quiet
            c.text(area.right() - 12, y + 20, day_words(desk, due), shade, 13, align=1)
        shade = theme.soft if entry.waits_on and not lit else ink
        for i, line in enumerate(fit(entry.title, 15, room, 2, MEDIUM)):
            c.text(x, y + 46 + i * 20, line, shade, 15, MEDIUM)
        if entry.steps:
            draw_bar(c, entry, False, x, y + 92, min(room, bar_width(entry)), lit)
        elif entry.waits_on:
            c.text(x, y + 90, f"waits on {entry.waits_on}", quiet, 13, room=room)

    def draw_detail(self, c: Canvas, left: float, y: float, right: float) -> None:
        """One line under the lit card: its steps, or where I left off."""
        item, middle = self.lit(), y + DETAIL / 2
        if not isinstance(item, Task):
            return
        lines = step_lines(self.session, item)
        if lines:
            wide = sum(self.step_wide(item, at, title) + 26 for at, title in lines) - 26
            start = max(left, min(self.under_card, right - wide))
            self.draw_steps(c, item, lines, start, middle, right)
            return
        words = f"Left off at: {item.note}" if item.note else ""
        words = "Each line you type is a step" if self.session.breaking() else words
        start = max(left, min(self.under_card, right - metrics(14).horizontalAdvance(words)))
        c.text(start, middle, words, c.theme.soft, 14, room=right - left)

    def step_wide(self, task: Task, at: int, title: str) -> float:
        here = self.is_current(task, at)
        wide = 24 + min(300.0, metrics(14, MEDIUM if here else REGULAR).horizontalAdvance(title))
        if here and task.note and not self.session.breaking():
            words = metrics(13).horizontalAdvance(f"left off at: {task.note}")
            wide += 10 + min(290.0, words)
        return wide

    def is_current(self, task: Task, at: int) -> bool:
        return at >= 0 and task.steps[at] is task.current()

    def draw_steps(
        self,
        c: Canvas,
        task: Task,
        lines: list[tuple[int, str]],
        x: float,
        middle: float,
        right: float,
    ) -> None:
        theme, session = c.theme, self.session
        breaking, active = session.breaking() is task, task is session.desk.active
        focus = session.step if breaking and session.step >= 0 else -1
        first = max(0, focus - 2) if len(lines) > 5 else 0
        for spot, (at, title) in enumerate(lines[first:], first):
            wide = self.step_wide(task, at, title)
            if x + wide > right + 2:
                c.text(x, middle, f"+{len(lines) - spot}", theme.faint, 14)
                return
            here, done = self.is_current(task, at), at >= 0 and task.steps[at].done
            area, picked = QRectF(x - 8, middle - 15, wide + 16, 30), breaking and 0 <= at == focus
            if at >= 0 and self.hit(area, partial(session.break_down, task, at)) or picked:
                c.box(area, theme.chosen if picked else theme.hover, 5)
            if done:
                c.tick(x + 7, middle, theme.chip, theme.soft)
            else:
                c.ring(x + 7, middle, 0, theme.now if here and active else theme.edge)
            shade = theme.faint if done else theme.ink if here or at < 0 else theme.text
            end = c.text(x + 24, middle, title, shade, 14, MEDIUM if here else REGULAR, room=300)
            if here and task.note and not breaking:
                words = f"left off at: {task.note}"
                c.text(end + 10, middle, words, theme.soft, 13, room=290)
            x += wide + 26

    def draw_due(self, c: Canvas, left: float, y: float, right: float) -> None:
        """Under Now, the next meeting. Under what's next, the deadlines, soonest first."""
        theme, session, desk, middle = c.theme, self.session, self.session.desk, y + DUE / 2
        words = meetings(c, desk)
        x = c.text(left + 16, middle, words[0].text, words[0].shade, 14)
        if len(words) > 1:
            c.text(x + 10, middle, words[1].text, words[1].shade, 13, room=left + NOW - x - 20)
        x, made = left + NOW + GAP + 14, session.reading
        due: list[tuple[int, str, Deadline | None]] = [
            (d.day, d.title, d) for d in desk.open_deadlines()
        ]
        if made and made.day is not None:
            title = made.ghost or (made.target.title if made.target else "")
            due = sorted([*due, (made.day, title, None)], key=lambda d: d[0])
        if not due:
            c.text(x, middle, "Nothing is due", theme.soft, 14)
        names = [day_words(desk, d) if d else desk.day_name(day).capitalize() for day, _, d in due]
        wides = [
            metrics(13).horizontalAdvance(name) + 7 + min(210, metrics(14).horizontalAdvance(title))
            for name, (_, title, _) in zip(names, due, strict=True)
        ]
        focus = next((i for i, (_, _, d) in enumerate(due) if d is self.lit()), 0)
        focus = next((i for i, (_, _, d) in enumerate(due) if not d), focus)
        first = 0  # the one being typed or picked is always among those that show
        end = right - 96  # leaves room to say how many don't
        if x + sum(wides[: focus + 1]) + 26 * focus > right:
            while first < focus and x + sum(wides[first : focus + 1]) + 26 * (focus - first) > end:
                first += 1
        if first:
            late = sum(day < desk.today for day, _, _ in due[:first])
            if late:
                x = c.text(x, middle, f"{late} late", theme.alert, 13) + 8
            more = f"+{first - late} ‹" if first > late else "‹"
            x = c.text(x, middle, more, theme.faint, 13) + 24
        for i, (day, title, item) in enumerate(due[first:], first):
            wide = wides[i]
            if x + wide > right:
                c.text(min(x, right - 14), middle, f"+{len(due) - i}", theme.faint, 14)
                return
            area = QRectF(x - 8, middle - 15, wide + 16, 30)
            lit = item is not None and item is self.lit()
            if not item:
                c.box(area, theme.hover, 5, theme.soft)
            elif self.hit(area, partial(session.choose, item), self.entry.enter) or lit:
                c.box(area, theme.ink if lit else theme.hover, 5)
            shade = theme.chip if lit else theme.alert if day < desk.today else theme.faint
            lead = c.text(x, middle, names[i], shade, 13) + 7
            c.text(lead, middle, title, theme.side if lit else theme.ink, 14, room=211)
            x += wide + 26
