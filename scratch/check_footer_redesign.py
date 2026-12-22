"""Mega footer (Jack, 2026-12-22): "do Moonfactory's
version of this" over two shots of Higgsfield's footer,
plus his dedupe call ("some are duplicates. like help
center and support") and his responsive follow-up
("optimize it for mobile and desktop view according to
how higgsfield does").

The band is now the full sitemap in Moonfactory colors:
a brand block (lockup + the studio headline as tagline)
beside eight real groups in five columns — Create, Video
Models, Image Models, Characters & Soul, Platform,
Resources, Company, Legal — then the address row and the
utility bar from the earlier redesign, unchanged except
that Help center moved into the band.

This check pins, for EVERY footer the app serves (info,
studio, gallery, library):

- the full link inventory below, present in every footer;
- the dedupe: exactly one /help entry and zero /support
  entries per footer (the help center carries the support
  contact form and email, so Support was the duplicate),
  exactly one /gallery entry (Explore; the old Gallery
  twin is gone), and no other duplicated destination
  except magrify.com, which appears twice on purpose
  (the Company column entry and the copyright
  attribution link);
- the model entries: every Video Models / Image Models
  label is a real name in the live-shaped catalog fixture
  and its href carries that lane's pid;
- the structure: .foot-band, .foot-top, .foot-brandcol
  with .foot-tag, .foot-groups with five .foot-colwrap
  wrappers and eight .foot-col groups, .foot-base
  (address left, socials right), .foot-bar holding
  .foot-copy and the .foot-row2 utility nav;
- the responsive CSS in Higgsfield's pattern: the top
  is a flex row at desktop, below 1280px the tagline
  takes its own row and the groups flow 3 across with
  the wrappers at display:contents, and the phone rule
  puts the groups 2 across with the 24px tagline and
  wrapping links;
- the studio deep links the band's studio entries rely
  on (?mode=, ?model=, ?tab= in the mfx init) and the
  /api-docs agents anchor;
- the copyright line stays centered on one line with
  the dofollow Magrify anchor (the standing rule).

Run:  python3 scratch/check_footer_redesign.py
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = (ROOT / "platform" / "app.py").read_text()

fails = []


def check(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


# The full mega-footer inventory (label, href). Every
# entry must appear in every footer.
INVENTORY = [
    ("Video", "/?mode=video"), ("Image", "/?mode=image"),
    ("Audio", "/?mode=audio"), ("Clip", "/?tab=clip"),
    ("Clone", "/?tab=clone"),
    ("Characters", "/library#characters"),
    ("Soul 2.0", "/?model=soul2"), ("Soul ID", "/?model=soul_id"),
    ("Pricing", "/pricing"), ("API docs", "/api-docs"),
    ("MCP and CLI", "/api-docs#agents"),
    ("Explore", "/gallery"), ("Top Models", "/#star-chart"),
    ("Help center", "/help"),
    ("Magrify (company)", "https://magrify.com"),
    ("Acceptable use", "/acceptable-use"),
    ("Magrify (copyright)", "https://magrify.com"),
    ("Cookie Notice", "/cookie-notice"),
    ("Terms", "/terms"), ("Privacy", "/privacy"),
    ("Affiliate Terms", "/affiliate-terms"),
    ("Report a vulnerability", "/security"),
    ("X social", "https://x.com/moonfactoryapp"),
]
VIDEO_MODELS = [
    ("Seedance 2.5", "seedance"), ("Veo 3.1", "veo3"),
    ("Kling 4.0", "kling4"), ("MiniMax H3", "minimax_h3"),
    ("PixVerse V7", "pixverse_v7"), ("Wan 2.2", "wan2.2"),
    ("Grok Imagine Video 1.5", "grok15"),
    ("Hailuo 2.3", "hailuo23"), ("LTX 2.3", "ltx23"),
    ("Vidu Q4", "vidu_q4"),
    ("Gemini Omni 1.2 Flash", "omni12"),
]
IMAGE_MODELS = [
    ("Nano Banana Pro", "nano_banana_pro"),
    ("Nano Banana 3", "nano_banana_3"),
    ("Seedream 5.0 Pro", "seedream5pro"),
    ("GPT Image 2.5 Flare", "gpt_image25_flare"),
    ("Flux 2 Pro", "flux2_pro"), ("Z-Image Turbo", "house"),
    ("Qwen Image Edit", "qwen_edit_unc"),
]
ADDR = "539 W Commerce St Suite 4805, Dallas, TX 75208"
GROUPS = ["Create", "Video Models", "Image Models",
          "Characters &amp; Soul", "Platform", "Resources",
          "Company", "Legal"]

# Model names must be real catalog names: every pid and
# label below is defined by the server catalog in app.py
# itself (the same data /api/config serves). The exact
# pid-to-label pairing is verified against the live
# /api/config in the rendered proof, not here.
for label, pid in VIDEO_MODELS + IMAGE_MODELS:
    check(f'"{pid}"' in APP and label in APP,
          f"footer model {label} ({pid}) is not in the "
          "server catalog")

# Collect the four footers. Three are contiguous markup;
# the library footer is string-concatenated around the
# logo variable, so its source form carries escaped
# quotes — unescape every block and dedupe.
footers = [f.replace('\\"', '"')
           for f in re.findall(r"<footer>.*?</footer>", APP, re.S)
           if "foot-brand" in f]
check(len(footers) == 4,
      f"expected 4 footers (info, studio, gallery, library), "
      f"found {len(footers)}")

for i, f in enumerate(footers):
    hrefs = re.findall(r'href="([^"]+)"', f)
    for label, href in INVENTORY:
        check(f'href="{href}"' in f,
              f"footer {i} lost inventoried link {label} ({href})")
    for label, pid in VIDEO_MODELS + IMAGE_MODELS:
        check(f'<a href="/?model={pid}">{label}</a>' in f,
              f"footer {i} lost model entry {label} ({pid})")
    # Dedupe: one help entry, no support entry, one
    # /gallery entry, and no other repeated destination
    # but magrify.com (company entry + copyright).
    check(hrefs.count("/help") == 1,
          f"footer {i} carries /help x{hrefs.count('/help')}")
    check("/support" not in hrefs,
          f"footer {i} still carries the duplicate /support")
    check(hrefs.count("/gallery") == 1,
          f"footer {i} carries /gallery x{hrefs.count('/gallery')}")
    from collections import Counter
    dupes = {h for h, n in Counter(hrefs).items()
             if n > 1 and h != "https://magrify.com"}
    check(not dupes, f"footer {i} duplicates destinations: {dupes}")
    check(ADDR in f, f"footer {i} lost the Dallas address")
    check("English" in f and "foot-lang" in f,
          f"footer {i} lost the language item")
    check("Cookie Settings" in f,
          f"footer {i} lost the Cookie Settings item")
    check('class="foot-copy"' in f or "foot-copy" in f,
          f"footer {i} lost the copyright line")
    # Structure: band, top, brand block with tagline,
    # groups, base row, utility bar.
    for cls in ("foot-band", "foot-top", "foot-brandcol",
                "foot-tag", "foot-groups", "foot-base",
                "foot-bar", "foot-row2"):
        check(cls in f, f"footer {i} lacks the .{cls} structure")
    check(f.count('class="foot-colwrap"') == 5,
          f"footer {i} does not carry five column wrappers")
    check(f.count('class="foot-col"') == 8,
          f"footer {i} does not carry eight link groups")
    for head in GROUPS:
        check(f'<span class="foot-head">{head}</span>' in f,
              f"footer {i} lacks the {head} group header")
    check("What will you <em>create?</em>" in f,
          f"footer {i} lost the tagline")
    check(f.index("foot-addr") < f.index("foot-social"),
          f"footer {i} base row is not address-then-socials")
    check(f.index("foot-copy") < f.index("foot-row2"),
          f"footer {i} bar is not copyright-then-utility")
    check("nofollow" not in f, f"footer {i} carries a nofollow")

# The studio footer keeps its surviving i18n ids and its
# Cookie Settings preferences button.
studio = next(f for f in footers if 'id="foot-pricing"' in f)
for fid in ("foot-pricing", "foot-characters", "foot-explore",
            "foot-api", "foot-aup", "foot-help",
            "foot-rights", "foot-company-pre",
            "foot-company-post", "foot-lang", "foot-lang-flag",
            "foot-lang-name", "foot-cookie-notice",
            "foot-cookie-settings", "foot-terms",
            "foot-privacy", "foot-affiliate", "foot-report"):
    check(f'id="{fid}"' in studio, f"studio footer lost id {fid}")
for fid in ("foot-gallery", "foot-support"):
    check(f'id="{fid}"' not in studio,
          f"studio footer still carries removed id {fid}")
check('<button type="button" class="foot-linkbtn" '
      'id="foot-cookie-settings">' in studio,
      "studio Cookie Settings is no longer the preferences button")

# Shared CSS: the mega band and the three responsive
# states in Higgsfield's pattern.
for rule in (".foot-band{max-width:1400px",
             ".foot-top{display:flex",
             ".foot-groups{display:flex",
             ".foot-colwrap{display:flex;flex-direction:column",
             ".foot-tag{font-size:40px",
             ".foot-base{display:flex",
             ".foot-bar{background:rgba(255,255,255,.025)"):
    check(rule in APP, f"shared CSS lost the rule: {rule}")
tablet = re.search(r"@media\(max-width:1279px\)\{(.*?)\n  \}",
                   APP, re.S)
check(tablet is not None
      and ".foot-top{display:grid" in tablet.group(1)
      and "grid-template-columns:repeat(3,1fr)" in tablet.group(1)
      and ".foot-colwrap{display:contents}" in tablet.group(1),
      "the below-1280 state no longer flows the groups "
      "3 across with dissolved wrappers")
phone = re.search(r"@media\(max-width:740px\)\{(.*?)\n    \}",
                  APP, re.S)
check(phone is not None
      and ".foot-groups{grid-template-columns:1fr 1fr;" in phone.group(1)
      and ".foot-tag{font-size:24px" in phone.group(1)
      and ".foot-col a{white-space:normal" in phone.group(1),
      "the phone rule no longer puts the groups 2 across "
      "with the small tagline and wrapping links")
check(".foot-cols" not in APP,
      "the old .foot-cols structure is still present")
links_rule = re.search(r"\.foot-links\{([^}]*)\}", APP)
check(links_rule and "flex-wrap:wrap" in links_rule.group(1)
      and "justify-content:center" in links_rule.group(1),
      "the utility nav no longer wraps centered")
check("footer{max-width:960px" not in APP,
      "the old narrow stacked footer rule is still present")

# The deep links the band relies on, and the API docs
# anchor for the MCP and CLI entry.
for pin in ("const wantPid = q.get('model')",
            "const wantMode = { video: 0, image: 1, audio: 2 }",
            "const wantTab = q.get('tab')",
            "sanitizeRestoredState(states[i], lists[i][at])"):
    check(pin in APP, f"studio deep-link handler lost: {pin}")
check('<h2 id="agents">Agents and the command line</h2>' in APP,
      "the /api-docs agents anchor is gone")

# Copyright: centered, one line, dofollow (fix batch 3 rule).
rules = re.findall(r"\.foot-copy\{([^}]*)\}", APP)
check(rules and "align-self:center" in rules[0]
      and "text-align:center" in rules[0]
      and "white-space:nowrap" in rules[0],
      "the copyright line lost its centered one-line rule")

if fails:
    print(f"check_footer_redesign: {len(fails)} failure(s)")
    sys.exit(1)
print(f"check_footer_redesign: PASS ({len(footers)} footers, "
      f"{len(INVENTORY)} inventoried links each, mega sitemap, "
      "deduped, Higgsfield responsive pattern)")
