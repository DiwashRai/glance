"""The counts the collector (update_status.py) writes, for the HUD.

The file is `{"f": [[label, icon, count, level], ...]}`: level 0 to 3 from the entry's thresholds,
and a count of -1 when its provider failed.
"""

from __future__ import annotations

from typing import Annotated

import msgspec


class Count(msgspec.Struct, frozen=True, array_like=True):  # a row is a list, not an object
    label: str
    icon: str
    value: Annotated[int, msgspec.Meta(ge=-1)]  # -1: the provider failed
    level: Annotated[int, msgspec.Meta(ge=0, le=3)]


class _File(msgspec.Struct, frozen=True):
    f: tuple[Count, ...]  # required: a file without it is refused


def decode(data: bytes) -> tuple[Count, ...]:
    """The counts in the file's bytes: none for no file, or an empty one.

    Raises:
        msgspec.DecodeError: the bytes aren't a counts file (a ValidationError if only their
            shape is wrong).
    """
    return msgspec.json.decode(data, type=_File).f if data else ()
