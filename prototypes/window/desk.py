"""What I have to do, and the rules for it. No drawing here.

A moment is seconds since this week's Monday at midnight. A day is 0 for this Monday to 13 for the
Sunday after next, so a deadline is a small number and "late" is a comparison.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
FULL = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
FIRST_DATE = 4  # this Monday is 4 January
MINUTE, HOUR, DAY = 60, 3600, 86400
SHOWN = 4  # tasks without a deadline the everyday view shows
FOLD = 7  # days a task without a deadline can lie untouched before it leaves the everyday view
NUMBER = re.compile(r"\d{4,}")


@dataclass
class Step:
    title: str
    done: bool = False


@dataclass
class Task:
    id: int
    title: str
    due: int | None = None
    steps: list[Step] = field(default_factory=list[Step])
    left_off: str = ""  # my own words on where I stopped
    touched: float = 0  # when I last worked on it, or added it
    started: bool = False
    left_for: str = ""  # the task that interrupted this one
    waits_on: str = ""
    freed: str = ""  # what it waited on, once that has finished
    done_on: int | None = None

    def finished(self) -> int:
        return sum(step.done for step in self.steps)

    def current(self) -> Step | None:
        return next((step for step in self.steps if not step.done), None)


@dataclass
class Meeting:
    title: str
    day: int
    start: float  # hours
    end: float


@dataclass
class Run:
    """Something working on its own: a build, a PR's checks, or a command of mine."""

    title: str
    began: float
    usual: float  # seconds it usually takes, from the runs before
    ended: float = 0
    failed: bool = False
    log: tuple[str, ...] = ()
    past: tuple[float, ...] = ()  # the last runs' lengths, below 0 for one that failed

    def share(self, moment: float) -> float:
        return 1.0 if self.ended else min(0.97, max(0.02, (moment - self.began) / self.usual))


@dataclass(frozen=True)
class Reason:
    rank: tuple[int, float]
    words: str
    alert: bool = False


