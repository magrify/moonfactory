#!/usr/bin/env python3
"""Website and raw API create idempotency and unknown fields.

The shared helper, field lists, and template cleaner are
extracted by AST and run against fakes. The real MCP module
checks its outer schemas. The sliced studio api block runs
in node when node exists. No network, Modal, provider,
generation, render, upload to a service, or spend.

Run:  python3 scratch/check_create_idempotency_unknown_fields.py
"""
import ast
import hashlib
import json
import re
import shutil
import subprocess
import sys
import textwrap
import threading
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))
import mcp_server  # noqa: E402

SRC = (ROOT / "platform" / "app.py").read_text()
MCP_SRC = (ROOT / "platform" / "mcp_server.py").read_text()
TREE = ast.parse(SRC)
failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)


def _funcs(name):
    return [node for node in ast.walk(TREE)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name == name]


def func_src(name):
    found = _funcs(name)
    assert found, name
    return textwrap.dedent(ast.get_source_segment(SRC, found[0]))


def endpoint_src(name):
    # Agent cores share some endpoint names. The endpoint is
    # the async one, the agent wrapper the plain one.
    found = [n for n in _funcs(name)
             if isinstance(n, ast.AsyncFunctionDef)]
    assert found, name
    return textwrap.dedent(ast.get_source_segment(SRC, found[0]))


def plain_src(name):
    found = [n for n in _funcs(name)
             if not isinstance(n, ast.AsyncFunctionDef)]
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


jobs, meta, locks = {}, {}, {}
clock = [4_000_000.0]
ns = {
    "jobs": jobs, "meta": meta, "json": json, "hashlib": hashlib,
    "re": re, "HTTPException": HTTPException,
    "JSONResponse": JSONResponse,
    "_user_lock": lambda uid: locks.setdefault(uid, threading.RLock()),
    "_now": lambda: clock[0],
    "public_job": lambda job: {"id": job["id"],
                               "status": job.get("status")},
    "HF_TEMPLATES": {
        "chart": {"fields": ("title", "data")},
        "explainer": {"fields": ("headline", "points")}},
    "_HF_FIELD_LIMITS": {"title": 90, "headline": 90},
    "_hf_clean_lines": lambda raw: raw,
    "_hf_clean_points": lambda raw: raw,
    "_hf_clean_words": lambda raw: raw,
    "hf_parse_chart_data": lambda raw: [("A", 1.0), ("B", 2.0)],
    "HF_SFX_TEMPLATES": (), "HF_EXPLAINER_TEMPLATES": (),
}
# The real field lists, straight from their assignments.
wanted = set()
for node in TREE.body:
    if isinstance(node, ast.Assign) and len(node.targets) == 1 \
            and isinstance(node.targets[0], ast.Name) \
            and (node.targets[0].id.endswith("_CREATE_FIELDS")
                 or node.targets[0].id in (
                     "_COMMON_CREATE_FIELDS", "_CLIP_QUOTE_FIELDS",
                     "_CLONE_INGEST_FIELDS", "_CLONE_HOOK_FIELDS",
                     "_CLONE_CHARACTER_FIELDS")):
        wanted.add(node.targets[0].id)
        exec(ast.get_source_segment(SRC, node), ns)  # noqa: S102
check(len(wanted) == 14, f"field lists moved: {sorted(wanted)}")
for name in ("_unknown_create_fields", "_unknown_fields_detail",
             "_refuse_unknown_fields", "_idempotent_create",
             "hf_clean_fields"):
    exec(func_src(name), ns)  # noqa: S102
idem = ns["_idempotent_create"]
refuse = ns["_refuse_unknown_fields"]
U = {"id": "u1"}

# -- helper: no key, bad keys -------------------------------------------
calls = []
body = {"prompt": "plain"}
check(idem(U, "video", body, lambda: calls.append(1) or "made") == "made"
      and calls == [1] and body == {"prompt": "plain"} and not meta,
      "no key changed the old path")
