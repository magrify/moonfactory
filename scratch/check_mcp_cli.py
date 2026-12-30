"""Local checks for the remote MCP server, agent workflows, and
CLI (2026-12-15).

The design rule this suite pins: no parallel system and no
accidental spend. The MCP module runs against mock cores here
(protocol shapes, quote tokens, approval refusals, idempotency,
account isolation, workflows), the CLI runs against a mock HTTP
opener, and the web app wiring is pinned by source: the same
require_api_user auth, the same catalog, balance, quote, create,
and job cores, plus the modules in both Modal images. No Modal calls, no network, no jobs, no
spend.

Run:  python3 scratch/check_mcp_cli.py
"""
import ast
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))

import mcp_server  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "moonfactory_cli", ROOT / "cli" / "moonfactory.py")
cli = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cli)

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)
    return cond


class CoreRefusal(Exception):
    def __init__(self, status_code, detail):
        self.status_code = status_code
        self.detail = detail


# -- mock cores -----------------------------------------------------------

state = {"creates": [], "price": 42, "fail_create": False,
         "paused": False, "balance_ok": True}
CLOCK = {"now": 1_000_000.0}


def quote_video(user, body):
    if body.get("model") == "wan2.2":
        return {"model": "wan2.2",
                "job_price_cents": {"draft": 30, "production": 90},
                "included_budget_cents_remaining": 0}
    if state["paused"]:
        return {"model": body.get("model"), "lane_paused": True,
                "ceiling_ok": False, "balance_debit_cents": 0,
                "payment": {"method": "unavailable"}}
    return {"model": body.get("model"), "lane_paused": False,
            "ceiling_ok": True,
            "balance_debit_cents": state["price"],
            "payment": {"method": "balance",
                        "charge_cents": state["price"]}}


def quote_image(user, body):
    return {"price_cents": 7, "paid_only": True, "ceiling_ok": True,
            "balance_ok": state["balance_ok"]}


def create(kind):
    def run(user, body):
        if state["fail_create"]:
            raise CoreRefusal(503, "the model is unavailable right now")
        state["creates"].append((kind, user["id"], dict(body)))
        return {"id": f"job{len(state['creates'])}", "status": "queued",
                "kind": kind}
    return run


def get_job(user, job_id):
    if job_id != f"own-{user['id']}":
        raise CoreRefusal(404, "job not found")
    return {"id": job_id, "status": "done"}


service = {
    "catalog": lambda user: {
        "default_model": "wan2.2",
        "models": [{"id": "seedance", "label": "Seedance 2.5",
                    "available": True},
                   {"id": "paused_one", "label": "Paused",
                    "available": False}],
        "image_models": [{"id": "nano_banana_2",
                          "label": "Nano Banana 2"}],
        "house_lanes": {}, "effects": {}},
    "balance": lambda user: {"balance_cents": 500, "plan": "free"},
    "quote_video": quote_video,
    "quote_image": quote_image,
    "create_video": create("video"),
    "create_image": create("image"),
    "get_job": get_job,
    "list_jobs": lambda user, section=None, offset=0, page=None: {"jobs": [{"id": f"own-{user['id']}"}]},
    "house_video_terms": lambda user, body, quote: {
        "balance_cents": quote["job_price_cents"][
            body.get("lane") or "draft"] * int(body.get("segments") or 1),
        "spendable": True, "detail": ""},
    "is_owner": lambda user: bool(user.get("is_owner")),
}
store = {}
server = mcp_server.MoonfactoryMCP(
    service, secret="test-secret", store=store,
    base_url="https://moonfactory.app", now=lambda: CLOCK["now"])
U1 = {"id": "u1", "plan": "free"}
U2 = {"id": "u2", "plan": "free"}


def rpc(user, method, params=None, msg_id=1):
    return server.handle(user, {"jsonrpc": "2.0", "id": msg_id,
                                "method": method,
                                "params": params or {}})


def call(user, name, args=None):
    status, body = rpc(user, "tools/call",
                       {"name": name, "arguments": args or {}})
    return status, body


