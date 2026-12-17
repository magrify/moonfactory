"""Local checks for script shorts on MCP and CLI (2026-12-16).

Real script splitting and the real cleaner, quote, options,
and create cores run against local stores. No Modal, network,
writing model, stock, narration, generation, render, or spend.

Run:  python3 scratch/check_short_mcp.py
"""
import ast
import copy
import json
import secrets
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))
sys.path.insert(0, str(ROOT / "cli"))

import mcp_server  # noqa: E402
import moonfactory as cli  # noqa: E402
import shorts  # noqa: E402

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)
    return cond


class HTTPException(Exception):
    def __init__(self, status_code, detail):
        self.status_code = status_code
        self.detail = detail


class JSONResponse:
    def __init__(self, body, status_code=200):
        self.body = body
        self.status_code = status_code


CLOCK = {"now": 2_000_000.0}
jobs = {}
meta = {"freecount:total": 0}
spawned = []
daily = {}


def is_paid(user):
    return user.get("plan") == "creator" \
        or float(user.get("net_paid_cents") or 0) > 0


def free_total(user):
    return int(user.get("free_jobs_total") or 0)


def reserve(user):
    if free_total(user) >= 5:
        return "cap", user
    if meta["freecount:total"] >= 100:
        return "ceiling", user
    user["free_jobs_total"] = free_total(user) + 1
    meta["freecount:total"] += 1
    return "ok", user


def gate(user, lane, ip, *texts):
    if user.get("suspended") or any("ILLEGAL" in t for t in texts):
        raise HTTPException(400, "that text cannot run")


SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)
wanted = {"CUSTOM_AUDIO_MAX_CHARS", "DEFAULT_SPEECH_VOICE",
          "SPEECH_VOICES", "SPEECH_VOICE_LABELS", "CLONE_VOICE_ID",
          "ALL_SPEECH_VOICES", "CLONE_REFERENCE_TEXT_MAX",
          "SHORTS_DAILY_CAP_PAID", "SHORTS_STAGES",
          "SHORTS_MUSIC_STYLES", "SHORTS_CUSTOM_MUSIC",
          "_COMMON_CREATE_FIELDS", "_SHORT_CREATE_FIELDS"}
nodes = [node for node in TREE.body
         if isinstance(node, ast.Assign) and any(
             isinstance(t, ast.Name) and t.id in wanted
             for t in node.targets)]
for name in ("_unknown_create_fields", "_unknown_fields_detail",
             "_refuse_unknown_fields", "_clean_short_request",
             "_short_options_core",
             "quote_short_core", "create_short_core"):
    nodes.append(next(node for node in ast.walk(TREE)
                      if isinstance(node, ast.FunctionDef)
                      and node.name == name))
studio = {
    "HTTPException": HTTPException, "JSONResponse": JSONResponse,
    "shorts": shorts, "jobs": jobs, "meta": meta,
    "llm_providers": SimpleNamespace(
        is_draft_model=lambda value: False,
        DRAFT_MODEL_DEFAULT="default",
        normalize_draft_model=lambda value: value or None,
        DraftModelUnavailable=type("DraftModelUnavailable",
                                   (Exception,), {})),
    "enforce_prompt_gate": gate, "is_paid": is_paid,
    "is_owner": lambda user: False,
    "free_jobs_total": free_total,
    "_shorts_daily_used": lambda user: daily.get(user["id"], 0),
    "FREE_CLIPS_TOTAL": 5, "FREE_PLATFORM_TOTAL_CEILING": 100,
    "reserve_free_slot": reserve,
    "pricing": SimpleNamespace(
        voice_clone_price_cents=lambda owner=False: 2),
    "_decode_clone_reference": lambda value: b"ref",
    "_store_clone_reference": lambda job, ref, text: None,
    "pysecrets": secrets, "_now": lambda: CLOCK["now"],
    "_index_job": lambda job: daily.__setitem__(
        job["user_id"], daily.get(job["user_id"], 0) + 1),
    "public_job": lambda job: copy.deepcopy(job),
    "usage": lambda user: user.setdefault("usage", {"free_jobs": 0}),
    "save_user": lambda user: None,
    "count_generation": lambda user: user.__setitem__(
        "free_jobs_total", free_total(user) + 1),
    "process_short_job": SimpleNamespace(
        spawn=lambda job_id: spawned.append(job_id)),
}
exec(compile(ast.Module(body=nodes, type_ignores=[]),
             "app.py short cores", "exec"), studio)  # noqa: S102
studio["SPEECH_VOICE_LABELS"]["clone"] = "Voice cloning"


def create_short(user, body):
    result = studio["create_short_core"](
        user, body, "127.0.0.1", script_only=True)
    return result.body


server = mcp_server.MoonfactoryMCP({
    "catalog": lambda user: {"models": [], "image_models": []},
    "balance": lambda user: {},
    "quote_video": lambda user, body: {},
    "quote_image": lambda user, body: {},
    "short_options": studio["_short_options_core"],
    "quote_short": lambda user, body: studio["quote_short_core"](
        user, body, "127.0.0.1"),
    "create_short": create_short,
    "create_checks": lambda user, kind: None,
    "get_job": lambda user, job_id: jobs[job_id],
    "list_jobs": lambda user, section=None, offset=0, page=None: {"jobs": []},
    "house_video_terms": lambda user, body, quote: {},
    "is_owner": lambda user: False,
}, secret="local-test-secret", store={},
    base_url="https://moonfactory.app", now=lambda: CLOCK["now"])


def user(uid="u1", paid=False, **extra):
    return {"id": uid, "plan": "creator" if paid else "free",
            "verified": True, "free_jobs_total": 0,
            "balance_cents": 0, **extra}


