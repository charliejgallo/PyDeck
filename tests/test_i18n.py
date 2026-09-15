"""Every user-facing string has a translation, and the translations fit their strings."""
from __future__ import annotations

import ast
import re
from pathlib import Path

from pydeck import i18n
from pydeck.i18n import tr

PACKAGE = Path(__file__).resolve().parents[1] / "pydeck"
PLACEHOLDER = re.compile(r"{(\w+)}")


def strings_passed_to_tr() -> set[str]:
    """Every literal handed to tr() anywhere in the package, found by parsing the code."""
    found: set[str] = set()
    for source in PACKAGE.rglob("*.py"):
        for node in ast.walk(ast.parse(source.read_text(encoding="utf-8"))):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "tr"
                    and node.args and isinstance(node.args[0], ast.Constant)
                    and isinstance(node.args[0].value, str)):
                found.add(node.args[0].value)
    return found


def test_every_string_has_a_spanish_translation():
    missing = sorted(strings_passed_to_tr() - set(i18n.SPANISH))
    assert not missing, f"no Spanish for: {missing}"


def test_the_spanish_table_has_no_leftovers():
    unused = sorted(set(i18n.SPANISH) - strings_passed_to_tr())
    assert not unused, f"translated but never used: {unused}"


def test_translations_keep_their_placeholders():
    for english, spanish in i18n.SPANISH.items():
        assert set(PLACEHOLDER.findall(english)) == set(PLACEHOLDER.findall(spanish)), english


def test_automatic_follows_the_first_preferred_language(monkeypatch):
    monkeypatch.delenv("PYDECK_LANG", raising=False)
    monkeypatch.setattr(i18n.osutil, "system_languages", lambda: ["es-AR", "en-US"])
    assert i18n.set_language() == "es"
    monkeypatch.setattr(i18n.osutil, "system_languages", lambda: ["en-AR", "es-AR"])
    assert i18n.set_language() == "en"
    monkeypatch.setattr(i18n.osutil, "system_languages", lambda: ["de-DE"])
    assert i18n.set_language() == "en"     # no German table: English


def test_switching_language():
    assert i18n.set_language("es") == "es"
    assert tr("Stop") == "Detener"
    assert tr("{running} of {total} running", running=2, total=5) == "2 de 5 corriendo"
    assert i18n.set_language("es_AR") == "es"
    assert i18n.set_language("fr") == "en"
    assert tr("Stop") == "Stop"
