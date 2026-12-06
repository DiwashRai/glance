from app.core.taskbar import Found, Rect, Taskbar, taskbars

LEFT = Rect(0, 0, 1920, 1080)
RIGHT = Rect(1920, 0, 3840, 1080)


def bottom(screen: Rect, height: int = 48) -> Rect:
    return Rect(screen.left, screen.bottom - height, screen.right, screen.bottom)


def test_the_main_one_comes_first_then_the_others_left_to_right() -> None:
    found = (
        Found(bottom(RIGHT), RIGHT, topmost=True, tray_left=3500),
        Found(bottom(RIGHT, 40), LEFT, topmost=True, tray_left=None),
        Found(bottom(LEFT), LEFT, topmost=True, tray_left=None),
    )
    assert [(each.main, each.left) for each in taskbars(found)] == [
        (True, 3500),
        (False, 1920 - 86),  # room for the clock, by the taskbar's height
        (False, 3840 - 72),
    ]


def test_one_up_the_side_or_empty_is_left_out() -> None:
    side = Rect(0, 0, 48, 1080)
    empty = Rect(0, 0, 0, 0)
    found = (
        Found(side, LEFT, topmost=True, tray_left=10),
        Found(empty, LEFT, topmost=True, tray_left=None),
    )
    assert taskbars(found) == ()


def test_one_shows_only_all_on_its_monitor_and_on_top() -> None:
    slid = Rect(0, 1078, 1920, 1126)  # auto-hidden: mostly below the screen
    found = (
        Found(bottom(LEFT), LEFT, topmost=True, tray_left=1700),
        Found(slid, LEFT, topmost=True, tray_left=None),
        Found(bottom(RIGHT), RIGHT, topmost=False, tray_left=None),
    )
    assert taskbars(found) == (
        Taskbar(1700, 1032, 48, main=True, showing=True),
        Taskbar(1920 - 86, 1078, 48, main=False, showing=False),
        Taskbar(3840 - 86, 1032, 48, main=False, showing=False),
    )
