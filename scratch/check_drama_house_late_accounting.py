"""Failed Drama, house, free shelf, and late child accounting.

Local fixtures only. No Modal call, network, provider, upload,
classifier service, generation, render, or spend.
"""
import ast
import contextlib
import sys
import textwrap
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).parent.parent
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


users, jobs, dramas, meta = {}, {}, {}, {}
landed = {}
polls = []


def provider_poll(child):
    polls.append(child["id"])
    if child["id"] in landed:
        child.update(status="done", result_duration=20,
                     provider_cost_cents=landed[child["id"]])
    jobs[child["id"]] = child
    return child


def credit(owner, charge):
    owner["balance_cents"] = owner.get("balance_cents", 0) + int(charge)


ns = {
    "users": users, "jobs": jobs, "dramas": dramas, "meta": meta,
    "_user_lock": lambda uid: contextlib.nullcontext(),
    "usage": lambda owner: owner["usage"],
    "free_jobs_total": lambda owner: int(owner.get("free_jobs_total") or 0),
    "included_cost_used": lambda o: o["usage"]["included_cost_cents"],
    "save_user": lambda owner: None,
    "rate_table": lambda: {"rates": {}},
    "drama": SimpleNamespace(DRAMA_SHOT_SECONDS=5),
    "DRAMA_SHOT_LIFETIME_ATTEMPTS": 6,
    "API_POLL_PROVIDERS": {"kie"},
    "mirror_api_status": provider_poll,
    "mirror_fal_status": provider_poll,
    "mirror_beatapi_status": provider_poll,
    "pricing": SimpleNamespace(
        IMAGE_LANES={"flux1_schnell": {"free": True},
                     "paid_lane": {"free": False}},
        credit_balance_exact=credit,
        rates_for_selection=lambda *a: {},
        per_second_lane_cost_cents=lambda *a: 15.0,
        flat_clip_cost_cents=lambda *a: None,
        per_second_balance_debit_cents=(
            lambda model, res, billed, rates, owner=False: int(billed * 30)),
    ),
}
for name in (
        "_restore_generation_once", "_restore_free_shelf_image_generation",
        "_restore_house_generation", "_fail_provider_image", "release_hold",
        "settle_fal_job", "_drama_child_ids", "_drama_note_provider_cost",
        "_drama_record_child_cost", "_drama_provider_poll",
        "_drama_late_pollable", "_drama_reconcile_child",
        "_drama_reconcile_shots", "_drama_reconcile_late",
        "_drama_terminal_failure", "_restore_drama_generation",
        "_drama_settle_finished", "_drama_close_terminal"):
    exec(textwrap.dedent(func_src(name)), ns)


def reset(balance=0):
    users.clear(); jobs.clear(); dramas.clear(); landed.clear(); polls.clear()
    meta.clear(); meta["freecount:total"] = 10
    owner = {"id": "u", "balance_cents": balance, "free_jobs_total": 5,
             "cost_settled_cents": 0.0,
             "usage": {"free_jobs": 5, "included_cost_cents": 0.0,
                       "included_seconds": 0.0}}
    users["id:u"] = owner
    return owner


def put(job):
    jobs[job["id"]] = job
    return job


# Paid house jobs return the account count, never a platform slot.
owner = reset()
for job in (
        {"id": "hv", "user_id": "u", "status": "error", "free_tier": False},
        {"id": "hi", "user_id": "u", "kind": "image", "status": "error",
         "free_tier": False, "provider": "kaggle-comfy",
         "image_model": "longcat"}):
    put(job)
    check(ns["_restore_house_generation"](job)
          and not ns["_restore_house_generation"](job),
          "paid house generation did not restore exactly once")
check(owner["free_jobs_total"] == 3 and owner["usage"]["free_jobs"] == 3
      and meta["freecount:total"] == 10,
      "paid house restore moved the platform free slot")
for job in (
        {"id": "pv", "user_id": "u", "status": "error", "free_tier": False,
         "provider": "kie", "hold_kind": "balance"},
        {"id": "pi", "user_id": "u", "kind": "image", "status": "error",
         "free_tier": False, "provider": "fal", "image_model": "paid_lane"}):
    put(job)
    check(not ns["_restore_house_generation"](job),
          "house restore captured a provider record")

