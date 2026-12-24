"""Taking the script list elsewhere: backups, and one list shared by several computers.

Paths are written relative to the Dropbox folder or the home folder, so that
`/Users/ana/Dropbox/bot/bot.py` on a Mac is `C:\\Users\\ana\\Dropbox\\bot\\bot.py` on
her Windows PC.

What is shared is what a script *is*: its path, name, arguments and working
folder. How it runs on one computer stays there: its Python, its environment
variables (which may hold passwords) and whether it starts by itself — a bot
that started on two computers at once would answer everything twice.

Each entry carries the time it was last edited, and the newest wins, script by
script. Removals carry a time too, or a script removed on one computer would
come back from another.
"""
from __future__ import annotations

import json
import platform
import time
from collections.abc import Callable
from dataclasses import asdict, replace
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal

from . import __version__, config, osutil
from .i18n import tr
from .store import Script, ScriptStore, find_venv_python

DROPBOX = "{dropbox}"
SYNC_FILE = "PyDeck scripts.json"
SYNC_EVERY_MS = 10_000
FORGET_REMOVALS_AFTER = 365 * 24 * 3600
# Settings that mean the same on any computer.
PORTABLE_SETTINGS = (
    "language", "appearance", "show_tray_icon", "show_dock_icon", "login_in_background",
    "when_quitting", "restore_after_reboot", "notify_failures", "check_updates",
)


# ------------------------------------------------------------------------ paths

def to_portable(path: str) -> str:
    """The path as it is written down: relative to Dropbox or home, with forward slashes."""
    if not path:
        return ""
    for mark, root in ((DROPBOX, osutil.dropbox_dir()), ("~", Path.home())):
        if root is None:
            continue
        try:
            return "/".join((mark, *Path(path).relative_to(root).parts))
        except ValueError:
            continue
    return Path(path).as_posix()


def from_portable(text: str) -> str:
    """The path on this computer."""
    if not text:
        return ""
    mark, _, rest = text.partition("/")
    if mark == DROPBOX:
        return str((osutil.dropbox_dir() or Path.home() / "Dropbox") / rest)
    if mark == "~":
        return str(Path.home() / rest)
    return str(Path(text))


def _interpreter(wanted: str, script_path: str, default: str) -> str:
    """The Python to use here: the one asked for if it exists, else what a new script would get."""
    return wanted if wanted and Path(wanted).is_file() else find_venv_python(script_path) or default


# ---------------------------------------------------------------------- backups

def make_backup(store: ScriptStore, settings: config.Settings, with_env: bool = True) -> dict:
    scripts = []
    for script in store.scripts:
        entry = asdict(script)
        for name in ("path", "cwd", "interpreter"):
            entry[name] = to_portable(entry[name])
        if not with_env:
            entry["env"] = {}
        scripts.append(entry)
    return {
        "pydeck_backup": 1,
        "version": __version__,
        "created": time.time(),
        "computer": platform.node(),
        "scripts": scripts,
        "settings": {name: getattr(settings, name) for name in PORTABLE_SETTINGS},
    }


