"""Clone safety foundation checks.

Local fixtures only. No Modal call, network, provider, upload,
generation, render, or spend.
"""
import ast
import copy
import math
import os
import secrets
import sys
import tempfile
import textwrap
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))
import app  # noqa: E402

SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)
failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)


def func_src(name):
    for node in ast.walk(TREE):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and node.name == name:
            return ast.get_source_segment(SRC, node) or ""
    raise AssertionError(name)


class HTTPException(Exception):
    def __init__(self, status_code=None, detail=None):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


calls = []
state = {}


def forbidden(name):
    def run(*args, **kwargs):
        calls.append(name)
        raise AssertionError(f"pure plan called {name}")
    return run


def fresh_character():
    return {
        "id": "char", "images": [{"b64": "QUJD"}],
        "input_verdict": {"score": 0.0, "flagged": False},
        "elements": [{
            "id": "e1", "kind": "prop", "name": "Hat",
            "description": "red", "image": {"b64": "RUxF"},
            "input_verdict": {"score": 0.0, "flagged": False}}]}


state["character"] = fresh_character()
ns = {
    "math": math, "HTTPException": HTTPException,
    "EDITCLONE_CLONE_MODEL": app.EDITCLONE_CLONE_MODEL,
    "CLONE_PROMPT_TEMPLATE": app.CLONE_PROMPT_TEMPLATE,
    "HOUSE_MODEL_PRICING_LANE": app.HOUSE_MODEL_PRICING_LANE,
    "PER_SECOND_MODELS": app.PER_SECOND_MODELS,
    "MODEL_REF_VIDEO_SECONDS_CAP": app.MODEL_REF_VIDEO_SECONDS_CAP,
    "MAX_SEGMENTS": app.MAX_SEGMENTS,
    "SEGMENT_SECONDS": app.SEGMENT_SECONDS,
    "EDITCLONE_FRAME_FRACTIONS": app.EDITCLONE_FRAME_FRACTIONS,
    "editclone_clone_adaptation": app.editclone_clone_adaptation,
    "native_lengths": app.native_lengths,
    "ref_caps_for": app.ref_caps_for, "pricing": app.pricing,
    "picked_character_elements": app.picked_character_elements,
    "character_element_prompt": app.character_element_prompt,
    "input_gate_refusal": app.input_gate_refusal,
    "_editclone_source_job": lambda user, sid: {
        "id": "src", "duration_seconds": 40.0,
        "source_width": 720, "source_height": 1280},
    "_find_character": lambda user, cid: state["character"],
    "_editclone_hosted_source": forbidden("host source"),
    "_editclone_char_image_url": forbidden("host character"),
    "_editclone_source_frame_urls": forbidden("grab frames"),
    "_editclone_reference_frame_verdict": forbidden("judge source frames"),
    "_editclone_character_b64": forbidden("fetch character"),
    "_editclone_reference_source_url": forbidden("trim source"),
    "_editclone_element_image_url": forbidden("host element"),
    "classify_input_images": forbidden("classify"),
    "save_user": forbidden("save user"),
    "clipping": SimpleNamespace(
        probe_media=forbidden("probe present duration")),
    "FILES_DIR": Path("/nonexistent"),
    "_CLONE_CREATE_FIELDS": app._CLONE_CREATE_FIELDS,
    "_unknown_create_fields": app._unknown_create_fields,
    "_unknown_fields_detail": app._unknown_fields_detail,
}
for name in ("_refuse_unknown_fields", "_editclone_out_seconds", "_editclone_verdict_probe",
             "_editclone_check_verdict", "_editclone_combined_verdict",
             "_editclone_clone_plan",
             "_editclone_materialize_clone"):
    exec(textwrap.dedent(func_src(name)), ns)

user = {"id": "u"}
before = copy.deepcopy(state["character"])
plan = ns["_editclone_clone_plan"](user, {
    "source_job_id": "src", "character_id": "char",
    "character_element_ids": ["e1"], "model": "seedance2_mini"})
