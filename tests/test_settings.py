"""The settings, read from the config file and the environment."""

from pathlib import Path

import msgspec
import pytest

from app.config import load_settings, read_config
from app.core.commands import Park, Typed, parse_command
from app.core.model import CommandWords, HudSettings, LeftOff
from app.core.prompt import key_hints
from app.core.settings import Settings

CONFIG = """\
[[entries]]
provider = "x"
label = "mail"
icon = "mail"
thresholds = { low = 1, medium = 5, high = 10 }

[glance]
data_folder = "data"

[glance.commands]
park = ["Later"]
star = ["Highlight"]

[glance.hud]
labels = "text"
fetch_minutes = 10
"""
ENTRY = (
    '[[entries]]\nprovider = "x"\nlabel = "m"\nicon = ""\nthresholds = {low=1,medium=2,high=3}\n'
)


def test_load_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    assert load_settings(tmp_path / "missing.toml") == Settings(
        tmp_path / "local" / "glance",
        CommandWords(),
        HudSettings(),
    )

    monkeypatch.delenv("LOCALAPPDATA")  # a data folder that's given needs none
    path = tmp_path / "config.toml"
    path.write_text(CONFIG, encoding="utf-8-sig")  # as Notepad saves it
    words = CommandWords(park=("later",), star=("highlight",))
    assert load_settings(path) == Settings(
        tmp_path / "data", words, HudSettings(labels="text", fetch_minutes=10)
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
        ('[updater]\noutput_path = "data/status.json"\n', "updater"),
        ("[glance.hud]\nfetch_minutes = 0\n", "$.glance.hud.fetch_minutes"),
        (ENTRY + 'colour = "red"\n', "colour"),
    ],
)
def test_bad_values_name_the_problem(tmp_path: Path, text: str, error: str) -> None:
    path = tmp_path / "config.toml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(msgspec.ValidationError) as raised:
        read_config(path)
    assert error in str(raised.value)
