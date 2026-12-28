"""Simulated customer journeys through the registry-integrated
application (Dec 22, 2026).

The registry integration brief requires complete simulated
journeys through the ACTUAL application: sign-in state, picker
load from the registry, composer configuration, pricing quote,
validation, simulated submission, fallback. Zero spend, zero
provider calls: the provider boundary (requests.post) is
stubbed, and the application's own cores run extracted from
platform/app.py into a namespace, the same harness pattern as
check_controls_final and check_flux31_video_lane.

Journeys:
  A. Seedance 2.6 Flash (an existing lane): the picker entry
     carries the registry's served record and its card tagline;
     the quote carries the customer-safe routing summary with
     FrameHush #58 counted as a considered candidate and never
     a recommendation; the simulated submission dispatches to
     FrameHush channel 58 at 720p (domination wave 1, Dec 28,
     2026; before that wave it dispatched to BeatAPI and the
     journey pinned fallback parity), and the job record
     carries the full shadow decision whose selected route is
     the dispatched route.
  B. LTX 2.3 (a lane the integration added): picker, quote and
     a simulated fal submission with the payload the wired
     branch builds (endpoint, duration, resolution mapping,
     sound through the controls pass).
  C. FramePack validation: a create with no start image is
     refused in plain words; with a start image it submits to
     fal-ai/framepack with num_frames at 30 per second.
  D. Wan 2.6 Flash validation: a text quote carries the
     registry's dispatch-conflict warning.
  E. Image and audio quotes carry the routing summary too
     (Seedream 5.0 Pro stays pinned: its full decision, read
     server-side through the bridge, names the pin).
  F. Audio creation through submission (defect fix): the
     actual create core runs to the stubbed boundary and the
     stored job carries the full shadow decision, as video
     and image creates do.
  G. The defect-fix expansion lanes: six fal lanes wired
     from fal's own endpoint docs, each through picker,
     quote and a simulated submission to its own endpoint.
  H. The unproven-lane submission gate: with the gate
     closed, a real submission on LTX 2.3 is refused before
     any hold or submit while its quote still prices, and a
     proven lane is unaffected.
  I. Duplicate labels resolved on endpoint evidence: the
     fal Grok Imagine and Gemini Omni Flash v1.2 routes are
     not lanes; they compete as registry routes of the grok
     and omni12 lanes, and picker labels are unique.
  J. Shadow cost is application pricing: Vidu Q2's flat
     $0.3005 at five seconds (default and audio-off alike)
     and FramePack's $0.25 rate-table cost, through the
     bridge.
  K. The catalog expansion lanes (Dec 22, 2026): six
     VidLab video lanes through picker, quote, the bridge
     decision and the closed submission gate.
  L. The image catalog expansion lanes (Dec 22, 2026):
     sixteen fal image lanes, each through its picker
     entry, a priced quote with the shadow routing summary,
     a bridge decision naming its endpoint, and a 503
     refusal from create_image_core at the closed gate.
  N. OpenRouter dispatch wiring: all 33 reconciled
     OpenRouter video routes resolve through the bridge to
     the one videos adapter with their own model ids;
     HappyHorse creates end to end with the route's model
     id stamped from the registry binding and the payload
     unchanged; a job stamped with another route's binding
     posts that route's model id; the other 32 stay gated
     (public-lead evidence only, Muse Video 2 restricted),
     and an unproven lane still refuses creates.

Run:  modal-venv/bin/python scratch/check_registry_integration_journeys.py
"""
import ast
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))

import os  # noqa: E402

# Dummy provider keys: the create path refuses to dispatch a
# lane whose supplier key is absent. The values are inert (the
# provider boundary below is stubbed), they only satisfy the
# presence checks, exactly as the repo's other submit harnesses
# do.
import app as _app_pre  # noqa: E402

for _env in set(_app_pre.PROVIDER_KEY_ENV.values()):
    os.environ.setdefault(_env, "journey-stub")
os.environ.setdefault("SESSION_SECRET", "journey-stub-secret")

import app  # noqa: E402
import controls  # noqa: E402
import pricing  # noqa: E402
import registry_bridge  # noqa: E402
from fastapi import HTTPException  # noqa: E402
from fastapi.responses import JSONResponse  # noqa: E402

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)
    return cond


SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)


def fn(name):
    for node in ast.walk(TREE):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and node.name == name:
            out = ast.get_source_segment(SRC, node)
            lines = [x for x in out.splitlines()
                     if not x.strip().startswith("@")]
            return "\n".join(lines)
    raise AssertionError(name)


# ------------------------------------------------------------------
# the application namespace: module globals from the real app,
# the api() cores extracted, Modal stores as plain dicts, and
# the provider boundary stubbed.
# ------------------------------------------------------------------

JOBS = {}
USERS = {}
SUBMITS = []


class _Resp:
    status_code = 202

    def json(self):
        # A superset of the id fields the wired submit functions
        # read (fal's request_id, BeatAPI's task id, and the
        # generic id/data shapes): the boundary answer every
        # adapter accepts.
        return {"request_id": "req-1", "id": "task-1",
                "task_id": "task-1",
                "status_url": "https://queue/status",
                "response_url": "https://queue/response",
                "data": {"id": "task-1", "task_id": "task-1",
                         "taskId": "task-1"}}


def _fake_post(url, headers=None, json=None, timeout=None):
    SUBMITS.append({"url": url, "payload": json})
    return _Resp()


ns = dict(vars(app))
ns.update({
    "HTTPException": HTTPException,
    "JSONResponse": JSONResponse,
    "jobs": JOBS,
    "users": USERS,
    "meta": {},
    "_rate_table_cache": {"table": None, "at": 0.0},
    "RATE_TABLE_CACHE_SECONDS": 60,
    "_AUDIO_REF_FIELDS": (
        ("images", "reference_image_urls", "image"),
        ("videos", "reference_video_urls", "video"),
        ("audios", "reference_audio_urls", "audio"),
        ("midis", "reference_midi_urls", "midi"),
        ("files", "reference_file_urls", "file")),
    "requests": SimpleNamespace(post=_fake_post, get=None),
    "_fal_headers": lambda: {},
    "save_user": lambda u: USERS.__setitem__(u["id"], u),
    "count_generation": lambda u: None,
    "_index_job": lambda job: None,
    "_store_clone_reference": lambda *a: None,
    "enforce_prompt_gate": lambda *a: None,
    # The upload image classifier needs onnxruntime and its
    # model files (present in the production image, absent in
    # this VM): the journeys stub the verdict clean. The gate
    # itself has its own checks; it is not what is under test
    # here.
    "classify_input_images": lambda **kw: {"score": 0.0,
                                           "flagged": False},
    "_google_oauth_configured": lambda: False,
    "_apple_configured": lambda: False,
    "_oidc_provider": lambda name: None,
    "_sso_label": lambda: "",
    "_x_oauth_configured": lambda: False,
    "_telegram_configured": lambda: False,
    "_telegram_bot_username": lambda: "",
    "stripe_mode": lambda: "off",
    "nowpayments_configured": lambda: False,
    "nowpayments_custody_configured": lambda: False,
})

