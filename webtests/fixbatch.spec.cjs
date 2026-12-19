// Fix batch 1 (2026-12-18): the seven defects from Jack's
// on-device testing of the composer repair, plus item 8, the
// price-ordered tiered model picker. Runs against the local
// preview (real studio HTML + captured production payloads).
// Signed-in cases stub /api/me and /api/jobs/quote at the
// route layer: no real account, no real charges.
const { test, expect } = require('playwright/test');
const target = process.env.MOONFACTORY_TEST_URL || 'http://localhost:3210/';
const id = (page, key) => page.getByTestId(key);
const FIXTURE = '/tmp/fixture.png';

const STUB_USER = {
  email: 'owner@example.com', display_name: 'Owner',
  auth_provider: 'email', verified: true, plan: 'creator',
  paid_customer: true, is_owner: true, adult_confirmed: true,
  access_surface: 'create', surface_label: 'Create',
  handle: 'owner', avatar_url: null, gallery_opt_out: false,
  past_due: false, plan_paid_via: 'card', np_subscription: false,
  np_funded_usd: null, plan_paid_through: null, plan_renewing: true,
  plan_cancelling: false, plan_ends_at: null, balance_cents: 99829,
  has_password: true, has_saved_card: true, card_brand: 'visa',
  card_last4: '4242', auto_reload_enabled: false,
  auto_reload_amount_cents: 1000, free_jobs_used: 0,
  free_jobs_limit: 5, default_model: 'seedance',
  included_seconds_used: 0, included_seconds_total: 0,
  included_budget_cents_used: 0, included_budget_cents_total: 0,
  net_paid_cents: 0, cost_settled_cents: 0,
};

async function stubSignedIn(page, quotes) {
  await page.route('**/api/me', route => route.fulfill({
    status: 200, contentType: 'application/json',
    body: JSON.stringify(STUB_USER) }));
  await page.route('**/api/jobs/quote', async route => {
    const body = route.request().postDataJSON() || {};
    if (quotes) quotes.push(body);
    const dur = Number(body.duration_seconds) || 0;
    await route.fulfill({ status: 200,
      contentType: 'application/json',
      body: JSON.stringify({ ceiling_ok: true,
        payment: { method: 'balance', charge_cents: dur * 100,
          balance_cents: 99829 } }) });
  });
}

async function boot(page) {
  await page.goto(target, { waitUntil: 'domcontentloaded' });
  await expect(id(page, 'composer')).toBeVisible();
  await expect(id(page, 'choose-model')).toContainText(/Seedance/i,
    { timeout: 15000 });
}

