"""Local checks for the shared masthead and the header
fixes (Jack, 2026-12-22).

Rules pinned here:
- Every page carries the SAME header, from the one
  _HEADER_HTML. The right side reads, in order: the
  language switcher, the account icon, Pricing, and Get
  started (Jack's reorder, 2026-12-22, which supersedes
  the earlier pass that put the account icon last and
  the badge on Pricing). Signed out the account icon is
  the sign in button; signed in it is the avatar. The
  balance pill sits between the language button and the
  profile icon, its icon a plain "$" text glyph (Jack,
  2026-12-22, superseding the coin artwork and the
  pill's first pass position at the nav's far end), for
  every signed in user. No page keeps a private header
  copy.
- The account icon, signed out and signed in alike,
  wears the language button's own treatment: a 38px
  rounded square (border-radius 12px, no border) on the
  dark translucent fill rgba(255,255,255,.03) — never
  the purple filled circle it shipped with. Pricing
  wears that same treatment too (Jack, 2026-12-22,
  superseding the plain text pass): the translucent
  fill, the 12px radius, no border, the same hover —
  sized for its word, which stays the word Pricing
  only, no icon and no badge. The 5 FREE CLIPS badge
  rides on Get started (which is
  position:relative to anchor it and stays a rectangle,
  border-radius 12px, not a pill), and the button's
  label lives in its own span so the language swap
  cannot wipe the badge.
- Pages outside the studio shell load the one
  _HEADER_JS, which mirrors the shell's two states from
  /api/me and sends its sign in buttons to the studio
  panel at /?signin=1. The studio never loads it.
- The sign in panel carries an always visible Back
  button (auth-back-top): in place it closes the panel;
  after a /?signin=1 arrival it returns to the referring
  page, falling back to the homepage.
- The composer Generate button wears a cloud: one
  inline SVG cloud (five lobes over a flat rounded
  base, gradient filled) as its background, stretched
  to the button box; its label and states are its own.
  The cloud is pinned on BOTH buttons that carry the
  Generate label: the legacy #create and the mfx
  composer's .primary.generate (the one users press;
  the first cloud pass missed it and the live button
  stayed a pill). The mfx cloud is Jack's own uploaded
  silhouette (2026-12-22, third pass): puffy lobes all
  around with a rounded bottom, traced to one path,
  filled with the same lavender gradient, in a box
  that keeps the silhouette's aspect.
- Composer drafts restore by lane pid, not by catalog
  index alone, and restored values are checked against
  the lane they land on (see the draft pins below), so
  a returning visitor's composer matches the fresh
  default unless their own saved choices say otherwise.
- The sign in panel is a centered card over a dimmed
  backdrop (the Higgsfield pattern, Jack, 2026-12-22):
  the whole dialog inside one .auth-card of 480px at
  most, never a full page sprawl on the page background.
- The card's centering is safe at any window height:
  the backdrop is a flex column whose spacer pair
  (#auth::before / #auth::after) splits the height the
  card does not need and shrinks to nothing when the
  card is taller than the window, so the card then
  starts under the top padding and the backdrop
  scrolls the rest into reach. The first pass centered
  the card with margin:auto, which pushed its top
  above the visible area on shorter windows and cut
  off the Back row and the mark (Jack, 2026-12-22).
- The FAQ sections are centered, contained columns:
  the studio section keeps its 760px measure with a
  centered heading (a stray brace in the starchart
  media rule once made the browser drop the .faq rule
  itself and the section rendered full width; the
  brace balance is pinned), and the shared _faq_html
  block wears the same treatment on the info pages.

No Modal calls, no network: pages are the built module
constants, and the two scripts run in node against fake
DOM seams (the pattern check_library_recent uses).

Run:  modal-venv python scratch/check_header_consistency.py
"""
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))

import app  # noqa: E402

SRC = (ROOT / "platform" / "app.py").read_text()
failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)
    return cond


# ---------------------------------------------------------------
# One header on every page.
# ---------------------------------------------------------------
PAGES = {
    "studio": app.APP_HTML,
    "terms": app.TERMS_HTML,
    "privacy": app.PRIVACY_HTML,
    "acceptable use": app.AUP_HTML,
    "support": app.SUPPORT_HTML,
    "help": app.HELP_INDEX_HTML,
    "cookie notice": app.COOKIE_NOTICE_HTML,
    "affiliate terms": app.AFFILIATE_TERMS_HTML,
    "security": app.SECURITY_HTML,
    "cookie settings": app.COOKIE_SETTINGS_HTML,
    "api docs": app.API_DOCS_HTML,
    "gallery": app.GALLERY_HTML,
    "library": app.LIBRARY_HTML,
    "pricing": app._pricing_page(),
}
IDS = ['id="lang-btn"', 'id="nav-pricing"', 'id="nav-get-started"',
       'id="nav-signin"', 'id="mast-balance"', 'id="profile"',
       'id="mast-create"']
for name, html in PAGES.items():
    check(html.count("<header>") == 1,
          f"{name} does not carry exactly one header")
    check(app._HEADER_HTML in html,
          f"{name} does not carry the shared masthead verbatim")
    for marker in IDS:
        check(marker in html, f"{name} is missing {marker}")
    if name != "studio":
        check("shared header's wiring outside the studio shell" in html,
              f"{name} does not load the shared header script")
