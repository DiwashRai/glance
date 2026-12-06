"""What the prompt shows as I type: the note on the right, the tones of the `›` and the note, and
the words glance picked up. Also the key hints under it."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.core.commands import Preview
from app.core.model import CommandWords

Tone = Literal["", "agent", "error"]  # plain; yellow for a line to the agent; red for trouble


@dataclass(frozen=True)
class PromptView:
    note: str = ""
    mark_tone: Tone = ""
    note_tone: Tone = ""
    picked: tuple[tuple[int, int], ...] = ()  # where the words glance picked up start and end


def show_prompt(preview: Preview) -> PromptView:
    tone: Tone = "agent" if preview.to_agent else ""
    note_tone: Tone = "error" if preview.trouble else tone
    return PromptView(preview.note, tone, note_tone, preview.marks)


def key_hints(words: CommandWords) -> str:
    """The first word of each command, beside `esc` close and `↵` run."""
    commands = (words.park, words.switch, words.done, words.wait, words.focus, words.quick)
    return " · ".join(command[0] for command in commands)
