"""The overlay's pieces, as board F draws them: the Active card, the Focus, Parked and Quick
cards, the prompt with its `›`, the key hints, and the card for a message for me.

Task text is always shown as plain text, never as HTML, and a line that doesn't fit ends in "…"
with the full text in a tooltip.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable

from PySide6.QtCore import QMimeData, QPointF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QInputMethodEvent,
    QKeyEvent,
    QPainter,
    QPen,
    QPixmap,
    QResizeEvent,
    QTextCharFormat,
    QTextCursor,
)
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QSizePolicy,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.core import cards, inbox
from app.core.cards import Marker, Row
from app.core.prompt import PromptView
from app.ui import icons, theme
from app.ui.theme import font, label, restyle, styled


def header(text: str, role: str = "header") -> QLabel:
    widget = label(text.upper(), role)
    widget.setFont(font(11, QFont.Weight.Medium, spacing=1.3))
    return widget


class Elided(QLabel):
    """One line of plain text that ends in "…" when it doesn't fit the width it's given, with
    the full text in a tooltip."""

    def __init__(self, role: str, size: int, weight: QFont.Weight = QFont.Weight.Normal) -> None:
        super().__init__()
        styled(self, role)
        self.setFont(font(size, weight))
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.full = ""

    def show_text(self, text: str) -> None:
        self.full = text
        self._fit()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._fit()

    def _fit(self) -> None:
        shown = self.fontMetrics().elidedText(self.full, Qt.TextElideMode.ElideRight, self.width())
        self.setText(shown)
        self.setToolTip(self.full if shown != self.full else "")


class ActiveCard(QFrame):
    """Orange, with a flame, when a task is active, and a star after the flame if it's starred. A
    dashed empty slot when nothing is. The same height either way, so the text box under it never
    moves."""

    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(6)
        self.top = QWidget()
        top = QHBoxLayout(self.top)
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(8)
        flame = QLabel()
        flame.setPixmap(icons.pixmap(icons.FLAME, theme.ORANGE, 14))
        top.addWidget(flame)
        self.star = QLabel()
        self.star.setPixmap(icons.pixmap(icons.STAR, theme.YELLOW, 14))
        top.addWidget(self.star)
        top.addWidget(header("Active", "active-header"))
        self.step = Elided("dim", 13)  # where it's up to: "rerun CI · 2/4"
        self.step.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        top.addWidget(self.step, stretch=1)
        self.title = Elided("title", 16, QFont.Weight.Medium)
        self.empty = label("nothing active · type a task, or s to switch to one", "dim")
        for widget in (self.top, self.title, self.empty):
            layout.addWidget(widget)
        orange_glow = QColor(theme.ORANGE)
        orange_glow.setAlpha(60)
        self.glow = QGraphicsDropShadowEffect(
            blurRadius=28, offset=QPointF(0, 0), color=orange_glow
        )
        self.setGraphicsEffect(self.glow)
        self.setFixedHeight(76)

    def show_active(self, view: cards.ActiveCard) -> None:
        self.title.show_text(view.title)
        self.step.show_text(view.step)
        self.star.setVisible(view.starred)
        restyle(self, "role", "active" if view.working else "idle")
        self.top.setVisible(view.working)
        self.title.setVisible(view.working)
        self.empty.setVisible(not view.working)
        self.glow.setEnabled(view.working)


class FocusCard(QFrame):
    """The few things the work is for, numbered the way `unfocus` counts. Hidden while
    there are none."""

    def __init__(self) -> None:
        super().__init__()
        styled(self, "card")
        self.setFixedWidth(340)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(8)
        top = QHBoxLayout()
        top.addWidget(header("Focus"))
        top.addStretch()
        self.slots = label("", "dim", 11)
        top.addWidget(self.slots)
        layout.addLayout(top)
        self.focus_layout = layout
        self.rows: list[tuple[QWidget, QLabel, Elided]] = []

    def show_focus(self, view: cards.FocusCard) -> None:
        """Rows are made as they're first needed, and hidden while unused."""
        self.setVisible(bool(view.rows))
        self.slots.setText(view.count)
        while len(self.rows) < len(view.rows):
            self.rows.append(self._row())
        for index, (row, number, title) in enumerate(self.rows):
            shown = index < len(view.rows)
            row.setVisible(shown)
            if shown:
                number.setText(view.rows[index].number)
                title.show_text(view.rows[index].title)

    def _row(self) -> tuple[QWidget, QLabel, Elided]:
        row = QWidget()
        line = QHBoxLayout(row)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(8)
        number = label("", "number", 12)
        title = Elided("title", 14)
        line.addWidget(number)
        line.addWidget(title, stretch=1)
        self.focus_layout.addWidget(row)
        return row, number, title


