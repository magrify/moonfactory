// Auth card positioning proof (Jack, 2026-12-22): the
// sign in card must be fully reachable at any window
// height — centered when it fits, and when it is taller
// than the window its top starts under the backdrop's
// top padding (28px) with the rest reachable by
// scrolling. The margin:auto pass centered a tall card
// on a box taller than the screen and cut its top off.
import { createRequire } from 'module';
import { readFileSync, readdirSync } from 'fs';
import { join } from 'path';
const require = createRequire(join(process.argv[3], '/'));
const { chromium } = require('playwright-core');
const DIR = process.argv[2];
const OUT = process.argv[4];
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

async function serve(page, pageHtml) {
  await page.route('**/*', async route => {
    const url = new URL(route.request().url());
    const p = url.pathname;
    if (p === '/' || p === '') return route.fulfill({ contentType: 'text/html', body: pageHtml });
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

const cardState = (page) => page.evaluate(() => {
  const auth = document.getElementById('auth');
  const card = document.querySelector('.auth-card');
  const r = card.getBoundingClientRect();
  return {
    top: Math.round(r.top * 10) / 10,
    bottom: Math.round(r.bottom * 10) / 10,
    height: Math.round(r.height * 10) / 10,
    scrollTop: auth.scrollTop,
    scrollHeight: auth.scrollHeight,
    clientHeight: auth.clientHeight,
  };
});

async function openPanel(page) {
  await page.evaluate(() => { window.openAuthPanel && openAuthPanel(); });
  await page.waitForFunction(() => {
    const a = document.getElementById('auth');
    return a && a.style.display !== 'none'
      && document.querySelector('.auth-card').getBoundingClientRect().height > 0;
  }, { timeout: 15000 });
  await page.waitForTimeout(600);
}

const browser = await chromium.launch();

// ---------- tall desktop: the card fits and centers ----------
{
  const page = await browser.newPage({ viewport: { width: 1500, height: 1000 } });
  await serve(page, shell);
  await page.goto('http://mf.local/', { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('header', { timeout: 30000 });
  await page.waitForTimeout(2500);
  await openPanel(page);
  const s = await cardState(page);
  console.log('TALL DESKTOP 1500x1000', JSON.stringify(s));
  ok(s.top >= 0, 'tall desktop: card top above the viewport: ' + s.top);
  if (s.height <= 1000) {
    const want = (1000 - s.height) / 2;
    ok(Math.abs(s.top - want) <= 2,
       'tall desktop: card not centered, top ' + s.top + ' want ~' + want);
    ok(s.bottom <= 1000, 'tall desktop: card bottom past the viewport: ' + s.bottom);
  }
  await page.screenshot({ path: join(OUT, 'auth-pos-tall-desktop.png') });
  await page.close();
}

// ---------- short desktop: card taller than the window ----------
{
  const page = await browser.newPage({ viewport: { width: 1280, height: 700 } });
  await serve(page, shell);
  await page.goto('http://mf.local/', { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('header', { timeout: 30000 });
  await page.waitForTimeout(2500);
  await openPanel(page);
  let s = await cardState(page);
  console.log('SHORT DESKTOP 1280x700 (providers)', JSON.stringify(s));
  ok(s.top >= 0, 'short desktop: card top above the viewport: ' + s.top);
  if (s.height > s.clientHeight - 56) {
    ok(Math.abs(s.top - 28) <= 1,
       'short desktop: tall card does not start at the top padding, top ' + s.top);
  }
  // Force the tallest shape: open the email form.
  await page.click('#auth-email-toggle');
  await page.waitForTimeout(600);
  await page.evaluate(() => { document.getElementById('auth').scrollTop = 0; });
  await page.waitForTimeout(300);
  s = await cardState(page);
  console.log('SHORT DESKTOP 1280x700 (email form open)', JSON.stringify(s));
  ok(s.height > 700, 'short desktop: email form card should exceed the window, height ' + s.height);
  ok(Math.abs(s.top - 28) <= 1,
     'short desktop: card top at scroll start is ' + s.top + ', want 28 (the top padding)');
  await page.screenshot({ path: join(OUT, 'auth-pos-short-desktop-top.png') });
  const bottom = await page.evaluate(() => {
    const auth = document.getElementById('auth');
    auth.scrollTop = auth.scrollHeight;
    const r = document.querySelector('.auth-card').getBoundingClientRect();
    return { bottom: Math.round(r.bottom * 10) / 10, vh: window.innerHeight };
  });
  await page.waitForTimeout(300);
  console.log('SHORT DESKTOP scrolled to bottom', JSON.stringify(bottom));
  ok(bottom.bottom <= bottom.vh + 1,
     'short desktop: card bottom unreachable, bottom ' + bottom.bottom + ' of ' + bottom.vh);
  await page.screenshot({ path: join(OUT, 'auth-pos-short-desktop-bottom.png') });
  await page.close();
}

// ---------- phone ----------
{
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
  await serve(page, shell);
  await page.goto('http://mf.local/', { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('header', { timeout: 30000 });
  await page.waitForTimeout(2500);
  await openPanel(page);
  const s = await cardState(page);
  console.log('PHONE 390x844', JSON.stringify(s));
  ok(s.top >= 0, 'phone: card top above the viewport: ' + s.top);
  if (s.height > s.clientHeight - 56) {
    ok(Math.abs(s.top - 28) <= 1,
       'phone: tall card does not start at the top padding, top ' + s.top);
  } else {
    const want = (844 - s.height) / 2;
    ok(Math.abs(s.top - want) <= 2,
       'phone: card not centered, top ' + s.top + ' want ~' + want);
  }
  await page.screenshot({ path: join(OUT, 'auth-pos-phone.png') });
  await page.close();
}

// ---------- standalone sign in page, short window ----------
{
  const page = await browser.newPage({ viewport: { width: 1280, height: 700 } });
  await serve(page, authPage);
  await page.goto('http://mf.local/', { waitUntil: 'domcontentloaded' });
  await page.waitForFunction(() => {
    const a = document.getElementById('auth');
    return a && a.style.display !== 'none'
      && document.querySelector('.auth-card').getBoundingClientRect().height > 0;
  }, { timeout: 15000 });
  await page.waitForTimeout(600);
  const s = await cardState(page);
  console.log('STANDALONE 1280x700', JSON.stringify(s));
  ok(s.top >= 0, 'standalone: card top above the viewport: ' + s.top);
  if (s.height > s.clientHeight - 56) {
    ok(Math.abs(s.top - 28) <= 1,
       'standalone: tall card does not start at the top padding, top ' + s.top);
  }
  await page.screenshot({ path: join(OUT, 'auth-pos-standalone-short.png') });
  await page.close();
}

await browser.close();
if (fails.length) {
  console.log('AUTH POSITION PROOF FAIL\n' + fails.join('\n'));
  process.exit(1);
}
console.log('AUTH POSITION PROOF PASS');