def read_backup(path: Path) -> dict:
    """Read a backup file. Raises ValueError, in words for the user, if it is not one."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        data = None
    if not isinstance(data, dict) or data.get("pydeck_backup") != 1 or not isinstance(data.get("scripts"), list):
        raise ValueError(tr("This file is not a PyDeck backup."))
    data["scripts"] = [_script_from(entry) for entry in data["scripts"]]
    return data


def _script_from(entry: object) -> Script:
    text = ("name", "path", "cwd", "interpreter", "args")
    if not isinstance(entry, dict) or not entry.get("path") \
            or not all(isinstance(entry.get(name, ""), str) for name in text) \
            or not isinstance(entry.get("env", {}), dict):
        raise ValueError(tr("This file is not a PyDeck backup."))
    path = from_portable(entry["path"])
    return Script(
        path=path,
        name=entry.get("name") or Path(path).name,
        args=entry.get("args", ""),
        cwd=from_portable(entry.get("cwd", "")),
        interpreter=from_portable(entry.get("interpreter", "")),
        env={str(k): str(v) for k, v in entry.get("env", {}).items()},
        autostart=entry.get("autostart") is True,
    )


def before_restore() -> Path:
    return config.SUPPORT_DIR / "before-restore.json"


def restore(backup: dict, store: ScriptStore, settings: config.Settings, *, replace_all: bool,
            with_settings: bool, is_running: Callable[[str], bool]) -> None:
    """Bring a backup back. The list as it was before is kept in before-restore.json."""
    config.write_atomic(before_restore(), make_backup(store, settings))
    now = time.time()
    current = {script.path: script for script in store.scripts}
    restored = []
    for script in backup["scripts"]:
        known = current.pop(script.path, None)
        script = replace(
            script, modified=now,
            interpreter=_interpreter(script.interpreter, script.path, settings.default_interpreter))
        # Keeping its id keeps its log, and hold of it if it is running.
        restored.append(replace(script, id=known.id) if known else script)
    if replace_all:
        # One that is running stays, or there would be no way to stop it.
        gone = [script for script in current.values() if not is_running(script.id)]
        store.removed.update({to_portable(script.path): now for script in gone})
        store.scripts = restored + [s for s in current.values() if is_running(s.id)]
    else:
        by_id = {script.id: script for script in restored}
        store.scripts = [by_id.pop(script.id, script) for script in store.scripts] + list(by_id.values())
    for script in restored:
        store.removed.pop(to_portable(script.path), None)
    store.save()
    if with_settings:
        settings.update(backup.get("settings"), PORTABLE_SETTINGS)
        settings.save()


# ------------------------------------------------------------------ one shared list

def _shared_entry(script: Script) -> dict:
    return {"name": script.name, "args": script.args, "cwd": to_portable(script.cwd), "modified": script.modified}


def read_shared(path: Path) -> dict:
    """Read the shared list. Raises ValueError if it is not one: half synced, or someone else's."""
    data = json.loads(path.read_text(encoding="utf-8"))
    number = (int, float)
    if (not isinstance(data, dict) or data.get("pydeck_sync") != 1
            or not isinstance(data.get("scripts"), dict) or not isinstance(data.get("removed"), dict)
            or not all(isinstance(e, dict) and isinstance(e.get("modified"), number)
                       and all(isinstance(e.get(name), str) for name in ("name", "args", "cwd"))
                       for e in data["scripts"].values())
            or not all(isinstance(when, number) for when in data["removed"].values())):
        raise ValueError("not a PyDeck list")
    return data


def merge(store: ScriptStore, shared: dict, default_interpreter: str, is_running: Callable[[str], bool]) -> bool:
    """Bring `store` and `shared` to the same list, both in place. True if `store` changed."""
    local: dict[str, Script] = {}
    for script in store.scripts:
        local.setdefault(to_portable(script.path), script)      # listed twice: the first one speaks
    scripts, removed = shared["scripts"], shared["removed"]
    changed = False
    for key in [*local, *(key for key in scripts if key not in local), *store.removed, *removed]:
        mine, theirs = local.get(key), scripts.get(key)
        edited = max(mine.modified if mine else -1, theirs["modified"] if theirs else -1)
        gone = max(store.removed.get(key, -1), removed.get(key, -1))
        if gone >= 0 and gone >= edited:
            scripts.pop(key, None)
            removed[key] = store.removed[key] = gone
            # A running one goes when it stops, or there would be no way to stop it.
            if mine and not is_running(mine.id):
                store.scripts.remove(mine)
                del local[key]
                changed = True
            continue
        store.removed.pop(key, None)
        removed.pop(key, None)
        if theirs and (mine is None or theirs["modified"] > mine.modified):
            path = from_portable(key)
            news = {"name": theirs["name"], "args": theirs["args"], "cwd": from_portable(theirs["cwd"]),
                    "modified": theirs["modified"]}
            if mine:
                local[key] = replace(mine, **news)
                store.scripts[store.scripts.index(mine)] = local[key]
            else:
                local[key] = Script(path=path, interpreter=_interpreter("", path, default_interpreter), **news)
                store.scripts.append(local[key])
            changed = True
        elif mine and (theirs is None or mine.modified > theirs["modified"]):
            scripts[key] = _shared_entry(mine)
    old = time.time() - FORGET_REMOVALS_AFTER
    for removals in (store.removed, removed):
        for key in [key for key, when in removals.items() if when < old]:
            del removals[key]
    return changed


