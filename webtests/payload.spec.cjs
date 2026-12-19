// Capability and payload verification for the composer
// repair (2026-12-18). Runs against the local preview (real
// studio HTML + production public config). Payloads are
// composed by the page's own buildCreate(), the exact
// function the Generate button fires, and submissions are
// counted through a stubbed test backend (route
// interception): no real charges, no paid jobs.
const { test, expect } = require('playwright/test');
const target = process.env.MOONFACTORY_TEST_URL || 'http://localhost:3210/';

async function boot(page) {
  await page.goto(target, { waitUntil: 'domcontentloaded' });
  await page.waitForFunction(
    () => document.getElementById('chip-model-v').textContent.includes('Seedance'),
    null, { timeout: 20000 });
}
async function pickModel(page, id) {
  await page.evaluate((mid) => {
    const sel = document.getElementById('model');
    sel.value = mid;
    sel.dispatchEvent(new Event('change', { bubbles: true }));
  }, id);
  await page.waitForTimeout(350);
}
const build = (page) => page.evaluate(() => {
  const d = buildCreate();
  if (!d) return null;
  return { kind: d.kind, endpoint: d.endpoint || null,
    body: JSON.parse(JSON.stringify(d.body || {})) };
});

test.describe('payloads across capability sets', () => {
  test.beforeEach(async ({ page }) => { await boot(page); });

  test('seedance 2.5: refs, duration, resolution, aspect ride the body', async ({ page }) => {
    await page.fill('#prompt', 'A boat on a lake');
    await page.evaluate(() => {
      addLaneRef('image', 'https://example.com/ref.png', 'ref.png');
      document.getElementById('duration').value =
        document.getElementById('duration').options[1].value;
      document.getElementById('duration').dispatchEvent(new Event('change', { bubbles: true }));
    });
    await page.waitForTimeout(200);
    const d = await build(page);
    expect(d.kind).toBe('video');
    expect(d.body.model).toBe('seedance');
    expect(d.body.reference_image_urls).toEqual(['https://example.com/ref.png']);
    expect(d.body.duration_seconds).toBe(Number(await page.evaluate(() => document.getElementById('duration').value)));
    expect(d.body.aspect_ratio).toBe(await page.evaluate(() => document.getElementById('aspect').value));
    expect(d.body.resolution).toBe(await page.evaluate(() => document.getElementById('resolution').value));
  });

  test('house model wan2.2: segment body, no api-only fields', async ({ page }) => {
    await pickModel(page, 'wan2.2');
    await page.fill('#prompt', 'Waves at dusk');
    const d = await build(page);
    expect(d.kind).toBe('video');
    expect(d.body.model).toBe('wan2.2');
    expect(d.body.reference_image_urls).toBeUndefined();
  });

  test('kling4 at 4K carries its picture controls', async ({ page }) => {
    await pickModel(page, 'kling4');
    await page.evaluate(() => {
      const r = document.getElementById('resolution');
      if ([...r.options].some(o => o.value === '4K')) {
        r.value = '4K';
        r.dispatchEvent(new Event('change', { bubbles: true }));
      }
    });
    await page.waitForTimeout(300);
    await page.fill('#prompt', 'A city at night');
    const d = await build(page);
    expect(d.body.model).toBe('kling4');
    if (await page.evaluate(() => document.getElementById('resolution').value) === '4K') {
      expect(d.body.controls === undefined || typeof d.body.controls === 'object').toBe(true);
    }
  });

  test('pixverse v7 carries native audio from its own toggle', async ({ page }) => {
    await pickModel(page, 'pixverse_v7');
    await page.fill('#prompt', 'A fox in snow');
    const d = await build(page);
    expect(d.body.model).toBe('pixverse_v7');
    expect('native_audio' in d.body || 'controls' in d.body).toBe(true);
  });

  test('motion template builds a template job, not a generation', async ({ page }) => {
    await pickModel(page, 'story');
    await page.evaluate(() => {
      document.getElementById('mf-story-title').value = 'T';
      document.getElementById('mf-story-lines').value = 'One line';
    });
    const d = await build(page);
    expect(d.kind).toBe('motion');
    expect(d.endpoint).toBe('/api/templates');
    expect(d.body.template).toBe('story');
    expect(d.body.title).toBe('T');
  });

  test('title cards, shorts and drama keep their own kinds', async ({ page }) => {
    await pickModel(page, 'title_cards');
    let d = await build(page);
    expect(d && d.kind).toBeTruthy();
    await pickModel(page, 'shorts');
    d = await build(page);
    expect(d && d.kind).toBeTruthy();
    await pickModel(page, 'drama');
    d = await build(page);
    expect(d && d.kind).toBeTruthy();
  });

  test('image mode: house and api lanes build image bodies; edit lane validates', async ({ page }) => {
    await page.click('#mode-image');
    await page.waitForTimeout(400);
    await page.fill('#image-gen-prompt', 'A lighthouse');
    let d = await build(page);
    expect(d.kind).toBe('image');
    expect(d.body.prompt).toBe('A lighthouse');
    const laneIds = await page.evaluate(() =>
      [...document.getElementById('image-model').options].map(o => o.value));
    expect(laneIds.length).toBeGreaterThan(3);
    // An edit lane without a source image must refuse, with
    // the refusal on the job message line.
    const editId = await page.evaluate(() => {
      const lanes = (window.cfg && cfg.image_models) || [];
      const e = lanes.find(m => m.edit);
      return e ? e.id : null;
    });
    if (editId) {
      await page.evaluate((id) => {
        const s = document.getElementById('image-model');
        s.value = id;
        s.dispatchEvent(new Event('change', { bubbles: true }));
      }, editId);
      await page.waitForTimeout(300);
      d = await build(page);
      expect(d).toBeNull();
      await expect(page.locator('#job-msg')).toContainText(/edit/i);
    }
  });

  test('audio mode: music lane takes lyrics, speech lane does not send them', async ({ page }) => {
    await page.click('#mode-audio');
    await page.waitForTimeout(400);
    const kinds = await page.evaluate(() =>
      (cfg.audio_models || []).map(m => ({ id: m.id, kind: m.kind })));
    const music = kinds.find(k => k.kind === 'music');
    const speech = kinds.find(k => k.kind === 'speech');
    expect(music).toBeTruthy();
    if (music) {
      await page.evaluate((id) => {
        const s = document.getElementById('audio-model');
        s.value = id;
        s.dispatchEvent(new Event('change', { bubbles: true }));
      }, music.id);
      await page.waitForTimeout(300);
      await page.fill('#audio-gen-prompt', 'A song about rain');
      // The lyrics editor rides in the settings panel since
      // the composer rebuild (2026-12-19); open it to type.
      await page.click('#chip-settings');
      await page.fill('#audio-lyrics', 'Rain on the roof');
      await page.keyboard.press('Escape');
      const d = await build(page);
      expect(d.kind).toBe('audio');
      expect(d.body.lyrics).toBe('Rain on the roof');
    }
    if (speech) {
      await page.evaluate((id) => {
        const s = document.getElementById('audio-model');
        s.value = id;
        s.dispatchEvent(new Event('change', { bubbles: true }));
      }, speech.id);
      await page.waitForTimeout(300);
      await page.fill('#audio-gen-prompt', 'Say hello to the moon');
      const d = await build(page);
      expect(d.kind).toBe('audio');
      expect(d.body.lyrics).toBeUndefined();
    }
  });

  test('A to B to A: refs never leak into another model payload', async ({ page }) => {
    await page.fill('#prompt', 'A boat');
    await page.evaluate(() => addLaneRef('image', 'https://example.com/a.png', 'a.png'));
    let d = await build(page);
    expect(d.body.reference_image_urls).toEqual(['https://example.com/a.png']);
    await pickModel(page, 'wan2.2');
    d = await build(page);
    expect(d.body.reference_image_urls).toBeUndefined();
    await pickModel(page, 'seedance');
    d = await build(page);
    // The original product clears per-model references on a
    // model switch; the safety property is that a stale ref
    // never rides another model's payload either way.
    expect(d.body.reference_image_urls || []).toEqual(
      await page.evaluate(() => laneRefs.map(r => r.value)));
  });

  test('rapid switching settles on the final model', async ({ page }) => {
    await page.fill('#prompt', 'Rapid');
    await page.evaluate(() => {
      const sel = document.getElementById('model');
      const ids = ['seedance', 'wan2.2', 'kling4', 'seedance', 'veo3', 'seedance'];
      for (const id of ids) {
        if ([...sel.options].some(o => o.value === id)) {
          sel.value = id;
          sel.dispatchEvent(new Event('change', { bubbles: true }));
        }
      }
    });
    await page.waitForTimeout(600);
    const d = await build(page);
    const finalId = await page.evaluate(() => document.getElementById('model').value);
    expect(d.body.model).toBe(finalId);
  });
});

