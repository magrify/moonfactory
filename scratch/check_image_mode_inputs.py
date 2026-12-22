"""Local checks for Image mode input support (fix, 2026-12-22).

Rule: in the studio's Image mode, a lane that takes
pictures must offer a working attach flow in the composer
(the + Add media sheet, the role chips, the Studio
library, device files, a pasted link), and a lane that
takes none must say so plainly instead of silently
omitting the control.

The defects this pins, all read off the served config and
the composer source on 2026-12-22:

1. The one edit lane (Qwen Edit) had NO attach control:
   roles() in Image mode only ever offered a Reference
   role, so the source picture its create requires could
   never be added and every create refused. roles() now
   offers the Start slot for an edit lane, the slot
   imageBody already sends as the source image.
2. GPT Image 2 declared 16 reference pictures in the
   controls registry while its wired ToAPIs route is
   generations only: the composer offered pictures, the
   create accepted them, and the submit refused them.
   The entry now declares no references, so config, UI
   and server agree; the family's reference support
   rides the VidLab GPT Image 2.5 lanes.
3. Every prompt-only image lane (Soul 2.0 in Jack's
   screenshot among them) silently omitted the attach
   control. The strip now carries a plain note for a
   lane with no slot and no character: "Prompt only.
   This model takes no added pictures."

Soul 2.0's own ending changed the same day (2026-12-22,
Jack's call): its characters now train on Higgsfield
for $2.50, so the lane carries the Characters chip and
the training offer instead of the note. The journey's
Soul 2.0 leg now pins that: no Add media button (the
lane still takes no pictures), the Characters chip
present, and the prompt-only note gone. The training
wiring itself is pinned by check_soul2_training.py.

The Chromium journey drives the real mfx surface (the
served split shell and bundles built from this app.py,
only the user scoped APIs stubbed) through all three:
Nano Banana Pro takes a Studio library picture as a
reference, Qwen Edit takes a device file as its source,
and Soul 2.0 shows the Characters chip with no attach
control. Screenshots land in
~/workspace/moonfactory-image-refs-proof/.

Run:  modal-venv python scratch/check_image_mode_inputs.py
"""
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
SRC = (ROOT / "platform" / "app.py").read_text()
CTRL = (ROOT / "platform" / "controls.py").read_text()

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)
    return cond


# ---------------------------------------------------------------
# Source pins: the roles, the note, the labels, the body.
# ---------------------------------------------------------------
check("if (x.edit) out.push({ name: 'Start', kind: 'image', max: 1 });"
      in SRC,
      "roles() no longer offers the Start slot to an edit lane in Image mode")
check("if (x.edit && s.start) body.source_image = urlOf(s.start);" in SRC,
      "imageBody no longer sends the Start slot as the source image")
check("Prompt only. This model takes no added pictures." in SRC,
      "the plain no-input note is gone from the strip")
check("mode === 1 && !rs.length && !charChip" in SRC,
      "the no-input note is no longer gated to slotless, characterless Image lanes")
check("n === 'Start' && mode === 1 ? 'Source' : n" in SRC,
      "the Start slot no longer reads Source in Image mode")
check("role === 'Start' && mode === 1 ? 'source image'" in SRC,
      "the Add media sheet no longer titles the image source slot plainly")
check(".mfx-hero #strip .mini.note" in SRC,
      "the no-input note lost its strip styling")

# ---------------------------------------------------------------
# Registry truth (the served config reads these entries):
# GPT Image 2's wired route takes no pictures; the lanes
# whose routes send them keep their caps.
# ---------------------------------------------------------------
sys.path.insert(0, str(ROOT / "platform"))
import controls as _controls  # noqa: E402


def _cap(lane):
    entry = _controls.image_entry(lane) or {}
    return int((entry.get("inputs") or {}).get("references") or 0)


check(_cap("gpt_image2") == 0,
      "gpt_image2 declares reference pictures its ToAPIs route cannot send")
check(_cap("gpt_image25_flare") == 16,
      "gpt_image25_flare lost the reference cap its VidLab route sends")
check(_cap("nano_banana_pro") == 14,
      "nano_banana_pro lost its reference cap")
check(_cap("soul2") == 0,
      "soul2 declares reference pictures its route cannot send")


