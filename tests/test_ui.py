"""The windows build and behave, offscreen."""
from __future__ import annotations

from pydeck import config, i18n, osutil
from pydeck.argspec import parse_help
from pydeck.store import ScriptStore
from pydeck.supervisor import Supervisor
from pydeck.ui.args_dialog import ArgsDialog
from pydeck.ui.log_pane import LogPane
from pydeck.ui.main_window import MainWindow

from test_argspec import CONVERT_HELP
from test_supervisor import wait_until


def make_window(scripts) -> MainWindow:
    store = ScriptStore()
    store.scripts = list(scripts)
    return MainWindow(store, Supervisor(), config.Settings())


def test_the_main_window_lists_the_scripts(write_script):
    first = write_script("first.py", "print('a')\n")
    second = write_script("second.py", "print('b')\n")
    window = make_window([first, second])
    assert list(window.cards) == [first.id, second.id]
    assert window.statusBar().currentMessage() == "0 of 2 running"
    window._quitting = True
    window.close()


def test_the_main_window_builds_in_spanish(write_script):
    i18n.set_language("es")
    window = make_window([write_script("uno.py", "print(1)\n")])
    assert window.statusBar().currentMessage() == "0 de 1 corriendo"
    window._quitting = True
    window.close()


def test_stopping_a_script_does_not_mark_it_as_failed(write_script):
    script = write_script("loop.py", """
        import time
        while True:
            time.sleep(0.5)
    """)
    window = make_window([script])
    assert window.supervisor.start(script)
    window.supervisor.stop(script.id)
    assert wait_until(window.supervisor, lambda: not window.supervisor.is_running(script.id))
    assert window.exit_codes[script.id] is None
    assert window.cards[script.id].status_label.full_text() == "stopped"
    window._quitting = True
    window.close()


def test_the_log_placeholder_gives_way_to_the_first_output(write_script):
    script = write_script("quiet.py", "print('x')\n")
    pane = LogPane()
    pane.set_script(script)
    assert "no output yet" in pane.view.toPlainText()

    config.ensure_dirs()
    script.log_path.write_text("first line\n", encoding="utf-8")
    pane.tail()
    assert "no output yet" not in pane.view.toPlainText()
    assert pane.view.toPlainText().startswith("first line")


def test_the_arguments_form_waits_for_the_required_fields(write_script):
    script = write_script("convert_device.py", "print('not run here')\n")
    dialog = ArgsDialog(script, parse_help(CONVERT_HELP), offer_start=True)
    assert dialog.missing_required() == ["--to", "input", "output"]
    assert not dialog.start_button.isEnabled()

    combo = dialog._widgets["--to"]
    combo.setCurrentIndex(combo.findData("Tuya"))
    dialog._widgets["input"].setText("my codes.json")
    dialog._widgets["output"].setText("out.json")

    assert dialog.missing_required() == []
    assert dialog.start_button.isEnabled()
    assert osutil.split_args(dialog.args()) == ["--to", "Tuya", "my codes.json", "out.json"]


def test_the_arguments_form_reloads_saved_values(write_script):
    script = write_script("convert_device.py", "print('not run here')\n")
    script.args = "--to Raw --from Hex a.json b.json"
    dialog = ArgsDialog(script, parse_help(CONVERT_HELP))
    assert dialog._widgets["--to"].currentData() == "Raw"
    assert dialog._widgets["--from"].currentData() == "Hex"
    assert dialog._widgets["input"].text() == "a.json"
    assert dialog.args() == "--to Raw --from Hex a.json b.json"
