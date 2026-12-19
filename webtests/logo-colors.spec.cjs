// Fix batch 3 (2026-12-19): the lab logos carry their real
// brand colors. Runs against the local preview (real studio
// HTML + captured production payloads), which serves the
// branch's own logo files. Pins:
//  - the served bytes for the color brands are the files on
//    disk, unmodified, and carry the brand color values
//    (ByteDance's four bar colors, MiniMax's pink-to-red
//    gradient, Google's four colors), never a lone white fill;
//  - a rendered picker logo has no whitening filter on it;
//  - screenshots of the Audio and Video pickers at phone
//    width land in the fix batch 3 shots folder.
const { test, expect } = require('playwright/test');
const crypto = require('crypto');
const fs = require('fs');
const path = require('path');
const target = process.env.MOONFACTORY_TEST_URL || 'http://localhost:3210/';
const id = (page, key) => page.getByTestId(key);
const LOGO_DIR = path.join(__dirname, '..', 'platform',
  'cinematic', 'logos');
const SHOTS = '/home/hatch/workspace/'
  + 'moonfactory-composer-repair-output/fix-batch-3-shots';

async function boot(page) {
  await page.goto(target, { waitUntil: 'domcontentloaded' });
  await expect(id(page, 'composer')).toBeVisible();
  await expect(id(page, 'choose-model')).toContainText(/Seedance/i,
    { timeout: 15000 });
}

test.describe('fix batch 3 — logo colors', () => {
  test.use({ viewport: { width: 393, height: 852 }, hasTouch: true });

  test('served color logos carry brand colors, byte-identical to disk',
    async ({ page }) => {
      const want = {
        'bytedance.svg': ['#325AB4', '#3C8CFF', '#00C8D2', '#78E6DC'],
        'minimax.svg': ['#E2167E', '#FE603C'],
        'google.svg': ['#4285F4', '#34A853', '#FBBC05', '#EB4335'],
        'microsoft.svg': ['#F25022', '#7FBA00', '#00A4EF', '#FFB900'],
        'nvidia.svg': ['#76B900'],
        'deepseek.svg': ['#4D6BFE'],
      };
      for (const [name, colors] of Object.entries(want)) {
        // Hashed logos (2026-12-19): the app references each
        // mark under its content hash; fetch the name the app
        // itself would build for the file on disk.
        const diskBuf = fs.readFileSync(path.join(LOGO_DIR, name));
        const hashed = name.replace(/\.svg$/, '-'
          + crypto.createHash('sha256').update(diskBuf)
            .digest('hex').slice(0, 12) + '.svg');
        const resp = await page.request.get(
          new URL('/cinematic/logos/' + hashed, target).href);
        expect(resp.status(), name).toBe(200);
        const body = await resp.text();
        const disk = fs.readFileSync(path.join(LOGO_DIR, name),
          'utf8');
        expect(body, name + ' served unmodified').toBe(disk);
        for (const c of colors) {
          expect(body.toUpperCase(), name + ' carries ' + c)
            .toContain(c);
        }
        const fills = new Set([...body.matchAll(/fill="([^"]+)"/g)]
          .map(m => m[1]));
        expect(fills, name + ' is not a lone white fill')
          .not.toEqual(new Set(['#EDEBFA']));
      }
    });

  test('footer lockup matches the header lockup; shots',
    async ({ page }) => {
      fs.mkdirSync(SHOTS, { recursive: true });
      await boot(page);
      const m = await page.evaluate(() => {
        const grab = el => {
          const svg = el.querySelector('svg');
          const span = el.querySelector('span');
          const em = el.querySelector('em');
          return {
            svgH: svg.getBoundingClientRect().height,
            fontSize: parseFloat(getComputedStyle(span).fontSize),
            color: getComputedStyle(span).color,
            emColor: em ? getComputedStyle(em).color : null,
          };
        };
        return { header: grab(document.querySelector('header .logo')),
          footer: grab(document.querySelector('.foot-brand')) };
      });
      // Same rendered size: mark height and wordmark size
      // within a px of the header's.
      expect(Math.abs(m.footer.svgH - m.header.svgH))
        .toBeLessThanOrEqual(1);
      expect(Math.abs(m.footer.fontSize - m.header.fontSize))
        .toBeLessThanOrEqual(1);
      // Same colors, exactly: the wordmark ink and the
      // accent split the header uses.
      expect(m.footer.color).toBe(m.header.color);
      expect(m.footer.emColor).toBe(m.header.emColor);
      expect(m.header.emColor).not.toBe(m.header.color);
      const head = page.locator('header .logo');
      await head.screenshot({ path: path.join(SHOTS,
        'after-header-lockup.png') });
      const foot = page.locator('.foot-brand');
      await foot.scrollIntoViewIfNeeded();
      await foot.screenshot({ path: path.join(SHOTS,
        'after-footer-lockup.png') });
      // The whole studio footer at phone width: centered
      // copyright line under the enlarged lockup.
      await page.locator('footer').screenshot({
        path: path.join(SHOTS, 'after-studio-footer.png') });
    });

  test('rendered picker logos have no whitening filter; shots',
    async ({ page }) => {
      fs.mkdirSync(SHOTS, { recursive: true });
      await boot(page);
      // Video picker (default mode).
      await id(page, 'choose-model').tap();
      const vlist = page.locator('[data-mf-picker="video"]');
      await expect(vlist).toBeVisible();
      const vimg = vlist.locator('img.mf-pick-logo').first();
      await expect(vimg).toBeVisible();
      const vf = await vimg.evaluate(el =>
        getComputedStyle(el).filter);
      expect(vf).toBe('none');
      await page.screenshot({ path: path.join(SHOTS,
        'after-video-picker.png') });
      await page.locator('#model-panel [data-close-panel]').tap();
      await expect(page.locator('#model-panel')).toBeHidden();
      // Audio picker: Seed Audio and MiniMax rows are the
      // reference-shot rows (blue-teal bars, pink-red wave).
      await id(page, 'mode-audio').tap();
      await id(page, 'choose-model').tap();
      const alist = page.locator('[data-mf-picker="audio"]');
      await expect(alist).toBeVisible();
      for (const mid of ['seed_audio_15', 'minimax_music2']) {
        const img = alist.locator('[data-mf-pick="' + mid
          + '"] img.mf-pick-logo');
        await expect(img, mid).toHaveCount(1);
        const f = await img.evaluate(el =>
          getComputedStyle(el).filter);
        expect(f, mid + ' filter').toBe('none');
      }
      await page.screenshot({ path: path.join(SHOTS,
        'after-audio-picker.png') });
    });
});
