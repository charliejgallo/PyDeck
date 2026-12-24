<p align="center">
  <img src="docs/img/icon.png" width="96" alt="PyDeck's icon: three stacked cards with a play sign">
</p>

<h1 align="center">PyDeck</h1>

<p align="center">
  Your Python scripts in one window, each with a play and a stop button.<br>
  For macOS and Windows.
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/main-dark.png">
    <img src="docs/img/main-light.png" width="860" alt="PyDeck with four scripts: an API server running with a web :8000 badge, a worker running, a converter that failed with code 2 and a static site stopped. The API's live log fills the right-hand pane.">
  </picture>
</p>

If you write small Python programs — an API you are working on, a Telegram bot,
a scraper, a job that syncs something every minute — you probably know the
routine: a terminal tab per script, a `Ctrl+C` that leaves a worker behind, and
a `lsof -i :8000` to find out what is still holding the port.

PyDeck keeps those scripts in one list. You add them once. Then each one starts
and stops with a button, its output streams into the window, and anything that
opens a port gets a badge that takes you to it in the browser. Stopping a
script stops everything it started, and quitting PyDeck doesn't: your scripts
keep running and PyDeck picks them up again when it reopens.

## Demo

<p align="center">
  <img src="docs/img/demo.gif" width="860" alt="The API server is started with the play button; a few seconds later the web :8000 badge appears and its requests scroll through the log. Then the stop button ends it and its dot goes grey.">
</p>

The API server is started, PyDeck finds the port it listens on and shows the
badge, its log scrolls by, and the stop button ends it. Everything in these
images is the real app running the scripts in [`examples/`](examples) — see
[`tools/screenshots.py`](tools/screenshots.py).

## What it does

**One list.** Add `.py` files from a file dialog or drop them on the window.
The list, with each script's settings, is kept between sessions.

**A stop that really stops.** Stop ends the script's whole process tree, so a
server's auto-reloader and its workers go with it. On macOS the script first
gets `SIGTERM`, to shut down cleanly, and six seconds later `SIGKILL`.

**Web servers are spotted.** PyDeck looks at the TCP ports the script — or any
process it started — is listening on, and shows a `web :8000 ↗` badge that
opens it. If the script prints its own URL, the badge links to exactly that.

**Live logs.** Every script's output (stdout and stderr) goes to a file and
streams into the right-hand pane, with ANSI colours stripped and progress bars
kept readable.

**Scripts outlive PyDeck.** Close the window and PyDeck stays in the menu bar
(the system tray on Windows). Quit it and your scripts keep running; the next
launch adopts them again, with their uptime and their logs. Before adopting a
process PyDeck checks its start time, so a PID the system has since handed to
another program is never mistaken for yours.

**A venv per script.** When you add a script, PyDeck looks for `.venv`, `venv`
or `env` next to it and up to three folders above, and runs it with that
interpreter, activated. Interpreter, arguments, working folder and environment
variables can all be changed per script.

**A form for the arguments.** A script that needs arguments fails the first
time you press play. PyDeck notices argparse's error and offers a form built
from the script's `--help`: a drop-down for fixed choices, *Browse…* for files
and folders, and no *Save and start* until the required fields are filled. It
is always at hand in `⋯ → Arguments…` too.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/arguments-dark.png">
    <img src="docs/img/arguments-light.png" width="520" alt="The arguments form for convert.py: --to as a drop-down set to json, --pretty ticked, input set to people.csv, and output still empty, so the form says Still missing: output and Save and start is disabled.">
  </picture>
</p>

To get those arguments PyDeck runs `script.py --help`, which is only safe for
scripts that use argparse: a server that doesn't would ignore the flag and
start. So it first reads the source and only runs `--help` if the script
actually imports argparse; otherwise you get a plain text field.

**It fits in.** PyDeck can open when you log in, without its window, live only
in the menu bar or only in the Dock, and start the scripts that were running
when the computer restarted. Light or dark, in English or Spanish, following
the system unless you say otherwise.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/settings-dark.png">
    <img src="docs/img/settings-light.png" width="460" alt="The settings, on their General page: open at login, menu bar and Dock icons, appearance and language. The other pages are Scripts, Backup and Updates.">
  </picture>
