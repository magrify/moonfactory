#!/usr/bin/env python3
"""Free Clip on the shared 5. Mocks only.

Jack, 2026-12-04: free people clip with their 5, and Clip
carries no plan or top up buttons. That fix was lost from this
branch. The real website and agent cores run here against local
records. No network, probe, worker, render, generation, or spend.
The renderer check captures its filter and runs no ffmpeg.
"""

import ast
import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))
sys.path.insert(0, str(ROOT / "cli"))
import app, clipping, mcp_server  # noqa: E402
import moonfactory as cli  # noqa: E402

SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)
failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)


def fn(name):
    for node in ast.walk(TREE):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and node.name == name:
            return ast.get_source_segment(SRC, node)
    raise AssertionError(name)


class HTTPException(Exception):
    def __init__(self, status_code=None, detail=None):
        self.status_code = status_code
        self.detail = detail


class JSONResponse:
    def __init__(self, body, status_code=200):
        self.body = json.dumps(body).encode()
        self.status_code = status_code


tmp = Path(tempfile.mkdtemp())
source = tmp / "talk.mp4"
source.write_bytes(b"local-video")
jobs, meta, users = {}, {"freecount:total": 0}, {}
spawned, reloads = [], []
spawn_state = {"fail": False}


def spawn(job_id):
    if spawn_state["fail"]:
        raise RuntimeError("worker down")
    spawned.append(job_id)


ns = dict(vars(app))
ns.update({
    "HTTPException": HTTPException, "JSONResponse": JSONResponse,
    "jobs": jobs, "meta": meta, "users": users,
    "_now": lambda: 2_000_000.0,
    "enforce_prompt_gate": lambda *a, **k: None,
    "_rate_limited": lambda *a: False,
    "attempt_auto_reload": lambda *a, **k: reloads.append(a) or False,
    "reload_fail_detail": lambda state, detail: detail,
    "_index_job": lambda job: None,
    "job_has_thumb": lambda job: False,
    "process_clip_job": SimpleNamespace(spawn=spawn),
    "clip_probe": SimpleNamespace(
        remote=lambda url: (_ for _ in ()).throw(
            AssertionError("a local check probed a link"))),
})
for name in (
        "_clip_usage", "_clip_release_hold", "_clip_settle",
        "_save_user_record", "save_user", "usage",
        "included_cost_used", "included_budget_remaining",
        "is_paid", "is_owner", "ceiling_allows", "free_jobs_total",
        "reserve_free_slot", "release_free_slot", "public_job",
        "_refuse_unknown_fields",
        "_clip_quote_for", "_clean_clip_options", "_clip_quote_source",
        "_clip_upload_fact", "_clip_options_core",
        "quote_clip_core", "create_clip_core"):
    exec(fn(name), ns)  # noqa: S102


def account(uid="u", **extra):
    user = {"id": uid, "email": f"{uid}@example.com",
            "plan": "free", "verified": True, "balance_cents": 0,
            "net_paid_cents": 0.0, "cost_settled_cents": 0.0,
            "free_jobs_total": 0, "usage": None}
    user.update(extra)
    users[f"id:{uid}"] = user
    users[f"email:{user['email']}"] = user
    return user


def upload(uid="u", upload_id="up1", duration=121):
    meta[f"clipupload:{upload_id}"] = {
        "user_id": uid, "path": str(source), "bytes": 11,
        "duration": duration, "filename": "talk.mp4",
        "created_at": 123}
    return {"upload_id": upload_id, "clip_count": "auto",
            "length": "short", "caption_style": "none",
            "layout": "blur"}


def reset():
    jobs.clear(); users.clear(); spawned.clear(); reloads.clear()
    meta.clear(); meta["freecount:total"] = 0
    spawn_state["fail"] = False


def refused(call):
    try:
        call()
    except Exception as exc:
        return exc
    return None


server = mcp_server.MoonfactoryMCP(
    {"clip_options": ns["_clip_options_core"],
     "quote_clip": lambda u, b: ns["quote_clip_core"](
         u, b, "127.0.0.1"),
     "create_clip": lambda u, b: json.loads(ns["create_clip_core"](
         u, b, "127.0.0.1", upload_only=True).body),
     "create_checks": lambda u, kind: None},
    secret=lambda: "test-secret", store=meta,
    base_url="https://moonfactory.test", now=lambda: 2_000_000.0)

# Website core: one free job, no money, no paid ceiling, no reload.
reset()
user = account()
body = upload()
quote = ns["_clip_quote_for"](user, 121)
check(quote["method"] == "free" and quote["ceiling_ok"]
      and quote["free_jobs_used"] == 0
      and quote["free_jobs_limit"] == 5,
      f"free website quote moved {quote}")
