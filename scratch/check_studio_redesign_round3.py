"""Local checks for the 2026-12-18 studio redesign, round 3.

Jack put the live studio side by side with Higgsfield,
YouArt and BeatAPI and it still did not look like them.
Rounds 1 and 2 rearranged the existing page; round 3
rebuilds the first screen to the structure all three
competitors share:

1. The prompt box is the page. One large rounded
   composer surface holds the prompt field and a single
   bottom row of chips: the attach button, the
   Attachments tray trigger, the model and aspect and
   size chips, and the round send button at the right
   edge. The send button presses the studio's own Create
   button, so the generate path is the one it always was.
2. Near-zero text. The marketing stack is gone: no
   headline, no stats subline, no card heading and no
   note line above the composer. The one note the studio
   still owes a visitor sits as a small line under the
   composer. The Video Image Audio switch is a small
   segmented control above the composer, and the Create
   Clip Clone tabs go quiet.
3. The start image zone and the reference tray open
   from the composer's attach controls in an expanding
   sheet under the chip row, not as stacked sections.
   The sheet opens on its own when the picked lane takes
   references or a start image is loaded, and the
   composer steps aside in Image and Audio mode, whose
   forms carry their own prompt boxes.
4. The rail under the composer is curated model cards,
   not the raw gallery feed: one large tile per featured
   model, the model's newest visible gallery output as
   its picture, the plain model name overlaid, and
   honest New and Free badges. A model with no usable
   output, or a thumbnail that fails, wears its designed
   letter tile. No tile is ever black or blank, and no
   label carries a price fragment (the "Soul ID · $"
   tile from the raw feed is the bug this kills).
5. The rail is server-seeded into the first paint, as
   round 2 established, now with the curated tiles and
   window.MF_MODEL_SEED beside the gallery seed.

Clip and Clone keep their flows and panels. Every
control, payload, price and the quote flow are the ones
the studio already had; this is structure and
presentation only.

No Modal, no network, no deploys: reads app.py, pins
the markup order, the CSS, the JS wiring and the seed
transform's needles, and syntax checks every studio
script block with node when node is available.

Run:  mf-venv python scratch/check_studio_redesign_round3.py
"""
import ast
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))

import app  # noqa: E402

SRC = (ROOT / "platform" / "app.py").read_text()
HTML = app.APP_HTML
TREE = ast.parse(SRC)
CSS = ""
for node in ast.walk(TREE):
    if isinstance(node, ast.Assign) and getattr(
            node.targets[0], "id", "") == "_CSS":
        CSS = ast.literal_eval(node.value)

failures = []


def check(cond, msg):
    if cond:
        print("ok   -", msg)
    else:
        failures.append(msg)
        print("FAIL -", msg)


# -- the marketing stack is gone ---------------------------
for gone in ("<h1>Create AI videos and <em>images</em></h1>",
             "More than 160 models in one studio.",
             'class="showcase-sub"',
             'id="showcase-cap"',
             'id="composer-heading"',
             "$('composer-heading')"):
    check(gone not in SRC, "marketing stack gone: " + gone)
# SUPERSEDED 2026-12-18 by the cinematic redesign: the
# approved design reference carries exactly one headline
# over the Create surface, "What will you create?" with
# "create?" in Lora italic, and Jack approved that design
# after round 3. The round 3 rule survives in spirit: the
# old marketing stack (the two-line sales headline, the
# stats subline, the showcase caption) stays gone, pinned
# above; the one headline the surface may carry is the
# reference's.
# Exact composer re-pin (2026-12-19): the hero wrapper is
# the exact composer's mfx-hero.
check('<div class="mfx-hero">' in HTML
      and '<h1>What will you <em>create?</em></h1>' in HTML.split(
          'id="create-pane"', 1)[1].split('id="clip-pane"', 1)[0],
      "the one reference headline over the Create surface")
check(HTML.count("<h1") == 1,
      "exactly one h1 on the studio page")

# -- the composer is the first screen ----------------------
# Exact composer re-pin (2026-12-19): the order list follows
# the exact composer markup (mode switch and wand inside the
# composer bar, prompt under it, rail after).
order = [
    '<div class="tabs">',
    '<section class="composer" id="composer" data-testid="composer" aria-label="Create">',
    'id="modes"',
    'id="improve"',
    'id="prompt"',
    'id="toolbar"',
    '<section class="models" id="models">',
    'id="showcase-rail"',
]
idx = [HTML.index(frag) for frag in order]
check(idx == sorted(idx),
      "page order is tabs, composer (mode switch, wand, "
      "prompt, toolbar), model rail")
