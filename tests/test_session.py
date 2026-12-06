"""The overlay's rules, called with values: each input, the commands it asks for in order, and
each answer fed back."""

import json
from datetime import UTC, date, datetime, time, timedelta, timezone

import pytest

from app.core.commands import New, Typed
from app.core.events_log import line
from app.core.herdr import Answer, NoHerdr
from app.core.inbox import file_name, message
from app.core.model import Block, CommandWords, Event, Lists, Plan, Task
from app.core.session import (
    CHANGED,
    AppendLog,
    AskReady,
    Clocked,
    DeleteMessage,
    Drawn,
    Edited,
    HistoryRead,
    InboxChanged,
    InboxListed,
    MessageRead,
    Opened,
    Outcome,
    Ran,
    ReadClock,
    ReadHistory,
    ReadInbox,
    ReadMessage,
    ReadStamp,
    ReadTasks,
    Ready,
    Run,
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
    outcome,
    show,
    show_preview,
    step,
    wall_times,
)
from app.core.stamp import Stamp
from app.core.tasks_md import render
from app.core.timeline import TodayCard
from app.core.today import Slot

NOW = datetime(2026, 10, 17, 9, 58, 40, tzinfo=timezone(timedelta(hours=1)))
STAMP = Stamp(1, 10)
NOT_RUNNING = Answer(1, "", json.dumps({"error": {"code": "agent_not_found", "message": "x"}}))
SENT = Answer(0, "", "")


def test_an_open_reads_the_inbox_then_each_message_then_events_log_then_tasks_md() -> None:
    session, commands = step(Session(agent_checked=True), Opened())
    assert (commands, session.agent_checked) == ((ReadInbox(opening=True),), False)
    names = (file_name("chief", NOW), "notes.txt", file_name("backup", NOW + timedelta(1)))
    session, commands = step(session, InboxListed(names, opening=True))
    assert commands == (ReadMessage(names[0]), ReadMessage(names[2]), ReadHistory())
    for name, text in ((names[0], "first"), (names[2], "second")):
        session, commands = step(session, MessageRead(name, text))
        assert commands == ()
    session, commands = step(session, HistoryRead(b""))
    assert commands == (ReadTasks(),)
    session, commands = step(session, TasksRead(STAMP, b"# Active\n- a\n"))
    assert commands == ()
    assert (session.stamp, outcome(session)) == (STAMP, Outcome(Lists(Task("a"), ())))
    assert [message.text for message in session.inbox] == ["first", "second"]


def test_a_change_to_the_inbox_reads_only_the_inbox() -> None:
    session, commands = step(Session(), InboxChanged())
    assert commands == (ReadInbox(opening=False),)
    name = file_name("chief", NOW)
    assert step(session, InboxListed((name,), opening=False))[1] == (ReadMessage(name),)


def test_a_command_reads_the_stamp_then_the_clock_then_saves() -> None:
    session, commands = step(Session(stamp=STAMP), Ran("new kept"))
    run = Run("new kept", New("kept"))
    assert commands == (ReadStamp(run),)
    session, commands = step(session, Stamped(run, STAMP))
    assert commands == (ReadClock(run),)
    session, commands = step(session, Clocked(run, NOW))
    assert commands == (SaveTasks(render(session.lists)),)
    session, commands = step(session, Saved(Stamp(2, 20)))
    assert (commands, session.stamp) == ((), Stamp(2, 20))
    said = "added kept to the queue as 1 · s 1 to start it"
    assert outcome(session) == Outcome(session.lists, said, accepted=True)
    assert len(session.history) == 1


def test_a_changed_stamp_reads_everything_again_instead_of_the_clock() -> None:
    run = Run("done", New("x"))
    session, commands = step(Session(stamp=STAMP), Stamped(run, Stamp(2, 20)))
    assert commands == (ReadInbox(opening=True),)
    assert outcome(session).message == CHANGED


