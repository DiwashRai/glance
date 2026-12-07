from pathlib import Path

import msgspec
import pytest

from app.core.model import CommandWords, HudSettings
from app.core.settings import data_folder, default_data_folder, parse, settings

CONFIG = Path("C:/glance")
DATA = Path("D:/data")


def test_empty_text_is_all_defaults() -> None:
    file = parse("")
    assert file.glance.data_folder == ""
    read = settings(file, CONFIG, DATA)
    assert (read.data_folder, read.words, read.hud) == (DATA, CommandWords(), HudSettings())
    assert read.counts_file == CONFIG / "data" / "status.local.json"


def test_reads_glance_and_leaves_the_collectors_tables_alone() -> None:
    text = """\
[updater]
output_path = "data/status.json"

[[entries]]
provider = "x"

[glance]
data_folder = "data"

[glance.commands]
park = ["Park", "Later"]
star = ["Highlight"]

[glance.hud]
labels = "text"
"""
    file = parse(text)
    assert file.glance.data_folder == "data"
    read = settings(file, CONFIG, DATA)
    assert read.counts_file == CONFIG / "data" / "status.json"
    assert read.hud == HudSettings(labels="text")
    assert read.words.park == ("park", "later")
    assert read.words.new == CommandWords().new
    assert read.words.star == ("highlight",)
    assert read.words.unstar == CommandWords().unstar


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


def test_a_data_folder_is_relative_to_the_config_file_unless_absolute() -> None:
    assert data_folder(Path("data"), CONFIG) == CONFIG / "data"
    assert data_folder(DATA, CONFIG) == DATA


def test_no_data_folder_is_glance_under_local_app_data() -> None:
    local = Path("C:/Users/me/AppData/Local")
    assert default_data_folder(local) == local / "glance"
