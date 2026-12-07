from pathlib import Path

import msgspec
import pytest

from app import counts
from app.core.counts import Count, decode


def test_reads_all_of_the_file_or_nothing_if_there_is_none(tmp_path: Path) -> None:
    path = tmp_path / "status.json"
    assert counts.read(path) == b""
    path.write_bytes(b'{"f": []}')
    assert counts.read(path) == b'{"f": []}'


def test_decodes_the_collectors_rows() -> None:
    data = b'{"f": [["mail", "M", 18, 2], ["jira", "J", -1, 3]]}'
    assert decode(data) == (Count("mail", "M", 18, 2), Count("jira", "J", -1, 3))
    assert decode(b"") == ()  # no file, or an empty one


@pytest.mark.parametrize(
    "bad",
    [
        b'{"f": [["mail", "M", "lots", 2]]}',
        b'{"f": [["mail", "M", -2, 2]]}',
        b'{"f": [["mail", "M", 1, 4]]}',
        b"{}",
    ],
)
def test_a_bad_file_is_refused(bad: bytes) -> None:
    with pytest.raises(msgspec.ValidationError):
        decode(bad)
