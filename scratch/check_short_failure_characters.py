"""Failed shorts restore once. Agents can list saved characters.

Local stores only. No Modal, worker, render, generation, or spend.
"""

import ast
import copy
import sys
import threading
import uuid
from pathlib import Path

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


def node(name):
    return next(n for n in ast.walk(TREE)
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                and n.name == name)


def func_src(name):
    return ast.get_source_segment(SRC, node(name)) or ""


jobs = {}
users = {}
meta = {"freecount:total": 1}
index = {"ids": []}
locks = {}
ns = {
    "jobs": jobs, "users": users, "meta": meta, "uuid": uuid,
    "_now": lambda: 2_000_000.0,
    "_period": lambda: "2026-12",
    "_user_job_index": lambda _uid: index,
    "_dict_get_many": lambda store, keys: [store.get(k) for k in keys],
    "_user_lock": lambda uid: locks.setdefault(uid, threading.RLock()),
    "is_paid": lambda user: user.get("plan") == "creator",
    "MAX_CHARACTERS": 5, "MAX_CHARACTER_IMAGES": 10,
    "SPEECH_VOICES": ["af_heart"],
    "SPEECH_VOICE_LABELS": {"af_heart": "Standard"},
    "CHARACTER_TRAINING_READY": False,
}
exec(compile(ast.Module(body=[
    node(name) for name in (
        "_reset_included_usage", "_daily_deleted_count",
        "_clip_usage", "_restore_short_generation",
        "_shorts_daily_used", "_public_character",
        "_characters_core")], type_ignores=[]),
    "short failure and characters", "exec"), ns)

free = {"id": "free", "email": "free@example.com", "plan": "free",
        "free_jobs_total": 1,
        "usage": {"period": "2026-12", "free_jobs": 1}}
paid = {"id": "paid", "plan": "creator", "auth_provider": "x",
        "provider_id": "7", "free_jobs_total": 4,
        "usage": {"period": "2026-12", "free_jobs": 4},
        "characters": [{
            "id": "c1", "name": "Mara", "description": "Red coat",
            "voice": "af_heart",
            "images": [{"b64": "PRIVATE", "fal_url": "https://x/p"}],
            "elements": [{"id": "e1", "kind": "prop", "name": "Key",
                          "description": "Brass",
                          "image": {"b64": "PRIVATE2",
                                    "fal_url": "https://x/e"}}],
            "input_verdict": {"score": 1}, "lora_url": "https://x/w",
            "train_status": "none", "created_at": 1}]}
users.update({"id:free": free, "id:paid": paid})
free_job = {"id": "f1", "user_id": "free", "kind": "short",
            "free_tier": True, "status": "error"}
paid_job = {"id": "p1", "user_id": "paid", "kind": "short",
            "free_tier": False, "status": "error",
            "clone_charge_refunded": True}
live_job = {"id": "p2", "user_id": "paid", "kind": "short",
            "status": "queued"}
done_job = {"id": "p3", "user_id": "paid", "kind": "short",
            "status": "done"}
jobs.update({j["id"]: copy.deepcopy(j)
             for j in (free_job, paid_job, live_job, done_job)})
day = 2_000_000.0 - (2_000_000.0 % 86400)
index["ids"] = [["p1", day + 1, "short", True],
                ["p2", day + 2, "short", True],
                ["old", day - 1, "short", True]]

check(ns["_restore_short_generation"](free_job),
      "free failure was not restored")
check(free["free_jobs_total"] == 0
      and free["usage"]["free_jobs"] == 0
      and meta["freecount:total"] == 0,
      "free counters did not return")
check(not ns["_restore_short_generation"](free_job)
      and not ns["_restore_short_generation"](
          {"id": "f1", "user_id": "free", "kind": "short",
           "status": "error"})
      and free["free_jobs_total"] == 0,
      "duplicate failure restored twice")
check(ns["_shorts_daily_used"](paid) == 2, "daily count lost jobs")
check(ns["_restore_short_generation"](paid_job),
      "paid failure was not restored")
check(paid["free_jobs_total"] == 3
      and meta["freecount:total"] == 0
      and ns["_shorts_daily_used"](paid) == 1
      and users.get("x:7") is paid,
      "paid generation, daily short, or social index moved wrong")
check(not ns["_restore_short_generation"](live_job)
      and not ns["_restore_short_generation"](
          {**done_job, "status": "error"})
      and paid["free_jobs_total"] == 3,
      "a live or finished short was restored")
check(not ns["_restore_short_generation"](
    {"id": "v1", "user_id": "paid", "kind": "video",
     "status": "error"}), "a video used short restoration")

for name in ("process_short_job", "mirror_status",
             "create_short_core", "retry_job"):
    check("_restore_short_generation" in func_src(name),
          f"{name} can fail a short without restoration")
check("SHORTS_DAILY_CAP_PAID" in func_src("create_short_core")
      and "count_generation(user)" in func_src("create_short_core"),
      "short price, cap, or count shape moved")

server = mcp_server.MoonfactoryMCP(
    {"characters": ns["_characters_core"]},
    secret="local-test", store={}, base_url="https://moonfactory.app")


def call(name, args=None):
    return server.handle(paid, {
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": name, "arguments": args or {}}})[1]


body = call("list_characters")
result = (body.get("result") or {}).get("structuredContent") or {}
text = str(result)
check(result["characters"][0]["id"] == "c1"
      and result["characters"][0]["elements"][0]["id"] == "e1"
      and "PRIVATE" not in text and "https://x" not in text
      and "input_verdict" not in text,
      "characters leaked private facts or lost ids")
check("error" in call("list_characters", {"user_id": "free"}),
      "characters accepted another account input")
tool = next(t for t in mcp_server.TOOLS
            if t["name"] == "list_characters")
check(tool["annotations"]["readOnlyHint"]
      and tool["inputSchema"]["properties"] == {},
      "character tool is not a plain read")


class FakeClient:
    def call(self, name, args=None):
        return {"tool": name, "args": args}


check(cli.run(cli.build_parser().parse_args(["characters"]),
              FakeClient()) == {"tool": "list_characters",
                                "args": None},
      "CLI characters does not call the MCP read")
check('"characters": _characters_core' in SRC,
      "web app does not wire characters")

if failures:
    print("FAIL")
    for failure in failures:
        print("-", failure)
    sys.exit(1)
print("PASS check_short_failure_characters")
