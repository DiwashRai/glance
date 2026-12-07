import os
from codecs import BOM_UTF8
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import NoReturn

import pytest

from app.controller import Controller
from app.core.herdr import Answer, NoHerdr, Reach, Reply, ViaHerdr
from app.core.inbox import InboxCard, file_name
from app.core.model import CommandWords, Lists, ParkedTask, Queued, Task
from app.core.prompt import PromptView
from app.core.session import Outcome
from app.core.tasks_md import render
from app.core.timeline import Bar
from app.store import Store

NOW = datetime(2026, 10, 17, 9, 58, 40, tzinfo=timezone(timedelta(hours=1)))


class Agents:
    """herdr, as the controller sees it: who's running, and what each was sent."""

    def __init__(self, *running: str) -> None:
        self.up = set(running)
        self.asked = 0  # how many times it was asked who's running
        self.sent: list[tuple[str, str]] = []

    def check(self, name: str) -> Reply:
        self.asked += 1
        return self._reply(name)

    def send(self, name: str, line: str) -> Reply:
        if name in self.up:
            self.sent.append((name, line))
        return self._reply(name)

    def _reply(self, name: str) -> Reply:
        if name in self.up:
            return Answer(0, "", "")
        return Answer(1, "", '{"error": {"code": "agent_not_found", "message": "x"}}')


def controller(folder: Path, agents: Agents | None = None, via: Reach | None = None) -> Controller:
    return Controller(
        Store(folder), CommandWords(), lambda: NOW, via or ViaHerdr(), agents or Agents()
    )


def fail(*_: object) -> NoReturn:
    raise OSError("the disk is gone")


def test_a_command_is_saved_at_once_and_its_history_after_drawing(tmp_path: Path) -> None:
    Store(tmp_path).save(render(Lists(parked=(ParkedTask(Task("fix the build"), Queued()),))))
    glance = controller(tmp_path)
    glance.open()
    assert glance.typed("s 1") == PromptView("", "", "", ((0, 1),))
    view = glance.run("s 1")
    said = "switched to fix the build"
    assert view == Outcome(Lists(Task("fix the build"), ()), said, accepted=True)
    assert controller(tmp_path).open().lists == view.lists  # saved: a fresh start sees it
    assert not (tmp_path / "events.log").exists()  # history is written after drawing
    assert glance.day().bars == (Bar("fix the build", NOW, NOW, going=True),)  # already
    glance.write_history()
    history = (tmp_path / "events.log").read_text(encoding="utf-8")
    assert history == "2026-10-17 09:58:40+01:00  resumed    fix the build\n"
    glance.open()  # read back from events.log, not counted twice
    assert glance.day().bars == (Bar("fix the build", NOW, NOW, going=True),)


def test_a_rejection_changes_nothing_and_keeps_the_text(tmp_path: Path) -> None:
    glance = controller(tmp_path)
    glance.open()
    assert glance.run("done") == Outcome(Lists(), "nothing is active")
    assert not (tmp_path / "tasks.md").exists()


def test_spaces_first_send_the_line_to_an_agent_and_nothing_else(tmp_path: Path) -> None:
    agents = Agents("chief")
    glance = controller(tmp_path, agents)
    glance.open()
    assert glance.run(" done") == Outcome(Lists(), "sent to chief", accepted=True)
    assert glance.run("   ask backend for the API ").message == "sent to chief"
    glance.run(" /compact")  # a slash command is the agent's own: not marked
    assert agents.sent == [
        ("chief", "[via glance] done"),
        ("chief", "[via glance] ask backend for the API"),
        ("chief", "/compact"),
    ]
    assert glance.run("   ") == Outcome(Lists(), accepted=True)  # only spaces: nothing sent
    assert not (tmp_path / "tasks.md").exists()


def test_enter_on_an_empty_line_clears_the_top_message_and_so_does_answering_it(
    tmp_path: Path,
) -> None:
    store = Store(tmp_path)
    for minute, sender in enumerate(("backup-script", "chief", "chief")):
        store.tell(file_name(sender, NOW + timedelta(minutes=minute)), f"message {minute}")
    agents = Agents("chief")
    glance = controller(tmp_path, agents)
    glance.open()
    glance.run(" hi")  # the script's is on top: a line to the agent doesn't answer it
    texts = [message.text for message in glance.session.inbox]
    assert texts == ["message 0", "message 1", "message 2"]
    glance.run("")
    glance.run(" yes, post them")
    assert [store.message(name) for name in store.inbox()] == ["message 2"]  # gone from disk too
    agents.up.discard("chief")
    glance.run(" not sent")  # so not answered
    assert len(glance.session.inbox) == 1


def test_the_inbox_shows_message_files_oldest_first_and_opens_nothing_else(
    tmp_path: Path,
) -> None:
    store = Store(tmp_path)
    store.tell(file_name("chief", NOW + timedelta(minutes=3)), "second")
    store.tell(file_name("backup-script", NOW), "first")
    (store.inbox_path / "notes.txt").mkdir()  # a folder: opening it would fail
    (store.inbox_path / f"{file_name('chief', NOW)}.tmp").mkdir()
    glance = controller(tmp_path)
    glance.open()
    shown = [(message.sender, message.at, message.text) for message in glance.session.inbox]
    assert shown == [("backup-script", "09:58", "first"), ("chief", "10:01", "second")]
    store.tell(file_name("ci", NOW + timedelta(minutes=5)), "third")
    card = InboxCard("● FROM BACKUP-SCRIPT", "09:58", "1 of 3", "first", False)
    assert glance.inbox_changed() == card


