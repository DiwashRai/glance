"""The settings, read from the config file and the environment."""

from pathlib import Path

import msgspec
import pytest

from app.config import load_settings
from app.core.commands import Park, Typed, parse_command
from app.core.model import CommandWords, HudSettings, LeftOff
from app.core.prompt import key_hints
from app.core.settings import Settings, parse

CONFIG = """\
[updater]
output_path = "data/status.json"

[[entries]]
provider = "x"

[glance]
data_folder = "data"

[glance.commands]
park = ["Later"]
star = ["Highlight"]

[glance.hud]
labels = "text"
"""


def test_load_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    assert load_settings(tmp_path / "missing.toml") == Settings(
        tmp_path / "local" / "glance",
        CommandWords(),
        HudSettings(),
        tmp_path / "data" / "status.local.json",
    )

    monkeypatch.delenv("LOCALAPPDATA")  # a data folder that's given needs none
    path = tmp_path / "config.toml"
    path.write_text(f"﻿{CONFIG}", encoding="utf-8")  # as Notepad saves it
    words = CommandWords(park=("later",), star=("highlight",))
    assert load_settings(path) == Settings(
        tmp_path / "data", words, HudSettings(labels="text"), tmp_path / "data" / "status.json"
    )
    assert parse_command("later notes", words) == Park(LeftOff("notes"))
    assert parse_command("park notes", words) == Typed("park notes")  # no longer a command word
    assert key_hints(words) == "later · switch · done · wait · focus · quick"

    elsewhere = tmp_path / "elsewhere"
    path.write_text(f"[glance]\ndata_folder = '{elsewhere}'\n", encoding="utf-8")
    assert load_settings(path).data_folder == elsewhere


@pytest.mark.parametrize(
    ("text", "error"),
    [
        ('[glance.commands]\npark = "park"\n', "$.glance.commands.park"),
        ('[glance.hud]\nlabels = "emoji"\n', "$.glance.hud.labels"),
        ('[glance.commands]\npark = ["two words"]\n', "$.glance.commands.park"),
        ('[glance.commands]\nnew = ["x\\n"]\n', "$.glance.commands.new"),
        ("[glance]\ndata_dir = 'x'\n", "data_dir"),
        ('[glance.commands]\npark = ["park", "S"]\n', "'s' is used by both park and switch"),
    ],
)
def test_bad_values_name_the_problem(text: str, error: str) -> None:
    with pytest.raises(msgspec.ValidationError) as raised:
        parse(text)
    assert error in str(raised.value)
