"""Failed templates give their one generation back once.

Local stores only. No Modal, worker, render, generation, or spend.
"""

import ast
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).parent.parent
SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)
failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)


jobs = {}
users = {}
meta = {"freecount:total": 1}
index = {"ids": []}
ns = {
    "jobs": jobs, "users": users, "meta": meta,
    "_now": lambda: 2_000_000.0,
    "_user_job_index": lambda _uid: index,
    "_dict_get_many": lambda store, keys: [store.get(k) for k in keys],
    "_user_lock": lambda _uid: threading.RLock(),
    "usage": lambda user: user.setdefault("usage", {}),
    "free_jobs_total": lambda user: int(user.get("free_jobs_total") or 0),
    "save_user": lambda user: users.__setitem__(f"id:{user['id']}", user),
}
nodes = [next(node for node in ast.walk(TREE)
              if isinstance(node, ast.FunctionDef)
              and node.name == name)
         for name in ("_daily_deleted_count", "_hf_daily_used",
                      "_restore_template_generation")]
exec(compile(ast.Module(body=nodes, type_ignores=[]),
             "template failure restore", "exec"), ns)

free = {"id": "free", "free_jobs_total": 1,
        "usage": {"free_jobs": 1}}
paid = {"id": "paid", "free_jobs_total": 4,
        "usage": {"free_jobs": 4}}
users.update({"id:free": free, "id:paid": paid})
free_job = {"id": "f1", "user_id": "free", "kind": "template",
            "free_tier": True, "status": "error"}
paid_job = {"id": "p1", "user_id": "paid", "kind": "template",
            "free_tier": False, "status": "error"}
live_job = {"id": "p2", "user_id": "paid", "kind": "template",
            "status": "queued"}
jobs.update({j["id"]: j for j in (free_job, paid_job, live_job)})
day = 2_000_000.0 - (2_000_000.0 % 86400)
index["ids"] = [["p1", day + 1, "template", True],
                ["p2", day + 2, "template", True],
                ["old", day - 1, "template", True]]

check(ns["_restore_template_generation"](free_job),
      "free failure was not restored")
check(free["free_jobs_total"] == 0
      and free["usage"]["free_jobs"] == 0
      and meta["freecount:total"] == 0,
      "free counters did not return")
check(not ns["_restore_template_generation"](free_job)
      and free["free_jobs_total"] == 0,
      "duplicate failure restored twice")
check(ns["_hf_daily_used"](paid) == 2, "daily count lost live jobs")
check(ns["_restore_template_generation"](paid_job),
      "paid failure was not restored")
check(paid["free_jobs_total"] == 3
      and meta["freecount:total"] == 0
      and ns["_hf_daily_used"](paid) == 1,
      "paid generation or daily job did not return")
check(not ns["_restore_template_generation"](
    {"id": "v1", "user_id": "paid", "kind": "video"}),
    "a video job used template restoration")


def func_src(name):
    for node in ast.walk(TREE):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and node.name == name:
            return ast.get_source_segment(SRC, node) or ""
    return ""


for name in ("hf_next_job", "hf_job_file", "hf_job_fail"):
    check("_restore_template_generation" in func_src(name),
          f"{name} can fail a template without restoration")

if failures:
    print("FAIL")
    for failure in failures:
        print("-", failure)
    sys.exit(1)
print("PASS check_template_failure_restore")
