"""The prompt's note and tones as I type."""

import pytest

from app.core.commands import Preview
from app.core.prompt import PromptView, show_prompt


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
