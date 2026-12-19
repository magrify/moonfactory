"""Local checks for the homepage library split and the library
page (Jack, 2026-11-24).

Rule: the studio homepage loads only the three most recent
videos and the three most recent images (Jack, 2026-11-24;
five each until he cut it to three the same day). The rest
are not in its payload at all. Each section's View All is a
plain link to the library page (/library), never an in-place
expand, and it shows only when the section has more than
three. The
library page reads the same /api/jobs endpoint without the
recent flag and renders the full list with the studio's own
card and delete code, shared by construction.

No Modal calls, no network: list_jobs is execed against
fixture dicts, and the served split / View All builders run
in node.

Run:  modal-venv python scratch/check_library_recent.py
"""
import ast
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))

import app  # noqa: E402

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)
    return cond


SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)


def func_src(name):
    for node in ast.walk(TREE):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and node.name == name:
            return ast.get_source_segment(SRC, node) or ""
    return ""


# -- list_jobs: the recent cut happens in the payload ---------------------

def make_jobs(user_id, videos, images):
    jobs = {}
    t = 1000
    for i in range(videos):
        t += 10
        jobs[f"v{i}"] = {"id": f"v{i}", "user_id": user_id,
                         "kind": "generation", "status": "done",
                         "created_at": t}
    for i in range(images):
        t += 10
        jobs[f"im{i}"] = {"id": f"im{i}", "user_id": user_id,
                          "kind": "image", "status": "done",
                          "created_at": t}
    return jobs


class Req:
    def __init__(self, params):
        self.query_params = params


INDEX_FUNCS = [
    "_job_index_entry", "_index_job", "_unindex_job",
    "_job_index_ensure", "_user_job_index", "_dict_get_many",
    "_indexed_records",
    "_indexed_active_records", "_prune_active",
]


def run_list_jobs(jobs, params):
    ns = {
        "jobs": jobs,
        "user_jobs": {},
        "meta": {},
        "JOB_INDEX_ALL_KEY": app.JOB_INDEX_ALL_KEY,
        "JOB_INDEX_GLOBAL_CAP": app.JOB_INDEX_GLOBAL_CAP,
        "JOB_INDEX_FLAG": app.JOB_INDEX_FLAG,
        "_list_lock": app._list_lock,
        "_note_claimable": lambda job: None,
        "require_user": lambda request, mf_session: {"id": "u1"},
        "mirror_status": lambda j: j,
        "public_job": lambda j, queue_position=None: {
            "id": j["id"], "kind": j.get("kind"),
            "created_at": j["created_at"]},
        "gallery_visible": lambda j, owner=None: True,
        "Cookie": lambda default="": default,
        "Request": object,
    }
    for name in INDEX_FUNCS:
        exec(func_src(name), ns)
    exec(func_src("list_jobs_core"), ns)
    exec(func_src("list_jobs"), ns)
    return ns["list_jobs"](Req(params), "")


big = make_jobs("u1", videos=8, images=7)
big["other"] = {"id": "other", "user_id": "u2", "kind": "image",
                 "status": "done", "created_at": 99999}
big["child"] = {"id": "child", "user_id": "u1", "kind": "generation",
                 "status": "done", "created_at": 99998,
                 "short_parent": "v0"}

recent = run_list_jobs(big, {"recent": "1"})
rv = [j for j in recent["jobs"] if j["kind"] != "image"]
ri = [j for j in recent["jobs"] if j["kind"] == "image"]
check(len(recent["jobs"]) == 6,
      "recent payload does not carry exactly 3 + 3")
check(len(rv) == 3 and len(ri) == 3,
      "recent payload is not split 3 videos / 3 images")
check(recent.get("total_videos") == 8
      and recent.get("total_images") == 7,
      "recent payload totals are not the full per kind counts")
check([j["id"] for j in rv] == ["v7", "v6", "v5"],
      "recent videos are not the three most recent, newest first")