# ---------------------------------------------------------------
# Node journey: roles() per lane shape, extracted from the
# real composer source.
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


parts = []
for name in ["imageRefCap", "roles"]:
    src = extract_fn(name)
    check(bool(src), "could not extract JS function " + name)
    parts.append(src)
JS = "\n".join(parts)

HARNESS = r"""
let mode = 1;
let _entry = {};
function entry() { return _entry; }
const fails = [];
const ok = (c, m) => { if (!c) fails.push(m); };
const names = rs => rs.map(r => r.name + ':' + r.kind + ':' + r.max).join(',');
// A prompt-only lane (Soul 2.0's served shape): no roles,
// so no attach control and the plain note's gate applies.
_entry = { pid: 'soul2', inputs: null, referencesBool: false };
ok(names(roles()) === '', 'soul2 shape offered a role: ' + names(roles()));
// The edit lane: the source slot, and nothing else.
_entry = { pid: 'qwen_edit_unc', edit: true, inputs: null,
  referencesBool: false };
ok(names(roles()) === 'Start:image:1',
   'edit lane roles wrong: ' + names(roles()));
// A reference lane: its full cap as one Reference role.
_entry = { pid: 'nano_banana_pro', inputs: { references: 14 },
  referencesBool: true };
ok(names(roles()) === 'Reference:image:14',
   'reference lane roles wrong: ' + names(roles()));
// A references-required lane reads the same.
_entry = { pid: 'kling21_image', inputs: { references: 4 },
  referencesBool: true, referencesRequired: true };
ok(names(roles()) === 'Reference:image:4',
   'required lane roles wrong: ' + names(roles()));
// Soul ID: no picture role (its character rides weights,
// offered by the Characters chip, not roles()).
_entry = { pid: 'soul_id', inputs: null, referencesBool: false };
ok(names(roles()) === '', 'soul_id offered a picture role');
// The house lane: no roles.
_entry = { pid: 'house', inputs: null, referencesBool: false };
ok(names(roles()) === '', 'house offered a role');
if (fails.length) {
  console.log('JOURNEY FAIL\n' + fails.join('\n'));
  process.exit(1);
}
console.log('JOURNEY PASS');
"""

with tempfile.NamedTemporaryFile(
        "w", suffix=".mjs", delete=False) as fh:
    fh.write(JS + "\n" + HARNESS)
    path = fh.name
run = subprocess.run(["node", path], capture_output=True, text=True,
                     timeout=120)
out = run.stdout + run.stderr
check("JOURNEY PASS" in out,
      "node roles journey failed:\n" + out.strip()[-2000:])


# ---------------------------------------------------------------
# Chromium journey: the real mfx surface, three lane shapes.
# ---------------------------------------------------------------
import json as _json
import os as _os
import shutil as _shutil

