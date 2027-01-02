"""A pretend Windows desktop: an app, the taskbar with glance's own part of it, and the overlay.

The yellow bar along the top, outside the pretend screen, belongs to the prototype and not to any
design.
"""

from __future__ import annotations

from apps import APPS, made, picture
from bench import Bench
from overlay import Overlay
from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPaintEvent, QPixmap, QResizeEvent
from PySide6.QtWidgets import QWidget
from reused import (
    DAY,
    HOUR,
    MEDIUM,
    MINUTE,
    Canvas,
    Session,
    Surface,
    clock,
    countdown,
    metrics,
)

TASKBAR = 48
STRIP = 32
COUNTS = (("Mail", 4), ("Reviews", 2), ("Chat", 1))
ICONS = ("#4cc2ff", "#ffb900", "#7fba00", "#f25022", "#b4a0ff", "#00b7c3")


class Screen(Surface):
    """The pretend screen: everything a picture shows."""

    def __init__(self, session: Session, bench: Bench, parent: QWidget | None = None) -> None:
        super().__init__(session, parent)
        self.bench = bench
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.app = next(iter(APPS))
        self.painted: dict[tuple[str, QSize, float], QPixmap] = {}

    def work(self) -> QRect:
        return self.rect().adjusted(0, 0, 0, -TASKBAR)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        """My work, or the taskbar. Either way an open overlay goes."""
        if self.bench.overlay.isVisible():
            self.bench.overlay.leave()
        else:
            super().mousePressEvent(event)

    def draw(self, c: Canvas) -> None:
        work, scale = self.work(), self.devicePixelRatioF()
        key = (self.app, work.size(), scale)
        if key not in self.painted:
            self.painted = {key: picture(self.app, work.size(), scale)}
        c.p.drawPixmap(0, 0, self.painted[key])
        self.draw_taskbar(c, work.bottom() + 1)

    def draw_taskbar(self, c: Canvas, top: int) -> None:
        """Glance's part is the active task, a countdown while one runs, and the counts."""
        theme, desk, wide = c.theme, self.session.desk, self.width()
        middle = top + TASKBAR / 2
        c.p.fillRect(QRectF(0, top, wide, TASKBAR), theme.side)
        c.p.fillRect(QRectF(0, top, wide, 1), theme.line)
        for i, shade in enumerate(ICONS):
            c.box(QRectF(wide / 2 - 120 + i * 42, middle - 10, 20, 20), QColor(shade), 5)
        now = desk.active
        words = now.title if now else "Nothing active"
        room = wide / 2 - 250  # Windows' own icons start there, and a countdown needs some too
        long = min(room, metrics(14, MEDIUM).horizontalAdvance(words))
        spot = QRectF(12, top + 6, long + 44, TASKBAR - 12)
        if self.hit(spot, self.bench.tap):
            c.box(spot, theme.hover)
        c.dot(28, middle, 3.5, theme.now if now else theme.edge)
        x = c.text(42, middle, words, theme.ink if now else theme.faint, 14, MEDIUM, room=room)
        if desk.timer_ends:
            left = desk.seconds_left()
            c.text(x + 22, middle, countdown(left) if left else "Time's up", theme.now, 14)
        x = wide - 24.0
        time = clock(desk.moment % DAY // MINUTE * MINUTE / HOUR)
        c.text(x, middle, time, theme.ink, 13, align=1)
        x -= metrics(13).horizontalAdvance(time) + 36
        for name, count in reversed(COUNTS):
            c.text(x, middle, str(count), theme.ink, 14, MEDIUM, align=1)
            left = x - metrics(14, MEDIUM).horizontalAdvance(str(count)) - 6
            c.text(left, middle, name, theme.faint, 12, align=1)
            x = left - metrics(12).horizontalAdvance(name) - 20


class Desktop(QWidget):
    def __init__(self, session: Session, overlays: list[Overlay]) -> None:
        super().__init__()
        self.setWindowTitle("Glance overlay prototype")
        self.bench = Bench(session, overlays, self.work)
        self.screen_ = Screen(session, self.bench, self)
        self.bench.receipt.setParent(self.screen_)
        for overlay in overlays:
            overlay.setParent(self.screen_)
            overlay.gone.connect(self.screen_.setFocus)
        self.bench.switched = self.update
        self.bench.extra[Qt.Key.Key_F6] = self.next_app
        self.screen_.setFocus()

    def work(self) -> QRect:
        return self.screen_.work()

    def next_app(self) -> None:
        names = list(APPS)
        self.screen_.app = names[(names.index(self.screen_.app) + 1) % len(names)]
        self.screen_.update()

    def resizeEvent(self, event: QResizeEvent) -> None:
        del event
        self.screen_.setGeometry(0, STRIP, self.width(), self.height() - STRIP)
        overlay = self.bench.overlay
        if overlay.isVisible():
            overlay.setGeometry(overlay.area(self.work()))

    def tabs(self) -> list[tuple[float, float, str]]:
        measure, x, found = metrics(13, MEDIUM), 170.0, list[tuple[float, float, str]]()
        for i, overlay in enumerate(self.bench.overlays):
            words = f"Ctrl+{i + 1}  {overlay.name}"
            found.append((x, measure.horizontalAdvance(words), words))
            x += found[-1][1] + 28
        return found

    def paintEvent(self, event: QPaintEvent) -> None:
        """Yellow, and off the screen, so that it can't be taken for a part of the design."""
        del event
        p = QPainter(self)
        p.fillRect(QRectF(0, 0, self.width(), STRIP), QColor("#ffd43b"))
        ink, middle, x = QColor("#1f2328"), 21.0, 0.0
        p.setPen(ink)
        p.setFont(made(("Segoe UI", "Inter"), 13, 800))
        p.drawText(QPointF(16, middle), "PROTOTYPE KEYS")
        p.setFont(made(("Segoe UI", "Inter"), 13, 500))
        for overlay, (left, wide, words) in zip(self.bench.overlays, self.tabs(), strict=True):
            p.drawText(QPointF(left, middle), words)
            if overlay is self.bench.overlay:
                p.fillRect(QRectF(left, middle + 5, wide, 2), ink)
            x = left + wide + 60
        rest = f"F6  app underneath      F7  another day ({self.bench.day})"
        p.drawText(QPointF(x, middle), f"{rest}      Ctrl+Space  tap it, or hold it")
        p.end()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        for i, (x, wide, _) in enumerate(self.tabs()):
            if event.position().y() < STRIP and x - 10 < event.position().x() < x + wide + 10:
                self.bench.pick(i)
