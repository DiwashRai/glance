"""One entry's row on the HUD: level 0 to 3 from the entry's thresholds, and a count of -1 when
its provider failed."""

from __future__ import annotations

from typing import Annotated

import msgspec

FAILED = -1  # the count of an entry whose provider failed


class Count(msgspec.Struct, frozen=True):
    label: str
    icon: str
    value: Annotated[int, msgspec.Meta(ge=FAILED)]
    level: Annotated[int, msgspec.Meta(ge=0, le=3)]
