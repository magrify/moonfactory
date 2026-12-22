import { createRequire } from 'module';
import { readFileSync, readdirSync } from 'fs';
import { join } from 'path';
const require = createRequire(join(process.argv[3], '/'));
const { chromium } = require('playwright-core');
const DIR = process.argv[2];
const OUT = process.argv[4];
const shell = readFileSync(join(DIR, 'shell.html'), 'utf8');
const terms = readFileSync(join(DIR, 'terms.html'), 'utf8');
const gallery = readFileSync(join(DIR, 'gallery.html'), 'utf8');
const library = readFileSync(join(DIR, 'library.html'), 'utf8');
const apidocs = readFileSync(join(DIR, 'apidocs.html'), 'utf8');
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
    if (p === '/gallery') return route.fulfill({ contentType: 'text/html', body: gallery });
    if (p === '/library') return route.fulfill({ contentType: 'text/html', body: library });
    if (p === '/api-docs') return route.fulfill({ contentType: 'text/html', body: apidocs });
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

const FOOT_LINKS = ['/?mode=video', '/?mode=image', '/?mode=audio',
  '/?tab=clip', '/?tab=clone', '/library#characters', '/?model=soul2',
  '/?model=soul_id', '/pricing', '/api-docs', '/api-docs#agents',
  '/gallery', '/#star-chart', '/help', 'https://magrify.com',
  '/acceptable-use', '/cookie-notice', '/terms', '/privacy',
  '/affiliate-terms', '/security', 'https://x.com/moonfactoryapp'];
const MODEL_LINKS = {
  'Seedance 2.5': 'seedance', 'Veo 3.1': 'veo3', 'Kling 4.0': 'kling4',
  'MiniMax H3': 'minimax_h3', 'PixVerse V7': 'pixverse_v7',
  'Wan 2.2': 'wan2.2', 'Grok Imagine Video 1.5': 'grok15',
  'Hailuo 2.3': 'hailuo23', 'LTX 2.3': 'ltx23', 'Vidu Q4': 'vidu_q4',
  'Gemini Omni 1.2 Flash': 'omni12', 'Nano Banana Pro': 'nano_banana_pro',
  'Nano Banana 3': 'nano_banana_3', 'Seedream 5.0 Pro': 'seedream5pro',
  'GPT Image 2.5 Flare': 'gpt_image25_flare', 'Flux 2 Pro': 'flux2_pro',
  'Z-Image Turbo': 'house', 'Qwen Image Edit': 'qwen_edit_unc',
};
const HEADS = ['Create', 'Video Models', 'Image Models',
  'Characters & Soul', 'Platform', 'Resources', 'Company', 'Legal'];

async function footerData(page) {
  return page.evaluate(() => {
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
    const cols = [...f.querySelectorAll('.foot-col')];
    const wraps = [...f.querySelectorAll('.foot-colwrap')];
    const tag = f.querySelector('.foot-tag');
    const groups = f.querySelector('.foot-groups');
    const top = f.querySelector('.foot-top');
    return {
      hrefs,
      cookieBtn: !!f.querySelector('#foot-cookie-settings'),
      heads: [...f.querySelectorAll('.foot-head')].map(e => e.textContent),
      cols: cols.length, wraps: wraps.length,
      colX: [...new Set(cols.map(c => Math.round(c.getBoundingClientRect().x)))].length,
      wrapX: [...new Set(wraps.map(c => Math.round(c.getBoundingClientRect().x)))].length,
      wrapW: wraps.length ? Math.round(wraps[0].getBoundingClientRect().width) : -1,
      topDisplay: getComputedStyle(top).display,
      groupsDisplay: getComputedStyle(groups).display,
      tagSize: parseFloat(getComputedStyle(tag).fontSize),
      tagText: tag.textContent.trim(),
      tagBottom: tag.getBoundingClientRect().bottom,
      groupsTop: groups.getBoundingClientRect().top,
      copyCenterDelta: Math.abs((cr.x + cr.width / 2) - (fr.x + fr.width / 2)),
      copyLines: Math.round(cr.height / parseFloat(getComputedStyle(copy).fontSize) / 1.4),
      row2ScrollW: row2.scrollWidth, row2ClientW: row2.clientWidth,
      footOverflow: f.scrollWidth - f.clientWidth,
      footSpill,
      addr: f.querySelector('.foot-addr')?.textContent,
    };
  });
}

