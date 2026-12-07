"""The HUD on the taskbar: what it holds, what a tick reads, and what it shows.

A tick finds the taskbars first. Only if one is showing does it read on: the taskbar's theme, if
the look follows it, then the counts file, then the inbox. Each read is a command, answered by an
event that carries what the tick has read so far, and the tick ends in `Draw`. The counts are
decoded again only when the file's bytes change: the bytes, not the modified time, since two
writes in quick succession can share a time, and the file is tiny.

The theme and look are picked from the menu and kept for next time.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Literal

import msgspec

from app.core.counts import Count, decode
from app.core.model import Message
from app.core.taskbar import Found, Taskbar, taskbars

type Key = Literal["theme", "look"]


@dataclass(frozen=True)
class Option:
    value: str
    name: str
    ticked: bool = False  # the one in use


@dataclass(frozen=True)
class Choice:
    """One of the HUD's choices in the menu: its title, then its options, the default first."""

    key: Key
    title: str
    options: tuple[Option, ...]


CHOICES = (
    # The box's theme: the tray-native look always matches the taskbar
    Choice(
        "theme",
        "HUD theme",
        (Option("system", "System default"), Option("light", "Light"), Option("dark", "Dark")),
    ),
    Choice("look", "HUD look", (Option("box", "Box"), Option("native", "Tray-native"))),
)


@dataclass(frozen=True)
class Hud:
    labels: Literal["icons", "text"] = "icons"
    theme: str = "system"  # an option of CHOICES' "theme"
    look: str = "box"  # one of "look"'s
    seen: bytes = b""  # the counts file's bytes when last decoded
    counts: tuple[Count, ...] = ()  # decoded from them


@dataclass(frozen=True)
class Tick:
    """What a tick has read so far."""

    taskbars: tuple[Taskbar, ...]
    light: bool = False


# Inputs


@dataclass(frozen=True)
class Loaded:
    """The choices kept from last time, as read: "" if never picked."""

    theme: str
    look: str


@dataclass(frozen=True)
class Picked:
    key: Key
    value: str


@dataclass(frozen=True)
class Ticked:
    pass


# Answers


@dataclass(frozen=True)
class TaskbarsFound:
    found: tuple[Found, ...]


@dataclass(frozen=True)
class ThemeRead:
    tick: Tick
    light: bool  # the taskbar's own theme


@dataclass(frozen=True)
class CountsRead:
    tick: Tick
    data: bytes  # all of the counts file


@dataclass(frozen=True)
class InboxRead:
    tick: Tick
    inbox: tuple[Message, ...]


type Event = Loaded | Picked | Ticked | TaskbarsFound | ThemeRead | CountsRead | InboxRead


# Commands


@dataclass(frozen=True)
class FindTaskbars:
    """Answered by TaskbarsFound."""


@dataclass(frozen=True)
class ReadTheme:
    tick: Tick  # answered by ThemeRead


@dataclass(frozen=True)
class ReadCounts:
    tick: Tick  # answered by CountsRead


@dataclass(frozen=True)
class ReadInbox:
    tick: Tick  # answered by InboxRead


@dataclass(frozen=True)
class Keep:
    key: Key
    value: str


@dataclass(frozen=True)
class Fail:
    """The counts file can't be decoded: raise this, once the HUD that recorded it is kept."""

    error: msgspec.DecodeError


@dataclass(frozen=True)
class Draw:
    view: HudView


type Command = FindTaskbars | ReadTheme | ReadCounts | ReadInbox | Keep | Fail | Draw
type Stepped = tuple[Hud, tuple[Command, ...]]


def step(hud: Hud, event: Event) -> Stepped:
    match event:
        case Loaded(theme=theme, look=look):
            return replace(hud, theme=_chosen("theme", theme), look=_chosen("look", look)), ()
        case Picked(key=key, value=value):
            return _pick(hud, key, _chosen(key, value)), (Keep(key, value),)
        case Ticked():
            return hud, (FindTaskbars(),)
        case TaskbarsFound(found=found):
            return hud, (_found(hud, Tick(taskbars(found))),)
        case ThemeRead(tick=tick, light=light):
            return hud, (ReadCounts(replace(tick, light=light)),)
        case CountsRead(tick=tick, data=data):
            return _counts(hud, tick, data)
        case InboxRead(tick=tick, inbox=inbox):
            return hud, (Draw(HudView(tick.taskbars, show_row(hud, tick.light, inbox))),)


