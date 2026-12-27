"""The made-up tasks and goals, and what a click does to them."""

from __future__ import annotations

import time
from dataclasses import dataclass, field

NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
DAYS = tuple(f"{NAMES[n % 7]} {n + 4}" for n in range(21))  # this week and the two after
RUN = 12  # seconds a pretend command takes
COMMANDS = ("Build and test here", "Run the slow tests", "Refresh the test data")
STALE = 5  # working days parked before it's worth a colour


@dataclass
class Task:
    title: str
    steps: list[str] = field(default_factory=list[str])
    done: int = 0  # steps finished
    note: str = ""  # where I left off, or what it waits on
    waiting: bool = False
    days: int = 0  # working days parked


@dataclass
class DayGoal:
    """Something that should be true by the end of a day."""

    title: str
    day: int
    done: bool = False


@dataclass
class Watch:
    """Something running elsewhere: a build, a PR's checks, or a command of my own."""

    title: str
    note: str = ""
    share: float = 0  # how far along
    ended: str = ""  # "" while it runs, then "passed" or "failed"
    minutes: int = 0  # how long it has run, or ran
    started: float = 0  # for one started here, which finishes by itself after RUN seconds

    def tick(self) -> None:
        if self.started and not self.ended:
            self.share = min(1.0, (time.monotonic() - self.started) / RUN)
            self.ended = "passed" if self.share >= 1 else ""


@dataclass
class Desk:
    active: Task | None
    parked: list[Task]
    goals: list[DayGoal]
    watches: list[Watch]
    today: int = 2
    minutes: int = 25
    ends: float = 0  # when the timer runs out; 0 when there's none

    def start(self, task: Task) -> None:
        self.parked.remove(task)
        if self.active:
            self.active.days = 0
            self.parked.insert(0, self.active)
        task.waiting, task.days = False, 0
        self.active = task

    def step(self) -> None:
        if self.active and self.active.done < len(self.active.steps):
            self.active.done += 1

    def run(self, command: str) -> None:
        self.watches.insert(0, Watch(command, "started here", started=time.monotonic()))

    def left(self) -> int:
        """Seconds left on the timer, 0 once it has run out."""
        return max(0, round(self.ends - time.monotonic()))

    def toggle_timer(self) -> None:
        self.ends = 0 if self.ends else time.monotonic() + self.minutes * 60


def sample() -> Desk:
    spec = ["List the open questions", "Draft the first section", "Ask Sam to read it", "Send it"]
    return Desk(
        active=Task("Create spec for 11402", spec, 1),
        parked=[
            Task(
                "Do ticket 11388",
                ["Reproduce", "Fix", "Test"],
                2,
                "left off at the retry loop",
                days=1,
            ),
            Task("Merge 11290", note="waiting on the build", waiting=True, days=1),
            Task("Do code review for Sam", days=0),
            Task(
                "Migrate the old config",
                ["Read", "List", "Move", "Check"],
                1,
                "two files left to read",
                days=9,
            ),
            Task("Reply to Tom about test data", days=2),
            Task("Do code review for Priya", note="waiting on her changes", waiting=True, days=3),
            Task("Prep demo notes", days=0),
        ],
        goals=[
            DayGoal("Spec 11345 agreed", 0, done=True),
            DayGoal("Test data sorted with Tom", 1),
            DayGoal("Spec 11402 out for review", 2),
            DayGoal("Demo 11345", 4),
            DayGoal("Login rework merged", 4),
            DayGoal("Book the dentist", 5),
        ],
        watches=[
            Watch("PR 415 checks", "2 tests failed", 1, "failed", 9),
            Watch("Build 11290", "integration tests", 0.6, minutes=6),
            Watch("Refresh the test data", "started here", 0.25, minutes=2),
            Watch("Deploy to staging", "", 1, "passed", 4),
        ],
    )


def friday() -> Desk:
    """The same week two days on, with next week's deadlines partly known."""
    desk = sample()
    desk.today = 4
    desk.goals[2].done = desk.goals[3].done = True
    desk.goals += [
        DayGoal("Config migration finished", 8),
        DayGoal("Spec 11402 agreed", 9),
        DayGoal("Vulnerability fixes released", 11),
    ]
    return desk