check([j["id"] for j in ri] == ["im6", "im5", "im4"],
      "recent images are not the three most recent, newest first")
check(all(j["id"] not in ("other", "child") for j in recent["jobs"]),
      "recent payload leaks another user's job or a child job")

full = run_list_jobs(big, {})
check(len(full["jobs"]) == 15,
      "the full list no longer returns every owned job")
check("recent" not in full and full.get("total_videos") == 8
      and full.get("total_images") == 7,
      "the full list does not carry its section totals")
check(full["jobs"][0]["created_at"] >= full["jobs"][-1]["created_at"],
      "the full list is not most recent first")

small = run_list_jobs(make_jobs("u1", videos=3, images=2),
                      {"recent": "1"})
check(len(small["jobs"]) == 5
      and small["total_videos"] == 3 and small["total_images"] == 2,
      "a small library's recent payload or totals are wrong "
      "(totals must equal shown, so no View All renders)")

lj = func_src("list_jobs")
ljc = func_src("list_jobs_core")
check('request.query_params.get("recent") == "1"' in lj
      and "if recent:\n            keep = 3" in ljc
      and "video_ids[:keep] + image_ids[:keep]" in ljc,
      "list_jobs does not cut the recent payload per kind")

# -- the served homepage builders, run in node ----------------------------

HTML = app.APP_HTML


def js_block(start, end):
    a = HTML.index(start)
    b = HTML.index(end, a)
    return HTML[a:b]


split_src = js_block("function splitJobs(jobs) {",
                     "function viewAllHtml")
viewall_src = js_block("function viewAllHtml(total, shown) {",
                       "function renderJobCards")
harness = split_src + viewall_src + """
const jobs = [];
for (let i = 0; i < 8; i++) jobs.push({kind: 'generation'});
for (let i = 0; i < 7; i++) jobs.push({kind: 'image'});
const parts = splitJobs(jobs);
if (parts.videos.length !== 8 || parts.images.length !== 7) {
  console.error('split wrong', parts.videos.length, parts.images.length);
  process.exit(1);
}
const link = viewAllHtml(8, 3);
if (!link.includes('href="/library"') || !link.includes('View All')) {
  console.error('view all is not a library link', link);
  process.exit(1);
}
if (/onclick|data-viewall|expand/i.test(link)) {
  console.error('view all expands in place', link);
  process.exit(1);
}
if (viewAllHtml(3, 3) !== '' || viewAllHtml(2, 3) !== '') {
  console.error('view all shows at or under three');
  process.exit(1);
}
if (!viewAllHtml(4, 3).includes('href="/library"')) {
  console.error('view all missing at four');
  process.exit(1);
}
console.log('homepage builders ok');
"""
with tempfile.NamedTemporaryFile("w", suffix=".js",
                                 delete=False) as fh:
    fh.write(harness)
    harness_path = fh.name
try:
    out = subprocess.run(["node", harness_path], capture_output=True,
                         text=True, timeout=60)
    check(out.returncode == 0,
          f"the served homepage builders disagree: "
          f"{out.stderr.strip()}")
except Exception as exc:  # noqa: BLE001
    check(False, f"the served homepage builders run in node: {exc}")

# -- homepage wiring pins ---------------------------------------------------

load_jobs = js_block("async function loadJobs() {",
                     "function splitJobs")
check("api('/api/jobs?recent=1')" in load_jobs,
      "the homepage does not read the recent payload")
check("api('/api/jobs')" not in load_jobs,
      "the homepage still loads the whole library")
for marker in ('id="image-jobs"', 'id="videos-more"',
               'id="images-more"', "Your images"):
    check(marker in HTML, f"the studio page is missing {marker}")

# -- the library page --------------------------------------------------------

check('@web.get("/library"' in SRC
      and "_shell_page(request, LIBRARY_HTML, LIBRARY_ETAG)"
      in func_src("library_page"),
      "the /library route does not serve the library page")

