"""Paths, constants and global settings."""
from __future__ import annotations

import json
import os
from pathlib import Path

from . import osutil

APP_NAME = "PyDeck"
BUNDLE_ID = "io.github.charliejgallo.pydeck"

# PYDECK_HOME runs an isolated instance (handy for trying things out without
# touching your real list).
SUPPORT_DIR = Path(os.environ.get("PYDECK_HOME") or osutil.support_dir(APP_NAME))
LOG_DIR = SUPPORT_DIR / "logs"
SCRIPTS_FILE = SUPPORT_DIR / "scripts.json"
STATE_FILE = SUPPORT_DIR / "state.json"
SETTINGS_FILE = SUPPORT_DIR / "settings.json"

# How often the process state is refreshed (ms).
POLL_INTERVAL_MS = 1000
# How often the log tail is read (ms).
TAIL_INTERVAL_MS = 400
# How much log is loaded when a script is selected (bytes).
LOG_PRELOAD_BYTES = 256 * 1024
# Above this size the log is rotated when the script starts.
LOG_ROTATE_BYTES = 8 * 1024 * 1024
# Seconds between asking a script to stop and forcing it.
STOP_GRACE_SECONDS = 6.0


def ensure_dirs() -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)


def default_interpreter() -> str:
    candidates = osutil.interpreter_candidates()
    return candidates[0] if candidates else osutil.fallback_interpreter()


class Settings:
    """App settings, stored in settings.json."""

    def __init__(self) -> None:
        self.default_interpreter: str = default_interpreter()
        self.confirm_quit_with_running: bool = True
        self.language: str = ""          # "" follows the system
        self.window_geometry: str = ""
        self.splitter_state: str = ""
        self.load()

    def load(self) -> None:
        try:
            data = json.loads(SETTINGS_FILE.read_text())
        except (OSError, ValueError):
            return
        self.default_interpreter = data.get("default_interpreter") or default_interpreter()
        self.confirm_quit_with_running = bool(data.get("confirm_quit_with_running", True))
        self.language = data.get("language", "")
        self.window_geometry = data.get("window_geometry", "")
        self.splitter_state = data.get("splitter_state", "")

    def save(self) -> None:
        ensure_dirs()
        payload = {
            "default_interpreter": self.default_interpreter,
            "confirm_quit_with_running": self.confirm_quit_with_running,
            "language": self.language,
            "window_geometry": self.window_geometry,
            "splitter_state": self.splitter_state,
        }
        tmp = SETTINGS_FILE.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, indent=2))
        tmp.replace(SETTINGS_FILE)
