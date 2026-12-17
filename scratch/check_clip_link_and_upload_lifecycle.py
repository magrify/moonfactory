#!/usr/bin/env python3
"""A Clip link that changed length, and upload lifecycle races.

The real Clip create core, worker, delete route, and reaper are
extracted by AST and run against recording fakes and a temp
tree. The exact sliced studio Clip block runs in node against
controllable quote and create answers. No network, Modal,
provider, generation, render, real upload, payment, or spend.

Run:  python3 scratch/check_clip_link_and_upload_lifecycle.py
"""
import ast
import copy
import json
import math
import secrets as pysecrets
import shutil
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import types
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))
import pricing  # noqa: E402

SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)
failures = []
CHANGED = ("that video changed length. Check the new price "
           "and try again.")


def check(cond, msg):
    if not cond:
        failures.append(msg)


_FUNCS = {}
for _n in ast.walk(TREE):
    if isinstance(_n, (ast.FunctionDef, ast.AsyncFunctionDef)):
        _FUNCS.setdefault(_n.name, _n)


def func_src(name):
    assert name in _FUNCS, name
    return textwrap.dedent(ast.get_source_segment(SRC, _FUNCS[name]))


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
    def __init__(self, body, status_code=200):
        self.body = json.dumps(body).encode()
        self.status_code = status_code


tmp = Path(tempfile.mkdtemp())
jobs, meta, users, indexes, locks = {}, {}, {}, {}, {}
held_ids = set()
probe_state = {"duration": 120.0, "title": "Talk"}
calls = {name: [] for name in (
    "probe", "ceiling", "reload", "reserve", "save", "spawn",
    "fact", "extract", "render", "unlink", "index")}
tombstone_hook = [None]


def record(name, value=True):
    calls[name].append(value)
    return value


def reserve(user):
    record("reserve", user["id"])
    user["free_jobs_total"] = int(user.get("free_jobs_total") or 0) + 1
    meta["freecount:total"] = int(meta.get("freecount:total") or 0) + 1
    return "ok", user


def upload_fact(user, upload_id):
    record("fact", upload_id)
    return ({"path": str(tmp / "upload.mp4"), "filename": "talk.mp4"},
            {"upload_id": upload_id, "duration_seconds": 120.0})


def download(url, work):
    path = Path(work) / "source.mp4"
    path.write_bytes(b"local-video")
    return path


def render(src, files_dir, child_id, *args, **kwargs):
    record("render", child_id)
    (Path(files_dir) / f"{child_id}.mp4").write_bytes(b"clip")
    (Path(files_dir) / f"{child_id}.jpg").write_bytes(b"jpg")


def tombstone(job):
    if tombstone_hook[0]:
        tombstone_hook[0](job)


def unindex(uid, job_id):
    ent = indexes.get(uid) or {"ids": []}
    ent["ids"] = [e for e in ent.get("ids") or [] if e[0] != job_id]
    indexes[uid] = ent


clipping = types.SimpleNamespace(
    MAX_SOURCE_SECONDS=3 * 3600,
    LINK_DEAD_MESSAGE="that link is dead. Upload the file instead",
    LENGTH_RANGES={"auto": (15, 90), "short": (15, 35),
                   "medium": (30, 60), "long": (45, 90)},
    NO_CAPTION_STYLE="none",
    CAPTION_STYLES={"none": "No captions", "bold": "Bold"},
    LAYOUTS={"blur": "Fill with blur"},
    AUTO_MIN_SCORE=0.5,
    validate_fetch_url=lambda url: "https://clean.test/v",
    fetch_info=lambda url: {"title": "Talk", "uploader": "Host"},
    download_video=download,
    probe=lambda path: {"duration": probe_state["duration"],
                        "width": 1920, "height": 1080},
    extract_audio=lambda src, wav: (
        record("extract", str(src)) and Path(wav).write_bytes(b"wav")),
    loudness_per_second=lambda wav: [],
    transcribe=lambda wav, models: [],
    auto_clip_cap=lambda duration: 3,
    find_clips=lambda *a, **k: (
        [{"start": 0, "end": 2, "hook": "Hook", "title": "Clip",
          "score": 9}], {"mode": "fake", "note": ""}),
    render_clip=render,
)