made = ns["create_clip_core"](user, body, "127.0.0.1")
job = next(iter(jobs.values()))
check(made.status_code == 202 and spawned == [job["id"]]
      and job["hold_kind"] == "free" and job["hold_amount"] == 0
      and job["free_tier"] is True and not reloads,
      "free website job moved")
check(users["id:u"]["free_jobs_total"] == 1
      and meta["freecount:total"] == 1
      and users["id:u"]["balance_cents"] == 0,
      "free Clip did not take exactly one shared clip")

# A live job cannot be released. An error gives it back once.
ns["_clip_release_hold"](job)
check(users["id:u"]["free_jobs_total"] == 1,
      "a live free Clip job was restored")
job["status"] = "error"
jobs[job["id"]] = job
ns["_clip_release_hold"](job)
ns["_clip_release_hold"](dict(job))
check(users["id:u"]["free_jobs_total"] == 0
      and meta["freecount:total"] == 0
      and jobs[job["id"]]["generation_restored"],
      "failed free Clip was not restored exactly once")

# Retry shape: an old unrestored error is released, then the
# same core claims one fresh generation.
reset()
user = account(free_jobs_total=1)
meta["freecount:total"] = 1
jobs["old"] = {"id": "old", "user_id": "u", "kind": "clip_job",
               "status": "error", "hold_kind": "free",
               "hold_amount": 0, "free_tier": True}
ns["_clip_release_hold"](jobs["old"])
ns["create_clip_core"](users["id:u"], upload(), "127.0.0.1")
check(users["id:u"]["free_jobs_total"] == 1
      and meta["freecount:total"] == 1 and len(jobs) == 2,
      "free Clip retry counted twice")
check("_clip_release_hold(parent)" in fn("retry_job"),
      "retry no longer restores the failed Clip first")

# Free settle records raw job cost, never paid ceiling cost.
fresh = [j for j in jobs.values() if j["id"] != "old"][0]
ns["_clip_settle"](fresh)
check(fresh["charged_cents"] == 0 and fresh["raw_cost_cents"] == 0.9
      and users["id:u"]["cost_settled_cents"] == 0,
      "free Clip settle ate the paid ceiling")

# Start failure restores free and paid holds.
for extra, label in (
        ({}, "free"),
        ({"net_paid_cents": 2000.0, "balance_cents": 1000}, "paid")):
    reset()
    user = account(**extra)
    spawn_state["fail"] = True
    exc = refused(lambda: ns["create_clip_core"](
        user, upload(), "127.0.0.1"))
    job = next(iter(jobs.values()))
    check(getattr(exc, "status_code", None) == 502
          and job["status"] == "error" and job["hold_released"],
          f"{label} start failure stayed live")
    check(users["id:u"]["free_jobs_total"] == 0
          and meta["freecount:total"] == 0
          and users["id:u"]["balance_cents"]
          == extra.get("balance_cents", 0),
          f"{label} start failure kept its hold")

# Cap and platform pause refuse before a job or token exists.
for used, ceiling, label, words in (
        (5, 0, "cap", "free clips are used up"),
        (0, 100, "pause", "free tier is paused")):
    reset()
    user = account(free_jobs_total=used)
    meta["freecount:total"] = ceiling
    body = upload()
    quoted = server.call_tool(user, "quote_clip", body)
    check(not quoted["spendable"] and "quote_token" not in quoted
          and words in quoted["quote"]["detail"],
          f"{label} agent quote was spendable {quoted}")
    exc = refused(lambda: ns["create_clip_core"](
        user, body, "127.0.0.1"))
    check(words in str(getattr(exc, "detail", "")) and not jobs,
          f"{label} website Clip created")

# MCP: exact 0 cents and one generation, approval, ceiling,
# requote, and replay through the website core.
reset()
user = account()
body = upload()
options = server.call_tool(user, "get_clip_options", {})
check(options["paid"] is False and options["free_jobs_limit"] == 5,
      "free Clip options moved")
quoted = server.call_tool(user, "quote_clip", body)
check(quoted["spendable"] and quoted["balance_cents"] == 0
      and quoted["quote"]["generation_count"] == 1
      and quoted["quote"]["payment"] == {
          "method": "free", "charge_cents": 0}
      and "one generation" in quoted["next_step"],
      f"free MCP quote moved {quoted}")
approval = {"quote_token": quoted["quote_token"],
            "confirm_spend": True, "max_cents": 0,
            "idempotency_key": "free-clip-1"}
server.call_tool(user, "create_clip", {**body, **approval})
again = server.call_tool(user, "create_clip", {**body, **approval})
check(again.get("idempotent_replay") and len(jobs) == 1
      and users["id:u"]["free_jobs_total"] == 1
      and meta["freecount:total"] == 1,
      "free MCP replay counted twice")

