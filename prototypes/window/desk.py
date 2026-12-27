"""One active task, a queue in my order, and the deadlines of two weeks. No drawing here.

A moment is seconds since this week's Monday at midnight. A day is 0 for this Monday to 13 for the
Sunday after next, so "late" is a comparison.
"""

from __future__ import annotations

from dataclasses import dataclass, field

DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
FULL = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
FIRST_DATE = 4  # this Monday is 4 January
MINUTE, HOUR, DAY = 60, 3600, 86400


@dataclass
class Step:
    title: str
    done: bool = False


@dataclass
class Task:
    title: str
    steps: list[Step] = field(default_factory=list[Step])
    note: str = ""  # where I left off
    waits_on: str = ""
    touched: float = 0  # when I last worked on it, or added it
    id: int = 0

    def share(self) -> float:
        return sum(step.done for step in self.steps) / len(self.steps) if self.steps else 0

    def current(self) -> Step | None:
        return next((step for step in self.steps if not step.done), None)


@dataclass
class Deadline:
    title: str
    day: int
    done: bool = False
    id: int = 0


type Item = Task | Deadline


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


@dataclass
class Desk:
    moment: float
    active: Task | None = None
    queue: list[Task] = field(default_factory=list[Task])
    deadlines: list[Deadline] = field(default_factory=list[Deadline])
    meetings: list[Meeting] = field(default_factory=list[Meeting])
    runs: list[Run] = field(default_factory=list[Run])
    commands: tuple[tuple[str, float], ...] = ()
    timer_ends: float = 0
    timer_minutes: int = 25
    last_id: int = 0

    def __post_init__(self) -> None:
        for item in (*([self.active] if self.active else []), *self.queue, *self.deadlines):
            item.id = self.new_id()

    def new_id(self) -> int:
        self.last_id += 1
        return self.last_id

    @property
    def today(self) -> int:
        return int(self.moment // DAY)

    def open_deadlines(self) -> list[Deadline]:
        """In date order, which is what d1, d2 and so on count."""
        return sorted((d for d in self.deadlines if not d.done), key=lambda d: d.day)

    def items(self) -> list[Item]:
        return [*self.queue, *self.open_deadlines()]

    def deadline_of(self, task: Task) -> Deadline | None:
        """A deadline made from a task, or worked on as one, has the same title."""
        return next((d for d in self.open_deadlines() if d.title == task.title), None)

    def label(self, item: Item) -> str:
        """What to call it in a command: 3 for a queue row, d2 for a deadline."""
        if isinstance(item, Deadline):
            return f"d{[d.id for d in self.open_deadlines()].index(item.id) + 1}"
        return str([t.id for t in self.queue].index(item.id) + 1) if item in self.queue else ""

    # What I do

    def add(self, title: str) -> Task:
        made = Task(title, touched=self.moment, id=self.new_id())
        self.queue.append(made)
        return made

    def add_deadline(self, title: str, day: int) -> None:
        self.deadlines.append(Deadline(title, day, id=self.new_id()))

    def put_away(self, note: str = "", waits_on: str = "") -> None:
        """The active task goes to the top of the queue, so it's the first thing I see again."""
        task, self.active = self.active, None
        if task:
            task.note, task.waits_on, task.touched = note or task.note, waits_on, self.moment
            self.queue.insert(0, task)

    def start(self, item: Item) -> None:
        """A deadline can be worked on too: it stays in the week, and a task is made for it."""
        task = item if isinstance(item, Task) else self.task_for(item)
        if task in self.queue:
            self.queue.remove(task)
        self.put_away()
        task.waits_on, task.touched = "", self.moment
        self.active = task

    def task_for(self, deadline: Deadline) -> Task:
        same = (task for task in self.queue if task.title == deadline.title)
        return next(same, None) or Task(deadline.title, id=self.new_id())

    def finish(self, item: Item) -> None:
        if isinstance(item, Deadline):
            item.done = True
        else:
            due = self.deadline_of(item)
            if due:
                due.done = True
            self.drop(item)

    def drop(self, item: Item) -> None:
        if isinstance(item, Deadline):
            self.deadlines.remove(item)
        elif item is self.active:
            self.active = None
        else:
            self.queue.remove(item)

    def move(self, task: Task, place: int) -> None:
        self.queue.remove(task)
        self.queue.insert(place, task)

    def advance(self, moment: float) -> None:
        self.moment = moment
        for run in self.runs:
            if not run.ended and moment >= run.began + run.usual:
                run.ended = run.began + run.usual

    # The day and the week

    def next_meeting(self) -> Meeting | None:
        hour = self.moment % DAY / HOUR
        left = [m for m in self.meetings if m.day == self.today and m.end > hour]
        return min(left, key=lambda m: m.start, default=None)

    def on_day(self, day: int) -> list[Deadline]:
        """A day's deadlines. What is left from before this week shows today."""
        old = [d for d in self.open_deadlines() if d.day < 0] if day == self.today else []
        return [*old, *(d for d in self.deadlines if d.day == day)]

    def next_week_used(self) -> bool:
        return any(7 <= d.day < 14 for d in self.deadlines)

    def seconds_left(self) -> int:
        return max(0, round(self.timer_ends - self.moment)) if self.timer_ends else 0

    def day_name(self, day: int) -> str:
        if abs(day - self.today) <= 1:
            return ("yesterday", "today", "tomorrow")[day - self.today + 1]
        return f"{DAYS[day % 7]} {day + FIRST_DATE}"


def ago(seconds: float) -> str:
    minutes = int(seconds // MINUTE)
    if minutes < 1:
        return "just now"
    return f"{minutes} min ago" if minutes < 60 else f"{minutes // 60}h ago"


def clock(hours: float) -> str:
    return f"{int(hours)}:{round(hours % 1 * 60):02}"


def countdown(seconds: int) -> str:
    return f"{seconds // 60}:{seconds % 60:02}"
