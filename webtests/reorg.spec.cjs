// Studio reorganization (2026-12-19): the category first
// audio picker, the workflow and category selectors, the
// attachment parking, the suggestion strip, the Use In
// journeys across toggles, the chain confirm gate and
// resume, and the WAV utility. Runs against the local
// preview (this branch's real studio HTML) with the config
// route stubbed to the captured production payload merged
// with this branch's own audio models and studio registry
// fixture (scratch/dump_config_fixture.py). Every provider
// facing call is stubbed at the route layer and its request
// body captured: nothing here spends anything, and the
// payloads asserted are the ones the page would send.
const fs = require('fs');
const path = require('path');
const { test, expect } = require('playwright/test');
const target = process.env.MOONFACTORY_TEST_URL || 'http://localhost:3210/';
const id = (page, key) => page.getByTestId(key);

const CAPTURED = JSON.parse(fs.readFileSync(path.join(
  __dirname, '..', '..', 'moonfactory-composer-repair-output',
  'preview-data', 'config.json'), 'utf8'));
const FIXTURE = JSON.parse(fs.readFileSync(path.join(
  __dirname, 'fixtures', 'studio-config.json'), 'utf8'));
const MERGED = { ...CAPTURED, audio_models: FIXTURE.audio_models,
  studio: FIXTURE.studio };

const STUB_USER = {
  email: 'owner@example.com', display_name: 'Owner',
  auth_provider: 'email', verified: true, plan: 'creator',
  paid_customer: true, is_owner: true, adult_confirmed: true,
  access_surface: 'create', surface_label: 'Create',
  handle: 'owner', avatar_url: null, gallery_opt_out: false,
  past_due: false, plan_paid_via: 'card', np_subscription: false,
  np_funded_usd: null, plan_paid_through: null, plan_renewing: true,
  plan_cancelling: false, plan_ends_at: null, balance_cents: 99829,
  has_password: true, has_google: false, has_apple: false,
  card_last4: '4242', auto_reload_enabled: false,
  auto_reload_amount_cents: 1000, free_jobs_used: 0,
  free_jobs_limit: 5, default_model: 'seedance',
  included_seconds_used: 0, included_seconds_total: 0,
  included_budget_cents_used: 0, included_budget_cents_total: 0,
  net_paid_cents: 0, cost_settled_cents: 0,
};

const JOBS = [
  { id: 'job-video-1', kind: 'video', status: 'done',
    model: 'Seedance 2.5', model_id: 'seedance',
    prompt: 'a harbor at dawn', ext: 'mp4', has_file: true,
    has_thumb: true, duration_seconds: 5, charged_cents: 0,
    extra_assets: [], midi_state: null },
  { id: 'job-song-1', kind: 'audio', status: 'done',
    model: 'Open Suno', model_id: '', audio_model: 'open_suno',
    prompt: 'a bright folk song', ext: 'mp3', has_file: true,
    duration_seconds: 60, charged_cents: 0,
    extra_assets: [], midi_state: null },
  { id: 'job-stems-1', kind: 'audio', status: 'done',
    model: 'Suno Stem Splitter', model_id: '',
    audio_model: 'suno_stems', prompt: 'split this',
    ext: 'zip', has_file: true, duration_seconds: 60,
    charged_cents: 0, midi_state: 'done',
    extra_assets: [{ name: 'melody', ext: 'mid', kind: 'midi',
      url: '/api/jobs/job-stems-1/extra/melody' }] },
  { id: 'chain-1', kind: 'chain', status: 'error',
    model: 'Split, then extend', model_id: '', prompt: '',
    error: 'a step of this chain failed', charged_cents: 0,
    chain: 'split_extend', chain_total_cents: 1375,
    chain_steps: [
      { lane: 'suno_stems', title: 'Split the stems',
        price_cents: 625, status: 'done', job_id: 'step-1' },
      { lane: 'suno_extend_upload', title: 'Extend the first stem',
        price_cents: 750, status: 'error', job_id: 'step-2' }] },
];

