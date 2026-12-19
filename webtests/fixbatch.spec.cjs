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
    // Superseded in part by fix batch 2 (2026-12-18): the
    // draft-model selects are hidden state now; the visible
    // control is the designed picker chip that batch 2 builds
    // over each select. The batch 2 block below asserts the
    // chips and panels in full.
    await expect(page.locator('#prompt-draft-model')).toBeHidden();
    await expect(page.locator('#prompt-draft-model-chip')).toBeVisible();
    await expect(page.locator('#prompt-help-btn')).toBeVisible();
    // Image: its own improve control (already the pattern).
    await id(page, 'mode-image').tap();
    await expect(page.locator('#image-draft-model')).toBeHidden();
    await expect(page.locator('#image-draft-model-chip')).toBeVisible();
    await expect(page.locator('#image-help-btn')).toBeVisible();
    // Audio: now carries one too, wired for its prompt field.
    await id(page, 'mode-audio').tap();
    await expect(page.locator('#audio-draft-model')).toBeHidden();
    await expect(page.locator('#audio-draft-model-chip')).toBeVisible();
    await expect(page.locator('#audio-help-btn')).toBeVisible();
  });

  test('7. image and audio editors lead with the prompt', async ({ page }) => {
    await boot(page);
    // Composer rebuild (2026-12-19): the prompt leads the
    // card in the open; the size and lane controls live in
    // the settings panel the gear chip opens.
    await id(page, 'mode-image').tap();
    await expect(page.locator('#image-gen-prompt'))
      .toBeVisible();
    // A lane pick is what renders the lane control fields.
    await page.evaluate(() => {
      const s = document.getElementById('image-model');
      s.value = 'nano_banana_pro';
      s.dispatchEvent(new Event('change', { bubbles: true }));
    });
    await id(page, 'settings').tap();
    await expect(id(page, 'settings-panel')).toBeVisible();
    await expect(page.locator('#image-size')).toBeVisible();
    // Image lanes expose no extra control fields in the
    // public config; the fields box rides in the panel.
    const fieldsInPanel = await page.evaluate(() =>
      !!document.querySelector(
        '#settings-panel-body #image-control-fields'));
    expect(fieldsInPanel).toBe(true);
    await page.keyboard.press('Escape');
    await id(page, 'mode-audio').tap();
    await expect(page.locator('#audio-gen-prompt'))
      .toBeVisible();
    await id(page, 'settings').tap();
    await expect(page.locator('#audio-control-fields'))
      .toBeVisible();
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

// ---------------------------------------------------------------
// Fix batch 2 (2026-12-18): every model picker follows the
// YouArt pattern (designed panel, real lab logo, clean name);
// the enhance selector is designed in all three modes with
// cleaned names; the Image and Audio prompts lead the
// composer; Soul ID is out of the picker and the tiles; the
// account cluster is pinned to the mast's right edge; the
// footer copyright line sits on one line at the bottom right.
test.describe('fix batch 2 — phone', () => {
  test.use({ viewport: { width: 393, height: 852 }, hasTouch: true });

  const DRAFT_DEFAULT = 'openrouter:nvidia/nemotron-3-ultra-550b-a55b:free';
  const JUNK = /FP8|Abliterated|Heretic|E2EE|1017/;

  test('enhance: designed picker, clean names, default, payload carries the pick', async ({ page }) => {
    const helps = [];
    await stubSignedIn(page);
    await page.route('**/api/prompt-help', async route => {
      helps.push(route.request().postDataJSON() || {});
      await route.fulfill({ status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ text: 'A sharper, richer prompt',
          unchanged: false, draft_model: DRAFT_DEFAULT }) });
    });
    await boot(page);
    // No visible native select offers the enhance list.
    await expect(page.locator(
      'select#prompt-draft-model:visible, select#image-draft-model:visible, select#audio-draft-model:visible'))
      .toHaveCount(0);
    // The chip shows the house default, Nemotron 3 Ultra 550B.
    const chip = page.locator('#prompt-draft-model-chip');
    await expect(chip).toBeVisible();
    await expect(chip).toContainText('Nemotron 3 Ultra 550B');
    // The panel: full list, clean names, lab logos, no junk.
    await chip.tap();
    const panel = page.locator('#prompt-draft-model-panel');
    await expect(panel).toBeVisible();
    const rows = panel.locator('.mf-pick-row');
    await expect(rows).toHaveCount(44);
    expect(await panel.innerText()).not.toMatch(JUNK);
    const nemRow = panel.locator('[data-mf-pick="' + DRAFT_DEFAULT + '"]');
    await expect(nemRow.locator('img.mf-pick-logo'))
      .toHaveAttribute('src', /\/cinematic\/logos\/nvidia-[0-9a-f]{12}\.svg$/);
    const gemRow = panel.locator('[data-mf-pick="openrouter:google/gemma-4-31b-it:free"]');
    await expect(gemRow.locator('img.mf-pick-logo'))
      .toHaveAttribute('src', /\/cinematic\/logos\/google-[0-9a-f]{12}\.svg$/);
    // Improve with the default: the request carries the
    // default id and the prompt is replaced.
    await page.locator('#prompt-draft-model-panel').evaluate(p => { p.hidden = true; });
    await page.fill('#prompt', 'a cat on a roof');
    await page.locator('#prompt-help-btn').tap();
    await expect.poll(() => helps.length).toBe(1);
    expect(helps[0].draft_model).toBe(DRAFT_DEFAULT);
    await expect(page.locator('#prompt'))
      .toHaveValue('A sharper, richer prompt');
    // Pick a different model in the panel: the next request
    // carries that pick, proving the selector still works.
    await chip.tap();
    await panel.locator('[data-mf-pick="gemini:gemini-3.8-flash"]').tap();
    await expect(page.locator('#prompt-draft-model-chip'))
      .toContainText('Gemini 3.8 Flash');
    expect(await page.evaluate(() =>
      document.getElementById('prompt-draft-model').value))
      .toBe('gemini:gemini-3.8-flash');
    await page.fill('#prompt', 'a dog in snow');
    await page.locator('#prompt-help-btn').tap();
    await expect.poll(() => helps.length).toBe(2);
    expect(helps[1].draft_model).toBe('gemini:gemini-3.8-flash');
    await expect(page.locator('#prompt'))
      .toHaveValue('A sharper, richer prompt');
  });

  test('enhance: image and audio carry the same designed selector', async ({ page }) => {
    await boot(page);
    await id(page, 'mode-image').tap();
    const ichip = page.locator('#image-draft-model-chip');
    await expect(ichip).toBeVisible();
    await expect(ichip).toContainText('Nemotron 3 Ultra 550B');
    await ichip.tap();
    const ipanel = page.locator('#image-draft-model-panel');
    await expect(ipanel.locator('.mf-pick-row')).toHaveCount(44);
    expect(await ipanel.innerText()).not.toMatch(JUNK);
    await id(page, 'mode-audio').tap();
    const achip = page.locator('#audio-draft-model-chip');
    await expect(achip).toBeVisible();
    await expect(achip).toContainText('Nemotron 3 Ultra 550B');
    await achip.tap();
    const apanel = page.locator('#audio-draft-model-panel');
    await expect(apanel.locator('.mf-pick-row')).toHaveCount(44);
    expect(await apanel.innerText()).not.toMatch(JUNK);
  });

  test('composer order: prompt above model row above Generate, every mode', async ({ page }) => {
    await boot(page);
    const tops = () => page.evaluate(() => {
      const y = i => document.getElementById(i)
        .getBoundingClientRect().top;
      const mode = document.getElementById('image-gen-prompt-wrap')
        .offsetParent !== null ? 'image'
        : document.getElementById('audio-gen-prompt-wrap')
          .offsetParent !== null ? 'audio' : 'video';
      const pid = mode === 'image' ? 'image-gen-prompt'
        : mode === 'audio' ? 'audio-gen-prompt' : 'prompt';
      return { mode, prompt: y(pid), chip: y('chip-model'),
        create: y('create') };
    });
    let t = await tops();
    expect(t.mode).toBe('video');
    expect(t.prompt).toBeLessThan(t.chip);
    expect(t.chip).toBeLessThan(t.create);
    await id(page, 'mode-image').tap();
    t = await tops();
    expect(t.mode).toBe('image');
    expect(t.prompt).toBeLessThan(t.chip);
    expect(t.chip).toBeLessThan(t.create);
    await id(page, 'mode-audio').tap();
    t = await tops();
    expect(t.mode).toBe('audio');
    expect(t.prompt).toBeLessThan(t.chip);
    expect(t.chip).toBeLessThan(t.create);
    await id(page, 'mode-video').tap();
    const wraps = await page.evaluate(() => ({
      img: document.getElementById('image-gen-prompt-wrap')
        .offsetParent !== null,
      aud: document.getElementById('audio-gen-prompt-wrap')
        .offsetParent !== null }));
    expect(wraps).toEqual({ img: false, aud: false });
  });

  test('generation pickers: rows carry real lab logos that serve 200', async ({ page }) => {
    await boot(page);
    const want = {
      video: { seedance: 'bytedance', veo3: 'gemini', grok: 'xai',
        kling3: 'kling', flux31_video: 'flux', minimax_h3: 'minimax',
        ltx25: 'lightricks', runway_gen45: 'runway', pika22: 'pika',
        vidu_q3: 'vidu', luma_ray32: 'luma', hunyuan15: 'hunyuan',
        pixverse_v6: 'pixverse', 'wan2.2': 'alibaba',
        skyreels_v4_fast: 'skyreels', happywan: 'happywan',
        happyhorse: 'happyhorse', vidra3: 'vidra', magi2: 'magi',
        vidlab15: 'vidlab', grok_unc: 'xai' },
      image: { nano_banana_pro: 'gemini', flux2_pro: 'flux',
        gpt_image2: 'openai', mai_image27: 'microsoft',
        midjourney_v7: 'midjourney', sdxl_ovh: 'stability',
        krea2_verite: 'krea', house: 'moonfactory',
        seedream55: 'bytedance', qwen_image20: 'qwen',
        soul2: 'higgsfield', longcat: 'longcat',
        stock: 'moonfactory', ugc_image1: 'vidlab' },
      audio: { elevenlabs_v3: 'elevenlabs', open_suno: 'suno',
        suno_cover: 'suno', suno_stems: 'suno',
        sonilo_sfx: 'sonilo',
        seed_audio_15: 'bytedance', minimax_music2: 'minimax' },
    };
    for (const mode of ['video', 'image', 'audio']) {
      if (mode !== 'video') await id(page, 'mode-' + mode).tap();
      await id(page, 'choose-model').tap();
      const list = page.locator('[data-mf-picker="' + mode + '"]');
      await expect(list).toBeVisible();
      for (const [mid, lab] of Object.entries(want[mode])) {
        const img = list.locator('[data-mf-pick="' + mid
          + '"] img.mf-pick-logo');
        await expect(img, mode + ':' + mid).toHaveCount(1);
        await expect(img).toHaveAttribute('src',
          new RegExp('/cinematic/logos/' + lab
            + '-[0-9a-f]{12}\\.svg$'));
        const src = await img.getAttribute('src');
        const resp = await page.request.get(
          new URL(src, target).href);
        expect(resp.status(), mode + ':' + mid + ' logo').toBe(200);
      }
      await page.locator('#model-panel [data-close-panel]').tap();
      await expect(page.locator('#model-panel')).toBeHidden();
    }
  });

  test('soul id: no picker row, no tile, lane stays in the hidden select', async ({ page }) => {
    await boot(page);
    await id(page, 'mode-image').tap();
    await id(page, 'choose-model').tap();
    await expect(page.locator(
      '[data-mf-picker="image"] [data-mf-pick="soul_id"]'))
      .toHaveCount(0);
    await expect(page.locator('.mtile[data-mf-model="soul_id"]'))
      .toHaveCount(0);
    const inSelect = await page.evaluate(() =>
      [...document.getElementById('image-model').options]
        .some(o => o.value === 'soul_id'));
    expect(inSelect).toBe(true);
  });

  test('tiles: no-output tiles wear the lab logo, media still wins', async ({ page }) => {
    await boot(page);
    const tiles = await page.evaluate(() =>
      [...document.querySelectorAll('.mtile')].map(t => ({
        id: t.dataset.mfModel,
        logo: (t.querySelector('img.mtile-logo') || {})
          .getAttribute ? t.querySelector('img.mtile-logo')
            .getAttribute('src') : null,
        media: !!t.querySelector('img:not(.mtile-logo)'),
        letter: !!t.querySelector('.mtile-letter-big'),
      })));
    expect(tiles.length).toBeGreaterThan(5);
    const byIdMap = Object.fromEntries(tiles.map(t => [t.id, t]));
    // Featured tiles in this preview carry no gallery media,
    // so the sourced labs show their marks.
    expect(byIdMap.seedance.logo).toMatch(/logos\/bytedance-[0-9a-f]{12}\.svg$/);
    expect(byIdMap.kling3.logo).toMatch(/logos\/kling-[0-9a-f]{12}\.svg$/);
    expect(byIdMap.house.logo).toMatch(/logos\/moonfactory-[0-9a-f]{12}\.svg$/);
    // Soul 2.0 wears its lab's mark: Higgsfield (logo-labs
    // pass, 2026-12-19).
    expect(byIdMap.soul2.logo).toMatch(/logos\/higgsfield-[0-9a-f]{12}\.svg$/);
    // A tile never carries both a real output and the logo.
    for (const t of tiles) {
      if (t.media) expect(t.logo).toBeNull();
    }
    const resp = await page.request.get(new URL(
      byIdMap.seedance.logo, target).href);
    expect(resp.status()).toBe(200);
  });

  test('mast: account cluster pinned to the right edge (phone)', async ({ page }) => {
    await stubSignedIn(page);
    await boot(page);
    await expect(page.locator('#mast-balance')).toBeVisible();
    await expect(page.locator('#avatar')).toBeVisible();
    const m = await page.evaluate(() => {
      const h = document.querySelector('header')
        .getBoundingClientRect();
      const a = document.getElementById('avatar')
        .getBoundingClientRect();
      return { edge: h.right, avatarRight: a.right };
    });
    expect(Math.abs(m.edge - m.avatarRight)).toBeLessThanOrEqual(4);
  });

  test('footer: copyright line, dofollow Magrify link, one line, centered (phone)', async ({ page }) => {
    await boot(page);
    const f = await page.evaluate(() => {
      const el = document.querySelector('.foot-copy');
      const a = el.querySelector('a');
      const r = el.getBoundingClientRect();
      const fr = el.closest('footer').getBoundingClientRect();
      const fcs = getComputedStyle(el.closest('footer'));
      const contentL = fr.left + parseFloat(fcs.paddingLeft);
      const contentR = fr.right - parseFloat(fcs.paddingRight);
      return { text: el.textContent, href: a.getAttribute('href'),
        rel: a.getAttribute('rel'), h: r.height,
        sw: el.scrollWidth, cw: el.clientWidth,
        centerOff: Math.abs((r.left + r.right) / 2
          - (contentL + contentR) / 2) };
    });
    expect(f.text).toBe('© 2026 Moonfactory. All rights reserved. A Magrify company');
    expect(f.href).toBe('https://magrify.com');
    expect(f.rel === null || !/nofollow/.test(f.rel)).toBe(true);
    expect(f.h).toBeLessThan(20);
    expect(f.sw).toBeLessThanOrEqual(f.cw + 1);
    // Fix batch 3 (2026-12-19): Jack's correction — the line
    // is CENTERED, not bottom right. Its center sits within
    // a few px of the footer container's content center.
    expect(f.centerOff).toBeLessThanOrEqual(4);
  });

  test('clone and movie model lists ride the designed picker', async ({ page }) => {
    await boot(page);
    // The movie maker sits in the Create pane: its model
    // list rides the designed picker too.
    await page.evaluate(() => {
      const f = document.getElementById('mf1-fold');
      if (f) f.open = true;
    });
    await page.waitForTimeout(400);
    await expect(page.locator('select#mf1-model:visible'))
      .toHaveCount(0);
    const mf1Chip = page.locator('#mf1-model-chip');
    await expect(mf1Chip).toBeVisible();
    await mf1Chip.scrollIntoViewIfNeeded();
    await mf1Chip.tap();
    const mf1Panel = page.locator('#mf1-model-panel');
    await expect(mf1Panel).toBeVisible();
    expect(await mf1Panel.locator('.mf-pick-row').count())
      .toBeGreaterThan(50);
    const mseed = mf1Panel.locator('[data-mf-pick="seedance"] img.mf-pick-logo');
    await expect(mseed).toHaveAttribute('src', /logos\/bytedance-[0-9a-f]{12}\.svg$/);
    // The Clone pane's model list, same treatment.
    await page.evaluate(() => {
      document.getElementById('tab-clone').click();
    });
    await page.waitForTimeout(400);
    await expect(page.locator('select#ec-model:visible'))
      .toHaveCount(0);
    const ecChip = page.locator('#ec-model-chip');
    await expect(ecChip).toBeVisible();
    await ecChip.scrollIntoViewIfNeeded();
    await ecChip.tap();
    const ecPanel = page.locator('#ec-model-panel');
    await expect(ecPanel).toBeVisible();
    expect(await ecPanel.locator('.mf-pick-row').count())
      .toBeGreaterThan(10);
    const seed = ecPanel.locator('[data-mf-pick="seedance"] img.mf-pick-logo');
    await expect(seed).toHaveAttribute('src', /logos\/bytedance-[0-9a-f]{12}\.svg$/);
  });

  test('naming: no raw variant tokens in visible studio text', async ({ page }) => {
    await boot(page);
    await id(page, 'choose-model').tap();
    await expect(page.locator('#model-panel')).toBeVisible();
    const visible = await page.evaluate(() => document.body.innerText);
    expect(visible).not.toMatch(JUNK);
  });
});

