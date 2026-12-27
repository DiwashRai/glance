"""Made-up days to try the window on: an ordinary one, and the awkward ones."""

from __future__ import annotations

from collections.abc import Callable

from desk import DAY, HOUR, MINUTE, Desk, Meeting, Run, Step, Task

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
    tasks = [
        Task(
            1,
            "Create spec for 11402",
            2,
            [*spec, Step("Send it out")],
            "sessions that are already open",
            at(2, 9.6),
            True,
        ),
        Task(2, "Sort out the test data with Tom", 1, touched=at(1, 15)),
        Task(
            3,
            "Do ticket 11388",
            None,
            steps(2, "Reproduce it", "Fix it", "Add a test"),
            "the retry loop never exits on a 429",
            at(1, 16.5),
            True,
        ),
        Task(4, "Do code review for Sam", None, touched=at(2, 10.6)),
        Task(5, "Prepare the 11345 demo", 4, steps(0, "Pick the flow", "Try it twice", "Slides")),
        Task(
            6,
            "Finish the login rework",
            4,
            steps(3, "New form", "Session store", "Retry limit", "Remove the flag", "Merge"),
            "flag still read in two places",
            at(1, 12),
            True,
        ),
        Task(7, "Merge 11290", 3, waits_on="Build 11290", touched=at(2, 11), started=True),
        Task(8, "Do code review for Priya", None, waits_on="the second version", touched=at(0, 14)),
        Task(9, "Reply to Tom about access", None, touched=at(0, 10)),
        Task(10, "Book the dentist", 5, touched=at(0, 9)),
        Task(
            11,
            "Migrate the old config",
            None,
            steps(1, "Read it", "List what's used", "Move it", "Delete it"),
            "two files left to read",
            at(-8, 14),
            True,
        ),
        Task(12, "Agree spec 11345", 0, done_on=0),
        Task(13, "Send the release notes", 1, done_on=1),
        Task(14, "Reproduce 11371", 1, done_on=1),
    ]
    return Desk(moment, tasks, 1, None, meetings(), runs(moment), COMMANDS)


def interrupted() -> Desk:
    """A review took me off the spec, and the review is done."""
    desk = wednesday()
    review = desk.find(4)
    if review:
        desk.moment -= 25 * MINUTE
        desk.start(review)
        desk.moment += 25 * MINUTE
        desk.done(review)
    return desk


def morning() -> Desk:
    """Thursday, before anything has started."""
    desk = wednesday()
    for id in (1, 2):
        task = desk.find(id)
        if task:
            desk.done(task)
    desk.moment = at(3, 8.95)
    desk.runs = desk.runs[2:]
    for run in desk.runs:
        run.began, run.ended = at(2, 17), at(2, 17.07)
    merge = desk.find(7)
    if merge:
        merge.waits_on, merge.freed = "", "Build 11290 passed"
    return desk


def friday() -> Desk:
    """Friday afternoon, with some of next week known already."""
    desk = wednesday()
    for id, day in ((1, 2), (2, 2), (3, 3), (4, 3), (7, 3), (5, 4)):
        task = desk.find(id)
        if task:
            desk.moment = at(day, 14)
            desk.done(task)
    desk.moment = at(4, 16.2)
    desk.now = 6
    rework = desk.find(6)
    if rework:
        rework.steps[3].done, rework.left_off = True, "waiting for Sam to approve"
    desk.tasks += [
        Task(20, "Finish the config migration", 8, touched=at(4, 11)),
        Task(21, "Get spec 11402 agreed", 9, steps(0, "Collect comments", "Second draft")),
        Task(22, "Release the security fixes", 11, touched=at(4, 11)),
        Task(23, "Do code review for Mia", None, touched=at(4, 15.5)),
    ]
    desk.runs = desk.runs[2:]
    return desk


def messy() -> Desk:
    """Twelve things begun or noted, four of them forgotten."""
    desk = wednesday()
    more = (
        ("Look into the slow login page", 2, 10.9, True, "the query runs twice"),
        ("Answer the audit questions", 2, 9.2, False, ""),
        ("Try the new formatter", 1, 11, False, ""),
        ("Update the onboarding page", 0, 16, True, "stopped at the VPN part"),
        ("Clean up feature flags", -5, 10, False, ""),
        ("Read the queueing proposal", -6, 10, False, ""),
        ("Write up the outage", -9, 10, True, "timeline is half done"),
        ("Rename the billing module", -12, 10, False, ""),
    )
    for i, (title, day, hour, started, note) in enumerate(more):
        task = Task(30 + i, title, None, left_off=note, touched=at(day, hour), started=started)
        desk.tasks.append(task)
    soon = next(m for m in desk.meetings if m.title == "Design sync")
    soon.start = desk.moment % DAY / HOUR + 0.14
    desk.timer_ends = desk.moment + 17 * MINUTE + 42
    return desk


def monday() -> Desk:
    """A new week to plan: last week's leftovers and nothing dated yet."""
    desk = messy()
    desk.moment = at(0, 9.1)
    desk.now, desk.timer_ends, desk.runs = None, 0, []
    desk.tasks = [t for t in desk.tasks if t.done_on is None and t.id not in (1, 7, 8, 36, 37)]
    for task in desk.tasks:
        task.due = None
        task.touched = min(task.touched, at(-1, 15)) if task.touched >= 0 else task.touched
    for id, day in ((2, -4), (6, -3)):
        late = desk.find(id)
        if late:
            late.due = day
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
