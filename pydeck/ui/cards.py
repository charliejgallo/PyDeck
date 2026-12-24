"""The card that represents one script in the list."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from .. import icons
from ..i18n import tr
from ..store import Script
from ..supervisor import RunInfo
from .widgets import ElidedLabel


def format_uptime(seconds: float) -> str:
    seconds = int(seconds)
    if seconds < 60:
        return f"{seconds}s"
    if seconds < 3600:
        return f"{seconds // 60}m {seconds % 60:02d}s"
    return f"{seconds // 3600}h {(seconds % 3600) // 60:02d}m"


class ScriptCard(QFrame):
    play_requested = Signal(str)
    stop_requested = Signal(str)
    menu_requested = Signal(str, object)   # script_id, global QPoint
    selected = Signal(str)
    open_url_requested = Signal(str)

    def __init__(self, script: Script, colors: dict[str, str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.script = script
        self._c = colors
        self.setObjectName("Card")
        self.setProperty("selected", False)
        self.setCursor(Qt.PointingHandCursor)

        self.dot = QLabel()
        self.dot.setFixedWidth(14)
        self.dot.setAlignment(Qt.AlignCenter)

        self.name_label = ElidedLabel(script.name, Qt.ElideRight)
        self.name_label.setObjectName("CardName")
        self.path_label = ElidedLabel(script.short_dir())
        self.path_label.setObjectName("CardPath")
        # Elided on purpose: otherwise a long status pushes the buttons out of the card.
        self.status_label = ElidedLabel(tr("stopped"), Qt.ElideRight)
        self.status_label.setObjectName("CardStatus")

        text_column = QVBoxLayout()
        text_column.setSpacing(1)
        text_column.setContentsMargins(0, 0, 0, 0)
        text_column.addWidget(self.name_label)
        text_column.addWidget(self.path_label)
        text_column.addWidget(self.status_label)

        self.web_badge = QPushButton()
        self.web_badge.setObjectName("WebBadge")
        self.web_badge.setCursor(Qt.PointingHandCursor)
        self.web_badge.setVisible(False)
        self.web_badge.clicked.connect(lambda: self.open_url_requested.emit(self._url or ""))
        self._url: str | None = None

        self.play_button = self._icon_button(icons.play_icon(colors["green"]), tr("Start"))
        self.play_button.clicked.connect(lambda: self.play_requested.emit(self.script.id))
        self.stop_button = self._icon_button(icons.stop_icon(colors["red"]), tr("Stop"))
        self.stop_button.clicked.connect(lambda: self.stop_requested.emit(self.script.id))
        self.stop_button.setVisible(False)
        self.more_button = self._icon_button(icons.more_icon(colors["dim"]), tr("More options"))
        self.more_button.clicked.connect(self._emit_menu)

        text_holder = QWidget()
        text_holder.setLayout(text_column)
        text_holder.setMinimumWidth(90)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 10, 10, 10)
        layout.setSpacing(8)
        layout.addWidget(self.dot)
        layout.addWidget(text_holder, 1)
        layout.addWidget(self.web_badge)
        layout.addWidget(self.play_button)
        layout.addWidget(self.stop_button)
        layout.addWidget(self.more_button)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)

        self.set_state(None, exit_code=None, stopping=False)

    @staticmethod
    def _icon_button(icon, tooltip: str) -> QPushButton:
        button = QPushButton()
        button.setObjectName("IconButton")
        button.setIcon(icon)
        button.setIconSize(QSize(15, 15))
        button.setFixedSize(30, 30)
        button.setToolTip(tooltip)
        button.setCursor(Qt.PointingHandCursor)
        return button

    def _emit_menu(self) -> None:
        pos = self.more_button.mapToGlobal(self.more_button.rect().bottomLeft())
        self.menu_requested.emit(self.script.id, pos)

    def mousePressEvent(self, event) -> None:  # noqa: N802 (Qt API)
        self.selected.emit(self.script.id)
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        signal = self.stop_requested if self.stop_button.isVisible() else self.play_requested
        signal.emit(self.script.id)
        super().mouseDoubleClickEvent(event)

    def set_selected(self, value: bool) -> None:
        if self.property("selected") == value:
            return
        self.setProperty("selected", value)
        self.style().unpolish(self)
        self.style().polish(self)

    def refresh_script(self, script: Script) -> None:
        self.script = script
        self.name_label.setText(script.name)
        self.path_label.setText(script.short_dir())
        missing = not script.exists
        self.name_label.setProperty("missing", missing)
        self.name_label.setToolTip(tr("The file no longer exists") if missing else script.path)
        self.name_label.style().unpolish(self.name_label)
        self.name_label.style().polish(self.name_label)

    def set_state(self, info: RunInfo | None, exit_code: int | None, stopping: bool) -> None:
        running = info is not None
        self.play_button.setVisible(not running)
        self.stop_button.setVisible(running)
        self.stop_button.setEnabled(not stopping)

        if running:
            color = self._c["amber"] if stopping else self._c["green"]
        elif exit_code not in (None, 0):
            color = self._c["red"]
        else:
            color = self._c["faint"]
        self.dot.setPixmap(icons.dot_pixmap(color, 9))

        if running and info is not None:
            # The green dot already says "running": the text sticks to the numbers.
            bits = [
                f"pid {info.pid}",
                format_uptime(info.uptime),
                f"{info.memory_mb:.0f} MB",
                f"{info.cpu:.0f}% CPU",
            ]
            if stopping:
                bits.insert(0, tr("stopping…"))
            if info.adopted:
                bits.insert(0, tr("adopted"))
            self.status_label.setText("  ·  ".join(bits))
            self._set_web(info)
        else:
            if exit_code is None:
                self.status_label.setText(tr("stopped"))
            elif exit_code == 0:
                self.status_label.setText(tr("finished  ·  code 0"))
            elif exit_code < 0:
                self.status_label.setText(tr("stopped  ·  signal {signal}", signal=-exit_code))
            else:
                self.status_label.setText(tr("failed  ·  code {code}", code=exit_code))
            self._url = None
            self.web_badge.setVisible(False)

    def _set_web(self, info: RunInfo) -> None:
        url = info.primary_url()
        if not url:
            self._url = None
            self.web_badge.setVisible(False)
            return
        self._url = url
        extra = f"  +{len(info.ports) - 1}" if len(info.ports) > 1 else ""
        self.web_badge.setText(f"web :{info.main_port}{extra}  ↗")
        self.web_badge.setToolTip(tr("Open {url}", url=url))
        self.web_badge.setVisible(True)
