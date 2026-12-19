// Composer rebuild (2026-12-19): regression coverage for
// failures A-F from the QA brief, mode geometry matched
// within 2px, overlay stability, and the widths sweep.
// Runs against the local preview (real studio HTML +
// captured production payloads). Signed-in cases stub
// /api/me and the quote routes at the route layer: no
// real account, no real charges, no provider traffic.
const { test, expect } = require('playwright/test');
const target = process.env.MOONFACTORY_TEST_URL
  || 'http://localhost:3212/';
const id = (page, key) => page.getByTestId(key);

const STUB_USER = {
  email: 'owner@example.com', display_name: 'Owner',
  auth_provider: 'email', verified: true, plan: 'creator',
  paid_customer: true, is_owner: true, adult_confirmed: true,
  access_surface: 'create', surface_label: 'Create',
  handle: 'owner', avatar_url: null, gallery_opt_out: false,
  past_due: false, plan_paid_via: 'card', np_subscription: false,
  np_funded_usd: null, plan_paid_through: null, plan_renewing: true,
  plan_cancelling: false, plan_ends_at: null, balance_cents: 99829,
  has_password: true, password_set_at: '2026-01-01T00:00:00Z',
  card_last4: '4242', auto_reload_enabled: false,
  auto_reload_amount_cents: 1000, free_jobs_used: 0,
  free_jobs_limit: 5, default_model: 'seedance',
  included_seconds_used: 0, included_seconds_total: 0,
  included_budget_cents_used: 0, included_budget_cents_total: 0,
  net_paid_cents: 0, cost_settled_cents: 0,
};

async function boot(page) {
  await page.goto(target, { waitUntil: 'domcontentloaded' });
  await expect(id(page, 'composer')).toBeVisible();
  await expect(id(page, 'choose-model')).toContainText(/Seedance/i,
    { timeout: 15000 });
}

async function cardH(page) {
  return page.evaluate(() =>
    document.getElementById('composer')
      .getBoundingClientRect().height);
}

async function visiblePrompt(page) {
  return page.evaluate(() => ['prompt', 'image-gen-prompt',
    'audio-gen-prompt'].filter(pid => {
      const el = document.getElementById(pid);
      return el && el.offsetParent !== null
        && getComputedStyle(el).display !== 'none';
    }));
}

async function pickAudioLane(page, laneId) {
  await page.evaluate(lid => {
    const sel = document.getElementById('audio-model');
    sel.value = lid;
    sel.dispatchEvent(new Event('change', { bubbles: true }));
  }, laneId);
  await page.waitForTimeout(400);
}

test.describe('geometry — modes matched within 2px', () => {
  for (const vp of [{ width: 1363, height: 936 },
                    { width: 390, height: 844 }]) {
    test(`desktop/phone ${vp.width}`, async ({ page }) => {
      await page.setViewportSize(vp);
      await boot(page);
      const hs = {};
      hs.video = await cardH(page);
      await id(page, 'mode-image').click();
      await page.waitForTimeout(500);
      hs.image = await cardH(page);
      await id(page, 'mode-audio').click();
      await page.waitForTimeout(500);
      hs.audio = await cardH(page);
      const vals = Object.values(hs);
      expect(Math.max(...vals) - Math.min(...vals))
        .toBeLessThanOrEqual(2);
    });
  }

  test('editors and pickers open as overlays, card height fixed', async ({ page }) => {
    await page.setViewportSize({ width: 1363, height: 936 });
    await boot(page);
    const base = await cardH(page);
    await id(page, 'choose-model').click();
    await page.waitForTimeout(400);
    expect(Math.abs(await cardH(page) - base)).toBeLessThanOrEqual(2);
    await page.keyboard.press('Escape');
    await id(page, 'settings').click();
    await page.waitForTimeout(400);
    expect(Math.abs(await cardH(page) - base)).toBeLessThanOrEqual(2);
    await page.keyboard.press('Escape');
    await page.evaluate(() =>
      document.getElementById('attach-btn').click());
    await page.waitForTimeout(400);
    expect(Math.abs(await cardH(page) - base)).toBeLessThanOrEqual(2);
  });

  test('widths sweep — no horizontal overflow, modes matched', async ({ page }) => {
    for (const w of [320, 375, 390, 430, 768, 1363, 1440]) {
      await page.setViewportSize({ width: w, height: 900 });
      await boot(page);
      const hs = [await cardH(page)];
      await id(page, 'mode-image').click();
      await page.waitForTimeout(350);
      hs.push(await cardH(page));
      await id(page, 'mode-audio').click();
      await page.waitForTimeout(350);
      hs.push(await cardH(page));
      expect(Math.max(...hs) - Math.min(...hs),
        `width ${w}`).toBeLessThanOrEqual(2);
      const overflow = await page.evaluate(() =>
        document.documentElement.scrollWidth
        - document.documentElement.clientWidth);
      expect(overflow, `width ${w}`).toBeLessThanOrEqual(1);
      await id(page, 'mode-video').click();
      await page.waitForTimeout(350);
    }
  });
});

