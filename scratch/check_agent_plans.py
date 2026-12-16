"""Local checks for the deterministic agent planning tools
(2026-12-16): plan_scenes, breakdown_reference, explainer_spec,
reverse_prompt, and their CLI commands.

Pins: planning runs no model, reads no media, fetches no address,
stores nothing, and charges nothing. Money only enters as exact
shared core quotes, one signed token per job, a total only when
every job is spendable, and no batch execute. Explainer specs are
cleaned by the studio templates' own code, extracted from app.py
here so the test cannot drift from the real field rules. No
Modal calls, no network, no jobs beyond mocks, no spend.

Run:  python3 scratch/check_agent_plans.py
"""
import ast
import importlib.util
import json
import re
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


# -- the real studio template rules, extracted from app.py -----------------

SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)
wanted_assigns = {"HF_TEMPLATES", "_HF_FIELD_LIMITS",
                  "HF_EXPLAINER_TEMPLATES", "HF_SFX_TEMPLATES",
                  "_COMMON_CREATE_FIELDS", "_TEMPLATE_CREATE_FIELDS"}
wanted_funcs = {"hf_clean_fields", "_hf_clean_lines",
                "_hf_clean_points", "_hf_clean_words",
                "_hf_chart_value", "hf_parse_chart_data",
                "_unknown_create_fields", "_unknown_fields_detail"}
nodes = []
for node in TREE.body:
    if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id in wanted_assigns
            for t in node.targets):
        nodes.append(node)
    if isinstance(node, ast.FunctionDef) and node.name in wanted_funcs:
        nodes.append(node)
studio = {"re": re}
exec(compile(ast.Module(body=nodes, type_ignores=[]),
             "app.py templates", "exec"), studio)  # noqa: S102
check(set(studio["HF_TEMPLATES"]) >= set(mcp_server.EXPLAINER_TEMPLATES),
      "an explainer template is not a real studio template")
check(not {"captions", "presenter", "showcase3d"}
      & set(mcp_server.EXPLAINER_TEMPLATES),
      "an upload template leaked into text only specs")


class CoreRefusal(Exception):
    def __init__(self, status_code, detail):
        self.status_code = status_code
        self.detail = detail


state = {"creates": [], "balance": 100}
CLOCK = {"now": 2_000_000.0}


def quote_video(user, body):
    if body.get("model") == "nope":
        raise CoreRefusal(422, "unknown model")
    if "PAUSED" in str(body.get("prompt")):
        return {"model": body.get("model"), "lane_paused": True,
                "ceiling_ok": False, "balance_debit_cents": 0,
                "payment": {"method": "unavailable"}}
    return {"model": body.get("model"), "lane_paused": False,
            "ceiling_ok": True, "balance_debit_cents": 42,
            "payment": {"method": "balance", "charge_cents": 42}}


def quote_image(user, body):
    return {"price_cents": 7, "paid_only": True, "ceiling_ok": True, "balance_ok": True}


def create(kind):
    def run(user, body):
        state["creates"].append((kind, user["id"], dict(body)))
        return {"id": f"job{len(state['creates'])}",
                "status": "queued", "kind": kind}
    return run


def get_job(user, job_id):
    if job_id != f"own-{user['id']}":
        raise CoreRefusal(404, "job not found")
    return {"id": job_id, "status": "done", "kind": "generation",
            "model": "Seedance 2.5", "duration_seconds": 12,
            "aspect_ratio": "16:9", "resolution": "720p",
            "user_prompt": "a boat", "prompt": "a boat",
            "charged_cents": 42}


store = {}
server = mcp_server.MoonfactoryMCP({
    "catalog": lambda user: {"models": [], "image_models": []},
    "balance": lambda user: {"balance_cents": state["balance"]},
    "quote_video": quote_video, "quote_image": quote_image,
    "create_video": create("video"), "create_image": create("image"),
    "get_job": get_job, "list_jobs": lambda user, section=None, offset=0, page=None: {"jobs": []},
    "house_video_terms": lambda user, body, quote: {},
    "is_owner": lambda user: False,
    "template_catalog": lambda: studio["HF_TEMPLATES"],
    "template_clean": studio["hf_clean_fields"],
}, secret="test-secret", store=store,
    base_url="https://moonfactory.app", now=lambda: CLOCK["now"])
U1, U2 = {"id": "u1"}, {"id": "u2"}