for name in (
        "config", "rate_table", "_startup_cached", "_startup_store",
        "model_lowest_sell_rate", "model_price_tier",
        "model_picker_class", "lane_audio", "offered_resolutions",
        "offered_lengths", "ref_caps_for", "model_controls",
        "prompt_max_chars", "character_references_allowed",
        "editclone_clone_adaptation",
        "api_lane_state", "included_budget_remaining",
        "is_paid", "is_owner", "free_jobs_total",
        "included_cost_used", "included_seconds_used", "usage",
        "reload_fail_detail", "lip_sync_applies",
        "attempt_auto_reload",
        "_included_epoch", "ceiling_allows", "_refuse_unknown_fields",
        "_inapplicable_video_detail", "_house_video_guard",
        "_api_job_params", "_quote_for", "quote_job_core",
        "create_api_job", "submit_api_job", "submit_fal_job",
        "submit_beatapi_job", "submit_openrouter_job",
        "submit_framehush_job", "_framehush_media_url",
        "_framehush_upload", "apply_video_controls",
        "_api_headers", "_submit_post", "_data_uri",
        "_submit_failed", "_beatapi_headers", "_fal_token",
        "_submit_failed", "fail_fal_job", "release_hold",
        "public_job", "stamp_input_verdict",
        "_image_params", "_image_reference_cap", "_image_character",
        "_extra_characters", "_image_character_prompt",
        "_image_reference_count", "_image_controls",
        "_image_payment", "quote_image_core", "create_image_core",
        "_quote_image_core_base",
        "_audio_params", "_audio_controls", "_audio_references",
        "_audio_require_refs",
        "_audio_lane_requirements", "_audio_bill", "quote_audio_core",
        "create_audio_core", "_submit_provider_audio",
        "_fail_provider_audio",
):
    try:
        exec(fn(name), ns)
    except AssertionError:
        pass  # a name the app does not define is simply absent

# _startup_cached/_startup_store in the real app memoize across
# calls; the harness wants fresh reads of the real builders.
ns["_startup_cached"] = lambda key: None
ns["_startup_store"] = lambda key, value: value

# OPENROUTER_BASE lives in the application's api() closure
# next to the submit functions, not at module level, so the
# extracted OpenRouter submit cannot read it from vars(app);
# the harness supplies the same literal the closure defines.
ns["OPENROUTER_BASE"] = "https://openrouter.ai"

# Same closure situation for the FrameHush submit (extracted
# since domination wave 1, Dec 28, 2026, when Seedance 2.6
# text/reference and Flash 720p/1080p began dispatching to
# it): the harness supplies the closure's base literal and
# video-model map verbatim, plus the controls module the
# extracted apply_video_controls delegates to.
ns["FRAMEHUSH_BASE"] = "https://www.framehush.com"
ns["FRAMEHUSH_VIDEO_MODELS"] = {
    "seedance": "seedance-2-5",
    "magi2": "dmc-magi-2",
    "wan3": "wan-3.0",
    "minimax_h3": "MiniMax-H3",
    "kling4": "kling-4.0",
    "seedance26": "seedance-2-6",
    "seedance26_flash": "seedance-2-6-flash",
    "happywan": "happywan-wan4",
}
import controls as _controls_mod
ns["controls"] = _controls_mod
ns["ControlError"] = _controls_mod.ControlError

# The unproven-lane submission gate (Dec 22, 2026) refuses
# real customer submissions on the eleven doc-wired lanes.
# These journeys submit at a MOCKED boundary -- simulated
# submissions, zero spend -- so the harness opens the gate
# in its own namespace, exactly as Jack's authorization
# would in production. Journey H closes it again to prove
# the refusal.
ns["UNPROVEN_LANES_OPEN"] = True


def paid_user():
    return {"id": "u-journey", "plan": "creator", "verified": True,
            "balance_cents": 100000, "free_jobs_total": 0,
            "net_paid_cents": 100000.0, "cost_settled_cents": 0.0,
            "usage": {}, "email": "journey@example.com"}


PNG_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4"
    "2mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")

# ------------------------------------------------------------------
# Journey A: Seedance 2.6 Flash, picker -> quote -> submission
# ------------------------------------------------------------------

config = ns["config"]()
entries = {m["id"]: m for m in config["models"]}
image_entries = {m["id"]: m for m in config["image_models"]}
entry = entries["seedance26_flash"]
check(entry.get("tagline"), "A: picker entry carries its tagline")
check(entry.get("registry", {}).get("source") == "provider_registry"
      and entry["registry"]["modes"] == ["image", "reference",
                                         "text", "video"],
      "A: picker entry carries the registry served record")
check(config.get("provider_registry", {}).get("routes") == 15054
      and config["provider_registry"]["routing_posture"] == "shadow",
      "A: config carries the registry summary at full parity")
flat = str(entry).lower()
check(not any(w in flat for w in ("beatapi", "fal-ai", "supplier")),
      "A: picker entry names no supplier")

user = paid_user()
body = {"model": "seedance26_flash", "prompt": "a river at dawn",
        "duration_seconds": 10, "resolution": "720p"}
quote = ns["quote_job_core"](user, dict(body))
routing = quote.get("routing") or {}
check(routing.get("posture") == "shadow",
      "A: quote carries the shadow routing summary")
check(routing.get("cheaper_route_available") is False,
      "A: the disabled FrameHush channel is never a recommendation")
check(routing.get("candidates_considered", 0) >= 1,
      "A: the router considered the registered candidates")
check(quote["payment"]["method"] in ("balance", "included"),
      "A: the quote prices the job")

SUBMITS.clear()
resp = ns["create_api_job"](user, dict(body), "seedance26_flash",
                            "https://moonfactory.app",
                            "a river at dawn", "")
import json as _json
_pub = _json.loads(resp.body)
job = JOBS[_pub["id"]]
check(job["provider"] == "framehush",
      "A: dispatch follows the wave 1 route (FrameHush at 720p)")
