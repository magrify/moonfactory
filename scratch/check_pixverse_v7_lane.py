"""Local checks for the 2026-12-15 PixVerse V7 wiring.

Its own paid lane on Kie (supplier docs read 2026-12-15):
text, one start image, or references, 3 to 60 native
seconds, 480p to 2K, its documented shapes and
sound pick, reference video billed on top of the output summed and rounded up once.
Drives the real submit and shared validation with stubs.
PAYLOAD-UNVERIFIED. No Modal calls, no network, no generation.

Run:  modal-venv python scratch/check_pixverse_v7_lane.py
"""
import ast
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))

import app  # noqa: E402
import pricing  # noqa: E402

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)
    return cond


SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)
RATES = pricing.PROVIDER_RATES_CENTS_PER_SECOND
MID = "pixverse_v7"


def fn_source(name):
    for node in ast.walk(TREE):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and node.name == name:
            return ast.get_source_segment(SRC, node) or ""
    raise AssertionError(f"{name} not found")


# -- registry, prices, lengths -------------------------------------

entry = next(m for m in app.MODELS if m["id"] == MID)
check(entry == {"id": MID, "label": "PixVerse V7",
                "paid_only": True}, "picker entry")
# Shelf pin updated Dec 22, 2026: three registry integration
# lanes joined; was 109.
# Shelf pin updated Dec 22, 2026 (second defect-fix pass):
# duplicate-label resolution removed grok_imagine and
# gemini_omni_flash as lanes; was 120.
check(len(app.MODELS) == 135, "shelf 135 (MAGI-2.5 added 2026-12-29; was 134)")
check(MID in app.PER_SECOND_MODELS
      and MID in app.CHAIN_CONTINUATION_MODELS
      and MID not in app.TEXT_IMAGE_ONLY_MODELS
      and MID not in app.TEXT_ONLY_MODELS
      and MID not in app.IMAGE_REFS_ONLY_MODELS, "lane sets")
check(app.ref_caps_for(MID) == (30, 5, 5), "ref caps")
check(app.MODEL_REF_VIDEO_SECONDS_CAP[MID] == 30.0,
      "reference video seconds cap")
check(app.LANE_AUDIO[MID]["native_speech"] is True
      and app.LANE_AUDIO[MID]["native_audio"] is True, "audio")
check(RATES[MID] == {"480p": 3.6, "720p": 7.1, "1080p": 14.2,
                     "2K": 26.7}, "supplier rates")
check(pricing.MODEL_RESOLUTIONS[MID]
      == ("480p", "720p", "1080p", "2K"), "resolutions")
check(app.offered_resolutions(MID, RATES)
      == ["480p", "720p", "1080p", "2K"], "offered sizes")
check(app.MODEL_DURATION_BOUNDS[MID] == (3, 60), "bounds")
check(app.native_lengths(MID) == list(range(3, 61)),
      "native lengths")
check(app.offered_lengths(MID) == list(range(3, 61)) + [90, 120],
      "offered lengths")
for total, segments in ((60, [60]), (90, [45, 45]),
                        (120, [60, 60])):
    check(app.duration_plan(MID, total)["segments"] == segments,
          f"{total}s segments")
check(MID not in pricing.HIGGSFIELD_POLICY_CENTS_PER_SECOND
      and MID not in pricing.HIGGSFIELD_EFFECTIVE_CENTS_PER_CLIP,
      "grew a Higgsfield figure")
for res, sell, owner in (("480p", 4.625, 3.61),
                         ("720p", 9.0, 7.11),
                         ("1080p", 17.875, 14.21),
                         ("2K", 33.5, 26.71)):
    lane = pricing.frontier_lane(MID, res)
    check(lane["sell_cents_per_second"] == sell
          and lane["can_undercut"] is None, f"{res} customer price")
    check(pricing.frontier_lane(MID, res, owner=True)
          ["sell_cents_per_second"] == owner, f"{res} owner price")
    check(app.provider_for(MID, res) == "kie", f"{res} route")
