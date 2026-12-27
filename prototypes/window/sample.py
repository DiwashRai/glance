"""Made-up days to try the window on: an ordinary one, and the awkward ones."""

from __future__ import annotations

from collections.abc import Callable

from desk import DAY, HOUR, MINUTE, Deadline, Desk, Meeting, Run, Step, Task

COMMANDS = (("Run the unit tests", 20.0), ("Run the slow tests", 540.0), ("Reset test data", 45.0))


def at(day: int, hours: float) -> float:
    return day * DAY + hours * HOUR


def steps(done: int, *titles: str) -> list[Step]:
    return [Step(title, i < done) for i, title in enumerate(titles)]


def meetings() -> list[Meeting]:
    week = [Meeting("Standup", day, 10.25, 10.5) for day in (0, 1, 2, 3, 4, 7, 8, 9, 10, 11)]
    return [
        *week,
        Meeting("Planning", 0, 11, 12.5),
        Meeting("Design sync", 2, 14, 14.5),
        Meeting("1:1 with Priya", 2, 16, 16.5),
        Meeting("Architecture review", 3, 13, 16),
        Meeting("Demo", 4, 15, 16),
        Meeting("Planning", 7, 11, 12.5),
        Meeting("Interview", 9, 13, 15),
    ]


def runs(moment: float) -> list[Run]:
    return [
        Run(
            "PR 415 checks",
            moment - 31 * MINUTE,
            9 * MINUTE,
            moment - 22 * MINUTE,
            failed=True,
            log=(
                "FAILED tests/test_login.py::test_retry_limit",
                "AssertionError: expected 3 attempts, got 4",
                "2 failed, 418 passed in 8m 51s",
            ),
            past=(500, 520, 510, 540, -300, 530, 525, -531),
        ),
        Run(
            "Build 11290",
            moment - 6 * MINUTE,
            10 * MINUTE,
            past=(560, 610, 590, -200, 600, 640, 605),
        ),
        Run(
            "Deploy to staging",
            moment - 74 * MINUTE,
            4 * MINUTE,
            moment - 70 * MINUTE,
            past=(230, 250, 240, 235, 260, 245, 240, 238),
        ),
    ]


def wednesday() -> Desk:
    moment = at(2, 11 + 1 / 3)
    spec = steps(1, "List the open questions", "Draft the first section", "Ask Sam to read it")
    return Desk(
        moment,
        Task(
            "Create spec for 11402",
            [*spec, Step("Send it out")],
            "sessions that are already open",
        ),
        [
            Task("Do code review for Sam"),
            Task("Merge 11290", waits_on="the build"),
            Task(
                "Do ticket 11388",
                steps(2, "Reproduce it", "Fix it", "Add a test"),
                "the retry loop never exits on a 429",
            ),
            Task("Sort out the test data with Tom"),
            Task(
                "Finish the login rework",
                steps(3, "New form", "Session store", "Retry limit", "Remove the flag", "Merge"),
            ),
            Task("Reply to Tom about access"),
        ],
        [
            Deadline("Agree spec 11345", 0, done=True),
            Deadline("Release notes out", 1, done=True),
            Deadline("Test data sorted", 1),
            Deadline("Spec 11402 ready to read", 2),
            Deadline("11290 merged", 3),
            Deadline("Demo 11345", 4),
            Deadline("Finish the login rework", 4),
        ],
        meetings(),
        runs(moment),
        COMMANDS,
    )


def interrupted() -> Desk:
    """A review took me off the spec."""
    desk = wednesday()
    desk.put_away("the second open question")
    desk.start(desk.queue[1])
    return desk


def morning() -> Desk:
    """Thursday, before anything has started."""
    desk = wednesday()
    desk.put_away("the second open question")
    for due in desk.deadlines[2:4]:
        due.done = True
    desk.moment = at(3, 8.95)
    desk.runs = []
    return desk


def friday() -> Desk:
    """Friday afternoon, with some of next week known already."""
    desk = wednesday()
    for due in desk.deadlines[:-1]:
        due.done = True
    desk.active = None
    desk.start(desk.queue[4])
    del desk.queue[:3]
    desk.moment = at(4, 16.2)
    desk.add("Do code review for Mia")
    desk.add_deadline("Finish the config migration", 8)
    desk.add_deadline("Spec 11402 agreed", 9)
    desk.add_deadline("Security fixes released", 11)
    desk.runs = desk.runs[2:]
    return desk


def messy() -> Desk:
    """More in the queue than fits, a timer going and a meeting about to start."""
    desk = wednesday()
    for title in (
        "Look into the slow login page",
        "Answer the audit questions",
        "Try the new formatter",
        "Update the onboarding page",
        "Migrate the old config",
        "Clean up feature flags",
        "Read the queueing proposal",
        "Write up the outage",
        "Rename the billing module",
        "Do code review for Priya",
    ):
        desk.add(title)
    desk.add_deadline("Audit answers sent to the whole team", 4)
    desk.add_deadline("Outage written up", 8)
    soon = next(m for m in desk.meetings if m.title == "Design sync")
    soon.start = desk.moment % DAY / HOUR + 0.14
    desk.timer_ends = desk.moment + 17 * MINUTE + 42
    return desk


def monday() -> Desk:
    """A new week to plan: nothing dated yet but what last week left."""
    desk = messy()
    desk.put_away("the second open question")
    desk.moment = at(0, 9.1)
    desk.timer_ends, desk.runs = 0, []
    desk.deadlines = desk.deadlines[2:3]
    desk.deadlines[0].day = -4
    return desk


def empty() -> Desk:
    return Desk(at(2, 9.5), commands=COMMANDS)


STATES: dict[str, Callable[[], Desk]] = {
    "wednesday": wednesday,
    "interrupted": interrupted,
    "morning": morning,
    "friday": friday,
    "messy": messy,
    "monday": monday,
    "empty": empty,
}
