"""Local checks for the composer's Studio library picker
(fix, 2026-12-22).

Rule: the Add media sheet's Studio library row must open
the signed in user's own Moonfactory library — the finished
jobs behind GET /api/jobs, the same owner scoped list the
Library page reads — and picking one must land it as the
selected frame media for the slot being filled (Start, End,
or a reference role), with a data URL the create body can
carry, exactly like a file picked from this device.

The defect this pins: studioLibrary used to list only
libraryFiles, the files added from this device in the
current session, so generated library media never appeared
and the button looked dead.

No Modal calls, no network: the endpoint's existence is
pinned in source, and the sheet, the job filtering, the
pick, and the landing run in node against the real composer
functions extracted from app.py, with fixture jobs and
stubbed data providers (the pattern check_library_recent
uses).

Journey C (2026-12-22, second regression): the node
journeys above passed while the pick still failed on the
live site, twice. The live defect was timing, not logic:
pickStudioJob fetched the job's whole file BEFORE
landing anything, and on the live service that read —
one web container, queued behind the sheet's own
thumbnail loads on the same file endpoint — took longer
than any click-through waits, so the sheet sat open with
nothing attached and no message: a dead click. Journey C
drives the real mfx surface in headless Chromium (the
served split shell and bundles built from this app.py,
only the user scoped APIs stubbed, the file endpoint
answering after a six second delay) and pins the fixed
behavior: the pick lands at once on the job's file URL,
and Generate's review still carries the frame's bytes,
because review() awaits the background load before the
create body is built.

Run:  modal-venv python scratch/check_studio_library_picker.py
"""
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
SRC = (ROOT / "platform" / "app.py").read_text()

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)
    return cond


# ---------------------------------------------------------------
# Source pins: the row, the wiring, the endpoint.
# ---------------------------------------------------------------
check("btn('assets', ic('shelf') + 'Studio library', 'row')" in SRC,
      "the Add media sheet lost its Studio library row")
check("case 'assets': studioLibrary(); break;" in SRC,
      "the Studio library row no longer opens the sheet")
check("case 'libjob':" in SRC and "pickStudioJob(j)" in SRC,
      "the libjob pick action is not wired in mfxAction")
check("mfxAction(...t.action.split(':'))" in SRC,
      "the delegated click dispatch into mfxAction is gone")
# The 2026-12-22 real-browser regression pins: the pick's
# role resolution and the generic sheet's filter must be
# the one compatibility rule (studioRoleFor, built on
# matchesKind), never a kind-equality search that leaves
# listed rows unpickable on lanes without a matching role.
check("function studioRoleFor(kind, name)" in SRC,
      "studioRoleFor (the shared pick compatibility rule) is gone")
check("const role = pickRole || studioRoleFor(kind, studioJobName(j));"
      in SRC,
      "pickStudioJob no longer resolves its role via studioRoleFor")
check("jobs = jobs.filter(j => studioRoleFor(studioJobKind(j),"
      in SRC,
      "the generic sheet no longer filters its list via studioRoleFor")
check("await api('/api/jobs')" in SRC,
      "studioLibrary does not read the user's jobs from /api/jobs")
# The 2026-12-22 live regression pins (second pass): the
# pick must land on the job's file URL at once and load
# the bytes in the background (hydrateLibraryItem), never
# block the landing on the file fetch; review() must
# await any item still loading before the create body
# reads its data URL.
check("function hydrateLibraryItem(item)" in SRC,
      "hydrateLibraryItem (the background byte load) is gone")
check("if (!await hydrateLibraryItems())" in SRC,
      "review() no longer awaits library hydration before building the create body")
check('@web.get("/api/jobs")' in SRC and "def list_jobs_core" in SRC,
      "the owner scoped /api/jobs list behind the Library page is gone")
check("def list_jobs(" in SRC and "require_user" in SRC,
      "/api/jobs no longer requires the signed in user")


def extract_fn(name):
    """Brace-match one top level JS function out of the
    composer source."""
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


def extract_line(marker):
    at = SRC.find(marker)
    if at < 0:
        return ""
    end = SRC.find("\n", at)
    return SRC[at:end]


