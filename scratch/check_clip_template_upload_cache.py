#!/usr/bin/env python3
"""Clip and template upload identity and lost answer claims.

The server facts, claim, cores, quote, check route, create
claim, and sweep are extracted by AST and run against fakes
and a temp tree. The exact sliced studio api, upload helper,
fireCreate, Clip, and template blocks run in node against a
fake fetch, storage, and bot check. The CLI runs against a
fake opener. No network, Modal, provider, generation,
render, real upload, payment, or spend.

Order note, pinned below. The account check and the verified
gate run before a claim is read. The upload pace limit runs
inside the store alone, so reading a landed copy back never
spends the pace a fresh copy would. An answered pace refusal
releases its claim like every answered refusal.

Run:  python3 scratch/check_clip_template_upload_cache.py
"""
import ast
import asyncio
import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import textwrap
import threading
import types
from pathlib import Path

ROOT = Path(__file__).parent.parent
SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)
failures = []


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


def run(coro):
    return asyncio.run(coro)


class HTTPException(Exception):
    def __init__(self, status_code=None, detail=None):
        self.status_code, self.detail = status_code, detail


class JSONResponse:
    def __init__(self, content, status_code=200):
        self.content = content
        self.status_code = status_code
        self.body = json.dumps(content).encode()


def dead(exc, status, detail):
    return (getattr(exc, "status_code", None) == status
            and getattr(exc, "detail", None) == detail)


# -- server, the extracted cores against fakes ------------------------------
tmp = Path(tempfile.mkdtemp())
jobs, meta, locks, counts = {}, {}, {}, {}
clock = [4_000_000.0]
probes, cleaned, minted = [], [], [0]
probe_seconds, quote_cents = [60.0], [500]


class UploadFile:
    def __init__(self, filename="SECRET-talk.mp4", data=b"x" * 10,
                 content_type="video/mp4", size=None):
        self.filename, self.data = filename, data
        self.content_type = content_type
        self.size = len(data) if size is None else size
        self.sent = False

    async def read(self, _n=-1):
        if self.sent:
            return b""
        self.sent = True
        return self.data


class Req:
    def __init__(self, user, body):
        self.user, self._body = user, body

    async def json(self):
        return dict(self._body)


def rate(bucket, ident, limit, window=60):
    counts[(bucket, ident)] = counts.get((bucket, ident), 0) + 1
    return counts[(bucket, ident)] > limit


def probe(path):
    probes.append(str(path))
    return {"duration": probe_seconds[0]}


class Volume:
    fail = False

    def commit(self):
        if self.fail:
            raise RuntimeError("volume died")


volume = Volume()
ns = {
    "jobs": jobs, "meta": meta, "json": json, "hashlib": hashlib,
    "Path": Path, "HTTPException": HTTPException,
    "JSONResponse": JSONResponse, "UploadFile": UploadFile,
    "Request": object, "Cookie": lambda default="": default,
    "web": types.SimpleNamespace(
        post=lambda _p: (lambda f: f), get=lambda _p: (lambda f: f)),
    "_list_lock": lambda k: locks.setdefault(k, threading.RLock()),
    "_user_lock": lambda k: locks.setdefault(k, threading.RLock()),
    "_now": lambda: clock[0], "_rate_limited": rate,
    "is_paid": lambda u: True, "data_volume": volume,
    "pysecrets": types.SimpleNamespace(token_hex=lambda n: (
        minted.__setitem__(0, minted[0] + 1)
        or f"up{minted[0]:014d}")),
    "pricing": types.SimpleNamespace(
        CLIP_MAX_UPLOAD_BYTES=2 * 1024 ** 3,
        CLIP_MAX_SOURCE_SECONDS=10800),
    "clipping": types.SimpleNamespace(
        probe=probe, validate_fetch_url=lambda u: u,
        LINK_DEAD_MESSAGE="that link is dead"),
    "clip_probe": types.SimpleNamespace(
        remote=lambda u: {"duration": 30, "title": "Link"}),
    "_clip_quote_for": lambda u, d: {
        "duration_seconds": d, "method": "balance",
        "source_minutes": 1,
        "balance_charge_cents": quote_cents[0]},
    "public_job": lambda j: {"id": j["id"], "status": j["status"]},
    "require_user": lambda req, sess="": req.user,
    "_clean_clip_options": lambda body: cleaned.append(dict(body)) or {},
    "_CLIP_QUOTE_FIELDS": frozenset(
        ("url", "upload_id", "duration_seconds", "clip_count")),
    "_refuse_unknown_fields": lambda body, allowed: (
        (_ for _ in ()).throw(HTTPException(
            422, "unknown field")) if set(body) - set(allowed) else None),
    "UPLOAD_RECORD_PREFIXES": ("templateupload:", "clipupload:",
                               "ecupload:"),
    "UPLOAD_CAP_FREE_BYTES": 1024 ** 3,
    "UPLOAD_CAP_PAID_BYTES": 4 * 1024 ** 3,
    "UPLOAD_QUOTA_DETAIL": "your saved uploads are full",
    "TEMPLATE_MAX_UPLOAD_BYTES": 200 * 1024 * 1024,
    "TEMPLATE_MAX_SOURCE_SECONDS": 60,
}
for name in ("_upload_bytes_retained", "_upload_quota_allows",
             "_clip_upload_fact", "_template_upload_fact",
             "_idempotent_upload", "_clip_upload_core",
             "_clip_quote_source",
             "_template_upload_core", "_idempotent_create",
             "quote_clip", "check_template_upload",
             "sweep_expired_meta"):
    src = func_src(name)
    # The one temp seam. The live roots stay pinned below.
    src = src.replace('Path("/data/clip-sources")',
                      f'Path({str(tmp / "clip")!r})')
    src = src.replace('Path("/data/template-sources")',
                      f'Path({str(tmp / "tpl")!r})')
    exec(src, ns)  # noqa: S102
check('Path("/data/clip-sources")' in SRC
      and 'Path("/data/template-sources")' in SRC,
      "the live upload roots moved")
clip_up, tpl_up = ns["_clip_upload_core"], ns["_template_upload_core"]
retained = ns["_upload_bytes_retained"]
U = {"id": "u1", "verified": True}
V = {"id": "u2", "verified": True}


def claim_key(user, scope, key):
    return ("uploadidem:" + user["id"] + ":" + hashlib.sha256(
        (scope + "\0" + key).encode()).hexdigest())


