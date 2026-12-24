"""PyDeck's main window: the script list, the logs and the tray icon."""
from __future__ import annotations

import contextlib
import time
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QByteArray, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QGuiApplication, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QDialog, QFileDialog, QHBoxLayout, QLabel, QMainWindow, QMenu,
    QMessageBox, QPushButton, QScrollArea, QSplitter, QSystemTrayIcon, QVBoxLayout,
    QWidget,
)

from .. import argspec, config, icons, osutil
from ..i18n import tr
from ..portable import ListSync
from ..store import Script, ScriptStore
from ..supervisor import Supervisor
from ..updater import Updater
from .about import AboutDialog
from .args_dialog import ArgsDialog
from .cards import ScriptCard
from .dialogs import ScriptDialog
from .log_pane import LogPane
from .settings_dialog import SettingsDialog
from .theme import apply_appearance, colors, stylesheet
from .update_dialog import UpdateDialog

PYTHON_FILES = (".py", ".pyw")

# What argparse prints when a script dies for lack of arguments.
ARGPARSE_ERRORS = (
    "the following arguments are required", "too few arguments",
    "expected one argument", "invalid choice", "unrecognized arguments",
    "error: argument",
)


class MainWindow(QMainWindow):
    def __init__(self, store: ScriptStore, supervisor: Supervisor, settings: config.Settings,
                 updater: Updater | None = None) -> None:
        super().__init__()
        self.store = store
        self.supervisor = supervisor
        self.settings = settings
        self.updater = updater or Updater(settings, self)
        self.sync = ListSync(store, settings, supervisor.is_running, self)
        self.sync.changed.connect(self._on_list_synced)
        apply_appearance(settings.appearance)
        self.colors = colors(settings.appearance)
        self.cards: dict[str, ScriptCard] = {}
        self.exit_codes: dict[str, int | None] = {}
        self.selected_id: str | None = None
        self._tray_signature: tuple = ()
        self._last_tray_use = 0.0
        self._quitting = False
        self._shown_once = False
        self._dock_icon = True                    # what the system shows now
        self._restarting: set[str] = set()        # stopping, to be started again
        self._removed: dict[str, Script] = {}     # stopping, to be forgotten
        self._announced = ""                      # the last update notified about
        self._settings_dialog: SettingsDialog | None = None

        self.setWindowTitle("PyDeck")
        self.setMinimumSize(760, 460)
        self.resize(1060, 660)
        self.setAcceptDrops(True)
        self.setStyleSheet(stylesheet(self.colors))

        self._build_ui()
        self._build_tray()
        self._build_menubar()

        supervisor.updated.connect(self.refresh)
        supervisor.script_exited.connect(self._on_exit)
        supervisor.error.connect(self._on_error)
        self.updater.checked.connect(self._on_update_checked)
        QGuiApplication.styleHints().colorSchemeChanged.connect(lambda _scheme: self.apply_theme())

        self.rebuild_cards()
        self._restore_geometry()

    # ------------------------------------------------------------------ layout

    def _build_ui(self) -> None:
        title = QLabel("PyDeck")
        title.setObjectName("ToolbarTitle")
        self.hint = QLabel("")
        self.hint.setObjectName("ToolbarHint")

        add_button = QPushButton("  " + tr("Add script"))
        add_button.setObjectName("Primary")
        add_button.setIcon(icons.plus_icon("#ffffff"))
        add_button.setIconSize(QSize(12, 12))
        add_button.setCursor(Qt.PointingHandCursor)
        add_button.clicked.connect(self.add_scripts)

        self.stop_all_button = QPushButton(tr("Stop all"))
        self.stop_all_button.setObjectName("Ghost")
        self.stop_all_button.setCursor(Qt.PointingHandCursor)
        self.stop_all_button.clicked.connect(self.supervisor.stop_all)

        # Only there while a newer version is waiting.
        self.update_button = QPushButton("")
        self.update_button.setObjectName("Update")
        self.update_button.setCursor(Qt.PointingHandCursor)
        self.update_button.clicked.connect(self.show_update)
        self.update_button.hide()

        self.settings_button = QPushButton()
        self.settings_button.setObjectName("IconButton")
        self.settings_button.setIcon(icons.gear_icon(self.colors["dim"]))
        self.settings_button.setIconSize(QSize(18, 18))
        self.settings_button.setFixedSize(32, 32)
        self.settings_button.setToolTip(tr("Settings"))
        self.settings_button.setCursor(Qt.PointingHandCursor)
        self.settings_button.clicked.connect(self.show_settings)

        toolbar = QWidget()
        toolbar.setObjectName("Toolbar")
        toolbar_layout = QHBoxLayout(toolbar)
        toolbar_layout.setContentsMargins(16, 10, 12, 10)
        toolbar_layout.setSpacing(10)
        toolbar_layout.addWidget(title)
        toolbar_layout.addWidget(self.hint)
        toolbar_layout.addStretch(1)
        toolbar_layout.addWidget(self.update_button)
        toolbar_layout.addWidget(self.stop_all_button)
        toolbar_layout.addWidget(add_button)
        toolbar_layout.addWidget(self.settings_button)

        self.cards_container = QWidget()
        self.cards_layout = QVBoxLayout(self.cards_container)
        self.cards_layout.setContentsMargins(12, 12, 12, 12)
        self.cards_layout.setSpacing(8)
        self.cards_layout.addStretch(1)

        self.empty_label = QLabel(tr("No scripts yet.\n\nDrop .py files here\nor click “Add script”."))
        self.empty_label.setObjectName("Empty")
        self.empty_label.setAlignment(Qt.AlignCenter)
        self.cards_layout.insertWidget(0, self.empty_label)

        scroll = QScrollArea()
        scroll.setObjectName("ScriptScroll")
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.cards_container)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setMinimumWidth(380)

        self.log_pane = LogPane()
        self.log_pane.setMinimumWidth(320)

        self.splitter = QSplitter(Qt.Horizontal)
        self.splitter.addWidget(scroll)
        self.splitter.addWidget(self.log_pane)
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setSizes([470, 590])

        root = QWidget()
        root.setObjectName("Root")
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)
        root_layout.addWidget(toolbar)
        root_layout.addWidget(self.splitter, 1)
        self.setCentralWidget(root)
        # A label of its own: messages cover it for a while and then it is back.
        self.summary = QLabel("")
        self.statusBar().addWidget(self.summary)

    def _build_menubar(self) -> None:
        file_menu = self.menuBar().addMenu(tr("File"))
        add_action = QAction(tr("Add script…"), self)
        add_action.setShortcut(QKeySequence.Open)
        add_action.triggered.connect(self.add_scripts)
        file_menu.addAction(add_action)

        file_menu.addSeparator()
        stop_all_action = QAction(tr("Stop all"), self)
        stop_all_action.setShortcut("Ctrl+Shift+.")
        stop_all_action.triggered.connect(self.supervisor.stop_all)
        file_menu.addAction(stop_all_action)

        file_menu.addSeparator()
        # On a Mac these three go to the PyDeck menu, where they belong.
        for text, slot, role in (
            (tr("Settings…"), self.show_settings, QAction.PreferencesRole),
            (tr("Check for updates…"), self.check_updates, QAction.ApplicationSpecificRole),
            (tr("About PyDeck"), self.show_about, QAction.AboutRole),
        ):
            action = QAction(text, self)
            action.setMenuRole(role)
            action.triggered.connect(slot)
            file_menu.addAction(action)
            if role == QAction.PreferencesRole:
                action.setShortcut(QKeySequence("Ctrl+,"))

        quit_action = QAction(tr("Quit PyDeck"), self)
        quit_action.setShortcut(QKeySequence.Quit)
        quit_action.setMenuRole(QAction.QuitRole)
        quit_action.triggered.connect(self.request_quit)
        file_menu.addAction(quit_action)

    def _build_tray(self) -> None:
        self.tray = QSystemTrayIcon(icons.tray_icon(), self)
        self.tray.setToolTip("PyDeck")
        self.tray_menu = QMenu()
        self.tray_menu.aboutToShow.connect(self._note_tray_interaction)
        self.tray.setContextMenu(self.tray_menu)
        self.tray.activated.connect(self._on_tray_activated)
        self._rebuild_tray_menu(force=True)
        self.tray.setVisible(self.settings.show_tray_icon)

        # Clicking the Dock icon brings the hidden window back. That is a macOS
        # convention; on Windows the way back is the tray icon.
        if osutil.IS_MACOS:
            QApplication.instance().applicationStateChanged.connect(self._on_app_state)

    def _note_tray_interaction(self) -> None:
        self._last_tray_use = time.monotonic()

    def _on_tray_activated(self, reason) -> None:
        self._note_tray_interaction()
        if reason == QSystemTrayIcon.Trigger:
            self.show_window()

    def _on_app_state(self, state) -> None:
        """Reopen the window when the app is activated, unless that came from the menu bar icon."""
        if state != Qt.ApplicationActive or not self.isHidden():
            return
        if time.monotonic() - self._last_tray_use < 1.5:
            return
        self.show_window()

    # ------------------------------------------------------------------- cards

    def rebuild_cards(self) -> None:
        for card in self.cards.values():
            self.cards_layout.removeWidget(card)
            card.deleteLater()
        self.cards.clear()

        for index, script in enumerate(self.store.scripts):
            card = ScriptCard(script, self.colors)
            card.play_requested.connect(self.start_script)
            card.stop_requested.connect(self.supervisor.stop)
            card.selected.connect(self.select_script)
            card.menu_requested.connect(self._show_card_menu)
            card.open_url_requested.connect(self._open_url)
            card.refresh_script(script)
            self.cards_layout.insertWidget(index, card)
            self.cards[script.id] = card

        self.empty_label.setVisible(not self.store.scripts)
        selected = self.store.get(self.selected_id) if self.selected_id else None
        if selected is not None and selected != self.log_pane.script:
            self.log_pane.set_script(selected)          # edited from another computer, say
        if self.selected_id not in self.cards:
            self.selected_id = self.store.scripts[0].id if self.store.scripts else None
            self.log_pane.set_script(self.store.get(self.selected_id) if self.selected_id else None)
        self.refresh()

    def refresh(self) -> None:
        self._rebuild_tray_menu()
        if self.isHidden() and self._shown_once:
            return          # nobody is looking: showEvent() catches up
        for script_id, card in self.cards.items():
            card.set_state(
                self.supervisor.info(script_id),
                self.exit_codes.get(script_id),
                self.supervisor.is_stopping(script_id),
            )
            card.set_selected(script_id == self.selected_id)

        running = len(self.supervisor.running_ids())
        total = len(self.store.scripts)
        web = sum(1 for i in self.supervisor.running_ids()
                  if (info := self.supervisor.info(i)) and info.ports)
        parts = [tr("{running} of {total} running", running=running, total=total)]
        if web:
            parts.append(tr("{count} with a web server", count=web))
        self.summary.setText("  ·  ".join(parts))
        self.stop_all_button.setEnabled(running > 0)
        if running == 0:
            self.hint.setText("")
        elif running == 1:
            self.hint.setText(tr("· 1 active"))
        else:
            self.hint.setText(tr("· {count} active", count=running))

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self._shown_once = True
        self.refresh()
        self.log_pane.tail()

    def apply_theme(self) -> None:
        """Repaint after the system, or the setting, went from light to dark."""
        wanted = colors(self.settings.appearance)
        if wanted is self.colors:
            return
        self.colors = wanted
        self.setStyleSheet(stylesheet(wanted))
        self.settings_button.setIcon(icons.gear_icon(wanted["dim"]))
        self.rebuild_cards()

    def select_script(self, script_id: str) -> None:
        if script_id == self.selected_id:
            return
        self.selected_id = script_id
        self.log_pane.set_script(self.store.get(script_id))
        self.refresh()

    # ----------------------------------------------------------------- actions

    def add_scripts(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self, tr("Choose one or more Python scripts"), str(Path.home()), "Python (*.py *.pyw)"
        )
        self._add_paths(paths)

    def _add_paths(self, paths: list[str]) -> None:
        added: list[Script] = []
        for path in paths:
            if not path.endswith(PYTHON_FILES) or self.store.has_path(path):
                continue
            added.append(self.store.add(Script.from_path(path, self.settings.default_interpreter)))
        if added:
            self.rebuild_cards()
            self.select_script(added[-1].id)
            names = ", ".join(s.name for s in added)
            self.statusBar().showMessage(tr("Added: {names}", names=names), 4000)

    def start_script(self, script_id: str) -> None:
        script = self.store.get(script_id)
        if script is None:
            return
        self.exit_codes.pop(script_id, None)
        if self.supervisor.start(script):
            self.select_script(script_id)

    def restart_script(self, script_id: str) -> None:
        """Stop it, and start it again when it is gone (see _on_exit): waiting here would freeze the window."""
        if self.supervisor.is_running(script_id):
            self._restarting.add(script_id)
            self.supervisor.stop(script_id)
        else:
            self.start_script(script_id)

    def remove_script(self, script_id: str) -> None:
        script = self.store.get(script_id)
        if script is None:
            return
        if self.supervisor.is_running(script_id):
            answer = QMessageBox.question(
                self, tr("It is running"),
                tr("“{name}” is running.\nStop it and remove it from the list?", name=script.name),
                QMessageBox.Yes | QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                return
            self._restarting.discard(script_id)
            self.supervisor.stop(script_id)
        self.store.remove(script_id)
        if not self.supervisor.is_running(script_id):
            self._delete_logs(script)           # else _on_exit does, once it has stopped writing
        else:
            self._removed[script_id] = script
        self.exit_codes.pop(script_id, None)
        if self.selected_id == script_id:
            self.selected_id = None
        self.rebuild_cards()

    @staticmethod
    def _delete_logs(script: Script) -> None:
        for path in script.log_files:
            with contextlib.suppress(OSError):
                path.unlink(missing_ok=True)

    def _apply_edit(self, updated: Script) -> None:
        self.store.replace(updated)
        self.cards[updated.id].refresh_script(updated)
        if self.selected_id == updated.id:
            self.log_pane.set_script(updated)
        self.refresh()

    def edit_script(self, script_id: str) -> None:
        script = self.store.get(script_id)
        if script is None:
            return
        dialog = ScriptDialog(script, self)
        if dialog.exec() == QDialog.Accepted:
            self._apply_edit(dialog.result_script())

    def edit_args(self, script_id: str, offer_start: bool = False) -> None:
        """Open the arguments form, reading the script's --help when possible."""
        script = self.store.get(script_id)
        if script is None:
            return
        interpreter = script.interpreter or config.default_interpreter()

        QApplication.setOverrideCursor(Qt.WaitCursor)
        self.statusBar().showMessage(tr("Reading the arguments of {name}…", name=script.name))
        try:
            spec = argspec.introspect(script, interpreter)
        finally:
            QApplication.restoreOverrideCursor()
            self.statusBar().clearMessage()

        dialog = ArgsDialog(script, spec, self, offer_start=offer_start)
        if dialog.exec() != QDialog.Accepted:
            return

        updated = replace(script, args=dialog.args())
        self._apply_edit(updated)
        self.statusBar().showMessage(tr("Arguments saved: {args}", args=updated.args or tr("(none)")), 5000)
        if dialog.start_requested:
            self.start_script(script_id)

    def _open_url(self, url: str) -> None:
        if url:
            QDesktopServices.openUrl(QUrl(url))

    def _show_card_menu(self, script_id: str, position) -> None:
        script = self.store.get(script_id)
        if script is None:
            return
        menu = QMenu(self)

        if self.supervisor.is_running(script_id):
            menu.addAction(tr("Restart"), lambda: self.restart_script(script_id))
            menu.addAction(tr("Stop"), lambda: self.supervisor.stop(script_id))
            force = tr("Force quit") if osutil.IS_WINDOWS else tr("Force quit (SIGKILL)")
            menu.addAction(force, lambda: self.supervisor.kill(script_id))
        else:
            menu.addAction(tr("Start"), lambda: self.start_script(script_id))
        menu.addSeparator()
        menu.addAction(tr("Arguments…"), lambda: self.edit_args(script_id))
        menu.addAction(tr("Configure…"), lambda: self.edit_script(script_id))
        reveal = tr("Show in Explorer") if osutil.IS_WINDOWS else tr("Show in Finder")
        menu.addAction(reveal, lambda: osutil.reveal(script.path))
        menu.addAction(tr("Open in editor"), lambda: osutil.open_in_editor(script.path))
        menu.addAction(tr("Copy path"), lambda: QApplication.clipboard().setText(script.path))
        menu.addSeparator()
        menu.addAction(tr("Move up"), lambda: self._move(script_id, -1))
        menu.addAction(tr("Move down"), lambda: self._move(script_id, 1))
        menu.addSeparator()
        menu.addAction(tr("Remove from list"), lambda: self.remove_script(script_id))
        menu.exec(position)

    def _move(self, script_id: str, delta: int) -> None:
        self.store.move(script_id, delta)
        self.rebuild_cards()

    # ----------------------------------------------------------------- signals

    def _on_exit(self, script_id: str, exit_code, requested: bool) -> None:
        # A stop you asked for is not a failure, whatever code the process ended with.
        self.exit_codes[script_id] = None if requested else exit_code
        script = self.store.get(script_id)
        if script is None:
            if (removed := self._removed.pop(script_id, None)) is not None:
                self._delete_logs(removed)
            return
        self.refresh()
        if script_id in self._restarting:
            self._restarting.discard(script_id)
            self.start_script(script_id)
            return
        if requested or exit_code in (None, 0):
            return
        if self._missing_args_error(script):
            # Later, not here: this runs inside the supervisor's poll, and the
            # dialog would keep it from finishing for as long as it is open.
            QTimer.singleShot(0, lambda: self._offer_args(script))
        elif self.settings.notify_failures:
            self.tray.showMessage(
                "PyDeck", tr("“{name}” exited with code {code}", name=script.name, code=exit_code),
                QSystemTrayIcon.Warning, 4000,
            )

    @staticmethod
    def _missing_args_error(script: Script) -> bool:
        """Did the script die for lack of arguments? (argparse's usual error)"""
        try:
            with open(script.log_path, "rb") as handle:
                handle.seek(max(0, handle.seek(0, 2) - 4096))
                tail = handle.read().decode("utf-8", "replace").lower()
        except OSError:
            return False
        tail = tail.rpartition("▶ ")[2]      # only this run, not what earlier ones printed
        return "usage:" in tail and any(hint in tail for hint in ARGPARSE_ERRORS)

    def _offer_args(self, script: Script) -> None:
        if self.isHidden():
            self.tray.showMessage(
                "PyDeck", tr("“{name}” needs arguments to start", name=script.name),
                QSystemTrayIcon.Warning, 5000,
            )
            return
        box = QMessageBox(self)
        box.setWindowTitle(tr("Missing arguments"))
        box.setText(tr("“{name}” needs arguments to run.", name=script.name))
        box.setInformativeText(tr("Fill them in now?"))
        fill = box.addButton(tr("Fill in arguments…"), QMessageBox.AcceptRole)
        box.addButton(tr("Not now"), QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is fill:
            self.edit_args(script.id, offer_start=True)

    def _on_error(self, script_id: str, message: str) -> None:
        script = self.store.get(script_id)
        name = script.name if script else tr("the script")
        QMessageBox.warning(self, tr("Could not start"), f"{name}\n\n{message}")

    # -------------------------------------------------------------------- tray

    def _rebuild_tray_menu(self, force: bool = False) -> None:
        signature = tuple(
            (s.id, s.name, self.supervisor.is_running(s.id),
             tuple(info.ports) if (info := self.supervisor.info(s.id)) else ())
            for s in self.store.scripts
        )
        if not force and signature == self._tray_signature:
            return
        self._tray_signature = signature

        self.tray_menu.clear()
        show_action = self.tray_menu.addAction(tr("Show PyDeck"))
        show_action.triggered.connect(self.show_window)
        self.tray_menu.addSeparator()

        if not self.store.scripts:
            self.tray_menu.addAction(tr("No scripts")).setEnabled(False)
        for script in self.store.scripts:
            info = self.supervisor.info(script.id)
            running = info is not None
            label = f"{'●' if running else '○'}  {script.name}"
            if info and info.ports:
                label += f"   :{info.main_port}"
            action = self.tray_menu.addAction(label)
            action.triggered.connect(
                (lambda sid: (lambda: self.supervisor.stop(sid)))(script.id) if running
                else (lambda sid: (lambda: self.start_script(sid)))(script.id)
            )

        self.tray_menu.addSeparator()
        stop_action = self.tray_menu.addAction(tr("Stop all"))
        stop_action.setEnabled(bool(self.supervisor.running_ids()))
        stop_action.triggered.connect(self.supervisor.stop_all)
        self.tray_menu.addSeparator()
        if self.updater.release is not None:
            self.tray_menu.addAction(
                tr("Update to {version}…", version=self.updater.release.version)).triggered.connect(self.show_update)
        self.tray_menu.addAction(tr("Settings…")).triggered.connect(self.show_settings)
        self.tray_menu.addAction(tr("About PyDeck")).triggered.connect(self.show_about)
        quit_action = self.tray_menu.addAction(tr("Quit PyDeck"))
        quit_action.triggered.connect(self.request_quit)

        running_count = len(self.supervisor.running_ids())
        self.tray.setToolTip(tr("PyDeck · {count} running", count=running_count) if running_count else "PyDeck")

    def show_window(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    # ----------------------------------------------------------- drag and drop

    def dragEnterEvent(self, event) -> None:  # noqa: N802
        urls = event.mimeData().urls() if event.mimeData().hasUrls() else []
        if any(u.toLocalFile().endswith(PYTHON_FILES) for u in urls):
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:  # noqa: N802
        self._add_paths([u.toLocalFile() for u in event.mimeData().urls()])
        event.acceptProposedAction()

    # ------------------------------------------------------------ close & quit

    def _save_geometry(self) -> None:
        self.settings.window_geometry = bytes(self.saveGeometry().toBase64()).decode()
        self.settings.splitter_state = bytes(self.splitter.saveState().toBase64()).decode()
        self.settings.save()

    def _restore_geometry(self) -> None:
        if self.settings.window_geometry:
            self.restoreGeometry(QByteArray.fromBase64(self.settings.window_geometry.encode()))
        if self.settings.splitter_state:
            self.splitter.restoreState(QByteArray.fromBase64(self.settings.splitter_state.encode()))

    def closeEvent(self, event) -> None:  # noqa: N802
        """The close button only hides the window: scripts keep running, reachable from the tray."""
        self._save_geometry()
        if self._quitting:
            event.accept()
            return
        event.ignore()
        if not self.settings.reachable_when_hidden:
            QTimer.singleShot(0, self.request_quit)     # hidden, there would be no way back
            return
        self.hide()
        if self.supervisor.running_ids() and self.settings.show_tray_icon:
            title = (tr("PyDeck is still in the menu bar") if osutil.IS_MACOS
                     else tr("PyDeck is still in the system tray"))
            self.tray.showMessage(
                title, tr("Your scripts are still running. Use that icon to get back to them."),
                QSystemTrayIcon.Information, 3500,
            )

    def quit_by_system(self) -> None:
        """Quit from the Dock, or the Mac shutting down: there is nobody to ask."""
        self._prepare_quit(stop=self.settings.when_quitting == "stop")

    def _prepare_quit(self, stop: bool = False) -> None:
        if self._quitting:
            return
        self._quitting = True
        if stop and self.supervisor.running_ids():
            self.supervisor.stop_all()
            self.supervisor.wait_for_all_stopped(config.STOP_GRACE_SECONDS + 3)
        self.supervisor.save_state()
        self._save_geometry()
        self.tray.hide()

    def restart_app(self) -> None:
        """Quit and open again. The new instance adopts the scripts left running."""
        self._prepare_quit()
        osutil.relaunch("--wait")
        QApplication.quit()

    def request_quit(self) -> None:
        running = self.supervisor.running_ids()
        choice = self.settings.when_quitting if running else "leave"
        if choice == "ask":
            box = QMessageBox(self)
            box.setWindowTitle(tr("Quit PyDeck"))
            box.setText(tr("There are {count} script(s) running.", count=len(running)))
            box.setInformativeText(
                tr("You can leave them running: PyDeck picks them up again next time it opens.")
            )
            leave = box.addButton(tr("Leave them running"), QMessageBox.AcceptRole)
            stop = box.addButton(tr("Stop all and quit"), QMessageBox.DestructiveRole)
            box.addButton(tr("Cancel"), QMessageBox.RejectRole)
            box.exec()
            if box.clickedButton() not in (leave, stop):
                return
            choice = "stop" if box.clickedButton() is stop else "leave"
        self._prepare_quit(stop=choice == "stop")
        QApplication.quit()

    # ------------------------------------------------- settings, about, updates

    def show_settings(self) -> None:
        self.show_window()
        if self._settings_dialog is not None:
            self._settings_dialog.raise_()
            self._settings_dialog.activateWindow()
            return
        dialog = self._settings_dialog = SettingsDialog(self.settings, self.store, self.updater, self.sync, self)
        dialog.list_changed.connect(self.rebuild_cards)
        dialog.changed.connect(self.apply_settings)
        dialog.restart_requested.connect(self.restart_app)
        dialog.update_requested.connect(self.show_update)
        dialog.finished.connect(self._on_settings_closed)
        dialog.show()

    def _on_list_synced(self) -> None:
        self.rebuild_cards()
        self.statusBar().showMessage(tr("The list was updated from another computer"), 5000)

    def _on_settings_closed(self) -> None:
        self._settings_dialog.deleteLater()
        self._settings_dialog = None

    def apply_settings(self) -> None:
        self.settings.save()
        if self.tray.isVisible() != self.settings.show_tray_icon:
            self.tray.setVisible(self.settings.show_tray_icon)
        self.apply_dock_icon()
        apply_appearance(self.settings.appearance)
        self.apply_theme()

    def apply_dock_icon(self) -> None:
        if QGuiApplication.platformName() != "cocoa" or self._dock_icon == self.settings.show_dock_icon:
            return
        self._dock_icon = self.settings.show_dock_icon
        osutil.set_dock_icon(self._dock_icon)
        if not self.isHidden():
            # Leaving the Dock sends the app to the back: bring it forward again.
            QTimer.singleShot(100, lambda: (self._settings_dialog or self).activateWindow())

    def show_about(self) -> None:
        self.show_window()
        AboutDialog(self.colors, self).exec()

    def check_updates(self) -> None:
        """From the menu: the answer shows in the settings, whatever it is."""
        self.show_settings()
        self._settings_dialog.check_now()

    def _on_update_checked(self) -> None:
        release = self.updater.release
        self.update_button.setVisible(release is not None)
        self._rebuild_tray_menu(force=True)
        if release is None:
            return
        self.update_button.setText(tr("Update to {version}…", version=release.version))
        if self.isHidden() and self._announced != release.version and self.settings.show_tray_icon:
            self._announced = release.version
            self.tray.showMessage("PyDeck", tr("PyDeck {version} is available", version=release.version),
                                  QSystemTrayIcon.Information, 5000)

    def show_update(self) -> None:
        if self.updater.release is None or self.updater.busy:
            return
        self.show_window()
        dialog = UpdateDialog(self.updater, self.colors, self._settings_dialog or self)
        dialog.install_requested.connect(self._install_update)
        dialog.exec()
        dialog.deleteLater()

    def _install_update(self) -> None:
        try:
            self.updater.install()
        except OSError as exc:
            QMessageBox.warning(self, tr("Update PyDeck"), tr("It could not be updated: {error}", error=exc))
            return
        self._prepare_quit()
        QApplication.quit()
