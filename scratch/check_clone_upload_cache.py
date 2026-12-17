#!/usr/bin/env python3
"""Clone upload cache persistence and the reaped upload guard.

The server guard and the idempotent create are extracted by
AST and run against fakes and a temp file. The exact sliced
studio api block and Clone cache block run in node against a
fake fetch, storage, and bot check. No network, Modal,
provider, generation, render, real upload, or spend.

Run:  python3 scratch/check_clone_upload_cache.py
"""
import ast
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import textwrap
import threading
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
        call()
    except Exception as exc:  # noqa: BLE001
        return exc
    return None


class HTTPException(Exception):
    def __init__(self, status_code=None, detail=None):
        self.status_code, self.detail = status_code, detail


class JSONResponse:
    def __init__(self, content, status_code=200):
        self.content = content
        self.status_code = status_code
        self.body = json.dumps(content).encode()


# -- server guard ---------------------------------------------------------
jobs, meta, locks = {}, {}, {}
clock = [4_000_000.0]
ns = {
    "jobs": jobs, "meta": meta, "json": json, "hashlib": hashlib,
    "Path": Path, "HTTPException": HTTPException,
    "JSONResponse": JSONResponse,
    "_user_lock": lambda uid: locks.setdefault(uid, threading.RLock()),
    "_now": lambda: clock[0],
    "public_job": lambda job: {"id": job["id"],
                               "status": job.get("status")},
}
for node in TREE.body:
    if isinstance(node, ast.Assign) and len(node.targets) == 1 \
            and isinstance(node.targets[0], ast.Name) \
            and node.targets[0].id == "EDITCLONE_MAX_SOURCE_SECONDS":
        exec(ast.get_source_segment(SRC, node), ns)  # noqa: S102
check(ns.get("EDITCLONE_MAX_SOURCE_SECONDS") == 600,
      "clone source limit moved")
for name in ("_editclone_upload_rec", "_idempotent_create"):
    exec(func_src(name), ns)  # noqa: S102
guard = ns["_editclone_upload_rec"]
idem = ns["_idempotent_create"]
U = {"id": "u1"}

with tempfile.TemporaryDirectory() as tmp:
    real = Path(tmp) / "up.mp4"
    real.write_bytes(b"video")
    good = {"user_id": "u1", "path": str(real), "bytes": 5,
            "duration": 42.5, "filename": "clip.mp4",
            "created_at": clock[0]}
    meta["ecupload:good"] = dict(good)
    rec, duration = guard(U, "good")
    check(rec["path"] == str(real) and duration == 42.5,
          "a real owned upload was refused")
    meta["ecupload:edge"] = {**good, "duration": 600}
    check(guard(U, "edge")[1] == 600, "the limit itself was refused")

    bad = {
        "wrong owner": {**good, "user_id": "u2"},
        # The exact shape the retention reaper leaves behind.
        "reaped": {"user_id": "u1", "path": None, "reaped": True,
                   "created_at": clock[0]},
        "no path": {**good, "path": ""},
        "gone file": {**good, "path": str(Path(tmp) / "gone.mp4")},
        "a directory": {**good, "path": tmp},
        "zero duration": {**good, "duration": 0},
        "negative duration": {**good, "duration": -1},
        "over the limit": {**good, "duration": 600.5},
        "word duration": {**good, "duration": "soon"},
        "no duration": {k: v for k, v in good.items()
                        if k != "duration"},
        "nan duration": {**good, "duration": "nan"},
        "inf duration": {**good, "duration": "inf"},
    }
    for label, record in bad.items():
        meta["ecupload:bad"] = record
        exc = refused(lambda: guard(U, "bad"))
        check(getattr(exc, "status_code", None) == 404
              and getattr(exc, "detail", None) == "unknown upload",
              f"{label} did not read unknown upload: {exc!r}")
    exc = refused(lambda: guard(U, "never-existed"))
    check(getattr(exc, "status_code", None) == 404
          and exc.detail == "unknown upload",
          "a missing record did not read unknown upload")

    # A lost success replays before the guard can read the
    # reaped record, and an answered 404 releases its claim so
    # the same attempt can go again once the file is back.
    made = []

    def create(upload_id, job_id):
        def run():
            guard(U, upload_id)
            made.append(job_id)
            jobs[job_id] = {"id": job_id, "user_id": "u1",
                            "status": "running"}
            return JSONResponse({"id": job_id}, status_code=202)
        return run

    body = {"upload_id": "good", "idempotency_key": "clone-attempt-1"}
    first = idem(U, "clone_ingest", dict(body), create("good", "j1"))
    meta["ecupload:good"] = {"user_id": "u1", "path": None,
                             "reaped": True, "created_at": clock[0]}
    again = idem(U, "clone_ingest", dict(body), create("good", "j2"))
    check(first.content["id"] == "j1" and made == ["j1"]
          and again.content["job_id"] == "j1"
          and again.content["idempotent_replay"],
          f"a reaped upload broke the lost success replay: {again!r}")
    body2 = {"upload_id": "good", "idempotency_key": "clone-attempt-2"}
    exc = refused(lambda: idem(U, "clone_ingest", dict(body2),
                               create("good", "j3")))
    check(getattr(exc, "status_code", None) == 404 and made == ["j1"],
          "a fresh attempt on a reaped upload was not a plain 404")
    meta["ecupload:good"] = dict(good)
    out = idem(U, "clone_ingest", dict(body2), create("good", "j3"))
    check(out.content["id"] == "j3",
          "the answered 404 kept its claim")

