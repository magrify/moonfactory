// Auth card brand lockup proof (Jack, 2026-12-22): the
// Get started / Sign in card tops itself with the header's
// own brand lockup — the moon mark beside the Moonfactory
// wordmark in the header's markup and colors — and the
// lone mark in a tile above the heading is gone. Measures
// the card lockup against the page header's .logo in the
// same render and pins them equal.
import { createRequire } from 'module';
import { readFileSync, readdirSync } from 'fs';
import { join } from 'path';
const require = createRequire(join(process.argv[3], '/'));
const { chromium } = require('playwright-core');
const DIR = process.argv[2];
const OUT = process.argv[4];
const EXE = process.argv[5];
const shell = readFileSync(join(DIR, 'shell.html'), 'utf8');
const authPage = readFileSync(join(DIR, 'auth.html'), 'utf8');
const config = readFileSync(join(DIR, 'config.json'), 'utf8');
const assets = {};
for (const f of readdirSync(DIR)) {
  if (f.endsWith('.js') || f.endsWith('.css')) {
    assets[f] = readFileSync(join(DIR, f));
  }
}
const fails = [];
const ok = (c, m) => { if (!c) fails.push(m); };

async function serve(page) {
  await page.route('**/*', async route => {
    const url = new URL(route.request().url());
    const p = url.pathname;
    if (p === '/' || p === '') return route.fulfill({ contentType: 'text/html', body: shell });
    if (p === '/signin') return route.fulfill({ contentType: 'text/html', body: authPage });
    if (p.startsWith('/cinematic/')) {
      const name = p.split('/').pop();
      if (assets[name]) return route.fulfill({ contentType: name.endsWith('.css') ? 'text/css' : 'text/javascript', body: assets[name] });
      return route.fulfill({ status: 404, body: '' });
    }
    if (p === '/api/config') return route.fulfill({ contentType: 'application/json', body: config });
    if (p === '/api/me') return route.fulfill({ status: 401, contentType: 'application/json', body: '{}' });
    if (p.startsWith('/api/')) return route.fulfill({ contentType: 'application/json', body: '{}' });
    return route.fulfill({ status: 404, body: '' });
  });
}

const headerMeasure = () => {
  const el = document.querySelector('header .logo');
  if (!el) return null;
  const cs = getComputedStyle(el);
  const svg = el.querySelector('svg');
  const sr = svg ? svg.getBoundingClientRect() : null;
  const em = el.querySelector('em');
  const ecs = em ? getComputedStyle(em) : null;
  return {
    fontSize: cs.fontSize, fontWeight: cs.fontWeight,
    color: cs.color, letterSpacing: cs.letterSpacing,
    svgW: sr ? sr.width : 0, svgH: sr ? sr.height : 0,
    emColor: ecs ? ecs.color : '',
    text: el.textContent.trim(),
  };
};

const browser = await chromium.launch({ executablePath: EXE });