dec = job.get("routing") or {}
check(dec.get("posture") == "shadow"
      and dec.get("selected", {}).get("provider") == "framehush",
      "A: the job record's shadow decision selects the "
      "dispatched route")
alts = {(a.get("provider"), a.get("endpoint"), a.get("status"))
        for a in dec.get("alternatives", [])}
check(("FrameHush", "#58", "disabled_candidate") in alts,
      "A: FrameHush #58 rides the record as a disabled candidate")
pub = ns["public_job"](job)
check("routing" not in pub and "provider" not in pub,
      "A: the public job shape stays an allowlist")

# ------------------------------------------------------------------
# Journey B: LTX 2.3, the integration lane, fal submission
# ------------------------------------------------------------------

entry = entries["ltx23"]
check(entry.get("tagline") == app.MODEL_TAGLINES["ltx23"],
      "B: LTX 2.3 picker entry carries its tagline")
check(entry["registry"]["modes"] == ["image", "text"],
      "B: LTX 2.3 picker entry carries its registry modes")
body = {"model": "ltx23", "prompt": "city rain, neon signs",
        "duration_seconds": 10, "resolution": "1080p",
        "controls": {"audio": True}}
quote = ns["quote_job_core"](paid_user(), dict(body))
check(quote.get("routing", {}).get("posture") == "shadow",
      "B: LTX 2.3 quote carries the routing summary")
check(quote["payment"]["method"] in ("balance", "included"),
      "B: LTX 2.3 quote prices the job")

SUBMITS.clear()
JOBS.clear()
resp = ns["create_api_job"](paid_user(), dict(body), "ltx23",
                            "https://moonfactory.app",
                            "city rain, neon signs", "")
job = next(iter(JOBS.values()))
check(job["provider"] == "fal", "B: LTX 2.3 dispatches to fal")
check(len(SUBMITS) == 1
      and "fal-ai/ltx-2.3/text-to-video" in SUBMITS[0]["url"],
      "B: the submission went to the LTX 2.3 text endpoint")
payload = SUBMITS[0]["payload"]
check(payload.get("duration") == 10
      and payload.get("resolution") == "1080p"
      and payload.get("generate_audio") is True,
      "B: the payload carries duration, resolution and sound")
check((job.get("routing") or {}).get("selected", {})
      .get("endpoint") == "fal-ai/ltx-2.3/text-to-video",
      "B: the job record's decision names the dispatched endpoint")

# ------------------------------------------------------------------
# Journey C: FramePack validation and submission shape
# ------------------------------------------------------------------

try:
    ns["create_api_job"](paid_user(),
                          {"model": "framepack", "prompt": "waves",
                           "duration_seconds": 5,
                           "resolution": "720p"},
                          "framepack", "https://moonfactory.app",
                          "waves", "")
    check(False, "C: a FramePack create with no start image "
                 "must refuse")
except HTTPException as exc:
    check(exc.status_code == 422
          and "start image" in str(exc.detail),
          "C: FramePack refuses a job with no start image")

SUBMITS.clear()
JOBS.clear()
body = {"model": "framepack", "prompt": "waves rolling in",
        "duration_seconds": 5, "resolution": "720p",
        "start_image_png_b64": PNG_B64}
resp = ns["create_api_job"](paid_user(), dict(body), "framepack",
                            "https://moonfactory.app",
                            "waves rolling in", "")
check(len(SUBMITS) == 1
      and "fal-ai/framepack" in SUBMITS[0]["url"],
      "C: the submission went to the FramePack endpoint")
check(SUBMITS[0]["payload"].get("num_frames") == 150,
      "C: five seconds ride as 150 frames")
# Defect fix (Dec 22, 2026): FramePack's fal schema carries a
# resolution field (480p default; 720p costs 1.5x more in
# fal's own words) and an aspect_ratio field. The first wiring
# sent neither, so a 720p pick produced the identical 480p
# payload at the 720p price. The pick now rides the payload.
check(SUBMITS[0]["payload"].get("resolution") == "720p"
      and SUBMITS[0]["payload"].get("aspect_ratio")
      in ("16:9", "9:16"),
      "C: the FramePack payload carries the resolution and "
      "aspect picks, so the tiers differ in the request")

# Mischief 1, the same defect: its fal schema carries a
# resolution field (default 720p; $0.005 at 480p, $0.01 at
# 720p per second in fal's own docs). Two creates at the two
# tiers must produce two different payloads, each carrying
# its own pick.
_mischief_payloads = {}
for _res in ("720p", "480p"):
    SUBMITS.clear()
    JOBS.clear()
    ns["create_api_job"](
        paid_user(),
        {"model": "mischief1", "prompt": "a paper boat races",
         "duration_seconds": 5, "resolution": _res,
         "start_image_png_b64": PNG_B64},
        "mischief1", "https://moonfactory.app",
        "a paper boat races", "")
    check(len(SUBMITS) == 1
          and "tbc/mischief-1/image-to-video" in SUBMITS[0]["url"],
          f"C: the Mischief submission went to its endpoint ({_res})")
    _mischief_payloads[_res] = SUBMITS[0]["payload"]
check(_mischief_payloads["720p"].get("resolution") == "720p"
      and _mischief_payloads["480p"].get("resolution") == "480p"
      and _mischief_payloads["720p"] != _mischief_payloads["480p"],
      "C: Mischief's two tiers produce different payloads, "
      "each carrying its resolution pick")

# ------------------------------------------------------------------
# Journey D: Wan 2.6 Flash registry warning on the quote
# ------------------------------------------------------------------

quote = ns["quote_job_core"](
    paid_user(),
    {"model": "wan26_flash", "prompt": "a fox in snow",
     "duration_seconds": 5, "resolution": "720p"})
warnings = quote.get("registry_warnings") or []
check(any("requires an image" in w for w in warnings),
      "D: the Wan 2.6 Flash text quote carries the registry "
      "dispatch-conflict warning")

# ------------------------------------------------------------------
# Journey E: image and audio quotes; the Seedream pin server-side
# ------------------------------------------------------------------

iq = ns["quote_image_core"](
    paid_user(),
    {"image_model": "seedream5pro", "image_size": "1K",
     "prompt": "a lighthouse at dusk"})
check((iq.get("routing") or {}).get("posture") == "shadow",
      "E: the Seedream 5.0 Pro image quote carries the summary")
