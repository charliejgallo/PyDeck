"""Updates from the project's GitHub releases.

Checking asks GitHub for the latest release and nothing else is sent. Nothing
is installed without a click. An update is downloaded, compared with the
SHA-256 that GitHub publishes for the file, unpacked and checked; then a small
script of the system's own shell waits for PyDeck to quit, swaps the app and
opens it again. The app is never touched while it runs, the previous version is
kept in updates/previous, and the user's scripts don't notice: they outlive
PyDeck and the new version adopts them.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import plistlib
import re
import shutil
import subprocess
import threading
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from . import __version__, config, osutil
from .i18n import tr

FEED = "https://api.github.com/repos/charliejgallo/PyDeck/releases/latest"
DOWNLOADS = f"{config.PROJECT_URL}/releases/download/"
ASSET = "PyDeck-windows.zip" if osutil.IS_WINDOWS else "PyDeck-macOS.zip"
CHECK_EVERY = 24 * 3600
TIMEOUT_MS = 20_000

MAC_INSTALLER = """\
#!/bin/sh
# Waits for PyDeck to quit, puts the new version in its place and opens it.
# If anything fails the old one goes back.
pid="$1"; app="$2"; new="$3"; previous="$4"; home="$5"
tries=0
while kill -0 "$pid" 2>/dev/null; do
    tries=$((tries + 1)); [ "$tries" -gt 300 ] && { echo "PyDeck did not quit"; exit 1; }
    sleep 0.2
done
rm -rf "$previous"
if mv "$app" "$previous"; then
    mv "$new" "$app" || { echo "could not install"; rm -rf "$app"; mv "$previous" "$app"; }
else
    echo "could not move the old version"
fi
if [ -n "$home" ]; then
    /usr/bin/open -n --env "PYDECK_HOME=$home" -a "$app" --args --wait
else
    /usr/bin/open -n -a "$app" --args --wait
fi
"""

WINDOWS_INSTALLER = """\
# Waits for PyDeck to quit, puts the new version in its place and opens it.
# If anything fails the old one goes back. Only PyDeck's own files are moved:
# the folder it was unzipped into may hold other things.
param([int]$ProcessId, [string]$App, [string]$New, [string]$Previous)
$ErrorActionPreference = 'Stop'
$parts = 'PyDeck.exe', '_internal'
try { Wait-Process -Id $ProcessId -Timeout 60 } catch [Microsoft.PowerShell.Commands.ProcessCommandException] { }
if (Test-Path -LiteralPath $Previous) { Remove-Item -LiteralPath $Previous -Recurse -Force }
New-Item -ItemType Directory -Path $Previous | Out-Null
function Move-Part($From, $To) {
    # An antivirus may still be reading the file: insist for a while.
    for ($try = 1; ; $try++) {
        try { Move-Item -LiteralPath $From -Destination $To; return }
        catch { if ($try -ge 20) { throw }; Start-Sleep -Milliseconds 500 }
    }
}
try {
    foreach ($part in $parts) { Move-Part (Join-Path $App $part) (Join-Path $Previous $part) }
    foreach ($part in $parts) { Move-Part (Join-Path $New $part) (Join-Path $App $part) }
} catch {
    Write-Output "could not install: $_"
    foreach ($part in $parts) {
        $old = Join-Path $Previous $part
        if (Test-Path -LiteralPath $old) {
            $current = Join-Path $App $part
            if (Test-Path -LiteralPath $current) { Remove-Item -LiteralPath $current -Recurse -Force }
            Move-Item -LiteralPath $old -Destination $current
        }
    }
}
Start-Process -FilePath (Join-Path $App 'PyDeck.exe') -ArgumentList '--wait'
"""


@dataclass
class Release:
    version: str
    notes: str
    page: str
    url: str = ""        # of the file for this system; "" if there is none to install
    sha256: str = ""
    size: int = 0


def parse_version(text: str) -> tuple[int, ...]:
    """ "v1.10.0" → (1, 10, 0). Empty for anything that is not a plain version."""
    match = re.fullmatch(r"v?(\d+(?:\.\d+)*)", text.strip())
    return tuple(int(part) for part in match.group(1).split(".")) if match else ()


def parse_release(data: dict, downloads: str = DOWNLOADS) -> Release:
    """Read GitHub's answer. Raises ValueError if it is not a release."""
    tag = data.get("tag_name") if isinstance(data, dict) else None
    if not isinstance(tag, str) or not parse_version(tag):
        raise ValueError("not a release")
    release = Release(version=tag.lstrip("v"), notes=data.get("body") or "",
                      page=f"{config.PROJECT_URL}/releases/tag/{tag}")
    for asset in data.get("assets") or []:
        url, digest = asset.get("browser_download_url") or "", asset.get("digest") or ""
        # Only a file of this project, and only with something to check it against.
        if asset.get("name") == ASSET and url.startswith(downloads) and re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
            release.url, release.sha256, release.size = url, digest[len("sha256:"):], asset.get("size") or 0
    return release


