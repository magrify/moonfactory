"""QA audit follow-up pass pins (2026-12-20).

One pin per behavior the follow-up changed, so a later
edit cannot quietly undo the audit fixes: L2 strip
labels and frame icons, L3 duration spoken value, L4
page turn names, L5 seed group name, L6 read-only fixed
values and the summary speed word, L7 Kling preset
labels, L8 picker pinning, L9 filter chips, L10 one row
per model name (cheapest route kept, no Option markers;
re-pinned 2026-12-20 on Jack's order; uncensored lanes
fold in their own class under an Uncensored header),
L12 stem gating, L14
the one movie sequence, L15 named states and Reuse
settings, L16 Explore and Use prompt, L17 audio in Help
and Pricing.
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "platform"))
import app  # noqa: E402
import pricing  # noqa: E402

src = (ROOT / "platform" / "app.py").read_text()
fails = []


def check(cond, msg):
    if not cond:
        fails.append(msg)


# L2
check("Audio guide" in src and "Music & speech" in src
      and "Video sound tools" in src, "L2 strip labels missing")
check("btn('soundtrack', 'Video audio tools'" not in src,
      "L2 old soundtrack label remains")
check('M5 5v14' in src and 'M19 5v14' in src,
      "L2 distinct frame icons missing")

# L3
check("function durText" in src and "aria-valuetext" in src,
      "L3 duration spoken value missing")

# L4
check("function pageTurnLabel" in src and "'More · '" in src,
      "L4 page turn naming missing")

# L5
check("f.cid === 'seed'" in src and "'Seed'" in src,
      "L5 seed group rename missing")

# L6
check('class="fixedval"' in src and ".fixedval" in src,
      "L6 read-only fixed value missing")

# L7
check("resLabels" in src and "sizeLabels[s]" in src,
      "L7 preset label wiring missing")

# L8 + L9
# L8 re-pinned 2026-12-20: the flex pinning layout collapsed the
# picker sheet to its title bar on real iOS Safari (flex:1 /
# min-height:0 wrappers around an overflow:auto #results give the
# dialog no content height). The restored shape is the plain sheet
# layout of 2026-12-19: no .picking rules anywhere, the sheet keeps
# its own overflow scroll, and pickList scrolls the sheet itself.
check("#sheet[open].picking" not in src and "classList.add('picking')" not in src,
      "L8 restored sheet layout regressed: picker flex pinning is back")
check("sheetEl.scrollTop +=" in src,
      "L8 pickList must scroll the sheet to the current choice")
check('#sheet .pills button[aria-pressed="true"]' in src
      and "min-height: 44px" in src, "L9 filter chips missing")

# L10 — re-pinned 2026-12-20: Jack ordered the duplicate
# rows gone ("just put the cheaper ones don't duplicate"),
# so the pin now asserts the dedupe shape instead of the
# markers: one row per model name, cheapest route kept,
# no "· Option N" naming anywhere in the composer.
check("function displayName" in src and "function enhDisplayName" in src
      and "function dedupeByName" in src and "function dedupePickerList" in src
      and "LANE_ALIAS" in src
      and "videoLaneCost" in src, "L10 dedupe machinery missing")
check("' · Option '" not in src and "+ ' · Option ' +" not in src,
      "L10 Option markers are back")
# Seedream 5.0 Pro exception (Jack, 2026-12-20): the name
# keeps seedream5pro, the standard route that takes
# reference images, over the cheaper seedream5pro_unc
# route that takes none. The pin keeps later dedupe work
# from silently reverting Jack's call. The override rides
# the standard class of the images fold; the unc route
# survives on its own under the Uncensored header.
check("const DEDUPE_KEEP = { 'Seedream 5.0 Pro': 'seedream5pro' }" in src
      and "keepByName" in src
      and "(a, b) => (a.price || 0) < (b.price || 0), DEDUPE_KEEP, e => !!e.unc)" in src,
      "Seedream 5.0 Pro dedupe override missing or unwired")
# Uncensored category (Jack, 2026-12-20): uncensored lanes
# are their own picker category. They never compete with
# standard lanes in the fold, and refreshPick renders them
# after the standard groups under an Uncensored header.
check("VIDEOS = dedupePickerList" in src and "IMAGES = dedupePickerList" in src
      and "ENH = dedupePickerList" in src
      and "e => e.group === 'uncensored'" in src,
      "L10 uncensored class fold missing")
check('<div class="tierhead">Uncensored</div>' in src
      and "unc: !!x.unc" in src
      and "unc: e.group === 'uncensored'" in src,
      "L10 Uncensored picker section missing")

# L12
check("split_stem_advanced" in src and "stem_name" in src
      and "fieldRaw(typeField)" in src, "L12 stem gating missing")

# L14
check("1 · Character" in src and "4 · Join" in src
      and "libclips" in src and "Join clips already in your library" in src,
      "L14 one movie sequence missing")
check("Step 1 of 4" not in src, "L14 legacy step labels remain")

# L15
check("function jobStatusLabel" in src and "'Processing'" in src
      and "'Canceled'" in src, "L15 named states missing")
check("data-reuse" in src and "mf-reuse-job" in src
      and '"image_model": job.get("image_model")' in src,
      "L15 reuse settings missing")

# L16
check("<title>Explore · Moonfactory</title>" in src
      and "mf-use-prompt" in src and "Use prompt" in src,
      "L16 Explore naming or Use prompt missing")
check("Community gallery" not in src, "L16 old gallery name remains")

# L17
page = app._pricing_page()
check("video, photo, and audio models" in page
      and "<h2>Audio</h2>" in page, "L17 pricing audio section missing")
gs = app.HELP_PAGES["getting-started"][2]
check("Audio work" in gs and "Making a movie" in gs
      and "Reuse settings" in gs, "L17 getting started coverage missing")
check("<h2>Audio</h2>" in app.HELP_PAGES["pricing"][2],
      "L17 help pricing audio section missing")
check("Music, voice, and sound work" in app.HELP_PAGES["audio"][2],
      "L17 audio help coverage missing")
check(len(pricing.AUDIO_LANES) >= 19, "audio lane count drifted")

if fails:
    print("FAIL check_qa_followup")
    for f in fails:
        print(" -", f)
    sys.exit(1)
print("PASS check_qa_followup")
