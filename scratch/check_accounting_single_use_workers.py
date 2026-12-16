#!/usr/bin/env python3
"""Single use quotes, worker claims, and one money transition.

Local fixtures only. No Modal call, network, provider, upload,
generation, render, or spend.
"""
import ast
import math
import secrets
import sys
import tempfile
import textwrap
import threading
import time
import uuid
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))
sys.path.insert(0, str(ROOT / "cli"))
import mcp_server  # noqa: E402
import moonfactory as cli  # noqa: E402

SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)
failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)


def func_src(name):
    for node in ast.walk(TREE):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and node.name == name:
            return ast.get_source_segment(SRC, node) or ""
    raise AssertionError(name)


# -- MCP: one quote, one attempt -------------------------------------
clock = [2_000_000.0]
committed = {"id": "u", "balance_cents": 100}
creates = []
mode = {"fail": False}


def create_video(user, body):
    creates.append(dict(user))
    if mode["fail"]:
        raise RuntimeError("core died midway")
    return {"id": f"job{len(creates)}", "status": "queued"}


store = {}
server = mcp_server.MoonfactoryMCP(
    {"quote_video": lambda u, b: {
        "lane_paused": False, "ceiling_ok": True,
        "balance_debit_cents": 50,
        "payment": {"method": "balance", "charge_cents": 50}},
     "create_video": create_video,
     "create_checks": lambda u, kind: None,
     "reload_user": lambda uid: committed},
    secret="local-test", store=store,
    base_url="https://moonfactory.test", now=lambda: clock[0])
stale = {"id": "u", "balance_cents": 999999}
request = {"prompt": "a moon"}


def attempt(token, key, max_cents=50):
    return server._approved_create(
        stale,
        {"quote_token": token, "confirm_spend": True,
         "max_cents": max_cents, "idempotency_key": key},
        "video", "video", request)


def refused(call):
    try:
        call()
    except Exception as exc:
        return exc
    return None


quoted = server._quoted(stale, "video", "video", request)
token = quoted["quote_token"]
check(mcp_server.read_quote_token("local-test", token).get("jti"),
      "quote token carries no jti")
for bad in (float("nan"), float("inf"), float("-inf")):
    check(isinstance(refused(lambda: attempt(token, "key-bad-1", bad)),
                     mcp_server.ToolError),
          f"max_cents {bad} was accepted")
    check(refused(lambda: cli._approve(
        {"spendable": True, "balance_cents": 50},
        SimpleNamespace(yes=True, max_cents=bad))) is not None,
        f"CLI max_cents {bad} was accepted")
made = attempt(token, "key-first-1")
check(made["job"]["id"] == "job1" and creates[0]["balance_cents"] == 100,
      "create did not reload the committed account inside the lock")
exc = refused(lambda: attempt(token, "key-second-2"))
check(getattr(exc, "status", None) == 409 and len(creates) == 1,
      "the same quote created again under a different key")
clock[0] += mcp_server.QUOTE_TOKEN_TTL_SECONDS + 60
replay = attempt(token, "key-first-1")
check(replay.get("idempotent_replay") and len(creates) == 1,
      "the same key did not replay after quote expiry")

# A token minted before jti existed refuses cleanly.
old_claims = mcp_server.read_quote_token("local-test", token)
old_claims.pop("jti")
old_claims["exp"] = int(clock[0]) + 600
old = mcp_server.mint_quote_token("local-test", old_claims)
check(refused(lambda: attempt(old, "key-old-token")) is not None
      and len(creates) == 1, "a token without jti was spent")

# An unexpected core failure is unknown, timed, never retried.
mode["fail"] = True
token2 = server._quoted(stale, "video", "video", request)["quote_token"]
check(isinstance(refused(lambda: attempt(token2, "key-unknown-1")),
                 RuntimeError), "unexpected failure was swallowed")
records = [v for k, v in store.items() if k.startswith("mcpidem:")]
unknown = [v for v in records if v.get("status") == "unknown"]
check(len(unknown) == 1 and unknown[0].get("unknown_at"),
      f"unknown attempt not recorded {records}")
