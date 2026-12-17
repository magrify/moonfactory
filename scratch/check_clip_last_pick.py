#!/usr/bin/env python3
"""Clip quote source and the studio explicit last pick.

The shared source cleaner, the agent quote core, and the
website quote are extracted by AST and run against fakes
that record every rate, fact, and probe call. The CLI runs
against a fake client. The exact sliced studio Clip block
runs in node against controllable quote, upload, bot, and
create answers. No network, Modal, provider, generation,
render, real upload, payment, or spend.

Run:  python3 scratch/check_clip_last_pick.py
"""
import ast
import asyncio
import importlib.util
import json
import shutil
import subprocess
import sys
import textwrap
import types
from pathlib import Path

ROOT = Path(__file__).parent.parent
SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)
failures = []
DURATION = ("duration_seconds is a plain quote on its own. "
            "Leave it out beside a link or an upload")


def check(cond, msg):
    if not cond:
        failures.append(msg)


def func_src(name):
    found = [n for n in ast.walk(TREE)
             if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
             and n.name == name]
    assert found, name
    return textwrap.dedent(ast.get_source_segment(SRC, found[0]))


def refused(call):
    try:
        out = call()
        if asyncio.iscoroutine(out):
            asyncio.run(out)
    except Exception as exc:  # noqa: BLE001
        return exc
    return None


class HTTPException(Exception):
    def __init__(self, status_code=None, detail=None):
        self.status_code, self.detail = status_code, detail


def dead(exc, status, detail):
    return (getattr(exc, "status_code", None) == status
            and getattr(exc, "detail", None) == detail)


# -- server, the extracted quotes against recording fakes -------------------
rates, facts, probes, validated, cleaned = [], [], [], [], []
U = {"id": "u1", "plan": "paid", "verified": True}


class Req:
    def __init__(self, body):
        self._body = body

    async def json(self):
        return dict(self._body)


def clean_options(body):
    cleaned.append(dict(body))
    if body.get("clip_count") == 99:
        raise HTTPException(422, "clip count must be between 1 and 10")
    return {"clip_count": 3, "length": "medium",
            "caption_style": "bold", "layout": "blur"}


def upload_fact(user, upload_id):
    facts.append(upload_id)
    return ({"filename": "talk.mp4"},
            {"upload_id": upload_id, "bytes": 11,
             "duration_seconds": 60.0, "filename": "talk.mp4",
             "created_at": 123})


ns = {
    "HTTPException": HTTPException, "Request": object,
    "Cookie": lambda default="": default,
    "web": types.SimpleNamespace(
        post=lambda _p: (lambda f: f), get=lambda _p: (lambda f: f)),
    "_refuse_unknown_fields": lambda body, allowed: (
        (_ for _ in ()).throw(HTTPException(422, "unknown field"))
        if set(body) - set(allowed) else None),
    "_CLIP_QUOTE_FIELDS": frozenset(
        ("url", "upload_id", "duration_seconds", "clip_count")),
    "_rate_limited": lambda *a: rates.append(a) or False,
    "_clean_clip_options": clean_options,
    "_clip_upload_fact": upload_fact,
    "_clip_quote_for": lambda u, d: {
        "duration_seconds": d, "method": "balance",
        "source_minutes": 1, "balance_charge_cents": 500,
        "balance_cents": 1000, "ceiling_ok": True},
    "enforce_prompt_gate": lambda *a: None,
    "is_paid": lambda u: True, "free_jobs_total": lambda u: 0,
    "meta": {}, "FREE_CLIPS_TOTAL": 5,
    "FREE_PLATFORM_TOTAL_CEILING": 9999,
    "require_user": lambda req, sess="": U,
    "pricing": types.SimpleNamespace(CLIP_MAX_SOURCE_SECONDS=10800),
    "clipping": types.SimpleNamespace(
        validate_fetch_url=lambda u: (
            validated.append(u) or "https://clean.test/v"),
        LINK_DEAD_MESSAGE="that link is dead"),
    "clip_probe": types.SimpleNamespace(remote=lambda u: (
        probes.append(u) or {"duration": 60, "title": "Link"})),
}
for name in ("_clip_quote_source", "quote_clip_core", "quote_clip"):
    exec(func_src(name), ns)  # noqa: S102
