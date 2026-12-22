"""Local checks for Soul 2.0 character training (2026-12-22).

Jack's call: wire Higgsfield's Soul ID training for the
soul2 lane and charge the customer exactly $2.50 per
character trained. Soul 2.0 takes no reference pictures;
a character rides a generation as its trained Higgsfield
custom reference (custom_reference_id), so before this
pass the lane could only ever run characterless and its
composer strip carried the prompt-only note.

These checks pin the wired state:

- pricing carries the training at $2.50 raw and a $2.50
  customer charge (SOUL2_TRAIN_*), the figure Jack set;
- the train endpoint exists with the Soul ID train's
  gates, charges exactly that $2.50 under the account
  lock before the submit, posts the documented body
  (name, model_version "v2", input_images as image_url
  objects) to /v1/custom-references, and refunds in full
  on any refusal, a 429 included;
- both documented auth shapes ride every
  custom-references call (_soul2_headers), the pair the
  live account verified on the read-only list call;
- a character record carries the Soul 2.0 training on
  its own fields (soul2_status, soul2_reference_id), the
  public shape exposes the status and the price, and the
  poller maps Higgsfield's states (completed, failed,
  and everything else still training);
- generation refuses an untrained pick in plain words
  in the shared quote/create read, stamps the reference
  id on the job, and the Higgsfield submit sends
  custom_reference_id with the strength inside (0, 1],
  never the strength alone;
- the composer gives Soul 2.0 the Characters chip and
  the settings group, the sheet offers the training with
  its price behind a confirm that names the charge, and
  the Library hub carries the same offer.

The Chromium journey drives the real mfx surface (the
served split shell and bundles built from this app.py,
only the user scoped APIs stubbed, the trained character
a local stub, labelled as such): Soul 2.0 picked, the
Characters sheet opened, the train confirm screenshotted
with the $2.50 charge visible, the train posted, and the
Character strength setting screenshotted with the trained
character picked. Screenshots land in
~/workspace/moonfactory-soul2-proof/.

Run:  mf-venv python scratch/check_soul2_training.py
"""
import ast
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))

SRC = (ROOT / "platform" / "app.py").read_text()
PRICING_SRC = (ROOT / "platform" / "pricing.py").read_text()
CTRL_SRC = (ROOT / "platform" / "controls.py").read_text()

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)
    return cond


TREE = ast.parse(SRC)


def func_src(name):
    for node in ast.walk(TREE):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and node.name == name:
            return ast.get_source_segment(SRC, node) or ""
    return ""


# ---------------------------------------------------------------
# Pricing: Jack's $2.50, raw and charged.
# ---------------------------------------------------------------
import pricing  # noqa: E402

check(getattr(pricing, "SOUL2_TRAIN_RAW_CENTS", None) == 250.0,
      "Soul 2.0 training raw cost drifted from Higgsfield's $2.50")
check(getattr(pricing, "SOUL2_TRAIN_CHARGE_CENTS", None) == 250,
      "the Soul 2.0 training charge drifted from Jack's $2.50")
check(getattr(pricing, "SOUL2_TRAIN_MODEL_VERSION", None) == "v2",
      "Soul 2.0 training must select model_version v2")

# ---------------------------------------------------------------
# Controls: the strength setting, documented band.
# ---------------------------------------------------------------
import controls  # noqa: E402

entry = controls.image_entry("soul2") or {}
records = {r["id"]: r for r in entry.get("controls") or ()}
strength = records.get("custom_reference_strength")
check(strength is not None,
      "soul2 carries no custom_reference_strength control")
