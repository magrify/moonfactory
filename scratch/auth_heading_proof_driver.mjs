// Auth heading brand treatment proof (Jack, 2026-12-22):
// the standalone lockup line above the Get started / Sign
// in heading is gone, and the word Moonfactory INSIDE the
// heading carries the header treatment — the moon mark
// right beside the word, Moon in the header ink and
// factory in the header accent. Both heading states are
// measured (the mode toggle rebuilds the heading), on
// desktop, phone, and the standalone sign in page.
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

const measure = (expected) => {
  const head = document.querySelector('header .logo');
  const hSvg = head ? head.querySelector('svg') : null;
  const hEm = head ? head.querySelector('em') : null;
  const h2 = document.getElementById('auth-heading');
  const brand = h2 ? h2.querySelector('.auth-brand') : null;
  const bSvg = brand ? brand.querySelector('svg') : null;
  const bEm = brand ? brand.querySelector('em') : null;
  const hr = h2 ? h2.getBoundingClientRect() : null;
  const br = brand ? brand.getBoundingClientRect() : null;
  const sr = bSvg ? bSvg.getBoundingClientRect() : null;
  return {
    lockups: document.querySelectorAll('#auth .auth-logo, #auth .auth-mark, #auth .auth-tile').length,
    headingText: h2 ? h2.textContent.trim().replace(/\s+/g, ' ') : '',
    expected,
    brandText: brand ? brand.textContent.trim() : '',
    svgSame: !!(hSvg && bSvg && hSvg.outerHTML === bSvg.outerHTML),
    emColor: bEm ? getComputedStyle(bEm).color : '',
    headerEmColor: hEm ? getComputedStyle(hEm).color : '',
    brandInk: brand ? getComputedStyle(brand).color : '',
    headerInk: head ? getComputedStyle(head).color : '',
    brandWeight: brand ? getComputedStyle(brand).fontWeight : '',
    svgW: sr ? sr.width : 0, svgH: sr ? sr.height : 0,
    inside: !!(hr && br && br.top >= hr.top - 1 && br.bottom <= hr.bottom + 1),
    oneLine: !!(hr && br && br.height <= hr.height + 1),
  };
};

function checkMeasure(mm, label) {
  ok(mm.lockups === 0, label + ': a standalone lockup element still renders (' + mm.lockups + ')');
  ok(mm.headingText === mm.expected,
    label + ': heading reads "' + mm.headingText + '", expected "' + mm.expected + '"');
  ok(mm.brandText === 'Moonfactory', label + ': brand word reads "' + mm.brandText + '"');
  ok(mm.svgSame, label + ': heading mark differs from the header moon mark');
  ok(mm.emColor !== '' && mm.emColor === mm.headerEmColor,
    label + ': factory color ' + mm.emColor + ' != header accent ' + mm.headerEmColor);
  ok(mm.brandInk === mm.headerInk,
    label + ': Moon color ' + mm.brandInk + ' != header ink ' + mm.headerInk);
  ok(mm.brandWeight === '800', label + ': brand weight ' + mm.brandWeight + ' != 800');
  ok(mm.svgW >= 24 && mm.svgW <= 30 && Math.abs(mm.svgW - mm.svgH) < 1,
    label + ': heading mark size ' + mm.svgW + 'x' + mm.svgH + ' does not sit in the heading line');
  ok(mm.inside, label + ': the treated word spills outside the heading line');
  console.log(label.toUpperCase(), JSON.stringify(mm));
}

const browser = await chromium.launch({ executablePath: EXE });

// ---------------- desktop: studio card, both states ----------------
{
  const page = await browser.newPage({ viewport: { width: 1680, height: 1000 } });
  await serve(page);
  await page.goto('http://proof.local/', { waitUntil: 'load' });
  await page.waitForTimeout(900);
  await page.click('#nav-get-started');
  await page.waitForFunction(
    () => document.getElementById('auth').style.display !== 'none'
      && document.querySelector('.auth-card'), null, { timeout: 6000 })
    .catch(() => {});
  await page.waitForTimeout(500);
  checkMeasure(await page.evaluate(measure, 'Get started with Moonfactory'), 'desktop create');
  await page.screenshot({ path: join(OUT, 'auth-heading-desktop.png') });
  const card = await page.$('.auth-card');
  if (card) await card.screenshot({ path: join(OUT, 'auth-heading-card.png') });
  await page.click('#auth-mode-link');
  await page.waitForTimeout(400);
  checkMeasure(await page.evaluate(measure, 'Sign in to Moonfactory'), 'desktop signin');
  const card2 = await page.$('.auth-card');
  if (card2) await card2.screenshot({ path: join(OUT, 'auth-heading-card-signin.png') });
  await page.close();
}

// ---------------- phone ----------------
{
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
  await serve(page);
  await page.goto('http://proof.local/', { waitUntil: 'load' });
  await page.waitForTimeout(900);
  await page.evaluate(() => {
    const b = document.getElementById('nav-get-started');
    if (b) b.click();
  });
  await page.waitForTimeout(700);
  const mm = await page.evaluate(measure, 'Get started with Moonfactory');
  checkMeasure(mm, 'phone create');
  ok(mm.oneLine, 'phone: the treated word wrapped off the heading line');
  await page.screenshot({ path: join(OUT, 'auth-heading-phone.png') });
  await page.close();
}

// ---------------- standalone sign in page ----------------
{
  const page = await browser.newPage({ viewport: { width: 1680, height: 1000 } });
  await serve(page);
  await page.goto('http://proof.local/signin', { waitUntil: 'load' });
  await page.waitForTimeout(700);
  checkMeasure(await page.evaluate(measure, 'Get started with Moonfactory'), 'standalone');
  await page.screenshot({ path: join(OUT, 'auth-heading-page.png') });
  await page.close();
}

await browser.close();
if (fails.length) {
  console.log('AUTH HEADING PROOF FAIL');
  for (const f of fails) console.log(' -', f);
  process.exit(1);
}
console.log('AUTH HEADING PROOF PASS');