FNS = ["token", "roleKind", "allItems", "currentItems",
       "addItem", "matchesKind", "studioJobKind", "studioJobName",
       "studioRoleFor", "studioLibrary", "loadStudioJobs",
       "hydrateLibraryItem", "pickStudioJob", "b64Of"]
def extract_stmt(marker):
    at = SRC.find(marker)
    if at < 0:
        return ""
    end = SRC.find(";\n", at)
    return SRC[at:end + 1] if end >= 0 else ""


parts = [extract_line("const btn = (a, t"), extract_stmt("const esc =")]
for name in FNS:
    src = extract_fn(name)
    check(bool(src), "could not extract JS function " + name)
    parts.append(src)
JS = "\n".join(parts)

# The pick's own body must not go back to blocking the
# landing on the file fetch (the live dead click): no
# awaited fetch inside pickStudioJob, and the background
# hydration is kicked off after the item lands.
_pick_body = extract_fn("pickStudioJob")
check("await fetch(" not in _pick_body,
      "pickStudioJob awaits the file fetch before landing again (the live dead click)")
check("hydrateLibraryItem(item);" in _pick_body,
      "pickStudioJob no longer starts the background byte load after landing")

HARNESS = r"""
// ---- stubs: data providers and DOM seams only ----
const ic = () => '';
let sheet = { open: false, title: '', html: '' };
function $(q) {
  if (q === '#sheet') return { get open() { return sheet.open; } };
  if (q === '#sheetTitle') return { get textContent() { return sheet.title; } };
  return null;
}
function openSheet(title, html) {
  sheet.title = title; sheet.html = html; sheet.open = true;
}
function closeSheet() { sheet.open = false; }
let toasts = [], draws = 0;
function toast(t) { toasts.push(t); }
function draw() { draws++; }
let s = { start: null, end: null, files: [], values: {}, raw: {} };
let pickRole = '';
let libraryFiles = [];
let studioJobs = [];
let studioSheetSeq = 0;
function roles() {
  // The default lane's real role shape (Seedance 2.5 in
  // the served config: Start/End/Reference are image
  // roles, Audio is an audio role, and there is NO video
  // role — ref_caps.videos is 0). The 2026-12-22 browser
  // failure lived exactly here: a stub with a Video role
  // hid it.
  return [
    { name: 'Start', kind: 'image', max: 1 },
    { name: 'End', kind: 'image', max: 1 },
    { name: 'Reference', kind: 'image', max: 4, plural: 'images' },
    { name: 'Audio', kind: 'audio', max: 10, plural: 'audios' },
  ];
}
function entry() { return {}; }
const FIXTURE = { jobs: [
  { id: 'jobvid1', kind: 'seedance', status: 'done',
    model: 'Seedance 2.5', prompt: 'waves on a beach' },
  { id: 'jobimg1', kind: 'image', status: 'done',
    model: 'First frame', prompt: 'a red barn at dawn' },
  { id: 'jobaud1', kind: 'audio', status: 'done',
    model: 'ElevenLabs v3', prompt: 'a calm narrator' },
  { id: 'jobrun1', kind: 'image', status: 'running',
    model: 'First frame', prompt: 'not ready yet' },
], total_videos: 1, total_images: 2 };
async function api(path) {
  if (path === '/api/jobs') return FIXTURE;
  throw new Error('nope');
}
async function fetch(url) {
  return { ok: true, blob: async () => ({ fake: url }) };
}
class FileReader {
  readAsDataURL(blob) {
    this.result = 'data:image/png;base64,QUJD';
    queueMicrotask(() => this.onload && this.onload());
  }
}
// ---- the journey ----
const fails = [];
const ok = (c, m) => { if (!c) fails.push(m); };
const flush = async () => {
  for (let i = 0; i < 8; i++) await new Promise(r => setImmediate(r));
};
(async () => {
  // Open the sheet for the Start frame slot, as the Add
  // media sheet's Studio library row does (case 'assets').
  pickRole = 'Start';
  studioLibrary();
  ok(sheet.open && sheet.title === 'Studio library',
     'sheet did not open as Studio library');
  ok(sheet.html.includes('Loading your library'),
     'sheet did not show its loading state');
  await flush();
  // The finished image job is offered; the video job is
  // filtered out by the Start slot's kind, and the still
  // running image job is filtered out by its status.
  ok(sheet.html.includes('libjob:'), 'no library job row rendered');
  ok(sheet.html.includes('a red barn at dawn'),
     'the finished image job is not listed');
  ok(!sheet.html.includes('waves on a beach'),
     'a video job was offered for an image frame slot');
  ok(!sheet.html.includes('not ready yet'),
     'an unfinished job was offered');
  ok(studioJobs.length === 1 && studioJobs[0].id === 'jobimg1',
     'studioJobs does not hold exactly the fitting done job');
  // Pick it, as the libjob action does.
  await pickStudioJob(studioJobs[0]);
  await flush();
  ok(s.start && s.start.role === 'Start',
     'the pick did not land as the Start frame');
  ok(s.start && s.start.url === '/api/jobs/jobimg1/file',
     'the landed item does not point at the job file');
  ok(s.start && b64Of(s.start) === 'QUJD',
     'the landed item carries no submittable image data');
  ok(!sheet.open, 'the sheet stayed open after the pick');
  // The same pick fills the End slot when that is the role.
  s = { start: null, end: null, files: [], values: {}, raw: {} };
  pickRole = 'End';
  studioLibrary();
  await flush();
  await pickStudioJob(studioJobs[0]);
  await flush();
  ok(s.end && s.end.role === 'End' && !s.start,
     'the pick did not land as the End frame');
  // Journey B — the generic Add media entry (no preset
  // role), the path the real browser click-through took
  // on 2026-12-22. On the default lane's role shape the
  // finished video fits no slot: it must not be listed as
  // a pickable row at all (on the old code it was listed,
  // and its pick only toasted and died). The image and
  // audio jobs are listed, and picking each through the
  // rendered row's own data-action index lands it in its
  // slot.
  s = { start: null, end: null, files: [], values: {}, raw: {} };
  pickRole = '';
  studioLibrary();
  await flush();
  ok(!sheet.html.includes('waves on a beach'),
     'generic sheet lists a video no slot on this lane can take');
  ok(sheet.html.includes('a red barn at dawn')
     && sheet.html.includes('a calm narrator'),
     'generic sheet lost a pickable image or audio job');
  ok(studioJobs.length === 2
     && studioJobs.every(j => j.kind !== 'seedance'),
     'studioJobs holds an unpickable job in the generic sheet');
  const rowFor = txt => {
    const m = sheet.html.match(
      new RegExp('data-action="libjob:(\\d+)"[^>]*>(?:(?!</button>).)*'
        + txt.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')));
    return m ? Number(m[1]) : -1;
  };
  const imgK = rowFor('a red barn at dawn');
  ok(imgK >= 0 && studioJobs[imgK] && studioJobs[imgK].id === 'jobimg1',
     'the rendered image row does not map to the image job');
  await pickStudioJob(studioJobs[imgK]);
  await flush();
  ok(s.start && s.start.role === 'Start',
     'generic pick of the image job did not land as Start');
  ok(!sheet.open, 'the sheet stayed open after the generic image pick');
  s = { start: null, end: null, files: [], values: {}, raw: {} };
  studioLibrary();
  await flush();
  const audK = rowFor('a calm narrator');
  ok(audK >= 0 && studioJobs[audK] && studioJobs[audK].id === 'jobaud1',
     'the rendered audio row does not map to the audio job');
  await pickStudioJob(studioJobs[audK]);
  await flush();
  ok(s.files.length === 1 && s.files[0].role === 'Audio',
     'generic pick of the audio job did not land in the Audio role');
  ok(!sheet.open, 'the sheet stayed open after the generic audio pick');
  if (fails.length) {
    console.log('JOURNEY FAIL\n' + fails.join('\n'));
    process.exit(1);
  }
  console.log('JOURNEY PASS');
})().catch(e => { console.log('JOURNEY ERROR ' + e.stack); process.exit(1); });
"""

