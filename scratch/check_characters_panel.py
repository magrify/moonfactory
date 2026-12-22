#!/usr/bin/env python3
"""The Characters panel in Jack's mockup shape (2026-12-22).

Jack's order: the Characters panel takes the mockup's
look — in-scene photo cards with name overlays, a count
badge, a Lead tag, saved character cards with a + tap,
search over the saved characters, a create column with
a dashed upload area, a name field, an appearance and
notes field, and a selected-count footer with Use and
Cancel — with NO separator lines, and the settings tab
buttons (Characters, Lens, Look, ...) untouched. The
follow-up correction: nothing is decorative. The Lead
is a real per-scene role and Appearance and notes is a
real stored field.

What this pins:

- Source: the panel renderer and its parts; the Lead
  machinery (s.leadId in the state, the draft save, the
  model cache, the editor snapshot; effectiveLead and
  setLead; charFields naming the lead as character_id
  and the rest as extra_character_ids); the create
  path reading the spec's real field labels; the panel
  CSS carrying no border-top or border-bottom (the
  separator lines Jack refused); the tab row markup
  and the editor bars byte-identical to before.
- A node journey over the real pick, unpick, setLead
  and charFields functions: the first pick leads, a
  marked lead moves the role, the submit body names
  the lead first, removing the lead falls back.
- A Chromium journey on the served split shell (only
  the user scoped APIs stubbed, with fixture
  characters): the panel renders with photos and
  letter tiles, the badge counts, + adds, Lead moves,
  search filters, create posts the name and the notes
  as the character description and lands in the scene,
  the × removes, Cancel closes. Screenshots land in
  ~/workspace/moonfactory-characters-panel-proof.

Follow-ups (2026-12-22, from the live click-through
and Jack):

- The borders INSIDE the Create a character form are
  part of the design (the dashed Upload area, the
  name and notes field borders): the global button
  reset outranked the panel's class rules and stripped
  them, along with the lavender Create and Use fills.
  Pins: the cinematic override rules exist, and the
  journey asserts the computed styles (dashed border
  and tint on the add and upload areas, the gradient
  on Create, a clearly visible field border).
- The saved characters load and render on panel
  open: the panel used to render from the still
  empty cache and keep the false "No saved
  characters yet" until a click rebuilt it. Pins:
  the load state, the deduped fetch, the in-place
  rebuild when the load lands, the panel open kick,
  and a loading line that stands in for the empty
  claim. The journey replays it with a deliberately
  slowed character list: no click, the list simply
  appears; and an account with truly none still
  gets the empty claim.
- Clean scrolling: the section heads stick to the
  top of the values scroller instead of sliding
  half cut under its edge. Pins: the sticky rule
  and the scroll padding; the journey scrolls and
  measures the stuck head fully visible at the top.
- Smooth scrolling (2026-12-22, the live retest):
  an animated scroll toward the create form
  overshot to the bottom and snapped back. The
  scroller is a center-aligned grid with the
  browser's scroll anchoring on, so the anchor kept
  re-solving the position against the centered
  origin while the heads stuck and unstuck. Pins:
  while the panel is open the scroller lays out
  from the top (align-content: start) with
  anchoring off (overflow-anchor: none). The
  journey wheels through the panel in steps under
  a per-frame recorder and asserts a monotonic
  scroll that settles where it was left, no
  content shift while the card photos land (they
  sit in aspect-ratio boxes), and every create
  form field fully visible at a real scroll
  position. Screenshots at the top, middle and
  bottom of the stepped scroll.

Run:  python3 scratch/check_characters_panel.py
"""

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
SRC = (ROOT / "platform" / "app.py").read_text()
failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)


# ---------------------------------------------------------------
# Source pins
# ---------------------------------------------------------------
check("function renderCharacterPanel()" in SRC,
      "the Characters panel renderer is missing")
for needle, what in [
    ("In this scene", "the In this scene heading"),
    ("charbadge", "the count badge"),
    ("Saved characters", "the Saved characters heading"),
    ("data-char-lead=", "the Make lead control"),
    ("leadtag", "the Lead tag"),
    ("data-char-search", "the saved character search"),
    ("data-char-add=", "the Add another card"),
    ("Upload reference photo", "the dashed upload area"),
    ("Appearance and notes (optional)", "the appearance and notes field"),
    ("Create & add to scene", "the create button"),
    ("charuse", "the Use button"),
    ("characters selected", "the selected-count footer"),
    ("/image/0", "the character photo route on the cards"),
]:
    check(needle in SRC, what + " is missing")

check("function effectiveLead()" in SRC and "function setLead(" in SRC,
      "the Lead machinery (effectiveLead/setLead) is missing")
check("charId: '', charIds: [], leadId: ''" in SRC,
      "the state carries no leadId")
check("leadId: st.leadId" in SRC,
      "the draft save does not persist leadId")
check("leadId: s.leadId" in SRC,
      "the model cache or editor snapshot does not persist leadId")
check("body.character_id = lead" in SRC
      and "id !== lead" in SRC,
      "charFields does not name the lead as character_id "
      "with the rest as extras")
check("findField('New character name')" in SRC
      and "findField('Character name')" not in SRC,
      "saveCharacterFromEditor does not read the spec's "
      "real field labels")
