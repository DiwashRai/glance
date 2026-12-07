"""What `glance` on the command line prints, and the code it exits with, for each outcome.
`glance_cli.py` parses the arguments, reads and writes, and prints what these return."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal

from app.core.commands import Rejected
from app.core.inbox import file_name, message_text
from app.core.listing import listing
from app.core.model import CommandWords, Lists
from app.core.session import Outcome
from app.core.skill import skill


@dataclass(frozen=True)
class Exit:
    """Printed, then exited with: 0 prints to stdout, 1 to stderr."""

    code: Literal[0, 1]
    text: str


@dataclass(frozen=True)
class Tell:
    """Command: write this message file into the inbox, then print `LEFT`."""

    name: str
    text: str


@dataclass(frozen=True)
class ShowLists:
    """Command: read the clock, then print `listed()`."""

    lists: Lists


@dataclass(frozen=True)
class RunLine:
    """Command: run the line through the controller, then print `ran()`."""

    line: str


LEFT = Exit(0, "left for the owner in glance")


def sender(text: str) -> str | Rejected:
    """Who a message is from. Never blank: a blank one would run the message as a line."""
    return text.strip() or Rejected("give your name, like chief")


def misuse(skill_asked: bool, line: str) -> str | None:
    """Why the arguments don't go together, if they don't."""
    return "--skill takes no line" if skill_asked and line else None


def skill_shown(words: CommandWords) -> Exit:
    return Exit(0, skill(words))


def tell(name: str, line: str, at: datetime) -> Tell | Exit:
    """A message from `name`, or why the line can't be one."""
    match message_text(line):
        case Rejected(reason=reason):
            return Exit(1, reason)
        case text:
            return Tell(file_name(name, at), text)


def opened(outcome: Outcome, line: str) -> Exit | ShowLists | RunLine:
    """A file that can't be read stops everything, the lists too: they'd be wrong."""
    if outcome.problem:
        return Exit(1, outcome.problem)
    if not line.strip():
        return ShowLists(outcome.lists)
    return RunLine(line)


def listed(lists: Lists, today: date) -> Exit:
    return Exit(0, listing(lists, today))


def ran(outcome: Outcome) -> Exit:
    if not outcome.accepted:
        return Exit(1, outcome.problem or outcome.message)
    return Exit(0, outcome.message)
