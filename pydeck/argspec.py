"""Read a script's `--help` and turn it into a list of arguments.

The script is never imported or inspected: it is run with `--help` in a
separate process and argparse's output, which has a stable format, is parsed.
If the script does not use argparse (or --help fails), the result is None and
the UI falls back to a free-text field.
"""
from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from . import osutil
from .store import Script
from .supervisor import build_child_env

HELP_TIMEOUT = 12.0
SECTION_RE = re.compile(r"^(positional arguments|options|optional arguments):\s*$", re.M)
ENTRY_RE = re.compile(r"^  (\S.*)$")
# An actual import, not the word showing up in a comment, a string or a path.
IMPORTS_ARGPARSE = re.compile(r"^\s*(?:import\s+(?:[\w.]+\s*,\s*)*argparse\b|from\s+argparse\s+import\b)", re.M)


@dataclass
class Argument:
    name: str                                 # "input" or "--to"
    aliases: list[str] = field(default_factory=list)   # ["-f", "--from"]
    metavar: str = ""
    choices: list[str] = field(default_factory=list)
    required: bool = False
    positional: bool = False
    help: str = ""
    many: bool = False                        # nargs="*" / "+" / "..."

    @property
    def takes_value(self) -> bool:
        return self.positional or bool(self.metavar) or bool(self.choices)


@dataclass
class HelpSpec:
    arguments: list[Argument]
    raw_help: str

    @property
    def positionals(self) -> list[Argument]:
        return [a for a in self.arguments if a.positional]


def uses_argparse(path: str) -> bool:
    """Is it worth running `--help` at all?

    A script that starts a server and does not use argparse ignores `--help`
    and keeps running forever, so the source is checked first: no argparse
    import, nothing is run.
    """
    try:
        source = Path(path).read_text(encoding="utf-8", errors="replace")[:400_000]
    except OSError:
        return False
    return bool(IMPORTS_ARGPARSE.search(source))


def introspect(script: Script, interpreter: str) -> HelpSpec | None:
    """Run `script --help` and parse what it prints. None if that did not work."""
    if not Path(script.path).is_file() or not Path(interpreter).is_file():
        return None
    if not uses_argparse(script.path):
        return None
    cwd = script.cwd if script.cwd and Path(script.cwd).is_dir() else str(Path(script.path).parent)
    try:
        process = subprocess.Popen(
            [interpreter, script.path, "--help"],
            cwd=cwd,
            env=build_child_env(script, interpreter),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            stdin=subprocess.DEVNULL,
            text=True,
            **osutil.spawn_kwargs(),   # own group: if it hangs, the whole tree goes
        )
    except OSError:
        return None
    try:
        stdout, stderr = process.communicate(timeout=HELP_TIMEOUT)
    except subprocess.TimeoutExpired:
        osutil.terminate_tree(process.pid, force=True)
        process.communicate()
        return None
    return parse_help(stdout or stderr)


def parse_help(text: str) -> HelpSpec | None:
    """Turn argparse's `--help` output into structured arguments."""
    if not text or "usage:" not in text.lower():
        return None
    entries = _parse_sections(text)
    usage = _usage_block(text)
    if usage is None:
        return None

    arguments: list[Argument] = []
    seen_flags: set[str] = set()

    for token, required in _usage_items(usage, entries):
        pieces = token.split()
        if not pieces:
            continue
        head = pieces[0]
        if head.startswith("-"):
            entry = entries.get(head)
            if head in seen_flags:
                continue
            aliases = entry.aliases if entry else [head]
            seen_flags.update(aliases)
            if head in ("-h", "--help"):
                continue
            metavar = " ".join(pieces[1:])
            if entry and entry.metavar:
                metavar = entry.metavar
            arguments.append(Argument(
                # The usage line shows the short form (`-o FILE`); the name is the long one.
                name=entry.name if entry else head,
                aliases=aliases,
                metavar="" if metavar.startswith("{") else metavar,
                choices=_choices(metavar) or (entry.choices if entry else []),
                required=required,
                help=entry.help if entry else "",
                many="..." in token,
            ))
        else:
            name = head.strip("{}").split(",")[0] if head.startswith("{") else head
            entry = entries.get(name)
            arguments.append(Argument(
                name=name,
                metavar=name,
                choices=_choices(head) or (entry.choices if entry else []),
                required=required,
                positional=True,
                help=entry.help if entry else "",
                many="..." in token,
            ))

    if not arguments:
        return None
    return HelpSpec(arguments=arguments, raw_help=text.strip())


# ------------------------------------------------------------ parsing internals

def _usage_block(text: str) -> str | None:
    """Join the `usage:` block (it can span several lines) and drop the program name."""
    lines = text.splitlines()
    start = next((i for i, line in enumerate(lines) if line.lower().startswith("usage:")), None)
    if start is None:
        return None
    block = [lines[start][len("usage:"):]]
    for line in lines[start + 1:]:
        if not line.strip() or not line.startswith(" "):
            break
        block.append(line)
    joined = " ".join(part.strip() for part in block)
    return joined.split(" ", 1)[1] if " " in joined else ""


