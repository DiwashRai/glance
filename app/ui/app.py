"""Starts glance: the error hook, settings, the single-instance lock, the store, then the shell
(the window, the tray icon and Ctrl+Space)."""

from __future__ import annotations

import argparse
import os
import signal
from datetime import UTC, datetime
from pathlib import Path

from PySide6.QtCore import QLockFile, QTimer
from PySide6.QtWidgets import QApplication

from app import counts, registry
from app.config import default_config, read_config, settings_from
from app.controller import Controller, HudController, Runner
from app.core.herdr import Reach
from app.core.settings import default_data_folder
from app.store import Store
from app.ui.errors import ErrorHook
from app.ui.fetcher import Fetcher
from app.ui.shell import Shell
from app.win32 import taskbar


class AlreadyRunning(RuntimeError):
    pass


def run(app: QApplication, home: Path, argv: list[str], reach: Reach, herdr: Runner | None) -> int:
    """`home` is where glance lives: the folder with config.toml. `reach` is how a line starting
    with spaces reaches the agent, and `herdr` runs herdr when it's installed.

    The entry point owns `app`, so it outlives this function: a start-up error unwinds `run`,
    and the error hook still needs a live QApplication to show its message box.
    """
    hook = ErrorHook()
    hook.install(default_data_folder(Path(os.environ["LOCALAPPDATA"])) / "glance.log")

    path = config_path(home, argv)
    file = read_config(path)
    settings = settings_from(file, path)
    entries, jobs = counts.jobs(file)  # before the lock: a config error stops start-up
    settings.data_folder.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(settings.data_folder / "glance.lock"))
    if not lock.tryLock(0):
        raise AlreadyRunning("glance is already running")
    hook.log_to(settings.data_folder / "glance.log")

    controller = Controller(Store(settings.data_folder), settings.words, _now, reach, herdr)
    # Read now, so an error before the overlay first opens (a failed taskbar read, say) is shown
    # over the real lists and today's history, not empty ones
    controller.open()
    fetcher = Fetcher(jobs)
    hud = HudController(controller, taskbar, fetcher.fetch, registry, settings.hud.labels, entries)
    shell = Shell(app, controller, hud, fetcher, settings.hud.fetch_minutes)
    shell.start()
    # Only now do errors go to the window: one during start-up (Ctrl+Space taken, say) must
    # reach the message box, not a hidden window.
    hook.show = shell.window.show_error
    # Ctrl+C in the terminal quits cleanly (freeing Ctrl+Space and the lock), rather than
    # surfacing as an error in whatever Python code Qt happens to be running.
    signal.signal(signal.SIGINT, lambda _signal, _frame: app.quit())
    # Python only notices a signal when it runs Python code, and an idle Qt loop runs none.
    # Waking twice a second lets Ctrl+C land straight away.
    wake = QTimer()
    wake.timeout.connect(lambda: None)
    wake.start(500)

    code = app.exec()
    lock.unlock()
    return code


def config_path(home: Path, argv: list[str]) -> Path:
    """`--config` if given, else config.local.toml if it exists, else config.toml."""
    parser = argparse.ArgumentParser(prog="glance", add_help=False, exit_on_error=False)
    parser.add_argument("--config", default="")
    known, unknown = parser.parse_known_args(argv)
    if unknown:
        raise ValueError(f"unknown arguments: {' '.join(unknown)}. Usage: glance [--config PATH]")
    chosen: str = known.config
    return Path(chosen) if chosen else default_config(home)


def _now() -> datetime:
    """Local time with its UTC offset. The only clock read the lists ever see."""
    return datetime.now(UTC).astimezone()
