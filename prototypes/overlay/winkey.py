"""One shortcut that works whatever has the focus, asked of Windows. Nothing here runs elsewhere.

Ctrl+Space may belong to the glance that's already running, and Windows gives a shortcut to one
program only. Then the next free one on the list is used. It never listens to other keys.
"""

from __future__ import annotations

import ctypes
import sys
from collections.abc import Callable
from ctypes import wintypes

from PySide6.QtCore import QAbstractNativeEventFilter, QByteArray, QTimer

ALT, CTRL, SHIFT, NO_REPEAT = 0x1, 0x2, 0x4, 0x4000
SPACE, CONTROL = 0x20, 0x11  # virtual key codes
WM_HOTKEY = 0x0312
NUMBER = 0x6C62  # this program's shortcut, by a number of our own
WATCH_MS = 20
CHOICES = (
    ("Ctrl+Space", CTRL),
    ("Ctrl+Alt+Space", CTRL | ALT),
    ("Ctrl+Shift+Space", CTRL | SHIFT),
)


class WinKey(QAbstractNativeEventFilter):
    """Calls `pressed` at each press, and `released` once Ctrl has been let go."""

    def __init__(self, pressed: Callable[[], None], released: Callable[[], None]) -> None:
        super().__init__()
        self.pressed, self.released = pressed, released
        self.watch = QTimer(interval=WATCH_MS)
        self.watch.timeout.connect(self.look)

    def claim(self) -> str:
        """The shortcut it got, or nothing if none was free or this isn't Windows."""
        if sys.platform != "win32":
            return ""
        claim = ctypes.windll.user32.RegisterHotKey
        return next(
            (name for name, held in CHOICES if claim(None, NUMBER, held | NO_REPEAT, SPACE)), ""
        )

    def give_back(self) -> None:
        if sys.platform == "win32":
            ctypes.windll.user32.UnregisterHotKey(None, NUMBER)

    def look(self) -> None:
        """Is Ctrl still down? Only asked between a press and its release."""
        if not ctypes.windll.user32.GetAsyncKeyState(CONTROL) & 0x8000:
            self.watch.stop()
            self.released()

    def nativeEventFilter(
        self, event_type: QByteArray | bytes | bytearray | memoryview, message: int, /
    ) -> object:
        if QByteArray(event_type).data() != b"windows_generic_MSG":
            return False, 0
        found = wintypes.MSG.from_address(int(message))
        if found.message != WM_HOTKEY or found.wParam != NUMBER:
            return False, 0
        self.pressed()
        self.watch.start()
        return True, 0