LIB = app.LIBRARY_HTML
lib_load = LIB[LIB.index("// Library pages past"):]
lib_load = lib_load[:lib_load.index("async function jobBoxClick")]
check("api('/api/jobs')" in lib_load and "recent" not in lib_load,
      "the library page does not read the full list")
for marker in ('id="jobs"', 'id="image-jobs"', "Your videos",
               "Your images", "function jobCardEl",
               "async function jobBoxClick", "function costLine",
               "function saveControlHtml"):
    check(marker in LIB, f"the library page is missing {marker}")


def page_block(html, start, end):
    a = html.index(start)
    b = html.index(end, a)
    return html[a:b].rstrip()


check(page_block(HTML, "function jobCardEl(j) {",
                 "function renderClipResults")
      == page_block(LIB, "function jobCardEl(j) {",
                    "// Library pages past"),
      "the library page's card builder differs from the studio's")
check(page_block(HTML, "async function jobBoxClick(e) {",
                 "$('jobs').addEventListener('click', jobBoxClick);")
      == page_block(LIB, "async function jobBoxClick(e) {",
                    "$('jobs').addEventListener('click', jobBoxClick);"),
      "the library page's delete and drama handler differs "
      "from the studio's")
check("const noun = b.dataset.delkind" in LIB
      and "removed from your studio" in LIB,
      "the library page lost the gallery aware delete wording")

# -- retry on error cards (Jack, 2026-11-24) ------------------------------

card_src = page_block(HTML, "function jobCardEl(j) {",
                      "function renderClipResults")
check("data-retry" in card_src and ">Retry</button>" in card_src,
      "error cards do not carry a Retry button")
check("j.status === 'error'" in card_src.split("data-retry")[0][-200:],
      "the Retry button is not tied to the error status")
click_src = page_block(HTML, "async function jobBoxClick(e) {",
                       "$('jobs').addEventListener('click', jobBoxClick);")
check("data-retry" in click_src and "/retry'" in click_src,
      "the shared card click handler does not post retries")
check("data-retry" in LIB and "/retry'" in LIB,
      "the library page lost the Retry wiring")

retry_src = func_src("retry_job")
check('"/api/jobs/{job_id}/retry"' in SRC,
      "the retry route is not registered")
for marker in ('status") != "error"',
               "create_short", "create_image", "create_clip",
               "create_template", "regenerate", "clip_parent",
               "has_source_image"):
    check(marker in retry_src,
          f"the retry endpoint is missing its {marker} path")

# The drama branch and the edit-image refusal, exercised: a
# drama retry resets the failed shots and reopens the
# episode; an edit-lane image whose source was not kept
# refuses plainly and creates nothing.
import asyncio  # noqa: E402


class HTTPExc(Exception):
    def __init__(self, status_code, detail):
        self.status_code = status_code
        self.detail = detail


class FakeReq:
    def __init__(self, payload=None):
        self._payload = payload or {}

    async def json(self):
        return self._payload


