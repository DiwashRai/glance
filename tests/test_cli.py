from datetime import date, datetime, timedelta, timezone

from app.core.cli import (
    Exit,
    RunLine,
    ShowLists,
    Tell,
    listed,
    misuse,
    opened,
    ran,
    sender,
    skill_shown,
    tell,
)
from app.core.commands import Rejected
from app.core.listing import listing
from app.core.model import CommandWords, Lists
from app.core.session import Outcome
from app.core.skill import skill

NOW = datetime(2026, 10, 19, 9, 58, 40, 123456, tzinfo=timezone(timedelta(hours=1)))
LISTS = Lists()


def test_the_arguments_are_checked() -> None:
    assert sender(" chief ") == "chief"
    assert sender(" ") == Rejected("give your name, like chief")
    assert misuse(skill_asked=True, line="quick x") == "--skill takes no line"
    assert misuse(skill_asked=True, line="") is None
    assert misuse(skill_asked=False, line="quick x") is None


def test_the_skill_and_the_lists_go_to_stdout() -> None:
    assert skill_shown(CommandWords()) == Exit(0, skill(CommandWords()))
    assert listed(LISTS, NOW.date()) == Exit(0, listing(LISTS, date(2026, 10, 19)))


def test_a_message_is_one_line_or_says_why_not() -> None:
    assert tell("chief", "notes are\n ready", NOW) == Tell(
        "20261019-095840123456-chief.txt", "notes are ready"
    )
    assert tell("chief", " ", NOW) == Exit(1, "a message needs some text")


def test_after_opening_a_problem_stops_everything_and_no_line_lists() -> None:
    assert opened(Outcome(LISTS, problem="tasks.md line 3: no"), "") == Exit(
        1, "tasks.md line 3: no"
    )
    assert opened(Outcome(LISTS), "  ") == ShowLists(LISTS)
    assert opened(Outcome(LISTS), "new c") == RunLine("new c")


def test_a_line_that_ran_goes_to_stdout_and_a_refused_one_to_stderr() -> None:
    assert ran(Outcome(LISTS, "added c", accepted=True)) == Exit(0, "added c")
    assert ran(Outcome(LISTS, "nothing is active")) == Exit(1, "nothing is active")
    assert ran(Outcome(LISTS, "", problem="tasks.md changed")) == Exit(1, "tasks.md changed")
