"""Local checks for the 2026-12-18 studio visual upgrade.

Jack compared the studio against Higgsfield, YouArt and
BeatAPI and found ours visibly behind: no hero of real
outputs, a model picker that reads like a list, no real
thumbnails or badges on models, and a plainer finish. This
pass is presentation only:

1. A showcase section over the studio tabs: a headline and
   a rail of real outputs from the public gallery feed,
   each tile labeled with its model and linked to the
   gallery. The rail stays hidden until real items land,
   so an empty or failed feed never shows an empty hero.
2. A model card rail above the video model select and one
   inside the image form. A card carries a real gallery
   thumbnail when the gallery holds an output under that
   model's label, and a plain letter tile when it does not
   (never stock or competitor media). Badges are honest:
   New only for the lanes named in MF_NEW_VIDEO and
   MF_NEW_IMAGE (the lanes that actually landed in the ten
   days before the pass), Free only where the free rules
   already apply (the free image lanes and the Wan 2.2
   free clips lane).
3. Prompt chips under the video prompt box naming the
   current model, aspect and size. A chip click only
   focuses the real control it names.
4. A card pick drives the same selects through the same
   functions a dropdown pick uses (selectCatalogModel for
   video; a value set plus a change event for image), so
   prices, payloads and gates are untouched.

No Modal, no network, no deploys: reads app.py, pins the
markup, CSS and JS wiring in source, and syntax checks
every studio script block with node when node is
available.

Correction (2026-12-18, studio redesign round 3): the
showcase section this file was written for is gone. Jack
put the live studio side by side with Higgsfield, YouArt
and BeatAPI and the marketing stack (headline, stats
subline, raw output rail) still read wrong, so round 3
rebuilds the first screen as a composer with a curated
model rail under it. The showcase pins below follow the
new shape; the model card rails and the prompt chips
this pass introduced are unchanged, and their pins
stand. The round 3 check file pins the new structure in
full.

Run:  python3 scratch/check_studio_visual_upgrade.py
"""
import ast
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent.joinpath(
    "platform", "app.py").read_text()
TREE = ast.parse(SRC)

CSS = ""
APP = ""
for node in ast.walk(TREE):
    if isinstance(node, ast.Assign) and getattr(
            node.targets[0], "id", "") == "_CSS":
        CSS = ast.literal_eval(node.value)

fails = []


def check(cond, msg):
    if cond:
        print("ok:", msg)
    else:
        fails.append(msg)
        print("FAIL:", msg)


# ---- Markup: model rail, rails, chips ------------------
# Round 3 (2026-12-18): the showcase section is replaced
# by the curated model rail under the composer.
for frag in [
    '<section class="models" id="models">',
    '<div class="models-head"><h3>Latest models</h3>'
    '<a href="/gallery">See the gallery</a></div>',
    'id="showcase-rail"',
    # Exact composer re-pin (2026-12-19): the model rails and
    # the prompt chips are gone. Model choice is the composer
    # toolbar's model pill, which carries the model's lab
    # logo, and the settings chip is the settings pill beside
    # it, both rendered by the toolbar builder.
    # QA audit L10 re-pin (2026-12-20): the pill renders
    # the display name (plain name plus the Option marker
    # for same-named variants); the pill is unchanged.
    "btn('model', mark + `<span>${esc(dname)}</span>` + ic('down'),",
    "btn('edit', `<span>${esc(sum || 'Settings')}</span>` + ic('tune')",
]:
    check(SRC.count(frag) == 1, "markup present once: " + frag)

# Composer repair (2026-12-18, supersedes the round-3 chip
# pins above): the Aspect and Size chips were scroll jumps,
# not controls, so the repair merged them into the single
# settings chip, which carries the compact output summary
# (for example "9:16 · 5s · 480p") and opens the real
# settings panel. The old chips stay gone.
for gone in [
    'id="chip-aspect"', 'id="chip-size"',
    '<span class="pchip-k">Aspect</span>',
    '<span class="pchip-k">Size</span>',
]:
    check(gone not in SRC, "repair merged chip gone: " + gone)

for gone in [
    '<section class="showcase" id="showcase">',
    '<h1>Create AI videos and <em>images</em></h1>',
    'id="showcase-cap"',
    'class="showcase-sub"',
]:
    check(gone not in SRC, "marketing stack gone: " + gone)