def ok(user, name, args=None):
    _status, body = call(user, name, args)
    result = body.get("result") or {}
    check(not result.get("isError"),
          f"{name} errored: {result.get('structuredContent')}")
    return result.get("structuredContent") or {}


def refused(user, name, args, msg):
    before = len(state["creates"])
    _status, body = call(user, name, args)
    result = body.get("result") or {}
    check(result.get("isError") is True, msg + " (not refused)")
    check(len(state["creates"]) == before,
          msg + " (a job was created anyway)")
    return (result.get("structuredContent") or {}).get("error", "")


# -- protocol -------------------------------------------------------------

status, body = rpc(U1, "initialize",
                   {"protocolVersion": "2025-06-18",
                    "capabilities": {},
                    "clientInfo": {"name": "t", "version": "1"}})
check(status == 200
      and body["result"]["protocolVersion"] == "2025-06-18"
      and body["result"]["capabilities"] == {"tools": {"listChanged": False}}
      and body["result"]["serverInfo"]["name"] == "moonfactory"
      and "confirm_spend" in body["result"]["instructions"],
      "initialize does not negotiate and instruct")
_status, body = rpc(U1, "initialize", {"protocolVersion": "1999-01-01"})
check(body["result"]["protocolVersion"] == "2025-11-25",
      "an unknown revision is not countered with the latest handshake")
check(rpc(U1, "ping")[1]["result"] == {}, "ping is not an empty result")
status, body = server.handle(U1, {"jsonrpc": "2.0",
                                  "method": "notifications/initialized"})
check(status == 202 and body is None, "a notification is not 202 empty")
_status, body = rpc(U1, "tools/list")
tools = body["result"]["tools"]
check({t["name"] for t in tools} == {
    "list_models", "get_model", "get_balance", "list_characters",
    "quote_character", "create_character", "update_character",
    "add_character_element",
    "quote_video",
    "quote_image", "create_video", "create_image",
    "quote_template", "render_template", "quote_assembly",
    "create_assembly", "get_short_options", "quote_short",
    "create_short", "get_clip_options", "quote_clip",
    "create_clip", "quote_clone", "create_clone", "get_job",
    "list_jobs", "list_workflows", "plan_workflow",
    "execute_workflow", "plan_scenes", "breakdown_reference",
    "explainer_spec", "reverse_prompt",
    "find_content", "judge_content", "list_corpus", "factory_script",
    "factory_plan", "make_post_drafts", "list_post_queue"},
    "the tool list moved")
for tool in tools:
    check(tool["inputSchema"]["type"] == "object"
          and "annotations" in tool and tool["description"],
          f"{tool['name']} lacks schema, annotations, or words")
creators = [t for t in tools
            if t["name"].startswith(("create", "execute"))]
check(all(t["annotations"]["destructiveHint"]
          and not t["annotations"]["readOnlyHint"]
          and ("SPENDS MONEY" in t["description"]
               or (t["name"] == "create_assembly"
                   and "0 " in t["description"]
                   and "no generation" in t["description"])
               or (t["name"] == "create_character"
                   and "0 " in t["description"]
                   and "no generation" in t["description"])
               or (t["name"] == "create_short"
                   and "0 " in t["description"]
                   and "ONE GENERATION" in t["description"]))
          and {"quote_token", "confirm_spend", "max_cents",
               "idempotency_key"}
          <= set(t["inputSchema"]["required"]) for t in creators),
      "a creating tool is not marked and approval gated")
check(rpc(U1, "nope")[1]["error"]["code"] == -32601,
      "an unknown method is not -32601")
check(call(U1, "nope")[1]["error"]["code"] == -32602,
      "an unknown tool is not -32602")
check(server.handle(U1, [1, 2])[0] == 400, "a batch is not refused")
check(server.handle(U1, {"jsonrpc": "1.0", "id": 1,
                         "method": "ping"})[1]["error"]["code"] == -32600,
      "a wrong jsonrpc version is not -32600")
