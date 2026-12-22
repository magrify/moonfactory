// Pricing restyle proof (Jack, 2026-12-22): Pricing wears
// the language and account buttons' fill and style — the
// dark translucent treatment — and stays the word Pricing
// only. Same served-shell harness as header_proof_driver,
// with the Pricing assertions pointed at the new rule.
import { createRequire } from 'module';
import { readFileSync, readdirSync } from 'fs';
import { join } from 'path';
const require = createRequire(join(process.argv[3], '/'));
const { chromium } = require('playwright-core');
const DIR = process.argv[2];
const OUT = process.argv[4];
const EXE = process.argv[5];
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
const fails = [];
const ok = (c, m) => { if (!c) fails.push(m); };

async function serve(page, signedIn) {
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
    if (p === '/api/me') {
      if (signedIn) return route.fulfill({ contentType: 'application/json', body: JSON.stringify(ME) });
      return route.fulfill({ status: 401, contentType: 'application/json', body: '{}' });
    }
    if (p.startsWith('/api/')) return route.fulfill({ contentType: 'application/json', body: '{}' });
    return route.fulfill({ status: 404, body: '' });
  });
}

const browser = await chromium.launch({ executablePath: EXE });
const measure = async (page, ids) => page.evaluate((ids) => {
  const out = {};
  for (const id of ids) {
    const el = document.getElementById(id);
    if (!el) { out[id] = null; continue; }
    const r = el.getBoundingClientRect();
    const cs = getComputedStyle(el);
    out[id] = {
      x: Math.round(r.x), y: Math.round(r.y),
      w: Math.round(r.width), h: Math.round(r.height),
      display: cs.display, radius: cs.borderRadius,
      bg: cs.backgroundColor, borderTop: cs.borderTopWidth,
      position: cs.position,
    };
  }
  return out;
}, ids);

// ---------------- signed out ----------------
{
  const page = await browser.newPage({ viewport: { width: 1500, height: 900 } });
  await serve(page, false);
  await page.goto('http://mf.local/', { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('header', { timeout: 30000 });
  await page.waitForTimeout(3000);
  const m = await measure(page, ['lang-btn', 'nav-signin', 'nav-pricing',
    'nav-get-started', 'nav-pricing-badge']);
  console.log('OUT', JSON.stringify(m, null, 1));
  ok(m['lang-btn'].x < m['nav-signin'].x, 'signed out: account icon not right of language');
  ok(m['nav-signin'].x < m['nav-pricing'].x, 'signed out: Pricing not right of account icon');
  ok(m['nav-pricing'].x < m['nav-get-started'].x, 'signed out: Get started not right of Pricing');
  ok(m['nav-pricing'].display !== 'none', 'signed out: Pricing not visible');
  ok(m['nav-pricing'].bg === 'rgba(255, 255, 255, 0.03)',
     'signed out: Pricing fill ' + m['nav-pricing'].bg);
  ok(m['nav-pricing'].radius === '12px', 'signed out: Pricing radius ' + m['nav-pricing'].radius);
  ok(m['nav-pricing'].borderTop === '0px', 'signed out: Pricing border ' + m['nav-pricing'].borderTop);
  ok(m['nav-pricing'].h === 38, 'signed out: Pricing height ' + m['nav-pricing'].h);
  ok(m['nav-pricing'].bg === m['lang-btn'].bg
     && m['nav-pricing'].radius === m['lang-btn'].radius,
     'signed out: Pricing does not match the language button');
  ok(m['nav-pricing'].bg === m['nav-signin'].bg
     && m['nav-pricing'].radius === m['nav-signin'].radius,
     'signed out: Pricing does not match the account button');
  const pricingText = await page.evaluate(() =>
    document.getElementById('nav-pricing').textContent.trim());
  ok(pricingText === 'Pricing', 'signed out: Pricing label is "' + pricingText + '"');
  const pricingKids = await page.evaluate(() => {
    const el = document.getElementById('nav-pricing');
    return { svg: el.querySelectorAll('svg').length,
             img: el.querySelectorAll('img').length,
             badge: el.querySelectorAll('.price-badge').length };
  });
  ok(pricingKids.svg === 0 && pricingKids.img === 0,
     'signed out: Pricing carries an icon');
  ok(pricingKids.badge === 0, 'signed out: Pricing carries the badge');
  const badgeParent = await page.evaluate(() =>
    document.getElementById('nav-pricing-badge').closest('button, a')?.id);
  ok(badgeParent === 'nav-get-started', 'badge parent is ' + badgeParent);
  await page.screenshot({ path: join(OUT, 'header-signed-out-full.png'),
    clip: { x: 0, y: 0, width: 1500, height: 130 } });
  await page.screenshot({ path: join(OUT, 'header-signed-out-closeup.png'),
    clip: { x: 830, y: 0, width: 670, height: 130 } });
  await page.hover('#nav-pricing');
  await page.waitForTimeout(300);
  const hov = await measure(page, ['nav-pricing', 'lang-btn']);
  ok(hov['nav-pricing'].bg === 'rgba(255, 255, 255, 0.06)',
     'signed out: Pricing hover fill ' + hov['nav-pricing'].bg);
  await page.close();
}

// ---------------- signed in ----------------
{
  const page = await browser.newPage({ viewport: { width: 1500, height: 900 } });
  await serve(page, true);
  await page.goto('http://mf.local/', { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('header', { timeout: 30000 });
  await page.waitForTimeout(3500);
  const m = await measure(page, ['lang-btn', 'avatar', 'mast-balance',
    'nav-signin', 'nav-pricing', 'nav-get-started']);
  console.log('IN', JSON.stringify(m, null, 1));
  ok(m['avatar'] && m['avatar'].display !== 'none', 'signed in: avatar not visible');
  ok(m['lang-btn'].x < m['avatar'].x, 'signed in: account icon not right of language');
  ok(m['avatar'].x < m['mast-balance'].x, 'signed in: balance not right of account icon');
  ok(m['avatar'].radius === '12px', 'signed in: avatar radius ' + m['avatar'].radius);
  ok(m['avatar'].bg === 'rgba(255, 255, 255, 0.03)', 'signed in: avatar bg ' + m['avatar'].bg);
  ok(m['nav-pricing'].bg === 'rgba(255, 255, 255, 0.03)',
     'signed in: Pricing fill ' + m['nav-pricing'].bg);
  ok(m['nav-pricing'].radius === '12px',
     'signed in: Pricing radius ' + m['nav-pricing'].radius);
  ok(m['nav-pricing'].bg === m['lang-btn'].bg
     && m['nav-pricing'].radius === m['lang-btn'].radius,
     'signed in: Pricing does not match the language button');
  await page.screenshot({ path: join(OUT, 'header-signed-in-full.png'),
    clip: { x: 0, y: 0, width: 1500, height: 130 } });
  await page.screenshot({ path: join(OUT, 'header-signed-in-closeup.png'),
    clip: { x: 830, y: 0, width: 670, height: 130 } });
  await page.close();
}

await browser.close();
if (fails.length) {
  console.log('PRICING PROOF FAIL\n' + fails.join('\n'));
  process.exit(1);
}
console.log('PRICING PROOF PASS');
