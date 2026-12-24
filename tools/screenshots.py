"""Render the README images from the real app, offscreen.

    .venv/bin/python tools/screenshots.py

The examples are copied into a throwaway home folder, so paths read
~/projects/… instead of yours, and started for real: the ports, logs and exit
codes in the pictures are what PyDeck actually saw. Needs Pillow (see
requirements-dev.txt) for the shadows and the GIF. Meant for macOS: the window
chrome drawn around the screenshots is a Mac's.
"""
from __future__ import annotations

import os
import random
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "img"
FAKE_HOME = Path(tempfile.mkdtemp(prefix="pydeck-shots-")).resolve()
os.environ["HOME"] = str(FAKE_HOME)
os.environ.pop("PYDECK_HOME", None)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_SCALE_FACTOR"] = "2"
os.environ["PYDECK_LANG"] = "en"
sys.path.insert(0, str(ROOT))

from PIL import Image, ImageDraw, ImageFilter                               # noqa: E402
from PySide6.QtCore import QPointF, QRectF, QSize, Qt                        # noqa: E402
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen              # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget                         # noqa: E402

from pydeck import argspec, config, i18n, icons, osutil                             # noqa: E402
from pydeck.store import Script, ScriptStore                                # noqa: E402
from pydeck.supervisor import Supervisor                                    # noqa: E402
from pydeck.ui import main_window as mw                                     # noqa: E402
from pydeck.ui.args_dialog import ArgsDialog                                # noqa: E402
from pydeck.ui.settings_dialog import SettingsDialog                        # noqa: E402
from pydeck.ui.theme import DARK, LIGHT                                     # noqa: E402

SCALE = 2          # QT_SCALE_FACTOR: everything is rendered at retina resolution
BAR = 28           # height of the drawn title bar, in points
GIF_WIDTH = 1000   # the GIF is scaled down to this; the stills stay at 2x
FRAME_INTERVAL = 0.08

app = QApplication([])
i18n.set_language("en")


# ------------------------------------------------------------------ the scene

def free_port(preferred: int) -> int:
    with socket.socket() as probe:
        try:
            probe.bind(("127.0.0.1", preferred))
            return preferred
        except OSError:
            probe.bind(("127.0.0.1", 0))
            return probe.getsockname()[1]


def setup_projects() -> dict[str, Path]:
    """Lay the examples out the way someone's projects folder would look."""
    folders = {"api_server.py": "shop", "worker.py": "shop", "convert.py": "tools", "static_site.py": "site"}
    paths = {}
    for name, folder in folders.items():
        target = FAKE_HOME / "projects" / folder
        target.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / "examples" / name, target / name)
        paths[name] = target / name
    shutil.copy(ROOT / "examples" / "people.csv", FAKE_HOME / "projects" / "tools" / "people.csv")
    (FAKE_HOME / "projects" / "site" / "index.html").write_text("<h1>static_site.py</h1>\n")
    # The shop project gets a venv of its own, so PyDeck has one to detect.
    subprocess.run([config.default_interpreter(), "-m", "venv", "--without-pip",
                    str(FAKE_HOME / "projects" / "shop" / ".venv")], check=True)
    return paths


class Traffic(threading.Thread):
    """Real requests to the example API while `active` is set, so its log fills up."""

    def __init__(self, port: int) -> None:
        super().__init__(daemon=True)
        self.port = port
        self.active = threading.Event()

    def run(self) -> None:
        while True:
            if self.active.is_set():
                path = random.choice(["/api/orders", "/api/orders", "/api/health", "/"])
                try:
                    urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}", timeout=1).read()
                except OSError:
                    pass
            time.sleep(random.uniform(0.12, 0.3))


def pump(seconds: float) -> None:
    """Let Qt run (timers, polling, log tailing) for a while."""
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.02)


def make_window(store: ScriptStore, supervisor: Supervisor, theme: dict, exit_codes: dict) -> mw.MainWindow:
    mw.colors = lambda _appearance: theme
    settings = config.Settings()
    settings.appearance = "dark" if theme is DARK else "light"
    window = mw.MainWindow(store, supervisor, settings)
    window._offer_args = lambda _script: None      # the real one opens a modal dialog
    window._open_url = lambda _url: None
    window.exit_codes.update(exit_codes)
    # On a Mac the menu bar lives at the top of the screen; offscreen it would be
    # drawn inside the window.
    window.menuBar().hide()
    window.resize(1060, 660)
    window.show()
    return window


# --------------------------------------------------------------- the pictures

