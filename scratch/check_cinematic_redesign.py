"""Local checks for the 2026-12-18 cinematic redesign.

Jack approved a design reference (Reference.html in the
Moonfactory agent kit) and ordered it implemented in the
existing app: the reference decides appearance, the
codebase decides functionality. This check pins the
presentation layer that landed:

1. The kit assets (DM Sans, Lora italic, the moonlit sky
   artwork) are served from an allowlisted /cinematic
   route, and the shared sheet declares the font faces.
2. The studio shell carries the sky layer, the mast with
   the production brand component untouched in its left
   cell, the reference center navigation, and a balance
   chip that mirrors the real account balance (filled by
   the same showStudio path that fills the account panel;
   hidden while signed out, never a simulated value).
3. The one reference headline, "What will you create?"
   with "create?" in Lora italic, over a single prompt
   composer styled from the reference CSS values.
4. The Generate button keeps its id, its handlers and its
   genLabel quote text; a presentation-only script moves
   it into the composer action row and moves the Make a
   movie fold under the composer as the extras row.
5. The curated model rail renders as the reference
   poster grid; panels are reference sheets (bottom
   sheets on phones); the mobile bottom navigation
   mirrors the studio's real destinations.

No Modal, no network, no deploys: reads app.py, pins
markup, CSS values, JS wiring and the asset route, and
syntax checks every studio script block with node when
node is available.

Run:  mf-venv python scratch/check_cinematic_redesign.py
"""
import ast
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


# -- kit assets: route, files, font faces ------------------
check('@web.get("/cinematic/{name}")' in SRC,
      "cinematic asset route exists")
check('.add_local_dir(str(Path(__file__).parent / "cinematic"),' in SRC
      and '"/platform/cinematic")' in SRC,
      "cinematic assets ride into the Modal image (else the route 404s live)")
for name in ("DMSans_400Regular.woff", "DMSans_700Bold.woff",
             "Lora_400Regular_Italic.woff", "sky.webp",
             "sky-square.webp", "scenes.webp", "stills.webp"):
    check((ROOT / "platform" / "cinematic" / name).exists(),
          "kit asset on disk: " + name)
    check('"%s"' % name in SRC, "route allowlists: " + name)
for face in ('font-family:"DM";src:url(/cinematic/DMSans_400Regular.woff)',
             'font-family:"DM";src:url(/cinematic/DMSans_700Bold.woff)',
             'font-family:"Lora";src:url(/cinematic/Lora_400Regular_Italic.woff)'):
    check(face in CSS, "font face declared: " + face[:44])
check('font-family:"DM",Arial,sans-serif' in CSS,
      "body type is DM Sans")

# -- brand is the production brand, untouched ---------------
check('<a class="logo" href="/"><svg width="27" height="27" '
      'viewBox="0 0 48 48"' in HTML, "production logo component intact")
check('<span>Moon<em>factory</em></span>' in HTML,
      "production wordmark intact")
check("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' "
      "viewBox='0 0 48 48'%3E%3Cpath fill='%23818cf8'" in HTML,
      "production favicon intact")

# -- sky, mast, balance -------------------------------------
check('<div class="mf-sky" aria-hidden="true"></div>' in HTML,
      "sky layer in the shell")
check("url(/cinematic/sky.webp)" in CSS, "wide sky artwork wired")
check("url(/cinematic/day-sky-v3.webp)" in CSS,
      "daytime meadow photo wired at phone widths "
      "(Jack, 2026-12-22: the daytime standard for all "
      "mobile views; the night square artwork no longer "
      "paints on mobile)")
check(".mf-sky.mf-sky-dim" in CSS, "sky dims off the Create view")
check('<nav class="mast-nav" aria-label="Studio">' in HTML,
      "mast center navigation present")
for dest in ('id="mast-create"', 'href="/gallery"',
             'href="/library"'):
    check(dest in HTML, "mast destination: " + dest)
check('id="mast-balance"' in HTML and 'id="mast-balance-v"' in HTML,
      "mast balance chip present")
check("const mastBal = $('mast-balance');" in SRC
      and "mastBal.hidden = false;" in SRC
      and "$('mast-balance-v').textContent = '$' + "
      "(u.balance_cents / 100).toFixed(2);" in SRC,
      "balance chip mirrors the real /api/me balance in showStudio")
check("const guestBal = $('mast-balance');" in SRC
      and "guestBal.hidden = true;" in SRC,
      "balance chip hidden while signed out")

# -- hero and composer ---------------------------------------
check('<div class="mfx-hero">' in HTML
      and '<h1>What will you <em>create?</em></h1>' in HTML,
      "reference headline present")
for needle in ("font-family:\"Lora\",Georgia,serif",
               "color:#d1bdff", "--sky-h:clamp(468px,36vw,635px)"):
    check(needle in CSS, "hero/sky value: " + needle)
for needle in (
        "background:linear-gradient(125deg,rgba(33,32,45,.96),"
        "rgba(18,18,26,.97) 70%)",
        "border-radius:26px;padding:20px",
        "backdrop-filter:blur(22px)",
        "background:linear-gradient(105deg,#d6c6ff 2%,#b89dff 97%)",
        "color:#160e2b"):
    check(needle in CSS, "composer value: " + needle[:52])
# Exact composer re-pin (2026-12-19): Generate is the
# composer toolbar's one primary action, rendered by the
# toolbar builder into the action row.
check(SRC.count("btn('generate', ic('stars') + '<strong>Generate</strong>', 'primary generate');") == 1,
      "Generate button keeps its production markup")
check("fold.classList.add('mf-extras');" in SRC,
      "Make a movie fold becomes the extras row")
check("function genLabel(priceCents)" in SRC,
      "the live quote still lands in the Generate label")

# -- rail, sheets, bottom navigation --------------------------
check("grid-template-columns:repeat(4,minmax(0,1fr))" in CSS,
      "model rail is the reference four column poster grid")
check(".models .scard{flex:none;width:auto;aspect-ratio:1.39" in CSS,
      "poster tiles at the reference aspect")
check("grid-template-columns:repeat(2,minmax(0,1fr))" in CSS,
      "two column gallery on phones")
check(".panel{background:#181820" in CSS, "panels are reference sheets")
check("border-radius:23px 23px 0 0" in CSS,
      "bottom sheet shape on phones")
check('<nav class="mf-bottomnav" aria-label="Studio">' in HTML,
      "mobile bottom navigation present")
for dest in ('data-mfnav="tab-create"', 'data-mfnav="tab-clip"',
             'data-mfnav="tab-clone"'):
    check(dest in HTML, "bottom nav destination: " + dest)

# -- perf work untouched --------------------------------------
check("def _studio_shell_cached" in SRC
      and "def _seeded_studio_shell" in SRC,
      "seeded shell cache still in place")
check('window.MF_MODEL_SEED' in SRC and 'window.MF_GALLERY_SEED' in SRC,
      "first paint seeds still emitted")

# -- studio script blocks still parse ---------------------------
node = shutil.which("node")
if node:
    scripts = re.findall(r"<script>(.*?)</script>", HTML, re.S)
    check(len(scripts) >= 4, "page carries its script blocks")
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
print("\nall cinematic redesign pins pass")
