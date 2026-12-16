"""Local checks for MCP and CLI clip assembly (2026-12-16).

The real assembly validation, quote, and create cores are
extracted from app.py and run against local stores. Pins:
own finished clips only, exact order and limits, 0 cents,
no generation count, signed approval, requote under lock,
idempotency, failure records, and job ids only. No Modal,
network, worker render, generation, or spend.

Run:  python3 scratch/check_assembly_mcp.py
"""
import ast
import copy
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

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)
    return cond


class HTTPException(Exception):
    def __init__(self, status_code, detail):
        self.status_code = status_code
        self.detail = detail


CLOCK = {"now": 2_000_000.0}
FILES = Path(tempfile.mkdtemp())
jobs = {}
limited = set()
spawned = []


def add(job_id, user_id="u1", status="done", kind="generation",
        file=True, **extra):
    jobs[job_id] = {
        "id": job_id, "user_id": user_id, "status": status,
        "kind": kind, "prompt": f"Clip {job_id}",
        "aspect_ratio": "16:9", "output_nsfw_score": 0.0,
        **extra}
    if file:
        (FILES / f"{job_id}.mp4").write_bytes(b"local test only")


for index in range(14):
    add(f"clip{index}")
add("other", user_id="u2")
add("running", status="running")
add("still", kind="image")
add("fileless", file=False)
add("hidden", input_flagged=True)

SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)
nodes = []
for node in TREE.body:
    if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id.startswith("ASSEMBLY_")
            for t in node.targets):
        nodes.append(node)
    if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id in (
                "_COMMON_CREATE_FIELDS", "_ASSEMBLY_CREATE_FIELDS")
            for t in node.targets):
        nodes.append(node)
for name in ("_unknown_create_fields", "_unknown_fields_detail",
             "_refuse_unknown_fields", "assembly_pick_refusal",
             "_assembly_source_hidden",
             "_assembly_plan", "quote_assembly_core",
             "create_assembly_core"):
    nodes.append(next(node for node in ast.walk(TREE)
                      if isinstance(node, ast.FunctionDef)
                      and node.name == name))


def enforce_prompt_gate(user, lane, ip, *texts):
    if user.get("suspended"):
        raise HTTPException(400, "that text cannot run")


studio = {
    "HTTPException": HTTPException, "jobs": jobs,
    "FILES_DIR": FILES, "mirror_status": lambda job: job,
    "ensure_processed": lambda job: FILES / f"{job['id']}.mp4",
    "enforce_prompt_gate": enforce_prompt_gate,
    "_rate_limited": lambda bucket, ident, limit: bucket in limited,
    "legal_hold_active": lambda job_id: False,
    "job_is_nsfw": lambda job: False,
    "prompt_is_nsfw": lambda text: False,
    "job_is_uncensored": lambda job: False,
    "OUTPUT_CLASSIFIER_SINCE": 0,
    "pysecrets": secrets, "_now": lambda: CLOCK["now"],
    "_index_job": lambda job: None,
    "process_assembly_job": SimpleNamespace(
        spawn=lambda job_id: spawned.append(job_id)),
}
exec(compile(ast.Module(body=nodes, type_ignores=[]),
             "app.py assembly cores", "exec"), studio)  # noqa: S102

server = mcp_server.MoonfactoryMCP({
    "catalog": lambda user: {"models": [], "image_models": []},
    "balance": lambda user: {},
    "quote_video": lambda user, body: {},
    "quote_image": lambda user, body: {},
    "quote_assembly": lambda user, body: studio[
        "quote_assembly_core"](user, body, "127.0.0.1"),
    "create_assembly": lambda user, body: copy.deepcopy(studio[
        "create_assembly_core"](user, body, "127.0.0.1")),
    "create_checks": lambda user, kind: None,
    "get_job": lambda user, job_id: jobs[job_id],
    "list_jobs": lambda user, section=None, offset=0, page=None: {"jobs": []},
    "house_video_terms": lambda user, body, quote: {},
    "is_owner": lambda user: False,
}, secret="local-test-secret", store={},
    base_url="https://moonfactory.app", now=lambda: CLOCK["now"])

USER = {"id": "u1", "plan": "free", "verified": True,
        "free_jobs_total": 5, "balance_cents": 0}


