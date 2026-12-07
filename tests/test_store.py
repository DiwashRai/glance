from pathlib import Path

from app.core.stamp import NO_FILE
from app.store import Store

TEXT = "# Active\n- Do ticket 1234\n"


def test_tasks_md_is_saved_whole_and_an_outside_edit_changes_its_stamp(tmp_path: Path) -> None:
    store = Store(tmp_path / "new" / "glance")
    assert store.load() == (NO_FILE, b"")
    assert store.folder.is_dir()
    assert not store.tasks_path.exists()
    stamp = store.save(TEXT)
    assert store.load() == (stamp, TEXT.encode())
    assert list(store.folder.iterdir()) == [store.tasks_path]  # no temp file left
    assert b"\r\n" not in store.tasks_path.read_bytes()
    store.tasks_path.write_bytes(b"# Active\n- edited by hand\n")
    assert store.stamp() != stamp
    assert store.load()[1] == b"# Active\n- edited by hand\n"
