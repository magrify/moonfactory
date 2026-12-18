#!/usr/bin/env python3
"""Safe agent Clone for MCP and CLI. Mocks only.

No network, Modal call, provider, upload, generation, render,
or spend. The real agent quote and create cores run on local
pure plan fixtures. Clone plan purity, trims, settlement caps,
and house restore rails live in check_clone_safety.
"""

import ast
import copy
import hashlib
import json
import sys
import tempfile
import textwrap
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))
sys.path.insert(0, str(ROOT / "cli"))
import app, mcp_server  # noqa: E402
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
            return textwrap.dedent(
                ast.get_source_segment(SRC, node) or "")
    raise AssertionError(name)


class HTTPException(Exception):
    def __init__(self, status_code=None, detail=None):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


tmp = Path(tempfile.mkdtemp())
(tmp / "src.mp4").write_bytes(b"owned-video")
state = {}
events = []


def reset():
    state.clear()
    events.clear()
    state.update({
        "adaptation": "both", "charge": 123, "method": "balance",
        "ceiling_ok": True, "picture": "QUJD",
        "move_money": False, "core": None,
    })


def make_plan(user, body):
    model = body.get("model") or "seedance2_mini"
    house = model in app.HOUSE_MODEL_PRICING_LANE
    adaptation = ("animate" if model == "wan2.2" else
                  "start" if house else state["adaptation"])
    composed = {"model": model,
                "prompt": body.get("prompt") or "clone words",
                "aspect_ratio": "9:16"}
    if house:
        composed.update({"segments": 2,
                         "start_image_png_b64": "AA=="})
        if model == "wan2.2":
            composed["lane"] = "production"
    else:
        composed["duration_seconds"] = 10
    character = {
        "id": "char", "images": [{"b64": state["picture"]}],
        "input_verdict": {"score": 0.0, "flagged": False},
        "elements": []}
    return {
        "model": model, "body": composed,
        "adaptation": adaptation, "duration": 40.0,
        "reference_seconds": 15.0, "clone_mode": None,
        "character_media": adaptation != "text",
        "image_slots": [("character", None)],
        "source": {"id": "src", "source_width": 720,
                   "source_height": 1280},
        "character": character, "elements": []}


def quote_answer(user, plan):
    events.append("quote")
    if plan["model"] in app.HOUSE_MODEL_PRICING_LANE:
        included = state["method"] == "included"
        return {
            "model": plan["model"], "segments": 2,
            "balance_debit_cents": 0 if included else state["charge"],
            "payment": ({"method": "included",
                         "included_debit_cents": 20.0}
                        if included else {"method": "balance"})}
    return {
        "model": plan["model"], "duration_seconds": 10,
        "balance_debit_cents": state["charge"],
        "ceiling_ok": state["ceiling_ok"], "lane_paused": False,
        "payment": {"method": state["method"],
                    "charge_cents": state["charge"]}}


def materialize(user, plan):
    events.append("materialize")
    if state["move_money"]:
        state["charge"] += 1
    return ({**plan["body"],
             "reference_video_urls": ["https://files.example/t.mp4"]},
            {"score": 0.0, "flagged": False})


def job_core(user, body, base, ip, **kwargs):
    events.append("core")
    state["core"] = {"body": body, "base": base, "ip": ip, **kwargs}
    return {"id": "job1", "status": "queued",
            "model": body["model"]}


ns = {
    "HTTPException": HTTPException, "hashlib": hashlib,
    "json": json, "FILES_DIR": tmp, "pricing": app.pricing,
    "HOUSE_MODEL_PRICING_LANE": app.HOUSE_MODEL_PRICING_LANE,
    "EDITCLONE_CLONE_MODEL": app.EDITCLONE_CLONE_MODEL,
    "_editclone_clone_plan": make_plan,
    "_editclone_clone_quote_answer": quote_answer,
    "_editclone_preflight_clone": lambda u, p, ip: events.append(
        "preflight"),
    "_editclone_materialize_clone": materialize,
    "create_job_core": job_core,
    "_rate_limited": lambda *a: False,
    "is_paid": lambda u: bool(u.get("paid")),
    "is_owner": lambda u: bool(u.get("is_owner")),
    "ceiling_allows": lambda u, raw: bool(u.get("is_owner")) or (
        float(u.get("cost_settled_cents") or 0) + float(raw)
        <= float(u.get("net_paid_cents") or 0)),
}
for name in ("_editclone_plan_hash", "_clone_agent_quote",
             "quote_clone_core", "create_clone_core"):
    exec(fn(name), ns)


