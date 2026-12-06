"""The list cards' text and flags, from the lists."""

from app.core.cards import ActiveCard, FocusCard, ListCard, Row, show_cards
from app.core.model import (
    FromQuick,
    LeftOff,
    Lists,
    ParkedTask,
    Queued,
    Step,
    Task,
    Waiting,
)


def test_the_active_card_shows_the_task_or_the_empty_slot() -> None:
    task = Task("fix", 5, (Step("reproduce", "done"), Step("rerun CI")), starred=True)
    assert show_cards(Lists(FromQuick(task))).active == ActiveCard(
        True, "fix ~5m", "rerun CI · 2/2", True
    )
    assert show_cards(Lists()).active == ActiveCard(working=False)


def test_focus_rows_are_numbered_and_counted_out_of_the_slots() -> None:
    assert show_cards(Lists(focus=("ship", "rest"))).focus == FocusCard(
        "2 of 8", (Row("1", "ship"), Row("2", "rest"))
    )
    assert show_cards(Lists()).focus.rows == ()  # so the card hides


def test_queue_rows_have_a_star_or_their_reasons_marker_and_a_note_if_any() -> None:
    parked = (
        ParkedTask(Task("a", starred=True), LeftOff("retry loop")),
        ParkedTask(Task("b", 60), Waiting("CI")),
        ParkedTask(Task("c"), LeftOff()),
        ParkedTask(Task("d"), Queued()),
    )
    assert show_cards(Lists(parked=parked)).queue == ListCard(
        "QUEUE 4",
        (
            Row("1", "a", "star", "left off: retry loop"),
            Row("2", "b ~1h", "waiting", "waiting on CI"),
            Row("3", "c", "left off"),
            Row("4", "d", "queued"),
        ),
    )


def test_quick_rows_are_numbered_q1_on_with_their_size() -> None:
    quick = (Task("tea", 5), Task("email"))
    assert show_cards(Lists(quick=quick)).quick == ListCard(
        "QUICK 2", (Row("q1", "tea", size="~5m"), Row("q2", "email"))
    )
    assert show_cards(Lists()).quick == ListCard("QUICK 0", ())