// ---------------- desktop: studio card + header ----------------
{
  const page = await browser.newPage({ viewport: { width: 1680, height: 1000 } });
  await serve(page);
  await page.goto('http://proof.local/', { waitUntil: 'load' });
  await page.waitForTimeout(900);
  await page.screenshot({ path: join(OUT, 'header-desktop.png'),
    clip: { x: 0, y: 0, width: 760, height: 96 } });
  const head = await page.evaluate(headerMeasure);
  ok(head && head.text === 'Moonfactory', 'desktop: header lockup missing');
  await page.click('#nav-get-started');
  await page.waitForFunction(
    () => document.getElementById('auth').style.display !== 'none'
      && document.querySelector('.auth-card'), null, { timeout: 6000 })
    .catch(() => {});
  await page.waitForTimeout(500);
  const mm = await page.evaluate(() => {
    const fn = (root) => {
      const el = root.querySelector('.auth-logo');
      if (!el) return null;
      const r = el.getBoundingClientRect();
      const cs = getComputedStyle(el);
      const svg = el.querySelector('svg');
      const sr = svg ? svg.getBoundingClientRect() : null;
      const em = el.querySelector('em');
      const ecs = em ? getComputedStyle(em) : null;
      const card = root.querySelector('.auth-card');
      const cr = card ? card.getBoundingClientRect() : null;
      const h2 = root.querySelector('#auth-heading');
      const hr = h2 ? h2.getBoundingClientRect() : null;
      return {
        x: r.x, y: r.y, w: r.width, h: r.height,
        fontSize: cs.fontSize, fontWeight: cs.fontWeight,
        color: cs.color, letterSpacing: cs.letterSpacing,
        svgW: sr ? sr.width : 0, svgH: sr ? sr.height : 0,
        emColor: ecs ? ecs.color : '',
        text: el.textContent.trim(),
        centerDelta: cr ? Math.abs((r.x + r.width / 2) - (cr.x + cr.width / 2)) : 999,
        aboveHeading: hr ? r.bottom <= hr.top + 1 : false,
        tiles: root.querySelectorAll('.auth-tile').length,
      };
    };
    return fn(document);
  });
  ok(mm, 'desktop: card lockup (.auth-logo) missing');
  if (mm && head) {
    ok(mm.tiles === 0, 'desktop: the old auth tile still renders');
    ok(mm.text === 'Moonfactory', 'desktop: card wordmark text ' + mm.text);
    ok(mm.fontSize === head.fontSize,
      `desktop: card lockup font ${mm.fontSize} != header ${head.fontSize}`);
    ok(mm.fontWeight === head.fontWeight,
      `desktop: card lockup weight ${mm.fontWeight} != header ${head.fontWeight}`);
    ok(mm.color === head.color,
      `desktop: card lockup color ${mm.color} != header ${head.color}`);
    ok(mm.emColor === head.emColor,
      `desktop: card lockup accent ${mm.emColor} != header ${head.emColor}`);
    ok(mm.svgW === head.svgW && mm.svgH === head.svgH,
      `desktop: card mark ${mm.svgW}x${mm.svgH} != header ${head.svgW}x${head.svgH}`);
    ok(mm.centerDelta <= 2, 'desktop: lockup not centered in card, delta ' + mm.centerDelta);
    ok(mm.aboveHeading, 'desktop: lockup is not above the heading');
    console.log('DESKTOP card lockup', JSON.stringify(mm));
    console.log('DESKTOP header lockup', JSON.stringify(head));
  }
  await page.screenshot({ path: join(OUT, 'auth-card-desktop.png') });
  const card = await page.$('.auth-card');
  if (card) await card.screenshot({ path: join(OUT, 'auth-card-only.png') });
  await page.close();
}

// ---------------- phone ----------------
{
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
  await serve(page);
  await page.goto('http://proof.local/', { waitUntil: 'load' });
  await page.waitForTimeout(900);
  const head = await page.evaluate(headerMeasure);
  await page.evaluate(() => {
    const b = document.getElementById('nav-get-started');
    if (b) b.click();
  });
  await page.waitForTimeout(700);
  const mm = await page.evaluate(() => {
    const el = document.querySelector('.auth-logo');
    if (!el) return null;
    const cs = getComputedStyle(el);
    const svg = el.querySelector('svg');
    const sr = svg ? svg.getBoundingClientRect() : null;
    const em = el.querySelector('em');
    return {
      fontSize: cs.fontSize,
      emColor: em ? getComputedStyle(em).color : '',
      svgW: sr ? sr.width : 0, svgH: sr ? sr.height : 0,
      tiles: document.querySelectorAll('.auth-tile').length,
      text: el.textContent.trim(),
    };
  });
  ok(mm, 'phone: card lockup missing');
  if (mm && head) {
    ok(mm.tiles === 0, 'phone: the old auth tile still renders');
    ok(mm.fontSize === head.fontSize,
      `phone: card lockup font ${mm.fontSize} != header ${head.fontSize}`);
    ok(mm.emColor === head.emColor, 'phone: accent color differs from header');
    ok(mm.svgW === head.svgW, 'phone: mark size differs from header');
    console.log('PHONE card lockup', JSON.stringify(mm));
    console.log('PHONE header lockup', JSON.stringify(head));
  }
  await page.screenshot({ path: join(OUT, 'auth-card-phone.png') });
  await page.close();
}

// ---------------- standalone sign in page ----------------
{
  const page = await browser.newPage({ viewport: { width: 1680, height: 1000 } });
  await serve(page);
  await page.goto('http://proof.local/signin', { waitUntil: 'load' });
  await page.waitForTimeout(700);
  const present = await page.evaluate(() => ({
    logo: !!document.querySelector('#auth .auth-logo'),
    tiles: document.querySelectorAll('#auth .auth-tile').length,
    card: !!document.querySelector('#auth .auth-card'),
  }));
  ok(present.logo, 'standalone: card lockup missing');
  ok(present.tiles === 0, 'standalone: the old auth tile still renders');
  ok(present.card, 'standalone: card missing');
  await page.screenshot({ path: join(OUT, 'auth-page-desktop.png') });
  await page.close();
}

await browser.close();
if (fails.length) {
  console.log('AUTH LOCKUP PROOF FAIL');
  for (const f of fails) console.log(' -', f);
  process.exit(1);
}
console.log('AUTH LOCKUP PROOF PASS');