check(app.offered_resolutions(MID, RATES)
      == ["480p", "720p", "1080p", "2K"]
      and "MODEL_OPTS" not in SRC, "config size menu")

# -- real shared validation -----------------------------------------


class _PinHTTPException(Exception):
    def __init__(self, status_code=None, detail=None):
        self.status_code = status_code
        self.detail = detail


_ns = dict(vars(app))
_ns["HTTPException"] = _PinHTTPException
exec(fn_source("_api_job_params"), _ns)
params_for = _ns["_api_job_params"]


def refused(body, **kw):
    try:
        params_for(body, MID, **kw)
    except _PinHTTPException:
        return True
    return False


check(params_for({"duration_seconds": 60, "resolution": "2K",
                  "aspect_ratio": "1:1"}, MID)["plan_segments"]
      == [60], "60s native, square sold")
check(params_for({"duration_seconds": 90, "resolution": "480p"},
                 MID)["plan_segments"] == [45, 45], "90s plan")
check(params_for({"duration_seconds": 5, "resolution": "720p",
                  "start_image_png_b64": "x"}, MID)["mode"]
      == "image", "start image mode")
check(refused({"duration_seconds": 5, "resolution": "4K"}),
      "4K must be refused")
check(refused({"duration_seconds": 2, "resolution": "720p"}),
      "2s must be refused")
check(refused({"duration_seconds": 5, "resolution": "720p",
               "start_image_png_b64": "x",
               "end_image_png_b64": "y"}),
      "end frame must be refused")
check(refused({"duration_seconds": 5, "resolution": "720p",
               "end_image_png_b64": "y"}),
      "end frame alone must be refused")
for refs in ({"reference_image_urls": ["r"]},
             {"reference_video_urls": ["v"],
              "reference_video_seconds": 5},
             {"reference_audio_urls": ["a"],
              "reference_image_urls": ["r"]}):
    check(refused({"duration_seconds": 5, "resolution": "720p",
                   "start_image_png_b64": "x", **refs}),
          f"start plus references must be refused {refs}")
check(refused({"duration_seconds": 5, "resolution": "720p",
               "reference_audio_urls": ["a"]}),
      "audio only references must be refused")
check(refused({"duration_seconds": 5, "resolution": "720p",
               "reference_video_urls": ["v"],
               "reference_video_seconds": 30.1}),
      "over 30 reference seconds must be refused")
check(refused({"duration_seconds": 5, "resolution": "720p",
               "reference_image_urls": ["r"] * 31}),
      "31 reference images must be refused")
check(refused({"duration_seconds": 5, "resolution": "720p",
               "reference_video_urls": ["v"] * 6,
               "reference_video_seconds": 30}),
      "6 reference videos must be refused")
check(refused({"duration_seconds": 5, "resolution": "720p",
               "reference_image_urls": ["r"],
               "reference_audio_urls": ["a"] * 6}),
      "6 reference audio files must be refused")
check(params_for({"duration_seconds": 5, "resolution": "720p",
                  "reference_image_urls": ["r"] * 30,
                  "reference_video_urls": ["v"] * 5,
                  "reference_video_seconds": 30,
                  "reference_audio_urls": ["a"] * 5},
                 MID)["mode"] == "reference", "full caps pass")

# Reference billing: output plus the total reference video
# length, summed and rounded up once. 10s out and 7.2s of
# reference video bill 18 seconds, never 17.2.
p = params_for({"duration_seconds": 10, "resolution": "720p",
                "reference_video_urls": ["v1", "v2"],
                "reference_video_seconds": 7.2}, MID)
check(p["reference_video_seconds"] == 8.0,
      f"reference seconds ceiled once {p}")
est = pricing.per_second_estimate(
    MID, "720p", p["generated_seconds"],
    p["reference_video_seconds"], RATES)
check(est["billed_seconds"] == 18.0
      and est["balance_debit_cents"] == 162
      and round(est["raw_cost_cents"], 2) == 127.98,
      f"ceiled billing debit {est}")
