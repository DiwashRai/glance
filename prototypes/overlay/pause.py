"""Pause: what a film puts up when I pause it.

The work stays on the screen and darkens towards the bottom, where the words are written straight
onto it. What's on, its steps as the chapters of one long bar, what's up next, and the week as the
timeline with today's place marked. Nothing has an edge, so there is no window to have switched to.
"""

from __future__ import annotations

from functools import partial

from entry import HELP_WORDS, Keys, draw_answer
from overlay import Overlay
from pieces import (
    around,
    bar_width,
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
from pieces import date as date_of
from PySide6.QtCore import QRect, QRectF
from PySide6.QtGui import QColor, QLinearGradient
from PySide6.QtWidgets import QWidget
from reused import DAY, HOUR, MEDIUM, REGULAR, SEMI, Canvas, Deadline, Session, Task, metrics

FADE = 150  # how far above the words the dark begins
MOST = 800  # the tallest it gets, with a long queue and two weeks of deadlines
GAP = 26
FLOOR = 112  # the command line and what it will do, up from the taskbar
ROW = 32
LINE = 19
NARROW = 0.5  # a weekend day, or one that has gone, next to a day still to work
HANG = 170  # a day wide enough for a deadline's second line to start under its first
WORK = (8, 18)  # the hours the day's piece of the timeline stands for
NOTE = 352


class Pause(Overlay):
    name = "Pause"
    size_ = 22
    keys = Keys(
        (("↑ ↓", "pick a row"), ("→", "steps"), ("?", "what you can type"), ("Esc", "back"))
    ).sideways()

    def __init__(self, session: Session, parent: QWidget | None = None) -> None:
        super().__init__(session, parent)
        self.entry.across = "steps"

    def margin(self) -> float:
        return max(56.0, self.width() * 0.05)

    def place(self) -> None:
        side, tall = round(self.margin()), self.height()
        self.entry.setGeometry(side, tall - 92, self.width() - 2 * side - 300, 40)
        if self.pad:
            self.pad.setGeometry(side, tall - FLOOR - NOTE, self.width() - 2 * side, NOTE)

    def covers(self, y: float) -> bool:
        return y > self.top

    top = 0.0  # where the words begin

    def area(self, screen: QRect) -> QRect:
        """Only the part it darkens, so that what's above it is really my work, clicks and all."""
        tall = min(screen.height(), MOST)
        return QRect(screen.x(), screen.y() + screen.height() - tall, screen.width(), tall)

    def draw(self, c: Canvas) -> None:
        session, side = self.session, self.margin()
        left, right, floor = side, self.width() - side, self.height() - float(FLOOR)
        view = "Help" if session.text.strip() in HELP_WORDS else session.view
        head, queue, week = self.head_height(), self.queue_height(), self.week_height()
        inside = {
            "Help": help_height(3),
            "Notes": float(NOTE),
            "Runs": head + GAP + runs_height(session.desk),
        }.get(view, head + GAP + queue + GAP + week)
        self.top = y = floor - inside
        self.veil(c, y)
        if view == "Help":
            draw_help(c, left, y, right, 3)
        elif view != "Notes":
            self.draw_head(c, left, y, right)
            y += head + GAP
            if view == "Runs":
                draw_runs(c, session.desk, left, y, right)
            else:
                self.draw_queue(c, left, y, right)
                self.draw_week(c, y + queue + GAP)
        draw_answer(c, session, left + 27, self.height() - 32, right, self.shown_keys())
        draw_run_words(c, self, session, right, self.height() - 72)

    def veil(self, c: Canvas, top: float) -> None:
        """A drawn gradient, solid by the first word: a page's text mustn't show between mine."""
        down = QLinearGradient(0, top - FADE, 0, top - 8)
        for i in range(9):
            part = i / 8
            shade = QColor(c.theme.side)
            shade.setAlphaF(part * part * (3 - 2 * part))
            down.setColorAt(part, shade)
        c.p.fillRect(QRectF(0, top - FADE, self.width(), self.height() - top + FADE), down)

    # What's on, and its chapters

    def shown(self) -> Task | None:
        """The active task, or the one I'm breaking down."""
        made = self.session.reading
        target = made.target if made and made.step else None
        adding = target if isinstance(target, Task) else None
        return self.session.breaking() or adding or self.session.desk.active

    def head_height(self) -> float:
        task = self.shown()
        if not task:
            return 66
        count = len(step_lines(self.session, task))
        if not count:
            return 66 if task.note or self.session.breaking() else 40
        return (114 if task.note else 94) + 18 * self.crowded(count)

    def crowded(self, count: int) -> bool:
        """Too many steps to name each on one line."""
        return (self.width() - 2 * self.margin()) / count < 190

    def draw_head(self, c: Canvas, left: float, y: float, right: float) -> None:
        theme, desk, task = c.theme, self.session.desk, self.shown()
        free = right
        for i, words in enumerate(meetings(c, desk)):
            size = 13 if i else 15
            c.text(right, y + 10 + i * 23, words.text, words.shade, size, align=1)
            free = min(free, right - metrics(size).horizontalAdvance(words.text))
        room = free - left - 40
        if not task:
            c.text(left, y + 20, "Nothing active", theme.soft, 32, SEMI, room=room)
            first = desk.queue[0].title if desk.queue else ""
            words = f"switch starts “{first}”" if first else "Type a task to start the list"
            c.text(left, y + 56, words, theme.faint, 15, room=room)
            return
        x = c.text(left, y + 20, task.title, theme.ink, 32, SEMI, room=room)
        if task is not desk.active:
            c.text(x + 18, y + 22, "not started", theme.faint, 15)
        lines = step_lines(self.session, task)
        if lines:
            self.draw_chapters(c, task, lines, left, y + 52, right)
        elif self.session.breaking():
            c.text(left, y + 56, "No steps yet. Each line you type is one.", theme.soft, 15)
        elif task.note:
            c.text(left, y + 56, f"Left off at: {task.note}", theme.soft, 15, room=right - left)

    def draw_chapters(
        self,
        c: Canvas,
        task: Task,
        lines: list[tuple[int, str]],
        left: float,
        y: float,
        right: float,
    ) -> None:
        theme, session = c.theme, self.session
        breaking, crowded = session.breaking() is task, self.crowded(len(lines))
        now = task.steps.index(current) if (current := task.current()) else -1
        focus = session.step if breaking and session.step >= 0 else now
        each = (right - left + 4) / (len(lines) + crowded)
        x = left
        for at, title in lines:
            here = at == now and task is session.desk.active
            done, picked = at >= 0 and task.steps[at].done, breaking and at == session.step
            wide = each * 2 if crowded and at == focus else each
            area = QRectF(x - 8, y + 10, wide, 48 if crowded else 30)
            if at >= 0 and self.hit(area, partial(session.break_down, task, at)) or picked:
                c.box(area, theme.chosen if picked else theme.hover)
            shade = theme.now if here else theme.soft if done else theme.chip
            c.box(QRectF(x, y, wide - 4, 5), theme.edge if at < 0 else shade, 2)
            tone = theme.ink if here or at < 0 else theme.faint if done else theme.text
            size, weight = 13 if crowded else 15, MEDIUM if here else REGULAR
            if wide > 80:  # past about fifteen steps, only the one that matters keeps its name
                for i, line in enumerate(fit(title, size, wide - 20, 1 + crowded, weight)):
                    c.text(x, y + 25 + i * 18, line, tone, size, weight)
            if here and task.note:
                words = f"left off at: {task.note}"
                c.text(x, y + 49 + 18 * crowded, words, theme.soft, 13, room=right - x)
            x += wide

    # Up next

    def grid(self) -> tuple[int, int]:
        """Rows and columns. Few rows, because every one covers more of my work."""
        count, whole = len(self.session.desk.queue) + bool(self.ghost()), self.width()
        rows = min(max(count, 1), 3 if count <= 6 else 4)
        most = 4 if whole > 1700 or count > 12 else 3
        return rows, max(2, min(most, -(-count // rows)))

    def ghost(self) -> str:
        made = self.session.reading
        return made.ghost if made and made.day is None else ""

    def queue_height(self) -> float:
        return 24 + ROW * self.grid()[0]

    def draw_queue(self, c: Canvas, left: float, y: float, right: float) -> None:
        theme, queue, ghost = c.theme, self.session.desk.queue, self.ghost()
        c.text(left, y + 7, "Up next", theme.faint, 13)
        y += 24
        rows, columns = self.grid()
        wide, slots = (right - left) / columns, rows * columns
        entries: list[Task | str] = [*queue, *([ghost] if ghost else [])]
        over = len(entries) > slots
        lit = next((i for i, e in enumerate(entries) if self.lit(e)), 0)
        if ghost:
            lit = len(entries) - 1
        shown = around(len(entries), lit, slots - over)
        if not entries:
            c.text(left, y + ROW / 2, "Nothing is waiting", theme.soft, 15)
        for spot, i in enumerate(shown):
            x, row = left + spot // rows * wide, y + spot % rows * ROW
            self.draw_row(c, entries[i], i + 1, QRectF(x, row, wide - 28, ROW))
        if over:
            above, below = shown.start, len(entries) - shown.stop
            words = ", ".join(
                w for n, w in ((above, f"{above} before"), (below, f"{below} more")) if n
            )
            x = left + (slots - 1) // rows * wide
            c.text(x + 26, y + (rows - 0.5) * ROW, words, theme.faint, 15)

    def lit(self, item: Task | Deadline | str) -> bool:
        made = self.session.reading
        if made and made.target:
            return made.target is item
        return self.session.chosen() is item

    def draw_row(self, c: Canvas, task: Task | str, number: int, area: QRectF) -> None:
        theme, session, x, middle = c.theme, self.session, area.left(), area.center().y()
        box = area.adjusted(-10, 1, 0, -1)
        if isinstance(task, str):
            c.box(box, theme.hover, 6, theme.rim)
            c.text(x, middle, str(number), theme.faint, 13)
            c.text(x + 26, middle, task, theme.text, 15, MEDIUM, room=area.width() - 30)
            return
        lit = self.lit(task)
        if self.hit(box, partial(session.choose, task), session.enter) or lit:
            c.box(box, theme.chosen if lit else theme.hover)
        c.text(x, middle, str(number), theme.faint, 13)
        shade = theme.soft if task.waits_on else theme.ink
        room = area.width() - 30 - bar_width(task) - (16 if task.steps else 0)
        x = c.text(x + 26, middle, task.title, shade, 15, MEDIUM, room=room) + 14
        if task.steps:
            draw_bar(c, task, False, x, middle, bar_width(task))
            x += bar_width(task) + 14
        due, late = session.desk.deadline_of(task), False
        words = f"waiting on {task.waits_on}" if task.waits_on else task.note
        if due:
            late = due.day < session.desk.today
            words = f"due {session.desk.day_name(due.day)}"
        free = area.right() - x
        if words and free > 70:
            c.text(x, middle, words, theme.alert if late else theme.faint, 13, room=free)

    # The week

    def days(self) -> list[tuple[int, float]]:
        """Each day and its width. The days still to work get the room. Next week shows once
        something is due in it, or is about to be."""
        desk, made = self.session.desk, self.session.reading
        nexts = desk.next_week_used() or bool(made and (made.day or 0) > 6)
        units = [
            (day, NARROW if day < desk.today or day % 7 > 4 else 1.0)
            for day in range(12 if nexts else 7)
        ]
        whole = (self.width() - 2 * self.margin()) / sum(unit for _, unit in units)
        return [(day, unit * whole) for day, unit in units]

    def entries(self, day: int, wide: float) -> list[tuple[Deadline | None, list[str]]]:
        """Late ones come along to today, because that's when they can still be done."""
        desk, made = self.session.desk, self.session.reading
        due = [d for d in desk.deadlines if d.day == day and (d.done or day >= desk.today)]
        if day == desk.today:
            due = [*(d for d in desk.open_deadlines() if d.day < day), *due]
        if wide < 90:
            due = [d for d in due if not d.done]
        found: list[tuple[Deadline | None, list[str]]] = []
        for d in due[:3]:
            late = "Late: " if d.day < desk.today and not d.done else ""
            lead, most = self.lead(d), 1 if d.done else 2
            hang = lead if wide > HANG else 0
            words = f"{late}{d.title}"
            found.append((d, fit(words, 14, wide - 18 - hang, most, indent=lead - hang)))
        if made and made.day == day:
            title = made.ghost or (made.target.title if made.target else "")
            found.append((None, fit(title, 14, wide - 18, 2)))
        return found

    def lead(self, due: Deadline | None) -> float:
        """Room for the d1 or d2 in front of a deadline."""
        label = "" if not due or due.done else self.session.desk.label(due)
        return metrics(13).horizontalAdvance(label) + 7 if label else 0

    def week_height(self) -> float:
        tallest = max(
            sum(len(lines) * LINE + 5 for _, lines in self.entries(day, wide))
            for day, wide in self.days()
        )
        return 42 + max(2 * LINE + 5, tallest)

    def draw_week(self, c: Canvas, y: float) -> None:
        theme, desk, x = c.theme, self.session.desk, self.margin()
        gone = (desk.moment % DAY / HOUR - WORK[0]) / (WORK[1] - WORK[0])
        gone = min(1.0, max(0.0, gone))
        made = self.session.reading
        for day, wide in self.days():
            today, target = day == desk.today, bool(made and made.day == day)
            if target:
                c.box(
                    QRectF(x - 10, y + 8, wide, self.week_height() - 6), theme.hover, 6, theme.rim
                )
            track = QRectF(x, y, wide - 3, 3)
            c.box(track, theme.soft if day < desk.today else theme.chip, 1.5)
            if today:
                c.box(QRectF(x, y, (wide - 3) * gone, 3), theme.soft, 1.5)
                c.dot(x + (wide - 3) * gone, y + 1.5, 6, theme.now)
            shade = (
                theme.ink if today or target else theme.faint if day < desk.today else theme.soft
            )
            c.text(x, y + 22, date_of(day), shade, 13, SEMI if today else REGULAR)
            self.draw_day(c, day, x, y + 38, wide)
            x += wide

    def draw_day(self, c: Canvas, day: int, x: float, y: float, wide: float) -> None:
        theme, desk = c.theme, self.session.desk
        for due, lines in self.entries(day, wide):
            tall, shade = len(lines) * LINE, theme.soft
            if due:
                spot = QRectF(x - 6, y - 1, wide - 8, tall + 2)
                lit = self.lit(due)
                over = self.hit(spot, partial(self.session.choose, due), self.session.enter)
                if not due.done and (lit or over):
                    c.box(spot, theme.chosen if lit else theme.hover, 4)
                late = due.day < desk.today
                shade = theme.faint if due.done else theme.alert if late else theme.ink
            if due and not due.done:
                c.text(x, y + LINE / 2, desk.label(due), theme.faint, 13)
            for i, words in enumerate(lines):
                start = x + (0 if i and wide <= HANG else self.lead(due))
                end = c.text(start, y + LINE / 2, words, shade, 14)
                if due and due.done:
                    c.p.fillRect(QRectF(x, y + LINE / 2, end - x, 1), theme.faint)
                y += LINE
            y += 5