check(mcp_server.parse_message(b"{nope")[1]["error"]["code"] == -32700,
      "bad JSON is not a parse error")
check(mcp_server.parse_message(
    b"x" * (mcp_server.MAX_BODY_BYTES + 1))[1]["error"]["code"] == -32600,
    "an oversized body is not refused")

# -- reads and isolation ----------------------------------------------------

models = ok(U1, "list_models", {"kind": "video", "available_only": True})
check([m["id"] for m in models["video_models"]] == ["seedance"]
      and models["video_total"] == 1, "catalog filtering is wrong")
check(ok(U1, "get_model", {"model_id": "nano_banana_2"})["kind"] == "image",
      "get_model lost the image lane")
check(ok(U1, "get_balance")["balance_cents"] == 500, "balance is wrong")
job = ok(U1, "get_job", {"job_id": "own-u1"})
check(job["file_url"] == "https://moonfactory.app/api/v1/jobs/own-u1/file",
      "the job lacks its authenticated file address")
refused(U2, "get_job", {"job_id": "own-u1"},
        "another account read a job")

# -- quote, approval, idempotency ------------------------------------------

REQ = {"model": "seedance", "prompt": "a boat", "duration_seconds": 5,
       "resolution": "720p"}
quoted = ok(U1, "quote_video", {"request": REQ})
check(quoted["balance_cents"] == 42 and quoted["spendable"]
      and quoted["quote_token"] and not state["creates"],
      "a quote charged, created, or lost its token")
approval = {"request": REQ, "quote_token": quoted["quote_token"],
            "confirm_spend": True, "max_cents": 42,
            "idempotency_key": "attempt-0001"}
refused(U1, "create_video", {**approval, "confirm_spend": False},
        "create without confirm_spend")
refused(U1, "create_video", {k: v for k, v in approval.items()
                             if k != "max_cents"},
        "create without a ceiling")
refused(U1, "create_video", {**approval, "max_cents": 41},
        "create above the approved ceiling")
refused(U1, "create_video", {**approval, "quote_token": "x.y"},
        "create with a forged token")
refused(U1, "create_video",
        {**approval, "request": {**REQ, "prompt": "another boat"}},
        "create with a changed request")
refused(U2, "create_video", approval,
        "another account spent a quote token")
refused(U1, "create_image", approval, "a video token created an image")
refused(U1, "create_video", {**approval, "idempotency_key": "short"},
        "create with a short idempotency key")

made = ok(U1, "create_video", approval)
check(made["job"]["id"] == "job1" and len(state["creates"]) == 1
      and state["creates"][0][2] == REQ,
      "the approved create did not run the exact request once")
CLOCK["now"] += 3600  # the token is long expired; the replay is free
replay = ok(U1, "create_video", approval)
check(replay.get("idempotent_replay") is True
      and replay["job"]["id"] == "job1" and len(state["creates"]) == 1,
      "an idempotent retry charged or created twice")
refused(U1, "create_video",
        {**approval, "request": {**REQ, "prompt": "different"}},
        "one idempotency key covered two requests")
CLOCK["now"] -= 3600

expired = ok(U1, "quote_video", {"request": REQ})
CLOCK["now"] += mcp_server.QUOTE_TOKEN_TTL_SECONDS + 1
refused(U1, "create_video",
        {**approval, "quote_token": expired["quote_token"],
         "idempotency_key": "attempt-0002"},
        "an expired quote created a job")
CLOCK["now"] -= mcp_server.QUOTE_TOKEN_TTL_SECONDS + 1

moved = ok(U1, "quote_video", {"request": REQ})
state["price"] = 43
refused(U1, "create_video",
        {**approval, "quote_token": moved["quote_token"],
         "max_cents": 100, "idempotency_key": "attempt-0003"},
        "a moved price charged past the approval")
state["price"] = 42

state["paused"] = True
paused = ok(U1, "quote_video", {"request": REQ})
check(not paused["spendable"] and "quote_token" not in paused,
      "a paused lane got a spend token")
