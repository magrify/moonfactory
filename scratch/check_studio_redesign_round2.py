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

Correction (2026-12-18, studio redesign round 3): the
rail this file seeded with raw gallery outputs is now a
curated set of model tiles, the composer note moved
under the composer, and the start image zone and the
reference tray open inside the composer's attach sheet.
The panel order and copy pins below follow the new
shape where they had to; the seed transform itself is
pinned in check_studio_redesign_round3.py, and this
file keeps the pins round 2 still owns (prompt first,
the copy cuts, the slim drop zones, the two clocks).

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
# Round 3 (2026-12-18): the note now sits under the
# composer as one small line, so it reads after the mode
# toggle in the page, still far above the value strip.
check(HTML.index('id="mode-video"') < HTML.index('id="composer-note"')
      < HTML.index('id="value-strip"'),
      "the note is one small line under the composer, "
      "not a paragraph stacked over it")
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
# Round 3 (2026-12-18): the seed now carries curated
# model tiles (window.MF_MODEL_SEED) beside the gallery
# feed, and the tile renderer is _model_tile_html. The
# transform itself is pinned in the round 3 check; the
# pins here keep round 2's guarantees (first paint, two
# clocks, no double build).
for frag in ("def _seeded_studio_shell(",
             "def _model_tile_html(",
             "html_text is APP_HTML",
             "window.MF_GALLERY_SEED = ",
             "window.MF_MODEL_SEED = ",
             "_gallery_visible_items",
             "gallery_visible(job)"):
    check(frag in SRC, "seed wiring present: " + frag)
check("if (window.MF_GALLERY_SEED && window.MF_GALLERY_SEED.length)"
      in SRC, "the page script consumes the gallery seed")
check("mfIndexThumbs(window.MF_GALLERY_SEED)" in SRC
      and "mfBuildShowcase(window.MF_MODEL_SEED)" in SRC,
      "seed feeds the thumb index and the model rail")
check("if (rail.children.length) return;" in SRC,
      "server rendered tiles are never built twice")
check("function mfRefreshCardThumbs()" in SRC
      and "mfRefreshCardThumbs();" in SRC,
      "late gallery thumbs trade letter tiles up in place")
_boot = SRC.split("mfBindServerTiles();", 1)[1].split(
    "</script>", 1)[0]
check("fetch('/api/config')" in _boot
      and "fetch('/api/gallery')" in _boot
      and "Promise.all([" not in _boot,
      "config and gallery fetches run on their own clocks")
check('showcase-rail" style="display:none"></div>' in HTML,
      "the shell carries the hidden rail the seed fills")

if failures:
    print("\n%d pin(s) failed" % len(failures))
    sys.exit(1)
print("\nall studio redesign round 2 pins pass")