own = pricing.per_second_estimate(
    MID, "720p", p["generated_seconds"],
    p["reference_video_seconds"], RATES, owner=True)
check(own["balance_debit_cents"] == 128, f"owner debit {own}")
# The 90 billed second request ceiling: a full native clip
# with full references lands exactly on it, and a chained
# 120 keeps its first segment there too.
p = params_for({"duration_seconds": 60, "resolution": "480p",
                "reference_video_urls": ["v"],
                "reference_video_seconds": 29.5}, MID)
check(p["plan_segments"][0] + p["reference_video_seconds"] == 90,
      "60 plus ceiled 30 is the request ceiling")
p = params_for({"duration_seconds": 120, "resolution": "480p",
                "reference_video_urls": ["v"],
                "reference_video_seconds": 30}, MID)
check(p["plan_segments"] == [60, 60]
      and p["generated_seconds"] + p["reference_video_seconds"]
      == 150, "chained references bill once, on the first segment")

# -- documented shapes, sound and prompt cap ------------------------

TEXT_ASPECTS = ("9:16", "16:9", "1:1", "21:9", "4:3",
                "3:4", "3:2", "2:3")
check(app.PIXVERSE_V7_ASPECTS == TEXT_ASPECTS
      and app.PIXVERSE_V7_REFERENCE_ASPECTS
      == TEXT_ASPECTS + ("auto",)
      and app.HOUSE_ASPECTS == ("9:16", "16:9", "1:1"),
      "PixVerse shapes or house shapes moved")
check(app.aspects_for(MID, "720p", "text") == TEXT_ASPECTS
      and app.aspects_for(MID, "720p", "reference")
      == TEXT_ASPECTS + ("auto",)
      and app.aspects_for(MID, "720p")
      == TEXT_ASPECTS + ("auto",),
      "per mode shapes, union only before the mode is known")
check(app.model_controls(MID) == {
    "text": {"aspects": list(TEXT_ASPECTS),
             "native_audio": [True, False]},
    "image": {"aspects": [], "native_audio": [True, False]},
    "reference": {"aspects": list(TEXT_ASPECTS + ("auto",)),
                  "native_audio": [True, False]}},
    "config controls")
check(app.model_controls("kling4") == {"4K": {
    "aspects": list(app.KLING4_4K_ASPECTS),
    "native_audio": [True, False],
    "dynamic_range": list(pricing.DYNAMIC_RANGES)}}
    and app.model_controls("wan3") == {}
    and '"controls": model_controls(m["id"])' in SRC,
    "Kling or other config controls moved")


def refused_model(model, body):
    try:
        params_for(body, model)
    except _PinHTTPException:
        return True
    return False


for aspect in TEXT_ASPECTS:
    p = params_for({"duration_seconds": 10, "resolution": "720p",
                    "aspect_ratio": aspect}, MID)
    check(p["aspect_ratio"] == aspect and p["mode"] == "text",
          f"text shape {aspect}")
    p = params_for({"duration_seconds": 10, "resolution": "720p",
                    "aspect_ratio": aspect,
                    "reference_image_urls": ["r"]}, MID)
    check(p["aspect_ratio"] == aspect
          and p["mode"] == "reference",
          f"reference shape {aspect}")
check(refused({"duration_seconds": 10, "resolution": "720p",
               "aspect_ratio": "auto"}),
      "auto text must be refused, never sent")
p = params_for({"duration_seconds": 10, "resolution": "720p",
                "aspect_ratio": "auto",
                "reference_image_urls": ["r"]}, MID)
check(p["aspect_ratio"] == "auto" and p["mode"] == "reference",
      "auto reference passes")
for aspect in TEXT_ASPECTS + ("auto",):
    p = params_for({"duration_seconds": 10, "resolution": "720p",
                    "aspect_ratio": aspect,
                    "start_image_png_b64": "s"}, MID)
    check(p["aspect_ratio"] == "auto" and p["mode"] == "image",
          f"image shape {aspect} normalized away")
