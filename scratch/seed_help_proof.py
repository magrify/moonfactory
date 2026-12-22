"""Rendered proof for the self explaining Seed setting
(Jack, 2026-12-22). Builds the served studio shell from
this tree, feeds it the studio library picker's captured
config with the seed help swapped to the production text
from controls.py, opens the Seed panel in headless
Chromium, and pins the explanation and the Random
placeholder in the live DOM.

Run:  modal-venv python scratch/seed_help_proof.py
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

PROOF_DIR = Path.home() / "workspace" / "moonfactory-seed-proof"

SEED_HELP = ("Enter any number to lock the result. "
             "The same number with the same prompt and "
             "settings gives the same result again. "
             "Leave it blank and every run is random.")
prod = [r for entry in controls.VIDEO_CONTROLS.values()
        for r in entry.get("controls") or () if r.get("id") == "seed"]
assert prod and all(r.get("help") == SEED_HELP for r in prod), \
    "production seed help drifted from the proof text"

src = (ROOT / "scratch" / "check_studio_library_picker.py").read_text()
m = re.search(r"FIXTURE_CONFIG_JSON = r'''(.*?)'''", src, re.S)
assert m, "config fixture not found"
config = m.group(1)
assert "Leave it empty for a fresh result." in config
config = config.replace("Leave it empty for a fresh result.", SEED_HELP)
json.loads(config)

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
const fail = m => { console.log('SEED PROOF FAIL ' + m); process.exit(1); };
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1363, height: 936 } });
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
  if (p === '/api/jobs') return route.fulfill({ contentType: 'application/json', body: JSON.stringify({ jobs: [], total_videos: 0, total_images: 0 }) });
  if (p.startsWith('/api/')) return route.fulfill({ contentType: 'application/json', body: '{}' });
  return route.fulfill({ status: 404, body: '' });
});
await page.goto('http://mf.local/', { waitUntil: 'domcontentloaded' });
await page.waitForSelector('.mfx-hero', { timeout: 30000 });
await page.waitForTimeout(3000);
// Open the settings editor on the Seed group. The strip
// chip names the group; inside the editor the same
// action switches groups.
let opened = false;
const stripSeed = page.locator('.mfx-hero #strip [data-action="edit:Seed"]');
if (await stripSeed.count()) { await stripSeed.first().click(); opened = true; }
if (!opened) {
  const anyEdit = page.locator('.mfx-hero #strip [data-action^="edit:"]');
  if (await anyEdit.count()) {
    await anyEdit.first().click();
    await page.waitForTimeout(800);
    const tabSeed = page.locator('#editor [data-action="edit:Seed"]');
    if (await tabSeed.count()) { await tabSeed.first().click(); opened = true; }
  }
}
if (!opened) fail('the Seed settings group never opened');
await page.waitForTimeout(1000);
const values = await page.locator('#editor #values').innerText().catch(() => '');
if (!/Enter any number to lock the result/.test(values))
  fail('the Seed panel carries no explanation: ' + values.slice(0, 300));
if (!/same prompt and settings gives the same result again/.test(values))
  fail('the Seed explanation is incomplete: ' + values.slice(0, 300));
if (!/Leave it blank and every run is random/.test(values))
  fail('the Seed explanation drops the blank rule: ' + values.slice(0, 300));
const input = page.locator('#editor #values input[data-field="Seed"]');
if (await input.count() !== 1) fail('the Seed field is not a single input');
const ph = await input.getAttribute('placeholder');
if (ph !== 'Random') fail('the Seed placeholder reads ' + JSON.stringify(ph));
const val = await input.inputValue();
if (val !== '') fail('the Seed field should start empty, reads ' + JSON.stringify(val));
await page.locator('#editor').screenshot({ path: SHOTS + '/seed-panel.png' });
if (errs.length) fail('page errors: ' + errs.join(' ; '));
console.log('SEED PROOF PASS');
await browser.close();
"""


def main():
    node = shutil.which("node")
    if not node:
        print("FAIL node is not available")
        return 1
    work = Path(tempfile.mkdtemp(prefix="mf-seed-"))
    (work / "shell.html").write_text(
        app._split_studio_shell(app.APP_HTML, app.APP_ETAG))
    for name, (body, _mt) in app._STUDIO_ASSETS.items():
        (work / name).write_bytes(body)
    (work / "config.json").write_text(config)
    PROOF_DIR.mkdir(parents=True, exist_ok=True)
    driver = work / "seed_driver.mjs"
    driver.write_text(DRIVER)
    run = subprocess.run(
        [node, str(driver), str(work), str(ROOT / "webtests"),
         str(PROOF_DIR)],
        capture_output=True, text=True, timeout=300)
    out = run.stdout + run.stderr
    if "SEED PROOF PASS" not in out:
        print("FAIL")
        print(out.strip()[-3000:])
        return 1
    print("PASS seed_help_proof ->", PROOF_DIR / "seed-panel.png")
    return 0


if __name__ == "__main__":
    sys.exit(main())