def records(prefix):
    return [k for k in meta if k.startswith(prefix)]


# A keyed Clip upload whose answer was lost. The retry sends
# its bytes again and still gets the one landed copy, freshly
# priced, with no second probe, file, record, quota, or pace.
first = run(clip_up(U, UploadFile(), "clip-attempt-1"))
up1 = first["upload_id"]
claim = meta[claim_key(U, "clip", "clip-attempt-1")]
check(set(claim) == {"fingerprint", "status", "upload_id",
                     "started_at", "expires"}
      and claim["status"] == "done" and claim["upload_id"] == up1
      and claim["expires"] == claim["started_at"] + 7 * 86400,
      f"the claim shape moved: {claim}")
raw = json.dumps(claim)
check("clip-attempt-1" not in raw and "SECRET" not in raw
      and str(tmp) not in raw, "the claim kept a key, name, or path")
quote_cents[0] = 450
again = run(clip_up(U, UploadFile(), "clip-attempt-1"))
check(again["upload_id"] == up1
      and again["balance_charge_cents"] == 450
      and len(probes) == 1 and records("clipupload:") == [f"clipupload:{up1}"]
      and len(list((tmp / "clip").iterdir())) == 1
      and retained("u1") == 10
      and counts[("clipupload", "u1")] == 1,
      "a lost Clip answer stored or priced a second copy")
for other in (UploadFile(size=11), UploadFile(filename="other.mp4"),
              UploadFile(content_type="video/quicktime")):
    exc = refused(lambda o=other: clip_up(U, o, "clip-attempt-1"))
    check(dead(exc, 409, "that attempt was already used for "
               "different work. Try again."),
          f"one key took different work: {exc!r}")
check(dead(refused(lambda: clip_up(U, UploadFile(), "short")),
           422, "bad idempotency key"), "a short key rode")
check(dead(refused(lambda: clip_up(U, UploadFile(), "x" * 129)),
           422, "bad idempotency key"), "a long key rode")

# Unkeyed is the exact old path, a fresh copy every time.
a = run(clip_up(U, UploadFile()))["upload_id"]
b = run(clip_up(U, UploadFile()))["upload_id"]
check(a != b and len(records("uploadidem:")) == 1,
      "an unkeyed upload gained a claim or a dedup")

# Verified first, no claim and no pace spent on a refusal
# that never reached the claim.
exc = refused(lambda: clip_up({"id": "u9", "verified": False},
                              UploadFile(), "clip-attempt-9"))
check(dead(exc, 403, "verify your email before creating")
      and claim_key({"id": "u9"}, "clip", "clip-attempt-9") not in meta
      and ("clipupload", "u9") not in counts,
      "the verified gate moved behind the claim")

# An answered refusal releases, pace included, so the same
# key can go again once the reason is gone.
counts[("clipupload", "u1")] = 6
exc = refused(lambda: clip_up(U, UploadFile(), "clip-attempt-2"))
check(dead(exc, 429, "too many uploads, slow down")
      and claim_key(U, "clip", "clip-attempt-2") not in meta,
      "an answered pace refusal kept its claim")
counts[("clipupload", "u1")] = 0
probe_seconds[0] = 99999
exc = refused(lambda: clip_up(U, UploadFile(), "clip-attempt-2"))
check(getattr(exc, "status_code", None) == 422
      and claim_key(U, "clip", "clip-attempt-2") not in meta,
      "an answered length refusal kept its claim")
probe_seconds[0] = 60
check(run(clip_up(U, UploadFile(), "clip-attempt-2"))["upload_id"],
      "a released key never went again")

# An unknown crash keeps the claim running. Recent is a 409,
# stale past twenty minutes takes over under a fresh id.
volume.fail = True
exc = refused(lambda: clip_up(U, UploadFile(), "clip-attempt-3"))
volume.fail = False
crashed = meta[claim_key(U, "clip", "clip-attempt-3")]
check(isinstance(exc, RuntimeError) and crashed["status"] == "running",
      "an unknown crash released its claim")
exc = refused(lambda: clip_up(U, UploadFile(), "clip-attempt-3"))
check(dead(exc, 409, "that upload may still be running. "
           "Try again in a moment."), "a recent running claim stored again")
clock[0] += 20 * 60
exc = refused(lambda: clip_up(U, UploadFile(), "clip-attempt-3"))
check(getattr(exc, "status_code", None) == 409,
      "twenty minutes exactly was taken over")
clock[0] += 1
took = run(clip_up(U, UploadFile(), "clip-attempt-3"))
check(took["upload_id"] != crashed["upload_id"]
      and meta[claim_key(U, "clip", "clip-attempt-3")]["status"] == "done"
      and meta[claim_key(U, "clip", "clip-attempt-3")]["upload_id"]
      == took["upload_id"], "the stale takeover moved")

# Running with the record already landed settles as done.
key4 = claim_key(U, "clip", "clip-attempt-3")
meta[key4] = {**meta[key4], "status": "running"}
before = len(probes)
check(run(clip_up(U, UploadFile(), "clip-attempt-3"))["upload_id"]
      == took["upload_id"] and meta[key4]["status"] == "done"
      and len(probes) == before,
      "a landed running claim stored a second copy")

# Done but reaped answers the death plainly, no replay and no
# quiet second copy under the same key.
meta[f"clipupload:{took['upload_id']}"] = {
    "user_id": "u1", "path": None, "reaped": True,
    "created_at": clock[0]}
exc = refused(lambda: clip_up(U, UploadFile(), "clip-attempt-3"))
check(dead(exc, 404, "unknown upload") and len(probes) == before,
      "a reaped done claim replayed or stored again")

# The quote checks a remembered upload live and prices it
# fresh. The fields wave pick check still runs first.
cleaned.clear()
quote_cents[0] = 400
q = run(ns["quote_clip"](Req(U, {"upload_id": up1, "clip_count": 3})))
check(q["upload_id"] == up1 and q["balance_charge_cents"] == 400
      and cleaned and cleaned[0]["clip_count"] == 3,
      "the remembered Clip quote moved")
exc = refused(lambda: ns["quote_clip"](
    Req(U, {"upload_id": up1, "url": "https://x.test/v"})))
check(dead(exc, 422, "pick one video, a link or an upload"),
      "a quote took a link and an upload together")
