"""Jira issues: each request is a list of JQL searches, and an issue found by more than one counts
once."""

import urllib.request
from collections.abc import Sequence
from typing import Annotated

import msgspec

from app.config import Table
from app.core.collector import NonEmpty
from app.core.providers import JiraPage, jira_next, jira_search, jira_search_url


class _Config(msgspec.Struct):
    base_url: NonEmpty
    api_version: int | str
    api_token: NonEmpty


class _Request(msgspec.Struct):
    jql: Annotated[tuple[NonEmpty, ...], msgspec.Meta(min_length=1)]


def count(provider: Table, requests: Sequence[Table]) -> int:
    config = msgspec.convert(provider, _Config)
    searches = [jql for request in requests for jql in msgspec.convert(request, _Request).jql]
    return len({issue for jql in searches for issue in _issue_ids(config, jql)})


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
        with urllib.request.urlopen(request) as response:
            page = msgspec.json.decode(response.read(), type=JiraPage)
        found.update(str(issue.id) for issue in page.issues)
        start = jira_next(start, page)
    return found