check(refused({"duration_seconds": 10, "resolution": "720p",
               "aspect_ratio": "5:4"}),
      "undocumented shape must be refused")
for aspect in ("21:9", "4:3", "3:4", "3:2", "2:3", "auto"):
    for model, res in (("kling4", "720p"), ("kling4", "1080p"),
                       ("wan3", "1080p"), ("pixverse_v6", "720p")):
        check(refused_model(model, {"duration_seconds": 10,
                                    "resolution": res,
                                    "aspect_ratio": aspect}),
              f"{aspect} must be refused on {model} {res}")
check(app.aspects_for("kling4", "4K", "text")
      == ("9:16", "16:9", "1:1", "21:9", "4:3", "3:4", "auto"),
      "Kling 4K shapes moved")

MODES = {
    "text": {},
    "image": {"start_image_png_b64": "s"},
    "reference": {"reference_image_urls": ["r"]},
}
for res in ("480p", "720p", "1080p", "2K"):
    for mode, extra in MODES.items():
        p = params_for({"duration_seconds": 10, "resolution": res,
                        "native_audio": False, **extra}, MID)
        check(p["native_audio"] is False and p["mode"] == mode,
              f"sound off {res} {mode}")
check(params_for({"duration_seconds": 10, "resolution": "720p"},
                 MID)["native_audio"] is True,
      "sound defaults on")
check(refused({"duration_seconds": 10, "resolution": "720p",
               "native_audio": "off"}),
      "sound choice must be a boolean")
for name in ("hdr", "dolby_vision"):
    check(refused({"duration_seconds": 10, "resolution": "2K",
                   "dynamic_range": name}),
          f"{name} must be refused on PixVerse")
for model, res in (("kling4", "720p"), ("kling4", "1080p"),
                   ("wan3", "1080p"), ("pixverse_v6", "720p")):
    check(refused_model(model, {"duration_seconds": 10,
                                "resolution": res,
                                "native_audio": False}),
          f"sound off must be refused on {model} {res}")
check(params_for({"duration_seconds": 10, "resolution": "4K",
                  "native_audio": False},
                 "kling4")["native_audio"] is False,
      "Kling 4K sound pick moved")

# Sound off is the same exact price through the real quote.
_ns.update({
    "api_lane_state": lambda model: {"paused": False},
    "rate_table": lambda: {"rates": RATES},
    "os": SimpleNamespace(environ={"K": "1"}),
    "PROVIDER_KEY_ENV": {"kie": "K"},
    "is_owner": lambda u: bool(u.get("is_owner")),
    "included_budget_remaining": lambda u: 0.0,
    "ceiling_allows": lambda u, cap: True,
})
exec(fn_source("_quote_for"), _ns)
quotes = []
for sound in (True, False):
    p = params_for({"duration_seconds": 10, "resolution": "720p",
                    "aspect_ratio": "3:2", "native_audio": sound},
                   MID)
    quotes.append(_ns["_quote_for"](
        {"plan": "free", "balance_cents": 100000}, MID, p))
check(quotes[0]["balance_debit_cents"]
      == quotes[1]["balance_debit_cents"] == 90
      and "raw_cost_cents" not in quotes[0]
      and "raw_cost_cents" not in quotes[1]
      and quotes[1]["native_audio"] is False
      and quotes[1]["aspect_ratio"] == "3:2",
      f"sound off quote moved the price {quotes}")

# All three supplier modes publish 20,000 characters. Drive
# the real create gate at and over the cap in each mode. The
# prompt gate stub is the first step after the cap, so its
# sentinel proves an at cap prompt passed and nothing later
# can dispatch.
check(app.prompt_max_chars(MID) == 20000
      and '"prompt_max_chars": prompt_max_chars(m["id"])' in SRC
      and "ta.maxLength = cap" in SRC,
      "server, config or studio prompt cap moved")
create_ns = dict(vars(app))
create_ns["HTTPException"] = _PinHTTPException