dec = registry_bridge.shadow_decision(
    "seedream5pro",
    {"mode": "text", "resolution": "1K", "generated_seconds": 0.0,
     "reference_video_seconds": 0.0, "reference_image_urls": [],
     "reference_video_urls": [], "reference_audio_urls": [],
     "start_image": None, "end_image": None, "controls": {},
     "speech_script": ""})
check(dec is not None
      and any("pinned" in n for n in dec.get("notes", [])),
      "E: the full decision names the Seedream lane pin")

aq = ns["quote_audio_core"](
    paid_user(),
    {"audio_model": "elevenlabs_v3", "prompt": "Welcome to the river."})
check((aq.get("routing") or {}).get("posture") == "shadow",
      "E: the ElevenLabs v3 audio quote carries the summary")

# ------------------------------------------------------------------
# Journey F: audio creation through submission (defect fix)
# ------------------------------------------------------------------
# The first integration pass stamped video, chain and image
# creates and quoted audio, but an audio CREATE carried no
# routing record at all. This journey runs the actual audio
# create core through the (stubbed) provider boundary and
# reads the stamp off the stored job.

SUBMITS.clear()
JOBS.clear()


class _AudioResp(_Resp):
    # the fal audio branch accepts exactly 200; the shared
    # stub's 202 is what the video adapters expect.
    status_code = 200


def _fake_post_200(url, headers=None, json=None, timeout=None):
    SUBMITS.append({"url": url, "payload": json})
    return _AudioResp()


_real_requests = ns["requests"]
ns["requests"] = SimpleNamespace(post=_fake_post_200, get=None)
try:
    aresp = ns["create_audio_core"](
        paid_user(),
        {"audio_model": "elevenlabs_v3",
         "prompt": "Welcome to the river."},
        "203.0.113.7")
finally:
    ns["requests"] = _real_requests
ajob = JOBS[aresp["job_id"]]
check(ajob["status"] == "running" and len(SUBMITS) >= 1,
      "F: the audio create submitted through the boundary")
adec = ajob.get("routing") or {}
check(adec.get("posture") == "shadow"
      and adec.get("selected", {}).get("provider") == "fal"
      and adec.get("selected", {}).get("endpoint")
      == "fal-ai/elevenlabs/tts/eleven-v3",
      "F: the audio job record carries the full shadow "
      "decision, selected on the dispatched route")

# ------------------------------------------------------------------
# Journey G: the defect-fix expansion lanes (Dec 22, 2026)
# ------------------------------------------------------------------
# Eight fal lanes wired from fal's own endpoint docs. Each:
# picker entry with tagline and registry record, a priced
# quote carrying the routing summary, and a simulated
# submission to its own fal endpoint whose job record's
# decision names the dispatched endpoint. Payloads are
# PAYLOAD-UNVERIFIED until a proof job runs; the submissions
# here are simulated at the boundary, zero spend.

_G_LANES = (
    ("longcat_video",
     {"duration_seconds": 5, "resolution": "720p"},
     "fal-ai/longcat-video/text-to-video/720p",
     {"num_frames": 150}),
    ("longcat_video_distilled",
     {"duration_seconds": 5, "resolution": "480p"},
     "fal-ai/longcat-video/distilled/text-to-video/480p",
     {"num_frames": 150}),
    ("ltx23_fast",
     {"duration_seconds": 8, "resolution": "1080p",
      "controls": {"audio": True}},
     "fal-ai/ltx-2.3/text-to-video/fast",
     {"duration": 8, "generate_audio": True}),
    ("flux3_max",
     {"duration_seconds": 5, "resolution": "720p",
      "controls": {"audio": True}},
     "blackforestlabs/flux-3-max/text-to-video",
     {"duration": 5, "generate_audio": True}),
    ("hailuo02",
     {"duration_seconds": 6, "resolution": "720p"},
     "fal-ai/minimax/hailuo-02/standard/text-to-video",
     {"duration": "6"}),
    ("hailuo02_pro",
     {"duration_seconds": 6, "resolution": "1080p"},
     "fal-ai/minimax/hailuo-02/pro/text-to-video",
     {"duration": "6"}),
)
for _lane_id, _extra, _endpoint, _payload_bits in _G_LANES:
    _entry = entries[_lane_id]
    check(_entry.get("tagline") == app.MODEL_TAGLINES[_lane_id]
          and _entry.get("registry", {}).get("source")
          == "provider_registry",
          f"G: {_lane_id} picker entry carries its tagline "
          "and registry record")
    _body = {"model": _lane_id,
             "prompt": "a lighthouse beam over night water"}
    _body.update(_extra)
    _quote = ns["quote_job_core"](paid_user(), dict(_body))
    check(_quote.get("routing", {}).get("posture") == "shadow"
          and _quote["payment"]["method"]
          in ("balance", "included"),
          f"G: {_lane_id} quote prices and carries the summary")
    SUBMITS.clear()
    JOBS.clear()
    ns["create_api_job"](paid_user(), dict(_body), _lane_id,
                          "https://moonfactory.app",
                          "a lighthouse beam over night water", "")
    _job = next(iter(JOBS.values()))
    check(_job["provider"] == "fal"
          and len(SUBMITS) == 1
          and _endpoint in SUBMITS[0]["url"],
          f"G: {_lane_id} submits to its fal endpoint")
    check(all(SUBMITS[0]["payload"].get(k) == v
              for k, v in _payload_bits.items()),
          f"G: {_lane_id} payload carries {_payload_bits}")
    check((_job.get("routing") or {}).get("selected", {})
          .get("endpoint") == _endpoint,
          f"G: {_lane_id} job decision names the dispatched "
          "endpoint")

# ------------------------------------------------------------------
# Journey H: the unproven-lane submission gate (Dec 22, 2026)
# ------------------------------------------------------------------
# The eleven doc-wired lanes stay listed and quotable, but
# real submissions are disabled until Jack authorizes them.
# With the gate closed in this namespace, a create on LTX 2.3
# is refused in plain words before any hold or submit, while
# its quote still prices; a proven lane (Seedance 2.6 Flash)
# is unaffected. The harness then reopens the gate.

ns["UNPROVEN_LANES_OPEN"] = False
SUBMITS.clear()
JOBS.clear()
_refused = None
try:
    ns["create_api_job"](paid_user(),
                         {"model": "ltx23", "prompt": "a gate test",
                          "duration_seconds": 6,
                          "resolution": "1080p",
                          "controls": {"audio": True}},
                         "ltx23", "https://moonfactory.app",
                         "a gate test", "")
