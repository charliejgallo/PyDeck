"""Backups, and one list on several computers."""
from __future__ import annotations

import json
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from pydeck import config, osutil, portable
from pydeck.portable import SYNC_FILE, ListSync, from_portable, merge, to_portable
from pydeck.store import Script, ScriptStore

NOBODY = lambda _id: False      # noqa: E731


@pytest.fixture(autouse=True)
def no_files(monkeypatch, tmp_path):
    """A home and a Dropbox of its own for each test."""
    home, dropbox = tmp_path / "home", tmp_path / "elsewhere" / "Dropbox"
    dropbox.mkdir(parents=True)
    home.mkdir()
    monkeypatch.setattr(Path, "home", lambda: home)
    monkeypatch.setattr(osutil, "dropbox_dir", lambda: dropbox)
    for path in (config.SCRIPTS_FILE, config.SETTINGS_FILE):
        path.unlink(missing_ok=True)
    yield
    for path in (config.SCRIPTS_FILE, config.SETTINGS_FILE):
        path.unlink(missing_ok=True)


def script(name: str, modified: float = 1.0, **more) -> Script:
    path = osutil.dropbox_dir() / name
    return Script(path=str(path), name=name, cwd=str(path.parent), modified=modified, **more)


def computer(*scripts: Script) -> ScriptStore:
    """A list that lives in memory only: several computers in one test."""
    store = ScriptStore()
    store.save = lambda: store.saved()
    store.scripts = list(scripts)
    return store


def empty() -> dict:
    return {"pydeck_sync": 1, "scripts": {}, "removed": {}}


def names(store: ScriptStore) -> list[str]:
    return sorted(s.name for s in store.scripts)


# ------------------------------------------------------------------------ paths

def test_paths_travel_between_computers(monkeypatch, tmp_path):
    inside, at_home = osutil.dropbox_dir() / "a b" / "ñ.py", Path.home() / "x" / "y.py"
    assert to_portable(str(inside)) == "{dropbox}/a b/ñ.py"
    assert to_portable(str(at_home)) == "~/x/y.py"
    for path in (inside, at_home, tmp_path / "other" / "z.py"):
        assert from_portable(to_portable(str(path))) == str(path)
    assert to_portable("") == from_portable("") == ""

    other = tmp_path / "another computer"
    monkeypatch.setattr(osutil, "dropbox_dir", lambda: other)
    assert from_portable("{dropbox}/a b/ñ.py") == str(other / "a b" / "ñ.py")
    monkeypatch.setattr(osutil, "dropbox_dir", lambda: None)
    assert from_portable("{dropbox}/z.py") == str(Path.home() / "Dropbox" / "z.py")


def test_dropbox_is_found_from_its_own_note(monkeypatch, tmp_path):
    monkeypatch.undo()
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    assert osutil.dropbox_dir() is None
    note = (tmp_path / "local" / "Dropbox" if osutil.IS_WINDOWS else tmp_path / ".dropbox") / "info.json"
    note.parent.mkdir(parents=True)
    note.write_text(json.dumps({"personal": {"path": str(tmp_path / "Box")}}))
    assert osutil.dropbox_dir() == tmp_path / "Box"
    note.write_text("{")
    assert osutil.dropbox_dir() is None


# ---------------------------------------------------------------------- backups

def saved(store, settings, tmp_path, **options) -> dict:
    path = tmp_path / "backup.json"
    config.write_atomic(path, portable.make_backup(store, settings, **options))
    return portable.read_backup(path)


def test_a_backup_brings_everything_back(tmp_path):
    settings = config.Settings()
    settings.appearance, settings.window_geometry = "dark", "mine"
    before = [script("a.py", args="--x 1", env={"KEY": "secret"}, autostart=True, interpreter=sys.executable),
              script("b.py", interpreter=str(tmp_path / "gone" / "python"))]
    backup = saved(computer(*before), settings, tmp_path)

    fresh, there = computer(), config.Settings()
    there.default_interpreter, there.window_geometry = sys.executable, "theirs"
    portable.restore(backup, fresh, there, replace_all=False, with_settings=True, is_running=NOBODY)
    first, second = fresh.scripts
    assert (first.name, first.args, first.env, first.autostart) == ("a.py", "--x 1", {"KEY": "secret"}, True)
    assert first.path == before[0].path and first.interpreter == sys.executable
    assert second.interpreter == sys.executable          # its own is not on this computer
    assert there.appearance == "dark" and there.window_geometry == "theirs"

    assert saved(computer(*before), settings, tmp_path, with_env=False)["scripts"][0].env == {}


def test_restoring_can_add_or_replace(tmp_path):
    settings = config.Settings()
    backup = saved(computer(script("a.py", args="old"), script("b.py")), settings, tmp_path)
    mine, running = script("a.py", args="new"), script("running.py")

    store = computer(mine, script("c.py"))
    portable.restore(backup, store, settings, replace_all=False, with_settings=False, is_running=NOBODY)
    assert [s.name for s in store.scripts] == ["a.py", "c.py", "b.py"]
    assert store.scripts[0].args == "old" and store.scripts[0].id == mine.id       # keeps its log
    # The list as it was can be brought back too.
    assert [s.args for s in portable.read_backup(portable.before_restore())["scripts"]] == ["new", ""]

    store = computer(mine, script("c.py"), running)
    portable.restore(backup, store, settings, replace_all=True, with_settings=False,
                     is_running=lambda script_id: script_id == running.id)
    assert names(store) == ["a.py", "b.py", "running.py"]