check(not calls, f"pure plan prepared media: {calls}")
check(state["character"] == before, "pure plan changed the character")
check(plan["reference_seconds"] == 15.0
      and plan["body"]["reference_video_seconds"] == 15.0,
      "both plan did not cap reference seconds")
check(plan["body"]["reference_video_urls"] == [
    "https://moonfactory.invalid/clone-source.mp4"]
    and len(plan["body"]["reference_image_urls"]) == 2
    and all(".invalid/" in u
            for u in plan["body"]["reference_image_urls"]),
    "pure plan placeholders lost the exact media shape")

for label, mutate in (
        ("character", lambda c: c.update(
            input_verdict={"score": 1.0, "flagged": True})),
        ("element", lambda c: c["elements"][0].update(
            input_verdict={"score": 1.0, "flagged": True}))):
    state["character"] = fresh_character()
    mutate(state["character"])
    try:
        ns["_editclone_clone_plan"](user, {
            "source_job_id": "src", "character_id": "char",
            "character_element_ids": ["e1"],
            "model": "seedance2_mini"})
        check(False, f"flagged saved {label} verdict was bypassed")
    except HTTPException as exc:
        check(exc.status_code == 400,
              f"flagged saved {label} did not refuse cleanly")

state["character"] = fresh_character()
state["character"]["input_verdict"] = {"score": 1.0, "flagged": True}
text_plan = ns["_editclone_clone_plan"](user, {
    "source_job_id": "src", "character_id": "char",
    "model": "grok15_lite"})
check(not text_plan["character_media"],
      "text Clone claimed character media it does not send")

# Materialization is where missing verdicts and media happen.
state["character"] = fresh_character()
del state["character"]["input_verdict"]
del state["character"]["elements"][0]["input_verdict"]
plan = ns["_editclone_clone_plan"](user, {
    "source_job_id": "src", "character_id": "char",
    "character_element_ids": ["e1"], "model": "seedance2_mini"})
seen = []
ns.update({
    "_editclone_character_b64": lambda c: "QUJD",
    "_editclone_reference_source_url": lambda src, dur, secs: (
        seen.append((dur, secs)) or "https://files.example/trim.mp4"),
    "_editclone_char_image_url": lambda c: "https://files.example/c.png",
    "_editclone_element_image_url": lambda e: "https://files.example/e.png",
    "classify_input_images": lambda **kw: {
        "score": 0.0, "flagged": False},
    "save_user": lambda u: seen.append("saved"),
    "_editclone_reference_frame_verdict": lambda src, secs, model: (
        seen.append(("source frames", secs, model))
        or {"score": 0.0, "flagged": False}),
})
body, verdict = ns["_editclone_materialize_clone"](user, plan)
check(seen[0] == "saved"
      and ("source frames", 15.0, "seedance2_mini") in seen
      and seen.index(("source frames", 15.0, "seedance2_mini"))
      < seen.index((40.0, 15.0)),
      "materializer did not judge missing verdicts and trim to quote")
check(body["reference_video_urls"] == ["https://files.example/trim.mp4"]
      and body["reference_image_urls"] == [
          "https://files.example/c.png", "https://files.example/e.png"]
      and verdict["flagged"] is False,
      "materialized Clone media is wrong")

state["character"] = fresh_character()
plan = ns["_editclone_clone_plan"](user, {
    "source_job_id": "src", "character_id": "char",
    "character_element_ids": ["e1"], "model": "veo3"})
ns["_editclone_source_frame_urls"] = lambda src, dur, model: (
    [f"https://files.example/f{i}.jpg" for i in range(4)],
    {"score": 1.0, "flagged": True})
body, verdict = ns["_editclone_materialize_clone"](user, plan)
check(verdict["flagged"] is True,
      "flagged source frame verdict vanished from the job stamp")