# Paid Clip keeps the Dec 4 transform rule: exact hold, no count.
reset()
user = account(net_paid_cents=2000.0, balance_cents=1000)
body = upload()
quoted = server.call_tool(user, "quote_clip", body)
check(quoted["balance_cents"] == 15
      and quoted["quote"]["generation_count"] == 0,
      "paid Clip quote moved")
server.call_tool(user, "create_clip", {
    **body, "quote_token": quoted["quote_token"],
    "confirm_spend": True, "max_cents": 15,
    "idempotency_key": "paid-clip-1"})
check(users["id:u"]["balance_cents"] == 985
      and users["id:u"]["free_jobs_total"] == 0,
      "paid Clip hold or count moved")

# CLI approval names the generation. Its create flow needs 0 cents.
prompts = []
args = SimpleNamespace(yes=False, max_cents=None)
check(cli._approve(
    {"spendable": True, "balance_cents": 0,
     "quote": {"generation_count": 1}}, args,
    ask=lambda text: prompts.append(text) or "y",
    interactive=True) == 0
      and "0 balance cents and 1 generation" in prompts[0],
      "CLI hid the free generation")


class FakeClient:
    def __init__(self):
        self.calls = []

    def upload_clip(self, path, attempt_key=None):
        self.calls.append(("upload", path))
        return {"upload_id": "up1"}

    def call(self, tool, args=None):
        self.calls.append((tool, args or {}))
        if tool == "quote_clip":
            return {"spendable": True, "balance_cents": 0,
                    "quote_token": "tok",
                    "quote": {"generation_count": 1}}
        return {"ok": tool}


fake = FakeClient()
args = cli.build_parser().parse_args([
    "clip", "create", "--file", "talk.mp4",
    "--yes", "--max-cents", "0"])
check(cli.run(args, fake) == {"ok": "create_clip"}
      and [x[0] for x in fake.calls]
      == ["upload", "quote_clip", "create_clip"],
      "free CLI Clip flow moved")

# Renderer filter: free is marked, paid is clean. No ffmpeg runs.
commands = []
real_run = clipping._run


def fake_run(cmd, timeout=None, cwd=None):
    commands.append(cmd)
    (Path(cwd) / cmd[-1]).write_bytes(b"x")


clipping._run = fake_run
try:
    for watermark in (False, True):
        clipping.render_clip(
            source, tmp, f"out{int(watermark)}",
            {"start": 0, "end": 2, "style": "none",
             "layout": "blur"}, [], 1920, 1080,
            ROOT / "platform" / "clip_fonts",
            watermark=watermark)
finally:
    clipping._run = real_run
filters = [cmd[cmd.index("-filter_complex") + 1]
           for cmd in commands if "-filter_complex" in cmd]
check(len(filters) == 2 and "drawtext" not in filters[0]
      and "drawtext" in filters[1]
      and "Moonfactory" in filters[1],
      f"Clip watermark filter moved {filters}")

# Surfaces and copy pins.
check("clipping is a paid feature" not in SRC
      and 'id="upgrade-pane"' not in SRC
      and "const pane = which;" in SRC,
      "the Clip wall returned")
clip_block = SRC.split('id="clip-pane"', 1)[1].split(
    'id="clone-pane"', 1)[0]
check("Get Creator" not in clip_block and "Top up" not in clip_block
      and "Free uses one of your 5 clips." in clip_block,
      "Clip buttons or copy moved")
check("q.method === 'free'" in SRC
      and "It uses one of your free clips." in SRC,
      "website charge line lost the free rail")
for name in ("quote_clip", "_clip_upload_core", "quote_clip_core",
             "create_clip_core"):
    check("paid feature" not in fn(name), f"{name} refuses free")
check('"verify your email before creating"'
      in fn("_clip_upload_core")
      and "_upload_quota_allows" in fn("_clip_upload_core"),
      "upload safety moved")
check('watermark=bool(job.get("free_tier"))' in SRC
      and '"free_tier": bool(job.get("free_tier"))' in SRC,
      "free child tier or mark moved")
docs = (ROOT / "docs" / "agents-mcp-cli.md").read_text()
check("A free account spends one of its 5 clips" in docs
      and "It is a paid feature" not in docs,
      "agent docs still call Clip paid")
# 2026-12-18: the ToAPIs exclusion pin is retired.
# Jack's cheapest-route order wires ToAPIs in code;
# the deploy gate stays a separate decision.
check("toapis" in SRC.lower(), "ToAPIs wiring missing")

if failures:
    print("FAIL check_clip_free")
    for failure in failures:
        print("-", failure)
    raise SystemExit(1)
print("PASS check_clip_free")
