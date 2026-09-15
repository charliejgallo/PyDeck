# Changelog

Newest first. Versions are git tags; the release notes on GitHub are the
section of this file for that tag. What is under Unreleased is on `main` and
not yet in a release.

## Unreleased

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
