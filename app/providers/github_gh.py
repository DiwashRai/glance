"""Pull requests, from the GitHub CLI: each request is the arguments for one `gh search prs`, and
a PR found by more than one counts once."""

from collections.abc import Sequence
from functools import partial
from typing import Annotated

import msgspec

from app.config import Table
from app.core.collector import Counted, Failed, Job, NonEmpty
from app.processes import run_no_window
from app.providers.caught import CAUGHT, reason


class _Request(msgspec.Struct):
    args: Annotated[tuple[NonEmpty, ...], msgspec.Meta(min_length=1)]


class _Pr(msgspec.Struct):
    url: str


def parse(_provider: Table, requests: Sequence[Table]) -> Job:
    """`gh` has its own login, so `[providers.<name>]` needs nothing but its kind."""
    return partial(count, [msgspec.convert(request, _Request).args for request in requests])


def count(searches: Sequence[Sequence[str]]) -> Counted | Failed:
    urls: set[str] = set()
    try:
        for args in searches:
            completed = run_no_window(["gh", "search", "prs", "--json", "url", *args])
            if completed.returncode != 0:
                message = completed.stderr.strip() or completed.stdout.strip()
                return Failed(f"gh: exit {completed.returncode}: {message}")
            found = msgspec.json.decode(completed.stdout, type=tuple[_Pr, ...])
            urls.update(pr.url for pr in found)
    except CAUGHT as error:
        return Failed(reason("gh", error))
    else:
        return Counted(len(urls))