check("shared header's wiring outside the studio shell"
      not in app.APP_HTML,
      "the studio loads the shared header script on top of its own")
check(app._INFO_HEADER is app._HEADER_HTML,
      "the info pages keep a private header copy")

# ---------------------------------------------------------------
# The four style fixes, in the shared sheet every page uses.
# ---------------------------------------------------------------
def css_rule(selector):
    at = SRC.find(selector + "{")
    if at < 0:
        return ""
    return SRC[at:SRC.find("}", at)]


check("background:var(--accent)" not in css_rule(".profile-icon-btn")
      and "background:rgba(255,255,255,.03)"
      in css_rule(".profile-icon-btn")
      and "border-radius:12px" in css_rule(".profile-icon-btn")
      and "border:0" in css_rule(".profile-icon-btn"),
      "the signed out account icon does not match the language button")
check("background:rgba(255,255,255,.03)" in css_rule(".lang-btn")
      and "border-radius:12px" in css_rule(".lang-btn")
      and "border:0" in css_rule(".lang-btn"),
      "the language button lost the treatment the account icon matches")
check("background:var(--accent)" not in css_rule(".avatar")
      and "background:rgba(255,255,255,.03)" in css_rule(".avatar")
      and "border-radius:12px" in css_rule(".avatar")
      and "width:38px" in css_rule(".avatar"),
      "the signed in account icon does not match the language button")
check("border-radius:12px" in css_rule(".get-started-btn"),
      "Get started is not a rectangle")
check("position:relative" in css_rule(".get-started-btn"),
      "Get started does not anchor the free clips badge")
check("border:0" in css_rule(".lang-btn"),
      "the language button still carries a border")
_pricing_rule = css_rule("#nav-pricing")
check("background:rgba(255,255,255,.03)" in _pricing_rule
      and "border-radius:12px" in _pricing_rule
      and "border:0" in _pricing_rule
      and "height:38px" in _pricing_rule
      and "background:transparent" not in _pricing_rule,
      "Pricing does not wear the language and account button fill")
check("background:rgba(255,255,255,.06)"
      in css_rule("#nav-pricing:hover"),
      "Pricing hover does not match the language and account buttons")

# ---------------------------------------------------------------
# The reorder itself (Jack, 2026-12-22): language, then
# the account icon (the sign in button and the signed in
# profile, side by side in the markup), then Pricing,
# then Get started — and the badge inside Get started,
# never inside Pricing. The balance pill rides between
# the language button and the profile icon (Jack,
# 2026-12-22: "move it to the left of the profile icon.
# and to the right of the languages button"), wearing a
# plain "$" text glyph instead of the coin artwork, for
# every signed in user (the shared header, never an
# owner only variant).
# ---------------------------------------------------------------
_h = app._HEADER_HTML
_order = [_h.find('id="lang-btn"'), _h.find('id="mast-balance"'),
          _h.find('id="nav-signin"'), _h.find('id="profile"'),
          _h.find('id="nav-pricing"'), _h.find('id="nav-get-started"')]
check(all(x >= 0 for x in _order) and _order == sorted(_order),
      "the header order is not language, balance, account, "
      "Pricing, Get started")
_bal_at = _h.find('id="mast-balance"')
_bal = _h[_bal_at:_h.find('</button>', _bal_at)]
check('class="mf-balance-sym" aria-hidden="true">$</span>' in _bal
      and '<svg' not in _bal,
      "the balance pill does not carry the plain $ glyph "
      "or still carries icon artwork")
check("color:var(--tint)" in css_rule(".mf-balance-sym")
      and "flex:none" in css_rule(".mf-balance-sym"),
      "the balance $ glyph lost the icon's tint treatment")
_gs_at = _h.find('id="nav-get-started"')
_gs = _h[_gs_at:_h.find('</button>', _gs_at)]
check('id="nav-pricing-badge"' in _gs and '5 FREE CLIPS' in _gs
      and 'id="nav-get-started-text"' in _gs,
      "the free clips badge does not ride on Get started")
_pr_at = _h.find('id="nav-pricing"')
_pr = _h[_pr_at:_h.find('</a>', _pr_at)]
check('price-badge' not in _pr,
      "the free clips badge still rides on Pricing")
check("set('nav-get-started-text', 'getStarted');" in SRC
      and "set('nav-get-started', 'getStarted');" not in SRC,
      "the language swap would wipe the badge off Get started")

# ---------------------------------------------------------------
# The Generate cloud. The mechanism is pinned, not just a
# radius: one inline SVG cloud (five lobe circles over a
# rounded base rect, gradient filled) painted as the
# button background and stretched to the button box. The
# first version (pill + ::before/::after bumps with
# background:inherit) rendered as a plain pill in the real
# browser, so its return is a failure here.
# ---------------------------------------------------------------
_gen_rule = css_rule("#create.mf-generate,#create.btn.gen")
check("data:image/svg+xml" in _gen_rule
      and "viewBox%3D%270%200%20260%20118%27" in _gen_rule
      and _gen_rule.count("%3Ccircle") == 5
      and "%3Crect" in _gen_rule,
      "the Generate button does not carry the SVG cloud")
check("center/100% 100% no-repeat" in _gen_rule,
      "the Generate cloud is not stretched to the button box")
