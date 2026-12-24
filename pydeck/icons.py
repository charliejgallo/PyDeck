"""Icons drawn with QPainter: no external assets to bundle."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

from . import osutil

SIZE = 128  # drawn large and scaled down by Qt, so it stays sharp on retina screens


def _canvas(size: int = SIZE) -> tuple[QPixmap, QPainter]:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    return pixmap, painter


def play_icon(color: str = "#2fbf5f") -> QIcon:
    pixmap, painter = _canvas()
    path = QPainterPath()
    path.moveTo(40, 26)
    path.lineTo(102, 64)
    path.lineTo(40, 102)
    path.closeSubpath()
    painter.setPen(Qt.NoPen)
    painter.setBrush(QBrush(QColor(color)))
    painter.drawPath(path)
    painter.end()
    return QIcon(pixmap)


def stop_icon(color: str = "#e2584d") -> QIcon:
    pixmap, painter = _canvas()
    painter.setPen(Qt.NoPen)
    painter.setBrush(QBrush(QColor(color)))
    painter.drawRoundedRect(QRectF(32, 32, 64, 64), 10, 10)
    painter.end()
    return QIcon(pixmap)


def more_icon(color: str = "#8a8f98") -> QIcon:
    pixmap, painter = _canvas()
    painter.setPen(Qt.NoPen)
    painter.setBrush(QBrush(QColor(color)))
    for x in (34, 64, 94):
        painter.drawEllipse(QPointF(x, 64), 9, 9)
    painter.end()
    return QIcon(pixmap)


def plus_icon(color: str = "#ffffff") -> QIcon:
    pixmap, painter = _canvas()
    painter.setPen(QPen(QColor(color), 14, Qt.SolidLine, Qt.RoundCap))
    painter.drawLine(64, 30, 64, 98)
    painter.drawLine(30, 64, 98, 64)
    painter.end()
    return QIcon(pixmap)


def gear_icon(color: str = "#8a8f98") -> QIcon:
    pixmap, painter = _canvas()
    painter.translate(64, 64)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QBrush(QColor(color)))
    for _ in range(8):
        painter.drawRoundedRect(QRectF(-9, -50, 18, 24), 5, 5)
        painter.rotate(45)
    painter.setBrush(Qt.NoBrush)
    painter.setPen(QPen(QColor(color), 17))
    painter.drawEllipse(QPointF(0, 0), 27, 27)
    painter.end()
    return QIcon(pixmap)


def _deck_glyph(painter: QPainter, color: QColor, accent: QColor) -> None:
    """Three stacked cards with a play sign on top: the PyDeck mark."""
    painter.setPen(Qt.NoPen)
    for offset, alpha in ((0, 90), (14, 150), (28, 255)):
        shade = QColor(color)
        shade.setAlpha(alpha)
        painter.setBrush(QBrush(shade))
        painter.drawRoundedRect(QRectF(22, 26 + offset, 84, 46), 12, 12)

    # The play sign sits centred on the front card (the one with the largest offset).
    top = 26 + 28
    path = QPainterPath()
    path.moveTo(54, top + 10)
    path.lineTo(84, top + 23)
    path.lineTo(54, top + 36)
    path.closeSubpath()
    painter.setBrush(QBrush(accent))
    painter.drawPath(path)


def app_icon(size: int = 512) -> QIcon:
    pixmap, painter = _canvas(size)
    painter.scale(size / 128, size / 128)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QBrush(QColor("#1f2430")))
    painter.drawRoundedRect(QRectF(4, 4, 120, 120), 27, 27)
    _deck_glyph(painter, QColor("#eef1f6"), QColor("#2fbf5f"))
    painter.end()
    return QIcon(pixmap)


def tray_icon() -> QIcon:
    """The system tray icon.

    On macOS it is monochrome (a template image that the system tints for
    light and dark menu bars). On Windows a black icon would disappear into
    the taskbar, so the colour app icon is used there.
    """
    if not osutil.IS_MACOS:
        return app_icon(64)
    pixmap, painter = _canvas(44)
    painter.scale(44 / 128, 44 / 128)
    painter.setPen(QPen(QColor("#000000"), 8))
    painter.setBrush(Qt.NoBrush)
    painter.drawRoundedRect(QRectF(14, 26, 100, 76), 16, 16)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QBrush(QColor("#000000")))
    path = QPainterPath()
    path.moveTo(52, 44)
    path.lineTo(90, 64)
    path.lineTo(52, 84)
    path.closeSubpath()
    painter.drawPath(path)
    painter.end()
    icon = QIcon(pixmap)
    icon.setIsMask(True)
    return icon


def dot_pixmap(color: str, size: int = 10) -> QPixmap:
    pixmap = QPixmap(size * 4, size * 4)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QBrush(QColor(color)))
    painter.drawEllipse(QRectF(0, 0, size * 4, size * 4))
    painter.end()
    pixmap.setDevicePixelRatio(4.0)
    return pixmap