def run_retry(jobs_fixture, dramas_fixture, job_id, lanes=None):
    ns = {
        "jobs": jobs_fixture,
        "dramas": dramas_fixture,
        "require_user": lambda request, mf_session: {
            "id": "u1", "verified": True},
        "_rate_limited": lambda bucket, ident, limit: False,
        "client_ip": lambda request: "127.0.0.1",
        "enforce_prompt_gate": lambda user, lane, ip, *texts: None,
        "bot_check_ok": lambda body, ip, user=None: True,
        "DRAMA_SHOT_LIFETIME_ATTEMPTS": 6,
        "public_job": lambda j, queue_position=None: dict(j),
        "HTTPException": HTTPExc,
        "Cookie": lambda default="": default,
        "Request": object,
        "json": __import__("json"),
        "base64": __import__("base64"),
        "pricing": type("P", (), {
            "IMAGE_LANES": lanes or {},
            "is_dynamic_image_size": staticmethod(
                app.pricing.is_dynamic_image_size)})(),
        "pysecrets": __import__("secrets"),
        "meta": {},
        "FILES_DIR": Path("/nonexistent"),
        "DEFAULT_SPEECH_VOICE": "default",
        "CLONE_VOICE_ID": "clone",
        "_restore_house_generation": lambda job: False,
        "_restore_free_shelf_image_generation": lambda job: False,
        "_drama_terminal_failure": lambda job, rec: False,
        "_drama_close_terminal": lambda job, rec, user: job,
        "users": {},
    }
    exec(func_src("_drama_resume_checks"), ns)
    exec(func_src("_drama_requeue_failed_shots"), ns)
    exec(func_src("retry_job"), ns)
    return asyncio.run(ns["retry_job"](job_id, FakeReq(), ""))


drama_jobs = {"d1": {"id": "d1", "user_id": "u1", "kind": "drama",
                     "status": "error", "error": "boom",
                     "drama_id": "rec1", "drama_state": "paused"}}
drama_recs = {"rec1": {"id": "rec1", "status": "paused", "shots": [
    {"status": "failed", "attempts": 2, "child_job_id": "c1"},
    {"status": "done", "attempts": 1, "child_job_id": "c2"}]}}
out = run_retry(drama_jobs, drama_recs, "d1")
check(out["status"] == "running" and out["error"] is None
      and out["drama_state"] == "making",
      "a drama retry does not reopen the episode")
check(drama_recs["rec1"]["shots"][0]["status"] == "ready"
      and drama_recs["rec1"]["shots"][0]["attempts"] == 0
      and drama_recs["rec1"]["shots"][1]["status"] == "done",
      "a drama retry does not reset only the failed shots")

edit_jobs = {"im1": {"id": "im1", "user_id": "u1", "kind": "image",
                     "status": "error", "image_model": "editlane",
                     "image_size": "1:1", "has_source_image": True,
                     "prompt": "make it blue"}}
try:
    run_retry(edit_jobs, {}, "im1",
              lanes={"editlane": {"edit": True}})
    check(False, "an edit image retry without its source ran")
except HTTPExc as exc:
    check(exc.status_code == 422 and "not kept" in exc.detail,
          "an edit image retry without its source does not "
          "refuse plainly")

done_jobs = {"v1": {"id": "v1", "user_id": "u1", "kind": "generation",
                    "status": "done"}}
try:
    run_retry(done_jobs, {}, "v1")
    check(False, "a retry of a finished job ran")
except HTTPExc as exc:
    check(exc.status_code == 409,
          "a retry of a finished job is not refused")

# -- perf pass pins (Jack, 2026-11-24) -------------------------------------

check("GZipMiddleware" in SRC and "minimum_size=1000" in SRC,
      "gzip compression is not wired on the web app")
check("def ensure_gallery_thumb" in SRC
      and "GALLERY_THUMB_WIDTH = 480" in SRC,
      "the gallery thumbnail derivative is missing")
check('"thumb_url"' in func_src("public_gallery_item")
      and '"/gallery/{job_id}/thumb"' in SRC,
      "gallery items do not carry the thumb route")
check("item.thumb_url || item.file_url" in SRC
      and "item.thumb_url || item.poster_url" in SRC,
      "the gallery grid does not load thumbs first")
check("GALLERY_CACHE_SECONDS = 30" in SRC
      and "_gallery_cache_clear(job_id)" in func_src(
          "admin_gallery_remove")
      and "_gallery_cache_clear(job_id)" in func_src("delete_job"),
      "the gallery feed cache or its invalidation is missing")
