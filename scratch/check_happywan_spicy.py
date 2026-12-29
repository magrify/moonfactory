#!/usr/bin/env python3
"""HappyWan Spicy lane check (2026-12-22).

HappyWan Spicy is the unrestricted HappyWan variant on
SpicyAPI, wired as its own individually selectable lane
from the supplier's own model page and per mode API pages
(read 2026-12-22):

  endpoints   alibaba/happywan-spicy/text-to-video,
              alibaba/happywan-spicy/image-to-video,
              alibaba/happywan-spicy/reference-to-video
              (the family's video-edit and video-extend
              endpoints exist on the supplier and are NOT
              sold, the standard HappyWan posture)
  price       $0.0663 / $0.1325 / $0.265 a second at 480p /
              720p / 1080p, identical in every mode;
              reference video seconds bill at the output
              rate on the supplier's own terms, which the
              platform's generic per-second path matches
  duration    whole seconds, 2 to 15 (the model's own cap;
              the lane stays out of CHAIN_CONTINUATION_MODELS
              so no chained length is offered past 15)
  seed        integer 0 to 2,147,483,647, blank is random
  prompt      up to 25,000 characters on the supplier's
              schema
  references  at most 7 images / 10 videos / 10 audios
  aspects     auto, 21:9, 16:9, 4:3, 1:1, 3:4, 9:16 in
              every mode
  audio       native 48 kHz stereo, generate_audio switch
              default true; failed or rejected tasks are
              refunded by the supplier

The lane sells at the standard markup (no Higgsfield
figure exists for HappyWan, so the x1.25 minimum governs,
exactly like the standard lane) and lands UNPROVEN:
listed and quotable, with create_api_job refusing real
submissions before any charge until a funded proof job
verifies the payloads. The standard HappyWan lane is
untouched. No network, no provider call, no spend: the
submit runs against stubs.

Run:  python3 scratch/check_happywan_spicy.py
"""
import ast
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))

import app  # noqa: E402
import controls  # noqa: E402
import pricing  # noqa: E402

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)


MID = "happywan_spicy"

# ------------------------------------------------------------------
# catalog: its own row, its own name, uncensored group
# ------------------------------------------------------------------

entries = [m for m in app.MODELS if m["id"] == MID]
check(len(entries) == 1, "exactly one HappyWan Spicy shelf entry")
if entries:
    check(entries[0]["label"] == "HappyWan Spicy",
          "the lane is named HappyWan Spicy")
    check(entries[0]["paid_only"] is True, "the lane is paid only")
check(len(app.MODELS) == 135,
      "the picker shelf holds 135 video models (MAGI-2.5 "
      "added 2026-12-29; was 134 after HappyWan Spicy "
      "added 2026-12-22)")
check(app.MODEL_PROVIDER[MID] == "spicyapi",
      "the lane routes to SpicyAPI")
check(MID in app.PER_SECOND_MODELS, "the lane bills per second")
check(MID in app.UNCENSORED_VIDEO_MODELS,
      "the lane is flagged uncensored")
check(app.model_picker_class(MID) == "uncensored",
      "the picker groups the lane under Uncensored")
check(app.MODEL_TAGLINES.get(MID)
      == "HappyWan Spicy without the content filter. Adults only.",
      "the lane carries the house uncensored tagline")
audio = app.lane_audio(MID)
check(audio["native_speech"] and audio["native_audio"],
      "the lane declares native speech and audio")

# The standard HappyWan lane is untouched.
check(app.MODEL_PROVIDER["happywan"] == "framehush",
      "standard HappyWan still routes to FrameHush")
check(app.MODEL_DURATION_BOUNDS["happywan"] == (4, 45),
      "standard HappyWan still caps at 45 seconds")
check(pricing.PROVIDER_RATES_CENTS_PER_SECOND["happywan"]
      == {"480p": 3.0, "720p": 6.0, "1080p": 9.0},
      "standard HappyWan rates are unchanged")

# ------------------------------------------------------------------
# price: verified raw rates, standard markup, never below cost
# ------------------------------------------------------------------

check(pricing.PROVIDER_RATES_CENTS_PER_SECOND[MID]
      == {"480p": 6.63, "720p": 13.25, "1080p": 26.5},
      "raw rates are the supplier's verified per-second prices")
check(pricing.MODEL_RESOLUTIONS[MID] == ("480p", "720p", "1080p"),
      "all three verified resolutions sell")
for res, sell in (("480p", 8.413), ("720p", 16.688),
                  ("1080p", 33.25)):
    pic = pricing.frontier_lane(MID, res)
    check(pic["sell_cents_per_second"] == sell,
          f"{res} sells at the standard markup ({sell}c/s)")
    check(pic["sell_cents_per_second"]
          > pic["cost_cents_per_second"],
          f"{res} never sells below cost")
    check(pic["can_undercut"] is None,
          f"{res} claims no Higgsfield comparison (none exists)")
    owner = pricing.frontier_lane(MID, res, owner=True)
    check(owner["sell_cents_per_second"]
          == owner["cost_cents_per_second"],
          f"{res} the owner settles at raw cost")

