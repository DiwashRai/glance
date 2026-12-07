"""What the error hook (`app.ui.errors`) shows for an error nothing else handled."""

from __future__ import annotations


def error_text(error: BaseException) -> str:
    """Its message, or its type's name when it has none, so the line is never blank."""
    return str(error) or type(error).__name__
