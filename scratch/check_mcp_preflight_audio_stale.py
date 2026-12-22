"""Offline checks for strict MCP video/image spend tokens and
stale shared audio children (2026-12-16).

The app wrappers and audio helpers are extracted by AST and run
against fakes; the real MCP module mints and creates. No network,
Modal, provider, generation, render, upload, or spend.

Run:  python3 scratch/check_mcp_preflight_audio_stale.py
"""
import ast
import base64
import copy
import hashlib
import math
import sys
import tempfile
import textwrap
import threading
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))
import mcp_server  # noqa: E402

SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)
failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)
    return cond


def fn(name):
    for node in ast.walk(TREE):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and node.name == name:
            return textwrap.dedent(ast.get_source_segment(SRC, node))
    raise AssertionError(name)


class HTTPException(Exception):
    def __init__(self, status_code=None, detail=None):
        self.status_code = status_code
        self.detail = detail


# -- extracted MCP wrappers against fake shared cores ------------------

meta, app_jobs, gate_calls, control_calls = {}, {}, [], []
pricing = SimpleNamespace(
    MEASURED_COST_CENTS={"draft": 50, "production": 15,
                         "effects": 15, "nsfw": 15,
                         "ltx_unc": 26, "hunyuan15": 15},
    lane_paused=lambda lane: False,
    IMAGE_LANES={
        "paid_lane": {"provider": "x"},
        "nano_banana_2": {"provider": "x"},
        "edit_lane": {"edit": True},
        "ref_lane": {"references_required": True},
        "free_lane": {"free": True}, "adult_image": {"provider": "x"}},
    image_lane_sizes=lambda lane: ["1K"])


def enforce_gate(user, lane, ip, *texts):
    gate_calls.append((lane, texts))
    if any("ILLEGAL" in str(t) for t in texts):
        raise HTTPException(400, "that request cannot run")


def api_params(body, model="", for_quote=False):
    check(for_quote is False,
          "MCP per second preflight used the display quote shape")
    if body.get("needs_start") and not body.get("start_image_png_b64"):
        raise HTTPException(422, "this model needs a start image")
    if body.get("motion") and not body.get("reference_video_urls"):
        raise HTTPException(
            422, "motion transfer needs exactly one motion reference video")
    return {"controls": {}}


def image_controls(body, lane, size=None, user=None, ip="",
                   account=None):
    control_calls.append((lane, user is not None))
    if user is not None and body.get("reference_count") \
            and body.get("reference_images") is None:
        raise HTTPException(422, "add the pictures themselves first")
    if body.get("bad_controls"):
        raise HTTPException(422, "that setting cannot run")
    return {}


def quote_job(user, body):
    if body.get("start_image_job_id") == "ready":
        body["start_image_png_b64"] = "PNG"
    if body.get("model") == "seedance":
        return {"model": "seedance", "lane_paused": False,
                "ceiling_ok": True, "balance_debit_cents": 42,
                "payment": {"method": "balance",
                            "charge_cents": 42}}
    return {"model": body.get("model") or "wan2.2",
            "job_price_cents": {"draft": 30, "production": 90,
                                "effects": 90, "nsfw": 90,
                                "ltx_unc": 90, "hunyuan15": 90}}


def quote_image(user, body):
    if body.get("image_model"):
        return {"price_cents": 7,
                "paid_only": body["image_model"] != "free_lane",
                "ceiling_ok": True, "balance_ok": True}
    return {"price_cents": 0, "ceiling_ok": True,
            "payment": ({"method": "free"} if not user.get("paid")
                        else {"method": "balance",
                              "charge_cents": 0})}


