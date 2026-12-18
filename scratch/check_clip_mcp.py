#!/usr/bin/env python3
"""Owned upload Clip for MCP and CLI. Mocks only.

No network, probe, worker, render, generation, or spend.
The real quote and create cores run with local records.
"""

import ast
import copy
import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))
sys.path.insert(0, str(ROOT / "cli"))
import app, mcp_server, pricing  # noqa: E402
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
jobs = {}
meta = {}
spawned = []
reloads = []
gated = []
ns = dict(vars(app))
ns.update({
    "HTTPException": HTTPException, "JSONResponse": JSONResponse,
    "jobs": jobs, "meta": meta, "_now": lambda: 2_000_000.0,
    "is_owner": lambda u: bool((u or {}).get("is_owner")),
    "is_paid": lambda u: bool((u or {}).get("paid")),
    "ceiling_allows": lambda u, raw: bool(u.get("is_owner")) or (
        float(u.get("cost_settled_cents") or 0) + float(raw)
        <= float(u.get("net_paid_cents") or 0)),
    "included_budget_remaining": lambda u: float(
        u.get("included_remaining") or 0),
    "included_cost_used": lambda u: float(
        (u.get("usage") or {}).get("included_cost_cents") or 0),
    "usage": lambda u: u.setdefault("usage", {}),
    "free_jobs_total": lambda u: int(u.get("free_jobs_total") or 0),
    "reserve_free_slot": lambda u: ("cap", u),
    "_clip_release_hold": lambda job: None,
    "enforce_prompt_gate": lambda u, lane, ip, *words: gated.append(
        (lane, words)),
    "_rate_limited": lambda *a: False,
    "attempt_auto_reload": lambda *a, **kw: reloads.append(a) or False,
    "reload_fail_detail": lambda state, detail: detail,
    "save_user": lambda u: None,
    "_index_job": lambda job: None,
    "job_has_thumb": lambda job: False,
    "process_clip_job": SimpleNamespace(
        spawn=lambda job_id: spawned.append(job_id)),
    "clip_probe": SimpleNamespace(
        remote=lambda url: (_ for _ in ()).throw(
            AssertionError("agent Clip probed a link"))),
})
for name in ("_refuse_unknown_fields", "public_job", "_clip_quote_for", "_clean_clip_options",
             "_clip_quote_source",
             "_clip_upload_fact", "_clip_options_core",
             "quote_clip_core", "create_clip_core"):
    exec(fn(name), ns)


def user(plan="paid", balance=1000, included=0, owner=False):
    return {"id": "u", "plan": plan, "paid": True,
            "verified": True, "balance_cents": balance,
            "net_paid_cents": 100000, "cost_settled_cents": 0,
            "included_remaining": included, "is_owner": owner,
            "usage": {}}


def reset(duration=121):
    jobs.clear(); meta.clear(); spawned.clear(); reloads.clear()
    meta["clipupload:up1"] = {
        "user_id": "u", "path": str(source), "bytes": 11,
        "duration": duration, "filename": "talk.mp4",
        "created_at": 123}
    meta["clipupload:theirs"] = {
        "user_id": "other", "path": str(source), "bytes": 11,
        "duration": duration, "filename": "theirs.mp4"}


checks = []
service = {
    "clip_options": ns["_clip_options_core"],
    "quote_clip": lambda u, b: ns["quote_clip_core"](u, b, "127.0.0.1"),
    "create_clip": lambda u, b: json.loads(ns["create_clip_core"](
        u, b, "127.0.0.1", upload_only=True).body),
    "create_checks": lambda u, kind: checks.append(kind),
}
server = mcp_server.MoonfactoryMCP(
    service, secret=lambda: "test-secret", store=meta,
    base_url="https://moonfactory.test", now=lambda: 2_000_000.0)


def refused(call):
    try:
        call()
    except Exception as exc:
        return exc
    return None


reset()
account = user()
options = server.call_tool(account, "get_clip_options", {})
check(options["source"] == "owned upload only"
      and options["clip_counts"][0] == "auto"
      and {x["id"] for x in options["lengths"]}
      == {"auto", "short", "medium", "long"},
      "Clip options moved")
request = {"upload_id": "up1", "clip_count": "auto",
           "length": "short", "caption_style": "none",
           "layout": "blur"}
quoted = server.call_tool(account, "quote_clip", request)
check(quoted["spendable"] and quoted["balance_cents"] == 15
      and quoted["quote"]["source_minutes"] == 3
      and quoted["quote"]["generation_count"] == 0
      and quoted["quote"]["payment"] == {
          "method": "balance", "charge_cents": 15},
      f"balance quote moved {quoted}")
check(str(source) not in repr(quoted)
      and "worst_case" not in repr(quoted),
      "quote leaked a path or internal cost")
check(not jobs and not spawned and account["balance_cents"] == 1000,
      "quote created or charged")
approval = {"quote_token": quoted["quote_token"],
            "confirm_spend": True, "max_cents": 15,
            "idempotency_key": "clip-attempt-1"}
check(refused(lambda: server.call_tool(
    account, "create_clip",
    {**request, **approval, "max_cents": 14})),
    "low ceiling created")
made = server.call_tool(
    account, "create_clip", {**request, **approval})
check(account["balance_cents"] == 985 and len(jobs) == 1
      and len(spawned) == 1 and checks == ["clip"],
      "approved Clip hold or queue moved")
job = next(iter(jobs.values()))
check(job["clip_count"] == "auto" and job["length"] == "short"
      and job["hold_kind"] == "balance" and job["hold_amount"] == 15
      and job["upload_path"] == str(source),
      "Clip job picks moved")
check(str(source) not in repr(made) and "worst_case" not in repr(made),
      "create leaked a path or internal cost")
