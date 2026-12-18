#!/usr/bin/env python3
"""Drama, worker terminal, and character attempt races.

Local fixtures only. No Modal call, network, provider, upload
to a service, generation, render, or spend.
"""
import ast
import copy
import functools
import hashlib
import json
import secrets
import sys
import textwrap
import threading
import time
import types
import urllib.error
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))
sys.path.insert(0, str(ROOT / "cli"))
import mcp_server  # noqa: E402
import moonfactory as cli  # noqa: E402

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)


def refused(call):
    try:
        call()
    except Exception as exc:
        return exc
    return None


SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)
NODES = {}
for node in ast.walk(TREE):
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        NODES.setdefault(node.name, node)


def func_src(name):
    return ast.get_source_segment(SRC, NODES[name]) or ""


class HTTPException(Exception):
    def __init__(self, status_code=None, detail=None):
        self.status_code, self.detail = status_code, detail


class Store(dict):
    """Remote store shape: reads and writes are copies."""

    def get(self, key, default=None):
        return copy.deepcopy(super().get(key, default))

    def __getitem__(self, key):
        return copy.deepcopy(super().__getitem__(key))

    def __setitem__(self, key, value):
        super().__setitem__(key, copy.deepcopy(value))


class Response:
    def __init__(self, body=None, status_code=200):
        self.body = json.dumps(body or {}).encode()
        self.status_code = status_code


jobs, users, dramas, locks = Store(), Store(), Store(), {}
holds, shots_made, children = [], [], []
drama = types.SimpleNamespace(
    DRAMA_MODEL_ID="drama-model", DRAMA_SHOT_COUNT=4,
    DRAMA_SHOT_SECONDS=5, DRAMA_RESOLUTION="720p",
    DRAMA_ASPECT="9:16",
    validate_storyboard=lambda e, s: (e, s),
    episode_speech_script=lambda s: "",
    build_prompt_pack=lambda shot, entities: ("pack", "line"))


def hold_rails(user, est):
    holds.append(user["id"])
    user["balance_cents"] -= 40
    users[f"id:{user['id']}"] = user
    return "balance", 40


def create_api_job(user, body, *args, **kwargs):
    time.sleep(0.03)
    child_id = kwargs.get("_trusted_job_id") or f"retake{len(children) + 1}"
    children.append(child_id)
    jobs[child_id] = {"id": child_id, "user_id": user["id"],
                      "status": "running",
                      **(kwargs.get("_trusted_job_fields") or {})}
    return Response({"id": child_id}, 202)


ns = {
    "jobs": jobs, "users": users, "dramas": dramas, "json": json,
    "hashlib": hashlib, "functools": functools, "threading": threading,
    "pysecrets": secrets, "HTTPException": HTTPException,
    "JSONResponse": Response, "drama": drama,
    "_WORKER_CLAIM_LOCKS": {x: threading.Lock()
                            for x in ("voice", "audio", "comfy")},
    "_JOB_LOCKS": tuple(threading.RLock() for _ in range(128)),
    "_user_lock": lambda uid: locks.setdefault(uid, threading.RLock()),
    "_now": lambda: 4_000_000.0,
    "_require_claim": lambda job, token: (
        (_ for _ in ()).throw(HTTPException(403, "other session"))
        if job.get("claim") and job["claim"] != token else None),
    "is_paid": lambda u: True,
    "api_lane_state": lambda x: {"paused": False},
    "enforce_prompt_gate": lambda *a: None,
    "_drama_entity_refs": lambda u, e: [],
    "classify_input_images": lambda **kw: "clean",
    "input_gate_refusal": lambda *a: None,
    "CONCURRENCY_PAID": 2, "CONCURRENCY_FREE": 1,
    "_indexed_active_records": lambda uid: [],
    "_drama_estimate": lambda u, s: {
        "cap_raw_cents": 30, "raw_cost_cents": 30,
        "balance_debit_cents": 40},
    "_drama_hold_rails": hold_rails,
    "stamp_input_verdict": lambda j, v: None,
    "_index_job": lambda j: None,
    "count_generation": lambda u: u.__setitem__(
        "free_jobs_total", u.get("free_jobs_total", 0) + 1),
    "save_user": lambda u: users.__setitem__(f"id:{u['id']}", u),
    "_drama_create_shot_job": lambda u, p, r, s: (
        time.sleep(0.03) or shots_made.append(p["id"])),
    "public_job": lambda j: {"id": j["id"], "status": j["status"]},
    "create_api_job": create_api_job,
    "MAX_CHARACTER_IMAGES": 10,
    "_character_paid": lambda u: None,
    "_find_character": lambda u, cid: next(
        (c for c in u.get("characters") or [] if c["id"] == cid), None),
    "_public_character": lambda c: {
        "id": c["id"], "image_count": len(c.get("images") or []),
        "elements": [e["id"] for e in c.get("elements") or []]},
    "clean_character_element": lambda b: {
        "kind": b["kind"], "name": b["name"],
        "description": b.get("description") or ""},
}
stored_pictures = []


