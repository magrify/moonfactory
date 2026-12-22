// Auth card last line centering proof (Jack, 2026-12-22):
// the verify email line at the bottom of the sign in card
// rendered left aligned while every other line in the card
// centered. It now wears the card's centered fineprint
// class. This driver measures the line's center against
// the card's center in the studio overlay and on the
// standalone sign in page, and screenshots the card.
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

const measure = () => {
  const card = document.querySelector('.auth-card');
  const ps = [...document.querySelectorAll('#auth .auth-card p')];
  const line = ps.find(p => p.textContent.includes('New accounts must verify'));
  const terms = ps.find(p => p.textContent.includes('By continuing, you agree'));
  const out = { found: !!line, termsFound: !!terms };
  if (card && line) {
    const cr = card.getBoundingClientRect();
    const lr = line.getBoundingClientRect();
    // Measure the text's own center: the line is one text
    // run, so use a range over its text node.
    const range = document.createRange();
    range.selectNodeContents(line);
    const tr = range.getBoundingClientRect();
    out.cardCenter = cr.left + cr.width / 2;
    out.lineBoxCenter = lr.left + lr.width / 2;
    out.textCenter = tr.left + tr.width / 2;
    out.textDelta = Math.abs(out.textCenter - out.cardCenter);
    out.textAlign = getComputedStyle(line).textAlign;
    out.classes = line.className;
    if (terms) {
      const tRange = document.createRange();
      tRange.selectNodeContents(terms);
      const ttr = tRange.getBoundingClientRect();
      out.termsAlign = getComputedStyle(terms).textAlign;
      out.termsTextDelta = Math.abs((ttr.left + ttr.width / 2) - out.cardCenter);
    }
  }
  return out;
};

function checkMeasure(mm, label) {
  ok(mm.found, label + ': the verify email line is missing');
  if (!mm.found) return;
  ok(mm.textAlign === 'center',
    label + ': verify line text-align is "' + mm.textAlign + '", not center');
  ok(mm.textDelta <= 2,
    label + ': verify line text center is ' + mm.textDelta.toFixed(2) + 'px off the card center');
  ok(mm.classes.includes('auth-fineprint'),
    label + ': verify line classes are "' + mm.classes + '", missing auth-fineprint');
  console.log(label.toUpperCase(), JSON.stringify(mm));
}

const browser = await chromium.launch({ executablePath: EXE });

// ---------------- desktop: studio overlay card ----------------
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
  checkMeasure(await page.evaluate(measure), 'desktop overlay');
  const card = await page.$('.auth-card');
  if (card) await card.screenshot({ path: join(OUT, 'auth-card-last-line-centered.png') });
  await page.close();
}

// ---------------- standalone sign in page ----------------
{
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
  await serve(page);
  await page.goto('http://proof.local/signin', { waitUntil: 'load' });
  await page.waitForTimeout(900);
  const auth = await page.$('#auth');
  if (auth) await auth.evaluate(el => { el.style.display = ''; });
  await page.waitForTimeout(400);
  checkMeasure(await page.evaluate(measure), 'standalone page');
  await page.close();
}

await browser.close();
if (fails.length) {
  console.log('AUTH CENTERLINE PROOF FAIL');
  for (const f of fails) console.log(' - ' + f);
  process.exit(1);
}
console.log('AUTH CENTERLINE PROOF PASS');
