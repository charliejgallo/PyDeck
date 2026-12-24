"""Everything that differs between macOS and Windows, in one place.

The rest of the code should never ask which OS it is running on: if a new
difference shows up, it goes here.
"""
from __future__ import annotations

import contextlib
import ctypes
import ctypes.util
import glob
import json
import os
import plistlib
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


def extra_path_dirs() -> list[str]:
    """Folders a terminal has on PATH and an app opened from the Finder does not.

    macOS starts apps with just /usr/bin:/bin:/usr/sbin:/sbin, so a script that
    calls ffmpeg or node from Homebrew works in a terminal and not under PyDeck.
    """
    if IS_WINDOWS:
        return []
    return [folder for folder in (
        "/opt/homebrew/bin", "/opt/homebrew/sbin", "/usr/local/bin", str(Path.home() / ".local" / "bin"),
    ) if os.path.isdir(folder)]


def dropbox_dir() -> Path | None:
    """The user's Dropbox folder, from the note Dropbox leaves for other programs."""
    places = ([Path(os.environ[name]) / "Dropbox" for name in ("APPDATA", "LOCALAPPDATA") if name in os.environ]
              if IS_WINDOWS else [Path.home() / ".dropbox"])
    for place in places:
        try:
            accounts = json.loads((place / "info.json").read_text(encoding="utf-8"))
            for kind in ("personal", "business"):
                if kind in accounts:
                    return Path(accounts[kind]["path"])
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return None


def parent_of(path: str) -> str:
    """Where a file dialog should open for a field that holds `path`."""
    return str(Path(path.strip()).expanduser().parent) if path.strip() else str(Path.home())


def app_location() -> Path | None:
    """What an update replaces: PyDeck.app, or the folder with PyDeck.exe.

    None when running from source.
    """
    if not getattr(sys, "frozen", False):
        return None
    executable = Path(sys.executable).resolve()
    return executable.parent if IS_WINDOWS else executable.parents[2]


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


# Variables PyInstaller puts into the frozen app that would break its children
# (they would load the bundle's libraries and certificates instead of their own).
FROZEN_VARS = (
    "DYLD_LIBRARY_PATH", "DYLD_FRAMEWORK_PATH", "LD_LIBRARY_PATH",
    "PYTHONHOME", "PYTHONPATH", "SSL_CERT_FILE", "QT_PLUGIN_PATH",
    "QML2_IMPORT_PATH", "QT_QPA_PLATFORM_PLUGIN_PATH",
)


def clean_frozen_env() -> dict[str, str]:
    """This process's environment without what PyInstaller added to it."""
    env = os.environ.copy()
    if getattr(sys, "frozen", False):
        # PyInstaller's notes to its own workers (_PYI_…): another frozen app
        # started from here would take itself for one of them.
        for var in [name for name in env if name.startswith("_PYI_") or name == "_MEIPASS2"]:
            env.pop(var)
        for var in FROZEN_VARS:
            original = env.pop(f"{var}_ORIG", None)
            env.pop(var, None)
            if original:
                env[var] = original
    return env


@contextlib.contextmanager
def clean_dll_search():
    """Keep the frozen app's DLL folder out of the children started inside.

    PyInstaller calls SetDllDirectory on Windows and children inherit it: a
    script's own Python could load PyDeck's DLLs instead of its own.
    """
    if not (IS_WINDOWS and getattr(sys, "frozen", False)):
        yield
        return
    kernel32 = ctypes.windll.kernel32      # type: ignore[attr-defined]
    kernel32.SetDllDirectoryW(None)
    try:
        yield
    finally:
        kernel32.SetDllDirectoryW(getattr(sys, "_MEIPASS", None))


def open_log(path: Path):
    """Open a log so that whoever writes to it always writes at the end.

    That is what lets a log be emptied while its script runs. On Unix, append
    mode does it. On Windows append mode is only a promise of the C runtime
    that the child does not inherit: after emptying the file it would carry on
    at its old position and fill the gap with zeros. A handle that may only
    append has no such position.
    """
    if not IS_WINDOWS:
        return open(path, "ab", buffering=0)
    import _winapi
    import msvcrt
    append_only = 0x0004 | 0x0080 | 0x00100000   # APPEND_DATA | READ_ATTRIBUTES | SYNCHRONIZE
    share_all, open_always = 0x1 | 0x2 | 0x4, 4
    handle = _winapi.CreateFile(str(path), append_only, share_all, 0, open_always, 0x80, 0)
    return open(msvcrt.open_osfhandle(handle, os.O_APPEND | os.O_WRONLY), "wb", buffering=0)


def group_alive(pid: int) -> bool:
    """Is anything left of the process group that `pid` started?

    A script can end while a child of its ignores the signal. Windows has no
    such group; there the children are killed first.
    """
    if IS_WINDOWS:
        return False
    try:
        os.killpg(pid, 0)
    except OSError:          # gone, or only zombies left (EPERM on macOS)
        return False
    return True


