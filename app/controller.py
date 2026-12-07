"""Joins the overlay's rules (`app.core.session`) to glance's files, the clock and herdr. Plain
Python, no Qt, so it's tested without a screen.

Each input is one method: the window calls `open()` each time it's shown, `typed()` as I type,
`run()` on Enter, `redraw()` for what to draw, and `write_history()` once it has drawn. `glance`
on the command line does the same for one line. Every rule is in `step`: this only performs the
commands it returns and feeds the answers back. The HUD on the taskbar has its own,
`HudController`.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime
from typing import Literal, Protocol

from app.core.collector import Counted, Entry, Failed
from app.core.herdr import Reach, Reply
from app.core.hud import (
    Choice,
    Draw,
    Due,
    Fetch,
    Fetched,
    FindTaskbars,
    Hud,
    HudView,
    InboxRead,
    Keep,
    Key,
    Loaded,
    LogFailure,
    Picked,
    ReadTheme,
    Started,
    TaskbarsFound,
    ThemeRead,
    Ticked,
    show_menu,
)
from app.core.hud import Event as HudEvent
from app.core.hud import ReadInbox as HudReadInbox
from app.core.hud import step as hud_step
from app.core.inbox import InboxCard
from app.core.model import CommandWords
from app.core.prompt import PromptView, key_hints
from app.core.session import (
    AppendLog,
    AskReady,
    Clocked,
    Command,
    DeleteMessage,
    Drawn,
    Edited,
    Event,
    HistoryRead,
    InboxChanged,
    InboxListed,
    MessageRead,
    Opened,
    Outcome,
    Ran,
    ReadClock,
    ReadHistory,
    ReadInbox,
    ReadMessage,
    ReadStamp,
    ReadTasks,
    Ready,
    Saved,
    SaveTasks,
    SendLine,
    Sent,
    Session,
    Stamped,
    TasksRead,
    View,
    outcome,
    show,
    show_day,
    show_inbox,
    show_preview,
    step,
    wall_times,
)
from app.core.taskbar import Found
from app.core.timeline import TodayCard, hour_marks
from app.store import Store

logger = logging.getLogger("glance.hud")  # a child of "glance", so it reaches glance.log


class Runner(Protocol):
    """herdr, run: `app.herdr.Herdr`. Neither call raises."""

    def check(self, name: str) -> Reply: ...

    def send(self, name: str, line: str) -> Reply: ...


class Controller:
    def __init__(
        self,
        store: Store,
        words: CommandWords,
        now: Callable[[], datetime],
        reach: Reach,
        herdr: Runner | None = None,  # only lines that reach the agent through herdr need it
    ) -> None:
        self.store = store
        self.now = now
        self.herdr = herdr
        self.session = Session(words, reach)

    def hints(self) -> str:
        return key_hints(self.session.words)

    def open(self) -> Outcome:
        self.handle(Opened())
        return outcome(self.session)

    def run(self, text: str) -> Outcome:
        self.handle(Ran(text))
        return outcome(self.session)

    def typed(self, text: str) -> PromptView:
        self.handle(Edited(text, self.now()))
        return show_preview(self.session)

    def inbox_changed(self) -> InboxCard | None:
        self.handle(InboxChanged())
        return show_inbox(self.session)

    def redraw(self, typed: str) -> View:
        """All the window shows, with the line `typed` previewed. It reads no file, so the error
        hook can call it."""
        day = self.day()
        self.typed(typed)
        return show(self.session, day)

    def day(self) -> TodayCard:
        """The Today card, as of now."""
        now = self.now()
        zoned = {wall: wall.astimezone() for wall in wall_times(self.session, now.date())}
        local = {at: at.astimezone() for at in hour_marks(now)}
        return show_day(self.session, now, zoned, local)

    def write_history(self) -> None:
        """Appends the last change's events to events.log."""
        # Kept before the write is tried, the one session kept before its command succeeds: a
        # write that failed half-way would repeat lines if it were tried again
        self.session, commands = step(self.session, Drawn())
        for command in commands:
            self.perform(command)

    def handle(self, event: Event) -> None:
        session, events = self.session, [event]
        while events:
            session, commands = step(session, events.pop(0))
            for command in commands:
                events += self.perform(command)
        self.session = session  # kept only after every command has succeeded

    def perform(self, command: Command) -> tuple[Event, ...]:
        match command:
            case ReadInbox(opening=opening):
                return (InboxListed(self.store.inbox(), opening),)
            case ReadMessage(name=name):
                return (MessageRead(name, self.store.message(name)),)
            case ReadHistory():
                return (HistoryRead(self.store.history()),)
            case ReadTasks():
                return (TasksRead(*self.store.load()),)
            case ReadStamp(run=run):
                return (Stamped(run, self.store.stamp()),)
            case ReadClock(run=run):
                return (Clocked(run, self.now()),)
            case SaveTasks(text=text):
                return (Saved(self.store.save(text)),)
            case AppendLog(lines=lines):
                self.store.append(lines)
                return ()
            case DeleteMessage(name=name):
                self.store.clear(name)
                return ()
            case AskReady(name=name):
                return (Ready(self._herdr().check(name)),)
            case SendLine(name=name, line=line):
                return (Sent(self._herdr().send(name, line)),)

    def _herdr(self) -> Runner:
        if self.herdr is None:
            raise AssertionError("step asks herdr only when lines reach the agent through it")
        return self.herdr


