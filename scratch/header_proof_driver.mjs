import { createRequire } from 'module';
import { readFileSync, readdirSync } from 'fs';
import { join } from 'path';
const require = createRequire(join(process.argv[3], '/'));
const { chromium } = require('playwright-core');
const DIR = process.argv[2];
const OUT = process.argv[4];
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

const browser = await chromium.launch();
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
    'nav-get-started', 'nav-pricing-badge', 'profile', 'mast-balance']);
  console.log('OUT', JSON.stringify(m, null, 1));
  ok(m['lang-btn'] && m['nav-signin'] && m['nav-signin'].display !== 'none',
     'signed out: account icon not visible');
  ok(m['lang-btn'].x < m['nav-signin'].x, 'signed out: account icon not right of language');
  ok(m['nav-signin'].x < m['nav-pricing'].x, 'signed out: Pricing not right of account icon');
  ok(m['nav-pricing'].x < m['nav-get-started'].x, 'signed out: Get started not right of Pricing');
  ok(m['nav-signin'].radius === '12px', 'signed out: account icon radius ' + m['nav-signin'].radius);
  ok(m['nav-signin'].bg === 'rgba(255, 255, 255, 0.03)', 'signed out: account icon bg ' + m['nav-signin'].bg);
  ok(m['lang-btn'].bg === m['nav-signin'].bg && m['lang-btn'].radius === m['nav-signin'].radius,
     'signed out: account icon does not match language button');
  ok(m['nav-pricing'].borderTop === '0px', 'signed out: Pricing border ' + m['nav-pricing'].borderTop);
  ok(m['nav-pricing'].bg === 'rgba(255, 255, 255, 0.03)', 'signed out: Pricing fill ' + m['nav-pricing'].bg);
  ok(m['nav-pricing'].radius === '12px', 'signed out: Pricing radius ' + m['nav-pricing'].radius);
  ok(m['nav-get-started'].position === 'relative', 'signed out: Get started not positioned for the badge');
  const badgeParent = await page.evaluate(() =>
    document.getElementById('nav-pricing-badge').closest('button, a')?.id);
  ok(badgeParent === 'nav-get-started', 'badge parent is ' + badgeParent);
  const badgeText = await page.evaluate(() =>
    document.getElementById('nav-pricing-badge').textContent);
  ok(badgeText === '5 FREE CLIPS', 'badge text ' + badgeText);
  await page.screenshot({ path: join(OUT, 'header-signed-out-full.png'),
    clip: { x: 0, y: 0, width: 1500, height: 130 } });
  await page.screenshot({ path: join(OUT, 'header-signed-out-closeup.png'),
    clip: { x: 830, y: 0, width: 670, height: 130 } });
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
  ok(m['lang-btn'].x < m['mast-balance'].x, 'signed in: balance not right of language');
  ok(m['mast-balance'].x < m['avatar'].x, 'signed in: balance not left of account icon');
  const sym = await page.evaluate(() => {
    const b = document.getElementById('mast-balance');
    const s = b && b.querySelector('.mf-balance-sym');
    return { text: s ? s.textContent : null,
             svgs: b ? b.querySelectorAll('svg').length : -1,
             pill: b ? b.textContent.trim() : null,
             value: document.getElementById('mast-balance-v')?.textContent };
  });
  ok(sym.text === '$', 'signed in: balance icon is not the $ glyph: ' + sym.text);
  ok(sym.svgs === 0, 'signed in: balance pill still carries icon artwork');
  ok(sym.value === '998.29', 'signed in: balance amount changed: ' + sym.value);
  ok(sym.pill === '$998.29', 'signed in: pill does not read as one $ amount: ' + sym.pill);
  ok(m['avatar'].radius === '12px', 'signed in: avatar radius ' + m['avatar'].radius);
  ok(m['avatar'].bg === 'rgba(255, 255, 255, 0.03)', 'signed in: avatar bg ' + m['avatar'].bg);
  ok(m['avatar'].w === 38 && m['avatar'].h === 38,
     'signed in: avatar box ' + m['avatar'].w + 'x' + m['avatar'].h);
  ok(m['nav-signin'].display === 'none', 'signed in: sign in icon still visible');
  ok(m['nav-pricing'].display === 'none', 'signed in: Pricing still visible');
  ok(m['nav-get-started'].display === 'none', 'signed in: Get started still visible');
  await page.screenshot({ path: join(OUT, 'header-signed-in-full.png'),
    clip: { x: 0, y: 0, width: 1500, height: 130 } });
  await page.screenshot({ path: join(OUT, 'header-signed-in-closeup.png'),
    clip: { x: 830, y: 0, width: 670, height: 130 } });
  await page.close();
}

await browser.close();
if (fails.length) {
  console.log('HEADER PROOF FAIL\n' + fails.join('\n'));
  process.exit(1);
}
console.log('HEADER PROOF PASS');