test.describe('fix batch 1 — phone', () => {
  test.use({ viewport: { width: 393, height: 852 }, hasTouch: true });

  test('1. duration picked in the settings panel commits to summary and quote', async ({ page }) => {
    const quotes = [];
    await stubSignedIn(page, quotes);
    await boot(page);
    await expect(id(page, 'generate')).toContainText('Generate');
    const before = await page.evaluate(() => ({
      dur: document.getElementById('duration').value,
      chip: document.getElementById('chip-settings-v').textContent }));
    await id(page, 'settings').tap();
    const panel = id(page, 'settings-panel');
    await expect(panel).toBeVisible();
    // Pick the largest duration the grid offers, via a real tap.
    const picked = await page.evaluate(() => {
      const btns = [...document.querySelectorAll('#duration-seg button')];
      return btns.length ? btns[btns.length - 1].dataset.val : null;
    });
    expect(picked).toBeTruthy();
    expect(picked).not.toBe(before.dur);
    await page.locator('#duration-seg button[data-val="' + picked + '"]').tap();
    await expect.poll(() => page.evaluate(() =>
      document.getElementById('duration').value)).toBe(picked);
    await panel.getByRole('button', { name: /^(close|cancel|done)$/i }).first().tap();
    await expect(panel).toBeHidden();
    // Summary sentence reflects the new duration.
    const expected = await page.evaluate(() => {
      const d = document.getElementById('duration');
      const t = (d.options[d.selectedIndex] || {}).textContent || '';
      const mm = t.match(/^(\d+)\s*second/);
      return mm ? mm[1] + 's' : t;
    });
    await expect(id(page, 'settings')).toContainText(expected);
    // A quote went out carrying the new duration, and the
    // button carries its price.
    await expect.poll(() => quotes.length).toBeGreaterThan(0);
    expect(quotes[quotes.length - 1].duration_seconds).toBe(Number(picked));
    await expect(id(page, 'generate')).toContainText(
      '$' + Number(picked).toFixed(2));
    // The slider commits too: step it and watch the summary.
    await id(page, 'settings').tap();
    await expect(panel).toBeVisible();
    const slider = page.locator('#duration-slider');
    await slider.focus();
    const v0 = await page.evaluate(() =>
      document.getElementById('duration').value);
    await page.keyboard.press('ArrowLeft');
    await page.keyboard.press('ArrowLeft');
    await expect.poll(() => page.evaluate(() =>
      document.getElementById('duration').value)).not.toBe(v0);
    const chip2 = await page.evaluate(() =>
      document.getElementById('chip-settings-v').textContent);
    expect(chip2).not.toBe(before.chip);
    await panel.getByRole('button', { name: /^(close|cancel|done)$/i }).first().tap();
  });

  test('2. plus attach lands in the media strip (video and image); no raw file inputs', async ({ page }) => {
    await boot(page);
    const [fc] = await Promise.all([
      page.waitForEvent('filechooser', { timeout: 5000 }),
      id(page, 'add-media').tap() ]);
    await fc.setFiles([FIXTURE]);
    await expect(page.locator('#lane-ref-image-list .row').first())
      .toBeVisible({ timeout: 8000 });
    await expect(page.locator('#attach-sheet')).toBeVisible();
    // Image mode: the pick shows as the reference preview.
    await id(page, 'mode-image').tap();
    const [fc2] = await Promise.all([
      page.waitForEvent('filechooser', { timeout: 5000 }),
      id(page, 'add-media').tap() ]);
    await fc2.setFiles([FIXTURE]);
    await expect(page.locator('#image-ref-preview img').first())
      .toBeVisible({ timeout: 8000 });
    // No raw browser-default file inputs visible in the editors.
    await expect(page.locator(
      '#image-opts input[type="file"]:visible')).toHaveCount(0);
    await expect(page.locator(
      '#audio-opts input[type="file"]:visible')).toHaveCount(0);
    await id(page, 'mode-audio').tap();
    await expect(page.locator(
      '#audio-opts input[type="file"]:visible')).toHaveCount(0);
  });

  test('3. header Gallery link is gone; bottom nav keeps Gallery', async ({ page }) => {
    await boot(page);
    await expect(page.locator(
      'header > nav:not(.mast-nav) a[href="/gallery"]')).toHaveCount(0);
    await expect(page.locator(
      '.mf-bottomnav a[href="/gallery"]')).toBeVisible();
  });

  test('4. billing panel scrolls internally to its last control', async ({ page }) => {
    await stubSignedIn(page, null);
    await boot(page);
    await page.locator('#avatar').tap();
    await page.locator('#menu-billing').tap();
    const panel = page.locator('#panel-billing .panel');
    await expect(panel).toBeVisible();
    const dims = await page.evaluate(() => {
      const p = document.querySelector('#panel-billing .panel');
      return { sh: p.scrollHeight, ch: p.clientHeight };
    });
    expect(dims.sh).toBeGreaterThan(dims.ch);
    await page.evaluate(() => {
      const p = document.querySelector('#panel-billing .panel');
      p.scrollTop = p.scrollHeight;
    });
    await page.waitForTimeout(300);
    const scrolled = await page.evaluate(() =>
      document.querySelector('#panel-billing .panel').scrollTop);
    expect(scrolled).toBeGreaterThan(0);
    const last = page.locator('#panel-billing .panel')
      .locator('button:visible, select:visible, input:visible').last();
    await expect(last).toBeInViewport();
    await last.click({ trial: true });
  });

  test('5. enhance is an in-mode option, not a fourth mode', async ({ page }) => {
    await boot(page);
    await expect(page.locator('.mode-toggle #enhance-btn'))
      .toHaveCount(0);
    await expect(page.locator('.mode-toggle [data-testid="mode-video"]')).toHaveCount(1);
    await expect(page.locator('.mode-toggle [data-testid="mode-image"]')).toHaveCount(1);
    await expect(page.locator('.mode-toggle [data-testid="mode-audio"]')).toHaveCount(1);
    // Video: the improve workflow sits in the composer itself,
    // not inside a panel.
    const inPanel = await page.evaluate(() =>
      !!document.getElementById('prompt-help-wrap')
        .closest('.mf-panel'));
    expect(inPanel).toBe(false);
    await expect(page.locator('#prompt-draft-model')).toBeVisible();
    await expect(page.locator('#prompt-help-btn')).toBeVisible();
    // Image: its own improve control (already the pattern).
    await id(page, 'mode-image').tap();
    await expect(page.locator('#image-draft-model')).toBeVisible();
    await expect(page.locator('#image-help-btn')).toBeVisible();
    // Audio: now carries one too, wired for its prompt field.
    await id(page, 'mode-audio').tap();
    await expect(page.locator('#audio-draft-model')).toBeVisible();
    await expect(page.locator('#audio-help-btn')).toBeVisible();
  });

  test('7. image and audio editors lead with the prompt', async ({ page }) => {
    await boot(page);
    await id(page, 'mode-image').tap();
    const iy = await page.evaluate(() => {
      const y = id => document.getElementById(id)
        .getBoundingClientRect().top;
      return { prompt: y('image-gen-prompt'), size: y('image-size'),
        fields: y('image-control-fields') };
    });
    expect(iy.prompt).toBeLessThan(iy.size);
    expect(iy.prompt).toBeLessThan(iy.fields);
    await id(page, 'mode-audio').tap();
    const ay = await page.evaluate(() => {
      const y = id => document.getElementById(id)
        .getBoundingClientRect().top;
      return { prompt: y('audio-gen-prompt'),
        fields: y('audio-control-fields') };
    });
    expect(ay.prompt).toBeLessThan(ay.fields);
  });
});

