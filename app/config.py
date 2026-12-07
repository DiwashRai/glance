"""Reads the config file and the environment. What the settings mean is `app.core.settings`'s."""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Annotated

import msgspec

from app.core.settings import Settings, data_folder, default_data_folder, parse, settings

NonEmpty = Annotated[str, msgspec.Meta(min_length=1)]
type Table = Mapping[str, object]  # a TOML table, before the provider it's for checks it
type CountsRow = tuple[str, str, int, int]  # label, icon, count, level


def default_config(home: Path) -> Path:
    """config.local.toml in `home` if it exists, else config.toml. The collector uses the same
    rule, so both read the same settings."""
    local = home / "config.local.toml"
    return local if local.exists() else home / "config.toml"


def load_settings(path: Path) -> Settings:
    """A missing file means all defaults."""
    text = path.read_text(encoding="utf-8-sig") if path.exists() else ""
    file = parse(text)
    written = file.glance.data_folder
    if written:
        folder = data_folder(Path(written).expanduser(), path.parent)
    else:  # read only here, so a missing variable matters only when it's needed
        folder = default_data_folder(Path(os.environ["LOCALAPPDATA"]))
    return settings(file, path.parent, folder)
