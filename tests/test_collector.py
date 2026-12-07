"""The start-up checks and the providers, with each outside source faked."""

import email.message
import io
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

import msgspec
import pytest

from app.config import read_config
from app.core.collector import Counted, Entry, Failed, Thresholds, count_of
from app.core.counts import Count
from app.core.providers import HTTP_TIMEOUT
from app.counts import jobs
from app.providers import caught, dummy, github_gh, jira, outlook_emails, todoist

PROVIDERS = """\
[providers.demo]
kind = "dummy"

[providers.odd]
kind = "fax"
"""
JIRA = {"kind": "jira", "base_url": "https://x/", "api_version": 2, "api_token": "t"}
OUTLOOK = {"kind": "outlook", "outlook_store": "Me@x.com"}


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
        self.body = body if isinstance(body, bytes) else json.dumps(body).encode()

    def __enter__(self) -> "Answer":
        return self

    def __exit__(self, *_: object) -> None:
        pass

    def read(self) -> bytes:
        return self.body


def reason(result: Counted | Failed) -> str:
    assert isinstance(result, Failed)
    return result.reason


def test_an_entry_gets_its_row_from_what_its_provider_returned() -> None:
    mail = Entry("mail", "M", Thresholds(low=1, medium=5, high=10))
    reached = {0: 0, 1: 1, 4: 1, 5: 2, 9: 2, 10: 3}
    for total, level in reached.items():
        assert count_of(mail, Counted(total)) == Count("mail", "M", total, level)
    assert count_of(mail, Failed("down")) == Count("mail", "M", -1, 3)


def test_an_unknown_threshold_is_refused() -> None:
    with pytest.raises(msgspec.ValidationError, match="hihg"):
        msgspec.convert({"low": 1, "medium": 5, "high": 10, "hihg": 20}, Thresholds)


def config(tmp_path: Path, entries: str) -> Path:
    path = tmp_path / "config.toml"
    path.write_text(PROVIDERS + entries, encoding="utf-8")
    return path


def test_each_entry_gets_a_job_in_config_order(tmp_path: Path) -> None:
    text = entry("demo", "first", "{ start = 3 }") + entry("demo", "second", "{ start = 1 }")
    entries, made = jobs(read_config(config(tmp_path, text)))
    thresholds = Thresholds(low=1, medium=5, high=10)
    assert entries == (Entry("first", "", thresholds), Entry("second", "", thresholds))
    assert len(made) == 2
    assert jobs(read_config(config(tmp_path, ""))) == ((), ())


@pytest.mark.parametrize(
    ("provider", "requests", "refused"),
    [
        ("missing", "{ start = 1 }", "'mine' uses provider 'missing', which isn't under"),
        ("odd", "{ start = 1 }", "'mine' uses provider 'odd' of kind 'fax'"),
        ("demo", "", "'mine' asks its provider nothing"),  # would count 0, as if all done
    ],
)
def test_a_bad_entry_is_refused_by_its_label(
    tmp_path: Path, provider: str, requests: str, refused: str
) -> None:
    file = read_config(config(tmp_path, entry(provider, "mine", requests)))
    with pytest.raises(ValueError, match=refused):
        jobs(file)


def test_the_demo_counts_down_from_the_quarter_hour() -> None:
    def now() -> datetime:
        return datetime(2026, 12, 7, 9, 18, tzinfo=UTC)  # 3 minutes past the quarter

    asked = (dummy.Request(start=18, step=1), dummy.Request(start=2, step=1))
    assert dummy.count(asked[:1], now) == Counted(15)
    assert dummy.count(asked, now) == Counted(15)  # the second has reached 0