class ListCard(QFrame):
    """A titled list that shows as many rows as fit in the height its column gives it, then
    "+N more". The queue and Quick are both one."""

    def __init__(
        self, name: str, corner: str, empty: str, more: str, build: Callable[[Row], QWidget]
    ) -> None:
        super().__init__()
        styled(self, "card")
        # Its height comes from the column, never from its rows, so filling it can't resize it.
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Ignored)
        self.empty, self.more, self.build = empty, more, build
        self.list_layout = QVBoxLayout(self)
        self.list_layout.setContentsMargins(18, 14, 18, 16)
        self.list_layout.setSpacing(8)
        self.top = QWidget()
        top = QHBoxLayout(self.top)
        top.setContentsMargins(0, 0, 0, 0)
        self.header = header(name)
        top.addWidget(self.header)
        top.addStretch()
        top.addWidget(label(corner, "dim", 11))
        self.list_layout.addWidget(self.top)
        self.list_layout.addStretch()  # rows go above this, so the card fills its column
        self.rows: list[QWidget] = []
        self.listed: tuple[Row, ...] = ()

    def show_rows(self, view: cards.ListCard) -> None:
        """Widgets are built only for the rows that fit."""
        self.listed = view.rows
        self.header.setText(view.header)
        self._fill()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._fill()

    def _fill(self) -> None:
        for row in self.rows:
            self.list_layout.removeWidget(row)  # now, so it stops taking up space
            row.hide()
            row.deleteLater()
        self.rows = self._rows_that_fit()
        hidden = len(self.listed) - len(self.rows)
        if not self.listed:
            self.rows.append(label(self.empty, "dim"))
        if hidden:
            self.rows.append(label(f"+{hidden} more · {self.more}", "dim", 12))
        for index, row in enumerate(self.rows):
            self.list_layout.insertWidget(1 + index, row)

    def _rows_that_fit(self) -> list[QWidget]:
        """Rows while they fit, keeping room for the "+N more" line under them."""
        margins = self.list_layout.contentsMargins()
        spacing = self.list_layout.spacing()
        room = self.height() - margins.top() - margins.bottom() - self.top.sizeHint().height()
        more = label("+", "dim", 12).sizeHint().height() + spacing
        rows: list[QWidget] = []
        for index, listed in enumerate(self.listed):
            row = self.build(listed)
            needed = row.sizeHint().height() + spacing
            last = index == len(self.listed) - 1
            if needed + (0 if last else more) > room:
                row.deleteLater()
                break
            room -= needed
            rows.append(row)
        return rows


def parked_card() -> ListCard:
    """Queue rows, parked first and new last."""
    corner = "parked on top · new at the bottom"
    card = ListCard("Queue", corner, "nothing queued", "s <n> to start", _row)
    card.setFixedWidth(340)
    return card


def quick_card() -> ListCard:
    """Small things to do while a build or an agent runs, smallest first, numbered q1, q2…"""
    empty = "nothing quick · quick <what> ~5m"
    card = ListCard("Quick", "while you wait", empty, "done q<n>", _quick_row)
    card.setFixedWidth(300)
    return card


def _quick_row(quick: Row) -> QWidget:
    row = QWidget()
    layout = QHBoxLayout(row)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(8)
    title = Elided("title", 14)
    title.show_text(quick.title)
    layout.addWidget(label(quick.number, "number", 12))
    layout.addWidget(title, stretch=1)
    layout.addWidget(label(quick.size, "dim", 12))
    return row


def _row(queued: Row) -> QWidget:
    row = QWidget()
    layout = QVBoxLayout(row)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(1)
    top = QHBoxLayout()
    top.setSpacing(8)
    marker = QLabel()
    marker.setPixmap(_marker(queued.marker))
    title = Elided("title", 14)
    title.show_text(queued.title)
    top.addWidget(marker)
    top.addWidget(label(queued.number, "number", 12))
    top.addWidget(title, stretch=1)
    layout.addLayout(top)
    if queued.note:
        sub = Elided("dim", 12)
        sub.setContentsMargins(36, 0, 0, 0)
        sub.show_text(queued.note)
        layout.addWidget(sub)
    return row