def chrome(content: QImage, title: str, dark: bool) -> QImage:
    """Put a Mac title bar on top of a grabbed window."""
    content.setDevicePixelRatio(1)
    width, height, bar = content.width(), content.height(), BAR * SCALE
    image = QImage(width, height + bar, QImage.Format_ARGB32_Premultiplied)
    image.fill(QColor("#2b2f38" if dark else "#e6e6e9"))
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(Qt.NoPen)
    for index, color in enumerate(("#ff5f57", "#febc2e", "#28c840")):
        painter.setBrush(QColor(color))
        painter.drawEllipse(QPointF((20 + index * 20) * SCALE, bar / 2), 6 * SCALE, 6 * SCALE)
    font = QFont()
    font.setPixelSize(13 * SCALE)
    font.setWeight(QFont.DemiBold)
    painter.setFont(font)
    painter.setPen(QColor("#c3c8d2" if dark else "#3b3e46"))
    painter.drawText(QRectF(0, 0, width, bar), Qt.AlignCenter, title)
    painter.setPen(QPen(QColor("#15171c" if dark else "#c8c8cd"), SCALE))
    painter.drawLine(0, bar - SCALE // 2, width, bar - SCALE // 2)
    painter.drawImage(0, bar, content)
    painter.end()
    return image


def to_pil(image: QImage) -> Image.Image:
    image = image.convertToFormat(QImage.Format_RGBA8888)
    return Image.frombuffer("RGBA", (image.width(), image.height()), bytes(image.constBits()),
                            "raw", "RGBA", image.bytesPerLine(), 1).copy()


def framed(window: Image.Image, dark: bool) -> Image.Image:
    """Round the corners and drop a soft shadow, on a transparent background."""
    radius, margin, drop = 10 * SCALE, 40 * SCALE, 12 * SCALE
    width, height = window.size
    mask = Image.new("L", window.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, width - 1, height - 1), radius, fill=255)
    outline = ImageDraw.Draw(window)
    outline.rounded_rectangle((0, 0, width - 1, height - 1), radius,
                              outline=(0, 0, 0, 150) if dark else (0, 0, 0, 55), width=SCALE)
    window.putalpha(mask)

    canvas = Image.new("RGBA", (width + 2 * margin, height + 2 * margin), (0, 0, 0, 0))
    shadow = Image.new("L", canvas.size, 0)
    ImageDraw.Draw(shadow).rounded_rectangle(
        (margin, margin + drop, margin + width, margin + height + drop), radius, fill=120)
    shadow = shadow.filter(ImageFilter.GaussianBlur(18 * SCALE))
    black = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    black.putalpha(shadow)
    canvas = Image.alpha_composite(canvas, black)
    canvas.alpha_composite(window, (margin, margin))
    return canvas


def save_still(widget: QWidget, title: str, dark: bool, name: str) -> None:
    image = framed(to_pil(chrome(widget.grab().toImage(), title, dark)), dark)
    image.save(OUT / name, optimize=True)
    print(f"✓ docs/img/{name}  {image.width}×{image.height}")


def centre_of(widget: QWidget, window: QWidget) -> tuple[int, int]:
    """Where a widget's centre lands in a chromed grab of `window`, in pixels."""
    point = widget.mapTo(window, widget.rect().center())
    return point.x() * SCALE, point.y() * SCALE + BAR * SCALE


def draw_cursor(frame: Image.Image, position: tuple[float, float], pressed: bool) -> None:
    x, y = position
    draw = ImageDraw.Draw(frame)
    if pressed:
        ring = 15 * SCALE
        draw.ellipse((x - ring, y - ring, x + ring, y + ring), outline=(91, 140, 255), width=3 * SCALE)
    arrow = [(0, 0), (0, 17), (4.2, 13.2), (7, 19.5), (9.8, 18.3), (7.1, 12.2), (12.5, 12.2)]
    points = [(x + px * SCALE * 1.1, y + py * SCALE * 1.1) for px, py in arrow]
    draw.polygon(points, fill=(255, 255, 255), outline=(20, 20, 20), width=max(1, SCALE))