def test_todoist_pages_and_counts_a_task_once(monkeypatch: pytest.MonkeyPatch) -> None:
    pages = {
        ("today | overdue", ""): {"results": [{"id": "1"}, {"id": "2"}], "next_cursor": "c2"},
        ("today | overdue", "c2"): {"results": [{"id": "3"}], "next_cursor": None},
        ("p1", ""): {"results": [{"id": "2"}, {"id": "4"}], "next_cursor": None},
    }
    asked: list[tuple[str, str | None]] = []

    def urlopen(request: Any, timeout: int) -> Answer:
        assert timeout == HTTP_TIMEOUT
        url: str = request.full_url
        asked.append((url, request.get_header("Authorization")))
        query = parse_qs(urlsplit(url).query)
        return Answer(pages[query["query"][0], query.get("cursor", [""])[0]])

    monkeypatch.setattr(todoist.urllib.request, "urlopen", urlopen)
    requests = [{"filter": "today | overdue", "lang": "de"}, {"query": "p1"}]
    assert todoist.parse({"kind": "todoist", "api_token": "t"}, requests)() == Counted(4)
    filtered = "https://api.todoist.com/api/v1/tasks/filter"
    assert asked == [
        (f"{filtered}?query=today+%7C+overdue&limit=200&lang=de", "Bearer t"),
        (f"{filtered}?query=today+%7C+overdue&limit=200&lang=de&cursor=c2", "Bearer t"),
        (f"{filtered}?query=p1&limit=200", "Bearer t"),
    ]


def test_todoist_refusing_the_token_is_a_failed_count(monkeypatch: pytest.MonkeyPatch) -> None:
    def urlopen(request: Any, timeout: int) -> Answer:
        headers = email.message.Message()
        raise HTTPError(request.full_url, 401, "Unauthorized", headers, io.BytesIO(b"bad token"))

    monkeypatch.setattr(todoist.urllib.request, "urlopen", urlopen)
    job = todoist.parse({"kind": "todoist", "api_token": "t"}, [{"filter": "today"}])
    assert "Todoist: HTTP 401: bad token" in reason(job())


def test_jira_pages_until_the_total_or_an_empty_page(monkeypatch: pytest.MonkeyPatch) -> None:
    pages: dict[tuple[str, int], object] = {
        ("a", 0): {"issues": [{"id": "1"}, {"id": 2}], "total": 3},
        ("a", 2): {"issues": [{"id": "3"}], "total": 3},  # the total is reached
        ("b", 0): {"issues": [{"id": "3"}, {"id": "4"}], "total": 5},
        ("b", 2): {"issues": [], "total": 5},  # an empty page ends it too
    }
    asked: list[tuple[str, int]] = []

    def urlopen(request: Any, timeout: int) -> Answer:
        assert timeout == HTTP_TIMEOUT
        assert request.full_url == "https://x/rest/api/2/search"
        assert request.get_header("Authorization") == "Bearer t"
        body = json.loads(request.data)
        asked.append((body["jql"], body["startAt"]))
        return Answer(pages[asked[-1]])

    monkeypatch.setattr(jira.urllib.request, "urlopen", urlopen)
    assert jira.parse(JIRA, [{"jql": ["a", "b"]}])() == Counted(4)
    assert asked == [("a", 0), ("a", 2), ("b", 0), ("b", 2)]


def test_jira_not_answering_is_a_failed_count(monkeypatch: pytest.MonkeyPatch) -> None:
    answers: list[Answer | Exception] = [TimeoutError(), Answer(b"<html>")]

    def urlopen(request: Any, timeout: int) -> Answer:
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(jira.urllib.request, "urlopen", urlopen)
    job = jira.parse(JIRA, [{"jql": ["a"]}])
    assert reason(job()) == "Jira: TimeoutError: "
    assert "Jira: DecodeError" in reason(job())  # not JSON, such as a login page
    assert caught.reason("Jira", TimeoutError()) == "Jira: TimeoutError: "


