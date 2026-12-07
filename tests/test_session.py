"""The overlay's rules that a flow through the controller can't show: which reads an input asks
for and in what order, the night the clocks change, and the message line's tone."""

from datetime import UTC, date, datetime, time, timedelta, timezone

import pytest

from app.core.herdr import Answer
from app.core.inbox import file_name
from app.core.model import Block, Lists, Plan
from app.core.session import (
    Clocked,
    Command,
    Event,
    HistoryRead,
    InboxChanged,
    InboxListed,
    MessageRead,
    Opened,
    Ran,
    ReadClock,
    ReadHistory,
    ReadInbox,
    ReadMessage,
    ReadStamp,
    ReadTasks,
    Said,
    Saved,
    SaveTasks,
    SendLine,
    Sent,
    Session,
    Stamped,
    TasksRead,
    Tone,
    day_of,
    show,
    step,
    wall_times,
)
from app.core.stamp import Stamp
from app.core.timeline import TodayCard
from app.core.today import Slot

NOW = datetime(2026, 10, 17, 9, 58, 40, tzinfo=timezone(timedelta(hours=1)))
ON_DISK = Stamp(1, 10)
INBOX = (file_name("chief", NOW), "notes.txt", file_name("backup", NOW + timedelta(1)))


def reads(session: Session, event: Event) -> list[type]:
    """The commands an input asks for, in order, with each read answered as the disk has it."""
    done: list[Command] = []
    events: list[Event] = [event]
    while events:
        session, commands = step(session, events.pop(0))
        done += commands
        for command in commands:
            match command:
                case ReadInbox(opening=opening):
                    events.append(InboxListed(INBOX, opening))
                case ReadMessage(name=name):
                    events.append(MessageRead(name, "hi"))
                case ReadHistory():
                    events.append(HistoryRead(b""))
                case ReadTasks():
                    events.append(TasksRead(ON_DISK, b""))
                case ReadStamp(run=run):
                    events.append(Stamped(run, ON_DISK))
                case ReadClock(run=run):
                    events.append(Clocked(run, NOW))
                case SaveTasks():
                    events.append(Saved(Stamp(2, 20)))
                case SendLine():
                    events.append(Sent(Answer(0, "", "")))
                case _:
                    pass
    return [type(command) for command in done]


OPEN = [ReadInbox, ReadMessage, ReadMessage, ReadHistory, ReadTasks]  # notes.txt is never read


@pytest.mark.parametrize(
    ("session", "event", "asked"),
    [
        (Session(), Opened(), OPEN),
        (Session(), InboxChanged(), [ReadInbox, ReadMessage, ReadMessage]),
        # The stamp is read before the clock
        (Session(stamp=ON_DISK), Ran("new kept"), [ReadStamp, ReadClock, SaveTasks]),
        # Edited since: everything is read again, and the clock isn't
        (Session(stamp=Stamp(9, 9)), Ran("new kept"), [ReadStamp, *OPEN]),
        (Session(stamp=ON_DISK, problem="tasks.md line 3: x"), Ran("new kept"), [ReadStamp]),
        (Session(), Ran(" hi"), [SendLine]),  # for the agent: no file and no clock
        (Session(), Ran(""), []),
    ],
)
def test_each_input_asks_for_its_reads_in_order(
    session: Session, event: Event, asked: list[type]
) -> None:
    assert reads(session, event) == asked


def test_blocks_in_the_hour_the_clocks_skip_are_left_off_the_card() -> None:
    """The night the clocks go forward from 01:00 to 02:00, as in London."""
    night = date(2026, 3, 29)
    skipped, kept = Block(time(1), time(1, 30), "late"), Block(time(9), time(10), "deep")
    session = Session(lists=Lists(plan=Plan(night, (skipped, kept))))
    walls = wall_times(session, night)
    assert [wall.time() for wall in walls] == [time(), time(1), time(1, 30), time(9), time(10)]
    summer = timezone(timedelta(hours=1))
    # As `.astimezone()` puts them: 01:00 and 01:30 don't exist, so they come out an hour on
    midnight, late, late_end, deep, deep_end = walls
    zoned = {
        midnight: midnight.replace(tzinfo=UTC),
        late: (late + timedelta(hours=1)).replace(tzinfo=summer),
        late_end: (late_end + timedelta(hours=1)).replace(tzinfo=summer),
        deep: deep.replace(tzinfo=summer),
        deep_end: deep_end.replace(tzinfo=summer),
    }
    now = datetime(2026, 3, 29, 12, tzinfo=summer)
    day = day_of(session, now, zoned)
    assert day.slots == (Slot(2, kept, zoned[walls[3]], zoned[walls[4]]),)
    assert day.since == zoned[walls[0]]


@pytest.mark.parametrize(
    ("session", "line", "tone"),
    [
        (Session(said=Said("added a", accepted=True)), "added a", "done"),
        (Session(said=Said("nothing is active")), "nothing is active", "refused"),
        (
            Session(problem="tasks.md line 3: x", said=Said("tasks.md changed")),
            "tasks.md line 3: x",
            "error",
        ),
        (
            Session(problem="tasks.md line 3: x", said=Said(trouble="chief isn't running")),
            "chief isn't running",
            "error",
        ),
    ],
)
def test_the_message_line_shows_a_problem_in_place_of_the_message(
    session: Session, line: str, tone: Tone
) -> None:
    view = show(session, TodayCard(NOW, NOW, NOW))
    assert (view.message, view.tone) == (line, tone)
