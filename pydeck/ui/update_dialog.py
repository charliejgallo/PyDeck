"""A new version: what it brings, and one button to install it."""
from __future__ import annotations

from PySide6.QtCore import QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QPalette
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QProgressBar, QPushButton, QTextBrowser, QVBoxLayout, QWidget

from .. import __version__, updater as updates
from ..i18n import tr


class UpdateDialog(QDialog):
    install_requested = Signal()     # downloaded and checked: quit and let it be swapped

    def __init__(self, updater: updates.Updater, colors: dict[str, str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.updater = updater
        release = updater.release
        self.setWindowTitle(tr("Update PyDeck"))
        self.resize(560, 460)

        title = QLabel(tr("PyDeck {version} is available", version=release.version))
        title.setObjectName("AboutName")
        current = QLabel(tr("You have {version}. Your scripts keep running while it updates.", version=__version__))
        current.setObjectName("CardStatus")
        notes = QTextBrowser()
        notes.setObjectName("Notes")
        notes.setOpenExternalLinks(True)
        palette = notes.palette()
        palette.setColor(QPalette.Link, QColor(colors["accent"]))
        notes.setPalette(palette)
        notes.setMarkdown(release.notes or tr("This version has no notes."))

        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(6)
        self.bar.hide()
        self.status = QLabel("")
        self.status.setObjectName("CardStatus")
        self.status.setWordWrap(True)

        github = QPushButton(tr("See on GitHub"))
        github.setObjectName("Ghost")
        github.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(release.page)))
        self.later = QPushButton(tr("Later"))
        self.later.setObjectName("Ghost")
        self.later.clicked.connect(self.reject)
        self.install = QPushButton(tr("Install and restart"))
        self.install.setObjectName("Primary")
        self.install.setDefault(True)
        self.install.clicked.connect(self._start)
        row = QHBoxLayout()
        row.addWidget(github)
        row.addStretch(1)
        row.addWidget(self.later)
        row.addWidget(self.install)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(8)
        layout.addWidget(title)
        layout.addWidget(current)
        layout.addWidget(notes, 1)
        layout.addWidget(self.bar)
        layout.addWidget(self.status)
        layout.addLayout(row)

        problem = updates.install_problem() or (
            "" if release.url else tr("This version has no download for your system yet."))
        if problem:
            self.install.setEnabled(False)
            self.status.setText(problem)

        updater.progress.connect(self._on_progress)
        updater.ready.connect(self._on_ready)
        updater.failed.connect(self._on_failed)

    def _start(self) -> None:
        self.install.setEnabled(False)
        self.later.setText(tr("Cancel"))
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        self.bar.show()
        self.status.setText(tr("Downloading…"))
        self.updater.download()

    def _on_progress(self, percent: int) -> None:
        self.bar.setValue(percent)
        if percent >= 100:
            self.bar.setRange(0, 0)
            self.status.setText(tr("Checking the download…"))

    def _on_ready(self) -> None:
        self.accept()
        self.install_requested.emit()

    def _on_failed(self, message: str) -> None:
        self.bar.hide()
        self.later.setText(tr("Later"))
        self.install.setEnabled(True)
        self.status.setText(tr("It could not be updated: {error}", error=message) if message else "")

    def reject(self) -> None:
        self.updater.cancel()
        super().reject()
