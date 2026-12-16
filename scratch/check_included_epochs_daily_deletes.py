#!/usr/bin/env python3
"""Included budget epochs and daily cap deletion counters.

Offline only. The real helpers and accounting functions are
extracted from app.py and run against fake stores and a fake
clock. No Modal, deploy, generation, render, upload, provider,
payment, credential, or spend.

Run:  python3 scratch/check_included_epochs_daily_deletes.py
"""
import ast
import copy as _copy
import hashlib
import threading
import time
import uuid
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).parent.parent
failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)


SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)


def func_src(name):
    for node in ast.walk(TREE):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and node.name == name:
            out = ast.get_source_segment(SRC, node) or ""
            lines = [x for x in out.splitlines()
                     if not x.strip().startswith("@")]
            pad = len(lines[0]) - len(lines[0].lstrip())
            return "\n".join(x[pad:] if len(x) >= pad else x
                             for x in lines)
    raise AssertionError(name)


class HTTPException(Exception):
    def __init__(self, status_code=400, detail=""):
        self.status_code = status_code
        self.detail = detail


class FakeDict(dict):
    """Modal Dict copy semantics: values cross by value."""

    def get(self, key, default=None):
        return _copy.deepcopy(super().get(key, default))

    def __getitem__(self, key):
        return _copy.deepcopy(super().__getitem__(key))

    def __setitem__(self, key, value):
        super().__setitem__(key, _copy.deepcopy(value))


DAY = 86400.0 * 20000
clock = {"now": DAY + 3600.0, "period": "2026-12"}
jobs, users, meta = FakeDict(), FakeDict(), FakeDict()
indexes = {}
hook = {"vanish": None, "restore": None}


def save_user(user):
    users[f"id:{user['id']}"] = user


def unindex(uid, job_id):
    ent = indexes.get(uid) or {"ids": [], "active": []}
    ent["ids"] = [e for e in ent["ids"] if e[0] != job_id]
    ent["active"] = [a for a in ent.get("active", []) if a != job_id]
    indexes[uid] = ent


def tombstone(job):
    # Test hooks for the race the terminal re-read exists for:
    # another delete wins first, or the stored record gains a
    # restoration stamp after this call first read it.
    if hook["vanish"] == job.get("id"):
        jobs.pop(job["id"], None)
        unindex(job.get("user_id"), job["id"])
    if hook["restore"] == job.get("id"):
        stored = jobs.get(job["id"])
        stored["generation_restored"] = True
        jobs[job["id"]] = stored


pricing = SimpleNamespace(
    production_cost_per_second=lambda: 2.0,
    rates_for_selection=lambda *a: {},
    per_second_lane_cost_cents=lambda *a: 2.0,
    flat_clip_cost_cents=lambda *a: None,
)
ns = {
    "threading": threading, "hashlib": hashlib, "_copy": _copy,
    "uuid": uuid, "time": time, "jobs": jobs, "users": users,
    "meta": meta, "pricing": pricing, "Request": object,
    "HTTPException": HTTPException,
    "Cookie": lambda default="": default,
    "_now": lambda: clock["now"],
    "_period": lambda: clock["period"],
    "_LIST_LOCKS": tuple(threading.RLock() for _ in range(128)),
    "_USER_LOCKS": {}, "_USER_LOCKS_GUARD": threading.Lock(),
    "MAX_CHARACTERS": 5,
    "_USER_DELTA_FIELDS": ("balance_cents", "net_paid_cents",
                           "cost_settled_cents", "free_jobs_total"),
    "save_user": save_user, "_save_user_record": save_user,
    "rate_table": lambda: {"rates": {}},
    "_restore_house_generation": lambda job: False,
    "require_user": lambda r, c: {"id": "u1"},
    "_user_job_index": lambda uid: _copy.deepcopy(
        indexes.get(uid) or {"ids": [], "active": []}),
    "_dict_get_many": lambda store, keys: [store.get(k) for k in keys],
    "write_job_tombstone": tombstone, "_unindex_job": unindex,
    "_gallery_cache_clear": lambda j: None,
    "legal_hold_active": lambda j: False,
    "_delete_own_child_jobs": lambda j: None,
    "_unlink_job_files": lambda j, job=None: [],
    "stamp_content_hash": lambda j, p: None,
    "FILES_DIR": Path("/tmp"),
    "data_volume": SimpleNamespace(commit=lambda: None),
    "dramas": FakeDict(),
}
for name in (
        "_list_lock", "_user_lock", "_included_epoch",
        "_reset_included_usage", "_included_epoch_current",
        "_daily_deleted_count", "_note_daily_cap_deletion",
        "_merge_characters", "_merge_user_record", "_clip_usage",
        "_clip_release_hold", "sweep_expired_meta", "usage",
        "included_cost_used", "release_hold", "settle_fal_job",
        "_restore_house_image", "_restore_house_video",
        "_settle_comfy_partial", "_hf_daily_used",
        "_shorts_daily_used", "delete_job"):
    exec(func_src(name), ns)  # noqa: S102


