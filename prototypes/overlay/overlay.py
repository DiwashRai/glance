"""What every design shares: how it comes, how it goes, and who has the keyboard.

    held   Ctrl+Space shows it and the app underneath keeps the keyboard; letting go hides it.
    tapped it takes the keyboard. It goes when a line is done, on Esc or Ctrl+Space, or when I
           click my work.

A design says where it sits (`area`) and what it draws. It covers only what it draws on, and knows
nothing of what's underneath.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

from entry import Entry, Hints, Keys
from notepad import NotePad
from PySide6.QtCore import QElapsedTimer, QEvent, QObject, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QKeyEvent, QMouseEvent, QResizeEvent
from PySide6.QtWidgets import QApplication, QWidget
from reused import Canvas, Session, Surface, metrics

LOOKING: Hints = (("Ctrl", "let go and it's gone"),)
HOLD_MS = 300  # as in today's app: held this long is a look, not a tap
RECEIPT_MS = 2200


class Overlay(Surface):
    came = Signal()
    gone = Signal()
    said = Signal(str)
    name = ""
    size_ = 20  # the command line's text
    keys = Keys(())

    def __init__(self, session: Session, parent: QWidget | None = None) -> None:
        super().__init__(session, parent)
        self.entry = Entry(session, self.size_, self)
        self.entry.went.connect(self.went)
        self.entry.arrow.connect(self.arrow)
        self.pad: NotePad | None = None
        self.looking = False  # the keys have been held long enough that I'm having a look
        self.in_use = False  # as a window of its own, whether it has had the keyboard yet
        session.opened.connect(self.follow)
        session.changed.connect(self.place)
        self.hide()

    def area(self, screen: QRect) -> QRect:
        """Where it goes on a screen whose taskbar is already taken off."""
        return screen

    def place(self) -> None:
        """Put the command line and the note where they go. What's drawn may have moved them."""

    def resizeEvent(self, event: QResizeEvent) -> None:
        del event
        self.place()

    # Coming and going

    def appear(self, screen: QRect) -> None:
        """Without the keyboard, for as long as the keys are held."""
        self.session.picked, self.in_use, self.looking = 0, False, False
        self.setGeometry(self.area(screen))
        self.session.show("Home")
        self.show()
        self.raise_()
        self.came.emit()

    def settle(self) -> None:
        """It was a tap, so it stays, ready to type. Leftover text is selected, so typing
        replaces it."""
        self.activateWindow()
        self.entry.setFocus()
        self.entry.field.selectAll()

    def walk(self) -> bool:
        """Space again with Ctrl still down. True if that means something here."""
        return False

    def let_go(self) -> None:
        """The keys were let go after a walk."""

    def looked(self) -> None:
        """I'm reading, not about to type, so the keys to press don't matter."""
        self.looking = True
        self.place()
        self.update()

    def shown_keys(self) -> Keys:
        return replace(self.keys, idle=LOOKING) if self.looking else self.keys

    def held_key(self, key: Qt.Key) -> bool:
        """Another key with Ctrl still down. True if that means something here."""
        del key
        return False

    def leave(self) -> None:
        if self.pad:
            self.pad.save()
        if self.session.breaking():
            self.session.close_steps()
        self.hide()
        self.gone.emit()

    def went(self, message: str) -> None:
        self.leave()
        self.said.emit(message)

    def changeEvent(self, event: QEvent) -> None:
        """Over the real desktop, going to another window puts it away, like a menu."""
        super().changeEvent(event)
        if event.type() != QEvent.Type.ActivationChange or not self.isWindow():
            return
        if self.isActiveWindow():
            self.in_use = True
        elif self.in_use and self.isVisible():
            self.leave()

    # The keyboard

    def take(self, pad: NotePad) -> None:
        """There's one note editor, so that two can't save over each other. It moves here."""
        self.pad = pad
        pad.setParent(self)
        self.place()
        self.follow()

    def follow(self) -> None:
        """Show what the session is on. The command line has the keys, except in a note."""
        session, pad = self.session, self.pad
        if not pad or pad.parentWidget() is not self:
            return
        writing = session.view == "Notes"
        if not writing:
            pad.save()
        pad.setVisible(writing)
        if self.isVisible():
            (pad if writing and session.note else self.entry).setFocus()

    def arrow(self, by: int) -> None:
        if self.session.view == "Home" and by:
            self.session.move_choice(by)
        elif self.session.view == "Notes" and by < 0 and self.pad:
            self.pad.setFocus()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        session, key = self.session, event.key()
        ctrl = event.modifiers() & Qt.KeyboardModifier.ControlModifier
        if key == Qt.Key.Key_Escape and session.view == "Home":
            self.leave()
        elif key == Qt.Key.Key_Escape:
            session.show("Home")
        elif ctrl and key == Qt.Key.Key_K:
            self.entry.setFocus()
        elif ctrl and key == Qt.Key.Key_N:
            session.add_note()
        elif ctrl and key == Qt.Key.Key_Comma:
            session.show("Config")
        else:
            event.ignore()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        """A click on my work, not on something here, puts it away."""
        super().mousePressEvent(event)
        if not self.under() and not self.covers(event.position().y()):
            self.leave()

    def covers(self, y: float) -> bool:
        """Is this height part of the overlay, or just my work showing through?"""
        del y
        return True