ns = {
    "HTTPException": HTTPException, "JSONResponse": JSONResponse,
    "Request": object, "Cookie": lambda default="": default,
    "Path": Path, "math": math, "time": time, "shutil": shutil,
    "pysecrets": pysecrets, "pricing": pricing, "clipping": clipping,
    "os": types.SimpleNamespace(environ={}),
    "jobs": jobs, "meta": meta, "users": users, "dramas": {},
    "FILES_DIR": tmp / "files",
    "CLIP_STAGES": ("Getting the video", "Listening",
                    "Picking", "Cutting"),
    "FREE_CLIPS_TOTAL": 5,
    "UPLOAD_RECORD_PREFIXES": ("templateupload:", "clipupload:",
                               "ecupload:", "characterupload:"),
    "UPLOAD_TTL_SECONDS": 7 * 24 * 3600,
    "UPLOAD_CONSUMED_GRACE_SECONDS": 3600,
    "_now": lambda: 4_000_000.0, "_period": lambda: "2026-12",
    "_user_lock": lambda uid: locks.setdefault(uid, threading.RLock()),
    "_user_job_index": lambda uid: copy.deepcopy(
        indexes.get(uid) or {"ids": []}),
    "_dict_get_many": lambda store, keys: [store.get(k) for k in keys],
    "_unindex_job": unindex,
    "_index_job": lambda job: record("index", job["id"]),
    "legal_hold_active": lambda job_id: job_id in held_ids,
    "data_volume": types.SimpleNamespace(
        reload=lambda: None, commit=lambda: None),
    "is_paid": lambda u: bool(u.get("paid")),
    "is_owner": lambda u: False,
    "enforce_prompt_gate": lambda *a, **k: None,
    "_clip_upload_fact": upload_fact,
    "clip_probe": types.SimpleNamespace(remote=lambda url: (
        record("probe", url)
        and {"duration": probe_state["duration"],
             "title": probe_state["title"]})),
    "ceiling_allows": lambda u, cents: record("ceiling", cents),
    "attempt_auto_reload": lambda *a, **k: record("reload", a) and False,
    "reload_fail_detail": lambda state, detail: detail,
    "usage": lambda u: u.setdefault(
        "usage", {"period": "2026-12", "included_cost_cents": 0.0}),
    "_clip_usage": lambda u: u.setdefault(
        "usage", {"period": "2026-12", "included_cost_cents": 0.0,
                  "free_jobs": 0}),
    "_included_epoch": lambda u: "",
    "_included_epoch_current": lambda job, u: True,
    "reserve_free_slot": reserve,
    "included_budget_remaining": lambda u: 0.0,
    "included_cost_used": lambda u: 0.0,
    "save_user": lambda u: record("save", u["id"]),
    "_save_user_record": lambda u: record("save", u["id"]),
    "public_job": lambda job: {"id": job["id"],
                               "status": job.get("status")},
    "process_clip_job": types.SimpleNamespace(
        spawn=lambda job_id: record("spawn", job_id)),
    "_claim_worker_job": lambda job_id, kind: jobs.get(job_id),
    "_save_worker_job": lambda job: jobs.__setitem__(job["id"], job) or True,
    "stamp_content_hash": lambda *a: None,
    "classify_job_output": lambda *a: None,
    "require_user": lambda req, sess="": {"id": "u1"},
    "write_job_tombstone": tombstone,
    "_note_daily_cap_deletion": lambda job: None,
    "_gallery_cache_clear": lambda job_id: None,
    "_delete_own_child_jobs": lambda job: [],
    "_unlink_job_files": lambda job_id, job=None: (
        record("unlink", (job_id, copy.deepcopy(job))) and []),
}
# The real field lists, straight from their assignments.
for node in TREE.body:
    if isinstance(node, ast.Assign) and len(node.targets) == 1 \
            and isinstance(node.targets[0], ast.Name) \
            and node.targets[0].id in (
                "_COMMON_CREATE_FIELDS", "_CLIP_CREATE_FIELDS",
                "_CLIP_QUOTE_FIELDS"):
        exec(ast.get_source_segment(SRC, node), ns)  # noqa: S102