def reset(cost=100.0, seconds=50.0, epoch="e1", **extra):
    jobs.clear(); users.clear(); meta.clear(); indexes.clear()
    hook.update(vanish=None, restore=None)
    clock.update(now=DAY + 3600.0, period="2026-12")
    u = {"period": "2026-12", "free_jobs": 4,
         "included_cost_cents": cost, "included_seconds": seconds}
    if epoch is not None:
        u["included_epoch"] = epoch
    user = {"id": "u1", "plan": "creator", "balance_cents": 1000,
            "cost_settled_cents": 500.0, "free_jobs_total": 4,
            "usage": u}
    user.update(extra)
    users["id:u1"] = user
    return user


def account():
    return users["id:u1"]


def counters():
    u = account()["usage"]
    return u["included_cost_cents"], u["included_seconds"]


def refuses(fn, status, msg):
    try:
        fn()
        check(False, msg)
    except HTTPException as exc:
        check(exc.status_code == status, msg)


# -- helpers, legacy records, calendar rollover ---------------------------
legacy_u = {"included_cost_cents": 9.0, "included_seconds": 3.0}
check(ns["_included_epoch"]({}) == ""
      and ns["_included_epoch_current"]({}, legacy_u),
      "legacy job and legacy usage stopped matching")
ns["_reset_included_usage"](legacy_u)
first_epoch = legacy_u["included_epoch"]
check(legacy_u["included_cost_cents"] == 0.0
      and legacy_u["included_seconds"] == 0.0
      and len(first_epoch) == 32
      and not ns["_included_epoch_current"]({}, legacy_u),
      "a reset kept counters or left a legacy job current")
ns["_reset_included_usage"](legacy_u)
check(legacy_u["included_epoch"] != first_epoch,
      "two resets named the same epoch")

for fn_name in ("usage", "_clip_usage"):
    user = reset()
    user["usage"]["period"] = "2026-11"
    users["id:u1"] = user
    rolled = ns[fn_name](user)
    check(rolled["period"] == "2026-12"
          and rolled["free_jobs"] == 0
          and rolled["included_cost_cents"] == 0.0
          and rolled["included_seconds"] == 0.0
          and rolled["included_epoch"] not in ("", "e1"),
          f"{fn_name} rolled the month without a new epoch")

# -- per second release and settle ----------------------------------------
def api_job(epoch="e1", **extra):
    job = {"id": "j1", "user_id": "u1", "status": "running",
           "model": "m", "resolution": "720p",
           "duration_seconds": 10.0, "hold_kind": "included",
           "hold_amount": 100.0, "cap_raw_cents": 100.0}
    if epoch is not None:
        job["included_epoch"] = epoch
    job.update(extra)
    jobs["j1"] = job
    return job


reset(cost=100.0)
job = api_job(hold_amount=40.0)
ns["release_hold"](job)
check(counters() == (60.0, 50.0) and job["hold_released"],
      "a same epoch hold did not release")
reset(cost=100.0, epoch="e2")
job = api_job(epoch="e1", hold_amount=40.0)
ns["release_hold"](job)
check(counters() == (100.0, 50.0) and job["hold_released"]
      and jobs["j1"]["hold_released"],
      "an old epoch hold erased new usage or lost its stamp")
reset(cost=100.0, epoch=None)
job = api_job(epoch=None, hold_amount=40.0)
ns["release_hold"](job)
check(counters() == (60.0, 50.0),
      "a legacy hold no longer refunds a legacy budget")
reset(cost=100.0, epoch="e2")
job = api_job(epoch=None, hold_amount=40.0)
ns["release_hold"](job)
check(counters() == (100.0, 50.0),
      "a legacy hold erased usage from after the first reset")

