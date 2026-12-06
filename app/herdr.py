"""Runs herdr, for the agents in its panes: `herdr agent get <name>` and `herdr agent prompt <name>
<line>`. It returns what herdr answered; what that means is `app.core.herdr`'s. A herdr that
doesn't answer in time is stopped, so the overlay never waits long on it.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QProcess

from app.core.herdr import Answer, Gone, NoAnswer, Reply


@dataclass(frozen=True)
class Herdr:
    """`command` runs herdr: its .exe, found once at start-up. Never a .cmd or .bat, which
    cmd.exe would run, reading a typed `&` or `%` as its own."""

    command: tuple[str, ...]
    check_s: float = 1.0  # runs on a key press, so it mustn't wait long
    send_s: float = 5.0

    def check(self, name: str) -> Reply:
        """Whether the agent is running and ready for a line."""
        return self._run(self.check_s, "agent", "get", name)

    def send(self, name: str, line: str) -> Reply:
        """Types `line` into the agent's pane."""
        return self._run(self.send_s, "agent", "prompt", name, line)

    def _run(self, wait_s: float, *args: str) -> Reply:
        """Qt runs it: unlike Python's subprocess, failing to start and running out of time
        are values, not exceptions. One that hasn't finished in time is stopped."""
        program, *before = self.command
        process = QProcess()
        process.start(program, [*before, *args])
        wait_ms = int(wait_s * 1000)
        if not process.waitForStarted(wait_ms):
            return Gone()
        if not process.waitForFinished(wait_ms):
            process.kill()
            process.waitForFinished(wait_ms)
            return NoAnswer()
        out, err = process.readAllStandardOutput(), process.readAllStandardError()
        return Answer(process.exitCode(), _text(out.data()), _text(err.data()))


def _text(raw: bytes | bytearray | memoryview) -> str:
    return bytes(raw).decode("utf-8", errors="replace")  # herdr writes UTF-8
