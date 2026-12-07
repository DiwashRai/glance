"""Jira issues: each request is a list of JQL searches, and an issue found by more than one counts
once."""

import urllib.request
from collections.abc import Sequence
from functools import partial
from typing import Annotated

import msgspec

from app.config import Table
from app.core.collector import Counted, Failed, Job, NonEmpty
from app.core.providers import HTTP_TIMEOUT, JiraPage, jira_next, jira_search, jira_search_url
from app.providers.caught import CAUGHT, reason


class _Config(msgspec.Struct):
    base_url: Annotated[str, msgspec.Meta(pattern=r"^https?://")]
    api_version: int | str
    # printable ASCII with no spaces, as an HTTP header allows
    api_token: Annotated[str, msgspec.Meta(pattern=r"^[\x21-\x7e]+\Z")]


class _Request(msgspec.Struct):
    jql: Annotated[tuple[NonEmpty, ...], msgspec.Meta(min_length=1)]


def parse(provider: Table, requests: Sequence[Table]) -> Job:
    config = msgspec.convert(provider, _Config)
    searches = [jql for request in requests for jql in msgspec.convert(request, _Request).jql]
    return partial(count, config, searches)


def count(config: _Config, searches: Sequence[str]) -> Counted | Failed:
    try:
        issues = {issue for jql in searches for issue in _issue_ids(config, jql)}
    except CAUGHT as error:
        return Failed(reason("Jira", error))
    else:
        return Counted(len(issues))


def _issue_ids(config: _Config, jql: str) -> set[str]:
    """Page by page, until there are no more."""
    found: set[str] = set()
    start: int | None = 0
    while start is not None:
        request = urllib.request.Request(
            jira_search_url(config.base_url, config.api_version),
            data=jira_search(jql, start),
            headers={
                "Authorization": f"Bearer {config.api_token}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT) as response:
            page = msgspec.json.decode(response.read(), type=JiraPage)
        found.update(str(issue.id) for issue in page.issues)
        start = jira_next(start, page)
    return found
