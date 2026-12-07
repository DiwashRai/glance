"""herdr: the process, with a Python script standing in for it, and what its answers mean."""

import json
import sys
from pathlib import Path

import pytest

from app.core.herdr import Answer, Gone, NoAnswer, Reply, checked, marked, sent
from app.herdr import Herdr

SCRIPT = """\
import json, sys
open({asked!r}, "a").write(json.dumps(sys.argv[1:]) + "\\n")
sys.stdout.write("out")
sys.stderr.write("err")
sys.exit(3)
"""


def test_herdr_process(tmp_path: Path) -> None:
    """A herdr that doesn't answer in time isn't tested here: that needs the real clock."""
    script = tmp_path / "herdr.py"
    asked = tmp_path / "asked.txt"
    script.write_text(SCRIPT.format(asked=str(asked)))
    herdr = Herdr((sys.executable, str(script)), check_s=10, send_s=10)
    assert herdr.check("chief") == Answer(3, "out", "err")
    assert herdr.send("chief", marked('say "hi" & wait')) == Answer(3, "out", "err")
    assert [json.loads(line) for line in asked.read_text().splitlines()] == [
        ["agent", "get", "chief"],
        ["agent", "prompt", "chief", '[via glance] say "hi" & wait'],  # one argument, as typed
    ]
    # Gone since start-up, or half-way through an update
    broken = tmp_path / "broken.exe"
    broken.write_bytes(b"")
    for program in (tmp_path / "gone.exe", broken):
        assert Herdr((str(program),)).send("chief", "hi") == Gone()


def failed(code: str, message: str) -> Answer:
    """herdr's failure: its JSON on stderr, with exit code 1."""
    return Answer(1, "", json.dumps({"error": {"code": code, "message": message}}))


def status(state: str) -> Answer:
    return Answer(0, json.dumps({"result": {"agent": {"agent_status": state}}}), "")


@pytest.mark.parametrize(
    ("reply", "to_a_check", "to_a_line"),
    [
        (status("idle"), "", ""),
        # a line is typed in all the same
        (status("blocked"), "chief is waiting on a question in its pane", ""),
        (failed("agent_not_found", "x"), "chief isn't running", "chief isn't running"),
        (failed("server_not_running", "x"), "herdr isn't running", "herdr isn't running"),
        # an unknown code: herdr's message, as one line, with JSON's escapes undone
        (
            failed("new_code", 'no {socket} at "C:\\h"\nrun herdr'),
            'chief: no {socket} at "C:\\h" run herdr',
            'chief: no {socket} at "C:\\h" run herdr',
        ),
        # not herdr's JSON: as it is
        (Answer(3, "", "it crashed\n"), "chief: it crashed", "chief: it crashed"),
        (Answer(3, "", ""), "chief: herdr exited with 3", "chief: herdr exited with 3"),
        (
            NoAnswer(),
            "herdr didn't answer",
            "herdr didn't answer: check chief's pane before sending it again",
        ),
        (Gone(), "restart glance: herdr can't be run", "restart glance: herdr can't be run"),
    ],
)
def test_herdr_reply(reply: Reply, to_a_check: str, to_a_line: str) -> None:
    assert (checked("chief", reply), sent("chief", reply)) == (to_a_check, to_a_line)