def store_images(images):
    time.sleep(0.02)
    stored_pictures.extend(images)
    return [{"b64": x} for x in images]


ns["_store_character_images"] = store_images
for _node in TREE.body:
    if isinstance(_node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id in (
                "_COMMON_CREATE_FIELDS", "_DRAMA_CREATE_FIELDS")
            for t in _node.targets):
        exec(ast.get_source_segment(SRC, _node), ns)
for name in ("_unknown_create_fields", "_unknown_fields_detail",
             "_refuse_unknown_fields", "_included_epoch", "_job_lock", "_worker_claim_locked",
             "_account_create_locked", "_running_worker_job",
             "_character_attempt", "_character_attempt_seen",
             "_character_attempt_note", "_character_edit_record",
             "_add_character_element_core",
             "_add_character_images_core", "_check_video_concurrency",
             "create_drama_core", "_drama_retake_claim",
             "_drama_retake_stamp", "_drama_retake_clear",
             "_drama_retake_running", "_drama_retake_parent_done",
             "retake_drama_core"):
    exec(textwrap.dedent(func_src(name)), ns)  # noqa: S102


def together(calls):
    out = []
    def run(call):
        try:
            out.append(call())
        except Exception as exc:  # noqa: BLE001
            out.append(exc)
    threads = [threading.Thread(target=run, args=(c,)) for c in calls]
    [t.start() for t in threads]
    [t.join() for t in threads]
    return out


# Family claims hand one job to one session.
jobs["w1"] = {"id": "w1", "status": "queued", "kind": "audio_stage"}


@ns["_worker_claim_locked"]("audio")
def claim():
    job = jobs.get("w1")
    if job["status"] != "queued":
        return None
    time.sleep(0.02)
    job["status"] = "running"
    jobs["w1"] = job
    return "w1"


check(sorted(x or "" for x in together([claim, claim])) == ["", "w1"],
      "audio job claimed twice")
check(ns["_job_lock"]("w1") is ns["_job_lock"]("w1"),
      "job lock moved")

# The second terminal read sees the stored ending and claim.
jobs["t1"] = {"id": "t1", "status": "error", "kind": "template",
              "generation_restored": True}
exc = refused(lambda: ns["_running_worker_job"](
    "t1", lambda j: j.get("kind") == "template", ""))
check(getattr(exc, "status_code", None) == 409,
      f"late template file was accepted: {exc!r}")
jobs["t1"] = {"id": "t1", "status": "running", "kind": "template",
              "claim": "one"}
exc = refused(lambda: ns["_running_worker_job"](
    "t1", lambda j: j.get("kind") == "template", "two"))
check(getattr(exc, "status_code", None) == 403,
      "reclaimed template kept the old claim")

# Every worker terminal waits for its body, then locks and
# re-reads, with no await under a thread lock.
for name in ("hf_job_file", "hf_job_gif", "hf_job_fail",
             "voice_job_file", "voice_job_fail", "audio_job_file",
             "audio_job_result", "audio_job_fail",
             "comfy_job_file", "comfy_job_fail"):
    node = NODES[name]
    waits = [x for x in ast.walk(node) if isinstance(x, ast.Await)]
    locked = [x for x in ast.walk(node) if isinstance(x, ast.With)
              and "_job_lock" in ast.unparse(x.items[0].context_expr)]
    check(len(locked) == 1 and waits
          and max(x.lineno for x in waits) < locked[0].lineno
          and "_running_worker_job" in ast.unparse(locked[0])
          and not [x for x in ast.walk(locked[0])
                   if isinstance(x, ast.Await)],
          f"{name} terminal boundary wrong")

