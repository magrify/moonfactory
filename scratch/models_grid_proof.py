"""Rendered proof for the home page Latest models grid
(Jack, 2026-12-23: "these r cluttered/overlapping" on a
phone screenshot of the signed in studio: the right
column cards slid over the left column cards, ran off
the right edge of the screen, and the NEW badges were
clipped at the card edges).

Builds the served studio shell from this tree the same
way mobile_signedout_proof does, drives headless
Chromium at phone and desktop widths, signed in and
signed out, and measures every Latest models card box:
no page horizontal overflow, no card outside the
viewport, no two cards overlapping, no badge clipped
by its card or by the screen edge.

Run:  python3 scratch/models_grid_proof.py [--assert]
Without --assert it only reports the measurements (the
reproduction mode); with --assert any violation fails.
"""
import json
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

PROOF_DIR = Path.home() / "workspace" / "moonfactory-models-grid-proof"

DRIVER = r"""
import { createRequire } from 'module';
import { readFileSync, readdirSync, existsSync } from 'fs';
import { join } from 'path';
const require = createRequire(join(process.argv[3], '/'));
const { chromium } = require('playwright-core');
const DIR = process.argv[2];
const SHOTS = process.argv[4];
const CINEMATIC = process.argv[5];
const ASSERT = process.argv[7] === 'assert';
const TAG = process.argv[8];
const shell = readFileSync(join(DIR, 'shell.html'), 'utf8');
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
const MIME = { '.webp': 'image/webp', '.woff': 'font/woff', '.mjs': 'text/javascript', '.svg': 'image/svg+xml', '.png': 'image/png' };
const browser = await chromium.launch();
let failures = 0;
const bad = m => { failures++; console.log('VIOLATION ' + m); };
const ok = m => console.log('ok - ' + m);

async function wire(page, signedIn) {
  page.on('pageerror', () => {});
  await page.route('**/*', async route => {
    const url = new URL(route.request().url());
    const p = url.pathname;
    if (url.hostname === 'challenges.cloudflare.com') {
      if (p === '/turnstile/v0/api.js') return route.fulfill({ contentType: 'text/javascript', body: TS_STUB });
      return route.fulfill({ status: 404, body: '' });
    }
    if (p === '/' || p === '') return route.fulfill({ contentType: 'text/html', body: shell });
    if (p.startsWith('/cinematic/')) {
      const name = p.split('/').pop();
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
    if (p === '/pricing' || p === '/gallery' || p === '/library') {
      return route.fulfill({ contentType: 'text/html', body: '<html><body><h1>stub ' + p + '</h1></body></html>' });
    }
    return route.fulfill({ status: 404, body: '' });
  });
}

async function measure(page) {
  return page.evaluate(() => {
    const vw = window.innerWidth;
    const rail = document.querySelector('.models .showcase-rail');
    const cards = [...document.querySelectorAll('.models .showcase-rail .mcard2')];
    const rect = el => { const b = el.getBoundingClientRect();
      return { x: b.x, y: b.y + scrollY, w: b.width, h: b.height, right: b.right, bottom: b.bottom + scrollY }; };
    return {
      vw,
      docW: document.documentElement.scrollWidth,
      railCols: rail ? getComputedStyle(rail).gridTemplateColumns : null,
      rail: rail ? rect(rail) : null,
      cards: cards.map(c => ({
        name: (c.querySelector('.mcard2-name') || {}).textContent || '',
        r: rect(c),
        badges: [...c.querySelectorAll('.mbadge')].map(b => ({ t: b.textContent, r: rect(b) })),
      })),
    };
  });
}

function check(label, m) {
  console.log(label + ': vw=' + m.vw + ' docW=' + m.docW + ' cols=' + m.railCols + ' cards=' + m.cards.length);
  for (const c of m.cards) {
    console.log('  card ' + JSON.stringify(c.name) + ' x=' + c.r.x.toFixed(1) + ' w=' + c.r.w.toFixed(1)
      + ' right=' + c.r.right.toFixed(1));
  }
  if (m.docW > m.vw + 1) bad(label + ': page horizontal overflow, docW ' + m.docW + ' > vw ' + m.vw);
  for (const c of m.cards) {
    if (c.r.x < -1 || c.r.right > m.vw + 1)
      bad(label + ': card ' + c.name + ' outside viewport x=' + c.r.x.toFixed(1) + ' right=' + c.r.right.toFixed(1) + ' vw=' + m.vw);
    for (const b of c.badges) {
      if (b.r.x < c.r.x - 1 || b.r.right > c.r.right + 1)
        bad(label + ': badge ' + b.t + ' on ' + c.name + ' clipped by card: badge ' + b.r.x.toFixed(1) + '..' + b.r.right.toFixed(1)
          + ' card ' + c.r.x.toFixed(1) + '..' + c.r.right.toFixed(1));
      if (b.r.right > m.vw + 1)
        bad(label + ': badge ' + b.t + ' on ' + c.name + ' clipped by screen edge: right=' + b.r.right.toFixed(1) + ' vw=' + m.vw);
    }
  }
  for (let i = 0; i < m.cards.length; i++) {
    for (let j = i + 1; j < m.cards.length; j++) {
      const a = m.cards[i].r, b = m.cards[j].r;
      const ox = Math.min(a.right, b.right) - Math.max(a.x, b.x);
      const oy = Math.min(a.bottom, b.bottom) - Math.max(a.y, b.y);
      if (ox > 1 && oy > 1)
        bad(label + ': cards overlap: ' + m.cards[i].name + ' x ' + m.cards[j].name + ' by ' + ox.toFixed(1) + 'x' + oy.toFixed(1) + 'px');
    }
  }
}

const scenarios = [
  ['signed-in phone 390', 390, 844, true, true],
  ['signed-in phone 360', 360, 800, true, false],
  ['signed-in phone 430', 430, 932, true, false],
  ['guest phone 390', 390, 844, false, false],
  ['signed-in desktop 960', 960, 900, true, false],
  ['signed-in desktop 1440', 1440, 900, true, false],
];
for (const [label, w, h, signedIn, shot] of scenarios) {
  const page = await browser.newPage({ viewport: { width: w, height: h }, hasTouch: w <= 740 });
  await wire(page, signedIn);
  await page.goto('http://mf.local/', { waitUntil: 'domcontentloaded' });
  try {
    await page.waitForFunction(
      () => document.querySelectorAll('.models .showcase-rail .mcard2').length >= 4,
      { timeout: 20000 });
  } catch (e) {
    bad(label + ': Latest models cards never rendered');
    await page.close();
    continue;
  }
  await page.waitForTimeout(600);
  const m = await measure(page);
  check(label, m);
  if (shot) {
    const sec = page.locator('#models');
    await sec.scrollIntoViewIfNeeded();
    await page.waitForTimeout(400);
    await sec.screenshot({ path: join(SHOTS, TAG + '-390-signedin.png') });
    ok(label + ': section screenshot saved');
  }
  await page.close();
}
await browser.close();
if (ASSERT && failures) { console.log('MODELS GRID PROOF FAIL ' + failures + ' violations'); process.exit(1); }
console.log(failures ? ('MODELS GRID MEASURED ' + failures + ' violations') : 'MODELS GRID PROOF PASS');
"""


