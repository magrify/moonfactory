"""Local checks for the 2026-12-22 Higgsfield parity pass.

Pins what Jack ordered, in the order he ordered it:

1. The signed out header carries a language switcher, a
   Pricing link with the badge "5 FREE CLIPS" in all caps
   and no exclamation mark, a Get started button, and a
   profile icon button where Sign in used to sit.
2. Explore lost its header icon; Library and Characters
   live in the profile menu, not the header nav.
3. The leaderboard is named by one constant, "Top Models",
   and its scores come from recorded votes only (the vote
   route appends to the stored vote list; the read route
   recomputes from that list; nothing is seeded).
4. The FAQ closes the home page and the pricing page, and
   both end on "Are you ready?" over a Get started button.
5. The unlocked line stands in the Get started flow, on
   the pricing page, and in the FAQ answers: every model
   and every feature unlocks on a top up or a plan.
6. The composer setting is "Characters", never the
   singular as a label: the group, the strip chip ahead of
   Refs, and the cast picker that adds and removes picks
   by tap, with the first pick leading. Added picks ride
   as extra_character_ids beside the lead's character_id.

No Modal, no network, no deploys: reads app.py and pins
markup, copy, and wiring.

Run:  mf-venv python scratch/check_higgsfield_parity_2026_12_22.py
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "platform"))

import app  # noqa: E402

SRC = (ROOT / "platform" / "app.py").read_text()
HTML = app.APP_HTML
fails = []


def check(cond, msg):
    print(("ok   - " if cond else "FAIL - ") + msg)
    if not cond:
        fails.append(msg)


# 1. Signed out header.
check('id="nav-pricing-badge">5 FREE CLIPS<' in HTML,
      "pricing badge reads 5 FREE CLIPS in all caps")
check("5 FREE CLIPS!" not in SRC and "FREE CLIPS!" not in SRC,
      "no exclamation mark on the free clips badge")
check('id="nav-get-started"' in HTML and 'id="lang-btn"' in HTML
      and 'id="nav-signin"' in HTML,
      "get started, language, and profile icon buttons in the header")
check('class="profile-icon-btn" id="nav-signin"' in HTML,
      "sign in is a profile icon button")
check("const MF_I18N = {" in SRC and "mfApplyLang" in SRC,
      "the language switcher carries real string tables")

# 2. Header moves.
mast = HTML[HTML.index('<nav class="mast-nav"'):HTML.index("</nav>")]
check("Explore" in mast and "<svg" not in mast.split("Explore")[0]
      .rsplit('id="nav-explore"', 1)[-1],
      "explore rides the header with no icon")
check('href="/library"' not in mast, "library left the header nav")
menu = HTML[HTML.index('id="profile-menu"'):HTML.index('id="menu-logout"')]
check('id="menu-library"' in menu and 'id="menu-characters"' in menu,
      "library and characters live in the profile menu")

# 3. Top Models.
check('STAR_CHART_NAME = "Top Models"' in SRC,
      "the leaderboard name is one constant, Top Models")
check('"/api/star-chart/vote"' in SRC and '"votes"' in SRC
      and "STAR_CHART_VOTE_CAP" in SRC,
      "votes are recorded server side and read back")
_stats = SRC[SRC.index("def _star_chart_stats"):
             SRC.index("def _star_chart_rows")]
check("meta.get(STAR_CHART_META_KEY)" in _stats
      and '"w":' not in _stats and "votes.append" not in _stats,
      "the chart stats only read the recorded votes")

# 4 and 5. FAQ and the unlocked line.
check('id="faq"' in HTML and "Are you ready?" in HTML
      and 'id="faq-get-started"' in HTML,
      "home FAQ ends on Are you ready with a Get started button")
check("_faq_html()" in SRC and "Are you ready?" in app._faq_html(),
      "pricing page FAQ ends the same way")
unlock = ("Every model and every feature unlocks when you "
          "top up or pick a plan.")
check(HTML.count(unlock) >= 2, "unlocked line in the studio shell")
check(unlock in app._faq_html(), "unlocked line in the shared FAQ")
check("Everything unlocked" in SRC, "unlocked section on pricing")

# 6. Characters.
check("g.Characters = characterFields();" in SRC,
      "the settings group is named Characters")
check("btn('edit:Characters', ic('person') + 'Characters'" in SRC,
      "the strip chip reads Characters and opens the group")
check("{ label: 'Characters', kind: 'characters' }" in SRC,
      "the cast field is the multi pick kind")
check("data-char-toggle=" in SRC and "data-char-remove=" in SRC,
      "tap to add, chips with a remove control")
check("body.extra_character_ids = extras;" in SRC,
      "added picks ride beside the lead character_id")
check('"extra_character_ids"' in SRC,
      "the server accepts added characters")
check("this model takes one character at a time" in SRC,
      "lanes that take one refuse added picks in plain words")
for old in ("g.Character = characterFields();",
            "btn('edit:Character',",
            "{ label: 'Cast', kind: 'character' }",
            "edit('Character')"):
    check(old not in SRC, f"the singular setting is gone: {old}")

print()
print("FAILURES:", len(fails))
raise SystemExit(1 if fails else 0)