test.describe('A — one search, one catalog, one prompt', () => {
  test('image search filters image lanes, image prompt stays', async ({ page }) => {
    await page.setViewportSize({ width: 1363, height: 936 });
    await boot(page);
    await id(page, 'mode-image').click();
    await page.waitForTimeout(400);
    await expect(await visiblePrompt(page))
      .toEqual(['image-gen-prompt']);
    await id(page, 'choose-model').click();
    await page.fill('#model-search', 'nano');
    await page.waitForTimeout(400);
    expect(await visiblePrompt(page)).toEqual(['image-gen-prompt']);
    const rows = await page.evaluate(() =>
      [...document.querySelectorAll(
        '[data-mf-picker="image"] [data-mf-pick]')]
        .filter(r => r.offsetParent !== null).length);
    expect(rows).toBeGreaterThan(0);
    await page.locator('[data-mf-picker="image"] [data-mf-pick]:visible')
      .first().click();
    await page.waitForTimeout(400);
    expect(await visiblePrompt(page)).toEqual(['image-gen-prompt']);
  });

  test('audio search filters audio lanes, audio prompt stays', async ({ page }) => {
    await page.setViewportSize({ width: 1363, height: 936 });
    await boot(page);
    await id(page, 'mode-audio').click();
    await page.waitForTimeout(400);
    await expect(await visiblePrompt(page))
      .toEqual(['audio-gen-prompt']);
    await id(page, 'choose-model').click();
    await page.fill('#model-search', 'eleven');
    await page.waitForTimeout(400);
    expect(await visiblePrompt(page)).toEqual(['audio-gen-prompt']);
    await page.locator('[data-mf-picker="audio"] [data-mf-pick]:visible')
      .first().click();
    await page.waitForTimeout(400);
    expect(await visiblePrompt(page)).toEqual(['audio-gen-prompt']);
  });
});

