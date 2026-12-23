// Live proof for the Top Models hide (Jack, 2026-12-22:
// "hide top models sections for now", TOP_MODELS_VISIBLE
// = False in platform/app.py). Renders the production
// home page and checks the served surface: the section
// keeps its heading, every arena element is gone, and
// no footer anywhere links to it. Saves two shots:
// the heading-only section and a footer close-up.
//
// Run:  node scratch/topmodels_hide_live_proof.mjs <outdir>
import { createRequire } from 'module';
import { join } from 'path';
import { mkdirSync } from 'fs';

const OUT = process.argv[2];
if (!OUT) { console.error('usage: node topmodels_hide_live_proof.mjs <outdir>'); process.exit(2); }
mkdirSync(OUT, { recursive: true });
const require = createRequire(join(process.cwd(), 'webtests', '/'));
const { chromium } = require('playwright-core');

const fail = m => { console.log('TOPMODELS HIDE LIVE PROOF FAIL ' + m); process.exit(1); };
const ok = m => console.log('ok - ' + m);

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
await page.goto('https://moonfactory.app/', { waitUntil: 'domcontentloaded', timeout: 120000 });
await page.waitForTimeout(6000);

const state = await page.evaluate(() => {
  const ids = ['starchart-top5', 'starchart-body', 'starchart-cats',
    'starchart-grid', 'starchart-bars', 'starchart-times', 'starchart-h2h'];
  const section = document.getElementById('star-chart');
  return {
    heading: document.getElementById('starchart-title')?.textContent || '',
    kicker: document.getElementById('starchart-kicker')?.textContent || '',
    arenaPresent: ids.filter(id => document.getElementById(id)),
    tabs: document.querySelectorAll('.starchart-tab').length,
    links: document.querySelectorAll('a[href="/#star-chart"]').length,
    sectionText: section ? section.textContent.trim().slice(0, 200) : '',
  };
});
if (!state.heading) fail('the Top Models heading is missing');
ok('heading stands: ' + state.kicker + ' / ' + state.heading);
if (state.arenaPresent.length) fail('arena elements still served: ' + state.arenaPresent.join(','));
ok('no arena elements in the served page');
if (state.tabs) fail('board tabs still served');
ok('no board tabs');
if (state.links) fail('a Top Models footer link is still served');
ok('no /#star-chart link anywhere on the page');

await page.evaluate(() => document.getElementById('star-chart')
  .scrollIntoView({ block: 'center' }));
await page.waitForTimeout(1200);
await page.screenshot({ path: join(OUT, 'topmodels-heading-only.png') });
ok('section shot saved');

await page.evaluate(() => {
  const col = [...document.querySelectorAll('.foot-col')]
    .find(n => n.getAttribute('aria-label') === 'Resources');
  if (col) col.scrollIntoView({ block: 'center' });
});
await page.waitForTimeout(1200);
await page.screenshot({ path: join(OUT, 'footer-no-top-models.png') });
ok('footer shot saved');

await browser.close();
console.log('TOPMODELS HIDE LIVE PROOF PASS');
