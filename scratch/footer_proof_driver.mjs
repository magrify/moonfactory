import { createRequire } from 'module';
import { readFileSync, readdirSync } from 'fs';
import { join } from 'path';
const require = createRequire(join(process.argv[3], '/'));
const { chromium } = require('playwright-core');
const DIR = process.argv[2];
const OUT = process.argv[4];
const shell = readFileSync(join(DIR, 'shell.html'), 'utf8');
const terms = readFileSync(join(DIR, 'terms.html'), 'utf8');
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
    if (p === '/terms') return route.fulfill({ contentType: 'text/html', body: terms });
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

const FOOT_LINKS = ['/pricing', '/library#characters', '/gallery',
  '/api-docs', '/acceptable-use', '/support', 'https://magrify.com',
  '/help', '/cookie-notice', '/cookie-settings', '/terms', '/privacy',
  '/affiliate-terms', '/security', 'https://x.com/moonfactoryapp'];

async function checkFooter(page, label) {
  const data = await page.evaluate(() => {
    const f = document.querySelector('footer');
    if (!f) return null;
    const hrefs = [...f.querySelectorAll('a')].map(a => a.getAttribute('href'));
    const copy = f.querySelector('.foot-copy');
    const cr = copy.getBoundingClientRect();
    const fr = f.getBoundingClientRect();
    const row2 = f.querySelector('.foot-row2');
    const vw = document.documentElement.clientWidth;
    let footSpill = 0;
    for (const el of f.querySelectorAll('*')) {
      const r = el.getBoundingClientRect();
      if (r.width && (r.right > vw + 1 || r.left < -1)) footSpill++;
    }
    return {
      hrefs,
      cookieBtn: !!f.querySelector('#foot-cookie-settings'),
      heads: [...f.querySelectorAll('.foot-head')].map(e => e.textContent),
      cols: f.querySelectorAll('.foot-col').length,
      copyCenterDelta: Math.abs((cr.x + cr.width / 2) - (fr.x + fr.width / 2)),
      copyLines: Math.round(cr.height / parseFloat(getComputedStyle(copy).fontSize) / 1.4),
      copyText: copy.textContent.trim(),
      row2ScrollW: row2.scrollWidth, row2ClientW: row2.clientWidth,
      footOverflow: f.scrollWidth - f.clientWidth,
      footSpill,
      addr: f.querySelector('.foot-addr')?.textContent,
    };
  });
  ok(data, label + ': no footer found');
  if (!data) return null;
  for (const h of FOOT_LINKS) {
    // The studio footer carries Cookie Settings as the
    // preferences button, not an anchor (pre-redesign too).
    if (h === '/cookie-settings' && data.cookieBtn) continue;
    ok(data.hrefs.includes(h), label + ': footer lost link ' + h);
  }
  ok(data.cols === 3, label + ': columns = ' + data.cols);
  ok(JSON.stringify(data.heads) === JSON.stringify(['Product', 'Resources', 'Legal']),
     label + ': column heads ' + JSON.stringify(data.heads));
  ok(data.copyCenterDelta < 4, label + ': copyright off center by ' + data.copyCenterDelta + 'px');
  ok(data.copyLines === 1, label + ': copyright wraps to ' + data.copyLines + ' lines');
  ok(data.row2ScrollW <= data.row2ClientW + 1,
     label + ': utility row overflows (' + data.row2ScrollW + ' > ' + data.row2ClientW + ')');
  ok(data.footOverflow <= 0 && data.footSpill === 0,
     label + ': footer itself spills (' + data.footOverflow + 'px, ' + data.footSpill + ' elements)');
  ok(data.addr === '539 W Commerce St Suite 4805, Dallas, TX 75208',
     label + ': address ' + data.addr);
  console.log(label, JSON.stringify({ copyCenterDelta: data.copyCenterDelta,
    copyLines: data.copyLines, footOverflow: data.footOverflow,
    links: data.hrefs.length }));
  return data;
}

const browser = await chromium.launch();

// Desktop studio footer
{
  const page = await browser.newPage({ viewport: { width: 1500, height: 950 } });
  await serve(page);
  await page.goto('http://mf.local/', { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('footer', { timeout: 30000 });
  await page.waitForTimeout(2500);
  await checkFooter(page, 'studio-desktop');
  const foot = page.locator('footer');
  await foot.scrollIntoViewIfNeeded();
  await page.waitForTimeout(400);
  await foot.screenshot({ path: join(OUT, 'footer-desktop.png') });
  await page.close();
}
// Phone studio footer
{
  const page = await browser.newPage({ viewport: { width: 393, height: 850 } });
  await serve(page);
  await page.goto('http://mf.local/', { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('footer', { timeout: 30000 });
  await page.waitForTimeout(2500);
  await checkFooter(page, 'studio-phone');
  const foot = page.locator('footer');
  await foot.scrollIntoViewIfNeeded();
  await page.waitForTimeout(400);
  await foot.screenshot({ path: join(OUT, 'footer-phone.png') });
  await page.close();
}
// Desktop info page footer (Terms rides _INFO_FOOTER)
{
  const page = await browser.newPage({ viewport: { width: 1500, height: 950 } });
  await serve(page);
  await page.goto('http://mf.local/terms', { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('footer', { timeout: 30000 });
  await page.waitForTimeout(800);
  await checkFooter(page, 'info-desktop');
  const foot = page.locator('footer');
  await foot.scrollIntoViewIfNeeded();
  await page.waitForTimeout(300);
  await foot.screenshot({ path: join(OUT, 'footer-info-desktop.png') });
  await page.close();
}

await browser.close();
if (fails.length) {
  console.log('FOOTER PROOF FAIL\n' + fails.join('\n'));
  process.exit(1);
}
console.log('FOOTER PROOF PASS');