with tempfile.NamedTemporaryFile(
        "w", suffix=".mjs", delete=False) as fh:
    fh.write(JS + "\n" + HARNESS)
    path = fh.name
run = subprocess.run(["node", path], capture_output=True, text=True,
                     timeout=120)
out = run.stdout + run.stderr
check("JOURNEY PASS" in out,
      "node journey failed:\n" + out.strip()[-3000:])


# ---------------------------------------------------------------
# Journey C: the real mfx surface in headless Chromium.
# The served split shell and bundles are built from this
# app.py in process; only the user scoped APIs are stubbed
# (records in the real public_job shape, the config fixture
# carrying the real Seedance 2.5 entry), and the job file
# endpoint answers after a six second delay — the live
# condition under which the pick used to look dead. The
# pick must land at once, and Generate's review quote must
# still carry the frame's bytes.
# ---------------------------------------------------------------
import json as _json
import os as _os
import shutil as _shutil

FIXTURE_CONFIG_JSON = r'''{"turnstile_site_key": "", "oauth_providers": {}, "pow_required": false, "pow_difficulty_bits": 0, "payments_mode": "live", "payments_configured": true, "crypto_payments_configured": false, "crypto_plan_configured": false, "default_model": "seedance", "clone_default_model": "kling26_motion", "house_lanes": {}, "start_image": {}, "image_models": [], "audio_models": [], "effects": {}, "models": [{"id": "seedance", "label": "Seedance 2.5", "paid_only": true, "uncensored": false, "picker_class": "paid", "rate_cents_per_second": 7.663, "price_tier": 2, "audio": {"native_speech": true, "native_audio": true}, "ref_caps": {"images": 30, "videos": 0, "audios": 10}, "characters": true, "prompt_max_chars": 2000, "ref_video_seconds_cap": 30.0, "clone_adaptation": "frames", "lengths": [4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 45, 60, 90, 120], "length_options": {"480p": {"text": [4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 45, 60, 90, 120], "image": [4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 45, 60, 90, 120], "reference": [4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 45, 60, 90, 120]}, "720p": {"text": [4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 45, 60, 90, 120], "image": [4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 45, 60, 90, 120], "reference": [4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 45, 60, 90, 120]}, "1080p": {"text": [4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 45, 60, 90, 120], "image": [4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 45, 60, 90, 120], "reference": [4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 45, 60, 90, 120]}, "4K": {"text": [4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 45, 60, 90, 120], "image": [4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 45, 60, 90, 120], "reference": [4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 45, 60, 90, 120]}}, "resolutions": ["480p", "720p", "1080p", "4K"], "resolution_labels": {}, "controls": {}, "controls_version": 1, "control_fields": [{"id": "seed", "type": "int", "label": "Seed", "help": "Leave it empty for a fresh result.", "optional": true, "min": 0, "group": "details"}], "inputs": {"end_frame": true, "references": ["images", "audios"]}, "available": true, "tagline": "ByteDance's Seedance 2.5. Cinematic clips with native sound.", "registry": {"lane": "seedance", "category": "video", "state": null, "modes": ["image", "reference", "text", "video"], "source": "provider_registry"}}], "studio": {"registry_models": [], "workflows": [], "audio_categories": [], "chains": []}, "provider_registry": {}, "draft_models": []}'''