class Recorder:
    """Grabs the window over and over, with a fake mouse pointer on top."""

    def __init__(self, window: mw.MainWindow) -> None:
        self.window = window
        self.frames: list[Image.Image] = []
        self.stamps: list[float] = []
        self.cursor = (620.0 * SCALE, 420.0 * SCALE)

    def _frame(self, pressed: bool = False) -> None:
        # Browsers stretch GIF delays under 20 ms to 100 ms, so frames faster
        # than ~12 fps would play back in slow motion. Pressed frames always count.
        app.processEvents()
        if not pressed and self.stamps and time.time() - self.stamps[-1] < FRAME_INTERVAL:
            time.sleep(0.01)
            return
        frame = to_pil(chrome(self.window.grab().toImage(), "PyDeck", dark=True)).convert("RGB")
        draw_cursor(frame, self.cursor, pressed)
        self.frames.append(frame)
        self.stamps.append(time.time())

    def hold(self, seconds: float) -> None:
        end = time.time() + seconds
        while time.time() < end:
            self._frame()
            time.sleep(0.03)

    def move_to(self, target: tuple[float, float], seconds: float = 0.8) -> None:
        start, begin = self.cursor, time.time()
        while (elapsed := time.time() - begin) < seconds:
            t = elapsed / seconds
            ease = t * t * (3 - 2 * t)
            self.cursor = (start[0] + (target[0] - start[0]) * ease, start[1] + (target[1] - start[1]) * ease)
            self._frame()
        self.cursor = target

    def click(self, action) -> None:
        self._frame(pressed=True)
        action()
        self._frame(pressed=True)

    def wait_for(self, condition, timeout: float = 6.0) -> None:
        end = time.time() + timeout
        while not condition() and time.time() < end:
            self._frame()

    def save(self, name: str) -> None:
        height = round(self.frames[0].height * GIF_WIDTH / self.frames[0].width)
        small = [f.resize((GIF_WIDTH, height), Image.LANCZOS) for f in self.frames]
        # One palette for every frame keeps the colours still, so only what
        # actually changes ends up in each frame's delta.
        palette = small[len(small) // 2].quantize(colors=255, method=Image.Quantize.MEDIANCUT)
        frames = [f.quantize(palette=palette, dither=Image.Dither.NONE) for f in small]
        durations = [max(40, int((b - a) * 1000)) for a, b in zip(self.stamps, self.stamps[1:])] + [2500]
        frames[0].save(OUT / name, save_all=True, append_images=frames[1:], duration=durations,
                       loop=0, optimize=True, disposal=1)
        size = (OUT / name).stat().st_size // 1024
        print(f"✓ docs/img/{name}  {GIF_WIDTH}×{height}, {len(frames)} frames, {size} KB")


# ------------------------------------------------------------------------ run

def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    paths = setup_projects()
    api_port, site_port = free_port(8000), free_port(8080)

    interpreter = config.default_interpreter()
    api = Script.from_path(str(paths["api_server.py"]), interpreter)
    api.args = f"--port {api_port}"
    worker = Script.from_path(str(paths["worker.py"]), interpreter)
    convert = Script.from_path(str(paths["convert.py"]), interpreter)
    site = Script.from_path(str(paths["static_site.py"]), interpreter)
    site.args = f"--port {site_port}"

    store = ScriptStore()
    store.scripts = [api, worker, convert, site]
    store.save()
    supervisor = Supervisor()
    traffic = Traffic(api_port)
    traffic.start()

    icon = icons.app_icon(1024).pixmap(QSize(256, 256)).toImage()
    icon.save(str(OUT / "icon.png"))
    print("✓ docs/img/icon.png")

    # The opening state: the worker has been running a while, the converter
    # was started without its arguments and failed.
    window = make_window(store, supervisor, DARK, {})
    window.select_script(api.id)
    supervisor.start(worker)
    supervisor.start(convert)
    pump(4)

    # --- the GIF: start the API, watch its port show up, stop it again.
    card = window.cards[api.id]
    recorder = Recorder(window)
    recorder.hold(0.8)
    recorder.move_to(centre_of(card.play_button, window), 0.9)
    recorder.click(lambda: window.start_script(api.id))
    traffic.active.set()
    recorder.wait_for(lambda: card.web_badge.isVisible())
    recorder.hold(0.6)
    recorder.move_to(centre_of(card.web_badge, window), 0.8)
    recorder.hold(2.2)
    recorder.move_to(centre_of(card.stop_button, window), 0.7)
    traffic.active.clear()
    recorder.click(lambda: supervisor.stop(api.id))
    recorder.wait_for(lambda: not supervisor.is_running(api.id))
    recorder.hold(1.2)
    recorder.save("demo.gif")
    exit_codes = dict(window.exit_codes)
    exit_codes.pop(api.id, None)

    # --- the stills: the API running again, with a fresh log.
    api.log_path.unlink(missing_ok=True)
    supervisor.start(api)
    traffic.active.set()
    pump(3.5)          # short enough that the launch line, with its venv path, stays in view
    traffic.active.clear()
    pump(1.5)

    osutil.opens_at_login = lambda: True       # only in the picture
    spec = argspec.introspect(convert, convert.interpreter)
    half_filled = replace(convert, args="--to json --pretty people.csv")
    for theme, dark, suffix in ((DARK, True, "dark"), (LIGHT, False, "light")):
        still = make_window(store, supervisor, theme, exit_codes)
        still.select_script(api.id)
        pump(1.5)
        save_still(still, "PyDeck", dark, f"main-{suffix}.png")

        dialog = ArgsDialog(half_filled, spec, still, offer_start=True)
        dialog.resize(640, 560)
        dialog.show()
        pump(0.5)
        save_still(dialog, "Arguments · convert.py", dark, f"arguments-{suffix}.png")
        dialog.close()

        dialog = SettingsDialog(still.settings, store, still.updater, still.sync, still)
        dialog.show()
        pump(0.3)
        save_still(dialog, "Settings", dark, f"settings-{suffix}.png")
        dialog.close()

    supervisor.stop_all()
    supervisor.wait_for_all_stopped(10)
    shutil.rmtree(FAKE_HOME, ignore_errors=True)


if __name__ == "__main__":
    main()
