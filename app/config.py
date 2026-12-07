"""Reads the config file and the environment. What the settings mean is `app.core.settings`'s."""

from __future__ import annotations

import os
import tomllib
from collections.abc import Mapping
from pathlib import Path

import msgspec

from app.core.collector import NonEmpty, Thresholds
from app.core.settings import Glance, Settings, data_folder, default_data_folder, settings

type Table = Mapping[str, object]  # a TOML table, before the provider it's for checks it


class EntryTable(msgspec.Struct, frozen=True, forbid_unknown_fields=True):
    provider: NonEmpty  # a name under [providers]
    label: NonEmpty
    icon: str
    thresholds: Thresholds
    requests: tuple[Table, ...] = ()  # what to ask the provider, each checked by it


class ConfigFile(msgspec.Struct, frozen=True, forbid_unknown_fields=True):
    glance: Glance = msgspec.field(default_factory=Glance)
    providers: dict[str, Table] = {}
    entries: tuple[EntryTable, ...] = ()


def default_config(home: Path) -> Path:
    """config.local.toml in `home` if it exists, else config.toml."""
    local = home / "config.local.toml"
    return local if local.exists() else home / "config.toml"


def read_config(path: Path) -> ConfigFile:
    """The config file, checked. A missing file means all defaults.

    Raises:
        tomllib.TOMLDecodeError: the text isn't TOML.
        msgspec.ValidationError: a table, a key or a value is wrong, named.
    """
    text = path.read_text(encoding="utf-8-sig") if path.exists() else ""
    return msgspec.convert(tomllib.loads(text), ConfigFile)


def load_settings(path: Path) -> Settings:
    return settings_from(read_config(path), path)


def settings_from(file: ConfigFile, path: Path) -> Settings:
    written = file.glance.data_folder
    if written:
        folder = data_folder(Path(written).expanduser(), path.parent)
    else:  # read only here, so a missing variable matters only when it's needed
        folder = default_data_folder(Path(os.environ["LOCALAPPDATA"]))
    return settings(file.glance, folder)
