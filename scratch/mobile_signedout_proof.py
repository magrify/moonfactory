"""Rendered proof for the mobile signed out redesign
(Jack, 2026-12-22: the daytime sky mockups, the badge on
the Get started button, the hamburger, the wide lavender
cloud under the card, and the Cloudflare bot check moved
below the Surprise me row), plus the reference restyle
(Jack, 2026-12-22, second reference: "use it exactly as
this is"): the pale lavender Get started pill, the brand
moon watermark in the sky, the deep navy card with its
pale lavender border laid out as the reference's own
rows (mode track, prompt, the plain Add media and
Enhance text actions, the five icon over label tool
columns with More holding the rest of the rail, the
full width model bar, the three segment settings bar),
and the reference's cloud shape rendered flat white
(Jack's correction: white, not the glossy pale pink
lavender, this exact shape).

Builds the served studio shell from this tree, feeds it
the live /api/config shape (saved at scratch/live-config.json,
falling back to the library picker fixture), and drives
headless Chromium. One environment limit: this VM's
egress proxy refuses Chromium's tunnel to
challenges.cloudflare.com (curl reaches it fine), so the
proof stands in for Cloudflare's api.js with a local
implementation of the same client API (render, reset,
remove, getResponse) that draws the solved widget into
the container the app hands it and yields a token through
the same hidden input the app reads. The app's render
call, container, and token path are exercised unchanged;
only Cloudflare's own servers are stood in for.

- guest phone (390x844): the first screenful (header,
  heading, composer, cloud, no bot check box), the badge
  riding on Get started, the lavender active mode tab,
  the bot check below the extras row carrying a token,
  the mode tabs, the model picker, the hamburger reaching
  language and Pricing, and every bottom tab landing
  where its name says.
- signed in phone: no guest class, no hamburger, the
  daytime meadow photo as the standard mobile backdrop
  (Jack, 2026-12-22: "daytime mobile view is standard
  for all mobile view"), the Clip tab keeping the photo
  undimmed, and the current composer look unchanged.
- signed in phone, Latest models grid: the cards fit
  their two tracks, no overlap, no card off the screen,
  no badge clipped (Jack, 2026-12-23: the signed in
  grid overlapped and ran off the right edge).
- the settings pill's segment dividers are short inset
  strokes that never touch the pill's borders, and at
  360 and 390 the pill's longest values (9:16 | 120s |
  1080p) read whole (Jack, 2026-12-23: the full height
  lines "dont need to touch and make complete borders
  from eachother", and the live pill looked "a little
  too crammed"). Round two the same morning: still a
  bit crammed, so the gaps between the pill and
  Characters and between the rail's columns closed to
  a couple of px and the freed width went to the pill
  (Jack, 2026-12-23: "remove more space between the
  9:16 | 120s | 1080p pill and Characters. As well as
  the space between Characters and Refs and Refs and
  ... More").
- prompt only image lane, guest and signed in: the
  strip's lone group chip at the content inset at
  natural width, the no input note on its own line
  fully inside the card (Jack, 2026-12-22: the row
  was still crushed on mobile after the desktop fix).
- guest desktop: no hamburger, Pricing in the bar, the
  badge hanging under Get started as today.

Run:  python3 scratch/mobile_signedout_proof.py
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

PROOF_DIR = Path.home() / "workspace" / "moonfactory-mobile-signedout-proof"
TEST_SITE_KEY = "1x00000000000000000000AA"

# The local stand-in for Cloudflare's Turnstile client
# API (see the module docstring for why). render draws
# the solved widget box into the container it is given
# and leaves the token in the hidden response input,
# exactly the surface the app's botFields reads.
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
import { readFileSync, readdirSync, existsSync, mkdirSync } from 'fs';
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
const fail = m => { console.log('MOBILE SIGNEDOUT PROOF FAIL ' + m); process.exit(1); };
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
const vis = async (page, sel) => {
  const el = page.locator(sel).first();
  if (await el.count() !== 1) return false;
  return el.isVisible();
};

// ---------- Guest phone ----------
{
  const page = await browser.newPage({ viewport: { width: 390, height: 844 }, hasTouch: true });
  const errs = await wire(page, false);
  await page.goto('http://mf.local/', { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('.mfx-hero', { timeout: 30000 });
  await page.waitForSelector('body.mf-guest', { timeout: 30000 });
  await page.waitForTimeout(1800);

  if (!await vis(page, '#nav-burger')) fail('guest phone: hamburger not visible');
  if (await vis(page, '#nav-pricing')) fail('guest phone: Pricing still in the bar');
  if (await vis(page, '#lang-wrap')) fail('guest phone: language still in the bar');
  if (!await vis(page, '#nav-get-started')) fail('guest phone: Get started missing from the bar');
  ok('guest phone header: logo, Get started, hamburger; language and Pricing behind the menu');

  const btn = await box(page, '#nav-get-started');
  const badge = await box(page, '#nav-pricing-badge');
  if (!btn || !badge) fail('guest phone: Get started or badge has no box');
  if (!(badge.y < btn.y + btn.height - 4 && badge.y + badge.height > btn.y - 2))
    fail('guest phone: badge does not ride on the Get started button: ' + JSON.stringify({ btn, badge }));
  if (!(badge.x + badge.width > btn.x + btn.width - 14))
    fail('guest phone: badge is not at the button right edge: ' + JSON.stringify({ btn, badge }));
  ok('guest phone: 5 FREE CLIPS badge rides on the Get started button ' + JSON.stringify(badge));

  const pressed = await page.evaluate(() => {
    const b = document.querySelector('#modes button[aria-pressed="true"]');
    if (!b) return null;
    const cs = getComputedStyle(b);
    return { text: b.textContent.trim(), bg: cs.backgroundImage, color: cs.color };
  });
  if (!pressed) fail('guest phone: no pressed mode tab');
  if (!/linear-gradient/.test(pressed.bg) || !/238, 207, 252|219, 177, 247/.test(pressed.bg))
    fail('guest phone: active mode tab is not the pale lavender pill: ' + JSON.stringify(pressed));
  if (pressed.color !== 'rgb(35, 20, 72)')
    fail('guest phone: active mode tab text is not dark navy on pale lavender: ' + pressed.color);
  ok('guest phone: active mode tab ' + pressed.text + ' is the pale lavender pill with dark navy text');

  const gs = await page.evaluate(() => {
    const cs = getComputedStyle(document.querySelector('#nav-get-started'));
    return { bg: cs.backgroundImage, color: cs.color };
  });
  if (!/238, 207, 252|221, 182, 248/.test(gs.bg) || gs.color !== 'rgb(36, 21, 69)')
    fail('guest phone: Get started is not the pale lavender pill with dark navy text: ' + JSON.stringify(gs));
  ok('guest phone: Get started is the pale lavender pill with dark navy text');

  const moonEl = await page.evaluate(() => document.querySelector('.mf-moon'));
  if (moonEl) fail('guest phone: moon watermark overlay is still in the page');
  ok('guest phone: moon watermark overlay is gone, only the crescent inside the photo remains');

  const skyBox = await box(page, '.mf-sky');
  if (!skyBox) fail('guest phone: sky layer has no box');
  if (!(skyBox.y < -0.115 * 844 && skyBox.y > -0.145 * 844))
    fail('guest phone: backdrop is not at its offset (raised 11 percent of its height after the 4 percent move down): ' + JSON.stringify(skyBox));
  ok('guest phone: backdrop layer sits at its offset, raised 11 percent of its height after the 4 percent move down ' + JSON.stringify(skyBox));

  // The backdrop photo covers the whole hero flow
  // (Jack, 2026-12-22: "dont want this much empty
  // black space"): the script stretches the sky layer
  // to the hero's full rendered height, so its bottom
  // lands on the hero's bottom, no black band inside
  // the hero. Measured in document coordinates in one
  // evaluate, since boundingBox scrolls tall elements
  // into view and would skew the comparison.
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.waitForTimeout(250);
  const cover = await page.evaluate(() => {
    const r = s => { const e = document.querySelector(s); if (!e) return null;
      const b = e.getBoundingClientRect();
      return { top: b.top + scrollY, bottom: b.bottom + scrollY, height: b.height }; };
    return { sky: r('.mf-sky'), hero: r('.mfx-hero'), value: r('#value-strip') };
  });
  if (!cover.sky || !cover.hero) fail('guest phone: sky or hero missing for the coverage check');
  if (!(cover.sky.bottom >= cover.hero.bottom - 2))
    fail('guest phone: backdrop photo ends before the hero does, black space inside the hero: '
      + JSON.stringify(cover));
  if (!(cover.sky.bottom <= cover.hero.bottom + 8))
    fail('guest phone: backdrop layer overshoots the hero: ' + JSON.stringify(cover));
  if (!cover.value || !(cover.sky.bottom >= cover.value.bottom - 2))
    fail('guest phone: backdrop photo does not reach the fine print: ' + JSON.stringify(cover));
  ok('guest phone: backdrop photo covers the whole hero flow, ending at the hero bottom (sky '
     + Math.round(cover.sky.height) + 'px tall over the ' + Math.round(cover.hero.height) + 'px hero)');

  const cardCs = await page.evaluate(() => {
    const cs = getComputedStyle(document.querySelector('.mfx-hero .composer'));
    return { border: cs.borderTopColor, bg: cs.backgroundImage, radius: cs.borderTopLeftRadius };
  });
  if (cardCs.border !== 'rgba(219, 182, 247, 0.5)' || !/39, 44, 86/.test(cardCs.bg) || cardCs.radius !== '28px')
    fail('guest phone: card is not deep navy with the pale lavender border: ' + JSON.stringify(cardCs));
  ok('guest phone: card is deep navy with the thin pale lavender border');

  const sky = await page.evaluate(() =>
    getComputedStyle(document.querySelector('.mf-sky')).backgroundImage);
  if (!/day-sky-v3\.webp/.test(sky)) fail('guest phone: backdrop is not the day sky: ' + sky);
  ok('guest phone: daytime sky backdrop is live');

  const cloud = await box(page, '#toolbar .primary.generate');
  const card = await box(page, '#mainCard');
  if (!cloud || !card) fail('guest phone: cloud or card has no box');
  if (!(cloud.y > card.y + card.height - 6))
    fail('guest phone: cloud is not under the card: ' + JSON.stringify({ cloud, card }));
  if (Math.abs(cloud.width - 0.86 * card.width) > 2.5)
    fail('guest phone: cloud is not 86 percent of the card width (14 percent skinnier): ' + JSON.stringify({ cloud, card }));
  if (Math.abs(cloud.height - cloud.width * 339 / 1825) > 6)
    fail('guest phone: cloud artwork is stretched out of proportion: ' + JSON.stringify(cloud));
  const cloudBg = await page.evaluate(() =>
    getComputedStyle(document.querySelector('#toolbar .primary.generate')).backgroundImage);
  if (!/cloud-guest-v5\.svg/.test(cloudBg))
    fail('guest phone: cloud is not the white reference artwork: ' + cloudBg);
  const cloudFill = await page.evaluate(async () => {
    const t = await (await fetch('/cinematic/cloud-guest-v5.svg')).text();
    return t.includes('fill="#ffffff"') && !/linearGradient|radialGradient/.test(t);
  });
  if (!cloudFill)
    fail('guest phone: cloud artwork is not flat white');
  ok('guest phone: white cloud in the reference shape sits under the card at 86 percent of the card width, proportions kept ' + JSON.stringify(cloud));

  // The cloud moved down 4 percent of the composer
  // card's width and stays centered under the card
  // (Jack, 2026-12-22). The gap is measured from the
  // composer card's own bottom edge to the cloud's
  // top: it was 1px, the move adds 4 percent of the
  // card's rendered width.
  const composer = await box(page, '.mfx-hero .composer');
  if (!composer) fail('guest phone: composer card has no box');
  const cloudGap = cloud.y - (composer.y + composer.height);
  const wantGap = 1 + 0.04 * composer.width;
  if (Math.abs(cloudGap - wantGap) > 2)
    fail('guest phone: cloud did not move down 4 percent of the card width: gap='
      + cloudGap + ' want=' + wantGap + ' ' + JSON.stringify({ cloud, composer }));
  const cloudOffCenter = Math.abs((cloud.x + cloud.width / 2) - (composer.x + composer.width / 2));
  if (cloudOffCenter > 1)
    fail('guest phone: cloud is not centered under the card: off by ' + cloudOffCenter
      + ' ' + JSON.stringify({ cloud, composer }));
  ok('guest phone: cloud sits ' + cloudGap.toFixed(1) + 'px under the card (1px plus 4 percent of the '
    + Math.round(composer.width) + 'px card width = ' + (0.04 * composer.width).toFixed(1)
    + 'px of move), centered on the card (off by ' + cloudOffCenter.toFixed(2) + 'px)');

  // The reference's own rows inside the card: the plain
  // Add media and Enhance text actions under the prompt,
  // the five tool columns, the full width model bar with
  // its name whole, and the three segment settings bar.
  const crows = await page.evaluate(() => {
    const r = s => { const e = document.querySelector(s); if (!e) return null; const b = e.getBoundingClientRect(); return { x: b.x, y: b.y, w: b.width, h: b.height, bottom: b.bottom, right: b.right }; };
    const add = document.querySelector('#toolbar .pill.add');
    const addLabel = add ? add.querySelector('.add-label') : null;
    const enh = document.querySelector('#improve .enhance span');
    const cols = [...document.querySelectorAll('#strip > button.mini')]
      .filter(m => m.getClientRects().length)
      .map(m => m.textContent.trim().split(/\s+/)[0]);
    const held = [...document.querySelectorAll('#strip .mf-held > button.mini')]
      .map(m => m.dataset.action);
    const model = document.querySelector('#toolbar .pill.model');
    const mspan = model ? model.querySelector(':scope > span') : null;
    const chev = model ? model.querySelector('.i-down') : null;
    const segs = [...document.querySelectorAll('#strip .pill.settings .seg')]
      .map(sg => sg.textContent.trim());
    const segClip = [...document.querySelectorAll('#strip .pill.settings .seg')]
      .map(sg => sg.scrollWidth > sg.clientWidth + 1);
    const segDiv = [...document.querySelectorAll('#strip .pill.settings .seg')]
      .map(sg => { const ps = getComputedStyle(sg, '::before');
        return { bl: getComputedStyle(sg).borderLeftWidth,
          divH: ps.content === 'none' ? 0 : parseFloat(ps.height) || 0 }; });
    return {
      prompt: r('#prompt'), strip: r('#strip'),
      add: add ? r('#toolbar .pill.add') : null,
      addText: addLabel ? addLabel.textContent : '',
      enh: enh ? { text: enh.textContent, vis: enh.getClientRects().length > 0 } : null,
      imp: r('#improve'), cols, held,
      model: model ? r('#toolbar .pill.model') : null,
      nameWhole: mspan ? mspan.scrollWidth <= mspan.clientWidth + 1 : false,
      name: mspan ? mspan.textContent : '',
      chevVis: chev ? chev.getClientRects().length > 0 : false,
      set: r('#strip .pill.settings'), segs, segClip, segDiv,
    };
  });
  if (!crows.add || crows.addText !== 'Add media')
    fail('guest phone: Add media is not a plain text action under the prompt: ' + JSON.stringify(crows));
  if (!(crows.add.y >= crows.prompt.bottom - 4 && crows.add.bottom <= crows.strip.y + 4))
    fail('guest phone: Add media does not ride between the prompt and the tool row: ' + JSON.stringify(crows));
  if (!crows.enh || !crows.enh.vis || crows.enh.text !== 'Enhance')
    fail('guest phone: Enhance lost its words in the actions row: ' + JSON.stringify(crows.enh));
  if (Math.abs(crows.imp.y - crows.add.y) > 12)
    fail('guest phone: Enhance is not on the Add media row: ' + JSON.stringify(crows));
  if (JSON.stringify(crows.cols) !== JSON.stringify(['Characters', 'Refs', 'More']))
    fail('guest phone: tool row columns are not the visual\'s Characters / Refs / More: ' + JSON.stringify(crows.cols));
  if (!crows.held.includes('source:Start') || !crows.held.includes('source:End')
      || !crows.held.includes('edit:Motion'))
    fail('guest phone: Start, End and Motion are not the tools held under More: ' + JSON.stringify(crows.held));
  if (!crows.model || Math.abs(crows.model.w - card.width) > 2)
    fail('guest phone: model bar is not full width: ' + JSON.stringify(crows.model));
  if (!crows.nameWhole || !crows.name)
    fail('guest phone: model name is cut off in its bar: ' + JSON.stringify(crows.name));
  if (!crows.chevVis) fail('guest phone: model bar chevron is missing');
  if (crows.segs.length !== 3 || !/^\d+:\d+$/.test(crows.segs[0])
      || !/s$/.test(crows.segs[1]) || !/p$/.test(crows.segs[2]))
    fail('guest phone: settings pill is not the three divided segments: ' + JSON.stringify(crows.segs));
  if (!crows.set || Math.abs(crows.set.x - crows.strip.x) > 2
      || crows.set.w < crows.strip.w * 0.34 || crows.set.w > crows.strip.w * 0.65)
    fail('guest phone: settings pill is not at the tool row\'s left in its share: ' + JSON.stringify(crows.set) + ' strip ' + JSON.stringify(crows.strip));
  // Round two (Jack, 2026-12-23): the pill's share
  // cap moved up from the visual's 0.52 — the gaps
  // closing between the pill and Characters and
  // between the columns gave the pill the freed
  // width on purpose, so it now runs wider than the
  // reference's own proportion (measured 0.603 of
  // the strip at 390).
  if (crows.segClip.some(c => c))
    fail('guest phone: a settings segment is clipped inside the pill: ' + JSON.stringify(crows.segs));
  // The dividers between the segments are short inset
  // strokes, not full height borders (Jack, 2026-12-23:
  // "the lines | on the 9:16 | 5s | 720p button dont
  // need to touch and make complete borders from
  // eachother"): no border-left on the segments, and
  // the floating stroke stands clear of both edges.
  if (crows.segDiv.slice(1).some(d => d.bl !== '0px'
      || !(d.divH > 6 && d.divH <= crows.set.h * 0.6)))
    fail('guest phone: segment dividers are not short inset strokes: ' + JSON.stringify(crows.segDiv));
  if (!(crows.set.y >= crows.strip.y - 2 && crows.set.bottom <= crows.strip.bottom + 8))
    fail('guest phone: settings pill does not ride in the tool row band: ' + JSON.stringify(crows));
  ok('guest phone: Add media and Enhance ride under the prompt, the tool row is the settings pill ('
     + crows.segs.join(' | ') + ') then ' + crows.cols.join(' / ') + ' with Start, End and Motion among the '
     + crows.held.length + ' tools under More, model bar shows ' + crows.name + ' whole');

  const badgeT = await page.evaluate(() =>
    getComputedStyle(document.querySelector('#nav-pricing-badge')).transform);
  if (badgeT !== 'none') fail('guest phone: badge is still rotated: ' + badgeT);
  ok('guest phone: badge sits straight');

  const fit = await page.evaluate((cardBox) => {
    const bad = [];
    const inside = (el, name) => {
      if (!el.getClientRects().length) return;
      const r = el.getBoundingClientRect();
      if (r.left < cardBox.x - 1 || r.right > cardBox.x + cardBox.width + 1)
        bad.push(name + ' ' + JSON.stringify({ l: r.left, r: r.right }));
      if (el.scrollWidth > el.clientWidth + 1)
        bad.push(name + ' text clipped');
    };
    document.querySelectorAll('#modes button').forEach(b => inside(b, 'mode tab ' + b.textContent.trim()));
    inside(document.querySelector('#improve'), 'improve');
    document.querySelectorAll('#strip .mini').forEach(c => inside(c, 'chip ' + c.textContent.trim()));
    return bad;
  }, card);
  if (fit.length) fail('guest phone: composer rows spill past the card: ' + fit.join('; '));
  ok('guest phone: tabs row, Enhance and every chip sit inside the card');

  // The bot check: rendered, below the extras row, and
  // out of the first screenful.
  // The widget render races the harness in this
  // environment: the app renders on config resolve and on
  // window load, and with the stub api script both triggers
  // can miss (probed directly on the production bytes: the
  // stub loads, the page's renderBotChecks exists, no page
  // errors, and a manual call renders the widget and its
  // token at once). The same flake was recorded on pristine
  // code by the earlier fit pass. So the wait polls first,
  // then fires the page's own load trigger once, exactly
  // what the load event would have called, and polls again.
  // The assertions below still require the real rendered
  // box and a readable token in the container.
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
  const layout = await page.evaluate(() => {
    const r = s => { const e = document.querySelector(s); if (!e) return null; const b = e.getBoundingClientRect(); return { top: b.top + scrollY, bottom: b.bottom + scrollY }; };
    return { bot: r('.mfx-botchecks'), extras: r('#extras'), value: r('#value-strip'),
      ih: window.innerHeight,
      widget: !!document.querySelector('#botcheck2 [data-ts-stub]') };
  });
  if (!layout.widget) fail('guest phone: bot check widget never rendered into its container');
  if (!layout.bot || !layout.extras) fail('guest phone: bot check or extras row missing');
  if (!(layout.bot.top >= layout.extras.bottom - 2))
    fail('guest phone: bot check is not below the extras row: ' + JSON.stringify(layout));
  // The stack hugs the composer now (Jack, 2026-12-22:
  // "remove these big spaces"): the viewport height
  // margins that pushed the bot check below the first
  // screenful are gone, so on a 390 by 844 phone the
  // widget lands inside the first screenful again.
  if (!(layout.bot.top < 844))
    fail('guest phone: bot check is stretched out of the first screenful: top=' + layout.bot.top);
  // The gap between the pills row and the bot check is
  // a fixed 16px (Jack, 2026-12-22): it was 15 percent
  // of the hero height, then halved to 7.5 percent
  // (8.85svh), but a viewport height term grows with
  // the window and stretched to about 128px on his
  // tall desktop window. Fixed px cannot stretch.
  // The fine print stays under the bot check.
  const botGap = layout.bot.top - layout.extras.bottom;
  const wantBotGap = 16;
  if (Math.abs(botGap - wantBotGap) > 3)
    fail('guest phone: gap between the pills row and the bot check is not a fixed 16px: gap='
      + botGap + ' want=' + wantBotGap + ' ' + JSON.stringify(layout));
  if (!layout.value || !(layout.value.top >= layout.bot.bottom - 2))
    fail('guest phone: fine print is not under the bot check: ' + JSON.stringify(layout));
  if (!token) fail('guest phone: bot check produced no token in its new position');
  ok('guest phone: bot check renders below the extras row at y=' + Math.round(layout.bot.top)
     + ' (first screenful ends at 844), the gap above it is ' + botGap.toFixed(1)
     + 'px (fixed, no viewport height term), the fine print sits under it at y='
     + Math.round(layout.value.top) + ', and its token reads back, len=' + token.length);

  await page.evaluate(() => window.scrollTo(0, 0));
  await page.waitForTimeout(400);
  await page.screenshot({ path: SHOTS + '/mobile-guest-first.png' });

  await page.evaluate(() => document.querySelector('.mfx-botchecks').scrollIntoView({ block: 'center' }));
  await page.waitForTimeout(700);
  await page.screenshot({ path: SHOTS + '/mobile-guest-botcheck.png' });

  // The Surprise me and Make a movie pills carry the
  // composer card's navy, not a black fill (Jack,
  // 2026-12-22): their computed background is the card
  // gradient (39, 44, 86 into 23, 27, 57), never the old
  // near black 12, 12, 22.
  const pillFill = await page.evaluate(() =>
    [...document.querySelectorAll('#extras button')]
      .map(b => getComputedStyle(b).backgroundImage));
  if (pillFill.length < 2)
    fail('guest phone: extras row holds fewer than two pills: ' + pillFill.length);
  for (const f of pillFill) {
    if (!/39, 44, 86/.test(f) || !/23, 27, 57/.test(f) || /12, 12, 22/.test(f))
      fail('guest phone: extras pill fill is not the composer navy: ' + f);
  }
  ok('guest phone: Surprise me and Make a movie pills wear the composer navy, not black');

  // Mode tabs switch and the composer stays alive.
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.locator('[data-action="mode:1"]').first().click();
  await page.waitForTimeout(900);
  const imgPressed = await page.evaluate(() =>
    document.querySelector('#modes button[aria-pressed="true"]').textContent.trim());
  if (!/Image/.test(imgPressed)) fail('guest phone: Image tab did not take the press: ' + imgPressed);
  await page.screenshot({ path: SHOTS + '/mobile-guest-image-mode.png' });
  await page.locator('[data-action="mode:2"]').first().click();
  await page.waitForTimeout(900);
  const audPressed = await page.evaluate(() =>
    document.querySelector('#modes button[aria-pressed="true"]').textContent.trim());
  if (!/Audio/.test(audPressed)) fail('guest phone: Audio tab did not take the press: ' + audPressed);
  await page.locator('[data-action="mode:0"]').first().click();
  await page.waitForTimeout(900);
  ok('guest phone: mode tabs switch Video Image Audio and back');

  // The model picker opens with rows.
  await page.locator('[data-action="model"]').first().click();
  await page.waitForTimeout(1100);
  const rows = await page.locator('#results .row').count();
  if (!rows) fail('guest phone: model picker opened with no rows');
  await page.screenshot({ path: SHOTS + '/mobile-guest-picker.png' });
  await page.locator('#sheet [data-action="close"]').first().click();
  await page.waitForTimeout(500);
  ok('guest phone: model picker opens with ' + rows + ' rows');

  // Settings routing (Jack, 2026-12-22): the settings
  // bar opens the editor on Output, never on Characters;
  // the Characters column opens the Characters panel.
  // The two routes stay separate.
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
  await page.locator('#strip .pill.settings .seg').first().click();
  await page.waitForTimeout(900);
  const ost = await edState();
  if (!ost.open) fail('guest phone: settings pill in the tool row did not open the editor');
  if (ost.tab !== 'Output')
    fail('guest phone: settings bar opens the editor on ' + JSON.stringify(ost.tab) + ', not Output');
  if (!ost.fields.includes('Shape') || !ost.fields.includes('Size'))
    fail('guest phone: Output page lacks the output fields: ' + JSON.stringify(ost.fields));
  if (ost.charpanel) fail('guest phone: settings bar opened the Characters panel');
  await page.screenshot({ path: SHOTS + '/mobile-guest-settings-output.png' });
  await page.locator('#editor [data-action="cancel"]').first().click();
  await page.waitForTimeout(700);
  if (!await vis(page, '#mainCard'))
    fail('guest phone: Cancel did not bring the card back after Output');
  await page.locator('#strip > button.mini[data-action="edit:Characters"]').first().click();
  await page.waitForTimeout(900);
  const cst = await edState();
  if (!cst.open) fail('guest phone: Characters column did not open the editor');
  if (cst.tab !== 'Characters')
    fail('guest phone: Characters column opens the editor on ' + JSON.stringify(cst.tab) + ', not Characters');
  if (!cst.charpanel) fail('guest phone: Characters column opened no Characters panel');
  await page.screenshot({ path: SHOTS + '/mobile-guest-characters.png' });
  await page.locator('#editor [data-action="cancel"]').first().click();
  await page.waitForTimeout(700);
  ok('guest phone: settings bar opens Output (' + ost.fields.join(', ')
     + '), Characters column opens the Characters panel');

  // More opens the rest of the rail, and a row in it
  // still fires its own control: the Look row opens the
  // settings editor at the Look group, and Cancel backs
  // out of it.
  await page.locator('[data-action="guestmore"]').first().click();
  await page.waitForTimeout(700);
  const moreRows = await page.locator('#sheetBody .guestrow').count();
  if (moreRows < 4) fail('guest phone: More sheet holds too few tools: ' + moreRows);
  await page.screenshot({ path: SHOTS + '/mobile-guest-more.png' });
  const lookRow = page.locator('#sheetBody .guestrow', { hasText: 'Look' }).first();
  await lookRow.click();
  await page.waitForTimeout(900);
  if (!await vis(page, '#editor')) fail('guest phone: the Look row under More did not open its editor');
  await page.locator('#editor [data-action="cancel"]').first().click();
  await page.waitForTimeout(700);
  if (!await vis(page, '#mainCard')) fail('guest phone: Cancel did not bring the card back');
  ok('guest phone: More opens ' + moreRows + ' held tools and its Look row opens the Look editor');

  // The Start row under More fires the frame picker
  // exactly as the old Start column did (Jack,
  // 2026-12-23: Start, End and Motion live inside More
  // now and stay fully functional from there).
  await page.locator('[data-action="guestmore"]').first().click();
  await page.waitForTimeout(700);
  const startRow = page.locator('#sheetBody .guestrow', { hasText: 'Start' }).first();
  await startRow.click();
  await page.waitForTimeout(900);
  const gSheet = await page.evaluate(() =>
    document.querySelector('#sheet').textContent);
  if (!gSheet.includes('Add start frame'))
    fail('guest phone: the Start row under More did not open "Add start frame": ' + gSheet.slice(0, 120));
  await page.locator('#sheet [data-action="close"]').first().click();
  await page.waitForTimeout(500);
  ok('guest phone: the Start row under More opens "Add start frame"');

  // The hamburger reaches language and Pricing.
  await page.locator('#nav-burger').click();
  await page.waitForTimeout(500);
  if (!await page.evaluate(() => document.querySelector('header').classList.contains('mf-burger-open')))
    fail('guest phone: hamburger did not open the menu');
  if (!await vis(page, '#nav-pricing')) fail('guest phone: Pricing not reachable in the menu');
  if (!await vis(page, '#lang-btn')) fail('guest phone: language not reachable in the menu');
  if (!await vis(page, '#nav-signin')) fail('guest phone: sign in not reachable in the menu');
  await page.screenshot({ path: SHOTS + '/mobile-guest-menu.png' });
  await page.locator('#lang-btn').click();
  await page.waitForTimeout(400);
  if (!await vis(page, '#lang-menu')) fail('guest phone: language menu did not open inside the panel');
  await page.locator('#lang-menu button[data-lang="es"]').click();
  await page.waitForTimeout(500);
  const langNow = await page.evaluate(() => document.documentElement.lang || document.querySelector('#nav-pricing-text').textContent);
  ok('guest phone: language menu works inside the panel (pricing label now: ' + langNow + ')');
  await page.locator('#nav-burger').click();
  await page.waitForTimeout(400);
  await page.locator('#nav-pricing').click();
  await page.waitForURL('**/pricing', { timeout: 8000 });
  ok('guest phone: Pricing in the menu lands on /pricing');
  await page.goto('http://mf.local/', { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('body.mf-guest', { timeout: 30000 });
  await page.waitForTimeout(1200);

  // Bottom tabs land where their names say.
  await page.locator('.mf-bottomnav [data-mfnav="tab-clone"]').click();
  await page.waitForTimeout(700);
  if (!await vis(page, '#clone-pane')) fail('guest phone: Clone bottom tab did not open the clone pane');
  await page.locator('.mf-bottomnav [data-mfnav="tab-clip"]').click();
  await page.waitForTimeout(700);
  if (!await vis(page, '#clip-pane')) fail('guest phone: Clip bottom tab did not open the clip pane');
  await page.locator('.mf-bottomnav [data-mfnav="tab-create"]').click();
  await page.waitForTimeout(700);
  if (!await vis(page, '#create-pane')) fail('guest phone: Create bottom tab did not open the create pane');
  await page.locator('.mf-bottomnav a[href="/gallery"]').click();
  await page.waitForURL('**/gallery', { timeout: 8000 });
  await page.goBack();
  await page.waitForSelector('body.mf-guest', { timeout: 30000 });
  await page.waitForTimeout(800);
  await page.locator('.mf-bottomnav a[href="/library"]').click();
  await page.waitForURL('**/library', { timeout: 8000 });
  ok('guest phone: bottom tabs land on Create, Clip, Clone, Gallery, Library');
  if (errs.length) fail('guest phone page errors: ' + errs.join(' ; '));
  await page.close();
}

// ---------- Signed in phone: unchanged ----------
{
  const page = await browser.newPage({ viewport: { width: 390, height: 844 }, hasTouch: true });
  const errs = await wire(page, true);
  await page.goto('http://mf.local/', { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('.mfx-hero', { timeout: 30000 });
  await page.waitForFunction(() => document.getElementById('profile').style.display !== 'none', { timeout: 30000 });
  await page.waitForTimeout(1500);
  if (await page.evaluate(() => document.body.classList.contains('mf-guest')))
    fail('signed in phone: guest class leaked onto a signed in view');
  if (await vis(page, '#nav-burger')) fail('signed in phone: hamburger shows for a signed in visitor');
  const skyState = await page.evaluate(() => {
    const el = document.querySelector('.mf-sky');
    const cs = getComputedStyle(el);
    const r = s => { const e = document.querySelector(s); if (!e) return null;
      const b = e.getBoundingClientRect();
      return { top: b.top + scrollY, bottom: b.bottom + scrollY }; };
    return { bg: cs.backgroundImage, opacity: cs.opacity,
             sky: r('.mf-sky'), hero: r('.mfx-hero') };
  });
  if (!/day-sky-v3\.webp/.test(skyState.bg))
    fail('signed in phone: backdrop is not the daytime meadow photo: ' + skyState.bg);
  if (skyState.opacity !== '1')
    fail('signed in phone: sky layer is dimmed: ' + skyState.opacity);
  if (!skyState.sky || !skyState.hero
      || !(skyState.sky.bottom >= skyState.hero.bottom - 2
           && skyState.sky.bottom <= skyState.hero.bottom + 8))
    fail('signed in phone: backdrop photo does not cover the whole hero flow: '
         + JSON.stringify(skyState));
  const pressed = await page.evaluate(() => {
    const b = document.querySelector('#modes button[aria-pressed="true"]');
    const cs = getComputedStyle(b);
    return { bg: cs.backgroundImage, color: cs.color };
  });
  if (!/rgb\(238, 207, 252\)/.test(pressed.bg)
      || pressed.color !== 'rgb(35, 20, 72)')
    fail('signed in phone: active mode tab does not match the unified visual (pale lavender pill, dark navy text): ' + JSON.stringify(pressed));
  // Latest models grid (Jack, 2026-12-23: "these r
  // cluttered/overlapping"): at phone width the cards
  // must fit their two tracks: no page overflow, no
  // card outside the screen, no two cards overlapping,
  // no badge clipped by its card or the screen edge.
  await page.waitForFunction(
    () => document.querySelectorAll('.models .showcase-rail .mcard2').length >= 4,
    { timeout: 30000 });
  const grid = await page.evaluate(() => {
    const vw = window.innerWidth;
    const cards = [...document.querySelectorAll('.models .showcase-rail .mcard2')];
    const rect = el => { const b = el.getBoundingClientRect();
      return { x: b.x, y: b.y + scrollY, w: b.width, h: b.height, right: b.right, bottom: b.bottom + scrollY }; };
    return { vw, docW: document.documentElement.scrollWidth,
      cards: cards.map(c => ({ name: (c.querySelector('.mcard2-name') || {}).textContent || '',
        r: rect(c),
        badges: [...c.querySelectorAll('.mbadge')].map(b => ({ t: b.textContent, r: rect(b) })) })) };
  });
  const gridBad = [];
  if (grid.docW > grid.vw + 1) gridBad.push('page overflows to ' + grid.docW + 'px');
  for (const c of grid.cards) {
    if (c.r.x < -1 || c.r.right > grid.vw + 1) gridBad.push(c.name + ' outside the screen');
    for (const b of c.badges) {
      if (b.r.x < c.r.x - 1 || b.r.right > c.r.right + 1 || b.r.right > grid.vw + 1)
        gridBad.push('badge ' + b.t + ' on ' + c.name + ' clipped');
    }
  }
  for (let i = 0; i < grid.cards.length; i++)
    for (let j = i + 1; j < grid.cards.length; j++) {
      const a = grid.cards[i].r, b = grid.cards[j].r;
      if (Math.min(a.right, b.right) - Math.max(a.x, b.x) > 1
          && Math.min(a.bottom, b.bottom) - Math.max(a.y, b.y) > 1)
        gridBad.push(grid.cards[i].name + ' overlaps ' + grid.cards[j].name);
    }
  if (gridBad.length) fail('signed in phone: Latest models grid broken: ' + gridBad.join(' ; '));
  ok('signed in phone: Latest models grid fits the phone, ' + grid.cards.length + ' cards in their tracks, no overlap, no clipped badges');
  // The unification (Jack, 2026-12-23: "The signed in
  // vs signed out composers should look the same to
  // this one not different versions like they are
  // now"): the signed in composer is the visual's
  // composer, element for element — the same rows in
  // the same order as the guest phone above (mode
  // track, prompt, Add media and Enhance, the tool row
  // with the settings pill at its left then Characters,
  // Refs and More, Start, End and Motion under More,
  // the model bar full width beneath the row) and the
  // same white Generate cloud under the card. These
  // pins mirror the guest phone's own pins on purpose:
  // the two views must not drift apart again.
  const tb = await page.evaluate(() => {
    const R = sel => { const el = document.querySelector(sel);
      if (!el) return null; const r = el.getBoundingClientRect();
      return { x: r.x, y: r.y, w: r.width, h: r.height, bottom: r.bottom, right: r.right }; };
    const cols = [...document.querySelectorAll('#strip > button.mini')]
      .filter(m => m.getClientRects().length)
      .map(m => m.textContent.trim().split(/\s+/)[0]);
    const held = [...document.querySelectorAll('#strip .mf-held > button.mini')]
      .map(m => m.dataset.action);
    const segs = [...document.querySelectorAll('#strip .pill.settings .seg')]
      .map(sg => sg.textContent.trim());
    const gen = document.querySelector('#toolbar .primary.generate');
    const addLabel = document.querySelector('#toolbar .pill.add .add-label');
    return { cols, held, segs,
      set: R('#strip .pill.settings'), strip: R('#strip'),
      model: R('#toolbar .pill.model'), gen: R('#toolbar .primary.generate'),
      card: R('#mainCard'), composer: R('.mfx-hero .composer'),
      genBg: gen ? getComputedStyle(gen).backgroundImage : '',
      addText: addLabel ? addLabel.textContent : '' };
  });
  if (tb.addText !== 'Add media')
    fail('signed in phone: Add media is not the plain text action: ' + JSON.stringify(tb));
  if (JSON.stringify(tb.cols) !== JSON.stringify(['Characters', 'Refs', 'More']))
    fail('signed in phone: tool row columns differ from the signed out view: ' + JSON.stringify(tb.cols));
  if (!tb.held.includes('source:Start') || !tb.held.includes('source:End')
      || !tb.held.includes('edit:Motion'))
    fail('signed in phone: Start, End and Motion are not held under More: ' + JSON.stringify(tb.held));
  if (tb.segs.length !== 3 || !/^\d+:\d+$/.test(tb.segs[0])
      || !/s$/.test(tb.segs[1]) || !/p$/.test(tb.segs[2]))
    fail('signed in phone: settings pill is not the three divided segments: ' + JSON.stringify(tb.segs));
  if (!tb.set || Math.abs(tb.set.x - tb.strip.x) > 2
      || tb.set.w < tb.strip.w * 0.34 || tb.set.w > tb.strip.w * 0.65)
    fail('signed in phone: settings pill is not at the tool row\'s left in its share: ' + JSON.stringify(tb));
  // The share cap matches the signed out pin: round
  // two's closed gaps widened the pill on purpose
  // (Jack, 2026-12-23), on both scopes alike.
  if (!tb.model || Math.abs(tb.model.w - tb.card.w) > 2)
    fail('signed in phone: model bar is not full width like the signed out view: ' + JSON.stringify(tb));
  if (!tb.gen || !(tb.gen.y > tb.composer.y + tb.composer.h - 6))
    fail('signed in phone: Generate cloud is not under the card: ' + JSON.stringify(tb));
  if (Math.abs(tb.gen.w - 0.86 * tb.card.w) > 2.5)
    fail('signed in phone: Generate cloud is not 86 percent of the card width like the signed out view: ' + JSON.stringify(tb.gen));
  if (!/cloud-guest-v5\.svg/.test(tb.genBg))
    fail('signed in phone: Generate is not the white reference cloud: ' + tb.genBg.slice(0, 80));
  ok('signed in phone: the unified composer — settings pill (' + tb.segs.join(' | ')
     + ') at the tool row\'s left, then ' + tb.cols.join(' / ') + ', Start, End and Motion among the '
     + tb.held.length + ' tools under More, model bar full width, white cloud under the card at 86 percent');
  // The settings pill opens the editor on Output from
  // the tool row, the same routing as signed out.
  const edState2 = () => page.evaluate(() => {
    const e = document.querySelector('#editor');
    const tab = document.querySelector('#tooltabs button[aria-pressed="true"]');
    return { open: !!(e && !e.hidden),
      tab: tab ? tab.textContent.trim() : '',
      fields: [...document.querySelectorAll('#values [data-field]')]
        .map(x => x.dataset.field) };
  });
  await page.locator('#strip .pill.settings .seg').first().click();
  await page.waitForTimeout(900);
  const ost2 = await edState2();
  if (!ost2.open) fail('signed in phone: settings pill in the tool row did not open the editor');
  if (ost2.tab !== 'Output')
    fail('signed in phone: settings pill opens the editor on ' + JSON.stringify(ost2.tab) + ', not Output');
  if (!ost2.fields.includes('Shape') || !ost2.fields.includes('Size'))
    fail('signed in phone: Output page lacks the output fields: ' + JSON.stringify(ost2.fields));
  await page.locator('#editor [data-action="cancel"]').first().click();
  await page.waitForTimeout(700);
  if (!await vis(page, '#mainCard'))
    fail('signed in phone: Cancel did not bring the card back after Output');
  ok('signed in phone: settings pill in the tool row opens the editor on Output (' + ost2.fields.join(', ') + ')');
  // More opens Start, End and Motion, and each row
  // fires its own control: Start and End open their
  // frame sheets, Motion opens its editor group.
  for (const [label, title] of [['Start', 'Add start frame'], ['End', 'Add end frame']]) {
    await page.locator('[data-action="guestmore"]').first().click();
    await page.waitForTimeout(700);
    const rowCount = await page.locator('#sheetBody .guestrow').count();
    if (rowCount < 3) fail('signed in phone: More sheet holds too few rows: ' + rowCount);
    const row = page.locator('#sheetBody .guestrow', { hasText: label }).first();
    await row.click();
    await page.waitForTimeout(900);
    const sheetText = await page.evaluate(() =>
      document.querySelector('#sheet').textContent);
    if (!sheetText.includes(title))
      fail('signed in phone: the ' + label + ' row under More did not open "' + title + '": '
        + sheetText.slice(0, 120));
    if (!await page.locator('#sheetBody [data-action="browse"]').count())
      fail('signed in phone: the ' + label + ' sheet has no Choose files row');
    await page.screenshot({ path: SHOTS + '/mobile-signedin-more-' + label.toLowerCase() + '.png' });
    await page.locator('#sheet [data-action="close"]').first().click();
    await page.waitForTimeout(500);
    ok('signed in phone: More holds Start, End and Motion; the ' + label + ' row opens "' + title + '"');
  }
  await page.locator('[data-action="guestmore"]').first().click();
  await page.waitForTimeout(700);
  const motionRow = page.locator('#sheetBody .guestrow', { hasText: 'Motion' }).first();
  await motionRow.click();
  await page.waitForTimeout(900);
  const mst = await edState2();
  if (!mst.open || mst.tab !== 'Motion')
    fail('signed in phone: the Motion row under More did not open the Motion editor: ' + JSON.stringify(mst));
  await page.locator('#editor [data-action="cancel"]').first().click();
  await page.waitForTimeout(700);
  if (!await vis(page, '#mainCard'))
    fail('signed in phone: Cancel did not bring the card back after Motion');
  ok('signed in phone: the Motion row under More opens the Motion editor');
  await page.screenshot({ path: SHOTS + '/mobile-signedin-phone.png' });
  // The Clip tab keeps the photo, undimmed (Jack,
  // 2026-12-22: the daytime standard covers Clip and
  // Clone too, and the tab dim no longer darkens it).
  await page.locator('.mf-bottomnav [data-mfnav="tab-clip"]').click();
  await page.waitForTimeout(700);
  if (!await vis(page, '#clip-pane')) fail('signed in phone: Clip bottom tab did not open the clip pane');
  const clipSky = await page.evaluate(() => {
    const cs = getComputedStyle(document.querySelector('.mf-sky'));
    return { bg: cs.backgroundImage, opacity: cs.opacity };
  });
  if (!/day-sky-v3\.webp/.test(clipSky.bg) || clipSky.opacity !== '1')
    fail('signed in phone: Clip tab lost or dimmed the daytime photo: ' + JSON.stringify(clipSky));
  await page.locator('.mf-bottomnav [data-mfnav="tab-create"]').click();
  await page.waitForTimeout(700);
  ok('signed in phone: Clip tab keeps the daytime photo undimmed');
  if (errs.length) fail('signed in phone page errors: ' + errs.join(' ; '));
  await page.close();
}

// ---------- Prompt only image lane on phone (Jack,
// 2026-12-22: "bro still on mobile"): the strip holds
// one group chip plus the no input note. The chip must
// sit at the content inset at natural width with the
// note fully readable inside the card, never starved
// to its own padding with its label spilling off the
// card edge (guest) and never running past the strip's
// right edge with its tail clipped (signed in). ------
for (const [name, signedIn] of [['guest', false], ['signed in', true]]) {
  const page = await browser.newPage({ viewport: { width: 390, height: 844 }, hasTouch: true });
  const errs = await wire(page, signedIn);
  await page.goto('http://mf.local/?model=grok_imagine_image', { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('.mfx-hero', { timeout: 30000 });
  await page.waitForTimeout(1500);
  await page.locator('[data-action="mode:1"]').first().click();
  await page.waitForTimeout(1000);
  const M = await page.evaluate(() => {
    const R = el => { if (!el) return null; const r = el.getBoundingClientRect();
      return { x: r.x, y: r.y, w: r.width, h: r.height, right: r.right,
        sw: el.scrollWidth, cw: el.clientWidth }; };
    return { chip: R(document.querySelector('#strip > button.mini')),
      note: R(document.querySelector('#strip > .mini.note')),
      model: R(document.querySelector('#toolbar .pill.model')),
      setpill: R(document.querySelector('#strip .pill.settings')),
      strip: R(document.querySelector('#strip')),
      card: R(document.querySelector('.mfx-hero .composer')) };
  });
  if (!M.chip || !M.note) fail(name + ' phone prompt-only: group chip or note missing: ' + JSON.stringify(M));
  if (M.chip.w < 40)
    fail(name + ' phone prompt-only: group chip starved to ' + M.chip.w + 'px wide');
  // The settings pill heads the row in the unified
  // phone composer (Jack, 2026-12-23: one design for
  // signed in and signed out), so the chip's inset is
  // the spot right after it, past the note layout's
  // 10px column gap, on both scopes alike.
  const inset = M.setpill
    ? M.setpill.x + M.setpill.w + 10
    : M.model.x;
  if (Math.abs(M.chip.x - inset) > 2)
    fail(name + ' phone prompt-only: chip not at the content inset: chip x=' + M.chip.x + ' inset x=' + inset);
  if (M.note.x < M.card.x - 1 || M.note.right > M.card.right + 1)
    fail(name + ' phone prompt-only: note spills outside the card: ' + JSON.stringify(M.note)
      + ' card ' + JSON.stringify(M.card));
  if (M.note.sw > M.note.cw + 1)
    fail(name + ' phone prompt-only: note text is clipped: ' + JSON.stringify(M.note));
  if (!(M.note.y >= M.chip.y + M.chip.h - 2))
    fail(name + ' phone prompt-only: note is not under the chip: ' + JSON.stringify(M));
  ok(name + ' phone prompt-only image row aligned: chip ' + Math.round(M.chip.w)
     + 'px wide at the inset, note on its own line inside the card');
  await page.screenshot({ path: SHOTS + '/mobile-' + (signedIn ? 'signedin' : 'guest') + '-image-prompt-only.png' });
  if (errs.length) fail(name + ' phone prompt-only page errors: ' + errs.join(' ; '));
  await page.close();
}

// ---------- Guest desktop: unchanged ----------
{
  const page = await browser.newPage({ viewport: { width: 1363, height: 936 } });
  const errs = await wire(page, false);
  await page.goto('http://mf.local/', { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('body.mf-guest', { timeout: 30000 });
  await page.waitForTimeout(1500);
  if (await vis(page, '#nav-burger')) fail('guest desktop: hamburger shows on desktop');
  if (!await vis(page, '#nav-pricing')) fail('guest desktop: Pricing missing from the bar');
  const btn = await box(page, '#nav-get-started');
  const badge = await box(page, '#nav-pricing-badge');
  if (!btn || !badge) fail('guest desktop: Get started or badge has no box');
  if (!(badge.y >= btn.y + btn.height - 2))
    fail('guest desktop: badge no longer hangs under Get started: ' + JSON.stringify({ btn, badge }));
  const sky = await page.evaluate(() =>
    getComputedStyle(document.querySelector('.mf-sky')).backgroundImage);
  if (!/sky\.webp/.test(sky) || /day-sky/.test(sky)) fail('guest desktop: backdrop changed: ' + sky);
  await page.screenshot({ path: SHOTS + '/desktop-guest.png' });
  ok('guest desktop: bar unchanged, badge hangs under Get started, night sky');
  if (errs.length) fail('guest desktop page errors: ' + errs.join(' ; '));
  await page.close();
}

// ---------- Guest phone at 360 and 390 with the pill's
// longest values: 9:16 | 120s | 1080p reads whole, and
// the tool row's gaps are the round two couple of px
// (Jack, 2026-12-23: the live pill \"look[s] a little
// too crammed\", its last value clipped at the pill's
// edge; round one closed space between the rail's
// columns and inset the dividers, round two closed
// the gaps further — \"remove more space between the
// 9:16 | 120s | 1080p pill and Characters. As well as
// the space between Characters and Refs and Refs and
// ... More\" — and gave the freed width to the pill).
// Close ups of the row land in the pill divider proof
// folder's round2 set. ----
const ROUND2 = SHOTS.slice(0, SHOTS.lastIndexOf('/')) + '/moonfactory-pill-divider-proof/round2';
mkdirSync(ROUND2, { recursive: true });
for (const w of [360, 390]) {
  const tag = 'guest ' + w + ' longest';
  const page = await browser.newPage({ viewport: { width: w, height: 844 }, hasTouch: true });
  const errs = await wire(page, false);
  await page.goto('http://mf.local/', { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('body.mf-guest', { timeout: 30000 });
  await page.waitForTimeout(1500);
  await page.locator('#strip .pill.settings .seg').first().click();
  await page.waitForTimeout(900);
  await page.selectOption('#values [data-field=\"Length\"]', '120s');
  await page.selectOption('#values [data-field=\"Size\"]', '1080p');
  await page.waitForTimeout(300);
  await page.locator('#editor [data-action=\"done\"]').first().click();
  await page.waitForTimeout(800);
  const m = await page.evaluate(() => {
    const pill = document.querySelector('#strip .pill.settings');
    const pr = pill.getBoundingClientRect();
    const segs = [...pill.querySelectorAll('.seg')].map(sg => {
      const span = sg.querySelector('span');
      const ps = getComputedStyle(sg, '::before');
      return { text: sg.textContent.trim(),
        clip: sg.scrollWidth > sg.clientWidth + 1,
        spanClip: span ? span.scrollWidth > span.clientWidth + 1 : true,
        bl: getComputedStyle(sg).borderLeftWidth,
        divH: ps.content === 'none' ? 0 : parseFloat(ps.height) || 0 };
    });
    const minis = [...document.querySelectorAll('#strip > button.mini')]
      .filter(x => x.offsetParent !== null)
      .map(x => { const r = x.getBoundingClientRect();
        return { label: x.textContent.trim(), x: r.x, w: r.width }; });
    const gaps = minis.length ? [minis[0].x - pr.right] : [];
    for (let i = 1; i < minis.length; i++)
      gaps.push(minis[i].x - (minis[i - 1].x + minis[i - 1].w));
    return { segs, pillH: pr.height, pillW: pr.width, gaps };
  });
  if (JSON.stringify(m.segs.map(s => s.text)) !== JSON.stringify(['9:16', '120s', '1080p']))
    fail(tag + ': the pill does not hold the longest values: ' + JSON.stringify(m.segs));
  if (m.segs.some(s => s.clip || s.spanClip))
    fail(tag + ': a settings segment is clipped: ' + JSON.stringify(m.segs));
  if (m.gaps.length !== 3 || m.gaps.some(gp => gp < 2 || gp > 4.5))
    fail(tag + ': the tool row gaps are not the tightened couple of px: '
      + JSON.stringify(m.gaps.map(gp => Math.round(gp * 10) / 10)));
  if (m.segs.slice(1).some(s => s.bl !== '0px' || !(s.divH > 6 && s.divH <= m.pillH * 0.6)))
    fail(tag + ': segment dividers are not short inset strokes: ' + JSON.stringify(m.segs));
  await page.screenshot({ path: SHOTS + '/mobile-guest-' + w + '-pill-longest.png' });
  const stripBox = await page.evaluate(() => {
    const r = document.querySelector('#strip').getBoundingClientRect();
    return { x: Math.max(0, r.x - 4), y: Math.max(0, r.y - 10),
      width: r.width + 8, height: r.height + 20 };
  });
  await page.screenshot({ path: ROUND2 + '/phone-' + w + '-pill-closeup.png', clip: stripBox });
  ok(tag + ': the longest pill (9:16 | 120s | 1080p) reads whole at ' + Math.round(m.pillW)
     + 'px wide, row gaps ' + m.gaps.map(gp => gp.toFixed(1)).join('/')
     + 'px, dividers floating at ' + m.segs[1].divH + 'px of the ' + Math.round(m.pillH) + 'px pill');
  if (errs.length) fail(tag + ' page errors: ' + errs.join(' ; '));
  await page.close();
}

// ---------- Guest phone at 360 and 430: the reference
// layout fits the screen and keeps its proportions ----
for (const w of [360, 430]) {
  const page = await browser.newPage({ viewport: { width: w, height: 844 }, hasTouch: true });
  const errs = await wire(page, false);
  await page.goto('http://mf.local/', { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('body.mf-guest', { timeout: 30000 });
  await page.waitForTimeout(1500);
  const m = await page.evaluate(() => {
    const doc = document.documentElement;
    const cloud = document.querySelector('#toolbar .primary.generate').getBoundingClientRect();
    const card = document.querySelector('#mainCard').getBoundingClientRect();
    const composer = document.querySelector('.mfx-hero .composer').getBoundingClientRect();
    const cols = [...document.querySelectorAll('#strip > button.mini')]
      .filter(x => x.getClientRects().length).length;
    const r = s => { const e = document.querySelector(s); if (!e) return null;
      const b = e.getBoundingClientRect();
      return { top: b.top + scrollY, bottom: b.bottom + scrollY }; };
    return { sw: doc.scrollWidth, iw: window.innerWidth, ih: window.innerHeight,
      cw: cloud.width, ch: cloud.height, cardW: card.width, cols,
      gap: cloud.top - composer.bottom,
      offCenter: Math.abs((cloud.left + cloud.width / 2) - (composer.left + composer.width / 2)),
      composerW: composer.width, cloudBottom: cloud.bottom,
      sky: r('.mf-sky'), hero: r('.mfx-hero'),
      extras: r('#extras'), bot: r('.mfx-botchecks'), value: r('#value-strip') };
  });
  if (m.sw > m.iw) fail('guest ' + w + ': page is wider than the screen: ' + JSON.stringify(m));
  if (Math.abs(m.cw - 0.86 * m.cardW) > 2.5) fail('guest ' + w + ': cloud is not 86 percent of card width: ' + JSON.stringify(m));
  if (Math.abs(m.ch - m.cw * 339 / 1825) > 6) fail('guest ' + w + ': cloud proportions off: ' + JSON.stringify(m));
  if (m.cols !== 3) fail('guest ' + w + ': tool row is not the visual\'s three columns beside the settings pill: ' + JSON.stringify(m));
  // The cloud's 4 percent move and centering, and the
  // under cloud block's flow (pills, bot check with its
  // fixed 16px gap, fine print), at this width.
  if (Math.abs(m.gap - (1 + 0.04 * m.composerW)) > 2.5)
    fail('guest ' + w + ': cloud did not move down 4 percent of the card width: ' + JSON.stringify(m));
  if (m.offCenter > 1.5) fail('guest ' + w + ': cloud is not centered under the card: ' + JSON.stringify(m));
  if (!m.extras || !m.bot || !m.value)
    fail('guest ' + w + ': the block under the cloud is missing a row: ' + JSON.stringify(m));
  if (!(m.extras.top >= m.cloudBottom - 2))
    fail('guest ' + w + ': pills row overlaps the cloud: ' + JSON.stringify(m));
  if (Math.abs((m.bot.top - m.extras.bottom) - 16) > 3)
    fail('guest ' + w + ': gap between the pills row and the bot check is not a fixed 16px: ' + JSON.stringify(m));
  if (!(m.value.top >= m.bot.top - 2))
    fail('guest ' + w + ': fine print is not under the bot check: ' + JSON.stringify(m));
  if (!m.sky || !m.hero || !(m.sky.bottom >= m.hero.bottom - 2 && m.sky.bottom <= m.hero.bottom + 8))
    fail('guest ' + w + ': backdrop photo does not cover the whole hero flow: ' + JSON.stringify(m));
  await page.screenshot({ path: SHOTS + '/mobile-guest-' + w + '.png' });
  ok('guest ' + w + ': page fits the screen, cloud at 86 percent of card width in proportion, three tool columns beside the settings pill, '
    + 'cloud ' + m.gap.toFixed(1) + 'px under the ' + Math.round(m.composerW) + 'px card and centered, '
    + 'bot check gap ' + (m.bot.top - m.extras.bottom).toFixed(1) + 'px');
  if (errs.length) fail('guest ' + w + ' page errors: ' + errs.join(' ; '));
  await page.close();
}

console.log('MOBILE SIGNEDOUT PROOF PASS');
await browser.close();
"""


def main():
    node = shutil.which("node")
    if not node:
        print("FAIL node is not available")
        return 1
    work = Path(tempfile.mkdtemp(prefix="mf-mobile-signedout-"))
    (work / "shell.html").write_text(
        app._split_studio_shell(app.APP_HTML, app.APP_ETAG))
    for name, (body, _mt) in app._STUDIO_ASSETS.items():
        (work / name).write_bytes(body)
    (work / "config.json").write_text(build_config())
    (work / "ts-stub.js").write_text(TS_STUB_JS)
    PROOF_DIR.mkdir(parents=True, exist_ok=True)
    driver = work / "mobile_signedout_driver.mjs"
    driver.write_text(DRIVER)
    run = subprocess.run(
        [node, str(driver), str(work), str(ROOT / "webtests"),
         str(PROOF_DIR), str(ROOT / "platform" / "cinematic"),
         str(work / "ts-stub.js")],
        capture_output=True, text=True, timeout=600)
    out = run.stdout + run.stderr
    print(out.strip()[-4000:])
    if "MOBILE SIGNEDOUT PROOF PASS" not in out:
        print("FAIL")
        return 1
    print("PASS mobile_signedout_proof ->", PROOF_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