for label, user, uid in (("wrong owner", V, up1),
                         ("missing", U, "never"),
                         ("reaped", U, took["upload_id"])):
    exc = refused(lambda u=user, i=uid: ns["quote_clip"](
        Req(u, {"upload_id": i})))
    check(dead(exc, 404, "unknown upload"), f"{label} quote: {exc!r}")
check(run(ns["quote_clip"](Req(U, {"duration_seconds": 30})))
      ["duration_seconds"] == 30, "the old duration quote moved")
check(func_src("quote_clip").index("_clean_clip_options(body)")
      < func_src("quote_clip").index("_clip_upload_fact("),
      "the fields wave pick check moved behind the upload")

# A lost create answer on the same upload is one job and one
# hold, the whole point of remembering the id.
holds = []


def make_clip():
    ns["_clip_upload_fact"](U, up1)
    holds.append(1)
    jobs["j1"] = {"id": "j1", "user_id": "u1", "status": "queued"}
    return JSONResponse({"id": "j1"}, status_code=202)


body = {"upload_id": up1, "clip_count": 3,
        "idempotency_key": "clip-create-1"}
ns["_idempotent_create"](U, "clip", dict(body), make_clip)
replay = ns["_idempotent_create"](U, "clip", dict(body), make_clip)
check(holds == [1] and list(jobs) == ["j1"]
      and replay.content["job_id"] == "j1",
      "a lost Clip create answer charged twice")

# -- templates ---------------------------------------------------------------
probe_seconds[0] = 12.5
clip_t = run(tpl_up(U, UploadFile("clip.mp4", b"y" * 8), "tpl-attempt-1"))
before = len(probes)
again = run(tpl_up(U, UploadFile("clip.mp4", b"y" * 8), "tpl-attempt-1"))
check(again == clip_t and again["duration_seconds"] == 12.5
      and len(probes) == before
      and len(records("templateupload:")) == 1,
      "a lost template answer stored a second copy")
photo = run(tpl_up(U, UploadFile("face.png", b"p" * 5, "image/png"),
                   "tpl-attempt-2"))
check(run(tpl_up(U, UploadFile("face.png", b"p" * 5, "image/png"),
                 "tpl-attempt-2")) == photo
      and photo["kind"] == "image" and len(probes) == before,
      "a photo replay probed or drifted")
exc = refused(lambda: tpl_up(U, UploadFile("clip.mp4", b"y" * 9),
                             "tpl-attempt-1"))
check(getattr(exc, "status_code", None) == 409,
      "one template key took different work")
# The same user key in the other scope is another claim.
check(claim_key(U, "clip", "tpl-attempt-1")
      != claim_key(U, "template", "tpl-attempt-1"),
      "the scopes share a claim")

check_tpl = ns["check_template_upload"]
out = run(check_tpl(Req(U, {"template": "captions",
                            "upload_id": clip_t["upload_id"]})))
check(out == {"upload_id": clip_t["upload_id"], "kind": "video",
              "duration_seconds": 12.5},
      f"the captions check leaked or drifted: {out}")
out = run(check_tpl(Req(U, {"template": "laptopreveal",
                            "upload_id": photo["upload_id"]})))
check(out["kind"] == "image" and "path" not in out,
      "the photo check moved")
bad = [
    ("kind", U, {"template": "captions",
                 "upload_id": photo["upload_id"]}),
    ("photo slot clip", U, {"template": "presenter",
                            "upload_id": clip_t["upload_id"]}),
    ("wrong owner", V, {"template": "captions",
                        "upload_id": clip_t["upload_id"]}),
    ("missing", U, {"template": "captions", "upload_id": "never"}),
]
for label, user, item in bad:
    exc = refused(lambda u=user, i=item: check_tpl(Req(u, i)))
    check(dead(exc, 422, "that upload could not be found"),
          f"{label} check: {exc!r}")
rec = dict(meta[f"templateupload:{clip_t['upload_id']}"])
for label, changed in (("reaped", {"user_id": "u1", "path": None,
                                   "reaped": True,
                                   "created_at": clock[0]}),
                       ("long", {**rec, "duration": 61}),
                       ("zero", {**rec, "duration": 0}),
                       ("gone", {**rec, "path": str(tmp / "gone.mp4")})):
    meta[f"templateupload:{clip_t['upload_id']}"] = changed
    exc = refused(lambda: check_tpl(Req(U, {
        "template": "captions", "upload_id": clip_t["upload_id"]})))
    check(dead(exc, 422, "that upload could not be found"),
          f"{label} template check: {exc!r}")
meta[f"templateupload:{clip_t['upload_id']}"] = rec
exc = refused(lambda: check_tpl(Req(U, {
    "template": "title", "upload_id": clip_t["upload_id"]})))
check(dead(exc, 422, "that template takes no upload"),
      "a text template checked an upload")
exc = refused(lambda: check_tpl(Req(U, {
    "template": "captions", "upload_id": clip_t["upload_id"],
    "path": "/data/x"})))
check(getattr(exc, "status_code", None) == 422,
      "the check took an unknown field")
counts[("templateuploadcheck", "u1")] = 30
exc = refused(lambda: check_tpl(Req(U, {
    "template": "captions", "upload_id": clip_t["upload_id"]})))
check(dead(exc, 429, "too many checks, slow down"),
      "the check pace limit moved")
counts[("templateuploadcheck", "u1")] = 0
# Done but reaped, template shape.
meta[f"templateupload:{clip_t['upload_id']}"] = {
    "user_id": "u1", "path": None, "reaped": True,
    "created_at": clock[0]}
exc = refused(lambda: tpl_up(U, UploadFile("clip.mp4", b"y" * 8),
                             "tpl-attempt-1"))
check(dead(exc, 422, "that upload could not be found"),
      "a reaped template claim replayed")

# The sweep takes expired upload claims with the rest.
meta["uploadidem:u1:old"] = {"expires": clock[0] - 1}
meta["uploadidem:u1:live"] = {"expires": clock[0] + 100}
ns["sweep_expired_meta"]()
check("uploadidem:u1:old" not in meta
      and "uploadidem:u1:live" in meta, "the sweep missed upload claims")

# -- wiring pins -------------------------------------------------------------
for name in ("upload_clip_source", "v1_upload_clip_source",
             "upload_template_source", "v1_upload_template_source",
             "upload_editclone_source", "v1_upload_character_photo"):
    check('request.headers.get("idempotency-key")' in func_src(name),
          f"{name} lost the attempt header")
