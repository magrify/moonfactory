// Fix batch 1 before/after screenshots at phone width.
// Before = main b385810 (the live composer repair Jack
// tested) on :3211, after = this branch on :3210, same
// preview harness and captured production payloads.
const { chromium } = require('playwright');
const fs = require('fs');

const OUT = '/home/hatch/workspace/moonfactory-composer-repair-output/screenshots';
const STUB_USER = {
  email: 'owner@example.com', display_name: 'Owner',
  auth_provider: 'email', verified: true, plan: 'creator',
  paid_customer: true, is_owner: true, adult_confirmed: true,
  access_surface: 'create', surface_label: 'Create',
  handle: 'owner', avatar_url: null, gallery_opt_out: false,
  past_due: false, plan_paid_via: 'card', np_subscription: false,
  np_funded_usd: null, plan_paid_through: null, plan_renewing: true,
  plan_cancelling: false, plan_ends_at: null, balance_cents: 99829,
  has_saved_card: true, card_brand: 'visa',
  card_last4: '4242', auto_reload_enabled: false,
  auto_reload_amount_cents: 1000, free_jobs_used: 0,
  free_jobs_limit: 5, default_model: 'seedance',
  included_seconds_used: 0, included_seconds_total: 0,
  included_budget_cents_used: 0, included_budget_cents_total: 0,
  net_paid_cents: 0, cost_settled_cents: 0,
};

async function ready(page) {
  await page.waitForFunction(() =>
    document.getElementById('chip-model-v') &&
    document.getElementById('chip-model-v').textContent.includes('Seedance'),
    { timeout: 20000 });
}

(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const browser = await chromium.launch();
  for (const [name, base] of [['fixbatch-before', 'http://localhost:3211/'],
                               ['fixbatch-after', 'http://localhost:3210/']]) {
    const ctx = await browser.newContext({
      viewport: { width: 393, height: 852 }, hasTouch: true, isMobile: true });
    const page = await ctx.newPage();
    await page.goto(base, { waitUntil: 'domcontentloaded' });
    await ready(page);
    await page.waitForTimeout(1200);
    await page.screenshot({ path: `${OUT}/${name}-composer-393x852.png` });
    // Model panel open.
    await page.tap('#chip-model');
    await page.waitForTimeout(900);
    await page.screenshot({ path: `${OUT}/${name}-picker-393x852.png` });
    await page.tap('#model-panel [data-close-panel]');
    // Image mode.
    await page.tap('#mode-image');
    await page.waitForTimeout(900);
    await page.screenshot({ path: `${OUT}/${name}-image-393x852.png` });
    await page.close();
    // Billing panel, signed in (stubbed), scrolled to bottom.
    const p2 = await ctx.newPage();
    await p2.route('**/api/me', (r) => r.fulfill({
      status: 200, contentType: 'application/json',
      body: JSON.stringify(STUB_USER) }));
    await p2.goto(base, { waitUntil: 'domcontentloaded' });
    await p2.waitForFunction(() =>
      document.getElementById('profile') &&
      document.getElementById('profile').style.display !== 'none',
      { timeout: 20000 });
    await p2.tap('#avatar');
    await p2.tap('#menu-billing');
    await p2.waitForFunction(() =>
      !document.getElementById('panel-billing').hidden, { timeout: 10000 });
    await p2.evaluate(() => {
      const panel = document.querySelector('#panel-billing .panel');
      panel.scrollTop = panel.scrollHeight;
    });
    await p2.waitForTimeout(600);
    await p2.screenshot({ path: `${OUT}/${name}-billing-393x852.png` });
    await p2.close();
    await ctx.close();
    console.log(name, 'done');
  }
  await browser.close();
})().catch((e) => { console.error('FATAL', e); process.exit(1); });
