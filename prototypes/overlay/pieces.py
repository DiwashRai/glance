"""The small parts the designs share: step bars, wrapped titles, meetings, runs, the words."""

from __future__ import annotations

from dataclasses import dataclass
from functools import partial

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont
from reused import (
    DAY,
    DAYS,
    FIRST_DATE,
    HELP,
    HOUR,
    MEDIUM,
    MINUTE,
    REGULAR,
    Canvas,
    Deadline,
    Desk,
    Meeting,
    Run,
    Session,
    Surface,
    Task,
    ago,
    clock,
    metrics,
)

NEAR = 10  # minutes before a meeting when it turns orange
LOG = 20


def fit(
    words: str,
    size: int,
    room: float,
    most: int,
    weight: QFont.Weight = REGULAR,
    indent: float = 0,
) -> list[str]:
    """Broken between words to fit, in up to `most` lines. The first starts `indent` in."""
    measure, lines = metrics(size, weight), [""]
    for word in words.split():
        longer = f"{lines[-1]} {word}".strip()
        free = room - (indent if len(lines) == 1 else 0)
        if lines[-1] and measure.horizontalAdvance(longer) > free:
            lines.append(word)
        else:
            lines[-1] = longer
    if len(lines) > most:
        rest, free = " ".join(lines[most - 1 :]), room - (indent if most == 1 else 0)
        lines = [*lines[: most - 1], measure.elidedText(rest, Qt.TextElideMode.ElideRight, free)]
    return lines


def bar_width(task: Task, each: float = 17) -> float:
    """Up to eight steps get full-length pieces. More share the same room."""
    count = len(task.steps)
    return count * max(5.0, min(each, 8 * each / count)) - 3 if count else 0


def draw_bar(
    c: Canvas,
    task: Task,
    active: bool,
    x: float,
    middle: float,
    wide: float,
    on_white: bool = False,
) -> None:
    """A piece for each step, lit once it's done. Blue is the one I'm on now."""
    current = task.current() if active else None
    lit, dim = (c.theme.chip, c.theme.text) if on_white else (c.theme.soft, c.theme.chip)
    each = (wide + 3) / max(1, len(task.steps))
    for i, step in enumerate(task.steps):
        shade = c.theme.now if step is current else lit if step.done else dim
        c.box(QRectF(x + i * each, middle - 2, each - 3, 4), shade, 1.5)


def step_lines(session: Session, task: Task) -> list[tuple[int, str]]:
    """Each step's place and title, with the one still being typed, whose place is -1."""
    made = session.reading
    lines = [(i, step.title) for i, step in enumerate(task.steps)]
    if made and made.step and made.target is task:
        lines.insert(made.step_at, (-1, made.step))
    return lines


def around(count: int, focus: int, most: int) -> range:
    """Which of a long list to show. It starts at the first, and moves on only as far as it must
    for the one that matters to be in it, with one more after that."""
    first = max(0, min(focus - most + 2, count - most))
    return range(first, min(count, first + most))


@dataclass(frozen=True)
class Words:
    text: str
    shade: QColor


def meetings(c: Canvas, desk: Desk) -> list[Words]:
    """The next meeting or two. That there is none is worth knowing too."""
    theme, hour = c.theme, desk.moment % DAY / HOUR
    ahead = [m for m in desk.meetings if m.day == desk.today and m.end > hour]
    ahead.sort(key=lambda m: m.start)
    if not ahead:
        return [Words("No more meetings today", theme.soft)]
    made = [meeting(c, m, hour) for m in ahead[:2]]
    return [made[0], *(Words(f"then {w.text}", theme.faint) for w in made[1:])]


def meeting(c: Canvas, m: Meeting, hour: float) -> Words:
    away = round((m.start - hour) * HOUR / MINUTE)
    if away <= 0:
        return Words(f"{m.title} until {clock(m.end)}", c.theme.now)
    if away <= NEAR:
        return Words(f"{m.title} in {away} min", c.theme.alert)
    return Words(f"{clock(m.start)} {m.title}", c.theme.text)


def day_words(desk: Desk, due: Deadline) -> str:
    """A late one says so in words, so the orange isn't the only thing saying it."""
    if due.day < desk.today:
        return f"Late, {DAYS[due.day % 7]}"
    return desk.day_name(due.day).capitalize()


