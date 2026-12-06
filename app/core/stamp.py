"""The stamp of tasks.md: what the store reads and returns, kept here so the store imports no
deciding code."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Stamp:
    """Enough to tell whether tasks.md changed on disk since it was last read or written."""

    mtime_ns: int
    size: int


NO_FILE = Stamp(0, -1)
