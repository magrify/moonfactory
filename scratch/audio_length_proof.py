"""Rendered proof for the audio length pass (Jack,
2026-12-22: "Audio still has no length thing").

Builds the served studio shell from this tree, feeds it a
config whose audio shelf and studio registry section are
built by the same code /api/config runs (pricing.AUDIO_LANES
+ controls.public_audio + registry.config_section), and
drives headless Chromium through the Audio settings of
three lanes:

- Open Suno: the duration control (Target length in
  seconds) must render in the Song group and accept a
  value.
- Sonilo Sound Effects: the duration control (Length in
  seconds) must render in the Sound group, and the value
  picked there must reach the /api/audio/quote request
  body, which is the same controls payload the create
  sends. The stubbed quote answers with the server bill's
  own figures (pinned against the real _audio_bill by
  check_audio_lanes): the picked price when a length
  rides, the maximum hold when none does, so the review
  sheet shows the quote moving with the pick.
- Seed Audio 1.5: fal's live schema for
  bytedance/seed-audio-1.5/text-to-audio (read 2026-12-22
  from fal's own OpenAPI document) carries no duration
  field, so no length control may appear in any group.

Run:  modal-venv python scratch/audio_length_proof.py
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
import registry  # noqa: E402

PROOF_DIR = Path.home() / "workspace" / "moonfactory-audio-length-proof"


def build_config():
    src = (ROOT / "scratch" / "check_studio_library_picker.py").read_text()
    m = re.search(r"FIXTURE_CONFIG_JSON = r'''(.*?)'''", src, re.S)
    assert m, "config fixture not found"
    cfg = json.loads(m.group(1))
    # The audio shelf, built exactly as the /api/config
    # route builds it (platform/app.py, the audio_models
    # list in config()).
    cfg["audio_models"] = [
        {"id": mid,
         "label": lane["label"],
         "kind": lane["kind"],
         "unit": lane["unit"],
         "paid_only": True,
         "free": False,
         "price_cents": (
             pricing.audio_lane_cap(mid)[1]
             if lane["unit"] == "output_second"
             else pricing.audio_lane_charge_cents(mid, 1.0)),
         "rate_cents": lane["raw_cents"]
         * pricing.FRONTIER_MIN_MARKUP,
         "max_output_seconds": lane.get("max_output_seconds"),
         "prompt_optional": bool(lane.get("prompt_optional")),
         "takes_lyrics": lane.get(
             "takes_lyrics", lane["kind"] == "music"),
         "prompt_label": lane.get("prompt_label") or (
             "Words to speak" if lane["kind"] == "speech"
             else "Describe the sound"
             if lane["kind"] == "scene"
             else "Style" if mid == "minimax_music2"
             else "Song idea"),
         **controls.public_audio(mid),
         "modes": registry.model_entry(mid)["modes"],
         "categories": registry.model_entry(mid)["categories"],
         "outputs": registry.model_entry(mid)["outputs"],
         "stem_kind": registry.model_entry(mid).get("stem_kind")}
        for mid, lane in pricing.AUDIO_LANES.items()
        if not lane.get("utility")
    ]
    cfg["studio"] = registry.config_section()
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
const QUOTE = JSON.parse(readFileSync(join(DIR, 'quote.json'), 'utf8'));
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
const fail = m => { console.log('AUDIO LENGTH PROOF FAIL ' + m); process.exit(1); };
const quotes = [];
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
  if (p === '/api/audio/quote') {
    let body = {};
    try { body = JSON.parse(route.request().postData() || '{}'); } catch (e) {}
    quotes.push(body);
    const picked = body.controls && body.controls.duration != null;
    return route.fulfill({ contentType: 'application/json', body: JSON.stringify({
      price_cents: picked ? QUOTE.picked : QUOTE.cap,
      hold: true, unit: 'output_second',
      controls: body.controls || {}, paid_only: true,
      ceiling_ok: true, balance_ok: true }) });
  }
  if (p === '/api/jobs') return route.fulfill({ contentType: 'application/json', body: JSON.stringify({ jobs: [], total_videos: 0, total_images: 0 }) });
  if (p.startsWith('/api/')) return route.fulfill({ contentType: 'application/json', body: '{}' });
  return route.fulfill({ status: 404, body: '' });
});
await page.goto('http://mf.local/', { waitUntil: 'domcontentloaded' });
await page.waitForSelector('.mfx-hero', { timeout: 30000 });
await page.waitForTimeout(2500);

async function pickModel(name) {
  await page.locator('[data-action="model"]').first().click();
  await page.waitForTimeout(900);
  const row = page.locator('#results .row', { hasText: name }).first();
  if (await row.count() !== 1) fail('picker row for ' + name + ' not found');
  await row.click();
  await page.waitForTimeout(900);
}
async function openGroup(group) {
  const ed = page.locator('#editor');
  if (await ed.isHidden().catch(() => true)) {
    await page.locator('[data-action="edit"]').first().click();
    await page.waitForTimeout(700);
  }
  const tab = page.locator('#editor [data-action="edit:' + group + '"]');
  if (await tab.count()) { await tab.first().click(); await page.waitForTimeout(500); }
}
async function findField(label) {
  // Fields paginate four to a page; walk the pages.
  for (let i = 0; i < 4; i++) {
    const input = page.locator('#editor #values input[data-field="' + label + '"]');
    if (await input.count() === 1) return { input, page: i + 1 };
    const more = page.locator('#editor [data-action="more"]');
    if (!await more.count()) break;
    await more.first().click();
    await page.waitForTimeout(400);
  }
  return null;
}
async function closeEditor() {
  const cancel = page.locator('#editor [data-action="cancel"]');
  if (await cancel.count()) { await cancel.first().click(); await page.waitForTimeout(400); }
}

// Audio mode.
await page.locator('[data-action="mode:2"]').first().click();
await page.waitForTimeout(1200);

// --- Open Suno: the duration control must render. ---
await pickModel('Open Suno');
await openGroup('Song');
const suno = await findField('Target length in seconds');
if (!suno) fail('Open Suno Song group shows no Target length field');
await suno.input.fill('120');
await page.waitForTimeout(300);
await page.locator('#editor').screenshot({ path: SHOTS + '/suno-duration.png' });
console.log('SUNO duration field on editor page ' + suno.page);
await closeEditor();

// --- Sonilo Sound Effects: duration renders and the
// picked value reaches the quote body. ---
await pickModel('Sonilo Sound Effects');
await openGroup('Sound');
const sonilo = await findField('Length in seconds');
if (!sonilo) fail('Sonilo Sound group shows no Length in seconds field');
await sonilo.input.fill('12.5');
await page.waitForTimeout(300);
await page.locator('#editor').screenshot({ path: SHOTS + '/sonilo-duration.png' });
const done = page.locator('#editor [data-action="done"]');
if (await done.count()) { await done.first().click(); await page.waitForTimeout(500); }
await page.locator('#prompt').fill('Heavy rain on a tin roof');
await page.waitForTimeout(300);
quotes.length = 0;
await page.locator('[data-action="generate"]').first().click();
await page.waitForTimeout(2500);
const q = quotes.find(b => b.audio_model === 'sonilo_text_sfx');
if (!q) fail('no sonilo quote request was sent');
if (!q.controls || Number(q.controls.duration) !== 12.5)
  fail('quote body carries no picked duration: ' + JSON.stringify(q.controls || {}));
console.log('SONILO quote body controls: ' + JSON.stringify(q.controls));
const sheet = page.locator('#sheet');
if (await sheet.count()) await sheet.screenshot({ path: SHOTS + '/sonilo-review.png' }).catch(() => {});
const closeBtn = page.locator('[data-action="close"]');
if (await closeBtn.count()) { await closeBtn.first().click(); await page.waitForTimeout(400); }
// Clear the pick and quote again: the body must carry no
// duration and the price must fall back to the maximum
// hold, so the two review sheets show the quote moving.
await openGroup('Sound');
const sonilo2 = await findField('Length in seconds');
if (!sonilo2) fail('Sonilo Length field vanished on reopen');
await sonilo2.input.fill('');
await page.waitForTimeout(300);
const done2 = page.locator('#editor [data-action="done"]');
if (await done2.count()) { await done2.first().click(); await page.waitForTimeout(500); }
quotes.length = 0;
await page.locator('[data-action="generate"]').first().click();
await page.waitForTimeout(2500);
const q2 = quotes.find(b => b.audio_model === 'sonilo_text_sfx');
if (!q2) fail('no second sonilo quote request was sent');
if (q2.controls && q2.controls.duration != null)
  fail('cleared pick still rides the quote body: ' + JSON.stringify(q2.controls));
console.log('SONILO unpicked quote body controls: ' + JSON.stringify(q2.controls || {}));
if (await sheet.count()) await sheet.screenshot({ path: SHOTS + '/sonilo-review-unpicked.png' }).catch(() => {});
if (await closeBtn.count()) { await closeBtn.first().click(); await page.waitForTimeout(400); }

// --- Seed Audio 1.5: fal's live schema has no duration
// field, so no group may offer one. ---
await pickModel('Seed Audio 1.5');
const tabs = await page.locator('#strip [data-action^="edit:"]').all();
let seedGroups = [];
for (const t of tabs) seedGroups.push(await t.getAttribute('data-action'));
await page.locator('[data-action="edit"]').first().click();
await page.waitForTimeout(700);
const tabNames = await page.locator('#editor [data-action^="edit:"]').evaluateAll(
  els => els.map(e => e.getAttribute('data-action')));
let seedText = '';
for (const name of tabNames) {
  await page.locator('#editor [data-action="' + name + '"]').first().click();
  await page.waitForTimeout(400);
  for (let i = 0; i < 4; i++) {
    seedText += await page.locator('#editor #values').innerText().catch(() => '');
    const more = page.locator('#editor [data-action="more"]');
    if (!await more.count()) break;
    await more.first().click();
    await page.waitForTimeout(300);
  }
}
if (/length|duration/i.test(seedText))
  fail('Seed Audio 1.5 settings offer a length control fal does not take: ' + seedText.slice(0, 300));
await page.locator('#editor').screenshot({ path: SHOTS + '/seed-audio-15-settings.png' });
await closeEditor();

if (errs.length) fail('page errors: ' + errs.join(' ; '));
console.log('AUDIO LENGTH PROOF PASS');
await browser.close();
"""