class Summon:
    """Ctrl+Space as one gesture. Whoever hears the keys, the pretend desktop or Windows, calls
    `pressed` and `released`."""

    def __init__(self, overlay: Overlay, screen: Callable[[], QRect]) -> None:
        self.overlay, self.screen = overlay, screen
        self.holding = self.walked = False
        self.since = QElapsedTimer()
        self.look = QTimer(overlay, singleShot=True, interval=HOLD_MS)
        self.look.timeout.connect(overlay.looked)

    def pressed(self) -> None:
        overlay = self.overlay
        self.look.stop()
        if self.holding and overlay.walk():
            self.walked = True
        elif overlay.isVisible():
            self.holding = False
            overlay.leave()
        else:
            self.holding, self.walked = True, False
            self.since.start()
            self.look.start()
            overlay.appear(self.screen())

    def released(self) -> None:
        if not self.holding:
            return
        self.holding = False
        self.look.stop()
        if self.walked:
            self.overlay.let_go()
        elif self.since.elapsed() >= HOLD_MS:
            self.overlay.leave()
        else:
            self.overlay.settle()


class Ears(QObject):
    """Hears Ctrl+Space, and the keys used while Ctrl is down, before any widget does."""

    def __init__(self, summon: Summon) -> None:
        super().__init__()
        self.summon = summon
        app = QApplication.instance()
        assert app
        app.installEventFilter(self)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if not isinstance(event, QKeyEvent) or not isinstance(watched, QWidget):
            return False
        key = Qt.Key(event.key())
        if event.type() == QEvent.Type.KeyRelease:
            if key == Qt.Key.Key_Control and not event.isAutoRepeat():
                self.summon.released()
            return False
        if event.type() != QEvent.Type.KeyPress:
            return False
        ctrl = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
        if ctrl and key == Qt.Key.Key_Space:
            if not event.isAutoRepeat():
                self.summon.pressed()
            return True
        return self.other(key, ctrl) or (self.summon.holding and self.summon.overlay.held_key(key))

    def other(self, key: Qt.Key, ctrl: bool) -> bool:
        """A key of the prototype's own. True if it was one."""
        del key, ctrl
        return False


class Receipt(Surface):
    """What was just done, in one line above the taskbar, for two seconds. My work has the
    keyboard back already."""

    def __init__(self, session: Session, parent: QWidget | None = None) -> None:
        super().__init__(session, parent)
        self.words = ""
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.ending = QTimer(self, singleShot=True, interval=RECEIPT_MS)
        self.ending.timeout.connect(self.hide)
        self.hide()

    def say(self, words: str, screen: QRect) -> None:
        self.words = words
        wide = min(screen.width() - 80, round(metrics(15).horizontalAdvance(words)) + 54)
        left = screen.center().x() - wide // 2
        self.setGeometry(left, screen.bottom() - 60, wide, 40)
        self.show()
        self.raise_()
        self.ending.start()

    def draw(self, c: Canvas) -> None:
        theme = c.theme
        c.box(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), theme.side, 8, theme.rim)
        c.tick(20, 20, theme.chip, theme.ink)
        c.text(36, 20, self.words, theme.ink, 15, room=self.width() - 46)
