"""Paths, constants and global settings."""
from __future__ import annotations

import json
import os
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import ClassVar

from . import osutil

APP_NAME = "PyDeck"
PROJECT_URL = "https://github.com/charliejgallo/PyDeck"
BUNDLE_ID = "io.github.charliejgallo.pydeck"

# PYDECK_HOME runs an isolated instance (handy for trying things out without
# touching your real list).
SUPPORT_DIR = Path(os.environ.get("PYDECK_HOME") or osutil.support_dir(APP_NAME))
LOG_DIR = SUPPORT_DIR / "logs"
SCRIPTS_FILE = SUPPORT_DIR / "scripts.json"
STATE_FILE = SUPPORT_DIR / "state.json"
SETTINGS_FILE = SUPPORT_DIR / "settings.json"
UPDATES_DIR = SUPPORT_DIR / "updates"

# How often the process state is refreshed (ms).
POLL_INTERVAL_MS = 1000
# How often the log tail is read (ms).
TAIL_INTERVAL_MS = 400
# How much log is loaded when a script is selected (bytes).
LOG_PRELOAD_BYTES = 256 * 1024
# Above this size a log is rotated, also while its script runs.
LOG_ROTATE_BYTES = 8 * 1024 * 1024
# Seconds between asking a script to stop and forcing it.
STOP_GRACE_SECONDS = 6.0


def ensure_dirs() -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)


def old_log(path: Path) -> Path:
    """Where a log goes when it is rotated."""
    return path.with_suffix(".log.1")


def default_interpreter() -> str:
    candidates = osutil.interpreter_candidates()
    return candidates[0] if candidates else osutil.fallback_interpreter()


def write_atomic(path: Path, payload: dict) -> None:
    """Write JSON so that a crash halfway leaves the old file, never half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, indent=2))
        handle.flush()
        os.fsync(handle.fileno())
    tmp.replace(path)


@dataclass
class Settings:
    """App settings, stored in settings.json. "Open at login" is not here: the system keeps it."""

    default_interpreter: str = field(default_factory=default_interpreter)
    language: str = ""                 # "" follows the system
    appearance: str = "system"         # system | light | dark
    show_tray_icon: bool = True
    show_dock_icon: bool = True        # macOS
    login_in_background: bool = True   # opened at login: without the window
    when_quitting: str = "ask"         # ask | leave | stop
    restore_after_reboot: bool = False
    notify_failures: bool = True
    check_updates: bool = True
    last_update_check: float = 0.0
    sync_folder: str = ""              # "" does not share the list
    window_geometry: str = ""
    splitter_state: str = ""

    CHOICES: ClassVar[dict[str, tuple[str, ...]]] = {
        "appearance": ("system", "light", "dark"),
        "when_quitting": ("ask", "leave", "stop"),
    }

    def __post_init__(self) -> None:
        self.load()

    def load(self) -> None:
        try:
            data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return
        # Up to 1.0 this was a yes/no "ask before quitting" with no way to change it.
        if data.get("confirm_quit_with_running") is False:
            data.setdefault("when_quitting", "leave")
        self.update(data, [item.name for item in fields(self)])

    def update(self, data: object, names: Iterable[str]) -> None:
        """Take over the settings in `names` that `data` has in good shape."""
        if not isinstance(data, dict):
            return
        for name in names:
            value, current = data.get(name), getattr(self, name)
            if isinstance(current, float) and isinstance(value, (int, float)) and not isinstance(value, bool):
                value = float(value)
            if type(value) is not type(current) or value not in self.CHOICES.get(name, (value,)):
                continue               # missing or damaged: keep the default
            setattr(self, name, value)
        self.default_interpreter = self.default_interpreter or default_interpreter()
        self.keep_reachable()

    def keep_reachable(self) -> None:
        """With neither icon there would be no way back to a hidden PyDeck."""
        if not self.show_tray_icon:
            self.show_dock_icon = True

    @property
    def reachable_when_hidden(self) -> bool:
        """Can the window be closed and brought back? The Dock icon does it on a Mac."""
        return self.show_tray_icon or osutil.IS_MACOS

    def save(self) -> None:
        write_atomic(SETTINGS_FILE, asdict(self))