function checkFooter(data, label) {
  ok(data, label + ': no footer found');
  if (!data) return;
  for (const h of FOOT_LINKS) {
    ok(data.hrefs.includes(h), label + ': footer lost link ' + h);
  }
  for (const [label2, pid] of Object.entries(MODEL_LINKS)) {
    ok(data.hrefs.includes('/?model=' + pid),
       label + ': footer lost model ' + label2 + ' (' + pid + ')');
  }
  const count = h => data.hrefs.filter(x => x === h).length;
  ok(count('/help') === 1, label + ': /help x' + count('/help'));
  ok(count('/support') === 0, label + ': /support still present');
  ok(count('/gallery') === 1, label + ': /gallery x' + count('/gallery'));
  ok(data.cols === 8, label + ': groups = ' + data.cols);
  ok(data.wraps === 5, label + ': wrappers = ' + data.wraps);
  ok(JSON.stringify(data.heads) === JSON.stringify(HEADS),
     label + ': group heads ' + JSON.stringify(data.heads));
  ok(data.tagText === 'What will you create?',
     label + ': tagline ' + JSON.stringify(data.tagText));
  ok(data.copyCenterDelta < 4, label + ': copyright off center by ' + data.copyCenterDelta + 'px');
  ok(data.copyLines === 1, label + ': copyright wraps to ' + data.copyLines + ' lines');
  ok(data.row2ScrollW <= data.row2ClientW + 1,
     label + ': utility row overflows (' + data.row2ScrollW + ' > ' + data.row2ClientW + ')');
  ok(data.footOverflow <= 0 && data.footSpill === 0,
     label + ': footer itself spills (' + data.footOverflow + 'px, ' + data.footSpill + ' elements)');
  ok(data.addr === '539 W Commerce St Suite 4805, Dallas, TX 75208',
     label + ': address ' + data.addr);
}

const browser = await chromium.launch({
  executablePath: process.env.HOME + '/.cache/ms-playwright/chromium-1228/chrome-linux64/chrome',
  args: ['--no-sandbox'],
});

async function shotFooter(page, label, file) {
  const foot = page.locator('footer');
  await foot.scrollIntoViewIfNeeded();
  await page.waitForTimeout(400);
  await foot.screenshot({ path: join(OUT, file) });
  console.log(label, 'shot', file);
}

