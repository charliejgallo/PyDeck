"""The OS-specific layer, checked on whichever system the tests run on."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from pydeck import osutil


@pytest.mark.parametrize("args", [
    ["plain"],
    ["two words"],
    ["--flag=value", "x"],
    [str(Path.home() / "My Documents" / "file.json")],
    [str(Path("relative") / "dir" / "f.txt"), "--to", "Tuya"],
])
def test_quote_and_split_are_inverses(args):
    line = " ".join(osutil.quote_arg(arg) for arg in args)
    assert osutil.split_args(line) == args


@pytest.mark.skipif(not osutil.IS_WINDOWS, reason="Windows paths")
def test_backslashes_survive_on_windows():
    assert osutil.split_args(r"C:\Users\me\file.json --to Tuya") == [r"C:\Users\me\file.json", "--to", "Tuya"]
    assert osutil.split_args(r'"C:\My Files\a.json"') == [r"C:\My Files\a.json"]


def test_empty_lines_split_to_nothing():
    assert osutil.split_args("") == []
    assert osutil.split_args("   ") == []


def test_pretty_path_only_shortens_the_home_folder():
    home = Path.home()
    assert osutil.pretty_path(home / "code" / "app.py") == "~" + os.sep + os.path.join("code", "app.py")
    assert osutil.pretty_path(home) == "~"
    # A sibling folder that merely starts with the same letters is left alone.
    sibling = str(home) + "-other" + os.sep + "x"
    assert osutil.pretty_path(sibling) == sibling


def test_support_dir_follows_the_system_convention():
    folder = osutil.support_dir("PyDeck")
    assert folder.name == "PyDeck"
    if osutil.IS_WINDOWS:
        assert "AppData" in str(folder) or str(folder).startswith(os.environ.get("APPDATA", "?"))
    else:
        assert folder.parent.name == "Application Support"


def test_spawned_children_get_their_own_group_and_no_console():
    kwargs = osutil.spawn_kwargs()
    if osutil.IS_WINDOWS:
        flags = kwargs["creationflags"]
        assert flags & subprocess.CREATE_NO_WINDOW
        assert flags & subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        assert kwargs == {"start_new_session": True}


def test_venv_python_uses_the_right_folder():
    python = osutil.venv_python(Path("proj") / ".venv")
    expected = ("Scripts", "python.exe") if osutil.IS_WINDOWS else ("bin", "python")
    assert python.parts[-2:] == expected


def test_terminating_a_process_that_is_gone_is_harmless():
    process = subprocess.Popen([__import__("sys").executable, "-c", "pass"])
    process.wait()
    osutil.terminate_tree(process.pid)
    osutil.terminate_tree(process.pid, force=True)
