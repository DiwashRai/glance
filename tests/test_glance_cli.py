from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import glance_cli
from app.core import inbox
from app.core.model import CommandWords
from app.core.skill import skill
from app.store import Store

NOW = datetime(2026, 10, 19, 9, 58, 40, tzinfo=timezone(timedelta(hours=1)))


@pytest.fixture
def config(tmp_path: Path) -> Path:
    path = tmp_path / "config.toml"
    path.write_text('[glance]\ndata_folder = "data"\n', encoding="utf-8")
    return path


def glance(config: Path, *line: str) -> int:
    return glance_cli.run(["--config", str(config), *line], lambda: NOW)


def test_a_line_runs_as_if_typed_then_is_logged(
    config: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert glance(config, "fix", "the", "build") == 0  # the words, quoted or not
    assert glance_cli.run(["quick reply to Sam", "--config", str(config)], lambda: NOW) == 0
    assert glance(config, "--", "-1 on the RFC") == 0  # a line starting with -
    assert glance(config, "s", "2") == 0
    said = (
        "added fix the build to the queue as 1 · s 1 to start it\n"
        "added reply to Sam to quick\n"
        "added -1 on the RFC to the queue as 2 · s 2 to start it\n"
        "switched to -1 on the RFC\n"
    )
    assert capsys.readouterr().out == said
    data = config.parent / "data"
    assert (data / "tasks.md").read_text(encoding="utf-8").startswith("# Active\n- -1 on the RFC")
    assert (data / "events.log").read_text(encoding="utf-8").count("\n") == 4
    assert glance(config) == 0  # no line: the lists
    shown = capsys.readouterr().out
    assert shown.startswith("Active\n  -1 on the RFC\nFocus\n  nothing\n")
    assert "Parked\n  1  fix the build · queued\n" in shown
    assert "Quick\n  q1  reply to Sam\n" in shown
    assert glance(config, "--skill") == 0
    assert capsys.readouterr().out == f"{skill(CommandWords())}\n"


@pytest.mark.parametrize(
    ("line", "why"),
    [
        ("done q1", "there's no q1 in quick"),
        (" move deep work to 3pm", "lines for chief aren't sent from the command line"),
    ],
)
def test_a_refused_line_says_why_and_changes_nothing(
    config: Path, capsys: pytest.CaptureFixture[str], line: str, why: str
) -> None:
    assert glance(config, line) == 1
    assert capsys.readouterr().err == f"{why}\n"
    assert not (config.parent / "data" / "tasks.md").exists()


def test_from_leaves_the_owner_a_message_never_a_task(
    config: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert glance(config, "--from", "chief", "notes are\n ready") == 0
    assert capsys.readouterr().out == "left for the owner in glance\n"
    assert glance(config, "--from", "chief", "x" * 301) == 1
    assert capsys.readouterr().err.startswith("a message is 300 characters at most")
    assert glance(config, "--from", "chief", " ") == 1
    assert capsys.readouterr().err == "a message needs some text\n"
    data = config.parent / "data"
    (name,) = Store(data).inbox()
    message = inbox.message(name, Store(data).message(name))
    assert (message.sender, message.at, message.text) == ("chief", "09:58", "notes are ready")
    assert not (data / "tasks.md").exists()


@pytest.mark.parametrize(
    "argv",
    [
        ["--config", "missing.toml", "quick x"],  # never the defaults: they'd be the real lists
        ["quick", "x", "--skill"],
        ["-x"],
        ["--from", "", "release notes are ready"],  # a script's empty name: never run as a line
    ],
)
def test_a_mistyped_command_runs_nothing(argv: list[str]) -> None:
    with pytest.raises(SystemExit) as exited:
        glance_cli.run(argv, lambda: NOW)
    assert exited.value.code == 2


def test_a_file_it_cant_read_stops_everything(
    config: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = config.parent / "data"
    data.mkdir()
    (data / "tasks.md").write_text("# Active\n- a\n- b\n", encoding="utf-8")
    for line in ((), ("new c",)):  # the lists too: they'd be wrong
        assert glance(config, *line) == 1
        assert capsys.readouterr().err.startswith("tasks.md line 3: only one task can be active")
