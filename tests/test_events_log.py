from datetime import datetime, timedelta, timezone

import pytest

from app.core.events_log import TAIL, History, line, read_tail
from app.core.model import Event, Problem
from app.core.text import NOT_UTF8

AT = datetime(2026, 10, 17, 9, 58, 40, tzinfo=timezone(timedelta(hours=1)))
NINE = datetime(2026, 10, 18, 9, tzinfo=timezone(timedelta(hours=1)))
LINE = f"{line(Event(AT, 'focused', 'x'))}\n".encode()
COUNT = TAIL // len(LINE) * 2  # twice what's read
BAD_SHAPE = "a line is a time, what happened, then the task"
NOT_A_TIME = "isn't a real time, like 2026-10-17 09:58:40+01:00"
OK = "2026-10-18 08:00:00+01:00  started  ok\n"
BREAK = f"Glance{chr(0x2028)}overlay"  # tasks.md allows other line breaks in a title
ARABIC_NINE = f"2026-10-30 0{chr(0x669)}:00:00+01:00"  # a digit, but not one of 0-9


def test_events_are_written_as_aligned_lines_and_read_back() -> None:
    started, parked = Event(AT, "started", "Do ticket 1234"), Event(AT, "parked", "a · b", "x")
    written = [line(started), line(parked)]
    assert written == [
        "2026-10-17 09:58:40+01:00  started    Do ticket 1234",
        "2026-10-17 09:58:40+01:00  parked     a - b · x",
    ]
    as_read = Event(AT, "parked", "a - b", "x")  # " · " can't be in a title
    assert read_tail("".join(f"{each}\n" for each in written).encode()) == History(
        (started, as_read)
    )


@pytest.mark.parametrize(
    ("data", "read"),
    [
        ("", History()),
        (  # an older glance's narrower column, a blank line, and a detail with a " · " in it
            "2026-10-18 09:00:00+01:00  started   Do ticket 1234\n\n"
            "2026-10-18 09:00:00+01:00  parked     Do ticket 1234 · left off: retry loop · trace\n"
            f"2026-10-18 09:00:00+01:00  unfocused  {BREAK}\n",
            History(
                (
                    Event(NINE, "started", "Do ticket 1234"),
                    Event(NINE, "parked", "Do ticket 1234", "left off: retry loop · trace"),
                    Event(NINE, "unfocused", BREAK),
                )
            ),
        ),
        (  # an older glance kept a `·` that wasn't between spaces
            "2026-10-18 09:00:00+01:00  started   a·b\n",
            History((Event(NINE, "started", "a-b"),)),
        ),
        (f"{OK}yesterday  started  1135\n", Problem(2, BAD_SHAPE)),
        (
            f"{OK}2026-10-18 09:00:00+01:00  napped  1135\n",
            Problem(2, "'napped' isn't something glance logs"),
        ),
        (
            f"{OK}2026-10-30 25:00:00+01:00  started  1135\n",
            Problem(2, f"'2026-10-30 25:00:00+01:00' {NOT_A_TIME}"),
        ),
        (f"{OK}{ARABIC_NINE}  started  1135\n", Problem(2, f"{ARABIC_NINE!r} {NOT_A_TIME}")),
        (LINE + b"caf\xe9\n", Problem(2, NOT_UTF8)),
        # in a long log, the line number is the one in the whole file
        pytest.param(b"junk\n" + LINE * COUNT + b"bad\n", Problem(COUNT + 2, BAD_SHAPE), id="long"),
        pytest.param(
            b"junk\n" + LINE * COUNT + b"\xff\n", Problem(COUNT + 2, NOT_UTF8), id="long, not UTF-8"
        ),
    ],
)
def test_reads_history(data: str | bytes, read: History | Problem) -> None:
    assert read_tail(data.encode() if isinstance(data, str) else data) == read


def test_only_the_last_whole_lines_of_a_long_log_are_read() -> None:
    junk = b"\xff long ago, not UTF-8\n"  # never read, so it can't refuse the log
    lines = [f"{line(Event(AT, 'focused', f'{number:05}'))}\n".encode() for number in range(COUNT)]
    first = COUNT - -(-TAIL // len(lines[0]))  # the line the cut lands in is read whole
    history = read_tail(junk + b"".join(lines))
    assert isinstance(history, History)
    assert [event.title for event in history.events] == [f"{n:05}" for n in range(first, COUNT)]