# A stamped free shelf image restores both counts once. Paid and
# older unstamped records are not guessed at.
owner = reset()
free = put({"id": "free", "user_id": "u", "kind": "image",
            "status": "running", "free_tier": True,
            "provider": "cloudflare", "image_model": "flux1_schnell",
            "image_charge_cents": 0})
ns["_fail_provider_image"](free, "failed")
ns["_fail_provider_image"](free, "failed")
check(owner["free_jobs_total"] == 4 and meta["freecount:total"] == 9,
      "free shelf image did not restore exactly once")
for job in (
        {"id": "paidfree", "user_id": "u", "kind": "image", "status": "error",
         "free_tier": False, "provider": "cloudflare",
         "image_model": "flux1_schnell"},
        {"id": "paidshelf", "user_id": "u", "kind": "image", "status": "error",
         "free_tier": True, "provider": "fal", "image_model": "paid_lane"},
        {"id": "old", "user_id": "u", "kind": "image", "status": "error",
         "provider": "cloudflare", "image_model": "flux1_schnell"}):
    put(job)
    check(not ns["_restore_free_shelf_image_generation"](job),
          "free shelf restore guessed beyond a stamped free record")

core = func_src("create_image_core")
shelf = core[core.index('free_lane = bool(lane.get("free"))'):]
check(shelf.index("stock_sources = []")
      < shelf.index("input_verdict = classify_input_images")
      < shelf.index("reserve_free_slot(user)")
      < shelf.index('"free_tier": bool(served_free)'),
      "free shelf slot is not claimed after search and validation")
check("release_free_slot(user)" not in shelf,
      "free shelf submit failure can still double release")


def parent(job_id="ep", **extra):
    job = {"id": job_id, "user_id": "u", "kind": "drama", "status": "error",
           "model": "grok15", "resolution": "720p", "duration_seconds": 20,
           "reference_video_seconds": 0.0, "hold_kind": "balance",
           "hold_amount": 440, "cap_raw_cents": 220.0,
           "quoted_raw_cents": 200.0, "quoted_balance_debit_cents": 400,
           "drama_quoted_raw_cents": 200.0,
           "drama_quoted_balance_debit_cents": 400,
           "drama_shot_quoted_raw_cents": 50.0,
           "drama_shot_quoted_balance_debit_cents": 101, **extra}
    return put(job)


def child(child_id, parent_id="ep", **extra):
    job = {"id": child_id, "user_id": "u", "kind": "drama_shot",
           "drama_parent": parent_id, "status": "running",
           "provider": "kie", "provider_task_id": child_id,
           "model": "grok15", "resolution": "720p", "duration_seconds": 5,
           "reference_video_seconds": 0.0, "hold_kind": "drama",
           "hold_amount": 0, "cap_raw_cents": 55.0,
           "quoted_raw_cents": 50.0, "quoted_balance_debit_cents": 101,
           **extra}
    return put(job)


# Resumable pause keeps its count and hold. A lifetime cap closes,
# settles no finished shots, and restores once.
owner = reset()
job = parent(drama_state="paused")
rec = {"id": "d", "shots": [{"status": "failed", "lifetime_attempts": 2}]}
dramas["d"] = rec
check(not ns["_drama_terminal_failure"](job, rec)
      and not ns["_restore_drama_generation"](job, rec)
      and owner["free_jobs_total"] == 5,
      "resumable Drama pause restored its generation")
rec["shots"][0]["lifetime_attempts"] = 6
ns["_drama_close_terminal"](job, rec, owner)
ns["_drama_close_terminal"](jobs["ep"], rec, owner)
check(jobs["ep"]["settled"] and jobs["ep"]["charged_cents"] == 0
      and owner["balance_cents"] == 440 and owner["free_jobs_total"] == 4
      and meta["freecount:total"] == 10,
      "terminal Drama hold or generation did not close exactly once")

# Settlement force reads a poll limit current child and replaced
# attempts. One late attempt fills the shot, extras are cost only,
# and the customer pays one shot quote at most.
owner = reset()
job = parent(status="running", drama_state="making")
old = child("old", status="error",
            provider_error="provider job passed its poll time limit",
            hold_released=True)
