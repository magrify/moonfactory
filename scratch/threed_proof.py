"""Rendered proof for the 3D mode (Sume parity pass,
2026-12-22; APIMODELS lanes added 2026-12-23).

Builds the served studio shell from this tree, feeds it a
config whose 3D shelf is built by the same code /api/config
runs (pricing.THREED_LANES + controls.public_threed), and
drives headless Chromium through the new mode:

- the fourth mode tab reads 3D and selects;
- the picker lists all seventeen listed lanes under
  their own names, each row wearing the mark of the
  provider the lane runs on (fal or APIMODELS), grouped
  under the price tier header, with the Text to 3D and
  Image to 3D filters narrowing the list. The APIMODELS
  Tripo H3.5 pair is a wired alternate route behind
  fal's cheaper row and stays out of the picker, so
  Tripo H3.5 stands listed exactly once;
- a text lane review quotes through /api/3d/quote with the
  lane id and the words, and the sheet shows the flat
  price;
- an image lane with no picture stops at review with the
  plain instruction, and its composer offers the Reference
  slot;
- the ?mode=3d deep link lands in the mode, and the picker
  at phone width keeps its geometry (the layout gate: the
  sheet stands over 40 percent of the viewport).

No create is confirmed anywhere in this proof: the lanes
stand unproven and the server refuses creates, so the
walk stops at the review sheet every time.

Run:  modal-venv python scratch/threed_proof.py
"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))

import app  # noqa: E402
import controls  # noqa: E402
import pricing  # noqa: E402

PROOF_DIR = Path.home() / "workspace" / "moonfactory-sume3d-proof"


def build_config():
    src = (ROOT / "scratch" / "check_studio_library_picker.py").read_text()
    m = re.search(r"FIXTURE_CONFIG_JSON = r'''(.*?)'''", src, re.S)
    assert m, "config fixture not found"
    cfg = json.loads(m.group(1))
    # The 3D shelf, built exactly as the /api/config route
    # builds it (platform/app.py, the threed_models list
    # in config()).
    cfg["threed_models"] = [
        {"id": mid,
         "label": lane["label"],
         "provider": lane["provider"],
         "kind": lane["kind"],
         "unit": lane["unit"],
         "paid_only": True,
         "free": False,
         "price_cents": pricing.threed_lane_charge_cents(mid),
         "rate_cents": lane["raw_cents"]
         * pricing.FRONTIER_MIN_MARKUP,
         "prompt_optional": bool(lane.get("prompt_optional")),
         "prompt_label": (
             "Describe the 3D model"
             if lane["kind"] == "text"
             else "Picture to build in 3D"),
         **controls.public_threed(mid),
         "modes": (["text"] if lane["kind"] == "text"
                   else ["image"]),
         "categories": ["3d"],
         "outputs": ["model"]}
        for mid, lane in pricing.THREED_LANES.items()
        if lane.get("picker_listed", True)
    ]
    return json.dumps(cfg)


DRIVER = r"""
import { createRequire } from 'module';
import { readFileSync, readdirSync } from 'fs';
import { join } from 'path';
const require = createRequire(join(process.argv[3], '/'));
const { chromium } = require('playwright-core');
const DIR = process.argv[2];
const SHOTS = process.argv[4];
const shell = readFileSync(join(DIR, 'shell.html'), 'utf8');
const config = readFileSync(join(DIR, 'config.json'), 'utf8');
const QUOTES = JSON.parse(readFileSync(join(DIR, 'quotes.json'), 'utf8'));
const NAMES = ['Tripo H3.5 Text to 3D', 'Tripo H3.5 Image to 3D',
  'Hunyuan3D v3 Text to 3D', 'Hunyuan3D v3 Image to 3D',
  'Rodin 2.5 Text to 3D', 'Rodin 2.5 Image to 3D',
  'Rodin 2.5 Fast Image to 3D',
  'Tripo H3.1 Text to 3D', 'Tripo H3.1 Image to 3D',
  'Tripo P1 Text to 3D', 'Tripo P1 Image to 3D',
  'Tripo P2 Text to 3D', 'Tripo P2 Image to 3D',
  'Hunyuan 3D 3.6 Text to 3D', 'Hunyuan 3D 3.6 Image to 3D',
  'Hunyuan 3D 3.6 Flash Text to 3D',
  'Hunyuan 3D 3.6 Flash Image to 3D'];
