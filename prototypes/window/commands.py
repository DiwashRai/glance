"""A typed line into what it will do. The reading is shown before Enter, and changes nothing.

The first words that fit decide. A line that starts like a command but whose words match nothing on
the desk is a new task, so "Do code review for Mia" needs no escaping. No model or network: the
same line always reads the same way.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

from desk import DAYS, FIRST_DATE, FULL, MINUTE, Deadline, Desk, Item, Run, Step, Task


@dataclass(frozen=True)
class Reading:
    says: str  # what Enter will do, or why it can't
    act: Callable[[], object] | None = None
    said: str = ""  # afterwards, if it differs
    target: Item | None = None  # what it touches, lit up while I type
    day: int | None = None  # where a deadline would land
    ghost: str = ""  # a title that isn't on the desk yet
    words: tuple[tuple[int, int], ...] = ()  # the parts of the line it understood
    go: str = ""  # a view to open
    note: str = ""  # a line for the scratch note
    undo: bool = False
    open: Task | None = None  # a task to break into steps
    step: str = ""  # a step that isn't in the target yet
    step_at: int = 0  # where it would go

    def works(self) -> bool:
        return bool(self.act or self.go or self.note or self.undo or self.open)


VERBS: tuple[tuple[str, str], ...] = (
    ("timer", r"(?:start (?:a |the )?)?timer|stop (?:the )?timer|\d+ min(?:ute)?s? timer"),
    ("switch", r"switch(?: to)?|(?:go )?back to|work on|resume|start(?: on)?|do|s"),
    ("skip", r"skip|>"),
    ("done", r"done(?: with)?|finish(?:ed)?|tick|x"),
    ("park", r"park|pause|shelve|defer"),
    ("wait", r"wait(?:ing)?(?: for| on)?"),
    ("drop", r"drop|rm|remove|delete"),
    ("move", r"move|push"),
    ("top", r"top"),
    ("steps", r"steps(?: for)?|break down|split"),
    ("step", r"step"),
    ("note", r"note"),
    ("run", r"run"),
    ("new", r"new|\+"),
    ("clear", r"clear"),
    ("undo", r"undo"),
    ("go", r"(?:go to |open )?(?:home|notes|runs|config|settings|help|\?)"),
)
FOUND = tuple((name, re.compile(rf"({words})(?=\s|$)", re.I)) for name, words in VERBS)
SHORT = ("", "Tues", "", "Thur")
NAMED = {name.lower(): i for names in (DAYS, FULL, SHORT) for i, name in enumerate(names) if name}
WHEN = re.compile(
    r"(?:^|(?<!\bthe)\s)((?:(?:by|due|on|before|to|for)\s+)?"
    r"(?:(today|tomorrow)|(next\s+|this\s+)?("
    + "|".join(sorted(NAMED, key=len, reverse=True))
    + r")|(?:the\s+)?(\d{1,2})(?:st|nd|rd|th)))\s*$",
    re.I,
)
VIEWS = {"home": "Home", "notes": "Notes", "runs": "Runs"}  # the other words open Config


def when(text: str, today: int) -> tuple[str, int, tuple[int, int]] | None:
    """The day a line ends in: the words before it, the day, and where the day was. A weekday
    that has gone means next week's."""
    found = WHEN.search(text)
    if not found:
        return None
    if found[2]:
        day = today + (found[2].lower() == "tomorrow")
    elif found[4]:
        day = NAMED[found[4].lower()]
        nexts = bool(found[3]) and found[3].lower().startswith("next")
        day += 7 if nexts or day < today else 0
    else:
        day = int(found[5]) - FIRST_DATE
    if not today <= day < 14:
        return None
    return text[: found.start()].strip(), day, found.span(1)


def pick(desk: Desk, words: str) -> list[Item]:
    """What the words mean: 3 is a queue row, d2 a deadline, and anything else part of a title."""
    label = re.fullmatch(r"(d?)(\d+)", words, re.I)
    if label:
        rows: list[Item] = [*desk.open_deadlines()] if label[1] else [*desk.queue]
        spot = int(label[2][:6])
        return rows[spot - 1 : spot] if spot else []
    wanted = re.sub(r"^(the|my|a)\s+", "", words.lower()).split()
    active: list[Item] = [desk.active] if desk.active else []
    found = [
        item
        for item in (*active, *desk.items())
        if wanted and all(word in item.title.lower() for word in wanted)
    ]
    # A task and its own deadline share a title, and the task is the one to act on
    twins = [desk.deadline_of(item) for item in found if isinstance(item, Task)]
    return [item for item in found if not any(item is twin for twin in twins)]


def is_label(words: str) -> bool:
    return bool(re.fullmatch(r"d?\d+", words, re.I))


