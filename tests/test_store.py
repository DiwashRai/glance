from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.core.stamp import NO_FILE
from app.store import Store

AT = datetime(2026, 10, 17, 9, 58, 40, tzinfo=timezone(timedelta(hours=1)))
TEXT = "# Active\n- Do ticket 1234\n"


def test_first_load_has_no_file_and_creates_the_folder(tmp_path: Path) -> None:
    store = Store(tmp_path / "new" / "glance")
    assert store.load() == (NO_FILE, b"")
    assert store.folder.is_dir()
    assert not store.tasks_path.exists()


def test_save_then_load(tmp_path: Path) -> None:
    store = Store(tmp_path)
    stamp = store.save(TEXT)
    assert store.load() == (stamp, TEXT.encode())
    assert not (tmp_path / "tasks.md.tmp").exists()
    assert b"\r\n" not in store.tasks_path.read_bytes()


def test_an_outside_edit_changes_the_stamp(tmp_path: Path) -> None:
    store = Store(tmp_path)
    stamp = store.save(TEXT)
    store.tasks_path.write_bytes(b"# Active\n- edited by hand\n")
    assert store.stamp() != stamp
    assert store.load()[1] == b"# Active\n- edited by hand\n"


def test_messages_wait_oldest_first_and_once_all_are_cleared_nothing_is_left(
    tmp_path: Path,
) -> None:
    store = Store(tmp_path)
    store.tell("chief", "release notes are ready", AT)
    store.tell("backup-script", "Sam's birthday", AT + timedelta(minutes=3))
    first, second = store.inbox()
    assert (first.sender, first.at, first.text) == ("chief", "09:58", "release notes are ready")
    assert (second.sender, second.at) == ("backup-script", "10:01")
    for message in (first, second):
        store.clear(message)
    assert store.inbox() == ()
    assert list(tmp_path.iterdir()) == [store.inbox_path]  # no temp files either
    assert not any(store.inbox_path.iterdir())


def test_lines_are_appended_to_the_log_and_read_back(tmp_path: Path) -> None:
    store = Store(tmp_path)
    assert store.history() == b""
    store.append([])
    assert not store.events_path.exists()  # nothing to write opens nothing
    store.append(["one", "two"])
    store.append(["three · x"])
    assert store.history() == "one\ntwo\nthree · x\n".encode()
