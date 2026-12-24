"""A form for filling in the arguments a script needs."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFrame, QHBoxLayout,
    QLabel, QLineEdit, QMenu, QPlainTextEdit, QPushButton, QScrollArea, QVBoxLayout,
    QWidget,
)

from .. import osutil
from ..argspec import Argument, HelpSpec, build_args, parse_values
from ..i18n import tr
from ..store import Script
from .widgets import ComboBox


class ArgsDialog(QDialog):
    """One field per argument when --help could be read; free text otherwise."""

    def __init__(self, script: Script, spec: HelpSpec | None,
                 parent: QWidget | None = None, offer_start: bool = False) -> None:
        super().__init__(parent)
        self.script = script
        self.spec = spec
        self.start_requested = False
        self._widgets: dict[str, QWidget] = {}
        self._manual = spec is None

        self.setWindowTitle(tr("Arguments · {name}", name=script.name))
        self.setMinimumWidth(620)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 14)
        layout.setSpacing(10)
        layout.addWidget(self._header())

        self.manual_edit = QLineEdit(script.args)
        self.manual_edit.setPlaceholderText("--port 8000 input.json output.json")
        self.manual_edit.setFont(_mono())
        self.manual_edit.textChanged.connect(self._update_preview)

        if spec is not None:
            self.form_area = self._build_form(spec)
            layout.addWidget(self.form_area, 1)
            layout.addWidget(self.manual_edit)
            self.manual_edit.setVisible(False)
        else:
            layout.addWidget(self.manual_edit)

        self.preview = QLabel("")
        self.preview.setObjectName("CardPath")
        self.preview.setFont(_mono())
        self.preview.setWordWrap(True)
        self.preview.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(self.preview)

        self.missing = QLabel("")
        self.missing.setObjectName("CardStatus")
        layout.addWidget(self.missing)

        layout.addLayout(self._buttons(offer_start))
        self._load_values()
        self._update_preview()

    # ------------------------------------------------------------------ layout

    def _header(self) -> QWidget:
        if self.spec is not None:
            title = tr("Fill in the arguments the script asks for")
            subtitle = tr("Read from its --help. The ones marked * are required.")
        else:
            title = tr("Script arguments")
            subtitle = tr("Could not read an argparse --help, so this one is by hand: "
                          "type them as you would in a terminal.")
        box = QWidget()
        column = QVBoxLayout(box)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(2)
        head = QLabel(title)
        head.setObjectName("LogTitle")
        note = QLabel(subtitle)
        note.setObjectName("CardPath")
        note.setWordWrap(True)
        column.addWidget(head)
        column.addWidget(note)
        return box

    def _build_form(self, spec: HelpSpec) -> QScrollArea:
        container = QWidget()
        column = QVBoxLayout(container)
        column.setContentsMargins(0, 4, 8, 4)
        column.setSpacing(12)
        for argument in spec.arguments:
            column.addWidget(self._row(argument))
        column.addStretch(1)

        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setWidget(container)
        area.setFrameShape(QFrame.NoFrame)
        area.setMinimumHeight(min(320, 78 * max(1, len(spec.arguments))))
        return area

    def _row(self, argument: Argument) -> QWidget:
        label = QLabel(f"{argument.name}{' *' if argument.required else ''}")
        label.setObjectName("CardName")

        row = QWidget()
        column = QVBoxLayout(row)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(3)
        column.addWidget(label)

        if argument.help:
            hint = QLabel(argument.help)
            hint.setObjectName("CardPath")
            hint.setWordWrap(True)
            column.addWidget(hint)

        if argument.choices:
            combo = ComboBox()
            # There is always a placeholder: a required argument should not end up
            # with the first choice picked without the user ever looking at it.
            # Real choices carry their value as item data; the placeholder carries "".
            combo.addItem(tr("— choose one —") if argument.required else tr("— not used —"), "")
            for choice in argument.choices:
                combo.addItem(choice, choice)
            combo.currentIndexChanged.connect(self._update_preview)
            self._widgets[argument.name] = combo
            column.addWidget(combo)
        elif not argument.takes_value:
            check = QCheckBox(tr("turn this option on"))
            check.toggled.connect(self._update_preview)
            self._widgets[argument.name] = check
            column.addWidget(check)
        else:
            field = QLineEdit()
            field.setPlaceholderText(
                tr("one or more values, separated by spaces") if argument.many
                else (argument.metavar or argument.name)
            )
            field.textChanged.connect(self._update_preview)
            self._widgets[argument.name] = field

            browse = QPushButton(tr("Browse…"))
            browse.setObjectName("Ghost")
            menu = QMenu(browse)
            menu.addAction(tr("Choose a file…"), lambda a=argument: self._pick(a, "open"))
            menu.addAction(tr("Save as…"), lambda a=argument: self._pick(a, "save"))
            menu.addAction(tr("Choose a folder…"), lambda a=argument: self._pick(a, "dir"))
            browse.setMenu(menu)

            line = QHBoxLayout()
            line.setContentsMargins(0, 0, 0, 0)
            line.setSpacing(6)
            line.addWidget(field, 1)
            line.addWidget(browse)
            column.addLayout(line)
        return row

    def _buttons(self, offer_start: bool) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(8)

        if self.spec is not None:
            self.toggle_button = QPushButton(tr("Type it in"))
            self.toggle_button.setObjectName("Ghost")
            self.toggle_button.clicked.connect(self._toggle_manual)
            row.addWidget(self.toggle_button)

            help_button = QPushButton(tr("Show --help"))
            help_button.setObjectName("Ghost")
            help_button.clicked.connect(self._show_help)
            row.addWidget(help_button)
        row.addStretch(1)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText(tr("Save"))
        buttons.button(QDialogButtonBox.Cancel).setText(tr("Cancel"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        row.addWidget(buttons)

        if offer_start:
            self.start_button = QPushButton(tr("Save and start"))
            self.start_button.setObjectName("Primary")
            self.start_button.clicked.connect(self._accept_and_start)
            row.addWidget(self.start_button)
        else:
            self.start_button = None
        return row

    # ----------------------------------------------------------------- actions

    def _pick(self, argument: Argument, mode: str) -> None:
        start_dir = self.script.cwd or str(Path(self.script.path).parent)
        field = self._widgets[argument.name]
        current = field.text().strip()
        if current:
            start_dir = str(Path(current).expanduser().parent)

        if mode == "save":
            path, _ = QFileDialog.getSaveFileName(self, tr("File for {name}", name=argument.name), start_dir)
        elif mode == "dir":
            path = QFileDialog.getExistingDirectory(self, tr("Folder for {name}", name=argument.name), start_dir)
        else:
            path, _ = QFileDialog.getOpenFileName(self, tr("File for {name}", name=argument.name), start_dir)
        if path:
            field.setText(path)

    def _toggle_manual(self) -> None:
        self._manual = not self._manual
        if self._manual:
            self.manual_edit.setText(self._args_from_form())
        else:
            self._load_values(self.manual_edit.text())
        self.form_area.setVisible(not self._manual)
        self.manual_edit.setVisible(self._manual)
        self.toggle_button.setText(tr("Back to the form") if self._manual else tr("Type it in"))
        self._update_preview()

    def _show_help(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle(f"--help · {self.script.name}")
        dialog.resize(720, 520)
        view = QPlainTextEdit(self.spec.raw_help if self.spec else "")
        view.setReadOnly(True)
        view.setFont(_mono())
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.addWidget(view)
        dialog.exec()

    def _accept_and_start(self) -> None:
        self.start_requested = True
        self.accept()

    # -------------------------------------------------------------------- data

    def _load_values(self, args: str | None = None) -> None:
        if self.spec is None:
            return
        values = parse_values(args if args is not None else self.script.args, self.spec)
        for argument in self.spec.arguments:
            widget = self._widgets.get(argument.name)
            value = values.get(argument.name)
            if isinstance(widget, QComboBox):
                index = widget.findData(str(value)) if value else 0
                widget.setCurrentIndex(max(0, index))
            elif isinstance(widget, QCheckBox):
                widget.setChecked(bool(value))
            elif isinstance(widget, QLineEdit):
                widget.setText("" if value in (None, True) else str(value))

    def _args_from_form(self) -> str:
        values: dict[str, str | bool] = {}
        for argument in self.spec.arguments:
            widget = self._widgets.get(argument.name)
            if isinstance(widget, QComboBox):
                values[argument.name] = widget.currentData() or ""
            elif isinstance(widget, QCheckBox):
                values[argument.name] = widget.isChecked()
            elif isinstance(widget, QLineEdit):
                values[argument.name] = widget.text().strip()
        return build_args(values, self.spec)

    def args(self) -> str:
        if self._manual or self.spec is None:
            return self.manual_edit.text().strip()
        return self._args_from_form()

    def missing_required(self) -> list[str]:
        """Required arguments whose field is still empty (form mode only)."""
        if self.spec is None or self._manual:
            return []
        missing = []
        for argument in self.spec.arguments:
            widget = self._widgets.get(argument.name)
            if isinstance(widget, QComboBox):
                filled = bool(widget.currentData())
            elif isinstance(widget, QLineEdit):
                filled = bool(widget.text().strip())
            else:
                filled = True
            if argument.required and not filled:
                missing.append(argument.name)
        return missing

    def _update_preview(self) -> None:
        self.preview.setText(f"{Path(self.script.path).name}  {self.args()}".rstrip())
        missing = self.missing_required()
        self.missing.setText(tr("Still missing: {names}", names=", ".join(missing)) if missing else "")
        if self.start_button is not None:
            self.start_button.setEnabled(not missing)


def _mono() -> QFont:
    font = QFont()
    font.setFamilies(osutil.mono_families())
    font.setPointSize(11)
    font.setStyleHint(QFont.Monospace)
    return font