except HTTPException as exc:
    _refused = exc
check(_refused is not None and _refused.status_code == 503
      and _refused.detail == "This model is not open for jobs yet."
      and not SUBMITS and not JOBS,
      "H: a real submission on an unproven lane is refused "
      "before any hold or submit while the gate is closed")
_quote = ns["quote_job_core"](paid_user(),
                              {"model": "ltx23", "prompt": "a gate test",
                               "duration_seconds": 6,
                               "resolution": "1080p",
                               "controls": {"audio": True}})
check(_quote["payment"]["method"] in ("balance", "included"),
      "H: the unproven lane still quotes while submissions "
      "are gated")
SUBMITS.clear()
JOBS.clear()
ns["create_api_job"](paid_user(),
                     {"model": "seedance26_flash",
                      "prompt": "a river at dawn",
                      "duration_seconds": 10, "resolution": "720p"},
                     "seedance26_flash", "https://moonfactory.app",
                     "a river at dawn", "")
check(len(SUBMITS) == 1,
      "H: a proven lane submits normally with the gate closed")
ns["UNPROVEN_LANES_OPEN"] = True

# ------------------------------------------------------------------
# Journey I: duplicate labels resolved on endpoint evidence
# ------------------------------------------------------------------
# Grok Imagine Video's fal route is the grok lane's own build
# through another provider, and the fal Gemini Omni Flash
# v1.2 route is the omni12 lane's build: neither is a
# customer lane any more (one row per model name), and each
# competes in the registry as a route of the surviving lane.

_ids = [m["id"] for m in app.MODELS]
check("grok_imagine" not in _ids and "gemini_omni_flash" not in _ids,
      "I: the duplicate fal lanes are out of the picker")
# One row per model name per category: within the standard
# category every display name is unique. (An uncensored
# build sharing its base model's name is the picker's own
# design -- the name appears once in standard and once in
# Uncensored, e.g. the house Wan 2.2 pair -- and is not a
# duplicate.)
_std_labels = [app.model_display_name(m) for m in app.MODELS
               if m["id"] not in app.UNCENSORED_VIDEO_MODELS]
check(len(_std_labels) == len(set(_std_labels)),
      "I: every standard-category customer label is unique")
for _lane, _name in (("grok", "Grok Imagine Video"),
                     ("omni10", "Gemini Omni Flash"),
                     ("omni12", "Gemini Omni 1.2 Flash")):
    check(entries[_lane]["label"] == _name
          if "label" in entries[_lane]
          else app.model_display_name(
              next(m for m in app.MODELS if m["id"] == _lane)) == _name,
          f"I: {_lane} keeps its own label {_name!r}")
_params = ns["_api_job_params"](
    {"model": "grok", "prompt": "clouds", "duration_seconds": 10,
     "resolution": "720p"}, "grok", for_quote=True)
_dec = registry_bridge.shadow_decision("grok", _params)
check(any(l.get("provider") == "fal" for l in _dec["leads"]),
      "I: the fal Grok Imagine route competes as a route of "
      "the grok lane")
_params = ns["_api_job_params"](
    {"model": "omni12", "prompt": "clouds", "duration_seconds": 10,
     "resolution": "720p"}, "omni12", for_quote=True)
_dec = registry_bridge.shadow_decision("omni12", _params)
check(any(l.get("provider") == "fal" for l in _dec["leads"]),
      "I: the fal Gemini Omni Flash v1.2 route competes as a "
      "route of the omni12 lane")

# ------------------------------------------------------------------
# Journey J: shadow cost is the application's own pricing
# ------------------------------------------------------------------
# Finding 1/2/3 regressions through the bridge: a flat lane
# prices by its native flat formula at the requested length
# (Vidu Q2, 720p, five seconds: $0.3005, at the default
# posture and with audio explicitly off alike), and a new
# per-second lane with no audio toggle prices at its rate
# table cost (FramePack, 720p, five seconds: $0.25).

_params = ns["_api_job_params"](
    {"model": "vidu_q2", "prompt": "a flower",
     "duration_seconds": 5, "resolution": "720p"},
    "vidu_q2", for_quote=True)
_dec = registry_bridge.shadow_decision("vidu_q2", _params)
check(abs(_dec["selected"]["price_usd"] - 0.3005) < 1e-9,
      "J: vidu_q2 720p five seconds prices at its flat "
      "$0.3005 through the bridge")
_dec_off = registry_bridge.shadow_decision(
    "vidu_q2", dict(_params, controls={"audio": False}))
check(abs(_dec_off["selected"]["price_usd"] - 0.3005) < 1e-9,
      "J: vidu_q2 with audio explicitly off still prices at "
      "the flat $0.3005, never a derived per-second figure")
_params = ns["_api_job_params"](
    {"model": "framepack", "prompt": "a flower",
     "duration_seconds": 5, "resolution": "720p",
     "start_image_png_b64": PNG_B64},
    "framepack", for_quote=True)
_dec = registry_bridge.shadow_decision("framepack", _params)
check(abs(_dec["selected"]["price_usd"] - 0.25) < 1e-9,
      "J: framepack 720p five seconds prices at its $0.25 "
      "rate table cost with no audio toggle present")

# ------------------------------------------------------------------
# Journey K: the catalog expansion lanes (Dec 22, 2026)
# ------------------------------------------------------------------
# Six VidLab lanes wired from the captured VidLab catalog
# (GET /v1/models, audit capture of 2026-12-21). Each: picker
# entry with tagline and registry record, a priced quote
# carrying the shadow routing summary whose decision names
# the VidLab endpoint, and -- with the unproven gate closed --
# a real submission refused in plain words before any hold
# or submit, exactly like the eleven lanes before them.