agent, website = ns["quote_clip_core"], ns["quote_clip"]


def site(body):
    return asyncio.run(website(Req(body), ""))


# A duration beside a source refuses in every shape it can
# arrive in, exact and empty looking ones included, before
# the rate, the upload fact, or a link probe.
for value in (60, 0, False, "60", [60], {"seconds": 60}):
    before = (len(rates), len(facts), len(probes))
    exc = refused(lambda v=value: agent(
        U, {"upload_id": " up1 ", "duration_seconds": v}, "127.0.0.1"))
    check(dead(exc, 422, DURATION)
          and (len(rates), len(facts), len(probes)) == before,
          f"an agent duration {value!r} rode or spent a check: {exc!r}")
    exc = refused(lambda v=value: site(
        {"url": "https://x.test/v", "duration_seconds": v}))
    check(dead(exc, 422, DURATION) and len(probes) == before[2],
          f"a website link duration {value!r} probed: {exc!r}")
    exc = refused(lambda v=value: site(
        {"upload_id": "up1", "duration_seconds": v}))
    check(dead(exc, 422, DURATION) and len(facts) == before[1],
          f"a website upload duration {value!r} read a fact: {exc!r}")
for call in (lambda: agent(U, {"upload_id": "up1", "url": "https://x.test/v",
                              "duration_seconds": 60}, "127.0.0.1"),
             lambda: site({"upload_id": " up1 ",
                           "url": " https://x.test/v "})):
    before = (len(rates), len(facts), len(probes))
    check(dead(refused(call), 422, "pick one video, a link or an upload")
          and (len(rates), len(facts), len(probes)) == before,
          "a link and an upload together moved")
exc = refused(lambda: agent(
    U, {"url": "https://x.test/v", "duration_seconds": 60}, "127.0.0.1"))
check(dead(exc, 422, DURATION) and not rates,
      "an agent link duration spent the rate first")

# The website picks still refuse first, before the source.
exc = refused(lambda: site({"url": "https://x.test/v",
                            "duration_seconds": 60, "clip_count": 99}))
check(getattr(exc, "detail", "").startswith("clip count")
      and not probes, "the website pick check moved behind the source")

# None and empty are no duration. Cleaned ids reach the fact,
# and the validator answer alone reaches the probe.
for value in (None, ""):
    q = agent(U, {"upload_id": " up1 ", "duration_seconds": value},
              "127.0.0.1")
    check(q["upload"]["upload_id"] == "up1" and facts[-1] == "up1",
          f"an agent {value!r} duration broke the upload quote")
    q = site({"upload_id": " up1 ", "duration_seconds": value})
    check(q["upload_id"] == "up1" and facts[-1] == "up1",
          f"a website {value!r} duration broke the upload quote")
    q = site({"url": " https://x.test/v ", "duration_seconds": value})
    check(q["title"] == "Link" and validated[-1] == "https://x.test/v"
          and probes[-1] == "https://clean.test/v",
          "the probe read anything but the validator answer")

# Agent links and missing uploads keep their plain refusal.
for body in ({"url": "https://x.test/v"}, {}, {"upload_id": "  "}):
    before = len(facts)
    check(dead(refused(lambda b=body: agent(U, b, "127.0.0.1")), 422,
               "upload your video first. Links stay on the website")
          and len(facts) == before, f"the agent refusal moved: {body}")

# A plain duration is the old website quote, whitespace
# sources included, and no source at all still refuses.
before = (len(facts), len(probes))
check(site({"duration_seconds": 30})["duration_seconds"] == 30
      and site({"upload_id": " ", "url": " ",
                "duration_seconds": 30})["duration_seconds"] == 30
      and (len(facts), len(probes)) == before,
      "the plain duration quote moved")
check(dead(refused(lambda: site({"duration_seconds": 0})), 422,
           "duration_seconds or a link is required"),
      "an empty plain quote rode")

# -- CLI, no file goes up for a duration -------------------------------------
spec = importlib.util.spec_from_file_location(
    "moonfactory_cli", ROOT / "cli" / "moonfactory.py")
cli = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cli)