def user(**kw):
    return {"id": "u", "plan": "paid", "paid": True,
            "verified": True, "balance_cents": 1000,
            "net_paid_cents": 100000, "cost_settled_cents": 0,
            **kw}


meta = {}
checks = []
server = mcp_server.MoonfactoryMCP({
    "quote_clone": lambda u, b: ns["quote_clone_core"](
        u, b, "127.0.0.1"),
    "create_clone": lambda u, b: ns["create_clone_core"](
        u, b, "https://moonfactory.test", "127.0.0.1"),
    "create_checks": lambda u, kind: checks.append(kind),
}, secret=lambda: "test-secret", store=meta,
    base_url="https://moonfactory.test", now=lambda: 2_000_000.0)


def refused(call):
    try:
        call()
    except Exception as exc:
        return exc
    return None


request = {"source_job_id": "src", "character_id": "char",
           "model": "seedance2_mini"}
reset(); meta.clear(); checks.clear()
account = user()
quoted = server.call_tool(account, "quote_clone", request)
check(quoted["spendable"] and quoted["balance_cents"] == 123
      and quoted["quote"]["generation_count"] == 1
      and len(quoted["quote"]["plan_hash"]) == 64
      and "materialize" not in events and "core" not in events,
      f"pure signed Clone quote moved {quoted}")
check("QUJD" not in repr(quoted) and str(tmp) not in repr(quoted),
      "quote leaked picture data or a path")
approval = {"quote_token": quoted["quote_token"],
            "confirm_spend": True, "max_cents": 123,
            "idempotency_key": "clone-attempt-1"}
check(refused(lambda: server.call_tool(
    account, "create_clone",
    {**request, **approval, "max_cents": 122})),
    "low cents ceiling created")
check(refused(lambda: server.call_tool(
    account, "create_clone",
    {**request, **approval, "confirm_spend": False})),
    "missing approval created")
made = server.call_tool(account, "create_clone",
                        {**request, **approval})
check(made["job"]["id"] == "job1" and checks == ["clone"]
      and state["core"]["_trusted_no_auto_reload"] is True
      and state["core"]["_trusted_job_fields"] == {
          "editclone_source_id": "src", "clone_mode": None}
      and state["core"]["_trusted_char_verdict"]["flagged"] is False
      and state["core"]["_trusted_character_id"] == "char",
      "approved Clone did not use trusted shared core")
check(events.index("preflight") < events.index("materialize")
      < events.index("core"), "Clone checks ran after media")
again = server.call_tool(account, "create_clone",
                         {**request, **approval})
check(again.get("idempotent_replay")
      and events.count("core") == 1,
      "idempotency replay created twice")

# A swapped picture moves the exact signed plan.
reset(); meta.clear()
quoted = server.call_tool(user(), "quote_clone", request)
state["picture"] = "REVG"
check(refused(lambda: server.call_tool(user(), "create_clone", {
    **request, "quote_token": quoted["quote_token"],
    "confirm_spend": True, "max_cents": 123,
    "idempotency_key": "clone-moved-1"}))
    and "materialize" not in events,
    "changed character picture created from an old quote")

# Money is checked before media, and read again after it.
reset(); meta.clear(); state["method"] = "insufficient"
quoted = server.call_tool(user(balance_cents=1),
                          "quote_clone", request)
check(not quoted["spendable"] and "quote_token" not in quoted
      and "materialize" not in events,
      "low balance Clone got a token or prepared media")
check(refused(lambda: ns["create_clone_core"](
    user(balance_cents=1), request, "base", "ip"))
    and "materialize" not in events,
    "create prepared media before balance refusal")