for name in ("_unknown_create_fields", "_unknown_fields_detail",
             "_refuse_unknown_fields", "_clean_clip_options",
             "_unpublish_clip_children", "_clip_release_hold",
             "_clip_settle", "_clip_link_length_changed",
             "create_clip_core", "process_clip_job", "delete_job",
             "reap_retained_uploads"):
    src = func_src(name)
    src = src.replace('Path("/data/files")', f'Path({str(tmp / "files")!r})')
    src = src.replace('Path("/data/clip-work")',
                      f'Path({str(tmp / "work")!r})')
    src = src.replace('Path("/data/clip-models")',
                      f'Path({str(tmp / "models")!r})')
    src = src.replace('Path("/platform/clip_fonts")',
                      f'Path({str(tmp / "fonts")!r})')
    exec(src, ns)  # noqa: S102
# Create spawns the worker this check also runs direct.
ns["process_clip_job"].spawn = lambda job_id: record("spawn", job_id)


def reset():
    jobs.clear(); meta.clear(); users.clear(); indexes.clear()
    held_ids.clear()
    tombstone_hook[0] = None
    probe_state.update(duration=120.0, title="Talk")
    for value in calls.values():
        value.clear()
    meta["freecount:total"] = 0


def account(**extra):
    user = {"id": "u1", "plan": "paid", "paid": True,
            "verified": True, "balance_cents": 1000,
            "cost_settled_cents": 0.0, "free_jobs_total": 0}
    user.update(extra)
    users["id:u1"] = user
    return user


def dead(exc, status, detail):
    return (getattr(exc, "status_code", None) == status
            and getattr(exc, "detail", None) == detail)


LINK = {"url": "https://x.test/v", "clip_count": 3,
        "length": "medium", "caption_style": "none",
        "layout": "blur"}

check("quoted_source_minutes" in ns["_CLIP_CREATE_FIELDS"]
      and "quoted_source_minutes" not in ns["_CLIP_QUOTE_FIELDS"]
      and "quoted_source_seconds" in ns["_CLIP_CREATE_FIELDS"]
      and "quoted_source_seconds" not in ns["_CLIP_QUOTE_FIELDS"]
      and "duration_seconds" in ns["_CLIP_QUOTE_FIELDS"]
      and "duration_seconds" not in ns["_CLIP_CREATE_FIELDS"],
      "the Clip field lists moved")

# -- create, a link that changed since the displayed quote ------------------
for extra, quoted, duration, label in (
        ({}, 2, 150.0, "paid longer"),
        ({"plan": "free", "paid": False, "balance_cents": 0},
         3, 60.0, "free shorter")):
    reset()
    user = account(**extra)
    before = copy.deepcopy(user)
    probe_state["duration"] = duration
    exc = refused(lambda: ns["create_clip_core"](
        user, {**LINK, "quoted_source_minutes": quoted}, "127.0.0.1"))
    check(dead(exc, 409, CHANGED) and len(calls["probe"]) == 1,
          f"a {label} link did not refuse on the server probe: {exc!r}")
    check(not jobs and not calls["ceiling"] and not calls["reload"]
          and not calls["reserve"] and not calls["save"]
          and not calls["spawn"] and user == before
          and meta["freecount:total"] == 0,
          f"a {label} link touched money or a free place: {calls}")

# The same minutes run at the server probe price. No quoted
# minutes is the retry and older caller shape, unchanged.
reset()
user = account()
probe_state["duration"] = 150.0
made = ns["create_clip_core"](
    user, {**LINK, "quoted_source_minutes": 3}, "127.0.0.1")