class FakeClient:
    def __init__(self):
        self.calls = []

    def upload_clip(self, path, attempt_key=None):
        self.calls.append(("upload_clip", path))
        return {"upload_id": "up1"}

    def call(self, tool, args=None):
        self.calls.append((tool, args or {}))
        return {"spendable": True, "balance_cents": 0,
                "quote_token": "tok", "quote": {}}


for value in (60, 0, False, None, "", "60", [60]):
    fake = FakeClient()
    exc = refused(lambda f=fake, v=value: cli.run(
        cli.build_parser().parse_args([
            "clip", "quote", "--file", "talk.mp4", "--input",
            json.dumps({"duration_seconds": v})]), f))
    check(isinstance(exc, cli.CliError) and str(exc) == DURATION
          and not fake.calls,
          f"a CLI duration {value!r} uploaded or called: {fake.calls}")
fake = FakeClient()
cli.run(cli.build_parser().parse_args(
    ["clip", "quote", "--file", "talk.mp4"]), fake)
check(fake.calls[0] == ("upload_clip", "talk.mp4"),
      "a plain CLI Clip quote broke")

# -- frontend, the exact sliced Clip block -----------------------------------
start = SRC.index("let clipPick = null;")
clip_block = SRC[start:SRC.index("\n// ---- Clone ----", start)]
check("clipUploadId" not in SRC and "clipQuote" not in SRC,
      "the old Clip globals are back")

