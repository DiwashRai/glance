"""The HUD's choices picked from the menu, kept in the registry (`QSettings`) for next time."""

from __future__ import annotations

from PySide6.QtCore import QSettings


def kept(key: str) -> str:
    """As last picked, or "" if never."""
    return str(QSettings("glance", "glance").value(f"hud/{key}", ""))


def keep(key: str, value: str) -> None:
    QSettings("glance", "glance").setValue(f"hud/{key}", value)
