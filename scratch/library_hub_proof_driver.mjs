// Library Characters hub proof (Jack, 2026-12-22): the
// hub takes the composer panel's design language — saved
// characters as photo cards with name overlays, dashed
// upload areas instead of the native file input, the
// panel's bordered fields, lavender saves, and staged
// photo previews with remove. Only the user scoped APIs
// are stubbed, with one seeded saved character.
import { createRequire } from 'module';
import { readFileSync } from 'fs';
import { join } from 'path';
const require = createRequire(join(process.argv[3], '/'));
const { chromium } = require('playwright-core');
const DIR = process.argv[2];
const OUT = process.argv[4];
const library = readFileSync(join(DIR, 'library.html'), 'utf8');
const config = readFileSync(join(DIR, 'config.json'), 'utf8');
const pngA = readFileSync(join(DIR, 'photo-a.png'));
const pngB = readFileSync(join(DIR, 'photo-b.png'));
const pngAB64 = pngA.toString('base64');
const fails = [];
const ok = (c, m) => { if (!c) fails.push(m); };

const runner = {
  id: 'char1', name: 'Station Runner',
  description: 'Red hair, green coat', image_count: 2,
  elements: [{ id: 'e1', kind: 'outfit', name: 'Green coat',
    description: 'Long green coat' }],
  voice: '', train_status: 'none', training_ready: false,
  has_lora: false, soul2_status: 'none',
  soul2_training_ready: false, has_soul2: false,
  sheet_video_job_id: '',
};
let characters = [runner];
let postBody = null;

async function serve(page) {
  await page.route('**/*', async route => {
    const url = new URL(route.request().url());
    const p = url.pathname;
    const method = route.request().method();
    if (p === '/library' || p === '/' || p === '') {
      return route.fulfill({ contentType: 'text/html', body: library });
    }
    if (url.hostname === 'challenges.cloudflare.com') {
      return route.fulfill({ contentType: 'text/javascript', body: '' });
    }
    if (p === '/api/config') {
      return route.fulfill({ contentType: 'application/json', body: config });
    }
    if (p === '/api/me') {
      return route.fulfill({ contentType: 'application/json', body: JSON.stringify({
        id: 'u-proof', email: 'proof@example.com',
        is_owner: false, paid_customer: true }) });
    }
    if (p === '/api/jobs') {
      return route.fulfill({ contentType: 'application/json', body: JSON.stringify({
        jobs: [], total_videos: 0, total_images: 0 }) });
    }
    if (p === '/api/characters' && method === 'GET') {
      return route.fulfill({ contentType: 'application/json', body: JSON.stringify({
        paid_customer: true, voices: [], characters }) });
    }
    if (p === '/api/characters' && method === 'POST') {
      postBody = JSON.parse(route.request().postData() || '{}');
      const c = {
        id: 'char2', name: postBody.name || '',
        description: postBody.description || '',
        image_count: (postBody.images || []).length,
        elements: [], voice: '', train_status: 'none',
        training_ready: false, has_lora: false,
        soul2_status: 'none', soul2_training_ready: false,
        has_soul2: false, sheet_video_job_id: '',
      };
      characters = [runner, c];
      return route.fulfill({ contentType: 'application/json',
        body: JSON.stringify(c) });
    }
    if (p === '/api/characters/char1/image/0') {
      return route.fulfill({ contentType: 'image/png', body: pngA });
    }
    if (p === '/api/characters/char2/image/0') {
      return route.fulfill({ contentType: 'image/png', body: pngB });
    }
    if (p.startsWith('/api/')) {
      return route.fulfill({ contentType: 'application/json', body: '{}' });
    }
    return route.fulfill({ status: 404, body: '' });
  });
}

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1280, height: 950 } });
const errs = [];
page.on('pageerror', e => errs.push(String(e)));
await serve(page);
await page.goto('http://mf.local/library', { waitUntil: 'domcontentloaded' });
await page.waitForSelector('#characters .libcard', { timeout: 15000 });
await page.waitForTimeout(400);

// (a) The saved character as a photo card with overlay.
const card = await page.evaluate(() => {
  const el = document.querySelector('#characters .libcard');
  const meta = el.querySelector('.charmeta');
  const cs = getComputedStyle(meta);
  return { text: el.textContent, metaPosition: cs.position,
    img: !!el.querySelector('img') };
});
ok(card.text.includes('Station Runner'), 'card names the character');
ok(card.text.includes('Red hair, green coat'), 'card shows the description');
ok(card.text.includes('2 photos. 1 elements.'), 'card shows the counts');
ok(card.img, 'card carries the photo');
ok(card.metaPosition === 'absolute', 'name overlay sits on the photo');
await page.locator('#characters').screenshot({ path: OUT + '/hub-desktop.png' });

// No visible native file input anywhere in the section.
const inputs = await page.evaluate(() =>
  [...document.querySelectorAll('#characters input[type="file"]')].map(i => {
    const cs = getComputedStyle(i);
    const r = i.getBoundingClientRect();
    return { display: cs.display, w: r.width, h: r.height };
  }));
