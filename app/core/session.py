"""The overlay: what it holds, what each input does to it, and what it shows.

`step(session, event)` returns the new session and the commands: the reads and writes that only
some inputs need, in the order they're done. The controller performs them and feeds each answer
back as an event. A change is saved to tasks.md before the session that holds it is kept, so
what's shown never gets ahead of what's saved. The history is written after the window draws, so
a failed write can't leave it showing stale lists.

Messages for me wait in the inbox, oldest first, read again on each open and whenever the app sees
the inbox change. The top one is cleared by Enter on an empty line or, if the agent sent it, by
answering it. Oldest first, so one that comes in while I'm reading goes to the back, and what
Enter clears is always the one shown.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import date, datetime, time
from typing import Literal

from app.core import blocks, commands, events_log, herdr, model, tasks_md, today
from app.core.cards import Cards, show_cards
from app.core.commands import Applied, Ask, Preview, Rejected
from app.core.herdr import CommandLine, NoHerdr, Reach, Reply, ViaHerdr
from app.core.inbox import InboxCard, inbox_card, message, message_files
from app.core.model import AGENT, CommandWords, Lists, Message
from app.core.prompt import PromptView, show_prompt
from app.core.stamp import NO_FILE, Stamp
from app.core.tasks_md import Snapshot, Unreadable
from app.core.timeline import TodayCard, show_today

CHANGED = "tasks.md changed, run it again"


@dataclass(frozen=True)
class Said:
    """What the last input came to, for the line under the lists."""

    message: str = ""
    trouble: str = ""  # why a line didn't reach the agent: shown in red in place of the problem
    accepted: bool = False  # the command ran, so the text box can be cleared


@dataclass(frozen=True)
class Session:
    words: CommandWords = CommandWords()
    reach: Reach = ViaHerdr()
    lists: Lists = Lists()
    stamp: Stamp = NO_FILE
    problem: str = ""  # why tasks.md can't be read: commands are refused until it's fixed
    history: tuple[model.Event, ...] = ()  # the last change's, until they're written
    log: today.Log = today.NOTHING_YET  # events.log as last read, plus what's since
    previewed: tuple[str, Preview] = ("", Preview())  # the line last previewed, and what it showed
    inbox: tuple[Message, ...] = ()  # messages for me, oldest first, as last read
    agent_checked: bool = False  # this open
    agent_trouble: str = ""  # what's wrong with the agent, if it's been checked
    said: Said = Said()


@dataclass(frozen=True)
class Run:
    """A typed line on its way to being run: read the stamp, then the clock, then save."""

    line: str
    command: commands.Command


# Inputs


@dataclass(frozen=True)
class Opened:
    """The window was shown, or `glance` started: tasks.md, events.log and the inbox may have
    changed since, and whether the agent is running is checked again when next needed."""


@dataclass(frozen=True)
class Ran:
    text: str  # Enter on this line


@dataclass(frozen=True)
class Edited:
    """The line being typed changed, at `now`."""

    text: str
    now: datetime


@dataclass(frozen=True)
class InboxChanged:
    pass


@dataclass(frozen=True)
class Drawn:
    """The window drew the last change, so its history can be written."""


# Answers


@dataclass(frozen=True)
class InboxListed:
    names: tuple[str, ...]  # every file in the inbox, sorted
    opening: bool


@dataclass(frozen=True)
class MessageRead:
    name: str
    text: str


@dataclass(frozen=True)
class HistoryRead:
    data: bytes  # all of events.log


@dataclass(frozen=True)
class TasksRead:
    stamp: Stamp
    data: bytes


@dataclass(frozen=True)
class Stamped:
    run: Run
    stamp: Stamp  # tasks.md's, now


@dataclass(frozen=True)
class Clocked:
    run: Run
    now: datetime


@dataclass(frozen=True)
class Saved:
    stamp: Stamp  # of what was written


@dataclass(frozen=True)
class Ready:
    reply: Reply  # herdr's, to whether the agent is ready


@dataclass(frozen=True)
class Sent:
    reply: Reply  # herdr's, to a line sent


type Event = (
    Opened
    | Ran
    | Edited
    | InboxChanged
    | Drawn
    | InboxListed
    | MessageRead
    | HistoryRead
    | TasksRead
    | Stamped
    | Clocked
    | Saved
    | Ready
    | Sent
)


# Commands


@dataclass(frozen=True)
class ReadInbox:
    """Answered by InboxListed. On an open, events.log and tasks.md are read after it."""

    opening: bool


@dataclass(frozen=True)
class ReadMessage:
    name: str  # answered by MessageRead


@dataclass(frozen=True)
class ReadHistory:
    """Answered by HistoryRead."""


@dataclass(frozen=True)
class ReadTasks:
    """Makes the data folder, then reads tasks.md's stamp and bytes. Answered by TasksRead."""


@dataclass(frozen=True)
class ReadStamp:
    run: Run  # answered by Stamped


@dataclass(frozen=True)
class ReadClock:
    run: Run  # answered by Clocked


@dataclass(frozen=True)
class SaveTasks:
    text: str  # answered by Saved