@pytest.mark.parametrize(
    ("provider", "key"),
    [
        ({"kind": "todoist", "api_token": "a b"}, "api_token"),
        ({"kind": "todoist", "api_token": "t\n"}, "api_token"),
        ({**JIRA, "api_token": "t\n"}, "api_token"),
        ({**JIRA, "base_url": "x.atlassian.net"}, "base_url"),
    ],
)
def test_a_token_or_url_that_could_never_work_is_refused(
    provider: dict[str, object], key: str
) -> None:
    parse = todoist.parse if provider["kind"] == "todoist" else jira.parse
    with pytest.raises(msgspec.ValidationError, match=key):
        parse(provider, [{"filter": "today", "jql": ["a"]}])


def test_gh_counts_a_pr_found_twice_once(monkeypatch: pytest.MonkeyPatch) -> None:
    found = {"--author=@me": [{"url": "u1"}, {"url": "u2"}], "--assignee=@me": [{"url": "u2"}]}

    def gh(command: list[str]) -> subprocess.CompletedProcess[str]:
        return ran(found[command[-1]])

    monkeypatch.setattr(github_gh, "run_no_window", gh)
    requests = [{"args": ["--author=@me"]}, {"args": ["--assignee=@me"]}]
    assert github_gh.parse({"kind": "github-gh"}, requests)() == Counted(2)


def test_gh_failing_or_missing_is_a_failed_count(monkeypatch: pytest.MonkeyPatch) -> None:
    job = github_gh.parse({"kind": "github-gh"}, [{"args": ["--author=@me"]}])

    def refused(command: list[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess([], 1, "", "not logged in\n")

    def missing(command: list[str]) -> subprocess.CompletedProcess[str]:
        raise FileNotFoundError("gh")

    monkeypatch.setattr(github_gh, "run_no_window", refused)
    assert reason(job()) == "gh: exit 1: not logged in"
    monkeypatch.setattr(github_gh, "run_no_window", missing)
    assert reason(job()) == "gh: FileNotFoundError: gh"


def test_outlook_count(monkeypatch: pytest.MonkeyPatch) -> None:
    answers = [ran({"default": {"6": 2}, "me@x.com": {"inbox": 3, "team": 4}})]
    calls: list[list[str]] = []

    def script(command: list[str]) -> subprocess.CompletedProcess[str]:
        calls.append(command)
        return answers[-1]

    monkeypatch.setattr(outlook_emails, "run_no_window", script)
    # Named and numbered folders are added
    assert outlook_emails.parse(OUTLOOK, [{"folders": ["6", "Team"]}])() == Counted(6)
    assert outlook_emails.parse(OUTLOOK, [{"folders": ["inbox", "06"]}])() == Counted(5)
    assert calls[0][-2:] == ["-DefaultFolderIds", "6"]
    # The script failing, a folder it can't open (-1) or doesn't answer for, fails the entry
    refusals = [
        (
            subprocess.CompletedProcess([], 1, "", "no Outlook here\n"),
            "Outlook: exit 1: no Outlook",
        ),
        (ran({"error": "no such store"}), "Outlook: no such store"),
        (ran({"default": {"6": -1}}), ">= 0"),
        (ran({"default": {"6": -1}}), "Outlook: ValidationError"),
        (ran({"default": {"6": 2}, "me@x.com": {"inbox": 3}}), "Outlook: no answer for 'team'"),
    ]
    for answer, refused in refusals:
        answers.append(answer)
        assert refused in reason(outlook_emails.parse(OUTLOOK, [{"folders": ["6", "Team"]}])())


def test_outlook_not_answering_in_time_is_a_failed_count(monkeypatch: pytest.MonkeyPatch) -> None:
    def script(command: list[str]) -> subprocess.CompletedProcess[str]:
        raise subprocess.TimeoutExpired(command, 60)

    monkeypatch.setattr(outlook_emails, "run_no_window", script)
    job = outlook_emails.parse(OUTLOOK, [{"folders": ["6"]}])
    assert "Outlook: TimeoutExpired" in reason(job())