# Perf pass 2 (Jack, 2026-11-24): no visitor waits on a feed
# rebuild — a stale feed is served while a background refresh
# rebuilds it, an admin restore kicks that refresh, and a job
# that finishes inserts itself into the warm feed from the
# finishing paths.
check("_gallery_kick()" in func_src("gallery_list")
      and "def _gallery_build" in SRC
      and "def _gallery_refresh" in SRC,
      "the gallery feed does not serve stale while revalidating")
check("_gallery_kick()" in func_src("admin_gallery_restore"),
      "an admin restore does not kick a feed refresh")
for finisher in ("ensure_processed", "ensure_image_file",
                 "_settle_provider_image", "_drama_finish_episode",
                 "hf_job_file", "comfy_job_file",
                 "_submit_cloudflare_image",
                 "_submit_ovhcloud_image"):
    check("_gallery_feed_finished(job)" in func_src(finisher),
          f"{finisher} does not insert a finished job into "
          f"the gallery feed")
check('"/api/jobs/" + j.id + "/thumb"' in SRC.replace(
      "'/api/jobs/' + j.id + '/thumb'", '"/api/jobs/" + j.id + "/thumb"')
      or "/api/jobs/' + j.id + '/thumb" in card_src,
      "studio image cards do not load the thumb derivative")

# -- thumbnails only in listings (Jack, 2026-11-24) -----------------------
# A card carries no video element and fetches no media: the
# player is built by the click handler, with playsinline and
# the poster, pointed at the file route (the faststart web
# copy). Exercised in node: the real card builder's output is
# asserted, and the real click handler is driven with a fake
# DOM to prove the click produces a playing video element.

check("<video" not in card_src,
      "job cards still render a video element")
check('data-play="' in card_src and 'data-open="' in card_src,
      "job cards do not carry the click to play/open boxes")
check("data-play" in click_src and "createElement('video')" in click_src
      and "v.play()" in click_src.replace("v.play().catch", "v.play()")
      or "v.play" in click_src,
      "the click handler does not build and play the player")

thumb_harness = (
    "const $ = id => ({ addEventListener() {} });\n"
    "const document = { createElement(tag) {\n"
    "  const el = { tag, children: [], attrs: {}, style: {},\n"
    "    className: '', innerHTML: '', dataset: {},\n"
    "    setAttribute(k, v) { this.attrs[k] = v; },\n"
    "    replaceWith(other) { this.replacedBy = other; },\n"
    "    play() { this.played = true; return Promise.resolve(); } };\n"
    "  return el; } };\n"
    "function costLine(j) { return ''; }\n"
    "function saveControlHtml(id, kind) { return ''; }\n"
    "function workBarHtml(j) { return ''; }\n"
    "function elapsedHtml(j) { return ''; }\n"
    + page_block(HTML, "function jobCardEl(j) {",
                 "function renderClipResults")
    + page_block(HTML, "async function jobBoxClick(e) {",
                 "$('jobs').addEventListener('click', jobBoxClick);")
    + """
const vjob = { id: 'vidx', status: 'done', kind: 'generation',
  model: 'Wan 2.2', model_id: 'wan2.2', lane: 'draft',
  prompt: 'a barn', segments_total: 1, segments_done: 1 };
const card = jobCardEl(vjob);
if (card.innerHTML.includes('<video')) {
  console.error('video card renders a player'); process.exit(1);
}
if (card.innerHTML.includes('/file')) {
  console.error('video card references the media file'); process.exit(1);
}
if (!card.innerHTML.includes('data-play="vidx"')
    || !card.innerHTML.includes('/api/jobs/vidx/thumb')) {
  console.error('video card lacks the play box or thumb'); process.exit(1);
}
const ijob = { id: 'imx', status: 'done', kind: 'image',
  model: 'House image', prompt: 'a barn', segments_total: 1,
  segments_done: 1 };
const icard = jobCardEl(ijob);
if (!icard.innerHTML.includes('data-open="imx"')
    || !icard.innerHTML.includes('/api/jobs/imx/thumb')
    || icard.innerHTML.includes('/api/jobs/imx/file')) {
  console.error('image card does not defer the full picture');
  process.exit(1);
}
let made = null;
document.createElement = tag => {
  const el = { tag, attrs: {}, style: {}, dataset: {},
    setAttribute(k, v) { this.attrs[k] = v; },
    play() { this.played = true; return Promise.resolve(); } };
  if (tag === 'video') made = el;
  return el;
};
const ph = { dataset: { play: 'vidx' }, replacedBy: null,
  replaceWith(other) { this.replacedBy = other; } };
const ev = { target: { closest(sel) {
  return sel === '[data-play]' ? ph : null; } } };
jobBoxClick(ev).then(() => {
  if (!made || ph.replacedBy !== made) {
    console.error('click did not swap in a video element'); process.exit(1);
  }
  if (made.src !== '/api/jobs/vidx/file'
      || made.poster !== '/api/jobs/vidx/poster'
      || made.attrs.playsinline !== '' || !made.controls
      || !made.played) {
    console.error('click player shape wrong', JSON.stringify(made));
    process.exit(1);
  }
  console.log('thumbnails-only click ok');
}).catch(err => { console.error('click failed', err); process.exit(1); });
""")
with tempfile.NamedTemporaryFile("w", suffix=".js",
                                 delete=False) as fh:
    fh.write(thumb_harness)
    thumb_path = fh.name