check(SRC.count('request.headers.get("idempotency-key")') == 6,
      "the attempt header reached a seventh route")
check("await file.read" not in func_src("_idempotent_upload")
      and func_src("_idempotent_upload").index("with _list_lock")
      < func_src("_idempotent_upload").index("await run("),
      "the claim lock reached the file read")
check("uploadidem" not in (ROOT / "platform" / "mcp_server.py").read_text(),
      "MCP gained an upload claim it has no tool for")
check("mf-clone-upload" in SRC and "ecAddCloneFile" in SRC
      and "_idempotent_upload(" in func_src("upload_editclone_source")
      and "_idempotent_upload(" in func_src("_character_upload_core"),
      "Clone or character left the shared upload claim")
fire = SRC[SRC.index("async function fireCreate(d) {"):]
fire = fire[:fire.index("\n// After any sign in")]
for frag in ("delete d.body.lane;", "d.body.speech_voice = '';",
             "d.body.caption_style = '';",
             "delete d.body.draft_model;",
             "mfTemplateUploadSlot(d.body.template)"):
    check(frag in fire, f"fireCreate lost {frag}")

# -- frontend, the exact sliced blocks --------------------------------------
start = SRC.index("async function api(path, opts) {")
api_block = SRC[start:SRC.index("\n// Screen reader announcements", start)]
start = SRC.index("const MF_UPLOAD_SLOTS = {")
helper_block = SRC[start:SRC.index("\n// ---- Clip tab ----", start)]
start = SRC.index("let clipPick = null;")
clip_block = SRC[start:SRC.index("\n// ---- Clone ----", start)]
start = SRC.index("let tplUploadId = null;")
tpl_block = SRC[start:SRC.index("\nfunction buildTitleCard()", start)]
for frag in ("mf-clip-upload", "mf-template-captions-upload",
             "mf-template-presenter-upload",
             "mf-template-showcase3d-upload",
             "mf-template-laptopreveal-upload",
             "'Idempotency-Key'", "7 * 86400 * 1000",
             "/api/templates/upload/check"):
    check(frag in helper_block, f"the upload helper lost {frag}")

