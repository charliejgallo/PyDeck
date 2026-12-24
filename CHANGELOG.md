# Changelog

Newest first. Versions are git tags; the release notes on GitHub are the
section of this file for that tag. What is under Unreleased is on `main` and
not yet in a release.

## v1.2.0 — 2026-12-24

Your list, backed up and on all your computers.

- **Backup**, in the settings: one file with your scripts, how each one runs
  and PyDeck's settings. Restoring it adds to your list or replaces it, shows
  first what is in it, and keeps your list as it was in `before-restore.json`.
  If any script has environment variables, which may hold passwords, it asks
  whether to include them.
- **The same list on several computers**, through a folder in Dropbox or
  anything else that syncs. What you add, change or remove on one reaches the
  others; the latest change to each script wins. Each computer keeps its own
  Python, environment variables and automatic start, so nothing starts twice.
- Paths are saved relative to Dropbox or the home folder, so both work between
  a Mac and a PC.
- The settings are split into pages.

## v1.1.0 — 2026-12-24

Settings, updates from inside the app, and a review of everything after three
months of daily use.

### New

- **Settings** (⌘, or the gear): open at login, with or without the window;
  show or hide the menu bar / tray icon and, on a Mac, the Dock icon; light or
  dark; language; what to do with running scripts when quitting; default
  Python; notifications; and how much the logs take up.
- **Updates from inside PyDeck.** Once a day it asks GitHub for the latest
  release (it can be turned off) and shows a button if there is a newer one.
  Installing takes one click and your scripts keep running through it. The
  download is checked against the SHA-256 GitHub publishes, and the previous
  version is kept in the data folder, under `updates/previous`. To get this
  version you still have to download it by hand.
- **After the computer restarts**, PyDeck can start the scripts that were
  running. Off by default.
- **About PyDeck**, with the credits and links to the project.
- The window follows the system when it changes between light and dark.
- `.pyw` files can be added too.

### Fixed

- **A damaged script list lost everything.** If `scripts.json` was cut short,
  PyDeck started empty and the next change overwrote it. Writes can no longer
  be cut short, there is a backup, and it is used.
- **Stop left a process behind** if the script ended at once but a child of its
  ignored the signal. A stop now ends when the whole tree has.
- **Scripts could not find Homebrew's programs** (`ffmpeg`, `node`…) under
  PyDeck while they did in a terminal: macOS gives apps a much shorter `PATH`.
- **Two PyDecks at once** overwrote each other's list of running scripts. The
  second one now just shows the first one's window.
- A script failing while another one's dialog was open raised an error.
- Editing the path of a running script made PyDeck lose track of it when it was
  reopened.
- Any crash was taken for "missing arguments" if an earlier run had that error.
- Restarting a script no longer freezes the window until it has stopped.
- Logs are rotated at 8 MB while the script runs, not only when it starts, and
  are deleted along with their script. On Windows, clearing the log of a
  running script left a hole of zeros in it.
- Accents, emoji and colour codes split between two reads came out garbled.
- CPU and memory include the script's child processes, which is where a
  server's work is — and, on Windows, any script that runs in a venv.
- The badge prefers the port the script printed a link to, and never leads to
  another machine.
- Messages in the status bar disappeared within a second.
- Scripts no longer inherit PyInstaller's own variables or, on Windows, its DLL
  folder.
- PyDeck does less while its window is closed.

### Changed

- The language moved from the *File* menu to the settings.
- Dependencies are pinned to the exact versions v1.0.0 was built and tested
  with (PySide6 6.11.2, psutil 7.2.2, PyInstaller 6.22.3), so later builds
  don't silently pick up new releases. Packaging now installs
  `requirements-build.txt`.

## v1.0.0 — 2026-09-14

The first public release, for macOS and Windows.

- **One list for all your scripts.** Add `.py` files from a file dialog or by
  dropping them on the window; the list is kept between sessions.
- **Play and stop that really stop.** Stop ends the whole process tree, so a
  server's reloader and workers go with it. On macOS a script gets `SIGTERM`
  and, six seconds later, `SIGKILL`.
- **Web servers are spotted** from the sockets the process (or any of its
  children) listens on, and a `web :port ↗` badge opens them in the browser.
  If the script prints its URL, the badge links to that exact address.
- **Live logs** for every script, tailed from a file on disk. Output is
  captured as UTF-8 on every system, so a script that prints accents, arrows or
  emoji doesn't crash under PyDeck on Windows.
- **A form for the arguments.** When a script dies from argparse's "the
  following arguments are required", PyDeck offers a form built from its
  `--help`: drop-downs for fixed choices, file and folder pickers, and no
  starting until the required fields are filled. `--help` is only run on
  scripts that actually import argparse, so a server is never started by
  accident.
- **Scripts outlive PyDeck.** Quitting leaves them running and the next launch
  adopts them again, checking each process's start time so a recycled PID is
  never mistaken for the original.
- **A venv per script**, found automatically next to the script or up to three
  folders above it, and activated for it.
- **A menu bar / tray icon** to start and stop scripts without the window.
- **English and Spanish**, following the system or chosen in *File → Language*.
- Tests run on macOS and on Windows in CI, and each release is built there.

On Windows, stop is always a forced kill: Windows has no signal a script can
catch to shut down cleanly.
