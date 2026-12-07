"""The HUD: a row on every taskbar, just left of the tray on the main one and of the clock on the
others, in one of board W9's looks, picked from the menu:
- **box:** a box, dark (C) or light (E), each count its icon then its number;
- **tray-native:** drawn straight onto the taskbar (A, B), each count its icon with the number
  in a badge on its corner.
Light or dark is picked from the menu too, or follows the taskbar. A number is plain while calm,
orange when high and red when very high; a count of 0 shows its icon alone. While messages for
me are waiting, a yellow dot goes first, on the side towards the middle of the screen.

Every 2 seconds, and when a monitor comes or goes, it finds the taskbars showing, sits on each
and lifts itself back above them. One hides with its taskbar (a full-screen video or game on
that monitor, or auto-hide). It only redraws when what it shows has changed. A click on any of
them opens the overlay; a right-click shows the tray icon's menu.

The counts are fetched when it starts and every `fetch_minutes`, off the Qt thread. Each entry is
drawn as soon as its own answer comes back.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QObject, QPoint, QRect, QRectF, Qt, QTimer, Slot
from PySide6.QtGui import QColor, QFont, QGuiApplication, QMouseEvent, QPainter, QScreen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QMenu, QWidget

from app.controller import HudController
from app.core.hud import Dot, HudView, Icon, Item, Key, Label, Level, NoCounts, Row, Shown, Symbol
from app.core.taskbar import Taskbar
from app.ui import icons, theme
from app.ui.fetcher import Fetcher
from app.win32.taskbar import lift

TICK_MS = 2000
GAP = 8  # between the HUD and the tray, in Qt pixels
HEIGHT_SHARE = 0.72  # of the taskbar's height
SIZE = 17  # the numbers' text, in Qt pixels; the icons are a little bigger
BADGE = 12  # a tray-native badge's text


class Hud(QObject):
    """A bar on each taskbar, all showing the same. A bar is made when a taskbar first appears,
    and hides with it. A `QObject`, made on the Qt thread, so a finished fetch reaches `fetched`
    there."""

    def __init__(
        self,
        controller: HudController,
        clicked: Callable[[], None],
        menu: QMenu,
        fetcher: Fetcher,
        fetch_minutes: int,
    ) -> None:
        super().__init__()
        self.controller = controller
        self.clicked = clicked
        self.menu = menu
        self.fetcher = fetcher
        self.fetch_minutes = fetch_minutes
        self.bars: list[_Bar] = []
        self.timer = QTimer()
        self.timer.timeout.connect(self.tick)
        self.due_timer = QTimer()
        self.due_timer.timeout.connect(controller.due)
        fetcher.finished.connect(self.fetched, Qt.ConnectionType.QueuedConnection)

    def start(self) -> None:
        """The first fetch and check run once the app is running, so a problem in them (a failed
        taskbar read, say) is shown in the overlay instead of stopping glance from starting."""
        QTimer.singleShot(0, self.controller.start)
        QTimer.singleShot(0, self.tick)
        self.timer.start(TICK_MS)
        self.due_timer.start(self.fetch_minutes * 60_000)

    def tick(self) -> None:
        self._draw(self.controller.tick())

    @Slot(int)
    def fetched(self, index: int) -> None:
        """An entry's job is done. Its result is stored and drawn before a job's own error (a
        glance bug) is raised, so the entry can be asked again."""
        result, error = self.fetcher.take(index)
        self._draw(self.controller.fetched(index, result))
        if error:
            raise error

    def hide(self) -> None:
        for bar in self.bars:
            bar.hide()

    def picked(self, key: Key, value: str) -> None:
        self._draw(self.controller.picked(key, value))

    def _draw(self, view: HudView) -> None:
        while len(self.bars) < len(view.taskbars):
            self.bars.append(_Bar(self.clicked, self.menu))
        showing = [
            (bar, taskbar)
            for bar, taskbar in zip(self.bars, view.taskbars, strict=False)
            if taskbar.showing
        ]
        for bar in set(self.bars) - {bar for bar, _ in showing}:
            bar.hide()
        if view.row:
            for bar, taskbar in showing:
                bar.show_on(taskbar, view.row)


class _Bar(QWidget):
    """The HUD on one taskbar."""

    def __init__(self, clicked: Callable[[], None], menu: QMenu) -> None:
        super().__init__()
        self.clicked = clicked
        self.menu = menu
        self.shown: Row | None = None
        self.setWindowTitle("glance HUD")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool  # no taskbar button
            | Qt.WindowType.WindowDoesNotAcceptFocus  # clicking it never takes the focus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips)  # it's never the active window
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.frame = QFrame(self)
        self.frame.setObjectName("hud")  # so the box style applies to the box, not its contents
        self.row = QHBoxLayout(self.frame)
        self.row.setContentsMargins(10, 0, 10, 0)
        self.row.setSpacing(12)
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.frame)
        self.items: list[QWidget] = []

    def show_on(self, tray: Taskbar, shown: Row) -> None:
        if shown != self.shown:  # drawn at least once
            self.shown = shown
            self._draw(shown)
        self._place(tray, _screen(tray))
        self.show()
        lift(int(self.winId()))

    def mousePressEvent(self, event: QMouseEvent) -> None:
        super().mousePressEvent(event)
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked()
        elif event.button() == Qt.MouseButton.RightButton:
            self.menu.popup(event.globalPosition().toPoint())

    def _draw(self, shown: Row) -> None:
        for item in self.items:
            self.row.removeWidget(item)
            item.hide()
            item.deleteLater()
        style = LIGHT if shown.light else DARK
        box = f"background: {style.box}; border: 1px solid {style.edge}; border-radius: 8px;"
        native = "background: transparent; border: none;"
        self.frame.setStyleSheet(f"QFrame#hud {{ {native if shown.native else box} }}")
        self.items = [_item(item, shown.native, style) for item in shown.items]
        for item in self.items:
            self.row.addWidget(item, alignment=Qt.AlignmentFlag.AlignVCenter)  # its own height
            item.show()  # now, so its width counts when the HUD is measured and placed

    def _place(self, tray: Taskbar, screen: QScreen) -> None:
        """Tray rectangles are in real pixels. Qt keeps each screen's top-left corner where it
        really is, and scales what's inside it by the screen's own factor."""
        origin, scale = screen.geometry().topLeft(), screen.devicePixelRatio()
        height = int(tray.height / scale * HEIGHT_SHARE)
        self.setFixedHeight(height)
        self.adjustSize()
        x = origin.x() + int((tray.left - origin.x()) / scale) - self.width() - GAP
        y = origin.y() + int((tray.top + tray.height / 2 - origin.y()) / scale - height / 2)
        self.move(x, y)


def _screen(tray: Taskbar) -> QScreen:
    """The screen a taskbar is on, found by where it really is."""
    inside = QPoint(tray.left - 1, tray.top + tray.height // 2)
    for screen in QGuiApplication.screens():
        logical = screen.geometry()
        if QRect(logical.topLeft(), logical.size() * screen.devicePixelRatio()).contains(inside):
            return screen
    return QGuiApplication.primaryScreen()


@dataclass(frozen=True)
class _Style:
    box: str
    edge: str
    icon: str  # in the box
    text: str  # a calm number in the box
    high: str
    alert: str
    tray: str  # icons drawn straight onto the taskbar
    badge: str  # a calm badge, with `badge_ink` on it
    badge_ink: str
    dot: str
    ring: str  # around the dot, so it stands out on either


DARK = _Style(
    theme.CARD,
    theme.BORDER,
    theme.KEY,
    theme.TEXT,
    theme.ORANGE,
    theme.RED,
    "#d4d4d8",
    "#3a3a3f",
    theme.BRIGHT,
    theme.YELLOW,
    theme.YELLOW_GLOW,
)
LIGHT = _Style(
    theme.HUD_LIGHT_BOX,
    theme.HUD_LIGHT_EDGE,
    theme.HUD_LIGHT_ICON,
    theme.HUD_LIGHT_TEXT,
    theme.HUD_LIGHT_ORANGE,
    theme.HUD_LIGHT_RED,
    "#1f1f22",
    "#cfcfd4",
    "#111113",
    theme.HUD_LIGHT_YELLOW,
    theme.HUD_LIGHT_RING,
)


def _item(item: Item, native: bool, style: _Style) -> QWidget:
    match item:
        case Dot(tip=tip):
            return _dot(tip, style)
        case NoCounts(tip=tip):
            return _no_counts(tip, style, native)
        case Shown() if native:
            return _badged(item, style)
        case Shown():
            return _boxed(item, style)


def _dot(tip: str, style: _Style) -> QLabel:
    """A yellow dot, ringed so it stands out on either theme."""
    drawn = icons.blank(12)
    painter = QPainter(drawn)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    for colour, inset in ((style.ring, 0.5), (style.dot, 2.0)):
        painter.setBrush(QColor(colour))
        painter.drawEllipse(QRectF(inset, inset, 12 - 2 * inset, 12 - 2 * inset))
    painter.end()
    dot = QLabel()
    dot.setPixmap(drawn)
    dot.setFixedSize(20, 20)  # room around it, so its tooltip is easy to hover
    dot.setAlignment(Qt.AlignmentFlag.AlignCenter)
    dot.setToolTip(tip)
    return dot


def _no_counts(tip: str, style: _Style, native: bool) -> QWidget:
    """A grey tick."""
    tick = _text("✓", style.tray if native else style.icon, SIZE + 5, QFont.Weight.Bold)
    tick.setToolTip(tip)
    return tick


def _boxed(count: Shown, style: _Style) -> QWidget:
    """Its icon or label, then its number: plain, orange when high, red when very high."""
    colour = _by_level(count.level, (style.text, style.high, style.alert))
    number = _text(count.number, colour, SIZE, QFont.Weight.Bold)
    cell = _beside(_symbol(count.symbol, style.icon), number)
    number.setVisible(count.numbered)
    cell.setToolTip(count.tip)
    return cell


def _badged(count: Shown, style: _Style) -> QWidget:
    """Its icon in the taskbar's colour, with its number in a badge on the bottom-right corner:
    grey, orange when high, red when very high."""
    fill = _by_level(count.level, (style.badge, theme.ORANGE, theme.BADGE_RED))
    ink = _by_level(count.level, (style.badge_ink, "#1a1206", theme.BRIGHT))
    cell = QWidget()
    symbol = _symbol(count.symbol, style.tray)
    symbol.setParent(cell)
    symbol.adjustSize()
    cell.setToolTip(count.tip)
    if not count.numbered:  # as tall as one with a badge, so the icons line up
        cell.setFixedSize(symbol.width(), symbol.height() + 8)
        return cell
    badge = _text(count.number, ink, BADGE, QFont.Weight.Bold)
    badge.setParent(cell)
    badge.setStyleSheet(f"color: {ink}; background: {fill}; border-radius: 8px; padding: 0 4px;")
    badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
    badge.setFixedHeight(17)
    badge.setMinimumWidth(17)
    badge.adjustSize()
    # On an icon's corner; after a text label, so it doesn't cover the last letter
    left = symbol.width() + (2 if isinstance(count.symbol, Label) else -7)
    top = symbol.height() - 9
    badge.move(left, top)
    cell.setFixedSize(left + badge.width(), top + badge.height())
    return cell


def _by_level(level: Level, colours: tuple[str, str, str]) -> str:
    calm, high, very_high = colours
    return {"calm": calm, "high": high, "very high": very_high}[level]


def _symbol(symbol: Symbol, colour: str) -> QLabel:
    """Its label, or an outline icon if the entry names one in icons.HUD, else its icon text."""
    match symbol:
        case Label(text=text):
            return _text(text, colour, SIZE, QFont.Weight.DemiBold)
        case Icon(name=name) if name in icons.HUD:
            drawn = QLabel()
            drawn.setPixmap(icons.pixmap(icons.HUD[name], colour, SIZE + 2))
            return drawn
        case Icon(name=name):
            return _text(name, colour, SIZE)  # the number's size, so every count is as tall


def _text(text: str, colour: str, size: int, weight: QFont.Weight = QFont.Weight.Normal) -> QLabel:
    shown = theme.label(text, "dim", size, weight)
    shown.setStyleSheet(f"color: {colour};")
    return shown


def _beside(*widgets: QWidget) -> QWidget:
    cell = QWidget()
    row = QHBoxLayout(cell)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(5)
    for widget in widgets:
        row.addWidget(widget)
    return cell