extra = child("extra", status="error", poll_errors=31, hold_released=True)
current = child("current", status="error",
                provider_error="provider job passed its poll time limit",
                hold_released=True)
landed.update(old=999.0, extra=888.0)
rec = {"id": "d", "shots": [
    {"status": "failed", "child_job_id": "current",
     "child_job_ids": ["old", "extra", "current"]},
    {"status": "ready"}, {"status": "ready"}, {"status": "ready"}]}
dramas["d"] = rec
ns["_drama_settle_finished"](job, rec, owner)
check(rec["shots"][0]["status"] == "done"
      and rec["shots"][0]["child_job_id"] == "extra"
      and job["charged_cents"] == 101 and job["raw_cost_cents"] == 50.0
      and owner["balance_cents"] == 339
      and rec["provider_costs"]["old"]["provider_cost_cents"] == 999.0
      and rec["provider_costs"]["old"]["raw_cost_cents"] == 50.0
      and rec["provider_costs"]["extra"]["provider_cost_cents"] == 888.0
      and current["status"] == "error",
      "late Drama attempts were lost, uncapped, or charged twice")

# After parent settlement, a late shot records provider cost only.
owner = reset(balance=339)
job = parent(status="error", drama_state="failed", settled=True,
             charged_cents=101)
late = child("late", status="error",
             provider_error="provider job passed its poll time limit",
             hold_released=True)
landed["late"] = 777.0
rec = {"id": "d", "shots": [{"status": "failed", "child_job_id": "late"}]}
dramas["d"] = rec
ns["_drama_reconcile_late"](job, rec)
ns["_drama_reconcile_late"](job, rec)
check(late["status"] == "done" and late["provider_cost_cents"] == 777.0
      and late["raw_cost_cents"] == 50.0 and owner["balance_cents"] == 339
      and owner["cost_settled_cents"] == 0.0 and job["charged_cents"] == 101,
      "settled late Drama shot charged the customer again")

# An active retake settles within quote. A refunded late retake is
# cost only and keeps its returned hold.
owner = reset()
active = child("active", kind="drama_retake", hold_kind="balance",
               hold_amount=111)
landed["active"] = 999.0
ns["_drama_reconcile_child"](active, force=True)
check(active["charged_cents"] == 101 and active["raw_cost_cents"] == 50.0
      and owner["balance_cents"] == 10,
      "active Drama retake exceeded its quote")
owner = reset(balance=111)
refunded = child("refunded", kind="drama_retake", status="error",
                 hold_kind="balance", hold_amount=111, hold_released=True,
                 provider_error="provider job passed its poll time limit")
landed["refunded"] = 999.0
ns["_drama_reconcile_child"](refunded, cost_only=True)
check(refunded["status"] == "done" and refunded["raw_cost_cents"] == 50.0
      and refunded["provider_cost_cents"] == 999.0
      and refunded["hold_kind"] == "balance"
      and refunded["hold_released"] is True
      and "charged_cents" not in refunded
      and owner["balance_cents"] == 111
      and owner["cost_settled_cents"] == 0.0,
      "refunded late retake moved customer money")

retry = func_src("retry_job")
resume = func_src("resume_drama")
drive = func_src("_drama_drive_retake")
delete = func_src("delete_job")
get = func_src("get_drama")
check('parent.get("settled")' in retry and 'job.get("settled")' in resume,
      "settled Drama can reopen without a hold")
check('child.get("hold_released")' in drive
      and "PROVIDER_POLL_LIMIT_SECONDS" in drive,
      "retake poll bound or refunded late swap guard is missing")
check("_drama_child_ids(shot)" in delete and "retake_child_ids" in delete
      and 'child.get("kind") != "drama_retake"' in delete,
      "Drama deletion misses attempts or polls a retake")
check("_drama_reconcile_late(job, rec)" in get,
      "episode read does not reconcile late children")
# 2026-12-18: the ToAPIs exclusion pin is retired.
# Jack's cheapest-route order wires ToAPIs in code;
# the deploy gate stays a separate decision.
check("toapis" in SRC.lower(), "ToAPIs wiring missing")

if failures:
    print("FAIL check_drama_house_late_accounting")
    for failure in failures:
        print(" -", failure)
    sys.exit(1)
print("PASS check_drama_house_late_accounting")
