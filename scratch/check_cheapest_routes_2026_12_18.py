"""Cheapest-route pass (2026-12-18). Mocks only, no network
or spend.

Kling 4.5 Preview rerouted UnificAlly -> Kie (Kie's own
pricing page, read 2026-12-18: $0.044/s at 480p, $0.177/s
at 1080p); the UnificAlly rates sit in DISPLACED_RATES and
its submit stays wired as the spare. BeatAPI is cheaper
at 1080p ($0.1576/s) but its account balance is $0, so
Kie is the wired route.

Kling 3.0 silent text/image jobs sell on the active
ToAPIs basis (true cost x 1.25: 7.513c at 720p, 10.013c
at 1080p) instead of the frozen Kie shelf; sound and
reference cells are unchanged.

Vidu Q2 is priced per finished video on its fal route
(fal's own model-page wording, read 2026-12-18: $0.30
per 720p video; 1080p $0.20 per video plus $0.10 per
video second) through the flat-per-clip tables, and the
lane unpauses. It sells only 720p and 1080p: fal's Q2
tiers are 360p / 520p / 720p / 1080p, so the shelf's
480p tier has no fal per-video price.
"""
import ast
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))
import app, pricing  # noqa: E402

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)


# -- Kling 4.5 Preview: Kie at 480p, FrameHush 53 at 1080p --
# Domination wave 3 (2026-12-28): 1080p moved from Kie
# ($0.177/s) to FrameHush channel 53 ($0.08/s, account
# capture 2026-12-21); 480p stays on Kie ($0.044/s against
# the channel's $0.05/s). The base route and the 480p pins
# are unchanged from the 2026-12-18 pass; the Kie 1080p rate
# is displaced, not deleted.
check(app.provider_for("kling45_preview") == "kie", "kling45 route")
check(app.provider_for("kling45_preview", resolution="480p") == "kie",
      "kling45 480p route")
check(app.provider_for("kling45_preview", resolution="1080p")
      == "framehush", "kling45 1080p route")
rates45 = pricing.PROVIDER_RATES_CENTS_PER_SECOND["kling45_preview"]
check(rates45 == {"480p": 4.4, "1080p": 8.0}, f"kling45 rates {rates45}")
check(pricing.DISPLACED_RATES_CENTS_PER_SECOND["kling45_preview_unifically"]
      == {"480p": 5.5, "1080p": 20.6}, "kling45 displaced rates")
check(pricing.DISPLACED_RATES_CENTS_PER_SECOND["kling45_preview_kie"]
      == {"1080p": 17.7}, "kling45 displaced kie rate")
check(pricing.frontier_lane("kling45_preview", "480p")
      ["sell_cents_per_second"] == 5.625, "kling45 480p sell")
check(pricing.frontier_lane("kling45_preview", "1080p")
      ["sell_cents_per_second"] == 10.125, "kling45 1080p sell")
check(pricing.frontier_lane("kling45_preview", "480p", owner=True)
      ["sell_cents_per_second"] == 4.41, "kling45 owner raw")
check(pricing.frontier_lane("kling45_preview", "1080p", owner=True)
      ["sell_cents_per_second"] == 8.01, "kling45 1080p owner raw")

# Mock the exact Kie builder from app.py.
SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)


def source_of(name):
    for node in ast.walk(TREE):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return ast.get_source_segment(SRC, node)
    raise AssertionError(name)


posts, failed = [], []
ns = dict(vars(app))
ns.update({
    "jobs": {}, "KIE_BASE": "https://api.kie.ai",
    "_api_headers": lambda p: {},
    "_beatapi_media_url": lambda v, k: f"https://media/{k}.png",
    "_submit_post": lambda j, u, h, p: (
        posts.append((u, p)), {"data": {"taskId": "t1"}})[1],
    "_submit_failed": lambda j, d: (_ for _ in ()).throw(
        AssertionError(d)),
    "apply_video_controls": lambda *a: None,
})
exec(source_of("_submit_kie_kling45"), ns)
check("_submit_kie_kling45(job, params, prompt)" in SRC,
      "kling45 kie dispatch")

params = {"mode": "text", "resolution": "480p", "duration": 10,
          "aspect_ratio": "16:9", "start_image": None,
          "end_image": None, "controls": {}}
ns["_submit_kie_kling45"]({"id": "j1", "model": "kling45_preview"},
                          params, "prompt")
url, out = posts[-1]
check(url.endswith("/api/v1/jobs/createTask"), "kling45 url")
check(out["model"] == "kling-4.5-preview/text-to-video",
      f"kling45 text slug {out}")
check(out["input"] == {"prompt": "prompt", "duration": 10,
                       "resolution": "480p",
                       "aspect_ratio": "16:9"},
      f"kling45 text payload {out}")