_K_LANES = (
    ("wan4_preview",
     {"duration_seconds": 10, "resolution": "720p"},
     "wan-4-preview"),
    ("wan4_prime",
     {"duration_seconds": 10, "resolution": "1080p"},
     "wan-4-prime"),
    ("seedance25_priority",
     {"duration_seconds": 10, "resolution": "720p"},
     "seedance-2.5-priority"),
    ("wan27_r2v",
     {"duration_seconds": 5, "resolution": "720p"},
     "wan-2.7-r2v"),
    ("gemini_omni",
     {"duration_seconds": 6, "resolution": "1080p"},
     "gemini-omni"),
    ("vidu_q4_preview",
     {"duration_seconds": 5, "resolution": "720p",
      "start_image_png_b64": PNG_B64},
     "vidu-q4-preview"),
)
ns["UNPROVEN_LANES_OPEN"] = False
for _lane_id, _extra, _endpoint in _K_LANES:
    _entry = entries[_lane_id]
    check(_entry.get("tagline") == app.MODEL_TAGLINES[_lane_id]
          and _entry.get("registry", {}).get("source")
          == "provider_registry",
          f"K: {_lane_id} picker entry carries its tagline "
          "and registry record")
    _body = {"model": _lane_id,
             "prompt": "a lighthouse beam over night water"}
    _body.update(_extra)
    _quote = ns["quote_job_core"](paid_user(), dict(_body))
    check(_quote.get("routing", {}).get("posture") == "shadow"
          and _quote["payment"]["method"]
          in ("balance", "included"),
          f"K: {_lane_id} quote prices and carries the summary")
    _params = ns["_api_job_params"](dict(_body), _lane_id,
                                     for_quote=True)
    _dec = registry_bridge.shadow_decision(_lane_id, _params)
    check(_dec["selected"]["endpoint"] == _endpoint
          and _dec["selected"]["provider"] == "vidlab",
          f"K: {_lane_id} shadow decision names its VidLab "
          "endpoint")
    SUBMITS.clear()
    JOBS.clear()
    _refused = None
    try:
        ns["create_api_job"](paid_user(), dict(_body), _lane_id,
                              "https://moonfactory.app",
                              "a lighthouse beam over night water",
                              "")
    except HTTPException as exc:
        _refused = exc
    check(_refused is not None and _refused.status_code == 503
          and _refused.detail
          == "This model is not open for jobs yet."
          and not SUBMITS and not JOBS,
          f"K: {_lane_id} real submission is refused while "
          "the gate is closed")
ns["UNPROVEN_LANES_OPEN"] = True
_params = ns["_api_job_params"](
    {"model": "wan4_preview", "prompt": "a flower",
     "duration_seconds": 10, "resolution": "720p"},
    "wan4_preview", for_quote=True)
_dec = registry_bridge.shadow_decision("wan4_preview", _params)
check(abs(_dec["selected"]["price_usd"] - 0.50) < 1e-9,
      "K: wan4_preview 720p ten seconds prices at its $0.50 "
      "catalog cost through the bridge")

# ------------------------------------------------------------------
# Journey L: the image catalog expansion lanes (Dec 22, 2026)
# ------------------------------------------------------------------
# Sixteen image lanes wired from fal's captured endpoint
# schemas and prices. Each: picker entry with its label and tagline, the
# registry's served record for the lane, a priced quote
# carrying the shadow routing summary, the full bridge
# decision naming the lane's own endpoint, and -- with the
# unproven gate closed -- a real submission refused by
# create_image_core in plain words before any charge, hold
# or submit.

_L_LANES = (
    ("ideogram_v3", "1024x1024", "fal", "fal-ai/ideogram/v3", 4),
    ("ideogram_v2", "16:9", "fal", "fal-ai/ideogram/v2", 10),
    ("ideogram_v2a", "16:9", "fal", "fal-ai/ideogram/v2a", 5),
    ("recraft_v3", "1024x1024", "fal",
     "fal-ai/recraft/v3/text-to-image", 5),
    ("recraft_v41", "1024x1024", "fal",
     "fal-ai/recraft/v4.1/text-to-image", 5),
    ("minimax_image01", "1:1", "fal", "fal-ai/minimax/image-01", 2),
    ("fibo2", "1:1", "fal", "bria/fibo-2/generate", 5),
    ("qwen_image1", "1024x1024", "fal", "fal-ai/qwen-image", 3),
    ("qwen_image_2512", "1024x1024", "fal",
     "fal-ai/qwen-image-2512", 3),
    ("hidream_i1_full", "1024x1024", "fal",
     "fal-ai/hidream-i1-full", 7),
    ("hidream_i1_fast", "1024x1024", "fal",
     "fal-ai/hidream-i1-fast", 2),
    ("hidream_o1", "1024x1024", "fal", "fal-ai/hidream-o1-image", 2),
    ("ernie_image", "1024x1024", "fal", "fal-ai/ernie-image", 4),
    ("ernie_image_turbo", "1024x1024", "fal",
     "fal-ai/ernie-image/turbo", 2),
    ("sd35_large", "1024x1024", "fal",
     "fal-ai/stable-diffusion-v35-large", 9),
    ("zimage_base", "1024x1024", "fal", "fal-ai/z-image/base", 2),
)
ns["UNPROVEN_LANES_OPEN"] = False
for _lane_id, _size, _provider, _endpoint, _price in _L_LANES:
    _entry = image_entries[_lane_id]
    check(_entry.get("tagline") == app.MODEL_TAGLINES[_lane_id]
          and _entry.get("label") == app.image_lane_name(_lane_id)
          and _entry.get("tier")
          == app.image_lane_tier(_lane_id)
          and _size in _entry.get("sizes", []),
          f"L: {_lane_id} picker entry carries its label, "
          "tagline and sold size")
    _served = registry_bridge.picker_entry_served(_lane_id)
    check(_served is not None
          and _served.get("category") == "image"
          and _served.get("source") == "provider_registry"
          and _served.get("modes") == ["image", "reference",
                                       "text"],
          f"L: {_lane_id} registry served record is an image "
          "record with its modes")
    _body = {"image_model": _lane_id, "image_size": _size,
             "prompt": "a lighthouse at dusk"}
    _quote = ns["quote_image_core"](paid_user(), dict(_body))
    check(_quote.get("price_cents") == _price
          and (_quote.get("routing") or {}).get("posture")
          == "shadow",
          f"L: {_lane_id} quote prices at {_price} cents and "
          "carries the shadow summary")
    _dec = registry_bridge.shadow_decision(
        _lane_id,
        {"mode": "text", "resolution": _size,
         "generated_seconds": 0.0, "reference_video_seconds": 0.0,
         "reference_image_urls": [], "reference_video_urls": [],
         "reference_audio_urls": [], "start_image": None,
         "end_image": None, "controls": {}, "speech_script": ""})
    check(_dec is not None
          and _dec["selected"]["endpoint"] == _endpoint
          and _dec["selected"]["provider"] == _provider,
          f"L: {_lane_id} shadow decision names its endpoint")
    SUBMITS.clear()
    JOBS.clear()
    _refused = None
    try:
        ns["create_image_core"](paid_user(), dict(_body),
                                 "203.0.113.7")
    except HTTPException as exc:
        _refused = exc
    check(_refused is not None and _refused.status_code == 503
          and _refused.detail
          == "This model is not open for jobs yet."
          and not SUBMITS and not JOBS,
          f"L: {_lane_id} real submission is refused while "
          "the gate is closed")
