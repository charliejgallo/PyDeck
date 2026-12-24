"""One PyDeck at a time.

Two of them would overwrite each other's list of running scripts. The second
one asks the first to show its window and leaves.
"""
from __future__ import annotations

import hashlib

from PySide6.QtCore import QLockFile, QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

from . import config


class SingleInstance(QObject):
    show_requested = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        config.ensure_dirs()
        # One per data folder, so an instance with its own PYDECK_HOME can run too.
        self._name = "pydeck-" + hashlib.sha1(str(config.SUPPORT_DIR).encode()).hexdigest()[:16]
        self._lock = QLockFile(str(config.SUPPORT_DIR / "pydeck.lock"))
        self._lock.setStaleLockTime(0)      # held as long as its process lives, however long
        self._server: QLocalServer | None = None

    def acquire(self, wait_ms: int = 0) -> bool:
        """Become the one instance; `wait_ms` gives the previous one time to quit."""
        if not self._lock.tryLock(wait_ms):
            # Only another PyDeck counts: a folder that cannot be written to is
            # a problem of its own, and no reason to refuse to open.
            return self._lock.error() != QLockFile.LockFailedError
        QLocalServer.removeServer(self._name)
        self._server = QLocalServer(self)
        self._server.setSocketOptions(QLocalServer.UserAccessOption)
        self._server.newConnection.connect(self._on_connection)
        self._server.listen(self._name)
        return True

    def _on_connection(self) -> None:
        while (socket := self._server.nextPendingConnection()) is not None:
            socket.disconnected.connect(socket.deleteLater)
            socket.disconnectFromServer()
            self.show_requested.emit()

    def wake_other(self) -> None:
        socket = QLocalSocket()
        socket.connectToServer(self._name)
        if socket.waitForConnected(2000) and socket.state() == QLocalSocket.ConnectedState:
            socket.waitForDisconnected(2000)