check("border-radius:0" in _gen_rule and "min-height:62px" in _gen_rule,
      "the Generate cloud lost its box (radius or height)")
check("drop-shadow" in _gen_rule,
      "the Generate glow does not follow the cloud outline")
check("#create.mf-generate::before" not in SRC
      and "#create.mf-generate,#create.btn.gen{border-radius:999px"
      not in SRC,
      "the pill-and-bumps cloud is back")

# ---------------------------------------------------------------
# The cloud on the button users actually press. The mfx
# composer builds its Generate button in toolbar() with
# classes "primary generate"; the first cloud landed on
# the legacy #create button instead and the live button
# stayed a pill through two "verified" reports that only
# grepped the CSS asset. Third pass (Jack, 2026-12-22):
# the shape is Jack's own uploaded silhouette, traced
# from his image to a single path (puffy lobes all
# around, a rounded lobe dipping at the bottom, no flat
# base), filled with the same lavender gradient as the
# earlier clouds. The button box keeps the silhouette's
# aspect (aspect-ratio 264/177), so the shape is never
# stretched into a smear; the SVG carries explicit
# width/height so the narrow full width row can size it
# by height (contain) and keep the outline. The toolbar
# row and the card's last grid row grow with the button.
# Fourth pass (Jack, 2026-12-22): the third pass box
# (188x126, min-height 106px, padding 24px 30px 8px)
# dwarfed the label, with a large empty gap between the
# cloud border and the text. The box is tightened to hug
# the content (min-width 148px, min-height 92px, balanced
# padding 10px 20px, about 148x99 rendered) so the
# sparkle and label sit centered in the cloud's visual
# body, and the phone row drops to 84px tall.
# ---------------------------------------------------------------
_mfx_gen_rule = css_rule(".mfx-hero .primary.generate")
check("data:image/svg+xml" in _mfx_gen_rule
      and "viewBox%3D%270%200%20264%20177%27" in _mfx_gen_rule
      and "width%3D%27264%27" in _mfx_gen_rule
      and "height%3D%27177%27" in _mfx_gen_rule
      and _mfx_gen_rule.count("%3Cpath") == 1
      and "%23d6c6ff" in _mfx_gen_rule
      and "%23b89dff" in _mfx_gen_rule,
      "the mfx Generate button does not carry Jack's traced cloud")
check("center/100% 100% no-repeat" in _mfx_gen_rule,
      "the mfx Generate cloud is not stretched to the button box")
check("border-radius:0" in _mfx_gen_rule
      and "aspect-ratio:264/177" in _mfx_gen_rule
      and "min-height:92px" in _mfx_gen_rule
      and "padding:10px 20px" in _mfx_gen_rule
      and "drop-shadow" in _mfx_gen_rule,
      "the mfx Generate cloud lost its box (radius, aspect, height or glow)")
check(".mfx-hero .generate { margin-left: auto; min-width: 148px; }" in SRC
      and "min-width: 188px" not in css_rule(".mfx-hero .generate"),
      "the mfx Generate cloud is not tightened to hug its label")
check("drop-shadow" in css_rule(".mfx-hero .primary.generate:hover"),
      "the mfx Generate hover glow does not follow the cloud outline")
check(".mfx-hero .primary.generate { padding: 0 17px; }" not in SRC
      and "padding: 9px 17px 1px" not in SRC
      and ".mfx-hero .primary.generate { padding: 22px 17px 7px; }" not in SRC
      and ".mfx-hero .primary.generate { padding: 9px 15px; }" in SRC,
      "the narrow viewport padding strips the mfx cloud's label room")
check("body:not(.mf-guest) .mfx-hero #toolbar .primary.generate { grid-column: 3;" in SRC
      and "width: 128px; height: 84px; min-height: 84px;" in SRC
      and "min-width: 0;" in SRC,
      "the signed in phone cloud is not in the toolbar row's right column, "
      "or its rule lost the guest exclusion that keeps its grid placement "
      "off the guest cloud (Jack, 2026-12-23: centered to the right of "
      "the model bar)")
check("function phoneSwap()" in SRC
      and "phoneSwap();" in SRC
      and "case 'phonemore': phoneMoreSheet(); break;" in SRC
      and "'source:Start', 'source:End', 'item:start', 'item:end'" in SRC,
      "the signed in phone swap is not wired (Jack, 2026-12-23: the "
      "settings bar takes Start and End's spot in the chips row and "
      "Start and End move under More)")
check(".mfx-hero #mainCard { grid-template-rows: 40px 73px 42px auto; }" in SRC
      and "padding-top: 12px; height: auto; min-height: 60px; align-self: end; margin-top: 10px;" in SRC,
      "the toolbar row cannot grow for the taller cloud button")

# ---------------------------------------------------------------
# Draft restore parity (Jack, 2026-12-22): the signed
# out and signed in composers share one set of defaults;
# a returning visitor differs only through their own
# saved draft. Drafts therefore record the lane pid
# (catalog indices move when waves add lanes, and the
# restore used to trust the bare index, landing a draft
# on the wrong model), and every restored choice is
# checked against the lane it lands on: a value the
# lane does not offer is dropped to the lane default.
# ---------------------------------------------------------------
check("pid: (lists[i] && lists[i][st.id]) ? lists[i][st.id].pid : null" in SRC,
      "saveDraft does not record the lane pid")
