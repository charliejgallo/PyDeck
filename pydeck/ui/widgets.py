"""Small shared widgets."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QSize, Qt
from PySide6.QtGui import QFontMetrics, QPainter, QPalette, QPen
from PySide6.QtWidgets import QComboBox, QLabel, QSizePolicy, QWidget


class ElidedLabel(QLabel):
    """A QLabel that shortens its text with "…" instead of stretching the layout."""

    def __init__(self, text: str = "", mode=Qt.ElideMiddle, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._full = text
        self._mode = mode
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setText(text)

    def setText(self, text: str) -> None:  # noqa: N802 (Qt API)
        self._full = text
        self.setToolTip(text)
        super().setText(self._elided())

    def full_text(self) -> str:
        return self._full

    def _elided(self) -> str:
        width = max(40, self.width())
        return QFontMetrics(self.font()).elidedText(self._full, self._mode, width)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        super().setText(self._elided())

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        hint = super().minimumSizeHint()
        return QSize(40, hint.height())


class ComboBox(QComboBox):
    """A QComboBox that draws its own arrow: a stylesheet can only point to an image file."""

    def paintEvent(self, event) -> None:  # noqa: N802
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        group = QPalette.Active if self.isEnabled() else QPalette.Disabled
        painter.setPen(QPen(self.palette().color(group, QPalette.Text), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        x, y = self.width() - 16, self.height() / 2
        painter.drawPolyline([QPointF(x - 4, y - 2), QPointF(x, y + 2), QPointF(x + 4, y - 2)])
        painter.end()
