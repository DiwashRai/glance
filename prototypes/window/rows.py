"""Which rows the work list shows, and the week drawn beside them. No drawing here."""

from __future__ import annotations

from dataclasses import dataclass

from desk import DAY, DAYS, FOLD, SHOWN, Desk, Task
from look import ROW

GROUP_GAP = 14


@dataclass(frozen=True)
class Row:
    kind: str  # now, idle, next, task, step, field, fold, done, blank, ghost, unplanned
    label: str = ""  # the group's name, on its first row only
    task: int = 0
    step: int = 0
    height: int = ROW
    gap: int = 0  # empty space above
    words: str = ""

    @property
    def id(self) -> tuple[str, int, int]:
        kind = "task" if self.kind in ("now", "next") else self.kind
        return kind, self.task, self.step

    @property
    def stops(self) -> bool:
        """Whether the selection can rest here."""
        return self.kind in ("now", "next", "task", "step", "fold")


@dataclass(frozen=True)
class Column:
    day: int
    name: str
    left: float
    width: float
    gone: bool

    @property
    def middle(self) -> float:
        return self.left + self.width / 2


def week(desk: Desk, right: float, planning: bool) -> list[Column]:
    """Columns that end at `right`. Days that have gone shrink; next week shows once it's used."""
    wide, narrow, between = (48.0, 24.0, 16.0) if planning else (40.0, 22.0, 14.0)
    ahead = planning or desk.next_week_used()
    last = max([11, *(t.due for t in desk.open() if t.due)]) if ahead else 6
    widths = [narrow if day < desk.today else wide for day in range(last + 1)]
    left = right - sum(widths) - (between if ahead else 0)
    columns: list[Column] = []
    for day, width in enumerate(widths):
        left += between if day == 7 else 0
        gone = day < desk.today
        columns.append(Column(day, DAYS[day % 7][: 1 if gone else 3], left, width, gone))
        left += width
    return columns


def group(label: str, tasks: list[Task], opened: set[int], gap: int = GROUP_GAP) -> list[Row]:
    rows: list[Row] = []
    for i, task in enumerate(tasks):
        rows.append(Row("task", "" if i else label, task.id, gap=0 if i else gap))
        rows += step_rows(task, opened)
    return rows


def step_rows(task: Task, opened: set[int]) -> list[Row]:
    if task.id not in opened:
        return []
    return [Row("step", task=task.id, step=i, height=28) for i in range(len(task.steps))]


def split(desk: Desk, tasks: list[Task]) -> dict[str, list[Task]]:
    dated = sorted((t for t in tasks if t.due is not None), key=lambda t: t.due or 0)
    loose = sorted((t for t in tasks if t.due is None), key=lambda t: -t.touched)
    return {
        "Late": [t for t in dated if (t.due or 0) < desk.today],
        "This week": [t for t in dated if desk.today <= (t.due or 0) < 7],
        "Next week": [t for t in dated if (t.due or 0) >= 7],
        "No date": loose,
    }


def work_rows(desk: Desk, opened: set[int], unfolded: bool) -> list[Row]:
    """Every open task once: what I'm on, the one after it, then the rest by how soon."""
    if not desk.tasks:
        return [Row("blank", height=120)]
    rows: list[Row] = []
    active, following = desk.active(), desk.up_next()
    if active:
        rows += [Row("now", "Now", active.id, height=60), *step_rows(active, opened)]
    else:
        rows.append(Row("idle", "Now"))
    if following:
        rows += [Row("next", "Next", following.id, height=44, gap=4)]
        rows += step_rows(following, opened)
    rest = [t for t in desk.open() if t is not following]
    waiting = [t for t in rest if t.waits_on]
    groups = split(desk, [t for t in rest if not t.waits_on])
    loose = groups["No date"]
    fresh = [t for t in loose if desk.today - int(t.touched // DAY) < FOLD][:SHOWN]
    old = [t for t in loose if t not in fresh]
    if len(old) == 1:  # a fold would take the same room
        fresh, old = loose, []
    soon = groups["Late"] + groups["This week"]
    for label, tasks in (("This week", soon), ("Next week", groups["Next week"])):
        rows += group(label, tasks, opened)
    if not any(t.due is not None and t.due >= desk.today for t in desk.tasks):
        rows.append(Row("unplanned", "This week", gap=GROUP_GAP, words="No deadlines set"))
    shown = group("No date", fresh, opened)
    if old:
        words = f"{len(old)} more" if fresh else f"{len(old)} untouched for over a week"
        gap = 0 if shown else GROUP_GAP
        shown.append(Row("fold", "" if shown else "No date", gap=gap, words=words))
        shown += group("", old, opened, 0) if unfolded else []
    rows += shown + group("Waiting", waiting, opened)
    finished = [t for t in desk.tasks if t.done_on is not None and t.done_on >= 0]
    if finished:
        finished.sort(key=lambda t: -(t.done_on or 0))
        words = ", ".join(t.title for t in finished)
        rows.append(Row("done", "Done", gap=GROUP_GAP, words=words))
    return rows


def plan_rows(desk: Desk, opened: set[int]) -> list[Row]:
    """The plan so far, then what has no day yet. The first row is where a new goal is typed."""
    active = desk.active()
    groups = split(desk, desk.open() + ([active] if active else []))
    rows = [Row("ghost", "Add", height=36)]
    for label in ("Late", "This week", "Next week", "No date"):
        rows += group(label, groups[label], opened)
    return rows


def undecided(desk: Desk) -> list[int]:
    """What planning has to settle, in order: the late ones, then the ones without a day."""
    active = desk.active()
    groups = split(desk, desk.open() + ([active] if active else []))
    return [t.id for t in groups["Late"] + groups["No date"]]