FIXTURE_CONFIG = {
    "turnstile_site_key": "", "oauth_providers": {},
    "pow_required": False, "pow_difficulty_bits": 0,
    "payments_mode": "live", "payments_configured": True,
    "crypto_payments_configured": False,
    "crypto_plan_configured": False,
    "default_model": "seedance", "clone_default_model": "kling26_motion",
    "house_lanes": {}, "start_image": {},
    "models": [{
        "id": "seedance", "label": "Seedance 2.5", "paid_only": True,
        "uncensored": False, "picker_class": "paid",
        "rate_cents_per_second": 7.663, "price_tier": 2,
        "audio": {"native_speech": True, "native_audio": True},
        "ref_caps": {"images": 30, "videos": 0, "audios": 10},
        "characters": True, "prompt_max_chars": 2000,
        "lengths": [5, 10], "resolutions": ["720p"],
        "resolution_labels": {}, "controls": {},
        "controls_version": 1, "control_fields": [],
        "inputs": {"end_frame": True, "references": ["images", "audios"]},
        "available": True}],
    "image_models": [
        {"id": "nano_banana_pro", "label": "Nano Banana Pro",
         "tier": 2, "sizes": ["1:1", "16:9", "9:16"], "size_labels": {},
         "paid_only": True, "free": False, "edit": False,
         "references": True, "references_required": False,
         "inputs": {"references": 14}, "control_fields": [],
         "prompt_max_chars": 20000, "uncensored": False,
         "price_cents": 10, "dynamic_quote_sizes": [],
         "tagline": "Google's Nano Banana Pro stills."},
        {"id": "qwen_edit_unc", "label": "Qwen Edit",
         "tier": 1, "sizes": ["1:1"], "size_labels": {},
         "paid_only": True, "free": False, "edit": True,
         "references": False, "references_required": False,
         "inputs": {}, "control_fields": [],
         "prompt_max_chars": 1000, "uncensored": True,
         "price_cents": 5, "dynamic_quote_sizes": [],
         "tagline": "Qwen image edits."},
        {"id": "soul2", "label": "Soul 2.0",
         "tier": 1, "sizes": ["1080p-1:1", "1080p-16:9", "1080p-9:16"],
         "size_labels": {},
         "paid_only": True, "free": False, "edit": False,
         "references": False, "references_required": False,
         "inputs": {}, "control_fields": [
             {"id": "seed", "type": "int", "label": "Seed",
              "optional": True, "min": 1, "max": 1000000,
              "group": "details"}],
         "prompt_max_chars": 1000, "uncensored": False,
         "price_cents": 1, "dynamic_quote_sizes": [],
         "tagline": "Soul 2.0 character images with a consistent face."}],
    "audio_models": [],
    "studio": {"registry_models": [], "workflows": [],
               "audio_categories": [], "chains": []},
    "provider_registry": {}, "draft_models": []}

