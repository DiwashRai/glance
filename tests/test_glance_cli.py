from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import glance_cli
from app.core.model import CommandWords
from app.core.skill import skill
from app.store import Store

NOW = datetime(2026, 10, 19, 9, 58, 40, tzinfo=timezone(timedelta(hours=1)))
TWO_ACTIVE = "# Active\n- a\n- b\n"
BUSY = """\
# Active
- fix the build *
  - [x] rerun CI
  - [>] trace
# Focus
- fix the vulnerabilities
- ship 2.0
# Parked
- review 1129
  waiting on: Sam
- tidy logs ~30m *
  left off: half done
- bump deps
  - [ ] pin
  - [ ] test
- old idea
# Quick
- merge 1129 ~3m
- reply to Sam
# Today 2026-10-19
- 09:00-09:30 standup
- 18:00-19:00 run !
"""
BUSY_SHOWN = """\
Active
  fix the build *
    [x] rerun CI
    [>] trace
Focus
  1  fix the vulnerabilities
  2  ship 2.0
Parked
  1  review 1129 · waiting on Sam
  2  tidy logs ~30m * · left off: half done
  3  bump deps · pin · 1/2
  4  old idea
Quick
  q1  merge 1129 ~3m
  q2  reply to Sam
Today
  1  09:00-09:30 standup
  2  18:00-19:00 run !
"""
YESTERDAY = "# Active\n- merge 1129 ~3m\n  home: quick\n# Today 2026-10-18\n- 09:00-09:30 standup\n"
YESTERDAY_SHOWN = (
    "Active\n  merge 1129 ~3m · from quick\n"
    "Focus\n  nothing\nParked\n  nothing\nQuick\n  nothing\nToday\n  nothing\n"
)


@pytest.fixture
def config(tmp_path: Path) -> Path:
    path = tmp_path / "config.toml"
    path.write_text('[glance]\ndata_folder = "data"\n', encoding="utf-8")
    (tmp_path / "data").mkdir()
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
    assert (data / "events.log").read_text(encoding="utf-8") == (
        "2026-10-19 09:58:40+01:00  added      fix the build · to the queue\n"
        "2026-10-19 09:58:40+01:00  added      reply to Sam\n"
        "2026-10-19 09:58:40+01:00  added      -1 on the RFC · to the queue\n"
        "2026-10-19 09:58:40+01:00  resumed    -1 on the RFC\n"
    )
    assert glance(config, "--skill") == 0
    assert capsys.readouterr().out == f"{skill(CommandWords())}\n"


@pytest.mark.parametrize(("tasks", "shown"), [(BUSY, BUSY_SHOWN), (YESTERDAY, YESTERDAY_SHOWN)])
def test_no_line_prints_the_lists_numbered_the_way_commands_count_them(
    config: Path, capsys: pytest.CaptureFixture[str], tasks: str, shown: str
) -> None:
    (config.parent / "data" / "tasks.md").write_text(tasks, encoding="utf-8")
    assert glance(config) == 0
    assert capsys.readouterr().out == shown


@pytest.mark.parametrize(
    ("tasks", "line", "why"),
    [
        ("", ("done q1",), "there's no q1 in quick"),
        ("", (" move deep work to 3pm",), "lines for chief aren't sent from the command line"),
        (TWO_ACTIVE, ("new c",), "tasks.md line 3: only one task can be active"),
        (TWO_ACTIVE, (), "tasks.md line 3: only one task can be active"),  # the lists'd be wrong
    ],
)
def test_cli_refuses_without_writing(
    config: Path, capsys: pytest.CaptureFixture[str], tasks: str, line: tuple[str, ...], why: str
) -> None:
    data = config.parent / "data"
    (data / "tasks.md").write_text(tasks, encoding="utf-8")
    assert glance(config, *line) == 1
    assert capsys.readouterr().err.startswith(why)
    assert (data / "tasks.md").read_text(encoding="utf-8") == tasks
    assert not (data / "events.log").exists()


def test_from_leaves_the_owner_a_message_never_a_task(
    config: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert glance(config, "--from", "chief", "notes are\n ready") == 0
    assert glance(config, "--from", "ci", "x" * 300) == 0
    assert capsys.readouterr().out == "left for the owner in glance\n" * 2
    assert glance(config, "--from", "chief", "x" * 301) == 1
    assert capsys.readouterr().err.startswith("a message is 300 characters at most")
    assert glance(config, "--from", "chief", " ") == 1
    assert capsys.readouterr().err == "a message needs some text\n"
    store = Store(config.parent / "data")
    assert [(name, store.message(name)) for name in store.inbox()] == [
        ("20261019-095840000000-chief.txt", "notes are ready"),  # one line
        ("20261019-095840000000-ci.txt", "x" * 300),
    ]
    assert not store.tasks_path.exists()


@pytest.mark.parametrize(
    "argv",
    [
        ["--config", "missing.toml", "quick x"],  # never the defaults: they'd be the real lists
        ["quick", "x", "--skill"],
        ["--from", "", "release notes are ready"],  # a script's empty name: never run as a line
    ],
)
def test_a_mistyped_command_runs_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, argv: list[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as exited:
        glance_cli.run(argv, lambda: NOW)
    assert exited.value.code == 2