ns = {
    "HTTPException": HTTPException, "_copy": copy, "base64": base64,
    "ip": "127.0.0.1", "meta": meta, "jobs": app_jobs,
    "pricing": pricing, "DEFAULT_MODEL": "wan2.2",
    "MODEL_LABELS": {"wan2.2": "Wan", "seedance": "Seedance",
                     "wan22_uncut": "Uncut", "ltx25_unc": "LTX",
                     "hunyuan15": "Hunyuan", "wan_motion": "Motion"},
    "PER_SECOND_MODELS": ("seedance", "wan_motion"),
    "TEXT_ONLY_MODELS": (),
    "HOUSE_MODEL_PRICING_LANE": {"wan2.2": "production",
                                 "wan22_uncut": "nsfw",
                                 "ltx25_unc": "ltx_unc",
                                 "hunyuan15": "hunyuan15"},
    "EFFECTS": {"inflate": "Inflate"}, "MAX_SEGMENTS": 12,
    "CUSTOM_AUDIO_MAX_CHARS": 300, "SPEECH_SCRIPT_MAX_CHARS": 1000,
    "ALL_SPEECH_VOICES": ("af_heart", "clone"),
    "CLONE_VOICE_ID": "clone", "CLONE_REFERENCE_TEXT_MAX": 300,
    "DEFAULT_SPEECH_VOICE": "af_heart",
    "VIDEO_CAPTION_STYLES": ("classic", "karaoke", "pop"),
    "FREE_CLIPS_TOTAL": 5, "FREE_PLATFORM_TOTAL_CEILING": 100,
    "free_jobs_total": lambda u: u.get("free_total", 0),
    "is_paid": lambda u: bool(u.get("paid")),
    "prompt_max_chars": lambda m: 2000,
    "aspects_for": lambda m, r=None: ("9:16", "16:9", "1:1"),
    "_decode_clone_reference": lambda v: (
        (_ for _ in ()).throw(ValueError(
            "voice cloning needs a short reference clip"))
        if not v else (b"x", "wav")),
    "adult_gate_refusal": lambda u, p: (
        "confirm you are 18 or older first"
        if (p.get("model") == "wan22_uncut"
            or p.get("image_model") == "adult_image")
        and not u.get("adult_confirmed_at") else None),
    "_clean_caption_style": lambda b: "clean",
    "_clean_lower_third": lambda b: b.get("lower_third"),
    "validate_camera_selection": lambda b: (
        list(b.get("camera_presets") or []),
        dict(b.get("camera_look") or {})),
    "_find_character": lambda u, cid: next(
        (c for c in u.get("characters") or [] if c["id"] == cid), None),
    "input_gate_refusal": lambda p, v: (
        "that picture cannot run" if v and (v.get("flagged")
                                            or v.get("error"))
        else None),
    "picked_character_elements": lambda c, ids: [],
    "character_element_prompt": lambda p, e: p,
    "_validate_image_b64": lambda v, f: (
        (_ for _ in ()).throw(ValueError(f"{f} must be a PNG or JPEG image"))
        if v and v != "PNG" else v),
    "fun_camera_preset": lambda ids: (
        {"patch": {}} if "fun" in ids else None),
    "fun_camera": SimpleNamespace(
        resolve_fun_camera=lambda s=None: (
            "recipe", 3.0 if s is None else min(max(s, .1), 3.0))),
    "_house_video_guard": lambda b, m: None,
    "_api_job_params": api_params,
    "controls": SimpleNamespace(
        gate_text_values=lambda *a: ()),
    "enforce_prompt_gate": enforce_gate,
    "_image_params": lambda b: (
        (_ for _ in ()).throw(HTTPException(422, "an image prompt is required"))
        if not str(b.get("prompt") or "").strip()
        else (b["prompt"].strip(), b.get("aspect_ratio") or "9:16")),
    "_image_controls": image_controls,
    "_image_character_prompt": lambda b, lane, u, p: (
        p, next((c for c in u.get("characters") or []
                 if c["id"] == b.get("character_id")), None), []),
    "_image_reference_cap": lambda lane: (
        2 if lane in ("paid_lane", "ref_lane", "nano_banana_2") else 0),
    "image_character_pictures": lambda c, e: [],
    "quote_job_core": quote_job, "quote_image_core": quote_image,
}
for node in TREE.body:
    if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name)
            and target.id == "LANE_AUDIO"
            for target in node.targets):
        exec(ast.get_source_segment(SRC, node), ns)  # noqa: S102
