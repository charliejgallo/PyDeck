"""Everything that differs between macOS and Windows, in one place.

The rest of the code should never ask which OS it is running on: if a new
difference shows up, it goes here.
"""
from __future__ import annotations

import glob
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
from pathlib import Path

import psutil

IS_WINDOWS = sys.platform.startswith("win")
IS_MACOS = sys.platform == "darwin"

VENV_BIN = "Scripts" if IS_WINDOWS else "bin"
VENV_PYTHON = "python.exe" if IS_WINDOWS else "python"


# ------------------------------------------------------------------------ paths

def support_dir(app_name: str) -> Path:
    """The app's data folder, following each system's convention."""
    if IS_WINDOWS:
        base = os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming"
        return Path(base) / app_name
    return Path.home() / "Library" / "Application Support" / app_name


def interpreter_candidates() -> list[str]:
    """Sensible default Pythons, most preferred first."""
    found: list[str] = []
    if IS_WINDOWS:
        local = os.environ.get("LOCALAPPDATA", "")
        patterns = [
            os.path.join(local, "Programs", "Python", "Python3*", "python.exe"),
            r"C:\Python3*\python.exe",
            r"C:\Program Files\Python3*\python.exe",
        ]
        installed = sorted((p for pattern in patterns for p in glob.glob(pattern)), reverse=True)
        options = [shutil.which("python"), shutil.which("python3"), *installed, shutil.which("py")]
    else:
        versioned = [f"/opt/homebrew/bin/python3.{minor}" for minor in range(14, 8, -1)]
        options = [
            "/opt/homebrew/bin/python3",
            *versioned,
            "/usr/local/bin/python3",
            shutil.which("python3"),
            "/usr/bin/python3",
        ]
    for path in options:
        if path and os.path.isfile(path) and path not in found:
            found.append(path)
    return found


def fallback_interpreter() -> str:
    return "python.exe" if IS_WINDOWS else "/usr/bin/python3"


def venv_python(folder: Path) -> Path:
    """The interpreter inside a venv (`Scripts/` on Windows, `bin/` on Unix)."""
    return folder / VENV_BIN / VENV_PYTHON


def pretty_path(path: str | Path) -> str:
    """The path with the home folder shown as `~`. For display only."""
    text = str(path)
    home = str(Path.home())
    if text == home or text.startswith(home + os.sep):
        return "~" + text[len(home):]
    return text


# -------------------------------------------------------------------- arguments

def split_args(text: str) -> list[str]:
    """Split an argument line into tokens.

    Windows uses shlex's non-POSIX mode because POSIX mode eats backslashes:
    `C:\\Users\\...` would come out as `C:Users...`.
    """
    if not text or not text.strip():
        return []
    try:
        tokens = shlex.split(text, posix=not IS_WINDOWS)
    except ValueError:
        return text.split()
    return [_unquote(token) for token in tokens] if IS_WINDOWS else tokens


def _unquote(token: str) -> str:
    for quote in ('"', "'"):
        if len(token) >= 2 and token.startswith(quote) and token.endswith(quote):
            return token[1:-1]
    return token


def quote_arg(text: str) -> str:
    """Quote a single argument with the system's rules."""
    if IS_WINDOWS:
        return subprocess.list2cmdline([text])
    return shlex.quote(text)


# -------------------------------------------------------------------- processes

def spawn_kwargs() -> dict:
    """How to launch a child so that it outlives PyDeck.

    On Unix it gets a session of its own. On Windows children already outlive
    their parent; what they need is a process group of their own and, above
    all, no console window popping up for every script.
    """
    if IS_WINDOWS:
        # Win32 values, in case the subprocess module does not expose them:
        # without CREATE_NO_WINDOW every script would open a console window.
        flags = (getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
                 | getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000))
        return {"creationflags": flags}
    return {"start_new_session": True}


def terminate_tree(pid: int, force: bool = False) -> None:
    """End a process and all of its children (workers, reloaders, subprocesses).

    On Unix the whole process group is signalled. Windows has no process group
    that works for this without a console, so the tree is walked with psutil.
    There `terminate()` is already a forced kill: Windows has no SIGTERM that a
    script could catch.
    """
    if IS_WINDOWS:
        _terminate_tree_windows(pid, force)
        return
    sig = signal.SIGKILL if force else signal.SIGTERM
    try:
        os.killpg(os.getpgid(pid), sig)
    except (ProcessLookupError, PermissionError):
        try:
            os.kill(pid, sig)
        except OSError:
            pass
    except OSError:
        pass


def _terminate_tree_windows(pid: int, force: bool) -> None:
    try:
        parent = psutil.Process(pid)
    except psutil.Error:
        return
    try:
        targets = [*parent.children(recursive=True), parent]   # children first
    except psutil.Error:
        targets = [parent]
    for process in targets:
        try:
            process.kill() if force else process.terminate()
        except psutil.Error:
            pass


# ------------------------------------------------------------------ integration

def reveal(path: str | Path) -> None:
    """Show the file in Finder / Explorer."""
    target = str(path)
    if IS_WINDOWS:
        subprocess.run(["explorer", f"/select,{target}"], check=False)
    else:
        subprocess.run(["open", "-R", target], check=False)


def open_in_editor(path: str | Path) -> None:
    """Open the file in a text editor — never run it."""
    target = str(path)
    if IS_WINDOWS:
        try:
            os.startfile(target, "edit")       # type: ignore[attr-defined]
        except OSError:
            subprocess.run(["notepad.exe", target], check=False)
    else:
        subprocess.run(["open", "-t", target], check=False)


def system_languages() -> list[str]:
    """The user's preferred languages, most preferred first, where Qt cannot tell.

    On macOS Qt reports the "C" locale unless the process was set up by a
    localized app bundle, so the list is read from the system preferences.
    Elsewhere this returns nothing and Qt's answer is used.
    """
    if not IS_MACOS:
        return []
    try:
        output = subprocess.run(["defaults", "read", "-g", "AppleLanguages"],
                                capture_output=True, text=True, timeout=3).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    # The output is a plist array: ( "en-AR", "es-AR" )
    return re.findall(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]+)*", output)


def mono_families() -> list[str]:
    if IS_WINDOWS:
        return ["Consolas", "Cascadia Mono", "Courier New"]
    return ["Menlo", "Monaco", "Courier New"]