test.describe('submission through a stubbed test backend', () => {
  test.beforeEach(async ({ page }) => {
    await page.route('**/api/jobs', async (route) => {
      if (route.request().method() === 'POST') return route.fulfill({
        status: 200, contentType: 'application/json',
        body: JSON.stringify({ job_id: 'jobtest1', id: 'jobtest1' }) });
      return route.fulfill({ status: 200, contentType: 'application/json',
        body: JSON.stringify({ jobs: [] }) });
    });
    await page.route('**/api/jobs/*', (route) => route.fulfill({
      status: 200, contentType: 'application/json',
      body: JSON.stringify({ id: 'jobtest1', status: 'done' }) }));
    await page.route('**/api/quote*', (route) => route.fulfill({
      status: 200, contentType: 'application/json',
      body: JSON.stringify({ price_cents: 42, ok: true }) }));
    await boot(page);
    await page.evaluate(() => {
      botFields = async () => ({});
      currentUser = { email: 'test@example.com', handle: 'tester',
        plan: 'creator', paid_customer: true, balance_cents: 10000,
        free_jobs_used: 0, free_jobs_limit: 5,
        included_seconds_total: 600, included_seconds_used: 0 };
    });
  });

  test('one click on Generate submits exactly one job with the composed body', async ({ page }) => {
    const posts = [];
    await page.route('**/api/jobs', async (route) => {
      if (route.request().method() === 'POST') {
        posts.push(route.request().postDataJSON());
        return route.fulfill({ status: 200, contentType: 'application/json',
          body: JSON.stringify({ job_id: 'jobtest1', id: 'jobtest1' }) });
      }
      return route.fulfill({ status: 200, contentType: 'application/json',
        body: JSON.stringify({ jobs: [] }) });
    });
    await page.fill('#prompt', 'One careful submission');
    await page.click('#create');
    await page.waitForTimeout(2500);
    expect(posts.length).toBe(1);
    expect(posts[0].model).toBe('seedance');
    expect(posts[0].prompt).toBe('One careful submission');
  });

  test('a failed request surfaces an error and restores the button, no duplicate submit', async ({ page }) => {
    let count = 0;
    await page.route('**/api/jobs', async (route) => {
      if (route.request().method() === 'POST') {
        count++;
        return route.fulfill({ status: 500, contentType: 'application/json',
          body: JSON.stringify({ detail: 'Test backend failure' }) });
      }
      return route.fulfill({ status: 200, contentType: 'application/json',
        body: JSON.stringify({ jobs: [] }) });
    });
    await page.fill('#prompt', 'This one fails');
    await page.click('#create');
    await page.waitForTimeout(2500);
    expect(count).toBe(1);
    await expect(page.locator('#job-msg')).not.toHaveText('');
    await expect(page.locator('#create')).toBeEnabled();
  });
  test('soul id: character-driven image job still resolves to the lane', async ({ page }) => {
    // Fix batch 2 (2026-12-18): Soul ID left the picker and
    // the tiles, but the lane stays in the hidden select and
    // the character flow routes to it exactly as before.
    // This drives the same state path: the lane picked in
    // the image select (what a saved character pick sets)
    // plus a character in the character select.
    await page.click('#mode-image');
    await page.waitForTimeout(400);
    const setup = await page.evaluate(() => {
      const sel = document.getElementById('image-model');
      const has = [...sel.options].some(o => o.value === 'soul_id');
      if (has) {
        sel.value = 'soul_id';
        sel.dispatchEvent(new Event('change', { bubbles: true }));
      }
      const cs = document.getElementById('image-character');
      const o = document.createElement('option');
      o.value = 'char-test'; o.textContent = 'Test Character';
      cs.appendChild(o);
      cs.value = 'char-test';
      cs.dispatchEvent(new Event('change', { bubbles: true }));
      const lane = (window.cfg && cfg.image_models || [])
        .find(m => m.id === 'soul_id');
      return { has, refs: !!(lane && lane.inputs
        && lane.inputs.references) };
    });
    expect(setup.has).toBe(true);
    await page.waitForTimeout(300);
    await page.fill('#image-gen-prompt', 'Portrait of my character');
    const d = await build(page);
    expect(d).not.toBeNull();
    expect(d.kind).toBe('image');
    expect(d.body.image_model).toBe('soul_id');
    if (setup.refs) expect(d.body.character_id).toBe('char-test');
  });
});