for bad in ("short", "x" * 129, 12345678, True):
    exc = refused(lambda bad=bad: idem(
        U, "video", {"idempotency_key": bad},
        lambda: calls.append(1)))
    check(getattr(exc, "status_code", None) == 422 and calls == [1],
          f"bad key accepted: {bad!r}")

# -- replay, fresh bot and token, current job, no secrets ---------------
made = []


def make(job_id="j1", status="running"):
    def create():
        made.append(job_id)
        jobs[job_id] = {"id": job_id, "user_id": "u1",
                        "status": status}
        return {"job_id": job_id, "status": status}
    return create


secret_body = {
    "prompt": "SECRET PROMPT WORDS",
    "start_image_png_b64": "U0VDUkVULUJBU0U2NA==",
    "image_quote_token": "SECRET-TOKEN-1",
    "turnstile_token": "bot-1", "challenge_id": "c1",
    "idempotency_key": "raw-attempt-key-1"}
first = idem(U, "video", dict(secret_body), make())
jobs["j1"]["status"] = "done"
again = idem(U, "video",
             {**secret_body, "turnstile_token": "bot-2",
              "challenge_id": "c2", "challenge_nonce": "n2",
              "image_quote_token": "SECRET-TOKEN-2"},
             make("j2"))
check(first["job_id"] == "j1" and made == ["j1"]
      and isinstance(again, JSONResponse)
      and again.status_code == 202
      and again.content == {"id": "j1", "status": "done",
                            "job_id": "j1",
                            "idempotent_replay": True},
      f"fresh bot or token made new work: {again!r} {made}")
records = json.dumps(meta)
for secret in ("SECRET PROMPT", "U0VDUkVULUJBU0U2NA==",
               "SECRET-TOKEN", "raw-attempt-key-1", "bot-1"):
    check(secret not in records, f"record kept {secret}")
check(all(set(v) == {"fingerprint", "status", "job_id", "expires"}
          for v in meta.values()),
      f"record shape grew: {meta}")
check(all(k.startswith("createidem:u1:") and len(k.rsplit(':', 1)[1]) == 64
          for k in meta), f"store key shape moved: {list(meta)}")

# Same key, different body refuses. Another kind is its own attempt.
exc = refused(lambda: idem(
    U, "video", {**secret_body, "prompt": "other"}, make("j3")))
check(getattr(exc, "status_code", None) == 409 and made == ["j1"],
      "different body under one key was accepted")
other_kind = idem(U, "image", dict(secret_body), make("j4"))
check(other_kind["job_id"] == "j4" and made == ["j1", "j4"],
      "one key across kinds collided")

# Another account is its own attempt, and a record never
# replays a job the account does not own.
def make_other():
    jobs["j5"] = {"id": "j5", "user_id": "u2", "status": "running"}
    return {"id": "j5"}


check(idem({"id": "u2"}, "video", dict(secret_body),
           make_other)["id"] == "j5", "other user shared a claim")
jobs["j5"]["user_id"] = "u1"
exc = refused(lambda: idem({"id": "u2"}, "video",
                           dict(secret_body), make("j6")))
check(getattr(exc, "status_code", None) == 409,
      "a job another account owns replayed")

# -- answered release, crash unknown, running, missing id ---------------
def answered():
    raise HTTPException(status_code=422, detail="unknown fields promt")


exc = refused(lambda: idem(
    U, "clip", {"url": "x", "idempotency_key": "attempt-clip-1"},
    answered))
check(getattr(exc, "status_code", None) == 422
      and not any("clip" in k for k in meta)
      and len([k for k in meta if k.startswith("createidem:u1:")]) == 2,
      f"answered refusal kept its claim: {meta}")
check(idem(U, "clip", {"url": "x", "idempotency_key": "attempt-clip-1"},
           make("j7"))["job_id"] == "j7",
      "same key could not go again after an answered refusal")


def crash():
    raise RuntimeError("mid create")


exc = refused(lambda: idem(
    U, "short", {"script": "x", "idempotency_key": "attempt-short-1"},
    crash))
check(isinstance(exc, RuntimeError), "crash was swallowed")
exc = refused(lambda: idem(
    U, "short", {"script": "x", "idempotency_key": "attempt-short-1"},
    make("j8")))