check('<textarea id="prompt" rows="3" aria-label="Prompt"'
      in HTML, "the prompt box carries its label")
check(HTML.index('id="extras"') < HTML.index('id="value-strip"')
      < HTML.index('id="job-msg"'),
      "the value strip sits under the composer extras")

# -- the chip row and the send button -----------------------
# Composer repair (2026-12-18, supersedes the round-3 pins
# in this section): the kit ordered the duplicate send
# button and the separate Attachments chip removed, the
# plus made to open the native file chooser on the first
# tap, and the composer kept mounted in every mode. The
# round-3 pins for tray-btn, composer-send and the
# auto-opening sheet are replaced by the repair pins here;
# behavior, payload and pricing pins elsewhere keep their
# substance.
# Exact composer re-pin (2026-12-19): the toolbar carries
# the plus (source), the model pill, the settings pill and
# the one Generate action, rendered by the toolbar builder.
# QA audit L10 re-pin (2026-12-20): the model pill renders
# the display name (displayName), which is the plain name
# plus the Option marker for same-named variants; the pill
# itself, its logo and its place in the row are unchanged.
for frag in ("btn('model', mark + `<span>${esc(dname)}</span>` + ic('down'),",
             "btn('generate', ic('stars') + '<strong>Generate</strong>', 'primary generate');"):
    check(frag in SRC, "composer row carries: " + frag[:44])
for gone in ('id="tray-btn"', 'id="composer-send"'):
    check(gone not in HTML,
          "repair removed the duplicate control: " + gone)
check(SRC.count("btn('generate', ic('stars') + '<strong>Generate</strong>', 'primary generate');") == 1,
      "there is still exactly one real Generate action")

# -- the attach sheet ---------------------------------------
for frag in ("let mfSheetOpen = false;",
             "function mfSyncSheet()",
             "function mfPlusTap()",
             "window.mfTogglePanel = function (id) {",
             "const mfSetAudioMode = setAudioMode;",
             "const mfRenderDrop = renderDrop;"):
    check(frag in SRC, "composer wiring present: " + frag)
for gone in ("composer.style.display = inVideo ? '' : 'none'",
             "$('tray-btn').addEventListener('click'"):
    check(gone not in SRC,
          "repair removed the old sheet behavior: " + gone)
check("mfSyncSheet();" in SRC,
      "the sheet sync runs at boot and on mode changes")

# -- the curated model rail ---------------------------------
for frag in ("_MF_FEATURED_VIDEO = [",
             "_MF_FEATURED_IMAGE = [",
             "def _model_tile_html(",
             "function mfModelTile(t)",
             "function mfModelTilesFromConfig(cfgd)",
             "function mfRefreshModelThumbs()",
             "function mfBindServerTiles()",
             "window.MF_MODEL_SEED = ",
             "mfBuildShowcase(window.MF_MODEL_SEED)",
             "mfBuildShowcase(mfModelTilesFromConfig(cfgd))",
             "mfRefreshModelThumbs();"):
    check(frag in SRC, "model rail wiring present: " + frag)
seed_src = SRC.split("def _seeded_studio_shell(", 1)[1].split(
    "def _image_media_type", 1)[0]
check(seed_src.count('split(" · ")[0]') >= 2,
      "tile labels and gallery matching split at the tier mark")
check('"label": name' in seed_src
      or '"label": name,' in seed_src,
      "the seeded tile label is the plain model name")
tile_src = SRC.split("def _model_tile_html(", 1)[1].split(
    "def _seeded_studio_shell", 1)[0]
check("mtile-letter" in tile_src and "cost" not in tile_src
      and "price" not in tile_src,
      "a server tile is a picture or a letter, never a price")
check("img.replaceWith(mfLetterTile(t))" in SRC
      and "img.replaceWith(letter);" in SRC,
      "a failed thumbnail falls back to the letter tile, "
      "never a black or bare tile")
check("badges.append([\"New\", \"new\"])" in seed_src
      and '["Free clips", "free"]' in seed_src
      and '["Free", "free"]' in seed_src,
      "server badges are the honest New and Free set")