class Taskbars(Protocol):
    """Windows' taskbars: `app.win32.taskbar`."""

    def find_taskbars(self) -> tuple[Found, ...]: ...

    def light_taskbar(self) -> bool: ...


class Kept(Protocol):
    """The HUD's choices kept for next time: `app.registry`."""

    def kept(self, key: str) -> str: ...

    def keep(self, key: str, value: str) -> None: ...


class HudController:
    """Joins the HUD's rules (`app.core.hud`) to the taskbars, the fetches, the kept choices and
    the overlay's inbox. Each input is one method: `load()` once at start-up, for the menu,
    `tick()` on the HUD's timer and whenever something it shows may have changed, `picked()` from
    the menu, `start()` and `due()` to ask the providers, and `fetched()` when one has answered.
    `fetch` starts asking an entry's provider and returns at once."""

    def __init__(
        self,
        overlay: Controller,
        taskbars: Taskbars,
        fetch: Callable[[int], None],
        kept: Kept,
        labels: Literal["icons", "text"],
        entries: tuple[Entry, ...],
    ) -> None:
        self.overlay = overlay
        self.taskbars = taskbars
        self.fetch = fetch
        self.kept = kept
        self.entries = entries
        self.hud = Hud(labels)

    def load(self) -> tuple[Choice, ...]:
        self.handle(Loaded(self.kept.kept("theme"), self.kept.kept("look")))
        return show_menu(self.hud)

    def picked(self, key: Key, value: str) -> HudView:
        self.handle(Picked(key, value))  # kept even if the tick after it fails
        return self.tick()

    def start(self) -> None:
        self.handle(Started(self.entries))

    def due(self) -> None:
        self.handle(Due())

    def fetched(self, index: int, result: Counted | Failed) -> HudView:
        self.handle(Fetched(index, result))  # kept even if the tick after it fails
        return self.tick()

    def tick(self) -> HudView:
        view = self.handle(Ticked())
        if view is None:
            raise AssertionError("every tick ends in Draw")
        return view

    def handle(self, event: HudEvent) -> HudView | None:
        """The view the commands drew, if any."""
        hud, events, view = self.hud, [event], None
        while events:
            hud, commands = hud_step(hud, events.pop(0))
            for command in commands:
                match command:
                    case Draw(view=drawn):
                        view = drawn

                    case _:
                        events += self.perform(command)
        self.hud = hud  # kept only after every command has succeeded
        return view

    def perform(
        self, command: FindTaskbars | ReadTheme | Fetch | LogFailure | HudReadInbox | Keep
    ) -> tuple[HudEvent, ...]:
        match command:
            case FindTaskbars():
                return (TaskbarsFound(self.taskbars.find_taskbars()),)
            case ReadTheme(tick=tick):
                return (ThemeRead(tick, self.taskbars.light_taskbar()),)
            case Fetch(index=index):
                self.fetch(index)
                return ()
            case LogFailure(label=label, reason=reason):
                logger.warning("%s failed: %s", label, reason)
                return ()
            case HudReadInbox(tick=tick):
                return (InboxRead(tick, self.overlay.session.inbox),)
            case Keep(key=key, value=value):
                self.kept.keep(key, value)
                return ()