@dataclass(frozen=True)
class AppendLog:
    lines: tuple[str, ...]


@dataclass(frozen=True)
class DeleteMessage:
    name: str


@dataclass(frozen=True)
class AskReady:
    name: str  # answered by Ready


@dataclass(frozen=True)
class SendLine:
    name: str
    line: str  # as typed into the pane; answered by Sent


type Command = (
    ReadInbox
    | ReadMessage
    | ReadHistory
    | ReadTasks
    | ReadStamp
    | ReadClock
    | SaveTasks
    | AppendLog
    | DeleteMessage
    | AskReady
    | SendLine
)
type Stepped = tuple[Session, tuple[Command, ...]]


def step(session: Session, event: Event) -> Stepped:
    match event:
        case Opened():
            return _open(replace(session, said=Said()))
        case InboxChanged():
            return session, (ReadInbox(opening=False),)
        case InboxListed() | MessageRead() | HistoryRead() | TasksRead():
            return _read(session, event)
        case Ran(text=text):
            return _ran(session, text)
        case Stamped(run=run, stamp=stamp):
            return _stamped(session, run, stamp)
        case Clocked(run=run, now=now):
            return _clocked(session, run, now)
        case Saved(stamp=stamp):
            return replace(session, stamp=stamp), ()
        case Sent(reply=reply):
            return _sent(session, herdr.sent(AGENT, reply))
        case Edited(text=text, now=now):
            return _edited(session, text, now)
        case Ready(reply=reply):
            return _checked(session, herdr.checked(AGENT, reply)), ()
        case Drawn():
            lines = tuple(events_log.line(happened) for happened in session.history)
            return replace(session, history=()), (AppendLog(lines),)


def _open(session: Session) -> Stepped:
    """The inbox, then events.log, then tasks.md."""
    return replace(session, agent_checked=False), (ReadInbox(opening=True),)


def _read(session: Session, event: InboxListed | MessageRead | HistoryRead | TasksRead) -> Stepped:
    match event:
        case InboxListed(names=names, opening=opening):
            reads = tuple(ReadMessage(name) for name in message_files(names))
            return replace(session, inbox=()), (*reads, *((ReadHistory(),) if opening else ()))
        case MessageRead(name=name, text=text):
            return replace(session, inbox=(*session.inbox, message(name, text))), ()
        case HistoryRead(data=data):
            return replace(session, log=events_log.read_tail(data)), (ReadTasks(),)
        case TasksRead(stamp=stamp, data=data):
            return _tasks(session, stamp, data), ()


def _tasks(session: Session, stamp: Stamp, data: bytes) -> Session:
    match tasks_md.read(data, stamp):
        case Snapshot(lists=lists, stamp=stamp):
            return replace(session, lists=lists, stamp=stamp, problem="")
        case Unreadable(message=problem, stamp=stamp):
            waiting = f"{problem}. Commands wait until it's fixed."
            return replace(session, stamp=stamp, problem=waiting)


def _ran(session: Session, text: str) -> Stepped:
    """A line for the agent is sent as it is, with no read of tasks.md or the clock. Only spaces
    send nothing, but clear the line like a sent one."""
    match commands.parse_command(text, session.words):
        case Ask(text=""):
            return replace(session, said=Said(accepted=True)), ()
        case Ask(text=asked):
            return _ask(session, asked)
        case _ if not text.strip():
            return _clear_top(replace(session, said=Said()))
        case command:
            return session, (ReadStamp(Run(text, command)),)


def _ask(session: Session, text: str) -> Stepped:
    match session.reach:
        case ViaHerdr():
            return session, (SendLine(AGENT, herdr.marked(text)),)
        case NoHerdr() | CommandLine() as reach:
            return _sent(session, herdr.unreached(AGENT, reach))


def _sent(session: Session, why: str) -> Stepped:
    """A line that can't be sent stays, to send again. A sent one answers the top message, and so
    clears it, only if the agent sent that."""
    checked = replace(session, agent_checked=True, agent_trouble=why)
    if why:
        return replace(checked, said=Said(trouble=why)), ()
    done = replace(checked, said=Said(f"sent to {AGENT}", accepted=True))
    match session.inbox:
        case (top, *_) if top.sender == AGENT:
            return _clear_top(done)
        case _:
            return done, ()


def _clear_top(session: Session) -> Stepped:
    match session.inbox:
        case (top, *rest):
            return replace(session, inbox=tuple(rest)), (DeleteMessage(top.key),)
        case _:
            return session, ()


def _stamped(session: Session, run: Run, stamp: Stamp) -> Stepped:
    """An edit since the last read is read again rather than guessed at, and nothing runs until
    an unreadable tasks.md is fixed. Only then is the clock read."""
    if stamp != session.stamp:
        return _open(replace(session, said=Said(CHANGED)))
    if session.problem:
        return replace(session, said=Said()), ()
    return session, (ReadClock(run),)


