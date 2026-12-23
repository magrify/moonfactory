"""Full flow proof for the guest phone backdrop
(Jack, 2026-12-22): the daytime photo covers the
whole hero flow with no empty black band, the lower
hero sits on fixed spacing that cannot stretch with
the window height (the stacked percent moves are
gone), and the Generate cloud is 14 percent
skinnier, centered, 4 percent of the card width
below the card.

Builds the served studio shell from this tree the
same way mobile_signedout_proof does, drives
headless Chromium at 390, 360 and 430 wide, measures
the flow in document coordinates (card, cloud,
pills, bot check, fine print, sky layer, hero), and
writes full page screenshots to
~/workspace/moonfactory-backdrop-proof/.

The Turnstile stand-in is the same one
mobile_signedout_proof uses, for the same reason:
this VM's egress proxy refuses Chromium's tunnel to
challenges.cloudflare.com.

Run:  python3 scratch/backdrop_fullflow_proof.py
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
sys.path.insert(0, str(ROOT / "scratch"))

import app  # noqa: E402
import mobile_signedout_proof as msp  # noqa: E402

PROOF_DIR = Path.home() / "workspace" / "moonfactory-backdrop-proof"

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
const config = readFileSync(join(DIR, 'config.json'), 'utf8');
const assets = {};
for (const f of readdirSync(DIR)) {
  if (f.endsWith('.js') || f.endsWith('.css')) {
    assets[f] = readFileSync(join(DIR, f));
  }
}
const TS_STUB = readFileSync(process.argv[6], 'utf8');
const MIME = { '.webp': 'image/webp', '.woff': 'font/woff', '.mjs': 'text/javascript', '.svg': 'image/svg+xml', '.png': 'image/png' };
const browser = await chromium.launch();
const fail = m => { console.log('BACKDROP FULLFLOW FAIL ' + m); process.exit(1); };

async function wire(page) {
  page.on('pageerror', e => console.log('pageerror: ' + e.message));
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
    if (p === '/api/me') return route.fulfill({ status: 401, contentType: 'application/json', body: '{"detail":"no"}' });
    if (p === '/api/jobs') return route.fulfill({ contentType: 'application/json', body: JSON.stringify({ jobs: [], total_videos: 0, total_images: 0 }) });
    if (p.startsWith('/api/')) return route.fulfill({ contentType: 'application/json', body: '{}' });
    return route.fulfill({ status: 404, body: '' });
  });
}

for (const w of [390, 360, 430]) {
  const page = await browser.newPage({ viewport: { width: w, height: 844 }, hasTouch: true });
  await wire(page);
  await page.goto('http://mf.local/', { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('body.mf-guest', { timeout: 30000 });
  await page.waitForTimeout(1800);
  // Same bot check wait as the signed out proof: poll
  // for the token, then fire the page's own load
  // trigger once if the render raced the harness.
  const readToken = () => page.evaluate(() => {
    const el = document.querySelector('#botcheck2 input[name="cf-turnstile-response"]');
    const box = document.querySelector('#botcheck2 [data-ts-stub]');
    return (el && el.value && box) ? el.value : '';
  }).catch(() => '');
  let token = '';
  for (let i = 0; i < 20 && !token; i++) {
    token = await readToken();
    if (!token) await page.waitForTimeout(750);
  }
  if (!token) {
    await page.evaluate(() => { if (typeof window.renderBotChecks === 'function') window.renderBotChecks(); }).catch(() => {});
    for (let i = 0; i < 20 && !token; i++) {
      token = await readToken();
      if (!token) await page.waitForTimeout(750);
    }
  }
  if (!token) fail(w + ': bot check produced no token');
  const m = await page.evaluate(() => {
    const r = s => { const e = document.querySelector(s); if (!e) return null;
      const b = e.getBoundingClientRect();
      return { top: b.top + scrollY, bottom: b.bottom + scrollY, width: b.width,
               cx: b.left + b.width / 2 }; };
    const composer = r('.mfx-hero .composer');
    const cloud = r('#toolbar .primary.generate');
    return { sky: r('.mf-sky'), hero: r('.mfx-hero'), composer, cloud,
      card: r('#mainCard'), extras: r('#extras'), bot: r('.mfx-botchecks'),
      value: r('#value-strip'),
      sw: document.documentElement.scrollWidth, iw: window.innerWidth,
      ih: window.innerHeight, docH: document.documentElement.scrollHeight };
  });
  m.tokenLen = token.length;
  console.log('MEASURE ' + w + ' ' + JSON.stringify(m));
  if (m.sw > m.iw) fail(w + ': page wider than the screen');
  if (!(m.sky.bottom >= m.hero.bottom - 2 && m.sky.bottom <= m.hero.bottom + 8))
    fail(w + ': sky does not end at the hero bottom: ' + JSON.stringify(m));
  if (!(m.sky.bottom >= m.value.bottom - 2))
    fail(w + ': sky does not cover the fine print: ' + JSON.stringify(m));
  if (Math.abs(m.cloud.width - 0.86 * m.card.width) > 2.5)
    fail(w + ': cloud is not 86 percent of the card width: ' + JSON.stringify(m));
  if (Math.abs(m.cloud.cx - m.composer.cx) > 1.5)
    fail(w + ': cloud is not centered on the card: ' + JSON.stringify(m));
  if (Math.abs((m.cloud.top - m.composer.bottom) - (1 + 0.04 * m.composer.width)) > 2.5)
    fail(w + ': cloud gap is not 1px plus 4 percent of the card width: ' + JSON.stringify(m));
  if (Math.abs((m.bot.top - m.extras.bottom) - 16) > 3)
    fail(w + ': pills to bot check gap is not a fixed 16px: ' + JSON.stringify(m));
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.waitForTimeout(400);
  await page.screenshot({ path: SHOTS + '/fullflow-' + w + '.png', fullPage: true });
  console.log('ok - ' + w + ' full page screenshot written');
  await page.close();
}
console.log('BACKDROP FULLFLOW PROOF PASS');
await browser.close();
"""


def main():
    node = shutil.which("node")
    if not node:
        print("FAIL node is not available")
        return 1
    work = Path(tempfile.mkdtemp(prefix="mf-backdrop-fullflow-"))
    (work / "shell.html").write_text(
        app._split_studio_shell(app.APP_HTML, app.APP_ETAG))
    for name, (body, _mt) in app._STUDIO_ASSETS.items():
        (work / name).write_bytes(body)
    (work / "config.json").write_text(msp.build_config())
    (work / "ts-stub.js").write_text(msp.TS_STUB_JS)
    PROOF_DIR.mkdir(parents=True, exist_ok=True)
    driver = work / "backdrop_fullflow_driver.mjs"
    driver.write_text(DRIVER)
    run = subprocess.run(
        [node, str(driver), str(work), str(ROOT / "webtests"),
         str(PROOF_DIR), str(ROOT / "platform" / "cinematic"),
         str(work / "ts-stub.js")],
        capture_output=True, text=True, timeout=600)
    out = run.stdout + run.stderr
    print(out.strip()[-5000:])
    if "BACKDROP FULLFLOW PROOF PASS" not in out:
        print("FAIL")
        return 1
    print("PASS backdrop_fullflow_proof ->", PROOF_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