def call(account, name, args=None):
    return server.handle(account, {
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": name, "arguments": args or {}}})[1]


def ok(account, name, args=None):
    body = call(account, name, args)
    result = body.get("result") or {}
    check(not result.get("isError") and "error" not in body,
          f"{name} errored: {body}")
    return result.get("structuredContent") or {}


def refused(account, name, args, msg):
    before = len(jobs)
    body = call(account, name, args)
    result = body.get("result") or {}
    check(result.get("isError") is True or "error" in body,
          msg + " (not refused)")
    check(len(jobs) == before, msg + " (a job was created anyway)")


free = user()
script = "A paper boat crosses the pond.\nThe sun turns the water gold."
options = ok(free, "get_short_options")
check(all(v["id"] != "clone" for v in options["voices"])
      and not ({"draft_models", "topic_available", "stock_provider",
                "voice_clone_price_cents"} & set(options)),
      "options leak topic, clone, or provider facts")
quoted = ok(free, "quote_short", {"script": script, "split": "lines"})
check(quoted["balance_cents"] == 0
      and quoted["quote"]["generation_count"] == 1
      and quoted["quote"]["line_count"] == 2
      and quoted["quote"]["duration_exact"] is False
      and quoted["quote_token"] and not jobs and not spawned,
      "quote created work or changed accounting")
approval = {"script": script, "split": "lines",
            "quote_token": quoted["quote_token"],
            "confirm_spend": True, "max_cents": 0,
            "idempotency_key": "short-one"}
refused(free, "create_short", {**approval, "confirm_spend": False},
        "unapproved short")
created = ok(free, "create_short", approval)
check(created["job"]["kind"] == "short"
      and created["job"]["short_lines"] == quoted["quote"]["lines"]
      and created["job"]["charged_cents"] == 0
      and free["free_jobs_total"] == 1 and len(spawned) == 1,
      "create did not queue one exact website short")
check(ok(free, "create_short", approval).get("idempotent_replay")
      and len(spawned) == 1 and free["free_jobs_total"] == 1,
      "replay counted or queued twice")

for args, msg in (
        ({"script": script, "topic": "boats"}, "topic"),
        ({"script": script, "draft_model": "x"}, "draft model"),
        ({"script": script, "length_seconds": 30}, "length target"),
        ({"script": script, "voice": "clone"}, "clone voice"),
        ({"script": script, "clone_reference_text": "hi"}, "clone text"),
        ({"script": script, "url": "https://x.test"}, "unknown field"),
        ({"script": 3}, "wrong script type"),
        ({"script": script, "beat_sync": "yes"}, "wrong bool type"),
        ({"script": "ILLEGAL words"}, "illegal script"),
        ({"script": script, "voice": "am_michael"}, "paid voice free"),
        ({"script": script, "music": "custom",
          "music_prompt": "warm piano"}, "custom music free")):
    refused(user("u2"), "quote_short", args, msg)

paid = user("paid", paid=True)
ai = ok(paid, "quote_short", {
    "script": script, "visuals": "ai",
    "style": next(iter(shorts.VISUAL_STYLES))})
check("fall back to stock" in ai["quote"]["visual_fallback"]
      and ai["quote"]["payment"]["method"] == "paid_daily_short",
      "AI fallback or paid cap terms missing")
for account, msg in (
        (user("a", verified=False), "unverified"),
        (user("b", past_due=True), "past due"),
        (user("c", free_jobs_total=5), "free cap")):
    result = ok(account, "quote_short", {"script": script})
    check(not result["spendable"] and "quote_token" not in result,
          msg + " got a token")
daily["paid"] = studio["SHORTS_DAILY_CAP_PAID"]
check(not ok(paid, "quote_short", {"script": script})["spendable"],
      "paid daily cap got a token")
daily["paid"] = 0
meta["freecount:total"] = 100
check(not ok(user("d"), "quote_short", {"script": script})["spendable"],
      "platform ceiling got a token")
meta["freecount:total"] = 1

moved_user = user("moved")
moved = ok(moved_user, "quote_short", {"script": script})
moved_user["free_jobs_total"] = 1
refused(moved_user, "create_short", {
    "script": script, "quote_token": moved["quote_token"],
    "confirm_spend": True, "max_cents": 0,
    "idempotency_key": "short-moved"}, "moved terms")


class FakeClient:
    def __init__(self):
        self.calls = []

    def call(self, tool, arguments=None):
        self.calls.append((tool, arguments))
        if tool == "quote_short":
            return {"spendable": True, "balance_cents": 0,
                    "quote": {"generation_count": 1},
                    "quote_token": "token"}
        return {"job": {"id": "short1"}}


with tempfile.TemporaryDirectory() as tmp:
    script_file = Path(tmp) / "script.txt"
    script_file.write_text(script)
    input_file = Path(tmp) / "short.json"
    input_file.write_text(json.dumps({"visuals": "stock"}))
    fake = FakeClient()
    args = cli.build_parser().parse_args([
        "short", "create", "--input-file", str(input_file),
        "--script-file", str(script_file),
        "--yes", "--max-cents", "0",
        "--idempotency-key", "cli-short"])
    check(cli.run(args, fake)["job"]["id"] == "short1"
          and fake.calls[0][1] == {"visuals": "stock",
                                    "script": script}
          and [n for n, _ in fake.calls]
          == ["quote_short", "create_short"],
          "CLI script file or approval flow moved")

check('"short": "shortcreate"' in SRC
      and "script_only=True" in SRC,
      "web app does not wire short pace and script only core")
if failures:
    print("FAIL")
    for failure in failures:
        print("-", failure)
    raise SystemExit(1)
print("PASS check_short_mcp")