check("function sanitizeRestoredState(st, lane)" in SRC
      and "sanitizeRestoredState(states[i], list[states[i].id])" in SRC,
      "restoreDraft does not sanitize restored values")
check("!f.values.includes(st.values[f.label])" in SRC
      and "!f.raws.includes(st.raw[f.label])" in SRC,
      "the restore sanitizer does not drop unoffered choices")

# ---------------------------------------------------------------
# The panel Back button: markup and wiring pins.
# ---------------------------------------------------------------
check('id="auth-back-top"' in app.APP_HTML,
      "the sign in panel has no top Back button")
check("function authBack()" in SRC
      and "if ($('auth-back-top')) $('auth-back-top').onclick = authBack;"
      in SRC, "the top Back button is not wired")
check("get('signin') === '1'" in SRC and "authReturnNav = true;" in SRC,
      "the /?signin=1 arrival does not open the panel in return mode")

# ---------------------------------------------------------------
# Node journey 1: the shared header script, both states.
# ---------------------------------------------------------------
PRELUDE = r"""
function El(id) {
  this.id = id; this.style = {}; this.dataset = {};
  this.listeners = {}; this.children = []; this.textContent = '';
  this.hidden = false; this._qs = [];
}
El.prototype.addEventListener = function (k, f) { this.listeners[k] = f; };
El.prototype.setAttribute = function () {};
El.prototype.appendChild = function (c) { this.children.push(c); };
El.prototype.querySelectorAll = function () { return this._qs; };
El.prototype.contains = function () { return false; };
El.prototype.click = function () {
  if (this.listeners.click)
    this.listeners.click({ preventDefault() {}, stopPropagation() {} });
};
const ELS = {};
['lang-btn', 'lang-menu', 'lang-wrap', 'mast-create', 'nav-signin',
 'nav-get-started', 'nav-pricing', 'avatar', 'profile-menu', 'profile',
 'mast-balance', 'mast-balance-v', 'menu-account', 'menu-billing',
 'menu-api', 'menu-logout', 'menu-email'].forEach(id => {
  ELS[id] = new El(id);
});
ELS['profile'].style.display = 'none';
ELS['profile-menu'].style.display = 'none';
ELS['lang-menu'].style.display = 'none';
ELS['lang-menu']._qs = ['en', 'es'].map(lang => {
  const b = new El('lang-' + lang);
  b.dataset.lang = lang;
  return b;
});
const document = {
  getElementById: id => ELS[id] || null,
  addEventListener() {},
  createElement: () => new El('new'),
  cookie: '',
};
const localStorage = { setItem() {} };
const location = { href: '', reload() { this.reloaded = true; } };
"""

RUN_OUT = r"""
const fails = [];
const ok = (c, m) => { if (!c) fails.push(m); };
(async () => {
  await new Promise(r => setImmediate(r));
  await new Promise(r => setImmediate(r));
  ok(ELS['nav-signin'].style.display !== 'none',
     'signed out set is not standing');
  ELS['nav-get-started'].click();
  ok(location.href === '/?signin=1',
     'Get started did not head to the studio panel: ' + location.href);
  location.href = '';
  ELS['nav-signin'].click();
  ok(location.href === '/?signin=1',
     'the profile icon did not head to the studio panel');
  ELS['lang-btn'].click();
  ok(ELS['lang-menu'].style.display === 'flex',
     'the language menu did not open');
  ELS['lang-menu']._qs[1].click();
  ok(document.cookie.includes('mf_lang=es'),
     'the language pick did not set the cookie');
  if (fails.length) {
    console.log('OUT FAIL\n' + fails.join('\n'));
    process.exit(1);
  }
  console.log('OUT PASS');
})().catch(e => { console.log('OUT ERROR ' + e.stack); process.exit(1); });
"""

RUN_IN = r"""
const fails = [];
const ok = (c, m) => { if (!c) fails.push(m); };
(async () => {
  await new Promise(r => setImmediate(r));
  await new Promise(r => setImmediate(r));
  await new Promise(r => setImmediate(r));
  ok(ELS['nav-signin'].style.display === 'none',
     'signed in still shows the profile icon button');
  ok(ELS['nav-get-started'].style.display === 'none',
     'signed in still shows Get started');
  ok(ELS['nav-pricing'].style.display === 'none',
     'signed in still shows Pricing');
  ok(ELS['profile'].style.display === 'inline-block',
     'signed in does not show the account menu');
  ok(ELS['mast-balance'].hidden === false,
     'signed in does not show the balance');
  ok(ELS['mast-balance-v'].textContent === '12.34',
     'the balance value is wrong: '
     + ELS['mast-balance-v'].textContent);
  ok(ELS['menu-email'].textContent === 'owner@example.com',
     'the account menu does not name the user');
  ok(ELS['avatar'].textContent === 'O',
     'the avatar does not carry the user initial');
  ELS['avatar'].click();
  ok(ELS['profile-menu'].style.display === 'flex',
     'the account menu did not open');
  if (fails.length) {
    console.log('IN FAIL\n' + fails.join('\n'));
    process.exit(1);
  }
  console.log('IN PASS');
})().catch(e => { console.log('IN ERROR ' + e.stack); process.exit(1); });
"""

