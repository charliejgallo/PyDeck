"""PyDeck's own settings. Every change applies at once; there is nothing to save."""
from __future__ import annotations

import contextlib
import time

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout,
    QLabel, QLineEdit, QMessageBox, QPushButton, QVBoxLayout, QWidget,
)

from .. import __version__, config, osutil
from ..i18n import tr
from ..store import ScriptStore, orphan_logs
from ..updater import Updater
from .widgets import ComboBox


def _size(count: int) -> str:
    return f"{count / 1024:.0f} KB" if count < 1024 * 1024 else f"{count / 1024 / 1024:.1f} MB"


class SettingsDialog(QDialog):
    changed = Signal()              # apply and save what is now in `settings`
    restart_requested = Signal()
    update_requested = Signal()     # open the update window

    def __init__(self, settings: config.Settings, store: ScriptStore, updater: Updater,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.settings = settings
        self.store = store
        self.updater = updater
        self._asked = False          # a check started here, whose result is awaited
        self._opened_in = settings.language
        self.setWindowTitle(tr("Settings"))
        self.setMinimumWidth(560)

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(20, 16, 20, 14)
        self._layout.setSpacing(6)
        self._general()
        self._scripts()
        self._updates()

        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.button(QDialogButtonBox.Close).setText(tr("Close"))
        buttons.rejected.connect(self.reject)
        self._layout.addSpacing(8)
        self._layout.addWidget(buttons)

        updater.checked.connect(self._on_checked)
        updater.failed.connect(self._on_check_failed)
        self._sync()

    # ---------------------------------------------------------------- sections

    def _section(self, title: str) -> QGridLayout:
        label = QLabel(title)
        label.setObjectName("LogTitle")
        box = QFrame()
        box.setObjectName("SettingsBox")
        grid = QGridLayout(box)
        grid.setContentsMargins(14, 12, 14, 12)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(9)
        grid.setColumnStretch(1, 1)
        self._layout.addSpacing(4)
        self._layout.addWidget(label)
        self._layout.addWidget(box)
        return grid

    def _check(self, grid: QGridLayout, text: str, name: str, indent: bool = False) -> QCheckBox:
        """A tick box for one yes/no setting."""
        box = QCheckBox(text)
        box.setChecked(getattr(self.settings, name))
        box.toggled.connect(lambda value: self._set(name, value))
        self._add(grid, box, indent)
        return box

    @staticmethod
    def _add(grid: QGridLayout, box: QWidget, indent: bool = False) -> None:
        holder = QHBoxLayout()
        holder.setContentsMargins(22 if indent else 0, 0, 0, 0)
        holder.addWidget(box)
        grid.addLayout(holder, grid.rowCount(), 0, 1, 3)

    def _combo(self, grid: QGridLayout, label: str, name: str, options: tuple[tuple[str, str], ...]) -> ComboBox:
        combo = ComboBox()
        for value, text in options:
            combo.addItem(text, value)
        combo.setCurrentIndex(max(0, combo.findData(getattr(self.settings, name))))
        combo.currentIndexChanged.connect(lambda _index: self._set(name, combo.currentData()))
        row = grid.rowCount()
        grid.addWidget(QLabel(label), row, 0)
        grid.addWidget(combo, row, 1, 1, 2)
        return combo

    def _general(self) -> None:
        grid = self._section(tr("General"))
        self.login = QCheckBox(tr("Open PyDeck when I log in"))
        self.login.setChecked(osutil.opens_at_login())
        self.login.toggled.connect(self._set_login)
        self._add(grid, self.login)
        self.login_hidden = self._check(grid, tr("Without showing the window"), "login_in_background", indent=True)
        tray = tr("Show the icon in the menu bar") if osutil.IS_MACOS else tr("Show the icon in the system tray")
        self.tray = self._check(grid, tray, "show_tray_icon")
        self.dock = self._check(grid, tr("Show the icon in the Dock"), "show_dock_icon")
        self.dock.setVisible(osutil.IS_MACOS)
        self._combo(grid, tr("Appearance"), "appearance",
                    (("system", tr("Same as the system")), ("light", tr("Light")), ("dark", tr("Dark"))))
        # Language names are written in their own language, so they are not translated.
        self._combo(grid, tr("Language"), "language",
                    (("", tr("Same as the system")), ("en", "English"), ("es", "Español")))
        self.restart = QPushButton(tr("Restart PyDeck to change the language"))
        self.restart.setObjectName("Ghost")
        self.restart.clicked.connect(self.restart_requested)
        grid.addWidget(self.restart, grid.rowCount(), 1, 1, 2)

    def _scripts(self) -> None:
        grid = self._section(tr("Scripts"))
        self._combo(grid, tr("When I quit"), "when_quitting",
                    (("ask", tr("Ask what to do with running scripts")), ("leave", tr("Leave my scripts running")),
                     ("stop", tr("Stop my scripts"))))
        self._check(grid, tr("After the computer restarts, start the scripts that were running"),
                    "restore_after_reboot")
        self.notify = self._check(grid, tr("Notify me when a script fails"), "notify_failures")

        self.interpreter = QLineEdit(self.settings.default_interpreter)
        self.interpreter.setCursorPosition(0)
        self.interpreter.setToolTip(tr("For new scripts with no venv of their own"))
        self.interpreter.editingFinished.connect(self._set_interpreter)
        choose = QPushButton(tr("Choose…"))
        choose.setObjectName("Ghost")
        choose.clicked.connect(self._pick_interpreter)
        row = grid.rowCount()
        grid.addWidget(QLabel(tr("Default Python")), row, 0)
        grid.addWidget(self.interpreter, row, 1)
        grid.addWidget(choose, row, 2)

        self.logs = QLabel("")
        self.logs.setObjectName("CardStatus")
        show = QPushButton(tr("Show folder"))
        show.setObjectName("Ghost")
        show.clicked.connect(lambda: osutil.reveal(config.LOG_DIR))
        self.clean = QPushButton("")
        self.clean.setObjectName("Ghost")
        self.clean.clicked.connect(self._delete_orphans)
        row = grid.rowCount()
        grid.addWidget(QLabel(tr("Logs")), row, 0)
        grid.addWidget(self.logs, row, 1)
        grid.addWidget(show, row, 2)
        grid.addWidget(self.clean, row + 1, 1, 1, 2)

    def _updates(self) -> None:
        grid = self._section(tr("Updates"))
        self._check(grid, tr("Look for new versions once a day"), "check_updates")
        self.update_status = QLabel("")
        self.update_status.setObjectName("CardStatus")
        self.update_status.setWordWrap(True)
        self.update_button = QPushButton("")
        self.update_button.setObjectName("Ghost")
        self.update_button.clicked.connect(self._on_update_button)
        row = grid.rowCount()
        grid.addWidget(self.update_status, row, 0, 1, 2)
        grid.addWidget(self.update_button, row, 2)
        self._show_update_state()

    # ----------------------------------------------------------------- changes

    def _set(self, name: str, value) -> None:
        setattr(self.settings, name, value)
        self.settings.keep_reachable()
        self._sync()
        self.changed.emit()

    def _sync(self) -> None:
        """What each setting allows of the others."""
        self.login_hidden.setEnabled(self.login.isChecked())
        # With neither icon there would be no way back to a hidden PyDeck.
        self.tray.setEnabled(not osutil.IS_MACOS or self.settings.show_dock_icon)
        self.dock.setEnabled(self.settings.show_tray_icon)
        # Notifications come out of the menu bar / tray icon.
        self.notify.setEnabled(self.settings.show_tray_icon)
        self.restart.setVisible(self.settings.language != self._opened_in)
        orphans = orphan_logs(self.store.scripts)
        total = 0
        for path in config.LOG_DIR.glob("*.log*"):
            with contextlib.suppress(OSError):
                total += path.stat().st_size
        self.logs.setText(_size(total))
        self.clean.setText(tr("Delete {count} logs of scripts no longer in the list", count=len(orphans)))
        self.clean.setVisible(bool(orphans))

    def _set_login(self, enabled: bool) -> None:
        try:
            osutil.set_open_at_login(enabled)
        except OSError as exc:
            QMessageBox.warning(self, tr("Settings"), tr("The system did not allow it: {error}", error=exc))
            self.login.blockSignals(True)
            self.login.setChecked(osutil.opens_at_login())
            self.login.blockSignals(False)
        self._sync()

    def _pick_interpreter(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, tr("Choose the Python interpreter"), osutil.parent_of(self.interpreter.text()))
        if path:
            self.interpreter.setText(path)
            self._set_interpreter()

    def _set_interpreter(self) -> None:
        text = self.interpreter.text().strip() or config.default_interpreter()
        self.interpreter.setText(text)
        self.interpreter.setCursorPosition(0)
        if text != self.settings.default_interpreter:
            self._set("default_interpreter", text)

    def _delete_orphans(self) -> None:
        for path in orphan_logs(self.store.scripts):
            with contextlib.suppress(OSError):
                path.unlink()
        self._sync()

    # ----------------------------------------------------------------- updates

    def _show_update_state(self) -> None:
        release = self.updater.release
        if release is not None:
            self.update_status.setText(tr("PyDeck {version} is available", version=release.version))
            self.update_button.setText(tr("See the update…"))
            return
        checked = self.settings.last_update_check
        text = tr("You have version {version}.", version=__version__)
        if checked:
            when = time.strftime("%Y-%m-%d %H:%M", time.localtime(checked))
            text = tr("You have the latest version, {version}. Checked on {when}.", version=__version__, when=when)
        self.update_status.setText(text)
        self.update_button.setText(tr("Check now"))

    def _on_update_button(self) -> None:
        if self.updater.release is not None:
            self.update_requested.emit()
        else:
            self.check_now()

    def check_now(self) -> None:
        self._asked = True
        self.update_button.setEnabled(False)
        self.update_status.setText(tr("Asking GitHub…"))
        self.updater.check()

    def _on_checked(self) -> None:
        self._asked = False
        self.update_button.setEnabled(True)
        self._show_update_state()

    def _on_check_failed(self, message: str) -> None:
        if not self._asked:
            return
        self._asked = False
        self.update_button.setEnabled(True)
        self.update_status.setText(tr("Could not check: {error}", error=message))
        self.update_status.setTextInteractionFlags(Qt.TextSelectableByMouse)