job = next(iter(jobs.values()))
quote = pricing.clip_quote(150.0)
check(made.status_code == 202 and job["source_minutes"] == 3
      and job["duration_seconds"] == 150.0
      and job["hold_amount"] == quote["balance_charge_cents"]
      and user["balance_cents"] == 1000 - quote["balance_charge_cents"]
      and calls["spawn"] == [job["id"]],
      f"the same quoted minutes moved: {job}")
for body in (dict(LINK), {**LINK, "quoted_source_minutes": None}):
    reset()
    user = account()
    probe_state["duration"] = 600.0
    ns["create_clip_core"](user, body, "127.0.0.1")
    check(next(iter(jobs.values()))["source_minutes"] == 10,
          "a create with no displayed quote broke")

# More than five seconds of drift is a changed link even
# inside the same billed minute, paid and free alike, and
# nothing touches the ceiling, a reload, a hold, a free
# place, a job, or a spawn. Five seconds exactly still runs.
for extra, label in (
        ({}, "paid"),
        ({"plan": "free", "paid": False, "balance_cents": 0},
         "free")):
    for quoted, duration in ((100.0, 105.01), (110.0, 104.99),
                             (61.0, 120.0)):
        reset()
        user = account(**extra)
        before = copy.deepcopy(user)
        probe_state["duration"] = duration
        exc = refused(lambda q=quoted: ns["create_clip_core"](
            user, {**LINK, "quoted_source_minutes": 2,
                   "quoted_source_seconds": q}, "127.0.0.1"))
        check(dead(exc, 409, CHANGED) and not jobs
              and not calls["ceiling"] and not calls["reload"]
              and not calls["reserve"] and not calls["save"]
              and not calls["spawn"] and user == before
              and meta["freecount:total"] == 0,
              f"a {label} link drifted past five seconds and ran "
              f"{quoted} {duration} {exc!r} {calls}")
for quoted, duration in ((100.0, 105.0), (110.0, 105.0),
                         (100.0, 100.0)):
    reset()
    user = account()
    probe_state["duration"] = duration
    made = ns["create_clip_core"](
        user, {**LINK, "quoted_source_minutes": 2,
               "quoted_source_seconds": quoted}, "127.0.0.1")
    check(made.status_code == 202
          and next(iter(jobs.values()))["duration_seconds"]
          == duration,
          f"five seconds or less refused {quoted} {duration}")
# Seconds alone guard the drift, and a price move inside
# five seconds still refuses on the billed minutes.
reset()
user = account()
probe_state["duration"] = 120.0
exc = refused(lambda: ns["create_clip_core"](
    user, {**LINK, "quoted_source_seconds": 61.0}, "127.0.0.1"))
check(dead(exc, 409, CHANGED) and not jobs,
      "quoted seconds alone did not guard the link")
reset()
user = account()
probe_state["duration"] = 65.0
exc = refused(lambda: ns["create_clip_core"](
    user, {**LINK, "quoted_source_minutes": 1,
           "quoted_source_seconds": 60.0}, "127.0.0.1"))
check(dead(exc, 409, CHANGED) and not jobs,
      "a billed minute move inside five seconds ran")

# Bad shapes refuse before a probe. An upload takes no quoted
# minutes, and agents stay upload only.
for value in (True, 0, 181, 1.5, "2", [2], ""):
    reset()
    user = account()
    exc = refused(lambda v=value: ns["create_clip_core"](
        user, {**LINK, "quoted_source_minutes": v}, "127.0.0.1"))
    check(getattr(exc, "status_code", None) == 422
          and "quoted_source_minutes must be a whole number"
          in str(getattr(exc, "detail", ""))
          and not calls["probe"] and not jobs,
          f"quoted minutes {value!r} rode or probed: {exc!r}")