def _usage_items(usage: str, entries: dict[str, Argument]) -> list[tuple[str, bool]]:
    """Cut the usage line into (token, required) pairs. Anything in `[...]` is optional."""
    items: list[tuple[str, bool]] = []
    index, length = 0, len(usage)
    while index < length:
        char = usage[index]
        if char.isspace():
            index += 1
            continue
        if char == "[":
            depth, start = 0, index
            while index < length:
                if usage[index] == "[":
                    depth += 1
                elif usage[index] == "]":
                    depth -= 1
                    if depth == 0:
                        index += 1
                        break
                index += 1
            items.append((usage[start + 1:index - 1].strip(), False))
        else:
            start, depth = index, 0
            while index < length and (depth or not usage[index].isspace()):
                if usage[index] in "{(":
                    depth += 1
                elif usage[index] in "})":
                    depth -= 1
                index += 1
            items.append((usage[start:index], True))
    return _merge_metavars(items, entries)


def _merge_metavars(items: list[tuple[str, bool]], entries: dict[str, Argument]) -> list[tuple[str, bool]]:
    """`--to {A,B}` arrives as two separate tokens: put them back together."""
    merged: list[tuple[str, bool]] = []
    index = 0
    while index < len(items):
        token, required = items[index]
        head = token.split()[0] if token.split() else ""
        entry = entries.get(head)
        needs_value = entry.takes_value if entry else False
        if (head.startswith("-") and len(token.split()) == 1 and needs_value
                and index + 1 < len(items) and items[index + 1][1] == required
                and not items[index + 1][0].startswith("-")):
            merged.append((f"{token} {items[index + 1][0]}", required))
            index += 2
            continue
        merged.append((token, required))
        index += 1
    return merged


def _parse_sections(text: str) -> dict[str, Argument]:
    """Read the argument sections for metavars, choices and descriptions."""
    entries: dict[str, Argument] = {}
    for match in SECTION_RE.finditer(text):
        positional = match.group(1) == "positional arguments"
        body = text[match.end():]
        end = SECTION_RE.search(body)
        if end:
            body = body[:end.start()]
        for invocation, help_text in _section_entries(body):
            argument = _parse_invocation(invocation, help_text, positional)
            if argument is None:
                continue
            for key in (argument.aliases or [argument.name]):
                entries[key] = argument
            entries[argument.name] = argument
    return entries


def _section_entries(body: str) -> list[tuple[str, str]]:
    """Split out each entry; its help text may continue on the following lines."""
    results: list[tuple[str, str]] = []
    invocation: str | None = None
    help_parts: list[str] = []
    for line in body.splitlines():
        if not line.strip():
            continue
        match = ENTRY_RE.match(line)
        if match:
            if invocation is not None:
                results.append((invocation, " ".join(help_parts).strip()))
            content = match.group(1)
            split = re.split(r"\s{2,}", content, maxsplit=1)
            invocation = split[0].strip()
            help_parts = [split[1].strip()] if len(split) > 1 else []
        elif invocation is not None and line.startswith("    "):
            help_parts.append(line.strip())
        else:
            break
    if invocation is not None:
        results.append((invocation, " ".join(help_parts).strip()))
    return results


def _parse_invocation(invocation: str, help_text: str, positional: bool) -> Argument | None:
    if positional:
        name = invocation.split()[0]
        return Argument(name=name.strip("{}").split(",")[0], metavar=name,
                        choices=_choices(name), positional=True, help=help_text)

    aliases, metavar = [], ""
    for piece in invocation.split(", "):
        parts = piece.split(None, 1)
        if not parts or not parts[0].startswith("-"):
            continue
        aliases.append(parts[0])
        if len(parts) > 1 and not metavar:
            metavar = parts[1].strip()
    if not aliases:
        return None
    long_flags = [a for a in aliases if a.startswith("--")]
    return Argument(
        name=long_flags[0] if long_flags else aliases[0],
        aliases=aliases,
        metavar="" if metavar.startswith("{") else metavar,
        choices=_choices(metavar),
        help=help_text,
    )


def _choices(text: str) -> list[str]:
    match = re.fullmatch(r"\{([^{}]*)\}", text.strip()) if text else None
    return [c.strip() for c in match.group(1).split(",") if c.strip()] if match else []


# ------------------------------------------------ to and from the argument line

def parse_values(args: str, spec: HelpSpec) -> dict[str, str | bool]:
    """Spread an existing argument line over the form's fields."""
    values: dict[str, str | bool] = {}
    tokens = osutil.split_args(args)
    by_flag = {alias: arg for arg in spec.arguments for alias in (arg.aliases or [arg.name])
               if not arg.positional}
    positionals = spec.positionals
    next_positional = 0

    index = 0
    while index < len(tokens):
        token = tokens[index]
        argument = by_flag.get(token.split("=", 1)[0]) if token.startswith("-") else None
        if argument is not None:
            if "=" in token:
                values[argument.name] = token.split("=", 1)[1]
            elif argument.takes_value and index + 1 < len(tokens):
                index += 1
                values[argument.name] = tokens[index]
            else:
                values[argument.name] = True
        elif next_positional < len(positionals):
            values[positionals[next_positional].name] = token
            next_positional += 1
        index += 1
    return values


def build_args(values: dict[str, str | bool], spec: HelpSpec) -> str:
    """Build the argument line from the form's values."""
    options: list[str] = []
    positionals: list[str] = []
    for argument in spec.arguments:
        value = values.get(argument.name)
        if value in (None, "", False):
            continue
        # nargs with several values: the text is split into tokens, not quoted whole.
        if argument.many and value is not True:
            parts = osutil.split_args(str(value)) or [str(value)]
        else:
            parts = [str(value)]
        if argument.positional:
            positionals += parts
        elif argument.takes_value:
            options += [argument.name, *parts]
        elif value is True:
            options.append(argument.name)
    return " ".join(osutil.quote_arg(part) for part in options + positionals)
