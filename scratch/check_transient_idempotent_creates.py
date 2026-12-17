#!/usr/bin/env python3
"""Transient refusals, account locks, and idempotent resumes.

Local fixtures only. No Modal call, network, provider, upload
to a service, generation, render, or spend.
"""
import ast
import functools
import hashlib
import secrets
import textwrap
import time
import http.client
import json
import sys
import tempfile
import threading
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


class CoreRefusal(Exception):
    def __init__(self, status_code, detail):
        self.status_code = status_code
        self.detail = detail


def refused(call):
    try:
        call()
    except Exception as exc:
        return exc
    return None


# -- MCP --------------------------------------------------------------------
clock = [2_000_000.0]
REQ = {"prompt": "a moon", "nested": {"n": 1}}


def make_server(store, checks, creates, extra=None):
    service = {
        "quote_video": lambda u, b: {
            "lane_paused": False, "ceiling_ok": True,
            "balance_debit_cents": 50,
            "payment": {"method": "balance", "charge_cents": 50}},
        "create_video": lambda u, b: (
            creates.append(b) or {"id": f"job{len(creates)}",
                                   "status": "queued"}),
        "create_checks": checks,
    }
    service.update(extra or {})
    return mcp_server.MoonfactoryMCP(
        service, secret="local-test", store=store,
        base_url="https://moonfactory.test", now=lambda: clock[0])


def attempt(server, token, key="key-first-1", request=None):
    return server._approved_create(
        {"id": "u"},
        {"quote_token": token, "confirm_spend": True,
         "max_cents": 50, "idempotency_key": key},
        "video", "video", REQ if request is None else request)


# 3-arg checks: see the exact request, transient refusal writes
# nothing, same quote+key then succeed; mutating the copy is safe.
store, creates, seen = {}, [], []
gate = {"closed": True}


def checks3(user, kind, request=None):
    seen.append((kind, json.loads(json.dumps(request))))
    request["prompt"] = "mutated"
    request["nested"]["n"] = 99
    if gate["closed"]:
        raise CoreRefusal(429, "too many jobs running right now")


server = make_server(store, checks3, creates)
token = server._quoted({"id": "u"}, "video", "video", REQ)["quote_token"]
exc = refused(lambda: attempt(server, token))
check(isinstance(exc, mcp_server.ToolError) and exc.status == 429
      and "too many" in exc.detail, f"checks refusal moved: {exc!r}")
check(store == {}, f"transient checks refusal left records: {store}")
check(seen == [("video", REQ)], f"checks saw wrong request: {seen}")
gate["closed"] = False
made = attempt(server, token)
check(made["job"]["id"] == "job1" and creates == [REQ],
      f"same quote+key did not succeed cleanly: {made} {creates}")
check(sorted(k.split(':')[0] for k in store) == ["mcpidem", "mcpquote"],
      f"records after success wrong: {store}")

# A TypeError raised INSIDE the checks is not a signature guess.
store2, creates2, calls2 = {}, [], []


def checks_boom(user, kind, request=None):
    calls2.append(1)
    raise TypeError("inner bug")


server2 = make_server(store2, checks_boom, creates2)
token2 = server2._quoted({"id": "u"}, "video", "video", REQ)["quote_token"]
exc = refused(lambda: attempt(server2, token2))
check(isinstance(exc, TypeError) and calls2 == [1] and store2 == {}
      and not creates2, f"inner TypeError swallowed/retried: {exc!r} {calls2}")

# Legacy 2-arg lambda, plus signature shapes.
store3, creates3 = {}, []
server3 = make_server(store3, lambda u, kind: None, creates3)
token3 = server3._quoted({"id": "u"}, "video", "video", REQ)["quote_token"]
check(attempt(server3, token3)["job"]["id"] == "job1",
      "2-arg create_checks broke")
got = []
mcp_server._create_checks(
    lambda u, k, *, request=None: got.append(request), {}, "video", REQ)
mcp_server._create_checks(
    lambda u, k, *a: got.append(a[0]), {}, "video", REQ)
