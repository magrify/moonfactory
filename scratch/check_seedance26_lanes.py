"""Local checks for the Seedance 2.6 lanes (wired 2026-12-18,
frontier auto-wire sweep).

ByteDance released Seedance 2.6 on 2026-12-16 in two tiers,
Flagship and Flash, each its own model. BeatAPI is the
cheapest verified route for both (its live rate card,
api.beatapi.io/v1/pricing, read 2026-12-18; the account and
key are already held, balance $0, so the lanes are dark-safe
like the other unfunded lanes). WaveSpeed lists the flagship
at $0.38/s (720p) and fal at $0.4882/s against BeatAPI's
$0.1963/s; YouArt publishes no 2.6 API price yet and
Higgsfield sells it only as subscription credits.

BeatAPI's own docs for both models (read 2026-12-18) pin the
sold surface: 4 to 30 whole seconds; flagship resolutions
720p / 1080p / 4K, Flash 720p / 1080p at wiring and 480p
added 2026-12-25 (BeatAPI added the tier 2026-12-23; its
live card read 2026-12-25 prices it at $0.315005 per
8-second clip with no video input, carried at 3.94c/s);
the aspect enum
adaptive / 21:9 / 16:9 / 4:3 / 1:1 / 3:4 / 9:16;
generate_audio documented on both (default true, the price
the same either way), so both lanes join
BEATAPI_AUDIO_MODELS and carry the sound toggle; reference
caps 30 images / 10 videos / 10 audios on the flagship and
10 / 5 / 5 on Flash; audio-only references accepted, so the
Seedance 2.0 family's audio-needs-media guard does NOT ride
these lanes. The docs publish no prompt limit, so both lanes
keep the 2,000 house cap; no per-model figure is invented.

Domination wave 1 (2026-12-28): the flagship's text and
reference modes rerouted to FrameHush channel #60 and
Flash's 720p / 1080p tiers to FrameHush channel #58, at the
account rates captured signed in on 2026-12-22 (the Dec 22
audit's account quotes: #60 at $0.05 / $0.08 / $0.10 per
second, output seconds only; #58 at $0.016 / $0.069 base,
doubling with a reference video). The flagship's image
mode stays on BeatAPI (#60 takes no first frame) and its
rate row stays the BeatAPI basis on the Kling 3.0
precedent, so its sells do not move; Flash's two moved
tiers are seeded at #58's with-video rates (the worst
case those tiers can bill), so its sells follow the row
down. The pins below were updated for exactly this split,
each changed value read back from the pricing machinery;
no assertion was dropped.

Pinned facts:
- both lanes are their own picker entries (Seedance 2.6,
  Seedance 2.6 Flash, paid only), per-second lanes selling
  at the standard machinery's x1.25 minimum with
  can_undercut unanswered (no Higgsfield figure recorded)
  and the owner at raw cost; the base provider of both
  lanes stays BeatAPI, with the FrameHush shapes riding
  app.py's per-mode and per-resolution override maps;
- rates are the rate card's no-video-input figures carried
  per second (the with-input specs bill over reference plus
  output seconds and are not separately seeded, flagged in
  pricing.py like Seedance 2.0 Fast's reference mode),
  except Flash's 720p / 1080p cells, which carry #58's
  with-video rates as the seeded worst case;
- lengths are every whole second 4 to 30 native, and the
  universal longer lengths chain valid segments through the
  image mode (45 = 23 + 22, 60 = 30 + 30);
- the combined reference video cap is the Seedance family's
  30 seconds on both lanes;
- the BeatAPI submit payload is driven for real below
  (model ids, generate_audio default and toggle, the seed,
  frame and reference fields).

Both lanes are PAYLOAD-UNVERIFIED: no proof job ran
(MODAL SPEND: NONE AUTHORIZED).

No Modal calls, no network, no generation.

Run:  modal-venv python scratch/check_seedance26_lanes.py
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
    "seedance26": {
        "label": "Seedance 2.6", "beatapi_id": "seedance-2.6",
        "rates": {"720p": 19.63, "1080p": 48.46, "4K": 78.17},
        "costs": {"720p": 19.64, "1080p": 48.47, "4K": 78.18},
        "sells": {"720p": 24.663, "1080p": 60.7, "4K": 97.838},
        "resolutions": ("720p", "1080p", "4K"),
        "caps": (30, 10, 10),
    },
    "seedance26_flash": {
        "label": "Seedance 2.6 Flash",
        "beatapi_id": "seedance-2.6-flash",
        # 720p / 1080p reseeded 2026-12-28 (domination
        # wave 1) at FrameHush #58's with-video rates;
        # 480p stays the BeatAPI cell.
        "rates": {"480p": 3.94, "720p": 3.2, "1080p": 14.0},
        "costs": {"480p": 3.95, "720p": 3.21, "1080p": 14.01},
        "sells": {"480p": 5.05, "720p": 4.125, "1080p": 17.625},
        "resolutions": ("480p", "720p", "1080p"),
        "caps": (10, 5, 5),
    },
}

for mid, exp in EXPECT.items():
    check(pricing.PROVIDER_RATES_CENTS_PER_SECOND.get(mid)
          == exp["rates"], f"{mid} seeded rates drifted")
    check(pricing.MODEL_RESOLUTIONS.get(mid) == exp["resolutions"],
          f"{mid} resolutions are not its sold tiers")
    check(mid not in pricing.SHELF_PROVIDER_RATES_CENTS_PER_SECOND,
          f"{mid} carries a shelf freeze it never had")
    check(app.MODEL_PROVIDER.get(mid) == "beatapi",
          f"{mid} base provider is not beatapi")

# Route split (domination wave 1, 2026-12-28): the
# flagship's text and reference modes resolve to FrameHush
# (#60) at every tier while image and video shapes stay on
# BeatAPI; Flash resolves to FrameHush (#58) at 720p and
# 1080p in every mode and stays on BeatAPI at 480p.
for res in ("720p", "1080p", "4K"):
    check(app.provider_for("seedance26", res) == "beatapi",
          f"seedance26 {res} modeless does not resolve to "
          "the beatapi base")
    for mode in ("text", "reference"):
        check(app.provider_for("seedance26", res, mode)
              == "framehush",
              f"seedance26 {res} {mode} does not resolve "
              "to framehush")
    for mode in ("image", "video"):
        check(app.provider_for("seedance26", res, mode)
              == "beatapi",
              f"seedance26 {res} {mode} does not stay on "
              "beatapi")
check(app.provider_for("seedance26_flash", "480p")
      == "beatapi",
      "seedance26_flash 480p does not stay on beatapi")
for res in ("720p", "1080p"):
    check(app.provider_for("seedance26_flash", res)
          == "framehush",
          f"seedance26_flash {res} does not resolve to "
          "framehush")
    for mode in ("text", "image", "reference"):
        check(app.provider_for("seedance26_flash", res, mode)
              == "framehush",
              f"seedance26_flash {res} {mode} does not "
              "resolve to framehush")
    rates = {mid: pricing.PROVIDER_RATES_CENTS_PER_SECOND[mid]}
    check(app.offered_resolutions(mid, rates)
          == list(exp["resolutions"]),
          f"{mid} does not offer exactly its sold tiers")
    entry = next((m for m in app.MODELS if m["id"] == mid), None)
    check(entry is not None and entry.get("label") == exp["label"]
          and entry.get("paid_only") is True,
          f"{mid} picker entry missing or mislabeled")
    check(mid in app.PER_SECOND_MODELS,
          f"{mid} missing from PER_SECOND_MODELS")
    check(mid in app.CHAIN_CONTINUATION_MODELS,
          f"{mid} cannot chain its longer lengths")
    check(app.MODEL_DURATION_BOUNDS.get(mid) == (4, 30),
          f"{mid} duration bounds drifted from (4, 30)")
    check(app.native_lengths(mid) == list(range(4, 31)),
          f"{mid} native lengths are not every whole second "
          "4 to 30")
    check(app.duration_plan(mid, 30)["segments"] == [30],
          f"{mid} 30s is not a single native segment")
    check(app.duration_plan(mid, 45)["segments"] == [23, 22],
          f"{mid} 45s does not chain as 23 + 22")
    check(app.duration_plan(mid, 60)["segments"] == [30, 30],
          f"{mid} 60s does not chain as 30 + 30")
    for bad_len in (3, 31):
        try:
            app.duration_plan(mid, bad_len)
            check(False, f"{mid} duration_plan accepted {bad_len}s")
        except ValueError:
            pass
    check(app.ref_caps_for(mid) == exp["caps"],
          f"{mid} reference caps are not the documented "
          f"{exp['caps']}")
    check(app.MODEL_REF_VIDEO_SECONDS_CAP.get(mid) == 30.0,
          f"{mid} combined reference video cap is not the "
          "Seedance family's 30 seconds")
    check(app.prompt_max_chars(mid) == 2000
          and mid not in app.PROMPT_MAX_CHARS_BY_MODEL,
          f"{mid} prompt cap is not the 2,000 house cap (the "
          "route publishes no limit)")
    audio = app.LANE_AUDIO.get(mid) or {}
    check(audio.get("native_speech") is True
          and audio.get("native_audio") is True,
          f"{mid} is not flagged native speech + audio")
    check(set(app.aspects_for(mid, "720p", "text"))
          == {"16:9", "9:16", "1:1", "21:9", "4:3", "3:4",
              "adaptive"},
          f"{mid} aspects are not BeatAPI's documented enum")

    # -- pricing picture -------------------------------------------------
    for res in exp["rates"]:
        lane = pricing.frontier_lane(mid, res, rates)
        check(lane["cost_cents_per_second"] == exp["costs"][res],
              f"{mid} {res} cost is not the provider rate "
              "plus the cut post figure")
        check(lane["sell_cents_per_second"] == exp["sells"][res],
              f"{mid} {res} customer sell is not the 1.25x "
              "minimum")
        check(lane["minimum_cents_per_second"] == exp["sells"][res],
              f"{mid} {res} minimum drifted")
        check(lane["pricing_basis"] == "standard",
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

# Shelf pin updated Dec 22, 2026: three registry integration lanes joined; was 109.
# Shelf pin updated Dec 22, 2026 (HappyWan Spicy): the
# SpicyAPI lane joined the shelf; was 133.
check(len(app.MODELS) == 134,
      "the picker shelf holds 134 video models (HappyWan "
      "Spicy added 2026-12-22; was 133 after catalog "
      "expansion wave 3 added nine fal video lanes)")

est = pricing.per_second_estimate("seedance26", "720p", 10, 0.0)
check(round(est["raw_cost_cents"], 2) == 196.4
      and est["balance_debit_cents"] == 247,
      "seedance26 720p 10s estimate drifted (raw 196.4 / "
      "debit 247)")
est_o = pricing.per_second_estimate("seedance26", "720p", 10, 0.0,
                                    owner=True)
check(est_o["balance_debit_cents"] == 197,
      "seedance26 owner debit is not the raw cost rounded up")
est = pricing.per_second_estimate("seedance26_flash", "1080p",
                                  8, 0.0)
check(round(est["raw_cost_cents"], 2) == 112.08
      and est["balance_debit_cents"] == 141,
      "seedance26_flash 1080p 8s estimate drifted (raw "
      "112.08 / debit 141; reseeded 2026-12-28 at the "
      "FrameHush #58 with-video rate)")
est = pricing.per_second_estimate("seedance26_flash", "720p",
                                  10, 0.0)
check(round(est["raw_cost_cents"], 2) == 32.1
      and est["balance_debit_cents"] == 42,
      "seedance26_flash 720p 10s estimate drifted (raw "
      "32.1 / debit 42; reseeded 2026-12-28 at the "
      "FrameHush #58 with-video rate)")
# 480p tier (added by BeatAPI 2026-12-23, wired 2026-12-25):
# the live card prices it at $0.315005 per 8-second clip with
# no video input, carried at 3.94c/s.
est = pricing.per_second_estimate("seedance26_flash", "480p",
                                  8, 0.0)
check(round(est["raw_cost_cents"], 2) == 31.6
      and est["balance_debit_cents"] == 41,
      "seedance26_flash 480p 8s estimate drifted (raw "
      "31.6 / debit 41)")

# -- BeatAPI route: model ids, audio switch, driven payload --------------

for mid, exp in EXPECT.items():
    check(app.BEATAPI_MODEL_IDS.get(mid) == exp["beatapi_id"],
          f"BeatAPI model id for {mid} drifted")
    check(mid in app.BEATAPI_AUDIO_MODELS,
          f"{mid} missing from BEATAPI_AUDIO_MODELS (its "
          "generate_audio field is documented on BeatAPI)")
check(app.PROVIDER_KEY_ENV.get("beatapi") == "BEATAPI_KEY",
      "beatapi key env missing")

beat_captured = {}


class _BeatResp:
    status_code = 200
    text = ""

    def json(self):
        return {"data": {"id": "beat-pin-26"}}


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
    "_beatapi_headers": lambda: {"Authorization": "Bearer <redacted>"},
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


def beat_drive(model, **over):
    params = dict(BASE_PARAMS)
    params.update(over)
    job = {"id": f"pin-{model}", "model": model,
           "status": "queued"}
    beat_submit(job, {}, params, "a test prompt")
    return beat_captured["json"]


p = beat_drive("seedance26")
check(p["model"] == "seedance-2.6"
      and p["generate_audio"] is True
      and p["resolution"] == "720p" and p["duration"] == 10
      and p["aspect_ratio"] == "16:9",
      f"seedance26 text payload drifted: {p}")
p = beat_drive("seedance26", controls={"audio": False})
check(p["generate_audio"] is False,
      f"seedance26 sound toggle did not reach the payload: {p}")
p = beat_drive("seedance26", controls={"seed": 42})
check(p["seed"] == 42,
      f"seedance26 seed did not reach the payload: {p}")
p = beat_drive("seedance26", mode="reference",
               reference_image_urls=["https://x/a.png"],
               reference_video_urls=["https://x/b.mp4"],
               reference_audio_urls=["https://x/c.mp3"])
check(p["reference_images"] == ["https://media.example/"
                                 "reference-image.png"]
      and p["reference_videos"] == ["https://media.example/"
                                     "reference-video.png"]
      and p["reference_audios"] == ["https://media.example/"
                                     "reference-audio.png"],
      f"seedance26 reference payload drifted: {p}")
p = beat_drive("seedance26", mode="image",
               start_image="https://x/first.png",
               end_image="https://x/last.png")
check(p["images"] == ["https://media.example/first-frame.png",
                      "https://media.example/last-frame.png"],
      f"seedance26 frame payload drifted: {p}")
p = beat_drive("seedance26_flash", resolution="1080p")
check(p["model"] == "seedance-2.6-flash"
      and p["generate_audio"] is True
      and p["resolution"] == "1080p",
      f"seedance26_flash text payload drifted: {p}")
p = beat_drive("seedance26_flash", resolution="480p")
check(p["model"] == "seedance-2.6-flash"
      and p["generate_audio"] is True
      and p["resolution"] == "480p",
      f"seedance26_flash 480p payload drifted: {p}")

# -- FrameHush route: model ids, audio switch, driven payload ------------
# (domination wave 1, 2026-12-28; the shared FrameHush
# client serves both lanes on their override shapes)

fh_captured = {}


def _fh_post(job, url, headers, payload):
    fh_captured.update(url=url, json=payload)
    return {"id": "fh-pin-26"}


fh_ns = {
    "FRAMEHUSH_VIDEO_MODELS": literal_assign(
        "FRAMEHUSH_VIDEO_MODELS"),
    "FRAMEHUSH_BASE": "https://www.framehush.com",
    "jobs": {}, "controls": app.controls,
    "apply_video_controls": app.apply_video_controls,
    "_framehush_media_url": lambda v, kind: (
        "https://media.example/" + kind + ".png"),
    "_api_headers": lambda provider: {
        "Authorization": "Bearer <redacted>"},
    "_submit_post": _fh_post,
    "_submit_failed": _boom,
}
exec(func_src("submit_framehush_job"), fh_ns)
fh_submit = fh_ns["submit_framehush_job"]

check(fh_ns["FRAMEHUSH_VIDEO_MODELS"].get("seedance26")
      == "seedance-2-6",
      "framehush model id for seedance26 drifted")
check(fh_ns["FRAMEHUSH_VIDEO_MODELS"].get("seedance26_flash")
      == "seedance-2-6-flash",
      "framehush model id for seedance26_flash drifted")
check(app.PROVIDER_KEY_ENV.get("framehush")
      == "FRAMEHUSH_API_KEY", "framehush key env missing")


def fh_drive(model, body=None, **over):
    params = dict(BASE_PARAMS)
    params.update(over)
    job = {"id": f"fh-pin-{model}", "model": model,
           "status": "queued"}
    fh_submit(job, body or {}, params, "a test prompt")
    return fh_captured["json"]


p = fh_drive("seedance26")
check(p["model"] == "seedance-2-6"
      and p["generate_audio"] is True
      and p["resolution"] == "720p" and p["duration"] == 10
      and p["aspect_ratio"] == "16:9",
      f"seedance26 framehush text payload drifted: {p}")
p = fh_drive("seedance26", controls={"audio": False})
check(p["generate_audio"] is False,
      f"seedance26 framehush sound toggle did not reach "
      f"the payload: {p}")
p = fh_drive("seedance26")
check("seed" not in p,
      f"seedance26 framehush payload carries a seed the "
      f"channel does not document: {p}")
# The seed pick is scoped to the shapes BeatAPI still
# serves, so a FrameHush-bound job can never carry one:
# validation refuses it plainly at create time.
for lane, bad_facts, good_facts in (
        ("seedance26",
         {"mode": "text", "resolution": "720p"},
         {"mode": "image", "resolution": "720p"}),
        ("seedance26_flash",
         {"mode": "text", "resolution": "720p"},
         {"mode": "text", "resolution": "480p"})):
    try:
        app.controls.validate_video(
            lane, {"controls": {"seed": 42}}, bad_facts)
        check(False, f"{lane} seed pick accepted on a "
              "framehush shape")
    except app.controls.ControlError:
        pass
    picked = app.controls.validate_video(
        lane, {"controls": {"seed": 42}}, good_facts)
    check(picked.get("seed") == 42,
          f"{lane} seed pick lost on its beatapi shape")
p = fh_drive("seedance26", mode="reference",
             reference_image_urls=["https://x/a.png"],
             reference_video_urls=["https://x/b.mp4"],
             reference_audio_urls=["https://x/c.mp3"])
check(p["image_refs"] == ["https://media.example/"
                          "reference-image.png"]
      and p["video_refs"] == ["https://media.example/"
                              "reference-video.png"]
      and p["audio_refs"] == ["https://media.example/"
                              "reference-audio.png"],
      f"seedance26 framehush reference payload drifted: {p}")
p = fh_drive("seedance26_flash", resolution="720p")
check(p["model"] == "seedance-2-6-flash"
      and p["generate_audio"] is True
      and p["resolution"] == "720p",
      f"seedance26_flash framehush payload drifted: {p}")
p = fh_drive("seedance26_flash", resolution="1080p",
             mode="image",
             start_image="https://x/first.png",
             end_image="https://x/last.png")
check(p["first_frame"] == "https://media.example/"
      "first-frame.png"
      and p["last_frame"] == "https://media.example/"
      "last-frame.png",
      f"seedance26_flash framehush frame payload "
      f"drifted: {p}")

if failures:
    print(f"FAIL ({len(failures)})")
    for f in failures:
        print(" -", f)
    sys.exit(1)
print("PASS check_seedance26_lanes")