if strength:
    check(strength.get("submit", {}).get("field")
          == "custom_reference_strength"
          and strength.get("submit", {}).get("builder") == "higgsfield",
          "the strength control does not submit to Higgsfield's field")
    check(strength.get("max") == 1 and strength.get("min", 0) > 0,
          "the strength band must sit inside (0, 1]: Higgsfield "
          "refuses 0 beside a reference")
    got = controls.validate_image(
        "soul2", {"controls": {"custom_reference_strength": 0.8}},
        {"size": "720p", "has_source": False,
         "has_references": False, "reference_count": 0})
    check(got.get("custom_reference_strength") == 0.8,
          "a valid strength does not validate")
    for bad in (0, 1.5):
        try:
            controls.validate_image(
                "soul2",
                {"controls": {"custom_reference_strength": bad}},
                {"size": "720p", "has_source": False,
                 "has_references": False, "reference_count": 0})
            check(False, f"strength {bad} validated outside its band")
        except controls.ControlError:
            pass

# ---------------------------------------------------------------
# Auth: both documented shapes, from the one helper.
# ---------------------------------------------------------------
import app  # noqa: E402

os.environ["HIGGSFIELD_API_KEY"] = "test-id:test-secret"
headers = app._soul2_headers() if hasattr(app, "_soul2_headers") else {}
check(headers.get("Authorization") == "Key test-id:test-secret",
      "_soul2_headers lost the Authorization Key shape")
check(headers.get("hf-api-key") == "test-id"
      and headers.get("hf-secret") == "test-secret",
      "_soul2_headers lost the hf-api-key / hf-secret shape")

# ---------------------------------------------------------------
# The poller: Higgsfield's states, mapped honestly.
# ---------------------------------------------------------------
import requests  # noqa: E402


class _Resp:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload


_real_get = requests.get
_poll = getattr(app, "_poll_soul2_training", None)
check(_poll is not None, "_poll_soul2_training is missing")
try:
    if _poll is not None:
        requests.get = lambda *a, **k: _Resp(200, {"status": "completed"})
        check(_poll({"soul2_reference_id": "ref-1"})[0] == "completed",
              "a completed Higgsfield training does not poll completed")
        requests.get = lambda *a, **k: _Resp(
            200, {"status": "failed", "fail_reason": "faces unclear"})
        state, reason = _poll({"soul2_reference_id": "ref-1"})
        check(state == "failed" and reason == "faces unclear",
              "a failed Higgsfield training does not poll failed "
              "with its reason")
        requests.get = lambda *a, **k: _Resp(200, {"status": "in_progress"})
        check(_poll({"soul2_reference_id": "ref-1"})[0] == "running",
              "an in-progress Higgsfield training does not poll running")
        requests.get = lambda *a, **k: _Resp(500, {})
        check(_poll({"soul2_reference_id": "ref-1"})[0] == "running",
              "an unreadable poll must answer running, never fail "
              "a live training")
        check(_poll({})[0] == "running",
              "a record with no reference id must poll running")
finally:
    requests.get = _real_get

# ---------------------------------------------------------------
# The train endpoint: gates, the charge, the body, refunds.
# ---------------------------------------------------------------
train_src = func_src("train_character_soul2")
check(bool(train_src), "the train-soul2 endpoint is missing")
check('"/api/characters/{character_id}/train-soul2"' in SRC,
      "the train-soul2 route is not registered")
for needle, msg in (
    ("SOUL2_TRAIN_CHARGE_CENTS", "Jack's $2.50 charge"),
    ("ceiling_allows", "the hard cost ceiling gate"),
    ("attempt_auto_reload", "the balance auto reload"),
    ("enforce_prompt_gate", "the prompt gate"),
    ('f"{HIGGSFIELD_BASE}/v1/custom-references"', "the create URL"),
    ("SOUL2_TRAIN_MODEL_VERSION", "model_version v2"),
    ('"input_images"', "the input_images body"),
    ('{"type": "image_url", "image_url": u}', "image_url objects"),
    ("_soul2_headers()", "the verified auth pair"),
    ('resp.status_code == 429', "the busy refusal"),
    ("Nothing was charged", "the plain busy message"),
    ("soul2_train_charge_cents", "the recorded charge"),
):
    check(needle in train_src,
          f"train-soul2 lost {msg} ({needle})")
