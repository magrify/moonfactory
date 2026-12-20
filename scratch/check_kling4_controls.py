"""Local checks for the 2026-12-15 Kling 4.0 controls.

The safe set only. End frames reach every tier with the
documented field names. Kling 4.0 at 4K alone gets the
wider shapes, the sound pick and HDR or Dolby Vision at
their exact selected rates through quote, ceiling, hold
figures and settle. Lower tiers and other models refuse
every choice their routes do not document. No seed rides
a Kling payload. Drives the real validation, quote,
settle and submits with stubs. PAYLOAD-UNVERIFIED.
No Modal calls, no network, no generation.

Run:  modal-venv python scratch/check_kling4_controls.py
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


# -- shapes and prices ----------------------------------------------

check(app.HOUSE_ASPECTS == ("9:16", "16:9", "1:1"),
      "house shapes widened")
check(app.aspects_for("kling4", "4K")
      == ("9:16", "16:9", "1:1", "21:9", "4:3", "3:4", "auto"),
      "Kling 4K shapes")
for model, res in (("kling4", "720p"), ("kling4", "1080p"),
                   ("wan3", "1080p")):
    check(app.aspects_for(model, res) == app.HOUSE_ASPECTS,
          f"{model} {res} shapes widened")
check("aspects_for(\n            model, body.get(\"resolution\")"
      in fn_source("create_job_core"),
      "create gate does not read the per size shapes")

PICTURES = (("standard", 55.25, 44.11, 441.1, 553, 485.21, 609),
            ("hdr", 63.125, 50.41, 504.1, 632, 554.51, 696),
            ("dolby_vision", 67.875, 54.21, 542.1, 679, 596.31, 747))
for name, sell, owner, raw, debit, cap_raw, cap_bal in PICTURES:
    rates = pricing.rates_for_selection("kling4", "4K", name, RATES)
    check(pricing.frontier_lane("kling4", "4K", rates)
          ["sell_cents_per_second"] == sell, f"{name} customer rate")
    check(pricing.frontier_lane("kling4", "4K", rates, owner=True)
          ["sell_cents_per_second"] == owner, f"{name} owner rate")
    est = pricing.per_second_estimate("kling4", "4K", 10, 0.0, rates)
    check(round(est["raw_cost_cents"], 2) == raw
          and est["balance_debit_cents"] == debit
          and round(est["cap_raw_cents"], 2) == cap_raw
          and est["cap_balance_cents"] == cap_bal,
          f"{name} 10s estimate and hold figures {est}")
check(RATES["kling4"]["4K"] == 44.1, "shared rate table mutated")
for fn in ("_quote_for", "create_api_job", "settle_fal_job"):
    check("rates_for_selection" in fn_source(fn),
          f"{fn} does not price the selected picture")
check('hold_amount = est["cap_balance_cents"]'
      in fn_source("create_api_job")
      and 'ceiling_allows(user, est["cap_raw_cents"])'
      in fn_source("create_api_job"),
      "create hold or ceiling left the selected estimate")

# -- real shared validation ------------------------------------------


class _PinHTTPException(Exception):
    def __init__(self, status_code=None, detail=None):
        self.status_code = status_code
        self.detail = detail


ns = dict(vars(app))
ns["HTTPException"] = _PinHTTPException
exec(fn_source("_api_job_params"), ns)
params_for = ns["_api_job_params"]


def refused(model, body):
    try:
        params_for(body, model)
    except _PinHTTPException:
        return True
    return False


for aspect in app.KLING4_4K_ASPECTS:
    p = params_for({"duration_seconds": 10, "resolution": "4K",
                    "aspect_ratio": aspect}, "kling4")
    check(p["aspect_ratio"] == aspect and p["mode"] == "text",
          f"4K text shape {aspect}")
p = params_for({"duration_seconds": 10, "resolution": "4K",
                "aspect_ratio": "4:3",
                "reference_image_urls": ["r"]}, "kling4")
check(p["aspect_ratio"] == "4:3" and p["mode"] == "reference",
      "4K reference shape")
for aspect in ("21:9", "4:3", "3:4", "auto"):
    for model, res in (("kling4", "720p"), ("kling4", "1080p"),
                       ("wan3", "1080p")):
        check(refused(model, {"duration_seconds": 10,
                              "resolution": res,
                              "aspect_ratio": aspect}),
              f"{aspect} must be refused on {model} {res}")
p = params_for({"duration_seconds": 10, "resolution": "4K",
                "aspect_ratio": "21:9", "start_image_png_b64": "s",
                "end_image_png_b64": "e"}, "kling4")
check(p["aspect_ratio"] == "auto" and p["mode"] == "image",
      "4K frame job follows its first frame")
for res in ("720p", "1080p", "4K"):
    check(refused("kling4", {"duration_seconds": 10,
                             "resolution": res,
                             "end_image_png_b64": "e"}),
          f"{res} end frame without start must be refused")
    check(params_for({"duration_seconds": 10, "resolution": res,
                      "start_image_png_b64": "s",
                      "end_image_png_b64": "e"},
                     "kling4")["end_image"] == "e",
          f"{res} end frame passes")
check(refused("kling4", {"duration_seconds": 45, "resolution": "4K",
                         "start_image_png_b64": "s",
                         "end_image_png_b64": "e"}),
      "chained end frame must be refused")
check(len(params_for({"duration_seconds": 45, "resolution": "4K",
                      "start_image_png_b64": "s"},
                     "kling4")["plan_segments"]) > 1,
      "start image alone keeps chained lengths")
check(refused("kling4", {"duration_seconds": 10, "resolution": "4K",
                         "start_image_png_b64": "s",
                         "end_image_png_b64": "e",
                         "reference_image_urls": ["r"]}),
      "end frame with references must be refused")
check(refused("pixverse_v7", {"duration_seconds": 10,
                              "resolution": "720p",
                              "start_image_png_b64": "s",
                              "end_image_png_b64": "e"}),
      "PixVerse end frame still refused")

p = params_for({"duration_seconds": 10, "resolution": "4K",
                "native_audio": False, "dynamic_range": "hdr"},
               "kling4")
check(p["native_audio"] is False and p["dynamic_range"] == "hdr",
      "4K sound off and HDR pass")
check(params_for({"duration_seconds": 10, "resolution": "4K"},
                 "kling4")["native_audio"] is True,
      "sound defaults on")
for model, res in (("kling4", "720p"), ("kling4", "1080p"),
                   ("wan3", "1080p")):
    check(refused(model, {"duration_seconds": 10, "resolution": res,
                          "native_audio": False}),
          f"sound off must be refused on {model} {res}")
for model, res in (("kling4", "720p"), ("kling4", "1080p"),
                   ("pixverse_v7", "2K"), ("wan3", "1080p")):
    for name in ("hdr", "dolby_vision"):
        check(refused(model, {"duration_seconds": 10,
                              "resolution": res,
                              "dynamic_range": name}),
              f"{name} must be refused on {model} {res}")
check(refused("kling4", {"duration_seconds": 10, "resolution": "4K",
                         "dynamic_range": "vivid"}),
      "unknown picture must be refused")
check(refused("kling4", {"duration_seconds": 10, "resolution": "4K",
                         "native_audio": "off"}),
      "sound choice must be a boolean")

# -- real quote and settle --------------------------------------------

ceilings = []
ns.update({
    "api_lane_state": lambda model: {"paused": False},
    "rate_table": lambda: {"rates": RATES},
    "os": SimpleNamespace(environ={"K": "1"}),
    "PROVIDER_KEY_ENV": {"unifically": "K", "framehush": "K"},
    "is_owner": lambda u: bool(u.get("is_owner")),
    "included_budget_remaining": lambda u: 0.0,
    "ceiling_allows": lambda u, cap: ceilings.append(cap) or True,
})
exec(fn_source("_quote_for"), ns)
for name, sell, owner, raw, debit, cap_raw, cap_bal in PICTURES:
    p = params_for({"duration_seconds": 10, "resolution": "4K",
                    "dynamic_range": name, "native_audio": False},
                   "kling4")
    q = ns["_quote_for"]({"plan": "free", "balance_cents": 100000},
                         "kling4", p)
    check(q["balance_debit_cents"] == debit
          and "cap_cents" not in q and "raw_cost_cents" not in q
          and round(ceilings[-1], 2) == cap_raw
          and q["dynamic_range"] == name
          and q["native_audio"] is False,
          f"{name} quote and ceiling {q}")

jobs = {}
user = {"id": "u1", "balance_cents": 0, "is_owner": False,
        "usage": {"included_cost_cents": 596.31}}
ns.update({"jobs": jobs, "users": {"id:u1": user},
           "save_user": lambda u: None,
           "usage": lambda u: u["usage"],
           "included_cost_used": lambda u: u["usage"]["included_cost_cents"]})
exec(fn_source("settle_fal_job"), ns)
job = {"id": "hdr", "user_id": "u1", "model": "kling4",
       "resolution": "4K", "dynamic_range": "hdr",
       "duration_seconds": 10, "hold_kind": "balance",
       "hold_amount": 696, "cap_raw_cents": 554.51}
ns["settle_fal_job"](job)
check(job["charged_cents"] == 632 and job["raw_cost_cents"] == 504.1
      and user["balance_cents"] == 64,
      f"HDR balance settle {job} {user}")
job = {"id": "dv", "user_id": "u1", "model": "kling4",
       "resolution": "4K", "dynamic_range": "dolby_vision",
       "duration_seconds": 10, "hold_kind": "included",
       "hold_amount": 596.31, "cap_raw_cents": 596.31}
ns["settle_fal_job"](job)
check(job["budget_cost_cents"] == 542.1
      and round(user["usage"]["included_cost_cents"], 2) == 542.1,
      f"Dolby Vision included settle {job} {user}")

# -- real submits with stubs -------------------------------------------

captured = {}


def _fake_post(job, url, headers, payload):
    captured["url"], captured["json"] = url, payload
    return {"id": "pin-1", "task_id": "pin-1"}


def _boom(job, msg):
    raise RuntimeError(msg)


BASE = {"duration": 10, "resolution": "720p", "aspect_ratio": "16:9",
        "mode": "text", "start_image": None, "end_image": None,
        "reference_image_urls": [], "reference_video_urls": [],
        "reference_audio_urls": [], "native_audio": True,
        "dynamic_range": "standard"}
media = lambda ref, kind: f"https://media.example/{kind}/{ref}"  # noqa: E731

fh_ns = {"FRAMEHUSH_VIDEO_MODELS": literal_assign("FRAMEHUSH_VIDEO_MODELS"),
         "FRAMEHUSH_BASE": "https://www.framehush.com", "jobs": {},
         "_submit_post": _fake_post, "_submit_failed": _boom,
         "controls": app.controls,
         "apply_video_controls": app.apply_video_controls,
         "_api_headers": lambda provider: {},
         "_framehush_media_url": media}
exec(fn_source("submit_framehush_job"), fh_ns)
for res in ("720p", "1080p"):
    fh_ns["submit_framehush_job"](
        {"id": "pin", "model": "kling4"},
        {"seed": 7, "negative_prompt": "no text"},
        {**BASE, "resolution": res, "mode": "image",
         "start_image": "s", "end_image": "e"}, "a test prompt")
    p = captured["json"]
    check(p["first_frame"].endswith("first-frame/s")
          and p["last_frame"].endswith("last-frame/e")
          and "seed" not in p and "negative_prompt" not in p
          and "dynamic_range" not in p and "native_audio" not in p,
          f"{res} frame payload {p}")

ua_ns = {"UNIFICALLY_VIDEO_MODELS": literal_assign("UNIFICALLY_VIDEO_MODELS"),
         "UNIFICALLY_BASE": "https://api.unifically.com", "jobs": {},
         "_submit_post": _fake_post, "_submit_failed": _boom,
         "controls": app.controls,
         "apply_video_controls": app.apply_video_controls,
         "_api_headers": lambda provider: {},
         "_beatapi_media_url": media,
         "_beatapi_upload": lambda raw, filename, mime="x": "https://m/x",
         "requests": SimpleNamespace(get=lambda *a, **k: None),
         "meta": {}, "FILES_DIR": Path("/nonexistent"),
         "data_volume": SimpleNamespace(reload=lambda: None)}
exec(fn_source("submit_unifically_job"), ua_ns)


def drive4k(**over):
    ua_ns["submit_unifically_job"](
        {"id": "pin", "model": "kling4"},
        {"seed": 7, "negative_prompt": "no text"},
        {**BASE, "resolution": "4K", **over}, "a test prompt")
    return captured["json"]


p = drive4k(aspect_ratio="21:9", native_audio=False,
            dynamic_range="hdr")
check(p["model"] == "kuaishou/kling-4.0-video"
      and p["input"]["mode"] == "4k"
      and p["input"]["aspect_ratio"] == "21:9"
      and p["input"]["native_audio"] is False
      and p["input"]["dynamic_range"] == "hdr"
      and "seed" not in p["input"]
      and "negative_prompt" not in p["input"],
      f"4K text HDR payload {p}")
p = drive4k(mode="image", aspect_ratio="21:9", start_image="s",
            end_image="e", dynamic_range="dolby_vision")
check(p["input"]["video_mode"] == "start_end_frame"
      and p["input"]["start_frame_url"].endswith("first-frame/s")
      and p["input"]["end_frame_url"].endswith("last-frame/e")
      and p["input"]["aspect_ratio"] == "auto"
      and p["input"]["dynamic_range"] == "dolby_vision"
      and "keyframe_urls" not in p["input"]
      and "start_image_url" not in p["input"]
      and "end_image_url" not in p["input"],
      f"4K frame payload {p}")
p = drive4k(mode="reference", aspect_ratio="3:4",
            reference_image_urls=["r"])
check(p["input"]["video_mode"] == "elements"
      and p["input"]["image_urls"]
      and p["input"]["aspect_ratio"] == "3:4"
      and p["input"]["dynamic_range"] == "standard"
      and p["input"]["native_audio"] is True,
      f"4K reference payload {p}")

# -- studio, config and pricing surfaces -------------------------------

for want in ("Object.assign(want, laneControlFields())",
             "...magi2Fields, ...laneFields, ...laneControlFields()",
             "(model === 'kling4' || model === 'pixverse_v7' || migratedLane) ? {}",
             "dynamic_range_sell_cents_per_second",
             '"controls":', "fields.end_image_png_b64 = endImageB64"):
    check(want in SRC, f"surface lost {want}")
check('"native_audio": job.get("native_audio", True)'
      in fn_source("_chain_segment_done")
      and '"dynamic_range": job.get("dynamic_range")'
      in fn_source("_chain_segment_done"),
      "chain segments lost the Kling choices")
# Exact composer re-pin (2026-12-19): the static Kling panel
# is gone. Its audio and picture choices are the model's
# served control sets (the config carries them through
# model_controls), rendered by the composer's generic control
# renderer; the copy scan runs over that served shape.
_k4 = app.model_controls("kling4")
check(any("native_audio" in v for v in _k4.values()),
      "the Kling audio choice moved")
check(any("dynamic_range" in v for v in _k4.values()),
      "the Kling picture choice moved")
block = str(_k4)
for bad in ("FrameHush", "UnificAlly", "Kie", "50.4", "54.2", ";"):
    check(bad not in block, f"Kling studio copy carries {bad}")

if failures:
    print(f"FAIL ({len(failures)})")
    for failure in failures:
        print(" -", failure)
    sys.exit(1)
print("PASS check_kling4_controls")