for name in ("lane_audio", "_silent_captions",
             "_inapplicable_video_detail",
             "_mcp_account_preflight", "_mcp_free_preflight",
             "_mcp_video_preflight", "_mcp_image_preflight",
             # Dec 22, 2026: the image preflight reads the
             # parity Characters helper _extra_characters.
             "_extra_characters",
             "_mcp_blocked", "_mcp_video_quote", "_mcp_image_quote"):
    exec(fn(name), ns)


def user(**kw):
    return {"id": "u1", "plan": "free", "verified": True,
            "paid": True, "free_total": 0, **kw}


def make_server():
    store, creates, rates = {}, [], []

    def house_terms(u, body, quote):
        if u["plan"] == "free" and not u.get("paid"):
            return {"balance_cents": 0, "spendable": True,
                    "detail": "one free generation"}
        return {"balance_cents": 90, "spendable": True, "detail": ""}

    service = {
        "quote_video": ns["_mcp_video_quote"],
        "quote_image": ns["_mcp_image_quote"],
        "house_video_terms": house_terms,
        "is_owner": lambda u: bool(u.get("is_owner")),
        "create_checks": lambda u, k, request=None: rates.append(k),
        "create_video": lambda u, b: (
            creates.append(("video", b))
            or {"id": "v1", "status": "queued"}),
        "create_image": lambda u, b: (
            creates.append(("image", b))
            or {"id": "i1", "status": "queued"}),
    }
    return (mcp_server.MoonfactoryMCP(
        service, secret="test", store=store,
        base_url="https://moonfactory.test", now=lambda: 1000.0),
        store, creates, rates)


def quoted(u, kind, request):
    server, store, creates, rates = make_server()
    return server._quoted(u, kind, kind, request), rates


def blocked(u, kind, request, words, cents=None):
    out, rates = quoted(u, kind, request)
    check(out["spendable"] is False and "quote_token" not in out
          and words in out["quote"].get("mcp_blocked_detail", "")
          and words in out.get("note", "") and not rates,
          f"blocked {kind} minted or lost detail: {words} -> {out}")
    if cents is not None:
        check(out["balance_cents"] == cents,
              f"blocked {kind} lost its exact price: {out}")
    return out


VIDEO = {"model": "seedance", "prompt": "a moon",
         "aspect_ratio": "16:9"}
IMAGE = {"prompt": "a moon", "image_model": "paid_lane",
         "image_size": "1K"}

# Valid video and image still mint, quote burns no create rate,
# and one approved attempt creates once even on replay.
server, store, creates, rates = make_server()
out = server._quoted(user(), "video", "video", VIDEO)
check(out["spendable"] and out["quote_token"] and not rates,
      "valid video did not mint cleanly or quote burned rate")
args = {"quote_token": out["quote_token"], "confirm_spend": True,
        "max_cents": 42, "idempotency_key": "valid-video-1"}
server._approved_create(user(), args, "video", "video", VIDEO)
replay = server._approved_create(user(), args, "video", "video", VIDEO)
check(len(creates) == 1 and replay.get("idempotent_replay")
      and rates == ["video"], "valid video created more than once")
server, store, creates, rates = make_server()
out = server._quoted(user(), "image", "image", IMAGE)
check(out["spendable"] and out["quote_token"] and not rates
      and control_calls[-1][1] is True,
      "valid image did not mint through create controls")
server._approved_create(
    user(), {"quote_token": out["quote_token"],
             "confirm_spend": True, "max_cents": 7,
             "idempotency_key": "valid-image-1"},
    "image", "image", IMAGE)
