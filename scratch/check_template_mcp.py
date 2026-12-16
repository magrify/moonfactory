"""Local checks for template quotes and MCP renders
(2026-12-16).

The real template catalog, field cleaning, duration, quote core,
and studio create core are extracted from app.py and run against
local stores. Pins: all 23 text templates, 0 balance cents, one
generation count, free slots, paid daily cap, signed approval,
requote under lock, idempotency, account isolation, and owned
uploads only. No Modal calls, network, worker, generation, or spend.

Run:  python3 scratch/check_template_mcp.py
"""
import ast
import copy
import re
import secrets
import tempfile
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))

import mcp_server  # noqa: E402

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
checks = []
triggers = []


def enforce_prompt_gate(user, lane, ip, *texts):
    if user.get("suspended") or any("ILLEGAL" in text for text in texts):
        raise HTTPException(400, "that text cannot run")


def is_paid(user):
    return user.get("plan") == "creator" \
        or float(user.get("net_paid_cents") or 0) > 0


def free_jobs_total(user):
    return int(user.get("free_jobs_total") or 0)


def daily_used(user):
    return sum(1 for job in jobs.values()
               if job["user_id"] == user["id"]
               and job["kind"] == "template")


def reserve_free_slot(user):
    if free_jobs_total(user) >= 5:
        return "cap", user
    if int(meta.get("freecount:total") or 0) >= 100:
        return "ceiling", user
    user["free_jobs_total"] = free_jobs_total(user) + 1
    meta["freecount:total"] += 1
    return "ok", user


def count_generation(user, free_job=False):
    user["free_jobs_total"] = free_jobs_total(user) + 1
    if free_job:
        meta["freecount:total"] += 1


SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)
wanted_assigns = {"HF_TEMPLATES", "_HF_FIELD_LIMITS",
                  "HF_EXPLAINER_TEMPLATES", "HF_SFX_TEMPLATES",
                  "_COMMON_CREATE_FIELDS", "_TEMPLATE_CREATE_FIELDS"}
wanted_funcs = {
    "hf_clean_fields", "_hf_clean_lines", "_hf_clean_points",
    "_hf_clean_words", "_hf_chart_value", "hf_parse_chart_data",
    "hf_kinetic_duration", "hf_story_plan", "hf_explainer_plan",
    "hf_template_duration", "_unknown_create_fields",
    "_unknown_fields_detail",
}
nodes = []
for node in TREE.body:
    if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id in wanted_assigns
            for t in node.targets):
        nodes.append(node)
    if isinstance(node, ast.FunctionDef) and node.name in wanted_funcs:
        nodes.append(node)
for name in ("_template_upload_fact", "quote_template_core",
             "create_template_core"):
    nodes.append(next(node for node in ast.walk(TREE)
                      if isinstance(node, ast.FunctionDef)
                      and node.name == name))
studio = {
    "re": re, "mcp_server": mcp_server,
    "HTTPException": HTTPException, "JSONResponse": JSONResponse,
    "enforce_prompt_gate": enforce_prompt_gate, "is_paid": is_paid,
    "free_jobs_total": free_jobs_total, "_hf_daily_used": daily_used,
    "FREE_CLIPS_TOTAL": 5, "FREE_PLATFORM_TOTAL_CEILING": 100,
    "TEMPLATE_DAILY_CAP_PAID": 20, "meta": meta, "jobs": jobs,
    "reserve_free_slot": reserve_free_slot,
    "count_generation": count_generation,
    "pysecrets": secrets, "_now": lambda: CLOCK["now"],
    "_index_job": lambda job: None,
    "stamp_input_verdict": lambda job, verdict: None,
    "usage": lambda user: user.setdefault("usage", {}),
    "save_user": lambda user: None,
    "_hf_maybe_trigger": lambda: triggers.append(True),
    "public_job": lambda job: copy.deepcopy(job),
    "Path": Path, "_rate_limited": lambda *a, **k: False,
    "classify_input_images": lambda b64_images=None: {"ok": True},
    "input_gate_refusal": lambda job, verdict: None,
    "presenter_input_refusal": lambda verdict: None,
    "_queue_audio_child": lambda stage, payload, job: {"id": "voice1"},
    "DEFAULT_SPEECH_VOICE": "af_heart",
}
exec(compile(ast.Module(body=nodes, type_ignores=[]),
             "app.py template cores", "exec"), studio)  # noqa: S102

store = {}


def create_template(user, body):
    result = studio["create_template_core"](user, body, "127.0.0.1")
    return result.body if isinstance(result, JSONResponse) else result


