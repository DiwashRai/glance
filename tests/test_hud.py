import msgspec

from app.core.counts import Count
from app.core.hud import (
    Command,
    CountsRead,
    Dot,
    Draw,
    Event,
    Fail,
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
    Tick,
    Ticked,
    show_menu,
    show_row,
    step,
)
from app.core.model import Message
from app.core.taskbar import Found, Rect, taskbars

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


def test_with_no_taskbar_showing_nothing_else_is_read() -> None:
    _, done = tick(Hud(), found=HIDDEN)
    assert done == [FindTaskbars(), Draw(HudView(taskbars(HIDDEN), None))]


def test_the_taskbars_theme_is_read_for_the_native_look_or_the_system_theme() -> None:
    every = [FindTaskbars, ReadTheme, ReadCounts, ReadInbox, Draw]
    for hud in (Hud(look="native", theme="dark"), Hud(theme="system")):
        _, done = tick(hud, light=True)
        assert kinds(done) == every
        row = drawn(done).row
        assert row and row.light


def test_a_theme_picked_for_the_box_needs_no_read() -> None:
    for theme, light in (("light", True), ("dark", False)):
        _, done = tick(Hud(theme=theme), light=not light)
        assert kinds(done) == [FindTaskbars, ReadCounts, ReadInbox, Draw]
        row = drawn(done).row
        assert row and row.light == light and not row.native


def test_the_counts_are_decoded_again_only_when_the_bytes_change() -> None:
    hud = Hud(seen=DATA, counts=(Count("old", "o", 1, 0),))
    assert step(hud, CountsRead(Tick(()), DATA)) == (hud, (ReadInbox(Tick(())),))
    after, _ = tick(hud, data=b'{"f": []}')
    assert after.counts == ()
    after, _ = tick(Hud(), data=b"")  # no file, or an empty one
    assert after.counts == ()


def test_a_bad_file_is_reported_once_and_shows_no_old_counts() -> None:
    bad = b'{"f": [["mail", "M", "lots", 2]]}'
    after, (fail,) = step(Hud(seen=DATA, counts=(MAIL,)), CountsRead(Tick(()), bad))
    assert after == Hud(seen=bad, counts=())  # kept although the tick fails
    assert isinstance(fail, Fail) and isinstance(fail.error, msgspec.ValidationError)
    assert step(after, CountsRead(Tick(()), bad)) == (after, (ReadInbox(Tick(())),))


def test_each_count_is_its_symbol_number_level_and_tooltip() -> None:
    counts = (
        Count("mail", "mail", 18, 2),
        Count("jira", "J", -1, 0),
        Count("todo", "todo", 0, 3),
        Count("prs", "P", 2, 0),
    )
    assert show_row(Hud(counts=counts), False, ()).items == (
        Shown(Icon("mail"), "18", True, "high", "mail: 18"),
        Shown(Icon("J"), "!", True, "very high", "jira: failed"),
        Shown(Icon("todo"), "", False, "very high", "todo: none"),
        Shown(Icon("P"), "2", True, "calm", "prs: 2"),
    )
    (labelled,) = show_row(Hud(labels="text", counts=counts[:1]), False, ()).items
    assert labelled == Shown(Label("mail"), "18", True, "high", "mail: 18")


def test_waiting_messages_put_a_dot_first() -> None:
    row = show_row(Hud(counts=(MAIL,)), True, (message("chief"),))
    assert row.items[0] == Dot("a message from chief · open glance to read")
    several = (message("chief"), message("ops"), message("ci"))
    assert show_row(Hud(), True, several) == Row(
        True, False, (Dot("a message from chief, and 2 more · open glance to read"),)
    )


def test_with_no_messages_and_no_counts_a_tick_says_glance_is_here() -> None:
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
    assert step(Hud(), Loaded("", ""))[0] == Hud()


def test_a_pick_is_used_and_kept() -> None:
    hud, commands = step(Hud(), Picked("look", "native"))
    assert (hud.look, commands) == ("native", (Keep("look", "native"),))