# -- wiring pins ----------------------------------------------------------
ingest = func_src("create_editclone_source")
check(ingest.index("pick one video, a link or an upload")
      < ingest.index("def _create():")
      < ingest.index("_editclone_upload_rec(")
      < ingest.index('_idempotent_create(user, "clone_ingest"'),
      "ingest order moved, replay or both fields refusal at risk")
check('rec["duration"]' not in ingest and 'rec["path"]' in ingest,
      "ingest still reads the raw record itself")
check("err.status = r.status;" in SRC, "api lost the error status")
check(SRC.count("ecAddCloneFile(") == 2
      and "const job = await ecAddCloneFile(file);" in SRC,
      "the clone file add gained a second caller or auto resume")
check("botFields('botcheck4')" in SRC[
    SRC.index("async function ecIngestCloneUpload"):
    SRC.index("async function ecAddCloneFile")],
      "clone ingest bot check moved")

# -- frontend, the exact sliced blocks ------------------------------------
start = SRC.index("async function api(path, opts) {")
api_block = SRC[start:SRC.index("\n// Screen reader announcements", start)]
start = SRC.index("function mfStoredUpload(store) {")
helper_block = SRC[start:SRC.index("\nasync function mfPickedUpload", start)]
start = SRC.index("async function ecUploadDigest(file) {")
clone_block = SRC[start:SRC.index("\n$('ec-add').onclick", start)]
for frag in ("'clone-upload'", "String.fromCharCode(0)",
             "mf-clone-upload", "'Idempotency-Key'",
             "mfStoredUpload(", "mfSaveUpload(", "mfClearUpload(",
             "mfDeadUpload('clone', e)", "mfUploadIdOf(q)",
             "mfUploadRefused(", "mfRandomAttemptKey()"):
    check(frag in clone_block, f"clone cache block lost {frag}")
check("7 * 86400 * 1000" in helper_block
      and "slot === 'clip' || slot === 'clone'" in helper_block,
      "the shared upload helper lost its life or Clone death")
check("localStorage" not in clone_block.split(
    "async function ecUploadDigest")[1].split("function ecStored")[0],
      "the digest helper touches storage")

