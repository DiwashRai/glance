"""Home: the one active task, the queue, and the deadlines of this week and the next."""

from __future__ import annotations

from functools import partial

from canvas import Canvas, Surface
from desk import DAY as DAY_LONG
from desk import DAYS, FIRST_DATE, HOUR, Deadline, Item, Meeting, Task, clock
from look import BODY, INSET, MEDIUM, NOW, REGULAR, ROW, SEMI, SMALL, TINY, metrics
from PySide6.QtCore import QRectF

TEXT = INSET + 22  # every title starts here, and so does the command line's text
NEAR = 10  # minutes before a meeting when it turns orange
TIGHT = 26  # a queue row when they don't all fit at full height
LINE = 17  # a wrapped line in the week
PAD = 8
WEEKEND = 0.6  # a weekend day's width, next to a working day's
MOST = 4  # deadlines drawn in one day


class Home(Surface):
    top = 0  # the first queue row drawn

    def draw(self, c: Canvas) -> None:
        y = self.draw_active(c)
        week = self.height() - self.weeks_height() - 12
        self.draw_queue(c, y, week - 14)
        self.draw_weeks(c, week)

    def lit(self, item: Item) -> bool:
        """What the typed line is about, or the picked row while nothing is typed."""
        made = self.session.reading
        if made and made.target:
            return made.target is item
        return self.session.chosen() is item

    # The active task

    def draw_active(self, c: Canvas) -> float:
        theme, desk, task = c.theme, self.session.desk, self.session.desk.active
        left = self.draw_meetings(c)
        room = left - TEXT - 24
        if not task:
            c.dot(INSET + 5, 36, 4, theme.edge)
            c.text(TEXT, 36, "Nothing active", theme.soft, NOW, MEDIUM)
            words = "switch 1 starts the first in the queue" if desk.queue else ""
            c.text(TEXT, 64, words, theme.faint, BODY)
            return 92
        lines = [36.0]
        step = task.current()
        lines += [66.0] if step else []
        lines += [lines[-1] + (24 if step else 28)] if task.note else []
        if self.lit(task):
            c.box(QRectF(INSET - 10, 14, left - INSET - 4, lines[-1] + 2), theme.chosen)
        c.dot(INSET + 5, 36, 4, theme.now)
        c.text(TEXT, 36, task.title, theme.ink, NOW, SEMI, room=room)
        if step:
            x = float(TEXT)
            for each in task.steps:
                c.box(QRectF(x, 64, 14, 4), theme.now if each.done else theme.chip, 2)
                x += 17
            x = c.text(x + 7, 66, step.title, theme.text, BODY, room=TEXT + room - x)
            after = task.steps[task.steps.index(step) + 1 :]
            follows = next((s for s in after if not s.done), None)
            if follows and TEXT + room - x > 80:
                words = f"then {follows.title[0].lower()}{follows.title[1:]}"
                c.text(x + 12, 66, words, theme.faint, BODY, room=TEXT + room - x - 12)
        if task.note:
            c.text(TEXT, lines[-1], f"Left off at: {task.note}", theme.soft, BODY, room=room)
        return lines[-1] + 28

    def draw_meetings(self, c: Canvas) -> float:
        """The next meeting, and that there is none is worth knowing too. Returns its left edge."""
        theme, desk, right = c.theme, self.session.desk, self.width() - INSET
        hour = desk.moment % DAY_LONG / HOUR
        ahead = sorted(
            (m for m in desk.meetings if m.day == desk.today and m.end > hour),
            key=lambda m: m.start,
        )
        words = "No more meetings today"
        shade = theme.faint
        if ahead:
            words, shade = self.meeting_words(ahead[0], hour), theme.text
            if (ahead[0].start - hour) * 60 <= NEAR:
                shade = theme.now if ahead[0].start <= hour else theme.alert
        left = right - metrics(BODY).horizontalAdvance(words)
        c.text(right, 36, words, shade, BODY, align=1)
        if len(ahead) > 1:
            more = f"then {self.meeting_words(ahead[1], hour)}"
            left = min(left, right - metrics(SMALL).horizontalAdvance(more))
            c.text(right, 58, more, theme.faint, SMALL, align=1)
        return left

    def meeting_words(self, meeting: Meeting, hour: float) -> str:
        away = round((meeting.start - hour) * 60)
        if away <= 0:
            return f"{meeting.title} until {clock(meeting.end)}"
        return (
            f"{meeting.title} in {away} min"
            if away <= NEAR
            else f"{clock(meeting.start)} {meeting.title}"
        )

    # The queue

    def draw_queue(self, c: Canvas, y: float, bottom: float) -> None:
        theme, session, queue = c.theme, self.session, self.session.desk.queue
        c.rule(INSET, self.width() - INSET, y)
        c.text(INSET, y + 22, "Queue", theme.faint, SMALL)
        y += 38
        made = session.reading
        ghost = made.ghost if made and made.day is None else ""
        if not queue and not ghost:
            words = "Empty. Whatever you type goes here."
            c.text(INSET, y + ROW / 2, words, theme.soft, BODY)
            return
        row = ROW if y + ROW * (len(queue) + bool(ghost)) <= bottom else TIGHT
        fits = max(1, int((bottom - y) // row)) - bool(ghost)
        focus = next((i for i, task in enumerate(queue) if self.lit(task)), None)
        over = len(queue) > fits
        fits -= over  # the last line says how many are out of sight
        if focus is not None:
            self.top = min(max(self.top, focus - fits + 1), focus)
        else:
            self.top = 0
        self.top = max(0, min(self.top, len(queue) - fits))
        for i, task in enumerate(queue[self.top : self.top + fits], self.top):
            self.draw_task(c, task, i + 1, y, row)
            y += row
        if ghost:
            c.box(QRectF(INSET - 10, y + 1, self.width() - 2 * INSET + 20, row - 2), theme.hover)
            self.number(c, len(queue) + 1, y + row / 2)
            c.text(TEXT, y + row / 2, ghost, theme.soft, BODY, room=self.width() - TEXT - INSET)
            y += row
        if over:
            after = len(queue) - self.top - fits
            parts = (f"{self.top} above" if self.top else "", f"{after} more" if after else "")
            words = ", ".join(filter(None, parts))
            c.text(TEXT, y + row / 2 - 2, words, theme.faint, SMALL)

    def number(self, c: Canvas, number: int, middle: float) -> None:
        c.text(INSET + 10, middle, str(number), c.theme.faint, SMALL, align=1)

    def draw_task(self, c: Canvas, task: Task, number: int, y: float, tall: float) -> None:
        theme, session, middle = c.theme, self.session, y + tall / 2
        area = QRectF(INSET - 10, y, self.width() - 2 * INSET + 20, tall)
        over = self.hit(area, partial(session.choose, task), session.enter)
        if self.lit(task) or over:
            c.box(area, theme.chosen if self.lit(task) else theme.hover)
        self.number(c, number, middle)
        right = float(self.width() - INSET)
        due = session.desk.deadline_of(task)
        if due:
            late = due.day < session.desk.today
            words = session.desk.day_name(due.day)
            c.text(right, middle, words, theme.alert if late else theme.soft, BODY, align=1)
            right -= metrics(BODY).horizontalAdvance(words) + 20
        shade = theme.soft if task.waits_on else theme.ink
        x = c.text(TEXT, middle, task.title, shade, BODY, MEDIUM, room=(right - TEXT) * 0.7) + 14
        step = task.current()
        words = f"waiting on {task.waits_on}" if task.waits_on else task.note
        if not words and step and task.share():
            words = step.title
        if words and right - x > 60:
            c.text(x, middle, words, theme.faint, BODY, room=right - x)

    # The weeks

    def ghost_day(self) -> int | None:
        made = self.session.reading
        return made.day if made else None

    def weeks(self) -> range:
        """Next week shows once something is due in it, or is about to be."""
        soon = self.ghost_day() or 0
        return range(2 if self.session.desk.next_week_used() or soon > 6 else 1)

    def columns(self) -> list[tuple[float, float]]:
        """Each weekday's left edge and width. They don't move with what's in them."""
        whole = self.width() - 2 * INSET + 2 * PAD
        unit = whole / (5 + 2 * WEEKEND)
        widths = [unit] * 5 + [unit * WEEKEND] * 2
        return [(INSET - PAD + sum(widths[:i]), wide) for i, wide in enumerate(widths)]

    def cell(self, day: int) -> list[tuple[Deadline | None, str, list[str]]]:
        """What a day holds: each deadline, its handle, and its title in lines that fit."""
        desk, room = self.session.desk, self.columns()[day % 7][1] - 2 * PAD
        made: list[tuple[Deadline | None, str, list[str]]] = []
        for due in desk.on_day(day)[:MOST]:
            handle = "" if due.done else desk.label(due)
            made.append((due, handle, wrap(due.title, room, indent(handle))))
        reading = self.session.reading
        if reading and reading.day == day:
            title = reading.ghost or (reading.target.title if reading.target else "")
            made.append((None, "", wrap(title, room, 0)))
        return made

    def week_height(self, week: int) -> float:
        lines = [sum(len(e[2]) * LINE + 7 for e in self.cell(week * 7 + d)) for d in range(7)]
        least = 3 if week == 0 else 1  # so that adding one seldom moves the rest
        return 30 + max(least * (LINE + 7), *lines)

    def weeks_height(self) -> float:
        return sum(self.week_height(week) + 6 for week in self.weeks())

    def draw_weeks(self, c: Canvas, y: float) -> None:
        for week in self.weeks():
            tall = self.week_height(week)
            c.rule(INSET, self.width() - INSET, y)
            for day, (left, wide) in enumerate(self.columns(), week * 7):
                self.draw_day(c, day, QRectF(left, y + 1, wide, tall))
            y += tall + 6

    def draw_day(self, c: Canvas, day: int, area: QRectF) -> None:
        theme, today = c.theme, self.session.desk.today
        left = area.left() + PAD
        if day == today:
            c.box(area, theme.band, 0)
        target = day == self.ghost_day()
        if target:
            c.box(area.adjusted(1, 1, -1, -1), theme.hover, 4, theme.rim)
        shade = theme.ink if day == today or target else theme.faint if day < today else theme.soft
        weight = SEMI if day == today else REGULAR
        c.text(left, area.top() + 15, f"{DAYS[day % 7]} {day + FIRST_DATE}", shade, SMALL, weight)
        y = area.top() + 30
        for due, handle, lines in self.cell(day):
            tall = len(lines) * LINE
            shade = theme.soft
            if due:
                spot = QRectF(left - 5, y - 2, area.width() - 2 * PAD + 10, tall + 4)
                over = self.hit(spot, partial(self.session.choose, due), self.session.enter)
                if not due.done and (self.lit(due) or over):
                    c.box(spot, theme.chosen if self.lit(due) else theme.hover, 4)
                late = due.day < today and not due.done
                shade = theme.alert if late else theme.faint if due.done else theme.text
            c.text(left, y + LINE / 2, handle, theme.faint, TINY)
            for i, words in enumerate(lines):
                x = left + (0 if i else indent(handle))
                end = c.text(x, y + LINE / 2, words, shade, SMALL)
                if due and due.done:
                    c.p.fillRect(QRectF(x, y + LINE / 2, end - x, 1), theme.faint)
                y += LINE
            y += 7


def indent(handle: str) -> float:
    return metrics(TINY).horizontalAdvance(handle) + 5 if handle else 0


def wrap(words: str, room: float, first: float) -> list[str]:
    """Break between words to fit, up to three lines. The first line starts after the handle."""
    lines, measure = [""], metrics(SMALL)
    for word in words.split():
        longer = f"{lines[-1]} {word}".strip()
        free = room - (first if len(lines) == 1 else 0)
        if lines[-1] and measure.horizontalAdvance(longer) > free:
            lines.append(word)
        else:
            lines[-1] = longer
    if len(lines) > 3:
        lines = [*lines[:2], f"{lines[2]}…"]
    return lines
