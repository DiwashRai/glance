"""Overlay designs for glance, on a pretend desktop or over the real one.

uv run prototypes/overlay/main.py                 try them; Ctrl+Space opens and closes
uv run prototypes/overlay/main.py --day friday    another made-up day
uv run prototypes/overlay/main.py --live          over your own desktop, as real overlay windows
uv run prototypes/overlay/main.py --shots <dir>   save the pictures, at twice the size
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
from pathlib import Path

from caption import Caption
from desktop import STRIP, Desktop
from live import Live
from overlay import Overlay
from pause import Pause
from PySide6.QtWidgets import QApplication
from reused import STATES, WINDOW, Session
from shots import take
from switcher import Switcher

KINDS: tuple[type[Overlay], ...] = (Pause, Switcher, Caption)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--shots", type=Path)
    parser.add_argument("--day", choices=list(STATES), default="wednesday")
    chosen = parser.parse_args()
    if chosen.shots:
        os.environ.setdefault("QT_SCALE_FACTOR", "2")
    app = QApplication(sys.argv[:1])
    with tempfile.TemporaryDirectory(prefix="glance-notes-") as folder:
        notes = Path(folder)
        shutil.copytree(WINDOW / "samples", notes, dirs_exist_ok=True)
        session = Session(STATES[chosen.day](), notes)
        overlays = [kind(session) for kind in KINDS]
        shown = Live(session, overlays) if chosen.live else Desktop(session, overlays)
        shown.bench.day = chosen.day
        if isinstance(shown, Desktop):
            shown.resize(1440, 900 + STRIP)
        shown.show()
        if chosen.shots and isinstance(shown, Desktop):
            take(shown, chosen.shots)
            return 0
        return app.exec()


if __name__ == "__main__":
    sys.exit(main())
