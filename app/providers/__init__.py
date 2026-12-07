"""Where counts come from. Each provider has a `parse`, which checks its `[providers.<name>]`
table and an entry's requests and returns the job that asks the provider."""

from collections.abc import Callable, Sequence

from app.config import Table
from app.core.collector import Job

from . import dummy, github_gh, jira, outlook_emails, todoist

PARSERS: dict[str, Callable[[Table, Sequence[Table]], Job]] = {
    "dummy": dummy.parse,
    "github-gh": github_gh.parse,
    "jira": jira.parse,
    "outlook": outlook_emails.parse,
    "todoist": todoist.parse,
}
