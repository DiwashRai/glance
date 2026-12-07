"""Glance's settings, from the `[glance]` table of the TOML config file. config.toml lists every
key, commented out, with its default. `app.config` reads the file and the environment.

Every key has a default, and an empty table means all defaults. msgspec does the checking: any bad
or unknown value under `[glance]` raises `msgspec.ValidationError` naming the key.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Literal

import msgspec

from app.core.model import CommandWords, HudSettings

DEFAULT_WORDS = CommandWords()
Word = Annotated[str, msgspec.Meta(pattern=r"^\S+\Z")]
Words = Annotated[tuple[Word, ...], msgspec.Meta(min_length=1)]


class _Commands(msgspec.Struct, frozen=True, forbid_unknown_fields=True):
    new: Words = DEFAULT_WORDS.new
    park: Words = DEFAULT_WORDS.park
    wait: Words = DEFAULT_WORDS.wait
    switch: Words = DEFAULT_WORDS.switch
    done: Words = DEFAULT_WORDS.done
    focus: Words = DEFAULT_WORDS.focus
    unfocus: Words = DEFAULT_WORDS.unfocus
    quick: Words = DEFAULT_WORDS.quick
    step: Words = DEFAULT_WORDS.step
    skip: Words = DEFAULT_WORDS.skip
    finish: Words = DEFAULT_WORDS.finish
    unblock: Words = DEFAULT_WORDS.unblock
    remove: Words = DEFAULT_WORDS.remove
    star: Words = DEFAULT_WORDS.star
    unstar: Words = DEFAULT_WORDS.unstar

    def groups(self) -> dict[str, tuple[str, ...]]:
        """Each command's words, lower-cased."""
        named: dict[str, tuple[str, ...]] = msgspec.structs.asdict(self)
        return {command: tuple(word.lower() for word in words) for command, words in named.items()}

    def __post_init__(self) -> None:
        """msgspec reports a ValueError raised here as a ValidationError, like any other."""
        owner: dict[str, str] = {}
        for command, words in self.groups().items():
            for word in words:
                first = owner.setdefault(word, command)
                if first != command:
                    raise ValueError(f"'{word}' is used by both {first} and {command}")


class _Hud(msgspec.Struct, frozen=True, forbid_unknown_fields=True):
    labels: Literal["icons", "text"] = "icons"
    fetch_minutes: Annotated[int, msgspec.Meta(ge=1)] = 5


class Glance(msgspec.Struct, frozen=True, forbid_unknown_fields=True):
    data_folder: str = ""  # as written: empty for the default
    commands: _Commands = msgspec.field(default_factory=_Commands)
    hud: _Hud = msgspec.field(default_factory=_Hud)


@dataclass(frozen=True)
class Settings:
    data_folder: Path
    words: CommandWords
    hud: HudSettings


def settings(glance: Glance, data_folder: Path) -> Settings:
    """`data_folder` is where the data goes, already resolved (`data_folder()`)."""
    return Settings(
        data_folder=data_folder,
        words=CommandWords(**glance.commands.groups()),
        hud=HudSettings(**msgspec.structs.asdict(glance.hud)),
    )


def data_folder(written: Path, config_folder: Path) -> Path:
    """A `data_folder` given in the file, with ~ expanded: a relative one is relative to the config
    file."""
    return written if written.is_absolute() else config_folder / written


def default_data_folder(local_app_data: Path) -> Path:
    """Where the data goes when `data_folder` is empty: under %LOCALAPPDATA%."""
    return local_app_data / "glance"