def main():
    node = shutil.which("node")
    if not node:
        print("FAIL node is not available")
        return 1
    assert_mode = "--assert" in sys.argv
    tag = "after" if assert_mode else "before"
    work = Path(tempfile.mkdtemp(prefix="mf-models-grid-"))
    (work / "shell.html").write_text(
        app._split_studio_shell(app.APP_HTML, app.APP_ETAG))
    for name, (body, _mt) in app._STUDIO_ASSETS.items():
        (work / name).write_bytes(body)
    (work / "config.json").write_text(msp.build_config())
    (work / "ts-stub.js").write_text(msp.TS_STUB_JS)
    PROOF_DIR.mkdir(parents=True, exist_ok=True)
    driver = work / "models_grid_driver.mjs"
    driver.write_text(DRIVER)
    run = subprocess.run(
        [node, str(driver), str(work), str(ROOT / "webtests"),
         str(PROOF_DIR), str(ROOT / "platform" / "cinematic"),
         str(work / "ts-stub.js"), "assert" if assert_mode else "report", tag],
        capture_output=True, text=True, timeout=600)
    out = run.stdout + run.stderr
    print(out.strip()[-6000:])
    if assert_mode and "MODELS GRID PROOF PASS" not in out:
        print("FAIL")
        return 1
    print(("PASS" if assert_mode else "REPORTED"), "models_grid_proof ->", PROOF_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
