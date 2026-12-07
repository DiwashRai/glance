"""What each typed line does: tasks.md before, the lines typed, tasks.md after, and what glance
said for each line. The text is written out, not rendered, so a mistake in reading tasks.md can't
hide one in writing it. Sections with nothing in them are left out."""

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from textwrap import dedent

import pytest

from app.core.commands import Applied, Ask, Preview, Rejected, apply, parse_command, preview
from app.core.model import CommandWords, Lists, NoPlan
from app.core.tasks_md import parse, render

NOW = datetime(2026, 10, 18, 9, 58, 40, tzinfo=timezone(timedelta(hours=1)))  # a Sunday morning
WORDS = CommandWords()
UNCHANGED = None  # every line was refused, so tasks.md is as it was


def md(text: str) -> str:
    return dedent(text).lstrip("\n")


def compact(text: str) -> str:
    """tasks.md without its blank lines and empty sections."""
    lines = [line for line in text.splitlines() if line]
    ends = [*lines[1:], "# "]
    kept = [
        line for line, after in zip(lines, ends, strict=True) if not line[:2] == after[:2] == "# "
    ]
    return "".join(f"{line}\n" for line in kept)


def play(before: str, lines: tuple[str, ...]) -> tuple[str, list[str], list[str]]:
    """tasks.md after the lines, what was said for each, and the history they'd write."""
    lists = parse(before)
    assert isinstance(lists, Lists), lists
    said: list[str] = []
    history: list[str] = []
    for line in lines:
        command = parse_command(line, WORDS)
        assert not isinstance(command, Ask), line
        match apply(lists, command, NOW):
            case Applied(lists=lists, events=events, message=message):
                said.append(message)
                history += [" | ".join(filter(None, (e.kind, e.title, e.detail))) for e in events]
            case Rejected(reason=reason):
                said.append(f"refused: {reason}")
    return compact(render(lists)), said, history


def block(line: str, times: str, name: str, *, must: bool = False) -> object:
    """A row for a line that plans one block on an empty day."""
    written = f"# Today 2026-10-18\n- {times} {name}{' !' if must else ''}\n"
    said = f"planned {name} {times}{' · must happen today' if must else ''}"
    return pytest.param("", (line,), written, [said], id=f"block: {line}")


EMPTY = ""
PLAIN = md("""
    # Active
    - 1135 fix token refresh race
    # Parked
    - 1129 password reset flow
      waiting on: review
    - tidy logging config
      left off: half done
    """)
FULL = md("""
    # Active
    - 1135 fix token refresh race
    # Focus
    - fix the vulnerabilities
    - migrate the build
    # Parked
    - 1129 password reset flow
      waiting on: review
    - tidy logging config
      left off: half done
    # Quick
    - merge 1129 ~3m
    - reply to Sam
    """)
QUICK = md("""
    # Active
    - 1135 fix token refresh race
    # Quick
    - merge 1129 ~3m
    - reply to Sam
    """)
IDLE = md("""
    # Parked
    - 1129 password reset flow
      waiting on: review
    - tidy logging config
      left off: half done
    """)
PLANNED = md("""
    # Today 2026-10-18
    - 14:00-15:30 deep work
    - 17:30-18:30 run !
    """)

