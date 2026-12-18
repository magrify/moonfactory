"""Local checks for the 2026-12-18 studio redesign, round 2.

Jack looked at the live studio on his phone after round 1
and found it still text first: a heading, two stacked
paragraphs, a toggle, a big start image box, and no
imagery anywhere on the first screen, because round 1's
showcase rail waited on the client gallery fetch and hid
itself until it landed. Round 2 rebuilds the structure:

1. Prompt first. The Create panel opens with the prompt
   box and its chips; the start image box and the
   reference tray sit under the composer, quieter (slim
   drop zones), the way the Higgsfield sheet treats
   attachments as secondary.
2. The stacked top paragraphs are gone. The signed in
   composer note is one short line, and the value strip
   moved down to the quote and Create button, the moment
   of decision it was written for (2026-11-26 pass).
3. Imagery in the first paint. The studio shell is served
   with the showcase rail already rendered from the last
   built gallery feed, and the feed rides inline as
   window.MF_GALLERY_SEED so the model cards open with
   real thumbnails. The config and gallery fetches run on
   their own clocks now; the rails no longer wait on the
   slower feed, and late thumbs trade up in place.

No Modal, no network, no deploys: reads app.py, pins the
markup order, the copy, the seed wiring in source, and
dry-runs the serve-time seed transform against APP_HTML
with fake items to prove the needles land.

Run:  mf-venv python scratch/check_studio_redesign_round2.py
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))

import app  # noqa: E402

SRC = (ROOT / "platform" / "app.py").read_text()
HTML = app.APP_HTML

failures = []


def check(cond, msg):
    if cond:
        print("ok   -", msg)
    else:
        failures.append(msg)
        print("FAIL -", msg)


# -- panel order: prompt first, attachments under it ------
check(HTML.index('id="mode-video"') < HTML.index('for="prompt"')
      < HTML.index('id="dropzone"') < HTML.index('id="lane-refs"')
      < HTML.index('id="prompt-help-wrap"'),
      "panel order is toggle, prompt, start image, tray, help")
check(HTML.index('id="prompt-chips"') < HTML.index('id="dropzone"'),
      "the chips ride with the composer, above the attachments")

# -- the stacked paragraphs are gone from the top ---------
check(HTML.index('id="composer-note"') < HTML.index('id="mode-video"')
      < HTML.index('id="value-strip"'),
      "no value strip stacked under the composer note")
check(HTML.index('id="house-price"') < HTML.index('id="value-strip"')
      < HTML.index('id="create"'),
      "value strip sits at the quote, above the Create button")
check("The full studio. Every model, custom sound, longer clips."
      not in SRC, "the long signed in note is gone")
for line in ("Every model, custom sound, longer clips.",
             "Free plan. Watermarked Wan 2.2 Draft. "
             "Payment opens the rest."):
    check(line in SRC, "signed in note is one short line: " + line)
    check(not re.search(r"[:;]", line) and " - " not in line
          and "—" not in line, "note obeys the plain copy rule")

# -- quieter drop zones ------------------------------------
check("padding:18px 16px" in SRC and "padding:30px 20px" not in SRC,
      "drop zones are slimmed down")

# -- first paint imagery: the serve-time seed --------------
for frag in ("def _seeded_studio_shell(",
             "def _showcase_tile_html(",
             "html_text is APP_HTML",
             "window.MF_GALLERY_SEED = ",
             "_gallery_visible_items",
             "gallery_visible(job)"):
    check(frag in SRC, "seed wiring present: " + frag)
check("if (window.MF_GALLERY_SEED && window.MF_GALLERY_SEED.length)"
      in SRC, "the page script consumes the seed")
check("mfIndexThumbs(window.MF_GALLERY_SEED)" in SRC
      and "mfBuildShowcase(window.MF_GALLERY_SEED)" in SRC,
      "seed feeds the thumb index and the showcase")
check("if (rail.children.length) return;" in SRC,
      "server rendered tiles are never built twice")
check("function mfRefreshCardThumbs()" in SRC
      and "mfRefreshCardThumbs();" in SRC,
      "late gallery thumbs trade letter tiles up in place")
check(SRC.count("fetch('/api/config')") >= 1
      and SRC.count("fetch('/api/gallery')") >= 1
      and "Promise.all([" not in SRC.split(
          "window.MF_GALLERY_SEED", 1)[1].split(
          "</script>", 1)[0],
      "config and gallery fetches run on their own clocks")

# -- dry run: the seed transform lands on the real shell ---
fake = [
    {"id": "job1", "kind": "video", "model": "Seedance 2.5",
     "thumb_url": "/files/a.jpg", "file_url": "/files/a.mp4"},
    {"id": "job2", "kind": "image", "model": "Nano Banana Pro",
     "thumb_url": "/files/b.jpg", "file_url": "/files/b.jpg"},
]
cards = "".join(
    '<a class="scard" href="/gallery">'
    f'<img src="{it["thumb_url"]}" alt="" loading="lazy" '
    'decoding="async">'
    + ("" if it["kind"] == "image"
       else '<span class="playbadge">▶</span>')
    + f'<span class="scard-label">{it["model"]}</span></a>'
    for it in fake)
seeded = HTML.replace(
    'showcase-rail" style="display:none"></div>',
    'showcase-rail">' + cards + "</div>", 1)
seeded = seeded.replace(
    'showcase-cap" style="display:none">', 'showcase-cap">', 1)
seed = json.dumps(fake).replace("</", "<\\/")
seeded = seeded.replace(
    "</section>",
    "</section>\n  <script>window.MF_GALLERY_SEED = "
    + seed + ";</script>", 1)
check(seeded != HTML and 'id="showcase-rail">' in seeded
      and seeded.count('class="scard"') == 2,
      "the seed transform renders the rail into the shell")
check("window.MF_GALLERY_SEED = [" in seeded
      and seeded.index('id="showcase-rail"')
      < seeded.index("window.MF_GALLERY_SEED"),
      "the seed script rides under the showcase section")
check('id="showcase-rail" style="display:none"' not in seeded,
      "the seeded rail is not hidden")

if failures:
    print("\n%d pin(s) failed" % len(failures))
    sys.exit(1)
print("\nall studio redesign round 2 pins pass")