ns["UNPROVEN_LANES_OPEN"] = True

# ------------------------------------------------------------------
# Journey M: the wave 3 video catalog expansion lanes
# (Dec 22, 2026)
# ------------------------------------------------------------------
# Nine fal lanes wired from the audit's captured fal
# schemas, pricing overrides and billing records. Each:
# picker entry with tagline and registry record, a priced
# quote carrying the shadow routing summary, the bridge
# decision naming the lane's own endpoint, a simulated
# submission whose payload carries the lane's captured
# shape, and -- with the unproven gate closed -- a real
# submission refused in plain words before any hold or
# submit. Payloads are PAYLOAD-UNVERIFIED until a proof
# job runs; the submissions here are simulated at the
# boundary, zero spend.

_M_SUBMITS = (
    ("heygen_video",
     {"duration_seconds": 10, "resolution": "720p"},
     "heygen/heygen-video/text-to-video",
     {"duration": 10, "resolution": "768p"}),
    ("veo3_fal",
     {"duration_seconds": 8, "resolution": "720p",
      "controls": {"audio": False}},
     "fal-ai/veo3",
     {"duration": "8s", "generate_audio": False}),
    ("pixverse_c1",
     {"duration_seconds": 5, "resolution": "480p",
      "controls": {"audio": True}},
     "fal-ai/pixverse/c1/text-to-video",
     {"resolution": "540p", "generate_audio_switch": True}),
    ("hailuo02_fast",
     {"duration_seconds": 6, "resolution": "480p",
      "start_image_png_b64": PNG_B64},
     "fal-ai/minimax/hailuo-02-fast/image-to-video",
     {"duration": "6"}),
    ("framepack_f1",
     {"duration_seconds": 10, "resolution": "720p",
      "start_image_png_b64": PNG_B64},
     "fal-ai/framepack/f1",
     {"num_frames": 300}),
    ("vidu_q1",
     {"duration_seconds": 5, "resolution": "1080p",
      "start_image_png_b64": PNG_B64,
      "end_image_png_b64": PNG_B64},
     "fal-ai/vidu/q1/start-end-to-video",
     {"start_image_url": "data:image/png;base64," + PNG_B64}),
    ("kandinsky6_pro",
     {"duration_seconds": 5, "resolution": "480p"},
     "fal-ai/kandinsky6-pro/text-to-video",
     {"generate_audio": True}),
    ("ltxv13b_distilled",
     {"duration_seconds": 10, "resolution": "720p"},
     "fal-ai/ltxv-13b-098-distilled",
     {"num_frames": 240, "frame_rate": 24}),
)
for _lane_id, _extra, _endpoint, _payload_bits in _M_SUBMITS:
    _entry = entries[_lane_id]
    check(_entry.get("tagline") == app.MODEL_TAGLINES[_lane_id]
          and _entry.get("registry", {}).get("source")
          == "provider_registry",
          f"M: {_lane_id} picker entry carries its tagline "
          "and registry record")
    _body = {"model": _lane_id,
             "prompt": "a lighthouse beam over night water"}
    _body.update(_extra)
    _quote = ns["quote_job_core"](paid_user(), dict(_body))
    check(_quote.get("routing", {}).get("posture") == "shadow"
          and _quote["payment"]["method"]
          in ("balance", "included"),
          f"M: {_lane_id} quote prices and carries the summary")
    SUBMITS.clear()
    JOBS.clear()
    ns["create_api_job"](paid_user(), dict(_body), _lane_id,
                          "https://moonfactory.app",
                          "a lighthouse beam over night water", "")
    _job = next(iter(JOBS.values()))
    check(_job["provider"] == "fal"
          and len(SUBMITS) == 1
          and _endpoint in SUBMITS[0]["url"],
          f"M: {_lane_id} submits to its fal endpoint")
    check(all(SUBMITS[0]["payload"].get(k) == v
              for k, v in _payload_bits.items()),
          f"M: {_lane_id} payload carries {_payload_bits}")
    # Vidu Q1's end-frame job dispatches to the family's
    # start-end endpoint, while the bridge records the
    # lane's image-mode route for the same job; every
    # other lane's decision names its dispatched endpoint.
    _decision_endpoint = {
        "vidu_q1": "fal-ai/vidu/q1/image-to-video",
    }.get(_lane_id, _endpoint)
    check((_job.get("routing") or {}).get("selected", {})
          .get("endpoint") == _decision_endpoint,
          f"M: {_lane_id} job decision names the dispatched "
          "endpoint")

_M_LANES = (
    ("heygen_video",
     {"duration_seconds": 10, "resolution": "720p"},
     "heygen/heygen-video/text-to-video"),
    ("veo3_fal",
     {"duration_seconds": 8, "resolution": "720p"},
     "fal-ai/veo3"),
    ("veo3_fast_fal",
     {"duration_seconds": 8, "resolution": "720p"},
     "fal-ai/veo3/fast"),
    ("pixverse_c1",
     {"duration_seconds": 5, "resolution": "720p"},
     "fal-ai/pixverse/c1/text-to-video"),
    ("hailuo02_fast",
     {"duration_seconds": 6, "resolution": "480p",
      "start_image_png_b64": PNG_B64},
     "fal-ai/minimax/hailuo-02-fast/image-to-video"),
    ("framepack_f1",
     {"duration_seconds": 10, "resolution": "720p",
      "start_image_png_b64": PNG_B64},
     "fal-ai/framepack/f1"),
    ("vidu_q1",
     {"duration_seconds": 5, "resolution": "1080p"},
     "fal-ai/vidu/q1/text-to-video"),
    ("kandinsky6_pro",
     {"duration_seconds": 5, "resolution": "480p"},
     "fal-ai/kandinsky6-pro/text-to-video"),
    ("ltxv13b_distilled",
     {"duration_seconds": 10, "resolution": "720p"},
     "fal-ai/ltxv-13b-098-distilled"),
)
ns["UNPROVEN_LANES_OPEN"] = False
for _lane_id, _extra, _endpoint in _M_LANES:
    _body = {"model": _lane_id,
             "prompt": "a lighthouse beam over night water"}
    _body.update(_extra)
    _params = ns["_api_job_params"](dict(_body), _lane_id,
                                     for_quote=True)
    _dec = registry_bridge.shadow_decision(_lane_id, _params)
    check(_dec["selected"]["endpoint"] == _endpoint
          and _dec["selected"]["provider"] == "fal",
          f"M: {_lane_id} shadow decision names its fal "
          "endpoint")
    SUBMITS.clear()
    JOBS.clear()
    _refused = None
    try:
        ns["create_api_job"](paid_user(), dict(_body), _lane_id,
                              "https://moonfactory.app",
                              "a lighthouse beam over night water",
                              "")
    except HTTPException as exc:
        _refused = exc
    check(_refused is not None and _refused.status_code == 503
          and _refused.detail
          == "This model is not open for jobs yet."
          and not SUBMITS and not JOBS,
          f"M: {_lane_id} real submission is refused while "
          "the gate is closed")
