"""The HUD, through its controller, with Windows and the counts file faked."""

from datetime import UTC, datetime
from pathlib import Path

import msgspec
import pytest

from app.controller import Controller, HudController
from app.core.counts import Count
from app.core.herdr import ViaHerdr
from app.core.hud import Dot, Hud, Icon, Label, NoCounts, Row, Shown, show_row
from app.core.model import CommandWords, Message
from app.core.taskbar import Found, Rect
from app.herdr import Herdr
from app.store import Store

NOW = datetime(2026, 10, 17, 9, 58, 40, tzinfo=UTC)
SCREEN = Rect(0, 0, 1920, 1080)
SHOWING = (Found(Rect(0, 1032, 1920, 1080), SCREEN, topmost=True, tray_left=1700),)
HIDDEN = (Found(Rect(0, 1032, 1920, 1080), SCREEN, topmost=False, tray_left=1700),)
DATA = b'{"f": [["mail", "mail", 18, 2]]}'


class Windows:
    """The taskbars, the counts file and the kept choices, with each read written down."""

    def __init__(
        self,
        kept: dict[str, str],
        found: tuple[Found, ...] = SHOWING,
        light: bool = True,
        data: tuple[bytes, ...] = (DATA,),
    ) -> None:
        self.choices = kept
        self.found = found
        self.light = light
        self.data = list(data)
        self.read: list[str] = []

    def find_taskbars(self) -> tuple[Found, ...]:
        self.read.append("taskbars")
        return self.found

    def light_taskbar(self) -> bool:
        self.read.append("theme")
        return self.light

    def counts(self) -> bytes:
        self.read.append("counts")
        return self.data.pop(0) if len(self.data) > 1 else self.data[0]  # the last one stays

    def kept(self, key: str) -> str:
        return self.choices.get(key, "")

    def keep(self, key: str, value: str) -> None:
        self.choices[key] = value


def hud(folder: Path, windows: Windows) -> HudController:
    overlay = Controller(Store(folder), CommandWords(), lambda: NOW, ViaHerdr(), Herdr(()))
    return HudController(overlay, windows, windows.counts, windows, "icons")


EVERY = ["taskbars", "theme", "counts"]
NO_THEME = ["taskbars", "counts"]


@pytest.mark.parametrize(
    ("kept", "found", "taskbar_light", "read", "light"),
    [
        ({}, HIDDEN, True, ["taskbars"], None),  # none showing: nothing else is read
        ({"look": "native", "theme": "dark"}, SHOWING, True, EVERY, True),  # matches the taskbar
        ({"theme": "system"}, SHOWING, True, EVERY, True),
        ({"theme": "light"}, SHOWING, False, NO_THEME, True),  # picked: no read
        ({"theme": "dark"}, SHOWING, True, NO_THEME, False),
    ],
)
def test_a_tick_reads_only_what_it_needs(
    tmp_path: Path,
    kept: dict[str, str],
    found: tuple[Found, ...],
    taskbar_light: bool,
    read: list[str],
    light: bool | None,
) -> None:
    windows = Windows(kept, found, taskbar_light)
    glance = hud(tmp_path, windows)
    glance.load()
    row = glance.tick().row
    assert (windows.read, row and row.light) == (read, light)


def test_the_menu_ticks_what_is_in_use_and_a_pick_is_kept_then_drawn(tmp_path: Path) -> None:
    windows = Windows({"theme": "light", "look": "gone"})  # an old kept value falls back
    glance = hud(tmp_path, windows)
    ticked = {
        (choice.key, option.value)
        for choice in glance.load()
        for option in choice.options
        if option.ticked
    }
    assert ticked == {("theme", "light"), ("look", "box")}
    row = glance.tick().row
    assert row and row.light
    row = glance.picked("theme", "dark").row
    assert windows.choices["theme"] == "dark" and row and not row.light


def test_a_bad_counts_file_is_reported_once(tmp_path: Path) -> None:
    glance = hud(tmp_path, Windows({}, data=(DATA, b"not json", b"not json")))
    glance.tick()
    with pytest.raises(msgspec.DecodeError):
        glance.tick()
    row = glance.tick().row
    assert row and row.items == (NoCounts("no counts yet"),)


def message(sender: str) -> Message:
    return Message(sender, "12:41", "hi", f"{sender}.txt")


def test_the_row_is_the_dot_then_each_count_or_a_tick_when_there_is_nothing() -> None:
    counts = (
        Count("mail", "mail", 18, 2),
        Count("jira", "J", -1, 0),
        Count("todo", "todo", 0, 3),
        Count("prs", "P", 2, 0),
    )
    several = (message("chief"), message("ops"), message("ci"))
    assert show_row(Hud(counts=counts), False, several).items == (
        Dot("a message from chief, and 2 more · open glance to read"),
        Shown(Icon("mail"), "18", True, "high", "mail: 18"),
        Shown(Icon("J"), "!", True, "very high", "jira: failed"),
        Shown(Icon("todo"), "", False, "very high", "todo: none"),
        Shown(Icon("P"), "2", True, "calm", "prs: 2"),
    )
    assert show_row(Hud(labels="text", counts=counts[:1]), True, (message("chief"),)).items == (
        Dot("a message from chief · open glance to read"),
        Shown(Label("mail"), "18", True, "high", "mail: 18"),
    )
    assert show_row(Hud(look="native"), False, ()) == Row(False, True, (NoCounts("no counts yet"),))