mode["fail"] = False
exc = refused(lambda: attempt(token2, "key-unknown-1"))
check(getattr(exc, "status", None) == 409 and len(creates) == 2,
      "an unknown attempt was retried for the account")
check(getattr(refused(lambda: attempt(token2, "key-other-9")),
              "status", None) == 409 and len(creates) == 2,
      "an unknown quote was spent under another key")

# -- app accounting helpers ------------------------------------------
class _Meta(dict):
    def put(self, key, value, *, skip_if_exists=False):
        if skip_if_exists and key in self:
            return False
        self[key] = value
        return True


jobs, users, meta = {}, {}, _Meta({"freecount:total": 10})
locks = {}
unindexed = []
tmp = Path(tempfile.mkdtemp())


class HTTPException(Exception):
    def __init__(self, status_code=None, detail=None):
        self.status_code = status_code
        self.detail = detail


def credit(owner, charge):
    owner["balance_cents"] = owner.get("balance_cents", 0) + int(charge)


ns = {
    "jobs": jobs, "users": users, "meta": meta, "time": time,
    "math": math, "pysecrets": secrets, "uuid": uuid,
    "HTTPException": HTTPException,
    "_user_lock": lambda uid: locks.setdefault(uid, threading.RLock()),
    "_now": lambda: 2_000_000.0, "_period": lambda: "2026-12",
    "_unindex_job": lambda uid, jid: unindexed.append((uid, jid)),
    "_index_job": lambda job: None,
    "_save_user_record": lambda owner: None,
    "save_user": lambda owner: None,
    "usage": lambda owner: owner["usage"],
    "included_cost_used":
        lambda o: o["usage"]["included_cost_cents"],
    "free_jobs_total": lambda o: int(o.get("free_jobs_total") or 0),
    "rate_table": lambda: {"rates": {}},
    "_restore_house_generation": lambda job: False,
    "_rate_limited": lambda *a: False,
    "_assembly_plan": lambda u, b, ip: (
        ["a"], [{"id": "a", "aspect_ratio": "9:16"}], "movie"),
    "_assembly_source_hidden": lambda src: False,
    "process_assembly_job": SimpleNamespace(
        spawn=lambda jid: (_ for _ in ()).throw(
            RuntimeError("worker down"))),
    "requests": SimpleNamespace(get=lambda *a, **k: SimpleNamespace(
        status_code=200, content=b"png-bytes")),
    "FILES_DIR": tmp,
    "data_volume": SimpleNamespace(commit=lambda: None),
    "stamp_content_hash": lambda *a: None,
    "classify_job_output": lambda *a: None,
    "_gallery_feed_finished": lambda job: None,
    "pricing": SimpleNamespace(
        IMAGE_LANES={"paid_lane": {"free": False},
                     "free_lane": {"free": True}},
        CLIP_COST_CENTS_PER_MINUTE=0.3,
        credit_balance_exact=credit,
        rates_for_selection=lambda *a: {},
        per_second_lane_cost_cents=lambda *a: 15.0,
        flat_clip_cost_cents=lambda *a: None,
        per_second_balance_debit_cents=(
            lambda model, res, billed, rates, owner=False:
            int(billed * 30))),
}
for node in TREE.body:
    if isinstance(node, ast.Assign) and getattr(
            node.targets[0], "id", "") == "_WORKER_ACCOUNTING_FIELDS":
        exec(ast.get_source_segment(SRC, node), ns)  # noqa: S102
for name in ("_included_epoch", "_reset_included_usage",
             "_included_epoch_current", "_claim_worker_job",
             "_save_worker_job",
             "_unpublish_clip_children", "_clip_usage",
             "_clip_release_hold", "_clone_refund_if_unsuccessful",
             "_restore_generation_once",
             "_restore_template_generation",
             "_restore_free_shelf_image_generation",
             "_fail_provider_image", "_settle_provider_image",
             "release_hold", "settle_fal_job",
             "create_assembly_core"):
    exec(textwrap.dedent(func_src(name)), ns)  # noqa: S102