if shutil.which("node"):
    script = r"""
const els = new Map();
function $(id) {
  if (!els.has(id)) els.set(id, { id, style: {}, files: [], value: '',
    textContent: '', className: '', disabled: false, dataset: {},
    addEventListener(ev, fn) { this['on' + ev] = fn; } });
  return els.get(id);
}
let calls = [], jobsLoaded = 0, cleared = [], botN = 0;
let apiFn = null, uploadFn = null;
let botFn = () => ({ challenge_id: 'bot' + (++botN) });
let currentUser = { id: 'u1' };
function msg(id, text, cls) { $(id).textContent = text; $(id).className = cls || ''; }
function spinMsg(id, text) { $(id).textContent = text; }
function btnBusy() {} function btnLabel() {} function btnDone() {}
function loadJobs() { jobsLoaded++; } function openAuthPanel() {}
function errText(e) { return (e && e.message) || 'That did not go through.'; }
async function api(path, opts) {
  const body = JSON.parse(opts.body);
  calls.push(['api', path, body]);
  return apiFn(path, body);
}
async function mfPickedUpload(slot, file) {
  calls.push(['upload', slot, file]);
  return uploadFn(file);
}
async function botFields(id) { calls.push(['bot', id]); return botFn(); }
const MF_UPLOAD_SLOTS = { clip: { store: 'mf-clip-upload' } };
function mfClearUpload(store) { cleared.push(store); }
function mfDeadUpload(slot, e) {
  return slot === 'clip' && e && e.status === 404
    && e.message === 'unknown upload';
}
$('clip-url').value = ' https://x.test/restored ';
""" + clip_block + r"""
const fileA = { name: 'a.mp4' }, fileB = { name: 'b.mp4' };
const linkQ = (title, cents) => ({ method: 'balance', source_minutes: 2,
  balance_charge_cents: cents || 500, duration_seconds: 60, title });
const upQ = (id, cents) => ({ upload_id: id, method: 'balance',
  source_minutes: 3, balance_charge_cents: cents || 900,
  duration_seconds: 120 });
const seen = (kind, path) => calls.filter(c => c[0] === kind
  && (!path || c[1] === path));
const flush = async () => { for (let i = 0; i < 5; i++)
  await new Promise(r => setTimeout(r, 0)); };
function defer() { let resolve, reject;
  const p = new Promise((a, b) => { resolve = a; reject = b; });
  return { p, resolve, reject }; }
function boom(words, status) { const e = new Error(words);
  e.status = status || 422; return e; }
function reset() {
  clipPick = null; calls = []; jobsLoaded = 0; cleared = []; botN = 0;
  currentUser = { id: 'u1' };
  apiFn = () => { throw boom('unexpected api', 500); };
  uploadFn = () => { throw boom('unexpected upload', 500); };
  botFn = () => ({ challenge_id: 'bot' + (++botN) });
  for (const el of els.values()) { el.files = []; el.value = '';
    el.textContent = ''; el.disabled = false; }
  $('clip-count').value = '3'; $('clip-length').value = 'medium';
  $('clip-style').value = 'bold'; $('clip-layout').value = 'blur';
}
function typeLink(url) { $('clip-url').value = url; $('clip-url').oninput(); }
(async () => {
  const bad = [];
  const want = (c, m) => { if (!c) bad.push(m); };

  // A browser restored link is the pick, unquoted, and Make
  // reads that pick before it creates from it.
  want(clipPick && clipPick.kind === 'link'
       && clipPick.url === 'https://x.test/restored'
       && !clipPick.quote && !calls.length,
       'the restored link pick moved');
  $('clip-count').value = '3'; $('clip-length').value = 'medium';
  $('clip-style').value = 'bold'; $('clip-layout').value = 'blur';
  apiFn = path => path.endsWith('/quote') ? linkQ('Restored') : { id: 'j' };
  await $('make-clips').onclick();
  want(seen('api', '/api/clips/quote').length === 1
       && seen('api', '/api/clips')[0][2].url === 'https://x.test/restored'
       && jobsLoaded === 1, 'Make did not read the restored link');

  // Slow link against a file, success and failure alike. The
  // file picked last keeps the quote, the price, and the words.
  for (const fail of [false, true]) {
    reset();
    const slow = defer();
    apiFn = () => slow.p;
    uploadFn = () => upQ('up-file');
    typeLink('https://x.test/slow');
    const stale = clipPick;
    const reading = $('clip-url').onchange();
    $('clip-file').files = [fileA];
    await $('clip-file').onchange();
    if (fail) slow.reject(boom('that link is dead'));
    else slow.resolve(linkQ('Slow', 100));
    await reading;
    want(clipPick.kind === 'upload' && clipPick.uploadId === 'up-file'
         && !stale.quote && $('clip-charge').textContent.includes('$9.00')
         && $('clip-msg').textContent === 'File ready.',
         'a slow link ' + (fail ? 'failure' : 'answer') + ' stomped the file');
  }

  // Slow upload against a link. The input sits disabled in
  // flight, and the link picked last wins when it lands.
  reset();
  const slowUp = defer();
  uploadFn = () => slowUp.p;
  apiFn = () => linkQ('Fast', 500);
  $('clip-file').files = [fileA];
  const staleUp = $('clip-file').onchange();
  const stalePick = clipPick;
  want($('clip-file').disabled === true, 'the upload input stayed open');
  typeLink('https://x.test/fast');
  await $('clip-url').onchange();
  slowUp.resolve(upQ('up-slow', 100));
  await staleUp;
  want(clipPick.kind === 'link' && !stalePick.quote
       && $('clip-charge').textContent.includes('$5.00')
       && $('clip-msg').textContent === 'Found it. Fast'
       && $('clip-file').disabled === false,
       'a slow upload stomped the link');

  // Typing invalidates, the same trimmed link keeps its quote.
  reset();
  apiFn = () => linkQ('One');
  typeLink('https://x.test/one');
  await $('clip-url').onchange();
  const quoted = clipPick;
  typeLink('  https://x.test/one  ');
  want(clipPick === quoted && clipPick.quote,
       'the same trimmed link lost its quote');
  typeLink('https://x.test/two');
  want(clipPick !== quoted && !clipPick.quote
       && $('clip-charge').textContent === '',
       'a typed link kept the old quote or price');
  const slowTwo = defer();
  apiFn = () => slowTwo.p;
  const readingTwo = $('clip-url').onchange();
  typeLink('https://x.test/three');
  slowTwo.resolve(linkQ('Two', 100));
  await readingTwo;
  want(clipPick.url === 'https://x.test/three' && !clipPick.quote
       && $('clip-charge').textContent === '',
       'a pending link answer landed on the next link');

  // A failed last pick never falls back. Make retries that
  // pick alone, and a later success creates that pick alone.
  reset();
  uploadFn = () => upQ('up-a');
  $('clip-file').files = [fileA];
  await $('clip-file').onchange();
  apiFn = () => { throw boom('that link is dead'); };
  typeLink('https://x.test/dead');
  await $('clip-url').onchange();
  want($('clip-charge').textContent === '' && clipPick.error,
       'a failed link kept a price');
  await $('make-clips').onclick();
  want(seen('api', '/api/clips/quote').length === 2
       && seen('api', '/api/clips').length === 0
       && seen('upload').length === 1,
       'a failed link fell back to the file');
  apiFn = path => path.endsWith('/quote') ? linkQ('Back') : { id: 'j' };
  await $('make-clips').onclick();
  want(seen('api', '/api/clips')[0][2].url === 'https://x.test/dead'
       && !seen('api', '/api/clips')[0][2].upload_id,
       'the retried link did not create itself');
  reset();
  apiFn = path => path.endsWith('/quote') ? linkQ('Kept') : { id: 'j' };
  typeLink('https://x.test/kept');
  await $('clip-url').onchange();
  uploadFn = () => { throw boom('that file cannot be read'); };
  $('clip-file').files = [fileB];
  await $('clip-file').onchange();
  await $('make-clips').onclick();
  want(seen('upload').length === 2 && seen('api', '/api/clips').length === 0
       && seen('api', '/api/clips/quote').length === 1,
       'a failed file fell back to the link');

  // Clearing drops its own kind alone, and a cleared current
  // pick leaves Make nothing to fall back to.
  reset();
  uploadFn = () => upQ('up-a');
  $('clip-url').value = 'https://x.test/old';
  $('clip-file').files = [fileA];
  await $('clip-file').onchange();
  typeLink('');
  want(clipPick && clipPick.kind === 'upload'
       && $('clip-charge').textContent.includes('$9.00'),
       'clearing a link dropped the file');
  $('clip-file').files = [];
  await $('clip-file').onchange();
  want(!clipPick && $('clip-charge').textContent === '',
       'clearing the current file kept it');
  reset();
  apiFn = () => linkQ('Kept');
  $('clip-file').files = [fileA];
  typeLink('https://x.test/kept');
  await $('clip-url').onchange();
  $('clip-file').files = [];
  await $('clip-file').onchange();
  want(clipPick && clipPick.kind === 'link',
       'clearing a file dropped the link');
  $('clip-file').files = [fileA];
  typeLink('');
  await $('make-clips').onclick();
  want(!clipPick && seen('api', '/api/clips').length === 0
       && seen('upload').length === 0
       && $('clip-msg').textContent === 'Paste a link or upload a file first.',
       'a cleared link brought the file back');

  // Make in flight shares the one pending answer and sends
  // the options captured at the click.
  reset();
  const slowMake = defer();
  uploadFn = () => slowMake.p;
  apiFn = () => ({ id: 'j' });
  $('clip-file').files = [fileA];
  const picking = $('clip-file').onchange();
  const making = $('make-clips').onclick();
  $('clip-count').value = '9'; $('clip-length').value = 'long';
  slowMake.resolve(upQ('up-pending'));
  await picking; await making;
  want(seen('upload').length === 1
       && seen('api', '/api/clips')[0][2].upload_id === 'up-pending'
       && seen('api', '/api/clips')[0][2].clip_count === 3
       && seen('api', '/api/clips')[0][2].length === 'medium',
       'a pending Make uploaded twice or read the form again');
  reset();
  const slowQuote = defer();
  apiFn = path => path.endsWith('/quote') ? slowQuote.p : { id: 'j' };
  typeLink('https://x.test/pending');
  const readingP = $('clip-url').onchange();
  const makingP = $('make-clips').onclick();
  slowQuote.resolve(linkQ('Pending'));
  await readingP; await makingP;
  want(seen('api', '/api/clips/quote').length === 1
       && seen('api', '/api/clips').length === 1,
       'a pending link Make quoted twice');

  // Replaced during the resolve or the bot check, Make
  // starts nothing at all.
  reset();
  const slowR = defer();
  apiFn = path => path.endsWith('/quote') ? slowR.p : { id: 'j' };
  uploadFn = () => upQ('up-new');
  typeLink('https://x.test/slow');
  const makingR = $('make-clips').onclick();
  $('clip-file').files = [fileA];
  await $('clip-file').onchange();
  slowR.resolve(linkQ('Slow'));
  await makingR;
  want(seen('bot').length === 0 && seen('api', '/api/clips').length === 0,
       'a pick replaced in the resolve still created');
  reset();
  apiFn = path => path.endsWith('/quote') ? linkQ('One') : { id: 'j' };
  typeLink('https://x.test/one');
  await $('clip-url').onchange();
  const slowBot = defer();
  botFn = () => slowBot.p;
  const makingB = $('make-clips').onclick();
  await flush();
  typeLink('https://x.test/two');
  slowBot.resolve({ challenge_id: 'bot-slow' });
  await makingB;
  want(seen('api', '/api/clips').length === 0
       && clipPick.url === 'https://x.test/two' && !clipPick.quote,
       'a pick replaced in the bot check still created');

  // The dead upload mend, once, on the same pick, with a
  // fresh quote and a fresh bot check. A second death ends it.
  reset();
  let upN = 0;
  uploadFn = () => upQ(++upN === 1 ? 'up-dead' : 'up-fresh', 700);
  apiFn = (path, body) => {
    if (body.upload_id === 'up-dead') throw boom('unknown upload', 404);
    return { id: 'j' };
  };
  $('clip-file').files = [fileA];
  await $('clip-file').onchange();
  const mended = clipPick;
  await $('make-clips').onclick();
  want(clipPick === mended && clipPick.uploadId === 'up-fresh'
       && seen('upload').length === 2 && seen('bot').length === 2
       && seen('api', '/api/clips').length === 2
       && seen('api', '/api/clips')[1][2].upload_id === 'up-fresh'
       && seen('api', '/api/clips')[0][2].challenge_id
          !== seen('api', '/api/clips')[1][2].challenge_id
       && cleared.join() === 'mf-clip-upload' && jobsLoaded === 1,
       'the dead upload mend moved');
  reset();
  upN = 0;
  uploadFn = () => upQ('up' + (++upN));
  apiFn = () => { throw boom('unknown upload', 404); };
  $('clip-file').files = [fileA];
  await $('clip-file').onchange();
  await $('make-clips').onclick();
  want(seen('api', '/api/clips').length === 2 && seen('upload').length === 2
       && $('clip-msg').textContent === 'unknown upload',
       'the dead upload mend looped');

  // Replaced during the mend, no second job, and the stale
  // fresh quote never lands on the new pick.
  reset();
  const slowMend = defer();
  upN = 0;
  uploadFn = () => (++upN === 1 ? upQ('up-dead') : slowMend.p);
  apiFn = (path, body) => {
    if (body.upload_id === 'up-dead') throw boom('unknown upload', 404);
    return { id: 'j' };
  };
  $('clip-file').files = [fileA];
  await $('clip-file').onchange();
  const makingM = $('make-clips').onclick();
  await flush();
  want(seen('upload').length === 2, 'the mend never started');
  typeLink('https://x.test/after');
  slowMend.resolve(upQ('up-fresh', 100));
  await makingM;
  want(seen('api', '/api/clips').length === 1
       && clipPick.kind === 'link' && !clipPick.quote
       && $('clip-charge').textContent === '' && jobsLoaded === 0,
       'a pick replaced in the mend still created');

  // A job that landed loads the jobs even when the pick moved
  // on. Its success words never stomp the new pick.
  reset();
  const slowCreate = defer();
  apiFn = path => path.endsWith('/quote') ? linkQ('One') : slowCreate.p;
  typeLink('https://x.test/one');
  await $('clip-url').onchange();
  const makingC = $('make-clips').onclick();
  await flush();
  want(seen('api', '/api/clips').length === 1, 'the create never started');
  typeLink('https://x.test/two');
  slowCreate.resolve({ id: 'j' });
  await makingC;
  want(jobsLoaded === 1 && clipPick.url === 'https://x.test/two'
       && !$('clip-msg').textContent.includes('Clipping started'),
       'a landed job stomped the new pick or hid the jobs');

  if (bad.length) { console.log('BAD ' + JSON.stringify(bad)); process.exit(1); }
  console.log('node clip last pick ok');
})();
"""
    out = subprocess.run(["node", "-e", script],
                         capture_output=True, text=True)
    check(out.returncode == 0,
          f"node Clip block: {out.stdout} {out.stderr}")

if failures:
    print("FAIL check_clip_last_pick")
    for failure in failures:
        print(" -", failure)
    sys.exit(1)
print("PASS check_clip_last_pick")
