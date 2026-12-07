"""Unread mail in Outlook, from get_outlook_unread.ps1. Each request lists folders: a name (from
the store), or a number for one of Outlook's default folders (6 is the Inbox)."""

from collections.abc import Sequence
from functools import partial
from pathlib import Path
from typing import Annotated

import msgspec

from app.config import Table
from app.core.collector import Counted, Failed, Job, NonEmpty
from app.core.providers import outlook_numbers, outlook_unread
from app.processes import run_no_window
from app.providers.caught import CAUGHT, reason

_SCRIPT_PATH = Path(__file__).with_name("get_outlook_unread.ps1")
Unread = Annotated[int, msgspec.Meta(ge=0)]


class _Config(msgspec.Struct):
    outlook_store: NonEmpty  # its email address


class _Request(msgspec.Struct):
    folders: Annotated[tuple[NonEmpty, ...], msgspec.Meta(min_length=1)]


class _Failed(msgspec.Struct):
    error: str = ""  # the script's only key when it fails


def parse(provider: Table, requests: Sequence[Table]) -> Job:
    store = msgspec.convert(provider, _Config).outlook_store.lower()
    folders = [name for request in requests for name in msgspec.convert(request, _Request).folders]
    return partial(count, store, folders)


def count(store: str, folders: Sequence[str]) -> Counted | Failed:
    numbers = outlook_numbers(folders)
    try:
        counts = unread(store, tuple(sorted(set(numbers.values()))))
        if isinstance(counts, Failed):
            return counts
        total = outlook_unread(folders, store, numbers, counts)
    except CAUGHT as error:
        return Failed(reason("Outlook", error))
    except KeyError as error:  # a folder renamed, deleted or misspelt
        return Failed(f"Outlook: no answer for {error.args[0]!r}")
    else:
        return Counted(total)


def unread(store: str, numbered: tuple[str, ...]) -> dict[str, dict[str, Unread]] | Failed:
    """Unread counts by folder: the store's under its address, the numbered ones under "default"."""
    command = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass"]
    command += ["-File", str(_SCRIPT_PATH), "-Store", store]
    command += ["-DefaultFolderIds", ",".join(numbered)] if numbered else []
    completed = run_no_window(command)
    if completed.returncode != 0:
        message = completed.stderr.strip() or completed.stdout.strip()
        return Failed(f"Outlook: exit {completed.returncode}: {message}")
    failed = msgspec.json.decode(completed.stdout, type=_Failed).error
    if failed:
        return Failed(f"Outlook: {failed}")
    # the script gives -1 for a folder it can't open: refused here, so only this entry fails
    return msgspec.json.decode(completed.stdout, type=dict[str, dict[str, Unread]])
