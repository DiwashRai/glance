"""How a dialog is divided: parts stacked down the page or set side by side, inside one another.

A part says how tall it wants to be. When there isn't room, the parts that hold lists give way, and
when there is room to spare it goes to the part that grows, or to the last one.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from PySide6.QtCore import QLineF, QRectF
from PySide6.QtGui import QPainter

SMALLEST = 114.0  # a list's heading, one row, and how many more there are


@dataclass(frozen=True)
class Part:
    draw: Callable[[QPainter, QRectF], None]
    tall: float
    gives: bool = True  # may be cut short
    grows: bool = False


@dataclass(frozen=True)
class Stack:
    parts: tuple[Node, ...]
    ruled: bool = False  # a line between each


@dataclass(frozen=True)
class Side:
    parts: tuple[Node, ...]
    shares: tuple[float, ...]  # of the width


type Node = Part | Stack | Side


@dataclass
class Placed:
    parts: list[tuple[Part, QRectF]] = field(default_factory=list[tuple[Part, QRectF]])
    lines: list[QLineF] = field(default_factory=list[QLineF])


def tall(node: Node) -> float:
    match node:
        case Part():
            return node.tall
        case Stack():
            return sum(tall(part) for part in node.parts)
        case Side():
            return max(tall(part) for part in node.parts)


def grows(node: Node) -> bool:
    return node.grows if isinstance(node, Part) else any(grows(part) for part in node.parts)


def least(node: Node) -> float:
    match node:
        case Part():
            return min(node.tall, SMALLEST) if node.gives else node.tall
        case Stack():
            return sum(least(part) for part in node.parts)
        case Side():
            return max(least(part) for part in node.parts)


def heights(parts: tuple[Node, ...], room: float) -> list[float]:
    wanted = [tall(part) for part in parts]
    spare = room - sum(wanted)
    if spare >= 0:
        growing = [n for n, part in enumerate(parts) if grows(part)] or [len(parts) - 1]
        for n in growing:
            wanted[n] += spare / len(growing)
        return wanted
    can_give = [want - least(part) for want, part in zip(wanted, parts, strict=True)]
    cut = min(1.0, -spare / (sum(can_give) or 1))
    return [want - give * cut for want, give in zip(wanted, can_give, strict=True)]


def divide(node: Node, room: QRectF, inset: float, into: Placed) -> Placed:
    match node:
        case Part():
            into.parts.append((node, room))
        case Stack():
            y = room.top()
            for n, (part, high) in enumerate(
                zip(node.parts, heights(node.parts, room.height()), strict=True)
            ):
                if n and node.ruled:
                    into.lines.append(QLineF(room.left() + inset, y, room.right() - inset, y))
                divide(part, QRectF(room.left(), y, room.width(), high), inset, into)
                y += high
        case Side():
            x = room.left()
            for n, (part, share) in enumerate(zip(node.parts, node.shares, strict=True)):
                wide = room.width() * share / sum(node.shares)
                if n:  # stopping short of the ends
                    into.lines.append(QLineF(x, room.top() + 18, x, room.bottom() - 18))
                divide(part, QRectF(x, room.top(), wide, room.height()), inset, into)
                x += wide
    return into