check(train_src.count("save_user") >= 3,
      "train-soul2 must persist the claim, the refund, and "
      "the accepted id")

# ---------------------------------------------------------------
# Storage: the record and the public shape.
# ---------------------------------------------------------------
public_src = func_src("_public_character")
for needle in ("soul2_status", "has_soul2",
               "soul2_train_charge_cents"):
    check(needle in public_src,
          f"the public character shape lost {needle}")
check('"soul2_reference_id": None, "soul2_status": "none"' in SRC,
      "new characters do not start with a clean Soul 2.0 side")
refresh_src = func_src("_refresh_soul2_training")
check(bool(refresh_src), "_refresh_soul2_training is missing")
check("SOUL2_TRAIN_RAW_CENTS" in refresh_src
      and "soul2_train_charge_cents" in refresh_src,
      "the Soul 2.0 refresh must book the raw cost on "
      "completion and refund the charge on failure")
check("_refresh_soul2_training(user, c)" in SRC,
      "the character list read never refreshes Soul 2.0 trainings")
recon_src = func_src("reconcile_training_characters")
check("soul2_status" in recon_src and "_poll_soul2_training" in recon_src,
      "the hourly reconciler never settles Soul 2.0 trainings")
delete_src = func_src("delete_character")
check("custom-references" in delete_src and "requests.delete" in delete_src,
      "deleting a character no longer deletes its Soul 2.0 "
      "reference upstream")

# ---------------------------------------------------------------
# Generation: refuse untrained, stamp, submit the pair.
# ---------------------------------------------------------------
char_src = func_src("_image_character")
soul2_at = char_src.find('lane_id == SOUL2_IMAGE_LANE')
check(soul2_at >= 0, "_image_character has no soul2 branch")
if soul2_at >= 0:
    branch = char_src[soul2_at:soul2_at + 2200]
    check("train this character for Soul 2.0 first" in branch,
          "an untrained Soul 2.0 pick does not refuse in plain words")
    check('soul2_status") != "ready"' in branch
          or "soul2_status') != 'ready'" in branch
          or 'get("soul2_status") != "ready"' in branch,
          "the Soul 2.0 pick does not require a finished training")
check('"character_soul2_reference_id"' in SRC,
      "the image job never stamps the Soul 2.0 reference id")
submit_at = SRC.find('job.get("character_soul2_reference_id")')
check(submit_at >= 0, "the Higgsfield submit never reads the stamp")
if submit_at >= 0:
    branch = SRC[submit_at:submit_at + 1600]
    check('payload["custom_reference_id"]' in branch,
          "the submit does not send custom_reference_id")
    check('payload["custom_reference_strength"]' in branch
          and "max(0.05" in branch,
          "the submit does not hold the strength inside (0, 1]")
    check('payload.pop("custom_reference_strength", None)' in branch,
          "the strength can still ride a job with no character")

# ---------------------------------------------------------------
# Frontend: chip, group, offer, confirm, hub.
# ---------------------------------------------------------------
for needle, msg in (
    ("x.pid === 'soul_id' || x.pid === 'soul2'",
     "the strip chip gate or the settings group gate"),
    ("data-soul2-train=", "the sheet's train offer"),
    ("Train for Soul 2.0", "the train offer's words"),
    ("data-soul2-confirm=", "the train confirm button"),
    ("charged to your balance when it starts",
     "the confirm naming the charge"),
    ("If training fails, you are not charged",
     "the confirm naming the failure rule"),
    ("/train-soul2", "the frontend's train call"),
    ('id="lib-char-train-soul2"', "the hub's Soul 2.0 train button"),
    ("soul2TrainConfirm", "the confirm sheet"),
    ("soul2TrainStart", "the train starter"),
):
    check(needle in SRC, f"the frontend lost {msg} ({needle})")
