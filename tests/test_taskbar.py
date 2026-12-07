import pytest

from app.core.taskbar import Found, Rect, Taskbar, taskbars

LEFT = Rect(0, 0, 1920, 1080)
RIGHT = Rect(1920, 0, 3840, 1080)
FAR = Rect(3840, 0, 5760, 1080)


def bottom(screen: Rect, height: int = 48) -> Rect:
    return Rect(screen.left, screen.bottom - height, screen.right, screen.bottom)


@pytest.mark.parametrize(
    ("found", "bars"),
    [
        pytest.param(
            (
                Found(bottom(FAR, 40), FAR, topmost=True, tray_left=None),
                Found(bottom(RIGHT), RIGHT, topmost=True, tray_left=3500),
                Found(bottom(LEFT), LEFT, topmost=True, tray_left=None),
            ),
            (
                Taskbar(3500, 1032, 48, main=True, showing=True),
                # room for the clock, by the taskbar's height
                Taskbar(1920 - 86, 1032, 48, main=False, showing=True),
                Taskbar(5760 - 72, 1040, 40, main=False, showing=True),
            ),
            id="the main one first, then the others left to right",
        ),
        pytest.param(
            (
                Found(Rect(0, 0, 48, 1080), LEFT, topmost=True, tray_left=10),
                Found(Rect(0, 0, 0, 0), LEFT, topmost=True, tray_left=None),
            ),
            (),
            id="one up the side, or empty, is left out",
        ),
        pytest.param(
            (
                Found(bottom(LEFT), LEFT, topmost=True, tray_left=1700),
                # auto-hidden: mostly below the screen
                Found(Rect(1920, 1078, 3840, 1126), RIGHT, topmost=True, tray_left=None),
                Found(bottom(FAR), FAR, topmost=False, tray_left=None),
            ),
            (
                Taskbar(1700, 1032, 48, main=True, showing=True),
                Taskbar(3840 - 86, 1078, 48, main=False, showing=False),
                Taskbar(5760 - 86, 1032, 48, main=False, showing=False),
            ),
            id="one shows only when all of it is on its monitor and on top",
        ),
    ],
)
def test_taskbar_geometry(found: tuple[Found, ...], bars: tuple[Taskbar, ...]) -> None:
    assert taskbars(found) == bars