check("function tabFields(" in SRC
      and "f.kind === 'characters' || f.kind === 'checks'" in SRC,
      "the Characters tab does not render as one panel")
check("data-char-search-toggle" in SRC and "charSearchText" in SRC,
      "the saved character search is not wired")

# Follow-up pins (2026-12-22): the form borders, the
# on-open character load, the sticky section heads.
check(".mfx-hero #values .charpanel .charadd,\n"
      ".mfx-hero #values .charpanel .charupload {" in SRC
      and ".mfx-hero #values .charpanel .charcreate," in SRC,
      "the cinematic restore of the panel's button shapes "
      "(dashed areas, lavender fills) is missing")
_field_rule = ""
if ".mfx-hero #values .charpanel .charfield," in SRC:
    _field_rule = SRC.split(
        ".mfx-hero #values .charpanel .charfield,", 1)[1] \
        .split("}", 1)[0]
check("var(--line-strong)" in _field_rule,
      "the panel field border is not the visible strength")
check("let charactersLoaded = false;" in SRC
      and "let charactersFetch = null;" in SRC,
      "the character load state is missing")
check("function rerenderOpenCharacterPanel()" in SRC
      and "rerenderOpenCharacterPanel();" in SRC,
      "the open panel is not rebuilt when the load lands")
check("Loading your saved characters." in SRC,
      "the panel has no loading line for the saved list")
check("if (ed.querySelector('.charpanel')) refreshCharacters();" in SRC,
      "opening the panel does not start the character load")
_head_rule = ""
if ".mfx-hero #values .charpanel .charhead {" in SRC:
    _head_rule = SRC.split(
        ".mfx-hero #values .charpanel .charhead {", 1)[1] \
        .split("}", 1)[0]
check("position: sticky" in _head_rule,
      "the panel section heads do not stick while scrolling")
check("#values:has(.charpanel)" in SRC
      and "scroll-padding-top" in SRC,
      "the panel scroller has no scroll padding for the stuck heads")
_glide_rule = ""
_glide_needle = ".mfx-hero #values:has(.charpanel) {\n  align-content: start;"
if _glide_needle in SRC:
    _glide_rule = _glide_needle + SRC.split(
        _glide_needle, 1)[1].split("}", 1)[0]
check("align-content: start" in _glide_rule
      and "overflow-anchor: none" in _glide_rule,
      "the panel scroller is not top-anchored with scroll "
      "anchoring off (the overshoot and snap-back fix)")

# No separator lines: the panel CSS block (from its
# banner comment to the end of its media query) must
# not draw a horizontal rule between sections.
_panel_css = ""
if "The Characters panel (Jack's mockup" in SRC:
    _panel_css = SRC.split("The Characters panel (Jack's mockup", 1)[1] \
        .split("@media(max-width:820px)", 1)[0]
check(bool(_panel_css)
      and "border-top" not in _panel_css
      and "border-bottom" not in _panel_css,
      "the panel CSS is missing or draws a separator line")
check(".charcols{display:flex" in _panel_css
      and ".chargrid{display:grid" in _panel_css,
      "the panel layout CSS is missing")

# The tab buttons and the editor bars are untouched:
# their markup lines are the pre-restyle ones.
check('<div id="tooltabs">${names.map(n =>' in SRC
      and "btn('edit:' + n, esc(mfSetT(n)), 'mini'" in SRC,
      "the settings tab row markup changed")
check("${btn('cancel', mfT('setCancel'))}<strong>" in SRC
      and "${btn('done', mfT('setDone'), 'accent')}" in SRC,
      "the editor bar markup changed")
check('<div class="group charpicked">' not in SRC,
      "the old chip cast picker still renders")