try:
    out = subprocess.run(["node", thumb_path], capture_output=True,
                         text=True, timeout=60)
    check(out.returncode == 0,
          f"the thumbnails-only click proof disagrees: "
          f"{out.stderr.strip()}")
except Exception as exc:  # noqa: BLE001
    check(False, f"the thumbnails-only click proof runs: {exc}")

# -- the whole library script boots (2026-12-16) -------------------------
# The library boot called renderCryptoBilling, a studio billing
# function the sliced library script does not carry. The
# ReferenceError landed after /api/config and before /api/me,
# jobs, and characters, so every library section stayed on
# Loading... Run the real served script in node against a stub
# DOM and fixture answers, and require every boot read.

lib_script = LIB.rsplit("<script>\n", 1)[1].rsplit("</script>", 1)[0]
boot_harness = """
function makeEl() {
  return { style: {}, dataset: {}, children: [], files: [],
    value: '', textContent: '', innerHTML: '', disabled: false,
    hidden: false,
    classList: { add() {}, remove() {}, toggle() {},
      contains: () => false },
    appendChild(c) { this.children.push(c); return c; },
    append(...c) { this.children.push(...c); },
    replaceChildren(...c) { this.children = c; },
    addEventListener() {}, removeEventListener() {},
    setAttribute() {}, getAttribute: () => null,
    querySelector: () => makeEl(), querySelectorAll: () => [],
    closest: () => null, focus() {}, click() {}, remove() {} };
}
const __els = {};
global.document = {
  getElementById: id => __els[id] || (__els[id] = makeEl()),
  createElement: () => makeEl(), querySelector: () => makeEl(),
  querySelectorAll: () => [], addEventListener() {},
  body: makeEl(), documentElement: makeEl(), cookie: '' };
global.window = global;
global.addEventListener = () => {};
global.location = { search: '', href: '', pathname: '/library' };
global.navigator = { userAgent: 'node' };
global.sessionStorage = { getItem: () => null, setItem() {},
  removeItem() {} };
global.localStorage = global.sessionStorage;
global.__calls = [];
global.fetch = async path => {
  __calls.push(path);
  let body = {};
  if (path === '/api/config') body = { pow_required: false };
  else if (path === '/api/me') body = { is_owner: true };
  else if (path === '/api/jobs') body = { jobs: [] };
  else if (path === '/api/characters')
    body = { characters: [], paid_customer: true, voices: [] };
  return { ok: true, status: 200, json: async () => body };
};
global.confirm = () => false;
global.alert = () => {};
let __bootError = null;
process.on('unhandledRejection', e => { __bootError = e; });
""" + lib_script + """
setTimeout(() => {
  // Superseded 2026-12-19 by the studio reorganization:
  // the library reads the config a second time so its job
  // cards can build their Use In menus from the same
  // capability registry the studio serves. The boot still
  // has to complete clean and render every section, which
  // is what the rest of this harness keeps pinning.
  const want = ['/api/config', '/api/config', '/api/me',
    '/api/jobs', '/api/characters'];
  if (__bootError) {
    console.error('library boot failed', __bootError); process.exit(1);
  }
  if (JSON.stringify(__calls) !== JSON.stringify(want)) {
    console.error('library boot reads', __calls); process.exit(1);
  }
  if (!__els.jobs.innerHTML.includes('No videos yet')
      || !__els['image-jobs'].innerHTML.includes('No images yet')
      || !__els['character-cards'].innerHTML
        .includes('No characters yet')) {
    console.error('library sections stayed loading');
    process.exit(1);
  }
  console.log('library boot ok');
}, 500);
"""
check("renderCryptoBilling" not in LIB
      and "function renderCryptoBilling" in HTML,
      "the library carries a studio billing call, or the studio "
      "lost its billing renderer")
