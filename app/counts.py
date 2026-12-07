"""Turns the config's entries into the jobs that ask their providers. These lookups are the
config's edge check: a mistake stops start-up, named."""

from __future__ import annotations

import msgspec

from app.config import ConfigFile, EntryTable
from app.core.collector import Entry, Job, Kind, asked
from app.providers import PARSERS


def jobs(file: ConfigFile) -> tuple[tuple[Entry, ...], tuple[Job, ...]]:
    """Each entry and the job that asks its provider, in config order.

    Raises:
        ValueError: an entry asks nothing, or its provider or the provider's kind isn't known.
        msgspec.ValidationError: a provider's table or a request is wrong, the key named.
    """
    entries = tuple(Entry(row.label, row.icon, row.thresholds) for row in file.entries)
    return entries, tuple(_job(file, row) for row in file.entries)


def _job(file: ConfigFile, row: EntryTable) -> Job:
    requests = asked(row.label, row.requests)
    using = f"'{row.label}' uses provider '{row.provider}'"
    if row.provider not in file.providers:
        raise ValueError(f"{using}, which isn't under [providers]")
    table = file.providers[row.provider]
    kind = msgspec.convert(table, Kind).kind
    if kind not in PARSERS:
        raise ValueError(f"{using} of kind '{kind}', which glance doesn't know")
    return PARSERS[kind](table, requests)
