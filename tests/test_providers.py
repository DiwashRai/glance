import pytest

from app.core.providers import (
    JiraIssue,
    JiraPage,
    jira_next,
    todoist_url,
    todoist_wait,
)


def test_jira_stops_at_the_total_or_an_empty_page() -> None:
    two = JiraPage((JiraIssue("1"), JiraIssue(2)), total=3)
    assert jira_next(0, two) == 2
    assert jira_next(2, two) is None  # 4 is past the total
    assert jira_next(0, JiraPage((), total=3)) is None  # an empty page ends it too


def test_todoist_asks_for_a_page_with_only_what_was_given() -> None:
    base = "https://api.todoist.com/api/v1/tasks/filter?query=today+%7C+overdue&limit=200"
    assert todoist_url("today | overdue", "", "") == base
    assert todoist_url("today | overdue", "de", "c2") == f"{base}&lang=de&cursor=c2"


@pytest.mark.parametrize(
    ("status", "attempt", "wait"),
    [(502, 0, 1), (503, 2, 4), (502, 4, 8), (502, 5, None), (500, 0, None), (401, 0, None)],
)
def test_todoist_tries_again_only_while_it_is_busy(
    status: int, attempt: int, wait: int | None
) -> None:
    assert todoist_wait(status, attempt) == wait