with tempfile.NamedTemporaryFile("w", suffix=".js",
                                 delete=False) as fh:
    fh.write(boot_harness)
    boot_path = fh.name
try:
    out = subprocess.run(["node", boot_path], capture_output=True,
                         text=True, timeout=60)
    check(out.returncode == 0,
          f"the library boot proof disagrees: "
          f"{out.stderr.strip() or out.stdout.strip()}")
except Exception as exc:  # noqa: BLE001
    check(False, f"the library boot proof runs: {exc}")


# -- library pages past fifty (2026-12-16) -------------------------------

many = make_jobs("u1", videos=120, images=55)
many["other"] = {"id": "other", "user_id": "u2", "kind": "generation",
                 "status": "done", "created_at": 99999}
many["child"] = {"id": "child", "user_id": "u1", "kind": "generation",
                 "status": "done", "created_at": 99998,
                 "short_parent": "v0"}
first = run_list_jobs(many, {})
check(len([j for j in first["jobs"] if j["kind"] != "image"]) == 50
      and len([j for j in first["jobs"] if j["kind"] == "image"]) == 50
      and first["total_videos"] == 120
      and first["total_images"] == 55,
      "the first library page or its totals are wrong")
pages = []
for off in (0, 50, 100):
    page = run_list_jobs(many, {"section": "videos",
                                "offset": str(off)})
    check(page.get("section") == "videos"
          and page.get("offset") == off
          and all(j["kind"] != "image" for j in page["jobs"]),
          f"video page at {off} carries the wrong section")
    pages += [j["id"] for j in page["jobs"]]
check(pages == [f"v{i}" for i in range(119, -1, -1)],
      "video pages do not reach every video once, newest first")
tail = run_list_jobs(many, {"section": "images", "offset": "50"})
check([j["id"] for j in tail["jobs"]]
      == [f"im{i}" for i in range(4, -1, -1)]
      and tail["total_images"] == 55,
      "the last image page is wrong")
check(run_list_jobs(many, {"section": "videos",
                           "offset": "999"})["jobs"] == []
      and len(run_list_jobs(many, {"section": "videos",
                                   "offset": "junk"})["jobs"]) == 50
      and len(run_list_jobs(many, {"section": "videos",
                                   "offset": "-5"})["jobs"]) == 50,
      "a past the end or bad offset does not answer safely")
check(len(run_list_jobs(many, {"recent": "1", "section": "videos",
                               "offset": "50"})["jobs"]) == 6,
      "recent mode pages instead of keeping three and three")
