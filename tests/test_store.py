from pathlib import Path

from app.core.stamp import NO_FILE
from app.store import Store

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


def test_messages_are_listed_by_name_read_and_once_all_are_cleared_nothing_is_left(
    tmp_path: Path,
) -> None:
    store = Store(tmp_path)
    assert store.inbox() == ()
    assert store.inbox_path.is_dir()  # so the app can watch it
    store.tell("b.txt", "Sam's birthday")
    store.tell("a.txt", "release notes are ready")
    assert store.inbox() == ("a.txt", "b.txt")
    assert store.message("a.txt") == "release notes are ready"
    for name in ("a.txt", "b.txt", "gone.txt"):
        store.clear(name)
    assert store.inbox() == ()
    assert list(tmp_path.iterdir()) == [store.inbox_path]  # no temp files either


def test_lines_are_appended_to_the_log_and_read_back(tmp_path: Path) -> None:
    store = Store(tmp_path)
    assert store.history() == b""
    store.append([])
    assert not store.events_path.exists()  # nothing to write opens nothing
    store.append(["one", "two"])
    store.append(["three · x"])
    assert store.history() == "one\ntwo\nthree · x\n".encode()
