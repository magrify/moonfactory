#!/usr/bin/env python3
"""Clone and character upload claims, pending reserves.

The server record checks, shared claim, four upload paths,
character plan, and reaper are extracted by AST and run
against fakes and a temp tree. The CLI runs against a fake
opener and a fake client. No network, Modal, provider,
generation, render, real upload, payment, or spend.

Run:  python3 scratch/check_clone_character_upload_claims.py
"""
import ast
import asyncio
import base64
import hashlib
import importlib.util
import itertools
import json
import shutil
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


_FUNCS = {}
for _n in ast.walk(TREE):
    if isinstance(_n, (ast.FunctionDef, ast.AsyncFunctionDef)):
        _FUNCS.setdefault(_n.name, _n)


_SRC_CACHE = {}


def func_src(name):
    assert name in _FUNCS, name
    if name not in _SRC_CACHE:
        _SRC_CACHE[name] = textwrap.dedent(
            ast.get_source_segment(SRC, _FUNCS[name]))
    return _SRC_CACHE[name]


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


def dead(exc, status, detail):
    return (getattr(exc, "status_code", None) == status
            and getattr(exc, "detail", None) == detail)


class UploadFile:
    def __init__(self, filename="SECRET-talk.mp4", data=b"x" * 10,
                 content_type="video/mp4", size=None, on_read=None):
        self.filename, self.data = filename, data
        self.content_type = content_type
        self.size = len(data) if size is None else size
        self.sent, self.on_read = False, on_read

    async def read(self, _n=-1):
        if self.on_read:
            self.on_read()
            self.on_read = None
        if self.sent:
            return b""
        self.sent = True
        return self.data


class Req:
    def __init__(self, user, key=""):
        self.user = user
        self.headers = {"idempotency-key": key} if key else {}


PNG = b"\x89PNG" + b"p" * 20
ROOT_TMP = Path(tempfile.mkdtemp())
_envs = itertools.count()