state["paused"] = False
state["balance_ok"] = False
broke = ok(U1, "quote_image", {"request": {"prompt": "x",
                                           "image_model": "nano_banana_2",
                                           "image_size": "1K"}})
check(not broke["spendable"] and "quote_token" not in broke,
      "an uncovered balance got a token (auto reload risk)")
state["balance_ok"] = True

house = ok(U1, "quote_video", {"request": {
    "model": "wan2.2", "prompt": "x", "lane": "production",
    "segments": 2}})
check(house["balance_cents"] == 180,
      "the house price table did not resolve to exact cents")

failing = ok(U1, "quote_video", {"request": REQ})
state["fail_create"] = True
refused(U1, "create_video",
        {**approval, "quote_token": failing["quote_token"],
         "idempotency_key": "attempt-0004"},
        "a core refusal was swallowed")
state["fail_create"] = False
error = refused(U1, "create_video",
                {**approval, "quote_token": failing["quote_token"],
                 "idempotency_key": "attempt-0004"},
                "a failed attempt silently retried")
check("fresh idempotency key" in error,
      "the failed attempt does not name the safe next step")

# -- workflows ----------------------------------------------------------------

flows = ok(U1, "list_workflows")["workflows"]
check({f["id"] for f in flows} == {"ad", "ugc", "product_shot", "social"},
      "the workflow list moved")
for name, kind in (("ad", "video"), ("ugc", "video"),
                   ("product_shot", "image"), ("social", "video")):
    plan = ok(U1, "plan_workflow",
              {"workflow": name, "subject": "a steel bottle"})
    check(plan["kind"] == kind and plan["spendable"]
          and "a steel bottle" in plan["request"]["prompt"]
          and plan["steps"] and plan["charges_nothing"],
          f"the {name} plan is not a real quoted job")
social_image = ok(U1, "plan_workflow", {
    "workflow": "social", "subject": "a bottle", "format": "image"})
check(social_image["kind"] == "image", "social lost its image format")
plan = ok(U1, "plan_workflow",
          {"workflow": "ad", "subject": "a steel bottle"})
before = len(state["creates"])
refused(U1, "execute_workflow",
        {"workflow": "ad", "subject": "a different bottle",
         "quote_token": plan["quote_token"], "confirm_spend": True,
         "max_cents": 42, "idempotency_key": "workflow-001"},
        "a changed plan executed")
made = ok(U1, "execute_workflow", {
    "workflow": "ad", "subject": "a steel bottle",
    "quote_token": plan["quote_token"], "confirm_spend": True,
    "max_cents": 42, "idempotency_key": "workflow-001"})
check(len(state["creates"]) == before + 1
      and state["creates"][-1][2] == plan["request"],
      "the workflow did not execute its exact quoted request")

# -- CLI against mock HTTP -----------------------------------------------------

class FakeResponse:
    def __init__(self, status, raw):
        self.status, self._raw = status, raw

    def read(self, size=-1):
        if size is None or size < 0:
            raw, self._raw = self._raw, b""
            return raw
        raw, self._raw = self._raw[:size], self._raw[size:]
        return raw

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


seen = []
calls = []


def opener(request, timeout=None):
    seen.append(request)
    check(request.headers.get("Authorization") == "Bearer mf_live_test",
          "the CLI dropped the Bearer key")
    if request.full_url.endswith("/file"):
        return FakeResponse(200, b"file-bytes")
    if request.full_url.endswith("/api/v1/templates/upload"):
        sent = request.data.read()
        check(b'name="file"' in sent
              and b"clip-bytes" in sent
              and "multipart/form-data" in (
                  request.headers.get("Content-type") or ""),
              "the CLI upload was not multipart")
        return FakeResponse(200, b'{"upload_id":"clip1","kind":"video"}')
    message = json.loads(request.data)
    name = message["params"]["name"]
    args = message["params"]["arguments"]
    calls.append((name, args))
    if name == "quote_template":
        result = {"spendable": True, "balance_cents": 0,
                   "quote_token": "tok",
                   "quote": {"generation_count": 1,
                             "duration_seconds": 6.5},
                   "request": args}
    elif name.startswith("quote_") or name == "plan_workflow":
        result = {"spendable": True, "balance_cents": 42,
                   "quote_token": "tok", "request": args.get("request")}
    elif name.startswith("create_") or name in (
            "execute_workflow", "render_template"):
        check(args.get("confirm_spend") is True
              and args.get("quote_token") == "tok"
              and args.get("idempotency_key"),
              "the CLI created without the approval shape")
        result = {"job": {"id": "job9"}}
    elif name == "get_job":
        result = {"id": args["job_id"], "status": "done"}
    else:
        result = {"ok": name}
    return FakeResponse(200, json.dumps({
        "jsonrpc": "2.0", "id": message["id"],
        "result": {"structuredContent": result, "isError": False,
                   "content": []}}).encode())