# ---------------------------------------------------------------
# Node journey: the Lead machinery on the real functions
# ---------------------------------------------------------------
def extract_fn(name):
    if ("function %s(" % name) not in SRC:
        return "function %s() { throw new Error('missing'); }" % name
    at = SRC.index("function %s(" % name)
    depth = 0
    i = SRC.index("{", at)
    start = i
    while True:
        ch = SRC[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return SRC[at:i + 1]
        i += 1


NODE_JOURNEY = r"""
let s = { charId: '', charIds: [], leadId: '', elems: ['e1'] };
const fails = [];
const ok = (c, m) => { if (!c) fails.push(m); };
__FUNCS__
pickCharacter('a');
ok(s.charId === 'a' && s.leadId === 'a', 'first pick does not lead');
pickCharacter('b');
ok(s.charId === 'a' && s.leadId === 'a', 'second pick stole the lead');
let body = charFields({});
ok(body.character_id === 'a'
  && JSON.stringify(body.extra_character_ids) === '["b"]',
  'submit body does not name the lead first: ' + JSON.stringify(body));
s.elems = ['e1'];
setLead('b');
ok(s.charId === 'b' && s.leadId === 'b', 'marked lead did not take the role');
ok(s.elems.length === 0, 'lead change kept the old lead elements');
body = charFields({});
ok(body.character_id === 'b'
  && JSON.stringify(body.extra_character_ids) === '["a"]',
  'submit body does not follow the moved lead: ' + JSON.stringify(body));
unpickCharacter('b');
ok(s.charId === 'a' && s.leadId === 'a',
   'removing the lead did not fall back to the next pick');
unpickCharacter('a');
ok(s.charId === '' && s.leadId === '' && !charFields({}).character_id,
   'empty scene still names a character');
pickCharacter('x'); pickCharacter('y'); setLead('y'); setLead('x');
ok(effectiveLead() === 'x', 'lead did not move back');
if (fails.length) {
  console.log('NODE JOURNEY FAIL\n' + fails.join('\n'));
  process.exit(1);
}
console.log('NODE JOURNEY PASS');
"""

_funcs = "\n".join(extract_fn(n) for n in
                   ["effectiveLead", "syncLead", "pickCharacter",
                    "unpickCharacter", "setLead", "charFields"])
_node_src = NODE_JOURNEY.replace("__FUNCS__", _funcs)
with tempfile.NamedTemporaryFile("w", suffix=".mjs", delete=False) as fh:
    fh.write(_node_src)
    _node_path = fh.name
_run = subprocess.run(["node", _node_path], capture_output=True, text=True,
                      timeout=60)
check("NODE JOURNEY PASS" in _run.stdout,
      "node journey failed:\n" + (_run.stdout + _run.stderr).strip()[-2000:])

# ---------------------------------------------------------------
# Chromium journey: the real surface, stubbed user APIs
# ---------------------------------------------------------------
_lib = (ROOT / "scratch" / "check_studio_library_picker.py").read_text()
FIXTURE_CONFIG_JSON = _lib.split("FIXTURE_CONFIG_JSON = r'''", 1)[1] \
    .split("'''", 1)[0]

JOURNEY_DRIVER = r"""
import { createRequire } from 'module';
import { readFileSync, readdirSync } from 'fs';
import { join } from 'path';
const require = createRequire(join(process.argv[3], '/'));
const { chromium } = require('playwright-core');
const DIR = process.argv[2];
const OUT = process.argv[4];
const shell = readFileSync(join(DIR, 'shell.html'), 'utf8');
const config = readFileSync(join(DIR, 'config.json'), 'utf8');
const assets = {};
for (const f of readdirSync(DIR)) {
  if (f.endsWith('.js') || f.endsWith('.css')) {
    assets[f] = readFileSync(join(DIR, f));
  }
}
const PNG = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==',
  'base64');
const ME = {
  email: 'owner@example.com', display_name: 'Owner',
  auth_provider: 'email', verified: true, plan: 'creator',
  paid_customer: true, is_owner: true, adult_confirmed: true,
  access_surface: 'create', surface_label: 'Create', handle: '@owner',
  avatar_url: '', gallery_opt_out: false, past_due: false,
  plan_paid_via: null, np_subscription: false, np_funded_usd: null,
  balance_cents: 99829, plan_renews: true, plan_cancel_at: null,
  plan_ends_at: null, free_creates_left: 0, created_at: 1700000000,
};
function pubchar(o) {
  return Object.assign({
    description: '', voice: '', image_count: 1, hosted_count: 1,
    elements: [], sheet_image_job_id: null, sheet_video_job_id: null,
    train_status: 'none', has_lora: false, training_ready: false,
    created_at: 1700000000,
  }, o);
}
const CHARS = [
  pubchar({ id: 'c_maya', name: 'Maya', image_count: 2,
    description: 'Warm smile, dark wavy hair' }),
  pubchar({ id: 'c_eli', name: 'Eli' }),
  pubchar({ id: 'c_nora', name: 'Nora', image_count: 1,
    description: 'Blonde, freckles' }),
  pubchar({ id: 'c_kai', name: 'Kai', image_count: 0 }),
];
const created = [];
const fail = m => { console.log('PANEL JOURNEY FAIL ' + m); process.exit(1); };
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1500, height: 1000 } });
const errs = [];
page.on('pageerror', e => errs.push(e.message));
await page.route('**/*', async route => {
  const url = new URL(route.request().url());
  const p = url.pathname;
  if (p === '/' || p === '') return route.fulfill({ contentType: 'text/html', body: shell });
  if (p.startsWith('/cinematic/')) {
    const name = p.split('/').pop();
    if (assets[name]) return route.fulfill({ contentType: name.endsWith('.css') ? 'text/css' : 'text/javascript', body: assets[name] });
    return route.fulfill({ status: 404, body: '' });
  }
  if (p === '/api/config') return route.fulfill({ contentType: 'application/json', body: config });
  if (p === '/api/me') return route.fulfill({ contentType: 'application/json', body: JSON.stringify(ME) });
  if (p === '/api/characters' && route.request().method() === 'GET') {
    return route.fulfill({ contentType: 'application/json', body: JSON.stringify({ characters: CHARS }) });
  }
  if (p === '/api/characters' && route.request().method() === 'POST') {
    const body = JSON.parse(route.request().postData() || '{}');
    const c = pubchar({ id: 'c_zoe', name: body.name || '',
      description: body.description || '',
      image_count: (body.images || []).length });
    CHARS.push(c); created.push(body);
    return route.fulfill({ contentType: 'application/json', body: JSON.stringify({ character: c }) });
  }
  if (/^\/api\/characters\/[^/]+\/image\/\d+$/.test(p)) {
    return route.fulfill({ contentType: 'image/png', body: PNG });
  }
  if (p === '/api/jobs') return route.fulfill({ contentType: 'application/json', body: JSON.stringify({ jobs: [], total_videos: 0, total_images: 0 }) });
  if (p === '/api/jobs/quote') return route.fulfill({ contentType: 'application/json', body: JSON.stringify({ total_cents: 100, lines: [['Price', '$1.00']] }) });
  if (p.startsWith('/api/')) return route.fulfill({ contentType: 'application/json', body: '{}' });
  return route.fulfill({ status: 404, body: '' });
});
await page.goto('http://mf.local/', { waitUntil: 'domcontentloaded' });
await page.waitForSelector('.mfx-hero', { timeout: 30000 });
await page.waitForTimeout(3500);
await page.waitForSelector('[data-action="edit:Characters"]', { timeout: 15000 });
await page.locator('[data-action="edit:Characters"]').first().click();
await page.waitForSelector('.charpanel', { timeout: 15000 });
await page.waitForTimeout(600);
const badge = async () => (await page.locator('.charbadge').innerText()).trim();
const sceneCard = id => page.locator(`.chargrid.scene [data-char-card="${id}"]`);
const savedCard = id => page.locator(`.chargrid.saved [data-char-card="${id}"]`);
if ((await badge()) !== '0') fail('badge does not start at 0');
if (await page.locator('.charside [data-field="New character name"]').count() !== 1) {
  fail('the create name field is not in the panel');
}
if (await page.locator('.charside [data-field="New character notes"]').count() !== 1) {
  fail('the appearance and notes field is not in the panel');
}
if (await page.locator('.charcard').count() < 4) fail('saved cards did not render');
// No separator lines: section heads and the panel
// footer compute to zero-width top and bottom borders.
const seps = await page.evaluate(() => {
  const out = [];
  document.querySelectorAll('.charpanel .charhead, .charpanel .charfoot')
    .forEach(el => {
      const cs = getComputedStyle(el);
      out.push([cs.borderTopWidth, cs.borderBottomWidth]);
    });
  return out;
});
if (!seps.length || seps.some(([t, b]) => t !== '0px' || b !== '0px')) {
  fail('the panel draws separator lines: ' + JSON.stringify(seps));
}
await page.locator('#editor').screenshot({ path: OUT + '/panel-desktop-top.png' });
// The form borders and fills compute for real (the
// global button reset used to strip them): the add
// and upload areas wear their dashed border and
// tint, Create wears the lavender gradient with its
// dark label, and the name field border is clearly
// visible, not the faint edge line.
const formStyles = await page.evaluate(() => {
  const grab = sel => {
    const el = document.querySelector(sel);
    if (!el) return null;
    const cs = getComputedStyle(el);
    return { style: cs.borderTopStyle, width: cs.borderTopWidth,
      color: cs.borderTopColor, bg: cs.backgroundColor,
      bgi: cs.backgroundImage, label: cs.color };
  };
  return {
    add: grab('.charpanel .charadd'),
    upload: grab('.charpanel .charupload'),
    create: grab('.charpanel .charcreate'),
    name: grab('.charpanel .charfield'),
  };
});
const alphaOf = rgba => {
  const m = /rgba?\(([^)]+)\)/.exec(rgba || '');
  if (!m) return 1;
  const parts = m[1].split(',').map(x => parseFloat(x));
  return parts.length === 4 ? parts[3] : 1;
};
for (const key of ['add', 'upload']) {
  const st = formStyles[key];
  if (!st || st.style !== 'dashed' || parseFloat(st.width) < 1
      || alphaOf(st.bg) <= 0) {
    fail('the ' + key + ' area lost its dashed border: '
      + JSON.stringify(st));
  }
}
if (!formStyles.create
    || !/linear-gradient/.test(formStyles.create.bgi)
    || formStyles.create.label !== 'rgb(22, 14, 43)') {
  fail('the Create button lost its lavender fill: '
    + JSON.stringify(formStyles.create));
}
if (!formStyles.name || alphaOf(formStyles.name.color) < 0.25) {
  fail('the name field border is too faint: '
    + JSON.stringify(formStyles.name));
}
await page.evaluate(() => {
  const b = document.querySelector('.charpanel .charcreate');
  if (b) b.scrollIntoView({ block: 'end' });
});
await page.waitForTimeout(400);
await page.locator('#editor').screenshot({ path: OUT + '/panel-desktop-form.png' });
// Clean scrolling: scrolled down, the first section
// head sticks fully visible at the top of the values
// scroller instead of sliding half cut under its edge.
await page.evaluate(() => {
  document.querySelector('#values').scrollTop = 120;
});
await page.waitForTimeout(350);
const stick = await page.evaluate(() => {
  const v = document.querySelector('#values');
  const h = document.querySelector('.charpanel .charhead');
  const vr = v.getBoundingClientRect();
  const hr = h.getBoundingClientRect();
  return { pos: getComputedStyle(h).position,
    gap: Math.round(hr.top - vr.top),
    headH: h.offsetHeight, visH: Math.round(hr.height) };
});
if (stick.pos !== 'sticky') fail('the section head is not sticky');
if (stick.gap < -1 || stick.gap > 3 || stick.visH !== stick.headH) {
  fail('the section head is cut at the top while scrolling: '
    + JSON.stringify(stick));
}
await page.locator('#editor').screenshot({ path: OUT + '/panel-desktop-scroll.png' });
await page.evaluate(() => {
  document.querySelector('#values').scrollTop = 0;
});
await page.waitForTimeout(300);
// Add Maya: she leads as the first pick.
await savedCard('c_maya').locator('.charplus').click();
await page.waitForTimeout(500);
if ((await badge()) !== '1') fail('badge did not count the first pick');
if (await sceneCard('c_maya').locator('span.leadtag').count() !== 1) {
  fail('the first pick does not wear the Lead tag');
}
if (await sceneCard('c_maya').locator('.chardesc').count() !== 1) {
  fail('the lead card does not show its stored notes');
}
// Add Eli, then move the Lead to him.
await savedCard('c_eli').locator('.charplus').click();
await page.waitForTimeout(500);
if ((await badge()) !== '2') fail('badge did not count the second pick');
await sceneCard('c_eli').locator('button.leadtag.make').click();
await page.waitForTimeout(500);
if (await sceneCard('c_eli').locator('span.leadtag').count() !== 1) {
  fail('the Lead did not move to Eli');
}
if (await sceneCard('c_maya').locator('button.leadtag.make').count() !== 1) {
  fail('Maya kept the Lead tag after the move');
}
// The Lead's submit wiring (the lead lands in
// character_id, the rest in extra_character_ids) is
// proven by the node journey over the real functions;
// the bundle scope is not reachable from evaluate.
await page.evaluate(() => {
  document.querySelector('#values').scrollTop = 0;
});
await page.waitForTimeout(400);
await page.locator('#editor').screenshot({ path: OUT + '/panel-desktop-scene.png' });
await page.evaluate(() => {
  const h = [...document.querySelectorAll('.charpanel .charhead')]
    .find(el => /Saved/.test(el.textContent));
  if (h) h.scrollIntoView();
});
await page.waitForTimeout(400);
await page.locator('#editor').screenshot({ path: OUT + '/panel-desktop-saved.png' });
// Search filters the saved grid in place.
await page.locator('[data-char-search-toggle]').click();
await page.waitForTimeout(400);
await page.locator('[data-char-search]').fill('nor');
await page.waitForTimeout(300);
const vis = await page.evaluate(() =>
  [...document.querySelectorAll('.chargrid.saved [data-char-name]')]
    .filter(c => !c.hidden).map(c => c.dataset.charName));
if (vis.join(',') !== 'nora') fail('search did not filter to Nora: ' + vis);
await page.locator('[data-char-search]').fill('');
await page.waitForTimeout(300);
// Create a character: the notes land as its description.
await page.locator('.charside [data-field="New character name"]').fill('Zoe');
await page.locator('.charside [data-field="New character notes"]').fill('Red hair, green coat');
await page.locator('.charside [data-action="character"]').click();
await page.waitForTimeout(1200);
if (!created.length || created[0].name !== 'Zoe'
    || created[0].description !== 'Red hair, green coat') {
  fail('the create did not post name and notes: ' + JSON.stringify(created));
}
if ((await badge()) !== '3') fail('the created character did not join the scene');
if (await sceneCard('c_zoe').count() !== 1) fail('Zoe has no scene card');
// Remove Zoe with the x on her card.
await sceneCard('c_zoe').locator('.charx').click();
await page.waitForTimeout(500);
if ((await badge()) !== '2') fail('the x did not remove Zoe from the scene');
// The panel footer: count, Use and Cancel all work.
const useText = await page.locator('.charfoot [data-action="done"]').innerText();
if (!/Use 2 characters/.test(useText)) fail('the Use button does not count: ' + useText);
await page.evaluate(() => {
  document.querySelector('#values').scrollTop =
    document.querySelector('#values').scrollHeight;
});
await page.waitForTimeout(400);
await page.locator('#editor').screenshot({ path: OUT + '/panel-desktop-full.png' });
await page.locator('.charfoot [data-action="cancel"]').click();
await page.waitForTimeout(500);
if (await page.locator('#editor').isVisible()) fail('Cancel did not close the panel');
// The on-open load, replayed with a deliberately
// slowed character list (the production disease: the
// panel rendered from the empty cache and kept the
// false empty claim until a click rebuilt it). The
// panel opens mid-load, shows the loading line, and
// the saved characters simply appear. No click after
// the open.
const slow = await browser.newPage({ viewport: { width: 1500, height: 1000 } });
slow.on('pageerror', e => errs.push('slow: ' + e.message));
await slow.route('**/*', async route => {
  const url = new URL(route.request().url());
  const p = url.pathname;
  if (p === '/' || p === '') return route.fulfill({ contentType: 'text/html', body: shell });
  if (p.startsWith('/cinematic/')) {
    const name = p.split('/').pop();
    if (assets[name]) return route.fulfill({ contentType: name.endsWith('.css') ? 'text/css' : 'text/javascript', body: assets[name] });
    return route.fulfill({ status: 404, body: '' });
  }
  if (p === '/api/config') return route.fulfill({ contentType: 'application/json', body: config });
  if (p === '/api/me') return route.fulfill({ contentType: 'application/json', body: JSON.stringify(ME) });
  if (p === '/api/characters' && route.request().method() === 'GET') {
    await new Promise(r => setTimeout(r, 5000));
    return route.fulfill({ contentType: 'application/json', body: JSON.stringify({ characters: CHARS }) });
  }
  if (/^\/api\/characters\/[^/]+\/image\/\d+$/.test(p)) return route.fulfill({ contentType: 'image/png', body: PNG });
  if (p === '/api/jobs') return route.fulfill({ contentType: 'application/json', body: JSON.stringify({ jobs: [], total_videos: 0, total_images: 0 }) });
  if (p.startsWith('/api/')) return route.fulfill({ contentType: 'application/json', body: '{}' });
  return route.fulfill({ status: 404, body: '' });
});
await slow.goto('http://mf.local/', { waitUntil: 'domcontentloaded' });
await slow.waitForSelector('.mfx-hero', { timeout: 30000 });
await slow.waitForTimeout(1000);
await slow.waitForSelector('[data-action="edit:Characters"]', { timeout: 15000 });
await slow.locator('[data-action="edit:Characters"]').first().click();
await slow.waitForSelector('.charpanel', { timeout: 15000 });
await slow.waitForTimeout(300);
const earlyText = await slow.locator('.charpanel').innerText();
if (/No saved characters yet/.test(earlyText)) {
  fail('the panel claims no saved characters while the list is still loading');
}
if (!/Loading your saved characters/.test(earlyText)) {
  fail('the panel shows no loading line while the list loads');
}
await slow.locator('#editor').screenshot({ path: OUT + '/panel-desktop-loading.png' });
await slow.waitForSelector('.chargrid.saved [data-char-card="c_maya"]', { timeout: 20000 });
const lateText = await slow.locator('.charpanel').innerText();
if (/No saved characters yet/.test(lateText)) {
  fail('the panel still claims no saved characters after the list landed');
}
await slow.locator('#editor').screenshot({ path: OUT + '/panel-desktop-loaded.png' });
// An account with truly no characters still gets the
// empty claim, and only once the load has landed.
const none = await browser.newPage({ viewport: { width: 1500, height: 1000 } });
none.on('pageerror', e => errs.push('none: ' + e.message));
await none.route('**/*', async route => {
  const url = new URL(route.request().url());
  const p = url.pathname;
  if (p === '/' || p === '') return route.fulfill({ contentType: 'text/html', body: shell });
  if (p.startsWith('/cinematic/')) {
    const name = p.split('/').pop();
    if (assets[name]) return route.fulfill({ contentType: name.endsWith('.css') ? 'text/css' : 'text/javascript', body: assets[name] });
    return route.fulfill({ status: 404, body: '' });
  }
  if (p === '/api/config') return route.fulfill({ contentType: 'application/json', body: config });
  if (p === '/api/me') return route.fulfill({ contentType: 'application/json', body: JSON.stringify(ME) });
  if (p === '/api/characters') return route.fulfill({ contentType: 'application/json', body: JSON.stringify({ characters: [] }) });
  if (p === '/api/jobs') return route.fulfill({ contentType: 'application/json', body: JSON.stringify({ jobs: [], total_videos: 0, total_images: 0 }) });
  if (p.startsWith('/api/')) return route.fulfill({ contentType: 'application/json', body: '{}' });
  return route.fulfill({ status: 404, body: '' });
});
await none.goto('http://mf.local/', { waitUntil: 'domcontentloaded' });
await none.waitForSelector('.mfx-hero', { timeout: 30000 });
await none.waitForTimeout(1500);
await none.waitForSelector('[data-action="edit:Characters"]', { timeout: 15000 });
await none.locator('[data-action="edit:Characters"]').first().click();
await none.waitForSelector('.charpanel', { timeout: 15000 });
await none.waitForTimeout(1200);
const noneText = await none.locator('.charpanel').innerText();
if (!/No saved characters yet/.test(noneText)) {
  fail('an account with no characters does not get the empty claim');
}
if (/Loading your saved characters/.test(noneText)) {
  fail('the loading line stays up after an empty list landed');
}
// Smooth scrolling (the live retest's overshoot and
// snap-back): a fresh page whose character photos
// land slowly, scrolled by wheel in steps under a
// per-frame recorder. The scroll must be monotonic,
// settle where it was left, and never move while
// the photos land; the scroller must compute to
// top-anchored with anchoring off; and every create
// form field must sit fully inside the visible box
// at a real scroll position.
const glide = await browser.newPage({ viewport: { width: 1500, height: 1000 } });
glide.on('pageerror', e => errs.push('glide: ' + e.message));
await glide.route('**/*', async route => {
  const url = new URL(route.request().url());
  const p = url.pathname;
  if (p === '/' || p === '') return route.fulfill({ contentType: 'text/html', body: shell });
  if (p.startsWith('/cinematic/')) {
    const name = p.split('/').pop();
    if (assets[name]) return route.fulfill({ contentType: name.endsWith('.css') ? 'text/css' : 'text/javascript', body: assets[name] });
    return route.fulfill({ status: 404, body: '' });
  }
  if (p === '/api/config') return route.fulfill({ contentType: 'application/json', body: config });
  if (p === '/api/me') return route.fulfill({ contentType: 'application/json', body: JSON.stringify(ME) });
  if (p === '/api/characters') return route.fulfill({ contentType: 'application/json', body: JSON.stringify({ characters: CHARS }) });
  if (/^\/api\/characters\/[^/]+\/image\/\d+$/.test(p)) {
    await new Promise(r => setTimeout(r, 1500));
    return route.fulfill({ contentType: 'image/png', body: PNG });
  }
  if (p === '/api/jobs') return route.fulfill({ contentType: 'application/json', body: JSON.stringify({ jobs: [], total_videos: 0, total_images: 0 }) });
  if (p.startsWith('/api/')) return route.fulfill({ contentType: 'application/json', body: '{}' });
  return route.fulfill({ status: 404, body: '' });
});
await glide.goto('http://mf.local/', { waitUntil: 'domcontentloaded' });
await glide.waitForSelector('.mfx-hero', { timeout: 30000 });
await glide.waitForTimeout(3500);
await glide.waitForSelector('[data-action="edit:Characters"]', { timeout: 15000 });
await glide.locator('[data-action="edit:Characters"]').first().click();
await glide.waitForSelector('.charpanel', { timeout: 15000 });
await glide.waitForTimeout(300);
const glideStyles = await glide.evaluate(() => {
  const cs = getComputedStyle(document.querySelector('#values'));
  return { align: cs.alignContent, anchor: cs.overflowAnchor };
});
if (glideStyles.align !== 'start' || glideStyles.anchor !== 'none') {
  fail('the panel scroller does not compute to top-anchored '
    + 'with anchoring off: ' + JSON.stringify(glideStyles));
}
// The recorder: every animation frame, the scroll
// position and the content height, changes only.
await glide.evaluate(() => {
  window.__traj = [];
  const v = document.querySelector('#values');
  const loop = () => {
    const s = window.__traj;
    const cur = [Math.round(v.scrollTop), v.scrollHeight];
    const last = s[s.length - 1];
    if (!last || last[0] !== cur[0] || last[1] !== cur[1]) s.push(cur);
    if (s.length < 4000) requestAnimationFrame(loop);
  };
  requestAnimationFrame(loop);
});
const glideGeo = () => glide.evaluate(() => {
  const v = document.querySelector('#values');
  const card = document.querySelector('.chargrid.saved .charcard');
  const panel = document.querySelector('.charpanel');
  return { st: Math.round(v.scrollTop), sh: v.scrollHeight,
    ch: v.clientHeight,
    cardOff: card && panel
      ? Math.round(card.getBoundingClientRect().top
        - panel.getBoundingClientRect().top) : -1 };
});
const g0 = await glideGeo();
await glide.locator('#editor').screenshot({ path: OUT + '/panel-scroll-top.png' });
// Scroll partway down while the photos are still
// landing, then hold still: the landing must not
// move the scroll or grow the content.
const gbox = await glide.locator('#values').boundingBox();
await glide.mouse.move(gbox.x + gbox.width / 2, gbox.y + gbox.height / 2);
await glide.mouse.wheel(0, 120);
await glide.waitForTimeout(350);
await glide.mouse.wheel(0, 120);
await glide.waitForTimeout(350);
const gMid = await glideGeo();
if (gMid.st <= 0) fail('the wheel steps did not scroll the panel');
await glide.waitForFunction(() =>
  [...document.querySelectorAll('.charpanel img')]
    .every(i => i.complete && i.naturalWidth > 0), null,
  { timeout: 20000 });
await glide.waitForTimeout(900);
const gLanded = await glideGeo();
if (Math.abs(gLanded.st - gMid.st) > 1) {
  fail('the scroll moved while the photos landed: '
    + gMid.st + ' -> ' + gLanded.st);
}
if (gLanded.sh !== g0.sh || gLanded.cardOff !== g0.cardOff) {
  fail('the content shifted as the photos landed: '
    + JSON.stringify({ g0, gLanded }));
}
// Keep wheeling in steps to the bottom.
let midShot = false;
for (let n = 0; n < 8; n++) {
  await glide.mouse.wheel(0, 120);
  await glide.waitForTimeout(350);
  const g = await glideGeo();
  if (!midShot && g.st >= (g.sh - g.ch) / 2) {
    await glide.locator('#editor').screenshot({ path: OUT + '/panel-scroll-mid.png' });
    midShot = true;
  }
  if (g.st >= g.sh - g.ch) break;
}
if (!midShot) fail('the stepped scroll never crossed the middle');
await glide.waitForTimeout(700);
const gEnd = await glideGeo();
if (gEnd.st < gEnd.sh - gEnd.ch - 1) {
  fail('the stepped scroll never reached the bottom: '
    + JSON.stringify(gEnd));
}
await glide.locator('#editor').screenshot({ path: OUT + '/panel-scroll-bottom.png' });
// The recorded trajectory: never backwards, and the
// content height never changed under the scroll.
const traj = await glide.evaluate(() => window.__traj);
for (let i = 1; i < traj.length; i++) {
  if (traj[i][0] < traj[i - 1][0] - 1) {
    fail('the scroll snapped back mid-glide at step ' + i + ': '
      + JSON.stringify(traj.slice(Math.max(0, i - 3), i + 2)));
    break;
  }
  if (traj[i][1] !== traj[0][1]) {
    fail('the content height changed mid-glide at step ' + i + ': '
      + JSON.stringify(traj.slice(Math.max(0, i - 3), i + 2)));
    break;
  }
}
// Every create form field fully visible at a real
// scroll position: park each one inside the visible
// box and measure it there.
for (const [label, sel] of [
  ['upload area', '.charside .charupload'],
  ['name field', '.charside [data-field="New character name"]'],
  ['notes field', '.charside [data-field="New character notes"]'],
  ['create button', '.charside .charcreate'],
]) {
  const vis = await glide.evaluate(s => {
    const v = document.querySelector('#values');
    const el = document.querySelector(s);
    if (!el) return null;
    const vr = v.getBoundingClientRect();
    const er = el.getBoundingClientRect();
    const elTopInPanel = er.top - vr.top + v.scrollTop;
    const head = document.querySelector('.charpanel .charhead');
    const hh = head ? head.offsetHeight : 0;
    v.scrollTop = Math.max(0, Math.min(
      elTopInPanel - hh, v.scrollHeight - v.clientHeight));
    return true;
  }, sel);
  if (!vis) fail('the ' + label + ' is missing from the form');
  await glide.waitForTimeout(250);
  const inside = await glide.evaluate(s => {
    const v = document.querySelector('#values');
    const el = document.querySelector(s);
    const vr = v.getBoundingClientRect();
    const er = el.getBoundingClientRect();
    return { top: Math.round(er.top - vr.top),
      bottom: Math.round(er.bottom - vr.top), ch: v.clientHeight };
  }, sel);
  if (inside.top < -1 || inside.bottom > inside.ch + 1) {
    fail('the ' + label + ' is never fully visible: '
      + JSON.stringify(inside));
  }
}
// Phone width: the columns stack.
const mob = await browser.newPage({ viewport: { width: 390, height: 844 } });
mob.on('pageerror', e => errs.push('mobile: ' + e.message));
await mob.route('**/*', async route => {
  const url = new URL(route.request().url());
  const p = url.pathname;
  if (p === '/' || p === '') return route.fulfill({ contentType: 'text/html', body: shell });
  if (p.startsWith('/cinematic/')) {
    const name = p.split('/').pop();
    if (assets[name]) return route.fulfill({ contentType: name.endsWith('.css') ? 'text/css' : 'text/javascript', body: assets[name] });
    return route.fulfill({ status: 404, body: '' });
  }
  if (p === '/api/config') return route.fulfill({ contentType: 'application/json', body: config });
  if (p === '/api/me') return route.fulfill({ contentType: 'application/json', body: JSON.stringify(ME) });
  if (p === '/api/characters') return route.fulfill({ contentType: 'application/json', body: JSON.stringify({ characters: CHARS }) });
  if (/^\/api\/characters\/[^/]+\/image\/\d+$/.test(p)) return route.fulfill({ contentType: 'image/png', body: PNG });
  if (p === '/api/jobs') return route.fulfill({ contentType: 'application/json', body: JSON.stringify({ jobs: [], total_videos: 0, total_images: 0 }) });
  if (p.startsWith('/api/')) return route.fulfill({ contentType: 'application/json', body: '{}' });
  return route.fulfill({ status: 404, body: '' });
});
await mob.goto('http://mf.local/', { waitUntil: 'domcontentloaded' });
await mob.waitForSelector('.mfx-hero', { timeout: 30000 });
await mob.waitForTimeout(3500);
await mob.waitForSelector('[data-action="edit:Characters"]', { timeout: 15000 });
await mob.locator('[data-action="edit:Characters"]').first().click();
await mob.waitForSelector('.charpanel', { timeout: 15000 });
await mob.waitForTimeout(600);
await mob.locator('#editor').screenshot({ path: OUT + '/panel-phone.png' });
if (errs.length) fail('page errors: ' + errs.join(' | '));
console.log('PANEL JOURNEY PASS');
await browser.close();
"""


def _journey():
    node = shutil.which("node")
    if not node:
        return "node is not available for the Chromium journey"
    try:
        sys.path.insert(0, str(ROOT / "platform"))
        import app as _mf_app
    except Exception as e:  # noqa: BLE001
        return "could not import platform/app.py: %s" % e
    work = Path(tempfile.mkdtemp(prefix="mf-charpanel-"))
    (work / "shell.html").write_text(
        _mf_app._split_studio_shell(_mf_app.APP_HTML, _mf_app.APP_ETAG))
    for name, (body, _mt) in _mf_app._STUDIO_ASSETS.items():
        (work / name).write_bytes(body)
    (work / "config.json").write_text(FIXTURE_CONFIG_JSON)
    out = Path.home() / "workspace" / "moonfactory-characters-panel-proof"
    out.mkdir(parents=True, exist_ok=True)
    driver = work / "journey.mjs"
    driver.write_text(JOURNEY_DRIVER)
    try:
        run = subprocess.run(
            [node, str(driver), str(work), str(ROOT / "webtests"),
             str(out)],
            capture_output=True, text=True, timeout=300)
    except subprocess.TimeoutExpired:
        return "the Chromium journey timed out"
    out_text = run.stdout + run.stderr
    if "PANEL JOURNEY PASS" not in out_text:
        return "Chromium journey failed:\n" + out_text.strip()[-3000:]
    return ""


_err = _journey()
check(not _err, _err or "panel journey")

if failures:
    print("FAILURES:", len(failures))
    for f in failures:
        print(" -", f)
    sys.exit(1)
print("ALL CHECKS PASSED")