def test_an_unreadable_tasks_md_refuses_before_the_clock_is_read() -> None:
    problem = "tasks.md line 3: only one task can be active. Commands wait until it's fixed."
    run = Run("done", New("x"))
    session, commands = step(Session(stamp=STAMP, problem=problem), Stamped(run, STAMP))
    assert (commands, outcome(session)) == ((), Outcome(Lists(), problem=problem))


def test_a_line_that_means_something_else_by_enter_isnt_run() -> None:
    """At 08:59 `9` is 09:00, but at 09:01 it's 21:00."""
    blocks = (Block(time(9), time(10), "deep"), Block(time(21), time(22), "deep"))
    session = Session(stamp=STAMP, lists=Lists(plan=Plan(NOW.date(), blocks)))
    session, _ = step(session, Edited("review 9 for 1h", NOW.replace(hour=8, minute=59)))
    run = Run("review 9 for 1h", Typed("review 9 for 1h"))
    session, commands = step(session, Clocked(run, NOW.replace(hour=9, minute=1)))
    assert commands == ()
    said = "it's 09:01 now, which changes what that does: check, then run it again"
    assert outcome(session) == Outcome(session.lists, said)


def test_a_line_for_the_agent_is_sent_marked_and_kept_if_it_fails() -> None:
    session, commands = step(Session(), Ran(" hi"))
    assert commands == (SendLine("chief", "[via glance] hi"),)
    session, commands = step(session, Sent(NOT_RUNNING))
    assert (commands, outcome(session)) == ((), Outcome(Lists(), problem="chief isn't running"))
    assert (session.agent_checked, session.agent_trouble) == (True, "chief isn't running")
    session, commands = step(Session(), Ran("   "))  # only spaces: nothing sent
    assert (commands, outcome(session)) == ((), Outcome(Lists(), accepted=True))


def test_a_sent_line_answers_the_top_message_only_if_the_agent_sent_it() -> None:
    from_agent = message(file_name("chief", NOW), "post them?")
    from_script = message(file_name("backup", NOW), "done")
    session, commands = step(Session(inbox=(from_agent, from_script)), Sent(SENT))
    assert (commands, session.inbox) == ((DeleteMessage(from_agent.key),), (from_script,))
    assert outcome(session) == Outcome(Lists(), "sent to chief", accepted=True)
    session, commands = step(session, Sent(SENT))
    assert (commands, session.inbox) == ((), (from_script,))


def test_enter_on_an_empty_line_clears_the_top_message() -> None:
    first, second = (message(file_name("chief", NOW + timedelta(minutes=m)), "") for m in (0, 1))
    session, commands = step(Session(inbox=(first, second)), Ran(""))
    assert (commands, session.inbox) == ((DeleteMessage(first.key),), (second,))
    assert step(Session(), Ran(""))[1] == ()


def test_the_history_is_cleared_as_its_write_is_asked_for() -> None:
    added = Event(NOW, "added", "x")
    session, commands = step(Session(history=(added,)), Drawn())
    assert (session.history, commands) == ((), (AppendLog((line(added),)),))


def test_the_agent_is_asked_once_per_open() -> None:
    session, commands = step(Session(), Edited(" move", NOW))
    assert commands == (AskReady("chief"),)
    session, commands = step(session, Ready(NOT_RUNNING))
    shown = show_preview(session)
    assert (commands, shown.note, shown.note_tone) == ((), "chief isn't running", "error")
    session, commands = step(session, Edited(" move it", NOW))
    assert (commands, show_preview(session).note) == ((), "chief isn't running")
    session, _ = step(session, Opened())
    assert step(session, Edited(" move", NOW))[1] == (AskReady("chief"),)


def test_without_herdr_the_agent_isnt_asked() -> None:
    session, commands = step(Session(CommandWords(), NoHerdr()), Edited(" move", NOW))
    assert (commands, show_preview(session).note) == (
        (),
        "chief isn't running: herdr isn't installed",
    )
    session, commands = step(session, Ran(" move"))
    assert commands == ()
    assert outcome(session).problem == "chief isn't running: herdr isn't installed"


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