def read(
    text: str, desk: Desk, chosen: Item | None = None, notes: Sequence[str] = ()
) -> Reading | None:
    """`chosen` is the row picked with the arrows or the mouse. A command that names nothing is
    about that row, or about the active task if none is picked."""
    line = text.strip()
    if not line:
        return None
    for name, pattern in FOUND:
        found = pattern.match(line)
        if found:
            rest = " ".join(line[found.end() :].split())
            made = READERS[name](Asked(desk, chosen, notes, found[1].lower(), rest))
            if made:
                return replace(made, words=((0, found.end()), *made.words))
    return plain(line, desk, chosen)


@dataclass(frozen=True)
class Asked:
    desk: Desk
    chosen: Item | None
    notes: Sequence[str]
    verb: str
    rest: str

    def about(self) -> Item | Reading | None:
        """The one item the command is about, or why not. None means it isn't a command."""
        if not self.rest:
            return self.chosen or self.desk.active or Reading("Which one? Give its number or name")
        found = pick(self.desk, self.rest)
        if len(found) == 1:
            return found[0]
        if found:
            names = [self.desk.label(item) or "the active one" for item in found]
            return Reading(f"That fits {', '.join(names[:-1])} and {names[-1]}. Which one?")
        return Reading(f"There is no {self.rest}") if is_label(self.rest) else None


def plain(line: str, desk: Desk, chosen: Item | None) -> Reading:
    """No command word: a deadline if it ends in a day, else a task for the queue."""
    dated = when(line, desk.today)
    if not dated:
        return new(line, desk)
    title, day, span = dated
    if not title or is_label(title):
        item = next(iter(pick(desk, title)), None) if title else chosen
        if not item:
            return Reading(f"There is no {title}" if title else "What is due then?", words=(span,))
        return replace(set_day(desk, item, day), words=(span,))
    says = f"Adds a deadline for {desk.day_name(day)}: {title}"
    add = lambda: desk.add_deadline(title, day)  # noqa: E731
    return Reading(says, add, f"Due {desk.day_name(day)}: {title}", None, day, title, (span,))


def new(title: str, desk: Desk) -> Reading:
    if not title:
        return Reading("What needs doing?")
    says = f"Adds {len(desk.queue) + 1} to the queue: {title}"
    return Reading(says, lambda: desk.add(title), f"Added: {title}", ghost=title)


def set_day(desk: Desk, item: Item, day: int) -> Reading:
    name = desk.day_name(day)
    if isinstance(item, Deadline):
        change = lambda: setattr(item, "day", day)  # noqa: E731
        return Reading(f"Moves “{item.title}” to {name}", change, f"Due {name}", item, day)
    title = item.title
    add = lambda: desk.add_deadline(title, day)  # noqa: E731
    return Reading(f"Adds a deadline for {name}: {title}", add, f"Due {name}", item, day, title)


def switch(asked: Asked) -> Reading | None:
    """On its own it goes back to the top row, which is where the last parked task is."""
    desk = asked.desk
    top = desk.queue[0] if desk.queue and not asked.rest else None
    item = asked.chosen or top if not asked.rest else asked.about()
    if not asked.rest and not item:
        return Reading("The queue is empty")
    if item is None or isinstance(item, Reading):
        return item
    if item is desk.active:
        return Reading("You are on it already", target=item)
    before = f", and parks “{desk.active.title}”" if desk.active else ""
    act = lambda: desk.start(item)  # noqa: E731
    return Reading(f"Starts “{item.title}”{before}", act, f"On it: {item.title}", item)


def done(asked: Asked) -> Reading | None:
    """With steps, `done` ticks the current one, and `finish` ends the task whatever is left."""
    desk, item = asked.desk, asked.about()
    if item is None or isinstance(item, Reading):
        return item
    step = item.current() if isinstance(item, Task) and item is desk.active else None
    if step and not asked.rest and not asked.verb.startswith("finish"):
        tick = lambda: setattr(step, "done", True)  # noqa: E731
        return Reading(f"Ticks the step “{step.title}”", tick, f"Step done: {step.title}", item)
    act = lambda: desk.finish(item)  # noqa: E731
    also = " and its deadline" if isinstance(item, Task) and desk.deadline_of(item) else ""
    return Reading(f"Finishes “{item.title}”{also}", act, f"Done: {item.title}", item)


def park(asked: Asked) -> Reading:
    desk, words, item = asked.desk, asked.rest, asked.desk.active
    if not item:
        return Reading("Nothing is active")
    tail = f", left off at: {words}" if words else ""
    act = lambda: desk.put_away(note=words)  # noqa: E731
    return Reading(f"Parks “{item.title}”{tail}", act, f"Parked: {item.title}", item)


