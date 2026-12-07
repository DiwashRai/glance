"""The Today card, from events.log's text and the plan, for a fixed now."""

from datetime import UTC, datetime, timedelta

import pytest

from app.core import events_log
from app.core.model import Block, Idle, Task
from app.core.timeline import NO_PLAN, Bar, Hour, Planned, TodayCard, hour_marks, show_today
from app.core.today import Slot, day

MIDNIGHT = datetime.fromisoformat("2026-10-18 00:00+01:00")


def at(time: str) -> datetime:
    return datetime.fromisoformat(f"2026-10-18 {time}+01:00")


def log(rows: str) -> str:
    """events.log from rows of a time today, what happened and the task."""
    lines = (row.split(maxsplit=2) for row in rows.splitlines())
    return "".join(
        f"{at(time).isoformat(sep=' ')}  {kind}  {title}\n" for time, kind, title in lines
    )


def slot(number: int, start: str, end: str, *, must: bool = False) -> Slot:
    block = Block(at(start).time(), at(end).time(), f"b{number}", must)
    return Slot(number, block, at(start), at(end))


def card(
    now: str,
    hours: tuple[int, ...],
    blocks: tuple[Planned, ...] = (),
    bars: tuple[Bar, ...] = (),
    hint: str = NO_PLAN,
    total: str = "",
    problem: str = "",
) -> TodayCard:
    """The scale runs from an hour back to three ahead, and the hours are labelled in the zone
    they're given in: UTC here, an hour behind."""
    marks = tuple(Hour(at(f"{hour:02}:00"), f"{hour - 1:02}:00") for hour in hours)
    start, end = at(now) - timedelta(hours=1), at(now) + timedelta(hours=3)
    return TodayCard(at(now), start, end, marks, blocks, bars, hint, total, problem)


MORNING = (
    "2026-10-17 23:00:00+01:00  started  late\n"  # only what's after midnight is counted
    "2026-10-18 00:30:00+01:00  parked  late\n"
) + log("""\
09:00 started 1135
09:10 added 1135 · ~3m
09:12 crossed 1135
09:12 ticked 1135 · reproduce it
09:30 parked 1135 · left off: retry loop
09:30 started review #415
09:45 finished review #415
10:00 resumed 1135
""")
REVIEW = Bar("review #415", at("09:30"), at("09:45"), going=False)
PLAN = (
    slot(1, "07:00", "08:58"),  # over before the scale starts
    slot(2, "08:00", "09:30"),  # runs onto it
    slot(3, "11:00", "12:00", must=True),
    slot(4, "13:00", "14:00"),  # starts after it ends
)


@pytest.mark.parametrize(
    ("history", "active", "slots", "shown"),
    [
        pytest.param(
            MORNING,
            "1135",
            (),
            card(
                "10:20",
                (10, 11, 12, 13),
                bars=(
                    # `crossed` is `done q1` on a namesake: 1135 carries on until it's parked
                    Bar("1135", at("09:00"), at("09:30"), going=False),
                    REVIEW,
                    Bar("1135", at("10:00"), at("10:20"), going=True),
                ),
                total="1h 35m on tasks",
            ),
            id="each start runs until that task stops, and the last until now",
        ),
        pytest.param(
            MORNING,
            "",
            (),
            card(
                "10:20",
                (10, 11, 12, 13),
                bars=(Bar("1135", at("09:00"), at("09:30"), going=False), REVIEW),
                total="1h 15m on tasks",
            ),
            id="tasks.md emptied by hand: the last start isn't still going",
        ),
        pytest.param(
            log("07:00 started early\n08:58 parked early\n09:00 started review\n09:15 started fix"),
            "fix",
            PLAN,
            card(
                "09:58:40",
                (9, 10, 11, 12),
                (
                    Planned(at("08:00"), at("09:30"), "2  b2", ""),
                    Planned(at("11:00"), at("12:00"), "3  b3", " !"),
                ),
                (
                    Bar("review", at("09:00"), at("09:15"), going=False),
                    Bar("fix", at("09:15"), at("09:58:40"), going=True),
                ),
                hint="",
                total="2h 56m on tasks",
            ),
            id="only the blocks and tasks on the scale are shown",
        ),
        pytest.param(
            "",
            "",
            PLAN[3:],
            card("09:58:40", (9, 10, 11, 12), hint=""),
            id="a plan off the scale needs no hint",
        ),
        pytest.param("", "", (), card("10:00", (9, 10, 11, 12, 13)), id="both ends on the hour"),
        pytest.param(
            log("09:00 started ok") + "bad\n",
            "ok",
            PLAN[1:2],
            card(
                "09:58:40",
                (9, 10, 11, 12),
                (Planned(at("08:00"), at("09:30"), "2  b2", ""),),
                hint="",
                problem="events.log line 2: a line is a time, what happened, then the task",
            ),
            id="the plan shows even when events.log can't be read",
        ),
        pytest.param(
            log("09:57:41 started a"),
            "a",
            (),
            card(
                "09:58:40", (9, 10, 11, 12), bars=(Bar("a", at("09:57:41"), at("09:58:40"), True),)
            ),
            id="59 seconds on tasks isn't shown",
        ),
        pytest.param(
            log("09:57:40 started a"),
            "a",
            (),
            card(
                "09:58:40",
                (9, 10, 11, 12),
                bars=(Bar("a", at("09:57:40"), at("09:58:40"), True),),
                total="1m on tasks",
            ),
            id="a minute is",
        ),
        pytest.param(
            log("08:58:00 started a"),
            "a",
            (),
            card(
                "09:58:40",
                (9, 10, 11, 12),
                bars=(Bar("a", at("08:58:00"), at("09:58:40"), True),),
                total="1h on tasks",
            ),
            id="a whole hour has no minutes",
        ),
    ],
)
def test_today_card(history: str, active: str, slots: tuple[Slot, ...], shown: TodayCard) -> None:
    read = events_log.parse(history)
    today = day(read, shown.now, MIDNIGHT, Task(active) if active else Idle(), slots)
    in_utc = {mark: mark.astimezone(UTC) for mark in hour_marks(shown.now)}
    assert show_today(today, in_utc) == shown
