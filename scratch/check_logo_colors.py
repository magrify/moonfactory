"""Fix batch 3 (2026-12-19): the lab logos carry their real
brand colors.

Jack, with the YouArt picker screenshot he had sent three
times: "why are all the logos white? did u not look at this."
Fix batch 2 shipped simple-icons glyphs with one near-white
fill (#EDEBFA) baked into every file, so every mark rendered
white on our dark surfaces. In the reference the marks carry
their brand colors: ByteDance's four bars run #325AB4,
#3C8CFF, #00C8D2, #78E6DC (ByteDance's own published logo
colors), MiniMax's waveform runs a pink-to-red gradient,
Google's G is multicolor. This check pins the fix:

- the color brands' served asset files contain their real
  brand color values (genuine multicolor artwork from the
  LobeHub color set, or the lab's official primary color as
  the glyph fill), and none of them is a lone #EDEBFA fill;
- only the marks whose own brand treatment is monochrome
  (ElevenLabs, Suno, OpenAI, xAI, Midjourney, Runway, Black
  Forest Labs) or whose color artwork could not be sourced
  (Ideogram, Pika, Krea, Lightricks, Recraft) may keep the
  near-white fill, and each such file is named here;
- nothing in app.py whitens logo rendering: no CSS filter,
  grayscale, invert, or opacity trick on the picker or tile
  logo classes, and the logo route serves the files as-is.

Run:  mf-venv python scratch/check_logo_colors.py
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOGOS = ROOT / "platform" / "cinematic" / "logos"
APP = (ROOT / "platform" / "app.py").read_text()

WHITE = "#EDEBFA"

# Marks allowed to stay near-white, with the reason each is
# genuinely monochrome or unsourceable in color. Any other
# file found wearing a lone white fill fails this check.
WHITE_OK = {
    "elevenlabs": "ElevenLabs' mark is black/white by brand",
    "suno": "Suno's mark is white on dark in Suno's own UI",
    "openai": "OpenAI's current brand mark is monochrome",
    "xai": "xAI's mark is monochrome",
    "midjourney": "Midjourney's mark is monochrome",
    "runway": "Runway's mark is monochrome",
    "flux": "Black Forest Labs' mark is monochrome",
    "ideogram": "no color artwork sourceable; mark ships "
                "monochrome in both icon sets",
    "pika": "no color artwork sourceable; mark ships "
            "monochrome in both icon sets",
    "krea": "absent from the LobeHub set; no verified "
            "official color artwork found",
    "lightricks": "mark ships monochrome in the LobeHub set",
    "recraft": "mark ships monochrome in both icon sets",
    "sonilo": "Sonilo's mark ships white on dark in Sonilo's "
              "own UI (logo-labs pass, 2026-12-19)",
    "vidlab": "VidLab's mark is white on black by brand "
              "(logo-labs pass, 2026-12-19)",
    "vidra": "Vidra is VidLab's own model and wears VidLab's "
             "white-on-black mark (logo-labs pass, 2026-12-19)",
}

# Brand color values that must appear in each treated file.
MUST_CARRY = {
    # ByteDance's four bars, the lab's own published colors.
    "bytedance": ["#325AB4", "#3C8CFF", "#00C8D2", "#78E6DC"],
    # MiniMax's gradient, pink to red (the reference shot).
    "minimax": ["#E2167E", "#FE603C"],
    # Google's G, all four colors.
    "google": ["#4285F4", "#34A853", "#FBBC05", "#EB4335"],
    # Microsoft's four squares.
    "microsoft": ["#F25022", "#7FBA00", "#00A4EF", "#FFB900"],
    # Single-color glyphs in the lab's official primary color.
    "nvidia": ["#76B900"],
    "anthropic": ["#D97757"],
    "deepseek": ["#4D6BFE"],
    "zhipu": ["#3859FF"],
    "alibaba": ["#FF6A00"],
    "moonshot": ["#027AFF"],
    "fal": ["#EC0648"],
    # Logo-labs pass (2026-12-19): the new labs' brand colors.
    "skyreels": ["#4D5EFF", "#00FFCE"],
    "longcat": ["#29E154"],
    "happyhorse": ["#FF6A00"],
    "happywan": ["#FF6A00"],
    "higgsfield": ["#D1FE17"],
    "magi": ["#8E612A"],
}

fails = []


def check(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


files = {p.stem: p.read_text() for p in LOGOS.glob("*.svg")}
# The registry adds FramePack and the TBC mark for Mischief 1.
# Catalog expansion wave 2 (Dec 22, 2026) adds the Baidu,
# Bria and HiDream monograms; wave 3 adds the HeyGen and
# Kandinsky Lab monograms. All seven are drawn marks, not
# original brand assets.
new_marks = {"framepack", "tbc", "baidu", "bria", "hidream",
             "heygen", "kandinsky"}
check(new_marks <= set(files), "missing a drawn monogram logo")
check(len(set(files) - new_marks) == 43,
      f"expected 43 original marks plus the drawn monograms, found {len(files)} logos")

for name, text in sorted(files.items()):
    fills = set(re.findall(r'fill="([^"]+)"', text))
    stops = set(re.findall(r'stop-color="([^"]+)"', text))
    strokes = set(re.findall(r'stroke="([^"]+)"', text))
    colors = {c.upper() for c in fills | stops | strokes}
    if name in WHITE_OK:
        continue
    if name == "moonfactory":
        check("#EDEBFA" not in text,
              "moonfactory.svg lost its own colors")
        continue
    check(fills != {WHITE},
          f"{name}.svg is still a lone near-white fill")
    check(WHITE not in colors,
          f"{name}.svg still carries the white fill {WHITE}")
    real = {c for c in colors
            if c not in {"#000", "#000000", "#FFF", "#FFFFFF",
                         "NONE", "CURRENTCOLOR"}
            and not c.startswith("URL(")}
    check(bool(real),
          f"{name}.svg carries no real brand color: {sorted(colors)}")

for name, wanted in MUST_CARRY.items():
    check(name in files, f"{name}.svg missing")
    if name in files:
        have = files[name].upper()
        for color in wanted:
            check(color in have,
                  f"{name}.svg must carry brand color {color}")

# Nothing in the app whitens the rendered logos: no filter of
# any kind on the picker or tile logo classes, and the logo
# route is a plain FileResponse of the asset on disk.
for cls in (".mf-pick-logo", ".mtile-logo"):
    for m in re.finditer(re.escape(cls) + r"\{([^}]*)\}", APP):
        check("filter" not in m.group(1),
              f"CSS rule for {cls} applies a filter: {m.group(1)}")
check("grayscale" not in APP.lower(),
      "app.py mentions grayscale somewhere")
logo_js = re.findall(r"mf-pick-logo.{0,200}", APP, re.S)
check(all("filter" not in s for s in logo_js),
      "logo-building JS sets a filter")
check('FileResponse(path, media_type="image/svg+xml"' in APP,
      "the logo route no longer serves the files as-is")

if fails:
    print(f"check_logo_colors: {len(fails)} failure(s)")
    sys.exit(1)
print(f"check_logo_colors: PASS ({len(files)} logos, "
      f"{len(MUST_CARRY)} color-pinned, {len(WHITE_OK)} "
      "white-by-brand)")
