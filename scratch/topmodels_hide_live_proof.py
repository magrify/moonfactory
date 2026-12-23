"""Live proof for the Top Models hide (Jack, 2026-12-22:
"hide top models sections for now"; TOP_MODELS_VISIBLE
= False in platform/app.py).

Fetches the production home page and its split-shell
assets with curl (the only egress this VM has), renders
them in headless Chromium through the same request
interception the composer proofs use, and checks the
served surface: the Top Models section keeps its
heading, every arena element is gone, and no footer
link points at it. Saves two shots into
~/workspace/moonfactory-topmodels-hide-proof/:
the heading-only section and a footer close-up.

Run:  mf-venv python scratch/topmodels_hide_live_proof.py
"""
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
PROOF_DIR = (pathlib.Path.home() / "workspace"
             / "moonfactory-topmodels-hide-proof")
TEST_SITE_KEY = "1x00000000000000000000AA"

TS_STUB_JS = r"""
window.turnstile = (function () {
  var seq = 0; var widgets = {};
  return {
    render: function (sel, opts) {
      var el = document.querySelector(sel);
      if (!el) throw new Error('no container ' + sel);
      var id = 'wid-' + (++seq);
      var token = 'standin-token-' + id + '-' + Date.now();
      el.innerHTML = '';
      var input = document.createElement('input');
      input.type = 'hidden';
      input.name = 'cf-turnstile-response';
      input.value = token;
      el.appendChild(input);
      widgets[id] = token;
      if (opts && typeof opts.callback === 'function') opts.callback(token);
      return id;
    },
    getResponse: function (id) { return widgets[id] || ''; },
    reset: function (id) {},
    remove: function (id) { delete widgets[id]; }
  };
})();
"""

DRIVER = r"""
import { createRequire } from 'module';
import { readFileSync, readdirSync, existsSync } from 'fs';
import { join } from 'path';
const require = createRequire(join(process.argv[3], '/'));
const { chromium } = require('playwright-core');
const DIR = process.argv[2];
const SHOTS = process.argv[4];
const CINEMATIC = process.argv[5];
const shell = readFileSync(join(DIR, 'shell.html'), 'utf8');
const config = readFileSync(join(DIR, 'config.json'), 'utf8');
const assets = {};
for (const f of readdirSync(DIR)) {
  if (f.endsWith('.js') || f.endsWith('.css')) {
    assets[f] = readFileSync(join(DIR, f));
  }
}
const TS_STUB = readFileSync(process.argv[6], 'utf8');
const fail = m => { console.log('TOPMODELS HIDE LIVE PROOF FAIL ' + m); process.exit(1); };
const ok = m => console.log('ok - ' + m);
const MIME = { '.webp': 'image/webp', '.woff': 'font/woff', '.mjs': 'text/javascript', '.svg': 'image/svg+xml', '.png': 'image/png' };
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
await page.route('**/*', async route => {
  const url = new URL(route.request().url());
  const p = url.pathname;
  if (url.hostname === 'challenges.cloudflare.com') {
    if (p === '/turnstile/v0/api.js') return route.fulfill({ contentType: 'text/javascript', body: TS_STUB });
    return route.fulfill({ status: 404, body: '' });
  }
  if (p === '/' || p === '') return route.fulfill({ contentType: 'text/html', body: shell });
  if (p.startsWith('/cinematic/')) {
    const name = p.split('/').pop();
    if (assets[name]) return route.fulfill({ contentType: name.endsWith('.css') ? 'text/css' : 'text/javascript', body: assets[name] });
    const disk = join(CINEMATIC, name);
    if (!p.includes('/logos/') && existsSync(disk)) {
      const ext = name.slice(name.lastIndexOf('.'));
      return route.fulfill({ contentType: MIME[ext] || 'application/octet-stream', body: readFileSync(disk) });
    }
    return route.fulfill({ status: 404, body: '' });
  }
  if (p === '/api/config') return route.fulfill({ contentType: 'application/json', body: config });
  if (p === '/api/me') return route.fulfill({ status: 401, contentType: 'application/json', body: '{"detail":"no"}' });
  if (p === '/api/jobs') return route.fulfill({ contentType: 'application/json', body: JSON.stringify({ jobs: [], total_videos: 0, total_images: 0 }) });
  if (p.startsWith('/api/')) return route.fulfill({ contentType: 'application/json', body: '{}' });
  return route.fulfill({ status: 404, body: '' });
});
await page.goto('https://moonfactory.app/', { waitUntil: 'domcontentloaded', timeout: 120000 });
await page.waitForSelector('#star-chart', { timeout: 60000 });
await page.waitForTimeout(5000);
const state = await page.evaluate(() => {
  const ids = ['starchart-top5', 'starchart-body', 'starchart-cats',
    'starchart-grid', 'starchart-bars', 'starchart-times', 'starchart-h2h'];
  return {
    heading: (document.getElementById('starchart-title') || {}).textContent || '',
    kicker: (document.getElementById('starchart-kicker') || {}).textContent || '',
    arenaPresent: ids.filter(id => document.getElementById(id)),
    tabs: document.querySelectorAll('.starchart-tab').length,
    links: document.querySelectorAll('a[href="/#star-chart"]').length,
  };
});
if (!state.heading) fail('the Top Models heading is missing');
ok('heading stands: ' + state.kicker + ' / ' + state.heading);
if (state.arenaPresent.length) fail('arena elements still served: ' + state.arenaPresent.join(','));
ok('no arena elements in the rendered page');
if (state.tabs) fail('board tabs still served');
ok('no board tabs');
if (state.links) fail('a Top Models footer link is still served');
ok('no /#star-chart link anywhere on the page');
await page.evaluate(() => document.getElementById('star-chart').scrollIntoView({ block: 'center' }));
await page.waitForTimeout(1200);
await page.screenshot({ path: join(SHOTS, 'topmodels-heading-only.png') });
ok('section shot saved');
await page.evaluate(() => {
  const col = [...document.querySelectorAll('.foot-col')]
    .find(n => n.getAttribute('aria-label') === 'Resources');
  if (col) col.scrollIntoView({ block: 'center' });
});
await page.waitForTimeout(1200);
await page.screenshot({ path: join(SHOTS, 'footer-no-top-models.png') });
ok('footer shot saved');
await browser.close();
console.log('TOPMODELS HIDE LIVE PROOF PASS');
"""


