"""Rendered proof for the daytime standard on mobile
(Jack, 2026-12-22: "daytime mobile view is standard
for all mobile view", "some mobile views show older
photo", and, pointing at the guest Image composer,
"this one").

Builds the served studio shell and the library page
from this tree the same way mobile_signedout_proof
does, drives headless Chromium at 390 wide, and
checks the backdrop on the views Jack named:

- signed in phone, Create: the sky layer paints
  day-sky-v3.webp (the meadow photo under its fresh
  name, byte identical to day-sky-v2.webp), at full
  opacity, stretched over the whole hero flow.
- signed in phone, Clip and Clone tabs: the photo
  stays, and the tab dim no longer darkens it.
- guest phone, Image composer (the Grok Imagine
  Image view from the Output row proof): the exact
  asset the browser is served for the sky is
  day-sky-v3.webp, and the bytes behind that name on
  disk hash to the same photo as day-sky-v2.webp.
- guest phone, Create: unchanged, same photo.
- library phone, signed in: the sweep check. The
  library page (like the gallery, the sign in page
  and the pricing and info pages) ships no sky layer
  at all, so no backdrop photo serves there at any
  width; the studio shell is the only surface that
  paints one. This section pins that finding.

Screenshots land in
~/workspace/moonfactory-daytime-mobile-proof/.

The Turnstile stand-in is the same one
mobile_signedout_proof uses, for the same reason:
this VM's egress proxy refuses Chromium's tunnel to
challenges.cloudflare.com.

Run:  python3 scratch/daytime_mobile_proof.py
"""
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))
sys.path.insert(0, str(ROOT / "scratch"))

import app  # noqa: E402
import mobile_signedout_proof as msp  # noqa: E402

PROOF_DIR = Path.home() / "workspace" / "moonfactory-daytime-mobile-proof"
CINE = ROOT / "platform" / "cinematic"