def is_newer(version: str, than: str = __version__) -> bool:
    return parse_version(version) > parse_version(than)


def install_problem() -> str:
    """Why this copy of PyDeck cannot replace itself; "" if it can."""
    app = osutil.app_location()
    if app is None:
        return tr("PyDeck is running from source: update it with git.")
    if "/AppTranslocation/" in str(app):
        return tr("Move PyDeck to the Applications folder first: macOS is running it from a temporary copy.")
    if not os.access(app if osutil.IS_WINDOWS else app.parent, os.W_OK):
        return tr("PyDeck cannot write to the folder it is in.")
    return ""


def unpack(archive: Path, target: Path) -> Path:
    """Unpack a download and return what to install. Raises if it is not a sound PyDeck."""
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)
    if osutil.IS_WINDOWS:
        with zipfile.ZipFile(archive) as bundle:
            bundle.extractall(target)
        if not (target / "PyDeck.exe").is_file() or not (target / "_internal").is_dir():
            raise ValueError("the download has no PyDeck in it")
        return target
    # ditto and not zipfile: an app is full of symlinks and permissions.
    subprocess.run(["/usr/bin/ditto", "-x", "-k", str(archive), str(target)], check=True, capture_output=True)
    app = target / "PyDeck.app"
    info = plistlib.loads((app / "Contents" / "Info.plist").read_bytes())
    if info.get("CFBundleIdentifier") != config.BUNDLE_ID:
        raise ValueError("the download is not PyDeck")
    subprocess.run(["/usr/bin/codesign", "--verify", "--deep", "--strict", str(app)], check=True, capture_output=True)
    return app


def installer_command(pid: int, app: Path, new: Path) -> list[str]:
    """Write the installer next to the download and return how to run it."""
    previous = config.UPDATES_DIR / "previous"
    if osutil.IS_WINDOWS:
        script = config.UPDATES_DIR / "install.ps1"
        script.write_text(WINDOWS_INSTALLER, encoding="utf-8-sig")
        return ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script),
                "-ProcessId", str(pid), "-App", str(app), "-New", str(new), "-Previous", str(previous)]
    script = config.UPDATES_DIR / "install.sh"
    script.write_text(MAC_INSTALLER, encoding="utf-8")
    previous.mkdir(parents=True, exist_ok=True)
    return ["/bin/sh", str(script), str(pid), str(app), str(new), str(previous / "PyDeck.app"),
            os.environ.get("PYDECK_HOME", "")]


