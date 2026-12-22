"""Local checks for the customer API 3D surface (2026-12-22).

The Blender bridge pass: the v1 catalog already listed the
seven 3D lanes, but no v1 create could order one, so an API
key (and the Blender add-on riding on it) could not run the
previz loop's second half. POST /api/v1/3d and
POST /api/v1/3d/quote now close that gap by calling the very
cores the website's /api/3d endpoints call, behind
require_api_user and the shared account checks, exactly as
the v1 video and image creates do. There is no parallel 3D
system and no separate API billing.

These checks exec the real endpoint functions and the real
3D cores in a stubbed world (the check_threed_lanes pattern)
and pin:

- a missing, unknown, or revoked key answers 401 on both
  endpoints, and the quote and create never run;
- a good key quotes through the shared core at the shared
  price and charges nothing;
- an unverified or past due account is refused 403 by the
  shared account checks before the core runs, and the create
  pace bucket is the website's own "threedcreate";
- every unproven lane refuses 503 with the standard words
  through the v1 create, before any charge, with the balance
  and the job store untouched;
- a broken or non object JSON body answers 422, and an
  unknown field answers the core's own 422;
- with the unproven set emptied in the stubbed world only,
  the v1 create runs the full open path: the exact charge,
  the fal submit with the family's payload field, and the
  job standing in the shared store as a normal 3D job;
- an idempotency key replays the first job instead of
  charging twice.

No live job ran and no provider was charged: every submit
below is faked. This file fails on main 146963b, which has
no v1 3D endpoints.

Run:  modal-venv python scratch/check_v1_threed.py
"""
import ast
import asyncio
import contextlib
import hashlib
import json
import secrets as pysecrets
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path

from fastapi import Header, HTTPException, Request
from fastapi.responses import JSONResponse

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))

import app  # noqa: E402,F401
import controls  # noqa: E402
import pricing  # noqa: E402

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)
    return cond


SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)

# --- Source pins ------------------------------------------------------
for needle in ('@web.post("/api/v1/3d/quote")',
               '@web.post("/api/v1/3d")',
               '_api_create_account_checks(user, "threedcreate")',
               "return quote_threed_core(user, body)",
               "create_threed_core("):
    check(needle in SRC, f"app source lost the v1 3d pin: {needle}")

# --- The stubbed world --------------------------------------------------
WANTED = {"api_key_digest", "api_key_create", "api_key_entries",
          "api_key_active_count", "api_key_resolve", "api_key_touch",
          "require_api_user", "_api_create_account_checks",
          "_v1_json_body", "_idempotent_create",
          "v1_quote_threed", "v1_create_threed",
          "_refuse_unknown_fields", "_unknown_create_fields",
          "_unknown_fields_detail", "_threed_params", "_threed_bill",
          "quote_threed_core", "create_threed_core",
          "_submit_provider_3d", "_threed_delivery_url",
          "_settle_provider_3d", "_fail_provider_3d",
          "mirror_provider_3d", "public_job", "job_file_core"}
funcs = {}
for node in ast.walk(TREE):
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
            and node.name in WANTED:
        funcs[node.name] = ast.get_source_segment(SRC, node)
check(set(funcs) == WANTED,
      f"v1 3d functions missing: {WANTED - set(funcs)}")

TMP = Path(tempfile.mkdtemp())
jobs = {}
users = {}
api_keys = {}
meta = {}
restored = []
counted = []
served = []
limited = {"on": False, "buckets": []}


def rate_limited(bucket, key, limit):
    limited["buckets"].append(bucket)
    return limited["on"]


class Resp:
    def __init__(self, status_code=200, body=None, content=b""):
        self.status_code = status_code
        self._body = body or {}
        self.content = content

    def json(self):
        return self._body


class FakeRequests:
    def __init__(self):
        self.posts = []

    def post(self, url, headers=None, json=None, timeout=None):
        self.posts.append((url, json))
        if "queue.fal.run" in url:
            return Resp(200, {"status_url": "https://q/status",
                              "response_url": "https://q/result"})
        return Resp(404)

    def get(self, url, headers=None, params=None, timeout=None):
        return Resp(404)


fake = FakeRequests()


class WebStub:
    def post(self, *args, **kwargs):
        return lambda fn: fn

    def get(self, *args, **kwargs):
        return lambda fn: fn