mcp_server._create_checks(
    lambda u, k, **kw: got.append(kw["request"]), {}, "video", REQ)
check(got == [REQ, REQ, REQ], f"signature shapes lost request: {got}")

# Service lock wins, and it is the shared RLock the core re-enters.
locks, lock_calls, store4, creates4 = {}, [], {}, []


def app_lock(uid):
    lock_calls.append(uid)
    return locks.setdefault(uid, threading.RLock())


def create_reentering(user, body):
    with app_lock(user["id"]):  # deadlocks on a plain module Lock
        creates4.append(body)
    return {"id": "job1", "status": "queued"}


server4 = make_server(store4, lambda u, kind: None, creates4,
                      {"user_lock": app_lock,
                       "create_video": create_reentering})
token4 = server4._quoted({"id": "u"}, "video", "video", REQ)["quote_token"]
check(attempt(server4, token4)["job"]["id"] == "job1"
      and lock_calls[0] == "u" and "u" in locks,
      "service user_lock was not used")

# Once the core starts, failure records stay (no blanket release).
store5 = {}
server5 = make_server(
    store5, lambda u, kind, request=None: None, [],
    {"create_video": lambda u, b: (_ for _ in ()).throw(
        CoreRefusal(503, "the model is unavailable right now"))})
token5 = server5._quoted({"id": "u"}, "video", "video", REQ)["quote_token"]
check(refused(lambda: attempt(server5, token5)) is not None
      and sorted(k.split(':')[0] for k in store5)
      == ["mcpidem", "mcpquote"]
      and [v["status"] for k, v in store5.items()
           if k.startswith("mcpidem:")] == ["failed"],
      f"core failure records were released: {store5}")

# -- CLI --------------------------------------------------------------------
class FakeResponse:
    def __init__(self, status, raw):
        self.status, self._raw = status, raw

    def read(self):
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def ok_raw(result=None):
    return json.dumps({"jsonrpc": "2.0", "id": 1, "result": {
        "structuredContent": result or {"job": {"id": "job9"}},
        "isError": False, "content": []}}).encode()


def tool_error_raw(words="that attempt may still be running"):
    return json.dumps({"jsonrpc": "2.0", "id": 1, "result": {
        "structuredContent": {"error": words, "status": 409},
        "isError": True, "content": []}}).encode()


def rpc_error_raw(words="Invalid params"):
    return json.dumps({"jsonrpc": "2.0", "id": 1, "error": {
        "code": -32602, "message": words}}).encode()


def scripted(outcomes):
    sent, sleeps = [], []

    def opener(request, timeout=None):
        sent.append(request.data if isinstance(request.data, bytes)
                    else b"<stream>")
        outcome = outcomes[min(len(sent) - 1, len(outcomes) - 1)]
        if isinstance(outcome, Exception):
            raise outcome
        return FakeResponse(*outcome)

    client = cli.Client("https://moonfactory.test", "mf_live_test",
                        opener=opener, sleep=sleeps.append)
    return client, sent, sleeps


APPROVED = {"request": {"prompt": "x"}, "quote_token": "tok",
            "confirm_spend": True, "max_cents": 42,
            "idempotency_key": "attempt-0001"}

# Lost answer, gateway page, then the stored result. Exact bytes.
client, sent, sleeps = scripted([
    urllib.error.URLError("connection refused"),
    (503, b"<html>gateway</html>"),
    (200, ok_raw())])
check(client.call("create_video", dict(APPROVED))["job"]["id"] == "job9"
      and len(sent) == 3 and len(set(sent)) == 1
      and sleeps == [0.5, 1.0],
      f"approved replay wrong: {len(sent)} {sleeps} {sent}")
body = json.loads(sent[0])
check(body["params"]["arguments"] == APPROVED
      and body["params"]["name"] == "create_video",
      "replay changed tool or arguments")

