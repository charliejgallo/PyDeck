"""Shared test setup.

Every test runs against a throwaway PYDECK_HOME, so your real script list is
never touched, and Qt runs offscreen, so no window ever shows up. The scripts
the tests launch are real processes, run with the same Python as the tests.
"""
from __future__ import annotations

import os
import sys
import tempfile
import textwrap
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["PYDECK_HOME"] = tempfile.mkdtemp(prefix="pydeck-tests-")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest                                     # noqa: E402
from PySide6.QtWidgets import QApplication        # noqa: E402

from pydeck import i18n                           # noqa: E402
from pydeck.store import Script                   # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def english():
    """Tests read English strings; a test that switches language gets reset."""
    i18n.set_language("en")
    yield
    i18n.set_language("en")


@pytest.fixture
def write_script(tmp_path):
    """Write a Python file into a temp folder and return it as a PyDeck Script."""
    def _write(name: str, source: str) -> Script:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(textwrap.dedent(source), encoding="utf-8")
        return Script.from_path(str(path), sys.executable)
    return _write