reset()
user = account()
exc = refused(lambda: ns["create_clip_core"](
    user, {"upload_id": "up1", "quoted_source_minutes": 2},
    "127.0.0.1"))
check(dead(exc, 422, "quoted_source_minutes belongs to a link. "
                     "Leave it out beside an upload")
      and not calls["fact"] and not jobs,
      "an upload took quoted link minutes")
for value in (True, 0, -1, 10801, "100", [100], "",
              float("inf"), float("nan")):
    reset()
    user = account()
    exc = refused(lambda v=value: ns["create_clip_core"](
        user, {**LINK, "quoted_source_seconds": v}, "127.0.0.1"))
    check(getattr(exc, "status_code", None) == 422
          and "quoted_source_seconds must be in the clipping limit"
          == str(getattr(exc, "detail", ""))
          and not calls["probe"] and not jobs,
          f"quoted seconds {value!r} rode or probed: {exc!r}")
reset()
user = account()
exc = refused(lambda: ns["create_clip_core"](
    user, {"upload_id": "up1", "quoted_source_seconds": 100},
    "127.0.0.1"))
check(dead(exc, 422, "quoted_source_seconds belongs to a link. "
                     "Leave it out beside an upload")
      and not calls["fact"] and not jobs,
      "an upload took quoted link seconds")
ns["create_clip_core"](user, {"upload_id": "up1"}, "127.0.0.1",
                       upload_only=True)
check(next(iter(jobs.values()))["upload_path"],
      "a plain agent upload broke")
reset()
user = account()
exc = refused(lambda: ns["create_clip_core"](
    user, {**LINK, "quoted_source_minutes": 2}, "127.0.0.1",
    upload_only=True))
check(dead(exc, 422, "upload your video first. Links stay on the website")
      and not calls["probe"], "an agent link reached the probe")

# -- worker, the downloaded link against the hold ----------------------------
changed = ns["_clip_link_length_changed"]
for stored, minutes, duration, want in (
        (120, 2, 180, True), (180, 3, 60, True),
        (61, 2, 120, False), (60, 1, 65, False),
        (61, 2, 56, False), (60, 1, 66, True),
        (61, 2, 55, True)):
    check(changed({"duration_seconds": stored,
                   "source_minutes": minutes}, duration) is want,
          f"the worker length call moved: {stored} {minutes} {duration}")
for job in ({}, {"duration_seconds": 60}, {"source_minutes": 1},
            {"duration_seconds": "x", "source_minutes": 1},
            {"duration_seconds": 60, "source_minutes": True}):
    check(changed(job, 600) is False,
          f"a record without both facts was held to them: {job}")


def worker_job(**extra):
    job = {"id": "j1", "user_id": "u1", "kind": "clip_job",
           "status": "queued", "source_url": "https://clean.test/v",
           "upload_path": None, "source_title": "Talk",
           "duration_seconds": 120.0, "source_minutes": 2,
           "clip_count": 3, "length": "medium",
           "caption_style": "none", "layout": "blur",
           "hold_kind": "balance", "hold_amount": 10,
           "free_tier": False, "plan_at_job": "paid",
           "clip_ids": []}
    job.update(extra)
    jobs["j1"] = job
    return job


# Longer and shorter downloads fail before any processing and
# refund through the plain failure path, money and free alike.
reset()
user = account(balance_cents=990)
worker_job()
probe_state["duration"] = 180.0
ns["process_clip_job"]("j1")
check(jobs["j1"]["status"] == "error"
      and jobs["j1"]["error"] == "clipping failed, nothing was charged"
      and jobs["j1"]["hold_released"]
      and jobs["j1"]["duration_seconds"] == 120.0
      and user["balance_cents"] == 1000 and len(jobs) == 1
      and not calls["extract"] and not calls["render"],
      f"a longer download ran or kept the hold: {jobs['j1']}")
reset()
user = account(plan="free", paid=False, balance_cents=0,
               free_jobs_total=1,
               usage={"period": "2026-12", "free_jobs": 1})