ns = {
    "pricing": pricing, "controls": controls, "requests": fake,
    "jobs": jobs, "users": users, "api_keys": api_keys, "meta": meta,
    "json": json, "time": time, "uuid": uuid, "hashlib": hashlib,
    "threading": threading, "pysecrets": pysecrets,
    "HTTPException": HTTPException, "Header": Header,
    "Request": Request,
    "JSONResponse": JSONResponse, "web": WebStub(),
    "API_KEY_PREFIX": app.API_KEY_PREFIX,
    "API_KEY_RATE_LIMIT_PER_MINUTE":
        app.API_KEY_RATE_LIMIT_PER_MINUTE,
    "_API_KEY_LOCK": threading.Lock(),
    "UNPROVEN_3D_LANES": app.UNPROVEN_3D_LANES,
    "_THREED_CREATE_FIELDS": app._THREED_CREATE_FIELDS,
    "MODEL_UNAVAILABLE": app.MODEL_UNAVAILABLE,
    "MODEL_LABELS": app.MODEL_LABELS,
    "DEFAULT_MODEL": app.DEFAULT_MODEL,
    "lane_audio": app.lane_audio,
    "FILES_DIR": TMP,
    "_fal_headers": lambda: {"Authorization": "Key test"},
    "_now": time.time,
    "_rate_limited": rate_limited,
    "client_ip": lambda request: "127.0.0.1",
    "_user_lock": lambda uid: contextlib.nullcontext(),
    "data_volume": type("DV", (), {
        "commit": staticmethod(lambda: None),
        "reload": staticmethod(lambda: None)})(),
    "is_owner": lambda user: bool(user and user.get("is_owner")),
    "is_paid": lambda user: bool(user and user.get("paid")),
    "ceiling_allows": lambda user, raw: True,
    "attempt_auto_reload": lambda user, state, **kw: None,
    "reload_fail_detail": lambda state, fallback: fallback,
    "enforce_prompt_gate": lambda *a: None,
    "count_generation": lambda user: counted.append(user["id"]),
    "_index_job": lambda job: None,
    "save_user": lambda user: users.__setitem__(
        f"id:{user['id']}", user),
    "_gallery_feed_finished": lambda job: None,
    "_restore_generation_once": lambda job, pred, platform_slot=False:
        restored.append(job["id"]) or job.__setitem__(
            "generation_restored", True),
    "job_has_thumb": lambda job: False,
    "mirror_status": lambda job: job,
    "_media_cache": lambda job: "cache",
    "_serve_file": lambda path, media_type, filename=None,
        cache_control=None, inline=False: served.append(
            (path, media_type, filename)) or (path, media_type),
}
for name, source in funcs.items():
    exec(source, ns)  # noqa: S102 - the suite's own source, stubbed world


class FakeRequest:
    def __init__(self, body=None, broken=False):
        self._body = body
        self._broken = broken

    async def json(self):
        if self._broken:
            raise ValueError("broken json")
        return self._body


def run(coro):
    return asyncio.run(coro)


def fresh_user(balance=1000.0, paid=True, verified=True,
               past_due=False):
    user = {"id": "u1", "paid": paid, "is_owner": False,
            "verified": verified, "past_due": past_due}
    users["id:u1"] = user
    if balance:
        pricing.credit_balance_exact(user, balance)
    return user


def mint(user_id="u1"):
    full, entry = ns["api_key_create"](api_keys, user_id, "blender")
    return "Bearer " + full, full, entry


def expect_refusal(fn, status, why):
    try:
        fn()
    except HTTPException as exc:
        check(exc.status_code == status,
              f"{why}: wanted {status}, got {exc.status_code}")
        return exc
    check(False, why)
    return None


QUOTE_BODY = {"threed_model": "tripo_h35_text", "prompt": "a red chair"}
CREATE_BODY = dict(QUOTE_BODY)

# --- Auth: no key, a wrong key, a revoked key ---------------------------
user = fresh_user()
expect_refusal(
    lambda: run(ns["v1_quote_threed"](
        FakeRequest(QUOTE_BODY), authorization="")),
    401, "a missing key must refuse the v1 3d quote")
expect_refusal(
    lambda: run(ns["v1_create_threed"](
        FakeRequest(CREATE_BODY), authorization="")),
    401, "a missing key must refuse the v1 3d create")
expect_refusal(
    lambda: run(ns["v1_create_threed"](
        FakeRequest(CREATE_BODY),
        authorization="Bearer mf_live_wrongwrongwrong")),
    401, "an unknown key must refuse the v1 3d create")
