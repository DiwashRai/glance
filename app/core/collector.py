"""The counts' rules: what an entry must ask, what a provider answers, the level a count is at,
and the row it gets. Glance asks the providers (`app.ui.fetcher`), and core decides each entry's
row (`app.core.counts`)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated

import msgspec

from app.core.counts import FAILED, Count

NonEmpty = Annotated[str, msgspec.Meta(min_length=1)]
WORST = 3  # the level of a failed entry, so it stands out


class Thresholds(msgspec.Struct, frozen=True, forbid_unknown_fields=True):
    low: int
    medium: int
    high: int


@dataclass(frozen=True)
class Entry:
    """What the HUD needs of an `[[entries]]` row."""

    label: str
    icon: str
    thresholds: Thresholds


@dataclass(frozen=True)
class Counted:
    total: int


@dataclass(frozen=True)
class Failed:
    reason: str


type Job = Callable[[], Counted | Failed]  # asks an entry's provider


class Kind(msgspec.Struct):
    kind: NonEmpty  # which provider a [providers.<name>] table is for


def asked[Request](label: str, requests: tuple[Request, ...]) -> tuple[Request, ...]:
    """The entry's requests.

    Raises:
        ValueError: there are none: the entry would count 0, and look like nothing to do.
    """
    if not requests:
        raise ValueError(f"'{label}' asks its provider nothing: add requests")
    return requests


def severity(count: int, thresholds: Thresholds) -> int:
    if count < thresholds.low:
        return 0
    if count < thresholds.medium:
        return 1
    if count < thresholds.high:
        return 2
    return WORST


def counted(label: str, icon: str, total: int, thresholds: Thresholds) -> Count:
    return Count(label, icon, total, severity(total, thresholds))


def failed(label: str, icon: str) -> Count:
    """An entry whose provider failed, so the others still show."""
    return Count(label, icon, FAILED, WORST)


def count_of(entry: Entry, result: Counted | Failed) -> Count:
    """The entry's row for what its provider returned."""
    match result:
        case Counted(total=total):
            return counted(entry.label, entry.icon, total, entry.thresholds)
        case Failed():
            return failed(entry.label, entry.icon)