def terminate_tree(pid: int, force: bool = False) -> None:
    """End a process and all of its children (workers, reloaders, subprocesses).

    On Unix the whole process group is signalled; its id is the script's own
    pid (see spawn_kwargs), even once the script itself is gone. Windows has no process group
    that works for this without a console, so the tree is walked with psutil.
    There `terminate()` is already a forced kill: Windows has no SIGTERM that a
    script could catch.
    """
    if IS_WINDOWS:
        _terminate_tree_windows(pid, force)
        return
    sig = signal.SIGKILL if force else signal.SIGTERM
    try:
        os.killpg(pid, sig)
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


def set_dock_icon(visible: bool) -> None:
    """Show or hide the app in the Dock (macOS). Without it there is no menu bar either."""
    if not IS_MACOS:
        return
    objc = ctypes.cdll.LoadLibrary(ctypes.util.find_library("objc"))
    objc.objc_getClass.restype = ctypes.c_void_p
    objc.sel_registerName.restype = ctypes.c_void_p
    send = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(("objc_msgSend", objc))
    set_policy = ctypes.CFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_long)(
        ("objc_msgSend", objc))
    app = send(objc.objc_getClass(b"NSApplication"), objc.sel_registerName(b"sharedApplication"))
    # NSApplicationActivationPolicyRegular / ...Accessory
    set_policy(app, objc.sel_registerName(b"setActivationPolicy:"), 0 if visible else 1)


# ---------------------------------------------------------------- open at login

LOGIN_LABEL = "io.github.charliejgallo.pydeck.login"
LOGIN_AGENTS = Path.home() / "Library" / "LaunchAgents"
LOGIN_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
LOGIN_RUN_NAME = "PyDeck"


def _login_command() -> list[str]:
    """How the system should start PyDeck at login: without bringing it to the front."""
    app = app_location()
    if app is None:
        return [sys.executable, str(Path(sys.argv[0]).resolve()), "--background"]
    if IS_WINDOWS:
        return [sys.executable, "--background"]
    return ["/usr/bin/open", "-g", "-a", str(app), "--args", "--background"]


def _login_plist() -> dict:
    return {
        "Label": LOGIN_LABEL,
        "ProgramArguments": _login_command(),
        "RunAtLoad": True,
        # So that System Settings lists it under PyDeck's name, not as "open".
        "AssociatedBundleIdentifiers": ["io.github.charliejgallo.pydeck"],
    }


def opens_at_login() -> bool:
    if IS_WINDOWS:
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, LOGIN_RUN_KEY) as key:
                winreg.QueryValueEx(key, LOGIN_RUN_NAME)
            return True
        except OSError:
            return False
    return (LOGIN_AGENTS / f"{LOGIN_LABEL}.plist").is_file()


def set_open_at_login(enabled: bool) -> None:
    """Add PyDeck to what the user's session starts, or take it out. Raises OSError."""
    if IS_WINDOWS:
        import winreg
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, LOGIN_RUN_KEY) as key:
            if enabled:
                command = subprocess.list2cmdline(_login_command())
                winreg.SetValueEx(key, LOGIN_RUN_NAME, 0, winreg.REG_SZ, command)
            else:
                with contextlib.suppress(FileNotFoundError):
                    winreg.DeleteValue(key, LOGIN_RUN_NAME)
        return
    plist = LOGIN_AGENTS / f"{LOGIN_LABEL}.plist"
    if enabled:
        LOGIN_AGENTS.mkdir(parents=True, exist_ok=True)
        plist.write_bytes(plistlib.dumps(_login_plist()))
    else:
        plist.unlink(missing_ok=True)


def refresh_login_item() -> None:
    """Point an existing login item at this copy of the app, in case it was moved."""
    if app_location() is not None and opens_at_login():
        with contextlib.suppress(OSError):
            set_open_at_login(True)


# --------------------------------------------------------------- opening it again

def relaunch(*args: str) -> None:
    """Start another copy of PyDeck, on its own feet, before this one quits."""
    app = app_location()
    if app is not None and IS_MACOS:
        home = os.environ.get("PYDECK_HOME")
        extra = ["--env", f"PYDECK_HOME={home}"] if home else []
        command = ["/usr/bin/open", "-n", *extra, "-a", str(app), "--args", *args]
    elif app is not None:
        command = [sys.executable, *args]
    else:
        command = [sys.executable, str(Path(sys.argv[0]).resolve()), *args]
    with clean_dll_search():
        subprocess.Popen(command, env=clean_frozen_env(), close_fds=True, stdin=subprocess.DEVNULL,
                         **spawn_kwargs())


def mono_families() -> list[str]:
    if IS_WINDOWS:
        return ["Consolas", "Cascadia Mono", "Courier New"]
    return ["Menlo", "Monaco", "Courier New"]
