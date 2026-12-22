#!/usr/bin/env python3
"""A Drama retake crash mints no second paid child.

The real retake core, driver, claim helpers, account lock,
index entry, and per second create are extracted by AST and
run against local fakes that count holds, stores, and submits
apart and crash at each seam. No network, Modal, provider,
generation, render, upload, payment, or spend.
"""
import ast
import copy
import json
import os
import secrets
import sys
import textwrap
import threading
import time
import types
from pathlib import Path

ROOT = Path(__file__).parent.parent
SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)
failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)


def fn(name):
    for node in ast.walk(TREE):
        if isinstance(node, (ast.FunctionDef,
                             ast.AsyncFunctionDef)) \
                and node.name == name:
            return textwrap.dedent(
                ast.get_source_segment(SRC, node))
    raise AssertionError(name)


class HTTPException(Exception):
    def __init__(self, status_code=None, detail=""):
        self.status_code, self.detail = status_code, detail


class JSONResponse:
    def __init__(self, content, status_code=200):
        self.content, self.status_code = content, status_code
        self.body = json.dumps(content)


class Store(dict):
    def get(self, key, default=None):
        return copy.deepcopy(super().get(key, default))

    def __setitem__(self, key, value):
        super().__setitem__(key, copy.deepcopy(value))


class JobStore(Store):
    def __setitem__(self, key, value):
        job_writes.append((key, copy.deepcopy(value)))
        super().__setitem__(key, value)


jobs, dramas, users = JobStore(), Store(), Store()
job_writes, holds, submits, indexed, counted, finishes = \
    [], [], [], [], [], []
state = {"mode": None}
os.environ.setdefault("FAL_KEY", "local fake")


def save_user(user):
    old = users.get(f"id:{user['id']}") or {}
    if int(user.get("balance_cents") or 0) < int(
            old.get("balance_cents") or 0):
        rec = dramas.get("d") or {}
        holds.append(copy.deepcopy(rec.get("retake_claim")))
    users[f"id:{user['id']}"] = user
    if state["mode"] == "crash_after_hold" and holds:
        state["mode"] = None
        raise RuntimeError("crash after the saved hold")


def gate(*args):
    if state["mode"] == "crash_after_claim":
        state["mode"] = None
        raise RuntimeError("crash after the claim")


def index_job(job):
    indexed.append((copy.deepcopy(job),
                    ns["_job_index_entry"](job)))
    if state["mode"] == "crash_after_store":
        state["mode"] = None
        raise RuntimeError("crash after the child store")


def submit(job, body, params, prompt, base):
    submits.append(job["id"])
    if state.get("slow"):
        time.sleep(0.03)
    if state["mode"] == "submit_failure":
        state["mode"] = None
        job.update(status="error", hold_released=True)
        jobs[job["id"]] = job
        user = users.get("id:u")
        user["balance_cents"] += int(job["hold_amount"])
        users["id:u"] = user
        raise HTTPException(503, "That model is not available.")
    job.update(status="running", provider_request_id="p1")
    jobs[job["id"]] = job
    if state["mode"] == "crash_after_submit":
        state["mode"] = None
        raise RuntimeError("the answer was lost")


def finish(job, rec, user, settle=False):
    finishes.append((job["id"], settle))
    job.update(status="done", drama_state="done", stage=None)
    jobs[job["id"]] = job
    rec["status"] = "done"
    dramas[rec["id"]] = rec
    return job


sys.path.insert(0, str(ROOT / "platform"))
import registry_bridge  # noqa: E402


def _assign(name):
    for node in ast.walk(TREE):
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == name
                for t in node.targets):
            return node.value
    raise AssertionError(name)


# Dec 22, 2026 (second defect-fix pass): create_api_job refuses
# the unproven lanes before any hold. The gate's own values are
# read out of app.py so the harness can never drift from them;
# the drama model (grok15) is not one of the unproven lanes.
_UNPROVEN_CALL = _assign("UNPROVEN_LANES")
UNPROVEN_LANES = frozenset(ast.literal_eval(_UNPROVEN_CALL.args[0]))
UNPROVEN_LANES_OPEN = ast.literal_eval(_assign("UNPROVEN_LANES_OPEN"))