check("by_label" in seed_src and "gallery_visible(job)"
      in seed_src,
      "tiles pick the newest visible output per model")

# -- the seed transform's needles land on the real shell ----
needle = 'showcase-rail" style="display:none"></div>'
check(HTML.count(needle) == 1, "the rail needle is unique")
card = ('<button type="button" class="scard mtile" '
        'data-mf-model="seedance" data-mf-kind="video" '
        'data-mf-label="Seedance 2.5" '
        'style="background:linear-gradient(135deg,'
        'hsl(230,52%,27%),hsl(264,58%,13%))">'
        '<span class="mtile-letter">S</span>'
        '<span class="scard-label">Seedance 2.5</span></button>')
seeded = HTML.replace(
    needle,
    'showcase-rail">' + card + "</div>"
    "\n  <script>window.MF_MODEL_SEED = [];"
    "window.MF_GALLERY_SEED = [];</script>", 1)
check(seeded != HTML and 'id="showcase-rail">' in seeded
      and 'class="scard mtile"' in seeded,
      "the seed transform renders the rail into the shell")
check(seeded.index('id="showcase-rail"')
      < seeded.index("window.MF_MODEL_SEED"),
      "the model seed rides with the rail it fills")
check('id="showcase-rail" style="display:none"' not in seeded,
      "the seeded rail is not hidden")

# -- CSS: the new surfaces are styled ------------------------
for frag in (".composer{", ".composer:focus-within{",
             ".composer-row{", ".cbtn{", ".cbtn-wide{",
             ".sendbtn{", "#attach-sheet{", "#composer-note{",
             ".models{", ".models-head{", "button.scard{",
             ".scard .mtile-letter{", ".scard .mbadges{",
             ".tabs .seg{background:transparent",
             ".composer-card{"):
    check(frag in CSS, "CSS present: " + frag)
check(".showcase{" not in CSS and ".showcase-sub{" not in CSS
      and ".showcase-cap{" not in CSS,
      "the dead showcase styles are gone")

# -- Clip and Clone keep their panels ------------------------
check("<h2>Clip</h2>" in HTML and "<h2>Clone</h2>" in HTML,
      "Clip and Clone keep their card headings")

# -- copy rules: plain sentences, no banned marks ------------
for line in ("Latest models", "See the gallery", "Attachments",
             "Build your video first. When you hit Create, "
             "you sign in. Your video then starts."):
    check(line in SRC, "copy present: " + line[:40])
    check(not re.search(r"[:;]", line) and " - " not in line
          and "—" not in line,
          "copy obeys the plain copy rule: " + line[:40])

# -- the seed transform actually runs -----------------------
# Extract the nested seed functions from source and run
# them against stub stores, the way the / route runs them
# at serve time: the fail-open contract would otherwise
# hide a dead transform behind a served plain shell.
import hashlib  # noqa: E402

_seed_funcs = {}
_seed_lists = {}
for _node in ast.walk(TREE):
    if isinstance(_node, ast.FunctionDef) and _node.name in (
            "_mf_hue", "_mf_lab", "_model_tile_html", "_seeded_studio_shell"):
        _seed_funcs[_node.name] = ast.get_source_segment(
            SRC, _node)
    if isinstance(_node, ast.Assign) and getattr(
            _node.targets[0], "id", "").startswith("_MF_"):
        _seed_lists[_node.targets[0].id] = ast.literal_eval(
            _node.value)