@dataclass
class Desk:
    moment: float
    tasks: list[Task] = field(default_factory=list[Task])
    now: int | None = None  # the id of what I'm doing
    pinned: int | None = None  # the one I chose to come next
    meetings: list[Meeting] = field(default_factory=list[Meeting])
    runs: list[Run] = field(default_factory=list[Run])
    commands: tuple[tuple[str, float], ...] = ()
    timer_ends: float = 0
    timer_minutes: int = 25

    @property
    def today(self) -> int:
        return int(self.moment // DAY)

    def find(self, id: int | None) -> Task | None:
        return next((task for task in self.tasks if task.id == id), None)

    def active(self) -> Task | None:
        return self.find(self.now)

    def open(self) -> list[Task]:
        return [t for t in self.tasks if t.done_on is None and t.id != self.now]

    # What comes next

    def reason(self, task: Task) -> Reason:
        """Why a task has the place it has. The first rule that fits decides."""
        if task.id == self.pinned:
            return Reason((0, 0), "You put it next")
        if task.left_for and int(task.touched // DAY) == self.today:
            gone = ago(self.moment - task.touched)
            return Reason((1, -task.touched), f"You left it {gone} for “{task.left_for}”")
        if task.due is not None and task.due < self.today:
            return Reason((2, task.due), f"Was due {self.day_name(task.due)}", alert=True)
        if task.due == self.today:
            return Reason((3, 0), f"Due today. {task.freed}" if task.freed else "Due today")
        if task.freed:
            return Reason((4, 0), task.freed)
        if task.due is not None:
            return Reason((5, task.due), f"Due {self.day_name(task.due)}")
        return Reason((6, -task.touched), self.last_touched(task))

    def up_next(self) -> Task | None:
        ready = [task for task in self.open() if not task.waits_on]
        return min(ready, key=lambda task: self.reason(task).rank, default=None)

    def last_touched(self, task: Task) -> str:
        days = self.today - int(task.touched // DAY)
        verb = "Left" if task.started else "Added"
        if days <= 0:
            return f"{verb} {ago(self.moment - task.touched)}"
        return f"{verb} yesterday" if days == 1 else f"{verb} {days} days ago"

    def day_name(self, day: int) -> str:
        if abs(day - self.today) <= 1:
            return ("yesterday", "today", "tomorrow")[day - self.today + 1]
        if day < 0:
            return "last week"
        return FULL[day] if day < 7 else f"next {FULL[day - 7]}"

    # What I do to a task

    def add(self, title: str, due: int | None) -> Task:
        made = Task(max((t.id for t in self.tasks), default=0) + 1, title, due, touched=self.moment)
        self.tasks.append(made)
        return made

    def start(self, task: Task) -> None:
        before = self.active()
        if before:
            before.touched, before.left_for = self.moment, task.title
        self.now = task.id
        self.pinned = None if self.pinned == task.id else self.pinned
        task.started, task.waits_on, task.freed, task.left_for = True, "", "", ""
        task.touched = self.moment

    def done(self, task: Task) -> None:
        task.done_on = self.today
        self._leave(task)

    def drop(self, task: Task) -> None:
        self.tasks.remove(task)
        self._leave(task)

    def wait(self, task: Task, on: str) -> None:
        task.waits_on = on or "someone"
        self._leave(task)

    def _leave(self, task: Task) -> None:
        self.now = None if self.now == task.id else self.now
        self.pinned = None if self.pinned == task.id else self.pinned
        task.touched = self.moment

    def pick_day(self, task: Task, weekday: int) -> None:
        """A day that has gone means next week's. The same day again moves it a week."""
        day = weekday if weekday >= self.today else weekday + 7
        task.due = day + 7 if task.due == day and day < 7 else day

    # Things that run by themselves

    def run_for(self, task: Task) -> Run | None:
        """The run a waiting task is about: the one with the same number in its name."""
        wanted = set(NUMBER.findall(f"{task.title} {task.waits_on}"))
        return next((r for r in self.runs if wanted & set(NUMBER.findall(r.title))), None)

    def advance(self, moment: float) -> None:
        self.moment = moment
        for run in self.runs:
            if not run.ended and moment >= run.began + run.usual:
                run.ended = run.began + run.usual
        for task in self.open():
            run = self.run_for(task) if task.waits_on else None
            if run and run.ended:
                task.waits_on = ""
                task.freed = f"{run.title} {'failed' if run.failed else 'passed'}"

    # The day and the week

    def meetings_left(self) -> list[Meeting]:
        today = [m for m in self.meetings if m.day == self.today]
        hour = self.moment % DAY / HOUR
        return sorted((m for m in today if m.end > hour), key=lambda m: m.start)

    def meeting_hours(self, day: int) -> float:
        return sum(m.end - m.start for m in self.meetings if m.day == day)

    def load(self, day: int) -> tuple[int, int]:
        """How many deadlines on a day are met, and how many are open."""
        due = [task for task in self.tasks if task.due == day]
        met = sum(task.done_on is not None for task in due)
        return met, len(due) - met

    def next_week_used(self) -> bool:
        return any(t.due is not None and t.due >= 7 and t.done_on is None for t in self.tasks)

    def seconds_left(self) -> int:
        return max(0, round(self.timer_ends - self.moment)) if self.timer_ends else 0


def ago(seconds: float) -> str:
    minutes = int(seconds // MINUTE)
    if minutes < 1:
        return "just now"
    return f"{minutes} min ago" if minutes < 60 else f"{minutes // 60}h ago"


def clock(hours: float) -> str:
    return f"{int(hours)}:{round(hours % 1 * 60):02}"


def countdown(seconds: int) -> str:
    return f"{seconds // 60}:{seconds % 60:02}"


def read_line(text: str, today: int) -> tuple[str, int | None]:
    """Split "demo 11345 fri" into the title and the day. "next fri" is a week later."""
    words = text.split()
    last = words[-1].lower() if len(words) > 1 else ""
    named = {"today": today, "tomorrow": today + 1}
    named |= {name.lower(): i if i >= today else i + 7 for i, name in enumerate(DAYS)}
    named |= {name.lower(): i if i >= today else i + 7 for i, name in enumerate(FULL)}
    if last not in named:
        return text.strip(), None
    if words[-2].lower() == "next" and len(words) > 2 and last not in ("today", "tomorrow"):
        return " ".join(words[:-2]), named[last] % 7 + 7
    return " ".join(words[:-1]), named[last]