check(all(j["id"] not in ("other", "child") for j in
          run_list_jobs(many, {"section": "videos",
                               "offset": "100"})["jobs"]),
      "a later page leaks another user or a child job")
check('section=request.query_params.get("section")'
      in func_src("v1_list_jobs"),
      "the customer API list cannot page the same library")

# The served library pager itself, in node: first page, both
# later video pages with a duplicate overlap, a poll that
# keeps open pages, and a clean reload that drops them.
pager_src = LIB[LIB.index("// Library pages past"):]
pager_src = pager_src[:pager_src.index("async function jobBoxClick")]
pager_harness = """
const boxes = {};
function box(id) { return boxes[id] || (boxes[id] =
  { children: [], innerHTML: '', jobs: [],
    appendChild(c) { this.children.push(c); } }); }
const $ = id => box(id);
const document = { createElement: () => ({}) };
function splitJobs(jobs) { return {
  videos: jobs.filter(j => j.kind !== 'image'),
  images: jobs.filter(j => j.kind === 'image') }; }
function renderJobCards(b, jobs) { b.jobs = jobs; b.children = []; }
function announceJobStates() {}
const mk = (p, a, b, kind) => Array.from({length: b - a},
  (_, i) => ({ id: p + (a + i), kind, status: 'done' }));
const calls = [];
async function api(path) {
  calls.push(path);
  if (path === '/api/jobs') return {
    jobs: mk('v', 0, 50, 'generation').concat(mk('i', 0, 50, 'image')),
    total_videos: 119, total_images: 50 };
  if (path.endsWith('offset=50')) return {
    jobs: mk('v', 49, 99, 'generation'),
    total_videos: 119, total_images: 50 };
  if (path.endsWith('offset=100')) return {
    jobs: mk('v', 99, 119, 'generation'),
    total_videos: 119, total_images: 50 };
  throw new Error('bad path ' + path);
}
""" + pager_src + """
(async () => {
  await loadJobs();
  if (box('jobs').jobs.length !== 50
      || box('jobs').children.length !== 1
      || box('jobs').children[0].textContent !== 'Show more videos'
      || box('image-jobs').children.length !== 0) {
    console.error('first page buttons wrong'); process.exit(1); }
  await box('jobs').children[0].onclick();
  if (box('jobs').jobs.length !== 99) {
    console.error('overlap not deduped', box('jobs').jobs.length);
    process.exit(1); }
  await box('jobs').children[0].onclick();
  if (box('jobs').jobs.length !== 119
      || box('jobs').children.length !== 0
      || new Set(box('jobs').jobs.map(j => j.id)).size !== 119) {
    console.error('last page wrong'); process.exit(1); }
  await loadJobs(true);
  if (box('jobs').jobs.length !== 119) {
    console.error('a poll wiped open pages'); process.exit(1); }
  await loadJobs();
  if (box('jobs').jobs.length !== 50) {
    console.error('a clean reload kept old pages'); process.exit(1); }
  if (JSON.stringify(calls.slice(1, 3)) !== JSON.stringify([
      '/api/jobs?section=videos&offset=50',
      '/api/jobs?section=videos&offset=100'])) {
    console.error('page calls', calls); process.exit(1); }
  console.log('library pager ok');
})().catch(e => { console.error(e); process.exit(1); });
"""
with tempfile.NamedTemporaryFile("w", suffix=".js",
                                 delete=False) as fh:
    fh.write(pager_harness)
    pager_path = fh.name
try:
    out = subprocess.run(["node", pager_path], capture_output=True,
                         text=True, timeout=60)
    check(out.returncode == 0,
          "the library pager proof disagrees: "
          f"{out.stderr.strip() or out.stdout.strip()}")
except Exception as exc:  # noqa: BLE001
    check(False, f"the library pager proof runs: {exc}")

if failures:
    print("FAIL")
    for f in failures:
        print(" -", f)
    sys.exit(1)
print("PASS check_library_recent")
