"""Local checks for the HappyWan lanes (wired 2026-12-08,
frontier auto-wire sweep).

Alibaba released HappyWan (the fourth Wan generation,
ex-Black Falcon) on 2026-12-07, in a Standard edition and
a Prime edition (faster, same capabilities). Both take
480p / 720p / 1080p, generate native dialogue, music and
sound effects, take up to 50 reference images / 10
reference videos / 10 reference audios, and cap prompts at
20,000 characters. Edit and extend modes exist but are NOT
sold: the platform has no surface for them, the standing
posture of prior sweeps.

Update 2026-12-10: the Standard lane rerouted to
FrameHush (happywan-wan4, authenticated estimates 3.0 /
6.0 / 9.0 cents per second, its card billing reference
video length plus output, exactly this platform's basis);
the customer shelf stays frozen on the BeatAPI row, so
sells do not move, and the BeatAPI submit below stays
wired and driven as the spare.

Route search (each supplier's own pages, read 2026-12-08):
- HappyWan (Standard) via BeatAPI is the cheapest verified
  route at $0.0353 / $0.0706 / $0.1412 per second (480p /
  720p / 1080p) against Alibaba's and fal's list of $0.05 /
  $0.10 / $0.20; BeatAPI's key is already held. BeatAPI
  exposes 4 to 45 whole seconds (Prime and 2 to 3 second
  clips are NOT exposed there, so the Standard lane never
  sells them), bills reference-video seconds at the same
  per-second rate as output (this platform's rate basis),
  adds $0 for image/audio references and generate_audio,
  and refunds failed jobs 100%. generate_audio defaults
  true on BeatAPI and is a documented field for this
  model, so the lane joins BEATAPI_AUDIO_MODELS.
- HappyWan Prime via fal at Alibaba's list for Prime,
  $0.068 / $0.14 / $0.28 per second, on fal's
  alibaba/happy-wan/prime text/image/reference endpoints;
  the fal key is already held. fal exposes 2 to 45
  seconds. Reference-video INPUT bills at 60% of output on
  this route; the platform rate basis bills input at the
  full output rate, which is conservative (never below
  cost).

Pinned facts:
- both lanes are their own picker entries (HappyWan,
  HappyWan Prime, paid only), per-second lanes at all
  three tiers, selling at the standard machinery's x1.25
  minimum with can_undercut unanswered (no Higgsfield
  figure exists for either edition in the recorded
  tables) and the owner at raw cost;
- lengths are the routes' own ranges: HappyWan every
  whole second 4 to 45, Prime every whole second 2 to 45
  (the universal chained lengths past 45 ride the house
  length rule like every range lane);
- reference caps are the documented (50, 10, 10) on both
  lanes: both submits carry reference images, videos and
  audios generically, so the platform's generic caps
  allow the documented figures;
- LANE_AUDIO flags speech and audio True on both, and
  the prompt cap is Alibaba's 20,000 on both;
- the spare BeatAPI submit payload is driven for real below
  (model id, generate_audio, reference fields) and the
  fal endpoint selection and payload are driven for real
  (fal's HappyWan schema has NO seed and NO negative
  prompt: the Prime branch builds neither, and the shared
  fal seed addition is skipped for this lane).

Both lanes are PAYLOAD-UNVERIFIED: no proof job ran
(MODAL SPEND: NONE AUTHORIZED).

No Modal calls, no network, no generation.

Run:  modal-venv python scratch/check_happywan_lanes.py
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


# -- the lanes and their routes ------------------------------------------

EXPECT = {
    "happywan": {
        "label": "HappyWan", "provider": "framehush",
        "rates": {"480p": 3.0, "720p": 6.0, "1080p": 9.0},
        "costs": {"480p": 3.01, "720p": 6.01, "1080p": 9.01},
        "sells": {"480p": 4.5, "720p": 8.95, "1080p": 17.775},
        "bounds": (4, 45),
    },
    "happywan_prime": {
        "label": "HappyWan Prime", "provider": "fal",
        "rates": {"480p": 6.8, "720p": 14.0, "1080p": 28.0},
        "costs": {"480p": 6.81, "720p": 14.01, "1080p": 28.01},
        "sells": {"480p": 8.625, "720p": 17.625, "1080p": 35.125},
        "bounds": (2, 45),
    },
}

for mid, exp in EXPECT.items():
    check(pricing.PROVIDER_RATES_CENTS_PER_SECOND.get(mid)
          == exp["rates"], f"{mid} seeded rates drifted")
    check(pricing.MODEL_RESOLUTIONS.get(mid)
          == ("480p", "720p", "1080p"),
          f"{mid} resolutions are not the three sold tiers")
    check(app.MODEL_PROVIDER.get(mid) == exp["provider"],
          f"{mid} does not route to {exp['provider']}")
    for res in exp["rates"]:
        check(app.provider_for(mid, res) == exp["provider"],
              f"{mid} {res} does not resolve to {exp['provider']}")
    rates = {mid: pricing.PROVIDER_RATES_CENTS_PER_SECOND[mid]}
    check(app.offered_resolutions(mid, rates)
          == ["480p", "720p", "1080p"],
          f"{mid} does not offer exactly its three tiers")
    entry = next((m for m in app.MODELS if m["id"] == mid), None)
    check(entry is not None and entry.get("label") == exp["label"]
          and entry.get("paid_only") is True,
          f"{mid} picker entry missing or mislabeled")
    check(mid in app.PER_SECOND_MODELS,
          f"{mid} missing from PER_SECOND_MODELS")
    low, high = exp["bounds"]
    check(app.MODEL_DURATION_BOUNDS.get(mid) == (low, high),
          f"{mid} duration bounds drifted from {(low, high)}")
    check(app.native_lengths(mid) == list(range(low, high + 1)),
          f"{mid} native lengths are not every whole second "
          f"{low} to {high}")
    check(app.duration_plan(mid, high)["segments"] == [high],
          f"{mid} {high}s is not a single native segment")
    try:
        app.duration_plan(mid, low - 1)
        check(False, f"{mid} duration_plan accepted {low - 1}s")
    except ValueError:
        pass
    check(app.ref_caps_for(mid) == (50, 10, 10),
          f"{mid} reference caps are not the documented "
          "50 images / 10 videos / 10 audios")
    check(app.prompt_max_chars(mid) == 20000,
          f"{mid} prompt cap is not Alibaba's 20,000")
    audio = app.LANE_AUDIO.get(mid) or {}
    check(audio.get("native_speech") is True
          and audio.get("native_audio") is True,
          f"{mid} is not flagged native speech + audio")
    check(app.offered_resolutions(
              mid, pricing.PROVIDER_RATES_CENTS_PER_SECOND)
          == ["480p", "720p", "1080p"] and "MODEL_OPTS" not in SRC,
          f"config lost the {mid} size menu")

    # -- pricing picture -------------------------------------------------
    for res in exp["rates"]:
        lane = pricing.frontier_lane(mid, res, rates)
        check(lane["cost_cents_per_second"] == exp["costs"][res],
              f"{mid} {res} cost is not the provider rate "
              "plus the cut post figure")
        check(lane["sell_cents_per_second"] == exp["sells"][res],
              f"{mid} {res} customer sell is not the 1.25x "
              "minimum")
        capped = (mid, res) == ("happywan", "480p")
        check(lane["minimum_cents_per_second"] == (
                  3.763 if capped else exp["sells"][res]),
              f"{mid} {res} minimum drifted")
        check(lane["pricing_basis"] == (
                  "public_price_undercut" if capped
                  else "standard"),
              f"{mid} {res} pricing basis drifted")
        check(lane["can_undercut"] is None
              and lane["higgsfield_effective_cents_per_second"]
              is None,
              f"{mid} {res} carries an invented Higgsfield figure")
        owner_lane = pricing.frontier_lane(mid, res, rates,
                                           owner=True)
        check(owner_lane["sell_cents_per_second"]
              == exp["costs"][res],
              f"{mid} {res} owner rate is not the raw cost")

check(pricing.SHELF_PROVIDER_RATES_CENTS_PER_SECOND.get("happywan")
      == {"480p": 3.53, "720p": 7.06, "1080p": 14.12},
      "happywan shelf is not frozen on the BeatAPI row")
check('"happywan": "happywan-wan4",' in SRC,
      "FrameHush model id for happywan drifted")
# Shelf pin updated Dec 22, 2026: three registry integration lanes joined; was 109.
# Shelf pin updated Dec 22, 2026 (defect-fix expansion): eight more lanes joined; was 112.
# Shelf pin updated Dec 22, 2026 (second defect-fix pass): duplicate-label resolution removed grok_imagine and gemini_omni_flash as lanes; was 120.
# Shelf pin updated Dec 22, 2026 (HappyWan Spicy): the
# SpicyAPI lane joined the shelf; was 133.
check(len(app.MODELS) == 134,
      "the picker shelf holds 134 video models (HappyWan "
      "Spicy added 2026-12-22; was 133 after catalog "
      "expansion wave 3 added nine fal video lanes)")

est = pricing.per_second_estimate("happywan", "720p", 10, 0.0)
check(round(est["raw_cost_cents"], 2) == 60.1
      and est["balance_debit_cents"] == 90,
      "happywan 720p 10s estimate drifted (raw 60.1 / "
      "frozen-shelf debit 90)")
est_o = pricing.per_second_estimate("happywan", "720p", 10, 0.0,
                                    owner=True)
check(est_o["balance_debit_cents"] == 61,
      "happywan owner debit is not the raw cost rounded up")
est = pricing.per_second_estimate("happywan_prime", "720p", 10, 0.0)
check(round(est["raw_cost_cents"], 2) == 140.1
      and est["balance_debit_cents"] == 177,
      "happywan_prime 720p 10s estimate drifted "
      "(raw 140.1 / debit 177)")
# Prime reference video input is 60 percent of output.
# Raw accounting follows that exact rate while the frozen
# customer shelf still bills every ordered second.
est = pricing.per_second_estimate("happywan_prime", "720p", 10, 5.0)
check(round(est["raw_cost_cents"], 2) == 182.1
      and est["balance_debit_cents"] == 265,
      "happywan_prime reference video estimate left the "
      "exact input rate or frozen shelf")

# -- spare BeatAPI route: model id, audio switch, driven payload ---------

check(app.BEATAPI_MODEL_IDS.get("happywan") == "happywan",
      "BeatAPI model id for happywan drifted")
check("happywan" in app.BEATAPI_AUDIO_MODELS,
      "happywan missing from BEATAPI_AUDIO_MODELS (its "
      "generate_audio field is documented on BeatAPI)")
check(app.PROVIDER_KEY_ENV.get("beatapi") == "BEATAPI_KEY",
      "beatapi key env missing")

beat_captured = {}


class _BeatResp:
    status_code = 200
    text = ""

    def json(self):
        return {"data": {"id": "beat-pin-1"}}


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

BASE_PARAMS = {"duration": 10, "resolution": "720p",
               "aspect_ratio": "16:9", "mode": "text",
               "start_image": None, "end_image": None,
               "reference_image_urls": [],
               "reference_video_urls": [],
               "reference_audio_urls": []}


def beat_drive(**over):
    params = dict(BASE_PARAMS)
    params.update(over)
    job = {"id": "pin-happywan", "model": "happywan",
           "status": "queued"}
    beat_submit(job, {}, params, "a test prompt")
    return beat_captured["json"]


p = beat_drive()
check(beat_captured["url"]
      == "https://api.beatapi.io/v1/videos/tasks",
      "BeatAPI submit does not post to /v1/videos/tasks")
check(p["model"] == "happywan" and p["duration"] == 10
      and p["resolution"] == "720p"
      and p["aspect_ratio"] == "16:9",
      "happywan BeatAPI text payload shape drifted")
check(p["generate_audio"] is True,
      "happywan BeatAPI payload lost generate_audio")
p = beat_drive(mode="reference",
               reference_image_urls=["https://x.test/i.png"],
               reference_video_urls=["https://x.test/v.mp4"],
               reference_audio_urls=["https://x.test/a.mp3"])
check(p["reference_images"] == ["https://media.example/"
                                "reference-image.png"]
      and p["reference_videos"] == ["https://media.example/"
                                    "reference-video.png"]
      and p["reference_audios"] == ["https://media.example/"
                                    "reference-audio.png"],
      "happywan BeatAPI reference payload lost a reference leg")
check("PAYLOAD-UNVERIFIED" in func_src("submit_beatapi_job"),
      "the BeatAPI submit lost the happywan "
      "PAYLOAD-UNVERIFIED mark")

# -- fal route: endpoints and driven payload ------------------------------

for mode, endpoint in (
        ("text", "alibaba/happy-wan/prime/text-to-video"),
        ("image", "alibaba/happy-wan/prime/image-to-video"),
        ("reference", "alibaba/happy-wan/prime/reference-to-video")):
    check(app.fal_endpoint_for("happywan_prime", mode, "720p")
          == endpoint, f"happywan_prime {mode} endpoint drifted")

fal_captured = {}


class _FalResp:
    status_code = 200
    text = ""

    def json(self):
        return {"request_id": "fal-pin-1", "status_url": "s",
                "response_url": "r"}


import urllib  # noqa: E402

fal_ns = {
    "FAL_BASE": "https://queue.fal.run",
    "FAL_ENDPOINTS": literal_assign("FAL_ENDPOINTS"),
    "jobs": {}, "controls": app.controls,
    "apply_video_controls": app.apply_video_controls,
    "_fal_headers": lambda: {"Authorization": "Key pin"},
    "_fal_token": lambda job_id: "tok",
    "_submit_failed": _boom,
    "urllib": urllib,
    "requests": SimpleNamespace(
        post=lambda url, headers=None, json=None, timeout=None:
        fal_captured.update(url=url, json=json) or _FalResp()),
}
exec(func_src("fal_endpoint_for"), fal_ns)
exec(func_src("submit_fal_job"), fal_ns)
fal_submit = fal_ns["submit_fal_job"]


def fal_drive(body=None, **over):
    params = dict(BASE_PARAMS)
    params.update(over)
    job = {"id": "pin-prime", "model": "happywan_prime",
           "status": "queued"}
    fal_submit(job, body or {}, params, "a test prompt",
               "https://example.test")
    return fal_captured["json"]


p = fal_drive({"seed": 42})
check("alibaba/happy-wan/prime/text-to-video"
      in fal_captured["url"],
      "happywan_prime text job does not post to the Prime "
      "text endpoint")
check(p["resolution"] == "720p" and p["duration"] == 10
      and p["aspect_ratio"] == "16:9" and p["audio"] is True,
      "happywan_prime fal text payload shape drifted")
check("seed" not in p and "negative_prompt" not in p,
      "happywan_prime fal payload carries a field its schema "
      "does not accept (seed / negative prompt)")
p = fal_drive(mode="image", start_image="aGVsbG8=")
check("alibaba/happy-wan/prime/image-to-video"
      in fal_captured["url"]
      and p["start_image_url"].startswith("data:image/png;base64,"),
      "happywan_prime image job lost its endpoint or frame")
p = fal_drive(mode="reference",
              reference_image_urls=["https://x.test/i.png"],
              reference_video_urls=["https://x.test/v.mp4"],
              reference_audio_urls=["https://x.test/a.mp3"])
check("alibaba/happy-wan/prime/reference-to-video"
      in fal_captured["url"]
      and p["reference_image_urls"] == ["https://x.test/i.png"]
      and p["reference_video_urls"] == ["https://x.test/v.mp4"]
      and p["reference_audio_urls"] == ["https://x.test/a.mp3"],
      "happywan_prime reference job lost an endpoint or leg")
prime_branch = func_src("submit_fal_job")
check('elif model == "happywan_prime":' in prime_branch
      and "PAYLOAD-UNVERIFIED" in prime_branch
      and "controls.video_entry(model) is None" in prime_branch,
      "the fal submit lost the happywan_prime branch, its "
      "PAYLOAD-UNVERIFIED mark, or the seed skip")

if failures:
    print("FAIL check_happywan_lanes")
    for f in failures:
        print(" -", f)
    sys.exit(1)
print("PASS check_happywan_lanes")
