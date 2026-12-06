from datetime import datetime, timedelta, timezone

from app.core.events_log import TAIL, History, line, read_tail
from app.core.model import Event, Problem
from app.core.text import NOT_UTF8

AT = datetime(2026, 10, 17, 9, 58, 40, tzinfo=timezone(timedelta(hours=1)))
LINE = f"{line(Event(AT, 'focused', 'x'))}\n".encode()
COUNT = TAIL // len(LINE) * 2  # twice what's read
BAD_SHAPE = "a line is a time, what happened, then the task"


def test_no_bytes_mean_nothing_has_happened() -> None:
    assert read_tail(b"") == History()


def test_a_short_log_is_read_whole_with_its_line_numbers() -> None:
    assert read_tail(LINE * 2) == History((Event(AT, "focused", "x"),) * 2)
    assert read_tail(LINE + b"bad\n") == Problem(2, BAD_SHAPE)
    assert read_tail(LINE + b"caf\xe9\n") == Problem(2, NOT_UTF8)


def test_only_the_last_whole_lines_of_a_long_log_are_read() -> None:
    junk = b"\xff long ago, not UTF-8\n"  # never read, so it can't refuse the log
    match read_tail(junk + LINE * COUNT):
        case History(events=events):
            assert TAIL <= len(events) * len(LINE) < TAIL + len(LINE)
        case Problem() as problem:
            raise AssertionError(problem.message)


def test_a_problem_in_the_tail_gives_its_line_in_the_whole_file() -> None:
    data = b"junk\n" + LINE * COUNT
    assert read_tail(data + b"bad\n") == Problem(COUNT + 2, BAD_SHAPE)
    assert read_tail(data + b"\xff\n") == Problem(COUNT + 2, NOT_UTF8)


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