check(getattr(exc, "status_code", None) == 409
      and "library" in exc.detail and "j8" not in jobs,
      "unknown attempt made the work twice")

nested = []


def reenter():
    nested.append(refused(lambda: idem(
        U, "drama", {"drama_id": "d1",
                     "idempotency_key": "attempt-drama-1"},
        make("j9"))))
    jobs["j10"] = {"id": "j10", "user_id": "u1", "status": "running"}
    return JSONResponse({"id": "j10"}, status_code=202)


out = idem(U, "drama",
           {"drama_id": "d1", "idempotency_key": "attempt-drama-1"},
           reenter)
check(getattr(nested[0], "status_code", None) == 409
      and "library" in nested[0].detail and "j9" not in jobs
      and out.status_code == 202,
      "running claim let a second create in")
replay = idem(U, "drama",
              {"drama_id": "d1", "idempotency_key": "attempt-drama-1"},
              make("j11"))
check(replay.content["job_id"] == "j10",
      "JSONResponse id was not read")

out = idem(U, "template",
           {"template": "title", "idempotency_key": "attempt-tpl-1"},
           lambda: {"status": "queued"})
check(out == {"status": "queued"}, "missing id changed the answer")
exc = refused(lambda: idem(
    U, "template",
    {"template": "title", "idempotency_key": "attempt-tpl-1"},
    make("j12")))
check(getattr(exc, "status_code", None) == 409,
      "missing id did not stay unknown")

# -- deleted and expired -------------------------------------------------
del jobs["j7"]
exc = refused(lambda: idem(
    U, "clip", {"url": "x", "idempotency_key": "attempt-clip-1"},
    make("j13")))
check(getattr(exc, "status_code", None) == 409 and "j13" not in jobs,
      "deleted job under a done key was remade")
clock[0] += 7 * 86400 + 1
check(idem(U, "clip", {"url": "x", "idempotency_key": "attempt-clip-1"},
           make("j13"))["job_id"] == "j13",
      "expired claim still blocked")

# -- legacy image record --------------------------------------------------
legacy_body = {"prompt": "portrait", "image_model": "m",
               "image_size": "1K"}
jobs["img-old"] = {"id": "img-old", "user_id": "u1", "status": "done"}
meta["imageidem:u1:" + hashlib.sha256(
    b"legacy-attempt-1").hexdigest()] = {
    "fingerprint": hashlib.sha256(json.dumps(
        legacy_body, sort_keys=True, default=str).encode()).hexdigest(),
    "job_id": "img-old", "expires": clock[0] + 86400}
out = idem(U, "image",
           {**legacy_body, "turnstile_token": "fresh",
            "idempotency_key": "legacy-attempt-1"}, make("img-new"))
check(isinstance(out, JSONResponse)
      and out.content["job_id"] == "img-old"
      and out.content["idempotent_replay"] and "img-new" not in jobs,
      "pre deploy portrait bought twice")
exc = refused(lambda: idem(
    U, "image", {**legacy_body, "prompt": "other",
                 "idempotency_key": "legacy-attempt-1"},
    make("img-new")))
check(getattr(exc, "status_code", None) == 409,
      "legacy key mismatch was accepted")

# -- unknown fields, every kind -------------------------------------------
BOT = {"challenge_id": "c", "challenge_nonce": "n",
       "turnstile_token": "t", "idempotency_key": "attempt-x-123"}