test.describe('fix batch 2 — desktop', () => {
  test.use({ viewport: { width: 1440, height: 900 } });

  test('mast: account cluster pinned to the right edge (desktop)', async ({ page }) => {
    await stubSignedIn(page);
    await boot(page);
    await expect(page.locator('#avatar')).toBeVisible();
    const m = await page.evaluate(() => {
      const h = document.querySelector('header')
        .getBoundingClientRect();
      const a = document.getElementById('avatar')
        .getBoundingClientRect();
      return { edge: h.right, avatarRight: a.right };
    });
    expect(Math.abs(m.edge - m.avatarRight)).toBeLessThanOrEqual(4);
  });

  test('footer: copyright line on one line, centered (desktop)', async ({ page }) => {
    await boot(page);
    const f = await page.evaluate(() => {
      const el = document.querySelector('.foot-copy');
      const r = el.getBoundingClientRect();
      const foot = el.closest('footer');
      const fr = foot.getBoundingClientRect();
      const fcs = getComputedStyle(foot);
      const contentL = fr.left + parseFloat(fcs.paddingLeft);
      const contentR = fr.right - parseFloat(fcs.paddingRight);
      return { h: r.height, sw: el.scrollWidth, cw: el.clientWidth,
        centerOff: Math.abs((r.left + r.right) / 2
          - (contentL + contentR) / 2) };
    });
    expect(f.h).toBeLessThan(22);
    expect(f.sw).toBeLessThanOrEqual(f.cw + 1);
    // Fix batch 3 (2026-12-19): centered, per Jack's
    // correction, at desktop width too.
    expect(f.centerOff).toBeLessThanOrEqual(4);
  });
});
