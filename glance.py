"""Glance. Usage: pythonw glance.py [--config PATH]"""

import shutil
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from app.core.herdr import NoHerdr, ViaHerdr
from app.herdr import Herdr
from app.ui.app import run

if __name__ == "__main__":
    app = QApplication(sys.argv[:1])  # lives until the end, so start-up errors can be shown
    # Only its .exe: cmd.exe would run a .cmd one, and read a typed `&` or `%` as its own
    found = shutil.which("herdr.exe")
    reach, herdr = (ViaHerdr(), Herdr((found,))) if found else (NoHerdr(), None)
    raise SystemExit(run(app, Path(__file__).resolve().parent, sys.argv[1:], reach, herdr))
