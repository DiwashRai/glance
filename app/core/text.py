"""Turning the bytes of glance's files into text."""

from __future__ import annotations

from app.core.model import Problem

NOT_UTF8 = "this isn't UTF-8 text: save the file as UTF-8"


def decode(data: bytes) -> str | Problem:
    """UTF-8, with or without a BOM. Bytes that aren't UTF-8 decode to U+FFFD, so the first one
    refuses the text, with its line."""
    text = data.decode("utf-8-sig", errors="replace")
    if "�" not in text:
        return text
    return Problem(text[: text.index("�")].count("\n") + 1, NOT_UTF8)