def make_env():
    """One fresh extracted server against its own temp tree."""
    tmp = ROOT_TMP / f"env{next(_envs)}"
    jobs, meta, users, locks, counts = {}, {}, {}, {}, {}
    clock, probes, validated, minted = [4_000_000.0], [], [], [0]
    seconds = [42.5]

    def rate(bucket, ident, limit, window=60):
        counts[(bucket, ident)] = counts.get((bucket, ident), 0) + 1
        return counts[(bucket, ident)] > limit

    def probe(path):
        probes.append(str(path))
        return {"duration": seconds[0]}

    def validate(encoded, _what):
        validated.append(encoded)
        if b"BAD" in base64.b64decode(encoded):
            raise ValueError("that picture could not be read")

    def gate(user, *_a):
        if user.get("suspended"):
            raise HTTPException(status_code=403, detail="suspended")

    class Volume:
        fail = False

        def commit(self):
            if self.fail:
                raise RuntimeError("volume died")

    volume = Volume()
    ns = {
        "jobs": jobs, "meta": meta, "users": users, "json": json,
        "hashlib": hashlib, "base64": base64, "Path": Path,
        "HTTPException": HTTPException, "UploadFile": UploadFile,
        "Request": object, "Cookie": lambda default="": default,
        "File": lambda *a, **k: None,
        "web": types.SimpleNamespace(
            post=lambda _p: (lambda f: f), get=lambda _p: (lambda f: f)),
        "_list_lock": lambda k: locks.setdefault(k, threading.RLock()),
        "_now": lambda: clock[0], "_rate_limited": rate,
        "is_paid": lambda u: u.get("paid", True),
        "data_volume": volume, "require_user": lambda req, s="": req.user,
        "enforce_prompt_gate": gate,
        "_validate_image_b64": validate,
        "clean_character_profile": lambda body: {
            "name": body.get("name") or "Mia", "description": "",
            "voice": "stock"},
        "_user_job_index": lambda uid: {"ids": []},
        "pysecrets": types.SimpleNamespace(token_hex=lambda n: (
            minted.__setitem__(0, minted[0] + 1)
            or f"up{minted[0]:014d}")),
        "pricing": types.SimpleNamespace(
            CLIP_MAX_UPLOAD_BYTES=2 * 1024 ** 3,
            CLIP_MAX_SOURCE_SECONDS=10800),
        "clipping": types.SimpleNamespace(probe=probe, probe_media=probe),
        "_clip_quote_for": lambda u, d: {"duration_seconds": d},
        "UPLOAD_RECORD_PREFIXES": (
            "templateupload:", "clipupload:", "ecupload:",
            "characterupload:"),
        "UPLOAD_TTL_SECONDS": 7 * 24 * 3600,
        "UPLOAD_CONSUMED_GRACE_SECONDS": 3600,
        "UPLOAD_CAP_FREE_BYTES": 1024 ** 3,
        "UPLOAD_CAP_PAID_BYTES": 4 * 1024 ** 3,
        "UPLOAD_QUOTA_DETAIL": "your saved uploads are full",
        "TEMPLATE_MAX_UPLOAD_BYTES": 200 * 1024 * 1024,
        "TEMPLATE_MAX_SOURCE_SECONDS": 60,
        "EDITCLONE_MAX_SOURCE_SECONDS": 600,
        "EDITCLONE_MAX_UPLOAD_BYTES": 1024 ** 3,
        "MAX_IMAGE_BYTES": 10 * 1024 * 1024,
        "MAX_CHARACTERS": 5, "MAX_CHARACTER_IMAGES": 10,
    }
    for name in ("_upload_bytes_retained", "_upload_quota_allows",
                 "_clip_upload_fact", "_template_upload_fact",
                 "_idempotent_upload", "_clip_upload_core",
                 "_template_upload_core", "_editclone_upload_rec",
                 "upload_editclone_source", "_character_upload_rec",
                 "_character_job_plan", "_character_upload_core",
                 "reap_retained_uploads"):
        src = func_src(name)
        for live, local in (("clip-sources", "clip"),
                            ("template-sources", "tpl"),
                            ("ec-sources", "ec"),
                            ("character-sources", "char")):
            src = src.replace(f'Path("/data/{live}")',
                              f'Path({str(tmp / local)!r})')
        exec(src, ns)  # noqa: S102
    return types.SimpleNamespace(
        ns=ns, tmp=tmp, meta=meta, clock=clock, counts=counts,
        probes=probes, validated=validated, seconds=seconds,
        volume=volume)


def user(**over):
    return {"id": "u1", "verified": True, "paid": True, **over}


def claim_key(scope, key, uid="u1"):
    return ("uploadidem:" + uid + ":" + hashlib.sha256(
        (scope + "\0" + key).encode()).hexdigest())


def records(env, prefix):
    return [k for k in env.meta if k.startswith(prefix)]


def clone(env, u, key="", file=None):
    return run(env.ns["upload_editclone_source"](
        Req(u, key), file or UploadFile()))


def photo(env, u, key="", file=None):
    return run(env.ns["_character_upload_core"](
        u, file or UploadFile("face.png", PNG, "image/png"),
        "127.0.0.1", key))


for live in ("clip-sources", "template-sources", "ec-sources",
             "character-sources"):
    check(f'Path("/data/{live}")' in SRC, f"the {live} root moved")

# -- Clone claim --------------------------------------------------------------
env, U = make_env(), user()
first = clone(env, U, "clone-attempt-1")
check(first == {"upload_id": first["upload_id"],
                "duration_seconds": 42.5}, f"clone answer: {first}")
claim = env.meta[claim_key("clone", "clone-attempt-1")]
check(set(claim) == {"fingerprint", "status", "upload_id",
                     "started_at", "expires"}
      and claim["status"] == "done"
      and "clone-attempt-1" not in json.dumps(claim)
      and "SECRET" not in json.dumps(claim),
      f"the clone claim shape moved: {claim}")
