"""Mega footer build (Jack, 2026-12-22): expand the footer
band into the full sitemap footer, Moonfactory's version of
Higgsfield's, with their responsive pattern. Rewrites the
band markup in all four footers (info, studio, gallery,
library), the shared footer CSS, the utility bars (Help
center moves into the band, Support is deduped away), the
/api-docs agents anchor, and the studio deep-link handler
(?mode= / ?model= / ?tab=) that makes the band's studio
entries land with their surface picked.

Run once against platform/app.py; idempotent-guarded by
assertions on the old markup.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
P = ROOT / "platform" / "app.py"
src = P.read_text()

LOGO = ('<svg width="27" height="27" viewBox="0 0 48 48" '
        'aria-hidden="true"><path fill="#818cf8" '
        'd="M23.3 8A16 16 0 1 0 32.6 37.5A16.5 16.5 0 0 1 23.3 8Z"/>'
        '<path fill="#f5d67a" stroke="#f5d67a" stroke-width="1.6" '
        'stroke-linejoin="round" d="M24 18.5L24 27.5L31.5 23Z"/></svg>')

VIDEO_MODELS = [
    ("Seedance 2.5", "seedance"), ("Veo 3.1", "veo3"),
    ("Kling 4.0", "kling4"), ("MiniMax H3", "minimax_h3"),
    ("PixVerse V7", "pixverse_v7"), ("Wan 2.2", "wan2.2"),
    ("Grok Imagine Video 1.5", "grok15"), ("Hailuo 2.3", "hailuo23"),
    ("LTX 2.3", "ltx23"), ("Vidu Q4", "vidu_q4"),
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


def col(label, links, ids=None):
    ids = ids or {}
    out = [f'<nav class="foot-col" aria-label="{label}">'
           f'<span class="foot-head">{label}</span>']
    for text, href in links:
        idattr = f' id="{ids[text]}"' if text in ids else ''
        out.append(f'<a href="{href}"{idattr}>{text}</a>')
    out.append('</nav>')
    return ''.join(out)


def band(studio=False):
    ids = {}
    if studio:
        ids = {"Pricing": "foot-pricing",
               "Characters": "foot-characters",
               "Explore": "foot-explore",
               "API docs": "foot-api",
               "Acceptable use": "foot-aup",
               "Help center": "foot-help"}
    create = col("Create", [
        ("Video", "/?mode=video"), ("Image", "/?mode=image"),
        ("Audio", "/?mode=audio"), ("Clip", "/?tab=clip"),
        ("Clone", "/?tab=clone")], ids)
    vids = col("Video Models",
               [(n, f"/?model={p}") for n, p in VIDEO_MODELS], ids)
    imgs = col("Image Models",
               [(n, f"/?model={p}") for n, p in IMAGE_MODELS], ids)
    chars = col("Characters &amp; Soul", [
        ("Characters", "/library#characters"),
        ("Soul 2.0", "/?model=soul2"),
        ("Soul ID", "/?model=soul_id")], ids)
    platform_col = col("Platform", [
        ("Pricing", "/pricing"), ("API docs", "/api-docs"),
        ("MCP and CLI", "/api-docs#agents")], ids)
    resources = col("Resources", [
        ("Explore", "/gallery"), ("Top Models", "/#star-chart"),
        ("Help center", "/help")], ids)
    company = col("Company", [("Magrify", "https://magrify.com")], ids)
    legal = col("Legal", [("Acceptable use", "/acceptable-use")], ids)
    wraps = (
        f'<div class="foot-colwrap">{create}</div>'
        f'<div class="foot-colwrap">{vids}{imgs}</div>'
        f'<div class="foot-colwrap">{chars}</div>'
        f'<div class="foot-colwrap">{platform_col}{resources}</div>'
        f'<div class="foot-colwrap">{company}{legal}</div>')
    return (
        '<div class="foot-band"><div class="foot-top">'
        '<div class="foot-brandcol"><span class="foot-brand">'
        + LOGO +
        '<span>Moon<em>factory</em></span></span>'
        '<p class="foot-tag">What will you <em>create?</em></p></div>'
        f'<div class="foot-groups">{wraps}</div></div>')


def band_library():
    """The library footer is string-concatenated around the
    logo variable; emit the same band as concatenated
    literals in that style."""
    b = band(studio=False)
    pre, post = b.split(LOGO)
    lits = []
    lits.append("'<footer>" + pre + "'")
    lits.append("+ logo")
    lits.append("+ '" + post + "'")
    return '\n        '.join(lits)


# ---------------------------------------------------------------
# 0. Utility bars first, while the only Help center anchors
#    in the file are the bar copies: Help center leaves the
#    bar (it will live once, in the band's Resources
#    column), and Support is already only in the band.
# ---------------------------------------------------------------
n = src.count('<a href="/help">Help center</a>')
assert n == 3, f"plain Help center bar links: {n}"
src = src.replace('<a href="/help">Help center</a>', '')
n = src.count('<a href="/help" id="foot-help">Help center</a>')
assert n == 1, f"studio Help center bar link: {n}"
src = src.replace('<a href="/help" id="foot-help">Help center</a>', '')

# Studio i18n: the two elements the mega footer removes
# (Gallery, Support) lose their set() lines (set()
# null-guards, but keep the wiring honest).
for line in ("  set('foot-gallery', 'gallery');\n",
             "  set('foot-support', 'footSupport');\n"):
    assert line in src, line
    src = src.replace(line, '')

# ---------------------------------------------------------------
# 1. The three contiguous footers: replace the band head
#    (foot-band open through the old columns) up to foot-base.
# ---------------------------------------------------------------
# The brandcol adjacency keeps the library footer's string
# literals (which interleave quotes and the logo variable)
# out of this pattern; only the three contiguous footers
# match.
pat = re.compile(
    r'<div class="foot-band"><div class="foot-cols">'
    r'<div class="foot-brandcol">.*?(?=<div class="foot-base">)',
    re.S)
spans = [m for m in pat.finditer(src)]
assert len(spans) == 3, f"expected 3 contiguous bands, found {len(spans)}"
out = []
last = 0
for m in spans:
    out.append(src[last:m.start()])
    # studio footer is the one whose following bar carries ids
    tail = src[m.end():m.end() + 4000]
    is_studio = 'id="foot-rights"' in tail
    out.append(band(studio=is_studio))
    last = m.end()
out.append(src[last:])
src = ''.join(out)

# ---------------------------------------------------------------
# 2. The library footer band (string-concatenated literals).
# ---------------------------------------------------------------
lib_pat = re.compile(
    r"'<footer><div class=\"foot-band\"><div class=\"foot-cols\">'"
    r".*?(?=\s*'<div class=\"foot-base\">')", re.S)
m = lib_pat.search(src)
assert m, "library band not found"
src = src[:m.start()] + band_library() + src[m.end():]

# ---------------------------------------------------------------
# 5. API docs: the agents and command line heading gains the
#    anchor the footer's MCP and CLI entry lands on.
# ---------------------------------------------------------------
old = '<h2>Agents and the command line</h2>'
assert src.count(old) == 1
src = src.replace(old, '<h2 id="agents">Agents and the command line</h2>')

# ---------------------------------------------------------------
# 6. Studio deep links in the mfx init: after the Use prompt
#    handover, before loadSurprisePools().
# ---------------------------------------------------------------
anchor = ("      s.undo = [];\n    }\n  } catch (e) {}\n"
          "  loadSurprisePools();")
assert src.count(anchor) == 1, "init anchor not unique"
deeplink = """      s.undo = [];
    }
  } catch (e) {}
  // Footer deep links (Jack, 2026-12-22): the mega
  // footer's studio entries land with their surface
  // picked, not just on the home page. ?mode=video,
  // image or audio picks the composer mode, ?model=<pid>
  // picks that lane in its own mode (the pid resolution
  // restoreDraft uses, sanitized the same way), and
  // ?tab=clip or clone opens that studio tab the way a
  // tap on its button does. An unknown value changes
  // nothing.
  try {
    const q = new URLSearchParams(location.search);
    const wantMode = { video: 0, image: 1, audio: 2 }[q.get('mode')];
    if (wantMode !== undefined && states[wantMode]) {
      mode = wantMode; s = states[mode];
    }
    const wantPid = q.get('model');
    if (wantPid) {
      const lists = [VIDEOS, IMAGES, AUDIOS];
      for (let i = 0; i < lists.length; i++) {
        const at = lists[i].findIndex(x => x.pid === wantPid);
        if (at >= 0) {
          states[i].id = at;
          sanitizeRestoredState(states[i], lists[i][at]);
          mode = i; s = states[i];
          break;
        }
      }
    }
    const wantTab = q.get('tab');
    if (wantTab === 'clip' || wantTab === 'clone') {
      const tabBtn = document.getElementById('tab-' + wantTab);
      if (tabBtn) tabBtn.click();
    }
  } catch (e) {}
  loadSurprisePools();"""
src = src.replace(anchor, deeplink)

# ---------------------------------------------------------------
# 7. Shared footer CSS: the mega band and Higgsfield's
#    responsive pattern (desktop row at 1280 and up, groups
#    flowing 3 across below that, 2 across on phones).
# ---------------------------------------------------------------
def swap(old, new, count=1):
    global src
    assert src.count(old) == count, f"CSS anchor x{src.count(old)}: {old[:60]}"
    src = src.replace(old, new)


swap("""  /* Footer (Higgsfield-pattern rebuild, 2026-12-22, Jack:
     "improve our footer to be like theirs too ours is messy
     looking. dont forget or leave out any of the nonduplicate
     footer links"): a contained band of tidy link columns
     grouped by kind (Product, Resources, Legal) beside the
     brand lockup, a bottom row inside the band with the
     address on the left and the socials on the right, then a
     separate darker utility bar carrying the centered
     copyright line and the utility links. Every link the old
     stacked footer carried survives; the columns replace the
     two flat wrapping rows that overflowed small viewports. */""",
     """  /* Footer (mega sitemap rebuild, 2026-12-22, Jack:
     "do Moonfactory's version of this" over two shots of
     Higgsfield's footer, with his dedupe call: "some are
     duplicates. like help center and support"): the band is
     now the full sitemap in Moonfactory colors. A brand
     block on the left carries the lockup and the studio's
     own headline as the tagline; beside it, eight real
     groups (Create, Video Models, Image Models, Characters
     & Soul, Platform, Resources, Company, Legal) in five
     columns, every entry a working link (the studio
     entries land with their mode, model or tab picked).
     Help center appears once (it carries the support
     contact form and email, so the old Support entry was
     the duplicate); Explore appears once for /gallery.
     Below the columns, the address row (address left, X
     right), then the darker utility bar with the centered
     copyright line and the utility links. The responsive
     pattern is Higgsfield's own, measured off their live
     footer: at 1280 and up the top is a row (tagline
     block left, five true columns right, paired groups
     stacked in a column); below 1280 the tagline takes
     its own row and the groups flow through a 3 column
     grid (the column wrappers go display:contents, the
     way theirs do); on phones the grid is 2 across, the
     tagline shrinks to 24px, and links may wrap. Two
     deliberate deviations, both from Jack's standing
     rules: the utility bar stays visible on phones
     (theirs hides it; ours carries the only Terms and
     Privacy links) and the X icon stays in the address
     row on phones (theirs hides five text socials; ours
     is the one real social). */""")

swap(".foot-band{max-width:1280px;margin:0 auto;padding:42px 24px 30px;"
     "display:flex;flex-direction:column;gap:34px}",
     ".foot-band{max-width:1400px;margin:0 auto;padding:44px 32px 34px;"
     "display:flex;flex-direction:column;gap:44px}\n"
     "  .foot-top{display:flex;justify-content:space-between;gap:48px}\n"
     "  .foot-brandcol{flex:0 1 360px;min-width:0}\n"
     "  .foot-tag{font-size:40px;line-height:1.08;font-weight:600;"
     "letter-spacing:-.02em;color:var(--ink);margin:24px 0 0}\n"
     "  .foot-tag em{font-family:\"Lora\",Georgia,serif;font-style:italic;"
     "font-weight:400;color:#d1bdff}\n"
     "  .foot-groups{display:flex;gap:56px}\n"
     "  .foot-colwrap{display:flex;flex-direction:column;gap:44px;min-width:0}")

swap(".foot-cols{display:grid;grid-template-columns:1.5fr 1fr 1fr 1fr;"
     "gap:26px 34px}\n  ", "")

swap(".foot-head{color:var(--gray);font-size:12px;font-weight:700;"
     "letter-spacing:.09em;text-transform:uppercase}",
     ".foot-head{color:var(--gray);font-size:15px;font-weight:600}")

swap(".foot-col a{color:var(--faint);text-decoration:none;padding:2px 0}",
     ".foot-col a{color:var(--faint);text-decoration:none;padding:3px 0;"
     "font-size:16px;white-space:nowrap}")

# The tablet state goes right after the base footer rules,
# before the brand lockup note.
swap("  /* Fix batch 3 (2026-12-19): the footer lockup IS the",
     """  @media(max-width:1279px){
    .foot-top{display:grid;gap:40px}
    .foot-brandcol{flex:none}
    .foot-groups{display:grid;grid-template-columns:repeat(3,1fr);
      gap:40px 32px}
    .foot-colwrap{display:contents}
  }
  /* Fix batch 3 (2026-12-19): the footer lockup IS the""")

# The phone block trades the old column rule for the mega
# grid's two-across state and the small tagline.
swap(".foot-band{padding:32px 16px 24px;gap:26px}",
     ".foot-band{padding:32px 16px 24px;gap:30px}")
swap(".foot-cols{grid-template-columns:1fr 1fr}",
     ".foot-groups{grid-template-columns:1fr 1fr;gap:30px 24px}\n"
     "    .foot-tag{font-size:24px;margin-top:16px}\n"
     "    .foot-col a{white-space:normal;font-size:14px}")

P.write_text(src)
print("mega footer build applied")