ok(inputs.length === 3, 'three picker inputs ride behind the zones, saw ' + inputs.length);
ok(inputs.every(i => i.display === 'none' && i.w === 0 && i.h === 0),
  'every file input is hidden: ' + JSON.stringify(inputs));

// Panel shapes: dashed zone, strong field border, lavender save.
const shapes = await page.evaluate(() => {
  const zone = getComputedStyle(document.getElementById('lib-char-drop'));
  const field = getComputedStyle(document.getElementById('lib-char-name'));
  const save = getComputedStyle(document.getElementById('lib-char-save'));
  return { zoneStyle: zone.borderTopStyle, zoneColor: zone.borderTopColor,
    fieldWidth: field.borderTopWidth, fieldStyle: field.borderTopStyle,
    saveBg: save.backgroundImage };
});
ok(shapes.zoneStyle === 'dashed', 'upload zone border is dashed, saw ' + shapes.zoneStyle);
ok(shapes.fieldWidth === '1px' && shapes.fieldStyle === 'solid',
  'name field border: ' + JSON.stringify(shapes));
ok(shapes.saveBg.includes('linear-gradient'), 'save button wears the lavender gradient');

// Stage two photos through the hidden picker.
await page.setInputFiles('#lib-char-files', [
  { name: 'one.png', mimeType: 'image/png', buffer: pngA },
  { name: 'two.png', mimeType: 'image/png', buffer: pngB },
]);
await page.waitForFunction(
  () => document.querySelectorAll('#lib-char-stage .libthumb').length === 2,
  { timeout: 8000 });
// Drop a third onto the dashed zone.
await page.evaluate(b64 => {
  const bin = atob(b64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  const f = new File([bytes], 'drop.png', { type: 'image/png' });
  const dt = new DataTransfer(); dt.items.add(f);
  document.getElementById('lib-char-drop').dispatchEvent(
    new DragEvent('drop', { dataTransfer: dt, bubbles: true, cancelable: true }));
}, pngAB64);
await page.waitForFunction(
  () => document.querySelectorAll('#lib-char-stage .libthumb').length === 3,
  { timeout: 8000 });
// Remove the first staged photo.
await page.locator('#lib-char-stage .libthumb button').first().click();
await page.waitForFunction(
  () => document.querySelectorAll('#lib-char-stage .libthumb').length === 2,
  { timeout: 8000 });
await page.fill('#lib-char-name', 'Nova');
await page.fill('#lib-char-desc', 'Test notes');
// (b) The create form with staged previews.
await page.locator('#character-create').screenshot({ path: OUT + '/hub-create-staged.png' });

// Save: the staged files ride the create call.
await page.click('#lib-char-save');
await page.waitForFunction(() =>
  [...document.querySelectorAll('#characters .libcard')].length === 2,
  { timeout: 10000 });
ok(postBody && postBody.name === 'Nova', 'create posted the name');
ok(postBody && (postBody.images || []).length === 2,
  'create posted the two staged photos, saw ' +
  (postBody ? (postBody.images || []).length : 'no post'));
ok(postBody && !!postBody.idempotency_key, 'create kept its attempt key');

// The editor keeps its whole toolset on the seeded character.
await page.locator('#characters .libcard', { hasText: 'Station Runner' })
  .locator('.libmanage').click();
await page.waitForFunction(() =>
  document.getElementById('character-editor').style.display !== 'none',
  { timeout: 8000 });
const editor = await page.evaluate(() => ({
  title: document.getElementById('lib-char-title').textContent,
  train: document.getElementById('lib-train-note').textContent,
  soul2: document.getElementById('lib-soul2-note').textContent,
  elements: document.getElementById('lib-elements').textContent,
  addZone: getComputedStyle(document.getElementById('lib-add-drop')).borderTopStyle,
  elZone: getComputedStyle(document.getElementById('lib-element-drop')).borderTopStyle,
}));
ok(editor.title === 'Station Runner', 'editor opens on the character');
ok(editor.train.includes('Soul ID'), 'Soul ID training lines kept');
ok(editor.soul2.includes('Soul 2.0'), 'Soul 2.0 training lines kept');
ok(editor.elements.includes('Green coat'), 'elements list kept');
ok(editor.addZone === 'dashed' && editor.elZone === 'dashed',
  'editor upload zones are dashed too');

// (c) Phone width.
const mob = await browser.newPage({ viewport: { width: 390, height: 844 } });
await serve(mob);
await mob.goto('http://mf.local/library', { waitUntil: 'domcontentloaded' });
await mob.waitForSelector('#characters .libcard', { timeout: 15000 });
await mob.waitForTimeout(400);
await mob.locator('#characters').screenshot({ path: OUT + '/hub-phone.png' });

ok(!errs.length, 'page errors: ' + errs.join(' | '));
if (fails.length) {
  console.log('LIBRARY HUB JOURNEY FAIL');
  for (const f of fails) console.log(' -', f);
  process.exit(1);
}
console.log('LIBRARY HUB JOURNEY PASS');
await browser.close();
