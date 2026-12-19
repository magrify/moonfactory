// Clickable audit for the composer repair (2026-12-18):
// every visible button, link, summary and role=button in
// the header, the studio and the mobile bottom nav gets a
// real click (or tap), and the audit records whether an
// observable change followed, plus every console error and
// page error seen along the way. Inert entries are listed
// for human review, not auto-failed: some controls are
// legitimately quiet in a signed-out, empty state.
const { chromium } = require('playwright');
const fs = require('fs');

const target = process.env.MOONFACTORY_TEST_URL || 'http://localhost:3210/';

async function collect(page) {
  return page.evaluate(() => {
    const els = [...document.querySelectorAll(
      'header button, header a, #studio button, #studio a, #studio summary, #studio [role="button"], .mf-bottomnav button, .mf-bottomnav a')];
    const seen = new Set();
    const out = [];
    for (const el of els) {
      if (seen.has(el)) continue;
      seen.add(el);
      const r = el.getBoundingClientRect();
      const visible = (el.offsetWidth || el.offsetHeight)
        && getComputedStyle(el).visibility !== 'hidden' && r.width > 0 && r.height > 0;
      if (!visible) continue;
      out.push({
        tag: el.tagName, id: el.id || '',
        mfmodel: el.getAttribute('data-mf-model') || '',
        testid: el.getAttribute('data-testid') || '',
        text: (el.textContent || el.getAttribute('aria-label') || '').trim().slice(0, 60),
        cls: String(el.className || '').slice(0, 40),
      });
    }
    return out;
  });
}
function signature(page) {
  return page.evaluate(() => {
    let open = '';
    document.querySelectorAll('[id]').forEach(e => {
      if (e.offsetWidth || e.offsetHeight) open += e.id + ',';
    });
    return location.pathname + '|' + open.length + '|' + open.slice(0, 400)
      + '|' + document.body.innerText.length;
  });
}

async function runViewport(browser, viewport, mobile) {
  const page = await browser.newPage({ viewport, hasTouch: mobile });
  const errors = [];
  page.on('console', m => { if (m.type() === 'error') errors.push(m.text().slice(0, 160)); });
  page.on('pageerror', e => errors.push('PAGEERROR: ' + String(e).slice(0, 200)));
  page.on('filechooser', async fc => { try { await fc.setFiles([]); } catch (e) {} });
  await page.goto(target, { waitUntil: 'domcontentloaded' });
  await page.waitForFunction(
    () => document.getElementById('chip-model-v').textContent.includes('Seedance'),
    null, { timeout: 20000 });
  const items = await collect(page);
  const results = [];
  for (let i = 0; i < items.length; i++) {
    const it = items[i];
    try {
      const before = await signature(page);
      // Re-find the exact element by id when possible; text
      // match otherwise (first match is a heuristic, flagged).
      let handle = null;
      if (it.id) handle = page.locator('#' + it.id).first();
      else if (it.mfmodel) handle = page.locator('[data-mf-model="' + it.mfmodel + '"]').first();
      else {
        const all = page.locator(it.tag.toLowerCase());
        const n = await all.count();
        for (let j = 0; j < n; j++) {
          const t = (await all.nth(j).textContent().catch(() => '') || '').trim().slice(0, 60);
          if (t === it.text) { handle = all.nth(j); break; }
        }
        if (!handle) { results.push({ ...it, status: 'not-relocated' }); continue; }
      }
      if (!(await handle.isVisible().catch(() => false))) {
        results.push({ ...it, status: 'hidden-at-click' }); continue;
      }
      const urlBefore = page.url();
      if (mobile) await handle.tap({ timeout: 3000 }).catch(async () => { await handle.click({ timeout: 3000 }); });
      else await handle.click({ timeout: 3000 });
      await page.waitForTimeout(280);
      if (page.url() !== urlBefore) {
        results.push({ ...it, status: 'navigated', to: page.url() });
        await page.goBack({ waitUntil: 'domcontentloaded' }).catch(() => {});
        await page.waitForTimeout(400);
        continue;
      }
      const after = await signature(page);
      results.push({ ...it, status: after !== before ? 'changed' : 'no-change' });
      // Close anything the click opened, to keep the walk clean.
      await page.keyboard.press('Escape').catch(() => {});
      const auth = await page.evaluate(() => {
        const a = document.getElementById('auth');
        return a && a.style.display !== 'none';
      }).catch(() => false);
      if (auth) {
        await page.evaluate(() => {
          const b = document.getElementById('auth-back');
          if (b) b.click();
        }).catch(() => {});
        await page.waitForTimeout(200);
      }
    } catch (e) {
      results.push({ ...it, status: 'click-error', error: String(e).slice(0, 160) });
    }
  }
  await page.close();
  return { viewport, total: items.length, results, errors };
}

(async () => {
  const browser = await chromium.launch();
  const desktop = await runViewport(browser, { width: 1363, height: 936 }, false);
  const mobile = await runViewport(browser, { width: 393, height: 852 }, true);
  await browser.close();
  const out = { desktop, mobile };
  fs.writeFileSync(process.env.AUDIT_OUT || 'audit-results.json', JSON.stringify(out, null, 1));
  for (const [name, r] of Object.entries(out)) {
    const by = {};
    r.results.forEach(x => { by[x.status] = (by[x.status] || 0) + 1; });
    console.log(name, r.viewport.width, 'clickables:', r.total, JSON.stringify(by), 'console errors:', r.errors.length);
    r.results.filter(x => ['no-change', 'click-error', 'not-relocated'].includes(x.status))
      .forEach(x => console.log('  ', x.status, x.tag, '#' + x.id, JSON.stringify(x.text)));
    r.errors.slice(0, 6).forEach(e => console.log('   ERR', e));
  }
})().catch(e => { console.error('FATAL', e.message); process.exit(1); });