def account(**extra):
    user = {"id": "u", "email": "u@example.com", "plan": "creator",
            "balance_cents": 100, "cost_settled_cents": 0.0,
            "free_jobs_total": 3,
            "usage": {"period": "2026-12", "free_jobs": 3,
                      "included_seconds": 0.0,
                      "included_cost_cents": 40.0}}
    user.update(extra)
    users["id:u"] = user
    return user


# Assembly spawn failure: error record, clean 502.
account()
exc = refused(lambda: ns["create_assembly_core"](
    users["id:u"], {"job_ids": ["a"]}, "127.0.0.1"))
check(getattr(exc, "status_code", None) == 502
      and next(iter(jobs.values()))["status"] == "error",
      "assembly spawn failure left a live job or a raw error")
jobs.clear()

# Clone 2c: the stale worker copy cannot erase the refund stamp.
user = account(balance_cents=98)
job = {"id": "s1", "user_id": "u", "kind": "short",
       "status": "running", "clone_charged": True,
       "clone_charge_cents": 2, "clone_folded_cents": 2,
       "charged_cents": 2, "clone_children": []}
jobs["s1"] = dict(job)
ns["_clone_refund_if_unsuccessful"]("s1")
job["status"] = "error"
check(ns["_save_worker_job"](job)
      and jobs["s1"]["clone_charge_refunded"]
      and jobs["s1"]["charged_cents"] == 0,
      "stale short copy erased the clone refund")
ns["_clone_refund_if_unsuccessful"]("s1")
check(user["balance_cents"] == 100, "clone charge refunded twice")

# Included Clip: only the current month comes back.
for jid, extra, want in (
        ("c-now", {"hold_period": "2026-12"}, 30.0),
        ("c-old", {"hold_period": "2026-11"}, 30.0),
        ("c-legacy", {"created_at": 1761955200.0}, 30.0)):
    jobs[jid] = {"id": jid, "user_id": "u", "kind": "clip_job",
                 "status": "error", "hold_kind": "included",
                 "hold_amount": 10.0, **extra}
    ns["_clip_release_hold"](dict(jobs[jid]))
    check(user["usage"]["included_cost_cents"] == want,
          f"{jid} moved the wrong month "
          f"{user['usage']['included_cost_cents']}")

# Worker claim and late delivery.
jobs["w1"] = {"id": "w1", "user_id": "u", "kind": "clip_job",
              "status": "queued", "hold_kind": "balance",
              "hold_amount": 10}
claimed = ns["_claim_worker_job"]("w1", "clip_job")
check(claimed["status"] == "running" and claimed["worker_attempt_at"]
      and ns["_claim_worker_job"]("w1", "clip_job") is None,
      "a running Clip job was claimed twice")
for jid, state in (("w-done", {"status": "done"}),
                   ("w-err", {"status": "error"}),
                   ("w-ref", {"status": "queued",
                              "hold_released": True}),
                   ("w-rest", {"status": "queued",
                               "generation_restored": True})):
    jobs[jid] = {"id": jid, "user_id": "u", "kind": "short", **state}
    check(ns["_claim_worker_job"](jid, "short") is None,
          f"{jid} was claimed")
jobs["w1"] = {**jobs["w1"], "status": "error", "hold_released": True}
claimed["status"] = "done"
check(not ns["_save_worker_job"](claimed)
      and jobs["w1"]["status"] == "error",
      "a late Clip worker delivered after the refund")
jobs["kid"] = {"id": "kid", "user_id": "u", "kind": "clip_output",
               "clip_parent": "w1", "status": "done"}
ns["_unpublish_clip_children"](jobs["w1"], ["kid"])
check(jobs["kid"]["status"] == "error"
      and ("u", "kid") in unindexed,
      "a partial clip stayed published")

# Template restore: stored stamp first, once, never a done job.
jobs["t1"] = {"id": "t1", "user_id": "u", "kind": "template",
              "status": "running", "free_tier": True}
check(ns["_restore_template_generation"](dict(jobs["t1"], status="error"))
      and jobs["t1"]["generation_restored"]
      and user["free_jobs_total"] == 2 and meta["freecount:total"] == 9,
      "template generation was not restored once")
