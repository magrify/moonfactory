"""Local checks for the Titles fold into Create (2026-11-18).
No Modal calls, no network: imports the platform module and pins
the studio surface at source level. The Titles tab and its pane
are gone; title cards are one entry in the Create model picker,
marked free; picking the entry swaps the composer to the template
form; submission still goes through /api/templates, so the job
kind, the Kaggle dispatch, and the pricing rules (zero credits,
paid 20 a day, unpaid against the five free lifetime clips) are
the lane's own, unchanged.

Run:  modal-venv python scratch/check_titles_fold.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))

import app  # noqa: E402

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)
    return cond


SRC = (ROOT / "platform" / "app.py").read_text()
HTML = app.APP_HTML

# --- the tab and the pane are gone --------------------------------------
check('id="tab-titles"' not in HTML, "studio tab bar has no Titles button")
check('id="titles-pane"' not in HTML, "studio has no titles pane")
check('id="make-title"' not in HTML, "the pane's own button is gone")
check("which === 'titles'" not in SRC, "showTab no longer maps a titles pane")
check("showTab('titles')" not in SRC, "nothing routes to a titles tab")
check("$('tab-titles')" not in SRC, "no tab wiring for titles remains")
check("$('titles-pane')" not in SRC, "no pane wiring for titles remains")

# --- the picker entry -----------------------------------------------------
check("const TITLE_CARDS_ID = 'title_cards'" in SRC,
      "the picker entry has a stable id")
catalog = SRC.split("function buildCatalog()", 1)[1].split(
    "function applyModelGates()", 1)[0]
check("tc.value = TITLE_CARDS_ID" in catalog,
      "buildCatalog appends the title cards entry")
check("tc.textContent = 'Title cards'" in catalog,
      "the entry is labeled with its plain name, the group marks it free")
check("freeGroup.appendChild(tc)" in catalog,
      "the entry lands in the picker Free group")
check("freeGroup.label = 'Free Templates and Tools'" in catalog,
      "the picker carries a Free Templates and Tools group")
check("sel.appendChild(freeGroup)" in catalog,
      "the Free group lands in the model picker")
check(catalog.index("sel.appendChild(freeGroup)")
      < catalog.index(".filter(m => classOf(m) === cls && matches"),
      "the Free group leads the picker, ahead of the paid models")
check(catalog.index("freeGroup.appendChild(tc)")
      < catalog.index("freeGroup.appendChild(sh)"),
      "title cards lead the Free group")
check("o.disabled = false" in SRC,
      "the paid gate never disables the free entry")
check("Nothing disables or resets a" in SRC,
      "the paid gate never resets a free account off the entry")

# --- the form swap ---------------------------------------------------------
# Exact composer re-pin (2026-12-19): title cards are a
# composer entry, not a static form. Picking Title cards in
# the model list swaps the composer to the template fields
# the entry carries (the title template's headline and
# subline, plus the shared color and aspect fields the served
# template definition adds), and submission still posts to
# /api/templates (payload-proven in the port's template
# harness). The four style blocks (title, captions, stat,
# promo) are the served template definitions the entry's
# style field switches between, asserted server side below
# and in the HF_TEMPLATES pins. The old inputs' maxlength
# attributes were presentation of the static form; the
# server-side field cleaning (hf_clean_fields) is unchanged.
check("const e = tplEntry('title_cards', 'Title cards');" in SRC
      and "e.titleCards = true;" in SRC,
      "the composer carries the Title cards entry in Create")
check("e.fields = TPL_FIELDS.title.map(f =>" in SRC
      and "title: [['headline', 'Title', 'text'], "
      "['subline', 'Subtitle', 'text']]" in SRC,
      "the entry's form takes the headline and the subline")
check(SRC.count("tplEntry('title_cards', 'Title cards')") == 1,
      "exactly one Title cards entry exists in the composer")
check("if (m === TITLE_CARDS_ID) { showTitleCardForm(); return; }" in SRC,
      "picking the entry swaps the form in updateModelUI")
swap = SRC.split("function showTitleCardForm()", 1)[1].split(
    "function updateModelUI()", 1)[0]
check("$('titlecard-fields').style.display = ''" in swap,
      "the swap shows the title form")
for el in ("$('dropzone')", "$('prompt')",
           "$('length-house')", "$('length-api')", "details.more",
           "$('api-opts')", "$('house-price')", "$('botcheck2')"):
    check(el in swap, f"the swap hides the video only field {el}")
check("'botcheck4'" in SRC.split("function renderBotChecks()", 1)[1].split("}", 1)[0],
      "the title form's bot check widget is rendered")
check("botId: 'botcheck4'" in SRC,
      "the template submit reads the title form's own widget")
check("$('house-price'), $('botcheck2')]) if (el) el.style.display = '';" in SRC,
      "the video restore path brings the card bot check back")
check("$('create').textContent = 'Make it for free'" in swap,
      "the shared button becomes the free lane's button")
check("for (const name of ['title', 'captions', 'stat', 'promo'])"
      in SRC, "the style switcher still swaps the four field blocks")
check("if (model === TITLE_CARDS_ID) return buildTitleCard();"
      in SRC, "the Create button routes title cards to the template build")

# --- submission still dispatches the template lane -------------------------
check("function buildTitleCard()" in SRC,
      "the template build survives as a named function")
check("endpoint: '/api/templates'" in SRC,
      "submission still posts to /api/templates")
check("const payload = { template: t, color: $('tpl-color').value };" in SRC,
      "the payload still carries the picked style and color")
check("await fetch('/api/templates/upload'" in SRC,
      "captions uploads still use the template upload route")
lane = SRC.split("# -- template lane", 1)[1].split(
    '@web.get("/api/jobs/{job_id}/thumb")', 1)[0]
check('"kind": "template"' in lane, "jobs keep the template kind")
check('"lane": "template"' in lane, "jobs keep the template lane")
check('"charged_cents": 0' in lane, "template jobs still charge zero")
check("TEMPLATE_DAILY_CAP_PAID" in lane,
      "paid accounts still hit the daily cap")
check("FREE_CLIPS_TOTAL" in lane,
      "unpaid renders still count against the free lifetime clips")
check("_hf_maybe_trigger()" in lane,
      "creation still wakes the Kaggle worker")
check(app.TEMPLATE_DAILY_CAP_PAID == 20, "the paid daily cap is still 20")
check(set(app.HF_TEMPLATES) == {"title", "captions", "stat", "promo",
                                 "story", "sting", "explainer",
                                 "explainer_pop", "explainer_energy",
                                 "kinetic", "intro", "outro", "chart",
                                 "turntable3d", "globe3d", "citypin3d",
                                 "house3d", "bars3d", "presenter",
                                 "showcase3d", "logodraw", "diagram",
                                 "particles", "vectorscene",
                                 "laptopreveal", "stickman"},
      "the starter templates, the motion wing and the motion pack "
      "templates all exist server side")
check(app.HF_TEMPLATES["title"]["fields"] == ("headline", "subline"),
      "the title card still takes a headline and a subline")

# --- the library label is untouched ----------------------------------------
check('(job.get("template_name") or "Title card")' in SRC,
      "library rows still label template jobs by their template name")

if failures:
    print("TITLES FOLD CHECK FAILURES:")
    for f in failures:
        print(" -", f)
    sys.exit(1)
print("ALL TITLES FOLD CHECKS PASSED")