params = {"mode": "image", "resolution": "1080p", "duration": 7,
          "aspect_ratio": "auto", "start_image": "a",
          "end_image": "b", "controls": {}}
ns["_submit_kie_kling45"]({"id": "j2", "model": "kling45_preview"},
                          params, "prompt")
url, out = posts[-1]
check(out["model"] == "kling-4.5-preview/image-to-video",
      f"kling45 image slug {out}")
check(out["input"] == {
    "prompt": "prompt", "duration": 7, "resolution": "1080p",
    "first_frame_url": "https://media/first-frame.png",
    "last_frame_url": "https://media/last-frame.png"},
    f"kling45 image payload {out}")

try:
    ns["_submit_kie_kling45"](
        {"id": "j3", "model": "kling45_preview"},
        {"mode": "reference", "resolution": "480p", "duration": 5,
         "aspect_ratio": "16:9", "controls": {}}, "prompt")
    check(False, "kling45 reference mode must fail on Kie")
except AssertionError as exc:
    check("no kie route" in str(exc), f"kling45 reference fail {exc}")

# -- Kling 3.0 silent tier on the ToAPIs basis ---------------
for mode in ("text", "image"):
    e = pricing.per_second_estimate(
        "kling3", "720p", 5, mode=mode, controls={"audio": False})
    check(e["sell_cents_per_second"] == 7.513,
          f"kling3 silent 720p {mode} {e['sell_cents_per_second']}")
    check(e["balance_debit_cents"] == 38, "kling3 silent debit")
    e = pricing.per_second_estimate(
        "kling3", "1080p", 5, mode=mode, controls={"audio": False})
    check(e["sell_cents_per_second"] == 10.013,
          f"kling3 silent 1080p {mode} {e['sell_cents_per_second']}")
    e = pricing.per_second_estimate(
        "kling3", "720p", 5, mode=mode, controls={"audio": True})
    check(e["sell_cents_per_second"] == 9.666,
          "kling3 sound cell moved")
e = pricing.per_second_estimate(
    "kling3", "720p", 5, mode="reference", controls={"audio": False})
check(e["sell_cents_per_second"] == 8.525,
      "kling3 silent reference shelf moved")

# -- Vidu Q2 per-video pricing -------------------------------
check(pricing.MODEL_RESOLUTIONS["vidu_q2"] == ("720p", "1080p"),
      "vidu_q2 sold tiers")
check(pricing.flat_clip_cost_cents("vidu_q2", "720p") == 30.0,
      "vidu_q2 720p flat")
check(pricing.flat_clip_cost_cents("vidu_q2", "1080p") == 20.0,
      "vidu_q2 1080p flat part")
check(pricing.flat_clip_per_second_cents("vidu_q2", "1080p") == 10.0,
      "vidu_q2 1080p per-second part")
check(pricing.flat_clip_per_second_cents("vidu_q2", "720p") is None,
      "vidu_q2 720p has no per-second part")
check(pricing.flat_clip_segments("vidu_q2", 5) == 1, "vidu_q2 segments 5")
check(pricing.flat_clip_segments("vidu_q2", 30) == 3, "vidu_q2 segments 30")
check(round(pricing.flat_clip_raw_cents("vidu_q2", "720p", 5), 2) == 30.05,
      "vidu_q2 720p raw")
check(round(pricing.flat_clip_raw_cents("vidu_q2", "1080p", 5), 2) == 70.05,
      "vidu_q2 1080p raw")
check(round(pricing.flat_clip_raw_cents("vidu_q2", "1080p", 10), 2) == 120.1,
      "vidu_q2 1080p raw 10s")
e = pricing.per_second_estimate("vidu_q2", "720p", 5, mode="text")
check(e["balance_debit_cents"] == 39, f"vidu_q2 720p debit {e}")
check(round(e["raw_cost_cents"], 2) == 30.05, "vidu_q2 quote raw")
e = pricing.per_second_estimate("vidu_q2", "1080p", 5, mode="text")
check(e["balance_debit_cents"] == 89, f"vidu_q2 1080p debit {e}")
e = pricing.per_second_estimate("vidu_q2", "720p", 5, mode="text",
                                owner=True)
check(e["balance_debit_cents"] == 31, "vidu_q2 owner debit")
pic = pricing.frontier_lane("vidu_q2", "720p")
check(pic.get("cost_basis") == "flat_per_clip"
      and pic.get("flat_clip_cost_cents") == 30.0,
      "vidu_q2 frontier flat picture")
check(app.offered_resolutions(
    "vidu_q2", pricing.PROVIDER_RATES_CENTS_PER_SECOND)
    == ["720p", "1080p"], "vidu_q2 offered resolutions")

if failures:
    print("FAIL")
    [print(" -", x) for x in failures]
    sys.exit(1)
print("PASS cheapest routes 2026-12-18")