// Desktop studio footer: the row state.
{
  const page = await browser.newPage({ viewport: { width: 1500, height: 950 } });
  await serve(page);
  await page.goto('http://mf.local/', { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('footer', { timeout: 30000 });
  await page.waitForTimeout(2500);
  const d = await footerData(page);
  checkFooter(d, 'studio-desktop');
  if (d) {
    ok(d.topDisplay === 'flex', 'studio-desktop: top is ' + d.topDisplay + ', not the row');
    ok(d.wrapX === 5 && d.wrapW > 0,
       'studio-desktop: wrappers form ' + d.wrapX + ' columns (w=' + d.wrapW + ')');
    ok(d.tagSize === 40, 'studio-desktop: tagline is ' + d.tagSize + 'px, not 40');
    console.log('studio-desktop', JSON.stringify({ cols: d.cols, wrapX: d.wrapX, tagSize: d.tagSize, links: d.hrefs.length }));
  }
  await shotFooter(page, 'studio-desktop', 'footer-desktop.png');
  await page.close();
}
// Tablet studio footer: groups flow 3 across, tagline on
// its own row (Higgsfield's middle state).
{
  const page = await browser.newPage({ viewport: { width: 900, height: 1000 } });
  await serve(page);
  await page.goto('http://mf.local/', { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('footer', { timeout: 30000 });
  await page.waitForTimeout(2500);
  const d = await footerData(page);
  checkFooter(d, 'studio-tablet');
  if (d) {
    ok(d.groupsDisplay === 'grid', 'studio-tablet: groups display ' + d.groupsDisplay);
    ok(d.colX === 3, 'studio-tablet: groups flow ' + d.colX + ' across, not 3');
    ok(d.wrapW === 0, 'studio-tablet: wrappers still take space (w=' + d.wrapW + ')');
    ok(d.tagBottom <= d.groupsTop + 1,
       'studio-tablet: tagline is not on its own row above the groups');
    console.log('studio-tablet', JSON.stringify({ colX: d.colX, tagSize: d.tagSize }));
  }
  await shotFooter(page, 'studio-tablet', 'footer-tablet.png');
  await page.close();
}
// Phone studio footer: 2 across, small tagline.
{
  const page = await browser.newPage({ viewport: { width: 393, height: 850 } });
  await serve(page);
  await page.goto('http://mf.local/', { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('footer', { timeout: 30000 });
  await page.waitForTimeout(2500);
  const d = await footerData(page);
  checkFooter(d, 'studio-phone');
  if (d) {
    ok(d.colX === 2, 'studio-phone: groups flow ' + d.colX + ' across, not 2');
    ok(d.tagSize === 24, 'studio-phone: tagline is ' + d.tagSize + 'px, not 24');
    console.log('studio-phone', JSON.stringify({ colX: d.colX, tagSize: d.tagSize }));
  }
  await shotFooter(page, 'studio-phone', 'footer-phone.png');
  await page.close();
}
// Desktop info page footer (Terms rides _INFO_FOOTER).
{
  const page = await browser.newPage({ viewport: { width: 1500, height: 950 } });
  await serve(page);
  await page.goto('http://mf.local/terms', { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('footer', { timeout: 30000 });
  await page.waitForTimeout(800);
  const d = await footerData(page);
  checkFooter(d, 'info-desktop');
  await shotFooter(page, 'info-desktop', 'footer-info-desktop.png');
  await page.close();
}
// Library footer (the string-concatenated one).
{
  const page = await browser.newPage({ viewport: { width: 1500, height: 950 } });
  await serve(page);
  await page.goto('http://mf.local/library', { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('footer', { timeout: 30000 });
  await page.waitForTimeout(800);
  const d = await footerData(page);
  checkFooter(d, 'library-desktop');
  const chars = await page.evaluate(() => !!document.querySelector('#characters'));
  ok(chars, 'library: #characters anchor target missing');
  await page.close();
}
// API docs: the agents anchor the MCP and CLI entry needs.
{
  const page = await browser.newPage({ viewport: { width: 1500, height: 950 } });
  await serve(page);
  await page.goto('http://mf.local/api-docs#agents', { waitUntil: 'domcontentloaded' });
  await page.waitForTimeout(600);
  const agents = await page.evaluate(() => {
    const h = document.querySelector('#agents');
    return h ? { text: h.textContent.trim(), top: h.getBoundingClientRect().top } : null;
  });
  ok(agents && agents.text === 'Agents and the command line',
     'api-docs: #agents heading ' + JSON.stringify(agents));
  ok(agents && agents.top < 400,
     'api-docs: #agents did not land in view (top=' + (agents && agents.top) + ')');
  await page.close();
}
// Deep links: the band's studio entries land with their
// surface picked.
async function composerState(page) {
  return page.evaluate(() => {
    const model = document.querySelector('#toolbar .model, #toolbar [data-action="model"]');
    const pressed = [...document.querySelectorAll('#modes button')]
      .find(b => b.getAttribute('aria-pressed') === 'true');
    return {
      model: model ? model.getAttribute('aria-label') : null,
      mode: pressed ? pressed.textContent.trim() : null,
      clip: getComputedStyle(document.querySelector('#clip-pane')).display,
      clone: getComputedStyle(document.querySelector('#clone-pane')).display,
      tabClip: document.querySelector('#tab-clip')?.className,
      tabClone: document.querySelector('#tab-clone')?.className,
    };
  });
}
async function deepLink(query, expect, label, waitSel) {
  const page = await browser.newPage({ viewport: { width: 1500, height: 950 } });
  await serve(page);
  await page.goto('http://mf.local/' + query, { waitUntil: 'domcontentloaded' });
  await page.waitForSelector(waitSel || '#toolbar [data-action="model"]',
    { timeout: 30000, state: 'visible' });
  await page.waitForTimeout(1800);
  const st = await composerState(page);
  for (const [k, v] of Object.entries(expect)) {
    ok(st[k] === v, label + ': ' + k + ' = ' + JSON.stringify(st[k]) + ', want ' + JSON.stringify(v));
  }
  console.log(label, JSON.stringify(st));
  await page.close();
}
await deepLink('?model=seedance', { model: 'Model Seedance 2.5', mode: 'Video' }, 'dl-seedance');
await deepLink('?model=veo3', { model: 'Model Veo 3.1', mode: 'Video' }, 'dl-veo3');
await deepLink('?model=soul2', { model: 'Model Soul 2.0', mode: 'Image' }, 'dl-soul2');
await deepLink('?model=house', { model: 'Model Z-Image Turbo', mode: 'Image' }, 'dl-house');
await deepLink('?mode=audio', { mode: 'Audio' }, 'dl-mode-audio');
await deepLink('?mode=image', { mode: 'Image' }, 'dl-mode-image');
await deepLink('?tab=clip', { clip: 'block' }, 'dl-tab-clip', '#clip-pane');
await deepLink('?tab=clone', { clone: 'block' }, 'dl-tab-clone', '#clone-pane');

await browser.close();
if (fails.length) {
  console.log('FOOTER PROOF FAIL\n' + fails.join('\n'));
  process.exit(1);
}
console.log('FOOTER PROOF PASS');
