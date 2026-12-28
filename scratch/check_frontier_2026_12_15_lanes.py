"""Local checks for the 2026-12-15 frontier wiring.

Kling 4.5 Preview as its own paid lane (draft 480p / pro
1080p, 3 to 45 native seconds, prompt or frames only,
standard rates), Vidu Q4 2K/4K and Veo 3.1 Lite 4K as
per-resolution tiers with their older tiers unchanged.
Drives the real submit and shared validation with stubs.
PAYLOAD-UNVERIFIED. No Modal calls, no network, no generation.

Run:  modal-venv python scratch/check_frontier_2026_12_15_lanes.py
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


def fn_source(name):
    for node in ast.walk(TREE):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and node.name == name:
            return ast.get_source_segment(SRC, node) or ""
    raise AssertionError(f"{name} not found")


def literal_assign(name):
    for node in ast.walk(TREE):
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == name
                for t in node.targets):
            return ast.literal_eval(node.value)
    return None


# -- Kling 4.5 Preview lane --------------------------------------

entry = next(m for m in app.MODELS if m["id"] == "kling45_preview")
check(entry == {"id": "kling45_preview",
                "label": "Kling 4.5 Preview", "paid_only": True},
      "kling45_preview picker entry")
check("kling45_preview" in app.PER_SECOND_MODELS
      and "kling45_preview" in app.TEXT_IMAGE_ONLY_MODELS,
      "kling45_preview lane sets")
check(app.ref_caps_for("kling45_preview") == (0, 0, 0),
      "kling45_preview ref caps")
check(app.LANE_AUDIO["kling45_preview"]["native_speech"] is True
      and app.LANE_AUDIO["kling45_preview"]["native_audio"] is True,
      "kling45_preview audio")
# Rates and route moved 2026-12-18 (cheapest-route pass):
# Kie 4.4 / 17.7 is the wired route; the 2026-12-15
# UnificAlly rates (5.5 / 20.6) sit in DISPLACED_RATES.
# Domination wave 3 (2026-12-28): 1080p moved again, to
# FrameHush channel 53 at 8.0; the Kie 1080p rate joined
# DISPLACED_RATES as kling45_preview_kie. 480p is unchanged.
check(RATES["kling45_preview"] == {"480p": 4.4, "1080p": 8.0},
      "kling45_preview standard rates")
check(pricing.MODEL_RESOLUTIONS["kling45_preview"]
      == ("480p", "1080p"), "kling45_preview resolutions")
check(app.MODEL_DURATION_BOUNDS["kling45_preview"] == (3, 45),
      "kling45_preview bounds")
check(app.native_lengths("kling45_preview") == list(range(3, 46)),
      "kling45_preview native lengths")
for total, segments in ((45, [45]), (60, [30, 30]),
                        (90, [45, 45]), (120, [40, 40, 40])):
    check(app.duration_plan("kling45_preview", total)["segments"]
          == segments, f"kling45_preview {total}s segments")
check("kling45_preview" not in pricing.HIGGSFIELD_POLICY_CENTS_PER_SECOND
      and "kling45_preview" not in pricing.HIGGSFIELD_EFFECTIVE_CENTS_PER_CLIP,
      "kling45_preview grew a Higgsfield figure")
for res, sell, owner, route in (("480p", 5.625, 4.41, "kie"),
                                ("1080p", 10.125, 8.01, "framehush")):
    lane = pricing.frontier_lane("kling45_preview", res)
    check(lane["sell_cents_per_second"] == sell
          and lane["can_undercut"] is None,
          f"kling45_preview {res} customer price")
    check(pricing.frontier_lane("kling45_preview", res, owner=True)
          ["sell_cents_per_second"] == owner,
          f"kling45_preview {res} owner price")
    check(app.provider_for("kling45_preview", res) == route,
          f"kling45_preview {res} route")
check(app.offered_resolutions("kling45_preview", RATES)
      == ["480p", "1080p"], "kling45_preview config size menu")

# -- Vidu Q4 and Veo 3.1 Lite tiers -------------------------------

check(RATES["vidu_q4"] == {"480p": 3.6, "720p": 7.6, "1080p": 8.0,
                           "2K": 15.2, "4K": 31.2}, "vidu_q4 rates")
check(app.offered_resolutions("vidu_q4", RATES)
      == ["480p", "720p", "1080p", "2K", "4K"], "vidu_q4 sizes")
check(app.MODEL_DURATION_BOUNDS["vidu_q4"] == (1, 16)
      and app.ref_caps_for("vidu_q4") == (15, 0, 3),
      "vidu_q4 high tier lengths and caps, lower tiers guarded")
for res in ("480p", "720p"):
    check(app.provider_for("vidu_q4", res) == "kie",
          f"vidu_q4 {res} route moved")
check(app.provider_for("vidu_q4", "1080p") == "vidu",
      "vidu_q4 1080p route moved (Vidu official, 2026-12-18)")
for res, sell, owner in (("2K", 19.125, 15.21),
                         ("4K", 39.125, 31.21)):
    check(app.provider_for("vidu_q4", res) == "unifically",
          f"vidu_q4 {res} route")
    check(pricing.frontier_lane("vidu_q4", res)
          ["sell_cents_per_second"] == sell, f"vidu_q4 {res} price")
    check(pricing.frontier_lane("vidu_q4", res, owner=True)
          ["sell_cents_per_second"] == owner,
          f"vidu_q4 {res} owner price")
check(app.offered_resolutions("vidu_q4", RATES)
      == ["480p", "720p", "1080p", "2K", "4K"],
      "vidu_q4 config size menu")

check(RATES["veo3_lite"] == {"720p": 0.875, "1080p": 0.875,
                             "4K": 18.75}, "veo3_lite ceilings")
check(pricing.FLAT_CLIP_COST_CENTS["veo3_lite"]
      == {"720p": 7.0, "1080p": 7.0, "4K": 75.0},
      "veo3_lite flat costs")
check(app.offered_resolutions("veo3_lite", RATES)
      == ["720p", "1080p", "4K"], "veo3_lite sizes")
for res in ("720p", "1080p"):
    check(app.provider_for("veo3_lite", res) == "toapis",
          f"veo3_lite {res} route moved")
check(app.provider_for("veo3_lite", "4K") == "unifically",
      "veo3_lite 4K route")
check(pricing.frontier_lane("veo3_lite", "4K")
      ["sell_cents_per_second"] == 23.563, "veo3_lite 4K ceiling")
for seconds in (4, 6, 8):
    est = pricing.per_second_estimate("veo3_lite", "4K", seconds,
                                      0.0, RATES)
    own = pricing.per_second_estimate("veo3_lite", "4K", seconds,
                                      0.0, RATES, owner=True)
    check(est["balance_debit_cents"] == 95
          and own["balance_debit_cents"] == 76,
          f"veo3_lite 4K {seconds}s flat debits")
check(app.offered_resolutions("veo3_lite", RATES)
      == ["720p", "1080p", "4K"], "veo3_lite config size menu")

# -- real shared validation ---------------------------------------


class _PinHTTPException(Exception):
    def __init__(self, status_code=None, detail=None):
        self.status_code = status_code
        self.detail = detail


_ns = dict(vars(app))
_ns["HTTPException"] = _PinHTTPException
exec(fn_source("_api_job_params"), _ns)
params_for = _ns["_api_job_params"]


def refused(model, body, **kw):
    try:
        params_for(body, model, **kw)
    except _PinHTTPException:
        return True
    return False


check(params_for({"duration_seconds": 45, "resolution": "480p"},
                 "kling45_preview")["plan_segments"] == [45],
      "kling45_preview 45s native")
check(refused("kling45_preview",
              {"duration_seconds": 5, "resolution": "720p"}),
      "kling45_preview 720p must be refused")
check(refused("kling45_preview",
              {"duration_seconds": 5, "resolution": "480p",
               "reference_image_urls": ["x"]}),
      "kling45_preview references must be refused")
check(refused("kling45_preview",
              {"duration_seconds": 5, "resolution": "480p",
               "end_image_png_b64": "y"}),
      "kling45_preview end frame alone must be refused")
check(refused("kling45_preview",
              {"duration_seconds": 60, "resolution": "480p",
               "start_image_png_b64": "x",
               "end_image_png_b64": "y"}),
      "kling45_preview chained end frame must be refused")

for res in ("2K", "4K"):
    check(refused("vidu_q4", {"duration_seconds": 5,
                              "resolution": res}),
          f"vidu_q4 {res} text only must be refused at create")
    check(refused("vidu_q4", {"duration_seconds": 5,
                              "resolution": res,
                              "start_image_png_b64": "x",
                              "end_image_png_b64": "y"}),
          f"vidu_q4 {res} end frame must be refused")
    check(refused("vidu_q4", {"duration_seconds": 5,
                              "resolution": res,
                              "start_image_png_b64": "x",
                              "reference_image_urls": ["r"]}),
          f"vidu_q4 {res} start plus references must be refused")
check(params_for({"duration_seconds": 15, "resolution": "4K",
                  "reference_image_urls": ["r"]},
                 "vidu_q4")["mode"] == "reference",
      "vidu_q4 4K reference plan")

check(params_for({"duration_seconds": 8, "resolution": "4K",
                  "reference_image_urls": ["r"]},
                 "veo3_lite")["mode"] == "reference",
      "veo3_lite 4K 8 second references")
check(refused("veo3_lite", {"duration_seconds": 8,
                            "resolution": "4K",
                            "aspect_ratio": "1:1"}),
      "veo3_lite 4K square must be refused")
check(params_for({"duration_seconds": 8, "resolution": "4K"},
                 "veo3_lite")["plan_segments"] == [8],
      "veo3_lite 4K 8s plan")

# -- real submits with stubs ---------------------------------------

jobs, captured = {}, {}


def _fake_post(job, url, headers, payload):
    captured["url"], captured["json"] = url, payload
    return {"task_id": "pin-1"}


def _boom(job, msg):
    raise RuntimeError(msg)


submit_ns = {
    "UNIFICALLY_VIDEO_MODELS": literal_assign("UNIFICALLY_VIDEO_MODELS"),
    "UNIFICALLY_BASE": "https://api.unifically.com",
    "jobs": jobs, "_submit_post": _fake_post, "controls": app.controls,
    "apply_video_controls": app.apply_video_controls,
    "_submit_failed": _boom,
    "_api_headers": lambda provider: {},
    "_beatapi_media_url": lambda ref, kind: (
        "https://media.example/" + kind + ".png"),
    "_beatapi_upload": lambda raw, filename, mime="x": "https://m/x",
    "requests": SimpleNamespace(get=lambda *a, **k: None),
    "meta": {}, "FILES_DIR": Path("/nonexistent"),
    "data_volume": SimpleNamespace(reload=lambda: None),
}
exec(fn_source("submit_unifically_job"), submit_ns)
submit = submit_ns["submit_unifically_job"]
BASE = {"duration": 5, "resolution": "480p", "aspect_ratio": "16:9",
        "mode": "text", "start_image": None, "end_image": None,
        "reference_image_urls": [], "reference_video_urls": [],
        "reference_audio_urls": []}


def drive(model, body=None, **over):
    params = {**BASE, **over}
    submit({"id": f"pin-{model}", "model": model}, body or {},
           params, "a test prompt")
    return captured["json"]


p = drive("kling45_preview", duration=45)
check(captured["url"].endswith("/v1/tasks")
      and p["model"] == "kuaishou/kling-4.5-preview-video"
      and p["input"] == {"prompt": "a test prompt", "duration": 45,
                         "mode": "draft", "aspect_ratio": "16:9"},
      f"kling45_preview text payload {p}")
p = drive("kling45_preview", resolution="1080p", mode="image",
          start_image="s", end_image="e")
check(p["input"]["mode"] == "pro"
      and p["input"]["start_frame_url"].endswith("first-frame.png")
      and p["input"]["end_frame_url"].endswith("last-frame.png")
      and "aspect_ratio" not in p["input"]
      and "reference_image_urls" not in p["input"],
      f"kling45_preview frame payload {p}")

p = drive("vidu_q4", resolution="2K", mode="image", start_image="s")
check(p["model"] == "vidu/q4"
      and p["input"]["resolution"] == "2k"
      and p["input"]["image_url"].endswith("first-frame.png")
      and "aspect_ratio" not in p["input"]
      and "reference_image_urls" not in p["input"],
      f"vidu_q4 2K image payload {p}")
p = drive("vidu_q4", resolution="4K", mode="reference",
          reference_image_urls=["r"])
check(p["input"]["resolution"] == "4k"
      and p["input"]["reference_image_urls"]
      and p["input"]["aspect_ratio"] == "16:9"
      and "image_url" not in p["input"],
      f"vidu_q4 4K reference payload {p}")

p = drive("veo3_lite", body={"seed": 7}, controls={"seed": 7, "allow_audio_filtered": False}, resolution="4K",
          duration=8, mode="image", start_image="s", end_image="e")
check(p["model"] == "google/veo-3.1-lite"
      and p["input"]["resolution"] == "4k"
      and p["input"]["seed"] == 7
      and p["input"]["start_image_url"].endswith("first-frame.png")
      and p["input"]["end_image_url"].endswith("last-frame.png")
      and "nsfw_check" not in p["input"],
      f"veo3_lite 4K payload {p}")

if failures:
    print(f"FAIL ({len(failures)})")
    for failure in failures:
        print(" -", failure)
    sys.exit(1)
print("PASS check_frontier_2026_12_15_lanes")