if shutil.which("node"):
    script = r"""
let crypto = globalThis.crypto;
const realCrypto = crypto;
const store = new Map();
let storageDown = false;
const localStorage = {
  getItem: k => { if (storageDown) throw new Error('down');
    return store.has(k) ? store.get(k) : null; },
  setItem: (k, v) => { if (storageDown) throw new Error('down');
    store.set(k, String(v)); },
  removeItem: k => { if (storageDown) throw new Error('down');
    store.delete(k); } };
class FormData { append(k, v) { this[k] = v; } }
const els = new Map();
function $(id) {
  if (!els.has(id)) els.set(id, { id, style: {}, files: [], value: '',
    textContent: '', className: '', disabled: false, dataset: {},
    addEventListener(ev, fn) { this['on' + ev] = fn; } });
  return els.get(id);
}
let msgs = [], calls = [], routes = {}, botCount = 0;
let currentUser = { id: 'u1' };
function msg(id, text, cls) { msgs.push([id, text, cls]); }
function spinMsg(id, text) { msgs.push([id, text, 'spin']); }
function btnBusy() {} function btnLabel() {} function btnDone() {}
function loadJobs() {} function openAuthPanel() {}
function paidCreatePick() { return false; }
function showPayOrFree() {}
async function ensureAdultConfirmed() { return true; }
function modelIsUncensored() { return false; }
function isHouseModel() { return false; }
function pendingOkText() { return 'Started.'; }
function restoredFileArrived() {}
async function botFields(id) {
  return { challenge_id: id + '-' + (++botCount) };
}
async function fetch(path, opts) {
  const call = { path, opts: opts || {},
    headers: (opts && opts.headers) || {},
    body: opts && typeof opts.body === 'string'
      ? JSON.parse(opts.body) : null,
    file: opts && opts.body && opts.body.file };
  calls.push(call);
  const n = calls.filter(c => c.path === path).length;
  const a = routes[path] ? routes[path](call, n)
    : { status: 200, body: {} };
  if (a === 'offline') throw new Error('Failed to fetch');
  return { ok: a.status >= 200 && a.status < 300, status: a.status,
           json: async () => a.body || {} };
}
const seen = path => calls.filter(c => c.path === path);
const quote = id => ({ upload_id: id, method: 'balance',
  source_minutes: 2, balance_charge_cents: 500, duration_seconds: 60 });
""" + api_block + "\n" + helper_block + "\n" + fire + "\n" \
        + clip_block + "\n" + tpl_block + r"""
const clipId = () => clipPick && clipPick.uploadId;
const fileA = { name: 'SECRET-NAME-talk.mp4', size: 12345,
                lastModified: 1700000000000, type: 'video/mp4' };
const fileB = { name: 'other.mp4', size: 999,
                lastModified: 1700000001000, type: 'video/mp4' };
const photo = { name: 'face.png', size: 555,
                lastModified: 1700000002000, type: 'image/png' };
function reset() {
  store.clear(); calls = []; routes = {}; msgs = []; botCount = 0;
  storageDown = false; crypto = realCrypto;
  currentUser = { id: 'u1' };
  clipPick = null; tplUploadId = null; presenterUploadId = null;
  showcaseUploadId = null; laptopUploadId = null;
  tplClipFile = null; presenterPhotoFile = null;
  showcasePhotoFile = null; laptopPhotoFile = null;
  for (const el of els.values()) { el.files = []; el.value = ''; }
  $('clip-count').value = '3'; $('clip-length').value = 'medium';
  $('clip-style').value = 'bold'; $('clip-layout').value = 'blur';
}
async function fails(fn) {
  try { await fn(); return null; } catch (e) { return e; }
}
async function seed(slot, file, entry) {
  store.set(MF_UPLOAD_SLOTS[slot].store, JSON.stringify({
    digest: await mfUploadDigest(MF_UPLOAD_SLOTS[slot].scope, file),
    expires: Date.now() + 86400000, ...entry }));
}
(async () => {
  const bad = [];
  const want = (c, m) => { if (!c) bad.push(m); };

  // Fresh Clip upload, a lost create answer, a reload. The
  // same picked file checks the same id live, no second copy,
  // and the create sends the same attempt key. The entry
  // stays after success, and an intentional repeat is new.
  reset();
  routes['/api/clips/upload'] = () => ({ status: 200, body: quote('up1') });
  routes['/api/clips'] = (c, n) => n === 1 ? 'offline'
    : { status: 202, body: { id: 'j1' } };
  const t0 = Date.now();
  $('clip-file').files = [fileA];
  await $('clip-file').onchange();
  const raw = store.get('mf-clip-upload') || '';
  const entry = JSON.parse(raw || '{}');
  want(Object.keys(entry).sort().join() === 'digest,expires,uploadId'
       && entry.uploadId === 'up1'
       && entry.expires >= t0 + 7 * 86400 * 1000
       && entry.expires <= Date.now() + 7 * 86400 * 1000,
       'the stored Clip entry moved: ' + raw);
  want(!raw.includes('SECRET') && !raw.includes('video/mp4')
       && !raw.includes('12345') && !raw.includes('500'),
       'storage kept the file or the price: ' + raw);
  await $('make-clips').onclick();
  const firstKey = seen('/api/clips')[0].body.idempotency_key;
  clipPick = null;  // the reload
  routes['/api/clips/quote'] = () => ({ status: 200,
    body: { ...quote('up1'), balance_charge_cents: 450 } });
  await $('clip-file').onchange();
  want(clipId() === 'up1' && seen('/api/clips/upload').length === 1
       && seen('/api/clips/quote')[0].body.upload_id === 'up1'
       && $('clip-charge').textContent.includes('$4.50'),
       'a reload uploaded again or kept a stale price');
  await $('make-clips').onclick();
  want(seen('/api/clips')[1].body.upload_id === 'up1'
       && seen('/api/clips')[1].body.idempotency_key === firstKey
       && JSON.parse(store.get('mf-clip-upload')).uploadId === 'up1',
       'the lost create attempt or the reusable source moved');
  await $('make-clips').onclick();
  want(seen('/api/clips')[2].body.idempotency_key !== firstKey,
       'an intentional repeat reused the create attempt');

  // A lost upload answer. The in flight attempt rides storage
  // alone, and the retry sends the same key for the one copy.
  reset();
  routes['/api/clips/upload'] = (c, n) => n === 1 ? 'offline'
    : { status: 200, body: quote('up2') };
  let e = await fails(() => clipUploadPicked(fileA));
  const flight = JSON.parse(store.get('mf-clip-upload'));
  want(!!e && Object.keys(flight).sort().join() === 'attempt,digest,expires'
       && clipId() === null, 'the in flight entry moved');
  await clipUploadPicked(fileA);
  want(clipId() === 'up2'
       && seen('/api/clips/upload')[0].headers['Idempotency-Key']
          === seen('/api/clips/upload')[1].headers['Idempotency-Key']
       && seen('/api/clips/upload')[1].headers['Idempotency-Key']
          === flight.attempt,
       'a lost upload answer minted a second attempt');

  // A cut 200 is never ready, and its attempt stays in flight.
  reset();
  routes['/api/clips/upload'] = (c, n) => n === 1
    ? { status: 200, body: {} } : { status: 200, body: quote('up3') };
  e = await fails(() => clipUploadPicked(fileA));
  want(!!e && clipId() === null
       && !!JSON.parse(store.get('mf-clip-upload')).attempt
       && !msgs.some(m => m[1] === 'File ready.'),
       'a cut 200 read ready');
  await clipUploadPicked(fileA);
  want(clipId() === 'up3'
       && seen('/api/clips/upload')[0].headers['Idempotency-Key']
          === seen('/api/clips/upload')[1].headers['Idempotency-Key'],
       'a cut answer lost its attempt');
  reset();
  tplClipFile = fileA;
  routes['/api/templates/upload'] = () => ({ status: 200,
    body: { upload_id: 7 } });
  await uploadTplClip();
  want(tplUploadId === null, 'a wordless template id read ready');

  // An answered refusal rotates. Busy, a server error, and
  // offline keep the key, because work may exist.
  reset();
  routes['/api/clips/upload'] = (c, n) => n === 1
    ? { status: 422, body: { detail: 'that file cannot be read' } }
    : { status: 200, body: quote('up4') };
  await fails(() => clipUploadPicked(fileA));
  want(!store.has('mf-clip-upload'), 'an answered refusal kept its key');
  await clipUploadPicked(fileA);
  want(seen('/api/clips/upload')[0].headers['Idempotency-Key']
       !== seen('/api/clips/upload')[1].headers['Idempotency-Key'],
       'a refused attempt was not rotated');
  for (const a of [{ status: 409, body: { detail: 'that upload may still be running. Try again in a moment.' } },
                   { status: 500, body: {} }, 'offline']) {
    reset();
    routes['/api/clips/upload'] = (c, n) => n === 1 ? a
      : { status: 200, body: quote('up5') };
    await fails(() => clipUploadPicked(fileA));
    await clipUploadPicked(fileA);
    want(seen('/api/clips/upload')[0].headers['Idempotency-Key']
         === seen('/api/clips/upload')[1].headers['Idempotency-Key'],
         'a ' + (a.status || a) + ' dropped the in flight key');
  }

  // Done but reaped on the claim itself. A fresh key, one more
  // send, no loop past a second death.
  reset();
  await seed('clip', fileA, { attempt: 'old-attempt-key' });
  routes['/api/clips/upload'] = (c, n) => n === 1
    ? { status: 404, body: { detail: 'unknown upload' } }
    : { status: 200, body: quote('up6') };
  await clipUploadPicked(fileA);
  want(clipId() === 'up6' && seen('/api/clips/upload').length === 2
       && seen('/api/clips/upload')[1].headers['Idempotency-Key']
          !== 'old-attempt-key', 'a reaped claim did not rotate once');
  reset();
  await seed('clip', fileA, { attempt: 'old-attempt-key' });
  routes['/api/clips/upload'] = () => ({ status: 404,
    body: { detail: 'unknown upload' } });
  e = await fails(() => clipUploadPicked(fileA));
  want(!!e && seen('/api/clips/upload').length === 2,
       'the reaped claim mend looped');

  // A dead remembered id, another account included, clears
  // and uploads the picked file once. Every other check end
  // surfaces, keeps the entry, and stores no second copy.
  reset();
  await seed('clip', fileA, { uploadId: 'up-other-account' });
  routes['/api/clips/quote'] = () => ({ status: 404,
    body: { detail: 'unknown upload' } });
  routes['/api/clips/upload'] = () => ({ status: 200, body: quote('up7') });
  await clipUploadPicked(fileA);
  want(clipId() === 'up7' && seen('/api/clips/upload').length === 1,
       'a dead remembered Clip did not mend on pick');
  for (const a of [{ status: 401, body: { detail: 'sign in first' } },
                   { status: 403, body: { detail: 'verify your email before creating' } },
                   { status: 404, body: { detail: 'no such job' } },
                   { status: 409, body: { detail: 'busy' } },
                   { status: 429, body: { detail: 'too many checks, slow down' } },
                   { status: 500, body: {} }, 'offline']) {
    reset();
    await seed('clip', fileA, { uploadId: 'up-kept' });
    routes['/api/clips/quote'] = () => a;
    routes['/api/clips/upload'] = () => ({ status: 200, body: quote('x') });
    e = await fails(() => clipUploadPicked(fileA));
    want(!!e && seen('/api/clips/upload').length === 0
         && JSON.parse(store.get('mf-clip-upload')).uploadId === 'up-kept',
         'a check ' + (a.status || a) + ' fell back or cleared');
  }

  // Expired, corrupt, another file, dead storage, and no
  // digest route all fail open to the plain page flow.
  reset();
  await seed('clip', fileA, { uploadId: 'up-old', expires: Date.now() - 1 });
  routes['/api/clips/upload'] = () => ({ status: 200, body: quote('up8') });
  await clipUploadPicked(fileA);
  want(clipId() === 'up8' && seen('/api/clips/quote').length === 0,
       'an expired entry rode');
  reset();
  store.set('mf-clip-upload', '{not json');
  routes['/api/clips/upload'] = () => ({ status: 200, body: quote('up8') });
  await clipUploadPicked(fileA);
  want(clipId() === 'up8', 'a corrupt entry broke the pick');
  reset();
  await seed('clip', fileB, { uploadId: 'up-b' });
  routes['/api/clips/upload'] = () => ({ status: 200, body: quote('up8') });
  await clipUploadPicked(fileA);
  want(clipId() === 'up8' && seen('/api/clips/quote').length === 0,
       'another file entry rode');
  reset();
  storageDown = true;
  routes['/api/clips/upload'] = () => ({ status: 200, body: quote('up8') });
  await clipUploadPicked(fileA);
  want(clipId() === 'up8', 'dead storage did not fail open');
  reset();
  crypto = { randomUUID: () => 'one-off-key-123' };
  routes['/api/clips/upload'] = () => ({ status: 200, body: quote('up8') });
  await clipUploadPicked(fileA);
  want(clipId() === 'up8' && !store.has('mf-clip-upload'),
       'no digest did not fail open');

  // A new pick that fails leaves no old id to spend on.
  reset();
  routes['/api/clips/upload'] = (c, n) => n === 1
    ? { status: 200, body: quote('up-a') }
    : { status: 422, body: { detail: 'that file cannot be read' } };
  $('clip-file').files = [fileA];
  await $('clip-file').onchange();
  $('clip-file').files = [fileB];
  await $('clip-file').onchange();
  want(clipId() === null, 'a failed Clip pick kept the old id');
  reset();
  routes['/api/templates/upload'] = (c, n) => n === 1
    ? { status: 200, body: { upload_id: 'up-a', kind: 'image' } }
    : { status: 422, body: { detail: 'that file cannot be read' } };
  $('mf-presenter-photo').files = [photo];
  await $('mf-presenter-photo').onchange();
  $('mf-presenter-photo').files = [fileB];
  await $('mf-presenter-photo').onchange();
  want(presenterUploadId === null,
       'a failed photo pick kept the old id');

  // Create retries a failed file pick itself. A link picked
  // after a file never brings the file back.
  reset();
  $('clip-file').files = [fileA];
  routes['/api/clips/upload'] = (c, n) => n === 1
    ? { status: 422, body: { detail: 'that file cannot be read' } }
    : { status: 200, body: quote('up9') };
  routes['/api/clips'] = () => ({ status: 202, body: { id: 'j' } });
  await $('clip-file').onchange();
  await $('make-clips').onclick();
  want(seen('/api/clips/upload').length === 2
       && seen('/api/clips')[0].body.upload_id === 'up9',
       'Create did not retry the picked file');
  reset();
  $('clip-file').files = [fileA];
  $('clip-url').value = 'https://x.test/v';
  $('clip-url').oninput();
  routes['/api/clips/quote'] = () => ({ status: 200, body: {
    method: 'balance', source_minutes: 2, balance_charge_cents: 500,
    duration_seconds: 60, title: 'V' } });
  routes['/api/clips'] = () => ({ status: 202, body: { id: 'j' } });
  await $('make-clips').onclick();
  want(seen('/api/clips/upload').length === 0
       && seen('/api/clips')[0].body.url === 'https://x.test/v'
       && !seen('/api/clips')[0].body.upload_id,
       'a link brought a file back');

  // Create time Clip mend, once, fresh bot fields. A second
  // death is the answer, and no other end mends.
  reset();
  $('clip-file').files = [fileA];
  clipPick = { kind: 'upload', url: '', file: fileA, uploadId: 'up-dead',
    quote: quote('up-dead'), pending: null, error: null };
  await seed('clip', fileA, { uploadId: 'up-dead' });
  routes['/api/clips/upload'] = () => ({ status: 200, body: quote('up-new') });
  routes['/api/clips'] = c => c.body.upload_id === 'up-dead'
    ? { status: 404, body: { detail: 'unknown upload' } }
    : { status: 202, body: { id: 'j' } };
  await $('make-clips').onclick();
  want(seen('/api/clips').length === 2
       && seen('/api/clips/upload').length === 1
       && seen('/api/clips')[1].body.upload_id === 'up-new'
       && seen('/api/clips')[0].body.challenge_id
          !== seen('/api/clips')[1].body.challenge_id,
       'the Clip create mend moved');
  for (const a of [{ status: 403, body: { detail: 'bot check failed' } },
                   { status: 409, body: { detail: 'busy' } },
                   { status: 429, body: { detail: 'too many jobs, slow down' } },
                   { status: 500, body: {} }, 'offline']) {
    reset();
    $('clip-file').files = [fileA];
    clipPick = { kind: 'upload', url: '', file: fileA, uploadId: 'up-kept',
      quote: quote('up-kept'), pending: null, error: null };
    await seed('clip', fileA, { uploadId: 'up-kept' });
    routes['/api/clips'] = () => a;
    await $('make-clips').onclick();
    want(seen('/api/clips').length === 1
         && seen('/api/clips/upload').length === 0
         && JSON.parse(store.get('mf-clip-upload')).uploadId === 'up-kept',
         'a create ' + (a.status || a) + ' mended');
  }

  // Four template slots, four entries, one photo in three of
  // them. A reload checks each live and uploads none again.
  reset();
  tplClipFile = fileA; presenterPhotoFile = photo;
  showcasePhotoFile = photo; laptopPhotoFile = photo;
  let upN = 0;
  routes['/api/templates/upload'] = c => ({ status: 200, body:
    c.file === fileA ? { upload_id: 't' + (++upN), duration_seconds: 12.5 }
                     : { upload_id: 't' + (++upN), kind: 'image' } });
  await uploadTplClip(); await uploadPresenterPhoto();
  await uploadShowcasePhoto(); await uploadLaptopPhoto();
  const keys = ['mf-template-captions-upload',
    'mf-template-presenter-upload', 'mf-template-showcase3d-upload',
    'mf-template-laptopreveal-upload'];
  const entries = keys.map(k => JSON.parse(store.get(k)));
  want(entries.map(x => x.uploadId).join() === 't1,t2,t3,t4'
       && new Set(entries.map(x => x.digest)).size === 4
       && msgs.some(m => m[1] === 'Clip ready. It runs 12.5 seconds.'),
       'the template slots shared an entry: ' + JSON.stringify(entries));
  tplUploadId = presenterUploadId = showcaseUploadId = laptopUploadId = null;
  routes['/api/templates/upload/check'] = c => ({ status: 200, body: {
    upload_id: c.body.upload_id,
    kind: c.body.template === 'captions' ? 'video' : 'image',
    duration_seconds: c.body.template === 'captions' ? 12.5 : 0 } });
  await uploadTplClip(); await uploadPresenterPhoto();
  await uploadShowcasePhoto(); await uploadLaptopPhoto();
  want(seen('/api/templates/upload').length === 4
       && seen('/api/templates/upload/check').map(c => c.body.template)
          .join() === 'captions,presenter,showcase3d,laptopreveal'
       && tplUploadId === 't1' && laptopUploadId === 't4',
       'a template reload uploaded again');

  // A dead template check mends on pick. A pace limit does not.
  reset();
  tplClipFile = fileA;
  await seed('captions', fileA, { uploadId: 't-dead' });
  routes['/api/templates/upload/check'] = () => ({ status: 422,
    body: { detail: 'that upload could not be found' } });
  routes['/api/templates/upload'] = () => ({ status: 200,
    body: { upload_id: 't-new', duration_seconds: 9 } });
  await uploadTplClip();
  want(tplUploadId === 't-new' && seen('/api/templates/upload').length === 1,
       'a dead template entry did not mend on pick');
  reset();
  tplClipFile = fileA;
  await seed('captions', fileA, { uploadId: 't-kept' });
  routes['/api/templates/upload/check'] = () => ({ status: 429,
    body: { detail: 'too many checks, slow down' } });
  await uploadTplClip();
  want(tplUploadId === null && seen('/api/templates/upload').length === 0
       && JSON.parse(store.get('mf-template-captions-upload'))
          .uploadId === 't-kept', 'a pace limited check fell back');

  // fireCreate names the slot from the template alone, mends
  // one dead upload with fresh bot fields, and no other end.
  const built = (template, id) => ({ kind: 'motion',
    endpoint: '/api/templates', botId: 'botcheck2', msgId: 'job-msg',
    body: { template, upload_id: id, headline: 'Hi' } });
  reset();
  presenterPhotoFile = photo;
  await seed('presenter', photo, { uploadId: 't-dead' });
  routes['/api/templates/upload'] = () => ({ status: 200,
    body: { upload_id: 't-new', kind: 'image' } });
  routes['/api/templates'] = c => c.body.upload_id === 't-dead'
    ? { status: 422, body: { detail: 'that upload could not be found' } }
    : { status: 202, body: { id: 'j' } };
  await fireCreate(built('presenter', 't-dead'));
  want(seen('/api/templates').length === 2
       && seen('/api/templates')[1].body.upload_id === 't-new'
       && seen('/api/templates')[0].body.challenge_id
          !== seen('/api/templates')[1].body.challenge_id
       && JSON.parse(store.get('mf-template-presenter-upload'))
          .uploadId === 't-new',
       'the template create mend moved');
  reset();
  presenterPhotoFile = photo;
  routes['/api/templates/upload'] = () => ({ status: 200,
    body: { upload_id: 't-new', kind: 'image' } });
  routes['/api/templates'] = () => ({ status: 422,
    body: { detail: 'that upload could not be found' } });
  await fireCreate(built('presenter', 't-dead'));
  want(seen('/api/templates').length === 2
       && seen('/api/templates/upload').length === 1,
       'the template mend ran more than once');
  for (const a of [{ status: 403, body: { detail: 'bot check failed' } },
                   { status: 409, body: { detail: 'busy' } },
                   { status: 429, body: { detail: 'too many jobs, slow down' } },
                   { status: 500, body: {} }, 'offline']) {
    reset();
    presenterPhotoFile = photo;
    await seed('presenter', photo, { uploadId: 't-kept' });
    routes['/api/templates'] = () => a;
    await fireCreate(built('presenter', 't-kept'));
    want(seen('/api/templates').length === 1
         && seen('/api/templates/upload').length === 0
         && JSON.parse(store.get('mf-template-presenter-upload'))
            .uploadId === 't-kept',
         'a template create ' + (a.status || a) + ' mended');
  }
  // No file picked, no mend, whatever the server said.
  reset();
  routes['/api/templates'] = () => ({ status: 422,
    body: { detail: 'that upload could not be found' } });
  await fireCreate(built('presenter', 't-dead'));
  want(seen('/api/templates').length === 1
       && seen('/api/templates/upload').length === 0,
       'a mend ran with no file');
  // The fire time upload a signed out pick parked still runs.
  reset();
  tplClipFile = fileA;
  routes['/api/templates/upload'] = () => ({ status: 200,
    body: { upload_id: 't-fire', duration_seconds: 9 } });
  routes['/api/templates'] = () => ({ status: 202, body: { id: 'j' } });
  const parked = built('captions', undefined);
  delete parked.body.upload_id;
  parked.needsTplUpload = true;
  await fireCreate(parked);
  want(seen('/api/templates')[0].body.upload_id === 't-fire',
       'the parked fire time upload moved');

  if (bad.length) { console.error(bad.join('; ')); process.exit(1); }
  console.log('node ok');
})();
"""
    out = subprocess.run(["node", "-e", script], capture_output=True,
                         text=True, timeout=30)
    check(out.returncode == 0 and "node ok" in out.stdout,
          f"frontend node check failed: {out.stdout} {out.stderr}")
