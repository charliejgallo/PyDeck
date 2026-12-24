"""Updating: GitHub's answer, a real download, and the script that swaps the app."""
from __future__ import annotations

import hashlib
import json
import plistlib
import subprocess
import sys
import threading
import time
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from PySide6.QtCore import QCoreApplication

from pydeck import __version__, config, osutil, updater
from pydeck.portable import ListSync
from pydeck.single import SingleInstance
from pydeck.ui.about import AboutDialog
from pydeck.ui.settings_dialog import SettingsDialog
from pydeck.ui.theme import DARK
from pydeck.ui.update_dialog import UpdateDialog
from pydeck.store import ScriptStore


def spin(condition, timeout: float = 20.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        QCoreApplication.processEvents()
        if condition():
            return True
        time.sleep(0.01)
    return False


def answer(tag="v9.0.0", url=None, digest="sha256:" + "a" * 64, name=updater.ASSET) -> dict:
    return {"tag_name": tag, "body": "- news", "assets": [
        {"name": name, "browser_download_url": url or f"{updater.DOWNLOADS}{tag}/{name}", "digest": digest, "size": 3}]}


def test_versions_compare_as_numbers():
    assert updater.is_newer("1.10.0", "1.9.9") and updater.is_newer("v2", "1.9")
    assert not updater.is_newer("1.0.0", "1.0.0") and not updater.is_newer("0.9", "1.0")
    assert updater.parse_version("v1.2.0-beta") == () and not updater.is_newer("nightly", "1.0")


def test_only_a_checkable_file_of_this_project_is_installed():
    assert updater.parse_release(answer()).url
    assert not updater.parse_release(answer(url="https://example.com/PyDeck-macOS.zip")).url
    assert not updater.parse_release(answer(digest="")).url
    assert not updater.parse_release(answer(name="other.zip")).url
    for junk in ({}, [], {"tag_name": None}, {"tag_name": "latest"}, {"message": "rate limit"}):
        with pytest.raises(ValueError):
            updater.parse_release(junk)


@pytest.fixture
def github(monkeypatch):
    """A tiny GitHub: `files` maps a path to what it answers."""
    files: dict[str, bytes] = {}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            body = files.get(self.path)
            self.send_response(200 if body is not None else 404)
            self.send_header("Content-Length", str(len(body or b"")))
            self.end_headers()
            self.wfile.write(body or b"")

        def log_message(self, *_args):
            pass

    class Server(ThreadingHTTPServer):
        def server_bind(self):          # HTTPServer's looks its own name up, slowly on CI
            super(ThreadingHTTPServer.__mro__[2], self).server_bind()
            self.server_name, self.server_port = self.server_address[:2]

    server = Server(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    monkeypatch.setenv("PYDECK_UPDATE_FEED", f"{base}/latest")
    yield base, files
    server.shutdown()


def make_app(folder, text: str):
    """Something shaped like PyDeck, for this system."""
    if osutil.IS_WINDOWS:
        (folder / "_internal").mkdir(parents=True)
        (folder / "PyDeck.exe").write_text(text)
        (folder / "_internal" / "lib.dll").write_text(text)
        return folder
    app = folder / "PyDeck.app"
    (app / "Contents" / "MacOS").mkdir(parents=True)
    (app / "Contents" / "Info.plist").write_bytes(plistlib.dumps(
        {"CFBundleIdentifier": config.BUNDLE_ID, "CFBundleExecutable": "PyDeck", "CFBundlePackageType": "APPL"}))
    binary = app / "Contents" / "MacOS" / "PyDeck"
    binary.write_text(f"#!/bin/sh\n# {text}\n")
    binary.chmod(0o755)
    subprocess.run(["codesign", "--force", "--sign", "-", str(app)], check=True, capture_output=True)
    return app


def zipped(app, target) -> bytes:
    if osutil.IS_WINDOWS:
        with zipfile.ZipFile(target, "w") as bundle:
            for path in app.rglob("*"):
                bundle.write(path, path.relative_to(app))
    else:
        subprocess.run(["ditto", "-c", "-k", "--keepParent", str(app), str(target)], check=True)
    return target.read_bytes()


def publish(github, body: bytes, digest: str | None = None) -> None:
    base, files = github
    files["/file.zip"] = body
    release = answer(url=f"{base}/file.zip", digest="sha256:" + (digest or hashlib.sha256(body).hexdigest()))
    files["/latest"] = json.dumps(release).encode()


def run_check() -> tuple[updater.Updater, list[str]]:
    checker = updater.Updater(config.Settings())
    done, errors = [], []
    checker.checked.connect(lambda: done.append(1))
    checker.failed.connect(lambda message: (done.append(1), errors.append(message)))
    checker.check()
    assert spin(lambda: done)
    return checker, errors


def test_an_update_is_found_downloaded_and_unpacked(github, tmp_path):
    publish(github, zipped(make_app(tmp_path / "new", "new version"), tmp_path / "x.zip"))
    checker, errors = run_check()
    assert not errors and checker.release.version == "9.0.0"
    assert checker.settings.last_update_check > 0

    ready = []
    checker.ready.connect(lambda: ready.append(1))
    checker.failed.connect(errors.append)
    checker.download()
    assert spin(lambda: ready or errors), "neither ready nor failed"
    assert not errors
    assert checker._new.exists()


def test_a_download_that_does_not_match_is_refused(github, tmp_path):
    publish(github, zipped(make_app(tmp_path / "new", "x"), tmp_path / "x.zip"), digest="b" * 64)
    checker, errors = run_check()
    checker.failed.connect(errors.append)
    checker.download()
    assert spin(lambda: errors)
    assert "does not match" in errors[0]
    assert not (config.UPDATES_DIR / updater.ASSET).exists()


def test_a_zip_without_pydeck_is_refused(github, tmp_path):
    with zipfile.ZipFile(tmp_path / "x.zip", "w") as bundle:
        bundle.writestr("readme.txt", "hello")
    publish(github, (tmp_path / "x.zip").read_bytes())
    checker, errors = run_check()
    checker.failed.connect(errors.append)
    checker.download()
    assert spin(lambda: errors)
    assert not checker.busy


def test_the_same_version_is_no_news_and_no_answer_is_an_error(github):
    _base, files = github
    files["/latest"] = json.dumps(answer(tag=f"v{__version__}")).encode()
    checker, errors = run_check()
    assert checker.release is None and not errors
    del files["/latest"]
    checker, errors = run_check()
    assert errors


def test_it_asks_once_a_day(monkeypatch):
    checker = updater.Updater(config.Settings())
    asked = []
    monkeypatch.setattr(checker, "check", lambda: asked.append(1))
    for hours, times in ((1, 0), (25, 1), (-48, 2)):      # -48: the clock was wrong
        checker.settings.last_update_check = time.time() - hours * 3600
        checker.check_if_due()
        assert len(asked) == times
    checker.settings.last_update_check = 0
    checker.settings.check_updates = False
    checker.check_if_due()
    assert len(asked) == 2


# ---------------------------------------------------------------- the installer

def run_installer(app, new) -> str:
    """Run the real script while a stand-in for PyDeck is still quitting."""
    config.UPDATES_DIR.mkdir(parents=True, exist_ok=True)
    pydeck = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(1.5)"])
    threading.Thread(target=pydeck.wait, daemon=True).start()     # reap it, as launchd would
    command = updater.installer_command(pydeck.pid, app, new)
    script = config.UPDATES_DIR / ("install.ps1" if osutil.IS_WINDOWS else "install.sh")
    # Everything but opening the result, which is not a program here.
    text = script.read_text(encoding="utf-8-sig")
    text = text.replace("Start-Process", "Write-Output").replace("/usr/bin/open", "echo open")
    script.write_text(text, encoding="utf-8-sig" if osutil.IS_WINDOWS else "utf-8")
    result = subprocess.run(command, capture_output=True, text=True, timeout=90)
    assert pydeck.poll() is not None, "it did not wait for PyDeck to quit"
    return result.stdout + result.stderr


def content(app) -> str:
    return (app / "PyDeck.exe" if osutil.IS_WINDOWS else app / "Contents" / "MacOS" / "PyDeck").read_text()


def test_the_installer_swaps_the_app_and_keeps_the_old_one(tmp_path):
    app = make_app(tmp_path / "my ñ apps", "old version")
    (app.parent / "untouched.txt").write_text("mine")
    new = make_app(tmp_path / "new", "new version")
    output = run_installer(app, new)
    assert "new version" in content(app), output
    previous = config.UPDATES_DIR / "previous"
    assert "old version" in content(previous if osutil.IS_WINDOWS else previous / "PyDeck.app")
    assert (app.parent / "untouched.txt").read_text() == "mine"


def test_the_installer_puts_the_old_one_back_if_it_fails(tmp_path):
    app = make_app(tmp_path / "apps", "old version")
    output = run_installer(app, tmp_path / "there is nothing here")
    assert "old version" in content(app), output
    assert "could not install" in output


def test_startup_tells_a_finished_update_from_a_failed_one():
    note = config.UPDATES_DIR / "installing.json"
    assert updater.finish_last_update() is None
    config.write_atomic(note, {"version": __version__})
    assert updater.finish_last_update() == __version__
    config.write_atomic(note, {"version": "9.9.9"})
    assert updater.finish_last_update() == ""
    assert updater.finish_last_update() is None


# ---------------------------------------------------------- login, one instance

def test_open_at_login_can_be_turned_on_and_off(monkeypatch, tmp_path):
    monkeypatch.setattr(osutil, "LOGIN_AGENTS", tmp_path / "LaunchAgents")
    monkeypatch.setattr(osutil, "LOGIN_RUN_NAME", "PyDeck-test")     # the real registry, another name
    assert not osutil.opens_at_login()
    osutil.set_open_at_login(True)
    assert osutil.opens_at_login()
    if osutil.IS_MACOS:
        plist = tmp_path / "LaunchAgents" / f"{osutil.LOGIN_LABEL}.plist"
        assert subprocess.run(["plutil", "-lint", str(plist)], capture_output=True).returncode == 0
        assert plistlib.loads(plist.read_bytes())["ProgramArguments"][-1] == "--background"
    osutil.set_open_at_login(False)
    osutil.set_open_at_login(False)      # twice is fine
    assert not osutil.opens_at_login()


def test_a_second_pydeck_wakes_the_first(monkeypatch):
    first, second = SingleInstance(), SingleInstance()
    woken = []
    first.show_requested.connect(lambda: woken.append(1))
    assert first.acquire()
    assert not second.acquire()
    second.wake_other()
    assert spin(lambda: woken)
    first._lock.unlock()
    assert second.acquire(1000)
    second._lock.unlock()


# --------------------------------------------------------------------- windows

def test_the_new_dialogs_build(github, tmp_path, monkeypatch):
    monkeypatch.setattr(osutil, "LOGIN_AGENTS", tmp_path)
    settings, store = config.Settings(), ScriptStore()
    publish(github, b"x")
    checker, _errors = run_check()
    dialog = SettingsDialog(settings, store, checker, ListSync(store, settings, lambda _id: False))
    changes = []
    dialog.changed.connect(lambda: changes.append(1))
    dialog.tray.setChecked(False)
    assert changes and not settings.show_tray_icon
    assert not dialog.dock.isEnabled() and not dialog.notify.isEnabled()
    assert "9.0.0" in dialog.update_status.text()
    AboutDialog(DARK)
    update = UpdateDialog(checker, DARK)
    assert not update.install.isEnabled()        # running from source
    assert "source" in update.status.text()