check(len(creates) == 1, "valid image did not create once")

# Account, free, prompt, input, adult, paid only, controls.
blocked(user(verified=False), "video", VIDEO, "verify your email", 42)
blocked(user(past_due=True), "image", IMAGE, "past due", 7)
blocked(user(paid=False, free_total=5), "video",
        {"model": "wan2.2", "lane": "draft", "prompt": "x"},
        "free clips are used up", 0)
meta["freecount:total"] = 100
blocked(user(paid=False), "image", {"prompt": "x"},
        "free tier is paused", 0)
meta.clear()
blocked(user(paid=False, free_total=5), "image",
        {"prompt": "x", "image_model": "free_lane",
         "image_size": "1K"}, "free clips are used up", 7)
blocked(user(), "video",
        {"model": "wan2.2", "lane": "production",
         "start_image_png_b64": "PNG"}, "a prompt", 90)
blocked(user(), "video",
        {"model": "wan2.2", "lane": "production", "prompt": "x"},
        "Production needs a start image", 90)
blocked(user(), "video", {**VIDEO, "needs_start": True},
        "needs a start image", 42)
blocked(user(), "video", {**VIDEO, "start_image_job_id": "nope"},
        "unknown start image", 42)
app_jobs["slow"] = {"id": "slow", "user_id": "u1",
                    "kind": "image", "status": "running"}
blocked(user(), "video", {**VIDEO, "start_image_job_id": "slow"},
        "not finished", 42)
out, _ = quoted(user(), "video",
                {**VIDEO, "needs_start": True,
                 "start_image_job_id": "ready"})
check(out["spendable"],
      "a ready owned frame resolved by the core was blocked")
blocked(user(), "video", {**VIDEO, "character_id": "nope"},
        "unknown character", 42)
blocked(user(), "video",
        {**VIDEO, "start_image_png_b64": "bad"}, "PNG or JPEG", 42)
blocked(user(), "video",
        {"model": "wan22_uncut", "prompt": "x",
         "start_image_png_b64": "PNG"}, "18 or older", 90)
blocked(user(), "video",
        {"model": "wan2.2", "lane": "production", "prompt": "x",
         "effect": "inflate"}, "effects need a start image", 90)
blocked(user(), "video",
        {"model": "wan2.2", "lane": "draft", "prompt": "x",
         "camera_presets": ["fun"]}, "Fun Camera", 90)
blocked(user(), "video",
        {**VIDEO, "speech_script": "hi", "speech_voice": "clone"},
        "reference clip", 42)
blocked(user(paid=False), "image", IMAGE,
        "image models need a payment", 7)
blocked(user(), "image",
        {"prompt": "x", "image_model": "edit_lane",
         "image_size": "1K"}, "edits one image", 7)
blocked(user(), "image",
        {"prompt": "x", "image_model": "ref_lane",
         "image_size": "1K"}, "reference picture", 7)
blocked(user(), "image", {**IMAGE, "reference_images": ["https://x"]},
        "uploaded image", 7)
blocked(user(), "image",
        {**IMAGE, "reference_images": ["data:image/png;base64,x"] * 3},
        "up to 2", 7)
blocked(user(), "image", {**IMAGE, "reference_count": 1},
        "pictures themselves", 7)
blocked(user(), "image",
        {"prompt": "x", "image_model": "adult_image",
         "image_size": "1K"}, "18 or older", 7)

# The prompt gate runs before a token can exist.
try:
    quoted(user(), "video", {**VIDEO, "prompt": "ILLEGAL"})
    check(False, "illegal agent words were quoted")
except mcp_server.ToolError:
    pass

# State blocked between quote and create: exact refusal, and
# neither MCP record is written.
server, store, creates, rates = make_server()
u = user()
out = server._quoted(u, "video", "video", VIDEO)
u["verified"] = False
try:
    server._approved_create(
        u, {"quote_token": out["quote_token"],
            "confirm_spend": True, "max_cents": 42,
            "idempotency_key": "blocked-later-1"},
        "video", "video", VIDEO)
    check(False, "blocked later state created")