# Stale failure keeps a delivery, skips a landing ending, and
# still fails a live job.
stale_calls = []
ns["_fail_stale_job_locked"] = lambda j: stale_calls.append(j["id"])
exec(textwrap.dedent(func_src("_fail_stale_job")), ns)  # noqa: S102
jobs["s1"] = {"id": "s1", "status": "done", "bytes": 9}
stale_copy = {"id": "s1", "status": "running"}
ns["_fail_stale_job"](stale_copy)
check(not stale_calls and stale_copy["status"] == "done",
      "stale poll erased a delivery")
jobs["s1"] = {"id": "s1", "status": "running"}
with ns["_job_lock"]("s1"):
    # Another thread is the landing worker ending.
    done = []
    t = threading.Thread(target=lambda: (
        ns["_fail_stale_job"]({"id": "s1", "status": "running"}),
        done.append(1)))
    t.start(); t.join(1)
    check(done == [1] and not stale_calls,
          "stale poll waited under a landing ending")
ns["_fail_stale_job"]({"id": "s1", "status": "running"})
check(stale_calls == ["s1"], "live stale job did not fail")

# Drama driver passes do not overlap and start from storage.
active, most, seen = [0], [0], []


def drive(job):
    active[0] += 1
    most[0] = max(most[0], active[0])
    seen.append(job["stage"])
    time.sleep(0.02)
    active[0] -= 1
    return job


ns["_mirror_drama_status_locked"] = drive
exec(textwrap.dedent(func_src("mirror_drama_status")), ns)  # noqa: S102
jobs["d0"] = {"id": "d0", "user_id": "u", "stage": "stored"}
together([lambda: ns["mirror_drama_status"](
    {"id": "d0", "user_id": "u", "stage": "stale"})] * 2)
check(most == [1] and seen == ["stored", "stored"],
      f"drama polls overlapped {most} {seen}")

# One plan, one hold, one parent, one first shot.
users["id:u"] = {"id": "u", "verified": True, "plan": "paid",
                  "balance_cents": 100, "free_jobs_total": 0}
entities = {"people": [], "place": {"name": "Moon",
                                     "description": ""}}
shots = [{"id": f"shot{i}", "index": i, "action": "a",
          "spoken_line": "", "camera": "", "mood": "",
          "people": [], "status": "ready"} for i in range(4)]
dramas["plan"] = {"id": "plan", "user_id": "u", "source_text": "x",
                  "title": "Moon", "summary": "s",
                  "entities": entities, "shots": shots,
                  "parent_job_id": None}
create = ns["_account_create_locked"](ns["create_drama_core"])
body = {"drama_id": "plan", "entities": copy.deepcopy(entities),
        "shots": copy.deepcopy(shots)}
out = together([
    lambda: create({"id": "u", "balance_cents": 999},
                   copy.deepcopy(body), "ip", "base")] * 2)
check(sorted(getattr(x, "status_code", 0) for x in out) == [202, 409]
      and holds == ["u"] and len(shots_made) == 1
      and users.get("id:u")["balance_cents"] == 60
      and users.get("id:u")["free_jobs_total"] == 1,
      f"drama plan made twice {out} {holds} {shots_made}")

# One retake child from one done episode. The waiting tab
# reads the same claimed child back.
parent = dramas.get("plan")["parent_job_id"]
job = jobs.get(parent)
job.update(status="done", drama_state="done")
jobs[parent] = job
retake = ns["_account_create_locked"](ns["retake_drama_core"])
out = together([
    lambda: retake({"id": "u"}, parent, 0, "ip", "base")] * 2)
check(sorted(getattr(x, "status_code", 0) for x in out) == [202, 202]
      and len(children) == 1
      and jobs.get(parent)["drama_state"] == "retaking",
      f"drama shot remade twice {out} {children}")

# Photos: cap race, exact replay, changed work refusal.
account = users.get("id:u")
account["characters"] = [{
    "id": "c1", "name": "Mia",
    "images": [{"b64": str(i)} for i in range(9)],
    "elements": [{"id": f"e{i}"} for i in range(7)]}]
users["id:u"] = account
add_photos = ns["_add_character_images_core"]
out = together([
    lambda: add_photos({"id": "u"}, "c1",
                       {"images": ["a"],
                        "idempotency_key": "photos-one"}, "ip"),
    lambda: add_photos({"id": "u"}, "c1",
                       {"images": ["b"],
                        "idempotency_key": "photos-two"}, "ip")])