test.describe('B — audio state scoped to audio', () => {
  test.beforeEach(async ({ page }) => {
    await page.route('**/api/me', route => route.fulfill({
      status: 200, contentType: 'application/json',
      body: JSON.stringify(STUB_USER) }));
    await page.route('**/api/audio/quote', async route => {
      await new Promise(r => setTimeout(r, 900));
      await route.fulfill({ status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ ceiling_ok: true,
          payment: { method: 'balance', charge_cents: 250,
            balance_cents: 99829 } }) });
    });
    await page.setViewportSize({ width: 1363, height: 936 });
    await boot(page);
    await id(page, 'mode-audio').click();
    await page.waitForTimeout(400);
  });

  test('a slow quote from the previous lane never lands', async ({ page }) => {
    await pickAudioLane(page, 'elevenlabs_v3');
    await page.fill('#audio-gen-prompt', 'hello world this is a test');
    await page.waitForTimeout(150);
    await pickAudioLane(page, 'open_suno');
    await page.waitForTimeout(1600);
    const note = await page.evaluate(() =>
      document.getElementById('audio-shelf-note').textContent);
    expect(note).not.toMatch(/words you write/i);
  });

  test('switching mode clears the shared message line', async ({ page }) => {
    await page.evaluate(() => {
      document.getElementById('job-msg').textContent =
        'That file type is not supported.';
    });
    await id(page, 'mode-video').click();
    await page.waitForTimeout(400);
    const msg = await page.evaluate(() =>
      document.getElementById('job-msg').textContent);
    expect(msg).toBe('');
  });

  test('suno conditional fields follow their toggles', async ({ page }) => {
    await pickAudioLane(page, 'open_suno');
    const vis = sel => page.evaluate(s => {
      const el = document.querySelector(s);
      if (!el) return 'missing';
      let n = el;
      while (n && n !== document.body) {
        if (n.style && n.style.display === 'none') return 'hidden';
        n = n.parentElement;
      }
      return 'shown';
    }, sel);
    // Custom mode off: the custom-only fields stay hidden.
    expect(await vis('#audio-control-duration')).toBe('hidden');
    expect(await vis('#audio-control-vocal_gender')).toBe('hidden');
    await page.evaluate(() => {
      const t = document.getElementById('audio-control-custom_mode');
      t.checked = true;
      t.dispatchEvent(new Event('change', { bubbles: true }));
    });
    await page.waitForTimeout(300);
    expect(await vis('#audio-control-duration')).toBe('shown');
    expect(await vis('#audio-control-vocal_gender')).toBe('shown');
    // Instrumental on: lyrics and vocal gender hide.
    await page.evaluate(() => {
      const t = document.getElementById('audio-control-instrumental');
      t.checked = true;
      t.dispatchEvent(new Event('change', { bubbles: true }));
    });
    await page.waitForTimeout(300);
    expect(await vis('#audio-lyrics')).toBe('hidden');
    expect(await vis('#audio-control-vocal_gender')).toBe('hidden');
  });

  test('stem name shows only for the one-stem choice', async ({ page }) => {
    await pickAudioLane(page, 'suno_stems');
    const state = () => page.evaluate(() => {
      const el = document.getElementById('audio-control-stem_name');
      if (!el) return 'missing';
      let n = el;
      while (n && n !== document.body) {
        if (n.style && n.style.display === 'none') return 'hidden';
        n = n.parentElement;
      }
      return 'shown';
    });
    expect(await state()).toBe('hidden');
    await page.evaluate(() => {
      const sel = document.getElementById('audio-control-type');
      [...sel.options].forEach(o => {
        if (/one stem/i.test(o.textContent)) sel.selectedIndex = o.index;
      });
      sel.dispatchEvent(new Event('change', { bubbles: true }));
    });
    await page.waitForTimeout(300);
    expect(await state()).toBe('shown');
  });
});

test.describe('C — stale free label cleared', () => {
  test('free clip wording never survives a paid pick', async ({ page }) => {
    await page.setViewportSize({ width: 1363, height: 936 });
    await boot(page);
    // Pick the free house model through the picker.
    await id(page, 'choose-model').click();
    await page.waitForTimeout(300);
    await page.evaluate(() => {
      const row = document.querySelector(
        '[data-mf-picker="video"] [data-mf-pick="wan2.2"]');
      if (row) row.click();
    });
    await page.waitForTimeout(600);
    const freeLabel = await page.evaluate(() =>
      document.getElementById('create').textContent);
    expect(freeLabel).toMatch(/free/i);
    // Now pick a paid model the same way.
    await id(page, 'choose-model').click();
    await page.waitForTimeout(300);
    await page.evaluate(() => {
      const row = document.querySelector(
        '[data-mf-picker="video"] [data-mf-pick="seedance"]');
      if (row) row.click();
    });
    await page.waitForTimeout(600);
    const paidLabel = await page.evaluate(() =>
      document.getElementById('create').textContent);
    expect(paidLabel).not.toMatch(/free/i);
  });
});

