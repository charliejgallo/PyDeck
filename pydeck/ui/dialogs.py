"""The dialog that configures one script."""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from PySide6.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout,
    QLabel, QLineEdit, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget,
)

from ..i18n import tr
from ..store import Script, find_venv_python


def _row(field: QWidget, handler) -> QWidget:
    container = QWidget()
    layout = QHBoxLayout(container)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(6)
    layout.addWidget(field, 1)
    button = QPushButton(tr("Choose…"))
    button.setObjectName("Ghost")
    button.clicked.connect(handler)
    layout.addWidget(button)
    return container


class ScriptDialog(QDialog):
    def __init__(self, script: Script, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.script = script
        self.setWindowTitle(tr("Configure · {name}", name=script.name))
        self.setMinimumWidth(560)

        self.name_edit = QLineEdit(script.name)
        self.path_edit = QLineEdit(script.path)
        self.interpreter_edit = QLineEdit(script.interpreter)
        self.args_edit = QLineEdit(script.args)
        self.args_edit.setPlaceholderText("--port 8000 --debug")
        self.cwd_edit = QLineEdit(script.cwd)
        self.env_edit = QPlainTextEdit("\n".join(f"{k}={v}" for k, v in script.env.items()))
        self.env_edit.setPlaceholderText("API_KEY=abc123\nDEBUG=1")
        self.env_edit.setFixedHeight(80)
        self.autostart_check = QCheckBox(tr("Start automatically when PyDeck opens"))
        self.autostart_check.setChecked(script.autostart)

        hint = QLabel(tr("The interpreter is picked up automatically when there is a venv next to the script."))
        hint.setObjectName("CardPath")
        hint.setWordWrap(True)

        form = QFormLayout()
        form.setSpacing(8)
        form.addRow(tr("Name"), self.name_edit)
        form.addRow(tr("Script"), _row(self.path_edit, self._pick_script))
        form.addRow(tr("Interpreter"), _row(self.interpreter_edit, self._pick_interpreter))
        form.addRow("", self._detect_row())
        form.addRow(tr("Arguments"), self.args_edit)
        form.addRow(tr("Working folder"), _row(self.cwd_edit, self._pick_cwd))
        form.addRow(tr("Environment variables"), self.env_edit)
        form.addRow("", self.autostart_check)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText(tr("Save"))
        buttons.button(QDialogButtonBox.Cancel).setText(tr("Cancel"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 14)
        layout.addLayout(form)
        layout.addWidget(hint)
        layout.addSpacing(6)
        layout.addWidget(buttons)

    def _detect_row(self) -> QWidget:
        container = QWidget()
        layout = QHBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        button = QPushButton(tr("Detect the project's venv"))
        button.setObjectName("Ghost")
        button.clicked.connect(self._detect_venv)
        layout.addWidget(button)
        layout.addStretch(1)
        return container

    def _pick_script(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, tr("Choose the script"), str(Path(self.path_edit.text()).parent), "Python (*.py)"
        )
        if path:
            self.path_edit.setText(path)
            if not self.cwd_edit.text():
                self.cwd_edit.setText(str(Path(path).parent))

    def _pick_interpreter(self) -> None:
        current = self.interpreter_edit.text().strip()
        start_dir = str(Path(current).parent) if current else str(Path.home())
        path, _ = QFileDialog.getOpenFileName(self, tr("Choose the Python interpreter"), start_dir)
        if path:
            self.interpreter_edit.setText(path)

    def _pick_cwd(self) -> None:
        path = QFileDialog.getExistingDirectory(self, tr("Working folder"), self.cwd_edit.text())
        if path:
            self.cwd_edit.setText(path)

    def _detect_venv(self) -> None:
        found = find_venv_python(self.path_edit.text())
        self.interpreter_edit.setText(found or self.interpreter_edit.text())
        self.interpreter_edit.setToolTip("" if found else tr("No venv found near the script"))

    def result_script(self) -> Script:
        env: dict[str, str] = {}
        for line in self.env_edit.toPlainText().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                env[key.strip()] = value.strip()
        return replace(
            self.script,
            name=self.name_edit.text().strip() or Path(self.path_edit.text()).name,
            path=self.path_edit.text().strip(),
            interpreter=self.interpreter_edit.text().strip(),
            args=self.args_edit.text().strip(),
            cwd=self.cwd_edit.text().strip(),
            env=env,
            autostart=self.autostart_check.isChecked(),
        )