@pytest.mark.parametrize("content", [
    "", "{", "[]", '{"scripts": []}', '{"pydeck_backup": 1, "scripts": [3]}',
    '{"pydeck_backup": 1, "scripts": [{"name": "x"}]}', '{"pydeck_backup": 1, "scripts": [{"path": "x", "args": 4}]}'])
def test_other_files_are_not_backups(tmp_path, content):
    path = tmp_path / "x.json"
    path.write_text(content)
    with pytest.raises(ValueError, match="not a PyDeck backup"):
        portable.read_backup(path)


# ----------------------------------------------------------------------- merging

def test_two_computers_end_up_with_the_same_list():
    one, two, shared = computer(script("a.py"), script("both.py", 5, args="newer")), \
        computer(script("b.py"), script("both.py", 2, args="older")), empty()
    assert not merge(one, shared, "py", NOBODY)
    assert merge(two, shared, "py", NOBODY)
    assert merge(one, shared, "py", NOBODY)
    assert names(one) == names(two) == ["a.py", "b.py", "both.py"]
    assert {s.args for store in (one, two) for s in store.scripts if s.name == "both.py"} == {"newer"}
    # Settled: nothing left to say.
    for store in (one, two):
        was = json.dumps(shared, sort_keys=True)
        assert not merge(store, shared, "py", NOBODY)
        assert json.dumps(shared, sort_keys=True) == was


def test_what_belongs_to_one_computer_stays_there():
    mine = script("a.py", 1, interpreter="/my/python", env={"KEY": "secret"}, autostart=True)
    one, shared = computer(mine), empty()
    merge(one, shared, "py", NOBODY)
    assert "secret" not in json.dumps(shared) and "python" not in json.dumps(shared)

    two = computer()
    merge(two, shared, sys.executable, NOBODY)
    assert two.scripts[0].interpreter == sys.executable
    assert not two.scripts[0].autostart and not two.scripts[0].env
    two.replace(replace(two.scripts[0], name="renamed"))
    merge(two, shared, "py", NOBODY)
    assert merge(one, shared, "py", NOBODY)
    now = one.scripts[0]
    assert (now.name, now.id, now.interpreter, now.env, now.autostart) == \
        ("renamed", mine.id, "/my/python", {"KEY": "secret"}, True)


def test_removing_reaches_the_others_and_does_not_come_back():
    one, two, shared = computer(script("a.py"), script("b.py")), computer(), empty()
    merge(one, shared, "py", NOBODY)
    merge(two, shared, "py", NOBODY)
    one.remove(one.scripts[0].id)
    merge(one, shared, "py", NOBODY)
    # Not while it runs there: there would be no way to stop it.
    assert not merge(two, shared, "py", lambda _id: True)
    assert names(two) == ["a.py", "b.py"]
    assert merge(two, shared, "py", NOBODY)
    merge(one, shared, "py", NOBODY)
    assert names(one) == names(two) == ["b.py"]

    two.add(script("a.py", modified=4e9))          # added again on purpose
    merge(two, shared, "py", NOBODY)
    merge(one, shared, "py", NOBODY)
    assert names(one) == ["a.py", "b.py"]


def test_changing_a_path_is_one_script_and_not_two():
    one, two, shared = computer(script("a.py")), computer(), empty()
    merge(one, shared, "py", NOBODY)
    merge(two, shared, "py", NOBODY)
    one.replace(replace(one.scripts[0], path=str(osutil.dropbox_dir() / "moved.py"), name="moved"))
    merge(one, shared, "py", NOBODY)
    merge(two, shared, "py", NOBODY)
    assert names(one) == names(two) == ["moved"]


# --------------------------------------------------------------------- the folder

@pytest.fixture
def folder(tmp_path):
    path = tmp_path / "shared"
    path.mkdir()
    return path


def sharing(store: ScriptStore, folder: Path) -> ListSync:
    settings = config.Settings()
    settings.save = lambda: None
    sync = ListSync(store, settings, NOBODY)
    sync.use_folder(str(folder))
    return sync


def test_two_computers_through_a_folder(folder):
    one, two = computer(script("a.py")), computer(script("b.py"))
    first, second = sharing(one, folder), sharing(two, folder)
    changes = []
    first.changed.connect(lambda: changes.append(1))
    first._look()
    assert names(one) == names(two) == ["a.py", "b.py"] and changes == [1]
    first._look()                                    # nothing new
    assert changes == [1] and not first.error and first.last
    assert second.path == folder / SYNC_FILE


def test_joining_keeps_what_is_already_here(folder):
    one, two = computer(script("a.py")), computer()
    first = sharing(one, folder)
    one.remove(one.scripts[0].id)
    first.sync()
    two.scripts = [script("a.py")]
    sharing(two, folder)
    assert names(two) == ["a.py"]


def test_trouble_with_the_file_never_costs_the_list(folder):
    store = computer(script("a.py"))
    sync = sharing(store, folder)
    for damage in ("", "{", "[]", '{"pydeck_sync": 1, "scripts": {"x": {}}, "removed": {}}', '{"pydeck_sync": 9}'):
        sync.path.write_text(damage)
        sync.sync()
        assert sync.error and names(store) == ["a.py"]
        assert sync.path.read_text() == damage        # may still be arriving: not written over
    sync.path.unlink()
    folder.rmdir()
    sync.sync()
    assert sync.error and names(store) == ["a.py"]
    folder.mkdir()
    sync._look()
    assert not sync.error and sync.path.exists()


def test_removals_survive_closing_pydeck():
    store = ScriptStore()
    store.add(script("a.py"))
    store.add(script("b.py"))
    store.remove(store.scripts[0].id)
    again = ScriptStore()
    assert names(again) == ["b.py"] and list(again.removed) == ["{dropbox}/a.py"]
