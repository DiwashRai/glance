"""Caption: a few lines over my work, like subtitles.

It opens with only the answer to "what was I doing, and what's next?". Then the words I type
decide what else shows. `switch` brings up the queue, a day brings up the deadlines, `note` the
scratch note. Each line has a plate no wider than its words, and the work underneath is never
dimmed. The command line stays where it is and the lines stack up from it.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import partial

from entry import HELP_WORDS, Keys, answer, draw_answer, hints_wide
from overlay import Overlay
from pieces import (
    LOG,
    around,
    bar_width,
    day_words,
    draw_bar,
    draw_help,
    help_height,
    meetings,
    run_words,
    sorted_runs,
    step_lines,
)
from PySide6.QtCore import QRect, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QMouseEvent, QPainterPath, QPen
from PySide6.QtWidgets import QWidget
from reused import (
    MEDIUM,
    MINUTE,
    REGULAR,
    SCRATCH,
    SEMI,
    Act,
    Canvas,
    Deadline,
    Item,
    Session,
    Task,
    ago,
    metrics,
)

WIDE = 820
ROW = 34
GAP = 8  # between one group of lines and the next
INSET = 14  # a plate's edge to its words
BELOW = 62  # from the command line down to the taskbar
LAYERS = ("Now", "Queue", "Due", "Runs", "All")  # what Tab goes through
NOTE = 352
WORDS = {"note": "Scratch", "run": "Runs", "runs": "Runs", "clear": "Runs", "d": "Due"}


@dataclass(frozen=True)
class Piece:
    """A run of words, a step bar or a mark, somewhere along a line."""

    words: str = ""
    shade: QColor | None = None
    size: int = 15
    weight: QFont.Weight = REGULAR
    bar: Task | None = None
    mark: str = ""
    mono: bool = False
    before: float = 12  # the space in front

    def wide(self) -> float:
        if self.bar:
            return bar_width(self.bar)
        if self.mark:
            return 14
        return metrics(self.size, self.weight, self.mono).horizontalAdvance(self.words)


@dataclass(frozen=True)
class Plate:
    pieces: tuple[Piece, ...]
    act: Act | None = None
    lit: bool = False
    tall: float = ROW
    new: bool = False  # not there until Enter

    def wide(self, most: float) -> float:
        return min(most, sum(p.before + p.wide() for p in self.pieces) + 2 * INSET)


type Groups = list[list[Plate]]


def outline(widths: list[float], talls: list[float], top: float) -> QPainterPath:
    """One shape around lines of different lengths, each as wide as its words."""
    shape, y, before = QPainterPath(), top, 0.0
    shape.setFillRule(Qt.FillRule.WindingFill)  # so that where two overlap isn't a hole
    for wide, tall in zip(widths, talls, strict=True):
        shape.addRoundedRect(QRectF(0.5, y, wide - 1, tall), 7, 7)
        if before:  # no corners where two lines meet
            shape.addRect(QRectF(0.5, y - 8, min(before, wide) - 9, 16))
            shape.addRect(QRectF(0.5, y - 8, 20, 16))
        y, before = y + tall, wide
    return shape.simplified()


class Caption(Overlay):
    name = "Caption"
    size_ = 20
    keys = Keys((("↓", "queue"), ("Tab", "due, runs, all of it"), ("?", "words"), ("Esc", "back")))

    def __init__(self, session: Session, parent: QWidget | None = None) -> None:
        super().__init__(session, parent)
        self.asked = 0
        self.top = 0.0
        self.entry.tab.connect(self.next_layer)

    def area(self, screen: QRect) -> QRect:
        wide, tall = min(WIDE, screen.width() - 40), screen.height() - 20
        left = screen.x() + (screen.width() - wide) // 2
        return QRect(left, screen.y() + 20, wide, tall)

    def place(self) -> None:
        self.entry.setGeometry(INSET, self.line() + 4, self.width() - 2 * INSET, 40)
        if self.pad:
            top = self.line() - GAP - NOTE + 12
            self.pad.setGeometry(INSET + 6, top, self.width() - 40, NOTE - 18)

    def line(self) -> int:
        """The command line's top. It's the one thing that never moves."""
        return self.height() - BELOW - 48

    def appear(self, screen: QRect) -> None:
        self.asked = 0
        super().appear(screen)

    def looked(self) -> None:
        """The keys are still down, so I'm reading, not about to type. Then all of it can show."""
        self.asked = LAYERS.index("All")
        super().looked()

    def next_layer(self) -> None:
        self.session.choose(None)
        self.asked = (self.asked + 1) % len(LAYERS)
        self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        """Between the plates is my work, so a click there puts this away."""
        before = self.under()
        super().mousePressEvent(event)
        if not before and self.isVisible() and event.position().y() < self.line():
            self.leave()

    # What to show

    def layer(self) -> str:
        """What the typed words need to see, else what I asked for with Tab or the arrows."""
        session = self.session
        made, chosen = session.reading, session.chosen()
        if session.view in ("Notes", "Runs"):
            return session.view
        if session.text.strip() in HELP_WORDS:
            return "Help"
        if session.breaking() or made and made.step:
            return "Steps"
        if not made:
            if chosen:
                return "Due" if isinstance(chosen, Deadline) else "Queue"
            return LAYERS[self.asked]
        word = session.text.split()[0].lower()
        if made.day is not None or isinstance(made.target, Deadline):
            return "Due"
        if word in WORDS:
            return WORDS[word]
        if made.target is session.desk.active or "timer" in word or word == "undo":
            return "Now"
        return "Queue"

    def groups(self, c: Canvas, layer: str) -> Groups:
        room = self.line() - 2 * GAP
        if layer == "Queue":
            title = self.title(c)
            return [[title], self.queue(c, int((room - title.tall - GAP) // ROW))]
        if layer == "All":
            now, due = self.now(c), self.due(c)
            if self.session.desk.queue:
                del now[-2]  # the next one is the first in the queue
            room -= sum(one.tall for one in (*now, *due)) + 2 * GAP
            return [now, self.queue(c, max(2, int(room // ROW))), due]
        made: dict[str, Callable[[Canvas], list[Plate]]] = {
            "Now": self.now,
            "Due": self.due,
            "Steps": self.steps,
            "Runs": self.runs,
            "Scratch": self.scratch,
        }
        return [made[layer](c)]

    def lit(self, item: Item) -> bool:
        made = self.session.reading
        if made and made.target:
            return made.target is item
        return self.session.chosen() is item

    def pick(self, item: Item) -> Act:
        return partial(self.session.choose, item)

    def title(self, c: Canvas) -> Plate:
        """The active task, which is the first line of whatever else shows."""
        theme, desk = c.theme, self.session.desk
        task = desk.active
        if not task:
            return Plate((Piece("Nothing active", theme.soft, 19, SEMI, before=0),), tall=42)
        pieces = [
            Piece(mark="dot", shade=theme.now, before=0),
            Piece(task.title, theme.ink, 19, SEMI, before=6),
        ]
        if task.steps:
            pieces.append(Piece(bar=task, before=16))
        act = partial(self.session.break_down, task)
        return Plate(tuple(pieces), act, self.lit(task), tall=42)

    def now(self, c: Canvas) -> list[Plate]:
        """The two big questions, then whatever can't wait: a meeting, a late deadline."""
        theme, desk, lines = c.theme, self.session.desk, [self.title(c)]
        task, step = desk.active, desk.active.current() if desk.active else None
        if task and step:
            pieces = [
                Piece(mark="now", before=0),
                Piece(step.title, theme.ink, weight=MEDIUM, before=10),
            ]
            if task.note:
                pieces.append(Piece(f"left off at: {task.note}", theme.soft, 14))
            lines.append(Plate(tuple(pieces)))
        elif task and task.note:
            lines.append(Plate((Piece(f"Left off at: {task.note}", theme.soft, before=0),)))
        if desk.queue:
            first = desk.queue[0]
            row = [Piece("Next", theme.faint, 14, before=0)]
            row.append(Piece(first.title, theme.ink, weight=MEDIUM))
            if first.waits_on:
                row.append(Piece(f"waiting on {first.waits_on}", theme.faint, 14))
            if len(desk.queue) > 1:
                row.append(Piece(f"+{len(desk.queue) - 1}", theme.faint, 14))
            lines.append(Plate(tuple(row), self.pick(first)))
        late = [d for d in desk.open_deadlines() if d.day < desk.today]
        words = meetings(c, desk)[0]
        last = [Piece(words.text, words.shade, before=0)]
        last += [Piece(f"Late: {d.title}", theme.alert, before=22) for d in late[:2]]
        last += [
            Piece(w.text, w.shade, before=22)
            for w in run_words(c, desk)[:1]
            if w.shade == theme.alert
        ]
        lines.append(Plate(tuple(last)))
        return lines

    def queue(self, c: Canvas, most: int) -> list[Plate]:
        theme, session, desk = c.theme, self.session, self.session.desk
        made = session.reading
        ghost = made.ghost if made and made.day is None else ""
        lines = [self.queued(c, task, i + 1) for i, task in enumerate(desk.queue)]
        if ghost:
            pieces = self.number(c, len(lines) + 1), Piece(ghost, theme.text, weight=MEDIUM)
            lines.append(Plate(pieces, new=True))
        if not lines:
            return [Plate((Piece("The queue is empty", theme.soft, before=0),))]
        if len(lines) <= most:
            return lines
        lit = next((i for i, task in enumerate(desk.queue) if self.lit(task)), 0)
        shown = around(len(lines), len(lines) - 1 if ghost else lit, most - 1)
        above, below = shown.start, len(lines) - shown.stop
        words = ", ".join(w for n, w in ((above, f"{above} above"), (below, f"{below} more")) if n)
        return [*(lines[i] for i in shown), Plate((Piece(words, theme.faint, 14, before=28),))]

    def number(self, c: Canvas, number: int) -> Piece:
        words = str(number)
        return Piece(words, c.theme.faint, 13, before=16 - metrics(13).horizontalAdvance(words))

    def queued(self, c: Canvas, task: Task, number: int) -> Plate:
        theme, desk = c.theme, self.session.desk
        shade = theme.soft if task.waits_on else theme.ink
        pieces = [self.number(c, number), Piece(task.title, shade, weight=MEDIUM)]
        if task.steps:
            pieces.append(Piece(bar=task, before=14))
        words = f"waiting on {task.waits_on}" if task.waits_on else task.note
        due = desk.deadline_of(task)
        if due:
            shade = theme.alert if due.day < desk.today else theme.soft
            pieces.append(Piece(day_words(desk, due), shade, 14))
        elif words:
            pieces.append(Piece(words, theme.faint, 14))
        return Plate(tuple(pieces), self.pick(task), self.lit(task))

    def due(self, c: Canvas) -> list[Plate]:
        """In date order, with the one being typed where it will go."""
        theme, session, desk = c.theme, self.session, self.session.desk
        made, rows = session.reading, [(d.day, d.title, d) for d in desk.open_deadlines()]
        found: list[tuple[int, str, Deadline | None]] = [*rows]
        if made and made.day is not None:
            if isinstance(made.target, Deadline):
                found = [row for row in found if row[2] is not made.target]
            title = made.ghost or (made.target.title if made.target else "")
            found = sorted([*found, (made.day, title, None)], key=lambda row: row[0])
        names = [
            day_words(desk, d) if d else desk.day_name(day).capitalize() for day, _, d in found
        ]
        column = max((metrics(14).horizontalAdvance(name) for name in names), default=0) + 14
        lines: list[Plate] = []
        for (day, title, item), name in zip(found, names, strict=True):
            shade = theme.alert if day < desk.today else theme.soft
            pieces = [Piece(desk.label(item) if item else "new", theme.faint, 13, before=0)]
            pieces.append(Piece(name, shade, 14, before=34 - pieces[0].wide()))
            gap = column - pieces[1].wide()
            pieces.append(Piece(title, theme.ink, weight=MEDIUM, before=gap))
            lines.append(
                Plate(
                    tuple(pieces),
                    self.pick(item) if item else None,
                    bool(item and self.lit(item)),
                    new=not item,
                )
            )
        return lines or [Plate((Piece("Nothing is due", theme.soft, before=0),))]

    def steps(self, c: Canvas) -> list[Plate]:
        theme, session = c.theme, self.session
        made, target = session.reading, session.reading.target if session.reading else None
        task = session.breaking() or (target if isinstance(target, Task) else None)
        if not task:
            return [self.title(c)]
        active, breaking = task is session.desk.active, session.breaking() is task
        head = self.title(c)
        if not active:
            pieces = [Piece(task.title, theme.ink, 19, SEMI, before=0)]
            pieces += [Piece(bar=task, before=16)] if task.steps else []
            pieces.append(Piece("not started", theme.faint, 14))
            head = Plate(tuple(pieces), tall=42)
        now = task.steps.index(current) if (current := task.current()) else -1
        rows = step_lines(session, task)
        places = [at for at, _ in rows]
        focus = session.step if breaking and session.step >= 0 else now
        spot = places.index(-1) if -1 in places else max(0, focus)
        lines: list[Plate] = []
        for i in around(len(rows), spot, 12):
            at, title = rows[i]
            done, here = at >= 0 and task.steps[at].done, active and at == now
            mark = "done" if done else "now" if here else "open"
            shade = theme.faint if done else theme.ink
            pieces = (Piece(mark=mark, before=0), Piece(title, shade, before=10))
            act = partial(session.break_down, task, at) if at >= 0 else None
            lines.append(Plate(pieces, act, breaking and 0 <= at == session.step, new=at < 0))
        if not rows and not made:
            lines.append(Plate((Piece("Each line you type is a step", theme.soft, before=0),)))
        return [head, *lines]

    def runs(self, c: Canvas) -> list[Plate]:
        theme, desk, lines = c.theme, self.session.desk, list[Plate]()
        for run in sorted_runs(desk):
            mark, words, tone = "done", ago(desk.moment - run.ended), theme.faint
            if run.failed:
                mark, words, tone = "failed", f"failed {words}", theme.alert
            elif not run.ended:
                left = max(1, round((run.began + run.usual - desk.moment) / MINUTE))
                mark, words, tone = "going", f"about {left} min left", theme.now
            pieces = (
                Piece(mark=mark, before=0),
                Piece(run.title, theme.ink, weight=MEDIUM, before=10),
                Piece(words, tone, 14),
            )
            lines.append(Plate(pieces))
            for log in run.log if run.failed else ():
                words = Piece(log, theme.soft, 13, before=24, mono=True)
                lines.append(Plate((words,), tall=LOG + 6))
        names = ", ".join(title.removeprefix("Run ").lower() for title, _ in desk.commands)
        words = f"run …   {names}"
        return [*lines, Plate((Piece(words, theme.faint, 14, before=0),))]

    def scratch(self, c: Canvas) -> list[Plate]:
        """The end of the note the line will be added to."""
        theme, session = c.theme, self.session
        path, made = session.notes / SCRATCH, session.reading
        old = path.read_text("utf-8").split("\n") if path.is_file() else []
        last = [line for line in old if line.strip()][-4:]
        lines = [Plate((Piece(SCRATCH, theme.faint, 14, before=0),))]
        lines += [Plate((Piece(line, theme.soft, before=0),)) for line in last]
        if made and made.note:
            lines.append(Plate((Piece(made.note, theme.ink, before=0),), new=True))
        return lines

    # Drawing

    def draw(self, c: Canvas) -> None:
        theme, session, line = c.theme, self.session, self.line()
        layer, wide = self.layer(), self.width()
        y = line - float(GAP)
        if layer == "Notes":
            self.draw_panel(c, y - NOTE, NOTE)
        elif layer == "Help":
            tall = help_height(2) + 20
            self.draw_panel(c, y - tall, tall)
            draw_help(c, INSET + 6, y - tall + 18, wide - INSET, 2)
        else:
            groups = self.groups(c, layer)
            y -= sum(one.tall for group in groups for one in group) + GAP * (len(groups) - 1)
            for group in groups:
                y = self.draw_group(c, group, y) + GAP
        field = QRectF(0.5, line + 0.5, wide - 1, 47)
        c.box(field, c.theme.side, 8, theme.edge if self.entry.field.hasFocus() else theme.rim)
        self.draw_below(c, line + 48 + 20, session)

    def draw_group(self, c: Canvas, group: list[Plate], y: float) -> float:
        widths = [one.wide(self.width()) for one in group]
        c.p.setPen(QPen(c.theme.chosen, 1))
        c.p.setBrush(c.theme.side)
        c.p.drawPath(outline(widths, [one.tall for one in group], y))
        for one, wide in zip(group, widths, strict=True):
            self.draw_line(c, one, QRectF(0, y, wide, one.tall))
            y += one.tall
        return y

    def draw_panel(self, c: Canvas, y: float, tall: float) -> None:
        c.box(QRectF(0.5, y + 0.5, self.width() - 1, tall - 1), c.theme.side, 8, c.theme.line)

    def draw_below(self, c: Canvas, middle: float, session: Session) -> None:
        """What Enter will do, on a plate of its own under the line."""
        says, works, hints = answer(session, self.shown_keys())
        wide = metrics(15).horizontalAdvance(says) + 21 if says else 0
        wide += (metrics(11).horizontalAdvance("↵") + 19 if works else 0) + hints_wide(hints, 13)
        if wide:
            wide = min(self.width() - 1.0, wide + 2 * INSET - (16 if hints else 18))
            c.box(QRectF(0.5, middle - 15, wide, 30), c.theme.side, 6)
            draw_answer(c, session, INSET, middle, wide - INSET + 16, self.shown_keys())

    def draw_line(self, c: Canvas, one: Plate, area: QRectF) -> None:
        theme, middle, x = c.theme, area.center().y(), float(INSET)
        over = one.act is not None and self.hit(area, one.act, self.entry.enter)
        if one.lit or over or one.new:
            edge = theme.ink if one.lit else theme.soft if one.new else None
            box = area.adjusted(3.5, 2.5, -3.5, -2.5)
            c.box(box, theme.chosen if one.lit or over else None, 5, edge)
        for piece in one.pieces:
            x += piece.before
            if x > area.width() - INSET:
                break
            self.draw_piece(c, piece, x, middle, area.width() - INSET - x)
            x += piece.wide()

    def draw_piece(self, c: Canvas, piece: Piece, x: float, middle: float, room: float) -> None:
        if piece.bar:
            active = piece.bar is self.session.desk.active
            draw_bar(c, piece.bar, active, x, middle, piece.wide())
        elif piece.mark:
            self.draw_mark(c, piece.mark, x + 7, middle)
        elif room > min(24.0, piece.wide() - 1):
            shade, size, weight = piece.shade or c.theme.ink, piece.size, piece.weight
            c.text(x, middle, piece.words, shade, size, weight, room=room + 1, mono=piece.mono)

    def draw_mark(self, c: Canvas, mark: str, x: float, middle: float) -> None:
        theme = c.theme
        if mark == "dot":
            c.dot(x - 2, middle, 4, theme.now)
        elif mark == "done":
            c.tick(x, middle, theme.chip, theme.soft)
        elif mark == "failed":
            c.cross(x, middle, theme.alert, theme.side)
        else:
            shade = theme.edge if mark == "open" else theme.now
            c.ring(x, middle, 0.5 if mark == "going" else 0, shade)
