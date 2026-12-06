from datetime import datetime, timedelta, timezone

import pytest

from app.core.commands import Rejected
from app.core.inbox import (
    MESSAGE_MOST,
    InboxCard,
    file_name,
    inbox_card,
    message,
    message_files,
    message_text,
)
from app.core.model import Message

AT = datetime(2026, 10, 19, 12, 41, 0, 123456, tzinfo=timezone(timedelta(hours=1)))
NAME = "20261019-124100123456-chief.txt"
MORE = "put more in a file and give its path"
TOO_LONG = Rejected(f"a message is {MESSAGE_MOST} characters at most: {MORE}")


def test_a_message_file_is_named_by_when_it_came_and_who_from() -> None:
    assert file_name("chief", AT) == NAME


def test_a_message_is_read_back_from_its_name_and_text() -> None:
    assert message(NAME, "notes are ready") == Message("chief", "12:41", "notes are ready", NAME)
    assert message("20261019-124100123456-a-b.txt", "").sender == "a-b"
    with pytest.raises(ValueError, match="isn't a message file"):
        message("notes.txt", "")


def test_only_message_files_are_kept_in_their_order() -> None:
    names = ("notes.txt", NAME, f"{NAME}.tmp", "20261019-1241-chief.txt", f"a{NAME}")
    assert message_files(names) == (NAME,)
    later = "20261019-130000000000-x.txt"
    assert message_files((later, NAME)) == (later, NAME)


@pytest.mark.parametrize(
    ("line", "text"),
    [
        ("notes are\n ready ", "notes are ready"),  # one line
        ("x" * MESSAGE_MOST, "x" * MESSAGE_MOST),
        ("", Rejected("a message needs some text")),
        (" \n ", Rejected("a message needs some text")),
        ("x" * (MESSAGE_MOST + 1), TOO_LONG),
    ],
)
def test_a_message_is_one_short_line(line: str, text: str | Rejected) -> None:
    assert message_text(line) == text


def test_the_card_shows_the_oldest_and_how_many_are_waiting() -> None:
    first = Message("chief", "12:41", "post them?", NAME)
    later = Message("backup-script", "12:50", "done", "b")
    assert inbox_card((first,)) == InboxCard("● FROM CHIEF", "12:41", "", "post them?", True)
    assert inbox_card((first, later, later)) == InboxCard(
        "● FROM CHIEF", "12:41", "1 of 3", "post them?", True
    )
    # Only the agent can be answered
    assert inbox_card((later, first)) == InboxCard(
        "● FROM BACKUP-SCRIPT", "12:50", "1 of 2", "done", False
    )
    assert inbox_card(()) is None
