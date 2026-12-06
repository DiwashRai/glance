"""Joins the overlay's rules (`app.core.session`) to glance's files, the clock and herdr. Plain
Python, no Qt, so it's tested without a screen.

Each input is one method: the window calls `open()` each time it's shown, `typed()` as I type,
`run()` on Enter, `redraw()` for what to draw, and `write_history()` once it has drawn. `glance`
on the command line does the same for one line. Every rule is in `step`: this only performs the
commands it returns and feeds the answers back.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Protocol

from app.core.herdr import Reach, Reply
from app.core.inbox import InboxCard
from app.core.model import CommandWords, Message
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
from app.core.timeline import TodayCard, hour_marks
from app.store import Store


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

    def inbox(self) -> tuple[Message, ...]:
        """For the HUD."""
        return self.session.inbox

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