KINDS = {
    "_VIDEO_CREATE_FIELDS": {"model": "m", "prompt": "p",
                             "controls": {}, **BOT},
    "_IMAGE_CREATE_FIELDS": {"prompt": "p", "image_model": "m",
                             "image_quote_token": "q", **BOT},
    "_AUDIO_CREATE_FIELDS": {"audio_model": "m", "prompt": "p",
                             "lyrics": "l", "controls": {}, **BOT},
    "_CLIP_CREATE_FIELDS": {"upload_id": "u", "clip_count": 3, **BOT},
    "_CLIP_QUOTE_FIELDS": {"duration_seconds": 60, **BOT},
    "_ASSEMBLY_CREATE_FIELDS": {"job_ids": ["a", "b"], **BOT},
    "_SHORT_CREATE_FIELDS": {"script": "s", "beat_sync": True, **BOT},
    "_DRAMA_CREATE_FIELDS": {"drama_id": "d", "entities": {},
                             "shots": [], "captions": True, **BOT},
    "_CLONE_CREATE_FIELDS": {"source_job_id": "s",
                             "character_id": "c", "mode": "move",
                             **BOT},
    "_TEMPLATE_CREATE_FIELDS": {"template": "chart", "title": "t",
                                "data": "A, 1", "points": [], **BOT},
    "_CLONE_INGEST_FIELDS": {"upload_id": "u", **BOT},
    "_CLONE_HOOK_FIELDS": {"source_job_id": "s", **BOT},
    "_CLONE_CHARACTER_FIELDS": {"source_job_id": "s", "name": "Mia",
                                **BOT},
    "_COMMON_CREATE_FIELDS": dict(BOT),
}
for list_name, known in KINDS.items():
    check(refused(lambda k=known, n=list_name: refuse(k, ns[n]))
          is None, f"{list_name} refused a known body")
    exc = refused(lambda k=known, n=list_name: refuse(
        {**k, "promt": "typo"}, ns[n]))
    check(getattr(exc, "status_code", None) == 422
          and "promt" in exc.detail,
          f"{list_name} swallowed a typo: {exc!r}")
exc = refused(lambda: refuse(
    {f"bad{i}": 1 for i in range(12)}, ns["_COMMON_CREATE_FIELDS"]))
check(exc.detail.count("bad") == 8, f"detail not capped: {exc.detail}")
check("duration_seconds" not in ns["_CLIP_CREATE_FIELDS"]
      and "duration_seconds" in ns["_CLIP_QUOTE_FIELDS"],
      "clip duration list moved")

# Retry bodies, in the exact shapes retry and regenerate compose.
RETRY = {
    "_VIDEO_CREATE_FIELDS": {
        "lane": "draft", "prompt": "p", "camera_presets": [],
        "camera_look": {}, "camera_speed": None,
        "music_prompt": None, "speech_script": None,
        "speech_voice": None, "captions": False,
        "caption_style": None, "lower_third": None,
        "negative_prompt": None, "seed": None, "model": "m",
        "duration_seconds": 5, "resolution": "720p",
        "native_audio": True, "dynamic_range": None,
        "reference_video_seconds": 0, "reference_image_urls": [],
        "reference_video_urls": [], "reference_audio_urls": [],
        "segments": 1, "effect": None, "aspect_ratio": "9:16",
        "start_image_png_b64": None, "end_image_png_b64": None,
        "controls": {}, "retry_of": "j1",
        "clone_reference_audio_b64": "x",
        "clone_reference_text": "", **BOT},
    "_IMAGE_CREATE_FIELDS": {
        "prompt": "p", "image_model": "m", "image_size": "1K",
        "aspect_ratio": "9:16", "controls": {}, "retry_of": "j1",
        **BOT},
    "_CLIP_CREATE_FIELDS": {
        "clip_count": 3, "length": "medium",
        "caption_style": "none", "layout": "blur",
        "upload_id": "u", **BOT},
    "_TEMPLATE_CREATE_FIELDS": {
        "template": "chart", "title": "t", "data": "A, 1",
        "points": [["A", 1]], "color": "#6366f1", "gif": False,
        "upload_id": "u", **BOT},
    "_SHORT_CREATE_FIELDS": {
        "script": "s", "topic": "", "split": "auto", "voice": "v",
        "visuals": "stock", "style": "", "music": "none",
        "music_prompt": "", "caption_style": "x",
        "beat_sync": False, "draft_model": "",
        "clone_reference_audio_b64": "x",
        "clone_reference_text": "", **BOT},
    "_ASSEMBLY_CREATE_FIELDS": {"job_ids": ["a", "b"]},
}
for list_name, known in RETRY.items():
    check(refused(lambda k=known, n=list_name: refuse(k, ns[n]))
          is None, f"retry body refused by {list_name}")

