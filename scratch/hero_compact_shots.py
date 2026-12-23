"""Proof shots for the hero compact-stack fix: desktop shapes + narrow guest."""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))
sys.path.insert(0, str(ROOT / "scratch"))

import app  # noqa: E402
import desktop_composer_proof as dcp  # noqa: E402

SHOTS = Path.home() / "workspace" / "moonfactory-output-row-proof" / "desktop-compact"
SHOTS.mkdir(parents=True, exist_ok=True)

DRIVER = r"""
import { createRequire } from 'module';
import { readFileSync, readdirSync, existsSync } from 'fs';
import { join } from 'path';
const require = createRequire(join(process.argv[3], '/'));
const { chromium } = require('playwright-core');
const DIR = process.argv[2];
const SHOTS = process.argv[6];
const shell = readFileSync(join(DIR, 'shell.html'), 'utf8');
const config = readFileSync(join(DIR, 'config.json'), 'utf8');
const assets = {};
for (const f of readdirSync(DIR)) {
  if (f.endsWith('.js') || f.endsWith('.css')) assets[f] = readFileSync(join(DIR, f));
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
const TS_STUB = readFileSync(process.argv[4], 'utf8');
const MIME = { '.webp': 'image/webp', '.woff': 'font/woff', '.mjs': 'text/javascript', '.svg': 'image/svg+xml', '.png': 'image/png' };
const CINEMATIC = process.argv[5];
const browser = await chromium.launch();

async function wire(page, signedIn) {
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
    return route.fulfill({ status: 404, body: '' });
  });
}

async function render(w, h, signedIn, imageMode, name) {
  const page = await browser.newPage({ viewport: { width: w, height: h } });
  await wire(page, signedIn);
  await page.goto('http://mf.local/', { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('#toolbar .primary.generate', { timeout: 30000 });
  await page.waitForTimeout(700);
  if (imageMode) {
    await page.click('#modes button:nth-child(2)');
    await page.waitForTimeout(900);
  }
  await page.evaluate(() => {
    try { window.renderBotChecks && window.renderBotChecks(); } catch (e) {}
    window.scrollTo(0, 0);
  });
  await page.waitForTimeout(500);
  await page.screenshot({ path: SHOTS + '/' + name });
  console.log('shot ' + name);
  await page.close();
}

await render(960, 1450, true, true, 'signedin-960x1450.png');
await render(1440, 1450, true, false, 'signedin-1440x1450.png');
await render(700, 1450, false, true, 'guest-narrow-700x1450.png');
await browser.close();
console.log('SHOTS DONE');
"""


def main():
    node = shutil.which("node")
    work = Path(tempfile.mkdtemp(prefix="mf-hero-shots-"))
    (work / "shell.html").write_text(
        app._split_studio_shell(app.APP_HTML, app.APP_ETAG))
    for name, (body, _mt) in app._STUDIO_ASSETS.items():
        (work / name).write_bytes(body)
    (work / "config.json").write_text(dcp.build_config())
    (work / "ts-stub.js").write_text(dcp.TS_STUB_JS)
    driver = work / "shots_driver.mjs"
    driver.write_text(DRIVER)
    run = subprocess.run(
        [node, str(driver), str(work), str(ROOT / "webtests"),
         str(work / "ts-stub.js"), str(ROOT / "platform" / "cinematic"),
         str(SHOTS)],
        capture_output=True, text=True, timeout=600)
    print(run.stdout[-2000:])
    print(run.stderr[-1000:])
    return 0


if __name__ == "__main__":
    sys.exit(main())