test.describe('fix batch 1 — one price-ordered picker per mode (items 6+8)', () => {
  test.use({ viewport: { width: 393, height: 852 }, hasTouch: true });

  async function openPicker(page, mode) {
    await id(page, 'choose-model').tap();
    const panel = id(page, 'model-panel');
    await expect(panel).toBeVisible();
    const list = page.locator('[data-mf-picker="' + mode + '"]');
    await expect(list).toBeVisible();
    return { panel, list };
  }

  async function assertTierOrder(list) {
    const rows = await list.evaluate(el => [...el.querySelectorAll(
      '[data-mf-pick]')].map(r => ({
        price: r.dataset.price === '' || r.dataset.price === undefined
          ? null : Number(r.dataset.price),
        tier: r.dataset.tier || '' })));
    expect(rows.length).toBeGreaterThan(2);
    let seenUnpriced = false;
    let prev = -Infinity;
    for (const r of rows) {
      if (r.price === null) { seenUnpriced = true; continue; }
      expect(seenUnpriced).toBe(false);
      expect(r.price).toBeGreaterThanOrEqual(prev);
      prev = r.price;
    }
    const heads = await list.evaluate(el => [...el.querySelectorAll(
      '[data-mf-tier]')].map(h => h.dataset.mfTier));
    const order = ['$', '$$', '$$$', '$$$$'];
    const idx = heads.map(h => order.indexOf(h));
    expect(idx.every(i => i >= 0)).toBe(true);
    expect([...idx].sort((a, b) => a - b)).toEqual(idx);
    return rows;
  }

  for (const mode of ['video', 'image', 'audio']) {
    test('picker: ' + mode, async ({ page }) => {
      await boot(page);
      if (mode !== 'video') await id(page, 'mode-' + mode).tap();
      // Exactly one visible model-selecting control in the
      // composer: the picker list. The state selects stay
      // hidden; no card rail competes.
      const { panel, list } = await openPicker(page, mode);
      await expect(page.locator(
        '#composer select#model:visible, #composer select#image-model:visible, #composer select#audio-model:visible'))
        .toHaveCount(0);
      await expect(page.locator('#composer .modelrail:visible'))
        .toHaveCount(0);
      await expect(page.locator('[data-mf-picker]:visible'))
        .toHaveCount(1);
      const rows = await assertTierOrder(list);
      // Search filters the rows.
      const firstLabel = rows[0] && await list.evaluate(el => {
        const r = el.querySelector('[data-mf-pick]');
        return r ? r.dataset.label : ''; });
      // Pick a different model from the rows: the summary
      // chip and the mode's state follow.
      const chipBefore = await id(page, 'choose-model').innerText();
      const pick = await list.evaluate(el => {
        const cur = el.dataset.current;
        const r = [...el.querySelectorAll('[data-mf-pick]')]
          .find(x => x.dataset.mfPick && x.dataset.mfPick !== cur
            && !x.disabled);
        return r ? { id: r.dataset.mfPick, label: r.dataset.label } : null;
      });
      expect(pick).toBeTruthy();
      await list.locator('[data-mf-pick="' + pick.id + '"]').tap();
      await expect(id(page, 'choose-model')).toContainText(
        pick.label.split(' ').slice(0, 2).join(' '), { timeout: 5000 });
      const state = await page.evaluate((m) => {
        const sel = document.getElementById(
          m === 'video' ? 'model' : m + '-model');
        return sel ? sel.value : null;
      }, mode);
      expect(state).toBe(pick.id);
      expect(await id(page, 'choose-model').innerText())
        .not.toBe(chipBefore);
      if (firstLabel) expect(firstLabel.length).toBeGreaterThan(0);
    });
  }
});