except mcp_server.ToolError as exc:
    check("verify your email" in exc.detail
          and "quote moved" not in exc.detail,
          "blocked later state hid its refusal")
check(not store and not creates and not rates,
      "blocked later state wrote an MCP record or burned rate")

# Workflows and plans use the same _quoted video/image path.
server, *_ = make_server()
for args in ({"workflow": "ad", "subject": "a shoe"},
             {"workflow": "product_shot", "subject": "a shoe"}):
    _name, kind, request = mcp_server.workflow_request(args)
    out = server._quoted(user(verified=False), "workflow", kind, request)
    check(not out["spendable"] and "quote_token" not in out,
          f"workflow {kind} escaped preflight")

# Strict terms: malformed, bool, nonfinite, mismatched, unknown,
# missing account facts, and widened rails all fail closed.
svc = {"is_owner": lambda u: bool(u.get("is_owner")),
       "house_video_terms": lambda u, b, q: q.get("_terms")}
good_video = {"lane_paused": False, "ceiling_ok": True,
              "balance_debit_cents": 42,
              "payment": {"method": "balance", "charge_cents": 42}}
bad_videos = [
    None, {}, {**good_video, "lane_paused": 0},
    {**good_video, "ceiling_ok": 1},
    {**good_video, "balance_debit_cents": True},
    {**good_video, "balance_debit_cents": math.inf},
    {**good_video, "balance_debit_cents": 41},
    {**good_video, "payment": {"method": "balance"}},
    {**good_video, "payment": {"method": "mystery",
                               "charge_cents": 42}},
    {**good_video, "payment": {"method": "balance",
                               "charge_cents": 42, "extra": 1}},
    {"job_price_cents": {"draft": 1},
     "_terms": {"balance_cents": 1, "spendable": True}},
    {"job_price_cents": {"draft": -1},
     "_terms": {"balance_cents": 1, "spendable": True,
                "detail": ""}},
]
for q in bad_videos:
    check(mcp_server.video_terms(svc, user(), {}, q)["spendable"]
          is False, f"malformed video terms spendable: {q}")
check(mcp_server.video_terms(
    svc, user(), {}, {**good_video, "ceiling_ok": False})
    == {"balance_cents": 42, "spendable": False,
        "detail": "this job would pass what the account has "
                  "paid in. Top up first"},
      "ceiling video lost exact cents")
good_image = {"price_cents": 7, "paid_only": True,
              "ceiling_ok": True, "balance_ok": True}
bad_images = [
    None, {}, {**good_image, "price_cents": False},
    {**good_image, "price_cents": math.nan},
    {**good_image, "ceiling_ok": 1},
    {**good_image, "balance_ok": None},
    {k: v for k, v in good_image.items() if k != "paid_only"},
    {"price_cents": 7, "ceiling_ok": True,
     "payment": {"method": "free", "charge_cents": 0}},
    {"price_cents": 7, "ceiling_ok": True,
     "payment": {"method": "balance", "charge_cents": 6}},
    {"price_cents": 7, "ceiling_ok": True,
     "payment": {"method": "mystery"}},
]
for q in bad_images:
    check(mcp_server.image_terms(svc, user(), {}, q)["spendable"]
          is False, f"malformed image terms spendable: {q}")
check(mcp_server.image_terms(
    svc, user(is_owner=True), {},
    {**good_image, "ceiling_ok": False, "balance_ok": False})
    ["spendable"] is True, "owner shelf exemption was lost")
check(mcp_server.image_terms(
    svc, user(), {}, {**good_image,
                      "mcp_blocked_detail": "no source"})
    == {"balance_cents": 7, "spendable": False,
        "detail": "no source"}, "blocked image terms moved")

