import pytest

from app.core.counts import Count
from app.core.hud import (
    Command,
    CountsRead,
    Dot,
    Draw,
    Event,
    FindTaskbars,
    Hud,
    HudView,
    Icon,
    InboxRead,
    Keep,
    Label,
    Loaded,
    NoCounts,
    Picked,
    ReadCounts,
    ReadInbox,
    ReadTheme,
    Row,
    Shown,
    TaskbarsFound,
    ThemeRead,
    Ticked,
    show_menu,
    show_row,
    step,
)
from app.core.model import Message
from app.core.taskbar import Found, Rect

SCREEN = Rect(0, 0, 1920, 1080)
SHOWING = (Found(Rect(0, 1032, 1920, 1080), SCREEN, topmost=True, tray_left=1700),)
HIDDEN = (Found(Rect(0, 1032, 1920, 1080), SCREEN, topmost=False, tray_left=1700),)
DATA = b'{"f": [["mail", "mail", 18, 2]]}'
MAIL = Count("mail", "mail", 18, 2)


def message(sender: str) -> Message:
    return Message(sender, "12:41", "hi", f"{sender}.txt")


def tick(
    hud: Hud,
    found: tuple[Found, ...] = SHOWING,
    light: bool = True,
    data: bytes = DATA,
    inbox: tuple[Message, ...] = (),
) -> tuple[Hud, list[Command]]:
    """A tick, with each read answered from these values: the HUD after it, and every command."""
    done: list[Command] = []
    events: list[Event] = [Ticked()]
    while events:
        hud, commands = step(hud, events.pop(0))
        done += commands
        for command in commands:
            match command:
                case FindTaskbars():
                    events.append(TaskbarsFound(found))
                case ReadTheme(tick=read):
                    events.append(ThemeRead(read, light))
                case ReadCounts(tick=read):
                    events.append(CountsRead(read, data))
                case ReadInbox(tick=read):
                    events.append(InboxRead(read, inbox))
                case _:
                    pass
    return hud, done


def kinds(commands: list[Command]) -> list[type]:
    return [type(command) for command in commands]


def drawn(commands: list[Command]) -> HudView:
    match commands[-1]:
        case Draw(view=view):
            return view
        case other:
            raise AssertionError(other)


EVERY = [FindTaskbars, ReadTheme, ReadCounts, ReadInbox, Draw]
NO_THEME = [FindTaskbars, ReadCounts, ReadInbox, Draw]


@pytest.mark.parametrize(
    ("hud", "found", "taskbar_light", "asked", "light"),
    [
        (Hud(), HIDDEN, True, [FindTaskbars, Draw], None),  # none showing: nothing else is read
        (Hud(look="native", theme="dark"), SHOWING, True, EVERY, True),  # matches the taskbar
        (Hud(theme="system"), SHOWING, True, EVERY, True),
        (Hud(theme="light"), SHOWING, False, NO_THEME, True),  # picked: no read
        (Hud(theme="dark"), SHOWING, True, NO_THEME, False),
    ],
)
def test_a_tick_reads_only_what_it_needs(
    hud: Hud, found: tuple[Found, ...], taskbar_light: bool, asked: list[type], light: bool | None
) -> None:
    _, done = tick(hud, found, taskbar_light)
    row = drawn(done).row
    assert (kinds(done), row and row.light) == (asked, light)


def test_the_row_is_the_dot_then_each_count_or_a_tick_when_there_is_nothing() -> None:
    counts = (
        Count("mail", "mail", 18, 2),
        Count("jira", "J", -1, 0),
        Count("todo", "todo", 0, 3),
        Count("prs", "P", 2, 0),
    )
    several = (message("chief"), message("ops"), message("ci"))
    assert show_row(Hud(counts=counts), False, several).items == (
        Dot("a message from chief, and 2 more · open glance to read"),
        Shown(Icon("mail"), "18", True, "high", "mail: 18"),
        Shown(Icon("J"), "!", True, "very high", "jira: failed"),
        Shown(Icon("todo"), "", False, "very high", "todo: none"),
        Shown(Icon("P"), "2", True, "calm", "prs: 2"),
    )
    assert show_row(Hud(labels="text", counts=counts[:1]), True, (message("chief"),)).items == (
        Dot("a message from chief · open glance to read"),
        Shown(Label("mail"), "18", True, "high", "mail: 18"),
    )
    assert show_row(Hud(look="native"), False, ()) == Row(False, True, (NoCounts("no counts yet"),))


def test_the_menu_ticks_what_is_in_use_and_an_old_kept_value_falls_back() -> None:
    hud, commands = step(Hud(), Loaded("dark", "gone"))
    assert commands == ()
    ticked = {
        (choice.key, option.value)
        for choice in show_menu(hud)
        for option in choice.options
        if option.ticked
    }
    assert ticked == {("theme", "dark"), ("look", "box")}
    hud, commands = step(hud, Picked("look", "native"))
    assert (hud.look, commands) == ("native", (Keep("look", "native"),))
