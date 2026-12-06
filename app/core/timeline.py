"""What the Today card shows: the time on tasks, and a scale from an hour ago to three hours ahead
with its hour labels, the planned blocks and the bars on it. The window only turns times into
pixels and decides which labels have room."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.core.today import Day, Slot, duration_text, total

BACK = timedelta(hours=1)  # how far back the scale starts
AHEAD = timedelta(hours=3)  # and how far ahead: any more and a half-hour is too thin to label
HOUR = timedelta(hours=1)
SHOWN_FROM = timedelta(minutes=1)  # less time on tasks than this isn't shown
NO_PLAN = "<what> 2pm for 1h"  # how to plan, where the plan would go


@dataclass(frozen=True)
class Hour:
    at: datetime
    label: str  # in the zone's own hour at `at`: 14:00


@dataclass(frozen=True)
class Planned:
    """A block on the scale, drawn to its real times."""

    start: datetime
    end: datetime
    label: str  # its number, as unblock counts it, and what it's for: "2  deep work"
    must: str  # " !" when it must happen today: kept even when the label is cut short


@dataclass(frozen=True)
class Bar:
    """A stretch on a task."""

    title: str
    start: datetime
    end: datetime
    going: bool  # the one I'm on


@dataclass(frozen=True)
class TodayCard:
    now: datetime
    start: datetime  # of the scale
    end: datetime
    hours: tuple[Hour, ...] = ()
    blocks: tuple[Planned, ...] = ()
    bars: tuple[Bar, ...] = ()
    hint: str = ""  # shown below now when nothing is planned
    total: str = ""  # "2h 10m on tasks"
    problem: str = ""  # why events.log can't be read: the plan still shows


def hour_marks(now: datetime) -> tuple[datetime, ...]:
    """Each whole hour on the scale around `now`, to be put in the time zone for its label."""
    start, end = now - BACK, now + AHEAD
    first = start.replace(minute=0, second=0, microsecond=0)
    if first < start:
        first += HOUR
    return tuple(first + HOUR * hour for hour in range((end - first) // HOUR + 1))


def show_today(day: Day, local: Mapping[datetime, datetime]) -> TodayCard:
    """`local` is each of `hour_marks(day.now)` in the time zone, as the zone's rules give it."""
    start, end = day.now - BACK, day.now + AHEAD
    on_tasks = total(day.spans, day.since)
    return TodayCard(
        day.now,
        start,
        end,
        tuple(Hour(at, f"{local[at]:%H:%M}") for at in hour_marks(day.now)),
        tuple(_planned(slot) for slot in day.slots if slot.end > start and slot.start < end),
        tuple(Bar(s.title, s.start, s.end, s.going) for s in day.spans if s.end > start),
        "" if day.slots else NO_PLAN,
        f"{duration_text(on_tasks)} on tasks" if on_tasks >= SHOWN_FROM else "",
        day.problem,
    )


def _planned(slot: Slot) -> Planned:
    must = " !" if slot.block.must else ""
    return Planned(slot.start, slot.end, f"{slot.number}  {slot.block.what}", must)