def wait(asked: Asked) -> Reading:
    desk, words = asked.desk, asked.rest
    item = asked.chosen if isinstance(asked.chosen, Task) else desk.active
    if not item:
        return Reading("Nothing is active")
    if not words:
        return Reading("Waiting on what?", target=item)
    tail = f", waiting on {words}"
    if item is desk.active:
        act = lambda: desk.put_away(waits_on=words)  # noqa: E731
        return Reading(f"Parks “{item.title}”{tail}", act, f"Parked{tail}", item)
    change = lambda: setattr(item, "waits_on", words)  # noqa: E731
    return Reading(f"Marks “{item.title}”{tail}", change, f"Now{tail[1:]}", item)


def drop(asked: Asked) -> Reading | None:
    desk, item = asked.desk, asked.about()
    if item is None or isinstance(item, Reading):
        return item
    act = lambda: desk.drop(item)  # noqa: E731
    return Reading(f"Drops “{item.title}”", act, f"Dropped: {item.title}", item)


def move(asked: Asked) -> Reading | None:
    """`move d2 to fri`, `move 3 to top`, `move 3 to 1`, or `top 3`."""
    desk = asked.desk
    if asked.verb == "top":
        place, name = "top", asked.rest
    else:
        dated = when(asked.rest, desk.today)
        if dated:
            made = replace(asked, rest=dated[0]).about()
            if made is None or isinstance(made, Reading):
                return made
            return set_day(desk, made, dated[1])
        found = re.fullmatch(r"(.*?)\s*\bto\s+(?:the\s+)?(top|bottom|\d+)", asked.rest, re.I)
        if not found:
            item = replace(asked).about()
            if item is None:
                return None
            return Reading("Move it where? To a day, or to top", target=asked.chosen)
        name, place = found[1], found[2].lower()
    item = replace(asked, rest=name).about()
    if item is None or isinstance(item, Reading):
        return item
    if isinstance(item, Deadline) or item is desk.active:
        return Reading("Only queue rows have a place", target=item)
    last = len(desk.queue)
    row = {"top": 1, "bottom": last}.get(place) or min(max(int(place), 1), last)
    act = lambda: desk.move(item, row - 1)  # noqa: E731
    return Reading(f"Moves “{item.title}” to row {row}", act, f"Now row {row}", item)


def step(asked: Asked) -> Reading:
    words, task = asked.rest, asked.chosen or asked.desk.active
    if not isinstance(task, Task):
        return Reading("Only tasks have steps" if task else "Nothing is active")
    if not words:
        return Reading("What is the step?", target=task)
    return add_step(task, words, len(task.steps))


def add_step(task: Task, words: str, at: int) -> Reading:
    add = lambda: task.steps.insert(at, Step(words))  # noqa: E731
    says = f"Adds step {at + 1} to “{task.title}”: {words}"
    return Reading(says, add, "Step added", task, step=words, step_at=at)


def steps(asked: Asked) -> Reading | None:
    item = asked.about()
    if item is None or isinstance(item, Reading):
        return item
    if isinstance(item, Deadline):
        return Reading("Only tasks have steps", target=item)
    return Reading(f"Opens “{item.title}” to break it down", target=item, open=item)


def read_step(text: str, task: Task, picked: int) -> Reading | None:
    """While a task is open to be broken down, each line is a step. It goes under the picked one,
    or at the end. Only `done`, `drop` and `undo` on their own still mean what they always do."""
    words = " ".join(text.split())
    if not words:
        return None
    word, whole = words.lower(), ((0, len(words)),)
    if word == "undo":
        return Reading("Undoes the last change", undo=True, words=whole)
    if word in ("done", "drop"):
        step = task.steps[picked] if picked >= 0 else task.current()
        if not step:
            return Reading("Every step is done", target=task, words=whole)
        if word == "done":
            act = lambda: setattr(step, "done", True)  # noqa: E731
            return Reading(f"Ticks “{step.title}”", act, "Step done", task, words=whole)
        act = lambda: task.steps.remove(step)  # noqa: E731
        return Reading(f"Drops the step “{step.title}”", act, "Step dropped", task, words=whole)
    return add_step(task, words, picked + 1 if picked >= 0 else len(task.steps))


def skip(asked: Asked) -> Reading | None:
    task = asked.desk.active
    current = task.current() if task else None
    if asked.rest:
        return None
    if not task or not current:
        return Reading("There is no step to skip")

    def act() -> None:
        task.steps.remove(current)
        task.steps.append(current)

    return Reading(f"Leaves “{current.title}” for later", act, "Skipped", task)


