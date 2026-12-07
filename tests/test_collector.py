"""The collector and its providers, with each outside source (Todoist, Jira, gh, the Outlook
script) replaced by a fake that answers the way it does."""

import json
import subprocess
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import msgspec
import pytest

import update_status
from app.core.counts import Count
from app.core.providers import todoist_wait
from app.providers import github_gh, jira, outlook_emails, todoist

PROVIDERS = """\
[providers.demo]
kind = "dummy"
output_path = "status.json"

[providers.odd]
kind = "fax"
"""


def ran(answer: object) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess([], 0, json.dumps(answer), "")


def entry(provider: str, label: str, requests: str) -> str:
    return (
        f'[[entries]]\nprovider = "{provider}"\nlabel = "{label}"\nicon = ""\n'
        f"thresholds = {{ low = 1, medium = 5, high = 10 }}\nrequests = [{requests}]\n"
    )


class Answer:
    """What urlopen gives back: the body, read inside a `with`."""

    def __init__(self, body: object) -> None:
        self.body = json.dumps(body).encode()

    def __enter__(self) -> "Answer":
        return self

    def __exit__(self, *_: object) -> None:
        pass

    def read(self) -> bytes:
        return self.body


@pytest.fixture(autouse=True)
def fresh(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The dummy provider reads its counts file from the working folder, and the Outlook
    script's answers are kept for the run."""
    monkeypatch.chdir(tmp_path)
    outlook_emails.unread.cache_clear()


def test_collect_entries(tmp_path: Path) -> None:
    """Each entry's count with the last threshold it reached. One that fails is -1, and the
    others still count."""
    reached = {0: 0, 1: 1, 4: 1, 5: 2, 9: 2, 10: 3}
    text = PROVIDERS
    for count in reached:  # the dummy provider counts down a step from the start
        text += entry("demo", f"at {count}", f'{{ key = "k", start = {count + 1}, step = 1 }}')
    text += entry("demo", "from the last count", '{ key = "seen", start = 99 }')
    text += entry("missing", "no such provider", '{ key = "k", start = 1 }')
    text += entry("odd", "no such kind", '{ key = "k", start = 1 }')
    text += entry("demo", "nothing asked", "")  # would count 0, as if all done
    (tmp_path / "status.json").write_text('{"f": [["seen", "", 8, 2]]}', encoding="utf-8")
    config = tmp_path / "config.toml"
    config.write_text(text, encoding="utf-8-sig")
    assert update_status.build_status_rows(update_status.load_config(config)) == [
        *(Count(f"at {count}", "", count, level) for count, level in reached.items()),
        Count("from the last count", "", 3, 1),
        Count("no such provider", "", -1, 3),
        Count("no such kind", "", -1, 3),
        Count("nothing asked", "", -1, 3),
    ]


def test_todoist_pages_and_counts_a_task_once(monkeypatch: pytest.MonkeyPatch) -> None:
    pages = {
        ("today | overdue", ""): {"results": [{"id": "1"}, {"id": "2"}], "next_cursor": "c2"},
        ("today | overdue", "c2"): {"results": [{"id": "3"}], "next_cursor": None},
        ("p1", ""): {"results": [{"id": "2"}, {"id": "4"}], "next_cursor": None},
    }
    asked: list[tuple[str, str | None]] = []

    def urlopen(request: Any) -> Answer:
        url: str = request.full_url
        asked.append((url, request.get_header("Authorization")))
        query = parse_qs(urlsplit(url).query)
        return Answer(pages[query["query"][0], query.get("cursor", [""])[0]])

    monkeypatch.setattr(todoist.urllib.request, "urlopen", urlopen)
    requests = [{"filter": "today | overdue", "lang": "de"}, {"query": "p1"}]
    assert todoist.count({"kind": "todoist", "api_token": "t"}, requests) == 4
    filtered = "https://api.todoist.com/api/v1/tasks/filter"
    assert asked == [
        (f"{filtered}?query=today+%7C+overdue&limit=200&lang=de", "Bearer t"),
        (f"{filtered}?query=today+%7C+overdue&limit=200&lang=de&cursor=c2", "Bearer t"),
        (f"{filtered}?query=p1&limit=200", "Bearer t"),
    ]


@pytest.mark.parametrize(
    ("status", "attempt", "wait"),
    [(502, 0, 1), (503, 2, 4), (502, 4, 8), (502, 5, None), (500, 0, None)],
)
def test_todoist_tries_again_only_while_it_is_busy(
    status: int, attempt: int, wait: int | None
) -> None:
    assert todoist_wait(status, attempt) == wait


def test_jira_pages_until_the_total_or_an_empty_page(monkeypatch: pytest.MonkeyPatch) -> None:
    pages: dict[tuple[str, int], object] = {
        ("a", 0): {"issues": [{"id": "1"}, {"id": 2}], "total": 3},
        ("a", 2): {"issues": [{"id": "3"}], "total": 3},  # the total is reached
        ("b", 0): {"issues": [{"id": "3"}, {"id": "4"}], "total": 5},
        ("b", 2): {"issues": [], "total": 5},  # an empty page ends it too
    }
    asked: list[tuple[str, int]] = []

    def urlopen(request: Any) -> Answer:
        assert request.full_url == "https://x/rest/api/2/search"
        assert request.get_header("Authorization") == "Bearer t"
        body = json.loads(request.data)
        asked.append((body["jql"], body["startAt"]))
        return Answer(pages[asked[-1]])

    monkeypatch.setattr(jira.urllib.request, "urlopen", urlopen)
    provider = {"kind": "jira", "base_url": "https://x/", "api_version": 2, "api_token": "t"}
    assert jira.count(provider, [{"jql": ["a", "b"]}]) == 4
    assert asked == [("a", 0), ("a", 2), ("b", 0), ("b", 2)]


def test_gh_counts_a_pr_found_twice_once(monkeypatch: pytest.MonkeyPatch) -> None:
    found = {"--author=@me": [{"url": "u1"}, {"url": "u2"}], "--assignee=@me": [{"url": "u2"}]}

    def gh(command: list[str]) -> subprocess.CompletedProcess[str]:
        return ran(found[command[-1]])

    monkeypatch.setattr(github_gh, "run_no_window", gh)
    requests = [{"args": ["--author=@me"]}, {"args": ["--assignee=@me"]}]
    assert github_gh.count({"kind": "github-gh"}, requests) == 2


def test_outlook_count(monkeypatch: pytest.MonkeyPatch) -> None:
    answers = [ran({"default": {"6": 2}, "me@x.com": {"inbox": 3, "team": 4}})]
    calls: list[list[str]] = []

    def script(command: list[str]) -> subprocess.CompletedProcess[str]:
        calls.append(command)
        return answers[-1]

    monkeypatch.setattr(outlook_emails, "run_no_window", script)
    provider = {"kind": "outlook", "outlook_store": "Me@x.com"}
    # Named and numbered folders are added, and the script runs once for both entries
    assert outlook_emails.count(provider, [{"folders": ["6", "Team"]}]) == 6
    assert outlook_emails.count(provider, [{"folders": ["inbox", "06"]}]) == 5
    assert len(calls) == 1 and calls[0][-2:] == ["-DefaultFolderIds", "6"]
    # The script failing, or a folder it can't open (-1), fails the entry
    refusals = [
        (subprocess.CompletedProcess([], 1, "", "no Outlook here\n"), "exit code 1: no Outlook"),
        (ran({"error": "no such store"}), "no such store"),
        (ran({"default": {"6": -1}}), ">= 0"),
    ]
    for answer, refused in refusals:
        outlook_emails.unread.cache_clear()
        answers.append(answer)
        with pytest.raises((RuntimeError, msgspec.ValidationError), match=refused):
            outlook_emails.count(provider, [{"folders": ["6"]}])
