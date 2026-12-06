import json

import pytest

from app.core.herdr import (
    Answer,
    CommandLine,
    Gone,
    NoAnswer,
    NoHerdr,
    Reply,
    checked,
    marked,
    sent,
    unreached,
)


def failed(code: str, message: str) -> Answer:
    """herdr's failure: its JSON on stderr, with exit code 1."""
    return Answer(1, "", json.dumps({"error": {"code": code, "message": message}}))


def status(state: str) -> Answer:
    return Answer(0, json.dumps({"result": {"agent": {"agent_status": state}}}), "")


@pytest.mark.parametrize(
    ("reply", "said"),
    [
        (status("idle"), ""),
        (failed("agent_not_found", "x"), "chief isn't running"),
        (status("blocked"), "chief is waiting on a question in its pane"),
        # an unknown code: herdr's message, as one line, with JSON's escapes undone
        (
            failed("new_code", 'no {socket} at "C:\\h"\nrun herdr'),
            'chief: no {socket} at "C:\\h" run herdr',
        ),
        (Answer(3, "", "it crashed\n"), "chief: it crashed"),  # not herdr's JSON: as it is
        (Answer(3, "", ""), "chief: herdr exited with 3"),
        (NoAnswer(), "herdr didn't answer"),
        (Gone(), "restart glance: herdr can't be run"),
    ],
)
def test_herdrs_answer_to_a_check_becomes_a_sentence(reply: Reply, said: str) -> None:
    assert checked("chief", reply) == said


@pytest.mark.parametrize(
    ("reply", "said"),
    [
        (status("blocked"), ""),  # typed in all the same
        (failed("server_not_running", "x"), "herdr isn't running"),
        (NoAnswer(), "herdr didn't answer: check chief's pane before sending it again"),
        (Gone(), "restart glance: herdr can't be run"),
    ],
)
def test_herdrs_answer_to_a_line_becomes_a_sentence(reply: Reply, said: str) -> None:
    assert sent("chief", reply) == said


def test_a_line_is_marked_as_from_glance_but_a_slash_command_isnt() -> None:
    assert marked("move deep work") == "[via glance] move deep work"
    assert marked("/compact") == "/compact"


def test_a_line_that_cant_reach_the_agent_says_why() -> None:
    assert unreached("chief", NoHerdr()) == "chief isn't running: herdr isn't installed"
    assert unreached("chief", CommandLine()) == "lines for chief aren't sent from the command line"