def test_an_agent_that_isnt_running_is_shown_in_red_and_keeps_the_line(tmp_path: Path) -> None:
    agents = Agents()
    glance = controller(tmp_path, agents)
    glance.open()
    shown = glance.typed(" move deep work to 3pm")
    assert (shown.note, shown.note_tone) == ("chief isn't running", "error")
    glance.typed(" move deep work to 3pm!")
    assert agents.asked == 1  # herdr is asked once per open, not per key
    assert glance.run(" move deep work") == Outcome(Lists(), problem="chief isn't running")
    agents.up.add("chief")
    glance.open()  # started since: the next open asks again
    shown = glance.typed(" hi")
    assert (shown.note, shown.note_tone) == ("chief", "agent")
    without = controller(tmp_path, agents, NoHerdr())
    without.open()
    assert without.typed(" hi").note == "chief isn't running: herdr isn't installed"


def test_a_line_that_means_something_else_by_enter_isnt_run(tmp_path: Path) -> None:
    """At 08:59 `9` is 09:00, but at 09:01 it's 21:00: Enter mustn't cut a block the preview
    didn't mean, even when the note reads the same."""
    plan = f"# Today {NOW.date().isoformat()}\n- 09:00-10:00 deep\n- 21:00-22:00 deep\n"
    (tmp_path / "tasks.md").write_text(plan, encoding="utf-8")
    clock = [NOW.replace(hour=8, minute=59)]
    glance = Controller(Store(tmp_path), CommandWords(), lambda: clock[0], ViaHerdr(), Agents())
    glance.open()
    assert glance.typed("review 9 for 1h").note == "replaces deep"
    clock[0] = NOW.replace(hour=9, minute=1)
    view = glance.run("review 9 for 1h")
    assert view.message.startswith("it's 09:01 now, which changes what that does")
    assert glance.typed("review 9 for 1h").note == "replaces deep"
    assert glance.run("review 9 for 1h").message == "planned review 21:00-22:00 · replaces deep"
    clock[0] = NOW.replace(hour=23, minute=59)
    glance.typed("call 2pm for 1h")
    clock[0] += timedelta(minutes=2)  # tomorrow: a block then, not the one today it showed
    assert glance.run("call 2pm for 1h").message.startswith("it's 00:01 now")


def test_a_failed_save_leaves_memory_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    glance = controller(tmp_path)
    glance.open()
    monkeypatch.setattr(Store, "save", fail)
    with pytest.raises(OSError):
        glance.run("new lost")
    assert glance.session.lists == Lists()
    monkeypatch.undo()
    assert glance.run("new kept").message.startswith("added kept")  # no false "tasks.md changed"


@pytest.mark.parametrize(
    ("content", "problem"),
    [
        (b"# Active\n- edited by hand\n", ""),
        (b"# Active\n- a\n- b\n", "tasks.md line 3: only one task can be active"),
        (b"# Active\n- caf\xe9\n", "tasks.md line 2: this isn't UTF-8 text"),
    ],
)
def test_reload_before_running(tmp_path: Path, content: bytes, problem: str) -> None:
    """An edit made outside glance is read before a command runs, and the command isn't run on
    it unseen. A file that can't be read refuses commands, untouched, until it's fixed."""
    path = tmp_path / "tasks.md"
    glance = controller(tmp_path)
    glance.open()
    glance.run("new first")
    path.write_bytes(content)
    view = glance.run("done")
    if problem:
        assert view.problem.startswith(problem)
        assert glance.open().problem.startswith(problem)
        assert path.read_bytes() == content
        path.write_bytes(BOM_UTF8 + b"# Active\n- edited by hand\n")  # as Notepad saves it
        view = glance.run("done")
    assert view == Outcome(Lists(Task("edited by hand"), ()), "tasks.md changed, run it again")
    assert glance.run("done").message == "finished edited by hand"


def test_an_outside_edit_of_the_same_size_still_reloads(tmp_path: Path) -> None:
    path = tmp_path / "tasks.md"
    glance = controller(tmp_path)
    glance.open()
    glance.run("new first")
    saved = path.stat()
    path.write_bytes(path.read_bytes().replace(b"first", b"other"))
    os.utime(path, ns=(saved.st_atime_ns, saved.st_mtime_ns + 1_000_000_000))  # a second later
    assert glance.run("new x").message == "tasks.md changed, run it again"
    assert glance.session.lists == Lists(parked=(ParkedTask(Task("other"), Queued()),))


def test_a_failed_history_write_is_dropped_not_tried_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Tried again, a write that failed half-way would repeat lines."""
    glance = controller(tmp_path)
    glance.open()
    glance.run("new kept")
    monkeypatch.setattr(Store, "append", fail)
    with pytest.raises(OSError):
        glance.write_history()
    monkeypatch.undo()
    glance.write_history()
    assert not (tmp_path / "events.log").exists()


def test_a_redraw_reads_no_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """So the error hook can redraw while the files can't be read."""
    glance = controller(tmp_path)
    glance.run("new kept")
    for read in ("stamp", "load", "history", "inbox", "message"):
        monkeypatch.setattr(Store, read, fail)
    view = glance.redraw("new")
    assert (view.cards.queue.rows[0].title, view.message) == (
        "kept",
        "added kept to the queue as 1 · s 1 to start it",
    )