# The trim helper really cuts and probes a capped source.
with tempfile.TemporaryDirectory() as td:
    files = Path(td)
    (files / "src.mp4").write_bytes(b"full")
    trims = []

    def trim_opening(src, out, seconds):
        trims.append(seconds)
        Path(out).write_bytes(b"trim")
        Path(out).with_suffix(".jpg").write_bytes(b"poster")

    trim_ns = {
        "HTTPException": HTTPException, "FILES_DIR": files,
        "pysecrets": secrets, "os": os,
        "clipping": SimpleNamespace(
            trim_opening=trim_opening,
            probe_media=lambda path: {"duration": 15.0}),
        "data_volume": SimpleNamespace(commit=lambda: None),
        "_hosted_url_for": lambda rel: f"https://files.example/{rel}",
        "_fal_upload_bytes": lambda *a: None,
        "_editclone_hosted_source": lambda src: "https://files.example/full.mp4",
    }
    exec(textwrap.dedent(func_src(
        "_editclone_reference_source_url")), trim_ns)
    url = trim_ns["_editclone_reference_source_url"](
        {"id": "src"}, 40.0, 15.0)
    check(trims == [14.95] and url.endswith("src.ecref15000.mp4")
          and (files / "src.ecref15000.mp4").read_bytes() == b"trim",
          "capped reference was not a real probed trim")
    check(trim_ns["_editclone_reference_source_url"](
        {"id": "src"}, 10.0, 10.0).endswith("full.mp4"),
        "fitting source was needlessly trimmed")

    trim_ns["clipping"] = SimpleNamespace(
        trim_opening=trim_opening,
        probe_media=lambda path: {"duration": 15.1})
    try:
        trim_ns["_editclone_reference_source_url"](
            {"id": "src2"}, 40.0, 15.0)
        check(False, "reference trim above quoted seconds was sent")
    except HTTPException as exc:
        check(exc.status_code == 503,
              "overshot reference trim did not refuse cleanly")

# Settlement never uses the hold tolerance as customer price.
users = {}
jobs = {}
fake_pricing = SimpleNamespace(
    rates_for_selection=lambda *a: {},
    per_second_lane_cost_cents=lambda *a: 10.0,
    flat_clip_cost_cents=lambda *a: None,
    per_second_balance_debit_cents=(
        lambda model, res, billed, rates, owner=False: int(billed * 20)),
)
bill_ns = {
    "users": users, "jobs": jobs, "pricing": fake_pricing,
    "rate_table": lambda: {"rates": {}},
    "usage": lambda owner: owner["usage"],
    "included_cost_used": lambda owner: owner["usage"]["included_cost_cents"],
    "save_user": lambda owner: None,
    "meta": {},
    "free_jobs_total": lambda owner: int(owner.get("free_jobs_total") or 0),
    "_user_lock": lambda uid: __import__("contextlib").nullcontext(),
}
for name in ("_included_epoch", "_included_epoch_current"):
    exec(textwrap.dedent(func_src(name)), bill_ns)
exec(textwrap.dedent(func_src("settle_fal_job")), bill_ns)
for kind, hold in (("balance", 220), ("included", 110.0)):
    owner = {"id": "u", "balance_cents": 0, "cost_settled_cents": 0.0,
             "usage": {"included_cost_cents": 110.0,
                       "included_seconds": 20.0}}
    users["id:u"] = owner
    job = {"id": kind, "user_id": "u", "model": "m",
           "resolution": "720p", "duration_seconds": 10,
           "result_duration": 20, "reference_video_seconds": 0,
           "hold_kind": kind, "hold_amount": hold,
           "cap_raw_cents": 110.0, "quoted_raw_cents": 100.0,
           "quoted_balance_debit_cents": 200}
    bill_ns["settle_fal_job"](job)
    check(job["raw_cost_cents"] == 100.0,
          f"{kind} settlement exceeded quoted raw")
    if kind == "balance":
        check(job["charged_cents"] == 200
              and owner["balance_cents"] == 20,
              "balance settlement exceeded quoted debit")
    else:
        check(job["budget_cost_cents"] == 100.0
              and owner["usage"]["included_cost_cents"] == 100.0,
              "included settlement exceeded quoted debit")