again = clone(env, U, "clone-attempt-1")
check(again == first and len(env.probes) == 1
      and len(list((env.tmp / "ec").iterdir())) == 1
      and len(records(env, "ecupload:")) == 1
      and env.ns["_upload_bytes_retained"]("u1") == 10
      and env.counts[("ecupload", "u1")] == 1,
      "a lost Clone answer stored, probed, charged, or paced again")
for other in (UploadFile(size=11), UploadFile(filename="other.mp4"),
              UploadFile(content_type="video/quicktime")):
    exc = refused(lambda o=other: clone(env, U, "clone-attempt-1", o))
    check(getattr(exc, "status_code", None) == 409,
          f"one clone key took different work: {exc!r}")
# Running with the record landed settles as done, no second copy.
key = claim_key("clone", "clone-attempt-1")
env.meta[key] = {**env.meta[key], "status": "running"}
check(clone(env, U, "clone-attempt-1") == first
      and env.meta[key]["status"] == "done" and len(env.probes) == 1,
      "a landed running clone claim stored again")
# Done but reaped answers the death plainly.
env.meta[f"ecupload:{first['upload_id']}"] = {
    "user_id": "u1", "path": None, "reaped": True,
    "created_at": env.clock[0]}
check(dead(refused(lambda: clone(env, U, "clone-attempt-1")),
           404, "unknown upload") and len(env.probes) == 1,
      "a reaped clone claim replayed or stored again")

env = make_env()
a, b = clone(env, U), clone(env, U)
check(a["upload_id"] != b["upload_id"]
      and not records(env, "uploadidem:"),
      "an unkeyed clone upload gained a claim or a dedup")
for label, bad_user, detail in (
        ("unverified", user(verified=False),
         "verify your email before creating"),
        ("unpaid", user(paid=False), "Clone is a paid feature")):
    env = make_env()
    exc = refused(lambda u=bad_user: clone(env, u, "clone-gate-1"))
    check(dead(exc, 403, detail) and not env.meta and not env.counts,
          f"the clone {label} gate moved behind the claim")

# Answered refusals release, pace included. The pending
# reserve of the length refusal stays, holding no quota.
env = make_env()
env.counts[("ecupload", "u1")] = 6
check(dead(refused(lambda: clone(env, U, "clone-attempt-2")),
           429, "too many uploads, slow down")
      and claim_key("clone", "clone-attempt-2") not in env.meta
      and not records(env, "ecupload:"),
      "an answered clone pace refusal kept its claim or reserved")
env.counts[("ecupload", "u1")] = 0
env.seconds[0] = 601
check(getattr(refused(lambda: clone(env, U, "clone-attempt-2")),
              "status_code", None) == 422
      and claim_key("clone", "clone-attempt-2") not in env.meta
      and len(records(env, "ecupload:")) == 1
      and env.ns["_upload_bytes_retained"]("u1") == 0,
      "a clone length refusal kept its claim or lost its reserve")
env.seconds[0] = 42.5
check(clone(env, U, "clone-attempt-2")["upload_id"],
      "a released clone key never went again")

# An unknown crash keeps the claim running on its pending
# reserve. Recent is a 409, stale takes over under a fresh
# id, and the old reserve still knows the old file.
env = make_env()
env.volume.fail = True
exc = refused(lambda: clone(env, U, "clone-attempt-3"))
env.volume.fail = False
crashed = env.meta[claim_key("clone", "clone-attempt-3")]
pending = env.meta[f"ecupload:{crashed['upload_id']}"]
check(isinstance(exc, RuntimeError) and crashed["status"] == "running"
      and set(pending) == {"user_id", "path", "bytes", "created_at"}
      and pending["bytes"] == 0 and Path(pending["path"]).is_file(),
      f"a clone crash lost its claim or reserve: {pending}")
check(dead(refused(lambda: clone(env, U, "clone-attempt-3")), 409,
           "that upload may still be running. Try again in a moment."),
      "a recent running clone claim stored again")