_items = [
    {"id": "j1", "kind": "video", "model": "Seedance 2.5",
     "thumb_url": "/gallery/j1/thumb",
     "file_url": "/gallery/j1/file"},
    {"id": "j2", "kind": "image", "model": "Soul ID · $",
     "thumb_url": "/gallery/j2/thumb",
     "file_url": "/gallery/j2/file"},
    {"id": "j3", "kind": "video", "model": "Kling 3.0",
     "thumb_url": "/gallery/j3/thumb",
     "file_url": "/gallery/j3/file"},
]
_jobs = {"j1": {"v": True}, "j2": {"v": True}, "j3": {"v": False}}
_ns = {
    "json": json, "hashlib": hashlib,
    "MODEL_LABELS": app.MODEL_LABELS,
    "pricing": app.pricing,
    "image_lane_name": app.image_lane_name,
    "HOUSE_IMAGE_NAME": app.HOUSE_IMAGE_NAME,
    "GALLERY_FEED_META_KEY": "gallery_feed_v1",
    "_gallery_cache": {"items": _items},
    "meta": {}, "jobs": _jobs,
    "_dict_get_many": lambda store, ids: [store.get(i)
                                          for i in ids],
    "gallery_visible": lambda job: bool(job and job.get("v")),
    # Hashed logos (2026-12-19): _model_tile_html reads the
    # content-hash map for the tile's mark URL.
    "_LOGO_HASHED": app._LOGO_HASHED,
}
_ns.update(_seed_lists)
# Fix batch 2 (2026-12-18): _model_tile_html now calls the
# _mf_lab helper for the tile's brand mark, so the harness
# execs it alongside the transform's other dependencies.
for _name in ("_mf_hue", "_mf_lab", "_model_tile_html",
              "_seeded_studio_shell"):
    exec(_seed_funcs[_name], _ns)
_seeded, _etag = _ns["_seeded_studio_shell"](HTML, "etag0")
check(_seeded != HTML and _etag.startswith("etag0+g"),
      "the seed transform renders and rotates the etag")
_tiles = re.findall(
    r'<button type="button" class="scard mtile".*?</button>',
    _seeded, re.S)
_by_id = {}
for _t in _tiles:
    _by_id[re.search(r'data-mf-model="([^"]+)"', _t).group(1)] = _t
# Fix batch 2 (2026-12-18): 13, not 14. Soul ID left the
# featured lists on Jack's call: it is the character system,
# reached through Characters, not a pickable model tile.
check(len(_tiles) == 13, "one tile per featured model")
check('<img src="/gallery/j1/thumb"' in _by_id["seedance"],
      "tiles take the newest visible output per model")
check("soul_id" not in _by_id
      and "Soul ID · $" not in _seeded,
      "Soul ID is not a tile and the price fragment never "
      "reaches the rail")
check("mtile-letter" in _by_id["kling3"]
      and "/gallery/j3/thumb" not in _by_id["kling3"]
      and ("logos/" + app._LOGO_HASHED["kling"])
      in _by_id["kling3"],
      "an invisible job's output never surfaces; "
      "the model wears its lab logo tile")
_model_seed = json.loads(re.search(
    r"window\.MF_MODEL_SEED = (\[.*?\]);", _seeded, re.S
).group(1))
_badges = {t["id"]: t["badges"] for t in _model_seed}
check(["Free clips", "free"] in _badges["wan2.2"]
      and "soul_id" not in _badges
      and ["Free", "free"] in _badges["house"],
      "seeded badges are the honest New and Free set")

# -- every script block in the page still parses -------------
node = shutil.which("node")
if node:
    html_assign = None
    for node_ in ast.walk(TREE):
        if isinstance(node_, ast.Assign) and getattr(
                node_.targets[0], "id", "") == "APP_HTML":
            # The hashed-logo pass (2026-12-19) rebinds
            # APP_HTML by calling _hashed_logo_page on the
            # literal; the rebuild wants the literal itself,
            # never the call.
            if isinstance(node_.value, ast.Call):
                continue
            html_assign = node_
    parts = []

    def collect(expr):
        if isinstance(expr, ast.BinOp) and isinstance(
                expr.op, ast.Add):
            collect(expr.left)
            collect(expr.right)
        elif isinstance(expr, ast.Constant) and isinstance(
                expr.value, str):
            parts.append(expr.value)
        elif isinstance(expr, ast.Name) and expr.id == "_CSS":
            parts.append(CSS)

    collect(html_assign.value)
    page = "".join(parts)
    scripts = re.findall(r"<script>(.*?)</script>", page, re.S)
    check(len(scripts) >= 3, "page carries its script blocks")
    for i, block in enumerate(scripts):
        with tempfile.NamedTemporaryFile(
                "w", suffix=".js", delete=False) as fh:
            fh.write(block)
            path = fh.name
        proc = subprocess.run([node, "--check", path],
                              capture_output=True, text=True)
        check(proc.returncode == 0,
              "script block %d passes node --check: %s"
              % (i, proc.stderr[:300]))
else:
    print("note: node not found, script syntax check skipped")

if failures:
    print("\n%d pin(s) failed" % len(failures))
    sys.exit(1)
print("\nall studio redesign round 3 pins pass")