check(not ns["_restore_template_generation"](
          {"id": "t1", "user_id": "u", "kind": "template",
           "status": "error", "free_tier": True})
      and user["free_jobs_total"] == 2,
      "template generation restored twice from a stale copy")
jobs["t2"] = {"id": "t2", "user_id": "u", "kind": "template",
              "status": "done", "free_tier": True}
check(not ns["_restore_template_generation"](dict(jobs["t2"], status="error"))
      and user["free_jobs_total"] == 2,
      "a done template was restored")

# Paid shelf image: counted stamp restores once, no platform slot.
jobs["i1"] = {"id": "i1", "user_id": "u", "kind": "image",
              "image_model": "paid_lane", "provider": "vidlab",
              "status": "running", "free_tier": False,
              "generation_counted": True, "image_charge_cents": 25}
ns["_fail_provider_image"](dict(jobs["i1"]), "failed")
ns["_fail_provider_image"](dict(jobs["i1"], status="running",
                                image_refunded=False), "failed")
check(user["balance_cents"] == 125 and user["free_jobs_total"] == 1
      and meta["freecount:total"] == 9,
      f"paid image refund or count moved twice {user} {meta}")
jobs["i2"] = {"id": "i2", "user_id": "u", "kind": "image",
              "image_model": "paid_lane", "provider": "vidlab",
              "status": "running", "free_tier": False,
              "image_charge_cents": 25}
ns["_fail_provider_image"](dict(jobs["i2"]), "failed")
check(user["free_jobs_total"] == 1,
      "an uncounted or older paid image was guessed at")

# No delivery after an image refund. Reported cost books once.
stale_image = {"id": "i1", "user_id": "u", "kind": "image",
               "status": "running", "image_raw_cents": 99.0}
ns["_settle_provider_image"](stale_image, "https://x.test/i.png")
check(stale_image["status"] == "error"
      and not (tmp / "i1.png").exists()
      and user["cost_settled_cents"] == 0.0,
      "a refunded image delivered late")
jobs["i3"] = {"id": "i3", "user_id": "u", "kind": "image",
              "status": "running", "free_tier": False,
              "image_raw_cents": 99.0, "image_charge_cents": 25,
              "provider_settled_cents": 12.5}
ns["_settle_provider_image"](dict(jobs["i3"]), "https://x.test/i.png")
ns["_settle_provider_image"](dict(jobs["i3"], status="running"),
                            "https://x.test/i.png")
check(user["cost_settled_cents"] == 12.5
      and jobs["i3"]["image_charge_cents"] == 25,
      "provider image cost was not booked exactly once")
ns["_fail_provider_image"](dict(jobs["i3"], status="running"), "late")
check(jobs["i3"]["status"] == "done" and user["balance_cents"] == 150,
      "a stale failure refunded a delivered image")
check('gen.get("price_usd")' in func_src("mirror_provider_image")
      and "provider_settled_cents" in func_src("mirror_provider_image"),
      "VidLab image price_usd is still discarded")

# Video money: settle and release are one transition.
video = {"id": "v1", "user_id": "u", "model": "m",
         "resolution": "720p", "status": "done",
         "duration_seconds": 5, "hold_kind": "balance",
         "hold_amount": 200}
jobs["v1"] = dict(video)
ns["settle_fal_job"](dict(video))
balance = user["balance_cents"]
ns["release_hold"](dict(video, status="error"))
ns["settle_fal_job"](dict(video))
check(user["balance_cents"] == balance and jobs["v1"]["settled"],
      "a stale copy moved video money after settlement")
jobs["v2"] = dict(video, id="v2", status="error",
                  hold_released=True)
ns["settle_fal_job"](dict(video, id="v2"))
check(user["balance_cents"] == balance
      and not jobs["v2"].get("settled"),
      "a refunded video settled late")

if failures:
    print("FAIL check_accounting_single_use_workers")
    for failure in failures:
        print(" -", failure)
    sys.exit(1)
print("PASS check_accounting_single_use_workers")