est = pricing.per_second_estimate(MID, "720p", 10.0, mode="text")
check(est["raw_cost_cents"] == 132.6
      and est["balance_debit_cents"] == 167,
      "a 10 second 720p text job quotes raw 132.6c, debit 167c")
est = pricing.per_second_estimate(
    MID, "720p", 10.0, mode="reference",
    reference_video_seconds=5.0)
check(est["raw_cost_cents"] == 198.9
      and est["balance_debit_cents"] == 251,
      "reference video seconds bill at the output rate, the "
      "supplier's own terms (10s out + 5s in at 720p)")

# ------------------------------------------------------------------
# duration: the model's own 2 to 15 second range, nothing chained
# ------------------------------------------------------------------

check(app.MODEL_DURATION_BOUNDS[MID] == (2, 15),
      "duration bounds are the supplier's 2 to 15 seconds")
check(MID not in app.CHAIN_CONTINUATION_MODELS,
      "the lane offers no chained lengths past its own cap")
for mode in ("text", "image", "reference"):
    check(app.offered_lengths(MID, "720p", mode)
          == list(range(2, 16)),
          f"offered {mode} lengths are exactly 2 to 15 seconds")
plan = app.duration_plan(MID, 15, "720p", "text")
check(plan["segments"] == [15],
      "a 15 second take plans as one segment")
try:
    app.duration_plan(MID, 16, "720p", "text")
    check(False, "a 16 second take is refused")
except ValueError:
    pass

# ------------------------------------------------------------------
# controls, caps, aspects
# ------------------------------------------------------------------

entry = controls.video_entry(MID)
check(entry is not None, "the lane has a controls entry")
if entry:
    by_id = {c["id"]: c for c in entry["controls"]}
    check(by_id["audio"]["submit"]
          == {"builder": "spicyapi", "field": "generate_audio"},
          "the sound pick rides the supplier's generate_audio")
    check(by_id["seed"]["submit"]
          == {"builder": "spicyapi", "field": "seed"},
          "the seed rides the supplier's seed field")
    check(by_id["seed"]["max"] == 2147483647,
          "the seed caps at the supplier's published maximum")
    check(by_id["seed"]["help"] == (
        "Enter any number to lock the result. The same number "
        "with the same prompt and settings gives the same "
        "result again. Leave it blank and every run is "
        "random."),
        "the seed carries the self-explanatory help text")
    check(entry["inputs"] == {
        "end_frame": True,
        "references": ("images", "videos", "audios")},
        "the lane takes an end frame and all reference kinds")
check(app.prompt_max_chars(MID) == 25000,
      "the prompt cap is the supplier's 25,000 characters")
check(app.ref_caps_for(MID) == (7, 10, 10),
      "reference caps are the supplier's 7 / 10 / 10")
check(app.MODEL_REF_VIDEO_SECONDS_CAP[MID] == 45.0,
      "combined reference video caps at 45 seconds")
for mode in ("text", "image", "reference"):
    check(set(app.VIDEO_ASPECTS[MID][mode])
          == {"auto", "21:9", "16:9", "4:3", "1:1", "3:4", "9:16"},
          f"{mode} aspects are the supplier's published set")

# ------------------------------------------------------------------
# the supplier tables
# ------------------------------------------------------------------

# SPICYAPI_MODEL_IDS and its sibling tuples live inside the
# application's api() scope, so they are read from source.
SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)


def _assigned(name):
    for node in ast.walk(TREE):
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == name
                for t in node.targets):
            return ast.literal_eval(node.value)
    raise AssertionError(name)


slugs = _assigned("SPICYAPI_MODEL_IDS")[MID]
check(slugs == {
    "text": "alibaba/happywan-spicy/text-to-video",
    "image": "alibaba/happywan-spicy/image-to-video",
    "reference": "alibaba/happywan-spicy/reference-to-video"},
    "the per-mode endpoint ids are the supplier's own")
for table in ("SPICYAPI_AUDIO_MODELS", "SPICYAPI_ASPECT_MODELS",
              "SPICYAPI_END_FRAME_MODELS"):
    check(MID in _assigned(table), f"the lane is in {table}")

# ------------------------------------------------------------------
# unproven: quotable, submissions refused before any charge
# ------------------------------------------------------------------

check(MID in app.UNPROVEN_LANES and not app.UNPROVEN_LANES_OPEN,
      "the lane lands unproven with the gate closed")
guard = ('if model in UNPROVEN_LANES and not UNPROVEN_LANES_OPEN:'
         in SRC)
check(guard, "create_api_job carries the unproven gate")


def _func_src(name):
    for node in ast.walk(TREE):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return textwrap.dedent(ast.get_source_segment(SRC, node))
    raise AssertionError(name)


class _HTTPException(Exception):
    def __init__(self, status_code, detail):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


ns = dict(vars(app))
ns["HTTPException"] = _HTTPException
exec(_func_src("create_api_job"), ns)
user = {"id": "u-spicy", "plan": "creator", "verified": True,
        "balance_cents": 100000, "free_jobs_total": 0}
