from app.core.inbox import InboxCard, inbox_card
from app.core.model import Message

NAME = "20261019-124100123456-chief.txt"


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
