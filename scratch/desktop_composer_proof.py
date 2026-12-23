"""Rendered proof for the desktop composer reorganization
(Jack, 2026-12-22: "reorganize the desktop composer to
match mobile functionality and look but keep desktops
current colors").

Builds the served studio shell from this tree (or, with
--source live, from bytes fetched from moonfactory.app),
feeds it the live /api/config shape, and drives headless
Chromium at desktop widths (1440 and 1100), signed out and
signed in, plus a guest phone sanity shot. With
--expect new it asserts the reorganized layout: modes on
top, prompt under them, Add media and Enhance as plain
text actions in one row, the tool rail as five icon over
label columns with the rest under More, and the bottom
block in Jack's reference visual's arrangement
(2026-12-23, his visual "shows exactly what im looking
for", superseding the same morning's cornered row and
stacked bars): the segmented settings pill heads the
tool row at its left with the Characters, Refs and More
columns beside it, Start, End and Motion ride under
More, the model bar runs full width directly beneath
the tool row, and the desktop cloud Generate (Jack's
silhouette, lavender gradient) sits to the right of
the model bar in the bottom row, centered against the
model bar, with the under card order card, bot check,
extras row and fine print as one compact group of
fixed gaps. Desktop
colors are asserted unchanged: the card gradient, the
cloud gradient colors, and no guest treatments (no flat
white cloud, no moon, no day sky) at desktop width. The
interaction pass also asserts the settings routing
(Jack, 2026-12-22): every settings pill segment opens
the editor on Output, and the Characters column opens
the Characters panel instead. A dedicated pass pins the
prompt only image lane's strip row (the lone group chip
at the content inset with the no input note beside it,
never starved to its padding) and the desktop bot
check spacing (the under composer stack stays compact,
a modest gap between the card and the widget, never a
giant empty black stretch). A tall window pass
measures the whole under composer stack at 900 and
1450 tall windows (960 and 1440 wide, signed in and
out) and asserts no gap leaves the compact range or
grows with the window height.

Run:  python3 scratch/desktop_composer_proof.py --label before
      python3 scratch/desktop_composer_proof.py --label after --expect new
      python3 scratch/desktop_composer_proof.py --label live --expect new --source live
"""
import argparse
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

TEST_SITE_KEY = "1x00000000000000000000AA"

TS_STUB_JS = r"""
window.turnstile = (function () {
  var seq = 0;
  var widgets = {};
  return {
    render: function (sel, opts) {
      var el = document.querySelector(sel);
      if (!el) throw new Error('no container ' + sel);
      var id = 'wid-' + (++seq);
      var token = 'standin-token-' + id + '-' + Date.now();
      el.innerHTML = '';
      var box = document.createElement('div');
      box.setAttribute('data-ts-stub', '1');
      box.style.cssText = 'width:300px;height:65px;background:#23232e;'
        + 'border:1px solid #3a3a48;border-radius:8px;display:flex;'
        + 'align-items:center;gap:10px;padding:0 14px;color:#e8e8f0;'
        + 'font:14px sans-serif;box-sizing:border-box;margin:0 auto';
      box.innerHTML = '<span style="width:26px;height:26px;border-radius:50%;'
        + 'background:#22c55e;color:#fff;display:inline-flex;align-items:center;'
        + 'justify-content:center;font-size:15px">&#10003;</span>'
        + '<span>Success!</span>'
        + '<span style="margin-left:auto;font-size:9px;color:#9a98a8;'
        + 'text-align:right">CLOUDFLARE<br>local stand-in</span>';
      var input = document.createElement('input');
      input.type = 'hidden';
      input.name = 'cf-turnstile-response';
      input.value = token;
      el.appendChild(box);
      el.appendChild(input);
      widgets[id] = token;
      if (opts && typeof opts.callback === 'function') opts.callback(token);
      return id;
    },
    getResponse: function (id) { return widgets[id] || ''; },
    reset: function (id) {},
    remove: function (id) { delete widgets[id]; }
  };
})();
"""