meta["freecount:total"] = 1
worker_job(duration_seconds=180.0, source_minutes=3,
           hold_kind="free", hold_amount=0, free_tier=True)
probe_state["duration"] = 60.0
ns["process_clip_job"]("j1")
check(jobs["j1"]["status"] == "error"
      and jobs["j1"]["generation_restored"]
      and user["free_jobs_total"] == 0
      and meta["freecount:total"] == 0 and not calls["extract"],
      "a shorter download kept the free place")

# Same billed minutes, five seconds across a minute line, an
# older record, and pinned upload bytes all run. The hold is
# never repriced.
for extra, duration, label in (
        ({"duration_seconds": 61.0}, 120.0, "same minutes"),
        ({"duration_seconds": 60.0, "source_minutes": 1,
          "hold_amount": 5}, 65.0, "boundary drift"),
        ({"duration_seconds": None, "source_minutes": None},
         600.0, "older record")):
    reset()
    user = account(balance_cents=990)
    job = worker_job(**extra)
    probe_state["duration"] = duration
    ns["process_clip_job"]("j1")
    check(jobs["j1"]["status"] == "done" and len(jobs) == 2
          and jobs["j1"]["duration_seconds"] == duration
          and jobs["j1"]["source_minutes"] == job["source_minutes"]
          and jobs["j1"]["charged_cents"] == job["hold_amount"],
          f"the worker {label} case moved: {jobs['j1']}")
reset()
user = account(balance_cents=995)
source = tmp / "pinned.mp4"
source.write_bytes(b"local-video")
worker_job(upload_path=str(source), source_url=None,
           duration_seconds=60.0, source_minutes=1, hold_amount=5)
probe_state["duration"] = 600.0
ns["process_clip_job"]("j1")
check(jobs["j1"]["status"] == "done"
      and jobs["j1"]["charged_cents"] == 5,
      "an upload took the link length check")

# -- delete, the shared source call made again under the lock ----------------
def stored_job(job_id, path, **extra):
    job = {"id": job_id, "user_id": "u1", "kind": "clip_job",
           "status": "done", "content_sha256": "x",
           "upload_path": path}
    job.update(extra)
    jobs[job_id] = job
    indexes.setdefault("u1", {"ids": []})["ids"].append([job_id, 0])
    return job


reset()
account()
stored_job("j1", "/data/clip-sources/a.mp4")
tombstone_hook[0] = lambda job: stored_job(
    "j2", "/data/clip-sources/a.mp4", status="queued")
check(ns["delete_job"]("j1", object(), "") == {"status": "deleted"}
      and "j2" in jobs and calls["unlink"][0][1]["upload_path"] is None,
      f"a retry landed in flight lost its source: {calls['unlink']}")
reset()
account()
stored_job("j1", "/data/clip-sources/a.mp4")
ns["delete_job"]("j1", object(), "")
check(calls["unlink"][0][1]["upload_path"]
      == "/data/clip-sources/a.mp4",
      "an unshared source stayed behind")
reset()
account()
stored_job("j1", "/data/clip-sources/a.mp4")
stored_job("j2", "/data/clip-sources/a.mp4")

def fresh_path(job):
    jobs["j1"] = {**jobs["j1"],
                  "upload_path": "/data/clip-sources/b.mp4"}


tombstone_hook[0] = fresh_path
ns["delete_job"]("j1", object(), "")
check(calls["unlink"][0][1]["upload_path"]
      == "/data/clip-sources/b.mp4",
      "delete read the stale record, not the fresh one")

# -- reaper, both lives and a verified unlink --------------------------------
reset()
account()
now = 4_000_000.0
week = 8 * 24 * 3600
files = {}
for name in ("queued", "running", "held", "done", "alone",
             "grace", "young"):
    files[name] = tmp / f"reap-{name}.mp4"
    files[name].write_bytes(b"x")
    age = 7200 if name == "grace" else 60 if name == "young" else week
    meta[f"clipupload:{name}"] = {
        "user_id": "u1", "path": str(files[name]),
        "created_at": now - age}
