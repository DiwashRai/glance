"""The overlay window, the HUD on the taskbar, the tray icon and Ctrl+Space, wired together. The
inbox folder is watched, so a message shows on the HUD as soon as it comes. The HUD's theme and
look are picked from the menu (the tray icon's, or the HUD's on a right-click) and kept for next
time."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QCoreApplication, QFileSystemWatcher, Qt
from PySide6.QtGui import QActionGroup, QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from app.controller import Controller, HudController
from app.core.hud import Choice, Key
from app.ui.fetcher import Fetcher
from app.ui.hud import Hud
from app.ui.window import Window
from app.win32.hotkey import Hotkey


class Shell:
    def __init__(
        self,
        app: QApplication,
        controller: Controller,
        hud: HudController,
        fetcher: Fetcher,
        fetch_minutes: int,
    ) -> None:
        self.controller = controller
        self.window = Window(controller)
        menu = _menu(self.window, hud.load(), self._picked)
        self.hud = Hud(hud, self.window.open, menu, fetcher, fetch_minutes)
        controller.inbox_changed()  # read again, which creates the folder, to watch
        self.watcher = QFileSystemWatcher([str(controller.store.inbox_path)])
        self.watcher.directoryChanged.connect(self._inbox_changed)
        self.hotkey = Hotkey(self.window.pressed)
        self.tray = _tray(self.window, menu)
        self.tray.activated.connect(self._tray_clicked)
        app.installNativeEventFilter(self.hotkey)
        app.aboutToQuit.connect(self.hotkey.unregister)
        # Python waits for the provider calls still running before the process ends: nothing of
        # glance stays on screen meanwhile
        app.aboutToQuit.connect(self.hud.hide)
        app.aboutToQuit.connect(self.window.hide)
        app.aboutToQuit.connect(self.tray.hide)
        app.aboutToQuit.connect(fetcher.stop)
        app.screenAdded.connect(self.hud.tick)  # a monitor comes or goes: a bar for each taskbar
        app.screenRemoved.connect(self.hud.tick)
        app.setQuitOnLastWindowClosed(False)  # it lives in the tray; Ctrl+Space opens it

    def start(self) -> None:
        """Registers Ctrl+Space (raising if another app has it), then shows the tray icon and the
        HUD."""
        self.hotkey.register()
        self.tray.show()
        self.hud.start()

    def _tray_clicked(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        """A left click opens it. Clicking the tray takes the focus first, which hides an open
        window, so a click always opens rather than toggling. A right-click only shows the menu."""
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.window.open()

    def _inbox_changed(self, _folder: str) -> None:
        """A message came, or one was cleared: the HUD, and the overlay if it's open, show it."""
        inbox = self.controller.inbox_changed()
        self.hud.tick()
        self.window.show_inbox(inbox)

    def _picked(self, key: Key, value: str) -> None:
        self.hud.picked(key, value)


def _tray(window: Window, menu: QMenu) -> QSystemTrayIcon:
    tray = QSystemTrayIcon(_icon(), window)
    tray.setToolTip("glance · Ctrl+Space")
    tray.setContextMenu(menu)
    return tray


def _menu(window: Window, choices: tuple[Choice, ...], chose: Callable[[Key, str], None]) -> QMenu:
    """Open, the HUD's choices, and quit."""
    menu = QMenu(window)
    menu.addAction("Open  (Ctrl+Space)").triggered.connect(window.open)
    for choice in choices:
        submenu = menu.addMenu(choice.title)
        group = QActionGroup(submenu)  # one ticked at a time
        for option in choice.options:
            action = submenu.addAction(option.name)
            action.setCheckable(True)
            action.setChecked(option.ticked)
            action.triggered.connect(
                lambda _checked=False, choice=choice, option=option: chose(choice.key, option.value)
            )
            group.addAction(action)
    menu.addSeparator()
    menu.addAction("Quit glance").triggered.connect(QCoreApplication.quit)
    return menu


def _icon() -> QIcon:
    """An orange dot, like the Active card's border."""
    pixmap = QPixmap(32, 32)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor("#f39c12"))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawEllipse(4, 4, 24, 24)
    painter.end()
    return QIcon(pixmap)