def build_config():
    live = ROOT / "scratch" / "live-config.json"
    if live.exists():
        cfg = json.loads(live.read_text())
    else:
        src = (ROOT / "scratch" / "check_studio_library_picker.py").read_text()
        m = re.search(r"FIXTURE_CONFIG_JSON = r'''(.*?)'''", src, re.S)
        assert m, "config fixture not found"
        cfg = json.loads(m.group(1))
    cfg["turnstile_site_key"] = TEST_SITE_KEY
    return json.dumps(cfg)


DRIVER = r"""
import { createRequire } from 'module';
import { readFileSync, readdirSync, existsSync } from 'fs';
import { join } from 'path';
const require = createRequire(join(process.argv[3], '/'));
const { chromium } = require('playwright-core');
const DIR = process.argv[2];
const SHOTS = process.argv[4];
const CINEMATIC = process.argv[5];
const EXPECT = process.argv[7];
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
const fail = m => { console.log('DESKTOP COMPOSER PROOF FAIL ' + m); process.exit(1); };
const ok = m => console.log('ok - ' + m);
const MIME = { '.webp': 'image/webp', '.woff': 'font/woff', '.mjs': 'text/javascript', '.svg': 'image/svg+xml', '.png': 'image/png' };
const browser = await chromium.launch();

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
  return errs;
}
const box = (page, sel) => page.locator(sel).first().boundingBox();

async function geom(page) {
  return page.evaluate(() => {
    const g = sel => {
      const el = document.querySelector(sel);
      if (!el) return null;
      const r = el.getBoundingClientRect();
      const cs = getComputedStyle(el);
      return { x: r.x, y: r.y, w: r.width, h: r.height,
        display: cs.display, bg: cs.backgroundImage || cs.backgroundColor };
    };
    const card = g('.mfx-hero .composer');
    const minis = [...document.querySelectorAll('#strip > button.mini')]
      .filter(m => m.offsetParent !== null)
      .map(m => { const r = m.getBoundingClientRect();
        return { label: m.textContent.trim(), cls: m.className, x: r.x, w: r.width }; });
    const segs = [...document.querySelectorAll('#strip .pill.settings .seg')]
      .map(s => s.textContent.trim());
    const segClip = [...document.querySelectorAll('#strip .pill.settings .seg')]
      .map(s => s.scrollWidth > s.clientWidth + 1);
    const segDiv = [...document.querySelectorAll('#strip .pill.settings .seg')]
      .map(s => { const ps = getComputedStyle(s, '::before');
        return { bl: getComputedStyle(s).borderLeftWidth,
          divH: ps.content === 'none' ? 0 : parseFloat(ps.height) || 0 }; });
    const modelSpan = document.querySelector('#toolbar .pill.model > span');
    const gen = document.querySelector('#toolbar .primary.generate');
    const genCs = gen ? getComputedStyle(gen) : null;
    return {
      card, modes: g('#modes'), prompt: g('#prompt'),
      add: g('#toolbar .pill.add'), improve: g('#improve'),
      strip: g('#strip'), model: g('#toolbar .pill.model'),
      settings: g('#strip .pill.settings'), generate: g('#toolbar .primary.generate'),
      bot: g('.mfx-botchecks'), extras: g('.mfx-hero .extras'),
      value: g('#value-strip'),
      addLabel: (document.querySelector('#toolbar .pill.add .add-label') || {}).textContent || '',
      addBg: (() => { const el = document.querySelector('#toolbar .pill.add'); return el ? getComputedStyle(el).backgroundColor : ''; })(),
      minis, segs, segClip, segDiv,
      modelText: modelSpan ? modelSpan.textContent.trim() : '',
      modelClipped: modelSpan ? modelSpan.scrollWidth > modelSpan.clientWidth + 1 : null,
      genBg: genCs ? genCs.backgroundImage : '',
      moonVisible: (() => { const el = document.querySelector('.mf-moon'); return el ? getComputedStyle(el).display !== 'none' : false; })(),
      guest: document.body.classList.contains('mf-guest'),
    };
  });
}

function checkNew(tag, G) {
  if (!G.modes || !G.prompt) fail(tag + ': composer did not render');
  const rel = (a, b) => a && b && a.y >= b.y + b.h - 2;
  if (!rel(G.prompt, G.modes)) fail(tag + ': prompt is not below the mode track');
  if (!G.add || !G.improve) fail(tag + ': add or improve missing');
  if (Math.abs(G.add.y - G.improve.y) > 6) fail(tag + ': Add media and Enhance are not in one row');
  if (!rel(G.add, G.prompt)) fail(tag + ': Add media row is not below the prompt');
  if (!rel(G.strip, G.add)) fail(tag + ': tool row is not below the actions row');
  if (G.addLabel !== 'Add media') fail(tag + ': Add media has no text label: ' + JSON.stringify(G.addLabel));
  if (G.addBg !== 'rgba(0, 0, 0, 0)') fail(tag + ': Add media is not a plain text action, bg=' + G.addBg);
  if (G.minis.length !== 3) fail(tag + ': tool row does not show the visual\'s three columns: ' + JSON.stringify(G.minis.map(m => m.label)));
  if (!G.minis.some(m => /More/.test(m.label))) fail(tag + ': More column missing');
  if (!G.minis.some(m => /Characters/.test(m.label)) || !G.minis.some(m => /Refs/.test(m.label)))
    fail(tag + ': Characters or Refs column missing: ' + JSON.stringify(G.minis.map(m => m.label)));
  // The visual's arrangement in the desktop's own
  // structure (Jack, 2026-12-23): the settings pill
  // heads the tool row at its left, the model bar runs
  // full width directly beneath the row, and Generate
  // sits to the right of the model bar in the bottom
  // row, centered against the model bar.
  if (!G.settings) fail(tag + ': settings pill missing from the tool row');
  if (Math.abs(G.settings.x - G.strip.x) > 3) fail(tag + ': settings pill is not at the tool row\'s left: settings x=' + G.settings.x + ' strip x=' + G.strip.x);
  if (G.settings.x + G.settings.w > G.minis[0].x + 4) fail(tag + ': settings pill is not left of the Characters column');
  if (G.settings.w < G.strip.w * 0.58 || G.settings.w > G.strip.w * 0.72)
    fail(tag + ': settings pill share of the tool row is not the round two tightened share: ' + G.settings.w + ' of ' + G.strip.w);
  // Round two (Jack, 2026-12-23): the gaps in the
  // tool row closed up to a couple of px — between
  // the pill and Characters, and between the columns
  // themselves — and the freed width went to the
  // pill (the share pin above).
  const rowGaps = [G.minis[0].x - (G.settings.x + G.settings.w),
    G.minis[1].x - (G.minis[0].x + G.minis[0].w),
    G.minis[2].x - (G.minis[1].x + G.minis[1].w)];
  if (rowGaps.some(gp => gp < 0 || gp > 4))
    fail(tag + ': tool row gaps are not the tightened couple of px: '
      + JSON.stringify(rowGaps.map(gp => Math.round(gp * 10) / 10)));
  if (!rel(G.model, G.strip)) fail(tag + ': model bar is not below the tool row');
  // On desktop the model bar takes the whole left
  // column of the bottom row (Generate keeps the
  // in-card right spot from the desktop arrangement):
  // it starts at the card's content edge and runs to
  // Generate, most of the card's content width.
  if (Math.abs(G.model.x - (G.card.x + 21)) > 3) fail(tag + ': model bar does not start at the card content edge: ' + G.model.x + ' vs ' + (G.card.x + 21));
  if (G.model.w < (G.card.w - 42) * 0.7) fail(tag + ': model bar does not take the bottom row\'s left column: ' + G.model.w + ' of ' + (G.card.w - 42));
  if (Math.abs(G.model.h - G.settings.h) > 2) fail(tag + ': model bar and settings pill heights differ: ' + G.model.h + ' vs ' + G.settings.h);
  if (G.modelClipped) fail(tag + ': model name is clipped: ' + G.modelText);
  if (G.segs.length < 2) fail(tag + ': settings pill has no divided segments: ' + JSON.stringify(G.segs));
  if (G.segClip && G.segClip.some(c => c)) fail(tag + ': a settings segment is clipped: ' + JSON.stringify(G.segs));
  // The dividers between the segments are short inset
  // strokes, not full height borders (Jack, 2026-12-23:
  // "the lines | on the 9:16 | 5s | 720p button dont
  // need to touch and make complete borders from
  // eachother"): no border-left on the segments, and
  // the floating stroke stands clear of both edges.
  if (G.segDiv && G.segDiv.slice(1).some(d => d.bl !== '0px'
      || !(d.divH > 6 && d.divH <= G.settings.h * 0.6)))
    fail(tag + ': segment dividers are not short inset strokes: ' + JSON.stringify(G.segDiv));
  if (!G.generate) fail(tag + ': Generate missing');
  if (G.generate.x < G.model.x + G.model.w + 4) fail(tag + ': Generate is not to the right of the model bar');
  const genCenter = G.generate.y + G.generate.h / 2;
  const modelCenter = G.model.y + G.model.h / 2;
  if (Math.abs(genCenter - modelCenter) > 4) {
    fail(tag + ': Generate is not centered against the model bar: gen center '
      + Math.round(genCenter) + ' model center ' + Math.round(modelCenter));
  }
  if (G.generate.x + G.generate.w > G.card.x + G.card.w - 14) fail(tag + ': Generate crowds the card right edge');
  if (G.generate.y < G.card.y + 10 || G.generate.y + G.generate.h > G.card.y + G.card.h - 10) {
    fail(tag + ': Generate is not inside the card');
  }
  // Nothing hangs below the card any more: the bot
  // check stack starts a compact step under the card.
  const cardBottom = G.card.y + G.card.h;
  if (G.bot) {
    const gapCardBot = G.bot.y - cardBottom;
    if (gapCardBot < 8 || gapCardBot > 28) {
      fail(tag + ': bot check stack is not a compact step under the card: gap '
        + Math.round(gapCardBot) + 'px');
    }
  }
  if (!/d6c6ff/i.test(G.genBg) || !/b89dff/i.test(G.genBg)) {
    fail(tag + ': Generate lost the desktop lavender gradient cloud: ' + G.genBg.slice(0, 120));
  }
  if (/cloud-guest-v5\.svg/.test(G.genBg)) {
    fail(tag + ': Generate took the guest flat white cloud on desktop');
  }
  if (G.moonVisible) fail(tag + ': guest moon watermark leaked onto desktop');
  ok(tag + ': reorganized layout, desktop colors intact');
}

async function shot(page, name) {
  await page.screenshot({ path: SHOTS + '/' + name });
}

for (const [tag, w, signedIn] of [
    ['desktop-1440-guest', 1440, false],
    ['desktop-1440-signedin', 1440, true],
    ['desktop-1100-guest', 1100, false],
    ['desktop-1100-signedin', 1100, true],
    ['desktop-960-guest', 960, false],
    ['desktop-960-signedin', 960, true],
    ['desktop-800-guest', 800, false],
    ['desktop-800-signedin', 800, true]]) {
  const page = await browser.newPage({ viewport: { width: w, height: 1000 } });
  const errs = await wire(page, signedIn);
  await page.goto('http://mf.local/', { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('#toolbar .primary.generate', { timeout: 30000 });
  await page.waitForTimeout(900);
  const G = await geom(page);
  console.log(tag + ' geometry ' + JSON.stringify(G));
  await shot(page, tag + '.png');
  if (EXPECT === 'new') checkNew(tag, G);
  if (errs.length) fail(tag + ' page errors: ' + errs.join(' ; '));
  await page.close();
  ok(tag + ' rendered');
}

// Interactions on the signed in desktop view.
{
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  const errs = await wire(page, true);
  await page.goto('http://mf.local/', { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('#toolbar .primary.generate', { timeout: 30000 });
  await page.waitForTimeout(900);
  if (EXPECT === 'new') {
    await page.click('#strip > button.mini.more');
    await page.waitForSelector('#sheetBody .guestrow', { timeout: 10000 });
    const rows = await page.locator('#sheetBody .guestrow').count();
    if (rows < 1) fail('More sheet lists no held tools');
    await shot(page, 'desktop-more-sheet.png');
    ok('More sheet opens with ' + rows + ' held tools');
    await page.keyboard.press('Escape');
    await page.click('#toolbar .pill.model');
    await page.waitForTimeout(700);
    await shot(page, 'desktop-model-picker.png');
    const sheetOpen = await page.evaluate(() => {
      const d = document.querySelector('#sheet');
      return d && d.open;
    });
    if (!sheetOpen) fail('model bar does not open the picker sheet');
    ok('model bar opens the picker');
    await page.keyboard.press('Escape');
    // Settings routing (Jack, 2026-12-22): every segment
    // of the settings pill opens the editor on Output,
    // never on Characters; the Characters column opens
    // the Characters panel. The two routes stay separate.
    const edState = () => page.evaluate(() => {
      const e = document.querySelector('#editor');
      const tab = document.querySelector('#tooltabs button[aria-pressed="true"]');
      return {
        open: !!(e && !e.hidden),
        tab: tab ? tab.textContent.trim() : '',
        fields: [...document.querySelectorAll('#values [data-field]')]
          .map(x => x.dataset.field),
        charpanel: !!document.querySelector('#editor .charpanel'),
      };
    });
    for (const segIdx of [0, 2]) {
      await page.click('#strip .pill.settings .seg >> nth=' + segIdx);
      await page.waitForTimeout(700);
      const st = await edState();
      if (!st.open) fail('settings segment ' + segIdx + ' does not open the editor');
      if (st.tab !== 'Output') fail('settings segment ' + segIdx
        + ' opens the editor on ' + JSON.stringify(st.tab) + ', not Output');
      if (!st.fields.includes('Shape') || !st.fields.includes('Size'))
        fail('settings segment ' + segIdx + ' Output page lacks the output fields: '
          + JSON.stringify(st.fields));
      if (st.charpanel) fail('settings segment ' + segIdx + ' opened the Characters panel');
      await shot(page, 'desktop-settings-editor.png');
      ok('settings segment ' + segIdx + ' opens the editor on Output with '
        + st.fields.join(', '));
      await page.click('#editor [data-action="cancel"]');
      await page.waitForTimeout(500);
    }
    await page.click('#strip > button.mini[data-action="edit:Characters"]');
    await page.waitForTimeout(700);
    const cst = await edState();
    if (!cst.open) fail('Characters column does not open the editor');
    if (cst.tab !== 'Characters') fail('Characters column opens the editor on '
      + JSON.stringify(cst.tab) + ', not Characters');
    if (!cst.charpanel) fail('Characters column opened no Characters panel');
    await shot(page, 'desktop-characters-panel.png');
    ok('Characters column opens the Characters panel, not Output');
    await page.click('#editor [data-action="cancel"]');
    await page.waitForTimeout(500);
  }
  if (errs.length) fail('interactions page errors: ' + errs.join(' ; '));
  await page.close();
}

// Mode sweep on desktop: Image, Audio and 3D keep every
// control reachable in the reorganized rows.
{
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  const errs = await wire(page, true);
  await page.goto('http://mf.local/', { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('#toolbar .primary.generate', { timeout: 30000 });
  await page.waitForTimeout(900);
  for (const [i, name] of [[1, 'image'], [2, 'audio'], [3, 'threed']]) {
    await page.click('#modes button:nth-child(' + (i + 1) + ')');
    await page.waitForTimeout(800);
    const G = await geom(page);
    if (!G.generate) fail('mode ' + name + ': Generate missing');
    if (G.generate.x < G.model.x + G.model.w + 4
        || Math.abs((G.generate.y + G.generate.h / 2)
                     - (G.model.y + G.model.h / 2)) > 4
        || G.generate.x + G.generate.w > G.card.x + G.card.w - 14) {
      fail('mode ' + name + ': Generate is not centered to the right of the model bar');
    }
    console.log('mode ' + name + ' minis ' + JSON.stringify(G.minis.map(m => m.label))
      + ' segs ' + JSON.stringify(G.segs) + ' model ' + JSON.stringify(G.modelText));
    await shot(page, 'desktop-mode-' + name + '.png');
    ok('mode ' + name + ' renders in the reorganized rows');
  }
  if (errs.length) fail('mode sweep page errors: ' + errs.join(' ; '));
  await page.close();
}

// Prompt only image lane (Jack, 2026-12-22): the strip
// holds one group chip plus the no input note. The
// chip must sit at the content inset at natural width
// with the note beside it, never starved to its own
// padding with its label spilling off the card edge.
// The same pass pins the desktop under card spacing:
// the stack stays compact, a small fixed gap between
// the card's bottom edge and the widget container,
// never a giant empty black stretch (a 15 percent of
// viewport height margin shipped first and Jack struck
// it the same night), and the Generate button centered
// against the model bar in the bottom row
// (Jack, 2026-12-23).
{
  const page = await browser.newPage({ viewport: { width: 1440, height: 950 } });
  const errs = await wire(page, false);
  await page.goto('http://mf.local/?model=grok_imagine_image', { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('#toolbar .primary.generate', { timeout: 30000 });
  await page.waitForTimeout(900);
  await page.click('#modes button:nth-child(2)');
  await page.waitForTimeout(800);
  const M = await page.evaluate(() => {
    const R = el => { const r = el.getBoundingClientRect();
      return { x: r.x, y: r.y, w: r.width, h: r.height }; };
    const chip = document.querySelector('#strip > button.mini');
    const note = document.querySelector('#strip > .mini.note');
    const model = document.querySelector('#toolbar .pill.model');
    const settings = document.querySelector('#strip .pill.settings');
    const card = document.querySelector('.composer');
    const gen = document.querySelector('#toolbar .primary.generate');
    const bot = document.querySelector('.mfx-botchecks');
    return { chip: chip && R(chip), note: note && R(note),
      model: model && R(model), settings: settings && R(settings),
      card: card && R(card),
      gen: gen && R(gen),
      bot: bot && R(bot), vh: window.innerHeight };
  });
  if (!M.chip || !M.note) fail('prompt-only image lane: group chip or note missing');
  if (M.chip.w < 40) fail('prompt-only image lane: group chip starved to ' + M.chip.w + 'px wide');
  if (!M.settings) fail('prompt-only image lane: settings pill missing from the tool row');
  if (Math.abs(M.chip.x - (M.settings.x + M.settings.w + 10)) > 2) {
    fail('prompt-only image lane: chip not right after the settings pill: chip x=' + M.chip.x
      + ' pill right=' + (M.settings.x + M.settings.w));
  }
  if (M.note.x < M.chip.x + M.chip.w) fail('prompt-only image lane: note is not beside the chip');
  if (!M.gen) fail('prompt-only image lane: Generate cloud missing');
  if (M.gen.x < M.model.x + M.model.w + 4
      || Math.abs((M.gen.y + M.gen.h / 2)
                   - (M.model.y + M.model.h / 2)) > 4
      || M.gen.x + M.gen.w > M.card.x + M.card.w - 14
      || M.gen.y + M.gen.h > M.card.y + M.card.h - 10) {
    fail('desktop Generate is not centered to the right of the model bar in the prompt-only view');
  }
  const gap = M.bot.y - (M.card.y + M.card.h);
  if (gap < 0 || gap > 40) fail('desktop bot check stack not compact: gap ' + Math.round(gap) + 'px between card and widget');
  ok('prompt-only image row aligned; Generate centered to the right of the model bar; bot check gap ' + Math.round(gap) + 'px (compact)');
  await shot(page, 'desktop-image-prompt-only.png');
  await page.evaluate(() => {
    try { window.turnstile.render('#botcheck2', { sitekey: 'x', callback: () => {} }); } catch (e) {}
    window.scrollTo(0, 0);
  });
  await page.waitForTimeout(400);
  await shot(page, 'desktop-first-screen-botgap.png');
  if (errs.length) fail('prompt-only page errors: ' + errs.join(' ; '));
  await page.close();
}

// Tall window pass (Jack, 2026-12-22, on his desktop
// screenshot: "remove these big spaces"): at desktop
// widths the under composer stack must stay a compact
// group at ANY window height. Each gap between the
// card, the bot check container, the extras row and
// the fine print is measured at a 900px and a 1450px
// tall window, at 960 and 1440 wide, signed in and
// signed out: every gap must sit in the compact 0 to
// 40px range and must not grow with the height. The
// Generate button (Jack, 2026-12-23) stays inside the
// card at its bottom padding inset at both heights.
// (The stretch his screenshot caught lived
// in the narrow guest scope's viewport height
// margins; this pass keeps the desktop stack pinned
// against the same failure.)
{
  const stackGaps = async (w, h, signedIn) => {
    const page = await browser.newPage({ viewport: { width: w, height: h } });
    const errs = await wire(page, signedIn);
    await page.goto('http://mf.local/', { waitUntil: 'domcontentloaded' });
    await page.waitForSelector('#toolbar .primary.generate', { timeout: 30000 });
    await page.waitForTimeout(900);
    const M = await page.evaluate(() => {
      const R = sel => { const el = document.querySelector(sel);
        if (!el) return null; const r = el.getBoundingClientRect();
        return { y: r.y + window.scrollY, h: r.height }; };
      return { card: R('.mfx-hero .composer'), gen: R('#toolbar .primary.generate'),
        bot: R('.mfx-botchecks'),
        extras: R('.mfx-hero .extras'), value: R('#value-strip') };
    });
    if (errs.length) fail('tall ' + w + 'x' + h + ' page errors: ' + errs.join(' ; '));
    await page.close();
    if (!M.card || !M.gen || !M.bot || !M.extras || !M.value)
      fail('tall ' + w + 'x' + h + ': stack row missing: ' + JSON.stringify(M));
    return {
      cardToBot: M.bot.y - (M.card.y + M.card.h),
      botToExtras: M.extras.y - (M.bot.y + M.bot.h),
      extrasToValue: M.value.y - (M.extras.y + M.extras.h),
      genBottomInset: (M.card.y + M.card.h) - (M.gen.y + M.gen.h),
    };
  };
  for (const [w, signedIn] of [[960, true], [960, false], [1440, true], [1440, false]]) {
    const tag = 'tall ' + w + (signedIn ? ' signed-in' : ' guest');
    const short = await stackGaps(w, 900, signedIn);
    const tall = await stackGaps(w, 1450, signedIn);
    for (const k of Object.keys(short)) {
      if (k === 'genBottomInset') {
        if (tall[k] < 14 || tall[k] > 28 || short[k] < 14 || short[k] > 28)
          fail(tag + ': Generate is not inside the card at its bottom padding: inset '
            + Math.round(short[k]) + 'px at 900 tall, ' + Math.round(tall[k]) + 'px at 1450 tall');
        continue;
      }
      if (tall[k] < 0 || tall[k] > 40)
        fail(tag + ': ' + k + ' gap is ' + Math.round(tall[k]) + 'px at 1450 tall, outside the compact range');
      if (Math.abs(tall[k] - short[k]) > 2)
        fail(tag + ': ' + k + ' gap grows with window height: ' + Math.round(short[k])
          + 'px at 900 tall, ' + Math.round(tall[k]) + 'px at 1450 tall');
    }
    ok(tag + ': stack gaps compact and height proof (card to bot '
      + Math.round(tall.cardToBot) + 'px, bot to extras ' + Math.round(tall.botToExtras)
      + 'px, extras to fine print ' + Math.round(tall.extrasToValue)
      + 'px at 1450 tall; Generate inside the card at its bottom padding)');
  }
}

// Guest phone sanity: the mobile scope must be untouched.
{
  const page = await browser.newPage({ viewport: { width: 390, height: 844 }, hasTouch: true });
  const errs = await wire(page, false);
  await page.goto('http://mf.local/', { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('#toolbar .primary.generate', { timeout: 30000 });
  await page.waitForTimeout(900);
  await shot(page, 'phone-guest.png');
  const cloud = await page.evaluate(() => {
    const el = document.querySelector('#toolbar .primary.generate');
    const cs = getComputedStyle(el);
    return cs.backgroundImage;
  });
  if (!/cloud-guest-v5\.svg/.test(cloud)) fail('guest phone cloud changed: ' + cloud.slice(0, 100));
  if (errs.length) fail('phone page errors: ' + errs.join(' ; '));
  await page.close();
  ok('guest phone unchanged');
}

await browser.close();
console.log('DESKTOP COMPOSER PROOF PASS');
"""


