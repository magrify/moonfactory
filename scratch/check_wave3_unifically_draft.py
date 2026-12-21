"""Local checks for the 2026-12-20 cheapest-route wave 3
UnificAlly additions.

Pins:

- the two verified price corrections (Wan 2.6 Image raw
  2.7 -> 2.1, Qwen Image 2.0 Pro raw 6.75 -> 5.25, both
  read on UnificAlly's current docs and pricing page the
  same day), their customer prices, and Wan 2.6 Image's
  tier band moving from $$ to $ on the corrected price;
- the one genuinely new live UnificAlly lane, Seedance
  2.5 Draft: picker entry, per-second lane on UnificAlly,
  the published 480p $0.13/s basis, native 4-30s lengths,
  reference caps (30 images, no reference videos, 10
  audios), no image mode (the route's frame mode needs a
  first and last frame together), no chained lengths,
  and its driven submit payloads (text and reference)
  through the shared UnificAlly submit with fakes;
- the retired UnificAlly models are NOT wired: Qwen
  Image Max, Qwen Image Plus, Qwen Image, Wan 2.5 Image,
  Wan 2.2 Image and Wan 2.2 Flash Image were all retired
  on UnificAlly on 2026-10-24 (their own model pages say
  so), even though the pricing page still lists them.

No Modal calls, no network, no generation.

Run:  modal-venv python scratch/check_wave3_unifically_draft.py
"""
import ast
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))

import app  # noqa: E402
import controls  # noqa: E402
import pricing  # noqa: E402

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)
    return cond


SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)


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


# -- the price corrections ------------------------------------

check(pricing.IMAGE_LANES["wan26_image"]["raw_cents"]["square"] == 2.1,
      "wan26_image raw is not the corrected 2.1")
check(pricing.image_lane_price("wan26_image", "square") == (2.1, 2.625),
      "wan26_image customer price did not follow the correction")
check(app.image_lane_tier("wan26_image") == 1,
      "wan26_image tier did not move to the $ band")
check(" · $" in pricing.IMAGE_LANES["wan26_image"]["label"]
      and "$$" not in pricing.IMAGE_LANES["wan26_image"]["label"],
      "wan26_image label still carries the $$ marks")
check(pricing.IMAGE_LANES["qwen_image20_pro"]["raw_cents"]["square"]
      == 5.25, "qwen_image20_pro raw is not the corrected 5.25")
check(pricing.image_lane_price("qwen_image20_pro", "square")
      == (5.25, 6.5625),
      "qwen_image20_pro customer price did not follow the correction")
check(app.image_lane_tier("qwen_image20_pro") == 3,
      "qwen_image20_pro tier moved off the $$$ band")

# -- Seedance 2.5 Draft is a complete lane ---------------------

model_ids = {m["id"] for m in app.MODELS}
check("seedance25_draft" in model_ids, "draft missing from MODELS")
entry = next(m for m in app.MODELS if m["id"] == "seedance25_draft")
check(entry.get("paid_only") is True, "draft is not paid_only")
check("seedance25_draft" in app.PER_SECOND_MODELS,
      "draft missing from PER_SECOND_MODELS")
check(app.MODEL_PROVIDER.get("seedance25_draft") == "unifically",
      "draft does not resolve to unifically")
check(pricing.PROVIDER_RATES_CENTS_PER_SECOND.get("seedance25_draft")
      == {"480p": 13.0}, "draft basis row drifted")
check(pricing.MODEL_RESOLUTIONS.get("seedance25_draft") == ("480p",),
      "draft sells a tier besides 480p")
check(pricing.frontier_lane("seedance25_draft", "480p")
      ["sell_cents_per_second"] == 16.375, "draft customer sell drifted")
check(pricing.frontier_lane("seedance25_draft", "480p", owner=True)
      ["sell_cents_per_second"] == 13.01, "draft owner sell drifted")
check(app.native_lengths("seedance25_draft") == list(range(4, 31)),
      "draft native lengths are not 4-30 whole seconds")
check(app.ref_caps_for("seedance25_draft") == (30, 0, 10),
      "draft reference caps drifted")
check(app.VIDEO_ASPECTS["seedance25_draft"]["image"] == (),
      "draft sells an image mode its route cannot take")
