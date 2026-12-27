"""Four designs for the Ctrl+Space worktop, to click through. A throwaway: nothing in `app` uses it.

    uv run prototypes/worktop/main.py

It opens a pretend desktop, so it runs beside the real glance. Ctrl+1 to Ctrl+4 change design,
Ctrl+Space opens and closes it. The tasks and goals are made up. The notes are real .md files, in a
folder of samples it makes in your temp folder; it never touches Todoist or your own notes.

`--shots <folder>` saves a picture of each design and quits.
"""

from __future__ import annotations

import re
import shutil
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import (
    Property,
    QFileSystemWatcher,
    QObject,
    QSaveFile,
    QTimer,
    QUrl,
    Signal,
    Slot,
)
from PySide6.QtGui import QColor, QFont, QGuiApplication, QSyntaxHighlighter, QTextCharFormat
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickTextDocument, QQuickWindow

HERE = Path(__file__).parent


class Highlighter(QSyntaxHighlighter):
    """Colours Markdown as it's typed, leaving the text itself alone."""

    def __init__(self, document: QObject, ink: str, accent: str, size: int) -> None:
        super().__init__(document)
        dim = QColor(ink)
        dim.setAlphaF(0.55)
        self.rules = [
            (re.compile(r"^#{1,6} .*"), self.look(QColor(ink), QFont.Weight.Bold, size + 5)),
            (re.compile(r"\*\*[^*]+\*\*"), self.look(QColor(ink), QFont.Weight.Bold)),
            (re.compile(r"`[^`]+`"), self.look(QColor(accent))),
            (
                re.compile(r"^\s*(?:[-*]|\d+\.) (?:\[ \])?"),
                self.look(QColor(accent), QFont.Weight.Bold),
            ),
            (re.compile(r"^\s*- \[x\].*"), self.look(dim, strike=True)),
        ]

    @staticmethod
    def look(
        colour: QColor, weight: QFont.Weight | None = None, size: int = 0, strike: bool = False
    ) -> QTextCharFormat:
        made = QTextCharFormat()
        made.setForeground(colour)
        if weight:
            made.setFontWeight(weight)
        if size:
            made.setProperty(QTextCharFormat.Property.FontPixelSize, size)
        made.setFontStrikeOut(strike)
        return made

    def highlightBlock(self, text: str) -> None:
        for pattern, look in self.rules:
            for match in pattern.finditer(text):
                self.setFormat(match.start(), match.end() - match.start(), look)


class Notes(QObject):
    """The .md files directly inside one folder. Anything else in it is ignored."""

    changed = Signal()  # a note was added, renamed or removed
    edited = Signal()  # the same notes, but the text of one may differ

    def __init__(self, folder: Path) -> None:
        super().__init__()
        self.folder = folder
        self.watcher = QFileSystemWatcher([str(folder)], self)
        self.watcher.directoryChanged.connect(self.look_again)
        self.known = self.find()

    def look_again(self) -> None:
        """Our own saves land here too, so the list is only rebuilt when it's really different."""
        found = self.find()
        if found == self.known:
            self.edited.emit()
        else:
            self.known = found
            self.changed.emit()

    @Property(list, notify=changed)
    def names(self) -> list[str]:
        return self.known

    def find(self) -> list[str]:
        found = [p.stem for p in self.folder.iterdir() if p.is_file() and p.suffix == ".md"]
        return sorted(found, key=lambda name: (name != "scratch", name.lower()))

    @Slot(str, result=str)
    def read(self, name: str) -> str:
        path = self.folder / f"{name}.md"
        return path.read_text(encoding="utf-8") if path.is_file() else ""

    @Slot(str, str)
    def save(self, name: str, text: str) -> None:
        if name and text != self.read(name):
            file = QSaveFile(
                str(self.folder / f"{name}.md")
            )  # swapped in whole, never half written
            if file.open(QSaveFile.OpenModeFlag.WriteOnly):
                file.write(text.encode("utf-8"))
                file.commit()

    @Slot(str)
    def jot(self, line: str) -> None:
        self.save("scratch", f"{self.read('scratch').rstrip()}\n\n{line}\n")

    @Slot(QQuickTextDocument, str, str, int)
    def style(self, document: QQuickTextDocument, ink: str, accent: str, size: int) -> None:
        Highlighter(document.textDocument(), ink, accent, size)


def sample_folder() -> Path:
    folder = Path(tempfile.gettempdir()) / "glance-worktop-notes"
    folder.mkdir(exist_ok=True)
    for sample in (HERE / "samples").iterdir():
        if not (folder / sample.name).exists():
            shutil.copyfile(sample, folder / sample.name)
    return folder


def take_shots(window: QQuickWindow, folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    steps = [(design, timing) for design in range(4) for timing in (False, True)]

    def step() -> None:
        if not steps:
            QGuiApplication.quit()
            return
        design, timing = steps.pop(0)
        window.setProperty("design", design)
        window.setProperty("timing", timing)

        def grab() -> None:
            window.grabWindow().save(str(folder / f"{design + 1}{'-timer' if timing else ''}.png"))
            step()

        QTimer.singleShot(1600, grab)

    QTimer.singleShot(800, step)


def main() -> int:
    app = QGuiApplication(sys.argv)
    font = QFont()
    font.setFamilies(["Segoe UI Variable Text", "Segoe UI", "Inter"])
    font.setPixelSize(15)
    app.setFont(font)
    notes = Notes(sample_folder())
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("notes", notes)
    engine.load(QUrl.fromLocalFile(str(HERE / "Desktop.qml")))
    if not engine.rootObjects():
        return 1
    if "--shots" in sys.argv:
        window = engine.rootObjects()[0]
        assert isinstance(window, QQuickWindow)
        take_shots(window, Path(sys.argv[sys.argv.index("--shots") + 1]))
    code = app.exec()
    del engine  # before the notes it shows
    return code


if __name__ == "__main__":
    raise SystemExit(main())
