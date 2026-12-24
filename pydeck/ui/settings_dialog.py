"""PyDeck's own settings. Every change applies at once; there is nothing to save."""
from __future__ import annotations

import contextlib
import time
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout,
    QLabel, QLineEdit, QMessageBox, QPushButton, QStackedWidget, QVBoxLayout, QWidget,
)

from .. import __version__, config, osutil, portable
from ..i18n import tr
from ..portable import ListSync
from ..store import ScriptStore, orphan_logs
from ..updater import Updater
from .restore_dialog import RestoreDialog
from .widgets import ComboBox


def _size(count: int) -> str:
    return f"{count / 1024:.0f} KB" if count < 1024 * 1024 else f"{count / 1024 / 1024:.1f} MB"


class SettingsDialog(QDialog):
    changed = Signal()              # apply and save what is now in `settings`
    restart_requested = Signal()
    update_requested = Signal()     # open the update window
    list_changed = Signal()         # a backup was restored

    def __init__(self, settings: config.Settings, store: ScriptStore, updater: Updater, sync: ListSync,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.settings = settings
        self.store = store
        self.updater = updater
        self.sync = sync
        self._asked = False          # a check started here, whose result is awaited
        self._opened_in = settings.language
        self._fields: dict[str, Callable[[], None]] = {}      # how each field shows its setting
        self.setWindowTitle(tr("Settings"))
        self.setMinimumWidth(560)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 14, 20, 14)
        layout.setSpacing(12)
        self.tabs = QButtonGroup(self)
        self.pages = QStackedWidget()
        self.pages.setMinimumHeight(390)     # the Backup page with all it can say
        self._tab_row = QHBoxLayout()
        self._tab_row.setSpacing(4)
        self._tab_row.addStretch(1)
        self._general()
        self._scripts()
        self._backup()
        self._updates()
        self._tab_row.addStretch(1)
        self.tabs.idClicked.connect(self.pages.setCurrentIndex)
        self.show_page(0)
        layout.addLayout(self._tab_row)
        layout.addWidget(self.pages, 1)

        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.button(QDialogButtonBox.Close).setText(tr("Close"))
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        updater.checked.connect(self._on_checked)
        updater.failed.connect(self._on_check_failed)
        sync.status_changed.connect(self._show_sync_state)
        sync.changed.connect(self._sync)
        self._show_sync_state()
        self._sync()

    # ------------------------------------------------------------------- pages

    def show_page(self, index: int) -> None:
        self.tabs.button(index).setChecked(True)
        self.pages.setCurrentIndex(index)

    def _section(self, title: str) -> QGridLayout:
        """A page of its own, with its tab."""
        tab = QPushButton(title)
        tab.setObjectName("Tab")
        tab.setCheckable(True)
        tab.setAutoDefault(False)
        self.tabs.addButton(tab, self.pages.count())
        self._tab_row.addWidget(tab)
        box = QFrame()
        box.setObjectName("SettingsBox")
        grid = QGridLayout(box)
        grid.setContentsMargins(14, 12, 14, 12)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(9)
        grid.setColumnStretch(1, 1)
        page = QWidget()
        column = QVBoxLayout(page)
        column.setContentsMargins(0, 0, 0, 0)
        column.addWidget(box)
        column.addStretch(1)
        self.pages.addWidget(page)
        return grid

    def _check(self, grid: QGridLayout, text: str, name: str, indent: bool = False) -> QCheckBox:
        """A tick box for one yes/no setting."""
        box = QCheckBox(text)
        box.setChecked(getattr(self.settings, name))
        self._fields[name] = lambda: box.setChecked(getattr(self.settings, name))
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
        def show_value() -> None:
            combo.setCurrentIndex(max(0, combo.findData(getattr(self.settings, name))))

        show_value()
        self._fields[name] = show_value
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

    def _backup(self) -> None:
        grid = self._section(tr("Backup"))

        def text(title: str, body: str) -> None:
            head, note = QLabel(title), QLabel(body)
            head.setObjectName("LogTitle")
            note.setObjectName("CardStatus")
            note.setWordWrap(True)
            grid.addWidget(head, grid.rowCount(), 0, 1, 3)
            grid.addWidget(note, grid.rowCount(), 0, 1, 3)

        def buttons(*pairs) -> list[QPushButton]:
            row, made = QHBoxLayout(), []
            for label, slot in pairs:
                button = QPushButton(label)
                button.setObjectName("Ghost")
                button.clicked.connect(slot)
                row.addWidget(button)
                made.append(button)
            row.addStretch(1)
            grid.addLayout(row, grid.rowCount(), 0, 1, 3)
            return made

        text(tr("Backup file"), tr("Your list of scripts, how each one runs, and these settings. "
                                   "Not the scripts themselves, nor their logs."))
        buttons((tr("Save a backup…"), self._save_backup), (tr("Restore a backup…"), self._restore_backup))
        self.backup_status = QLabel("")
        self.backup_status.setObjectName("CardStatus")
        self.backup_status.setWordWrap(True)
        self.backup_status.hide()
        grid.addWidget(self.backup_status, grid.rowCount(), 0, 1, 3)

        grid.setRowMinimumHeight(grid.rowCount(), 8)
        text(tr("Same list on several computers"),
             tr("Pick the same folder on each one, in Dropbox or anything else that syncs. What you add, change or "
                "remove on one reaches the others. The scripts have to be on each computer, in the same place "
                "inside Dropbox or your home folder. Each one keeps its own Python, environment variables and "
                "automatic start."))
        self.sync_folder, self.sync_stop = buttons(
            ("", self._pick_sync_folder), (tr("Stop syncing"), lambda: self.sync.use_folder("")))
        self.sync_status = QLabel("")
        self.sync_status.setObjectName("CardStatus")
        self.sync_status.setWordWrap(True)
        grid.addWidget(self.sync_status, grid.rowCount(), 0, 1, 3)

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

    def _reload(self) -> None:
        """Show the settings as they are now, after a backup changed them."""
        wanted = {name: getattr(self.settings, name) for name in self._fields}
        for name, show_value in self._fields.items():
            setattr(self.settings, name, wanted[name])
            show_value()
        self._sync()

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

    # --------------------------------------------------------- backup and sync

    def _save_backup(self) -> None:
        with_env = True
        if any(script.env for script in self.store.scripts):
            answer = QMessageBox.question(
                self, tr("Backup file"),
                tr("Some scripts have environment variables, which may hold passwords or keys. "
                   "Put them in the backup? Anyone who can open the file will be able to read them."),
                QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel, QMessageBox.No)
            if answer == QMessageBox.Cancel:
                return
            with_env = answer == QMessageBox.Yes
        name, _ = QFileDialog.getSaveFileName(
            self, tr("Save a backup…"), str(Path(portable.suggested_folder()) / portable.default_backup_name()),
            "JSON (*.json)")
        if not name:
            return
        try:
            config.write_atomic(Path(name), portable.make_backup(self.store, self.settings, with_env))
        except OSError as exc:
            self._say_backup(tr("It could not be saved: {error}", error=exc))
            return
        self._say_backup(tr("Saved in {path}", path=osutil.pretty_path(name)))

    def _restore_backup(self) -> None:
        name, _ = QFileDialog.getOpenFileName(
            self, tr("Restore a backup…"), portable.suggested_folder(), "JSON (*.json)")
        if not name:
            return
        try:
            backup = portable.read_backup(Path(name))
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, tr("Restore a backup"), str(exc))
            return
        dialog = RestoreDialog(backup, self)
        if dialog.exec() != QDialog.Accepted:
            return
        try:
            portable.restore(backup, self.store, self.settings, replace_all=dialog.replace.isChecked(),
                             with_settings=dialog.settings.isChecked(), is_running=self.sync.is_running)
        except OSError as exc:
            QMessageBox.warning(self, tr("Restore a backup"), str(exc))
            return
        self._reload()
        self._say_backup(tr("Restored. Your list as it was is in {path}, in case you want it back.",
                            path=osutil.pretty_path(portable.before_restore())))
        self.list_changed.emit()
        self.changed.emit()

    def _say_backup(self, text: str) -> None:
        self.backup_status.setText(text)
        self.backup_status.show()

    def _pick_sync_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(
            self, tr("Folder to sync through"), self.settings.sync_folder or portable.suggested_folder())
        if folder:
            self.sync.use_folder(folder)

    def _show_sync_state(self) -> None:
        folder = self.settings.sync_folder
        self.sync_stop.setVisible(bool(folder))
        self.sync_folder.setText(tr("Change the folder…") if folder else tr("Choose a folder…"))
        if not folder:
            self.sync_status.setText(tr("Not syncing."))
        elif self.sync.error:
            self.sync_status.setText(tr("{path}: {error}", path=osutil.pretty_path(folder), error=self.sync.error))
        else:
            when = time.strftime("%H:%M", time.localtime(self.sync.last))
            self.sync_status.setText(tr("Syncing through {path}. Up to date at {when}.",
                                        path=osutil.pretty_path(folder), when=when))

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
        self.show_page(self.pages.count() - 1)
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