for label, outcomes in (
        ("timeout", [TimeoutError("timed out"), (200, ok_raw())]),
        ("reset", [ConnectionResetError("reset"), (200, ok_raw())]),
        ("cut body", [http.client.IncompleteRead(b"{"), (200, ok_raw())]),
        ("502 json", [(502, b'{"detail":"bad gateway"}'), (200, ok_raw())]),
        ("504 string error", [(504, b'{"error":"Bad Gateway"}'),
                              (200, ok_raw())]),
        ("503 empty", [(503, b""), (200, ok_raw())]),
        ("500 html", [(500, b"<html>"), (200, ok_raw())]),
        ("500 json", [(500, b'{"detail":"boom"}'),
                      (200, ok_raw())])):
    client, sent, _ = scripted(outcomes)
    check(client.call("create_video", dict(APPROVED))["job"]["id"] == "job9"
          and len(sent) == 2 and len(set(sent)) == 1,
          f"{label} did not replay once exactly")

for label, outcomes, words in (
        ("isError 503", [(503, tool_error_raw())], "still be running"),
        ("isError 200", [(200, tool_error_raw())], "still be running"),
        ("rpc error 503", [(503, rpc_error_raw())], "Invalid params"),
        ("400", [(400, b'{"detail":"bad"}')], "HTTP 400"),
        ("401", [(401, b'{}')], "valid API key"),
        ("409 html", [(409, b"<html>")], "not JSON"),
        ):
    client, sent, sleeps = scripted(outcomes + [(200, ok_raw())])
    exc = refused(lambda: client.call("create_video", dict(APPROVED)))
    check(isinstance(exc, cli.CliError) and words in str(exc)
          and len(sent) == 1 and not sleeps,
          f"{label} retried or moved words: {exc!r} {len(sent)}")

for label, tool, args in (
        ("read", "get_balance", {}),
        ("quote", "quote_video", {"request": {"prompt": "x"}}),
        ("token only", "create_video", {"quote_token": "tok"}),
        ("key only", "create_video", {"idempotency_key": "attempt-1"}),
        ("empty key", "create_video",
         {"quote_token": "tok", "idempotency_key": ""})):
    client, sent, sleeps = scripted([
        urllib.error.URLError("down"), (200, ok_raw())])
    exc = refused(lambda: client.call(tool, args))
    check(isinstance(exc, cli.CliError) and "could not reach" in str(exc)
          and len(sent) == 1 and not sleeps,
          f"{label} retried: {exc!r} {len(sent)}")
    client, sent, _ = scripted([(503, b"<html>"), (200, ok_raw())])
    check(refused(lambda: client.call(tool, args)) is not None
          and len(sent) == 1, f"{label} replayed a gateway status")

# Bounded: 3 attempts total, original words at the end.
client, sent, sleeps = scripted([urllib.error.URLError("down")])
exc = refused(lambda: client.call("create_video", dict(APPROVED)))
check(len(sent) == 3 and len(set(sent)) == 1 and sleeps == [0.5, 1.0]
      and str(exc).startswith(
          "could not reach https://moonfactory.test: down")
      and "attempt-0001" in str(exc),
      f"transport exhaustion wrong: {len(sent)} {exc!r}")
client, sent, _ = scripted([(503, b"<html>")])
exc = refused(lambda: client.call("create_video", dict(APPROVED)))
check(len(sent) == 3 and str(exc).startswith(
    "the server answered HTTP 503 with a body that is not JSON")
    and "attempt-0001" in str(exc),
    f"gateway exhaustion wrong: {len(sent)} {exc!r}")
client, sent, _ = scripted([(504, b'{"detail":"late"}')])
exc = refused(lambda: client.call("create_video", dict(APPROVED)))
check(len(sent) == 3
      and str(exc).startswith("the server answered HTTP 504")
      and "attempt-0001" in str(exc),
      f"gateway json exhaustion wrong: {len(sent)} {exc!r}")

# Uploads never replay.
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp, "clip.mp4")
    path.write_bytes(b"clip-bytes")
    client, sent, _ = scripted([urllib.error.URLError("down")])
    exc = refused(lambda: client.upload_clip(str(path)))
    check(isinstance(exc, cli.CliError) and len(sent) == 1,
          f"upload retried: {len(sent)}")