check("seedance25_draft" not in app.CHAIN_CONTINUATION_MODELS,
      "draft grew chained lengths")
check("seedance25_draft" in app.LANE_AUDIO, "draft missing LANE_AUDIO")
check(app.PROMPT_MAX_CHARS_BY_MODEL.get("seedance25_draft") == 5000,
      "draft prompt cap drifted")
UA_MAP = literal_assign("UNIFICALLY_VIDEO_MODELS")
check(UA_MAP.get("seedance25_draft")
      == ("bytedance/seedance-2.5-draft", "seedance"),
      "draft missing from the UnificAlly submit map")

# -- driven submits (fakes, no network) -------------------------

jobs = {}
captured = {}


def _fake_submit_post(job, url, headers, payload):
    captured["url"] = url
    captured["json"] = payload
    return {"task_id": "ua-draft-pin", "status": "processing"}


def _boom(job, msg):
    raise RuntimeError(f"unexpected submit failure: {msg}")


class _FakeMediaResp:
    content = b"pin-media-bytes"

    def raise_for_status(self):
        pass


submit_ns = {
    "UNIFICALLY_VIDEO_MODELS": UA_MAP,
    "UNIFICALLY_BASE": "https://api.unifically.com",
    "jobs": jobs, "controls": app.controls,
    "apply_video_controls": app.apply_video_controls,
    "_submit_post": _fake_submit_post,
    "_submit_failed": _boom,
    "_api_headers": lambda provider: {"Authorization": "Bearer <redacted>"},
    "_beatapi_media_url": lambda ref, kind: (
        "https://media.example/" + kind + ".png"),
    "_beatapi_upload": lambda raw, filename, mime="application/octet-stream": (
        "https://media.example/" + filename.rsplit(".", 1)[0] + ".png"),
    "requests": SimpleNamespace(
        get=lambda url, timeout=None: _FakeMediaResp()),
    "meta": {},
    "FILES_DIR": Path("/nonexistent-pin-dir"),
    "data_volume": SimpleNamespace(reload=lambda: None),
}
exec(fn_source("submit_unifically_job"), submit_ns)
submit = submit_ns["submit_unifically_job"]

BASE_PARAMS = {"duration": 8, "resolution": "480p",
               "aspect_ratio": "16:9", "mode": "text",
               "start_image": None, "end_image": None,
               "reference_image_urls": [],
               "reference_video_urls": [],
               "reference_audio_urls": []}


def drive(model, **over):
    params = dict(BASE_PARAMS)
    params.update(over)
    job = {"id": f"pin-{model}", "model": model, "status": "queued"}
    submit(job, {}, params, "a test prompt")
    return captured["json"]


p = drive("seedance25_draft", mode="text")
check(p["model"] == "bytedance/seedance-2.5-draft",
      "draft text submit slug")
check(p["input"]["resolution"] == "480p"
      and p["input"]["duration"] == 8
      and p["input"]["generate_audio"] is True,
      "draft text payload shape")

p = drive("seedance25_draft", mode="reference",
          reference_image_urls=["data:img"],
          reference_audio_urls=["data:aud"])
check(p["input"]["image_urls"]
      == ["https://media.example/reference-image.png"]
      and p["input"]["audio_urls"]
      == ["https://media.example/reference-audio.png"]
      and "video_urls" not in p["input"],
      "draft reference payload carries a video leg it does not sell")

# -- the retired models stay unwired ----------------------------

for lane_id in ("qwen_image_max", "qwen_image_plus", "qwen_image",
                "wan25_image", "wan22_image", "wan22_flash_image"):
    check(lane_id not in pricing.IMAGE_LANES,
          f"retired UnificAlly model {lane_id} was wired as a lane")
for endpoint in ("alibaba/qwen-image-max", "alibaba/qwen-image-plus",
                 "alibaba/qwen-image", "alibaba/wan-2.5-image",
                 "alibaba/wan-2.2-image", "alibaba/wan-2.2-flash-image"):
    check(all(lane.get("endpoint") != endpoint
              for lane in pricing.IMAGE_LANES.values()),
          f"retired UnificAlly endpoint {endpoint} is wired")

if failures:
    print(f"FAIL ({len(failures)})")
    for failure in failures:
        print(" -", failure)
    sys.exit(1)
print("check_wave3_unifically_draft: PASS")