def _marker(marker: Marker | None) -> QPixmap:
    """A yellow star, a grey dot for new, a white ring for left off, a yellow ring for waiting."""
    if marker == "star":
        return icons.pixmap(icons.STAR, theme.YELLOW, 12)
    pixmap = icons.blank(12)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    match marker:
        case "queued":
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(theme.DIM))
            painter.drawEllipse(1, 1, 10, 10)
        case "left off":
            painter.setPen(QPen(QColor(theme.TEXT), 2))
            painter.drawEllipse(2, 2, 8, 8)
        case "waiting":
            painter.setPen(QPen(QColor(theme.YELLOW), 2))
            painter.drawEllipse(2, 2, 8, 8)
        case None:
            pass
    painter.end()
    return pixmap


NOTE_WIDTH = 260
MAX_LINES = 5  # then it scrolls
# What Python counts as a line break, and a tab, which a pane may read as a key of its own
LINE_BREAK = re.compile(r"\r\n|[\t\n\r\v\f\x1c-\x1e\x85\N{LINE SEPARATOR}\N{PARAGRAPH SEPARATOR}]")


class Box(QPlainTextEdit):
    """What I type: one line that wraps, and grows to MAX_LINES as it does. Enter sends it
    (`sent`). A line break that comes in another way (a paste, an input method, dictation)
    becomes a space as it comes in, as the agent's pane would read it as Enter. Tab does
    nothing: there's nowhere else to go."""

    sent = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setFont(font(16))
        self.setPlaceholderText("what's going on?")
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.document().setDocumentMargin(0)
        self.document().documentLayout().documentSizeChanged.connect(self._fit)
        self.line = self.fontMetrics().lineSpacing()
        self.setFixedHeight(self.line)

    def text(self) -> str:
        """One line, even if a break got in some way not caught below."""
        return LINE_BREAK.sub(" ", self.toPlainText())

    def insertFromMimeData(self, source: QMimeData) -> None:
        """A paste or a drop."""
        self.insertPlainText(LINE_BREAK.sub(" ", source.text()))

    def inputMethodEvent(self, e: QInputMethodEvent) -> None:
        """An input method or dictation, with the word it's still composing left as it is."""
        flat = QInputMethodEvent(e.preeditString(), e.attributes())
        commit = LINE_BREAK.sub(" ", e.commitString())
        flat.setCommitString(commit, e.replacementStart(), e.replacementLength())
        super().inputMethodEvent(flat)

    def keyPressEvent(self, e: QKeyEvent) -> None:
        match e.key():
            case Qt.Key.Key_Return | Qt.Key.Key_Enter:
                self.sent.emit()
            case Qt.Key.Key_Tab | Qt.Key.Key_Backtab:
                pass
            case _:
                super().keyPressEvent(e)

    def resizeEvent(self, e: QResizeEvent) -> None:
        """The note coming and going changes the width, and so how many lines it wraps to."""
        super().resizeEvent(e)
        self._fit()

    def _fit(self) -> None:
        """As tall as the lines it wraps to, up to MAX_LINES, measured where Qt laid them out,
        with the cursor kept in sight. The extra pixel is for Qt, which counts a line ending
        exactly on the bottom edge as cut off, and would keep the first line scrolled away."""
        block = self.document().firstBlock()
        tall = self.blockBoundingRect(block).height()  # lays the line out, if it isn't yet
        lines = block.layout().lineCount()
        self.setFixedHeight(math.ceil(tall * min(lines, MAX_LINES) / lines) + 1)
        self.ensureCursorVisible()


