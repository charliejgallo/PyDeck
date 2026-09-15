"""PyDeck's main window: the script list, the logs and the tray icon."""
from __future__ import annotations

import sys
import time
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QByteArray, QProcess, QSize, Qt, QUrl
from PySide6.QtGui import QAction, QActionGroup, QDesktopServices, QGuiApplication, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QDialog, QFileDialog, QHBoxLayout, QLabel, QMainWindow, QMenu,
    QMessageBox, QPushButton, QScrollArea, QSplitter, QSystemTrayIcon, QVBoxLayout,
    QWidget,
)

from .. import argspec, config, icons, osutil
from ..i18n import tr
from ..store import Script, ScriptStore
from ..supervisor import Supervisor
from .args_dialog import ArgsDialog
from .cards import ScriptCard
from .dialogs import ScriptDialog
from .log_pane import LogPane
from .theme import colors, stylesheet

# What argparse prints when a script dies for lack of arguments.
ARGPARSE_ERRORS = (
    "the following arguments are required", "too few arguments",
    "expected one argument", "invalid choice", "unrecognized arguments",
    "error: argument",
)


class MainWindow(QMainWindow):
    def __init__(self, store: ScriptStore, supervisor: Supervisor, settings: config.Settings) -> None:
        super().__init__()
        self.store = store
        self.supervisor = supervisor
        self.settings = settings
        self.colors = colors(QGuiApplication.palette())
        self.cards: dict[str, ScriptCard] = {}
        self.exit_codes: dict[str, int | None] = {}
        self.selected_id: str | None = None
        self._tray_signature: tuple = ()
        self._last_tray_use = 0.0
        self._quitting = False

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

        toolbar = QWidget()
        toolbar.setObjectName("Toolbar")
        toolbar_layout = QHBoxLayout(toolbar)
        toolbar_layout.setContentsMargins(16, 10, 12, 10)
        toolbar_layout.setSpacing(10)
        toolbar_layout.addWidget(title)
        toolbar_layout.addWidget(self.hint)
        toolbar_layout.addStretch(1)
        toolbar_layout.addWidget(self.stop_all_button)
        toolbar_layout.addWidget(add_button)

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
        self.statusBar().showMessage(tr("Ready"))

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

        # Language names are written in their own language, so they are not translated.
        language_menu = file_menu.addMenu(tr("Language"))
        languages = QActionGroup(self)
        for code, label in (("", tr("Automatic")), ("en", "English"), ("es", "Español")):
            action = QAction(label, self, checkable=True)
            action.setChecked(self.settings.language == code)
            action.triggered.connect(lambda _checked, c=code: self._set_language(c))
            languages.addAction(action)
            language_menu.addAction(action)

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
        self.tray.show()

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
        if self.selected_id not in self.cards:
            self.selected_id = self.store.scripts[0].id if self.store.scripts else None
            self.log_pane.set_script(self.store.get(self.selected_id) if self.selected_id else None)
        self.refresh()

    def refresh(self) -> None:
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
        self.statusBar().showMessage("  ·  ".join(parts))
        self.stop_all_button.setEnabled(running > 0)
        if running == 0:
            self.hint.setText("")
        elif running == 1:
            self.hint.setText(tr("· 1 active"))
        else:
            self.hint.setText(tr("· {count} active", count=running))
        self._rebuild_tray_menu()

    def select_script(self, script_id: str) -> None:
        if script_id == self.selected_id:
            return
        self.selected_id = script_id
        self.log_pane.set_script(self.store.get(script_id))
        self.refresh()

    # ----------------------------------------------------------------- actions

    def add_scripts(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self, tr("Choose one or more Python scripts"), str(Path.home()), "Python (*.py)"
        )
        self._add_paths(paths)

    def _add_paths(self, paths: list[str]) -> None:
        added: list[Script] = []
        for path in paths:
            if not path.endswith(".py") or self.store.has_path(path):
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
        if self.supervisor.is_running(script_id):
            self.supervisor.stop(script_id)
            if not self.supervisor.wait_for_stopped(script_id, config.STOP_GRACE_SECONDS + 3):
                self.statusBar().showMessage(tr("Could not stop it; try “Force quit”"), 5000)
                return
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
            self.supervisor.stop(script_id)
        self.store.remove(script_id)
        self.exit_codes.pop(script_id, None)
        if self.selected_id == script_id:
            self.selected_id = None
        self.rebuild_cards()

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
            return
        self.refresh()
        if requested or exit_code in (None, 0):
            return
        if self._missing_args_error(script):
            self._offer_args(script)
        else:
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
                label += f"   :{info.ports[0]}"
            action = self.tray_menu.addAction(label)
            action.triggered.connect(
                (lambda sid: (lambda: self.supervisor.stop(sid)))(script.id) if running
                else (lambda sid: (lambda: self.start_script(sid)))(script.id)
            )

        self.tray_menu.addSeparator()
        stop_action = self.tray_menu.addAction(tr("Stop all"))
        stop_action.setEnabled(bool(self.supervisor.running_ids()))
        stop_action.triggered.connect(self.supervisor.stop_all)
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
        if any(u.toLocalFile().endswith(".py") for u in urls):
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:  # noqa: N802
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.toLocalFile().endswith(".py")]
        self._add_paths(paths)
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
        self.hide()
        if self.supervisor.running_ids():
            title = (tr("PyDeck is still in the menu bar") if osutil.IS_MACOS
                     else tr("PyDeck is still in the system tray"))
            self.tray.showMessage(
                title, tr("Your scripts are still running. Use that icon to get back to them."),
                QSystemTrayIcon.Information, 3500,
            )

    def _set_language(self, code: str) -> None:
        if code == self.settings.language:
            return
        self.settings.language = code
        self.settings.save()
        box = QMessageBox(self)
        box.setWindowTitle(tr("Language"))
        box.setText(tr("PyDeck will switch language the next time it opens."))
        box.setInformativeText(tr("Your scripts keep running across the restart."))
        restart = box.addButton(tr("Restart now"), QMessageBox.AcceptRole)
        box.addButton(tr("Later"), QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is restart:
            self._restart()

    def _restart(self) -> None:
        """Quit and open again. The new instance adopts the scripts left running."""
        if getattr(sys, "frozen", False):
            program, args = sys.executable, sys.argv[1:]
        else:
            program, args = sys.executable, [str(Path(sys.argv[0]).resolve()), *sys.argv[1:]]
        self._quitting = True
        self.supervisor.save_state()
        self._save_geometry()
        self.tray.hide()
        QProcess.startDetached(program, args)
        QApplication.quit()

    def request_quit(self) -> None:
        running = self.supervisor.running_ids()
        if running and self.settings.confirm_quit_with_running:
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
            clicked = box.clickedButton()
            if clicked is stop:
                self.supervisor.stop_all()
                self.supervisor.wait_for_all_stopped()
            elif clicked is not leave:
                return

        self._quitting = True
        self.supervisor.save_state()
        self._save_geometry()
        self.tray.hide()
        QApplication.quit()
