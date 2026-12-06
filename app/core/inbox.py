"""Messages for me in the inbox folder: a file for each, holding its text, named by when it came
(to the microsecond, so they sort oldest first) and who from: 20261019-124100123456-chief.txt"""

from __future__ import annotations

import re
from collections.abc import Iterable
from datetime import datetime

from app.core.commands import Rejected
from app.core.model import Message

# The date, the hour and minute, the seconds and microseconds, then the sender
MESSAGE_FILE = re.compile(r"\d{8}-(\d\d)(\d\d)\d{8}-(.+)\.txt")
MESSAGE_MOST = 300  # characters: a few lines in the overlay


def file_name(sender: str, at: datetime) -> str:
    return f"{at:%Y%m%d-%H%M%S%f}-{sender}.txt"


def message_files(names: Iterable[str]) -> tuple[str, ...]:
    """Only the names of message files, in the order given: anything else is left alone."""
    return tuple(name for name in names if MESSAGE_FILE.fullmatch(name))


def message(name: str, text: str) -> Message:
    """The message in a file with that name and text.

    Raises:
        ValueError: the name isn't a message file's.
    """
    found = MESSAGE_FILE.fullmatch(name)
    if not found:
        raise ValueError(f"{name!r} isn't a message file")
    return Message(found[3], f"{found[1]}:{found[2]}", text, name)


def message_text(line: str) -> str | Rejected:
    """One line, so it fits the overlay's message card."""
    text = " ".join(line.split())
    if not text:
        return Rejected("a message needs some text")
    if len(text) > MESSAGE_MOST:
        most = f"{MESSAGE_MOST} characters at most: put more in a file and give its path"
        return Rejected(f"a message is {most}")
    return text