else:
    failures.append("node is missing, the frontend went unrun")

# -- CLI ---------------------------------------------------------------------
spec = importlib.util.spec_from_file_location(
    "moonfactory_cli", ROOT / "cli" / "moonfactory.py")
cli = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cli)
sent = []


class Resp:
    status = 200

    def read(self):
        return b'{"upload_id": "cli1"}'

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def opener(request, timeout=None):
    request.data.read()
    sent.append((request.full_url,
                 request.headers.get("Idempotency-key")))
    return Resp()


source = tmp / "talk.mp4"
source.write_bytes(b"local-video")
client = cli.Client("https://moonfactory.test", "key", opener)
client.upload_clip(str(source), "user-attempt-1")
client.upload_clip(str(source), "user-attempt-1")
client.upload_template(str(source), "user-attempt-1")
client.upload_clip(str(source))
client.upload_character(str(source))
keys = [k for _u, k in sent]
check(keys[0] and keys[0] == keys[1] and keys[0] != keys[2]
      and keys[0] != "user-attempt-1" and 8 <= len(keys[0]) <= 128,
      f"the CLI attempt header moved: {keys}")
check(keys[3] is None and keys[4] is None,
      "an unkeyed CLI upload gained a header")
# That exact header recovers the one landed copy server side,
# and no header stores a fresh one, the old behavior.
probe_seconds[0] = 60
one = run(clip_up(U, UploadFile("talk.mp4", b"local-video"), keys[0]))
before = len(probes)
two = run(clip_up(U, UploadFile("talk.mp4", b"local-video"), keys[0]))
check(one["upload_id"] == two["upload_id"] and len(probes) == before,
      "the CLI key did not recover its upload")