test.describe('D — picker closes the loop', () => {
  test('no-match search shows an empty state with a reset', async ({ page }) => {
    await page.setViewportSize({ width: 1363, height: 936 });
    await boot(page);
    await id(page, 'choose-model').click();
    await page.fill('#model-search', 'zzzzqq');
    await page.waitForTimeout(400);
    const empty = page.locator(
      '[data-mf-picker="video"] .mf-picker-empty');
    await expect(empty).toBeVisible();
    await empty.getByRole('button').click();
    await page.waitForTimeout(300);
    await expect(empty).toBeHidden();
    const search = await page.evaluate(() =>
      document.getElementById('model-search').value);
    expect(search).toBe('');
  });

  test('featured card click opens the picker with a clean search', async ({ page }) => {
    await page.setViewportSize({ width: 1363, height: 936 });
    await boot(page);
    await id(page, 'choose-model').click();
    await page.fill('#model-search', 'kling');
    await page.waitForTimeout(300);
    await page.keyboard.press('Escape');
    await page.waitForTimeout(300);
    await page.evaluate(() => window.scrollTo(0, 900));
    await page.waitForTimeout(300);
    await page.evaluate(() => {
      const card = document.querySelector(
        '#latest-models .mf-rail-card, #latest-models [data-mf-card]');
      if (card) card.click();
    });
    await page.waitForTimeout(600);
    const search = await page.evaluate(() =>
      document.getElementById('model-search').value);
    expect(search).toBe('');
  });

  test('row pick scrolls the composer back into view', async ({ page }) => {
    await page.setViewportSize({ width: 1363, height: 936 });
    await boot(page);
    await page.evaluate(() => window.scrollTo(0, 1200));
    await page.waitForTimeout(300);
    await page.evaluate(() => window.mfTogglePanel('model-panel'));
    await page.waitForTimeout(300);
    await page.locator('[data-mf-picker="video"] [data-mf-pick]')
      .first().click();
    await page.waitForTimeout(900);
    const top = await page.evaluate(() =>
      document.getElementById('composer')
        .getBoundingClientRect().top);
    expect(top).toBeGreaterThanOrEqual(-4);
    expect(top).toBeLessThan(400);
  });
});

test.describe('E — settings opens the editor in every mode', () => {
  test('image settings opens the panel with the size control', async ({ page }) => {
    await page.setViewportSize({ width: 1363, height: 936 });
    await boot(page);
    await id(page, 'mode-image').click();
    await page.waitForTimeout(400);
    await id(page, 'settings').click();
    await page.waitForTimeout(400);
    await expect(id(page, 'settings-panel')).toBeVisible();
    const sizeVisible = await page.evaluate(() => {
      const el = document.getElementById('image-size');
      return !!el && el.offsetParent !== null;
    });
    expect(sizeVisible).toBe(true);
  });

  test('audio settings opens the panel, not the prompt', async ({ page }) => {
    await page.setViewportSize({ width: 1363, height: 936 });
    await boot(page);
    await id(page, 'mode-audio').click();
    await page.waitForTimeout(400);
    await id(page, 'settings').click();
    await page.waitForTimeout(400);
    await expect(id(page, 'settings-panel')).toBeVisible();
    const focused = await page.evaluate(() =>
      document.activeElement
      && document.activeElement.id);
    expect(focused).not.toBe('audio-gen-prompt');
  });
});

test.describe('F — words match the task', () => {
  test('guest note follows the mode', async ({ page }) => {
    await page.setViewportSize({ width: 1363, height: 936 });
    await boot(page);
    const note = () => page.evaluate(() =>
      document.getElementById('composer-note').textContent);
    expect(await note()).toMatch(/video/i);
    await id(page, 'mode-image').click();
    await page.waitForTimeout(400);
    expect(await note()).toMatch(/image/i);
    await id(page, 'mode-audio').click();
    await page.waitForTimeout(400);
    expect(await note()).toMatch(/audio/i);
  });

  test('audio reference note never doubles the word file', async ({ page }) => {
    await page.setViewportSize({ width: 1363, height: 936 });
    await boot(page);
    await id(page, 'mode-audio').click();
    await page.waitForTimeout(400);
    await pickAudioLane(page, 'open_suno');
    const note = await page.evaluate(() =>
      document.getElementById('audio-ref-note').textContent);
    expect(note).not.toMatch(/file file/i);
  });

  test('attachment-first lane gets its own placeholder', async ({ page }) => {
    await page.setViewportSize({ width: 1363, height: 936 });
    await boot(page);
    await id(page, 'mode-audio').click();
    await page.waitForTimeout(400);
    await pickAudioLane(page, 'suno_stems');
    const ph = await page.evaluate(() =>
      document.getElementById('audio-gen-prompt')
        .getAttribute('placeholder'));
    expect(ph).toMatch(/song to split/i);
    expect(ph).not.toMatch(/say or sound/i);
  });

  test('audio settings summary names a choice or Auto', async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await boot(page);
    await id(page, 'mode-audio').click();
    await page.waitForTimeout(500);
    const summary = await page.evaluate(() =>
      document.getElementById('chip-settings-v').textContent);
    expect(summary.trim().length).toBeGreaterThan(0);
  });
});
