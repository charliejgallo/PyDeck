"""PyDeck's entry point."""
from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication, QMessageBox, QSystemTrayIcon

from . import config, i18n, icons
from .i18n import tr
from .store import ScriptStore
from .supervisor import Supervisor
from .ui.main_window import MainWindow


def main() -> int:
    config.ensure_dirs()

    app = QApplication(sys.argv)
    app.setApplicationName(config.APP_NAME)
    app.setApplicationDisplayName(config.APP_NAME)
    app.setOrganizationDomain(config.BUNDLE_ID)
    app.setWindowIcon(icons.app_icon())
    # Closing the window only hides it: the app lives on in the tray.
    app.setQuitOnLastWindowClosed(False)

    settings = config.Settings()
    i18n.set_language(settings.language or None)
    store = ScriptStore()
    supervisor = Supervisor(app)

    window = MainWindow(store, supervisor, settings)

    adopted = supervisor.adopt_previous(store.scripts)
    for script in store.scripts:
        if script.autostart and script.id not in adopted:
            supervisor.start(script)

    window.show()
    if adopted:
        window.statusBar().showMessage(
            tr("Re-adopted {count} process(es) from the previous session", count=len(adopted)), 6000
        )

    if not QSystemTrayIcon.isSystemTrayAvailable():
        QMessageBox.information(
            window, "PyDeck",
            tr("The system is not showing the tray icon; PyDeck works the same from its window."),
        )

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