check(run(clip_up(U, UploadFile("talk.mp4", b"local-video")))
      ["upload_id"] != one["upload_id"],
      "an unkeyed CLI upload deduped by metadata")


class FakeClient:
    def __init__(self):
        self.calls = []

    def upload_clip(self, path, attempt_key=None):
        self.calls.append(("upload_clip", path, attempt_key))
        return {"upload_id": "up1"}

    def upload_template(self, path, attempt_key=None):
        self.calls.append(("upload_template", path, attempt_key))
        return {"upload_id": "up1"}

    def call(self, tool, args=None):
        self.calls.append((tool, args or {}))
        if tool.startswith("quote_"):
            return {"spendable": True, "balance_cents": 0,
                    "quote_token": "tok", "quote": {}}
        return {"ok": tool}


fake = FakeClient()
cli.run(cli.build_parser().parse_args([
    "clip", "create", "--file", "talk.mp4", "--yes",
    "--max-cents", "0", "--idempotency-key", "user-attempt-1"]), fake)
check(fake.calls[0] == ("upload_clip", "talk.mp4", "user-attempt-1"),
      f"the CLI Clip caller dropped the user key: {fake.calls}")
fake = FakeClient()
cli.run(cli.build_parser().parse_args([
    "template", "render", "--template", "captions",
    "--file", "clip.mp4", "--fields", '{"caption": "Hi"}',
    "--yes", "--max-cents", "0",
    "--idempotency-key", "user-attempt-2"]), fake)