class ListSync(QObject):
    """Keeps the list the same as the one in a folder that Dropbox, or the like, carries around."""

    changed = Signal()        # the list here is different now
    status_changed = Signal()

    def __init__(self, store: ScriptStore, settings: config.Settings, is_running: Callable[[str], bool],
                 parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.store = store
        self.settings = settings
        self.error = ""
        self.last: float = 0.0
        self.is_running = is_running
        self._seen: tuple = ()       # the file as we last left or read it
        self._busy = False
        store.saved = self._on_saved
        self._soon = QTimer(self)
        self._soon.setSingleShot(True)
        self._soon.setInterval(500)
        self._soon.timeout.connect(self.sync)
        self._timer = QTimer(self)
        self._timer.setInterval(SYNC_EVERY_MS)
        self._timer.timeout.connect(self._look)

    @property
    def path(self) -> Path | None:
        return Path(self.settings.sync_folder) / SYNC_FILE if self.settings.sync_folder else None

    def start(self) -> None:
        if self.path is not None:
            self._timer.start()
            self.sync()

    def use_folder(self, folder: str) -> None:
        """Share the list through `folder` from now on; "" stops sharing and leaves both lists as they are."""
        self.settings.sync_folder = folder
        self.settings.save()
        self._timer.stop()
        self.error, self.last = "", 0.0
        if folder:
            # Joining must not remove anything: a script that is here now counts
            # as wanted, whatever another computer removed in the past.
            try:
                removed = read_shared(self.path)["removed"]
            except (OSError, ValueError):
                removed = {}
            now = time.time()
            self.store.scripts = [replace(s, modified=now) if to_portable(s.path) in removed else s
                                  for s in self.store.scripts]
            self.start()
        self.status_changed.emit()

    def _on_saved(self) -> None:
        if self.path is not None and not self._busy:
            self._soon.start()

    def _signature(self) -> tuple:
        try:
            stat = self.path.stat()
            return stat.st_mtime_ns, stat.st_size
        except OSError:
            return ()

    def _look(self) -> None:
        if self._signature() != self._seen or self.error:
            self.sync()

    def sync(self) -> None:
        if self.path is None:
            return
        error = self._sync()
        if not error:
            self.last = time.time()
        if error != self.error or not error:
            self.error = error
            self.status_changed.emit()

    def _sync(self) -> str:
        if not self.path.parent.is_dir():
            return tr("The folder is not there right now.")
        try:
            shared = read_shared(self.path)
        except FileNotFoundError:
            shared = {"pydeck_sync": 1, "scripts": {}, "removed": {}}
        except (OSError, ValueError):
            # Never written over: it may be a file that is still arriving.
            return tr("The shared list cannot be read.")
        before = json.dumps(shared, sort_keys=True)
        removals = dict(self.store.removed)
        changed = merge(self.store, shared, self.settings.default_interpreter, self.is_running)
        try:
            if json.dumps(shared, sort_keys=True) != before or not self.path.exists():
                config.write_atomic(self.path, shared)
            if changed or removals != self.store.removed:
                self._busy = True
                self.store.save()
        except OSError as exc:
            return str(exc)
        finally:
            self._busy = False
        self._seen = self._signature()
        if changed:
            self.changed.emit()
        return ""


def suggested_folder() -> str:
    """Where to start looking for a folder to share through."""
    return str(osutil.dropbox_dir() or Path.home())


def default_backup_name() -> str:
    return f"PyDeck backup {time.strftime('%Y-%m-%d')}.json"