script = app._HEADER_JS
check(script.startswith("<script>") and script.endswith("</script>"),
      "the shared header script is not a script block")
inner = script[len("<script>"):-len("</script>")]

fetch_out = "const fetch = () => Promise.resolve({ ok: false });\n"
fetch_in = ("const fetch = () => Promise.resolve({ ok: true, "
            "json: () => Promise.resolve({ email: 'owner@example.com', "
            "balance_cents: 1234 }) });\n")

for tag, fetch_stub, run in (("OUT", fetch_out, RUN_OUT),
                             ("IN", fetch_in, RUN_IN)):
    with tempfile.NamedTemporaryFile(
            "w", suffix=".mjs", delete=False) as fh:
        fh.write(PRELUDE + fetch_stub + inner + run)
        path = fh.name
    got = subprocess.run(["node", path], capture_output=True,
                         text=True, timeout=120)
    out = got.stdout + got.stderr
    check(tag + " PASS" in out,
          f"header script {tag} journey failed:\n"
          + out.strip()[-2000:])

# ---------------------------------------------------------------
# Node journey 2: the panel Back button's three returns.
# ---------------------------------------------------------------
def extract_fn(name):
    marker = "function " + name + "("
    at = SRC.find(marker)
    if at < 0:
        return ""
    if SRC[max(0, at - 6):at] == "async ":
        at -= 6
    start = SRC.find("{", at)
    depth = 0
    for i in range(start, len(SRC)):
        c = SRC[i]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return SRC[at:i + 1]
    return ""


back_src = extract_fn("authReturnToOrigin") + "\n" + extract_fn("authBack")
check("authReturnToOrigin" in back_src and "authBack" in back_src,
      "could not extract the Back button functions")

BACK_RUN = r"""
let closed = 0, backed = 0;
function closeAuthPanel() { closed++; }
const document = { referrer: '' };
const location = { origin: 'https://moonfactory.app',
  pathname: '/', href: '' };
const history = { back() { backed++; } };
let authReturnNav = false;
__BACK_SRC__
const fails = [];
const ok = (c, m) => { if (!c) fails.push(m); };
authBack();
ok(closed === 1 && backed === 0 && location.href === '',
   'in place Back did not simply close the panel');
authReturnNav = true;
document.referrer = 'https://moonfactory.app/terms';
authBack();
ok(backed === 1, 'return Back did not go back to the referring page');
document.referrer = '';
authBack();
ok(location.href === '/',
   'return Back without a referrer did not fall back home');
location.href = '';
document.referrer = 'https://moonfactory.app/';
authBack();
ok(backed === 1 && location.href === '/',
   'return Back from the home page itself should land home');
if (fails.length) {
  console.log('BACK FAIL\n' + fails.join('\n'));
  process.exit(1);
}
console.log('BACK PASS');
"""
with tempfile.NamedTemporaryFile(
        "w", suffix=".mjs", delete=False) as fh:
    fh.write(BACK_RUN.replace("__BACK_SRC__", back_src))
    path = fh.name
got = subprocess.run(["node", path], capture_output=True, text=True,
                     timeout=120)
out = got.stdout + got.stderr
check("BACK PASS" in out,
      "Back button journey failed:\n" + out.strip()[-2000:])

# ---------------------------------------------------------------
# The sign in card and the contained FAQ (Jack, 2026-12-22):
# the Higgsfield pattern. The sign in panel is a centered
# card over a dimmed backdrop — never a full page sprawl —
# and the FAQ sections sit in a centered, contained column
# with centered headings instead of stretching edge to edge.
# ---------------------------------------------------------------
auth_css = css_rule("#auth")
check("background:rgba(5,5,10,.74)" in auth_css
      and "display:flex" in auth_css,
      "the sign in panel is not a dimmed backdrop carrying a card")
check("background:var(--bg)" not in auth_css,
      "the sign in panel still paints the page background full screen")
card_css = css_rule(".auth-card")
check("max-width:480px" in card_css
      and "background:var(--card)" in card_css
      and "border-radius:24px" in card_css,
      "the sign in card lost its contained card styling")
check("flex-direction:column" in auth_css,
      "the sign in backdrop is not a flex column, so a card "
      "taller than the window can still center its top out "
      "of reach")
spacer_css = css_rule("#auth::before,#auth::after")
check('content:""' in spacer_css and "flex:1 0 0" in spacer_css,
      "the sign in backdrop lost the spacer pair that keeps "
      "a tall card's top inside the visible area")
check("margin:0 auto" in card_css and "flex:none" in card_css
      and "margin:auto" not in card_css,
      "the sign in card centers itself with margin auto "
      "again, which pushes its top above the visible area "
      "on short windows")
check("#auth>*{max-width:460px" not in SRC,
      "the old per child 460px column rule is back on the sign in panel")
auth_block = app.APP_HTML.split('<div id="auth"', 1)[1].split(
    '<div id="adult-gate"', 1)[0]
check(auth_block.count('class="auth-card"') == 1
      and auth_block.find('class="auth-card"')
      < auth_block.find('id="auth-back-top"')
      and auth_block.find('class="auth-card"')
      < auth_block.find('id="auth-heading"'),
      "the sign in contents do not sit inside the one card")
check('class="auth-card"' in app.AUTH_HTML,
      "the standalone sign in page lost the card")
