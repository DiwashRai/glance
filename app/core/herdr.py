"""What herdr answered, what that means for glance, and how a line reaches the agent.

`app.herdr` runs `herdr agent get <name>` (is it running and ready) and `herdr agent prompt <name>
<line>` (type a line into its pane), and returns the answer as it came. Every sentence shown about
it is decided here, so nothing about herdr ever raises: what goes wrong is a sentence.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

SAID = {
    "agent_not_found": "{name} isn't running",
    "agent_blocked": "{name} is waiting on a question in its pane",
    "server_not_running": "herdr isn't running",
}
# herdr's failure is `{"error": {"code": "...", "message": "..."}}` on stderr; anything else it
# might say (a crash, a warning) is passed on as it is, so these are read with a pattern, not
# decoded as JSON, which would fail on them
CODE = re.compile(r'"code"\s*:\s*"([a-z_]+)"')
MESSAGE = re.compile(r'"message"\s*:\s*"((?:[^"\\]|\\.)*)"')
STATUS = re.compile(r'"agent_status"\s*:\s*"([a-z_]+)"')
ESCAPE = re.compile(r"\\(.)")
GONE = "restart glance: herdr can't be run"
FROM_GLANCE = "[via glance]"  # so the agent can tell a sent line from one typed in its pane


@dataclass(frozen=True)
class Answer:
    """herdr ran and finished: its exit code and what it wrote."""

    code: int
    out: str
    err: str


@dataclass(frozen=True)
class NoAnswer:
    """It didn't finish in time: a line may have been sent anyway."""


@dataclass(frozen=True)
class Gone:
    """herdr couldn't be run at all (gone since start-up, or half-way through an update), so
    nothing was sent."""


Reply = Answer | NoAnswer | Gone


@dataclass(frozen=True)
class ViaHerdr:
    """Lines go to the agent's pane in herdr."""


@dataclass(frozen=True)
class NoHerdr:
    """herdr isn't installed, so no agent is running."""


@dataclass(frozen=True)
class CommandLine:
    """A line for an agent isn't sent from the command line: agents have their own ways."""


Reach = ViaHerdr | NoHerdr | CommandLine  # how a line reaches the agent


def checked(name: str, reply: Reply) -> str:
    """ "" when the agent is running and ready for a line, else why not."""
    match reply:
        case Answer(code=0, out=out) if _status(out) == "blocked":
            return SAID["agent_blocked"].format(name=name)
        case Answer(code=0):
            return ""
        case Answer(err=err, code=code):
            return _why(name, err, code)
        case Gone():
            return GONE
        case NoAnswer():
            return "herdr didn't answer"


def sent(name: str, reply: Reply) -> str:
    """ "" when the line was sent, else why not."""
    match reply:
        case Answer(code=0):
            return ""
        case Answer(err=err, code=code):
            return _why(name, err, code)
        case Gone():
            return GONE
        case NoAnswer():
            return f"herdr didn't answer: check {name}'s pane before sending it again"


def unreached(name: str, reach: NoHerdr | CommandLine) -> str:
    """Why a line can't reach the agent at all."""
    match reach:
        case NoHerdr():
            return f"{name} isn't running: herdr isn't installed"
        case CommandLine():
            return f"lines for {name} aren't sent from the command line"


def marked(text: str) -> str:
    """The line as typed into the agent's pane, marked as sent from glance. A slash command
    (/compact) goes as it is, or it wouldn't run."""
    return text if text.startswith("/") else f"{FROM_GLANCE} {text}"


def _status(out: str) -> str:
    return next((found[1] for found in STATUS.finditer(out)), "")


def _unescape(escape: re.Match[str]) -> str:
    """`\\n`, `\\t` and `\\r` are a space, as it's one line; `\\"` and `\\\\` the character."""
    return " " if escape[1] in "ntr" else escape[1]


def _why(name: str, err: str, code: int) -> str:
    """herdr's failure as one line: a known code says it plainly, else herdr's message (with
    JSON's `\\"` and `\\\\` undone), or what it wrote, or its exit code."""
    known = [SAID[found[1]].format(name=name) for found in CODE.finditer(err) if found[1] in SAID]
    said = [ESCAPE.sub(_unescape, found[1]) for found in MESSAGE.finditer(err)] or [err]
    line = " ".join(said[0].split())[:200]
    return next(iter(known), f"{name}: {line or f'herdr exited with {code}'}")