def _passed_prompt_gate(*args):
    raise RuntimeError("passed prompt gate")


create_ns["enforce_prompt_gate"] = _passed_prompt_gate
exec(fn_source("_refuse_unknown_fields"), create_ns)
exec(fn_source("create_job_core"), create_ns)
for mode, extra in MODES.items():
    for chars, want in ((20000, RuntimeError),
                        (20001, _PinHTTPException)):
        try:
            create_ns["create_job_core"](
                {}, {"model": MID, "prompt": "x" * chars,
                     "duration_seconds": 10, "resolution": "720p",
                     **extra}, "", "")
            got = None
        except Exception as exc:  # noqa: BLE001
            got = type(exc)
        check(got is want, f"{mode} prompt {chars} chars gave {got}")

# -- real Kie submit with stubs --------------------------------------

jobs, captured = {}, {}


def _fake_post(job, url, headers, payload):
    captured["url"], captured["json"] = url, payload
    return {"data": {"taskId": "pin-1"}}


def _boom(job, msg):
    raise RuntimeError(msg)


submit_ns = {
    "KIE_BASE": "https://api.kie.ai",
    "jobs": jobs, "_submit_post": _fake_post,
    "_submit_failed": _boom,
    "_api_headers": lambda provider: {},
    "_beatapi_media_url": lambda ref, kind: (
        f"https://media.example/{kind}/{ref}"),
}
exec(fn_source("_submit_kie_pixverse_v7"), submit_ns)
exec(fn_source("submit_kie_job"), submit_ns)
submit = submit_ns["submit_kie_job"]
BASE = {"duration": 10, "resolution": "720p",
        "aspect_ratio": "16:9", "mode": "text",
        "start_image": None, "end_image": None,
        "reference_image_urls": [], "reference_video_urls": [],
        "reference_audio_urls": []}


def drive(**over):
    submit({"id": "pin-pv7", "model": MID}, {},
           {**BASE, **over}, "a test prompt")
    return captured["json"]


p = drive(duration=60, resolution="2K")
check(captured["url"] == "https://api.kie.ai/api/v1/jobs/createTask"
      and p == {"model": "pixverse-v7/text-to-video",
                "input": {"prompt": "a test prompt", "duration": 60,
                          "quality": "2k",
                          "generate_audio_switch": True,
                          "aspect_ratio": "16:9"}},
      f"text payload {p}")
p = drive(mode="image", start_image="s")
check(p == {"model": "pixverse-v7/image-to-video",
            "input": {"prompt": "a test prompt", "duration": 10,
                      "quality": "720p",
                      "generate_audio_switch": True,
                      "image_urls": [
                          "https://media.example/first-frame/s"]}},
      f"image payload, no aspect {p}")
p = drive(mode="reference", resolution="1080p",
          aspect_ratio="9:16",
          reference_image_urls=["i1", "i2"],
          reference_video_urls=["v1"],
          reference_audio_urls=["a1", "a2"])
check(p == {"model": "pixverse-v7/reference-to-video",
            "input": {
                "prompt": "a test prompt", "duration": 10,
                "quality": "1080p", "generate_audio_switch": True,
                "aspect_ratio": "9:16",
                "image_references": [
                    {"image_url":
                     "https://media.example/reference-image/i1",
                     "ref_name": "Image1"},
                    {"image_url":
                     "https://media.example/reference-image/i2",
                     "ref_name": "Image2"}],
                "video_references": [
                    {"video_url":
                     "https://media.example/reference-video/v1",
                     "ref_name": "Video1"}],
                "audio_references": [
                    {"audio_url":
                     "https://media.example/reference-audio/a1",
                     "ref_name": "Audio1"},
                    {"audio_url":
                     "https://media.example/reference-audio/a2",
                     "ref_name": "Audio2"}]}},
      f"reference payload {p}")
check(jobs["pin-pv7"]["provider_task_id"] == "pin-1",
      "task id banked for the shared Kie mirror")