# House failure and partial restore every rail once.
for name in ("_restore_generation_once", "_restore_house_generation",
             "_restore_house_video", "_settle_comfy_partial"):
    exec(textwrap.dedent(func_src(name)), bill_ns)
owner = {"id": "u", "balance_cents": 0, "cost_settled_cents": 80.0,
         "usage": {"included_cost_cents": 40.0,
                   "included_seconds": 20.0}}
users["id:u"] = owner
job = {"id": "partial", "user_id": "u", "segments_total": 4,
       "segments_done": 1, "charged_cents": 100,
       "included_cost_cents": 40.0, "included_seconds": 20.0,
       "cost_cents": 80.0}
bill_ns["_settle_comfy_partial"](job)
bill_ns["_settle_comfy_partial"](job)
check(owner["balance_cents"] == 75 and job["charged_cents"] == 25
      and owner["usage"] == {"included_cost_cents": 10.0,
                             "included_seconds": 5.0}
      and owner["cost_settled_cents"] == 20.0
      and job["included_cost_cents"] == 10.0
      and job["included_seconds"] == 5.0
      and job["cost_cents"] == 20.0,
      "house partial did not restore missing shares exactly once")
owner = {"id": "u", "balance_cents": 0, "cost_settled_cents": 80.0,
         "usage": {"included_cost_cents": 40.0,
                   "included_seconds": 20.0}}
users["id:u"] = owner
job = {"id": "failed", "user_id": "u", "charged_cents": 100,
       "included_cost_cents": 40.0, "included_seconds": 20.0,
       "cost_cents": 80.0}
bill_ns["_restore_house_video"](job)
bill_ns["_restore_house_video"](job)
check(owner["balance_cents"] == 100
      and owner["usage"] == {"included_cost_cents": 0.0,
                             "included_seconds": 0.0}
      and owner["cost_settled_cents"] == 0.0,
      "house failure did not restore every rail exactly once")

# Trusted internal controls and dispatch order.
quote = func_src("quote_editclone_clone")
create = func_src("create_editclone_clone")
core = func_src("create_job_core")
api = func_src("create_api_job")
check("_editclone_clone_plan" in quote
      and "_editclone_materialize_clone" not in quote,
      "Clone quote materializes media")
check(create.index("bot_check_ok(check_body")
      < create.index("_editclone_materialize_clone"),
      "Clone media prepares before wrapper checks")
check("_trusted_no_auto_reload: bool = False" in core
      and "_trusted_no_auto_reload: bool = False" in api
      and core.count("not _trusted_no_auto_reload") >= 2
      and api.count("not _trusted_no_auto_reload") >= 2,
      "trusted no auto reload path is incomplete")
check('body.pop("_char_verdict", None)' in core,
      "caller supplied character verdict is trusted")
check(api.index("_trusted_job_fields or {}")
      < api.index('jobs[job["id"]] = job')
      < api.index("submit_api_job"),
      "per second Clone stamps land after save or submit")
house_stamp = core.rindex("_trusted_job_fields or {}")
check(house_stamp < core.index('jobs[job["id"]] = job', house_stamp)
      < core.index("_comfy_maybe_trigger()", house_stamp),
      "house Clone stamps land after save or worker wake")
check("created_job" not in create,
      "Clone create still stamps after dispatch")

preflight = func_src("_editclone_preflight_clone")
check(all(x in preflight for x in (
        "prompt_max_chars", "enforce_prompt_gate",
        "adult_gate_refusal", "_check_video_concurrency"))
      and create.index("_editclone_preflight_clone")
      < create.index("_editclone_materialize_clone"),
      "Clone media prepares before word adult or in flight checks")
frames = func_src("_editclone_judged_source_frames")
check("_editclone_verdict_probe(model)" in frames
      and '"editclone"' not in frames,
      "source frames are not judged for the actual picked lane")

if failures:
    print("FAIL check_clone_safety")
    for failure in failures:
        print(" -", failure)
    sys.exit(1)
print("PASS check_clone_safety")
