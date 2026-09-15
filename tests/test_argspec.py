"""Reading argparse's --help, and going between an argument line and the form."""
from __future__ import annotations

import argparse

import pytest

from pydeck import osutil
from pydeck.argspec import build_args, introspect, parse_help, parse_values, uses_argparse

# Real output of a converter script, including the wrapped usage line.
CONVERT_HELP = """\
usage: convert_device.py [-h] --to {Base64,Hex,Pronto,Raw,Tuya}
                         [--from {Base64,Hex,Pronto,Raw,Tuya}]
                         input output

Rewrites every IR code inside a device file from one encoding to another.

positional arguments:
  input
  output

options:
  -h, --help            show this help message and exit
  --to {Base64,Hex,Pronto,Raw,Tuya}
  --from {Base64,Hex,Pronto,Raw,Tuya}
                        override the source encoding (default: the file's
                        commandsEncoding)
"""


def by_name(spec):
    return {argument.name: argument for argument in spec.arguments}


def test_a_real_help_text_is_read_correctly():
    args = by_name(parse_help(CONVERT_HELP))
    assert list(args) == ["--to", "--from", "input", "output"]
    assert args["--to"].required and args["--to"].choices == ["Base64", "Hex", "Pronto", "Raw", "Tuya"]
    assert not args["--from"].required
    assert args["--from"].help.startswith("override the source encoding")
    assert args["input"].positional and args["input"].required


def test_whatever_this_python_version_prints_is_understood():
    # Built with the running argparse, so a change in its formatter shows up here.
    parser = argparse.ArgumentParser(prog="tool.py")
    parser.add_argument("source", help="where to read from")
    parser.add_argument("-o", "--output", metavar="FILE", help="where to write")
    parser.add_argument("--mode", choices=["fast", "safe"], required=True)
    parser.add_argument("--tags", nargs="+", help="one or more tags")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = by_name(parse_help(parser.format_help()))

    assert args["source"].positional and args["source"].required
    assert args["source"].help == "where to read from"
    assert args["--output"].aliases == ["-o", "--output"] and args["--output"].metavar == "FILE"
    assert args["--mode"].required and args["--mode"].choices == ["fast", "safe"]
    assert args["--tags"].many
    assert not args["--verbose"].takes_value


def test_the_argument_line_survives_a_round_trip(tmp_path):
    spec = parse_help(CONVERT_HELP)
    values = {
        "--to": "Tuya",
        "input": str(tmp_path / "my codes" / "in.json"),
        "output": str(tmp_path / "out.json"),
    }
    line = build_args(values, spec)
    assert parse_values(line, spec) == values
    assert osutil.split_args(line)[:2] == ["--to", "Tuya"]


@pytest.mark.parametrize("source, expected", [
    ("import argparse\n", True),
    ("import os, argparse\n", True),
    ("from argparse import ArgumentParser\n", True),
    ("def main():\n    import argparse\n", True),
    ("# argparse would be nice here some day\n", False),
    ("print('argparse')\n", False),
    ("import argparse_extras\n", False),
])
def test_only_a_real_argparse_import_counts(tmp_path, source, expected):
    script = tmp_path / "script.py"
    script.write_text(source)
    assert uses_argparse(str(script)) is expected


def test_a_script_without_argparse_is_never_run(tmp_path):
    marker = tmp_path / "it-ran.txt"
    server = tmp_path / "server.py"
    # A server ignores --help and would run forever; it must not even be started.
    server.write_text(f"open({str(marker)!r}, 'w').close()\nimport time\ntime.sleep(60)\n")
    assert not uses_argparse(str(server))

    from pydeck.store import Script
    import sys
    assert introspect(Script.from_path(str(server), sys.executable), sys.executable) is None
    assert not marker.exists()


def test_introspect_reads_a_real_script(write_script):
    import sys
    script = write_script("tool.py", """
        import argparse
        parser = argparse.ArgumentParser()
        parser.add_argument("input")
        parser.add_argument("--to", choices=["json", "csv"], required=True)
        parser.parse_args()
    """)
    spec = introspect(script, sys.executable)
    assert spec is not None
    assert [a.name for a in spec.arguments] == ["--to", "input"]
