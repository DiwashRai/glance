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
STEP = 24  # a step's line
MOST_STEPS = 6  # the active task's steps drawn at once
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
        if self.lit(task) and not self.session.breaking():
            c.box(QRectF(INSET - 10, 16, left - INSET - 4, 40), theme.chosen)
        c.dot(INSET + 5, 36, 4, theme.now)
        c.text(TEXT, 36, task.title, theme.ink, NOW, SEMI, room=room)
        y = 56.0
        if task.note and not task.current():
            c.text(TEXT, 64, f"Left off at: {task.note}", theme.soft, BODY, room=room)
            y = 78
        if task.steps:
            self.draw_bar(c, task, TEXT, y + 5)
            y += 14
        return self.draw_steps(c, task, y, MOST_STEPS) + 12

    # Steps

    def bar_width(self, task: Task) -> float:
        """Up to eight steps get full-length pieces. More share the same room."""
        count = len(task.steps)
        return count * max(5.0, min(17.0, 8 * 17 / count)) - 3 if count else 0

    def draw_bar(self, c: Canvas, task: Task, x: float, middle: float) -> None:
        """A piece for each step, lit once it's done. Blue is the one I'm on now."""
        current = task.current() if task is self.session.desk.active else None
        each = (self.bar_width(task) + 3) / len(task.steps)
        for i, step in enumerate(task.steps):
            shade = c.theme.now if step is current else c.theme.soft if step.done else c.theme.chip
            c.box(QRectF(x + i * each, middle - 2, each - 3, 4), shade, 1.5)

    def step_lines(self, task: Task) -> list[tuple[int, str]]:
        """Each step's place, and the words of one still being typed, whose place is -1."""
        made, lines = self.session.reading, [(i, "") for i in range(len(task.steps))]
        if made and made.step and made.target is task:
            lines.insert(made.step_at, (-1, made.step))
        return lines

    def unfolded(self, task: Task) -> bool:
        """A queued task is one line, until I'm adding to its steps."""
        made = self.session.reading
        adding = bool(made and made.step and made.target is task)
        return adding or self.session.breaking() is task

    def draw_steps(self, c: Canvas, task: Task, y: float, most: int) -> float:
        """The steps, one a line. If they don't all fit, the ones around the one that matters."""
        theme, session = c.theme, self.session
        lines, current = self.step_lines(task), task.current()
        breaking = session.breaking() is task
        spots = [i for i, _ in lines]
        now = task.steps.index(current) if current else -1
        focus = -1 if -1 in spots else session.step if breaking and session.step >= 0 else now
        middle = spots.index(focus) if focus in spots else len(lines) - 1
        if breaking and session.step < 0:
            middle = len(lines) - 1  # new ones go at the end, so show the end
        first = max(0, min(middle - 1, len(lines) - most))
        shown = lines[first : first + most]
        for at, words in shown:
            mark, area = y + STEP / 2, QRectF(TEXT - 6, y, self.width() - TEXT - INSET + 16, STEP)
            if at < 0:
                c.box(area, theme.hover)
                c.ring(TEXT + 7, mark, 0, theme.edge)
                c.text(TEXT + 24, mark, words, theme.soft, BODY, room=area.width() - 40)
                y += STEP
                continue
            step, picked = task.steps[at], breaking and at == session.step
            over = self.hit(area, partial(session.break_down, task, at))
            if picked or over:
                c.box(area, theme.chosen if picked else theme.hover)
            self.hit(QRectF(TEXT - 6, y, 26, STEP), partial(session.tick_step, task, at))
            here = step is current and task is session.desk.active
            if step.done:
                c.tick(TEXT + 7, mark, theme.chip, theme.soft)
            else:
                c.ring(TEXT + 7, mark, 0, theme.now if here else theme.edge)
            shade = theme.faint if step.done else theme.ink if here else theme.soft
            x = c.text(TEXT + 24, mark, step.title, shade, BODY, room=area.width() - 40) + 14
            free = self.width() - INSET - x
            if here and task.note and free > 60:
                c.text(x, mark, f"left off at: {task.note}", theme.faint, BODY, room=free)
            y += STEP
        hidden = outside(first, len(lines) - first - len(shown))
        if hidden:
            c.text(TEXT + 24, y + STEP / 2 - 2, hidden, theme.faint, SMALL)
            y += STEP
        return y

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
        wide = next((task for task in queue if self.unfolded(task)), None)
        most = max(2, min(MOST_STEPS + 2, int((bottom - y - 3 * TIGHT) // STEP) - 1))
        count = len(self.step_lines(wide)) if wide else 0
        bottom -= STEP * (min(count, most) + (count > most)) + (6 if count else 0)
        row = ROW if y + ROW * (len(queue) + bool(ghost)) <= bottom else TIGHT
        fits = max(1, int((bottom - y) // row)) - bool(ghost)
        focus = next((i for i, task in enumerate(queue) if self.lit(task) or task is wide), None)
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
            if task is wide and count:
                y = self.draw_steps(c, task, y, most) + 6
        if ghost:
            c.box(QRectF(INSET - 10, y + 1, self.width() - 2 * INSET + 20, row - 2), theme.hover)
            self.number(c, len(queue) + 1, y + row / 2)
            c.text(TEXT, y + row / 2, ghost, theme.soft, BODY, room=self.width() - TEXT - INSET)
            y += row
        if over:
            words = outside(self.top, len(queue) - self.top - fits)
            c.text(TEXT, y + row / 2 - 2, words, theme.faint, SMALL)

    def number(self, c: Canvas, number: int, middle: float) -> None:
        c.text(INSET + 10, middle, str(number), c.theme.faint, SMALL, align=1)

    def draw_task(self, c: Canvas, task: Task, number: int, y: float, tall: float) -> None:
        theme, session, middle = c.theme, self.session, y + tall / 2
        area = QRectF(INSET - 10, y, self.width() - 2 * INSET + 20, tall)
        over = self.hit(area, partial(session.choose, task), session.enter)
        lit = self.lit(task) and not session.breaking()
        if lit or over:
            c.box(area, theme.chosen if lit else theme.hover)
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
        step, open_steps = task.current(), partial(session.break_down, task)
        count = "" if task.steps or not over else "add steps"
        if task.steps or count:
            wide = self.bar_width(task) or metrics(SMALL).horizontalAdvance(count)
            spot = QRectF(x - 7, middle - 11, wide + 14, 22)
            on = self.hit(spot, open_steps)
            c.box(spot, theme.chosen if on else None, 4, theme.rim if count or on else None)
            if task.steps:
                self.draw_bar(c, task, x, middle)
            c.text(x, middle, count, theme.ink if on else theme.soft, SMALL)
            x += wide + 14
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


def outside(above: int, below: int) -> str:
    return ", ".join(
        filter(None, (f"{above} above" if above else "", f"{below} more" if below else ""))
    )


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