# The word Moonfactory inside the card's heading wears
# the header's treatment (Jack, 2026-12-22, correcting
# the lockup pass the same day): the moon mark right
# beside the word inside the heading line, and the word
# split Moon / factory in the header's ink and accent.
# No standalone lockup line sits above the heading, so
# the name is never said twice.
check('class="auth-tile"' not in auth_block
      and ".auth-tile{" not in SRC,
      "the lone mark tile is back on the sign in card")
check('class="logo auth-logo"' not in auth_block
      and 'class="auth-mark"' not in auth_block
      and ".auth-mark{" not in SRC
      and ".auth-logo" not in SRC,
      "a standalone brand lockup line is back above the "
      "sign in heading, saying Moonfactory twice")
brand = ('<span class="auth-brand">'
         '<svg width="27" height="27" viewBox="0 0 48 48"')
check('<h2 id="auth-heading">Get started with ' + brand
      in auth_block
      and "<span>Moon<em>factory</em></span>" in auth_block,
      "the sign in heading lost the treated Moonfactory "
      "word (the mark beside it, Moon and factory split)")
check(brand in app.AUTH_HTML
      and 'class="logo auth-logo"' not in app.AUTH_HTML,
      "the standalone sign in page lost the treated "
      "heading word or kept the lockup line")


def first_svg(text):
    at = text.find("<svg")
    if at < 0:
        return ""
    return text[at:text.find("</svg>", at) + len("</svg>")]


check(first_svg(auth_block.split('id="auth-heading"', 1)[1])
      == first_svg(app._HEADER_HTML),
      "the mark inside the sign in heading differs from "
      "the header's moon mark")
check("color:var(--accent-bright)"
      in css_rule("#auth h2 .auth-brand em")
      and "font-style:normal"
      in css_rule("#auth h2 .auth-brand em"),
      "the heading word's factory half lost the header "
      "accent color")
check("display:inline-flex"
      in css_rule("#auth h2 .auth-brand")
      and "white-space:nowrap"
      in css_rule("#auth h2 .auth-brand"),
      "the heading brand group lost its inline sizing")
check("const AUTH_BRAND_WORD = '<span class=\"auth-brand\">"
      in SRC
      and "$('auth-heading').innerHTML = (create "
      "? 'Get started with ' : 'Sign in to ') "
      "+ AUTH_BRAND_WORD;" in SRC,
      "the mode toggle no longer rebuilds the heading "
      "with the treated Moonfactory word in both states")
# Every small print line in the card is centered like the
# rest of the card (Jack, 2026-12-22): the verify email
# line under the terms line wore no centering class and
# rendered left aligned while every other line centered.
check('class="muted auth-fineprint">New accounts must '
      'verify their email before creating.' in auth_block
      and 'class="muted">New accounts must verify'
      not in auth_block,
      "the verify email line at the bottom of the sign "
      "in card is not in the centered fineprint set")
check('class="muted auth-fineprint">New accounts must '
      'verify their email before creating.' in app.AUTH_HTML,
      "the standalone sign in page's verify email line "
      "is not in the centered fineprint set")
check("text-align:center" in css_rule(".auth-fineprint"),
      "the card fineprint rule lost its centering")
media_line = next(
    (ln for ln in SRC.splitlines()
     if ".starchart-pair{grid-template-columns:1fr}" in ln), "")
check(bool(media_line)
      and media_line.count("{") == media_line.count("}"),
      "the starchart media line carries a stray brace again "
      "(the browser drops the .faq rule that follows it)")
faq_css = css_rule(".faq")
check("max-width:760px" in faq_css
      and "margin:48px auto 10px" in faq_css,
      "the studio FAQ lost its contained centered column")
check("text-align:center" in css_rule(".faq h2"),
      "the studio FAQ heading is not centered")
faq_html = app._faq_html()
check(faq_html.startswith('<div class="faq-block">')
      and 'class="faq-ready-line">Are you ready?</p>' in faq_html,
      "the shared FAQ block lost its contained wrapper or its ending")
check(".faq-block h2{text-align:center" in app._INFO_CSS
      and ".faq-block details{" in app._INFO_CSS,
      "the info pages lost the contained FAQ styling")

# ---------------------------------------------------------------
# The mobile signed out redesign (Jack, 2026-12-22): at
# phone width a signed out studio visitor gets the
# daytime sky and meadow backdrop, a hamburger at the
# header's right edge holding language, sign in and
# Pricing, the 5 FREE CLIPS badge riding ON Get started,
# the active mode tab in solid lavender with dark text,
# the Generate cloud as the wide lavender bar under the
# card, and the bot check row moved below the Surprise
# me row so the first screenful is header, heading,
# composer and Generate only. Every rule scopes to
# body.mf-guest (set by showGuestStudio, removed by
# showStudio) at phone width, so signed in and desktop
# views keep the look pinned above.
# ---------------------------------------------------------------
check(_h.find('id="nav-burger"') > _h.find('id="mast-balance"'),
      "the hamburger is missing from the header or sits "
      "inside the right nav (it must ride on the header "
      "itself, after the nav, so the open panel cannot "
      "carry it away)")
check("#nav-burger{display:none}" in SRC,
      "the hamburger is not hidden outside the redesign scope")