async function stubWorld(page, captured) {
  await page.route('**/api/config', route => route.fulfill({
    status: 200, contentType: 'application/json',
    body: JSON.stringify(MERGED) }));
  await page.route('**/api/me', route => route.fulfill({
    status: 200, contentType: 'application/json',
    body: JSON.stringify(STUB_USER) }));
  await page.route('**/api/jobs?recent=1', route => route.fulfill({
    status: 200, contentType: 'application/json',
    body: JSON.stringify({ jobs: JOBS, total_videos: 3,
      total_images: 0 }) }));
  await page.route('**/api/audio/quote', route => route.fulfill({
    status: 200, contentType: 'application/json',
    body: JSON.stringify({ price_cents: 750, hold: false }) }));
  await page.route('**/api/jobs/*/file', route => route.fulfill({
    status: 200, contentType: 'audio/mpeg',
    body: Buffer.from('fake-media-bytes') }));
  await page.route('**/api/jobs/*/extra/*', route => route.fulfill({
    status: 200, contentType: 'audio/midi',
    body: Buffer.from('MThd-fake-midi') }));
  await page.route('**/api/audio/wav', async route => {
    captured.wav.push(route.request().postDataJSON() || {});
    await route.fulfill({ status: 200,
      contentType: 'application/json',
      body: JSON.stringify({ job_id: 'job-wav-1',
        status: 'running' }) });
  });
  await page.route('**/api/chains/quote', async route => {
    captured.chainQuotes.push(route.request().postDataJSON() || {});
    await route.fulfill({ status: 200,
      contentType: 'application/json',
      body: JSON.stringify({ chain: 'split_extend',
        title: 'Split, then extend',
        steps: [
          { lane: 'suno_stems', title: 'Split the stems',
            price_cents: 625 },
          { lane: 'suno_extend_upload',
            title: 'Extend the first stem', price_cents: 750 }],
        total_cents: 1375 }) });
  });
  await page.route('**/api/chains', async route => {
    captured.chainCreates.push(route.request().postDataJSON() || {});
    await route.fulfill({ status: 200,
      contentType: 'application/json',
      body: JSON.stringify({ job_id: 'chain-new',
        status: 'running', total_cents: 1375 }) });
  });
  await page.route('**/api/chains/*/resume/quote', async route => {
    await route.fulfill({ status: 200,
      contentType: 'application/json',
      body: JSON.stringify({ chain: 'split_extend',
        title: 'Split, then extend',
        steps: [{ lane: 'suno_extend_upload',
          title: 'Extend the first stem', price_cents: 750 }],
        total_cents: 750 }) });
  });
  await page.route('**/api/chains/*/resume', async route => {
    captured.chainResumes.push(route.request().postDataJSON() || {});
    await route.fulfill({ status: 200,
      contentType: 'application/json',
      body: JSON.stringify({ job_id: 'chain-1',
        status: 'running', total_cents: 750 }) });
  });
}

async function boot(page) {
  await page.goto(target, { waitUntil: 'domcontentloaded' });
  await expect(id(page, 'composer')).toBeVisible();
  await expect(id(page, 'choose-model')).toContainText(/Seedance/i,
    { timeout: 15000 });
}
async function toAudio(page) {
  await id(page, 'mode-audio').click();
  // Composer rebuild (2026-12-19): the audio options live
  // in the settings panel now, behind the settings chip.
  await id(page, 'settings').click();
  await expect(page.locator('#audio-opts')).toBeVisible();
  await expect(page.locator('#reorg-workflow')).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(id(page, 'settings-panel')).toBeHidden();
}
// The native selects ride hidden state rows in the shipped
// design (the pickers and chips are the visible controls),
// so specs set them by value and fire the same change event
// a visible pick would.
async function pick(page, selector, value) {
  await page.evaluate(([sel, v]) => {
    const s = document.querySelector(sel);
    s.value = v;
    s.dispatchEvent(new Event('change', { bubbles: true }));
  }, [selector, value]);
}
async function attachRef(page, kind, file) {
  await page.evaluate(k => pickAudioRefFile(k), kind);
  await page.setInputFiles('#audio-ref-file', file);
}