env.clock[0] += 20 * 60 + 1
took = clone(env, U, "clone-attempt-3")
check(took["upload_id"] != crashed["upload_id"]
      and f"ecupload:{crashed['upload_id']}" in env.meta
      and env.meta[claim_key("clone", "clone-attempt-3")]["status"]
      == "done", "the stale clone takeover moved")

# -- character claim ----------------------------------------------------------
env = make_env()
first = photo(env, U, "char-attempt-1")
check(first["bytes"] == len(PNG) and first["format"] == "png"
      and first["sha256"] == hashlib.sha256(PNG).hexdigest()
      and set(first) == {"upload_id", "bytes", "format", "sha256"},
      f"character answer: {first}")
# Bytes on disk change under the record. The replay still
# answers the stored facts, so it read no picture back.
Path(env.meta[f"characterupload:{first['upload_id']}"]["path"]) \
    .write_bytes(b"changed")
again = photo(env, U, "char-attempt-1")
check(again == first and len(env.validated) == 1
      and len(list((env.tmp / "char").iterdir())) == 1
      and len(records(env, "characterupload:")) == 1
      and env.ns["_upload_bytes_retained"]("u1") == len(PNG)
      and env.counts[("characterupload", "u1")] == 1,
      "a lost character answer stored, read, charged, or paced again")
exc = refused(lambda: photo(env, U, "char-attempt-1",
                            UploadFile("face.png", PNG, "image/png",
                                       size=99)))
check(getattr(exc, "status_code", None) == 409,
      "one character key took different work")
env.meta[f"characterupload:{first['upload_id']}"] = {
    "user_id": "u1", "path": None, "reaped": True,
    "created_at": env.clock[0]}
check(dead(refused(lambda: photo(env, U, "char-attempt-1")),
           404, "unknown upload"),
      "a reaped character claim replayed")

env = make_env()
a, b = photo(env, U), photo(env, U)
check(a["upload_id"] != b["upload_id"]
      and not records(env, "uploadidem:"),
      "an unkeyed character upload gained a claim or a dedup")
# The plan reads a finished upload through the one record check.
plan = env.ns["_character_job_plan"](
    U, {"name": "Mia", "upload_ids": [a["upload_id"]]}, "127.0.0.1")
check(plan[3]["images"][0]["upload_id"] == a["upload_id"]
      and plan[3]["spendable"], "the character plan lost its upload")
for label, bad_user in (("unpaid", user(paid=False)),
                        ("unverified", user(verified=False)),
                        ("past due", user(past_due=True)),
                        ("suspended", user(suspended=True))):
    env = make_env()
    exc = refused(lambda u=bad_user: photo(env, u, "char-gate-1"))
    check(getattr(exc, "status_code", None) == 403
          and not env.meta and not env.counts,
          f"the character {label} gate moved behind the claim")

env = make_env()
env.counts[("characterupload", "u1")] = 30
check(getattr(refused(lambda: photo(env, U, "char-attempt-2")),
              "status_code", None) == 429
      and claim_key("character", "char-attempt-2") not in env.meta
      and not records(env, "characterupload:"),
      "an answered character pace refusal kept its claim")
env.counts[("characterupload", "u1")] = 0
bad = UploadFile("face.png", b"BAD" + b"x" * 21, "image/png")
check(getattr(refused(lambda: photo(env, U, "char-attempt-2", bad)),
              "status_code", None) == 422
      and claim_key("character", "char-attempt-2") not in env.meta
      and len(records(env, "characterupload:")) == 1
      and env.ns["_upload_bytes_retained"]("u1") == 0,
      "a bad picture kept its claim or lost its reserve")
check(photo(env, U, "char-attempt-2")["upload_id"],
      "a released character key never went again")