JOURNEY_DRIVER = r"""
import { createRequire } from 'module';
import { readFileSync, readdirSync } from 'fs';
import { join } from 'path';
const require = createRequire(join(process.argv[3], '/'));
const { chromium } = require('playwright-core');
const DIR = process.argv[2];
const SHOTS = process.argv[4];
const PNGFILE = process.argv[5];
const shell = readFileSync(join(DIR, 'shell.html'), 'utf8');
const config = readFileSync(join(DIR, 'config.json'), 'utf8');
const assets = {};
for (const f of readdirSync(DIR)) {
  if (f.endsWith('.js') || f.endsWith('.css')) {
    assets[f] = readFileSync(join(DIR, f));
  }
}
const PNG = readFileSync(PNGFILE);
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
function job(o) {
  return Object.assign({
    id: 'x', lane: '', model: 'Clip', model_id: 'seedance',
    audio_model: '', image_model: '', image_size: '',
    duration_seconds: 5, resolution: '720p', prompt: '',
    user_prompt: '', camera_presets: [], camera_preset_ids: [],
    camera_look: {}, effect: null, effect_id: null, status: 'done',
    error: null, created_at: 1766000000, charged_cents: 100,
    included_cost_cents: 0, free_tier: false, has_file: true,
    has_gif: false, has_custom_audio: false, has_speech_script: false,
    voiceover_status: null, lipsync_status: null,
    word_check_status: null, word_check_listen_at: [],
    captions: false, captions_status: null, caption_style: null,
    lower_third_status: null, native_speech: false, kind: 'generation',
    extra_assets: [], in_gallery: false,
  }, o);
}
const JOBS = { jobs: [
  job({ id: 'job_portrait', kind: 'image', model: 'First frame',
    prompt: 'mfchar_85d4ca2a a smiling portrait photo, natural light, plain background',
    created_at: 1766100000 }),
], total_videos: 0, total_images: 1 };
const fail = m => { console.log('JOURNEY IMG FAIL ' + m); process.exit(1); };
const quoteBodies = [];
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
  if (p === '/api/jobs') return route.fulfill({ contentType: 'application/json', body: JSON.stringify(JOBS) });
  if (/^\/api\/jobs\/[^/]+\/file$/.test(p)) return route.fulfill({ contentType: 'image/png', body: PNG });
  if (p === '/api/images/quote') {
    quoteBodies.push(route.request().postData());
    return route.fulfill({ contentType: 'application/json',
      body: JSON.stringify({ price_cents: 100 }) });
  }
  if (p === '/api/characters') return route.fulfill({ contentType: 'application/json', body: JSON.stringify({ characters: [] }) });
  if (p.startsWith('/api/')) return route.fulfill({ contentType: 'application/json', body: '{}' });
  return route.fulfill({ status: 404, body: '' });
});
await page.goto('http://mf.local/', { waitUntil: 'domcontentloaded' });
await page.waitForSelector('.mfx-hero', { timeout: 30000 });
await page.waitForTimeout(3000);
const hero = page.locator('.mfx-hero');
// ---- Image mode on the default lane (Nano Banana Pro) ----
await page.locator('[data-action="mode:1"]').click();
await page.waitForTimeout(900);
const chip = await page.locator('.mfx-hero [data-action="model"]').first().innerText();
if (!/Nano Banana Pro/.test(chip)) fail('image mode did not open on Nano Banana Pro (chip: ' + chip + ')');
if (await page.locator('.mfx-hero #toolbar [data-action="source"]').count() !== 1)
  fail('reference lane shows no Add media (+) button in the toolbar');
if (await page.locator('.mfx-hero #strip [data-action="source:Reference"]').count() !== 1)
  fail('reference lane shows no Refs chip in the strip');
await hero.screenshot({ path: SHOTS + '/img-1-nano-attach-controls.png' });
// Pick the library portrait as the reference.
await page.locator('.mfx-hero #toolbar [data-action="source"]').click();
await page.waitForTimeout(500);
await page.locator('#sheetBody [data-action="assets"]').click();
await page.waitForTimeout(1200);
await page.locator('#sheetBody [data-action^="libjob:"]').filter({ hasText: 'smiling portrait' }).first().click();
await page.waitForTimeout(1500);
const landed = await page.evaluate(() => ({
  sheetOpen: document.querySelector('#sheet').open,
  refImg: [...document.querySelectorAll('.mfx-hero #strip img')]
    .some(i => (i.getAttribute('src') || '').includes('/api/jobs/job_portrait/file')),
}));
if (landed.sheetOpen || !landed.refImg)
  fail('the library pick did not land as a reference ' + JSON.stringify(landed));
await hero.screenshot({ path: SHOTS + '/img-2-nano-reference-landed.png' });
// Its quote carries the reference count.
await page.fill('#prompt', 'a red barn at dawn');
await page.locator('.mfx-hero [data-action="generate"]').first().click();
for (let i = 0; i < 24 && !quoteBodies.length; i++) await page.waitForTimeout(500);
if (!quoteBodies.length) fail('no image quote was requested for the reference lane');
let qb = {};
try { qb = JSON.parse(quoteBodies[quoteBodies.length - 1] || '{}'); } catch (e) {}
if (qb.reference_count !== 1)
  fail('the reference quote carried reference_count ' + qb.reference_count);
await page.locator('#sheet [data-action="close"]').click();
await page.waitForTimeout(400);
// ---- The edit lane (Qwen Edit): the source slot ----
await page.locator('.mfx-hero [data-action="model"]').click();
await page.waitForTimeout(600);
await page.fill('#query', 'Qwen Edit');
await page.waitForTimeout(600);
await page.locator('#results [data-action^="pick:"]').filter({ hasText: 'Qwen Edit' }).first().click();
await page.waitForTimeout(900);
if (await page.locator('.mfx-hero #strip [data-action="source:Start"]').count() !== 1)
  fail('edit lane shows no Source chip in the strip');
if (await page.locator('.mfx-hero #toolbar [data-action="source"]').count() !== 1)
  fail('edit lane shows no Add media (+) button in the toolbar');
await page.locator('.mfx-hero #strip [data-action="source:Start"]').click();
await page.waitForTimeout(500);
const sheetTitle = await page.locator('#sheetTitle').innerText();
if (!/source image/i.test(sheetTitle))
  fail('the source sheet is titled "' + sheetTitle + '"');
const chooserP = page.waitForEvent('filechooser', { timeout: 10000 });
await page.locator('#sheetBody [data-action="browse"]').click();
const chooser = await chooserP;
await chooser.setFiles(PNGFILE);
await page.waitForTimeout(1500);
const srcLanded = await page.evaluate(() => ({
  sheetOpen: document.querySelector('#sheet').open,
  srcImg: [...document.querySelectorAll('.mfx-hero #strip .mini.filled img')].length > 0,
  srcLabel: [...document.querySelectorAll('.mfx-hero #strip .mini.filled')]
    .map(b => b.textContent.trim()).join(' '),
}));
if (srcLanded.sheetOpen || !srcLanded.srcImg || !/Source/.test(srcLanded.srcLabel))
  fail('the device file did not land as the edit source ' + JSON.stringify(srcLanded));
await hero.screenshot({ path: SHOTS + '/img-3-edit-source-landed.png' });
// Generate reaches review (the source validation passes).
quoteBodies.length = 0;
await page.fill('#prompt', 'make it sunset');
await page.locator('.mfx-hero [data-action="generate"]').first().click();
for (let i = 0; i < 24 && !quoteBodies.length; i++) await page.waitForTimeout(500);
if (!quoteBodies.length) fail('the edit lane never reached its quote with a source attached');
const reviewText = await page.locator('#sheetBody').innerText().catch(() => '');
if (/Add the image you want edited first/.test(reviewText))
  fail('review still asks for the edit source after it was attached');
await page.locator('#sheet [data-action="close"]').click();
await page.waitForTimeout(400);
// ---- Soul 2.0: no picture slot, but the Characters
// chip rides it now (2026-12-22): a character trained
// for Soul 2.0 is picked there, and training is offered
// there, so the prompt-only note no longer applies.
await page.locator('.mfx-hero [data-action="model"]').click();
await page.waitForTimeout(600);
await page.fill('#query', 'Soul 2.0');
await page.waitForTimeout(600);
await page.locator('#results [data-action^="pick:"]').filter({ hasText: 'Soul 2.0' }).first().click();
await page.waitForTimeout(900);
if (await page.locator('.mfx-hero #toolbar [data-action="source"]').count() !== 0)
  fail('Soul 2.0 shows an Add media button it cannot use');
const stripText = await page.locator('.mfx-hero #strip').innerText();
if (/Prompt only\. This model takes no added pictures\./.test(stripText))
  fail('Soul 2.0 strip still carries the prompt-only note: ' + stripText);
if (!/Characters/.test(stripText))
  fail('Soul 2.0 strip does not carry the Characters chip: ' + stripText);
await hero.screenshot({ path: SHOTS + '/img-4-soul2-characters.png' });
if (errs.length) fail('page errors: ' + errs.join(' ; '));
console.log('JOURNEY IMG PASS');
await browser.close();
"""