# Chart cleaned fields carry data and points together. A typo
# dies inside the cleaner as its plain ValueError.
cleaned = ns["hf_clean_fields"](
    "chart", {"template": "chart", "title": "T", "data": "A, 1",
              "points": [["A", 1.0]], "color": "#6366f1",
              "gif": True, **BOT})
check(cleaned["data"] and cleaned["points"],
      f"chart data and points broke: {cleaned}")
exc = refused(lambda: ns["hf_clean_fields"](
    "chart", {"title": "T", "data": "A, 1", "titel": "x"}))
check(isinstance(exc, ValueError) and "titel" in str(exc),
      f"template typo swallowed: {exc!r}")

# Trusted Clone clone_mode pops. A public one is unknown.
core = func_src("create_job_core")
check("clone_mode" not in ns["_VIDEO_CREATE_FIELDS"]
      and 'if _trusted_job_fields:' in core
      and 'body.pop("clone_mode", None)' in core
      and core.index('body.pop("clone_mode", None)')
      < core.index("_refuse_unknown_fields(body, _VIDEO_CREATE_FIELDS)")
      < core.index('body["_char_verdict"] = _trusted_char_verdict'),
      "trusted clone_mode order moved")
exc = refused(lambda: refuse(
    {"prompt": "p", "clone_mode": "mix"}, ns["_VIDEO_CREATE_FIELDS"]))
check(getattr(exc, "status_code", None) == 422,
      "public clone_mode was accepted")
quote = func_src("quote_job_core")
check(quote.index('body.pop("_character_start", None)')
      < quote.index("_refuse_unknown_fields"),
      "video quote validates before its pop")

# -- MCP outer schemas -----------------------------------------------------
server = mcp_server.MoonfactoryMCP(
    {}, secret="s", store={}, base_url="https://moonfactory.test")
for name, args in (("get_balance", {"balence": 1}),
                   ("quote_video", {"request": {}, "promt": "x"}),
                   ("list_models", {"kind": "all", "qurey": "x"})):
    exc = refused(lambda n=name, a=args: server.call_tool(
        {"id": "u"}, n, a))
    check(isinstance(exc, mcp_server.InvalidParams)
          and "unknown fields" in str(exc),
          f"MCP outer typo swallowed for {name}: {exc!r}")
check(all(tool["inputSchema"]["additionalProperties"] is False
          for tool in mcp_server.TOOLS)
      and "_TOOL_PROPERTIES" in MCP_SRC
      and '_VIDEO_CREATE_FIELDS' not in MCP_SRC
      and '_IMAGE_CREATE_FIELDS' not in MCP_SRC,
      "MCP lists drifted from the schemas or cores")
exc = refused(lambda: server.call_tool({"id": "u"}, "nope", {}))
check(isinstance(exc, mcp_server.InvalidParams)
      and "unknown tool" in str(exc), "unknown tool answer moved")
exc = refused(lambda: server.call_tool({"id": "u"}, ["get_job"], {}))
check(isinstance(exc, mcp_server.InvalidParams),
      "a list tool name crashed the outer check")

# -- wiring pins -----------------------------------------------------------
WIRED = {
    "create_job": '"video"', "v1_create_job": '"video"',
    "create_image": '"image"', "v1_create_image": '"image"',
    "create_audio": '"audio"',
    "create_clip": '"clip"', "create_template": '"template"',
    "create_short": '"short"', "create_assembly": '"assembly"',
    "create_drama": '"drama"',
    "create_editclone_clone": '"clone"',
    "create_editclone_source": '"clone_ingest"',
    "create_editclone_hook": '"clone_hook"',
    "create_editclone_character": '"clone_character"',
    "regenerate": 'f"regenerate:{job_id}"',
}
for fname, kind in WIRED.items():
    src = endpoint_src(fname)
    check("_idempotent_create(" in src and kind in src,
          f"{fname} is not wired as {kind}")
check("public_job(create_assembly_core(" in endpoint_src("create_assembly"),
      "assembly closure shape moved")
