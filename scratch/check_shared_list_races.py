#!/usr/bin/env python3
"""Shared list races and the library image cut. Local fixtures
only, no Modal call, no network.

The per-user and global job indexes, the worker claim queues,
the rate-limit windows, and the API key index are whole-record
read-modify-writes. The fixture store deep copies on every
read and pauses there, the way a remote Dict does, so an
unlocked pair of threads really does write the same stale
list back. The library cut is the live owner defect of
2026-12-16: fifty videos newer than every image left the
library saying "No images yet" while the studio showed three.
"""
import ast
import copy
import hashlib
import secrets as pysecrets
import threading
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).parent.parent
SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)
NODES = {}
for node in ast.walk(TREE):
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        NODES.setdefault(node.name, node)


def src(name):
    return ast.get_source_segment(SRC, NODES[name])


failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)


class Store(dict):
    def get(self, key, default=None):
        time.sleep(0.002)
        return copy.deepcopy(super().get(key, default))

    def __setitem__(self, key, value):
        super().__setitem__(key, copy.deepcopy(value))


def run_threads(calls):
    threads = [threading.Thread(target=call) for call in calls]
    for t in threads:
        t.start()
    for t in threads:
        t.join()


jobs, user_jobs, meta = Store(), Store(), Store()
ns = {
    "jobs": jobs, "user_jobs": user_jobs, "meta": meta,
    "hashlib": hashlib, "threading": threading, "time": time,
    "_LIST_LOCKS": tuple(threading.RLock() for _ in range(128)),
    "JOB_INDEX_ALL_KEY": "__all__", "JOB_INDEX_GLOBAL_CAP": 2500,
    "JOB_INDEX_FLAG": "job_index:v1", "_now": lambda: 4000000.0,
    "mirror_status": lambda j: j,
    "public_job": lambda j, queue_position=None: {
        "id": j["id"], "kind": j.get("kind"),
        "created_at": j["created_at"], "status": j["status"]},
    "gallery_visible": lambda j, owner=None: True,
}
for name in ("_list_lock", "_job_index_entry", "_note_claimable",
             "_rewrite_claim_queue", "_index_job", "_unindex_job",
             "_job_index_ensure", "_user_job_index", "_dict_get_many",
             "_indexed_records", "_indexed_active_records",
             "_prune_active", "_rate_limited", "_claim_candidates",
             "list_jobs_core"):
    exec(src(name), ns)

# Overlapping creates for one account, plus other accounts
# writing the global list at the same time: nothing vanishes.
def make(i):
    uid = "u1" if i < 24 else f"u{i}"
    job = {"id": f"j{i}", "user_id": uid, "kind": "template",
           "status": "queued", "created_at": 1000 + i}
    jobs[job["id"]] = job
    ns["_index_job"](job)


run_threads([lambda i=i: make(i) for i in range(36)])
ent = user_jobs["u1"]
check({e[0] for e in ent["ids"]} == {f"j{i}" for i in range(24)},
      "overlapping creates lost jobs from the owner's index")
check(set(ent["active"]) == {f"j{i}" for i in range(24)},
      "overlapping creates lost active jobs")
check({e[0] for e in user_jobs["__all__"]["ids"]}
      == {f"j{i}" for i in range(36)},
      "overlapping creates lost jobs from the global index")
check(set(meta["claimq:hf"]) == {f"j{i}" for i in range(36)},
      "overlapping creates lost jobs from the claim queue")

# A delete and a prune racing creates keep the creates.
run_threads([
    lambda: ns["_unindex_job"]("u1", "j0"),
    lambda: ns["_prune_active"]("u1", {"j1"}),
    lambda: make(100) if False else ns["_index_job"](
        {"id": "jnew", "user_id": "u1", "kind": "image",
         "status": "queued", "created_at": 5000}),
])
ent = user_jobs["u1"]
check("jnew" in {e[0] for e in ent["ids"]}
      and "j0" not in {e[0] for e in ent["ids"]},
      "a delete racing a create lost one of them")
check("j1" not in ent["active"] and "jnew" in ent["active"],
      "a prune racing a create lost one of them")

# A claim rewrite keeps jobs that queued while it worked.
meta["claimq:hf"] = ["a", "dead", "new1", "new2"]
ns["_rewrite_claim_queue"]("hf", ["a", "dead"], ["a"])
check(meta["claimq:hf"] == ["a", "new1", "new2"],
      "a pruned claim queue dropped jobs queued meanwhile")