# -- app helpers -------------------------------------------------------------
SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)

def func_src(name):
    for node in ast.walk(TREE):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and node.name == name:
            return ast.get_source_segment(SRC, node) or ""
    raise AssertionError(name)

class HTTPException(Exception):
    def __init__(self, status_code=None, detail=None):
        self.status_code, self.detail = status_code, detail

jobs, meta, users, locks = {}, {}, {}, {}
clock2 = [3_000_000.0]
daily = {"template": 0, "short": 0}
rates = []
image_creates = []
def image_core(user, body, ip):
    image_creates.append(dict(body))
    jobs["img1"] = {"id": "img1", "user_id": user["id"],
                    "kind": "image", "status": "running"}
    return {"job_id": "img1", "status": "running"}

ns = {
    "jobs": jobs, "meta": meta, "users": users, "json": json,
    "hashlib": hashlib, "functools": functools,
    "pysecrets": secrets, "HTTPException": HTTPException,
    "JSONResponse": type("JSONResponse", (), {
        "__init__": lambda self, content, status_code=200: (
            setattr(self, "content", content),
            setattr(self, "status_code", status_code),
            setattr(self, "body", json.dumps(content).encode()))[0]}),
    "public_job": lambda job: {"id": job["id"],
                               "status": job.get("status")},
    "_TEMPLATE_CLAIM_LOCK": threading.Lock(),
    "_RETRY_CLAIM_SECONDS": 900,
    "_user_lock": lambda uid: locks.setdefault(uid, threading.RLock()),
    "_now": lambda: clock2[0],
    "_check_video_concurrency": lambda u, noun="videos": (
        (_ for _ in ()).throw(HTTPException(429, "in flight"))
        if u.get("busy") else None),
    "is_paid": lambda u: True,
    "_hf_daily_used": lambda u: daily["template"],
    "_shorts_daily_used": lambda u: daily["short"],
    "TEMPLATE_DAILY_CAP_PAID": 20, "SHORTS_DAILY_CAP_PAID": 20,
    "_rate_limited": lambda *a: rates.append(a) or False,
    "_api_create_account_checks": lambda *a: rates.append(a),
    "create_image_core": image_core,
    "_public_character": lambda c: {"id": c["id"], "name": c["name"]},
    "_store_character_images": lambda images: [{"b64": x} for x in images],
    "classify_input_images": lambda b64_images: "clean",
    "save_user": lambda u: users.__setitem__(f"id:{u['id']}", u),
    "MAX_CHARACTERS": 5,
}
for name in ("_template_claim_locked", "_account_create_locked",
             "_retry_child", "_claim_retry", "_finish_retry",
             "create_checks", "_idempotent_create",
             "_character_create_seen", "_save_character_core"):
    exec(textwrap.dedent(func_src(name)), ns)  # noqa: S102

# Transient state checks run before any rate bucket is counted.
user = {"id": "u", "busy": True}
check(refused(lambda: ns["create_checks"](user, "video", {})).status_code == 429
      and not rates, "concurrency counted a rate bucket first")
user["busy"] = False; daily["template"] = 20
check(refused(lambda: ns["create_checks"](user, "template", {})).status_code == 429
      and not rates, "template daily cap was not prechecked")
daily["template"] = 0; daily["short"] = 20
check(refused(lambda: ns["create_checks"](user, "short", {})).status_code == 429,
      "short daily cap was not prechecked")
daily["short"] = 0
ns["create_checks"]({"id": "u", "busy": True}, "image",
                    {"image_model": "shelf"})
check(refused(lambda: ns["create_checks"](
    {"id": "u", "busy": True}, "image", {})).status_code == 429,
    "house image concurrency changed")