ns = {
    # Dec 22, 2026: create_api_job stamps the registry's shadow
    # decision on the job record before dispatch.
    "registry_bridge": registry_bridge,
    "UNPROVEN_LANES": UNPROVEN_LANES,
    "UNPROVEN_LANES_OPEN": UNPROVEN_LANES_OPEN,
    "jobs": jobs, "dramas": dramas, "users": users, "os": os,
    "json": json, "pysecrets": secrets, "threading": threading,
    "HTTPException": HTTPException, "JSONResponse": JSONResponse,
    "_USER_LOCKS": {}, "_USER_LOCKS_GUARD": threading.Lock(),
    "_now": lambda: 4_000_000.0,
    "VIDEO_CAPTION_STYLE_DEFAULT": "clean",
    "CLONE_VOICE_ID": "clone", "MODEL_UNAVAILABLE": "not available",
    "PROVIDER_KEY_ENV": {"fal": "FAL_KEY"},
    "PROVIDER_POLL_LIMIT_SECONDS": 10 ** 9,
    "FILES_DIR": Path("/tmp/mf-retake-crash-test"),
    "drama": types.SimpleNamespace(
        DRAMA_MODEL_ID="grok15", DRAMA_SHOT_SECONDS=5,
        DRAMA_RESOLUTION="720p", DRAMA_ASPECT="9:16",
        build_prompt_pack=lambda shot, entities: ("pack", "line")),
    "controls": types.SimpleNamespace(
        CONTROLS_VERSION=1, gate_text_values=lambda *a: []),
    "pricing": types.SimpleNamespace(
        per_second_estimate=lambda *a, **kw: {
            "cap_raw_cents": 30, "cap_balance_cents": 40,
            "raw_cost_cents": 30, "balance_debit_cents": 40,
            "control_billing": None},
        rates_for_selection=lambda *a: {},
        voice_clone_price_cents=lambda owner=False: 2),
    "enforce_prompt_gate": gate,
    "adult_gate_refusal": lambda *a: None,
    "_api_job_params": lambda body, model: {
        "resolution": "720p", "mode": None,
        "generated_seconds": 5, "reference_video_seconds": 0,
        "dynamic_range": "standard", "controls": {},
        "plan_segments": [5], "requested_duration": 5,
        "aspect_ratio": "9:16", "native_audio": True,
        "start_image": None, "end_image": None,
        "reference_image_urls": list(
            body.get("reference_image_urls") or []),
        "reference_video_urls": [], "reference_audio_urls": []},
    "classify_input_images": lambda **kw: None,
    "input_gate_refusal": lambda *a: None,
    "api_lane_state": lambda model: {
        "paused": state["mode"] == "pre_hold"},
    "provider_for": lambda *a, **kw: "fal",
    "rate_table": lambda: {"rates": {}},
    "is_owner": lambda user: False,
    "lip_sync_applies": lambda *a: False,
    "ceiling_allows": lambda *a: True,
    "attempt_auto_reload": lambda *a, **kw: False,
    "reload_fail_detail": lambda state_, detail: detail,
    "usage": lambda user: user.setdefault("usage", {}),
    "included_budget_remaining": lambda user: 0.0,
    "included_cost_used": lambda user: 0.0,
    "save_user": save_user,
    "job_is_nsfw": lambda job: False,
    "stamp_input_verdict": lambda job, verdict: None,
    "_index_job": index_job,
    "_store_clone_reference": lambda *a: None,
    "count_generation": lambda user, **kw: counted.append(1),
    "submit_api_job": submit,
    "public_job": lambda job: {
        "id": job["id"], "status": job.get("status"),
        "drama_state": job.get("drama_state")},
    "_indexed_active_records": lambda uid: [
        copy.deepcopy(job) for job in jobs.values()
        if job.get("user_id") == uid
        and job.get("status") in ("queued", "running")],
    "mirror_status": lambda job: jobs.get(job["id"]) or job,
    "_drama_reconcile_child": lambda child, force=True: (
        jobs.get(child["id"]) or child),
    "_fail_stale_job": lambda job: None,
    "_drama_note_provider_cost": lambda rec, child: None,
    "_drama_late_pollable": lambda child: bool(
        child.get("provider_request_id")),
    "_drama_finish_episode": finish,
}
for name in ("_job_index_entry", "_included_epoch", "_user_lock",
             "_account_create_locked", "_drama_retake_claim",
             "_drama_retake_stamp", "_drama_retake_clear",
             "_drama_retake_running", "_drama_retake_parent_done",
             "_drama_drive_retake", "create_api_job",
             "retake_drama_core"):
    exec(fn(name), ns)  # noqa: S102