</p>

**Your list travels.** Save it, with how each script runs and PyDeck's
settings, to a backup file and restore it on any computer. Or pick a folder in
Dropbox, or anything else that syncs, on each of your computers, and they all
keep the same list. The scripts themselves have to be on each one: PyDeck looks
for them in the same place inside Dropbox or your home folder.

**It updates itself.** Once a day it asks GitHub whether there is a newer
version — nothing else is sent, and it can be turned off — and if there is, one
click installs it. Your scripts keep running through the update.

## Download

From the [releases page](https://github.com/charliejgallo/PyDeck/releases):

| | |
|---|---|
| `PyDeck-macOS.zip` | macOS 13 or newer, Apple Silicon |
| `PyDeck-windows.zip` | Windows 10 or 11, 64-bit |

Neither build is signed with a paid developer certificate, so the system will
be suspicious the first time:

- **macOS**: unzip, move `PyDeck.app` to Applications, then right-click it and
  choose **Open**. If macOS still refuses, open *System Settings → Privacy &
  Security* and click **Open Anyway**.
- **Windows**: unzip anywhere and run `PyDeck.exe`. If SmartScreen says it
  protected your PC, click **More info → Run anyway**.

PyDeck brings its own Python to run itself, but **your scripts run with a
Python installed on your machine** (or their venv's). If you don't have one,
install it from [python.org](https://www.python.org/downloads/).

## Run it from source

Python 3.10 or newer.

```bash
git clone https://github.com/charliejgallo/PyDeck.git
cd PyDeck
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python run.py
```

On Windows the last two lines are `.venv\Scripts\pip install -r requirements.txt`
and `.venv\Scripts\python run.py`.

To try it without your own scripts, add the ones in [`examples/`](examples).

## Build the app yourself

PyInstaller does not cross-compile: the macOS app is built on a Mac and the
Windows one on Windows.

| | |
|---|---|
| macOS | `./build_app.sh` → `dist/PyDeck.app` and `dist/PyDeck-macOS.zip` |
| Windows | double-click `build_app.bat` → `dist\PyDeck\PyDeck.exe` and `dist\PyDeck-windows.zip` |

Both scripts create the venv and install what they need the first time.
Without either machine at hand, the [CI workflow](.github/workflows/ci.yml)
builds both on every push to `main`: they are attached to each run as
artifacts.

## macOS and Windows

Everything works the same on both, with one difference worth knowing: **on
Windows, stop is a forced kill.** Windows has no equivalent of `SIGTERM` that a
script can catch without a console, so PyDeck ends the process tree outright,
children first. A script that saves its state on shutdown won't get the chance
there.

| | macOS | Windows |
|---|---|---|
| Data folder | `~/Library/Application Support/PyDeck/` | `%APPDATA%\PyDeck\` |
| Stop | `SIGTERM` to the process group, `SIGKILL` 6 s later | the process tree is terminated |
| Icon | in the menu bar | in the system tray |

The data folder holds `scripts.json` (the list, with a `.bak`), `state.json`
(what is running, for adopting it later), `settings.json`, one log per script
in `logs/`, rotated at 8 MB, and the version before the last update in
`updates/previous`. Set `PYDECK_HOME` to another folder to run an
instance that doesn't touch your list.

## How it works

A few details, for the curious and for whoever touches the code.

- **Launching.** Scripts run with `python -u` and `PYTHONUNBUFFERED=1`, so output
  arrives line by line, and with `PYTHONIOENCODING=utf-8`: written to a file on
  Windows, Python's output would otherwise be cp1252, and a script that prints an
  arrow or an emoji would crash under PyDeck while working fine in a terminal.
  On macOS each script gets a session of its own
  (`start_new_session`); that is what lets it outlive PyDeck and what lets
  `killpg` take the whole tree down. Windows children already outlive their
  parent; there they need `CREATE_NO_WINDOW`, or every script would open a
  console window.
- **Watching.** Once a second [psutil](https://github.com/giampaolo/psutil)
  reads each script's CPU and memory, and every few seconds the listening
  sockets of the script and all its children. At the same time the new part of
  the log is searched for `http://` URLs, which is where the badge's exact link
  comes from.
- **The frozen app.** PyInstaller puts variables like `DYLD_LIBRARY_PATH` into
  the app's environment. Passed on, they would make your scripts load the
  bundle's libraries instead of their own, so they are removed before each
  launch.
- **PATH.** macOS starts apps with a `PATH` of four system folders. Homebrew's
  and `~/.local/bin` are added for your scripts, as a terminal would have them.
- **Updating.** The download is compared with the SHA-256 digest in GitHub's
  release data and unpacked next to the logs. Then a small shell or PowerShell
  script waits for PyDeck to quit, swaps the app, puts the old one back if
  anything fails, and opens it. Neither build is signed with a developer
  certificate, so what vouches for an update is GitHub: its HTTPS and its
  digest.
- **One list, several computers.** The shared file holds each script's path,
  name, arguments and working folder, with the time of its last change, and
  removals with theirs; the newest wins, script by script. What depends on the
  computer never leaves it: the Python, the environment variables and the
  automatic start, or a bot would run on two of them at once. A shared file
  that cannot be read is left alone, never written over: it may still be
  arriving.
- **Opening at login** is a LaunchAgent on a Mac and an entry in the user's
  `Run` registry key on Windows. Both are gone when you turn it off.
- **Arguments on Windows.** `shlex.split` in POSIX mode eats backslashes —
  `C:\Users\me` comes out as `C:Usersme` — so arguments are split and quoted
  with each system's rules. A test sends a path with spaces and backslashes
  through a real process on both systems.
- **Everything OS-specific** lives in [`pydeck/osutil.py`](pydeck/osutil.py);
  the rest of the code never asks which system it runs on.

| File | What it does |
|---|---|
| [`pydeck/supervisor.py`](pydeck/supervisor.py) | starts, watches, stops and adopts the processes |
| [`pydeck/portable.py`](pydeck/portable.py) | backups, and the list shared by several computers |
| [`pydeck/updater.py`](pydeck/updater.py) | looks for a new version, downloads, checks and installs it |
| [`pydeck/single.py`](pydeck/single.py) | keeps it to one PyDeck at a time |
| [`pydeck/argspec.py`](pydeck/argspec.py) | reads a script's `--help` into a list of arguments |
| [`pydeck/osutil.py`](pydeck/osutil.py) | everything that differs between macOS and Windows |
| [`pydeck/store.py`](pydeck/store.py) | the script list and how it is saved |
| [`pydeck/i18n.py`](pydeck/i18n.py) | the English strings' Spanish translations |
| [`pydeck/icons.py`](pydeck/icons.py) | every icon, drawn with QPainter — no image files |
| [`pydeck/ui/`](pydeck/ui) | the main window, script cards, log pane and dialogs |

## Development

```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest
```

The tests launch real processes — servers in child processes, a script that
ignores `SIGTERM`, one that is adopted by a second supervisor — and the script
that installs an update, on a stand-in for the app. They run on macOS and
Windows in CI. One of them parses the code for every string passed to
`tr()` and fails if it has no Spanish translation.

Dependencies are pinned to exact versions, so a build made a year from now
comes out the same as today's instead of picking up whatever was released in
between. There are three files: `requirements.txt` to run the app,
`requirements-build.txt` to package it, `requirements-dev.txt` for everything.
Upgrading is a deliberate change: bump the versions there, and CI tests the
result on both systems before anything is released.

The images in this README come from `.venv/bin/python tools/screenshots.py`,
which runs the examples in a throwaway home folder and captures the real
windows offscreen.

## Credits

Made by [Charlie Gallo](https://github.com/charliejgallo) and
[Claude](https://claude.com/claude-code), Anthropic's AI model.

## License

MIT — see [LICENSE](LICENSE). PyDeck uses [Qt](https://www.qt.io) through
PySide6, under the LGPL.

Not related to [pydeck](https://pydeck.gl), the deck.gl bindings for Python.
