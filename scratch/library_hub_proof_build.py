"""Build the served library page for the hub proof from
this tree's app.py, plus two PNG photo fixtures and the
picker fixture config."""
import re
import struct
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))
import app  # noqa: E402

work = Path(sys.argv[1])
work.mkdir(parents=True, exist_ok=True)
(work / "library.html").write_text(app.LIBRARY_HTML)


def png(path, w, h, top, bottom):
    def chunk(kind, data):
        c = kind + data
        return struct.pack(">I", len(data)) + c + struct.pack(
            ">I", zlib.crc32(c) & 0xFFFFFFFF)
    raw = b""
    for y in range(h):
        t = y / max(1, h - 1)
        rgb = bytes(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        raw += b"\x00" + rgb * w
    data = (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw))
            + chunk(b"IEND", b""))
    path.write_bytes(data)


png(work / "photo-a.png", 96, 120, (64, 48, 110), (197, 177, 255))
png(work / "photo-b.png", 96, 120, (20, 60, 52), (140, 220, 190))
src = (ROOT / "scratch" / "check_studio_library_picker.py").read_text()
m = re.search(r"FIXTURE_CONFIG_JSON = r'''(.*?)'''", src, re.S)
assert m, "config fixture not found"
(work / "config.json").write_text(m.group(1))
print("built", work)