# Account lock reloads committed balance and serializes check+debit.
users["id:u"] = {"id": "u", "balance_cents": 50, "daily": 0}
outcomes = []
def spend(committed):
    time.sleep(0.02)
    if committed["balance_cents"] < 50 or committed["daily"] >= 1:
        return "refused"
    committed["balance_cents"] -= 50; committed["daily"] += 1
    users["id:u"] = committed
    return "made"
locked = ns["_account_create_locked"](spend)
threads = [threading.Thread(
    target=lambda: outcomes.append(locked({"id": "u", "balance_cents": 999})))
    for _ in range(2)]
[t.start() for t in threads]; [t.join() for t in threads]
check(sorted(outcomes) == ["made", "refused"]
      and users["id:u"]["balance_cents"] == 0,
      f"concurrent balance or daily cap raced {outcomes}")

# Template claims are one boundary.
jobs["t1"] = {"id": "t1", "status": "queued"}
claims = []
@ns["_template_claim_locked"]
def claim_template():
    job = jobs["t1"]
    if job["status"] != "queued":
        return None
    time.sleep(0.02); job["status"] = "running"; return "t1"
threads = [threading.Thread(target=lambda: claims.append(claim_template()))
           for _ in range(2)]
[t.start() for t in threads]; [t.join() for t in threads]
check(claims.count("t1") == 1 and claims.count(None) == 1,
      f"template claimed twice {claims}")

# Retry claim, live child replay, errored child may go again.
jobs["p1"] = {"id": "p1", "user_id": "u", "status": "error"}
child, token = ns["_claim_retry"](jobs["p1"])
check(child is None and token and ns["_claim_retry"](jobs["p1"]) == (None, None),
      "second retry was not stopped")
jobs["c1"] = {"id": "c1", "user_id": "u", "status": "running"}
ns["_finish_retry"]("p1", token, "c1")
check(ns["_claim_retry"](jobs["p1"])[0]["id"] == "c1",
      "lost retry response did not read the child")
jobs["c1"]["status"] = "error"
check(ns["_claim_retry"](jobs["p1"])[1], "errored child cannot retry")

# Portrait or sheet image key replays one job, mismatch refuses.
body = {"prompt": "sheet", "idempotency_key": "attempt-123"}


def image_attempt(sent):
    return ns["_idempotent_create"](
        {"id": "u"}, "image", sent,
        lambda: image_core({"id": "u"}, sent, "x"))


first = image_attempt(dict(body))
again = image_attempt({**body, "turnstile_token": "fresh"})
check(first["job_id"] == again.content["job_id"] == "img1"
      and again.content["idempotent_replay"]
      and len(image_creates) == 1,
      "image attempt created twice")
check(refused(lambda: image_attempt(
    {"prompt": "other", "idempotency_key": "attempt-123"}
    )).status_code == 409, "image key mismatch was accepted")

# Character save attempt returns the first character.
account = {"id": "u", "characters": []}
profile = {"name": "Mia", "description": "", "voice": ""}
one = ns["_save_character_core"](account, profile, ["a"], "job:img1")
two = ns["_save_character_core"](account, profile, ["a"], "job:img1")
check(one == two and len(account["characters"]) == 1,
      "character saved twice")

for frag in ("create_job_core = _account_create_locked(create_job_core)",
             "create_image_core = _account_create_locked(create_image_core)",
             "create_clip_core = _account_create_locked(create_clip_core)",
             "create_clone_core = _account_create_locked(create_clone_core)",
             "create_template_core = _account_create_locked(create_template_core)",
             "create_assembly_core = _account_create_locked(create_assembly_core)",
             "create_short_core = _account_create_locked(create_short_core)",
             "@_template_claim_locked", '"user_lock": _user_lock',
             "mfPending('portrait-' + key, pending)",
             "source_job_id: job.id", "finishLibSheet(libPending())",
             "idempotency_key: btn.dataset.attempt"):
    check(frag in SRC, f"missing wiring {frag}")

if failures:
    print("FAIL check_transient_idempotent_creates")
    for failure in failures:
        print(" -", failure)
    sys.exit(1)
print("PASS check_transient_idempotent_creates")
