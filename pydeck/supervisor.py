"""Starting, watching and stopping each script's process.

Processes are launched *detached* (their own session on Unix, no console on
Windows), so they outlive PyDeck. The PID and its create_time are saved to
state.json so the next launch can adopt them again without ever mistaking a
recycled PID for the original process.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

import psutil
from PySide6.QtCore import QObject, QTimer, Signal

from . import config, osutil
from .i18n import tr
from .store import Script

# Only addresses of this machine: a script may well print the URL of someone
# else's API, and the badge must not lead there.
URL_RE = re.compile(
    r"https?://(?:localhost|0\.0\.0\.0|\[::1?\]|127\.[\d.]+|10\.[\d.]+|192\.168\.[\d.]+"
    r"|172\.(?:1[6-9]|2\d|3[01])\.[\d.]+|[\w\-]+\.local)(?::\d+)?(?:/[^\s'\"<>)]*)?")
# How often (in polls) ports and child processes, and log sizes, are looked at.
SCAN_EVERY = 3
ROTATE_EVERY = 60
# Ports opened by Python's own debug runtimes, which are not "the script's server".
IGNORED_PORTS = {5678, 5679}


def build_child_env(script: Script, interpreter: str) -> dict[str, str]:
    """The environment for a child: free of PyInstaller's changes, venv activated."""
    env = osutil.clean_frozen_env()
    env["PYTHONUNBUFFERED"] = "1"
    # Output goes to a log file, and on Windows Python writes files in the ANSI
    # code page (cp1252): a script that prints "→" or an emoji works in a terminal
    # and crashes under PyDeck. This only changes stdin/stdout/stderr, not the
    # script's own open() calls, and a PYTHONIOENCODING you set yourself wins.
    env.setdefault("PYTHONIOENCODING", "utf-8")
    known = env.get("PATH", "").split(os.pathsep)
    env["PATH"] = os.pathsep.join([*known, *(d for d in osutil.extra_path_dirs() if d not in known)])
    # An interpreter from a venv gets the venv activated, as `activate` would.
    bin_dir = Path(interpreter).parent
    if (bin_dir.parent / "pyvenv.cfg").is_file():
        env["VIRTUAL_ENV"] = str(bin_dir.parent)
        env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
        env.pop("PYTHONHOME", None)
    env.update({k: str(v) for k, v in script.env.items()})
    return env


@dataclass
class RunInfo:
    """Live state of a script. It only exists while the process runs."""

    pid: int
    create_time: float
    started_at: float
    path: str = ""        # what was launched; the script's own path may be edited meanwhile
    adopted: bool = False
    cpu: float = 0.0
    memory_mb: float = 0.0
    ports: list[int] = field(default_factory=list)
    urls: dict[int, str] = field(default_factory=dict)

    @property
    def uptime(self) -> float:
        return time.time() - self.started_at

    def primary_url(self) -> str | None:
        if not self.ports:
            return None
        port = self.main_port
        return self.urls.get(port) or f"http://127.0.0.1:{port}"

    @property
    def main_port(self) -> int:
        """The port to show: one the script printed a link to, else the lowest."""
        return next((port for port in self.ports if port in self.urls), self.ports[0])