client = cli.Client("https://moonfactory.app", "mf_live_test",
                    opener=opener)
parser = cli.build_parser()
check(cli.run(parser.parse_args(["balance"]), client) == {"ok": "get_balance"},
      "CLI balance is wrong")
args = parser.parse_args(["create", "video", "--request", '{"prompt":"x"}'])
try:
    cli.run(args, client, interactive=False)
    check(False, "a script created without --yes and --max-cents")
except cli.CliError:
    pass
args = parser.parse_args(["create", "video", "--request", '{"prompt":"x"}',
                          "--yes"])
try:
    cli.run(args, client, interactive=False)
    check(False, "--yes alone approved spend")
except cli.CliError:
    pass
args = parser.parse_args(["create", "video", "--request", '{"prompt":"x"}',
                          "--yes", "--max-cents", "41"])
try:
    cli.run(args, client, interactive=False)
    check(False, "the CLI spent above its ceiling")
except cli.CliError:
    pass
args = parser.parse_args(["create", "video", "--request", '{"prompt":"x"}',
                          "--yes", "--max-cents", "42"])
check(cli.run(args, client, interactive=False)["job"]["id"] == "job9",
      "an approved CLI create failed")
args = parser.parse_args(["create", "video", "--request", '{"prompt":"x"}'])
try:
    cli.run(args, client, ask=lambda prompt: "n", interactive=True)
    check(False, "a declined terminal prompt created a job")
except cli.CliError:
    pass
args = parser.parse_args(["workflows", "run", "ad",
                          "--subject", "a bottle",
                          "--yes", "--max-cents", "42"])
check(cli.run(args, client, interactive=False)["job"]["id"] == "job9",
      "a CLI workflow run failed")
# Text templates quote and render through the same MCP approval.
# This fake client makes no network call and queues no real job.
fields = ('{"headline":"Why it works","points":["Fast","Simple"],'
          '"aspect_ratio":"16:9","sfx":"subtle"}')
before = len(calls)
args = parser.parse_args(["template", "quote", "--template",
                          "explainer", "--fields", fields])
quoted = cli.run(args, client, interactive=False)
check(quoted["balance_cents"] == 0
      and quoted["quote"]["generation_count"] == 1
      and [name for name, _ in calls[before:]] == ["quote_template"]
      and calls[-1][1]["fields"]["sfx"] == "subtle",
      "a CLI template quote created work or lost its fields")
args = parser.parse_args(["template", "render", "--template",
                          "explainer", "--fields", fields])
try:
    cli.run(args, client, interactive=False)
    check(False, "a script rendered a template without approval")
except cli.CliError:
    pass
check(calls[-1][0] == "quote_template",
      "an unapproved CLI template reached render")
args = parser.parse_args(["template", "render", "--template",
                          "explainer", "--fields", fields,
                          "--yes", "--max-cents", "0",
                          "--idempotency-key", "template-cli-1"])
check(cli.run(args, client, interactive=False)["job"]["id"] == "job9"
      and calls[-1][0] == "render_template"
      and calls[-1][1]["max_cents"] == 0
      and calls[-1][1]["idempotency_key"] == "template-cli-1",
      "an approved CLI template render lost its approval")