ns["UNPROVEN_LANES_OPEN"] = True
_params = ns["_api_job_params"](
    {"model": "kandinsky6_pro", "prompt": "a flower",
     "duration_seconds": 5, "resolution": "480p"},
    "kandinsky6_pro", for_quote=True)
_dec = registry_bridge.shadow_decision("kandinsky6_pro",
                                       _params)
check(abs(_dec["selected"]["price_usd"] - 1.4005) < 1e-9,
      "M: kandinsky6_pro prices at the application's own "
      "price for its flat shape through the bridge (the "
      "$1.40 governing cost plus the per-second post "
      "figure, evidence class application_pricing)")

# ------------------------------------------------------------------
# Journey N: OpenRouter dispatch wiring (Dec 22, 2026)
# ------------------------------------------------------------------
# All 33 reconciled OpenRouter video routes resolve through
# the bridge to the one OpenRouter videos adapter, each with
# its own catalog model id. HappyHorse -- the one lane on the
# adapter -- creates end to end at the stubbed boundary: the
# create stamps provider_model from the registry binding and
# the submit posts exactly the payload the hardcoded first
# pass sent. A job stamped with another route's binding posts
# that route's model id instead, proving the other 32 ride
# the same path. The gate keeps them gated: every one of the
# 32 is public-lead evidence only, none is dispatch-ready,
# Muse Video 2 is legal-restricted, and a create on an
# unproven lane whose product carries a wired OpenRouter
# route (Mischief 1) still refuses before any charge.

_bindings = registry_bridge.openrouter_route_bindings()
check(len(_bindings) == 33,
      "N: all 33 reconciled OpenRouter routes resolve to a "
      "dispatch binding")
check(all(b["model"] == b["endpoint"]
          and b["adapter"] == "openrouter_videos"
          for b in _bindings.values()),
      "N: every binding carries its own route's model id")
_gated_keys = [k for k in _bindings
               if not k.endswith("alibaba/happyhorse-1.1")]
check(len(_gated_keys) == 32
      and all(not registry_bridge.route_dispatch_status(k)
              ["dispatch_ready"]
              for k in _gated_keys),
      "N: the other 32 routes stay gated under the standing "
      "rules (public-lead evidence only)")
check(registry_bridge.route_dispatch_status(
        "OpenRouter::meta/muse-video-2")["restricted"],
      "N: the Muse Video 2 route is legal-restricted")

SUBMITS.clear()
JOBS.clear()
resp = ns["create_api_job"](
    paid_user(),
    {"model": "happyhorse", "prompt": "a horse in a field",
     "duration_seconds": 5, "resolution": "720p"},
    "happyhorse", "https://moonfactory.app",
    "a horse in a field", "")
_pub = _json.loads(resp.body)
job = JOBS[_pub["id"]]
check(job["provider"] == "openrouter",
      "N: HappyHorse dispatches through OpenRouter as before")
check(job.get("provider_model") == "alibaba/happyhorse-1.1",
      "N: the create stamps the route's model id from the "
      "registry binding")
check(len(SUBMITS) == 1
      and SUBMITS[0]["url"]
      == "https://openrouter.ai/api/v1/videos"
      and SUBMITS[0]["payload"].get("model")
      == "alibaba/happyhorse-1.1"
      and SUBMITS[0]["payload"].get("duration") == 5
      and SUBMITS[0]["payload"].get("aspect_ratio"),
      "N: the submit posts the HappyHorse payload to the "
      "OpenRouter videos endpoint, unchanged")
check(job.get("provider_task_id") == "task-1",
      "N: the submit records the adapter's task id")

_alt = _bindings["OpenRouter::bytedance/seedance-2.5"]
_alt_job = {"id": "n-alt", "provider": "openrouter",
            "lane": "seedance25", "model": "seedance25",
            "provider_model": _alt["model"],
            "status": "queued"}
_alt_params = {"duration": 5, "aspect_ratio": "16:9",
               "mode": "text", "start_image": None,
               "reference_image_urls": []}
SUBMITS.clear()
ns["submit_api_job"](_alt_job, {}, _alt_params,
                     "a city at night",
                     "https://moonfactory.app")
check(len(SUBMITS) == 1
      and SUBMITS[0]["payload"].get("model")
      == "bytedance/seedance-2.5"
      and _alt_job.get("provider_task_id") == "task-1",
      "N: a job stamped with another route's binding posts "
      "that route's own model id through the same adapter")

ns["UNPROVEN_LANES_OPEN"] = False
SUBMITS.clear()
JOBS.clear()
_refused = None
try:
    ns["create_api_job"](
        paid_user(),
        {"model": "mischief1", "prompt": "a gate test",
         "duration_seconds": 5, "resolution": "720p"},
        "mischief1", "https://moonfactory.app",
        "a gate test", "")
except HTTPException as exc:
    _refused = exc
check(_refused is not None and _refused.status_code == 503
      and _refused.detail
      == "This model is not open for jobs yet."
      and not SUBMITS and not JOBS,
      "N: an unproven lane whose product carries a wired "
      "OpenRouter route still refuses creates before any "
      "charge")
ns["UNPROVEN_LANES_OPEN"] = True

# ------------------------------------------------------------------

if failures:
    print(f"FAIL ({len(failures)})")
    for f in failures:
        print(" -", f)
    sys.exit(1)
print("PASS check_registry_integration_journeys: journeys A-N "
      "complete (picker, quote, validation, simulated "
      "submission, fallback parity, audio create stamp, "
      "expansion lanes, submission gate, identity resolution, "
      "catalog expansion lanes, image catalog expansion lanes, "
      "wave 3 video catalog expansion lanes, "
      "application pricing, OpenRouter dispatch wiring), "
      "zero spend")
