"""The HUD on the taskbar: what it holds, what a tick reads, and what it shows.

A tick finds the taskbars first. Only if one is showing does it read on: the taskbar's theme, if
the look follows it, then the inbox. Each read is a command, answered by an event that carries
what the tick has read so far, and the tick ends in `Draw`.

The counts come from the entries' providers. `Started` asks every entry, and `Due` asks again
every `fetch_minutes`, skipping an entry still being asked. Each answer comes back as `Fetched`
and fills its entry's slot. An entry is drawn once it has answered.

The theme and look are picked from the menu and kept for next time.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Literal

from app.core.collector import Counted, Entry, Failed, count_of
from app.core.counts import Count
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
class NotYet:
    """An entry with no answer yet, so it isn't drawn."""


@dataclass(frozen=True)
class Hud:
    labels: Literal["icons", "text"] = "icons"
    theme: str = "system"  # an option of CHOICES' "theme"
    look: str = "box"  # one of "look"'s
    entries: tuple[Entry, ...] = ()  # in config order
    counts: tuple[Count | NotYet, ...] = ()  # a slot for each entry
    fetching: frozenset[int] = frozenset()  # the entries being asked now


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


@dataclass(frozen=True)
class Started:
    entries: tuple[Entry, ...]


@dataclass(frozen=True)
class Due:
    """`fetch_minutes` have passed."""


@dataclass(frozen=True)
class Fetched:
    index: int  # of the entry
    result: Counted | Failed


# Answers


@dataclass(frozen=True)
class TaskbarsFound:
    found: tuple[Found, ...]


@dataclass(frozen=True)
class ThemeRead:
    tick: Tick
    light: bool  # the taskbar's own theme


@dataclass(frozen=True)
class InboxRead:
    tick: Tick
    inbox: tuple[Message, ...]


type Event = (
    Loaded | Picked | Ticked | Started | Due | Fetched | TaskbarsFound | ThemeRead | InboxRead
)


# Commands


@dataclass(frozen=True)
class FindTaskbars:
    """Answered by TaskbarsFound."""


@dataclass(frozen=True)
class ReadTheme:
    tick: Tick  # answered by ThemeRead


@dataclass(frozen=True)
class Fetch:
    index: int  # answered by Fetched, later


@dataclass(frozen=True)
class ReadInbox:
    tick: Tick  # answered by InboxRead


@dataclass(frozen=True)
class Keep:
    key: Key
    value: str


@dataclass(frozen=True)
class LogFailure:
    label: str
    reason: str


@dataclass(frozen=True)
class Draw:
    view: HudView


type Command = FindTaskbars | ReadTheme | ReadInbox | Fetch | LogFailure | Keep | Draw
type Stepped = tuple[Hud, tuple[Command, ...]]


def step(hud: Hud, event: Event) -> Stepped:
    match event:
        case Loaded(theme=theme, look=look):
            return replace(hud, theme=_chosen("theme", theme), look=_chosen("look", look)), ()
        case Picked(key=key, value=value):
            return _pick(hud, key, _chosen(key, value)), (Keep(key, value),)
        case Ticked():
            return hud, (FindTaskbars(),)
        case Started(entries=entries):
            asked = range(len(entries))
            started = replace(
                hud, entries=entries, counts=(NotYet(),) * len(entries), fetching=frozenset(asked)
            )
            return started, tuple(Fetch(index) for index in asked)
        case Due():
            due = [index for index in range(len(hud.entries)) if index not in hud.fetching]
            return replace(hud, fetching=hud.fetching | set(due)), tuple(map(Fetch, due))
        case Fetched(index=index, result=result):
            return _fetched(hud, index, result)
        case TaskbarsFound(found=found):
            return hud, (_found(hud, Tick(taskbars(found))),)
        case ThemeRead(tick=tick, light=light):
            return hud, (ReadInbox(replace(tick, light=light)),)
        case InboxRead(tick=tick, inbox=inbox):
            return hud, (Draw(HudView(tick.taskbars, show_row(hud, tick.light, inbox))),)


def _found(hud: Hud, tick: Tick) -> Command:
    """Drawn straight onto the taskbar, the native look always matches it: the theme picked is the
    box's."""
    if not any(taskbar.showing for taskbar in tick.taskbars):
        return Draw(HudView(tick.taskbars, None))
    if hud.look == "native" or hud.theme == "system":
        return ReadTheme(tick)
    return ReadInbox(replace(tick, light=hud.theme == "light"))


def _fetched(hud: Hud, index: int, result: Counted | Failed) -> Stepped:
    """Stored without drawing: the tick that follows draws it, and can't undo it by failing."""
    entry = hud.entries[index]
    counts = (*hud.counts[:index], count_of(entry, result), *hud.counts[index + 1 :])
    filled = replace(hud, counts=counts, fetching=hud.fetching - {index})
    match result:
        case Failed(reason=reason):
            return filled, (LogFailure(entry.label, reason),)
        case Counted():
            return filled, ()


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
    """With no messages and no entry answered yet, a tick says glance is here. While messages are
    waiting, the dot goes first."""
    native = hud.look == "native"
    counts = [count for count in hud.counts if isinstance(count, Count)]
    if not inbox and not counts:
        return Row(light, native, (NoCounts("no counts yet"),))
    dot = (_dot(inbox),) if inbox else ()
    return Row(light, native, (*dot, *(_shown(count, hud.labels) for count in counts)))


def _dot(inbox: tuple[Message, ...]) -> Dot:
    sender, count = inbox[0].sender, len(inbox)
    more = f", and {count - 1} more" if count > 1 else ""
    return Dot(f"a message from {sender}{more} · open glance to read")


def _shown(count: Count, labels: Literal["icons", "text"]) -> Shown:
    """ "" for 0, so only the symbol shows, and "!" for a provider that failed (-1). The top two
    levels get colour, and a failed count the most."""
    symbol = Label(count.label) if labels == "text" else Icon(count.icon)
    number = {0: "", -1: "!"}.get(count.value, str(count.value))
    level = LEVELS[2 if count.value < 0 else max(count.level - 1, 0)]
    said = {0: "none", -1: "failed"}.get(count.value, str(count.value))
    return Shown(symbol, number, count.value != 0, level, f"{count.label}: {said}")