# Sound off reaches the exact documented field in every mode,
# and a reference Auto shape rides only reference mode.
p = drive(native_audio=False, aspect_ratio="2:3")
check(p["input"]["generate_audio_switch"] is False
      and p["input"]["aspect_ratio"] == "2:3",
      f"text sound off payload {p}")
p = drive(mode="image", start_image="s", native_audio=False,
          aspect_ratio="auto")
check(p["input"]["generate_audio_switch"] is False
      and "aspect_ratio" not in p["input"],
      f"image sound off payload {p}")
p = drive(mode="reference", native_audio=False,
          aspect_ratio="auto", reference_image_urls=["i1"])
check(p["input"]["generate_audio_switch"] is False
      and p["input"]["aspect_ratio"] == "auto",
      f"reference sound off payload {p}")

# A chained segment keeps the sound pick from the job record
# and continues in image mode, where no shape is sent.
chain = {}
chain_ns = {
    "jobs": {}, "HTTPException": _PinHTTPException,
    "_now": lambda: 1000.0,
    "controls": app.controls,
    # Dec 22, 2026: chain segments stamp the registry's shadow
    # decision before submitting (see check_controls_schema).
    "registry_bridge": app.registry_bridge,
    "_chain_segment_file": lambda job, idx, url: "seg",
    "_chain_last_frame": lambda job, idx, path: "frame",
    "submit_api_job": lambda job, body, params, prompt, base: (
        chain.update(params)),
    "fail_fal_job": lambda job: (_ for _ in ()).throw(
        AssertionError("chain failed")),
}
exec(fn_source("_chain_segment_done"), chain_ns)
chain_ns["_chain_segment_done"](
    {"id": "chain", "model": MID, "resolution": "720p",
     "aspect_ratio": "3:2", "native_audio": False,
     "dynamic_range": "standard", "chain_index": 0,
     "chain_plan": [45, 45], "chain_results": [],
     "prompt": "a test prompt", "base_url": ""}, "result")
check(chain["native_audio"] is False and chain["mode"] == "image"
      and chain["duration"] == 45
      and chain["start_image"] == "frame"
      and chain["controls"] == {},
      f"chain segment lost the sound pick {chain}")
p = drive(**{k: chain[k] for k in (
    "duration", "resolution", "aspect_ratio", "mode",
    "start_image", "end_image", "reference_image_urls",
    "reference_video_urls", "reference_audio_urls",
    "native_audio")})
check(p["model"] == "pixverse-v7/image-to-video"
      and p["input"]["generate_audio_switch"] is False
      and "aspect_ratio" not in p["input"],
      f"chain submit payload {p}")
check('"native_audio": params.get("native_audio", True)'
      in fn_source("create_api_job"),
      "job record lost the sound pick")

# -- studio surface ---------------------------------------------------

for want in ("pixEntry.controls[pixMode]",
             "const pixMode = laneRefs.length ? 'reference' : 'text';",
             "if (pix) $('aspect-wrap').style.display",
             "Object.assign(want, laneControlFields())",
             "...magi2Fields, ...laneFields, ...laneControlFields()",
             "(model === 'kling4' || model === 'pixverse_v7' || migratedLane) ? {}",
             "$('pixverse-v7-audio').addEventListener"):
    check(want in SRC, f"surface lost {want}")
# Exact composer re-pin (2026-12-19): the static PixVerse
# panel is gone. Its per mode choices are the model's served
# control sets (the config carries them through
# model_controls), rendered by the composer's generic control
# renderer; the copy scan runs over that served shape.
_pv = app.model_controls("pixverse_v7")
check(all("native_audio" in v for v in _pv.values()),
      "the PixVerse audio choice moved")
block = str(_pv)
for bad in ("Kie", "3.6", "7.1", "14.2", "26.7", ";", "—"):
    check(bad not in block, f"PixVerse studio copy carries {bad}")

if failures:
    print(f"FAIL ({len(failures)})")
    for failure in failures:
        print(" -", failure)
    sys.exit(1)
print("PASS check_pixverse_v7_lane")
