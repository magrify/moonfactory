"""Local laptop reveal stills. No Modal and no network.

Uses the real composition builder, a local GSAP copy supplied by
MF_GSAP, and headless Chromium supplied by MF_CHROMIUM.
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "platform"))
import app  # noqa: E402

shutil.copy(os.environ["MF_GSAP"], HERE / "gsap.min.js")
shot = Image.new("RGB", (1280, 800), "#eef1ff")
d = ImageDraw.Draw(shot)
d.rounded_rectangle((60, 60, 300, 740), 28, fill="#202431")
d.rounded_rectangle((360, 80, 1180, 150), 24, fill="#ffffff")
d.rounded_rectangle((360, 210, 730, 620), 28, fill="#6366f1")
d.rounded_rectangle((790, 210, 1180, 620), 28, fill="#ffffff")
d.ellipse((850, 280, 1120, 550), fill="#f5d67a")
shot.save(HERE / "screenshot.png")

body = {"headline": "Your product, ready to show",
        "subline": "One clear reason to look",
        "points": "Fast to start\nEasy to share\nBuilt for guests",
        "color": "#6366f1"}
cases = []
for name, aspect, size in (("wide", "16:9", (1920, 1080)),
                           ("tall", "9:16", (1080, 1920))):
    fields = app.hf_clean_fields(
        "laptopreveal", {**body, "aspect_ratio": aspect})
    cases.append((name, fields, size))
    cases.append((name + "-shot", dict(fields, photo="screenshot.png"), size))
    long_body = {"headline": "A clearer way for every guest to book direct",
                 "subline": "Show the whole product in one calm look before people decide",
                 "points": ("Direct bookings with no marketplace fee\n"
                            "A clean calendar your team can trust\n"
                            "Messages and payments in one place"),
                 "color": "#6366f1", "aspect_ratio": aspect}
    cases.append((name + "-long",
                  app.hf_clean_fields("laptopreveal", long_body), size))

for name, fields, (w, h) in cases:
    html = app.build_hf_composition("laptopreveal", fields)
    for label, t in (("start", 1.2), ("middle", 5.6), ("end", 10.8)):
        if ("shot" in name or "long" in name) and label != "end":
            continue
        page = html.replace(
            "</body>",
            f"<script>window.__timelines['main'].pause({t});"
            "document.body.dataset.fit=[...document.querySelectorAll("
            "'#lap-head,#lap-sub,[id^=lap-point-]')].map(e=>"
            "e.id+':'+e.scrollWidth+'x'+e.scrollHeight+'/'+"
            "e.clientWidth+'x'+e.clientHeight).join('|');</script></body>")
        path = HERE / f"{name}-{label}.html"
        path.write_text(page)
        out = HERE / f"{name}-{label}.png"
        subprocess.run(
            [os.environ["MF_CHROMIUM"], "--headless=new", "--no-sandbox",
             "--disable-gpu", "--hide-scrollbars",
             f"--window-size={w},{h}", "--virtual-time-budget=1200",
             f"--screenshot={out}", path.as_uri()],
            check=True, capture_output=True, text=True, timeout=60)
        dom = subprocess.run(
            [os.environ["MF_CHROMIUM"], "--headless=new", "--no-sandbox",
             "--disable-gpu", f"--window-size={w},{h}",
             "--virtual-time-budget=1200", "--dump-dom", path.as_uri()],
            check=True, capture_output=True, text=True, timeout=60).stdout
        marker = 'data-fit="'
        fit = dom.split(marker, 1)[1].split('"', 1)[0] if marker in dom else "missing"
        print(out.name, Image.open(out).size, fit)
print("RENDER DONE")
