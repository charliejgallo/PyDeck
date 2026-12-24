"""Things that went wrong, or could, after months of leaving PyDeck open."""
from __future__ import annotations

import json
import os
import sys
import time

import psutil
import pytest

from pydeck import config, osutil
from pydeck.store import Script, ScriptStore, orphan_logs
from pydeck.supervisor import RunInfo, Supervisor, build_child_env
from pydeck.ui.log_pane import LogPane
from pydeck.ui.main_window import MainWindow

from test_supervisor import alive, log_text, wait_until

FOREVER = "import time\nwhile True:\n    time.sleep(0.2)\n"


@pytest.fixture
def clean_list():
    for path in config.SUPPORT_DIR.glob("scripts.json*"):
        path.unlink()
    yield
    for path in config.SUPPORT_DIR.glob("scripts.json*"):
        path.unlink()


# ------------------------------------------------------------- the script list

@pytest.mark.parametrize("damage", ["", "{", '{"scripts": [{"id"', "[]", '{"scripts": 3}'])
def test_a_damaged_list_comes_back_from_the_backup(write_script, clean_list, damage):
    store = ScriptStore()
    names = ["one.py", "two.py", "three.py"]
    for name in names:
        store.add(write_script(name, "print(1)\n"))
    config.SCRIPTS_FILE.write_text(damage)

    again = ScriptStore()
    # The backup is the save before the last one.
    assert [s.name for s in again.scripts] == names[:2]
    again.add(write_script("four.py", "print(1)\n"))
    assert [s.name for s in ScriptStore().scripts] == ["one.py", "two.py", "four.py"]
    assert config.SCRIPTS_FILE.with_suffix(".json.damaged").read_text() == damage


def test_no_list_yet_is_not_a_damaged_list(clean_list):
    assert ScriptStore().scripts == []
    assert not config.SCRIPTS_FILE.with_suffix(".json.damaged").exists()


def test_logs_of_removed_scripts_are_found_and_go_with_the_script(write_script, clean_list):
    script = write_script("gone.py", "print(1)\n")
    config.ensure_dirs()
    for path in script.log_files:
        path.write_text("x")
    assert not set(script.log_files) & set(orphan_logs([script]))
    assert set(script.log_files) <= set(orphan_logs([]))

    store = ScriptStore()
    store.add(script)
    window = MainWindow(store, Supervisor(), config.Settings())
    window.remove_script(script.id)
    assert not any(path.exists() for path in script.log_files)


# -------------------------------------------------------------------- processes

@pytest.mark.skipif(osutil.IS_WINDOWS, reason="Windows has no signal to ignore")
def test_stop_also_ends_a_child_that_ignores_the_signal(write_script, monkeypatch):
    # The parent dies at once on SIGTERM; the child has to be forced after it.
    monkeypatch.setattr(config, "STOP_GRACE_SECONDS", 1.0)
    child = write_script("deaf.py", "import signal\nsignal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
                                    "print('deaf', flush=True)\n" + FOREVER)
    parent = write_script("parent.py", f"import subprocess, sys\n"
                                       f"subprocess.Popen([sys.executable, {child.path!r}])\n" + FOREVER)
    supervisor = Supervisor()
    assert supervisor.start(parent)
    assert wait_until(supervisor, lambda: "deaf" in log_text(parent))
    pids = [p.pid for p in psutil.Process(supervisor.info(parent.id).pid).children(recursive=True)]

    supervisor.stop(parent.id)
    assert supervisor.wait_for_stopped(parent.id, timeout=10)
    time.sleep(0.2)
    assert not any(alive(pid) for pid in pids)


def test_polling_from_inside_an_exit_signal_is_harmless(write_script):
    # That is what a dialog opened by the first script's failure used to do.
    supervisor = Supervisor()
    scripts = [write_script(f"fail{n}.py", "raise SystemExit(3)\n") for n in range(3)]
    for script in scripts:
        assert supervisor.start(script)
    for script in scripts:
        supervisor._procs[script.id].wait(timeout=20)
    codes = []

    def on_exit(_id, code, _requested):
        codes.append(code)
        supervisor.poll()

    supervisor.script_exited.connect(on_exit)
    supervisor.poll()
    assert codes == [3, 3, 3]


def test_editing_the_path_of_a_running_script_does_not_lose_it(write_script):
    script = write_script("moving.py", FOREVER)
    first = Supervisor()
    assert first.start(script)
    script.path = script.path.replace("moving.py", "moved.py")

    second = Supervisor()
    assert second.adopt_previous([script]) == [script.id]
    second.stop(script.id)
    assert second.wait_for_stopped(script.id, timeout=10)
    first.poll()


def test_only_a_restart_of_the_computer_counts_as_cut_short(write_script):
    down, crashed = write_script("down.py", "pass\n"), write_script("crashed.py", "pass\n")
    config.write_atomic(config.STATE_FILE, {
        down.id: {"pid": 2 ** 30, "create_time": psutil.boot_time() - 100, "started_at": 0},
        crashed.id: {"pid": 2 ** 30, "create_time": psutil.boot_time() + 5, "started_at": 0},
    })
    supervisor = Supervisor()
    assert supervisor.adopt_previous([down, crashed]) == []
    assert supervisor.interrupted == [down.id]


def test_memory_counts_the_children(write_script):
    child = write_script("heavy.py", "data = bytearray(80 * 1024 * 1024)\ndata[::4096] = b'x' * len(data[::4096])\n"
                                     + FOREVER)
    parent = write_script("light.py", f"import subprocess, sys\n"
                                      f"subprocess.Popen([sys.executable, {child.path!r}])\n" + FOREVER)
    supervisor = Supervisor()
    assert supervisor.start(parent)
    info = supervisor.info(parent.id)
    assert wait_until(supervisor, lambda: info.memory_mb > 80)
    supervisor.stop(parent.id)
    assert supervisor.wait_for_stopped(parent.id, timeout=10)