stored_job("queued", str(files["queued"]), status="queued")
stored_job("running", str(files["running"]), status="running")
stored_job("held", str(files["held"]))
stored_job("done", str(files["done"]))
stored_job("grace", str(files["grace"]))
held_ids.add("held")
folder = tmp / "reap-folder"
folder.mkdir(exist_ok=True)
meta["clipupload:folder"] = {"user_id": "u1", "path": str(folder),
                             "created_at": now - week}
meta["clipupload:missing"] = {
    "user_id": "u1", "path": str(tmp / "reap-missing.mp4"),
    "created_at": now - week}
removed = ns["reap_retained_uploads"](now=now)
check(sorted(removed) == ["clipupload:alone", "clipupload:done",
                           "clipupload:grace", "clipupload:missing"],
      f"the reaper lives moved: {removed}")
check(all(files[name].exists()
          and meta[f"clipupload:{name}"]["path"] == str(files[name])
          for name in ("queued", "running", "held", "young")),
      "the reaper took a live, held, or young source")
check(all(not files[name].exists()
          and meta[f"clipupload:{name}"]["path"] is None
          for name in ("done", "alone", "grace"))
      and meta["clipupload:missing"]["path"] is None,
      "a reaped source kept its file or record")
check(folder.exists()
      and meta["clipupload:folder"]["path"] == str(folder),
      "a failed unlink nulled the record anyway")

# -- frontend, the exact sliced Clip block ------------------------------------
start = SRC.index("let clipPick = null;")
clip_block = SRC[start:SRC.index("\n// ---- Clone ----", start)]
check("payload.quoted_source_minutes = pick.quote.source_minutes"
      in clip_block, "the studio dropped the quoted minutes")
check("payload.quoted_source_seconds = pick.quote.duration_seconds"
      in clip_block, "the studio dropped the quoted seconds")

