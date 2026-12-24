"""What is in a backup, and how to bring it back."""
from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QLabel, QListWidget, QListWidgetItem, QRadioButton, QVBoxLayout, QWidget,
)

from .. import osutil
from ..i18n import tr


class RestoreDialog(QDialog):
    def __init__(self, backup: dict, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("Restore a backup"))
        self.setMinimumWidth(520)
        scripts = backup["scripts"]
        missing = [script for script in scripts if not script.exists]

        when = backup.get("created")
        when = time.strftime("%Y-%m-%d %H:%M", time.localtime(when)) if isinstance(when, (int, float)) else "?"
        title = QLabel(tr("{count} scripts, saved on {when} on {computer}",
                          count=len(scripts), when=when, computer=backup.get("computer") or "?"))
        title.setObjectName("LogTitle")
        title.setWordWrap(True)
        items = QListWidget()
        items.setObjectName("Notes")
        items.setSelectionMode(QListWidget.NoSelection)
        for script in scripts:
            text = f"{script.name}   {osutil.pretty_path(Path(script.path).parent)}"
            item = QListWidgetItem(text if script.exists else f"{text}   ({tr('not on this computer')})")
            item.setToolTip(script.path)
            items.addItem(item)
        note = QLabel(tr("{count} of them are not on this computer. They come back anyway, and work once "
                         "their files are there or you change their path in “Configure…”.", count=len(missing)))
        note.setObjectName("CardStatus")
        note.setWordWrap(True)
        note.setVisible(bool(missing))

        self.merge = QRadioButton(tr("Add them to my list, and update the ones I already have"))
        self.merge.setChecked(True)
        self.replace = QRadioButton(tr("Replace my list with them"))
        self.settings = QCheckBox(tr("Restore the settings too"))
        self.settings.setChecked(True)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText(tr("Restore"))
        buttons.button(QDialogButtonBox.Cancel).setText(tr("Cancel"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 14)
        layout.setSpacing(9)
        for widget in (title, items, note, self.merge, self.replace, self.settings, buttons):
            layout.addWidget(widget)
