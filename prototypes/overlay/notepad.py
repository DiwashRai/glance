"""The notes, written straight onto whatever the overlay has behind them. The files, the saving
and the markdown colours are the current design's (`Notes`)."""

from __future__ import annotations

from functools import partial

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPalette, QResizeEvent
from reused import MEDIUM, Canvas, Notes, metrics

NAMES = 40  # the row of names above the text


class NotePad(Notes):
    def dress(self) -> None:
        theme, palette = self.session.theme, QPalette()
        palette.setColor(QPalette.ColorRole.Base, QColor(0, 0, 0, 0))
        palette.setColor(QPalette.ColorRole.Text, theme.ink)
        palette.setColor(QPalette.ColorRole.Highlight, theme.chip)
        palette.setColor(QPalette.ColorRole.HighlightedText, theme.ink)
        if self.editor.palette().color(QPalette.ColorRole.Text) != theme.ink:
            self.editor.setPalette(palette)
            self.marks.rehighlight()

    def resizeEvent(self, event: QResizeEvent) -> None:
        del event
        self.editor.setGeometry(-4, NAMES, min(self.width(), 860), self.height() - NAMES)
        self.editor.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    def draw(self, c: Canvas) -> None:
        """Every note's name, the open one bright. The last changed is first."""
        theme, session, x, middle = c.theme, self.session, 0.0, 14.0
        for name in session.listed:
            words = name.removesuffix(".md")
            wide = metrics(15, MEDIUM).horizontalAdvance(words)
            if x + wide > self.width() - 120:
                break
            over = self.hit(
                QRectF(x - 8, middle - 14, wide + 16, 28), partial(session.open_note, name)
            )
            here = name == self.name
            shade = theme.ink if here or over else theme.faint
            c.text(x, middle, words, shade, 15, MEDIUM)
            if here:
                c.p.fillRect(QRectF(x, middle + 14, wide, 2), theme.ink)
            x += wide + 24
        x = c.key(x, middle, "Ctrl N") + 6
        over = self.hit(QRectF(x - 50, middle - 14, 100, 28), session.add_note)
        c.text(x, middle, "new", theme.ink if over else theme.faint, 13)