args = parser.parse_args(["template", "quote", "--template", "explainer"])
try:
    cli.run(args, client, interactive=False)
    check(False, "a CLI template quoted with no fields")
except cli.CliError:
    pass
import tempfile  # noqa: E402
with tempfile.TemporaryDirectory() as tmp:
    Path(tmp, "source.mp4").write_bytes(b"clip-bytes")
    args = parser.parse_args([
        "template", "render", "--template", "captions",
        "--file", f"{tmp}/source.mp4",
        "--fields", '{"caption":"Watch this"}',
        "--yes", "--max-cents", "0",
        "--idempotency-key", "upload-cli-1"])
    check(cli.run(args, client, interactive=False)["job"]["id"] == "job9"
          and calls[-1][0] == "render_template"
          and calls[-1][1]["upload_id"] == "clip1",
          "the CLI upload did not reach the approved render")
    args = parser.parse_args(["job", "job9", "--download",
                              f"{tmp}/clip.mp4"])
    out = cli.run(args, client)
    check(out["bytes"] == 10
          and Path(tmp, "clip.mp4").read_bytes() == b"file-bytes",
          "the CLI download is wrong")

# -- web app wiring, pinned by source ------------------------------------------

SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)


def func_src(name):
    for node in ast.walk(TREE):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and node.name == name:
            return ast.get_source_segment(SRC, node) or ""
    return ""


check(SRC.count('"/platform/mcp_server.py"') == 2,
      "mcp_server.py is not shipped in both Modal images")
check("import mcp_server" in SRC, "the app does not import the MCP module")
check(SRC.count('"/platform/mcp_oauth.py"') == 2,
      "mcp_oauth.py is not shipped in both Modal images")
endpoint = func_src("mcp_endpoint")
check("require_mcp_user(request, authorization)" in endpoint
      and "WWW-Authenticate" in endpoint
      and "mcp-protocol-version" in endpoint
      and "origin" in endpoint and "run_in_threadpool" in endpoint,
      "the endpoint lost shared auth, challenge, or transport checks")
wiring = func_src("_mcp_server")
for core in ("_api_catalog", "_shared_balance_view", "quote_job_core",
             "quote_image_core", "create_job_core", "create_image_core",
             "get_job_core", "list_jobs_core",
             "_api_create_account_checks", "_session_secret"):
    check(core in wiring, f"the MCP wiring does not call {core}")
check("store=meta" in wiring, "idempotency is not in the shared store")
check('@web.post("/mcp")' in SRC and '@web.get("/mcp")' in SRC,
      "the /mcp routes moved")
check('"mcpidem:"' in func_src("sweep_expired_meta")
      and '"createidem:"' in func_src("sweep_expired_meta"),
      "idempotency records never expire")
terms = func_src("_mcp_house_video_terms")
for helper in ("pricing.MEASURED_COST_CENTS", "ceiling_allows",
               "included_budget_remaining", "voice_clone_price_cents",
               "HOUSE_MODEL_PRICING_LANE", "lane_paused"):
    check(helper in terms, f"house terms do not read {helper}")
check("attempt_auto_reload" not in terms and "attempt_auto_reload" not in wiring,
      "the agent surface can trigger an auto reload")
docs = (ROOT / "docs" / "agents-mcp-cli.md").read_text()
for fact in ("### ChatGPT", "OAuth 2.1 sign in",
             "bearer_token_env_var", "${env:MOONFACTORY_API_KEY}",
             "claude mcp add", "MOONFACTORY_API_KEY",
             "template render", "0 balance cents and one generation"):
    check(fact in docs, f"the agent docs lost: {fact}")
check("ChatGPT can use OAuth sign in" in SRC,
      "the api docs hide ChatGPT sign in")
pricing_src = (ROOT / "platform" / "pricing.py").read_text()
check('"nano_banana_2"' in pricing_src and '"seedance"' in SRC,
      "a workflow default lane is not real")

if failures:
    print(f"FAIL ({len(failures)})")
    for f in failures:
        print(" -", f)
    sys.exit(1)
print("PASS check_mcp_cli")