try:
    ns["create_api_job"](user, {
        "model": MID, "prompt": "a fox in the snow",
        "duration_seconds": 10, "resolution": "720p"},
        MID, "https://moonfactory.app", "a fox in the snow", "")
    check(False, "a real submission on the unproven lane refuses")
except _HTTPException as exc:
    check(exc.status_code == 503
          and exc.detail == "This model is not open for jobs yet.",
          "the refusal is the house 503 before any charge")

# ------------------------------------------------------------------
# the wired submit, against stubs: field names per the schemas
# ------------------------------------------------------------------

POSTS = []


def _submit_post(job, url, headers, payload):
    POSTS.append({"url": url, "payload": payload})
    return {"data": {"taskId": "task-1"}}


def _submit_failed(job, why):
    raise AssertionError(f"submit failed: {why}")


sns = {
    "SPICYAPI_MODEL_IDS": _assigned("SPICYAPI_MODEL_IDS"),
    "SPICYAPI_AUDIO_MODELS": _assigned("SPICYAPI_AUDIO_MODELS"),
    "SPICYAPI_ASPECT_MODELS": _assigned("SPICYAPI_ASPECT_MODELS"),
    "SPICYAPI_END_FRAME_MODELS": _assigned(
        "SPICYAPI_END_FRAME_MODELS"),
    "SPICYAPI_BASE": "https://api.spicyapi.ai",
    "_beatapi_media_url": lambda value, name: value,
    "_api_headers": lambda provider: {},
    "_submit_post": _submit_post,
    "_submit_failed": _submit_failed,
    "apply_video_controls": app.apply_video_controls,
    "jobs": {},
}
exec(_func_src("submit_spicyapi_job"), sns)
submit = sns["submit_spicyapi_job"]


def _params(**kw):
    base = {"mode": "text", "duration": 10, "resolution": "720p",
            "aspect_ratio": "9:16", "start_image": None,
            "end_image": None, "controls": {},
            "reference_image_urls": [], "reference_video_urls": [],
            "reference_audio_urls": []}
    base.update(kw)
    return base


POSTS.clear()
submit({"id": "job-t", "model": MID}, {},
       _params(controls={"audio": False, "seed": 42}),
       "a fox in the snow")
payload = POSTS[-1]["payload"]
check(payload["model"] == "alibaba/happywan-spicy/text-to-video",
      "text mode posts the supplier's text endpoint id")
inp = payload["input"]
check(inp["duration_seconds"] == 10
      and inp["resolution"] == "720p"
      and inp["aspect_ratio"] == "9:16",
      "text payload carries duration, resolution and aspect")
check(inp["generate_audio"] is False and inp["seed"] == 42,
      "the sound pick and the seed ride the payload")
check("image_url" not in inp and "reference_image_urls" not in inp,
      "a text job sends no media fields")

POSTS.clear()
submit({"id": "job-i", "model": MID}, {},
       _params(mode="image",
               start_image="https://cdn.example/start.png",
               end_image="https://cdn.example/end.png"),
       "animate this still")
payload = POSTS[-1]["payload"]
check(payload["model"] == "alibaba/happywan-spicy/image-to-video",
      "image mode posts the supplier's image endpoint id")
inp = payload["input"]
check(inp["image_url"] == "https://cdn.example/start.png"
      and inp["last_image_url"] == "https://cdn.example/end.png",
      "the start and closing frames ride image_url and "
      "last_image_url")
check(inp["generate_audio"] is True,
      "sound defaults on, the supplier's own default")

POSTS.clear()
submit({"id": "job-r", "model": MID}, {},
       _params(mode="reference",
               reference_image_urls=["https://cdn.example/a.png"],
               reference_video_urls=["https://cdn.example/b.mp4"],
               reference_audio_urls=["https://cdn.example/c.mp3"]),
       "match these references")
payload = POSTS[-1]["payload"]
check(payload["model"]
      == "alibaba/happywan-spicy/reference-to-video",
      "reference mode posts the supplier's reference endpoint id")
inp = payload["input"]
check(inp["reference_image_urls"] == ["https://cdn.example/a.png"]
      and inp["reference_video_urls"]
      == ["https://cdn.example/b.mp4"]
      and inp["reference_audio_urls"]
      == ["https://cdn.example/c.mp3"],
      "the reference arrays ride under the schema's own names")

# ------------------------------------------------------------------
# the registry carries the lane on the same facts
# ------------------------------------------------------------------

import json  # noqa: E402

lanes = json.loads(
    (ROOT / "platform" / "provider_registry_data"
     / "lanes.json").read_text())
lane = lanes["main"][MID]
check(lane["base_provider"] == "spicyapi"
      and lane["duration_bounds"] == [2, 15]
      and lane["ref_caps"] == [7, 10, 10],
      "the registry lane record matches the wired lane")
check({m: lane["modes"][m]["endpoint"] for m in lane["modes"]}
      == slugs,
      "the registry endpoints are the dispatch endpoints")

if failures:
    print("FAIL check_happywan_spicy")
    for failure in failures:
        print(" -", failure)
    sys.exit(1)
print("PASS check_happywan_spicy")