retake = ns["_account_create_locked"](ns["retake_drama_core"])


def reset(parent=None, rec=None):
    jobs.clear(); dramas.clear(); users.clear()
    for log in (job_writes, holds, submits, indexed, counted,
                finishes):
        log.clear()
    state.update(mode=None, slow=False)
    users["id:u"] = {"id": "u", "plan": "payg", "verified": True,
                     "balance_cents": 1000, "usage": {}}
    job = {"id": "parent", "user_id": "u", "kind": "drama",
           "drama_id": "d", "status": "done",
           "drama_state": "done", "stage": None,
           "created_at": 1.0}
    job.update(parent or {})
    jobs["parent"] = job
    record = {
        "id": "d", "status": "done", "retake_child_id": None,
        "retake_shot_id": None, "retake_child_ids": [],
        "entities": {"people": [],
                     "place": {"reference_urls": []}},
        "shots": [{"id": f"shot{i}", "people": [], "version": 1,
                   "status": "done", "child_job_id": f"old{i}",
                   "child_job_ids": [f"old{i}"]}
                  for i in range(2)]}
    record.update(rec or {})
    dramas["d"] = record
    job_writes.clear()


def call(index=0):
    return retake({"id": "u"}, "parent", index, "ip", "base")


def refused(fn_):
    try:
        fn_()
    except Exception as exc:  # noqa: BLE001
        return exc
    return None


def code(exc):
    return getattr(exc, "status_code", None)


def claim():
    return (dramas.get("d") or {}).get("retake_claim")


def drive():
    return ns["_drama_drive_retake"](
        jobs.get("parent"), dramas.get("d"), users.get("id:u"))


def put_child(child_id, **extra):
    child = {"id": child_id, "user_id": "u",
             "kind": "drama_retake", "drama_parent": "parent",
             "drama_id": "d", "drama_shot_id": "shot0",
             "gallery_public": False, "status": "running",
             "created_at": 4_000_000.0,
             "provider_request_id": "p1"}
    child.update(extra)
    jobs[child_id] = child
    return child


def set_child(child_id, **extra):
    child = jobs.get(child_id)
    child.update(extra)
    jobs[child_id] = child


# Healthy. The claim is on the episode when the hold lands, the
# child is linked and not public in its first write, its index
# entry is not top level, and the free count never moves.
reset()
out = call()
child_id = claim()["child_id"]
first = next(v for k, v in job_writes if k == child_id)
check(out.status_code == 202 and len(holds) == 1
      and holds[0] and holds[0]["child_id"] == child_id
      and submits == [child_id] and counted == []
      and users.get("id:u")["balance_cents"] == 960,
      f"healthy retake {holds} {submits} {counted}")
check(first["kind"] == "drama_retake"
      and first["drama_parent"] == "parent"
      and first["drama_id"] == "d"
      and first["drama_shot_id"] == "shot0"
      and first["gallery_public"] is False
      and indexed[-1][1][3] == 0
      and indexed[-1][0]["gallery_public"] is False,
      f"first child write was an orphan {first} {indexed}")
check(dramas.get("d")["retake_child_ids"] == [child_id]
      and jobs.get("parent")["drama_state"] == "retaking",
      "claim pointers or history missing")

# Healthy concurrency on one shot. One child, one hold, one
# submit, and the waiting tab reads the same work back.
reset()
state["slow"] = True
answers = []