DRIVER = r"""
import { createRequire } from 'module';
import { readFileSync, readdirSync, existsSync } from 'fs';
import { join } from 'path';
const require = createRequire(join(process.argv[3], '/'));
const { chromium } = require('playwright-core');
const DIR = process.argv[2];
const SHOTS = process.argv[4];
const CINEMATIC = process.argv[5];
const shell = readFileSync(join(DIR, 'shell.html'), 'utf8');
const library = readFileSync(join(DIR, 'library.html'), 'utf8');
const config = readFileSync(join(DIR, 'config.json'), 'utf8');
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
const TS_STUB = readFileSync(process.argv[6], 'utf8');
const fail = m => { console.log('DAYTIME MOBILE PROOF FAIL ' + m); process.exit(1); };
const ok = m => console.log('ok - ' + m);
const MIME = { '.webp': 'image/webp', '.woff': 'font/woff', '.mjs': 'text/javascript', '.svg': 'image/svg+xml', '.png': 'image/png' };
const browser = await chromium.launch();
const skyRequests = [];

async function wire(page, signedIn) {
  const errs = [];
  page.on('pageerror', e => errs.push(e.message));
  await page.route('**/*', async route => {
    const url = new URL(route.request().url());
    const p = url.pathname;
    if (url.hostname === 'challenges.cloudflare.com') {
      if (p === '/turnstile/v0/api.js') return route.fulfill({ contentType: 'text/javascript', body: TS_STUB });
      return route.fulfill({ status: 404, body: '' });
    }
    if (p === '/' || p === '') return route.fulfill({ contentType: 'text/html', body: shell });
    if (p === '/library') return route.fulfill({ contentType: 'text/html', body: library });
    if (p.startsWith('/cinematic/')) {
      const name = p.split('/').pop();
      if (/sky|day-sky/.test(name)) skyRequests.push(name);
      if (assets[name]) return route.fulfill({ contentType: name.endsWith('.css') ? 'text/css' : 'text/javascript', body: assets[name] });
      const disk = join(CINEMATIC, name);
      if (!p.includes('/logos/') && existsSync(disk)) {
        const ext = name.slice(name.lastIndexOf('.'));
        return route.fulfill({ contentType: MIME[ext] || 'application/octet-stream', body: readFileSync(disk) });
      }
      return route.fulfill({ status: 404, body: '' });
    }
    if (p === '/api/config') return route.fulfill({ contentType: 'application/json', body: config });
    if (p === '/api/me') {
      if (signedIn) return route.fulfill({ contentType: 'application/json', body: JSON.stringify(ME) });
      return route.fulfill({ status: 401, contentType: 'application/json', body: '{"detail":"no"}' });
    }
    if (p === '/api/jobs') return route.fulfill({ contentType: 'application/json', body: JSON.stringify({ jobs: [], total_videos: 0, total_images: 0 }) });
    if (p.startsWith('/api/')) return route.fulfill({ contentType: 'application/json', body: '{}' });
    return route.fulfill({ status: 404, body: '' });
  });
  return errs;
}
const vis = async (page, sel) => {
  const el = page.locator(sel).first();
  if (await el.count() !== 1) return false;
  return el.isVisible();
};
const skyState = page => page.evaluate(() => {
  const el = document.querySelector('.mf-sky');
  if (!el) return null;
  const cs = getComputedStyle(el);
  const r = s => { const e = document.querySelector(s); if (!e) return null;
    const b = e.getBoundingClientRect();
    return { top: b.top + scrollY, bottom: b.bottom + scrollY }; };
  return { bg: cs.backgroundImage, opacity: cs.opacity,
           sky: r('.mf-sky'), hero: r('.mfx-hero') };
});
function expectDayPhoto(st, where) {
  if (!st) fail(where + ': no sky layer');
  if (!/day-sky-v3\.webp/.test(st.bg))
    fail(where + ': backdrop is not the daytime meadow photo: ' + st.bg);
  if (/sky-square|sky\.webp|day-sky\.webp|day-sky-v2/.test(st.bg))
    fail(where + ': an older backdrop asset is still painting: ' + st.bg);
  if (st.opacity !== '1')
    fail(where + ': sky layer is dimmed: ' + st.opacity);
}

// ---------- Signed in phone: Create, Clip, Clone ----------
{
  const page = await browser.newPage({ viewport: { width: 390, height: 844 }, hasTouch: true });
  const errs = await wire(page, true);
  await page.goto('http://mf.local/', { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('.mfx-hero', { timeout: 30000 });
  await page.waitForFunction(() => document.getElementById('profile').style.display !== 'none', { timeout: 30000 });
  await page.waitForTimeout(1500);
  const st = await skyState(page);
  expectDayPhoto(st, 'signed in phone Create');
  if (!st.sky || !st.hero || !(st.sky.bottom >= st.hero.bottom - 2 && st.sky.bottom <= st.hero.bottom + 8))
    fail('signed in phone Create: photo does not cover the whole hero flow: ' + JSON.stringify(st));
  ok('signed in phone Create: daytime photo over the whole hero flow, undimmed');
  await page.screenshot({ path: SHOTS + '/signedin-create-390.png' });
  for (const [tab, pane, label] of [['tab-clip', '#clip-pane', 'Clip'], ['tab-clone', '#clone-pane', 'Clone']]) {
    await page.locator('.mf-bottomnav [data-mfnav="' + tab + '"]').click();
    await page.waitForTimeout(800);
    if (!await vis(page, pane)) fail('signed in phone: ' + label + ' tab did not open its pane');
    const tst = await skyState(page);
    expectDayPhoto(tst, 'signed in phone ' + label);
    ok('signed in phone ' + label + ': daytime photo kept, undimmed');
    await page.screenshot({ path: SHOTS + '/signedin-' + label.toLowerCase() + '-390.png' });
    await page.locator('.mf-bottomnav [data-mfnav="tab-create"]').click();
    await page.waitForTimeout(700);
  }
  if (errs.length) fail('signed in phone page errors: ' + errs.join(' ; '));
  await page.close();
}

// ---------- Guest phone: the Image composer Jack named ----------
{
  const page = await browser.newPage({ viewport: { width: 390, height: 844 }, hasTouch: true });
  const errs = await wire(page, false);
  await page.goto('http://mf.local/?model=grok_imagine_image', { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('body.mf-guest', { timeout: 30000 });
  await page.waitForTimeout(1500);
  await page.locator('[data-action="mode:1"]').first().click();
  await page.waitForTimeout(1000);
  const st = await skyState(page);
  expectDayPhoto(st, 'guest phone Image composer');
  ok('guest phone Image composer (Grok Imagine Image): serves the current meadow photo, day-sky-v3.webp');
  await page.screenshot({ path: SHOTS + '/guest-image-390.png' });
  await page.goto('http://mf.local/', { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('body.mf-guest', { timeout: 30000 });
  await page.waitForTimeout(1200);
  const gst = await skyState(page);
  expectDayPhoto(gst, 'guest phone Create');
  ok('guest phone Create: unchanged, same daytime photo');
  await page.screenshot({ path: SHOTS + '/guest-create-390.png' });
  if (errs.length) fail('guest phone page errors: ' + errs.join(' ; '));
  await page.close();
}

// ---------- Library phone, signed in ----------
// The sweep finding: the library page (like the
// gallery, the sign in page and the info pages) has
// no sky layer at all in its built markup, so no
// backdrop photo serves there at any width and
// there is no older photo to replace. The studio
// shell is the only surface that paints one.
{
  const page = await browser.newPage({ viewport: { width: 390, height: 844 }, hasTouch: true });
  await wire(page, true);
  await page.goto('http://mf.local/library', { waitUntil: 'domcontentloaded' });
  await page.waitForTimeout(1800);
  const st = await skyState(page);
  if (st) fail('library phone: a sky layer appeared on a page that ships none: ' + JSON.stringify(st));
  ok('library phone: no sky layer on this page, no backdrop photo serves at any width');
  await page.screenshot({ path: SHOTS + '/library-390.png' });
  await page.close();
}

const bad = skyRequests.filter(n => n !== 'day-sky-v3.webp');
if (bad.length) fail('older sky assets were requested on mobile pages: ' + [...new Set(bad)].join(', '));
ok('network: the only sky asset requested across every view is day-sky-v3.webp');
console.log('DAYTIME MOBILE PROOF PASS');
await browser.close();
"""