env = make_env()
env.volume.fail = True
exc = refused(lambda: photo(env, U, "char-attempt-3"))
env.volume.fail = False
crashed = env.meta[claim_key("character", "char-attempt-3")]
pending = env.meta[f"characterupload:{crashed['upload_id']}"]
check(isinstance(exc, RuntimeError) and crashed["status"] == "running"
      and set(pending) == {"user_id", "path", "bytes", "created_at"}
      and Path(pending["path"]).is_file(),
      "a character crash lost its claim or reserve")
check(getattr(refused(lambda: photo(env, U, "char-attempt-3")),
              "status_code", None) == 409,
      "a recent running character claim stored again")
env.clock[0] += 20 * 60 + 1
took = photo(env, U, "char-attempt-3")
check(took["upload_id"] != crashed["upload_id"]
      and f"characterupload:{crashed['upload_id']}" in env.meta,
      "the stale character takeover moved")

# The dead map is explicit per scope. A recent running claim
# reads only its own scope's exact death as still running.
DEATHS = {"clip": (404, "unknown upload"),
          "clone": (404, "unknown upload"),
          "character": (404, "unknown upload"),
          "template": (422, "that upload could not be found")}
for scope, (status, detail) in DEATHS.items():
    for exact in (True, False):
        env = make_env()

        async def crash(_id):
            raise RuntimeError("died")

        def answer(_id, exact=exact, status=status, detail=detail):
            if exact:
                raise HTTPException(status_code=status, detail=detail)
            other = (422, "that upload could not be found") \
                if status == 404 else (404, "unknown upload")
            raise HTTPException(status_code=other[0], detail=other[1])

        refused(lambda: env.ns["_idempotent_upload"](
            U, scope, "map-attempt-1", UploadFile(), answer, crash))
        exc = refused(lambda: env.ns["_idempotent_upload"](
            U, scope, "map-attempt-1", UploadFile(), answer, crash))
        check(getattr(exc, "status_code", None)
              == (409 if exact else (422 if status == 404 else 404)),
              f"the {scope} dead map moved, exact={exact}: {exc!r}")

# -- pending reserves, all four paths -----------------------------------------
# The reserve is already in meta at the first file read, so
# before the first byte write, and the finished record
# overwrites the same key.
PATHS = (
    ("clipupload:", lambda e, f: run(e.ns["_clip_upload_core"](U, f)),
     UploadFile),
    ("ecupload:", lambda e, f: clone(e, U, file=f), UploadFile),
    ("templateupload:",
     lambda e, f: run(e.ns["_template_upload_core"](U, f)), UploadFile),
    ("characterupload:", lambda e, f: photo(e, U, file=f),
     lambda **k: UploadFile("face.png", PNG, "image/png", **k)),
)
for prefix, call, make_file in PATHS:
    env = make_env()
    env.seconds[0] = 12.5
    seen = []
    out = call(env, make_file(on_read=lambda: seen.append(
        {k: dict(v) for k, v in env.meta.items()})))
    key = f"{prefix}{out['upload_id']}"
    check(seen and list(seen[0]) == [key]
          and set(seen[0][key])
          == {"user_id", "path", "bytes", "created_at"}
          and seen[0][key]["bytes"] == 0
          and seen[0][key]["user_id"] == "u1",
          f"the {prefix} reserve was late or carried more: {seen}")
    check(env.meta[key]["bytes"] > 0
          and env.meta[key]["path"] == seen[0][key]["path"],
          f"the {prefix} finished record did not overwrite")

# Every reader refuses a pending reserve whose file exists,
# it holds no quota, and the reaper takes file and record
# past the week, so no crash orphans bytes forever.
env = make_env()
for prefix in ("clipupload:", "ecupload:", "templateupload:",
               "characterupload:"):
    path = env.tmp / (prefix.split(":")[0] + ".bin")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(PNG)
    env.meta[prefix + "pending"] = {
        "user_id": "u1", "path": str(path), "bytes": 0,
        "created_at": env.clock[0]}