if shutil.which("node"):
    script = """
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
function msg() {}
function spinMsg() {}
let ecUploadCache = null;
let uploads = 0, ingests = [], botCount = 0, uploadIds = [];
let uploadCalls = [], uploadAnswer = null;
let ingestAnswer = () => ({ status: 202, body: { id: 'job1' } });
async function botFields(id) {
  if (id !== 'botcheck4') throw new Error('wrong bot ' + id);
  return { challenge_id: 'c' + (++botCount) };
}
async function fetch(path, opts) {
  if (path === '/api/editclone/upload') {
    uploads++;
    uploadCalls.push(opts);
    if (uploadAnswer) {
      const a = uploadAnswer(uploads, opts);
      if (a === 'offline') throw new Error('Failed to fetch');
      if (a) return { ok: a.status >= 200 && a.status < 300,
                      status: a.status, json: async () => a.body || {} };
    }
    const id = uploadIds.length ? uploadIds.shift() : 'up-' + uploads;
    return { ok: true, status: 200,
             json: async () => ({ upload_id: id }) };
  }
  const body = JSON.parse(opts.body);
  ingests.push(body);
  const a = ingestAnswer(body, ingests.length);
  if (a === 'offline') throw new Error('Failed to fetch');
  return { ok: a.status >= 200 && a.status < 300, status: a.status,
           json: async () => a.body || {} };
}
""" + api_block + "\n" + helper_block + "\n" + clone_block + """
const file = { name: 'SECRET-NAME-video.mp4', size: 12345,
               lastModified: 1700000000000, type: 'video/mp4' };
function reset(ids) {
  store.clear(); ecUploadCache = null; uploads = 0; ingests = [];
  botCount = 0; uploadIds = ids || []; storageDown = false;
  uploadCalls = []; uploadAnswer = null;
  crypto = realCrypto;
  ingestAnswer = () => ({ status: 202, body: { id: 'job1' } });
}
async function fails(fn) {
  try { await fn(); return null; } catch (e) { return e; }
}
async function seedAttempt(attempt, digest) {
  store.set('mf-clone-upload', JSON.stringify({
    digest: digest || await ecUploadDigest(file), attempt,
    expires: Date.now() + 86400000 }));
}
async function seed(uploadId, expires, digest) {
  store.set('mf-clone-upload', JSON.stringify({
    digest: digest || await ecUploadDigest(file), uploadId,
    expires: expires === undefined ? Date.now() + 86400000 : expires }));
}
(async () => {
  const bad = [];
  const want = (c, m) => { if (!c) bad.push(m); };

  // Fresh upload, lost to a server error. One entry rides
  // storage, a digest and nothing about the file itself.
  reset(['up-old']);
  ingestAnswer = () => ({ status: 503, body: {} });
  const t0 = Date.now();
  let e = await fails(() => ecAddCloneFile(file));
  want(e && e.status === 503, 'api lost the error status');
  const raw = store.get('mf-clone-upload') || '';
  const entry = JSON.parse(raw || '{}');
  const hash = await realCrypto.subtle.digest('SHA-256',
    new TextEncoder().encode('clone-upload' + String.fromCharCode(0)
      + JSON.stringify([file.name, file.size, file.lastModified,
                        file.type])));
  const expect = [...new Uint8Array(hash)]
    .map(b => b.toString(16).padStart(2, '0')).join('');
  want(Object.keys(entry).sort().join() === 'digest,expires,uploadId'
       && entry.digest === expect && entry.uploadId === 'up-old',
       'stored entry shape or digest moved: ' + raw);
  want(!raw.includes('SECRET') && !raw.includes('video/mp4')
       && !raw.includes('12345') && !raw.includes('|'),
       'storage kept the raw file: ' + raw);
  want(entry.expires >= t0 + 7 * 86400 * 1000
       && entry.expires <= Date.now() + 7 * 86400 * 1000,
       'entry life is not seven days');
  want(ecUploadCache.uploadId === 'up-old' && uploads === 1,
       'page cache lost the landed upload');
  const firstKey = ingests[0].idempotency_key;

  // Reload. The same picked file finds the same upload and
  // the same attempt key, no second copy. Success forgets
  // the stored entry and keeps the page cache, so an in page
  // re Add is the old behavior under a fresh attempt.
  ecUploadCache = null;
  ingestAnswer = () => ({ status: 202, body: { id: 'job1' } });
  let job = await ecAddCloneFile(file);
  want(job.id === 'job1' && uploads === 1
       && ingests[1].upload_id === 'up-old'
       && ingests[1].idempotency_key === firstKey,
       'a reload uploaded again or lost the attempt');
  want(!store.has('mf-clone-upload')
       && ecUploadCache.uploadId === 'up-old',
       'success cleared the wrong cache');
  await ecAddCloneFile(file);
  want(uploads === 1 && ingests[2].upload_id === 'up-old'
       && ingests[2].idempotency_key !== firstKey,
       'in page re Add changed');

  // Expired and another file's entry both upload fresh.
  reset(['up-new']);
  await seed('up-dead', Date.now() - 1);
  await ecAddCloneFile(file);
  want(uploads === 1 && ingests[0].upload_id === 'up-new'
       && !store.has('mf-clone-upload'), 'an expired entry rode');
  reset(['up-new']);
  await seed('up-other', undefined, 'f'.repeat(64));
  await ecAddCloneFile(file);
  want(uploads === 1 && ingests[0].upload_id === 'up-new',
       'another file entry rode');

  // A remembered upload the server no longer knows mends
  // once. Fresh copy, fresh bot check, one more ingest.
  reset(['up-fresh']);
  await seed('up-reaped');
  ingestAnswer = body => body.upload_id === 'up-reaped'
    ? { status: 404, body: { detail: 'unknown upload' } }
    : { status: 202, body: { id: 'job2' } };
  job = await ecAddCloneFile(file);
  want(job.id === 'job2' && uploads === 1 && ingests.length === 2
       && botCount === 2 && ingests[1].upload_id === 'up-fresh'
       && ingests[0].challenge_id !== ingests[1].challenge_id
       && ingests[0].idempotency_key !== ingests[1].idempotency_key,
       'the 404 mend moved');
  want(!store.has('mf-clone-upload')
       && ecUploadCache.uploadId === 'up-fresh',
       'the mended success cleared the wrong cache');

  // A second 404 is the answer. Once means once, and the
  // fresh upload stays the one in flight entry.
  reset(['up-fresh']);
  await seed('up-reaped');
  ingestAnswer = () => ({ status: 404,
                          body: { detail: 'unknown upload' } });
  e = await fails(() => ecAddCloneFile(file));
  want(e && e.status === 404 && uploads === 1 && ingests.length === 2
       && JSON.parse(store.get('mf-clone-upload')).uploadId === 'up-fresh',
       'the 404 mend ran more than once');

  // A just landed upload is not a remembered one. Its 404
  // is answered plainly, no silent second copy this press.
  reset(['up-fresh']);
  ingestAnswer = () => ({ status: 404,
                          body: { detail: 'unknown upload' } });
  e = await fails(() => ecAddCloneFile(file));
  want(e && e.status === 404 && uploads === 1 && ingests.length === 1,
       'a fresh upload fell back');

  // Every other end stays put, caches and all. An unknown
  // attempt above all is never bypassed.
  for (const a of [{ status: 403, body: { detail: 'bot check failed' } },
                   { status: 404, body: { detail: 'no such job' } },
                   { status: 409, body: { detail: 'that attempt may still be running. Check your library before trying again.' } },
                   { status: 429, body: { detail: 'too many jobs, slow down' } },
                   { status: 500, body: {} }, 'offline']) {
    reset(['up-fresh']);
    await seed('up-kept');
    ingestAnswer = () => a;
    e = await fails(() => ecAddCloneFile(file));
    want(!!e && uploads === 0 && ingests.length === 1 && botCount === 1
         && ecUploadCache.uploadId === 'up-kept'
         && JSON.parse(store.get('mf-clone-upload')).uploadId === 'up-kept',
         'a ' + (a.status || a) + ' fell back or dropped the caches');
  }

  // A lost upload answer. The attempt alone rides storage,
  // naming no upload, and a reload retries that same key so
  // the server reads the one landed copy back.
  reset([]);
  uploadAnswer = n => n === 1 ? 'offline'
    : { status: 200, body: { upload_id: 'up-landed' } };
  e = await fails(() => ecAddCloneFile(file));
  let kept = JSON.parse(store.get('mf-clone-upload') || '{}');
  want(!!e && uploads === 1 && ingests.length === 0
       && Object.keys(kept).sort().join() === 'attempt,digest,expires'
       && kept.attempt === uploadCalls[0].headers['Idempotency-Key']
       && !JSON.stringify(kept).includes('SECRET'),
       'a lost upload kept the wrong entry: ' + JSON.stringify(kept));
  ecUploadCache = null;
  job = await ecAddCloneFile(file);
  want(job.id === 'job1' && uploads === 2
       && uploadCalls[1].headers['Idempotency-Key'] === kept.attempt
       && ingests[0].upload_id === 'up-landed'
       && !store.has('mf-clone-upload'),
       'a reload named a second Clone upload attempt');

  // A cut answer names no upload and keeps its attempt. A
  // busy answer and a server error keep it too. An answered
  // refusal accepted nothing, so its key is done.
  for (const [answer, stays] of [
        [{ status: 200, body: {} }, true],
        [{ status: 409, body: { detail: 'that upload may still be running. Try again in a moment.' } }, true],
        [{ status: 500, body: {} }, true],
        [{ status: 403, body: { detail: 'Clone is a paid feature' } }, false],
        [{ status: 422, body: { detail: 'that file could not be read' } }, false],
        [{ status: 429, body: { detail: 'too many uploads, slow down' } }, false]]) {
    reset([]);
    uploadAnswer = () => answer;
    e = await fails(() => ecAddCloneFile(file));
    want(!!e && uploads === 1 && ingests.length === 0
         && store.has('mf-clone-upload') === stays
         && (!stays || JSON.parse(store.get('mf-clone-upload')).attempt
             === uploadCalls[0].headers['Idempotency-Key']),
         'a ' + answer.status + ' upload end kept the wrong attempt');
  }

  // An attempt only entry is never a cached id. Its exact
  // answered death rotates once under a fresh key, and a
  // second death is the answer, no loop past it.
  reset([]);
  await seedAttempt('dead-attempt-1');
  uploadAnswer = n => n === 1
    ? { status: 404, body: { detail: 'unknown upload' } }
    : { status: 200, body: { upload_id: 'up-again' } };
  job = await ecAddCloneFile(file);
  want(job.id === 'job1' && uploads === 2
       && uploadCalls[0].headers['Idempotency-Key'] === 'dead-attempt-1'
       && uploadCalls[1].headers['Idempotency-Key'] !== 'dead-attempt-1'
       && ingests[0].upload_id === 'up-again',
       'a dead reused Clone attempt did not rotate once');
  reset([]);
  await seedAttempt('dead-attempt-2');
  uploadAnswer = () => ({ status: 404,
                          body: { detail: 'unknown upload' } });
  e = await fails(() => ecAddCloneFile(file));
  want(e && e.status === 404 && uploads === 2 && ingests.length === 0
       && !store.has('mf-clone-upload'),
       'the dead Clone attempt rotate ran more than once');
  // A fresh attempt's death never rotates in the same press,
  // and a near death is not the exact one.
  reset([]);
  uploadAnswer = () => ({ status: 404,
                          body: { detail: 'unknown upload' } });
  e = await fails(() => ecAddCloneFile(file));
  want(e && uploads === 1 && !store.has('mf-clone-upload'),
       'a fresh Clone death rotated');
  reset([]);
  await seedAttempt('kept-attempt-1');
  uploadAnswer = () => ({ status: 404, body: { detail: 'no such job' } });
  e = await fails(() => ecAddCloneFile(file));
  want(e && uploads === 1 && !store.has('mf-clone-upload'),
       'a near death rotated the Clone attempt');

  // Clearing is match only, for a landed id and never for
  // an attempt still in flight.
  reset([]);
  await seed('up-other', undefined, 'f'.repeat(64));
  ecClearCloneUpload('up-mine');
  want(JSON.parse(store.get('mf-clone-upload')).uploadId === 'up-other',
       'another file entry was cleared');
  await seedAttempt('flying-attempt-1');
  ecClearCloneUpload('up-mine');
  want(JSON.parse(store.get('mf-clone-upload')).attempt
       === 'flying-attempt-1', 'an in flight attempt was cleared by id');

  // No digest route and no storage both fail open to the
  // page cache, the exact old behavior.
  reset(['up-page']);
  crypto = { randomUUID: () => 'one-off-key-123' };
  job = await ecAddCloneFile(file);
  want(job.id === 'job1' && uploads === 1
       && uploadCalls[0].headers['Idempotency-Key'] === 'one-off-key-123'
       && !store.has('mf-clone-upload')
       && ecUploadCache.uploadId === 'up-page',
       'no subtle did not send a one off key and fail open');
  reset(['up-page']);
  storageDown = true;
  job = await ecAddCloneFile(file);
  want(job.id === 'job1' && uploads === 1
       && ecUploadCache.uploadId === 'up-page',
       'dead storage did not fail open');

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

if failures:
    print("FAIL check_clone_upload_cache")
    for failure in failures:
        print(" -", failure)
    sys.exit(1)
print("PASS check_clone_upload_cache")
