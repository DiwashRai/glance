"""The prompt's note and tones as I type, and the key hints."""

import pytest

from app.core.commands import Preview
from app.core.model import CommandWords
from app.core.prompt import PromptView, key_hints, show_prompt


@pytest.mark.parametrize(
    ("preview", "shown"),
    [
        (Preview(((0, 4),), "to the queue"), PromptView("to the queue", "", "", ((0, 4),))),
        (Preview(note="chief", to_agent=True), PromptView("chief", "agent", "agent")),
        (
            Preview(note="chief isn't running", to_agent=True, trouble=True),
            PromptView("chief isn't running", "agent", "error"),
        ),
    ],
)
def test_the_mark_and_note_take_the_lines_tone(preview: Preview, shown: PromptView) -> None:
    assert show_prompt(preview) == shown


def test_the_hints_are_the_first_word_of_each_command() -> None:
    assert key_hints(CommandWords()) == "park · switch · done · wait · focus · quick"
    assert (
        key_hints(CommandWords(park=("later",))) == "later · switch · done · wait · focus · quick"
    )