const MIDI_FILE = { name: 'melody.mid', mimeType: 'audio/midi',
  buffer: Buffer.from('MThd\x00\x00\x00\x06\x00\x01\x00\x01\x01\xe0'
    + 'MTrk\x00\x00\x00\x04\x00\xff\x2f\x00', 'latin1') };
const MP3_FILE = { name: 'song.mp3', mimeType: 'audio/mpeg',
  buffer: Buffer.from('fake-mp3-bytes') };

test.describe('studio reorganization — phone', () => {
  test.use({ viewport: { width: 393, height: 852 },
    hasTouch: true });

  test('1. the audio picker is category first and matches the table', async ({ page }) => {
    const captured = { wav: [], chainQuotes: [], chainCreates: [], chainResumes: [] };
    await stubWorld(page, captured);
    await boot(page);
    await toAudio(page);
    await id(page, 'choose-model').tap();
    const panel = id(page, 'model-panel');
    await expect(panel).toBeVisible();
    const shape = await page.evaluate(() => {
      const list = document.querySelector(
        '[data-mf-picker="audio"]');
      const kids = [...list.children].map(el => ({
        head: el.classList.contains('mf-cat-head')
          ? el.textContent : null,
        pick: el.dataset ? el.dataset.mfPick || null : null,
        workflow: el.dataset ? el.dataset.mfWorkflow || null : null,
        label: el.textContent }));
      return kids;
    });
    const heads = shape.filter(k => k.head).map(k => k.head);
    expect(heads).toEqual(['Music', 'Voice', 'Sound effects',
      'Remix']);
    // Nothing pickable sits above the first category head.
    const firstHead = shape.findIndex(k => k.head);
    expect(shape.slice(0, firstHead).every(k => !k.pick
      && !k.workflow)).toBe(true);
    const section = name => {
      const start = shape.findIndex(k => k.head === name);
      const end = shape.findIndex((k, i) => i > start && k.head);
      return shape.slice(start + 1, end < 0 ? undefined : end);
    };
    const music = section('Music').map(k => k.pick || k.workflow);
    expect(music).toContain('open_suno');
    expect(music).toContain('minimax_music2');
    expect(music).toContain('seed_audio_15');
    const voice = section('Voice').map(k => k.pick || k.workflow);
    expect(voice).toContain('elevenlabs_v3');
    expect(voice).toContain('seed_audio_15');
    expect(voice).toContain('runway_sts');
    const sfx = section('Sound effects')
      .map(k => k.pick || k.workflow);
    expect(sfx).toContain('sonilo_sfx');
    expect(sfx).toContain('seed_audio_15');
    const remix = section('Remix').map(k => k.pick || k.workflow);
    for (const want of ['cover_song', 'extend_song', 'add_vocals',
      'add_instrumental', 'mashup_songs', 'split_stems',
      'suno_stems', 'seed_stems'])
      expect(remix).toContain(want);
  });

  test('2. the video picker offers the sound workflows', async ({ page }) => {
    const captured = { wav: [], chainQuotes: [], chainCreates: [], chainResumes: [] };
    await stubWorld(page, captured);
    await boot(page);
    await id(page, 'choose-model').tap();
    await expect(id(page, 'model-panel')).toBeVisible();
    const cross = await page.evaluate(() => {
      const list = document.querySelector(
        '[data-mf-picker="video"]');
      return [...list.querySelectorAll('[data-mf-workflow]')]
        .map(el => el.dataset.mfWorkflow);
    });
    for (const want of ['dub_video', 'translate_video',
      'sound_for_video', 'soundtrack_video', 'change_voice'])
      expect(cross).toContain(want);
    await page.locator(
      '[data-mf-picker="video"] [data-mf-workflow="dub_video"]'
    ).tap();
    await expect(page.locator('#audio-model')).toHaveValue(
      'seed_dubbing');
    await expect(page.locator('#reorg-note')).toContainText(
      'Dub a video');
  });

  test('3. a workflow pick sets its model in the open and filters the list', async ({ page }) => {
    const captured = { wav: [], chainQuotes: [], chainCreates: [], chainResumes: [] };
    await stubWorld(page, captured);
    await boot(page);
    await toAudio(page);
    await pick(page, '#reorg-workflow', 'translate_video');
    await expect(page.locator('#audio-model')).toHaveValue(
      'seed_translation');
    await expect(page.locator('#reorg-note')).toContainText(
      'Seed Audio Translation');
    const options = await page.evaluate(() =>
      [...document.getElementById('audio-model').options]
        .map(o => o.value));
    expect(options).toEqual(['seed_translation']);
    await pick(page, '#reorg-category', 'remix');
    await pick(page, '#reorg-workflow', '');
    const remixOptions = await page.evaluate(() =>
      [...document.getElementById('audio-model').options]
        .map(o => o.value));
    for (const o of remixOptions)
      expect(o.startsWith('suno_') || o === 'seed_stems')
        .toBe(true);
    expect(remixOptions).toContain('suno_stems');
    expect(remixOptions).toContain('seed_stems');
  });

  test('4. an attachment the next model cannot take is parked, then restored', async ({ page }) => {
    const captured = { wav: [], chainQuotes: [], chainCreates: [], chainResumes: [] };
    await stubWorld(page, captured);
    await boot(page);
    await toAudio(page);
    await pick(page, '#audio-model', 'open_suno');
    await attachRef(page, 'midi', MIDI_FILE);
    await expect(page.locator('#audio-ref-list'))
      .toContainText('melody.mid');
    await pick(page, '#audio-model', 'elevenlabs_v3');
    await expect(page.locator('#reorg-parked'))
      .toContainText('melody.mid');
    await expect(page.locator('#audio-refs'))
      .toBeHidden();
    await pick(page, '#audio-model', 'open_suno');
    await expect(page.locator('#audio-ref-list'))
      .toContainText('melody.mid');
    await expect(page.locator('#reorg-parked')).toHaveCount(0);
  });

  test('5. attaching a melody suggests the song workflow and applies it', async ({ page }) => {
    const captured = { wav: [], chainQuotes: [], chainCreates: [], chainResumes: [] };
    await stubWorld(page, captured);
    await boot(page);
    await toAudio(page);
    await pick(page, '#audio-model', 'open_suno');
    await attachRef(page, 'midi', MIDI_FILE);
    const strip = page.locator('#reorg-suggest');
    await expect(strip).toContainText('Make a song');
    // The suggestion strip rides inside the settings panel
    // since the composer rebuild; open it to tap the button.
    await id(page, 'settings').click();
    await strip.getByRole('button', { name: 'Make a song' })
      .click();
    await page.keyboard.press('Escape');
    await expect(page.locator('#reorg-workflow'))
      .toHaveValue('make_song');
    await expect(page.locator('#audio-model')).toHaveValue(
      'open_suno');
    await expect(page.locator('#audio-ref-list'))
      .toContainText('melody.mid');
  });

  test('6. Use In carries a finished video into a sound workflow', async ({ page }) => {
    const captured = { wav: [], chainQuotes: [], chainCreates: [], chainResumes: [] };
    await stubWorld(page, captured);
    await boot(page);
    await expect(page.locator('#jobs')).toContainText(
      'a harbor at dawn');
    const card = page.locator('#jobs .card', { hasText: 'a harbor at dawn' });
    await card.getByRole('button', { name: 'Use in' }).click();
    await card.getByRole('button',
      { name: 'Add sound to a video' }).click();
    await expect(page.locator('#audio-model')).toHaveValue(
      'sonilo_sfx_video');
    await expect(page.locator('#reorg-workflow')).toHaveValue(
      'sound_for_video');
    await expect(page.locator('#audio-ref-list'))
      .toContainText('job-video-1.mp4');
  });

  test('7. the melody file on a finished split is reusable', async ({ page }) => {
    const captured = { wav: [], chainQuotes: [], chainCreates: [], chainResumes: [] };
    await stubWorld(page, captured);
    await boot(page);
    const card = page.locator('#jobs .card', { hasText: 'split this' });
    await expect(card.getByRole('link',
      { name: 'Download melody' })).toBeVisible();
    await card.getByRole('button', { name: 'Use in' }).click();
    await card.getByRole('button',
      { name: 'Make a song with its melody file' }).click();
    await expect(page.locator('#audio-model')).toHaveValue(
      'open_suno');
    await expect(page.locator('#audio-ref-list'))
      .toContainText('melody.mid');
  });

  test('8. the WAV utility rides the song card at its price', async ({ page }) => {
    const captured = { wav: [], chainQuotes: [], chainCreates: [], chainResumes: [] };
    await stubWorld(page, captured);
    await boot(page);
    const card = page.locator('#jobs .card',
      { hasText: 'a bright folk song' });
    await card.getByRole('button',
      { name: /Get the WAV file/ }).click();
    await expect.poll(() => captured.wav.length).toBe(1);
    expect(captured.wav[0]).toEqual({ job_id: 'job-song-1' });
  });

  test('9. a chain shows every price and runs only on confirm', async ({ page }) => {
    const captured = { wav: [], chainQuotes: [], chainCreates: [], chainResumes: [] };
    await stubWorld(page, captured);
    await boot(page);
    await toAudio(page);
    await pick(page, '#reorg-workflow', 'chain_split_extend');
    await expect(page.locator('#audio-model')).toHaveValue(
      'suno_stems');
    await attachRef(page, 'audio', MP3_FILE);
    await page.fill('#audio-gen-prompt', 'split this');
    await id(page, 'generate').tap();
    const sheet = page.locator('#reorg-sheet');
    await expect(sheet).toContainText('Split the stems');
    await expect(sheet).toContainText('Extend the first stem');
    await expect(sheet).toContainText('$13.75');
    expect(captured.chainCreates).toEqual([]);
    expect(captured.chainQuotes.length).toBe(1);
    expect(captured.chainQuotes[0].steps[0].audio_model)
      .toBe('suno_stems');
    expect(captured.chainQuotes[0].steps[0]
      .reference_audio_urls).toEqual(['data:attached']);
    await sheet.getByRole('button',
      { name: 'Confirm and run' }).tap();
    await expect.poll(() => captured.chainCreates.length)
      .toBe(1);
    expect(captured.chainCreates[0].quoted_total_cents)
      .toBe(1375);
    expect(captured.chainCreates[0].chain).toBe('split_extend');
  });

  test('10. a stopped chain shows its steps and resumes on a fresh confirm', async ({ page }) => {
    const captured = { wav: [], chainQuotes: [], chainCreates: [], chainResumes: [] };
    await stubWorld(page, captured);
    await boot(page);
    const card = page.locator('#jobs .card',
      { hasText: 'Total $13.75' });
    await expect(card).toContainText('Split the stems');
    await expect(card).toContainText('Total $13.75');
    await card.getByRole('button',
      { name: 'Resume this chain' }).click();
    const sheet = page.locator('#reorg-sheet');
    await expect(sheet).toContainText('Extend the first stem');
    await expect(sheet).toContainText('$7.50');
    expect(captured.chainResumes).toEqual([]);
    await sheet.getByRole('button',
      { name: 'Confirm and run' }).click();
    await expect.poll(() => captured.chainResumes.length)
      .toBe(1);
    expect(captured.chainResumes[0]).toEqual(
      { quoted_total_cents: 750 });
  });
});

test.describe('studio reorganization — desktop', () => {
  test.use({ viewport: { width: 1440, height: 900 } });

  test('11. the category picker holds together on desktop', async ({ page }) => {
    const captured = { wav: [], chainQuotes: [], chainCreates: [], chainResumes: [] };
    await stubWorld(page, captured);
    await boot(page);
    await toAudio(page);
    await id(page, 'choose-model').click();
    await expect(id(page, 'model-panel')).toBeVisible();
    const heads = await page.evaluate(() =>
      [...document.querySelectorAll(
        '[data-mf-picker="audio"] .mf-cat-head')]
        .map(el => el.textContent));
    expect(heads).toEqual(['Music', 'Voice', 'Sound effects',
      'Remix']);
    await page.locator(
      '[data-mf-picker="audio"] [data-mf-workflow="split_stems"]'
    ).click();
    await expect(page.locator('#reorg-workflow')).toHaveValue(
      'split_stems');
    await expect(page.locator('#audio-model')).toHaveValue(
      'suno_stems');
  });
});
