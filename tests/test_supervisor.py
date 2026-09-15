"""The supervisor against real processes: start, output, ports, stop, adoption."""
from __future__ import annotations

import json
import os
import sys
import time

import psutil

from pydeck import config, osutil
from pydeck.store import Script, find_venv_python
from pydeck.supervisor import Supervisor, build_child_env


def wait_until(supervisor: Supervisor, condition, timeout: float = 20.0) -> bool:
    """Poll the supervisor (there is no event loop in tests) until `condition` holds."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        supervisor.poll()
        if condition():
            return True
        time.sleep(0.1)
    return False


def alive(pid: int) -> bool:
    try:
        process = psutil.Process(pid)
        return process.is_running() and process.status() != psutil.STATUS_ZOMBIE
    except psutil.NoSuchProcess:
        return False


def log_text(script: Script) -> str:
    return script.log_path.read_text(encoding="utf-8", errors="replace")


def describe_tree(pid: int) -> str:
    """What psutil can see of a process tree — for when a port goes missing in CI."""
    try:
        processes = [psutil.Process(pid), *psutil.Process(pid).children(recursive=True)]
    except psutil.Error as exc:
        return f"cannot inspect {pid}: {exc!r}"
    lines = []
    for process in processes:
        try:
            sockets = [(c.laddr, c.status) for c in process.net_connections(kind="inet")]
            lines.append(f"  {process.pid} {process.name()}: {sockets}")
        except Exception as exc:          # noqa: BLE001 — the point is to report it
            lines.append(f"  {process.pid}: {exc!r}")
    return "\n".join(lines)


def test_output_and_exit_code_are_captured(write_script):
    script = write_script("fails.py", """
        import sys
        print("hello from the script")
        sys.exit(3)
    """)
    supervisor = Supervisor()
    exits = []
    supervisor.script_exited.connect(lambda _id, code, requested: exits.append((code, requested)))

    assert supervisor.start(script)
    assert wait_until(supervisor, lambda: exits)
    assert exits == [(3, False)]
    assert "hello from the script" in log_text(script)


def test_output_beyond_ascii_does_not_crash_the_script(write_script):
    # Redirected to a file on Windows, stdout would be cp1252 and this would raise.
    script = write_script("unicode.py", """
        print("done ✓ → ñandú 😀", flush=True)
    """)
    supervisor = Supervisor()
    exits = []
    supervisor.script_exited.connect(lambda _id, code, _requested: exits.append(code))
    assert supervisor.start(script)
    assert wait_until(supervisor, lambda: exits)
    assert exits == [0], log_text(script)
    assert "done ✓ → ñandú 😀" in log_text(script)


def test_a_stop_you_asked_for_is_reported_as_such(write_script):
    script = write_script("idle.py", """
        import time
        while True:
            time.sleep(0.5)
    """)
    supervisor = Supervisor()
    exits = []
    supervisor.script_exited.connect(lambda _id, code, requested: exits.append(requested))
    assert supervisor.start(script)
    supervisor.stop(script.id)
    assert wait_until(supervisor, lambda: exits)
    assert exits == [True]


def test_a_server_in_a_child_process_is_detected_and_the_whole_tree_stops(write_script):
    # Like `uvicorn --reload`: the script itself serves nothing, its child does.
    # A bare socket rather than http.server: HTTPServer looks up its own host name
    # before it starts listening, and on CI machines that lookup can be slow.
    child = write_script("child_server.py", """
        import socket, time
        server = socket.socket()
        server.bind(("127.0.0.1", 0))
        server.listen()
        print("listening on http://127.0.0.1:%d/" % server.getsockname()[1], flush=True)
        while True:
            time.sleep(0.5)
    """)
    parent = write_script("parent.py", f"""
        import subprocess, sys, time
        subprocess.Popen([sys.executable, "-u", {child.path!r}])
        while True:
            time.sleep(0.5)
    """)
    supervisor = Supervisor()
    assert supervisor.start(parent)
    info = supervisor.info(parent.id)

    assert wait_until(supervisor, lambda: info.ports), (
        f"the child's port was never detected\nprocess tree:\n{describe_tree(info.pid)}"
        f"\n--- log ---\n{log_text(parent)}"
    )
    port = info.ports[0]
    assert f"127.0.0.1:{port}" in log_text(parent)
    assert wait_until(supervisor, lambda: port in info.urls)
    assert info.primary_url() == f"http://127.0.0.1:{port}/"

    tree = [info.pid, *(p.pid for p in psutil.Process(info.pid).children(recursive=True))]
    # Parent and child — plus, on Windows, the conhost.exe every console program gets.
    assert len(tree) >= 2

    supervisor.stop(parent.id)
    assert supervisor.wait_for_stopped(parent.id, timeout=15)
    deadline = time.time() + 5
    while any(alive(pid) for pid in tree) and time.time() < deadline:
        time.sleep(0.1)
    assert not [pid for pid in tree if alive(pid)], "part of the process tree survived"


def test_stop_is_forced_when_the_script_ignores_it(write_script, monkeypatch):
    monkeypatch.setattr(config, "STOP_GRACE_SECONDS", 1.0)
    script = write_script("stubborn.py", """
        import signal, time
        signal.signal(signal.SIGTERM, lambda *_: print("ignoring SIGTERM", flush=True))
        print("ready", flush=True)
        while True:
            time.sleep(0.2)
    """)
    supervisor = Supervisor()
    assert supervisor.start(script)
    assert wait_until(supervisor, lambda: "ready" in log_text(script))
    pid = supervisor.info(script.id).pid

    supervisor.stop(script.id)
    assert supervisor.wait_for_stopped(script.id, timeout=10)
    assert not alive(pid)


def test_a_new_supervisor_adopts_processes_left_running(write_script):
    script = write_script("sleeper.py", """
        import time
        while True:
            time.sleep(0.5)
    """)
    first = Supervisor()
    assert first.start(script)
    pid = first.info(script.id).pid

    # PyDeck is "reopened": a fresh supervisor finds the process from state.json.
    second = Supervisor()
    assert second.adopt_previous([script]) == [script.id]
    info = second.info(script.id)
    assert info.adopted and info.pid == pid

    second.stop(script.id)
    assert second.wait_for_stopped(script.id, timeout=10)
    first.poll()   # reap the zombie: the first supervisor is still its parent
    assert not alive(pid)


def test_a_recycled_pid_is_not_adopted(write_script):
    script = write_script("gone.py", "print('bye')\n")
    config.ensure_dirs()
    # A PID that exists (this very test) but belongs to another program.
    config.STATE_FILE.write_text(json.dumps(
        {script.id: {"pid": os.getpid(), "create_time": 1.0, "started_at": time.time()}}
    ))
    assert Supervisor().adopt_previous([script]) == []


def test_arguments_reach_the_script_intact(write_script, tmp_path):
    script = write_script("echo_args.py", """
        import json, sys
        print("ARGS=" + json.dumps(sys.argv[1:]), flush=True)
    """)
    # Spaces and the platform's own separators (backslashes on Windows).
    tricky_path = str(tmp_path / "a folder with spaces" / "input file.json")
    wanted = ["--to", "Tuya", tricky_path, "plain"]
    script.args = " ".join(osutil.quote_arg(arg) for arg in wanted)

    supervisor = Supervisor()
    exits = []
    supervisor.script_exited.connect(lambda _id, code, _requested: exits.append(code))
    assert supervisor.start(script)
    assert wait_until(supervisor, lambda: exits)

    line = next(line for line in log_text(script).splitlines() if line.startswith("ARGS="))
    assert json.loads(line[len("ARGS="):]) == wanted


def test_a_missing_interpreter_is_reported_not_raised(write_script):
    script = write_script("fine.py", "print('ok')\n")
    script.interpreter = os.path.join(os.sep, "no", "such", "python")
    supervisor = Supervisor()
    errors = []
    supervisor.error.connect(lambda _id, message: errors.append(message))
    assert not supervisor.start(script)
    assert errors and "interpreter" in errors[0]


def test_a_venv_interpreter_gets_its_venv_activated(tmp_path):
    venv = tmp_path / ".venv"
    python = osutil.venv_python(venv)
    python.parent.mkdir(parents=True)
    python.write_text("")
    (venv / "pyvenv.cfg").write_text("home = /somewhere\n")

    env = build_child_env(Script(path=str(tmp_path / "app.py")), str(python))
    assert env["VIRTUAL_ENV"] == str(venv)
    assert env["PATH"].split(os.pathsep)[0] == str(python.parent)
    assert env["PYTHONUNBUFFERED"] == "1"


def test_the_project_venv_is_found_from_a_subfolder(tmp_path):
    python = osutil.venv_python(tmp_path / "project" / ".venv")
    python.parent.mkdir(parents=True)
    python.write_text("")
    python.chmod(0o755)
    script = tmp_path / "project" / "src" / "app.py"
    script.parent.mkdir(parents=True)
    script.write_text("print('hi')\n")

    assert find_venv_python(str(script)) == str(python.resolve())
    assert Script.from_path(str(script), sys.executable).interpreter == str(python.resolve())
