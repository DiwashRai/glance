"""The made-up tasks and goals, and what a click does to them."""

from __future__ import annotations

import time
from dataclasses import dataclass, field

DAYS = ("Mon 4", "Tue 5", "Wed 6", "Thu 7", "Fri 8")
TODAY = 2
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
class Goal:
    title: str
    worked: set[int]  # the days of this week it moved forward


@dataclass
class DayGoal:
    title: str
    day: int
    done: bool = False


@dataclass
class Desk:
    active: Task | None
    parked: list[Task]
    focus: list[Goal]
    goals: list[DayGoal]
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
        focus=[
            Goal("Ship the login rework", {0, 1, 2}),
            Goal("Fix the vulnerabilities", {0}),
            Goal("Move the build to the new runner", {1, 2}),
            Goal("Get faster at reviews", set()),
        ],
        goals=[
            DayGoal("Spec 11345 agreed", 0, done=True),
            DayGoal("Test data sorted with Tom", 1),
            DayGoal("Spec 11402 out for review", 2),
            DayGoal("Demo 11345", 4),
            DayGoal("Login rework merged", 4),
        ],
    )
