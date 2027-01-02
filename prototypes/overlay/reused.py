"""Everything borrowed from prototypes/window, the current design: the task state, the command
parser, the made-up days, and the drawing. Nothing there is changed.

That folder isn't a package, so its files import each other by bare name. At run time it goes on
`sys.path`; the type checker is told the same files by their path from the repository.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import TYPE_CHECKING

WINDOW = Path(__file__).parent.parent / "window"

if TYPE_CHECKING:
    from prototypes.window.canvas import Act, Canvas, Surface
    from prototypes.window.commands import HELP, Reading, read
    from prototypes.window.config import Config
    from prototypes.window.desk import (
        DAY,
        DAYS,
        FIRST_DATE,
        HOUR,
        MINUTE,
        Deadline,
        Desk,
        Item,
        Meeting,
        Run,
        Step,
        Task,
        ago,
        clock,
        countdown,
    )
    from prototypes.window.line import BREAKING, DUE, PICKED, STEP, Line
    from prototypes.window.look import LIGHT, MEDIUM, REGULAR, SEMI, Theme, font, metrics, oklch
    from prototypes.window.notes import Notes
    from prototypes.window.sample import STATES
    from prototypes.window.session import SCRATCH, Session
else:
    sys.path.append(str(WINDOW))  # last, so this folder's own files win
    from canvas import Act, Canvas, Surface
    from commands import HELP, Reading, read
    from config import Config
    from desk import (
        DAY,
        DAYS,
        FIRST_DATE,
        HOUR,
        MINUTE,
        Deadline,
        Desk,
        Item,
        Meeting,
        Run,
        Step,
        Task,
        ago,
        clock,
        countdown,
    )
    from line import BREAKING, DUE, PICKED, STEP, Line
    from look import LIGHT, MEDIUM, REGULAR, SEMI, Theme, font, metrics, oklch
    from notes import Notes
    from sample import STATES
    from session import SCRATCH, Session

__all__ = [
    "BREAKING",
    "DAY",
    "DAYS",
    "DUE",
    "FIRST_DATE",
    "HELP",
    "HOUR",
    "LIGHT",
    "MEDIUM",
    "MINUTE",
    "PICKED",
    "REGULAR",
    "SCRATCH",
    "SEMI",
    "STATES",
    "STEP",
    "WINDOW",
    "Act",
    "Canvas",
    "Config",
    "Deadline",
    "Desk",
    "Item",
    "Line",
    "Meeting",
    "Notes",
    "Reading",
    "Run",
    "Session",
    "Step",
    "Surface",
    "Task",
    "Theme",
    "ago",
    "clock",
    "countdown",
    "font",
    "metrics",
    "oklch",
    "read",
]