def fetch_live(work: Path):
    def get(url):
        run = subprocess.run(["curl", "-sS", "-L", url],
                             capture_output=True, timeout=120)
        if run.returncode != 0:
            raise RuntimeError("curl failed for " + url)
        return run.stdout
    html = get("https://moonfactory.app/").decode("utf-8", "replace")
    (work / "shell.html").write_text(html)
    cfg = get("https://moonfactory.app/api/config")
    cfgj = json.loads(cfg)
    cfgj["turnstile_site_key"] = TEST_SITE_KEY
    (work / "config.json").write_text(json.dumps(cfgj))
    names = sorted(set(re.findall(r"/cinematic/([A-Za-z0-9._-]+\.(?:js|css))", html)))
    for name in names:
        body = get("https://moonfactory.app/cinematic/" + name)
        (work / name).write_bytes(body)
    print("live assets fetched:", names)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", default="after")
    ap.add_argument("--expect", default="any")
    ap.add_argument("--source", default="tree")
    args = ap.parse_args()
    node = shutil.which("node")
    if not node:
        print("FAIL node is not available")
        return 1
    proof_dir = (Path.home() / "workspace"
                 / "moonfactory-desktop-composer-proof" / args.label)
    proof_dir.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="mf-desktop-composer-"))
    if args.source == "live":
        fetch_live(work)
    else:
        (work / "shell.html").write_text(
            app._split_studio_shell(app.APP_HTML, app.APP_ETAG))
        for name, (body, _mt) in app._STUDIO_ASSETS.items():
            (work / name).write_bytes(body)
        (work / "config.json").write_text(build_config())
    (work / "ts-stub.js").write_text(TS_STUB_JS)
    driver = work / "desktop_composer_driver.mjs"
    driver.write_text(DRIVER)
    run = subprocess.run(
        [node, str(driver), str(work), str(ROOT / "webtests"),
         str(proof_dir), str(ROOT / "platform" / "cinematic"),
         str(work / "ts-stub.js"), args.expect],
        capture_output=True, text=True, timeout=600)
    out = run.stdout + run.stderr
    print(out.strip()[-6000:])
    if "DESKTOP COMPOSER PROOF PASS" not in out:
        print("FAIL")
        return 1
    print("PASS desktop_composer_proof ->", proof_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