# Raw cost is 2 cents a second for 10 seconds, so an included
# hold of 100 returns 80 only inside its own epoch. The settled
# cost ceiling and the job stamps land either way.
reset(cost=130.0)
job = api_job()
ns["settle_fal_job"](job)
check(counters() == (50.0, 50.0) and job["settled"]
      and job["budget_cost_cents"] == 20.0
      and account()["cost_settled_cents"] == 520.0,
      "a same epoch settle moved")
reset(cost=50.0, epoch="e2")
job = api_job(epoch="e1")
ns["settle_fal_job"](job)
check(counters() == (50.0, 50.0) and job["settled"]
      and job["budget_cost_cents"] == 20.0
      and job["raw_cost_cents"] == 20.0
      and account()["cost_settled_cents"] == 520.0,
      "an old epoch settle erased new usage or skipped accounting")

# -- Clip keeps its month guard and gains the epoch guard -----------------
def clip_job(epoch="e1", period="2026-12"):
    job = {"id": "c1", "user_id": "u1", "kind": "clip_job",
           "status": "error", "hold_kind": "included",
           "hold_amount": 30.0, "hold_period": period,
           "created_at": DAY, "included_epoch": epoch}
    jobs["c1"] = job
    return job


reset(cost=80.0)
job = clip_job()
ns["_clip_release_hold"](job)
check(counters()[0] == 50.0 and job["hold_released"],
      "a same month same epoch Clip hold did not release")
reset(cost=80.0, epoch="e2")
job = clip_job(epoch="e1")  # a plan reset inside the same month
ns["_clip_release_hold"](job)
check(counters()[0] == 80.0 and job["hold_released"],
      "a same month old epoch Clip hold erased new usage")
reset(cost=80.0)
job = clip_job(period="2026-11")
ns["_clip_release_hold"](job)
check(counters()[0] == 80.0 and job["hold_released"],
      "the Clip month guard went away")

# -- house restores and the comfy partial ---------------------------------
for fn_name, extra in (
        ("_restore_house_image", {"kind": "image"}),
        ("_restore_house_video", {})):
    for epoch, want, label in (("e1", (60.0, 30.0), "same"),
                               ("e0", (100.0, 50.0), "old")):
        reset()
        job = {"id": "h1", "user_id": "u1", "status": "error",
               "charged_cents": 10, "included_cost_cents": 40.0,
               "included_seconds": 20.0, "included_epoch": epoch,
               "cost_cents": 25.0, **extra}
        ns[fn_name](job)
        # The image lane never debited seconds, so only the
        # video restore moves them.
        if fn_name == "_restore_house_image" and label == "same":
            want = (60.0, 50.0)
        check(counters() == want and job["included_released"]
              and job["refunded"] and job["cost_released"]
              and account()["balance_cents"] == 1010
              and account()["cost_settled_cents"] == 475.0,
              f"{fn_name} {label} epoch restore moved "
              f"({counters()}, {account()})")

for epoch, want, label in (("e1", (70.0, 35.0), "same"),
                           ("e0", (100.0, 50.0), "old")):
    reset()
    job = {"id": "p1", "user_id": "u1", "segments_total": 4,
           "segments_done": 1, "charged_cents": 100,
           "included_cost_cents": 40.0, "included_seconds": 20.0,
           "included_epoch": epoch, "cost_cents": 40.0}
    ns["_settle_comfy_partial"](job)
    check(counters() == want
          and job["included_cost_cents"] == 10.0
          and job["included_seconds"] == 5.0
          and job["partial_included_released"]
          and job["charged_cents"] == 25
          and job["cost_cents"] == 10.0
          and account()["balance_cents"] == 1075,
          f"comfy partial {label} epoch moved ({counters()}, {job})")

# -- the user store merge ---------------------------------------------------
def record(cost, seconds, epoch="e1", period="2026-12", free=4,
           balance=1000):
    return {"id": "u1", "balance_cents": balance,
            "usage": {"period": period, "free_jobs": free,
                      "included_cost_cents": cost,
                      "included_seconds": seconds,
                      "included_epoch": epoch}}


merge = ns["_merge_user_record"]
# Stale caller after a stored reset: included changes drop,
# the balance and free count still compose.
out = merge(record(100.0, 50.0), record(10.0, 5.0, epoch="e2"),
            record(60.0, 30.0, free=5, balance=900))