check(fake.calls[0] == ("upload_template", "clip.mp4", "user-attempt-2"),
      f"the CLI template caller dropped the user key: {fake.calls}")
fake = FakeClient()
cli.run(cli.build_parser().parse_args([
    "clip", "quote", "--file", "talk.mp4"]), fake)
check(fake.calls[0] == ("upload_clip", "talk.mp4", None),
      "a CLI quote invented an upload key")
fake = FakeClient()
cli.run(cli.build_parser().parse_args([
    "template", "quote", "--template", "captions",
    "--file", "clip.mp4", "--fields", '{"caption": "Hi"}']), fake)
check(fake.calls[0] == ("upload_template", "clip.mp4", None),
      "a CLI template quote invented an upload key")
# A keyed quote names its upload alone. The derived key is
# the exact one the create derives, the quote call carries
# no key or spend field, and the parser has no spend flag.
for argv, upload, scope, tool, derived in (
        (["clip", "quote", "--file", "talk.mp4",
          "--idempotency-key", "user-attempt-1"],
         ("upload_clip", "talk.mp4", "user-attempt-1"),
         "clip", "quote_clip", keys[0]),
        (["template", "quote", "--template", "captions",
          "--file", "clip.mp4", "--fields", '{"caption": "Hi"}',
          "--idempotency-key", "user-attempt-1"],
         ("upload_template", "clip.mp4", "user-attempt-1"),
         "template", "quote_template", keys[2])):
    fake = FakeClient()
    args = cli.build_parser().parse_args(argv)
    check(not hasattr(args, "yes")
          and not hasattr(args, "max_cents"),
          f"a CLI {scope} quote gained a spend flag")
    cli.run(args, fake)
    check(fake.calls[0] == upload
          and cli._upload_attempt(scope, "user-attempt-1") == derived
          and fake.calls[1][0] == tool
          and not ({"idempotency_key", "quote_token",
                    "confirm_spend", "max_cents"}
                   & set(fake.calls[1][1]))
          and len(fake.calls) == 2,
          f"a keyed CLI {scope} quote moved: {fake.calls}")
check("localStorage" not in (ROOT / "cli" / "moonfactory.py").read_text()
      and "_upload_attempt" in (ROOT / "cli" / "moonfactory.py").read_text(),
      "the CLI gained local upload state")

shutil.rmtree(tmp, ignore_errors=True)
if failures:
    print("FAIL check_clip_template_upload_cache")
    for failure in failures:
        print(" -", failure)
    sys.exit(1)
print("PASS check_clip_template_upload_cache")