FLOWS = [
    pytest.param(
        EMPTY,
        ("new\tfix  the   build ", "fix the tests", "d"),
        md("""
            # Parked
            - fix the build
              queued
            - fix the tests
              queued
            - d
              queued
            """),
        [
            "added fix the build to the queue as 1 · s 1 to start it",
            "added fix the tests to the queue as 2 · s 2 to start it",
            "added d to the queue as 3 · s 3 to start it",
        ],
        id="a task is queued last, by new or by no command word",
    ),
    pytest.param(
        FULL,
        ("new fix the build",),
        md("""
            # Active
            - 1135 fix token refresh race
            # Focus
            - fix the vulnerabilities
            - migrate the build
            # Parked
            - 1129 password reset flow
              waiting on: review
            - tidy logging config
              left off: half done
            - fix the build
              queued
            # Quick
            - merge 1129 ~3m
            - reply to Sam
            """),
        ["added fix the build to the queue as 3 · s 3 to start it"],
        id="new leaves the active task alone",
    ),
    pytest.param(
        EMPTY,
        ("new a\n- b", "new c\u2028- d"),
        md("""
            # Parked
            - a - b
              queued
            - c - d
              queued
            """),
        [
            "added a - b to the queue as 1 · s 1 to start it",
            "added c - d to the queue as 2 · s 2 to start it",
        ],
        id="a line break in a title becomes a space",
    ),
    pytest.param(
        FULL,
        ("PAUSE retry loop",),
        md("""
            # Focus
            - fix the vulnerabilities
            - migrate the build
            # Parked
            - 1135 fix token refresh race
              left off: retry loop
            - 1129 password reset flow
              waiting on: review
            - tidy logging config
              left off: half done
            # Quick
            - merge 1129 ~3m
            - reply to Sam
            """),
        ["parked 1135 fix token refresh race"],
        id="park with a note",
    ),
    pytest.param(
        PLAIN,
        ("shelve",),
        md("""
            # Parked
            - 1135 fix token refresh race
            - 1129 password reset flow
              waiting on: review
            - tidy logging config
              left off: half done
            """),
        ["parked 1135 fix token refresh race"],
        id="park without one",
    ),
    pytest.param(
        PLAIN,
        ("wait CI",),
        md("""
            # Parked
            - 1135 fix token refresh race
              waiting on: CI
            - 1129 password reset flow
              waiting on: review
            - tidy logging config
              left off: half done
            """),
        ["1135 fix token refresh race is waiting on CI"],
        id="wait",
    ),
    pytest.param(
        FULL,
        ("done",),
        md("""
            # Focus
            - fix the vulnerabilities
            - migrate the build
            # Parked
            - 1129 password reset flow
              waiting on: review
            - tidy logging config
              left off: half done
            # Quick
            - merge 1129 ~3m
            - reply to Sam
            """),
        ["finished 1135 fix token refresh race"],
        id="done finishes the active task",
    ),
    pytest.param(
        PLAIN,
        ("s TIDY",),
        md("""
            # Active
            - tidy logging config
            # Parked
            - 1135 fix token refresh race
            - 1129 password reset flow
              waiting on: review
            """),
        [
            "switched to tidy logging config · parked 1135 fix token refresh race"
            " · left off: half done"
        ],
        id="switch by title parks the active task",
    ),
    pytest.param(
        IDLE,
        ("do 1",),
        md("""
            # Active
            - 1129 password reset flow
            # Parked
            - tidy logging config
              left off: half done
            """),
        ["switched to 1129 password reset flow · was waiting on review"],
        id="switch from idle says what it was waiting on",
    ),
    pytest.param(
        PLAIN,
        ("new fix the build", "s 3", "park"),
        md("""
            # Parked
            - fix the build
            - 1135 fix token refresh race
            - 1129 password reset flow
              waiting on: review
            - tidy logging config
              left off: half done
            """),
        [
            "added fix the build to the queue as 3 · s 3 to start it",
            "switched to fix the build · parked 1135 fix token refresh race",
            "parked fix the build",
        ],
        id="a queued task starts by its row and parks on top",
    ),
    pytest.param(
        EMPTY,
        ("Focus fix the vulnerabilities",),
        md("""
            # Focus
            - fix the vulnerabilities
            """),
        ["focusing on fix the vulnerabilities"],
        id="focus adds a goal",
    ),
    pytest.param(
        md("""
            # Focus
            - ship phase 2
            - migrate
            """),
        ("unfocus 2",),
        md("""
            # Focus
            - ship phase 2
            """),
        ["unfocused migrate"],
        id="unfocus 2 is row 2, not the goal with a 2 in it",
    ),
    pytest.param(
        QUICK,
        ("q review #415 ~1h",),
        md("""
            # Active
            - 1135 fix token refresh race
            # Quick
            - merge 1129 ~3m
            - review #415 ~1h
            - reply to Sam
            """),
        ["added review #415 ~1h to quick"],
        id="quick adds smallest first, unsized last",
    ),
    pytest.param(
        md("""
            # Active
            - 1135 fix token refresh race
            # Quick
            - review Q2 roadmap ~3m
            - reply to Sam
            """),
        ("tick q2",),
        md("""
            # Active
            - 1135 fix token refresh race
            # Quick
            - review Q2 roadmap ~3m
            """),
        ["finished reply to Sam"],
        id="done q2 is Quick row 2, not the title with Q2 in it",
    ),
    pytest.param(
        md("""
            # Active
            - 1135 fix token refresh race
            # Parked
            - 1129 password reset flow
              waiting on: review
            - bump deps
              - [x] a
              - [ ] b
              queued
            """),
        ("x 2",),
        md("""
            # Active
            - 1135 fix token refresh race
            # Parked
            - 1129 password reset flow
              waiting on: review
            """),
        ["finished bump deps · 1 step not done"],
        id="done 2 finishes a queue row and says what was left",
    ),
    pytest.param(
        FULL,
        ("RM 2", "rm Q1", "rm f2"),
        md("""
            # Active
            - 1135 fix token refresh race
            # Focus
            - fix the vulnerabilities
            # Parked
            - 1129 password reset flow
              waiting on: review
            # Quick
            - reply to Sam
            """),
        [
            "removed tidy logging config from the queue",
            "removed merge 1129 ~3m from quick",
            "unfocused migrate the build",
        ],
        id="rm takes a row off its card",
    ),
    pytest.param(
        QUICK,
        ("s q2",),
        md("""
            # Active
            - reply to Sam
              home: quick
            # Parked
            - 1135 fix token refresh race
            # Quick
            - merge 1129 ~3m
            """),
        ["switched to reply to Sam · parked 1135 fix token refresh race"],
        id="a quick item switched to remembers its home",
    ),
    pytest.param(
        QUICK,
        ("s q2", "new x", "park"),
        md("""
            # Parked
            - 1135 fix token refresh race
            - x
              queued
            # Quick
            - merge 1129 ~3m
            - reply to Sam
            """),
        [
            "switched to reply to Sam · parked 1135 fix token refresh race",
            "added x to the queue as 2 · s 2 to start it",
            "put reply to Sam back in quick",
        ],
        id="parked plain, it goes back to quick",
    ),
    pytest.param(
        QUICK,
        ("s q2", "wait Sam's answer"),
        md("""
            # Parked
            - reply to Sam
              waiting on: Sam's answer
            - 1135 fix token refresh race
            # Quick
            - merge 1129 ~3m
            """),
        [
            "switched to reply to Sam · parked 1135 fix token refresh race",
            "reply to Sam is waiting on Sam's answer",
        ],
        id="parked with a note, it goes to the queue",
    ),
    pytest.param(
        QUICK,
        ("s q2", "step find the notes", "park"),
        md("""
            # Parked
            - reply to Sam
              - [ ] find the notes
            - 1135 fix token refresh race
            # Quick
            - merge 1129 ~3m
            """),
        [
            "switched to reply to Sam · parked 1135 fix token refresh race",
            "added step 1: find the notes · it's a task now, not a quick item",
            "parked reply to Sam",
        ],
        id="given a step, it is a task and parks in the queue",
    ),
    pytest.param(
        md("""
            # Parked
            - review Q2 roadmap
            # Quick
            - q2 budget ~3m
            - reply to Sam
            """),
        ("s Q2",),
        md("""
            # Active
            - reply to Sam
              home: quick
            # Parked
            - review Q2 roadmap
            # Quick
            - q2 budget ~3m
            """),
        ["switched to reply to Sam"],
        id="s Q2 is Quick row 2, whatever the titles say",
    ),
    pytest.param(
        md("""
            # Parked
            - ship 2
            - tidy logging config
              left off: half done
            # Quick
            - merge 2
            """),
        ("s 2",),
        md("""
            # Active
            - tidy logging config
            # Parked
            - ship 2
            # Quick
            - merge 2
            """),
        ["switched to tidy logging config · left off: half done"],
        id="s 2 is queue row 2, whatever the titles say",
    ),
    pytest.param(
        PLAIN,
        ("step reproduce it", "step rerun CI", "done", "done", "done"),
        md("""
            # Parked
            - 1129 password reset flow
              waiting on: review
            - tidy logging config
              left off: half done
            """),
        [
            "added step 1: reproduce it",
            "added step 2: rerun CI",
            "done: reproduce it · next: rerun CI · 2/2",
            "done: rerun CI · all 2 steps done · done again to finish 1135 fix token refresh race",
            "finished 1135 fix token refresh race",
        ],
        id="done ticks steps in order, and the last takes a second done",
    ),
    pytest.param(
        PLAIN,
        ("step a", "step b", ">", "done", "skip"),
        md("""
            # Active
            - 1135 fix token refresh race
              - [-] a
              - [x] b
            # Parked
            - 1129 password reset flow
              waiting on: review
            - tidy logging config
              left off: half done
            """),
        [
            "added step 1: a",
            "added step 2: b",
            "skipped: a · next: b · 2/2",
            "done: b · back to skipped: a",
            "skipped again: a · only skipped steps left · done to finish anyway",
        ],
        id="a skipped step comes back round, and skipped again is left",
    ),
    pytest.param(
        md("""
            # Active
            - 1135 fix token refresh race
              - [-] a
              - [x] b
            """),
        ("skip", "done"),
        "",
        [
            "refused: nothing to skip · only skipped steps left · done to finish anyway",
            "finished 1135 fix token refresh race · 1 step skipped",
        ],
        id="with only left steps, skip is refused and done finishes",
    ),
    pytest.param(
        PLAIN,
        ("step a", "step b", "skip", "done", "done"),
        md("""
            # Active
            - 1135 fix token refresh race
              - [x] a
              - [x] b
            # Parked
            - 1129 password reset flow
              waiting on: review
            - tidy logging config
              left off: half done
            """),
        [
            "added step 1: a",
            "added step 2: b",
            "skipped: a · next: b · 2/2",
            "done: b · back to skipped: a",
            "done: a · all 2 steps done · done again to finish 1135 fix token refresh race",
        ],
        id="a skipped step that comes back can be done",
    ),
    pytest.param(
        PLAIN,
        ("step a", "step b", "finish"),
        md("""
            # Parked
            - 1129 password reset flow
              waiting on: review
            - tidy logging config
              left off: half done
            """),
        [
            "added step 1: a",
            "added step 2: b",
            "finished 1135 fix token refresh race · 2 steps not done",
        ],
        id="finish finishes early and says what was left",
    ),
    pytest.param(
        PLAIN,
        ("step a", "done", "skip"),
        md("""
            # Active
            - 1135 fix token refresh race
              - [x] a
            # Parked
            - 1129 password reset flow
              waiting on: review
            - tidy logging config
              left off: half done
            """),
        [
            "added step 1: a",
            "done: a · the step is done · done again to finish 1135 fix token refresh race",
            "refused: nothing to skip · the step is done"
            " · done again to finish 1135 fix token refresh race",
        ],
        id="one step reads well",
    ),
    pytest.param(
        md("""
            # Active
            - fix the build *
            # Parked
            - tidy logging config
              left off: half done
            """),
        ("step a", "step b", "done", "park", "new x", "s 1", "done", "park", "s 1"),
        md("""
            # Active
            - fix the build *
              - [x] a
              - [x] b
            # Parked
            - tidy logging config
              left off: half done
            - x
              queued
            """),
        [
            "added step 1: a",
            "added step 2: b",
            "done: a · next: b · 2/2",
            "parked fix the build",
            "added x to the queue as 3 · s 3 to start it",
            "switched to fix the build · on b · 2/2",
            "done: b · all 2 steps done · done again to finish fix the build",
            "parked fix the build",
            "switched to fix the build · all 2 steps done",
        ],
        id="parking and coming back keeps the steps, the place and the star",
    ),
    pytest.param(
        md("""
            # Parked
            - tidy logging config
            """),
        ("fix the build ~1h *", "+ ship it  * ", "new tidy up * *", "star ship the thing ~1h"),
        md("""
            # Parked
            - ship the thing ~1h *
              queued
            - tidy up *
              queued
            - ship it *
              queued
            - fix the build ~1h *
              queued
            - tidy logging config
            """),
        [
            "added fix the build ~1h to the queue as 1, starred · s 1 to start it",
            "added ship it to the queue as 1, starred · s 1 to start it",
            "added tidy up to the queue as 1, starred · s 1 to start it",
            "added ship the thing ~1h to the queue as 1, starred · s 1 to start it",
        ],
        id="a lone star at the end adds a starred task on top",
    ),
    pytest.param(
        EMPTY,
        ("new fix * now", "new fix*"),
        md("""
            # Parked
            - fix * now
              queued
            - fix*
              queued
            """),
        [
            "added fix * now to the queue as 1 · s 1 to start it",
            "added fix* to the queue as 2 · s 2 to start it",
        ],
        id="a star that isn't the last word stays in the title",
    ),
    pytest.param(
        md("""
            # Active
            - 1135 fix token refresh race
            # Parked
            - 1129 reset flow *
              waiting on: review
            - tidy logging config
              left off: half done
            - ticket 2
              queued
            """),
        ("STAR 2",),
        md("""
            # Active
            - 1135 fix token refresh race
            # Parked
            - tidy logging config *
              left off: half done
            - 1129 reset flow *
              waiting on: review
            - ticket 2
              queued
            """),
        ["starred tidy logging config"],
        id="starring a row moves it to the top",
    ),
    pytest.param(
        md("""
            # Active
            - 1135 fix token refresh race
            """),
        ("star",),
        md("""
            # Active
            - 1135 fix token refresh race *
            """),
        ["starred 1135 fix token refresh race"],
        id="star alone stars the active task",
    ),
    pytest.param(
        md("""
            # Active
            - 1135 fix token refresh race *
            """),
        ("unstar",),
        md("""
            # Active
            - 1135 fix token refresh race
            """),
        ["unstarred 1135 fix token refresh race"],
        id="unstar alone takes it off",
    ),
    pytest.param(
        md("""
            # Parked
            - tidy logging config
            - 1129 reset flow *
              waiting on: review
            - bump deps *
            """),
        ("unstar 2",),
        md("""
            # Parked
            - tidy logging config
            - 1129 reset flow
              waiting on: review
            - bump deps *
            """),
        ["unstarred 1129 reset flow"],
        id="unstar leaves the row where it is",
    ),
    pytest.param(
        md("""
            # Active
            - fix the build *
            """),
        ("done",),
        "",
        ["finished fix the build"],
        id="done takes the star with the task",
    ),
    pytest.param(
        md("""
            # Active
            - fix the build *
            """),
        ("finish",),
        "",
        ["finished fix the build"],
        id="finish takes the star with the task",
    ),
    pytest.param(
        EMPTY,
        ("q tidy * *", "s q1", "park half done"),
        md("""
            # Parked
            - tidy
              left off: half done
            """),
        ["added tidy to quick", "switched to tidy", "parked tidy"],
        id="a quick item is never starred",
    ),
    pytest.param(
        md("""
            # Active
            - 1135 fix token refresh race
            # Today 2026-10-18
            - 17:30-18:30 run !
            """),
        ("deep work 2pm for 90m",),
        md("""
            # Active
            - 1135 fix token refresh race
            # Today 2026-10-18
            - 14:00-15:30 deep work
            - 17:30-18:30 run !
            """),
        ["planned deep work 14:00-15:30"],
        id="a block is planned, not started",
    ),
    pytest.param(
        EMPTY,
        ("call dentist 3pm", "lunch for 1h", "deep work 2pm for 1.5h", "call 25pm for 1h"),
        md("""
            # Parked
            - call dentist 3pm
              queued
            - lunch for 1h
              queued
            - deep work 2pm for 1.5h
              queued
            - call 25pm for 1h
              queued
            """),
        [
            "added call dentist 3pm to the queue as 1 · s 1 to start it",
            "added lunch for 1h to the queue as 2 · s 2 to start it",
            "added deep work 2pm for 1.5h to the queue as 3 · s 3 to start it",
            "added call 25pm for 1h to the queue as 4 · s 4 to start it",
        ],
        id="without a time and a length it's a task",
    ),
    pytest.param(
        PLANNED,
        ("call 2:30pm for 30m",),
        md("""
            # Today 2026-10-18
            - 14:00-14:30 deep work
            - 14:30-15:00 call
            - 15:00-15:30 deep work
            - 17:30-18:30 run !
            """),
        ["planned call 14:30-15:00 · trims deep work"],
        id="a newer block splits the one it lands in",
    ),
    pytest.param(
        PLANNED,
        ("call 3pm for 1h",),
        md("""
            # Today 2026-10-18
            - 14:00-15:00 deep work
            - 15:00-16:00 call
            - 17:30-18:30 run !
            """),
        ["planned call 15:00-16:00 · trims deep work"],
        id="or trims its end",
    ),
    pytest.param(
        PLANNED,
        ("call 1pm for 1h30m",),
        md("""
            # Today 2026-10-18
            - 13:00-14:30 call
            - 14:30-15:30 deep work
            - 17:30-18:30 run !
            """),
        ["planned call 13:00-14:30 · trims deep work"],
        id="or its start",
    ),
    pytest.param(
        PLANNED,
        ("planning 1:30pm for 3h",),
        md("""
            # Today 2026-10-18
            - 13:30-16:30 planning
            - 17:30-18:30 run !
            """),
        ["planned planning 13:30-16:30 · replaces deep work"],
        id="or replaces it",
    ),
    pytest.param(
        PLANNED,
        ("Deep work 2pm for 1h",),
        md("""
            # Today 2026-10-18
            - 14:00-15:00 Deep work
            - 15:00-15:30 deep work
            - 17:30-18:30 run !
            """),
        ["planned Deep work 14:00-15:00 · trims deep work"],
        id="the same name is cut back like any other",
    ),
    pytest.param(
        PLANNED,
        ("call 3:30pm for 1h",),
        md("""
            # Today 2026-10-18
            - 14:00-15:30 deep work
            - 15:30-16:30 call
            - 17:30-18:30 run !
            """),
        ["planned call 15:30-16:30"],
        id="blocks that only touch are left alone",
    ),
    pytest.param(
        PLANNED,
        ("long 3pm for 3h", "call 6pm for 1h", "! 2pm for 1h", "call 9 for 3h"),
        UNCHANGED,
        [
            "refused: run must happen: unblock it first",
            "refused: run must happen: unblock it first",
            "refused: what's the block for? its name goes first",
            "refused: from 21:00, that runs past midnight",
        ],
        id="a block over a must block is refused whole",
    ),
    pytest.param(
        PLANNED,
        ("call 2:30pm for 30m", "unblock deep", "unblock 3"),
        md("""
            # Today 2026-10-18
            - 14:00-14:30 deep work
            - 14:30-15:00 call
            - 17:30-18:30 run !
            """),
        [
            "planned call 14:30-15:00 · trims deep work",
            "refused: 'deep' matches 2: 1 deep work 14:00-14:30, 3 deep work 15:00-15:30",
            "unblocked deep work 15:00-15:30",
        ],
        id="a split block is unblocked by number",
    ),
    pytest.param(
        md("""
            # Today 2026-10-17
            - 14:00-15:30 deep work
            """),
        ("unblock 1", "review 2:30pm for 1h"),
        md("""
            # Today 2026-10-18
            - 14:30-15:30 review
            """),
        ["refused: nothing is planned today", "planned review 14:30-15:30"],
        id="yesterday's plan is stale",
    ),
    pytest.param(
        PLANNED,
        ("unblock 2",),
        md("""
            # Today 2026-10-18
            - 14:00-15:30 deep work
            """),
        ["unblocked run 17:30-18:30 · must happen today"],
        id="unblock by number, in time order",
    ),
    pytest.param(
        PLANNED,
        ("unblock deep", "unblock 3"),
        md("""
            # Today 2026-10-18
            - 17:30-18:30 run !
            """),
        ["unblocked deep work 14:00-15:30", "refused: no block today matches '3'"],
        id="unblock by name",
    ),
    pytest.param(
        EMPTY,
        ("park", "done", "step a", "star", "*", "new ~1h *"),
        UNCHANGED,
        [
            "refused: nothing is active",
            "refused: nothing is active",
            "refused: nothing is active",
            "refused: no active task to star: give a row, for example star 2",
            "refused: a task needs a title",
            "refused: a task needs a title",
        ],
        id="refused with nothing there",
    ),
    pytest.param(
        PLAIN,
        (
            "new",
            "~5m",
            "wait",
            "switch",
            "s nope",
            "s ²",
            "s q0000001",
            "quick ~5m",
            "done tidy",
            "done 1129",
            "done q1",
            "s q1",
            "s 3",
            "s 0",
            "focus",
            "unfocus",
            "step",
            "skip",
            "skip it",
            "finish now",
            "rm fix",
            "rm 3",
            "rm q1",
            "rm f1",
            "star 9",
            "unstar 9",
            "unstar now",
        ),
        UNCHANGED,
        [
            "refused: a task needs a title",
            "refused: a task needs a title",
            "refused: wait on what?",
            "refused: switch to what?",
            "refused: no task matches 'nope'",
            "refused: no task matches '²'",
            "refused: there's no q0000001 in quick",
            "refused: quick what? for example: quick merge 1129 ~3m",
            "refused: done ticks the current step; done 2 or done q2 finishes a row",
            "refused: there's no 1129 in the queue",
            "refused: there's no q1 in quick",
            "refused: there's no q1 in quick",
            "refused: there's no 3 in the queue",
            "refused: there's no 0 in the queue",
            "refused: focus on what?",
            "refused: unfocus which? its number or name",
            "refused: step what? for example: step rerun CI with trace",
            "refused: no steps to skip · step <text> adds one",
            "refused: skip moves past the current step: type just skip",
            "refused: finish finishes the active task: type just finish",
            "refused: rm 1, f1 or q1",
            "refused: there's no 3 in the queue",
            "refused: there's no q1 in quick",
            "refused: no focus matches '1'",
            "refused: there's no 9 in the queue",
            "refused: there's no 9 in the queue",
            "refused: unstar a row: unstar 2",
        ],
        id="refused: what's typed doesn't fit",
    ),
    pytest.param(
        FULL,
        ("done f1", "focus Migrate the build"),
        UNCHANGED,
        [
            "refused: done ticks the current step; done 2 or done q2 finishes a row",
            "refused: already focusing on Migrate the build",
        ],
        id="refused: focus",
    ),
    pytest.param(
        md("""
            # Focus
            - a
            - b
            - c
            - d
            - e
            - f
            - g
            - h
            """),
        ("focus a ninth",),
        UNCHANGED,
        ["refused: focus is full: unfocus one first, by number or name"],
        id="refused: focus is full",
    ),
    pytest.param(
        md("""
            # Parked
            - same
            - same
            """),
        ("s same",),
        UNCHANGED,
        ["refused: 'same' matches 2: 1 same, 2 same"],
        id="refused: a title that matches two",
    ),
    pytest.param(
        md("""
            # Active
            - merge 1129 ~3m
              home: quick
            """),
        ("star",),
        UNCHANGED,
        ["refused: no active task to star: give a row, for example star 2"],
        id="refused: a quick item can't be starred",
    ),
    pytest.param(
        PLAIN,
        (f"s {'9' * 5000}",),
        UNCHANGED,
        [f"refused: there's no {'9' * 5000} in the queue"],
        id="refused: a number too long to convert",
    ),
    block("deep work 2pm for 1h30m", "14:00-15:30", "deep work"),
    block("deep work for 90m 2pm", "14:00-15:30", "deep work"),  # either order
    block("standup 10 for 15m", "10:00-10:15", "standup"),  # the next 10
    block("standup 9 for 15m", "21:00-21:15", "standup"),  # 9:00 has gone
    block("review 9am for 30m", "09:00-09:30", "review"),  # gone, but it said am
    block("early 09:00 for 30m", "09:00-09:30", "early"),
    block("lunch 12 for 1h", "12:00-13:00", "lunch"),
    block("gym 18:30 for 1h", "18:30-19:30", "gym"),
    block("lunch noon for 1h", "12:00-13:00", "lunch"),  # a time looked up by name
    block("run 5:30PM for 1h !", "17:30-18:30", "run", must=True),
    # a name can't end in a lone !: tasks.md would read it as must
    block("run !! 5:30pm for 1h", "17:30-18:30", "run", must=True),
    block("ship it! 4pm for 1h", "16:00-17:00", "ship it!"),
    # it reads back from tasks.md as a name, not a length
    block("30m review 2pm for 1h", "14:00-15:00", "30m review"),
]