JOURNEY_C_DRIVER = r"""
import { createRequire } from 'module';
import { readFileSync, readdirSync } from 'fs';
import { join } from 'path';
const require = createRequire(join(process.argv[3], '/'));
const { chromium } = require('playwright-core');
const DIR = process.argv[2];
const shell = readFileSync(join(DIR, 'shell.html'), 'utf8');
const config = readFileSync(join(DIR, 'config.json'), 'utf8');
const assets = {};
for (const f of readdirSync(DIR)) {
  if (f.endsWith('.js') || f.endsWith('.css')) {
    assets[f] = readFileSync(join(DIR, f));
  }
}
const PNG = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==',
  'base64');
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
  job({ id: 'job_barn', kind: 'image', model: 'First frame',
    prompt: 'a red barn beside a calm lake at dawn, soft light',
    created_at: 1766090000 }),
  job({ id: 'job_vid1', kind: 'generation', model: 'Seedance 2.5',
    prompt: 'waves rolling onto a beach at sunrise',
    created_at: 1766050000 }),
  job({ id: 'job_aud1', kind: 'audio', model: 'ElevenLabs v3',
    audio_model: 'elevenlabs_v3', prompt: 'a calm narrator voice',
    created_at: 1766020000 }),
], total_videos: 1, total_images: 2 };
const fail = m => { console.log('JOURNEY C FAIL ' + m); process.exit(1); };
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
  if (/^\/api\/jobs\/[^/]+\/file$/.test(p)) {
    await new Promise(r => setTimeout(r, 6000));
    return route.fulfill({ contentType: 'image/png', body: PNG });
  }
  if (p === '/api/jobs/quote') {
    quoteBodies.push(route.request().postData());
    return route.fulfill({ contentType: 'application/json',
      body: JSON.stringify({ total_cents: 100, lines: [['Price', '$1.00']] }) });
  }
  if (p === '/api/characters') return route.fulfill({ contentType: 'application/json', body: JSON.stringify({ characters: [] }) });
  if (p.startsWith('/api/')) return route.fulfill({ contentType: 'application/json', body: '{}' });
  return route.fulfill({ status: 404, body: '' });
});
await page.goto('http://mf.local/', { waitUntil: 'domcontentloaded' });
await page.waitForSelector('.mfx-hero', { timeout: 30000 });
await page.waitForTimeout(3500);
const chip = await page.locator('.mfx-hero [data-action="model"]').first().innerText();
if (!/Seedance 2\.5/.test(chip)) fail('composer did not open on Seedance 2.5 (chip: ' + chip + ')');
await page.locator('[data-action="source"]').first().click();
await page.waitForTimeout(500);
await page.locator('#sheetBody [data-action="assets"]').click();
await page.waitForTimeout(1200);
const rows = await page.locator('#sheetBody [data-action^="libjob:"]').count();
if (!rows) fail('the Studio library sheet listed no jobs');
await page.locator('#sheetBody [data-action^="libjob:"]').filter({ hasText: 'smiling portrait' }).first().click();
await page.waitForTimeout(2500);
const at = await page.evaluate(() => ({
  sheetOpen: document.querySelector('#sheet').open,
  startImg: [...document.querySelectorAll('.mfx-hero img')]
    .some(i => (i.getAttribute('src') || '').includes('/api/jobs/job_portrait/file')),
}));
if (at.sheetOpen || !at.startImg) {
  fail('the pick did not land while the file read was in flight '
    + JSON.stringify(at) + ' — the live dead click');
}
const quotesBefore = quoteBodies.length;
await page.locator('.mfx-hero [data-action="generate"]').first().click();
for (let i = 0; i < 40 && quoteBodies.length <= quotesBefore; i++) {
  await page.waitForTimeout(500);
}
let b64 = null;
try {
  b64 = JSON.parse(quoteBodies[quoteBodies.length - 1] || '{}')
    .start_image_png_b64;
} catch (e) {}
if (typeof b64 !== 'string' || !b64.startsWith('iVBORw0KGgo')) {
  fail('the review quote carried no start frame bytes (hydration not awaited)');
}
if (errs.length) fail('page errors: ' + errs.join(' ; '));
console.log('JOURNEY C PASS');
await browser.close();
"""