check("mode === 1 && !rs.length && !charChip" in SRC,
      "the prompt-only note's gate changed: Soul 2.0 must "
      "escape it through the Characters chip, not a note edit")

# ---------------------------------------------------------------
# Journey: the real mfx surface in headless Chromium.
# ---------------------------------------------------------------
PROOF_DIR = Path.home() / "workspace" / "moonfactory-soul2-proof"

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
        "inputs": {"end_frame": True,
                   "references": ["images", "audios"]},
        "available": True}],
    "image_models": [{
        "id": "soul2", "label": "Soul 2.0",
        "tier": 1,
        "sizes": ["720p", "1080p", "1080p-16:9", "1080p-9:16",
                  "720p-16:9", "720p-9:16"],
        "size_labels": {},
        "paid_only": True, "free": False, "edit": False,
        "references": False, "references_required": False,
        "inputs": {},
        "control_fields": (controls.public_image("soul2")
                           .get("control_fields") or []),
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
// Two stubbed characters: Mara untrained, Juno trained
// (a local stub for the render proof, not a real
// Higgsfield training).
function character(o) {
  return Object.assign({
    description: '', voice: '', elements: [],
    sheet_image_job_id: null, sheet_video_job_id: null,
    train_status: 'none', has_lora: false, training_ready: true,
    soul2_status: 'none', has_soul2: false,
    soul2_training_ready: true, soul2_train_charge_cents: 250,
    created_at: 1766000000,
  }, o);
}
let CHARACTERS = [
  character({ id: 'char_mara', name: 'Mara', image_count: 6,
    hosted_count: 6 }),
  character({ id: 'char_juno', name: 'Juno', image_count: 8,
    hosted_count: 8, soul2_status: 'ready', has_soul2: true }),
];
const trainPosts = [];
const fail = m => { console.log('JOURNEY SOUL2 FAIL ' + m); process.exit(1); };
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
  if (p === '/api/characters' && route.request().method() === 'GET')
    return route.fulfill({ contentType: 'application/json', body: JSON.stringify({
      characters: CHARACTERS, paid_customer: true,
      limits: { characters: 5, images: 10, elements: 8 },
      voices: [], training_ready: true }) });
  const trainMatch = p.match(/^\/api\/characters\/([^/]+)\/train-soul2$/);
  if (trainMatch && route.request().method() === 'POST') {
    trainPosts.push(trainMatch[1]);
    const c = CHARACTERS.find(x => x.id === trainMatch[1]);
    if (c) c.soul2_status = 'training';
    return route.fulfill({ contentType: 'application/json',
      body: JSON.stringify(c || {}) });
  }
  if (p === '/api/images/quote' || p === '/api/jobs/quote')
    return route.fulfill({ contentType: 'application/json',
      body: JSON.stringify({ total_cents: 1, price_cents: 1, lines: [['Price', '$0.01']] }) });
  if (p === '/api/jobs') return route.fulfill({ contentType: 'application/json', body: JSON.stringify({ jobs: [], total_videos: 0, total_images: 0 }) });
  if (p.startsWith('/api/')) return route.fulfill({ contentType: 'application/json', body: '{}' });
  return route.fulfill({ status: 404, body: '' });
});
await page.goto('http://mf.local/', { waitUntil: 'domcontentloaded' });
await page.waitForSelector('.mfx-hero', { timeout: 30000 });
await page.waitForTimeout(3000);
// Image mode, then Soul 2.0 from the picker.
await page.locator('[data-action="mode:1"]').click();
await page.waitForTimeout(900);
await page.locator('.mfx-hero [data-action="model"]').first().click();
await page.waitForTimeout(600);
await page.fill('#query', 'Soul 2.0');
await page.waitForTimeout(600);
await page.locator('#results [data-action^="pick:"]').filter({ hasText: 'Soul 2.0' }).first().click();
await page.waitForTimeout(1000);
const chip = await page.locator('.mfx-hero [data-action="model"]').first().innerText();
if (!/Soul 2\.0/.test(chip)) fail('composer did not open on Soul 2.0 (chip: ' + chip + ')');
if (await page.locator('.mfx-hero #toolbar [data-action="source"]').count() !== 0)
  fail('Soul 2.0 shows an Add media button it cannot use');
