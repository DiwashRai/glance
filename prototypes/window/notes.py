"""The notes: plain files in one folder, edited in place and saved as I type."""

from __future__ import annotations

import re

from canvas import Canvas, Surface
from desk import NUMBER
from look import BODY, INSET, MEDIUM, NEXT, SEMI, SMALL, TINY, font, metrics
from PySide6.QtCore import QEvent, QObject, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QKeyEvent,
    QPalette,
    QResizeEvent,
    QSyntaxHighlighter,
    QTextBlockFormat,
    QTextCharFormat,
    QTextCursor,
    QTextDocument,
)
from PySide6.QtWidgets import QTextEdit, QWidget
from session import Session

HEAD = 56
MARKS = (
    (re.compile(r"\*\*(.+?)\*\*"), "bold"),
    (re.compile(r"`(.+?)`"), "code"),
)
LEAD = re.compile(r"^(\s*)([-*]|\d+\.)\s(\[[ xX]\])?")
HASHES = re.compile(r"^(#{1,6})\s")


class Marks(QSyntaxHighlighter):
    """Quietens the marks and lets the words stand out. The text itself stays as typed."""

    def __init__(self, document: QTextDocument, session: Session) -> None:
        super().__init__(document)
        self.session = session

    def look(self, color: QColor, bold: bool = False, size: int = 0) -> QTextCharFormat:
        made = QTextCharFormat()
        if size or bold:
            made.setFont(font(size or 14, SEMI))
        made.setForeground(color)
        return made

    def highlightBlock(self, text: str) -> None:
        theme = self.session.theme
        quiet = self.look(theme.faint)
        heading = HASHES.match(text)
        if heading:
            size = {1: 20, 2: 16}.get(len(heading[1]), 14)
            self.setFormat(0, len(text), self.look(theme.ink, True, size))
            faded = self.look(theme.edge, True, size)
            self.setFormat(0, len(heading[0]), faded)
            return
        lead = LEAD.match(text)
        if lead:
            self.setFormat(0, lead.end(), quiet)
            if lead[3] and lead[3] != "[ ]":
                self.setFormat(0, len(text), quiet)
        for pattern, kind in MARKS:
            for found in pattern.finditer(text):
                inside = self.look(theme.ink, bold=kind == "bold")
                if kind == "code":
                    inside.setFont(font(BODY, mono=True))
                    inside.setBackground(theme.hover)
                self.setFormat(found.start(), len(found[0]), quiet)
                self.setFormat(found.start(1), len(found[1]), inside)


class Notes(Surface):
    def __init__(self, session: Session, parent: QWidget | None = None) -> None:
        super().__init__(session, parent)
        self.name = ""
        self.ends = "\n"  # how the open file ends its lines, kept when saving
        self.editor = QTextEdit(self)
        self.editor.setFrameShape(QTextEdit.Shape.NoFrame)
        self.editor.setFont(font(14))
        self.editor.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.editor.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.editor.setAcceptRichText(False)
        self.editor.setTabStopDistance(28)
        self.editor.installEventFilter(self)
        self.marks = Marks(self.editor.document(), session)
        self.waiting = QTimer(self, singleShot=True, interval=400)
        self.waiting.timeout.connect(self.save)
        self.editor.document().contentsChanged.connect(self.typed)
        self.setFocusProxy(self.editor)
        session.note_opened.connect(self.read)
        session.changed.connect(self.dress)
        self.dress()

    def dress(self) -> None:
        theme, palette = self.session.theme, QPalette()
        palette.setColor(QPalette.ColorRole.Base, theme.page)
        palette.setColor(QPalette.ColorRole.Text, theme.ink)
        palette.setColor(QPalette.ColorRole.Highlight, theme.chip)
        palette.setColor(QPalette.ColorRole.HighlightedText, theme.ink)
        if self.editor.palette().color(QPalette.ColorRole.Base) != theme.page:
            self.editor.setPalette(palette)
            self.marks.rehighlight()

    def read(self) -> None:
        self.save()
        self.name = self.session.note
        path = self.session.notes / self.name
        text = path.read_bytes().decode("utf-8") if self.name and path.is_file() else ""
        self.ends = "\r\n" if "\r\n" in text else "\n"
        self.editor.document().blockSignals(True)
        self.editor.setPlainText(text)
        cursor, tall = self.editor.textCursor(), QTextBlockFormat()
        tall.setLineHeight(145, QTextBlockFormat.LineHeightTypes.ProportionalHeight.value)
        cursor.select(QTextCursor.SelectionType.Document)
        cursor.mergeBlockFormat(tall)
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self.editor.setTextCursor(cursor)
        self.editor.document().clearUndoRedoStacks()
        self.editor.document().blockSignals(False)
        self.marks.rehighlight()
        self.editor.setEnabled(bool(self.name))
        self.waiting.stop()
        self.update()

    def typed(self) -> None:
        if self.name:
            self.waiting.start()

    def save(self) -> None:
        """Write only when the text differs, so opening a note never touches its file."""
        self.waiting.stop()
        if not self.name:
            return
        path = self.session.notes / self.name
        # toPlainText would turn hard spaces into plain ones, so the raw text is what's saved
        raw = self.editor.document().toRawText().replace("\u2029", "\n").replace("\u2028", "\n")
        data = raw.replace("\n", self.ends).encode("utf-8")
        if not path.is_file() or path.read_bytes() != data:
            path.write_bytes(data)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """Ctrl+Enter ticks the box on the line I'm on."""
        if watched is not self.editor or not isinstance(event, QKeyEvent):
            return False
        ctrl = event.modifiers() & Qt.KeyboardModifier.ControlModifier
        if event.type() == QEvent.Type.KeyPress and ctrl and event.key() == Qt.Key.Key_Return:
            self.tick_line()
            return True
        return False

    def tick_line(self) -> None:
        cursor = self.editor.textCursor()
        line, at = cursor.block().text(), cursor.block().position()
        box = re.match(r"^(\s*[-*]\s\[)([ xX])\]", line)
        if box:
            cursor.setPosition(at + len(box[1]))
            cursor.deleteChar()
            cursor.insertText("x" if box[2] == " " else " ")

    def resizeEvent(self, event: QResizeEvent) -> None:
        del event
        wide = min(self.width() - 2 * INSET, 720)
        # The document keeps 4 px of its own around the text
        self.editor.setGeometry(INSET - 4, HEAD, wide, self.height() - HEAD - 8)

    def draw(self, c: Canvas) -> None:
        theme, session = c.theme, self.session
        if not self.name:
            c.text(INSET, 32, "No notes in this folder", theme.ink, NEXT, MEDIUM)
            c.text(INSET, 58, "Ctrl N starts one", theme.soft, BODY)
            return
        right = self.width() - INSET
        x = c.text(INSET, 28, self.name, theme.faint, SMALL)
        numbers = set(NUMBER.findall(self.name))
        tasks = [t for t in session.desk.tasks if t.done_on is None]
        task = next((t for t in tasks if numbers & set(NUMBER.findall(t.title))), None)
        if task:
            c.text(x + 16, 28, f"for “{task.title}”", theme.faint, SMALL)
        wide = metrics(SMALL).horizontalAdvance("New note")
        cap = metrics(TINY).horizontalAdvance("Ctrl N") + 10
        spot = QRectF(right - wide - cap - 14, 14, wide + cap + 22, 28)
        over = self.hit(spot, session.add_note)
        if over:
            c.box(spot, theme.hover)
        c.key(right - wide - cap - 6, 28, "Ctrl N")
        c.text(right, 28, "New note", theme.ink if over else theme.soft, SMALL, align=1)
