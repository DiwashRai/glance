"""Made-up counts for trying glance out: each request's start, less its step for each minute past
the quarter hour, down to 0."""

from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from functools import partial

import msgspec

from app.config import Table
from app.core.collector import Counted, Job


class Request(msgspec.Struct):
    start: int
    step: int = 5


def parse(_provider: Table, requests: Sequence[Table]) -> Job:
    converted = [msgspec.convert(request, Request) for request in requests]
    return partial(count, converted, lambda: datetime.now(UTC).astimezone())


def count(asked: Sequence[Request], now: Callable[[], datetime]) -> Counted:
    minute = now().minute % 15
    return Counted(sum(max(request.start - request.step * minute, 0) for request in asked))
