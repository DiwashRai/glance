"""Reading and writing glance's files: tasks.md (the lists), events.log (what happened) and the
inbox (messages for me).

The only module that touches the disk. It moves bytes and text in and out and decides nothing:
what they mean is core's job (`app.core.tasks_md`, `app.core.events_log`, `app.core.inbox`).
"""

from __future__ import annotations

import os
from collections.abc import Sequence
from pathlib import Path

from app.core.stamp import NO_FILE, Stamp

TASKS_FILE = "tasks.md"
EVENTS_FILE = "events.log"
INBOX_FOLDER = "inbox"  # a file for each message: app.core.inbox


class Store:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.tasks_path = folder / TASKS_FILE
        self.events_path = folder / EVENTS_FILE
        self.inbox_path = folder / INBOX_FOLDER

    def stamp(self) -> Stamp:
        if not self.tasks_path.exists():
            return NO_FILE
        info = self.tasks_path.stat()
        return Stamp(info.st_mtime_ns, info.st_size)

    def load(self) -> tuple[Stamp, bytes]:
        """tasks.md's stamp, then its bytes: none for no file. Creates the data folder."""
        self.folder.mkdir(parents=True, exist_ok=True)
        stamp = self.stamp()
        return stamp, b"" if stamp == NO_FILE else self.tasks_path.read_bytes()

    def save(self, text: str) -> Stamp:
        """Write tasks.md atomically: a temp file next to it, flushed to disk, then swapped in."""
        temp = self.folder / f"{TASKS_FILE}.tmp"
        with temp.open("w", encoding="utf-8", newline="\n") as file:
            file.write(text)
            file.flush()
            os.fsync(file.fileno())
        info = temp.stat()  # taken before the swap, so an edit right after it is still noticed
        os.replace(temp, self.tasks_path)
        return Stamp(info.st_mtime_ns, info.st_size)

    def append(self, lines: Sequence[str]) -> None:
        """Lines onto the end of events.log. None opens nothing."""
        if not lines:
            return
        with self.events_path.open("a", encoding="utf-8", newline="\n") as file:
            file.writelines(f"{line}\n" for line in lines)

    def history(self) -> bytes:
        """All of events.log: none for no file."""
        if not self.events_path.exists():
            return b""
        return self.events_path.read_bytes()

    def tell(self, name: str, text: str) -> None:
        """A message file, into the inbox: written beside it first, then moved in whole, so the
        app never reads half of one."""
        self.inbox_path.mkdir(parents=True, exist_ok=True)
        temp = self.folder / f"{name}.tmp"
        temp.write_text(text, encoding="utf-8")
        os.replace(temp, self.inbox_path / name)

    def inbox(self) -> tuple[str, ...]:
        """The names of the files in the inbox, sorted. Creates the folder, so the app can watch
        it."""
        self.inbox_path.mkdir(parents=True, exist_ok=True)
        return tuple(path.name for path in sorted(self.inbox_path.iterdir()))

    def message(self, name: str) -> str:
        """The text of one file in the inbox."""
        return (self.inbox_path / name).read_text(encoding="utf-8", errors="replace")

    def clear(self, name: str) -> None:
        """A file in the inbox is deleted, if it's still there."""
        (self.inbox_path / name).unlink(missing_ok=True)