@pytest.mark.parametrize(("before", "lines", "after", "said"), FLOWS)
def test_typed_lines(
    before: str, lines: tuple[str, ...], after: str | None, said: list[str]
) -> None:
    assert play(before, lines)[:2] == (before if after is None else after, said)


@pytest.mark.parametrize(
    ("before", "line", "history"),
    [
        (FULL, "new fix the build", ["added | fix the build | to the queue"]),
        (FULL, "q review #415 ~1h", ["added | review #415 | ~1h"]),
        (FULL, "park retry loop", ["parked | 1135 fix token refresh race | left off: retry loop"]),
        (FULL, "pause", ["parked | 1135 fix token refresh race"]),
        (FULL, "wait CI", ["waiting | 1135 fix token refresh race | on CI"]),
        (FULL, "done", ["finished | 1135 fix token refresh race"]),
        (FULL, "s tidy", ["parked | 1135 fix token refresh race", "resumed | tidy logging config"]),
        (FULL, "focus ship", ["focused | ship"]),
        (FULL, "unfocus 2", ["unfocused | migrate the build"]),
        (FULL, "done q1", ["crossed | merge 1129"]),
        (
            "# Active\n- fix\n# Parked\n- bump deps\n  - [x] a\n  - [ ] b\n  queued\n",
            "x 1",
            ["crossed | bump deps | 1 step not done"],
        ),
        (FULL, "rm 2", ["removed | tidy logging config | from the queue"]),
        (FULL, "rm q1", ["removed | merge 1129 | from quick"]),
        (FULL, "star 2", ["starred | tidy logging config"]),
        (FULL, "star", ["starred | 1135 fix token refresh race"]),
        ("# Parked\n- bump deps *\n", "unstar 1", ["unstarred | bump deps"]),
        (PLANNED, "call 2:30pm for 30m", ["planned | call | 14:30-15:00"]),
        (PLANNED, "unblock 2", ["unplanned | run | 17:30-18:30"]),
        (FULL, "s nope", []),
    ],
)
def test_each_change_is_written_to_the_history(before: str, line: str, history: list[str]) -> None:
    assert play(before, (line,))[2] == history


