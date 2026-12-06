from app.core.model import Problem
from app.core.text import NOT_UTF8, decode


def test_utf8_is_decoded_with_or_without_a_bom() -> None:
    assert decode("café\n".encode()) == "café\n"
    assert decode("﻿café\n".encode()) == "café\n"
    assert decode(b"") == ""


def test_bytes_that_arent_utf8_refuse_the_text_at_their_line() -> None:
    assert decode(b"a\nb\ncaf\xe9\n\xff\n") == Problem(3, NOT_UTF8)
    assert decode(b"\xff") == Problem(1, NOT_UTF8)