# Source pins for the reachable real validators and exclusions.
wiring = fn("_mcp_server")
for fact in ("_mcp_video_quote", "_mcp_image_quote",
             "quote_job_core(user, body)",
             "quote_image_core(user, body)",
             "_api_job_params(\n                    body, model, for_quote=False)",
             "_image_controls(body, lane_id, size, user=user",
             '"quote_video": _mcp_video_quote',
             '"quote_image": _mcp_image_quote'):
    check(fact in wiring, f"MCP wiring lost {fact}")
preflight = fn("_mcp_video_preflight") + fn("_mcp_image_preflight")
for bad in ("classify_input_images", "_rate_limited",
            "_check_video_concurrency", "attempt_auto_reload",
            "pexels", "requests."):
    check(bad not in preflight, f"quote preflight runs {bad}")

# -- audio children -----------------------------------------------------

TMP = Path(tempfile.mkdtemp(prefix="mf-audio-stale-"))
clock = [10_000.0]
jobs, wakes, claimable = {}, [], []
locks = {}


class FakeTime:
    @staticmethod
    def time():
        return clock[0]

    @staticmethod
    def sleep(seconds):
        clock[0] += seconds


ans = {
    "hashlib": hashlib, "Path": Path, "time": FakeTime,
    "jobs": jobs, "meta": {}, "FILES_DIR": TMP,
    "_now": lambda: clock[0],
    "_job_lock": lambda k: locks.setdefault(k, threading.RLock()),
    "_audio_kernel_rev": lambda: "current",
    "_note_claimable": lambda j: claimable.append(j["id"]),
    "_wake_audio_kernel": lambda: wakes.append(1),
    "data_volume": SimpleNamespace(reload=lambda: None,
                                   commit=lambda: None),
    "WORDCHECK_WAIT_SECONDS": 20,
}
for name in ("_audio_key", "_audio_child_id", "_audio_child_path",
             "_audio_source_path", "_refresh_open_audio_child",
             "_queue_audio_child", "_audio_bytes",
             "_wordcheck_result"):
    exec(fn(name), ans)

jobs["q"] = {"id": "q", "kind": "audio_stage", "status": "queued",
             "audio_rev": "old", "created_at": 1}
ans["_refresh_open_audio_child"]("q")
check(jobs["q"]["audio_rev"] == "current" and claimable == ["q"]
      and wakes, "queued child was not restamped and woken")
jobs["fresh"] = {"id": "fresh", "kind": "audio_stage",
                 "status": "running", "audio_rev": "old",
                 "created_at": 1, "claimed_at": clock[0] - 3599,
                 "claim_token_hash": "keep"}
before = copy.deepcopy(jobs["fresh"])
ans["_refresh_open_audio_child"]("fresh")
check(jobs["fresh"] == before, "fresh running child was reclaimed")
jobs["stale"] = {"id": "stale", "kind": "audio_stage",
                 "status": "running", "audio_rev": "old",
                 "created_at": 1, "claimed_at": clock[0] - 3600,
                 "claim_token_hash": "x", "error": "x",
                 "internal_error": "x", "bytes": 3,
                 "wc_fixed": True, "wc_result": {"x": 1}}
path = ans["_audio_child_path"]("stale")
path.parent.mkdir(parents=True, exist_ok=True)
path.write_bytes(b"keep")
ans["_refresh_open_audio_child"]("stale")
check(jobs["stale"]["status"] == "queued"
      and jobs["stale"]["audio_rev"] == "current"
      and jobs["stale"]["error"] is None
      and not {"claimed_at", "claim_token_hash", "internal_error",
               "wc_fixed", "wc_result"} & set(jobs["stale"])
      and path.read_bytes() == b"keep",
      "hour old child was not cleanly reclaimed")
jobs["fallback"] = {"id": "fallback", "kind": "audio_stage",
                    "status": "running",
                    "created_at": clock[0] - 3600}
