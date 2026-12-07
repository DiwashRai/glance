"""Reads the counts file the collector writes. What it says is `app.core.counts`'s."""

from __future__ import annotations

from pathlib import Path


def read(path: Path) -> bytes:
    """All of the file: none if there's no file."""
    return path.read_bytes() if path.exists() else b""
