"""What the list cards show: Active, Focus, the queue and Quick, as text and flags. The window
only decides how many rows fit."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.core.model import (
    FOCUS_SLOTS,
    FromQuick,
    Idle,
    LeftOff,
    Lists,
    ParkedTask,
    Queued,
    Task,
    Waiting,
    parked_note,
    shown,
    size_text,
    step_line,
    working,
)

# Before a queue row: a star, or else why it's parked
Marker = Literal["star", "queued", "left off", "waiting"]


@dataclass(frozen=True)
class ActiveCard:
    working: bool = False  # else the empty slot
    title: str = ""
    step: str = ""  # where it's up to: "rerun CI · 2/4"
    starred: bool = False


@dataclass(frozen=True)
class Row:
    number: str  # "3", "q2"
    title: str
    marker: Marker | None = None
    note: str = ""  # the line under a queue row, shown only when there is one
    size: str = ""  # on the right of a Quick row: "~5m"


@dataclass(frozen=True)
class FocusCard:
    count: str  # "2 of 8"
    rows: tuple[Row, ...]  # hidden while there are none


@dataclass(frozen=True)
class ListCard:
    header: str  # "QUEUE 3"
    rows: tuple[Row, ...]


@dataclass(frozen=True)
class Cards:
    active: ActiveCard
    focus: FocusCard
    queue: ListCard
    quick: ListCard


def show_cards(lists: Lists) -> Cards:
    focus = tuple(Row(str(number), text) for number, text in enumerate(lists.focus, start=1))
    queue = tuple(_queued(number, parked) for number, parked in enumerate(lists.parked, start=1))
    quick = tuple(
        Row(f"q{number}", task.title, size=size_text(task))
        for number, task in enumerate(lists.quick, start=1)
    )
    return Cards(
        _active(lists.active),
        FocusCard(f"{len(lists.focus)} of {FOCUS_SLOTS}", focus),
        ListCard(f"QUEUE {len(queue)}", queue),
        ListCard(f"QUICK {len(quick)}", quick),
    )


def _active(active: Task | FromQuick | Idle) -> ActiveCard:
    match working(active):
        case Task() as task:
            return ActiveCard(True, shown(task), step_line(task), task.starred)
        case Idle():
            return ActiveCard()


def _queued(number: int, parked: ParkedTask) -> Row:
    """A star wins over the reason's marker."""
    marker = "star" if parked.task.starred else _marker(parked.reason)
    return Row(str(number), shown(parked.task), marker, parked_note(parked))


def _marker(reason: LeftOff | Waiting | Queued) -> Marker:
    match reason:
        case Queued():
            return "queued"
        case LeftOff():
            return "left off"
        case Waiting():
            return "waiting"