check("document.body.classList.add('mf-guest')" in SRC
      and "document.body.classList.remove('mf-guest')" in SRC,
      "the shell does not scope the guest state to the body")
check("header.classList.toggle('mf-burger-open', open)" in SRC
      and "getElementById('nav-burger')" in SRC,
      "the hamburger is not wired to open the header panel")
check("body.mf-guest header #lang-wrap,body.mf-guest header "
      "#nav-signin,body.mf-guest header #nav-pricing{display:none}"
      in SRC,
      "the guest phone bar still shows language, sign in "
      "or Pricing outside the hamburger")
check("body.mf-guest header.mf-burger-open nav:not(.mast-nav)"
      "{position:absolute" in SRC
      and "body.mf-guest header.mf-burger-open .lang-menu"
      "{position:static" in SRC,
      "the open hamburger does not turn the right cluster "
      "into its dropdown panel")
check("body.mf-guest #nav-pricing-badge{top:-7px;left:auto;"
      "right:10px;transform:none" in SRC,
      "the badge does not sit straight on the Get started "
      "button's top corner in the guest phone scope")
check("body.mf-guest .mf-sky:not(.mf-sky-dim){height:118svh;top:-12.98svh"
      in SRC and "url(/cinematic/day-sky-v3.webp)" in SRC
      and "function sizeGuestSky()" in SRC
      and "sky.style.height = Math.ceil(bottom - top) + 'px'" in SRC,
      "the guest phone backdrop is not the daytime sky scene, "
      "or lost its offset (photo raised 11 percent of the "
      "layer height after the 4 percent move down), or the "
      "layer is not stretched over the whole hero flow "
      "(Jack, 2026-12-22: no empty black space)")
check('"day-sky-v3.webp": "image/webp"' in SRC
      and (ROOT / "platform" / "cinematic" / "day-sky-v3.webp").exists()
      and (ROOT / "platform" / "cinematic" / "day-sky-v3.webp").read_bytes()
      == (ROOT / "platform" / "cinematic" / "day-sky-v2.webp").read_bytes(),
      "the daytime sky artwork is not served by the "
      "cinematic route under its fresh v3 name, the file "
      "is missing, or it is not the same photo as v2 "
      "(Jack, 2026-12-22: an older photo showed on the "
      "guest Image view under a reused name)")
# ---------------------------------------------------------------
# The daytime standard for all mobile views (Jack,
# 2026-12-22: "daytime mobile view is standard for all
# mobile view", plus his sweep report the same night:
# "some mobile views show older photo"). At phone
# width the general sky rule and the tab dim override
# both carry the meadow photo, the old night square
# artwork paints nowhere on mobile, the phone preload
# fetches the photo the page actually paints, and the
# sizing script's scope is every phone view rather
# than the guest scope alone. Desktop rules are not
# touched by any of this.
# ---------------------------------------------------------------
check(".mf-sky{height:118svh;top:-12.98svh;background:"
      "linear-gradient(transparent 86%,var(--page) 99.5%),"
      "url(/cinematic/day-sky-v3.webp) center top/cover no-repeat}"
      in SRC,
      "the phone sky rule is not the daytime meadow photo "
      "for every mobile view (Jack, 2026-12-22: daytime "
      "mobile view is standard for all mobile view)")
check(".mf-sky.mf-sky-dim{opacity:1;height:118svh;top:-12.98svh"
      in SRC,
      "the tab dim still darkens the photo at phone width")
check("url(/cinematic/sky-square.webp)" not in SRC,
      "the old night square artwork still paints or "
      "preloads somewhere on mobile")
check('href="/cinematic/day-sky-v3.webp" media="(max-width:740px)"'
      in SRC,
      "the phone preload does not fetch the daytime photo")
check("var phoneDay = window.matchMedia('(max-width: 740px)').matches;"
      in SRC
      and "!sky.classList.contains('mf-sky-dim');" not in SRC,
      "the sky sizing script still scopes itself to the "
      "guest phone view instead of every phone view")
check('body.mf-guest .mfx-hero #modes button[aria-pressed="true"] '
      '{ background: linear-gradient(120deg, #eecffc, '
      '#dbb1f7); color: #231448;' in SRC,
      "the active mode tab is not the reference's pale "
      "lavender pill with dark text in the guest phone scope")
check("body.mf-guest .mfx-hero #toolbar .primary.generate "
      "{ position: absolute; left: 7%; right: 7%;" in SRC
      and "top: calc(100% + 18px + (100vw - 2 * 4.58vw) * .04)" in SRC
      and "aspect-ratio: 1825 / 339" in SRC
      and "url(/cinematic/cloud-guest-v5.svg)" in SRC,
      "the Generate cloud is not the sprite's shape "
      "Jack supplied, in flat white at 86 percent of "
      "the card width (14 percent skinnier, Jack, "
      "2026-12-22) with its artwork proportions kept "
      "in the guest phone scope, or it lost its "
      "4 percent of card width move down from the "
      "card (Jack, 2026-12-22)")
check('"cloud-guest-v5.svg": "image/svg+xml"' in SRC
      and (ROOT / "platform" / "cinematic" / "cloud-guest-v5.svg").exists()
      and 'fill="#ffffff"' in (ROOT / "platform" / "cinematic"
      / "cloud-guest-v5.svg").read_text(),
      "the white guest cloud artwork is not served by "
      "the cinematic route, the file is missing, or the "
      "cloud is not flat white")