server = mcp_server.MoonfactoryMCP({
    "catalog": lambda user: {"models": [], "image_models": []},
    "balance": lambda user: {"balance_cents": user.get("balance_cents", 0)},
    "quote_video": lambda user, body: {},
    "quote_image": lambda user, body: {},
    "quote_template": lambda user, body: studio["quote_template_core"](
        user, body, "127.0.0.1"),
    "create_checks": lambda user, kind: checks.append((user["id"], kind)),
    "create_video": lambda user, body: {},
    "create_image": lambda user, body: {},
    "create_template": create_template,
    "get_job": lambda user, job_id: jobs[job_id],
    "list_jobs": lambda user, section=None, offset=0, page=None: {"jobs": []},
    "house_video_terms": lambda user, body, quote: {},
    "is_owner": lambda user: False,
    "template_catalog": lambda: studio["HF_TEMPLATES"],
    "template_clean": studio["hf_clean_fields"],
}, secret="test-secret", store=store,
    base_url="https://moonfactory.app", now=lambda: CLOCK["now"])


def user(uid, paid=False, **extra):
    return {"id": uid, "plan": "creator" if paid else "free",
            "verified": True, "free_jobs_total": 0,
            "balance_cents": 500, **extra}


def call(account, name, args=None):
    _status, body = server.handle(account, {
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": name, "arguments": args or {}}})
    return body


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
    return body


FIELDS = {
    "explainer": {"headline": "Why it works",
                  "points": ["Fast", "Simple"]},
    "explainer_pop": {"headline": "Why it pops",
                      "points": ["Bright", "Clear"]},
    "explainer_energy": {"headline": "Move now",
                         "points": ["Start", "Ship"]},
    "diagram": {"headline": "The path",
                "points": ["Idea", "Build", "Launch"]},
    "chart": {"title": "Signups", "data": "Jan, 10\nFeb, 25"},
    "bars3d": {"title": "Sales", "data": "Jan, 3\nFeb, 8"},
    "story": {"title": "The lake",
              "lines": ["One quiet morning.", "A boat appears.",
                        "The light turns gold."]},
    "kinetic": {"words": ["Make it", "Move"]},
    "title": {"headline": "A clear title", "subline": "One line"},
    "promo": {"headline": "Try it", "subline": "Made simple",
              "cta": "Start"},
    "stat": {"stat": "42%", "label": "faster"},
    "laptopreveal": {"headline": "Your studio",
                     "subline": "Every model in one place",
                     "points": ["Create", "Clip", "Clone"],
                     "aspect_ratio": "16:9"},
    "sting": {"headline": "Moonfactory", "subline": "Make it move"},
    "intro": {"headline": "Moonfactory", "subline": "Welcome"},
    "outro": {"headline": "Thanks", "subline": "See you soon",
              "cta": "Start"},
    "turntable3d": {"headline": "The bottle", "subline": "Every side"},
    "globe3d": {"headline": "Everywhere", "subline": "One studio"},
    "citypin3d": {"headline": "Dallas", "subline": "Right here"},
    "house3d": {"headline": "The house", "subline": "Built up"},
    "logodraw": {"headline": "Moonfactory"},
    "particles": {"headline": "Launch", "subline": "It is live"},
    "vectorscene": {"headline": "Morning", "subline": "A quiet path"},
    "stickman": {"headline": "How it works",
                 "points": ["Start here", "Finish there"],
                 "aspect_ratio": "9:16"},
}
check(tuple(FIELDS) == mcp_server.EXPLAINER_TEMPLATES,
      "the local proof does not cover the exact 23 templates")

# -- approval, isolation, idempotency ---------------------------------------

paid = user("paid", paid=True)
args = {"template": "explainer", "fields": FIELDS["explainer"]}
quoted = ok(paid, "quote_template", args)
check(quoted["balance_cents"] == 0 and quoted["spendable"]
      and quoted["quote"]["generation_count"] == 1
      and quoted["quote"]["payment"] == {
          "method": "paid_daily_template", "charge_cents": 0}
      and quoted["quote"]["duration_seconds"] == 6.5
      and not jobs and not store and paid["free_jobs_total"] == 0,
      "a template quote charged, counted, created, or lied")
approval = {**args, "quote_token": quoted["quote_token"],
            "confirm_spend": True, "max_cents": 0,
            "idempotency_key": "template-0001"}
refused(paid, "render_template", {**approval, "confirm_spend": False},
        "render without approval")
refused(paid, "render_template", {**approval, "max_cents": -1},
        "render with a negative ceiling")
refused(paid, "render_template",
        {**approval, "fields": {"headline": "Changed",
                                "points": ["Fast"]}},
        "render with changed fields")
refused(user("other", paid=True), "render_template", approval,
        "another account used a template token")
made = ok(paid, "render_template", approval)
check(made["job"]["kind"] == "template"
      and made["job"]["charged_cents"] == 0
      and made["job"]["duration_seconds"] == quoted["quote"]["duration_seconds"]
      and made["quoted_balance_cents"] == 0
      and paid["free_jobs_total"] == 1
      and checks[-1] == ("paid", "template") and triggers,
      "the approved render did not use the studio job and count")
check(ok(paid, "render_template", approval).get("idempotent_replay")
      and len(jobs) == 1 and paid["free_jobs_total"] == 1,
      "an idempotent template retry counted twice")

# -- every remaining text template ------------------------------------------

paid2 = user("paid2", paid=True)
for index, template_id in enumerate(mcp_server.EXPLAINER_TEMPLATES[1:], 2):
    # The paid daily cap is 20, so the last templates ride a
    # second paid account rather than weakening the cap.
    account = paid if index <= 20 else paid2
    item = {"template": template_id, "fields": FIELDS[template_id]}
    quote = ok(account, "quote_template", item)
    check(quote["quote"]["daily_used"] == (
              index - 1 if index <= 20 else index - 21)
          and quote["quote"]["fields"] == {
              k: v for k, v in quote["request"].items()
              if k != "template"},
          f"{template_id} quote drifted from its request")
    result = ok(account, "render_template", {
        **item, "quote_token": quote["quote_token"],
        "confirm_spend": True, "max_cents": 0,
        "idempotency_key": f"template-{index:04d}"})
    check(result["job"]["template"] == template_id
          and result["job"]["duration_seconds"]
          == quote["quote"]["duration_seconds"]
          and result["job"]["charged_cents"] == 0,
          f"{template_id} render drifted from its quote")
check(len(jobs) == 23 and paid["free_jobs_total"] == 20
      and paid2["free_jobs_total"] == 3
      and paid["balance_cents"] == 500,
      "the 23 renders charged balance or lost generation counts")
laptop = next(job for job in jobs.values()
              if job["template"] == "laptopreveal")
check(laptop["aspect_ratio"] == "16:9"
      and laptop["resolution"] == "1920x1080"
      and laptop["upload_path"] is None,
      "the text laptop render lost its shape or gained an upload")

# -- free slot and blocked quotes -------------------------------------------

free = user("free")
quote = ok(free, "quote_template", args)
check(quote["quote"]["payment"]["method"] == "free_generation"
      and "free generations" in quote["note"],
      "an unpaid quote hid its free slot")
ok(free, "render_template", {
    **args, "quote_token": quote["quote_token"],
    "confirm_spend": True, "max_cents": 0,
    "idempotency_key": "template-free-1"})
check(free["free_jobs_total"] == 1 and meta["freecount:total"] == 1,
      "a free render did not claim exactly one free slot")

for account, detail in (
        (user("cap", free_jobs_total=5), "free clips are used up"),
        (user("unverified", paid=True, verified=False), "verify your email"),
        (user("due", paid=True, past_due=True), "past due")):
    blocked = ok(account, "quote_template", args)
    check(not blocked["spendable"] and "quote_token" not in blocked
          and detail in blocked["note"],
          f"a blocked {account['id']} account got a token")

capped = user("daily", paid=True)
for index in range(20):
    jobs[f"daily-{index}"] = {"id": f"daily-{index}",
                              "user_id": "daily", "kind": "template"}
blocked = ok(capped, "quote_template", args)
check(not blocked["spendable"] and "quote_token" not in blocked
      and blocked["quote"]["daily_used"] == 20,
      "the paid daily cap got a token")

meta["freecount:total"] = 100
blocked = ok(user("ceiling"), "quote_template", args)
check(not blocked["spendable"] and "free tier is paused" in blocked["note"],
      "the platform free ceiling got a token")
meta["freecount:total"] = 1

moved_user = user("moved", paid=True)
moved = ok(moved_user, "quote_template", args)
jobs["moved-job"] = {"id": "moved-job", "user_id": "moved",
                     "kind": "template"}
refused(moved_user, "render_template", {
    **args, "quote_token": moved["quote_token"],
    "confirm_spend": True, "max_cents": 0,
    "idempotency_key": "template-moved-1"},
    "a moved daily count rendered past its approval")

refused(paid, "quote_template",
        {"template": "presenter", "fields": {"script": "hi"}},
        "an upload template without an upload")
refused(paid, "quote_template",
        {"template": "laptopreveal",
         "fields": {**FIELDS["laptopreveal"], "upload_id": "x"}},
        "an upload id hidden in fields")

# -- owned uploads ----------------------------------------------------------

upload_user = user("uploads", paid=True)
with tempfile.TemporaryDirectory() as tmp:
    clip = Path(tmp) / "clip.mp4"
    photo = Path(tmp) / "photo.png"
    clip.write_bytes(b"clip")
    photo.write_bytes(b"photo")
    meta["templateupload:clip1"] = {
        "user_id": "uploads", "path": str(clip), "bytes": 4,
        "kind": "video", "duration": 7.5, "created_at": 1}
    meta["templateupload:photo1"] = {
        "user_id": "uploads", "path": str(photo), "bytes": 5,
        "kind": "image", "duration": 0.0, "created_at": 2}
    meta["templateupload:other1"] = {
        "user_id": "other", "path": str(photo), "bytes": 5,
        "kind": "image", "duration": 0.0, "created_at": 3}
    cases = (
        ("captions", {"caption": "Watch this"}, "clip1"),
        ("presenter", {"script": "Hello from Moonfactory."}, "photo1"),
        ("showcase3d", {"headline": "The bottle"}, "photo1"),
        ("laptopreveal", FIELDS["laptopreveal"], "photo1"),
    )
    for index, (template_id, fields, upload_id) in enumerate(cases):
        item = {"template": template_id, "fields": fields,
                "upload_id": upload_id}
        quote = ok(upload_user, "quote_template", item)
        check(quote["quote"]["upload"]["upload_id"] == upload_id
              and "path" not in quote["quote"]["upload"]
              and quote["balance_cents"] == 0,
              f"{template_id} upload quote leaked or drifted")
        if template_id == "captions":
            check(quote["quote"]["duration_seconds"] == 7.5
                  and quote["quote"]["duration_exact"],
                  "captions did not quote the clip length")
        if template_id == "presenter":
            check(not quote["quote"]["duration_exact"],
                  "presenter claimed an exact voice length")
        result = ok(upload_user, "render_template", {
            **item, "quote_token": quote["quote_token"],
            "confirm_spend": True, "max_cents": 0,
            "idempotency_key": f"upload-{index}"})
        check(result["job"]["template"] == template_id
              and result["job"]["charged_cents"] == 0,
              f"{template_id} upload render failed")
    refused(upload_user, "quote_template",
            {"template": "showcase3d",
             "fields": {"headline": "No"}, "upload_id": "other1"},
            "another account upload")
    refused(upload_user, "quote_template",
            {"template": "captions",
             "fields": {"caption": "No"}, "upload_id": "photo1"},
            "a photo spent as a clip")
    refused(upload_user, "quote_template",
            {"template": "title", "fields": FIELDS["title"],
             "upload_id": "photo1"},
            "an upload on a text template")
    # A changed upload record moves the signed quote.
    item = {"template": "captions", "fields": {"caption": "Again"},
            "upload_id": "clip1"}
    quote = ok(upload_user, "quote_template", item)
    meta["templateupload:clip1"]["duration"] = 8.0
    refused(upload_user, "render_template", {
        **item, "quote_token": quote["quote_token"],
        "confirm_spend": True, "max_cents": 0,
        "idempotency_key": "upload-moved"},
        "a changed upload rendered past its quote")
refused(paid, "quote_template",
        {"template": "title", "fields": {"headline": "ILLEGAL"}},
        "the illegal content gate did not run before a token")

spec = ok(paid, "explainer_spec", args)
check(spec["render_status"] == "not_rendered"
      and "quote_template" in spec["how_to_render"]
      and spec["checkpoints"][1]["state"] == "quote_required",
      "the spec still claims rendering is absent")

# -- schemas, wiring, docs ----------------------------------------------------

tools = {tool["name"]: tool for tool in mcp_server.TOOLS}
check(tools["quote_template"]["annotations"]["readOnlyHint"]
      and tools["render_template"]["annotations"]["destructiveHint"]
      and {"template", "fields", "quote_token", "confirm_spend",
           "max_cents", "idempotency_key"}
      == set(tools["render_template"]["inputSchema"]["required"])
      and tools["render_template"]["inputSchema"]["properties"]
      ["template"]["enum"] == list(mcp_server.TEMPLATE_TEMPLATES),
      "template tool schemas or approval marks are wrong")


def func_src(name):
    for node in ast.walk(TREE):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return ast.get_source_segment(SRC, node) or ""
    return ""


wiring = func_src("_mcp_server")
check("quote_template_core" in wiring
      and "create_template_core" in wiring
      and '"template": "templatecreate"' in wiring,
      "the app does not wire the shared cores and pace bucket")
check("hf_template_duration" in func_src("quote_template_core")
      and "hf_template_duration" in func_src("create_template_core")
      and "reserve_free_slot" in func_src("create_template_core")
      and "count_generation" in func_src("create_template_core"),
      "quote and create drifted, or counting left the studio core")
docs = (ROOT / "docs" / "agents-mcp-cli.md").read_text()
for fact in ("quote_template", "render_template", "0 cents",
             "daily template jobs", "Upload templates"):
    check(fact in docs, f"the agent docs lost: {fact}")

if failures:
    print(f"FAIL ({len(failures)})")
    for failure in failures:
        print(" -", failure)
    sys.exit(1)
print("PASS check_template_mcp")