ans["_refresh_open_audio_child"]("fallback")
check(jobs["fallback"]["status"] == "queued",
      "created_at fallback did not reclaim")
jobs["done"] = {"id": "done", "kind": "audio_stage",
                "status": "done", "audio_rev": "old",
                "created_at": 1, "wc_result": {"ok": 1}}
before = copy.deepcopy(jobs["done"])
check(ans["_refresh_open_audio_child"]("done") is None
      and jobs["done"] == before, "done child was touched")

# Queue rejoin refreshes under the same lock; waiter timeouts
# leave the shared child open.
payload = {"caption": "calm", "seed": 7}
child = ans["_queue_audio_child"]("bed", payload, {"id": "p"})
jobs[child["id"]]["audio_rev"] = "old"
again = ans["_queue_audio_child"]("bed", payload, {"id": "p2"})
check(again["id"] == child["id"]
      and jobs[child["id"]]["audio_rev"] == "current",
      "queue rejoin did not refresh")
try:
    ans["_audio_bytes"]("bed", payload, {"id": "p"}, 20)
    check(False, "audio waiter did not time out")
except RuntimeError:
    pass
check(jobs[child["id"]]["status"] == "queued",
      "audio waiter closed the shared child")
wc_payload = {"audio_sha": "a", "script": "hi", "voice": "v"}
try:
    ans["_wordcheck_result"]("wordcheck", wc_payload,
                             {"id": "p"}, b"wav")
    check(False, "word check waiter did not time out")
except RuntimeError:
    pass
wc_id = ans["_audio_child_id"](
    "wordcheck", ans["_audio_key"]("wordcheck", wc_payload))
check(jobs[wc_id]["status"] == "queued",
      "word check waiter closed the shared child")

# Template claim behavior: skipped presenter and voiced
# explainer children refresh; an error child still fails its job.
jobs.clear()
jobs.update({
    "voice1": {"id": "voice1", "kind": "audio_stage",
               "status": "queued", "audio_rev": "old",
               "created_at": 1},
    "voice2": {"id": "voice2", "kind": "audio_stage",
               "status": "running", "audio_rev": "old",
               "created_at": 1, "claimed_at": clock[0] - 3600},
    "voice3": {"id": "voice3", "kind": "audio_stage",
               "status": "error", "error": "no voice",
               "created_at": 1},
})
queued = [
    {"id": "t1", "kind": "template", "template": "presenter",
     "status": "queued", "created_at": 1,
     "voice_child_id": "voice1", "hf_fields": {}},
    {"id": "t2", "kind": "template", "template": "explainer",
     "status": "queued", "created_at": 2,
     "voice_child_ids": ["voice2"],
     "hf_fields": {"voice": True, "headline": "Hi",
                   "points": ""}},
    {"id": "t3", "kind": "template", "template": "presenter",
     "status": "queued", "created_at": 3,
     "voice_child_id": "voice3", "hf_fields": {}},
]
jobs.update({j["id"]: j for j in queued})
ans.update({
    "Header": lambda default="": default,
    "HTTPException": HTTPException,
    "_hf_worker_ok": lambda k: True,
    "_claim_candidates": lambda family, keep: list(queued),
    "_restore_template_generation": lambda j: None,
    "DEFAULT_SPEECH_VOICE": "af_heart",
})
exec(fn("hf_next_job"), ans)
check(ans["hf_next_job"]("k", "", "voiced-explainer-v1")
      == {"job": None}, "waiting templates were claimed")
check(jobs["voice1"]["audio_rev"] == "current"
      and jobs["voice2"]["status"] == "queued"
      and jobs["voice2"]["audio_rev"] == "current"
      and jobs["t3"]["status"] == "error",
      "template children did not refresh or error behavior moved")

if failures:
    print(f"FAIL ({len(failures)})")
    for failure in failures:
        print(" -", failure)
    sys.exit(1)
print("PASS check_mcp_preflight_audio_stale")
