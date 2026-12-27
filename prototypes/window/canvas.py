"""Drawing: text on true baselines, the few shapes, and a widget that knows what was clicked.

Text is centred on the height of its capitals, not on its line box, so words, chips and circles in
one row share a centre line at every size.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from look import REGULAR, TINY, Theme, font, metrics
from PySide6.QtCore import QEvent, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QMouseEvent, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QWidget
from session import Session

Act = Callable[[], None]


@dataclass(frozen=True)
class Hit:
    area: QRectF
    act: Act
    twice: Act | None = None


class Canvas:
    def __init__(self, painter: QPainter, theme: Theme) -> None:
        self.p, self.theme = painter, theme

    def text(
        self,
        x: float,
        middle: float,
        words: str,
        color: QColor,
        size: int,
        weight: QFont.Weight = REGULAR,
        *,
        room: float = 10_000,
        align: float = 0,
        mono: bool = False,
    ) -> float:
        """Draw one line and return where it ends. `align` is 0 left, 0.5 centre, 1 right."""
        measure = metrics(size, weight, mono)
        if measure.horizontalAdvance(words) > room:
            words = measure.elidedText(words, Qt.TextElideMode.ElideRight, room)
        width = measure.horizontalAdvance(words)
        left = x - width * align
        self.p.setFont(font(size, weight, mono))
        self.p.setPen(color)
        self.p.drawText(QPointF(left, middle + measure.capHeight() / 2), words)
        return left + width

    def box(
        self, area: QRectF, fill: QColor | None, radius: float = 6, edge: QColor | None = None
    ) -> None:
        self.p.setBrush(fill or Qt.BrushStyle.NoBrush)
        self.p.setPen(QPen(edge, 1) if edge else Qt.PenStyle.NoPen)
        self.p.drawRoundedRect(area, radius, radius)

    def rule(self, left: float, right: float, y: float) -> None:
        self.p.fillRect(QRectF(left, y, right - left, 1), self.theme.line)

    def dot(self, x: float, y: float, radius: float, fill: QColor) -> None:
        self.p.setPen(Qt.PenStyle.NoPen)
        self.p.setBrush(fill)
        self.p.drawEllipse(QPointF(x, y), radius, radius)

    def ring(self, x: float, y: float, share: float, color: QColor, dashed: bool = False) -> None:
        """An open circle that fills like a clock face as the steps get done."""
        pen = QPen(color, 1.5)
        if dashed:
            pen.setDashPattern([1.6, 1.72])
        self.p.setPen(pen)
        self.p.setBrush(Qt.BrushStyle.NoBrush)
        self.p.drawEllipse(QPointF(x, y), 6.25, 6.25)
        if share > 0:
            self.p.setPen(Qt.PenStyle.NoPen)
            self.p.setBrush(color)
            pie = QRectF(x - 3.75, y - 3.75, 7.5, 7.5)
            self.p.drawPie(pie, 90 * 16, round(-360 * 16 * min(1, share)))

    def tick(self, x: float, y: float, disc: QColor, mark: QColor) -> None:
        self.dot(x, y, 7, disc)
        self.p.setPen(QPen(mark, 1.6, c=Qt.PenCapStyle.RoundCap, j=Qt.PenJoinStyle.RoundJoin))
        self.p.drawPolyline(
            [QPointF(x - 3, y + 0.2), QPointF(x - 0.9, y + 2.3), QPointF(x + 3.1, y - 2.2)]
        )

    def cross(self, x: float, y: float, disc: QColor, mark: QColor) -> None:
        self.dot(x, y, 7, disc)
        self.p.setPen(QPen(mark, 1.6, c=Qt.PenCapStyle.RoundCap))
        self.p.drawLine(QPointF(x - 2.3, y - 2.3), QPointF(x + 2.3, y + 2.3))
        self.p.drawLine(QPointF(x - 2.3, y + 2.3), QPointF(x + 2.3, y - 2.3))

    def key(self, x: float, middle: float, name: str) -> float:
        """A key cap. Returns its right edge."""
        width = max(18.0, metrics(TINY).horizontalAdvance(name) + 10)
        self.box(QRectF(x + 0.5, middle - 8.5, width - 1, 17), None, 4, self.theme.rim)
        self.text(x + width / 2, middle, name, self.theme.soft, TINY, align=0.5)
        return x + width


class Surface(QWidget):
    """A widget drawn in one pass. What's drawn also says where it can be clicked."""

    def __init__(self, session: Session, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.session = session
        self.hits: list[Hit] = []
        self.pointer = QPointF(-1, -1)
        self.setMouseTracking(True)
        session.changed.connect(self.update)

    def draw(self, c: Canvas) -> None:
        raise NotImplementedError

    def hit(self, area: QRectF, act: Act, twice: Act | None = None) -> bool:
        """Make an area clickable. True while the pointer is on it."""
        self.hits.append(Hit(area, act, twice))
        return area.contains(self.pointer)

    def under(self) -> Hit | None:
        return next((hit for hit in reversed(self.hits) if hit.area.contains(self.pointer)), None)

    def paintEvent(self, event: QPaintEvent) -> None:
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.hits.clear()
        self.draw(Canvas(painter, self.session.theme))
        painter.end()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        before = self.under()
        self.pointer = event.position()
        after = self.under()
        if (before and before.area) != (after and after.area):
            self.update()

    def leaveEvent(self, event: QEvent) -> None:
        del event
        self.pointer = QPointF(-1, -1)
        self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        self.pointer = event.position()
        hit = self.under()
        if hit:
            hit.act()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        """The first click has acted already, and may have moved another row under the pointer."""
        self.pointer = event.position()
        hit = self.under()
        if hit and hit.twice:
            hit.twice()
