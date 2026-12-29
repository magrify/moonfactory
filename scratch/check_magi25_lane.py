"""Local checks for the MAGI-2.5 lane (wired 2026-12-29,
frontier auto-wire sweep).

Sand AI released MAGI-2.5 on 2026-12-28. The maker's own
hosting is Higgsfield subscription credits, which fails
the pay-as-you-go money rules, so the lane rides BeatAPI
(a supplier Moonfactory already uses and holds a key
for), which serves the model as magi-2.5-beta on
POST /v1/videos/tasks (BeatAPI's own docs page and live
pricing card, read 2026-12-29: group "Magi 2.5 Beta",
spec magi-2.5-beta-call at $1.20).

Pins the lane's shape so a later edit cannot quietly
break it:

- MAGI-2.5 is a real picker entry under its own name,
  paid only, a flat-per-clip lane routed to BeatAPI (the
  shared BeatAPI video submit, model id magi-2.5-beta),
  with the BEATAPI_KEY env mapping and the supplier's
  own submit and mirror dispatch already wired;
- the governing cost is the flat $1.20 per video at any
  duration in FLAT_CLIP_COST_CENTS (120c at 1080p, the
  model's only resolution); the rate table carries only
  the worst-case per-second ceiling, 120c at the lane's
  shortest sold length of 4 seconds = 30.0c/s, exactly
  the established flat-lane pattern;
- pricing is the STANDARD markup: the customer debit is
  built from the flat cost through customer_debit_cents
  (the flat cost x1.25 is 150c; the shelf post figure
  the flat machinery builds on adds its per-second
  figure on top, so the actual debit is 151c at 4 and 5
  seconds and 154c at 30, the same shape every flat lane
  carries), the owner pays the raw cost rounded up
  (121c), and the lane carries no Higgsfield comparison
  figure and no policy or public-price cap entry (the
  maker's hosting publishes no honest per-second
  figure);
- the lane's lengths are exactly the model's published
  4 to 30 whole seconds: one flat price buys any of
  them (one flat segment), no chained lengths past 30
  (the route takes no first frame, so a continuation
  segment cannot start from a previous segment's last
  frame, and the lane stays out of
  CHAIN_CONTINUATION_MODELS);
- modes are text or references only: reference caps are
  BeatAPI's documented (10 images, 5 videos, 5 audios)
  with a 30 second total cap on reference video, the
  prompt cap is BeatAPI's 15,000 characters, the aspect
  set is BeatAPI's six ratios for text and reference,
  and a start or end frame input is REFUSED at
  validation in _api_job_params rather than silently
  dropped (the route has no frame fields);
- the audio record says the model always generates its
  soundtrack (generate_audio false is refused upstream),
  and the shared BeatAPI submit sends generate_audio
  true for this lane (the lane is in
  BEATAPI_AUDIO_MODELS) and never sends it false; the
  driven payload below proves the model id, the 1080p
  resolution, the aspect, and all three reference legs.

The lane is PAYLOAD-UNVERIFIED: no proof job ran
(MODAL SPEND: NONE AUTHORIZED).

No Modal calls, no network, no generation.

Run:  modal-venv python scratch/check_magi25_lane.py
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


def func_src(name):
    for node in ast.walk(TREE):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and node.name == name:
            return ast.get_source_segment(SRC, node) or ""
    return ""


def literal_assign(name):
    for node in ast.walk(TREE):
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == name
                for t in node.targets):
            return ast.literal_eval(node.value)
    return None


def _boom(job, msg):
    raise RuntimeError(f"unexpected submit failure: {msg}")


# -- picker entry and routing ------------------------------------------

model_ids = {m["id"] for m in app.MODELS}
check("magi25" in model_ids, "magi25 missing from MODELS")
entry = next(m for m in app.MODELS if m["id"] == "magi25")
check(entry.get("label") == "MAGI-2.5",
      "magi25 label is not its own name MAGI-2.5")
check(entry.get("paid_only") is True,
      "magi25 is not paid_only (an API-cost lane is never free)")
check(app.MODEL_TAGLINES.get("magi25", "").startswith("MAGI-2.5."),
      "magi25 has no tagline of its own")
check("magi25" in app.PER_SECOND_MODELS,
      "magi25 missing from PER_SECOND_MODELS")
check(app.MODEL_PROVIDER.get("magi25") == "beatapi",
      "magi25 does not route to beatapi")
check(app.provider_for("magi25", "1080p") == "beatapi",
      "provider_for does not resolve magi25 to beatapi")
check(app.PROVIDER_KEY_ENV.get("beatapi") == "BEATAPI_KEY",
      "beatapi key env missing")
check("beatapi" in app.URL_RESULT_PROVIDERS,
      "beatapi missing from URL_RESULT_PROVIDERS")
check("magi25" not in app.UNPROVEN_LANES,
      "magi25 is submission-gated in UNPROVEN_LANES "
      "(the lane ships live like the sweeps before it)")

# -- pricing: flat cost, worst-case ceiling row, standard markup --------

check(pricing.FLAT_CLIP_COST_CENTS.get("magi25")
      == {"1080p": 120.0},
      "magi25 flat clip cost drifted from BeatAPI's $1.20")
check(pricing.flat_clip_cost_cents("magi25", "1080p") == 120.0,
      "flat_clip_cost_cents does not resolve magi25 at 120c")
check(pricing.PROVIDER_RATES_CENTS_PER_SECOND.get("magi25")
      == {"1080p": 30.0},
      "magi25 rate row is not the worst-case ceiling "
      "120c / 4s = 30.0c/s")
check(pricing.MODEL_RESOLUTIONS.get("magi25") == ("1080p",),
      "magi25 resolutions drifted from 1080p only")
check(app.offered_resolutions(
          "magi25", pricing.PROVIDER_RATES_CENTS_PER_SECOND)
      == ["1080p"],
      "magi25 does not offer exactly its one tier")
check(pricing.flat_clip_segments("magi25", 4) == 1
      and pricing.flat_clip_segments("magi25", 30) == 1,
      "one flat price does not buy every native length")
check("magi25" not in pricing.HIGGSFIELD_POLICY_CENTS_PER_SECOND,
      "magi25 gained a policy-table entry (no honest "
      "Higgsfield figure exists for it)")
check("magi25" not in pricing.PUBLIC_PRICE_SELL_CAPS_CENTS_PER_SECOND,
      "magi25 gained a public price cap entry")
check("magi25" not in pricing.SHELF_PROVIDER_RATES_CENTS_PER_SECOND,
      "magi25 gained a shelf freeze (its shelf was built "
      "on the BeatAPI route it still rides)")
rates = pricing.PROVIDER_RATES_CENTS_PER_SECOND
lane = pricing.frontier_lane("magi25", "1080p", rates)
check(lane["pricing_basis"] == "standard",
      "magi25 does not resolve on the standard basis")
check(lane["cost_cents_per_second"] == 30.01,
      "magi25 reported cost is not the ceiling rate + post")
check(lane["sell_cents_per_second"] == 37.625,
      "magi25 customer rate is not the ceiling shelf x1.25")
check(lane["minimum_cents_per_second"] == 37.625,
      "magi25 customer minimum is not the x1.25 floor")
check(lane["can_undercut"] is None
      and lane["higgsfield_effective_cents_per_second"] is None,
      "magi25 carries an invented Higgsfield figure")
check(lane["flat_clip_cost_cents"] == 120.0
      and lane["cost_basis"] == "flat_per_clip",
      "magi25 frontier picture lost its flat per-clip basis")
owner_lane = pricing.frontier_lane("magi25", "1080p", rates,
                                   owner=True)
check(owner_lane["sell_cents_per_second"] == 30.01,
      "magi25 owner rate is not the raw ceiling cost")
for seconds, raw, debit in ((4, 120.04, 151), (5, 120.05, 151),
                            (30, 120.3, 154)):
    est = pricing.per_second_estimate("magi25", "1080p",
                                      seconds, 0.0, rates)
    check(round(est["raw_cost_cents"], 2) == raw,
          f"magi25 {seconds}s raw cost is not the flat "
          f"120c + post (got {est['raw_cost_cents']})")
    check(est["balance_debit_cents"] == debit,
          f"magi25 {seconds}s customer debit drifted "
          f"(got {est['balance_debit_cents']}, want {debit})")
    check(est["balance_debit_cents"] > est["raw_cost_cents"],
          f"magi25 {seconds}s customer debit carries no markup")
    owner_est = pricing.per_second_estimate(
        "magi25", "1080p", seconds, 0.0, rates, owner=True)
    check(owner_est["balance_debit_cents"] == 121,
          f"magi25 {seconds}s owner debit is not the raw "
          "cost rounded up")

# -- lengths, caps, aspects, audio ---------------------------------------

check(app.MODEL_DURATION_BOUNDS.get("magi25") == (4, 30),
      "magi25 duration bounds drifted from (4, 30)")
check(app.native_lengths("magi25") == list(range(4, 31)),
      "magi25 native lengths are not every whole second "
      "4 to 30")
check(app.offered_lengths("magi25") == list(range(4, 31)),
      "magi25 picker lengths are not exactly 4 to 30")
check("magi25" not in app.CHAIN_CONTINUATION_MODELS,
      "magi25 gained chained lengths past its 30s cap")
check(app.duration_plan("magi25", 30)["segments"] == [30],
      "magi25 30s is not a single native segment")
try:
    app.duration_plan("magi25", 45)
    check(False, "magi25 duration_plan accepted 45 seconds")
except ValueError:
    pass
try:
    app.duration_plan("magi25", 3)
    check(False, "magi25 duration_plan accepted 3 seconds")
except ValueError:
    pass
check(app.ref_caps_for("magi25") == (10, 5, 5),
      "magi25 reference caps drifted from 10 images / "
      "5 videos / 5 audios")
check(app.MODEL_REF_VIDEO_SECONDS_CAP.get("magi25") == 30.0,
      "magi25 reference video cap is not its documented 30s")
check(app.prompt_max_chars("magi25") == 15000,
      "magi25 prompt cap is not BeatAPI's 15,000")
aspects = app.VIDEO_ASPECTS.get("magi25") or {}
check(set(aspects.get("text") or ()) == {
          "16:9", "9:16", "1:1", "4:3", "3:4", "21:9"},
      "magi25 text aspects are not BeatAPI's six ratios")
check(set(aspects.get("reference") or ()) == {
          "16:9", "9:16", "1:1", "4:3", "3:4", "21:9"},
      "magi25 reference aspects are not BeatAPI's six ratios")
check(aspects.get("image") == (),
      "magi25 gained an image mode (the route takes no frames)")
audio = app.LANE_AUDIO.get("magi25") or {}
check(audio.get("native_speech") is True
      and audio.get("native_audio") is True,
      "magi25 audio record lost its native speech/audio")
centry = app.controls.video_entry("magi25") or {}
check(centry.get("controls") == ()
      and (centry.get("inputs") or {}).get("references")
      == ("images", "videos", "audios")
      and "end_frame" not in (centry.get("inputs") or {}),
      "magi25 controls entry drifted: BeatAPI publishes "
      "no seed, negative or sound switch for this model, "
      "and its inputs are references only, no end frame")

# -- frame inputs are refused at validation, never dropped ---------------

params_src = func_src("_api_job_params")
check(bool(params_src), "_api_job_params not found")
check('model == "magi25" and (start_image or end_image)'
      in params_src
      and '"this model takes no start or end frame"'
      in params_src,
      "_api_job_params lost the magi25 frame refusal")

# -- the shared BeatAPI submit: model id, audio switch, driven payload ---

check(app.BEATAPI_MODEL_IDS.get("magi25") == "magi-2.5-beta",
      "BeatAPI model id for magi25 drifted")
check("magi25" in app.BEATAPI_AUDIO_MODELS,
      "magi25 missing from BEATAPI_AUDIO_MODELS (its "
      "generate_audio field is documented on BeatAPI and "
      "false is refused upstream)")

beat_captured = {}


class _BeatResp:
    status_code = 200
    text = ""

    def json(self):
        return {"data": {"id": "beat-pin-25"}}


beat_ns = {
    "BEATAPI_MODEL_IDS": literal_assign("BEATAPI_MODEL_IDS"),
    "BEATAPI_RESOLUTION_MAP": literal_assign(
        "BEATAPI_RESOLUTION_MAP"),
    "BEATAPI_AUDIO_MODELS": literal_assign("BEATAPI_AUDIO_MODELS"),
    "BEATAPI_BASE": "https://api.beatapi.io",
    "jobs": {}, "controls": app.controls,
    "apply_video_controls": app.apply_video_controls,
    "_beatapi_media_url": lambda v, kind: (
        "https://media.example/" + kind + ".png"),
    "_beatapi_headers": lambda: {"Authorization": "Bearer pin"},
    "_submit_failed": _boom,
    "requests": SimpleNamespace(
        post=lambda url, headers=None, json=None, timeout=None:
        beat_captured.update(url=url, json=json) or _BeatResp()),
}
exec(func_src("submit_beatapi_job"), beat_ns)
beat_submit = beat_ns["submit_beatapi_job"]

BASE_PARAMS = {"duration": 5, "resolution": "1080p",
               "aspect_ratio": "16:9", "mode": "text",
               "start_image": None, "end_image": None,
               "reference_image_urls": [],
               "reference_video_urls": [],
               "reference_audio_urls": []}


def beat_drive(**over):
    params = dict(BASE_PARAMS)
    params.update(over)
    job = {"id": "pin-magi25", "model": "magi25",
           "status": "queued"}
    beat_submit(job, {}, params, "a test prompt")
    return beat_captured["json"]


p = beat_drive()
check(beat_captured["url"]
      == "https://api.beatapi.io/v1/videos/tasks",
      "BeatAPI submit does not post to /v1/videos/tasks")
check(p["model"] == "magi-2.5-beta" and p["duration"] == 5
      and p["resolution"] == "1080p"
      and p["aspect_ratio"] == "16:9",
      "magi25 BeatAPI text payload shape drifted")
check(p["generate_audio"] is True,
      "magi25 BeatAPI payload lost generate_audio true "
      "(false is refused upstream for this model)")
check("images" not in p and "reference_images" not in p,
      "magi25 text payload carries media it should not")
p = beat_drive(mode="reference", duration=30,
               aspect_ratio="9:16",
               reference_image_urls=["https://x.test/i.png"],
               reference_video_urls=["https://x.test/v.mp4"],
               reference_audio_urls=["https://x.test/a.mp3"])
check(p["reference_images"] == ["https://media.example/"
                                "reference-image.png"]
      and p["reference_videos"] == ["https://media.example/"
                                    "reference-video.png"]
      and p["reference_audios"] == ["https://media.example/"
                                    "reference-audio.png"],
      "magi25 BeatAPI reference payload lost a reference leg")
check("images" not in p,
      "magi25 reference payload carries the frames array "
      "(references cannot combine with it upstream)")
check("PAYLOAD-UNVERIFIED" in func_src("submit_beatapi_job"),
      "the BeatAPI submit lost the PAYLOAD-UNVERIFIED mark")
check('provider == "beatapi"' in func_src("submit_api_job"),
      "submit_api_job does not dispatch beatapi")
check("mirror_beatapi_status" in func_src("mirror_status"),
      "mirror_status does not dispatch beatapi to its "
      "own mirror")

if failures:
    print(f"FAIL ({len(failures)})")
    for failure in failures:
        print(" -", failure)
    sys.exit(1)
print("PASS check_magi25_lane")