def _found(hud: Hud, tick: Tick) -> Command:
    """Drawn straight onto the taskbar, the native look always matches it: the theme picked is the
    box's."""
    if not any(taskbar.showing for taskbar in tick.taskbars):
        return Draw(HudView(tick.taskbars, None))
    if hud.look == "native" or hud.theme == "system":
        return ReadTheme(tick)
    return ReadCounts(replace(tick, light=hud.theme == "light"))


def _counts(hud: Hud, tick: Tick, data: bytes) -> Stepped:
    """Recorded before decoding: a bad file is reported once, not on every tick, and shows no
    counts rather than old ones that look current."""
    if data == hud.seen:
        return hud, (ReadInbox(tick),)
    emptied = replace(hud, seen=data, counts=())
    try:
        counts = decode(data)
    except msgspec.DecodeError as error:
        return emptied, (Fail(error),)
    return replace(emptied, counts=counts), (ReadInbox(tick),)


def _chosen(key: Key, value: str) -> str:
    """As picked, or the default: also for a registry edited by hand."""
    (options,) = (choice.options for choice in CHOICES if choice.key == key)
    return value if value in (option.value for option in options) else options[0].value


def _pick(hud: Hud, key: Key, value: str) -> Hud:
    match key:
        case "theme":
            return replace(hud, theme=value)
        case "look":
            return replace(hud, look=value)


def _in_use(hud: Hud, key: Key) -> str:
    match key:
        case "theme":
            return hud.theme
        case "look":
            return hud.look


# Views


def show_menu(hud: Hud) -> tuple[Choice, ...]:
    """The HUD's choices, the ones in use ticked."""
    return tuple(
        replace(
            choice,
            options=tuple(
                replace(option, ticked=option.value == _in_use(hud, choice.key))
                for option in choice.options
            ),
        )
        for choice in CHOICES
    )


type Level = Literal["calm", "high", "very high"]
LEVELS: tuple[Level, ...] = ("calm", "high", "very high")


@dataclass(frozen=True)
class Label:
    text: str


@dataclass(frozen=True)
class Icon:
    name: str  # drawn if `app.ui.icons.HUD` has it, else shown as text, such as a Nerd Font glyph


type Symbol = Label | Icon


@dataclass(frozen=True)
class Shown:
    """A count: its symbol, then its number, coloured by its level."""

    symbol: Symbol
    number: str
    numbered: bool  # whether the number shows: a count of 0 shows its symbol alone
    level: Level
    tip: str


@dataclass(frozen=True)
class Dot:
    """Messages for me are waiting: who from is in its tooltip."""

    tip: str


@dataclass(frozen=True)
class NoCounts:
    """A tick: glance is here, with nothing to count yet."""

    tip: str


type Item = Shown | Dot | NoCounts


@dataclass(frozen=True)
class Row:
    """What every bar shows."""

    light: bool
    native: bool  # the tray-native look, not the box
    items: tuple[Item, ...]  # never empty


@dataclass(frozen=True)
class HudView:
    """A bar for each taskbar, shown on those showing. No row when none is: nothing was read."""

    taskbars: tuple[Taskbar, ...]
    row: Row | None


def show_row(hud: Hud, light: bool, inbox: tuple[Message, ...]) -> Row:
    """With no messages and no counts (no collector yet), a tick says glance is here. While
    messages are waiting, the dot goes first."""
    native = hud.look == "native"
    if not inbox and not hud.counts:
        return Row(light, native, (NoCounts("no counts yet"),))
    dot = (_dot(inbox),) if inbox else ()
    return Row(light, native, (*dot, *(_shown(count, hud.labels) for count in hud.counts)))


def _dot(inbox: tuple[Message, ...]) -> Dot:
    sender, count = inbox[0].sender, len(inbox)
    more = f", and {count - 1} more" if count > 1 else ""
    return Dot(f"a message from {sender}{more} · open glance to read")


def _shown(count: Count, labels: Literal["icons", "text"]) -> Shown:
    """ "" for 0, so only the symbol shows, and "!" for a provider that failed (-1). The
    collector's top two levels get colour, and a failed count the most."""
    symbol = Label(count.label) if labels == "text" else Icon(count.icon)
    number = {0: "", -1: "!"}.get(count.value, str(count.value))
    level = LEVELS[2 if count.value < 0 else max(count.level - 1, 0)]
    said = {0: "none", -1: "failed"}.get(count.value, str(count.value))
    return Shown(symbol, number, count.value != 0, level, f"{count.label}: {said}")