def main():
    node = shutil.which("node")
    if not node:
        print("FAIL node is not available")
        return 1
    v2 = (CINE / "day-sky-v2.webp").read_bytes()
    v3 = (CINE / "day-sky-v3.webp").read_bytes()
    if v2 != v3:
        print("FAIL day-sky-v3.webp is not byte identical to day-sky-v2.webp")
        return 1
    print("ok - day-sky-v3.webp is byte identical to day-sky-v2.webp "
          "(sha256 %s)" % hashlib.sha256(v3).hexdigest()[:16])
    work = Path(tempfile.mkdtemp(prefix="mf-daytime-mobile-"))
    (work / "shell.html").write_text(
        app._split_studio_shell(app.APP_HTML, app.APP_ETAG))
    (work / "library.html").write_text(app.LIBRARY_HTML)
    for name, (body, _mt) in app._STUDIO_ASSETS.items():
        (work / name).write_bytes(body)
    (work / "config.json").write_text(msp.build_config())
    (work / "ts-stub.js").write_text(msp.TS_STUB_JS)
    PROOF_DIR.mkdir(parents=True, exist_ok=True)
    driver = work / "daytime_mobile_driver.mjs"
    driver.write_text(DRIVER)
    run = subprocess.run(
        [node, str(driver), str(work), str(ROOT / "webtests"),
         str(PROOF_DIR), str(CINE), str(work / "ts-stub.js")],
        capture_output=True, text=True, timeout=600)
    out = run.stdout + run.stderr
    print(out.strip()[-4000:])
    if "DAYTIME MOBILE PROOF PASS" not in out:
        print("FAIL")
        return 1
    print("PASS daytime_mobile_proof ->", PROOF_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