def run():
    try:
        answers.append(call().status_code)
    except Exception as exc:  # noqa: BLE001
        answers.append(code(exc) or repr(exc))


threads = [threading.Thread(target=run) for _ in range(2)]
[t.start() for t in threads]
[t.join() for t in threads]
check(sorted(answers) == [202, 202] and len(holds) == 1
      and len(submits) == 1
      and len([j for j in jobs.values()
               if j.get("kind") == "drama_retake"]) == 1,
      f"concurrent retake made twice {answers} {holds} {submits}")

# Crashes before the child record. After the claim and after
# the saved hold alike, the retry mints nothing and polling
# resets nothing.
for mode, want_holds in (("crash_after_claim", 0),
                         ("crash_after_hold", 1)):
    reset()
    state["mode"] = mode
    exc = refused(call)
    kept = claim()
    check(isinstance(exc, RuntimeError) and kept
          and len(holds) == want_holds and submits == []
          and jobs.get(kept["child_id"]) is None,
          f"{mode} lost its claim {exc} {kept} {holds}")
    exc = refused(call)
    check(code(exc) == 409 and len(holds) == want_holds
          and submits == [] and claim() == kept,
          f"{mode} retry minted again {exc} {holds}")
    polled = drive()
    check(polled["status"] == "running"
          and polled["drama_state"] == "retaking"
          and claim() == kept and submits == [],
          f"{mode} poll reset the unknown {polled}")

# Crashes after the child store and after the submit. The same
# shot adopts the one child, a different shot refuses, and a
# queued claimed child is never submitted by recovery.
for mode, want_submits in (("crash_after_store", 0),
                           ("crash_after_submit", 1)):
    reset()
    state["mode"] = mode
    check(isinstance(refused(call), RuntimeError), mode)
    child_id = claim()["child_id"]
    out = call()
    check(out.status_code == 202 and len(holds) == 1
          and len(submits) == want_submits
          and claim()["child_id"] == child_id,
          f"{mode} was not adopted {holds} {submits}")
    check(code(refused(lambda: call(1))) == 409
          and len(holds) == 1 and len(submits) == want_submits,
          f"{mode} let a second shot charge")

# The record was stamped and the parent still reads done.
reset()
call()
child_id = claim()["child_id"]
parent = jobs.get("parent")
parent.update(status="done", drama_state="done", stage=None)
jobs["parent"] = parent
out = call()
check(out.status_code == 202 and len(holds) == 1
      and len(submits) == 1
      and jobs.get("parent")["drama_state"] == "retaking"
      and claim()["child_id"] == child_id,
      "a done parent hid its paid child")

# A finished child is adopted, swaps once, clears the claim,
# and a later retake of the same shot is fresh paid work.
set_child(child_id, status="done", billed_seconds=5,
          provider_cost_cents=30)
check(call().status_code == 202 and len(holds) == 1,
      "a finished child charged again")
drive()
rec = dramas.get("d")
check(rec["shots"][0]["version"] == 2
      and rec["shots"][0]["child_job_id"] == child_id
      and rec["retake_claim"] is None
      and rec["retake_child_id"] is None
      and finishes == [("parent", False)],
      f"finished child did not swap once {rec} {finishes}")
out = call()
check(out.status_code == 202 and claim()["child_id"] != child_id
      and len(holds) == 2 and len(submits) == 2
      and counted == [],
      "a legit later retake was blocked or counted")

# Money back frees the claim. An error with no released hold
# does not, because that hold may still be stranded.
reset()
call()
first_id = claim()["child_id"]
set_child(first_id, status="error", hold_released=True)
out = call()
check(out.status_code == 202 and claim()["child_id"] != first_id
      and len(holds) == 2,
      "a released child blocked fresh work")
reset()
call()
set_child(claim()["child_id"], status="error")
kept = claim()
check(code(refused(call)) == 409 and len(holds) == 1
      and len(submits) == 1 and claim() == kept,
      "an unreleased error let a second charge")