const assets = {};
for (const f of readdirSync(DIR)) {
  if (f.endsWith('.js') || f.endsWith('.css')) {
    assets[f] = readFileSync(join(DIR, f));
  }
}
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
const fail = m => { console.log('THREED PROOF FAIL ' + m); process.exit(1); };
const quotes = [];
const creates = [];
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1363, height: 936 } });
const errs = [];
page.on('pageerror', e => errs.push(e.message));
await page.route('**/*', async route => {
  const url = new URL(route.request().url());
  const p = url.pathname;
  if (p === '/' || p === '') return route.fulfill({ contentType: 'text/html', body: shell });
  if (p.startsWith('/cinematic/logos/')) {
    // The lab marks ride under content hashed names; the
    // proof serves the plain artwork from the tree so the
    // rows show the real fal mark, as production serves it.
    const plain = p.split('/').pop().replace(/-[0-9a-f]{12}(\.svg)$/, '$1');
    try {
      const body = readFileSync(join(DIR, 'logos', plain));
      return route.fulfill({ contentType: 'image/svg+xml', body });
    } catch (e) { return route.fulfill({ status: 404, body: '' }); }
  }
  if (p.startsWith('/cinematic/')) {
    const name = p.split('/').pop();
    if (assets[name]) return route.fulfill({ contentType: name.endsWith('.css') ? 'text/css' : 'text/javascript', body: assets[name] });
    return route.fulfill({ status: 404, body: '' });
  }
  if (p === '/api/config') return route.fulfill({ contentType: 'application/json', body: config });
  if (p === '/api/me') return route.fulfill({ contentType: 'application/json', body: JSON.stringify(ME) });
  if (p === '/api/3d/quote') {
    let body = {};
    try { body = JSON.parse(route.request().postData() || '{}'); } catch (e) {}
    quotes.push(body);
    return route.fulfill({ contentType: 'application/json', body: JSON.stringify({
      price_cents: QUOTES[body.threed_model] || 0,
      hold: false, unit: 'generation', controls: body.controls || {},
      controls_version: 1, paid_only: true,
      ceiling_ok: true, balance_ok: true }) });
  }
  if (p === '/api/3d') {
    creates.push(route.request().postData() || '');
    return route.fulfill({ status: 503, contentType: 'application/json',
      body: JSON.stringify({ detail: 'This model is not open for jobs yet.' }) });
  }
  if (p === '/api/jobs') return route.fulfill({ contentType: 'application/json', body: JSON.stringify({ jobs: [], total_videos: 0, total_images: 0 }) });
  if (p.startsWith('/api/')) return route.fulfill({ contentType: 'application/json', body: '{}' });
  return route.fulfill({ status: 404, body: '' });
});
await page.goto('http://mf.local/', { waitUntil: 'domcontentloaded' });
await page.waitForSelector('.mfx-hero', { timeout: 30000 });
await page.waitForTimeout(2500);

// The fourth mode tab exists and selects the 3D mode.
const tab = page.locator('[data-action="mode:3"]').first();
if (await tab.count() !== 1) fail('the 3D mode tab is missing');
if (!(await tab.innerText()).includes('3D')) fail('the fourth tab does not read 3D');
await tab.click();
await page.waitForTimeout(1200);
const pressed = await tab.getAttribute('aria-pressed');
if (pressed !== 'true') fail('the 3D tab does not stay selected');

// The picker lists all seventeen listed lanes, each
// wearing the mark of the provider it runs on.
await page.locator('[data-action="model"]').first().click();
await page.waitForTimeout(900);
const rows = page.locator('#results .row');
if (await rows.count() !== 17) fail('picker must list 17 lanes, found ' + await rows.count());
for (const name of NAMES) {
  const row = page.locator('#results .row', { hasText: name });
  if (await row.count() !== 1) fail('picker row missing or duplicated: ' + name);
}
const logos = page.locator('#results .row img.logo');
if (await logos.count() !== 17) fail('every 3D row must wear a logo, found ' + await logos.count());
const srcs = await logos.evaluateAll(els => els.map(e => e.getAttribute('src') || ''));
if (!srcs.some(s => s.includes('fal'))) fail('the fal rows must wear the fal logo: ' + srcs.join(','));
if (!srcs.some(s => s.includes('apimodels'))) fail('the APIMODELS rows must wear the APIModels logo: ' + srcs.join(','));
const sheetText = await page.locator('#sheet').innerText();
if (!sheetText.includes('$$')) fail('the picker must group under the price tier header');
await page.locator('#sheet').screenshot({ path: SHOTS + '/threed-picker.png' });
console.log('PICKER rows ok, logos: ' + srcs[0]);

// The Image to 3D filter narrows to the nine image lanes.
await page.locator('[data-action="filterList:2"]').first().click();
await page.waitForTimeout(600);
if (await rows.count() !== 9) fail('Image to 3D filter must list 9 lanes, found ' + await rows.count());
await page.locator('#sheet').screenshot({ path: SHOTS + '/threed-picker-image.png' });
await page.locator('[data-action="filterList:0"]').first().click();
await page.waitForTimeout(600);

