"""One set of overlays, the one in use, and the prototype's own keys. The pretend desktop and the
live windows are both a `Bench`: they differ in where the overlay goes and what's under it."""

from __future__ import annotations

from collections.abc import Callable

from notepad import NotePad
from overlay import Ears, Overlay, Receipt, Summon
from PySide6.QtCore import QRect, Qt, QTimer
from reused import STATES, Session
from settings import Settings

KEYS = (Qt.Key.Key_1, Qt.Key.Key_2, Qt.Key.Key_3, Qt.Key.Key_4, Qt.Key.Key_5)


class Bench(Ears):
    def __init__(
        self, session: Session, overlays: list[Overlay], screen: Callable[[], QRect]
    ) -> None:
        self.session, self.overlays, self.screen = session, overlays, screen
        super().__init__(Summon(overlays[0], screen))
        self.pad, self.receipt = NotePad(session), Receipt(session)
        self.settings = Settings(session)
        self.day = next(iter(STATES))
        self.switched: Callable[[], None] = lambda: None
        self.extra: dict[Qt.Key, Callable[[], None]] = {Qt.Key.Key_F7: self.next_day}
        for overlay in overlays:
            overlay.said.connect(self.say)
            overlay.came.connect(self.receipt.hide)
        session.opened.connect(self.opened)
        self.clock = QTimer(self, interval=1000)
        self.clock.timeout.connect(session.tick)
        self.clock.start()
        overlays[0].take(self.pad)

    @property
    def overlay(self) -> Overlay:
        return self.summon.overlay

    def pick(self, index: int) -> None:
        """Another design. If one is open, the other opens in its place."""
        was = self.overlay.isVisible()
        if was:
            self.overlay.leave()
        self.summon = Summon(self.overlays[index], self.screen)
        self.overlay.take(self.pad)
        if was:
            self.tap()
        self.switched()

    def tap(self) -> None:
        """What a tap on Ctrl+Space does, from a click."""
        self.summon.pressed()
        self.summon.released()

    def say(self, words: str) -> None:
        self.receipt.say(words, self.screen())

    def opened(self) -> None:
        """Settings are an ordinary window, so the overlay makes way for it."""
        if self.session.view == "Config":
            self.overlay.leave()
            self.settings.present()

    def set_day(self, day: str) -> None:
        self.day = day
        self.session.load(STATES[day]())
        self.switched()

    def next_day(self) -> None:
        names = list(STATES)
        self.set_day(names[(names.index(self.day) + 1) % len(names)])

    def other(self, key: Qt.Key, ctrl: bool) -> bool:
        if ctrl and key in KEYS[: len(self.overlays)]:
            self.pick(KEYS.index(key))
            return True
        if key not in self.extra:
            return False
        self.extra[key]()
        return True
