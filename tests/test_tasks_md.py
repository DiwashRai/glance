from datetime import date, time

import pytest

from app.core.model import (
    Block,
    FromQuick,
    Idle,
    LeftOff,
    Lists,
    ParkedTask,
    Plan,
    Problem,
    Queued,
    Step,
    Task,
    Waiting,
)
from app.core.tasks_md import parse, render

EXAMPLE = """\
# Active
- Do ticket 1234
  - [x] reproduce it
  - [>] rerun CI with trace
  - [ ] compare node versions

# Focus
- Fix the vulnerabilities
- Migrate the build to uv

# Parked
- 1129 password reset flow
  waiting on: review
- Tidy logging config
  left off: half done on chore/logging
  - [-] ask in the channel
- 1087 onboarding docs ~2h

# Quick
- merge 1129 ~3m
- review #415 ~90m
- reply to Sam
"""

LISTS = Lists(
    Task(
        "Do ticket 1234",
        steps=(
            Step("reproduce it", "done"),
            Step("rerun CI with trace", "skipped"),
            Step("compare node versions"),
        ),
    ),
    (
        ParkedTask(Task("1129 password reset flow"), Waiting("review")),
        ParkedTask(
            Task("Tidy logging config", steps=(Step("ask in the channel", "left"),)),
            LeftOff("half done on chore/logging"),
        ),
        ParkedTask(Task("1087 onboarding docs", 120), LeftOff()),
    ),
    ("Fix the vulnerabilities", "Migrate the build to uv"),
    (
        Task("merge 1129", 3),
        Task("review #415", 90),
        Task("reply to Sam"),
    ),
)
PLANNED = Lists(
    plan=Plan(
        date(2026, 10, 18),
        (
            Block(time(14), time(15, 30), "deep work"),
            Block(time(17, 30), time(18, 30), "run", must=True),
        ),
    )
)
ODD = f"a{chr(0x2028)}b{chr(0x0C)}c"  # characters str.splitlines() would split on


@pytest.mark.parametrize(
    ("text", "lists"),
    [
        (EXAMPLE, LISTS),
        ("# Active\n\n# Focus\n\n# Parked\n\n# Quick\n", Lists()),
        (f"# Active\n- {ODD}\n\n# Focus\n\n# Parked\n\n# Quick\n", Lists(Task(ODD), ())),
        (
            "# Active\n- reply ~5m\n  home: quick\n\n# Focus\n\n# Parked\n\n# Quick\n",
            Lists(FromQuick(Task("reply", 5))),
        ),
        (
            "# Active\n- fix ~1h *\n  - [ ] s\n\n# Focus\n\n# Parked\n\n# Quick\n",
            Lists(Task("fix", 60, (Step("s"),), starred=True)),
        ),
        (
            "# Active\n\n# Focus\n\n# Parked\n- a *\n  waiting on: Sam\n\n# Quick\n",
            Lists(parked=(ParkedTask(Task("a", starred=True), Waiting("Sam")),)),
        ),
        (  # a size after a `*` keeps it in the title, and a star can follow the size
            "# Active\n\n# Focus\n\n# Parked\n- a * ~1h\n  queued\n- b * ~1h *\n\n# Quick\n",
            Lists(
                parked=(
                    ParkedTask(Task("a *", 60), Queued()),
                    ParkedTask(Task("b *", 60, starred=True), LeftOff()),
                )
            ),
        ),
        (
            "# Active\n\n# Focus\n\n# Parked\n\n# Quick\n\n"
            "# Today 2026-10-18\n- 14:00-15:30 deep work\n- 17:30-18:30 run !\n",
            PLANNED,
        ),
        (  # only tasks have stars: a goal or a block may end in one, and "a*" isn't one
            "# Active\n- a*\n\n# Focus\n- b *\n\n# Parked\n\n# Quick\n",
            Lists(Task("a*"), focus=("b *",)),
        ),
    ],
)
def test_round_trips_exactly(text: str, lists: Lists) -> None:
    assert parse(text) == lists
    assert render(lists) == text