# Answered refusals roll back. Before the hold, and a failed
# submit whose hold came back. Both leave a done parent that
# can try again.
reset()
state["mode"] = "pre_hold"
check(code(refused(call)) == 503 and claim() is None
      and holds == [] and jobs.get("parent")["status"] == "done",
      "a pre hold refusal kept its claim")
state["mode"] = None
check(call().status_code == 202 and len(holds) == 1,
      "work after a pre hold refusal failed")
reset()
state["mode"] = "submit_failure"
check(code(refused(call)) == 503 and claim() is None
      and jobs.get("parent")["drama_state"] == "done"
      and users.get("id:u")["balance_cents"] == 1000
      and len(dramas.get("d")["retake_child_ids"]) == 1,
      "a failed submit kept its claim or its money")
check(call().status_code == 202 and len(submits) == 2,
      "work after a failed submit failed")

# A refunded finished child never swaps in. The driver clears
# the live claim and keeps the late child recorded.
reset()
call()
child_id = claim()["child_id"]
set_child(child_id, status="done", hold_released=True)
drive()
rec = dramas.get("d")
check(rec["shots"][0]["version"] == 1
      and rec["retake_claim"] is None
      and rec["late_retake_child_id"] == child_id
      and rec["retake_child_ids"] == [child_id]
      and jobs.get("parent")["status"] == "done",
      f"a late refunded child was lost or swapped {rec}")

# Older records. A named running child is adopted and claimed,
# a named missing child mints nothing and polling leaves it,
# and a linked active child no record names is adopted.
reset(rec={"retake_child_id": "legacy",
           "retake_shot_id": "shot0",
           "retake_child_ids": ["legacy"]})
put_child("legacy")
check(call().status_code == 202 and holds == []
      and submits == [] and claim()["child_id"] == "legacy"
      and jobs.get("parent")["drama_state"] == "retaking",
      "a legacy child was charged again")
reset(parent={"status": "running", "drama_state": "retaking"},
      rec={"retake_child_id": "gone", "retake_shot_id": "shot0",
           "retake_child_ids": ["gone"]})
check(code(refused(call)) == 409 and holds == []
      and submits == [], "a legacy missing child minted")
check(drive()["drama_state"] == "retaking"
      and dramas.get("d")["retake_child_id"] == "gone",
      "polling reset a legacy unknown")
reset()
put_child("linked")
check(call().status_code == 202 and holds == []
      and submits == [] and claim()["child_id"] == "linked",
      "a linked active child was charged again")
reset()
put_child("one")
put_child("two", drama_shot_id="shot1")
check(code(refused(call)) == 409 and holds == [],
      "two linked children were guessed at")

# Trusted identity is server only. An existing trusted id
# refuses before the hold, and a customer body naming an id
# or linkage stamps none of it.
reset()
user = users.get("id:u")
exc = refused(lambda: ns["create_api_job"](
    user, {}, "grok15", "base", "pack", "",
    _trusted_job_id="parent"))
check(code(exc) == 409 and holds == [] and submits == []
      and users.get("id:u")["balance_cents"] == 1000,
      "an existing trusted id was charged")
out = ns["create_api_job"](
    users.get("id:u"),
    {"_trusted_job_id": "evil", "id": "evil",
     "kind": "drama_retake", "drama_parent": "parent",
     "drama_id": "d", "drama_shot_id": "shot0",
     "gallery_public": False,
     "_trusted_job_fields": {"kind": "drama_retake"}},
    "grok15", "base", "pack", "")
made = jobs.get(json.loads(out.body)["id"])
check(made["id"] != "evil" and "kind" not in made
      and "drama_parent" not in made and "drama_id" not in made
      and "drama_shot_id" not in made
      and "gallery_public" not in made,
      f"a customer body supplied trusted identity {made}")

# 2026-12-18: the ToAPIs exclusion pin is retired.
# Jack's cheapest-route order wires ToAPIs in code;
# the deploy gate stays a separate decision.
check("toapis" in SRC.lower(), "ToAPIs wiring missing")
if failures:
    print("FAIL check_drama_retake_crash")
    for failure in failures:
        print(" -", failure)
    sys.exit(1)
print("PASS check_drama_retake_crash")