def date(day: int) -> str:
    return f"{DAYS[day % 7]} {day + FIRST_DATE}"


# Runs


def sorted_runs(desk: Desk) -> list[Run]:
    """What needs me, then what's going on, then what passed."""
    return sorted(desk.runs, key=lambda run: 0 if run.failed else 2 if run.ended else 1)


def runs_height(desk: Desk) -> float:
    return sum(34 + (len(run.log) * LOG + 8 if run.failed else 0) for run in desk.runs) + 34


def draw_runs(c: Canvas, desk: Desk, x: float, y: float, right: float) -> None:
    theme = c.theme
    for run in sorted_runs(desk):
        middle, shade = y + 17, theme.ink
        if run.failed:
            c.cross(x + 7, middle, theme.alert, theme.side)
            words, tone = f"failed {ago(desk.moment - run.ended)}", theme.alert
        elif run.ended:
            c.tick(x + 7, middle, theme.chip, theme.soft)
            words, tone, shade = ago(desk.moment - run.ended), theme.faint, theme.soft
        else:
            c.ring(x + 7, middle, run.share(desk.moment), theme.now)
            left = max(1, round((run.began + run.usual - desk.moment) / MINUTE))
            words, tone = f"about {left} min left", theme.now
        end = c.text(x + 26, middle, run.title, shade, 15, MEDIUM, room=right - x - 200)
        c.text(end + 14, middle, words, tone, 15)
        y += 34
        for i, line in enumerate(run.log if run.failed else ()):
            shade = theme.soft if i else theme.text
            c.text(x + 26, y + LOG / 2, line, shade, 13, room=right - x - 26, mono=True)
            y += LOG
        y += 8 if run.failed and run.log else 0
    names = ", ".join(title.removeprefix("Run ").lower() for title, _ in desk.commands)
    c.text(x + 26, y + 17, f"run …   {names}", theme.faint, 13, room=right - x - 26)


def run_words(c: Canvas, desk: Desk) -> list[Words]:
    """Only what has gone wrong or is going on. A run that passed has nothing to tell me."""
    made = [Words(f"{run.title} failed", c.theme.alert) for run in desk.runs if run.failed]
    for run in desk.runs:
        if not run.ended:
            made.append(Words(f"{run.title} {run.share(desk.moment):.0%}", c.theme.soft))
    return made[:2]


def draw_run_words(c: Canvas, at: Surface, session: Session, right: float, middle: float) -> None:
    if session.view == "Runs":
        return
    for words in reversed(run_words(c, session.desk)):
        left = right - metrics(13).horizontalAdvance(words.text)
        spot = QRectF(left - 8, middle - 13, right - left + 16, 26)
        if at.hit(spot, partial(session.show, "Runs")):
            c.box(spot, c.theme.hover)
        c.text(left, middle, words.text, words.shade, 13)
        right = left - 20


# Every word the line knows

LINE = 23


def help_height(columns: int) -> float:
    return max(sum(len(HELP[i][1]) * LINE + 36 for i in side) for side in split(columns))


def split(columns: int) -> tuple[tuple[int, ...], ...]:
    return ((0,), (1,), (2, 3)) if columns == 3 else ((0, 2), (1, 3))


def draw_help(c: Canvas, x: float, y: float, right: float, columns: int) -> None:
    """Each column is as wide as its words need, and what's left over goes between them."""
    measure = metrics(13)
    leads = [max(measure.horizontalAdvance(e) for e, _ in rows) + 16 for _, rows in HELP]
    needs = [
        max(leads[i] + max(measure.horizontalAdvance(does) for _, does in HELP[i][1]) for i in side)
        for side in split(columns)
    ]
    gap = min(72.0, (right - x - sum(needs)) / max(1, columns - 1))
    for groups, wide in zip(split(columns), needs, strict=True):
        top = y
        for i in groups:
            name, examples = HELP[i]
            c.text(x, top + 8, name, c.theme.faint, 13)
            top += 28
            for example, does in examples:
                c.text(x, top + 8, example, c.theme.ink, 13)
                c.text(x + leads[i], top + 8, does, c.theme.soft, 13)
                top += LINE
            top += 8
        x += wide + gap