@pytest.mark.parametrize(
    ("text", "lists"),
    [
        (
            "# Parked\r\n\r\n- Same\r\n- Same  \r\n\r\n# Active\r\n",
            Lists(
                Idle(), (ParkedTask(Task("Same"), LeftOff()), ParkedTask(Task("Same"), LeftOff()))
            ),
        ),
        (
            "# Parked\n- a\n  Waiting On: CI\n",
            Lists(Idle(), (ParkedTask(Task("a"), Waiting("CI")),)),
        ),
        ("# Parked\n- a\n  left off:\n", Lists(Idle(), (ParkedTask(Task("a"), LeftOff()),))),
        (  # steps before the note, and [X] as some editors write it
            "# Parked\n- a\n  - [X] s\n  waiting on: CI\n",
            Lists(parked=(ParkedTask(Task("a", steps=(Step("s", "done"),)), Waiting("CI")),)),
        ),
        ("# Parked\n- a * *\n", Lists(parked=(ParkedTask(Task("a", starred=True), LeftOff()),))),
        # a plan in any order, with any spaces or tabs
        ("# Today 2026-10-18\n- 17:30-18:30  \trun !\n- 14:00-15:30\tdeep work\n", PLANNED),
    ],
)
def test_reads_hand_edits_leniently(text: str, lists: Lists) -> None:
    assert parse(text) == lists


@pytest.mark.parametrize(
    ("text", "line", "message"),
    [
        ("hello\n# Active\n", 1, "text before the first heading"),
        ("# Active\n# Later\n", 2, "unknown heading '# Later'"),
        ("# Active\n# Active\n", 2, "'# Active' appears twice"),
        ("# Active\n- a\n- b\n", 3, "only one task can be active"),
        (
            "# Active\n- a\n  left off: x\n",
            3,
            "the active task can only have steps or 'home: quick'",
        ),
        ("# Active\n- a\n  - [ ] s\n  home: quick\n", 4, "a quick item can't have steps"),
        ("# Parked\n- a\n  - [ ] parent\n    - [x] child\n", 4, "a step goes two spaces in"),
        ("# Parked\n- a\n\t- [ ] s\n", 3, "indent with two spaces, not a tab"),
        ("# Quick\n- a\n  left off: x\n", 3, "a quick item can't have a note"),
        ("# Quick\n- ~5m\n", 2, "a task needs a title"),
        ("# Parked\n  left off: x\n", 2, "a note goes on its own line under a parked task"),
        ("# Parked\n- a\n  something else\n", 3, "a note starts with 'waiting on:'"),
        ("# Parked\n- a\n  waiting on:\n", 3, "waiting on what?"),
        ("# Parked\n- a\n  - [?] step\n", 3, "a step looks like '- [ ] text'"),
        ("# Quick\n- a\n  - [ ] step\n", 3, "a quick item can't have steps"),
        ("# Active\n- a\n  home: quick\n  - [ ] step\n", 4, "a quick item can't have steps"),
        ("# Parked\n-   \n", 2, "a task needs a title"),
        ("# Parked\n* a\n", 2, "glance can't read this line"),
        (f"# Focus\n{'- a\n' * 9}", 10, "focus holds at most 8"),
        ("# Focus\n- a\n  left off: x\n", 3, "a focus can't have a note"),
        ("# Parked\n- *\n", 2, "a task needs a title"),
        ("# Parked\n- ~5m *\n", 2, "a task needs a title"),
        ("# Today\n", 1, "the date goes after Today, like '# Today 2026-10-18'"),
        ("# Today 2026-02-30\n", 1, "2026-02-30 isn't a real date"),
        ("# Today 2026-10-18\n# Today 2026-10-18\n", 2, "'# Today' appears twice"),
        ("# Today 2026-10-18\n- 14:00 1h deep work\n", 2, "a block starts with its times"),
        # by hand, an overlap is a mistake: it isn't cut back like a typed block
        ("# Today 2026-10-18\n- 14:00-15:00 a\n- 14:30-16:00 b\n", 3, "that overlaps 14:00-15:00"),
        ("# Today 2026-10-18\n- 14:00-15:00 a\n  left off: x\n", 3, "a block can't have a note"),
    ],
)
def test_refuses_what_it_cant_read_with_the_line(text: str, line: int, message: str) -> None:
    match parse(text):
        case Problem() as problem:
            assert problem.line == line
            assert problem.message.startswith(message)
        case Lists() as lists:
            pytest.fail(f"expected a problem, got {lists}")