def _clocked(session: Session, run: Run, now: datetime) -> Stepped:
    if _moved_on(session, run.line, now):
        said = f"it's {now:%H:%M} now, which changes what that does: check, then run it again"
        return replace(session, said=Said(said)), ()
    match commands.apply(session.lists, run.command, now):
        case Rejected(reason=reason):
            return replace(session, said=Said(reason)), ()
        case Applied(lists=lists, events=events, message=said):
            log = today.logged(session.log, events)
            kept = replace(
                session, lists=lists, history=events, log=log, said=Said(said, accepted=True)
            )
            return kept, (SaveTasks(tasks_md.render(lists)),)


def _moved_on(session: Session, text: str, now: datetime) -> bool:
    """Whether what was shown for this line has changed with the clock alone: at 08:59, `9`
    is 09:00, but at 09:01 it's 21:00, which may cut a different block. The preview's plan
    is compared too, as the note doesn't show times."""
    shown_for, shown = session.previewed
    return shown_for == text and _preview(session, text, now) != shown


def _edited(session: Session, text: str, now: datetime) -> Stepped:
    """For the agent, the note names it, or says what's wrong; herdr is only asked once per
    open."""
    shown = _preview(session, text, now)
    previewed = replace(session, previewed=(text, shown))
    if not shown.to_agent:
        return previewed, ()
    if session.agent_checked:
        return _checked(previewed, session.agent_trouble), ()
    match session.reach:
        case ViaHerdr():
            return previewed, (AskReady(AGENT),)
        case NoHerdr() | CommandLine() as reach:
            return _checked(previewed, herdr.unreached(AGENT, reach)), ()


def _preview(session: Session, text: str, now: datetime) -> Preview:
    return commands.preview(text, session.words, session.lists, now)


def _checked(session: Session, why: str) -> Session:
    """The agent's trouble, kept for this open and shown on the line previewed."""
    text, shown = session.previewed
    note = replace(shown, note=why or shown.note, trouble=bool(why))
    return replace(session, agent_checked=True, agent_trouble=why, previewed=(text, note))


# Views


@dataclass(frozen=True)
class Outcome:
    """What an input came to: the lists, and the line under them."""

    lists: Lists
    message: str = ""
    # Shown in red: why tasks.md can't be read (commands are refused until it's fixed), or why a
    # line couldn't be sent to the agent
    problem: str = ""
    accepted: bool = False  # the command ran, so the text box can be cleared


Tone = Literal["done", "refused", "error"]  # the message line's: a change, a refusal, a problem


@dataclass(frozen=True)
class View:
    """What the window shows."""

    cards: Cards
    today: TodayCard
    message: str
    tone: Tone
    inbox: InboxCard | None
    prompt: PromptView


def outcome(session: Session) -> Outcome:
    said = session.said
    return Outcome(session.lists, said.message, said.trouble or session.problem, said.accepted)


def show(session: Session, day: TodayCard) -> View:
    said = outcome(session)
    tone: Tone = "error" if said.problem else "done" if said.accepted else "refused"
    return View(
        show_cards(session.lists),
        day,
        said.problem or said.message,
        tone,
        show_inbox(session),
        show_preview(session),
    )


def show_preview(session: Session) -> PromptView:
    """The note and marks for the line being typed, refreshed on each key press."""
    return show_prompt(session.previewed[1])


def show_inbox(session: Session) -> InboxCard | None:
    return inbox_card(session.inbox)


def wall_times(session: Session, on: date) -> tuple[datetime, ...]:
    """The wall-clock times on `on` that the Today card needs put in the time zone: midnight, and
    when each of the day's blocks starts and ends. Naive, as only the zone's rules can give each
    its UTC offset, which isn't the same all day on the day the clocks change."""
    planned = blocks.planned(session.lists.plan, on)
    clocks = (time(), *(clock for block in planned for clock in (block.start, block.end)))
    return tuple(datetime.combine(on, clock) for clock in clocks)


def show_day(
    session: Session,
    now: datetime,
    zoned: Mapping[datetime, datetime],
    local: Mapping[datetime, datetime],
) -> TodayCard:
    """The Today card. `local` is each of `hour_marks(now)` in the time zone."""
    return show_today(day_of(session, now, zoned), local)


def day_of(session: Session, now: datetime, zoned: Mapping[datetime, datetime]) -> today.Day:
    """What I've been on today, up to now, beside the plan. `zoned` is each of `wall_times` with
    its offset. If writing the history fails, this shows the last change until the next open
    re-reads events.log."""

    def at(clock: time) -> datetime:
        return zoned[datetime.combine(now.date(), clock)]

    def exists(clock: time) -> bool:
        """False for a time in the hour the clocks skip, the night they go forward. A block that
        starts or ends then is left off the card that night; it keeps its number for unblock."""
        return at(clock).replace(tzinfo=None) == datetime.combine(now.date(), clock)

    planned = enumerate(blocks.planned(session.lists.plan, now.date()), start=1)
    slots = tuple(
        today.Slot(number, block, at(block.start), at(block.end))
        for number, block in planned
        if exists(block.start) and exists(block.end)
    )
    return today.day(session.log, now, at(time()), session.lists.active, slots)
