"""Reading the config file and the environment. What the settings mean: test_settings.py."""

from pathlib import Path

import msgspec
import pytest

from app.config import load_settings
from app.core.model import CommandWords


def test_a_missing_file_uses_the_defaults(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    settings = load_settings(tmp_path / "missing.toml")
    assert settings.data_folder == tmp_path / "local" / "glance"
    assert settings.words == CommandWords()
    assert settings.counts_file == tmp_path / "data" / "status.local.json"


def test_a_data_folder_given_needs_no_local_app_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("LOCALAPPDATA")
    path = tmp_path / "config.toml"
    path.write_text('﻿[glance]\ndata_folder = "data"\n', encoding="utf-8")
    assert load_settings(path).data_folder == tmp_path / "data"
    path.write_text("[glance]\ndata_dir = 'x'\n", encoding="utf-8")
    with pytest.raises(msgspec.ValidationError, match="data_dir"):
        load_settings(path)