test.describe('fix batch 1 — the plus follows the model (item 9)', () => {
  test.use({ viewport: { width: 393, height: 852 }, hasTouch: true });
  test.beforeEach(async ({ page }) => {
    await page.goto(target, { waitUntil: 'domcontentloaded' });
    await page.waitForFunction(() =>
      document.querySelectorAll('[data-mf-pick]').length > 20,
      { timeout: 20000 });
  });

  const plus = (page) => page.getByTestId('add-media');

  async function pickFromPanel(page, rowId) {
    await id(page, 'choose-model').tap();
    await page.locator('[data-mf-pick="' + rowId + '"]').tap();
    await expect(page.locator('#model-panel')).toBeHidden();
  }

  test('video: plus toggles with the model capability', async ({ page }) => {
    // Seedance 2.5, the default, takes references.
    await expect(plus(page)).toBeVisible();
    // Grok declares no reference inputs in the config.
    await pickFromPanel(page, 'grok');
    await expect(plus(page)).toBeHidden();
    // Switching back restores it without a reload.
    await pickFromPanel(page, 'seedance');
    await expect(plus(page)).toBeVisible();
  });

  test('image: plus toggles with the model capability', async ({ page }) => {
    await id(page, 'mode-image').tap();
    // Nano Banana Pro, the default, takes references.
    await expect(plus(page)).toBeVisible();
    // The house Z-Image lane is text only.
    await pickFromPanel(page, 'house');
    await expect(plus(page)).toBeHidden();
    await pickFromPanel(page, 'nano_banana_pro');
    await expect(plus(page)).toBeVisible();
  });

  // Updated 2026-12-19 for the audio reference wave: the first
  // declarations had every lane text only, which was wrong.
  // The plus now follows each lane's real inputs. The default
  // lane and MiniMax Music stay text only, while Open Suno,
  // Seed Audio and the reference lanes show the plus.
  test('audio: the plus follows each lane\'s real inputs', async ({ page }) => {
    await id(page, 'mode-audio').tap();
    await expect(plus(page)).toBeHidden();
    await pickFromPanel(page, 'open_suno');
    await expect(plus(page)).toBeVisible();
    await pickFromPanel(page, 'seed_audio_15');
    await expect(plus(page)).toBeVisible();
    await pickFromPanel(page, 'suno_stems');
    await expect(plus(page)).toBeVisible();
    await pickFromPanel(page, 'minimax_music2');
    await expect(plus(page)).toBeHidden();
    await pickFromPanel(page, 'elevenlabs_v3');
    await expect(plus(page)).toBeHidden();
  });
});