if shutil.which("node"):
    script = r"""
const els = new Map();
function $(id) {
  if (!els.has(id)) els.set(id, { id, style: {}, files: [], value: '',
    textContent: '', className: '', disabled: false,
    addEventListener(ev, fn) { this['on' + ev] = fn; } });
  return els.get(id);
}
let calls = [], jobsLoaded = 0, botN = 0;
let apiFn = null, uploadFn = null;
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
async function botFields(id) { return { challenge_id: 'bot' + (++botN) }; }
const MF_UPLOAD_SLOTS = { clip: { store: 'mf-clip-upload' } };
function mfClearUpload(store) {}
function mfDeadUpload(slot, e) {
  return slot === 'clip' && e && e.status === 404
    && e.message === 'unknown upload';
}
""" + clip_block + r"""
const seen = path => calls.filter(c => c[0] === 'api' && c[1] === path);
function boom(words, status) { const e = new Error(words);
  e.status = status; return e; }
function reset() {
  clipPick = null; calls = []; jobsLoaded = 0; botN = 0;
  for (const el of els.values()) { el.files = []; el.value = '';
    el.textContent = ''; el.disabled = false; }
  $('clip-count').value = '3'; $('clip-length').value = 'medium';
  $('clip-style').value = 'none'; $('clip-layout').value = 'blur';
}
function typeLink(url) { $('clip-url').value = url; $('clip-url').oninput(); }
(async () => {
  const bad = [];
  const want = (c, m) => { if (!c) bad.push(m); };

  // A changed link is priced again on the same pick. No job
  // starts until another tap, and that tap names the new
  // minutes the customer can now see.
  reset();
  let quotes = 0;
  apiFn = (path, body) => {
    if (path.endsWith('/quote')) {
      quotes++;
      return quotes === 1
        ? { method: 'balance', source_minutes: 2,
            duration_seconds: 100.5,
            balance_charge_cents: 1000, title: 'Talk' }
        : { method: 'balance', source_minutes: 3,
            duration_seconds: 150.25,
            balance_charge_cents: 1500, title: 'Talk' };
    }
    if (body.quoted_source_minutes === 2)
      throw boom('that video changed length. Check the new price and try again.', 409);
    return { id: 'j1' };
  };
  typeLink('https://x.test/v');
  await $('clip-url').onchange();
  await $('make-clips').onclick();
  want(seen('/api/clips/quote').length === 2
       && seen('/api/clips').length === 1
       && seen('/api/clips')[0][2].quoted_source_minutes === 2
       && seen('/api/clips')[0][2].quoted_source_seconds === 100.5
       && seen('/api/clips')[0][2].url === 'https://x.test/v'
       && jobsLoaded === 0
       && $('clip-charge').textContent.includes('3 minutes')
       && $('clip-charge').textContent.includes('$15.00')
       && $('clip-msg').textContent === 'That video changed length. Check the new price, then tap Make clips again.',
       'a changed link was not requoted for another tap');
  await $('make-clips').onclick();
  want(seen('/api/clips').length === 2
       && seen('/api/clips')[1][2].quoted_source_minutes === 3
       && seen('/api/clips')[1][2].quoted_source_seconds === 150.25
       && seen('/api/clips/quote').length === 2
       && jobsLoaded === 1,
       'the next tap did not name the new minutes');

  // Any other 409 stays its own answer, with no requote.
  reset();
  apiFn = path => {
    if (path.endsWith('/quote'))
      return { method: 'balance', source_minutes: 2,
               balance_charge_cents: 1000, title: 'Talk' };
    throw boom('that attempt may still be running. Check your library before trying again.', 409);
  };
  typeLink('https://x.test/v');
  await $('clip-url').onchange();
  await $('make-clips').onclick();
  want(seen('/api/clips/quote').length === 1
       && seen('/api/clips').length === 1 && jobsLoaded === 0
       && $('clip-msg').textContent.includes('may still be running'),
       'another 409 requoted the link');

  // A requote that fails starts nothing.
  reset();
  quotes = 0;
  apiFn = path => {
    if (path.endsWith('/quote')) {
      if (++quotes > 1) throw boom('that link is dead', 502);
      return { method: 'balance', source_minutes: 2,
               balance_charge_cents: 1000, title: 'Talk' };
    }
    throw boom('that video changed length. Check the new price and try again.', 409);
  };
  typeLink('https://x.test/v');
  await $('clip-url').onchange();
  await $('make-clips').onclick();
  want(seen('/api/clips').length === 1 && jobsLoaded === 0
       && !clipPick.quote
       && $('clip-msg').textContent === 'that link is dead',
       'a failed requote still created');

  // An upload names no quoted link minutes.
  reset();
  uploadFn = () => ({ upload_id: 'up1', method: 'balance',
    source_minutes: 2, duration_seconds: 100.5,
    balance_charge_cents: 1000 });
  apiFn = () => ({ id: 'j1' });
  $('clip-file').files = [{ name: 'talk.mp4' }];
  await $('clip-file').onchange();
  await $('make-clips').onclick();
  want(seen('/api/clips')[0][2].upload_id === 'up1'
       && !('quoted_source_minutes' in seen('/api/clips')[0][2])
       && !('quoted_source_seconds' in seen('/api/clips')[0][2]),
       'an upload carried quoted link facts');

  if (bad.length) { console.log('BAD ' + JSON.stringify(bad)); process.exit(1); }
  console.log('node clip changed link ok');
})();
"""
    out = subprocess.run(["node", "-e", script],
                         capture_output=True, text=True)
    check(out.returncode == 0,
          f"node Clip block: {out.stdout} {out.stderr}")
else:
    failures.append("node is missing, the frontend went unrun")

shutil.rmtree(tmp, ignore_errors=True)
if failures:
    print("FAIL check_clip_link_and_upload_lifecycle")
    for failure in failures:
        print(" -", failure)
    sys.exit(1)
print("PASS check_clip_link_and_upload_lifecycle")