@pytest.mark.parametrize(
    ("before", "text", "shown"),
    [
        (FULL, "rm 2", Preview(((0, 2),), "removes tidy logging config")),
        (FULL, "rm q9", Preview(((0, 2),), "there's no q9 in quick")),
        (FULL, "x 2", Preview(((0, 1),), "finishes tidy logging config")),
        (FULL, "tick q1", Preview(((0, 4),), "finishes merge 1129")),
        (FULL, "x 9", Preview(((0, 1),), "there's no 9 in the queue")),
        (FULL, "done", Preview(((0, 4),))),
        (EMPTY, "fix it * ", Preview(((7, 8),))),
        (EMPTY, "fix it * *", Preview(((7, 8), (9, 10)))),
        (EMPTY, "fix * it", Preview()),
        (EMPTY, "new fix it *", Preview(((0, 3), (11, 12)))),
        (EMPTY, "star fix", Preview(((0, 4),))),
        (EMPTY, "star fix *", Preview(((0, 4), (9, 10)))),
        (EMPTY, "quick tidy *", Preview(((0, 5),))),
        (PLANNED, "deep work 8am for 1h !", Preview(((10, 13), (14, 17), (18, 20), (21, 22)))),
        (PLANNED, "call for 30m 2:30pm", Preview(((5, 8), (9, 12), (13, 19)), "trims deep work")),
        (PLANNED, "plan 1pm for 3h", Preview(((5, 8), (9, 12), (13, 15)), "replaces deep work")),
        (
            PLANNED,
            "call 6pm for 1h",
            Preview(((5, 8), (9, 12), (13, 15)), "run must happen: unblock it first"),
        ),
        (PLANNED, "call dentist 3pm", Preview()),
        (PLANNED, "wait for Sam 3pm for 1h", Preview(((0, 4),))),
        (PLANNED, " what's next?", Preview((), "chief", to_agent=True)),
    ],
)
def test_the_preview_marks_what_was_picked_up_and_says_what_enter_will_do(
    before: str, text: str, shown: Preview
) -> None:
    lists = parse(before)
    assert isinstance(lists, Lists)
    assert replace(preview(text, WORDS, lists, NOW), plan=NoPlan()) == shown
