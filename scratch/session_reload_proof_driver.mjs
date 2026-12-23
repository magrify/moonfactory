// Session reload proof (2026-12-22): a signed in visitor
// stays signed in across a refresh, and a transient
// /api/me failure at boot (a cold start, a deploy swapping
// the container, a dropped connection) no longer signs
// anyone out — the boot retries until the server gives a
// real answer, and only a 401 renders the guest studio.
// Jack's report: "it keeps signing me out when i refresh."
// The old boot asked once and treated every failure as a
// sign out; the 503 scenario below locked it into the
// guest render even after the server recovered.
//
// Build the shell first:
//   python3 scratch/header_proof_build.py <workdir>
// Run:
//   node scratch/session_reload_proof_driver.mjs <workdir> <node_modules parent> <outdir>
import { createRequire } from 'module';
import { readFileSync } from 'fs';
import { join } from 'path';
const require = createRequire(join(process.argv[3], '/'));
const { chromium } = require('playwright-core');
const DIR = process.argv[2];
const OUT = process.argv[4];
const shell = readFileSync(join(DIR, 'shell.html'), 'utf8');
const config = readFileSync(join(DIR, 'config.json'), 'utf8');
const TOKEN = '<redacted>';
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

const browser = await chromium.launch();

async function wire(page, mode) {
  let navStart = Date.now();
  page.on('request', r => {
    if (new URL(r.url()).pathname === '/') navStart = Date.now();
  });
  await page.route('**/*', async route => {
    const url = new URL(route.request().url());
    const p = url.pathname;
    if (p === '/' || p === '') return route.fulfill({ contentType: 'text/html', body: shell });
    if (p === '/api/config') return route.fulfill({ contentType: 'application/json', body: config });
    if (p === '/api/me') {
      const cookie = route.request().headers()['cookie'] || '';
      if (!cookie.includes('mf_session=' + TOKEN)) {
        return route.fulfill({ status: 401, contentType: 'application/json', body: '{}' });
      }
      if (mode === 'flaky' && Date.now() - navStart < 3000) {
        return route.fulfill({ status: 503, contentType: 'application/json', body: '{}' });
      }
      return route.fulfill({ contentType: 'application/json', body: JSON.stringify(ME) });
    }
    if (p.startsWith('/api/')) return route.fulfill({ contentType: 'application/json', body: '{}' });
    return route.fulfill({ status: 404, body: '' });
  });
}

const state = page => page.evaluate(() => {
  const vis = id => {
    const el = document.getElementById(id);
    if (!el) return 'missing';
    const cs = getComputedStyle(el);
    return (cs.display !== 'none' && !el.hidden) ? 'visible' : 'hidden';
  };
  return { profile: vis('profile'), balance: vis('mast-balance'),
    signin: vis('nav-signin'),
    guestClass: document.body.classList.contains('mf-guest') };
});

// 1) Signed in: first load, then a full reload. The header
// must come back signed in both times.
{
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  await ctx.addCookies([{ name: 'mf_session', value: TOKEN, url: 'http://mf.local/' }]);
  const page = await ctx.newPage();
  await wire(page, 'ok');
  await page.goto('http://mf.local/', { waitUntil: 'domcontentloaded' });
  await page.waitForTimeout(4000);
  let s = await state(page);
  ok(s.profile === 'visible' && !s.guestClass, 'first load: not signed in ' + JSON.stringify(s));
  await page.screenshot({ path: join(OUT, 'signed-in-before-reload.png') });
  await page.reload({ waitUntil: 'domcontentloaded' });
  await page.waitForTimeout(4000);
  s = await state(page);
  ok(s.profile === 'visible' && s.balance === 'visible' && !s.guestClass,
     'after reload: session dropped ' + JSON.stringify(s));
  await page.screenshot({ path: join(OUT, 'signed-in-after-reload.png') });
  await ctx.close();
}

// 2) Signed in, but /api/me 503s for the first seconds of
// the load (cold start / deploy swap), then recovers. The
// boot must land signed in on its own, with no reload and
// no guest lock-in.
{
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  await ctx.addCookies([{ name: 'mf_session', value: TOKEN, url: 'http://mf.local/' }]);
  const page = await ctx.newPage();
  await wire(page, 'flaky');
  await page.goto('http://mf.local/', { waitUntil: 'domcontentloaded' });
  await page.waitForTimeout(9000);
  const s = await state(page);
  ok(s.profile === 'visible' && !s.guestClass,
     'transient 503: locked into guest ' + JSON.stringify(s));
  await page.screenshot({ path: join(OUT, 'transient-recovered.png') });
  await ctx.close();
}

// 3) No cookie: the 401 still renders the guest studio.
{
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await ctx.newPage();
  await wire(page, 'ok');
  await page.goto('http://mf.local/', { waitUntil: 'domcontentloaded' });
  await page.waitForTimeout(3500);
  const s = await state(page);
  ok(s.signin === 'visible' && s.guestClass,
     'signed out: guest studio missing ' + JSON.stringify(s));
  await ctx.close();
}

await browser.close();
if (fails.length) {
  console.log('FAIL session_reload_proof');
  for (const f of fails) console.log(' -', f);
  process.exit(1);
}
console.log('PASS session_reload_proof');
