"""Draws the app icons from pydeck/icons.py.

- PyDeck.icns for macOS (needs `iconutil`, which only exists there).
- PyDeck.ico for Windows (pure Python: it can be made on any system).
"""
from __future__ import annotations

import os
import shutil
import struct
import subprocess
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).parent))

from PySide6.QtCore import QBuffer, QSize           # noqa: E402
from PySide6.QtGui import QGuiApplication, QIcon    # noqa: E402

from pydeck import icons                            # noqa: E402

ICONSET = Path("build/PyDeck.iconset")
ICNS = Path("PyDeck.icns")
ICO = Path("PyDeck.ico")
ICO_SIZES = (16, 24, 32, 48, 64, 128, 256)


def _png_bytes(icon: QIcon, size: int) -> bytes:
    buffer = QBuffer()
    buffer.open(QBuffer.WriteOnly)
    icon.pixmap(QSize(size, size)).save(buffer, "PNG")
    return bytes(buffer.data())


def write_ico(icon: QIcon, target: Path) -> None:
    """Write a multi-size .ico with PNG images inside (the Vista+ format).

    Qt can write .ico, but only at one resolution, and Windows picks a
    different size depending on where the icon shows (taskbar, Explorer, alt-tab).
    """
    images = [(size, _png_bytes(icon, size)) for size in ICO_SIZES]
    offset = 6 + 16 * len(images)
    entries = b""
    blobs = b""
    for size, data in images:
        # In the ICO format a size of 256 is stored as 0.
        entries += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
        blobs += data
    target.write_bytes(struct.pack("<HHH", 0, 1, len(images)) + entries + blobs)


def write_icns(icon: QIcon) -> bool:
    if not shutil.which("iconutil"):
        return False
    if ICONSET.exists():
        shutil.rmtree(ICONSET)
    ICONSET.mkdir(parents=True)
    for size in (16, 32, 128, 256, 512):
        for scale, suffix in ((1, ""), (2, "@2x")):
            pixels = size * scale
            icon.pixmap(QSize(pixels, pixels)).save(str(ICONSET / f"icon_{size}x{size}{suffix}.png"))
    subprocess.run(["iconutil", "-c", "icns", str(ICONSET), "-o", str(ICNS)], check=True)
    return True


def main() -> int:
    QGuiApplication([])
    icon = icons.app_icon(1024)

    # Plain ASCII on purpose: a Windows console (cp1252) cannot print "✓" and
    # the build would stop right here.
    write_ico(icon, ICO)
    print(f"  wrote {ICO} ({ICO.stat().st_size // 1024} KB)")

    if write_icns(icon):
        print(f"  wrote {ICNS} ({ICNS.stat().st_size // 1024} KB)")
    else:
        print("  skipped PyDeck.icns (iconutil only exists on macOS)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
