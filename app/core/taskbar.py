"""The taskbars, for the HUD: which count, in what order, where the HUD goes on each, and which are
showing. Rectangles are in real pixels, as Windows reports them (`app.win32.taskbar`).

Each monitor but the main one has a taskbar with no tray: Windows 11 draws just a clock at its
right end, which isn't a window, so its room is set aside by the taskbar's height (CLOCK_SHARE).
"""

from __future__ import annotations

from dataclasses import dataclass

# Another monitor's clock, two lines of time and date, starts 1.5 taskbar heights from its right
# edge (measured on Windows 11 at 100%); this leaves a little more
CLOCK_SHARE = 1.8


@dataclass(frozen=True)
class Rect:
    left: int
    top: int
    right: int
    bottom: int


@dataclass(frozen=True)
class Found:
    """A taskbar window, as Windows reports it."""

    bar: Rect
    monitor: Rect  # the whole of the monitor it's on
    topmost: bool
    tray_left: int | None  # where the tray starts: only the main taskbar has one


@dataclass(frozen=True)
class Taskbar:
    """A taskbar, and where the HUD goes on it: just left of `left`, centred in its height."""

    left: int
    top: int
    height: int
    main: bool  # the one with the tray
    showing: bool  # on screen and on top: see _showing


def taskbars(found: tuple[Found, ...]) -> tuple[Taskbar, ...]:
    """Every taskbar along the bottom or top of a monitor, the main one first, then the others
    from left to right: one hiding doesn't move the others, so each keeps its HUD."""
    # Not up the side of a monitor, nor empty
    kept = (
        Taskbar(
            left=_left(each),
            top=each.bar.top,
            height=each.bar.bottom - each.bar.top,
            main=each.tray_left is not None,
            showing=_showing(each),
        )
        for each in found
        if each.bar.right - each.bar.left > each.bar.bottom - each.bar.top
    )
    return tuple(sorted(kept, key=lambda each: (not each.main, each.left, each.top)))


def _left(found: Found) -> int:
    if found.tray_left is not None:
        return found.tray_left
    return found.bar.right - round((found.bar.bottom - found.bar.top) * CLOCK_SHARE)


def _showing(found: Found) -> bool:
    """All of it on its monitor (not slid away: auto-hide) and on top. Explorer takes a taskbar
    off the top while a full-screen window (a video, a game) covers its monitor, whichever window
    is in front; the HUD goes with it."""
    bar, screen = found.bar, found.monitor
    on_screen = screen.left <= bar.left and bar.right <= screen.right
    return on_screen and screen.top <= bar.top and bar.bottom <= screen.bottom and found.topmost