readers = (
    (lambda: env.ns["_clip_upload_fact"](U, "pending"), 404),
    (lambda: env.ns["_editclone_upload_rec"](U, "pending"), 404),
    (lambda: env.ns["_character_upload_rec"](U, "pending"), 404),
    (lambda: env.ns["_template_upload_fact"](U, "captions", "pending"),
     422),
    (lambda: env.ns["_template_upload_fact"](U, "presenter", "pending"),
     422),
    (lambda: env.ns["_character_job_plan"](
        U, {"name": "Mia", "upload_ids": ["pending"]}, "127.0.0.1"),
     404),
)
for reader, status in readers:
    check(getattr(refused(reader), "status_code", None) == status,
          "a reader accepted a pending reserve")
check(env.ns["_upload_bytes_retained"]("u1") == 0
      and env.ns["_upload_quota_allows"](U, 1024),
      "a pending reserve held quota")
env.ns["UPLOAD_CAP_PAID_BYTES"] = 100
env.meta["clipupload:full"] = {
    "user_id": "u1", "path": str(env.tmp / "x"), "bytes": 100,
    "created_at": env.clock[0]}
check(not env.ns["_upload_quota_allows"](U, 1)
      and env.ns["_upload_bytes_retained"]("u1") == 100,
      "pending reserves moved the real quota count")
removed = env.ns["reap_retained_uploads"](
    now=env.clock[0] + 8 * 24 * 3600)
check(all(f"{p}pending" in removed for p in
          ("clipupload:", "ecupload:", "templateupload:",
           "characterupload:"))
      and not list(env.tmp.glob("*.bin"))
      and all(env.meta[f"{p}pending"]["path"] is None for p in
              ("clipupload:", "ecupload:", "templateupload:",
               "characterupload:")),
      f"the reaper left a pending orphan: {removed}")

# A running template or Clip claim on a pending reserve is
# the same recent 409 and stale takeover, not a replay.
for core, prefix, bucket in (
        ("_clip_upload_core", "clipupload:", "clip"),
        ("_template_upload_core", "templateupload:", "template")):
    env = make_env()
    env.seconds[0] = 12.5
    env.volume.fail = True
    refused(lambda: env.ns[core](U, UploadFile(), "pend-attempt-1"))
    env.volume.fail = False
    crashed = env.meta[claim_key(bucket, "pend-attempt-1")]
    check(set(env.meta[f"{prefix}{crashed['upload_id']}"])
          == {"user_id", "path", "bytes", "created_at"}
          and getattr(refused(lambda: env.ns[core](
              U, UploadFile(), "pend-attempt-1")),
              "status_code", None) == 409,
          f"a pending {bucket} claim replayed or stored again")
    env.clock[0] += 20 * 60 + 1
    check(run(env.ns[core](U, UploadFile(), "pend-attempt-1"))
          ["upload_id"] != crashed["upload_id"],
          f"the stale pending {bucket} takeover moved")

# -- wiring pins --------------------------------------------------------------
for name in ("upload_clip_source", "v1_upload_clip_source",
             "upload_template_source", "v1_upload_template_source",
             "upload_editclone_source", "v1_upload_character_photo"):
    check('request.headers.get("idempotency-key")' in func_src(name),
          f"{name} lost the attempt header")
check(SRC.count('request.headers.get("idempotency-key")') == 6,
      "the attempt header reached a seventh route")
check('"clone"' in func_src("upload_editclone_source")
      and "_editclone_upload_rec(user, upload_id)"
      in func_src("upload_editclone_source")
      and '"character"' in func_src("_character_upload_core")
      and "_character_upload_rec(fresh, source_id)"
      in func_src("_character_job_plan"),
      "a new scope or record check split")
check("uploadidem" not in (ROOT / "platform" / "mcp_server.py").read_text(),
      "MCP gained an upload claim it has no tool for")

# -- CLI per photo --------------------------------------------------------------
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