def call(name, args=None, account=None):
    _status, body = server.handle(account or USER, {
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": name, "arguments": args or {}}})
    return body


def ok(name, args=None, account=None):
    body = call(name, args, account)
    result = body.get("result") or {}
    check(not result.get("isError") and "error" not in body,
          f"{name} errored: {body}")
    return result.get("structuredContent") or {}


def refused(name, args, msg, account=None):
    before = len(jobs)
    body = call(name, args, account)
    result = body.get("result") or {}
    check(result.get("isError") is True or "error" in body,
          msg + " (not refused)")
    check(len(jobs) == before, msg + " (a job was created anyway)")
    return body


check({"quote_assembly", "create_assembly"} <= mcp_server.TOOL_NAMES,
      "assembly tools are not listed")
check('"quote_assembly": lambda user, body: quote_assembly_core(' in SRC
      and '"create_assembly": create_assembly,' in SRC
      and "create_assembly_core(\n                user, body, ip, _trusted_rate_checked=True)" in SRC,
      "the web app does not wire the one assembly core")

quoted = ok("quote_assembly", {"job_ids": ["clip2", "clip1", "clip2"]})
check(quoted["balance_cents"] == 0
      and quoted["quote"]["generation_count"] == 0
      and quoted["quote"]["job_ids"] == ["clip2", "clip1", "clip2"]
      and quoted["quote_token"],
      "quote changed order, accounting, or token shape")
check(not spawned, "quote queued a worker")

approval = {"job_ids": ["clip2", "clip1", "clip2"],
            "quote_token": quoted["quote_token"],
            "confirm_spend": True, "max_cents": 0,
            "idempotency_key": "assembly-one"}
refused("create_assembly", {**approval, "confirm_spend": False},
        "unapproved assembly")
created = ok("create_assembly", approval)
job = created["job"]
check(job["kind"] == "assembly" and job["charged_cents"] == 0
      and job["free_tier"] is False
      and job["assembly_sources"] == ["clip2", "clip1", "clip2"]
      and spawned == [job["id"]],
      "create did not queue the exact website assembly job")
check(USER["free_jobs_total"] == 5 and USER["balance_cents"] == 0,
      "assembly touched balance or free generations")
replay = ok("create_assembly", approval)
check(replay.get("idempotent_replay") is True and len(spawned) == 1,
      "idempotent replay queued twice")
refused("create_assembly",
        {**approval, "job_ids": ["clip1", "clip2"]},
        "idempotency key reused for another order")

for ids, msg in (
        (["clip1"], "one clip"),
        ([f"clip{i}" for i in range(13)], "thirteen clips"),
        (["clip1", "other"], "another account clip"),
        (["clip1", "missing"], "missing clip"),
        (["clip1", "running"], "unfinished clip"),
        (["clip1", "still"], "still image"),
        (["clip1", "fileless"], "fileless clip"),
        (["clip1", "https://example.com/x.mp4"], "URL job id")):
    refused("quote_assembly", {"job_ids": ids}, msg)
refused("quote_assembly",
        {"job_ids": ["clip1", "clip2"], "url": "https://x.test"},
        "extra URL field")
refused("quote_assembly", {"job_ids": ["clip1", "clip2"]},
        "unverified account",
        account={**USER, "verified": False})
refused("quote_assembly", {"job_ids": ["clip1", "clip2"]},
        "past due account", account={**USER, "past_due": True})

hidden = ok("quote_assembly", {"job_ids": ["clip1", "hidden"]})
check(hidden["quote"]["assembly_from_hidden"] is True
      and hidden["quote"]["input_flagged"] is True,
      "hidden source facts do not ride the quote")

moved = ok("quote_assembly", {"job_ids": ["clip3", "clip4"]})
jobs["clip3"]["aspect_ratio"] = "9:16"
refused("create_assembly", {
    "job_ids": ["clip3", "clip4"],
    "quote_token": moved["quote_token"], "confirm_spend": True,
    "max_cents": 0, "idempotency_key": "assembly-moved"},
    "moved quote")
jobs["clip3"]["aspect_ratio"] = "16:9"

failed_quote = ok("quote_assembly", {"job_ids": ["clip5", "clip6"]})
limited.add("assemble")
failed = {"job_ids": ["clip5", "clip6"],
          "quote_token": failed_quote["quote_token"],
          "confirm_spend": True, "max_cents": 0,
          "idempotency_key": "assembly-failed"}
refused("create_assembly", failed, "rate limited create")
limited.clear()
refused("create_assembly", failed, "silent retry of failed attempt")


class FakeClient:
    def __init__(self):
        self.calls = []

    def call(self, tool, arguments=None):
        self.calls.append((tool, arguments))
        if tool == "quote_assembly":
            return {"spendable": True, "balance_cents": 0,
                    "quote": {"generation_count": 0},
                    "quote_token": "token"}
        return {"job": {"id": "movie1"}}


parser = cli.build_parser()
fake = FakeClient()
args = parser.parse_args(
    ["assembly", "create", "clip2", "clip1",
     "--yes", "--max-cents", "0",
     "--idempotency-key", "cli-assembly"])
check(cli.run(args, fake)["job"]["id"] == "movie1"
      and [name for name, _ in fake.calls]
      == ["quote_assembly", "create_assembly"]
      and fake.calls[1][1]["job_ids"] == ["clip2", "clip1"]
      and fake.calls[1][1]["max_cents"] == 0,
      "CLI does not quote then create in order")
try:
    cli.run(parser.parse_args(
        ["assembly", "create", "clip1", "clip2", "--yes"]),
        FakeClient())
    check(False, "CLI script approval needs no ceiling")
except cli.CliError:
    pass

if failures:
    print("FAIL")
    for failure in failures:
        print("-", failure)
    raise SystemExit(1)
print("PASS check_assembly_mcp")