clone = endpoint_src("create_editclone_clone")
check(clone.index("bot_check_ok(check_body")
      < clone.index("def _create():")
      < clone.index("_editclone_preflight_clone")
      < clone.index("_editclone_materialize_clone")
      < clone.index("create_job_core("),
      "clone checks or media order moved")
regen = endpoint_src("regenerate")
check(regen.index("def _create():") < regen.index("create_job_core(")
      and regen.index('child["free_retry"]') > regen.index("def _create():"),
      "regenerate refund left the claim")
for fname, fields in (
        # Dec 22, 2026: the field check lives in the image
        # quote's base core since the registry integration
        # wrapped quote_image_core.
        ("_quote_image_core_base", "_IMAGE_CREATE_FIELDS"),
        ("create_image_core", "_IMAGE_CREATE_FIELDS"),
        ("quote_audio_core", "_AUDIO_CREATE_FIELDS"),
        ("create_audio_core", "_AUDIO_CREATE_FIELDS"),
        ("quote_clip_core", "_CLIP_QUOTE_FIELDS"),
        ("quote_clip", "_CLIP_QUOTE_FIELDS"),
        ("create_clip_core", "_CLIP_CREATE_FIELDS"),
        ("_assembly_plan", "_ASSEMBLY_CREATE_FIELDS"),
        ("_clean_short_request", "_SHORT_CREATE_FIELDS"),
        ("create_drama_core", "_DRAMA_CREATE_FIELDS"),
        ("_editclone_clone_plan", "_CLONE_CREATE_FIELDS"),
        ("create_editclone_source", "_CLONE_INGEST_FIELDS"),
        ("create_editclone_hook", "_CLONE_HOOK_FIELDS"),
        ("create_editclone_character", "_CLONE_CHARACTER_FIELDS"),
        ("regenerate", "_COMMON_CREATE_FIELDS")):
    check(f"_refuse_unknown_fields(body, {fields})" in func_src(fname),
          f"{fname} lost its field check")
check("_create_image_idempotent" not in SRC,
      "old success only image wrapper is back")
check('"createidem:", "imageidem:"' in func_src("sweep_expired_meta")
      or ('"createidem:"' in func_src("sweep_expired_meta")
          and '"imageidem:"' in func_src("sweep_expired_meta")),
      "sweep lost attempt records")
for frag in ("idempotency_key", "replays the current job for 7 days",
             "different\nbody returns 409",
             "An unknown field returns 422"):
    check(frag in SRC, f"raw API docs lost {frag!r}")
# MCP and retry call cores direct. Uploads, draft, prompt help,
# resume, and retake stay outside this claim.
for fname in ("create_video", "create_image", "create_template",
              "create_assembly", "create_short", "create_clip",
              "create_clone", "retry_job"):
    src = (endpoint_src(fname) if fname == "retry_job"
           else plain_src(fname))
    check("_idempotent_create(" not in src,
          f"{fname} gained a second claim")
for fname in ("upload_clip_source", "upload_editclone_source",
              "upload_template_source", "create_drama_draft",
              "resume_drama"):
    check("_idempotent_create(" not in endpoint_src(fname),
          f"{fname} gained a create claim")

# -- frontend, the exact sliced library block ------------------------------
start = SRC.index("async function api(path, opts) {")
block = SRC[start:SRC.index("\n// Screen reader announcements", start)]
for frag in ("mfCreateAttempt", "MF_CREATE_PATHS", "mfCanonical",
             "mf-create-attempts", "crypto.subtle.digest",
             "attempt.clear()", "'/api/characters'",
             "parts[4] === 'regenerate'"):
    check(frag in block, f"sliced api block lost {frag}")
for path in ("/api/jobs", "/api/images", "/api/audio", "/api/clips", "/api/templates",
             "/api/shorts", "/api/assemblies", "/api/drama",
             "/api/editclone/ingest", "/api/editclone/hook",
             "/api/editclone/character", "/api/editclone/clone",
             "/api/characters"):
    check(f"'{path}'" in block, f"frontend path {path} missing")
