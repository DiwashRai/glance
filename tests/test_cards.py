"""The list cards' text and flags, from the lists."""

from app.core.cards import ActiveCard, Cards, FocusCard, ListCard, Row, show_cards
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


def test_each_card_shows_its_rows_numbered_the_way_commands_count_them() -> None:
    task = Task("fix", 5, (Step("reproduce", "done"), Step("rerun CI")), starred=True)
    parked = (
        ParkedTask(Task("a", starred=True), LeftOff("retry loop")),  # the star wins
        ParkedTask(Task("b", 60), Waiting("CI")),
        ParkedTask(Task("c"), LeftOff()),
        ParkedTask(Task("d"), Queued()),
    )
    quick = (Task("tea", 5), Task("email"))
    lists = Lists(FromQuick(task), focus=("ship", "rest"), parked=parked, quick=quick)
    assert show_cards(lists) == Cards(
        ActiveCard(True, "fix ~5m", "rerun CI · 2/2", True),
        FocusCard("2 of 8", (Row("1", "ship"), Row("2", "rest"))),
        ListCard(
            "QUEUE 4",
            (
                Row("1", "a", "star", "left off: retry loop"),
                Row("2", "b ~1h", "waiting", "waiting on CI"),
                Row("3", "c", "left off"),
                Row("4", "d", "queued"),
            ),
        ),
        ListCard("QUICK 2", (Row("q1", "tea", size="~5m"), Row("q2", "email"))),
    )
    empty = show_cards(Lists())
    assert (empty.active, empty.focus.rows) == (ActiveCard(working=False), ())  # Focus hides
    assert empty.quick == ListCard("QUICK 0", ())