const stripText = await page.locator('.mfx-hero #strip').innerText();
if (/Prompt only/.test(stripText))
  fail('Soul 2.0 strip still carries the prompt-only note: ' + stripText);
if (!/Characters/.test(stripText))
  fail('Soul 2.0 strip carries no Characters chip: ' + stripText);
// Open the Characters editor from the chip. The editor
// replaces the card; its fields render in #values.
await page.locator('.mfx-hero #strip [data-action="edit:Characters"]').click();
await page.waitForTimeout(1200);
const sheetText = await page.locator('#editor #values').innerText();
if (!/Train for Soul 2\.0/.test(sheetText))
  fail('the Characters editor offers no Soul 2.0 training: ' + sheetText.slice(0, 300));
if (!/Juno is trained for Soul 2\.0/.test(sheetText))
  fail('the trained character does not read ready: ' + sheetText.slice(0, 300));
// The confirm sheet names the charge before anything
// is spent.
await page.locator('#editor [data-soul2-train="char_mara"]').click();
await page.waitForTimeout(800);
const confirmText = await page.locator('#sheetBody').innerText();
if (!/\$2\.50/.test(confirmText) || !/charged to your balance/.test(confirmText))
  fail('the train confirm does not name the $2.50 charge: ' + confirmText.slice(0, 300));
await page.locator('#sheet').screenshot({ path: SHOTS + '/soul2-1-train-confirm.png' });
await page.locator('#sheetBody [data-soul2-confirm="char_mara"]').click();
await page.waitForTimeout(1200);
if (!trainPosts.includes('char_mara'))
  fail('confirming never posted the train: ' + JSON.stringify(trainPosts));
// Pick the trained character in the editor, then the
// strength setting renders on the Model tab.
await page.locator('#editor [data-char-toggle="char_juno"]').click();
await page.waitForTimeout(800);
await page.locator('#editor [data-action="edit:Model"]').click();
await page.waitForTimeout(800);
const settingsText = await page.locator('#editor #values').innerText().catch(() => '');
if (!/Character strength/.test(settingsText))
  fail('the Character strength setting never rendered: ' + settingsText.slice(0, 300));
await page.locator('#editor').screenshot({ path: SHOTS + '/soul2-2-strength-setting.png' });
if (errs.length) fail('page errors: ' + errs.join(' ; '));
console.log('JOURNEY SOUL2 PASS');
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
    work = Path(tempfile.mkdtemp(prefix="mf-soul2-"))
    (work / "shell.html").write_text(
        _mf_app._split_studio_shell(_mf_app.APP_HTML, _mf_app.APP_ETAG))
    for name, (body, _mt) in _mf_app._STUDIO_ASSETS.items():
        (work / name).write_bytes(body)
    (work / "config.json").write_text(json.dumps(FIXTURE_CONFIG))
    PROOF_DIR.mkdir(parents=True, exist_ok=True)
    driver = work / "journey.mjs"
    driver.write_text(JOURNEY_DRIVER)
    try:
        run = subprocess.run(
            [node, str(driver), str(work), str(ROOT / "webtests"),
             str(PROOF_DIR)],
            capture_output=True, text=True, timeout=300)
    except subprocess.TimeoutExpired:
        return "the Chromium journey timed out"
    out = run.stdout + run.stderr
    if "JOURNEY SOUL2 PASS" not in out:
        return "Chromium journey failed:\n" + out.strip()[-3000:]
    return ""


_j_err = _journey()
check(not _j_err, _j_err or "journey")

if failures:
    print("FAILURES:", len(failures))
    for f in failures:
        print(" -", f)
    sys.exit(1)
print("ALL CHECKS PASSED")
