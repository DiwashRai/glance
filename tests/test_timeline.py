"""The Today card's text and what's on its scale, for a fixed now."""

from datetime import UTC, datetime, timedelta, timezone

import pytest

from app.core.model import Block
from app.core.timeline import NO_PLAN, Bar, Hour, Planned, hour_marks, show_today
from app.core.today import Day, Slot, Span

ZONE = timezone(timedelta(hours=1))
NOW = datetime(2026, 10, 17, 9, 58, 40, tzinfo=ZONE)
MIDNIGHT = datetime(2026, 10, 17, tzinfo=ZONE)


def at(hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 10, 17, hour, minute, tzinfo=ZONE)


def in_utc(day: Day) -> dict[datetime, datetime]:
    return {mark: mark.astimezone(UTC) for mark in hour_marks(day.now)}


def test_each_whole_hour_from_an_hour_back_to_three_ahead_is_labelled_in_the_zone() -> None:
    assert hour_marks(NOW) == (at(9), at(10), at(11), at(12))
    assert hour_marks(at(10)) == (at(9), at(10), at(11), at(12), at(13))  # both ends on the hour
    day = Day(NOW, MIDNIGHT)
    hours = show_today(day, in_utc(day)).hours
    assert hours == tuple(Hour(at(h), f"{h - 1:02}:00") for h in (9, 10, 11, 12))


def test_only_the_slots_and_spans_on_the_scale_are_shown() -> None:
    def slot(number: int, start: datetime, end: datetime, *, must: bool = False) -> Slot:
        return Slot(number, Block(start.time(), end.time(), f"b{number}", must), start, end)

    slots = (
        slot(1, at(7), at(8, 58)),  # over before the scale starts
        slot(2, at(8), at(9, 30)),  # runs onto it
        slot(3, at(11), at(12), must=True),
        slot(4, at(13), at(14)),  # starts after it ends
    )
    spans = (
        Span("early", at(7), at(8, 58)),
        Span("review", at(8, 30), at(9, 15)),
        Span("fix", at(9, 15), NOW, going=True),
    )
    day = Day(NOW, MIDNIGHT, spans, slots)
    card = show_today(day, in_utc(day))
    assert (card.start, card.end) == (NOW - timedelta(hours=1), NOW + timedelta(hours=3))
    assert card.blocks == (
        Planned(at(8), at(9, 30), "2  b2", ""),
        Planned(at(11), at(12), "3  b3", " !"),
    )
    assert card.bars == (
        Bar("review", at(8, 30), at(9, 15), going=False),
        Bar("fix", at(9, 15), NOW, going=True),
    )
    assert card.hint == ""  # a plan, even one off the scale, needs no hint


def test_with_no_plan_the_card_says_how_to_make_one() -> None:
    day = Day(NOW, MIDNIGHT, problem="events.log line 2: x")
    card = show_today(day, in_utc(day))
    assert (card.hint, card.problem) == (NO_PLAN, "events.log line 2: x")


@pytest.mark.parametrize(
    ("worked", "text"),
    [
        (timedelta(seconds=59), ""),
        (timedelta(minutes=1), "1m on tasks"),
        (timedelta(hours=2, minutes=10), "2h 10m on tasks"),
    ],
)
def test_the_total_shows_from_one_minute(worked: timedelta, text: str) -> None:
    day = Day(NOW, MIDNIGHT, (Span("a", NOW - worked, NOW),))
    assert show_today(day, in_utc(day)).total == text
