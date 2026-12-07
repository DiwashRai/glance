"""Todoist tasks: each request is a filter (`today | overdue`), and a task found by more than one
counts once."""

import urllib.error
import urllib.request
from collections.abc import Sequence
from functools import partial
from typing import Annotated

import msgspec

from app.config import Table
from app.core.collector import Counted, Failed, Job
from app.core.providers import HTTP_TIMEOUT, todoist_url
from app.providers.caught import CAUGHT, reason

MAX_PAGES = 10


class _Config(msgspec.Struct):
    # printable ASCII with no spaces, as an HTTP header allows
    api_token: Annotated[str, msgspec.Meta(pattern=r"^[\x21-\x7e]+\Z")]


class _Request(msgspec.Struct):
    filter: str = ""
    query: str = ""  # an older name for `filter`
    lang: str = ""  # the filter's language, when it isn't English


class _Task(msgspec.Struct):
    id: str


class _Page(msgspec.Struct):
    results: tuple[_Task, ...]
    next_cursor: str | None = None  # none on the last page


def parse(provider: Table, requests: Sequence[Table]) -> Job:
    token = msgspec.convert(provider, _Config).api_token
    asked = [msgspec.convert(request, _Request) for request in requests]
    if not all(request.filter or request.query for request in asked):
        raise ValueError("a Todoist request needs a filter")
    return partial(count, token, asked)


def count(token: str, requests: Sequence[_Request]) -> Counted | Failed:
    try:
        tasks = {task for request in requests for task in _task_ids(token, request)}
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace").strip()
        return Failed(f"Todoist: HTTP {error.code}: {detail or error.reason}")
    except CAUGHT as error:
        return Failed(reason("Todoist", error))
    else:
        return Counted(len(tasks))


def _task_ids(token: str, request: _Request) -> set[str]:
    query = request.filter or request.query
    found: set[str] = set()
    cursor = ""
    for _ in range(MAX_PAGES):
        answer = _load_page(_page_request(token, query, request.lang, cursor))
        page = msgspec.json.decode(answer, type=_Page)
        found.update(task.id for task in page.results)
        if not page.next_cursor:
            break
        cursor = page.next_cursor
    return found


def _page_request(
    api_token: str, filter_value: str, lang: str, cursor: str
) -> urllib.request.Request:
    return urllib.request.Request(
        todoist_url(filter_value, lang, cursor),
        headers={"Authorization": f"Bearer {api_token}"},
        method="GET",
    )


def _load_page(request: urllib.request.Request) -> bytes:
    with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT) as response:
        return response.read()
