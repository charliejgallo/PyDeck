"""PyDeck's entry point."""
from __future__ import annotations

import argparse
import sys

from PySide6.QtCore import QEvent, QTimer, Signal
from PySide6.QtWidgets import QApplication, QMessageBox, QSystemTrayIcon

from . import config, i18n, icons, osutil, updater
from .i18n import tr
from .single import SingleInstance
from .store import ScriptStore
from .supervisor import Supervisor
from .ui.main_window import MainWindow


class Application(QApplication):
    """Tells when the system asks the app to quit, before Qt starts closing windows."""

    quit_asked = Signal()

    def event(self, event) -> bool:
        if event.type() == QEvent.Quit:
            self.quit_asked.emit()
        return super().event(event)


def parse_options(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="PyDeck")
    parser.add_argument("--background", action="store_true",
                        help="start without the window, if the settings say so (used at login)")
    parser.add_argument("--wait", action="store_true",
                        help="wait for a PyDeck that is quitting (used when it restarts itself)")
    # Whatever else the system may add is Qt's business.
    return parser.parse_known_args(argv)[0]


def main() -> int:
    options = parse_options(sys.argv[1:])
    config.ensure_dirs()

    app = Application(sys.argv)
    app.setApplicationName(config.APP_NAME)
    app.setApplicationDisplayName(config.APP_NAME)
    app.setOrganizationDomain(config.BUNDLE_ID)
    app.setWindowIcon(icons.app_icon())
    # Closing the window only hides it: the app lives on in the tray.
    app.setQuitOnLastWindowClosed(False)

    instance = SingleInstance(app)
    if not instance.acquire(30_000 if options.wait else 0):
        instance.wake_other()
        return 0

    settings = config.Settings()
    i18n.set_language(settings.language or None)
    updated = updater.finish_last_update()
    osutil.refresh_login_item()
    store = ScriptStore()
    supervisor = Supervisor(app)

    window = MainWindow(store, supervisor, settings)
    window.apply_dock_icon()
    app.quit_asked.connect(window.quit_by_system)
    instance.show_requested.connect(window.show_window)

    adopted = supervisor.adopt_previous(store.scripts)
    cut_short = supervisor.interrupted if settings.restore_after_reboot else []
    for script in store.scripts:
        if script.id not in adopted and (script.autostart or script.id in cut_short):
            supervisor.start(script)

    window.sync.start()      # after adopting: what is running is not removed

    if not (options.background and settings.login_in_background):
        window.show()
    if updated:
        window.statusBar().showMessage(tr("PyDeck was updated to {version}", version=updated), 15000)
    elif adopted:
        window.statusBar().showMessage(
            tr("Re-adopted {count} process(es) from the previous session", count=len(adopted)), 6000
        )
    if updated == "":
        QTimer.singleShot(0, lambda: QMessageBox.warning(
            window, tr("Update PyDeck"),
            tr("The update could not be installed, so this is still the previous version. "
               "You can download the new one from GitHub.")))

    if settings.show_tray_icon and not QSystemTrayIcon.isSystemTrayAvailable():
        window.show()
        QMessageBox.information(
            window, "PyDeck",
            tr("The system is not showing the tray icon; PyDeck works the same from its window."),
        )

    # Not at once: at login the network may not be there yet.
    QTimer.singleShot(15_000, window.updater.check_if_due)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