PROOF_DIR = Path.home() / "workspace" / "moonfactory-image-refs-proof"


def _journey_img():
    node = _shutil.which("node")
    if not node:
        return "node is not available for the Chromium journey"
    try:
        sys.path.insert(0, str(ROOT / "platform"))
        import app as _mf_app
    except Exception as e:  # noqa: BLE001
        return "could not import platform/app.py: %s" % e
    work = Path(tempfile.mkdtemp(prefix="mf-imginputs-"))
    (work / "shell.html").write_text(
        _mf_app._split_studio_shell(_mf_app.APP_HTML, _mf_app.APP_ETAG))
    for name, (body, _mt) in _mf_app._STUDIO_ASSETS.items():
        (work / name).write_bytes(body)
    (work / "config.json").write_text(_json.dumps(FIXTURE_CONFIG))
    import base64 as _b64
    png = _b64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8"
        "z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
    (work / "pixel.png").write_bytes(png)
    PROOF_DIR.mkdir(parents=True, exist_ok=True)
    driver = work / "journey_img.mjs"
    driver.write_text(JOURNEY_DRIVER)
    try:
        run = subprocess.run(
            [node, str(driver), str(work), str(ROOT / "webtests"),
             str(PROOF_DIR), str(work / "pixel.png")],
            capture_output=True, text=True, timeout=300)
    except subprocess.TimeoutExpired:
        return "the Chromium journey timed out"
    out = run.stdout + run.stderr
    if "JOURNEY IMG PASS" not in out:
        return "Chromium journey failed:\n" + out.strip()[-3000:]
    return ""


_img_err = _journey_img()
check(not _img_err, _img_err or "journey IMG")

if failures:
    print("FAILURES:", len(failures))
    for f in failures:
        print(" -", f)
    sys.exit(1)
print("ALL CHECKS PASSED")