check("let ecUploadCache = null;" in SRC
      and "ecUploadCache.uploadId" in SRC
      and "file.lastModified" in SRC,
      "clone upload cache missing")

if shutil.which("node"):
    script = """
let crypto = globalThis.crypto;
const store = new Map();
const localStorage = {
  getItem: k => store.has(k) ? store.get(k) : null,
  setItem: (k, v) => store.set(k, String(v)) };
let sent = [], answer = { ok: false, status: 503 };
async function fetch(path, opts) {
  sent.push({ path, opts });
  return { ok: answer.ok, status: answer.status,
           json: async () => ({}) };
}
""" + block + """
function post(body) { return { method: 'POST',
  headers: {'Content-Type': 'application/json'},
  body: JSON.stringify(body) }; }
function keyOf(i) { return JSON.parse(sent[i].opts.body).idempotency_key; }
(async () => {
  const bad = [];
  const want = (c, m) => { if (!c) bad.push(m); };
  // A failed create keeps its key across key order and fresh
  // bot and price tokens. Success forgets it.
  try { await api('/api/images', post({ prompt: 'p', controls: {b: 2, a: 1},
    turnstile_token: 'one', image_quote_token: 'q1' })); } catch (e) {}
  try { await api('/api/images', post({ image_quote_token: 'q2',
    controls: {a: 1, b: 2}, prompt: 'p', turnstile_token: 'two' })); }
  catch (e) {}
  want(keyOf(0) && keyOf(0) === keyOf(1), 'same work lost its key');
  want(!store.get('mf-create-attempts').includes('"p"'),
       'store kept the work');
  answer = { ok: true, status: 202 };
  await api('/api/images', post({ prompt: 'p', controls: {a: 1, b: 2} }));
  await api('/api/images', post({ prompt: 'p', controls: {a: 1, b: 2} }));
  want(keyOf(2) === keyOf(0) && keyOf(3) !== keyOf(0),
       'success did not clear only then');
  // Scope, covered and left alone.
  await api('/api/jobs/j1/regenerate', post({}));
  want(!!keyOf(4), 'regenerate not covered');
  for (const path of ['/api/jobs/quote', '/api/images/quote',
       '/api/clips/quote', '/api/drama/draft', '/api/jobs/j1/retry',
       '/api/clips/upload', '/api/editclone/clone/quote',
       '/api/characters/c1/images', '/api/drama/j1/resume']) {
    const at = sent.length;
    await api(path, post({ prompt: 'p' }));
    want(!keyOf(at), path + ' gained a key');
  }
  let at = sent.length;
  await api('/api/jobs', post({ prompt: 'p',
    idempotency_key: 'caller-key-123' }));
  want(keyOf(at) === 'caller-key-123', 'caller key replaced');
  at = sent.length;
  await api('/api/jobs');
  want(sent[at].opts === undefined, 'a read changed');
  // Expired mappings prune, and no digest route fails open
  // with a one off key.
  const map = JSON.parse(store.get('mf-create-attempts') || '{}');
  map.dead = { key: 'dead-key-123', expires: Date.now() - 1 };
  store.set('mf-create-attempts', JSON.stringify(map));
  await api('/api/shorts', post({ script: 's' }));
  want(!('dead' in JSON.parse(store.get('mf-create-attempts'))),
       'expired mapping kept');
  crypto = { randomUUID: () => 'one-off-key-123' };
  at = sent.length;
  await api('/api/templates', post({ template: 'title' }));
  want(keyOf(at) === 'one-off-key-123', 'no subtle did not fail open');
  if (bad.length) { console.error(bad.join('; ')); process.exit(1); }
  console.log('node ok');
})();
"""
    out = subprocess.run(["node", "-e", script], capture_output=True,
                         text=True, timeout=30)
    check(out.returncode == 0 and "node ok" in out.stdout,
          f"frontend node check failed: {out.stdout} {out.stderr}")

if failures:
    print("FAIL check_create_idempotency_unknown_fields")
    for failure in failures:
        print(" -", failure)
    sys.exit(1)
print("PASS check_create_idempotency_unknown_fields")
