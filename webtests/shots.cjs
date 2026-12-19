// Before/after screenshots at the kit spec's five widths.
// Before = main 86d4ceb served on :3211, after = the repair
// branch served on :3210, both through the same preview
// harness and the same captured production payloads.
const { chromium } = require('playwright');
const fs = require('fs');

const OUT = process.env.SHOTS_OUT ||
  '/home/hatch/workspace/moonfactory-composer-repair-output';
const WIDTHS = [[320, 680], [393, 852], [430, 932], [489, 827], [1363, 936]];

(async () => {
  fs.mkdirSync(OUT + '/screenshots', { recursive: true });
  const browser = await chromium.launch();
  for (const [name, base] of [['before', 'http://localhost:3211/'],
                              ['after', 'http://localhost:3210/']]) {
    for (const [w, h] of WIDTHS) {
      const page = await browser.newPage({
        viewport: { width: w, height: h }, hasTouch: w < 600 });
      await page.goto(base, { waitUntil: 'domcontentloaded' });
      await page.waitForTimeout(2600);
      await page.screenshot({
        path: `${OUT}/screenshots/${name}-${w}x${h}.png` });
      await page.close();
      console.log(name, w + 'x' + h, 'done');
    }
  }
  await browser.close();
})().catch(e => { console.error('FATAL', e); process.exit(1); });