# The tabs sit over the composer and the model rail under
# it; the toolbar (model pill, settings pill, Generate)
# renders inside the composer, above the rail.
check(SRC.index('<div class="tabs">') < SRC.index('id="composer"')
      < SRC.index('id="showcase-rail"'),
      "tabs over the composer, model rail under it")
check(SRC.index('id="composer"') < SRC.index('id="toolbar"')
      < SRC.index('id="models"'),
      "the toolbar sits inside the composer over the rail")

# ---- CSS: the new surfaces are styled ------------------
for frag in [
    ".models{", ".showcase-rail{", ".scard{", ".scard-label{",
    ".modelrail{", ".mcard{", ".mcard.on{", ".mthumb{", ".mletter{",
    ".mbadge.new{", ".mbadge.free{", ".prompt-chips{", ".pchip{",
    ".composer-prompt{min-height:104px",
    ".mode-toggle .btn:not(.secondary){",
    "@media(max-width:700px)",
    ".scard{flex-basis:118px",
    ".mcard{flex-basis:138px",
]:
    check(frag in CSS, "CSS present: " + frag)

# ---- JS: data sources and wiring -----------------------
for frag in [
    "fetch('/api/gallery')",
    "fetch('/api/config')",
    "function mfBuildShowcase(tiles)",
    "function mfModelTile(t)",
    "function mfBuildRails(cfgd)",
    "function mfIndexThumbs(items)",
    "item.thumb_url",
    "selectCatalogModel(id)",
    "sel.dispatchEvent(new Event('change'))",
    "function mfSyncChips()",
    "function mfSyncCards()",
    "const MF_NEW_VIDEO = ['kling45_preview', 'pixverse_v7',",
    "'flux31_video', 'flux31_video_fast']",
    "const MF_NEW_IMAGE = ['soul_id', 'flux_lora']",
    "if (m.id === 'wan2.2') badges.push(['Free clips', 'free'])",
    "if (m.free) badges.push(['Free', 'free'])",
    "img.loading = 'lazy'",
]:
    check(frag in SRC, "JS wiring present: " + frag)

# The thumbnail index reads the gallery label the same way
# the config strips it: at the tier mark separator.
check("String(item.model || '').split(' · ')[0]" in SRC,
      "gallery labels are matched to catalog labels at the tier mark")

# No behavior surface moved: the selection functions the
# cards lean on are still there. Exact composer re-pin
# (2026-12-19): the native model, image model, aspect and
# resolution selects are gone by design (no native selects
# anywhere); selection is the designed picker and the
# settings fields, both built from the served catalog.
for frag in [
    "VIDEOS.push({ pid: m.id, name: m.label, kind: 'video',",
    "function buildImageSizes(e) {",
    "function selectCatalogModel(id)",
    "function setImageMode(on)",
    "function updateModelUI()",
    "function buildCatalog()",
    "function buildImageModels()",
]:
    check(frag in SRC, "existing control or function intact: " + frag)

# ---- Copy rules: plain sentences, no banned marks ------
COPY = [
    "Latest models",
    "See the gallery",
    "Attachments",
    "Pick a model",
    "Tap a card to pick it",
    "Speech and sound built in",
    "Sound built in",
    "Video model",
    "Free lane",
    "Edits your image",
    "Image model",
    "Free clips",
]
for line in COPY:
    check(not re.search(r"[:;]", line) and " - " not in line
          and "—" not in line,
          "customer copy is plain: " + line[:44])

# ---- Every script block in the page still parses -------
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
    check(html_assign is not None, "APP_HTML assignment found")
    # Rebuild the page the way the module does: string
    # parts plus the _CSS name.
    parts = []

    def collect(expr):
        if isinstance(expr, ast.BinOp) and isinstance(expr.op, ast.Add):
            collect(expr.left)
            collect(expr.right)
        elif isinstance(expr, ast.Constant) and isinstance(expr.value, str):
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

print()
if fails:
    print("%d CHECK(S) FAILED" % len(fails))
    sys.exit(1)
print("ALL STUDIO VISUAL UPGRADE CHECKS PASSED")