made = [x for x in out if isinstance(x, dict)]
check(len(made) == 1 and made[0]["image_count"] == 10
      and len(stored_pictures) == 1,
      f"photo cap raced {out} {stored_pictures}")
winner = stored_pictures[0]
key = "photos-one" if winner == "a" else "photos-two"
again = add_photos({"id": "u"}, "c1",
                   {"images": [winner], "idempotency_key": key}, "ip")
check(again["image_count"] == 10 and len(stored_pictures) == 1,
      "photo replay added again")
exc = refused(lambda: add_photos(
    {"id": "u"}, "c1",
    {"images": ["other"], "idempotency_key": key}, "ip"))
check(getattr(exc, "status_code", None) == 409,
      "photo key accepted different work")

# Elements: eighth place, exact replay at the cap, mismatch.
add_element = ns["_add_character_element_core"]
element = {"kind": "outfit", "name": "Red coat",
           "idempotency_key": "element-one"}
first = add_element({"id": "u"}, "c1", dict(element), "ip")
again = add_element({"id": "u"}, "c1", dict(element), "ip")
check(first == again and len(first["elements"]) == 8,
      f"element replay duplicated {first} {again}")
exc = refused(lambda: add_element(
    {"id": "u"}, "c1", {**element, "name": "Blue coat"}, "ip"))
check(getattr(exc, "status_code", None) == 409,
      "element key accepted different work")
exc = refused(lambda: add_element(
    {"id": "u"}, "c1",
    {"kind": "prop", "name": "Key",
     "idempotency_key": "element-two"}, "ip"))
check(getattr(exc, "status_code", None) == 422,
      "element cap moved")

# MCP passes only a checked key. CLI replays a lost element
# answer exactly, and nothing keyed without that shape.
seen_body = []
server = mcp_server.MoonfactoryMCP(
    {"add_character_element": lambda u, cid, b: (
        seen_body.append(b) or {"id": cid})},
    secret="local-test", store={},
    base_url="https://moonfactory.test")
result = server.call_tool({"id": "u"}, "add_character_element", {
    "character_id": "c1", "kind": "outfit", "name": "Red coat",
    "idempotency_key": "element-one"})
check(result["character"]["id"] == "c1"
      and seen_body[0]["idempotency_key"] == "element-one",
      f"MCP element key lost {seen_body}")
check(refused(lambda: server.call_tool(
    {"id": "u"}, "add_character_element",
    {"character_id": "c1", "kind": "outfit", "name": "x",
     "idempotency_key": "short"})) is not None,
    "MCP accepted a short element key")


class FakeResponse:
    def __init__(self, raw):
        self.status, self._raw = 200, raw

    def read(self):
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


ok = json.dumps({"jsonrpc": "2.0", "id": 1, "result": {
    "structuredContent": {"character": {"id": "c1"}},
    "isError": False, "content": []}}).encode()
sent = []


def opener(request, timeout=None):
    sent.append(request.data)
    if len(sent) == 1:
        raise urllib.error.URLError("lost")
    return FakeResponse(ok)


client = cli.Client("https://moonfactory.test", "mf_live_test",
                    opener=opener, sleep=lambda x: None)
args = {"character_id": "c1", "kind": "outfit", "name": "Red",
        "idempotency_key": "element-one"}
check(client.call("add_character_element", args)["character"]["id"]
      == "c1" and len(sent) == 2 and len(set(sent)) == 1,
      "CLI element answer did not replay exactly")

for frag in ("create_drama_core = _account_create_locked(create_drama_core)",
             "retake_drama_core = _account_create_locked(retake_drama_core)",
             '@_worker_claim_locked("voice")',
             '@_worker_claim_locked("audio")',
             '@_worker_claim_locked("comfy")',
             "libWorkAttempt(btn, c.id",
             "idempotency_key: attempt"):
    check(frag in SRC, f"missing wiring {frag}")
# 2026-12-18: the ToAPIs exclusion pin is retired.
# Jack's cheapest-route order wires ToAPIs in code;
# the deploy gate stays a separate decision.
check("toapis" in SRC.lower(), "ToAPIs wiring missing")

if failures:
    print("FAIL check_drama_worker_character_races")
    for failure in failures:
        print(" -", failure)
    sys.exit(1)
print("PASS check_drama_worker_character_races")