class Supervisor(QObject):
    """Owns the life cycle of every script."""

    updated = Signal()                    # something changed: refresh the UI
    script_started = Signal(str)          # script_id
    script_exited = Signal(str, object, bool)   # script_id, exit_code | None, stopped on purpose
    error = Signal(str, str)              # script_id, message

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        config.ensure_dirs()
        self._running: dict[str, RunInfo] = {}
        self._procs: dict[str, subprocess.Popen] = {}   # only the ones we launched
        self._psutil: dict[str, psutil.Process] = {}
        self._trees: dict[str, dict[int, psutil.Process]] = {}   # the script and its children
        # Scripts a restart of the computer cut short (see adopt_previous).
        self.interrupted: list[str] = []
        self._sniff_offset: dict[str, int] = {}
        self._stopping: dict[str, float] = {}           # script_id -> when to force it
        self._poll_count = 0

        self._timer = QTimer(self)
        self._timer.setInterval(config.POLL_INTERVAL_MS)
        self._timer.timeout.connect(self.poll)
        self._timer.start()

    # ------------------------------------------------------------------- state

    def is_running(self, script_id: str) -> bool:
        return script_id in self._running

    def info(self, script_id: str) -> RunInfo | None:
        return self._running.get(script_id)

    def running_ids(self) -> list[str]:
        return list(self._running)

    # ------------------------------------------------------------------- start

    def start(self, script: Script) -> bool:
        if self.is_running(script.id):
            return True
        if not script.exists:
            self.error.emit(script.id, tr("The file does not exist:\n{path}", path=script.path))
            return False
        interpreter = script.interpreter or config.default_interpreter()
        if not Path(interpreter).is_file():
            self.error.emit(script.id, tr(
                "Python interpreter not found:\n{path}\n\n"
                "Choose one in “⋯ → Configure…”, or install Python if you don't have it yet.",
                path=interpreter,
            ))
            return False

        config.ensure_dirs()
        self._rotate_log(script.log_path)
        try:
            log_file = osutil.open_log(script.log_path)
        except OSError as exc:
            self.error.emit(script.id, tr("Could not open the log: {error}", error=exc))
            return False

        cwd = script.cwd if script.cwd and Path(script.cwd).is_dir() else str(Path(script.path).parent)
        cmd = [interpreter, "-u", script.path, *script.arg_list]
        shown = [osutil.pretty_path(interpreter), "-u", osutil.pretty_path(script.path), *script.arg_list]
        banner = (
            f"\n{'=' * 72}\n"
            f"▶ {time.strftime('%Y-%m-%d %H:%M:%S')}  {' '.join(shown)}\n"
            f"  cwd: {osutil.pretty_path(cwd)}\n{'=' * 72}\n"
        )
        log_file.write(banner.encode())

        try:
            with osutil.clean_dll_search():
                proc = subprocess.Popen(
                    cmd,
                    cwd=cwd,
                    env=build_child_env(script, interpreter),
                    stdout=log_file,
                    stderr=subprocess.STDOUT,
                    stdin=subprocess.DEVNULL,
                    close_fds=True,
                    # Own session on Unix / no console window on Windows: either way
                    # the process outlives PyDeck.
                    **osutil.spawn_kwargs(),
                )
        except OSError as exc:
            self.error.emit(script.id, tr("Could not start: {error}", error=exc))
            return False
        finally:
            log_file.close()

        try:
            handle = psutil.Process(proc.pid)
            create_time = handle.create_time()
        except psutil.Error:
            handle, create_time = None, time.time()

        self._procs[script.id] = proc
        if handle is not None:
            self._psutil[script.id] = handle
            try:
                handle.cpu_percent(None)   # the first reading only primes the counter
            except psutil.Error:
                pass
        self._running[script.id] = RunInfo(
            pid=proc.pid, create_time=create_time, started_at=time.time(), path=script.path)
        self._sniff_offset[script.id] = max(0, script.log_path.stat().st_size - 4096)

        self.save_state()
        self.script_started.emit(script.id)
        self.updated.emit()
        return True

    @staticmethod
    def _rotate_log(path: Path) -> None:
        try:
            if path.is_file() and path.stat().st_size > config.LOG_ROTATE_BYTES:
                # Copied and emptied, not renamed: a running script keeps writing
                # to the file it was given, whatever its name.
                shutil.copyfile(path, config.old_log(path))
                os.truncate(path, 0)
        except OSError:
            pass

    # -------------------------------------------------------------------- stop

    def stop(self, script_id: str) -> None:
        """Ask the process tree to end; poll() forces it if it takes too long."""
        info = self._running.get(script_id)
        if info is None or script_id in self._stopping:
            return
        osutil.terminate_tree(info.pid, force=False)
        self._stopping[script_id] = time.time() + config.STOP_GRACE_SECONDS
        self.updated.emit()

    def kill(self, script_id: str) -> None:
        info = self._running.get(script_id)
        if info is None:
            return
        osutil.terminate_tree(info.pid, force=True)
        self._stopping[script_id] = time.time()

    def stop_all(self) -> None:
        for script_id in list(self._running):
            self.stop(script_id)

    def wait_for_all_stopped(self, timeout: float = 8.0) -> None:
        """Block until nothing is left running, or the timeout runs out."""
        deadline = time.time() + timeout
        while self._running and time.time() < deadline:
            time.sleep(0.15)
            self.poll()

    def wait_for_stopped(self, script_id: str, timeout: float = 8.0) -> bool:
        """Block until one script has died. True if it did."""
        deadline = time.time() + timeout
        while self.is_running(script_id) and time.time() < deadline:
            time.sleep(0.1)
            self.poll()
        return not self.is_running(script_id)

    def is_stopping(self, script_id: str) -> bool:
        return script_id in self._stopping

    # -------------------------------------------------------------------- poll

    def poll(self) -> None:
        self._poll_count += 1
        scan = self._poll_count % SCAN_EVERY == 1
        rotate = self._poll_count % ROTATE_EVERY == 0

        for script_id in list(self._running):
            info = self._running.get(script_id)
            if info is None:      # gone meanwhile: a slot of _reap's signal may poll too
                continue
            if not self._still_alive(script_id):
                # A stop is done when the whole tree is gone, not just the script.
                if script_id not in self._stopping or not osutil.group_alive(info.pid):
                    self._reap(script_id)
                    continue

            # The polite stop's grace period is over: force it.
            deadline = self._stopping.get(script_id)
            if deadline is not None and time.time() > deadline:
                osutil.terminate_tree(info.pid, force=True)
                self._stopping[script_id] = time.time() + 3.0

            if scan:
                self._scan_tree(script_id)
                info.ports = self._listening_ports(script_id)
            self._measure(script_id, info)
            if rotate:
                self._rotate_log(config.LOG_DIR / f"{script_id}.log")

        self._sniff_logs()
        # Always emitted: even with no state change, CPU, memory and uptime move.
        self.updated.emit()

    def _scan_tree(self, script_id: str) -> None:
        """Find the script's children, keeping the ones already known (CPU is measured between calls)."""
        handle = self._psutil.get(script_id)
        if handle is None:
            return
        known = self._trees.get(script_id, {})
        try:
            found = [handle, *handle.children(recursive=True)]
        except psutil.Error:
            return
        self._trees[script_id] = {process.pid: known.get(process.pid, process) for process in found}

    def _measure(self, script_id: str, info: RunInfo) -> None:
        """CPU and memory of the script and its children: a server's work is in its workers,
        and on Windows a venv's python.exe only launches the real one."""
        cpu = memory = 0.0
        for process in self._trees.get(script_id, {}).values():
            try:
                with process.oneshot():
                    cpu += process.cpu_percent(None)
                    memory += process.memory_info().rss
            except psutil.Error:
                continue
        info.cpu, info.memory_mb = cpu, memory / (1024 * 1024)

    def _still_alive(self, script_id: str) -> bool:
        proc = self._procs.get(script_id)
        if proc is not None:
            return proc.poll() is None   # this also reaps the zombie
        handle = self._psutil.get(script_id)
        if handle is None:
            return False
        try:
            return handle.is_running() and handle.status() != psutil.STATUS_ZOMBIE
        except psutil.Error:
            return False

    def _reap(self, script_id: str) -> None:
        proc = self._procs.pop(script_id, None)
        exit_code = proc.returncode if proc is not None else None
        # A process we stopped ends with whatever its signal leaves behind (-15 on
        # Unix, 15 on Windows); the UI needs to know that was asked for.
        requested = script_id in self._stopping
        self._running.pop(script_id, None)
        self._psutil.pop(script_id, None)
        self._trees.pop(script_id, None)
        self._sniff_offset.pop(script_id, None)
        self._stopping.pop(script_id, None)
        self.save_state()
        self.script_exited.emit(script_id, exit_code, requested)

    # ---------------------------------------------------------- web detection

    def _listening_ports(self, script_id: str) -> list[int]:
        """TCP ports in LISTEN held by the process or its children (reloaders, workers)."""
        ports: set[int] = set()
        for proc in self._trees.get(script_id, {}).values():
            try:
                conns = proc.net_connections(kind="inet")
            except (psutil.Error, OSError):
                continue
            for conn in conns:
                if conn.status == psutil.CONN_LISTEN and conn.laddr:
                    port = conn.laddr.port
                    if port not in IGNORED_PORTS:
                        ports.add(port)
        return sorted(ports)

    def _sniff_logs(self) -> None:
        """Pick up URLs the script prints, to link to the exact address."""
        for script_id, info in self._running.items():
            if info.urls and all(p in info.urls for p in info.ports):
                continue
            offset = self._sniff_offset.get(script_id, 0)
            path = config.LOG_DIR / f"{script_id}.log"
            try:
                size = path.stat().st_size
                if size < offset:          # emptied or rotated: start over
                    offset = 0
                if size <= offset:
                    continue
                with open(path, "rb") as handle:
                    handle.seek(offset)
                    chunk = handle.read(64 * 1024)
                self._sniff_offset[script_id] = offset + len(chunk)
            except OSError:
                continue
            for match in URL_RE.finditer(chunk.decode("utf-8", "replace")):
                url = match.group(0).rstrip(".,;)")
                port = self._port_of(url)
                if port and port not in info.urls:
                    info.urls[port] = re.sub(r"://(0\.0\.0\.0|\[::\])", "://127.0.0.1", url)

    @staticmethod
    def _port_of(url: str) -> int | None:
        match = re.search(r"://[^/]*:(\d+)", url)
        if match:
            return int(match.group(1))
        return 443 if url.startswith("https") else 80

    # ---------------------------------------------------- persistence, adoption

    def save_state(self) -> None:
        config.ensure_dirs()
        payload = {
            script_id: {
                "pid": info.pid,
                "create_time": info.create_time,
                "started_at": info.started_at,
                "path": info.path,
            }
            for script_id, info in self._running.items()
        }
        try:
            config.write_atomic(config.STATE_FILE, payload)
        except OSError:
            pass

    def adopt_previous(self, scripts: list[Script]) -> list[str]:
        """Re-attach processes launched by an earlier run of PyDeck.

        Scripts that were running when the computer went down end up in
        `interrupted`; ones that ended on their own meanwhile do not.
        """
        try:
            state = dict(json.loads(config.STATE_FILE.read_text(encoding="utf-8")))
        except (OSError, ValueError, TypeError):
            return []
        booted = psutil.boot_time()

        by_id = {s.id: s for s in scripts}
        adopted: list[str] = []
        for script_id, entry in state.items():
            script = by_id.get(script_id)
            if script is None:
                continue
            pid = int(entry.get("pid", 0))
            create_time = float(entry.get("create_time", 0))
            path = entry.get("path") or script.path
            if create_time < booted:
                self.interrupted.append(script_id)
                continue
            if not pid or not psutil.pid_exists(pid):
                continue
            try:
                handle = psutil.Process(pid)
                # Guard against PID reuse: same start instant and same script.
                if abs(handle.create_time() - create_time) > 1.0:
                    continue
                if path not in " ".join(handle.cmdline()):
                    continue
                handle.cpu_percent(None)
            except psutil.Error:
                continue

            self._psutil[script_id] = handle
            self._running[script_id] = RunInfo(
                pid=pid,
                create_time=create_time,
                started_at=float(entry.get("started_at", time.time())),
                path=path,
                adopted=True,
            )
            log_size = script.log_path.stat().st_size if script.log_path.is_file() else 0
            self._sniff_offset[script_id] = max(0, log_size - 8192)
            adopted.append(script_id)

        self.save_state()
        if adopted:
            self.updated.emit()
        return adopted