// A text lane review quotes through /api/3d/quote and
// shows the flat price.
const tripoRow = page.locator('#results .row', { hasText: 'Tripo H3.5 Text to 3D' }).first();
await tripoRow.click();
await page.waitForTimeout(900);
await page.locator('#prompt').fill('A red sports car');
await page.waitForTimeout(300);
quotes.length = 0;
await page.locator('[data-action="generate"]').first().click();
await page.waitForTimeout(2500);
const q = quotes.find(b => b.threed_model === 'tripo_h35_text');
if (!q) fail('no tripo quote request was sent');
if (q.prompt !== 'A red sports car') fail('quote body lost the words: ' + JSON.stringify(q));
console.log('QUOTE body: ' + JSON.stringify(q));
const reviewText = await page.locator('#sheet').innerText();
if (!reviewText.includes('$0.50')) fail('the review sheet must show the flat price: ' + reviewText.slice(0, 300));
await page.locator('#sheet').screenshot({ path: SHOTS + '/threed-review-text.png' });
await page.locator('[data-action="close"]').first().click();
await page.waitForTimeout(500);

// An image lane offers the Reference slot and stops at
// review without a picture.
await page.locator('[data-action="model"]').first().click();
await page.waitForTimeout(900);
await page.locator('#results .row', { hasText: 'Rodin 2.5 Image to 3D' }).first().click();
await page.waitForTimeout(900);
const refChip = page.locator('[data-action="source:Reference"]');
if (await refChip.count() !== 1) fail('the image lane must offer the Reference slot');
await page.locator('.mfx-hero').screenshot({ path: SHOTS + '/threed-composer-image.png' });
await page.locator('[data-action="generate"]').first().click();
await page.waitForTimeout(1500);
const blockedText = await page.locator('#sheet').innerText();
if (!blockedText.includes('Add the picture to build from first.'))
  fail('the image lane must stop without a picture: ' + blockedText.slice(0, 300));
await page.locator('#sheet').screenshot({ path: SHOTS + '/threed-image-needs-picture.png' });
await page.locator('[data-action="close"]').first().click();
await page.waitForTimeout(500);
if (creates.length) fail('the proof must never confirm a create');

// The deep link lands in the mode, at phone width, and
// the picker sheet keeps its geometry.
await page.setViewportSize({ width: 390, height: 844 });
await page.goto('http://mf.local/?mode=3d', { waitUntil: 'domcontentloaded' });
await page.waitForSelector('.mfx-hero', { timeout: 30000 });
await page.waitForTimeout(2500);
const phonePressed = await page.locator('[data-action="mode:3"]').first()
  .getAttribute('aria-pressed');
if (phonePressed !== 'true')
  fail('the ?mode=3d deep link must land in 3D');
await page.locator('[data-action="model"]').first().click();
await page.waitForTimeout(900);
if (await rows.count() !== 17) fail('phone picker must list 17 lanes');
const geo = await page.locator('#sheet').evaluate(el => {
  const r = el.getBoundingClientRect();
  return { h: r.height, vh: window.innerHeight };
});
if (geo.h < geo.vh * 0.4) fail('phone picker sheet collapsed: ' + JSON.stringify(geo));
await page.screenshot({ path: SHOTS + '/threed-picker-phone.png' });
console.log('PHONE sheet height ' + Math.round(geo.h) + ' of ' + geo.vh);

if (errs.length) fail('page errors: ' + errs.join(' ; '));
console.log('THREED PROOF PASS');
await browser.close();
"""


def main():
    node = shutil.which("node")
    if not node:
        print("FAIL node is not available")
        return 1
    work = Path(tempfile.mkdtemp(prefix="mf-threed-"))
    (work / "shell.html").write_text(
        app._split_studio_shell(app.APP_HTML, app.APP_ETAG))
    for name, (body, _mt) in app._STUDIO_ASSETS.items():
        (work / name).write_bytes(body)
    logos = ROOT / "platform" / "cinematic" / "logos"
    (work / "logos").mkdir(exist_ok=True)
    for svg in logos.glob("*.svg"):
        (work / "logos" / svg.name).write_bytes(svg.read_bytes())
    (work / "config.json").write_text(build_config())
    (work / "quotes.json").write_text(json.dumps({
        mid: pricing.threed_lane_charge_cents(mid)
        for mid in pricing.THREED_LANES}))
    PROOF_DIR.mkdir(parents=True, exist_ok=True)
    driver = work / "threed_driver.mjs"
    driver.write_text(DRIVER)
    run = subprocess.run(
        [node, str(driver), str(work), str(ROOT / "webtests"),
         str(PROOF_DIR)],
        capture_output=True, text=True, timeout=300)
    out = run.stdout + run.stderr
    print(out.strip()[-3000:])
    if "THREED PROOF PASS" not in out:
        print("FAIL")
        return 1
    print("PASS threed_proof ->", PROOF_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
