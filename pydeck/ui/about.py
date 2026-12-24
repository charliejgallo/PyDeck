"""The About window: what this is, who made it and what it is made with."""
from __future__ import annotations

import platform

import psutil
import PySide6
from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QVBoxLayout, QWidget

from .. import __version__, config, icons
from ..i18n import tr


class AboutDialog(QDialog):
    def __init__(self, colors: dict[str, str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("About PyDeck"))
        self.setFixedWidth(400)

        icon = QLabel()
        icon.setPixmap(icons.app_icon(512).pixmap(QSize(88, 88)))
        icon.setFixedHeight(92)
        name = QLabel("PyDeck")
        name.setObjectName("AboutName")
        version = QLabel(tr("Version {version}", version=__version__))
        version.setObjectName("CardStatus")
        what = QLabel(tr("Your Python scripts in one window, each with a play and a stop button."))
        what.setWordWrap(True)
        # Names are names in every language.
        credit = QLabel(tr("Made by {authors}", authors="Charlie Gallo & Claude (Anthropic)"))
        credit.setObjectName("LogTitle")

        def link(url: str, text: str) -> str:
            return f'<a href="{url}" style="color:{colors["accent"]}">{text}</a>'

        links = QLabel("&nbsp;&nbsp;·&nbsp;&nbsp;".join((
            link(config.PROJECT_URL, tr("Project on GitHub")),
            link(f"{config.PROJECT_URL}/releases", tr("What's new")),
            link(f"{config.PROJECT_URL}/issues", tr("Report a problem")),
        )))
        links.setOpenExternalLinks(True)
        parts = QLabel(
            f"Python {platform.python_version()}  ·  Qt / PySide6 {PySide6.__version__}  ·  psutil {psutil.__version__}\n"
            + tr("MIT License. Qt is used under the LGPL."))
        parts.setObjectName("CardPath")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 24, 26, 18)
        layout.setSpacing(6)
        for widget in (icon, name, version, what, credit, links, parts):
            if isinstance(widget, QLabel):
                widget.setAlignment(Qt.AlignCenter)
            layout.addWidget(widget)
            if widget in (icon, version, what, credit, links):
                layout.addSpacing(8)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.button(QDialogButtonBox.Close).setText(tr("Close"))
        buttons.rejected.connect(self.reject)
        buttons.setCenterButtons(True)
        layout.addSpacing(8)
        layout.addWidget(buttons)