def _journey_c():
    node = _shutil.which("node")
    if not node:
        return "node is not available for the Chromium journey"
    try:
        sys.path.insert(0, str(ROOT / "platform"))
        import app as _mf_app
    except Exception as e:  # noqa: BLE001
        return "could not import platform/app.py: %s" % e
    work = Path(tempfile.mkdtemp(prefix="mf-studiolib-"))
    (work / "shell.html").write_text(
        _mf_app._split_studio_shell(_mf_app.APP_HTML, _mf_app.APP_ETAG))
    for name, (body, _mt) in _mf_app._STUDIO_ASSETS.items():
        (work / name).write_bytes(body)
    (work / "config.json").write_text(FIXTURE_CONFIG_JSON)
    driver = work / "journey_c.mjs"
    driver.write_text(JOURNEY_C_DRIVER)
    try:
        run = subprocess.run(
            [node, str(driver), str(work), str(ROOT / "webtests")],
            capture_output=True, text=True, timeout=300)
    except subprocess.TimeoutExpired:
        return "the Chromium journey timed out"
    out = run.stdout + run.stderr
    if "JOURNEY C PASS" not in out:
        return "Chromium journey failed:\n" + out.strip()[-3000:]
    return ""


_c_err = _journey_c()
check(not _c_err, _c_err or "journey C")

if failures:
    print("FAILURES:", len(failures))
    for f in failures:
        print(" -", f)
    sys.exit(1)
print("ALL CHECKS PASSED")