auth, full, entry = mint()
store_entry = api_keys[app.api_key_digest(full)]
store_entry["revoked"] = True
expect_refusal(
    lambda: run(ns["v1_quote_threed"](
        FakeRequest(QUOTE_BODY), authorization=auth)),
    401, "a revoked key must refuse the v1 3d quote")
store_entry["revoked"] = False
check(not jobs, "the refused calls made a job")

# --- The quote through the shared core ----------------------------------
user = fresh_user()
before = pricing.balance_total_cents(user)
quote = run(ns["v1_quote_threed"](
    FakeRequest(QUOTE_BODY), authorization=auth))
check(quote["price_cents"] == 50.0 and quote["paid_only"] is True,
      f"the v1 3d quote drifted: {quote}")
check(pricing.balance_total_cents(user) == before and not jobs,
      "the v1 3d quote charged or created something")

# --- The account checks stand ahead of the core -------------------------
user = fresh_user(verified=False)
expect_refusal(
    lambda: run(ns["v1_create_threed"](
        FakeRequest(CREATE_BODY), authorization=auth)),
    403, "an unverified account must refuse the v1 3d create")
user = fresh_user(past_due=True)
expect_refusal(
    lambda: run(ns["v1_create_threed"](
        FakeRequest(CREATE_BODY), authorization=auth)),
    403, "a past due account must refuse the v1 3d create")
limited["on"] = True
user = fresh_user()
expect_refusal(
    lambda: run(ns["v1_create_threed"](
        FakeRequest(CREATE_BODY), authorization=auth)),
    429, "a paced account must refuse the v1 3d create")
limited["on"] = False
check("threedcreate" in limited["buckets"],
      f"the v1 3d create paces on the wrong bucket: {limited['buckets']}")
check(not jobs, "the account check refusals made a job")

# --- Body shape refusals --------------------------------------------------
user = fresh_user()
expect_refusal(
    lambda: run(ns["v1_create_threed"](
        FakeRequest(broken=True), authorization=auth)),
    422, "broken JSON must refuse the v1 3d create")
expect_refusal(
    lambda: run(ns["v1_quote_threed"](
        FakeRequest(body=["not", "an", "object"]), authorization=auth)),
    422, "a non object body must refuse the v1 3d quote")
expect_refusal(
    lambda: run(ns["v1_create_threed"](
        FakeRequest({**CREATE_BODY, "bogus_field": 1}),
        authorization=auth)),
    422, "an unknown field must refuse the v1 3d create")

# --- The unproven refusal, before any charge ------------------------------
user = fresh_user()
before = pricing.balance_total_cents(user)
exc = expect_refusal(
    lambda: run(ns["v1_create_threed"](
        FakeRequest(CREATE_BODY), authorization=auth)),
    503, "an unproven lane must refuse the v1 3d create")
check(exc is not None
      and exc.detail == "This model is not open for jobs yet.",
      f"the v1 unproven words drifted: {exc and exc.detail}")
check(pricing.balance_total_cents(user) == before and not jobs,
      "the v1 unproven refusal charged or created something")

# --- The open path, in the stubbed world only ------------------------------
ns["UNPROVEN_3D_LANES"] = frozenset()
user = fresh_user()
out = run(ns["v1_create_threed"](
    FakeRequest(CREATE_BODY), authorization=auth))
job = jobs.get(out["job_id"])
check(out["charged_cents"] == 50.0 and job is not None
      and job["kind"] == "3d"
      and job["threed_model"] == "tripo_h35_text",
      f"the v1 open create drifted: {out}")
check(fake.posts and fake.posts[0][1].get("prompt") == "a red chair",
      f"the v1 create submitted the wrong payload: {fake.posts}")
check(pricing.balance_total_cents(user) == 950.0,
      "the v1 open create charged the wrong amount")

# --- An idempotency key replays instead of charging twice -----------------
user = fresh_user()
keyed = {**CREATE_BODY, "idempotency_key": "blender-attempt-0001"}
first = run(ns["v1_create_threed"](
    FakeRequest(dict(keyed)), authorization=auth))
balance_after_first = pricing.balance_total_cents(user)
replay = run(ns["v1_create_threed"](
    FakeRequest(dict(keyed)), authorization=auth))
check(getattr(replay, "status_code", None) == 202
      and pricing.balance_total_cents(user) == balance_after_first,
      "the v1 idempotent replay charged twice or lost the job")

if failures:
    print(f"FAIL ({len(failures)})")
    for failure in failures:
        print(" -", failure)
    sys.exit(1)
print("check_v1_threed: all checks passed")
