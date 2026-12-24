"""The script list and how it is saved."""
from __future__ import annotations

import contextlib
import json
import os
import shutil
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field, asdict
from pathlib import Path

from . import config, osutil


def find_venv_python(script_path: str) -> str | None:
    """Look for a venv interpreter next to the script or up to three folders above."""
    start = Path(script_path).resolve().parent
    for folder in [start, *list(start.parents)[:3]]:
        for name in (".venv", "venv", "env", ".env"):
            candidate = osutil.venv_python(folder / name)
            if candidate.is_file() and os.access(candidate, os.X_OK):
                return str(candidate)
    return None


@dataclass
class Script:
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    path: str = ""
    name: str = ""
    interpreter: str = ""
    args: str = ""
    cwd: str = ""
    env: dict[str, str] = field(default_factory=dict)
    autostart: bool = False
    modified: float = 0.0       # last edited, to know which computer has the news (see portable.py)

    @classmethod
    def from_path(cls, path: str, default_interpreter: str) -> "Script":
        resolved = str(Path(path).resolve())
        return cls(
            path=resolved,
            name=Path(resolved).name,
            interpreter=find_venv_python(resolved) or default_interpreter,
            cwd=str(Path(resolved).parent),
            modified=time.time(),
        )

    @property
    def log_path(self) -> Path:
        return config.LOG_DIR / f"{self.id}.log"

    @property
    def log_files(self) -> list[Path]:
        """The log and, if it was rotated, the previous one."""
        return [self.log_path, config.old_log(self.log_path)]

    @property
    def arg_list(self) -> list[str]:
        return osutil.split_args(self.args)

    @property
    def exists(self) -> bool:
        return Path(self.path).is_file()

    def short_dir(self) -> str:
        return osutil.pretty_path(Path(self.path).parent)


def orphan_logs(scripts: list[Script]) -> list[Path]:
    """Logs of scripts that are no longer in the list."""
    known = {script.id for script in scripts}
    return [path for path in config.LOG_DIR.glob("*.log*") if path.name.split(".")[0] not in known]


class ScriptStore:
    """An ordered collection of scripts, saved in scripts.json."""

    def __init__(self) -> None:
        self.scripts: list[Script] = []
        # Portable path -> when it was taken out of the list, so that another
        # computer's copy of the list does not bring it back.
        self.removed: dict[str, float] = {}
        self.saved: Callable[[], None] = lambda: None
        self.load()

    def load(self) -> None:
        path, backup = config.SCRIPTS_FILE, config.SCRIPTS_FILE.with_suffix(".json.bak")
        try:
            self.scripts = self._read(path)
        except FileNotFoundError:
            self.scripts = []
        except (OSError, ValueError, TypeError, AttributeError):
            # Damaged. Starting empty would overwrite the whole list on the next
            # save, so it is put aside and the previous version is used.
            with contextlib.suppress(OSError):
                path.replace(path.with_suffix(".json.damaged"))
            try:
                self.scripts = self._read(backup)
                config.write_atomic(path, self._payload())
            except (OSError, ValueError, TypeError, AttributeError):
                self.scripts = []

    def _read(self, path: Path) -> list[Script]:
        data = json.loads(path.read_text(encoding="utf-8"))
        self.removed = {str(key): float(when) for key, when in data.get("removed", {}).items()}
        return [Script(**{k: v for k, v in item.items() if k in Script.__dataclass_fields__})
                for item in data["scripts"]]

    def _payload(self) -> dict:
        return {"scripts": [asdict(s) for s in self.scripts], "removed": self.removed}

    def save(self) -> None:
        with contextlib.suppress(OSError):
            shutil.copy2(config.SCRIPTS_FILE, config.SCRIPTS_FILE.with_suffix(".json.bak"))
        config.write_atomic(config.SCRIPTS_FILE, self._payload())
        self.saved()

    def _note_removal(self, script: Script) -> None:
        from .portable import to_portable       # it needs this module to load
        self.removed[to_portable(script.path)] = time.time()

    def get(self, script_id: str) -> Script | None:
        return next((s for s in self.scripts if s.id == script_id), None)

    def has_path(self, path: str) -> bool:
        resolved = str(Path(path).resolve())
        return any(s.path == resolved for s in self.scripts)

    def add(self, script: Script) -> Script:
        self.scripts.append(script)
        self.save()
        return script

    def replace(self, script: Script) -> None:
        """Swap in an edited copy of a script, keeping its place in the list."""
        index = next(i for i, s in enumerate(self.scripts) if s.id == script.id)
        if self.scripts[index].path != script.path:
            self._note_removal(self.scripts[index])
        script.modified = time.time()
        self.scripts[index] = script
        self.save()

    def remove(self, script_id: str) -> None:
        if (script := self.get(script_id)) is not None:
            self._note_removal(script)
            self.scripts.remove(script)
            self.save()

    def move(self, script_id: str, delta: int) -> None:
        index = next((i for i, s in enumerate(self.scripts) if s.id == script_id), None)
        if index is None:
            return
        target = max(0, min(len(self.scripts) - 1, index + delta))
        if target != index:
            self.scripts.insert(target, self.scripts.pop(index))
            self.save()