def test_the_badge_prefers_the_port_with_a_link_and_ignores_other_machines(write_script):
    script = write_script("urls.py", "print('calling https://api.example.com:8001/v1')\n"
                                     "print('ready on http://0.0.0.0:8002/app')\n" + FOREVER)
    supervisor = Supervisor()
    assert supervisor.start(script)
    info = supervisor.info(script.id)
    assert wait_until(supervisor, lambda: info.urls)
    assert info.urls == {8002: "http://127.0.0.1:8002/app"}
    supervisor.stop(script.id)
    assert supervisor.wait_for_stopped(script.id, timeout=10)
    assert RunInfo(1, 0, 0, ports=[8001, 8002], urls=info.urls).primary_url() == "http://127.0.0.1:8002/app"


def test_children_do_not_get_pyinstallers_notes(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setenv("_PYI_ARCHIVE_FILE", "/Applications/PyDeck.app/Contents/MacOS/PyDeck")
    monkeypatch.setenv("_PYI_PARENT_PROCESS_LEVEL", "1")
    env = build_child_env(Script(path=str(tmp_path / "x.py")), sys.executable)
    assert not [name for name in env if name.startswith("_PYI_")]


def test_children_get_the_folders_a_terminal_would_have(monkeypatch, tmp_path):
    monkeypatch.setattr(osutil, "extra_path_dirs", lambda: ["/brew/bin", "/usr/bin"])
    monkeypatch.setenv("PATH", os.pathsep.join(["/usr/bin", "/bin"]))
    env = build_child_env(Script(path=str(tmp_path / "x.py")), str(tmp_path / "python"))
    assert env["PATH"].split(os.pathsep) == ["/usr/bin", "/bin", "/brew/bin"]


# ------------------------------------------------------------------------- logs

def test_a_log_can_be_emptied_while_its_script_writes(write_script, monkeypatch):
    # On Windows the script would carry on at its old position, leaving a hole of zeros.
    monkeypatch.setattr(config, "LOG_ROTATE_BYTES", 2000)
    script = write_script("chatty.py", "import time\nn = 0\nwhile True:\n    n += 1\n"
                                       "    print('line', n, flush=True)\n    time.sleep(0.002)\n")
    supervisor = Supervisor()
    assert supervisor.start(script)
    assert wait_until(supervisor, lambda: script.log_path.stat().st_size > 3000)
    supervisor._rotate_log(script.log_path)
    time.sleep(0.3)
    data = script.log_path.read_bytes()
    assert b"\0" not in data and b"line" in data
    assert config.old_log(script.log_path).stat().st_size > 3000
    supervisor.stop(script.id)
    assert supervisor.wait_for_stopped(script.id, timeout=10)


@pytest.mark.parametrize("text, shown", [
    ("ñandú → 😀\n", "ñandú → 😀\n"),
    ("\x1b[1;32mgreen\x1b[0m end\n", "green end\n"),
    ("10%\r20%\rdone\r\nnext\n", "10%\n20%\ndone\nnext\n"),
])
def test_output_that_arrives_byte_by_byte_reads_the_same(write_script, text, shown):
    script = write_script("slow.py", "pass\n")
    config.ensure_dirs()
    script.log_path.write_bytes(b"")
    pane = LogPane()
    pane.show()
    pane.set_script(script)
    for byte in text.encode():
        with open(script.log_path, "ab") as log:
            log.write(bytes([byte]))
        pane.tail()
    assert pane.view.toPlainText() == shown


def test_an_old_argparse_error_is_not_todays(write_script):
    script = write_script("later.py", "raise RuntimeError('something else')\n")
    config.ensure_dirs()
    script.log_path.write_text(
        "▶ 2026-01-01  python later.py\nusage: later.py input\nerror: the following arguments are required: input\n",
        encoding="utf-8")
    assert MainWindow._missing_args_error(script)
    supervisor = Supervisor()
    assert supervisor.start(script)
    assert wait_until(supervisor, lambda: not supervisor.is_running(script.id))
    assert not MainWindow._missing_args_error(script)


# --------------------------------------------------------------------- settings

def test_settings_survive_and_damaged_ones_are_ignored():
    settings = config.Settings()
    settings.appearance, settings.when_quitting, settings.notify_failures = "dark", "stop", False
    settings.save()
    again = config.Settings()
    assert (again.appearance, again.when_quitting, again.notify_failures) == ("dark", "stop", False)

    config.SETTINGS_FILE.write_text(json.dumps(
        {"appearance": "purple", "notify_failures": "yes", "last_update_check": 5, "nonsense": 1}))
    odd = config.Settings()
    assert (odd.appearance, odd.notify_failures, odd.last_update_check) == ("system", True, 5.0)
    config.SETTINGS_FILE.write_text("[1, 2")
    assert config.Settings().when_quitting == "ask"
    config.SETTINGS_FILE.unlink()


def test_settings_from_1_0_still_mean_the_same():
    config.SETTINGS_FILE.write_text(json.dumps({"confirm_quit_with_running": False, "language": "es"}))
    settings = config.Settings()
    assert settings.when_quitting == "leave" and settings.language == "es"
    config.SETTINGS_FILE.unlink()


def test_pydeck_never_hides_both_icons():
    config.SETTINGS_FILE.write_text(json.dumps({"show_tray_icon": False, "show_dock_icon": False}))
    assert config.Settings().show_dock_icon
    config.SETTINGS_FILE.unlink()