# The reference restyle (Jack, 2026-12-22, second
# reference: "use it exactly as this is") supersedes the
# first redesign's composer pins above and the fit pass
# pins below: the modes row no longer flexes beside the
# Enhance control and the chips no longer wrap, because
# the card is now a grid whose rows are the reference's
# own (track, prompt, plain text actions, divided tool
# columns, model bar, segmented settings bar). The pins
# below hold the new shapes.
check("body.mf-guest .mfx-hero #mainCard { position: "
      "relative; display: grid;" in SRC
      and "grid-template-rows: 46px 76px 36px auto 52px "
      "52px;" in SRC
      and "body.mf-guest .mfx-hero #mainCard > .bar "
      "{ display: contents; }" in SRC
      and "body.mf-guest .mfx-hero #toolbar "
      "{ display: contents; }" in SRC,
      "the guest phone card is not the reference grid "
      "(its bar and toolbar wrappers do not dissolve "
      "into it)")
check("body.mf-guest .mfx-hero .composer { order: 2; "
      "position: relative; z-index: 1;" in SRC
      and "border: 1.5px solid rgba(219, 182, 247, .5); "
      "border-radius: 28px;" in SRC
      and "linear-gradient(165deg, rgba(39, 44, 86, .97), "
      "rgba(23, 27, 57, .98) 78%)" in SRC,
      "the guest phone card is not the reference's deep "
      "navy with the thin pale lavender border")
check("body.mf-guest .mfx-hero #modes { grid-column: "
      "1 / -1; grid-row: 1;" in SRC
      and "body.mf-guest .mfx-hero #modes button + button "
      "{ border-left: 1px solid rgba(255, 255, 255, .09); }"
      in SRC
      and "body.mf-guest .mfx-hero #strip "
      "{ grid-column: 1 / -1; grid-row: 4;" in SRC
      and "border-top: 1px solid rgba(255, 255, 255, .13);"
      in SRC
      and "body.mf-guest .models .showcase-rail "
      ".mcard2{width:auto}" in SRC,
      "the guest phone composer rows lost the reference "
      "track, its group dividers, the divided tool row, "
      "or the showcase fit fix")
check("body.mf-guest .mfx-hero #toolbar .pill.add "
      "{ grid-column: 1; grid-row: 3;" in SRC
      and "body.mf-guest .mfx-hero #improve "
      "{ grid-column: 2; grid-row: 3;" in SRC
      and "body.mf-guest .mfx-hero .enhance span "
      "{ display: inline; }" in SRC
      and "function guestRef()" in SRC
      and "sp.textContent = mfSetT('Add media')" in SRC,
      "the plain text Add media and Enhance actions do "
      "not ride under the prompt in the guest phone scope")
check("body.mf-guest .mfx-hero #strip .mini "
      "{ flex: 1 1 0; flex-direction: column;" in SRC
      and "function guestToolRow()" in SRC
      and "function guestMoreSheet()" in SRC
      and "case 'guestmore': guestMoreSheet(); break;"
      in SRC
      and "body.mf-guest .mfx-hero #strip .mf-held "
      "{ display: none; }" in SRC,
      "the tool row is not five icon over label columns "
      "with the remaining tools held under More in the "
      "guest phone scope")
check("body.mf-guest .mfx-hero #toolbar .pill.model "
      "{ grid-column: 1 / -1; grid-row: 5;" in SRC
      and "body.mf-guest .mfx-hero #toolbar .pill.settings "
      "{ grid-column: 1 / -1; grid-row: 6;" in SRC
      and "body.mf-guest .mfx-hero #toolbar .pill.settings "
      ".seg + .seg { border-left: 1px solid "
      "rgba(255, 255, 255, .13); }" in SRC
      and "'<span class=\"seg\">'" in SRC,
      "the model and settings bars are not full width "
      "rows, or the settings bar lost its divided "
      "segments, in the guest phone scope")
check("mf-moon" not in SRC,
      "the moon watermark overlay is still in the page "
      "(Jack, 2026-12-22: removed; the only moon left "
      "is the crescent inside his backdrop photo)")
check("body.mf-guest #nav-get-started{background:"
      "linear-gradient(120deg,#eecffc,#ddb6f8);"
      "color:#241545;" in SRC,
      "Get started is not the reference's pale lavender "
      "pill with dark navy text in the guest phone scope")
check("body.mf-guest .mfx-hero .extras { order: 3;" in SRC
      and "291.54 / 1825 + 40px)" in SRC
      and "+ 8.85svh" not in SRC
      and "margin-top: 8.85svh" not in SRC
      and "body.mf-guest .mfx-hero .mfx-botchecks "
      "{ order: 4; margin-top: 16px; }" in SRC,
      "the block under the cloud does not sit below "
      "the Surprise me row in the guest phone scope "
      "on fixed spacing, or the bot check gap is not "
      "a fixed 16px (Jack, 2026-12-22: the svh "
      "margins stretched with his tall desktop "
      "window into giant black gaps; 'remove these "
      "big spaces')")

if failures:
    print("FAILURES:", len(failures))
    for f in failures:
        print(" -", f)
    sys.exit(1)
print("ALL CHECKS PASSED")