source = ROOT_TMP / "face.png"
source.write_bytes(PNG)
client = cli.Client("https://moonfactory.test", "key", opener)
client.upload_character(str(source), "user-attempt-1", 0)
client.upload_character(str(source), "user-attempt-1", 1)
client.upload_character(str(source), "user-attempt-1", 0)
client.upload_character(str(source), "user-attempt-1")
client.upload_character(str(source))
client.upload_character(str(source), None, 3)
keys = [k for _u, k in sent]
check(all(u.endswith("/api/v1/characters/upload") for u, _k in sent)
      and keys[0] and keys[0] != keys[1] and keys[0] == keys[2]
      and keys[0] == keys[3] and keys[0] != "user-attempt-1"
      and 8 <= len(keys[0]) <= 128
      and keys[4] is None and keys[5] is None,
      f"the CLI per photo headers moved: {keys}")
# That exact header recovers the one landed photo server side.
env = make_env()
one = photo(env, U, keys[1])
check(photo(env, U, keys[1]) == one and len(env.validated) == 1,
      "the CLI photo key did not recover its upload")


class FakeClient:
    def __init__(self):
        self.calls = []

    def upload_character(self, path, attempt_key=None, index=0):
        self.calls.append(("upload_character", path, attempt_key, index))
        return {"upload_id": f"up{index}"}

    def call(self, tool, args=None):
        self.calls.append((tool, args or {}))
        if tool.startswith("quote_"):
            return {"spendable": True, "balance_cents": 0,
                    "quote_token": "tok", "quote": {}}
        return {"ok": tool}


fake = FakeClient()
cli.run(cli.build_parser().parse_args([
    "character", "create", "--name", "Mia", "--photo", "one.jpg",
    "--photo", "two.jpg", "--yes", "--max-cents", "0",
    "--idempotency-key", "user-attempt-1"]), fake)
check(fake.calls[:2] == [
        ("upload_character", "one.jpg", "user-attempt-1", 0),
        ("upload_character", "two.jpg", "user-attempt-1", 1)]
      and fake.calls[2][1]["upload_ids"] == ["up0", "up1"],
      f"the CLI character caller dropped the key or place: {fake.calls}")
fake = FakeClient()
cli.run(cli.build_parser().parse_args([
    "character", "quote", "--name", "Mia", "--photo", "one.jpg"]), fake)
check(fake.calls[0] == ("upload_character", "one.jpg", None, 0),
      "a CLI character quote invented an upload key")
fake = FakeClient()
cli.run(cli.build_parser().parse_args([
    "character", "create", "--name", "Mia", "--photo", "one.jpg",
    "--yes", "--max-cents", "0"]), fake)
check(fake.calls[0] == ("upload_character", "one.jpg", None, 0),
      "an unkeyed CLI character create invented an upload key")
# A keyed quote names its uploads alone. The per photo keys
# are the exact ones the create above derived, the quote call
# carries no key or spend field, and the parser has no spend
# flag to give it.
fake = FakeClient()
args = cli.build_parser().parse_args([
    "character", "quote", "--name", "Mia", "--photo", "one.jpg",
    "--photo", "two.jpg", "--idempotency-key", "user-attempt-1"])
check(not hasattr(args, "yes") and not hasattr(args, "max_cents"),
      "a CLI character quote gained a spend flag")
cli.run(args, fake)
check(fake.calls[:2] == [
        ("upload_character", "one.jpg", "user-attempt-1", 0),
        ("upload_character", "two.jpg", "user-attempt-1", 1)]
      and [cli._upload_attempt(f"character-{i}", "user-attempt-1")
           for i in (0, 1)] == keys[:2]
      and fake.calls[2][0] == "quote_character"
      and not ({"idempotency_key", "quote_token", "confirm_spend",
                "max_cents"} & set(fake.calls[2][1]))
      and len(fake.calls) == 3,
      f"a keyed CLI character quote moved: {fake.calls}")

shutil.rmtree(ROOT_TMP, ignore_errors=True)
if failures:
    print("FAIL check_clone_character_upload_claims")
    for failure in failures:
        print(" -", failure)
    sys.exit(1)
print("PASS check_clone_character_upload_claims")