def call(user, name, args=None):
    _status, body = server.handle(user, {
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": name, "arguments": args or {}}})
    return body


def ok(user, name, args=None):
    body = call(user, name, args)
    result = body.get("result") or {}
    check(not result.get("isError") and "error" not in body,
          f"{name} errored: {body}")
    return result.get("structuredContent") or {}


def refused(user, name, args, msg):
    before = len(state["creates"])
    body = call(user, name, args)
    result = body.get("result") or {}
    check(result.get("isError") is True or "error" in body,
          msg + " (not refused)")
    check(len(state["creates"]) == before,
          msg + " (a job was created anyway)")
    return body


# -- plan_scenes --------------------------------------------------------------

plan = ok(U1, "plan_scenes", {
    "brief": "A bottle fills at a spring. A hiker clips it on. "
             "She drinks at the summit.",
    "call_to_action": "Carry less. Drink more."})
check(plan["plan_state"] == "awaiting_approval"
      and plan["charges_nothing"] and not state["creates"]
      and not store, "planning charged, created, or stored")
check([s["role"] for s in plan["scenes"]]
      == ["hook", "develop", "close"]
      and "sentence split" in plan["method"]
      and plan["scenes"][0]["source_text"]
      == "A bottle fills at a spring.",
      "the sentence split reworded or reordered the brief")
check(plan["cost"]["total_balance_cents"] == 126
      and plan["cost"]["balance_cents_now"] == 100
      and plan["cost"]["balance_covers_total"] is False
      and "does not cover" in plan["cost"]["detail"],
      "the total hid that the balance cannot cover the set")
check(all(s["job"]["quote_token"] and s["job"]["balance_cents"] == 42
          for s in plan["scenes"]), "a scene lacks its own exact quote")
check([c["id"] for c in plan["checkpoints"]] == [
    "plan_review", "quotes", "spend_approval", "execution",
    "output_review", "assembly"]
    and plan["checkpoints"][2]["state"] == "required_before_each_job"
    and plan["checkpoints"][5]["state"] == "not_included",
    "checkpoints approve spend or promise an edit")
check(plan["decision_log"] and all(
    set(e) == {"at", "decision", "reason"}
    for e in plan["decision_log"]), "the decision log is shapeless")
check(plan["scenes"][-1]["call_to_action"] == "Carry less. Drink more."
      and "Carry less" not in plan["scenes"][-1]["prompt"],
      "the model was asked to draw the closing words")
check(len(plan["shot_list"]) == 3 and plan["create_tool"] == "create_video",
      "the shot list or create path is wrong")

# One scene executes through the existing approval path, once.
scene = plan["scenes"][0]
approval = {"request": scene["request"],
            "quote_token": scene["job"]["quote_token"],
            "confirm_spend": True, "max_cents": 42,
            "idempotency_key": "scene-0001"}
refused(U1, "create_video", {**approval, "confirm_spend": False},
        "a planned scene created without approval")
refused(U1, "create_video", {**approval, "max_cents": 41},
        "a planned scene spent above its ceiling")
made = ok(U1, "create_video", approval)
check(made["job"]["id"] == "job1"
      and state["creates"][0][2] == scene["request"],
      "the approved scene did not run its exact quoted request")
check(ok(U1, "create_video", approval).get("idempotent_replay")
      and len(state["creates"]) == 1,
      "a scene retry charged twice")
store.clear()

beats = ok(U1, "plan_scenes", {
    "brief": "ignored shape", "quote_scenes": False,
    "beats": ["Rain on a tent.", "Sunrise over the lake."]})
check([s["source_text"] for s in beats["scenes"]]
      == ["Rain on a tent.", "Sunrise over the lake."]
      and beats["cost"]["total_balance_cents"] is None
      and "job" not in beats["scenes"][0],
      "beats lost, or an unquoted plan claimed a price")
thin = ok(U1, "plan_scenes", {"brief": "One quiet lake.",
                              "scene_count": 4, "quote_scenes": False})
check("structural template" in thin["method"]
      and any("no new facts" in e["decision"]
              for e in thin["decision_log"]),
      "a thin brief pretended to be understood")
blocked = ok(U1, "plan_scenes", {
    "brief": "x", "beats": ["A fine beat.", "A PAUSED beat."]})
check(blocked["cost"]["total_balance_cents"] is None
      and blocked["cost"]["blocked_indexes"] == [2]
      and "quote_token" not in blocked["scenes"][1]["job"]
      and blocked["scenes"][1]["job"]["price_usable"] is False,
      "a paused scene got a token or a usable total")
unquotable = ok(U1, "plan_scenes", {
    "brief": "A lake.", "request": {"model": "nope"}})
check(unquotable["scenes"][0]["job"]["unquotable"]
      and unquotable["scenes"][0]["job"]["balance_cents"] is None
      and unquotable["cost"]["total_balance_cents"] is None,
      "an unquotable scene invented a price")
refused(U1, "plan_scenes", {"brief": "x", "scene_count": 9},
        "nine scenes")
refused(U1, "plan_scenes",
        {"brief": "x", "request": {"prompt": "same for all"}},
        "a prompt override")
refused(U1, "plan_scenes",
        {"brief": "x", "request": {"reference_video_urls": ["https://e"]}},
        "an address in planning")

# -- breakdown_reference --------------------------------------------------------

blank = ok(U1, "breakdown_reference", {"title": "A rival ad"})
check(blank["plan_state"] == "awaiting_shot_descriptions"
      and blank["manual_breakdown_template"]["shots"]
      and blank["remake"] is None
      and "No video was watched" in blank["analysis"],
      "no shots still produced a fake breakdown")
refused(U1, "breakdown_reference", {"url": "https://example.com/v"},
        "a reference address was accepted")
refused(U2, "breakdown_reference", {"source_job_id": "own-u1"},
        "another account's job fed a breakdown")
own = ok(U1, "breakdown_reference", {
    "source_job_id": "own-u1",
    "shots": [
        {"description": "A boat leaves the dock.",
         "start_seconds": 0, "end_seconds": 4,
         "camera": "slow push in", "frames": "grey water"},
        {"description": "The sail fills.",
         "start_seconds": 6, "end_seconds": 13}]})
check(own["source_job"]["id"] == "own-u1"
      and "charged_cents" not in own["source_job"]
      and own["duration_seconds"] == 12
      and own["aspect_ratio"] == "16:9"
      and any("gap" in n for n in own["timing_notes"])
      and any("ends after" in n for n in own["timing_notes"]),
      "own job facts or timing notes are wrong")
check(own["plan_state"] == "breakdown_ready" and own["remake"] is None,
      "a remake appeared without a subject")
remake = ok(U1, "breakdown_reference", {
    "remake_subject": "a yellow kayak and its paddler",
    "shots": [{"description": "A boat leaves the dock.",
               "start_seconds": 0, "end_seconds": 4,
               "camera": "slow push in"}]})
scene = remake["remake"]["scenes"][0]
check(remake["remake"]["cost"]["total_balance_cents"] == 42
      and scene["job"]["quote_token"]
      and scene["reference_duration_seconds"] == 4
      and scene["duration_seconds"] == 5
      and "Do not copy identifiable people" in scene["prompt"]
      and "yellow kayak" in scene["prompt"],
      "the remake is unquoted, copying, or lying about length")
refused(U1, "breakdown_reference", {"shots": [
    {"description": "x", "start_seconds": 5, "end_seconds": 5}]},
    "a shot that ends before it starts")

# -- explainer_spec -------------------------------------------------------------

spec = ok(U1, "explainer_spec", {
    "template": "explainer",
    "fields": {"headline": "Why it works",
               "points": ["Fast to start", "Simple to keep"]}})
check(spec["render_status"] == "not_rendered"
      and spec["template"]["name"] == "Explainer"
      and spec["template"]["duration_seconds"] is None
      and spec["template_request"]["template"] == "explainer"
      and spec["template_request"]["points"]
      == "Fast to start\nSimple to keep"
      and [s["text"] for s in spec["scenes"]]
      == ["Why it works", "Fast to start", "Simple to keep"]
      and "No length is claimed" in spec["timing"],
      "the explainer spec drifted from the studio template")
# The returned request cleans again under the real rules.
again = studio["hf_clean_fields"](
    "explainer", dict(spec["template_request"]))
check(again["points"] == spec["template_request"]["points"],
      "the spec request would refuse in the studio")
chart = ok(U1, "explainer_spec", {
    "template": "chart",
    "fields": {"title": "Signups", "data": "Jan, 10\nFeb, 25"}})
check([s["text"] for s in chart["scenes"]]
      == ["Signups", "Jan: 10", "Feb: 25"],
      "the chart spec lost its real data")
story = ok(U1, "explainer_spec", {
    "template": "story",
    "fields": {"title": "The lake",
               "lines": ["One.", "Two.", "Three."]}})
check(story["template"]["duration_seconds"] is None
      and "No length is claimed" in story["timing"],
      "a field set length was invented")
refused(U1, "explainer_spec", {"template": "explainer", "fields": {
    "headline": "x", "points": ["a"] * 5}},
    "five points passed the studio limit of four")
refused(U1, "explainer_spec", {"template": "presenter",
                               "fields": {"script": "hi"}},
        "an upload template spec")
refused(U1, "explainer_spec", {"template": "explainer", "fields": {}},
        "empty fields")

# -- reverse_prompt ---------------------------------------------------------------

reverse = ok(U1, "reverse_prompt", {
    "description": "A red boat at dawn.", "camera": "low and still",
    "shot_descriptions": ["The boat drifts in.",
                          "Gulls cross the light."]})
check("nothing inferred" in reverse["seen"]
      and "subject" in reverse["missing_fields"]
      and reverse["supplied"] == {"camera": "low and still"}
      and len(reverse["shot_list"]) == 2
      and reverse["cost"]["quoted"] is False
      and reverse["cost"]["total_balance_cents"] is None,
      "the reverse prompt inferred or priced without being asked")
quoted = ok(U1, "reverse_prompt", {
    "description": "A red boat at dawn.", "medium": "image",
    "quote": True})
check(quoted["cost"]["total_balance_cents"] == 7
      and quoted["shot_list"][0]["job"]["quote_token"]
      and quoted["create_tool"] == "create_image",
      "a quoted reverse prompt has no real image quote")

# -- schemas, CLI, wiring ---------------------------------------------------------

tools = {t["name"]: t for t in mcp_server.TOOLS}
for name in ("plan_scenes", "breakdown_reference", "explainer_spec",
             "reverse_prompt"):
    check(tools[name]["annotations"]["readOnlyHint"]
          and not tools[name]["annotations"]["destructiveHint"]
          and "Charges nothing" in tools[name]["description"],
          f"{name} is not marked free planning")
check("url" not in tools["breakdown_reference"]["inputSchema"]
      ["properties"], "the breakdown schema accepts an address")
check(not any("batch" in name or name == "execute_scenes"
              for name in tools), "a batch execute appeared")
flows = ok(U1, "list_workflows")
check({t["id"] for t in flows["planning_tools"]} == {
    "plan_scenes", "breakdown_reference", "explainer_spec",
    "reverse_prompt"}, "planning tools are not discoverable")

seen = []


class FakeClient:
    def call(self, tool, arguments=None):
        seen.append((tool, arguments))
        return {"ok": tool}


parser = cli.build_parser()
fake = FakeClient()
cli.run(parser.parse_args(
    ["plan", "scenes", "--brief", "A lake. A boat.",
     "--no-quote"]), fake)
cli.run(parser.parse_args(
    ["plan", "reference", "--input",
     json.dumps({"shots": [{"description": "x"}]}),
     "--remake-subject", "a kayak"]), fake)
cli.run(parser.parse_args(
    ["plan", "explainer", "--template", "explainer",
     "--fields", '{"headline":"x","points":["a"]}']), fake)
cli.run(parser.parse_args(
    ["plan", "reverse-prompt", "--description", "A boat.",
     "--quote"]), fake)
check([name for name, _args in seen] == [
    "plan_scenes", "breakdown_reference", "explainer_spec",
    "reverse_prompt"], "CLI plan commands call the wrong tools")
check(seen[0][1]["quote_scenes"] is False
      and seen[1][1]["shots"] and seen[1][1]["remake_subject"] == "a kayak"
      and seen[2][1]["fields"]["points"] == ["a"]
      and seen[3][1]["quote"] is True,
      "CLI plan inputs or overlays are wrong")

wiring = ""
for node in ast.walk(TREE):
    if isinstance(node, ast.FunctionDef) and node.name == "_mcp_server":
        wiring = ast.get_source_segment(SRC, node) or ""
check("HF_TEMPLATES" in wiring and "hf_clean_fields" in wiring
      and "quote_template_core" in wiring
      and "create_template_core" in wiring,
      "the app does not wire the shared template cores")
docs = (ROOT / "docs" / "agents-mcp-cli.md").read_text()
provenance = (ROOT / "docs" / "agent-workflows-provenance.md").read_text()
for fact in ("plan_scenes", "breakdown_reference", "explainer_spec",
             "reverse_prompt", "no batch execute",
             "agent-workflows-provenance"):
    check(fact in docs, f"the agent docs lost: {fact}")
for fact in ("AGPLv3", "doorlessai/explainer-video",
             "zhenbai123/GPT-Code-Video-Skills", "Banana3",
             "dead", "original Moonfactory"):
    check(fact in provenance, f"the provenance note lost: {fact}")
module = (ROOT / "platform" / "mcp_server.py").read_text()
for banned in ("urllib", "import requests", "http.client", "socket",
               "subprocess", "eval(", "exec("):
    check(banned not in module,
          f"the planning surface can reach out or run code: {banned}")

if failures:
    print(f"FAIL ({len(failures)})")
    for f in failures:
        print(" -", f)
    sys.exit(1)
print("PASS check_agent_plans")