reset(); meta.clear()
quoted = server.call_tool(user(), "quote_clone", request)
state["move_money"] = True
check(refused(lambda: server.call_tool(user(), "create_clone", {
    **request, "quote_token": quoted["quote_token"],
    "confirm_spend": True, "max_cents": 200,
    "idempotency_key": "clone-moved-2"}))
    and "core" not in events,
    "money moved during media preparation still dispatched")

# Text only, ceiling, account, and house rails fail closed.
for setup, account, label in (
        ({"adaptation": "text"}, user(), "text only"),
        ({"ceiling_ok": False}, user(), "ceiling"),
        ({}, user(verified=False), "unverified"),
        ({}, user(past_due=True), "past due")):
    reset(); meta.clear(); state.update(setup)
    quoted = server.call_tool(account, "quote_clone", request)
    check(not quoted["spendable"] and "quote_token" not in quoted,
          f"{label} Clone was spendable")
reset(); meta.clear(); state["method"] = "included"
quoted = server.call_tool(user(plan="creator"), "quote_clone", {
    **request, "model": "wan2.2"})
check(quoted["spendable"] and quoted["balance_cents"] == 0
      and quoted["quote"]["payment"]["method"] == "included",
      "house included Clone moved")
for account, label in ((user(balance_cents=1), "house balance"),
                       (user(net_paid_cents=0), "house ceiling")):
    reset(); meta.clear(); state["charge"] = 50
    quoted = server.call_tool(account, "quote_clone", {
        **request, "model": "wan2.2"})
    check(not quoted["spendable"] and "quote_token" not in quoted
          and "materialize" not in events,
          f"{label} Clone was spendable")

# MCP takes owned ids only.
reset()
for args, label in (
        ({**request, "url": "https://x.test/v"}, "link"),
        ({**request, "path": "/tmp/v"}, "path"),
        ({**request, "data": "bytes"}, "file data"),
        ({**request, "source_job_id": "https://x.test/v"}, "link id"),
        ({**request, "character_element_ids": ["e1", "e1"]},
         "duplicate elements"),
        ({"source_job_id": "src"}, "missing character")):
    check(refused(lambda args=args: server.call_tool(
        user(), "quote_clone", args)), f"{label} did not refuse")
check(refused(lambda: server.call_tool(
    user(paid=False), "quote_clone", request)),
    "unpaid Clone quoted")


class FakeClient:
    def __init__(self):
        self.calls = []

    def call(self, tool, args=None):
        self.calls.append((tool, copy.deepcopy(args or {})))
        if tool == "quote_clone":
            return {"spendable": True, "balance_cents": 123,
                    "quote_token": "tok", "quote": {}}
        return {"ok": tool}


fake = FakeClient()
args = cli.build_parser().parse_args([
    "clone", "create", "--source-job-id", "src",
    "--character-id", "char", "--element-id", "e1",
    "--model", "seedance", "--yes", "--max-cents", "123"])
check(cli.run(args, fake) == {"ok": "create_clone"}
      and [x[0] for x in fake.calls]
      == ["quote_clone", "create_clone"]
      and fake.calls[0][1] == {
          "source_job_id": "src", "character_id": "char",
          "character_element_ids": ["e1"], "model": "seedance"},
      "CLI Clone flow moved")

create = fn("create_clone_core")
check(create.index("_clone_agent_quote")
      < create.index("_editclone_preflight_clone")
      < create.index("_editclone_materialize_clone")
      and "_trusted_no_auto_reload=True" in create
      and "create_job_core" in create,
      "create order or shared core moved")
docs = (ROOT / "docs" / "agents-mcp-cli.md").read_text()
check("quote_clone" in docs and "clone create" in docs
      and "clone owned" in SRC, "Clone docs missing")
# 2026-12-18: the ToAPIs exclusion pin is retired.
# Jack's cheapest-route order wires ToAPIs in code;
# the deploy gate stays a separate decision.
check("toapis" in SRC.lower(), "ToAPIs wiring missing")
tools = {t["name"] for t in mcp_server.TOOLS}
check({"quote_clone", "create_clone"} <= tools,
      "Clone tools are not listed")

if failures:
    print("FAIL check_clone_mcp")
    for failure in failures:
        print("-", failure)
    raise SystemExit(1)
print("PASS check_clone_mcp")