check(out["usage"]["included_cost_cents"] == 10.0
      and out["usage"]["included_seconds"] == 5.0
      and out["usage"]["included_epoch"] == "e2"
      and out["usage"]["free_jobs"] == 5
      and out["balance_cents"] == 900,
      f"a stale caller landed included changes after a reset {out}")
# A stored calendar move alone also bars the stale counters.
out = merge(record(100.0, 50.0),
            record(10.0, 5.0, period="2027-01"),
            record(60.0, 30.0))
check(out["usage"]["included_cost_cents"] == 10.0
      and out["usage"]["period"] == "2027-01",
      "a stale caller landed included changes after a rollover")
# Caller reset, counters unchanged from its base zero: absolute
# zeros must still beat what another writer spent meanwhile.
out = merge(record(0.0, 0.0), record(50.0, 20.0),
            record(0.0, 0.0, epoch="e2"))
check(out["usage"]["included_cost_cents"] == 0.0
      and out["usage"]["included_seconds"] == 0.0
      and out["usage"]["included_epoch"] == "e2",
      f"a reset to the base zero was read as unchanged {out}")
# Caller reset then debited: absolute, never a delta.
out = merge(record(100.0, 50.0), record(150.0, 70.0),
            record(7.0, 2.0, epoch="e2", free=5))
check(out["usage"]["included_cost_cents"] == 7.0
      and out["usage"]["included_seconds"] == 2.0
      and out["usage"]["free_jobs"] == 5,
      f"a caller reset composed as a delta {out}")
# Same epoch writers compose exactly as before.
out = merge(record(100.0, 50.0), record(130.0, 60.0),
            record(60.0, 30.0))
check(out["usage"]["included_cost_cents"] == 90.0
      and out["usage"]["included_seconds"] == 40.0,
      f"same epoch counters stopped composing {out}")

# -- daily caps survive deletion --------------------------------------------
def add_job(job_id, kind="template", created=None, **extra):
    job = {"id": job_id, "user_id": "u1", "kind": kind,
           "status": "done", "content_sha256": "x",
           "created_at": DAY + 60.0 if created is None else created}
    job.update(extra)
    jobs[job_id] = job
    ent = indexes.setdefault("u1", {"ids": [], "active": []})
    ent["ids"].append([job_id, job["created_at"], kind, True])
    return job


def delete(job_id):
    return ns["delete_job"](job_id, object(), "")


def used(kind="template"):
    fn = ns["_hf_daily_used"] if kind == "template" \
        else ns["_shorts_daily_used"]
    return fn({"id": "u1"})


reset()
for i in range(20):
    add_job(f"t{i}")
for i in range(3):
    add_job(f"s{i}", kind="short")
check(used() == 20 and used("short") == 3, "the scan moved")
check(delete("t0") == {"status": "deleted"} and used() == 20
      and meta["dailydeleted:u1"] == {
          "day": DAY, "template": 1, "short": 0},
      "deleting a done template reopened the paid daily cap")
refuses(lambda: delete("t0"), 404, "a duplicate delete answered")
check(used() == 20
      and meta["dailydeleted:u1"]["template"] == 1,
      "a duplicate delete counted twice")
check(used("short") == 3, "a template delete moved the shorts cap")
delete("s0")
check(used("short") == 3 and used() == 20
      and meta["dailydeleted:u1"]["short"] == 1,
      "the shorts counter is not independent")
# The duplicate that wins between the first read and the lock:
# the terminal re-read finds nothing and counts nothing.
hook["vanish"] = "t1"
refuses(lambda: delete("t1"), 404,
        "a job gone at the terminal re-read still deleted")
hook["vanish"] = None
check(meta["dailydeleted:u1"]["template"] == 1,
      "a job gone at the terminal re-read was counted")

# Restored work never counted, unrestored failures and free
# work count exactly the way the surviving scan counted them.
reset()
add_job("restored", status="error", generation_restored=True)
add_job("fresh-restored", status="error")
add_job("failed", status="error")
add_job("free", free_tier=True)
check(used() == 3, "the scan counted a restored job")
delete("restored")
check("dailydeleted:u1" not in meta and used() == 3,
      "deleting restored work took a daily place")
