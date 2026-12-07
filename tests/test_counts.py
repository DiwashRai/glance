import msgspec
import pytest

from app.core.counts import Count, decode, encode


def test_the_rows_are_written_a_row_to_a_line_and_read_back() -> None:
    rows = (Count("email/inbox", "✉", 13, 2), Count("tasks/today", "todo", -1, 3))
    text = encode(rows)
    assert text == (
        '{\n  "f": [\n    ["email/inbox", "✉", 13, 2],\n    ["tasks/today", "todo", -1, 3]\n'
        "  ]\n}\n"
    )
    assert decode(text.encode()) == rows
    assert encode(()) == '{\n  "f": [\n  ]\n}\n'
    assert decode(encode(()).encode()) == ()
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
