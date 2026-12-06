"""The edge to herdr, with a fake herdr: a Python script that answers the way herdr would."""

import sys
from pathlib import Path

from app.core.herdr import Answer, Gone, marked
from app.herdr import Herdr


def test_herdrs_answer_comes_back_as_it_was(tmp_path: Path) -> None:
    """A herdr that doesn't answer in time isn't tested here: that needs the real clock."""
    script = tmp_path / "herdr.py"
    script.write_text("import sys\nsys.stdout.write('out')\nsys.stderr.write('err')\nsys.exit(3)")
    herdr = Herdr((sys.executable, str(script)), check_s=10, send_s=10)
    assert herdr.check("chief") == Answer(3, "out", "err")


def test_a_line_goes_to_the_agent_as_given(tmp_path: Path) -> None:
    script = tmp_path / "herdr.py"
    typed = tmp_path / "typed.txt"
    script.write_text(
        f"import sys\nopen({str(typed)!r}, 'a').write(' '.join(sys.argv[1:]) + '\\n')"
    )
    herdr = Herdr((sys.executable, str(script)), check_s=10, send_s=10)
    assert herdr.send("chief", marked("move deep work")) == Answer(0, "", "")
    assert herdr.check("chief") == Answer(0, "", "")
    said = ["agent prompt chief [via glance] move deep work", "agent get chief"]
    assert typed.read_text().splitlines() == said


def test_a_herdr_that_cant_be_run_is_gone(tmp_path: Path) -> None:
    """Gone since start-up, or half-way through an update."""
    broken = tmp_path / "broken.exe"
    broken.write_bytes(b"")
    for program in (tmp_path / "gone.exe", broken):
        assert Herdr((str(program),)).send("chief", "hi") == Gone()