again = server.call_tool(
    account, "create_clip", {**request, **approval})
check(again.get("idempotent_replay") and len(jobs) == 1
      and account["balance_cents"] == 985,
      "idempotency replay charged twice")

# Included and owner rails keep website accounting.
reset()
account = user(plan="creator", included=100)
quoted = server.call_tool(account, "quote_clip", {"upload_id": "up1"})
check(quoted["balance_cents"] == 0
      and quoted["quote"]["included_debit_cents"] == 2.7
      and quoted["quote"]["payment"]["method"] == "included",
      "included quote moved")
server.call_tool(account, "create_clip", {
    "upload_id": "up1", "quote_token": quoted["quote_token"],
    "confirm_spend": True, "max_cents": 0,
    "idempotency_key": "clip-included-1"})
check(account["balance_cents"] == 1000
      and account["usage"]["included_cost_cents"] == 2.7,
      "included hold moved")
reset()
quoted = server.call_tool(
    user(owner=True), "quote_clip", {"upload_id": "up1"})
check(quoted["balance_cents"] == pricing.clip_quote(
    121, owner=True)["balance_charge_cents"] == 1,
    "owner Clip price moved")

# Blocked quotes get no token and never trigger a reload.
for account, label in (
        (user(balance=1), "low balance"),
        ({**user(), "net_paid_cents": 0}, "ceiling"),
        ({**user(), "verified": False}, "unverified"),
        ({**user(), "past_due": True}, "past due")):
    reset()
    quoted = server.call_tool(
        account, "quote_clip", {"upload_id": "up1"})
    check(not quoted["spendable"] and "quote_token" not in quoted
          and not reloads, f"{label} quote was spendable")

# Ownership, links, paths, data, and bad picks refuse.
reset()
for args, label in (
        ({"upload_id": "theirs"}, "another account"),
        ({"upload_id": "missing"}, "missing upload"),
        ({"upload_id": "up1", "url": "https://x.test/v"}, "link"),
        ({"upload_id": "up1", "path": "/tmp/v"}, "path"),
        ({"upload_id": "up1", "data": "bytes"}, "file data"),
        ({"upload_id": "up1", "clip_count": 7}, "count"),
        ({"upload_id": "up1", "clip_count": True}, "bool count"),
        ({"upload_id": "up1", "length": "huge"}, "length"),
        ({"upload_id": "up1", "caption_style": "fake"}, "captions"),
        ({"upload_id": "up1", "layout": "fake"}, "layout")):
    check(refused(lambda args=args: server.call_tool(
        user(), "quote_clip", args)), f"{label} did not refuse")
meta["clipupload:up1"]["path"] = str(tmp / "gone.mp4")
check(refused(lambda: server.call_tool(
    user(), "quote_clip", {"upload_id": "up1"})),
    "missing file quoted")
reset()
# Free Clip behavior lives in check_clip_free. This paid suite
# only pins that the old paid refusal is gone.
check("clipping is a paid feature" not in SRC,
      "the paid Clip refusal returned")

# A changed upload record moves the signed quote.
reset()
account = user()
quoted = server.call_tool(account, "quote_clip", {"upload_id": "up1"})
meta["clipupload:up1"]["duration"] = 181
check(refused(lambda: server.call_tool(account, "create_clip", {
    "upload_id": "up1", "quote_token": quoted["quote_token"],
    "confirm_spend": True, "max_cents": 100,
    "idempotency_key": "clip-moved-1"}))
    and not jobs and account["balance_cents"] == 1000,
    "changed upload created")

# CLI streams the local file to the API key route.
sent = {}


class Resp:
    status = 200

    def read(self):
        return b'{"upload_id":"up1"}'

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass


def opener(request, timeout=None):
    sent["url"] = request.full_url
    sent["length"] = request.headers.get("Content-length")
    sent["body"] = request.data.read()
    return Resp()


client = cli.Client("https://moonfactory.test", "key", opener)
check(client.upload_clip(str(source))["upload_id"] == "up1"
      and sent["url"].endswith("/api/v1/clips/upload")
      and int(sent["length"]) == len(sent["body"])
      and b"local-video" in sent["body"],
      "CLI Clip upload moved")


class FakeClient:
    def __init__(self):
        self.calls = []

    def upload_clip(self, path, attempt_key=None):
        self.calls.append(("upload", path))
        return {"upload_id": "up1"}

    def call(self, tool, args=None):
        self.calls.append((tool, copy.deepcopy(args or {})))
        if tool == "quote_clip":
            return {"spendable": True, "balance_cents": 15,
                    "quote_token": "tok", "quote": {}}
        return {"ok": tool}


fake = FakeClient()
args = cli.build_parser().parse_args([
    "clip", "create", "--file", "talk.mp4",
    "--input", '{"clip_count":"auto"}',
    "--yes", "--max-cents", "15"])
check(cli.run(args, fake) == {"ok": "create_clip"}
      and [x[0] for x in fake.calls]
      == ["upload", "quote_clip", "create_clip"]
      and fake.calls[1][1] == {"clip_count": "auto",
                               "upload_id": "up1"},
      "CLI Clip flow moved")
check('"/api/v1/clips/upload"' in SRC
      and "require_api_user(authorization), file" in SRC
      and "clip owned uploads" in SRC,
      "API upload route or docs missing")
# 2026-12-18: the ToAPIs exclusion pin is retired.
# Jack's cheapest-route order wires ToAPIs in code;
# the deploy gate stays a separate decision.
check("toapis" in SRC.lower(), "ToAPIs wiring missing")

if failures:
    print("FAIL check_clip_mcp")
    for failure in failures:
        print("-", failure)
    raise SystemExit(1)
print("PASS check_clip_mcp")