def fetch_live(work: pathlib.Path):
    def get(url):
        run = subprocess.run(["curl", "-sS", "-L", url],
                             capture_output=True, timeout=120)
        if run.returncode != 0:
            raise RuntimeError("curl failed for " + url)
        return run.stdout
    html = get("https://moonfactory.app/").decode("utf-8", "replace")
    (work / "shell.html").write_text(html)
    cfg = json.loads(get("https://moonfactory.app/api/config"))
    cfg["turnstile_site_key"] = TEST_SITE_KEY
    (work / "config.json").write_text(json.dumps(cfg))
    names = sorted(set(re.findall(
        r"/cinematic/([A-Za-z0-9._-]+\.(?:js|css))", html)))
    for name in names:
        body = get("https://moonfactory.app/cinematic/" + name)
        (work / name).write_bytes(body)
    print("live assets fetched:", names)


def main():
    node = shutil.which("node")
    if not node:
        print("FAIL node is not available")
        return 1
    PROOF_DIR.mkdir(parents=True, exist_ok=True)
    work = pathlib.Path(tempfile.mkdtemp(prefix="mf-topmodels-hide-"))
    fetch_live(work)
    (work / "ts-stub.js").write_text(TS_STUB_JS)
    driver = work / "topmodels_hide_driver.mjs"
    driver.write_text(DRIVER)
    run = subprocess.run(
        [node, str(driver), str(work), str(ROOT / "webtests"),
         str(PROOF_DIR), str(ROOT / "platform" / "cinematic"),
         str(work / "ts-stub.js")],
        capture_output=True, text=True, timeout=600)
    out = run.stdout + run.stderr
    print(out.strip()[-3000:])
    if "TOPMODELS HIDE LIVE PROOF PASS" not in out:
        print("FAIL")
        return 1
    print("PASS topmodels_hide_live_proof ->", PROOF_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