def finish_last_update() -> str | None:
    """Called at startup: the version just installed, "" if that failed, None if none was."""
    note = config.UPDATES_DIR / "installing.json"
    try:
        wanted = json.loads(note.read_text(encoding="utf-8"))["version"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    note.unlink(missing_ok=True)
    shutil.rmtree(config.UPDATES_DIR / "new", ignore_errors=True)
    (config.UPDATES_DIR / ASSET).unlink(missing_ok=True)
    return __version__ if wanted == __version__ else ""


class Updater(QObject):
    checked = Signal()              # a check ended well; `release` is the news, or None
    failed = Signal(str)            # a check or a download did not
    progress = Signal(int)          # percent downloaded
    ready = Signal()                # unpacked and checked: call install() and quit
    _unpacked = Signal(str, str)    # from the worker thread: new app, error

    def __init__(self, settings: config.Settings, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.settings = settings
        self.release: Release | None = None
        self.busy = False
        self._new: Path | None = None
        self._reply: QNetworkReply | None = None
        # Only for trying an update out against a server of your own.
        self._feed = os.environ.get("PYDECK_UPDATE_FEED") or FEED
        self._downloads = self._feed.rsplit("/", 1)[0] + "/" if self._feed != FEED else DOWNLOADS
        self._network = QNetworkAccessManager(self)
        self._unpacked.connect(self._on_unpacked)
        # PyDeck stays open for weeks, so "once a day" cannot mean "at startup".
        self._timer = QTimer(self)
        self._timer.setInterval(3600 * 1000)
        self._timer.timeout.connect(self.check_if_due)
        self._timer.start()

    # ------------------------------------------------------------------ check

    def check_if_due(self) -> None:
        since = time.time() - self.settings.last_update_check
        if self.settings.check_updates and not 0 <= since < CHECK_EVERY:
            self.check()

    def check(self) -> None:
        if self.busy:
            return
        self.busy = True
        self._reply = self._network.get(self._request(self._feed, TIMEOUT_MS))
        self._reply.finished.connect(self._on_checked)

    def _take_reply(self) -> QNetworkReply:
        """The request that just ended. Qt deletes it once this event is over."""
        reply, self._reply = self._reply, None
        reply.deleteLater()
        return reply

    @staticmethod
    def _request(url: str, timeout_ms: int) -> QNetworkRequest:
        request = QNetworkRequest(QUrl(url))
        request.setRawHeader(b"User-Agent", f"PyDeck/{__version__}".encode())
        request.setTransferTimeout(timeout_ms)     # without any data arriving
        return request

    def _on_checked(self) -> None:
        reply = self._take_reply()
        self.busy = False
        if reply.error() != QNetworkReply.NoError:
            self.failed.emit(reply.errorString())
            return
        try:
            release = parse_release(json.loads(bytes(reply.readAll())), self._downloads)
        except (ValueError, AttributeError, TypeError):
            self.failed.emit(tr("GitHub gave an answer PyDeck does not understand."))
            return
        self.settings.last_update_check = time.time()
        self.settings.save()
        self.release = release if is_newer(release.version) else None
        self.checked.emit()

    # --------------------------------------------------------------- download

    def download(self) -> None:
        if self.busy or self.release is None or not self.release.url:
            return
        self._new = None
        self._target = config.UPDATES_DIR / ASSET
        self._digest = hashlib.sha256()
        self._write_error = ""
        try:
            config.UPDATES_DIR.mkdir(parents=True, exist_ok=True)
            self._file = open(self._target, "wb")
        except OSError as exc:
            self._fail(str(exc))
            return
        self.busy = True
        # Slots and not closures: a closure that holds the reply outlives it,
        # and Python then crashes on an object Qt has already deleted.
        self._reply = self._network.get(self._request(self.release.url, TIMEOUT_MS))
        self._reply.readyRead.connect(self._store)
        self._reply.downloadProgress.connect(self._on_progress)
        self._reply.finished.connect(self._on_downloaded)

    def _store(self) -> None:
        if self._reply is None:
            return
        chunk = bytes(self._reply.readAll())
        self._digest.update(chunk)
        try:
            self._file.write(chunk)
        except OSError as exc:       # disk full
            self._write_error = str(exc)
            self._reply.abort()

    def _on_progress(self, done: int, total: int) -> None:
        total = total if total > 0 else self.release.size
        self.progress.emit(min(100, done * 100 // total) if total else 0)

    def _on_downloaded(self) -> None:
        if self._reply.error() == QNetworkReply.NoError:
            self._store()
        reply = self._take_reply()
        with contextlib.suppress(OSError):
            self._file.close()
        if reply.error() != QNetworkReply.NoError:
            self._target.unlink(missing_ok=True)
            cancelled = reply.error() == QNetworkReply.OperationCanceledError
            self._fail(self._write_error or ("" if cancelled else reply.errorString()))
        elif self._digest.hexdigest() != self.release.sha256:
            self._target.unlink(missing_ok=True)
            self._fail(tr("The download is damaged: it does not match what GitHub published."))
        else:
            threading.Thread(target=self._unpack, args=(self._target,), daemon=True).start()

    def cancel(self) -> None:
        if self._reply is not None:
            self._reply.abort()

    def _fail(self, message: str) -> None:
        self.busy = False
        self.failed.emit(message)

    def _unpack(self, archive: Path) -> None:
        """In a thread: unpacking 100 MB would freeze the window."""
        try:
            self._unpacked.emit(str(unpack(archive, config.UPDATES_DIR / "new")), "")
        except (OSError, ValueError, subprocess.SubprocessError, zipfile.BadZipFile) as exc:
            self._unpacked.emit("", str(exc))

    def _on_unpacked(self, new: str, error: str) -> None:
        if error:
            self._fail(error)
            return
        self.busy = False
        self._new = Path(new)
        self.ready.emit()

    # ---------------------------------------------------------------- install

    def install(self) -> None:
        """Start the installer, which waits for this process to end. Quit right after."""
        app = osutil.app_location()
        if self._new is None or app is None or self.release is None:
            raise OSError("nothing to install")
        config.write_atomic(config.UPDATES_DIR / "installing.json", {"version": self.release.version})
        with open(config.UPDATES_DIR / "install.log", "wb") as log, osutil.clean_dll_search():
            subprocess.Popen(
                installer_command(os.getpid(), app, self._new),
                stdin=subprocess.DEVNULL, stdout=log, stderr=log, close_fds=True,
                cwd=str(config.UPDATES_DIR), env=osutil.clean_frozen_env(), **osutil.spawn_kwargs(),
            )