# The real claim scan: a job queues up mid-scan, off the
# snapshot, and is still on the queue for the next poll.
jobs.clear(); meta["claimq:hf"] = ["dead"]
jobs["dead"] = {"id": "dead", "kind": "template", "status": "done"}
jobs["s"] = {"id": "s", "kind": "template", "status": "queued"}
added = []


def match(job):
    if job["id"] == "s" and not added:
        added.append(1)
        jobs["late"] = {"id": "late", "kind": "template",
                        "status": "queued"}
        meta["claimq:hf"] = ["dead", "late"]
    return job.get("status") == "queued"


found = ns["_claim_candidates"]("hf", match)
check([j["id"] for j in found] == ["s"], "claim scan found the wrong jobs")
check(meta["claimq:hf"] == ["s", "late"],
      "a job queued during the claim scan fell off its queue")

# Rate windows count every overlapping call, exactly.
answers = []
run_threads([lambda: answers.append(
    ns["_rate_limited"]("login", "x", 10)) for _ in range(20)])
check(answers.count(False) == 10 and answers.count(True) == 10,
      f"rate window counted {answers.count(False)} of 10 allowed")
check(meta["rl:login:x"]["count"] == 20, "rate window lost counts")

# API keys: the cap and the account index are one boundary.
store = Store()
kns = {"hashlib": hashlib, "pysecrets": pysecrets, "uuid": uuid,
       "time": time, "threading": threading,
       "_API_KEY_LOCK": threading.Lock(), "API_KEY_PREFIX": "mf_live_"}
for name in ("api_key_digest", "api_key_create", "api_key_entries",
             "api_key_active_count", "api_key_resolve", "api_key_revoke"):
    exec(src(name), kns)
made = []
run_threads([lambda i=i: made.append(kns["api_key_create"](
    store, "u1", f"k{i}", max_active=5)) for i in range(12)])
live = [m for m in made if m[1] is not None]
check(len(live) == 5 and kns["api_key_active_count"](store, "u1") == 5,
      "overlapping key creates passed the live cap")
check(len(store["user:u1"]) == 5,
      "overlapping key creates lost keys from the account index")
check(all(kns["api_key_resolve"](store, full) for full, _ in live),
      "a shown key does not resolve")
check(sum(1 for m in made if m == (None, None)) == 7,
      "a full account stored a key anyway")
kns["api_key_revoke"](store, "u1", live[0][1]["id"])
check(kns["api_key_create"](store, "u1", "again", max_active=5)[1],
      "revoking one key did not free its place")
check("max_active=API_KEY_MAX_PER_ACCOUNT" in src("create_api_key"),
      "the endpoint checks the cap outside the create lock")

# The live library defect: sixty videos newer than three
# images. The studio showed the images, the library did not.
jobs.clear(); user_jobs.clear(); meta.clear()
for i in range(3):
    jobs[f"im{i}"] = {"id": f"im{i}", "user_id": "u1", "kind": "image",
                      "status": "done", "created_at": 100 + i}
for i in range(60):
    jobs[f"v{i}"] = {"id": f"v{i}", "user_id": "u1",
                     "kind": "generation", "status": "done",
                     "created_at": 1000 + i}
full = ns["list_jobs_core"]({"id": "u1"}, False)["jobs"]
check([j["id"] for j in full if j["kind"] == "image"]
      == ["im2", "im1", "im0"],
      "the library cut still hides images behind newer videos")
check(len([j for j in full if j["kind"] != "image"]) == 50,
      "the library video cut changed size")
check(full[0]["created_at"] >= full[-1]["created_at"],
      "the full list is not most recent first")
recent = ns["list_jobs_core"]({"id": "u1"}, True)
check(len(recent["jobs"]) == 6 and recent["total_videos"] == 60
      and recent["total_images"] == 3,
      "the studio recent cut or its totals changed")

# Elements live inside a character, where the records are.
check("Outfits and elements" in SRC and 'id="lib-elements"' in SRC,
      "the character elements editor is gone")
for name in ("_index_job", "_unindex_job", "_job_index_ensure",
             "_indexed_records", "_prune_active", "_note_claimable",
             "_rate_limited"):
    check("_list_lock(" in src(name), f"{name} writes a shared list unlocked")
check('meta[f"claimq:{family}"] =' not in src("_claim_candidates"),
      "the claim scan still replaces the whole queue")

if failures:
    print("FAIL")
    for failure in failures:
        print("-", failure)
    raise SystemExit(1)
print("shared list races ok")
