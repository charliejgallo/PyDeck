"""The log pane: follows the selected script's output file as it grows."""
from __future__ import annotations

import codecs
import re

from PySide6.QtCore import QTimer
from PySide6.QtGui import QFont, QTextCursor
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget

from .. import config, osutil
from ..i18n import tr
from ..store import Script
from .widgets import ElidedLabel

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[a-zA-Z]|\x1b\][^\x07]*\x07|[\x00-\x08\x0b\x0c\x0e-\x1f]")
# The start of an escape sequence, or half a \r\n, at the very end of a read.
UNFINISHED_RE = re.compile(r"(?:\x1b(?:\[[0-9;?]{0,32}|\][^\x07]{0,256})?|\r)\Z")
MAX_BLOCKS = 6000


class LogPane(QWidget):
    """Tails the log on a timer, reading only the bytes added since the last offset."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.script: Script | None = None
        self._offset = 0
        self._placeholder = False   # the view shows "no output yet", not the log
        self._reset_decoder()

        self.title = QLabel("")
        self.title.setObjectName("LogTitle")
        self.meta = ElidedLabel("")
        self.meta.setObjectName("LogMeta")

        self.autoscroll = QCheckBox(tr("Auto-scroll"))
        self.autoscroll.setChecked(True)

        self.clear_button = QPushButton(tr("Clear"))
        self.clear_button.setObjectName("Ghost")
        self.clear_button.clicked.connect(self.clear_log)
        self.reveal_button = QPushButton(tr("Show file"))
        self.reveal_button.setObjectName("Ghost")
        self.reveal_button.clicked.connect(self.reveal_log)

        header_text = QVBoxLayout()
        header_text.setSpacing(0)
        header_text.addWidget(self.title)
        header_text.addWidget(self.meta)

        header = QWidget()
        header.setObjectName("LogHeader")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(14, 8, 10, 8)
        header_layout.setSpacing(8)
        header_layout.addLayout(header_text, 1)
        header_layout.addWidget(self.autoscroll)
        header_layout.addWidget(self.clear_button)
        header_layout.addWidget(self.reveal_button)

        self.view = QPlainTextEdit()
        self.view.setObjectName("LogView")
        self.view.setReadOnly(True)
        self.view.setMaximumBlockCount(MAX_BLOCKS)
        self.view.setLineWrapMode(QPlainTextEdit.NoWrap)
        font = QFont()
        # Menlo / Consolas first: "SF Mono" is not registered as a family on every
        # macOS, and asking for it makes Qt print a warning at startup.
        font.setFamilies(osutil.mono_families())
        font.setPointSize(11)
        font.setStyleHint(QFont.Monospace)
        self.view.setFont(font)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(header)
        layout.addWidget(self.view, 1)

        self._timer = QTimer(self)
        self._timer.setInterval(config.TAIL_INTERVAL_MS)
        self._timer.timeout.connect(self.tail)
        self._timer.start()

        self.set_script(None)

    # --------------------------------------------------------------------- API

    def set_script(self, script: Script | None) -> None:
        self.script = script
        self.view.clear()
        self._offset = 0
        self._placeholder = False
        enabled = script is not None
        for button in (self.clear_button, self.reveal_button):
            button.setEnabled(enabled)

        if script is None:
            self.title.setText(tr("No script selected"))
            self.meta.setText(tr("Pick a script from the list to see its output"))
            return

        self.title.setText(script.name)
        self.meta.setText(osutil.pretty_path(script.log_path))
        self._load_tail()

    def _load_tail(self) -> None:
        if self.script is None:
            return
        path = self.script.log_path
        try:
            size = path.stat().st_size
        except OSError:
            self.view.setPlainText(tr("(no output yet — start the script)"))
            self._placeholder = True
            self._offset = 0
            return
        start = max(0, size - config.LOG_PRELOAD_BYTES)
        try:
            with open(path, "rb") as handle:
                handle.seek(start)
                chunk = handle.read()
        except OSError:
            return
        self._reset_decoder()
        text = self._decode(chunk)
        if start > 0:
            # The first line is probably cut in half: drop it and say so.
            text = tr("… (log trimmed)") + "\n" + text.split("\n", 1)[-1]
        self._offset = start + len(chunk)     # the script may have written meanwhile
        self._placeholder = False
        self.view.setPlainText(text)
        self._scroll_to_end()

    def tail(self) -> None:
        if self.script is None or not self.isVisible():
            return
        path = self.script.log_path
        try:
            size = path.stat().st_size
        except OSError:
            return
        if size < self._offset:          # the log was rotated or cleared
            self.view.clear()
            self._offset = 0
            self._reset_decoder()
        if size == self._offset:
            return
        if size - self._offset > config.LOG_PRELOAD_BYTES:
            # A flood, or a long time hidden: only the end can be read anyway.
            self._load_tail()
            return
        try:
            with open(path, "rb") as handle:
                handle.seek(self._offset)
                chunk = handle.read()
        except OSError:
            return
        self._offset += len(chunk)
        if self._placeholder:
            # The first output replaces the "no output yet" note instead of following it.
            self.view.clear()
            self._placeholder = False

        scrollbar = self.view.verticalScrollBar()
        at_bottom = scrollbar.value() >= scrollbar.maximum() - 4
        cursor = self.view.textCursor()
        cursor.movePosition(QTextCursor.End)
        cursor.insertText(self._decode(chunk))
        if self.autoscroll.isChecked() or at_bottom:
            self._scroll_to_end()

    def clear_log(self) -> None:
        if self.script is None:
            return
        try:
            open(self.script.log_path, "wb").close()
        except OSError:
            pass
        self.view.clear()
        self._offset = 0
        self._placeholder = False

    def reveal_log(self) -> None:
        if self.script is None:
            return
        path = self.script.log_path
        if not path.is_file():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
        osutil.reveal(path)

    # ----------------------------------------------------------------- helpers

    def _reset_decoder(self) -> None:
        self._decoder = codecs.getincrementaldecoder("utf-8")("replace")
        self._pending = ""

    def _decode(self, chunk: bytes) -> str:
        """Bytes to clean text. What a read cuts in half — a character, a colour
        code — is kept for the next one."""
        text = self._pending + self._decoder.decode(chunk)
        cut = UNFINISHED_RE.search(text)
        self._pending = cut.group(0) if cut else ""
        if cut:
            text = text[:cut.start()]
        # Progress bars' \r become line breaks; QPlainTextEdit shows them as garbage.
        return ANSI_RE.sub("", text).replace("\r\n", "\n").replace("\r", "\n")

    def _scroll_to_end(self) -> None:
        scrollbar = self.view.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())