class Prompt(QFrame):
    """The text box, with board F's blue `›`. As I type, the words glance picked up are blue, and
    a note on the right says what else will happen. For the agent, the `›` and the note (its name)
    turn yellow, or the note is red if it can't be sent to. The `›` and the note stay level with
    the first line as the box grows."""

    def __init__(self) -> None:
        super().__init__()
        styled(self, "prompt")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(20, 13, 20, 13)
        layout.setSpacing(14)
        self.input = Box()
        self.mark = label("›", "prompt-mark", 18)
        self.note = label("", "dim", 13)
        for widget, stretch in ((self.mark, 0), (self.input, 1), (self.note, 0)):
            widget.setMinimumHeight(self.input.line)  # the labels: centred on the first line
            layout.addWidget(widget, stretch, Qt.AlignmentFlag.AlignTop)

    def show_preview(self, view: PromptView) -> None:
        """The note never takes more than NOTE_WIDTH, so what's typed keeps its room."""
        note = view.note
        fitted = self.note.fontMetrics().elidedText(note, Qt.TextElideMode.ElideRight, NOTE_WIDTH)
        self.note.setText(fitted)
        restyle(self.mark, "tone", view.mark_tone)
        restyle(self.note, "tone", view.note_tone)
        _colour(self.input, view.picked)


def _colour(box: Box, marks: tuple[tuple[int, int], ...]) -> None:
    text = box.text()
    box.setExtraSelections([_picked(box, _utf16(text, s), _utf16(text, e)) for s, e in marks])


def _picked(box: Box, start: int, end: int) -> QTextEdit.ExtraSelection:
    """The text from `start` to `end`, coloured blue."""
    cursor = QTextCursor(box.document())
    cursor.setPosition(start)
    cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
    blue = QTextCharFormat()
    blue.setForeground(QColor(theme.BLUE))
    picked = QTextEdit.ExtraSelection()
    picked.cursor, picked.format = cursor, blue  # set whole: Qt hands back copies
    return picked


def _utf16(text: str, index: int) -> int:
    """Where Python's `index` is in Qt's count, which is in UTF-16 units: an emoji is two."""
    return len(text[:index].encode("utf-16-le", "surrogatepass")) // 2  # half an emoji, pasted


def message_line() -> QLabel:
    """Plain text, wrapped, in room for two lines, so a long message doesn't move anything."""
    widget = label("", "dim", 13)
    widget.setWordWrap(True)
    widget.setContentsMargins(4, 0, 4, 0)
    widget.setFixedHeight(widget.fontMetrics().lineSpacing() * 2 + 4)
    widget.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
    return widget


class InboxCard(QFrame):
    """The oldest message for me, edged in yellow, under the prompt: who it's from, when, how
    many are waiting, then the keys that clear it or answer it. As tall as its text wraps to at
    the width it's given. Hidden while there are none."""

    def __init__(self) -> None:
        super().__init__()
        styled(self, "inbox")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 14, 20, 14)
        layout.setSpacing(8)
        self.who = header("", "inbox-header")
        self.at = label("", "number", 12)
        self.count = label("", "dim", 11)
        top = QHBoxLayout()
        top.setSpacing(10)
        top.addWidget(self.who)
        top.addWidget(self.at)
        top.addStretch()
        top.addWidget(self.count)
        self.text = label("", "title", 14)
        self.text.setWordWrap(True)
        self.space = label("␣", "kbd", 11)
        self.reply = label("reply", "dim", 12)
        keys = QHBoxLayout()
        keys.setSpacing(6)
        for widget in (label("↵", "kbd", 11), label("clear", "dim", 12)):
            keys.addWidget(widget)
        keys.addSpacing(10)
        keys.addWidget(self.space)
        keys.addWidget(self.reply)
        keys.addStretch()
        layout.addLayout(top)
        layout.addWidget(self.text)
        layout.addLayout(keys)
        self.hide()

    def show_inbox(self, view: inbox.InboxCard | None) -> None:
        self.setVisible(view is not None)
        if view is None:
            return
        self.who.setText(view.sender)
        self.at.setText(view.at)
        self.count.setText(view.count)
        self.text.setText(view.text)
        self.space.setVisible(view.reply)
        self.reply.setVisible(view.reply)


def hints(first_words: str) -> QWidget:
    """`esc` close · `↵` run · the first word of each command."""
    row = QWidget()
    layout = QHBoxLayout(row)
    layout.setContentsMargins(4, 0, 4, 0)
    layout.setSpacing(6)
    for key, does in (("esc", "close"), ("↵", "run")):
        layout.addWidget(label(key, "kbd", 11))
        layout.addWidget(label(does, "dim", 12))
        layout.addSpacing(10)
    words = Elided("dim", 12)
    words.show_text(first_words)
    layout.addWidget(words, stretch=1)
    return row
