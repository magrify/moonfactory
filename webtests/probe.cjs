// Probe: what actually happens on plus-attach and duration pick
// in the current build. Diagnostic only, not a spec.
const { chromium } = require('playwright');
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 393, height: 852 }, hasTouch: true });
  page.on('pageerror', e => console.log('PAGEERROR:', e.message));
  await page.goto('http://localhost:3210/', { waitUntil: 'domcontentloaded' });
  await page.waitForFunction(() => document.getElementById('chip-model-v').textContent.includes('Seedance'), null, { timeout: 20000 });

  // --- duration probe ---
  const before = await page.evaluate(() => ({
    dur: document.getElementById('duration').value,
    chip: document.getElementById('chip-settings-v').textContent,
    create: document.getElementById('create').textContent.trim(),
  }));
  console.log('DUR before:', JSON.stringify(before));
  await page.getByTestId('settings').tap();
  await page.waitForTimeout(400);
  const segVals = await page.evaluate(() =>
    [...document.querySelectorAll('#duration-seg button')].map(b => b.dataset.val));
  console.log('seg values:', segVals.join(','));
  const target = segVals.find(v => v !== before.dur);
  await page.evaluate((v) => {
    const b = [...document.querySelectorAll('#duration-seg button')].find(x => x.dataset.val === v);
    b.click();
  }, target);
  await page.waitForTimeout(600);
  const mid = await page.evaluate(() => ({
    dur: document.getElementById('duration').value,
    chip: document.getElementById('chip-settings-v').textContent,
    create: document.getElementById('create').textContent.trim(),
  }));
  console.log('DUR after seg click ' + target + ':', JSON.stringify(mid));
  // slider probe
  await page.evaluate(() => {
    const s = document.getElementById('duration-slider');
    if (s) { s.value = String(Number(s.max)); s.dispatchEvent(new Event('input', { bubbles: true })); }
  });
  await page.waitForTimeout(400);
  const afterSlider = await page.evaluate(() => ({
    dur: document.getElementById('duration').value,
    chip: document.getElementById('chip-settings-v').textContent,
  }));
  console.log('DUR after slider to max:', JSON.stringify(afterSlider));
  await page.locator('#settings-panel [data-close-panel]').click();
  await page.waitForTimeout(300);
  const afterDone = await page.evaluate(() => ({
    dur: document.getElementById('duration').value,
    chip: document.getElementById('chip-settings-v').textContent,
  }));
  console.log('DUR after Done:', JSON.stringify(afterDone));

  // --- plus attach probe (video) ---
  const [fc] = await Promise.all([
    page.waitForEvent('filechooser', { timeout: 5000 }),
    page.getByTestId('add-media').tap(),
  ]);
  console.log('filechooser input id:', await fc.page().evaluate(() => document.activeElement && document.activeElement.id));
  await fc.setFiles(['/tmp/fixture.png']);
  await page.waitForTimeout(1200);
  const state = await page.evaluate(() => ({
    laneRefs: (typeof laneRefs !== 'undefined') ? laneRefs.length : 'n/a',
    sheetDisplay: document.getElementById('attach-sheet').style.display,
    refListHTML: document.getElementById('lane-ref-image-list').innerHTML.slice(0, 120),
    refListVisible: !!(document.getElementById('lane-ref-image-list').offsetParent),
    dropFilled: document.getElementById('dropzone').classList.contains('filled'),
    startImg: typeof startImageB64 !== 'undefined' ? !!startImageB64 : 'n/a',
    msg: document.getElementById('lane-ref-msg').textContent,
    jobMsg: document.getElementById('job-msg').textContent,
  }));
  console.log('ATTACH video:', JSON.stringify(state, null, 1));

  // --- plus attach probe (image) ---
  await page.getByTestId('mode-image').tap();
  await page.waitForTimeout(500);
  const [fc2] = await Promise.all([
    page.waitForEvent('filechooser', { timeout: 5000 }),
    page.getByTestId('add-media').tap(),
  ]);
  await fc2.setFiles(['/tmp/fixture.png']);
  await page.waitForTimeout(1200);
  const st2 = await page.evaluate(() => ({
    refUrls: (typeof imageRefDataUrls !== 'undefined') ? imageRefDataUrls.length : 'n/a',
    previewHTML: document.getElementById('image-ref-preview').innerHTML.slice(0, 100),
    previewVisible: !!(document.getElementById('image-ref-preview').offsetParent),
    refWrapDisplay: document.getElementById('image-ref-wrap').style.display,
    rawInputVisible: !!(document.getElementById('image-ref-file').offsetParent),
  }));
  console.log('ATTACH image:', JSON.stringify(st2, null, 1));
  await browser.close();
})().catch(e => { console.error(e); process.exit(1); });
