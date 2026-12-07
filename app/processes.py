"""Runs other programs: the providers call `gh` and PowerShell this way."""

import subprocess
from collections.abc import Sequence

from app.core.providers import PROCESS_TIMEOUT


def run_no_window(command: Sequence[str]) -> subprocess.CompletedProcess[str]:
    """Runs a command without flashing up a console window: glance has none.

    Raises:
        subprocess.TimeoutExpired: it ran longer than `PROCESS_TIMEOUT`.
    """
    startupinfo = subprocess.STARTUPINFO()
    startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startupinfo.wShowWindow = subprocess.SW_HIDE
    return subprocess.run(
        command,
        capture_output=True,
        text=True,
        check=False,
        creationflags=subprocess.CREATE_NO_WINDOW,
        startupinfo=startupinfo,
        stdin=subprocess.DEVNULL,
        timeout=PROCESS_TIMEOUT,
    )