def timer(asked: Asked) -> Reading | None:
    desk, given = asked.desk, re.search(r"\d+", f"{asked.verb} {asked.rest}")
    if asked.rest and not re.fullmatch(
        r"(?:for )?\d+(?: ?m(?:in(?:ute)?s?)?)?|off|stop", asked.rest
    ):
        return None
    if "stop" in asked.verb or asked.rest in ("off", "stop") or (desk.timer_ends and not given):
        stop = lambda: setattr(desk, "timer_ends", 0)  # noqa: E731
        return Reading("Stops the timer", stop, "Timer stopped")
    minutes = min(max(int(given[0]), 1), 600) if given else desk.timer_minutes
    act = lambda: setattr(desk, "timer_ends", desk.moment + minutes * MINUTE)  # noqa: E731
    length = f"{minutes} minute{'s' if minutes > 1 else ''}"
    return Reading(f"Starts {length}, on the taskbar", act, f"{length} started")


def run(asked: Asked) -> Reading | None:
    desk, words = asked.desk, asked.rest.lower().split()
    if not words:
        return Reading("Opens Runs", go="Runs")
    fits = [c for c in desk.commands if all(word in c[0].lower() for word in words)]
    if len(fits) != 1:
        names = " or ".join(title.removeprefix("Run ").lower() for title, _ in fits)
        return Reading(f"Which one: {names}?") if fits else None
    title, usual = fits[0]
    act = lambda: desk.runs.insert(0, Run(title, desk.moment, usual, past=(usual,)))  # noqa: E731
    return Reading(f"Starts “{title}”", act, f"Running: {title}")


def note(asked: Asked) -> Reading:
    if not asked.rest:
        return Reading("Opens Notes", go="Notes")
    return Reading("Adds a line to scratch.md", said="Added to scratch.md", note=asked.rest)


def clear(asked: Asked) -> Reading | None:
    desk, ended = asked.desk, [run for run in asked.desk.runs if run.ended]
    if asked.rest not in ("", "runs"):
        return None
    if not ended:
        return Reading("No finished runs to clear")
    act = lambda: setattr(desk, "runs", [run for run in desk.runs if not run.ended])  # noqa: E731
    return Reading(f"Clears {len(ended)} finished runs", act, "Cleared")


def go(asked: Asked) -> Reading | None:
    view = VIEWS.get(asked.verb.split()[-1], "Config")
    if not asked.rest:
        return Reading(f"Opens {view}", go=view)
    if view != "Notes":
        return None
    fits = [name for name in asked.notes if asked.rest.lower() in name.lower()]
    exact = [name for name in fits if name.lower() == f"{asked.rest.lower()}.md"]
    if len(fits) == 1 or exact:
        name = (exact or fits)[0]
        return Reading(f"Opens {name}", go=f"Notes/{name}")
    if fits:
        return Reading(f"That fits {' and '.join(fits)}. Which one?")
    if re.search(r'[<>:"/\\|?*]|^\.|\.$', asked.rest):
        return Reading("A file can't have that name")
    return Reading(f"Makes a note: {asked.rest}.md", go=f"Notes/{asked.rest}.md")


READERS: dict[str, Callable[[Asked], Reading | None]] = {
    "timer": timer,
    "switch": switch,
    "skip": skip,
    "done": done,
    "park": park,
    "wait": wait,
    "drop": drop,
    "move": move,
    "top": move,
    "steps": steps,
    "step": step,
    "note": note,
    "run": run,
    "new": lambda asked: new(asked.rest, asked.desk),
    "undo": lambda asked: None if asked.rest else Reading("Undoes the last change", undo=True),
    "clear": clear,
    "go": go,
}

type Group = tuple[str, tuple[tuple[str, str], ...]]

HELP: tuple[Group, ...] = (
    (
        "Add",
        (
            ("call Tom about access", "a task, at the end of the queue"),
            ("demo 11345 by fri", "a deadline"),
            ("spec agreed next tue", "a deadline next week"),
            ("note ask Sam about retries", "a line in scratch.md"),
            ("step send it to Sam", "a step in the active task"),
            ("steps 3", "break row 3 down, one step a line"),
        ),
    ),
    (
        "Work",
        (
            ("switch 2", "start row 2, and park what I was on"),
            ("switch", "back to what I parked last"),
            ("back to login", "the same, by name"),
            ("park stuck on the tests", "put it away with a note"),
            ("wait for the build", "put it away until something happens"),
            ("done", "tick the step, or finish the task"),
            ("finish", "finish the task whatever is left"),
            ("skip", "leave this step for later"),
            ("timer 15", "a countdown on the taskbar"),
        ),
    ),
    (
        "Tidy",
        (
            ("done 3", "finish a queue row, or d2 for a deadline"),
            ("top 4", "bring row 4 to the top"),
            ("move d2 to mon", "give a deadline another day"),
            ("3 by thu", "give a queue row a deadline"),
            ("drop 5", "take it off the list"),
            ("undo", "take back the last change"),
        ),
    ),
    (
        "Go",
        (
            ("notes demo", "open that note, or make it"),
            ("run unit", "start a run"),
            ("home", "or notes, runs, config"),
        ),
    ),
)