hook["restore"] = "fresh-restored"
delete("fresh-restored")
hook["restore"] = None
check("dailydeleted:u1" not in meta and used() == 2,
      "the deletion counter read the stale copy, not the fresh one")
delete("failed")
delete("free")
check(used() == 2 and meta["dailydeleted:u1"]["template"] == 2,
      "an unrestored failure or a free job lost its daily place")

# Yesterday touches nothing, with or without a counter today.
reset()
add_job("old", created=DAY - 60.0)
delete("old")
check("dailydeleted:u1" not in meta and used() == 0,
      "deleting yesterday's work created a counter today")
add_job("today")
add_job("older", created=DAY - 86400.0)
delete("today")
before = meta["dailydeleted:u1"]
delete("older")
check(meta["dailydeleted:u1"] == before and used() == 1,
      "deleting yesterday's work touched today's counter")

# The next UTC day starts clean, the sweep drops the old
# record, and a deletion that day names the new day.
add_job("survivor")
check(used() == 2, "scan plus counter drifted before midnight")
clock["now"] = DAY + 86400.0 + 60.0
check(used() == 0, "yesterday's counter or jobs held the new day")
meta["dailydeleted:u2"] = {"day": DAY + 86400.0,
                           "template": 1, "short": 0}
ns["sweep_expired_meta"]()
check("dailydeleted:u1" not in meta
      and "dailydeleted:u2" in meta,
      "the meta sweep kept an old daily counter or took today's")
add_job("new-day", created=DAY + 86400.0 + 30.0)
delete("new-day")
check(used() == 1
      and meta["dailydeleted:u1"]["day"] == DAY + 86400.0,
      "a new day deletion did not name the new day")

# -- source pins where behavior is impractical offline ----------------------
for fn_name, stamp in (
        ("create_api_job", '"included_epoch": _included_epoch(u)'),
        ("create_job_core", '"included_epoch": _included_epoch(u)'),
        ("create_image_core", '"included_epoch": _included_epoch(u)'),
        ("create_clip_core", '"included_epoch": _included_epoch(u)'),
        ("create_drama_core",
         '"included_epoch": _included_epoch(user.get("usage"))')):
    check(func_src(fn_name).count(stamp) == 1,
          f"{fn_name} lost its included epoch stamp")
check(SRC.count('"included_epoch": _included_epoch(') == 5,
      "the epoch stamps are no longer exactly the five job records")
for fn_name, count in (("usage", 1), ("_clip_usage", 1),
                       ("settle_plan_renewal", 1),
                       ("stripe_webhook", 2),
                       ("_grant_creator_paid_month", 1)):
    check(func_src(fn_name).count("_reset_included_usage(") == count,
          f"{fn_name} resets the included budget off the helper")
check(SRC.count('u["included_seconds"] = 0.0') == 1
      and SRC.count('u["included_cost_cents"] = 0.0') == 1,
      "a reset site zeroes counters without naming an epoch")
fields = SRC.split("_WORKER_ACCOUNTING_FIELDS = (", 1)[1].split(")", 1)[0]
check('"included_epoch"' in fields,
      "a worker copy can overwrite the stored included epoch")
check("_included_epoch_current(job, u)" in func_src("mirror_status"),
      "the legacy partial refund lost its epoch guard")
drama = func_src("create_drama_core")
check(drama.index("_drama_hold_rails(user, est)")
      < drama.index('"included_epoch"'),
      "the Drama parent stamps an epoch read before its hold")
delete_src = func_src("delete_job")
check(delete_src.index("_drama_settle_finished")
      < delete_src.index('with _user_lock(user["id"]):')
      < delete_src.index("_note_daily_cap_deletion(fresh)")
      < delete_src.index("del jobs[job_id]")
      < delete_src.index('_unindex_job(user["id"], job_id)'),
      "delete lock, counter, record, and index order moved")
check("with _list_lock(key):" in func_src("_note_daily_cap_deletion")
      and "no transaction" in func_src("_note_daily_cap_deletion"),
      "the daily counter lost its list lock or fail closed note")
check("TEMPLATE_DAILY_CAP_PAID = 20" in SRC
      and "SHORTS_DAILY_CAP_PAID = 20" in SRC,
      "a daily cap moved")

if failures:
    print("FAIL")
    for failure in failures:
        print(" -", failure)
    raise SystemExit(1)
print("included epochs and daily deletes ok")
