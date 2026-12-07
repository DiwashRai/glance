"""The HUD, through its controller, with Windows and the providers faked."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.controller import Controller, HudController
from app.core.collector import Counted, Entry, Failed, Thresholds
from app.core.counts import Count
from app.core.herdr import ViaHerdr
from app.core.hud import (
    Dot,
    Hud,
    HudView,
    Icon,
    Item,
    Label,
    NoCounts,
    NotYet,
    Row,
    Shown,
    show_row,
)
from app.core.model import CommandWords, Message
from app.core.taskbar import Found, Rect
from app.herdr import Herdr
from app.store import Store

NOW = datetime(2026, 10, 17, 9, 58, 40, tzinfo=UTC)
SCREEN = Rect(0, 0, 1920, 1080)
SHOWING = (Found(Rect(0, 1032, 1920, 1080), SCREEN, topmost=True, tray_left=1700),)
HIDDEN = (Found(Rect(0, 1032, 1920, 1080), SCREEN, topmost=False, tray_left=1700),)
THRESHOLDS = Thresholds(low=5, medium=10, high=20)
ENTRIES = (Entry("mail", "mail", THRESHOLDS), Entry("jira", "J", THRESHOLDS))
MAIL = Shown(Icon("mail"), "18", True, "high", "mail: 18")
JIRA = Shown(Icon("J"), "2", True, "calm", "jira: 2")


class Windows:
    """The taskbars and the kept choices, with each read and each entry asked written down."""

    def __init__(
        self, kept: dict[str, str], found: tuple[Found, ...] = SHOWING, light: bool = True
    ) -> None:
        self.choices = kept
        self.found = found
        self.light = light
        self.read: list[str] = []
        self.asked: list[int] = []
        self.fail_next = False

    def find_taskbars(self) -> tuple[Found, ...]:
        if self.fail_next:
            self.fail_next = False
            raise OSError("no taskbars")
        self.read.append("taskbars")
        return self.found

    def light_taskbar(self) -> bool:
        self.read.append("theme")
        return self.light

    def kept(self, key: str) -> str:
        return self.choices.get(key, "")

    def keep(self, key: str, value: str) -> None:
        self.choices[key] = value


def hud(folder: Path, windows: Windows) -> HudController:
    overlay = Controller(Store(folder), CommandWords(), lambda: NOW, ViaHerdr(), Herdr(()))
    return HudController(overlay, windows, windows.asked.append, windows, "icons", ENTRIES)


EVERY = ["taskbars", "theme"]
NO_THEME = ["taskbars"]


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


def items(view: HudView) -> tuple[Item, ...]:
    assert view.row
    return view.row.items


def test_every_entry_is_asked_at_start_up_and_shows_once_it_answers(tmp_path: Path) -> None:
    windows = Windows({})
    glance = hud(tmp_path, windows)
    glance.start()
    assert windows.asked == [0, 1]
    assert items(glance.tick()) == (NoCounts("no counts yet"),)
    assert items(glance.fetched(1, Counted(2))) == (JIRA,)  # the second answers first
    assert items(glance.fetched(0, Counted(18))) == (MAIL, JIRA)  # in config order


def test_an_entry_still_being_asked_is_not_asked_again(tmp_path: Path) -> None:
    windows = Windows({})
    glance = hud(tmp_path, windows)
    glance.start()
    glance.fetched(1, Counted(2))
    glance.due()
    assert windows.asked == [0, 1, 1]
    glance.due()  # both are being asked now
    assert windows.asked == [0, 1, 1]


def test_a_failed_entry_shows_as_failed_and_its_reason_is_logged(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    glance = hud(tmp_path, Windows({}))
    glance.start()
    with caplog.at_level("WARNING", logger="glance.hud"):
        shown = items(glance.fetched(1, Failed("Jira: TimeoutError: ")))
    assert shown == (Shown(Icon("J"), "!", True, "very high", "jira: failed"),)
    assert [(log.name, log.getMessage()) for log in caplog.records] == [
        ("glance.hud", "jira failed: Jira: TimeoutError: ")
    ]


def test_a_count_is_kept_when_the_tick_after_it_fails(tmp_path: Path) -> None:
    windows = Windows({})
    glance = hud(tmp_path, windows)
    glance.start()
    windows.fail_next = True
    with pytest.raises(OSError, match="no taskbars"):
        glance.fetched(0, Counted(18))
    assert items(glance.tick()) == (MAIL,)
    glance.due()
    assert windows.asked == [0, 1, 0]  # and it can be asked again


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
    assert show_row(Hud(counts=(NotYet(), *counts)), False, several).items == (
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
    waiting = Hud(look="native", counts=(NotYet(),))
    assert show_row(waiting, False, ()) == Row(False, True, (NoCounts("no counts yet"),))
