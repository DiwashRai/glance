"""What the collector's providers ask for and how they count the answers. Each provider
(`app.providers`) checks its own table, makes the calls and passes the answers here."""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from urllib.parse import urlencode

import msgspec

JIRA_PAGE_SIZE = 100
TODOIST_FILTER_URL = "https://api.todoist.com/api/v1/tasks/filter"
TODOIST_PAGE_SIZE = 200
TODOIST_RETRIES = 5
TODOIST_BUSY = (502, 503)  # worth trying again
TODOIST_LONGEST_WAIT = 8  # seconds between tries


class JiraIssue(msgspec.Struct):
    id: str | int


class JiraPage(msgspec.Struct):
    issues: tuple[JiraIssue, ...] = ()
    total: int = 0


def jira_search_url(base_url: str, api_version: int | str) -> str:
    return f"{base_url.rstrip('/')}/rest/api/{api_version}/search"


def jira_search(jql: str, start: int) -> bytes:
    """The body of the search for one page, from issue `start` on."""
    body = {"jql": jql, "fields": ["id"], "startAt": start, "maxResults": JIRA_PAGE_SIZE}
    return json.dumps(body).encode("utf-8")


def jira_next(start: int, page: JiraPage) -> int | None:
    """Where the page after this one starts, or None when it was the last."""
    following = start + len(page.issues)
    return None if following >= page.total or not page.issues else following


def todoist_url(query: str, lang: str, cursor: str) -> str:
    """One page of the tasks a filter finds: the first, or the one at `cursor`."""
    params: dict[str, str | int] = {"query": query, "limit": TODOIST_PAGE_SIZE}
    if lang:
        params["lang"] = lang
    if cursor:
        params["cursor"] = cursor
    return f"{TODOIST_FILTER_URL}?{urlencode(params)}"


def todoist_wait(status: int, attempt: int) -> int | None:
    """Seconds to wait before trying a failed request again, or None to give up."""
    if status in TODOIST_BUSY and attempt < TODOIST_RETRIES:
        return min(2**attempt, TODOIST_LONGEST_WAIT)
    return None


def outlook_numbers(folders: Iterable[str]) -> dict[str, str]:
    """The folders given by number, each to its number as Outlook knows it: "06" is 6."""
    return {name: str(int(name)) for name in folders if name.isdigit()}


def outlook_unread(
    folders: Iterable[str],
    store: str,
    numbers: Mapping[str, str],
    unread: Mapping[str, Mapping[str, int]],
) -> int:
    """The unread mail in the folders: `unread` holds the store's folders under its address, and
    the numbered ones under "default".

    Raises:
        KeyError: the script didn't answer for one of the folders.
    """
    return sum(
        unread["default"][numbers[name]] if name in numbers else unread[store][name.lower()]
        for name in folders
    )
