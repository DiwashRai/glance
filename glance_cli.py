"""glance on the command line, for the owner's agents (and the owner). Usage:

    glance                       the lists, numbered the way commands count them
    glance '<line>'              runs a line as if it were typed into the overlay
    glance --from NAME '<text>'  leaves the owner a message, shown until they clear it
    glance --skill               how to use it, for an agent
    glance --config PATH         another config file, before or after any of those

It goes through the same controller as the overlay: the same checks, saved to tasks.md and
logged to events.log the same way. It runs beside the app, which notices the change.
"""

from __future__ import annotations

import argparse
import io
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

from app.config import default_config, load_settings
from app.controller import Controller
from app.core.cli import (
    LEFT,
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
from app.core.herdr import CommandLine
from app.store import Store

HOME = Path(__file__).resolve().parent  # where config.toml is


def main() -> int:
    # UTF-8 whatever the code page, as a title can hold any character: a console shows it right,
    # and so does an agent reading the output, where cp1252 couldn't print an emoji at all
    for stream in (sys.stdout, sys.stderr):
        cast("io.TextIOWrapper", stream).reconfigure(encoding="utf-8")
    return run(sys.argv[1:], _now)


def run(argv: list[str], now: Callable[[], datetime]) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    config: str = args.config
    line = " ".join(args.line)
    if config and not Path(config).is_file():  # not the defaults: they'd be the real lists
        parser.error(f"there's no config file at {config}")
    wrong = misuse(args.skill, line)
    if wrong:
        parser.error(wrong)
    settings = load_settings(Path(config) if config else default_config(HOME))
    if args.skill:
        return _print(skill_shown(settings.words))
    if args.sender:
        store = Store(settings.data_folder)
        match tell(args.sender, line, now()):
            case Tell(name=name, text=text):
                store.tell(name, text)
                return _print(LEFT)
            case refused:
                return _print(refused)
    controller = Controller(Store(settings.data_folder), settings.words, now, CommandLine())
    match opened(controller.open(), line):
        case ShowLists(lists=lists):
            return _print(listed(lists, now().date()))
        case RunLine(line=typed):
            view = controller.run(typed)
            code = _print(ran(view))
            if view.accepted:
                controller.write_history()
            return code
        case problem:
            return _print(problem)


def _print(said: Exit) -> int:
    print(said.text, file=sys.stderr if said.code else sys.stdout)
    return said.code


def _parser() -> argparse.ArgumentParser:
    """Options go before or after the line, not inside it; a line that starts with - goes
    after --."""
    parser = argparse.ArgumentParser(
        prog="glance",
        description="With no line, the lists; with one, it runs as if typed into glance.",
        epilog="For an agent: glance --skill",
    )
    parser.add_argument("--config", default="", help="default: config.local.toml or config.toml")
    parser.add_argument("--skill", action="store_true", help="how to use glance, for an agent")
    parser.add_argument(
        "--from",
        dest="sender",
        type=_name,
        metavar="NAME",
        help="the line is a message for the owner, from you",
    )
    parser.add_argument("line", nargs="*", help="a line, as typed into glance")
    return parser


def _name(text: str) -> str:
    match sender(text):
        case Rejected(reason=reason):
            raise argparse.ArgumentTypeError(reason)
        case name:
            return name


def _now() -> datetime:
    """Local time with its UTC offset, as the app reads it."""
    return datetime.now(UTC).astimezone()


if __name__ == "__main__":
    raise SystemExit(main())