def main():
    node = shutil.which("node")
    if not node:
        print("FAIL node is not available")
        return 1
    work = Path(tempfile.mkdtemp(prefix="mf-audio-length-"))
    (work / "shell.html").write_text(
        app._split_studio_shell(app.APP_HTML, app.APP_ETAG))
    for name, (body, _mt) in app._STUDIO_ASSETS.items():
        (work / name).write_bytes(body)
    (work / "config.json").write_text(build_config())
    # The server bill's own figures for the Sonilo lane:
    # the charge at a 12.5 second pick and the maximum
    # hold with no pick. check_audio_lanes pins these
    # against the real _audio_bill.
    (work / "quote.json").write_text(json.dumps({
        "picked": pricing.audio_lane_charge_cents(
            "sonilo_text_sfx", 12.5),
        "cap": pricing.audio_lane_cap("sonilo_text_sfx")[1],
    }))
    PROOF_DIR.mkdir(parents=True, exist_ok=True)
    driver = work / "audio_length_driver.mjs"
    driver.write_text(DRIVER)
    run = subprocess.run(
        [node, str(driver), str(work), str(ROOT / "webtests"),
         str(PROOF_DIR)],
        capture_output=True, text=True, timeout=300)
    out = run.stdout + run.stderr
    print(out.strip()[-3000:])
    if "AUDIO LENGTH PROOF PASS" not in out:
        print("FAIL")
        return 1
    print("PASS audio_length_proof ->", PROOF_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
