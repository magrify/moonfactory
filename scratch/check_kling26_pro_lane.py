"""Local checks for the Kling 2.6 Pro lane (2026-12-02).

The talking-influencer capability pass (commit bdef674)
established that Kling 2.6 speaks only in its pro mode
with native_audio sent, and that the existing kling26_std
lane sells the 720p standard mode and sends none. Jack
approved wiring Pro as its own lane at its cheapest
version ("if so wire it's cheapest version").

Route search (each provider's own published pricing,
read 2026-12-02), per second at 1080p with native audio:
- UnificAlly $0.126 (its Kling 2.6 page: pro mode $0.063
  silent, $0.126 with native_audio) — CHEAPEST, and the
  route the std lane already rides (same model id,
  kuaishou/kling-2.6-video).
- CometAPI $0.133 (pro, native audio, no voice control;
  $0.1596 with voice control).
- fal $0.14 with audio ($0.07 silent).
- Kling's own API $0.14 with audio.
- Kie publishes no Kling 2.6 in the wired catalog;
  VidLab carries only kling-2.6-std; BeatAPI, FrameHush,
  HotAPI and SpicyAPI publish no Kling 2.6 Pro offer.

Pinned facts:
- the lane is its own picker entry (Kling 2.6 Pro,
  paid_only), a per-second UnificAlly lane at 1080p only
  (pro renders 1080p on this route), lengths 5 and 10
  (the model's published steps — no 15s is claimed);
- the seeded provider rate is the with-audio pro rate,
  12.6c/s, because the submit sends native_audio on
  every job; pricing rides the standard machinery: no
  Higgsfield figure for Kling 2.6 exists in the recorded
  tables, so the lane sells at the x1.25 minimum
  (15.875c/s) with can_undercut unanswered, and the
  owner pays the raw cost (12.61c/s);
- LANE_AUDIO flags speech and audio True (flipping to
  speech also stops the Kokoro voiceover and lip-sync
  post stages for spoken jobs on this lane, the intended
  behavior for a lane that generates its own speech);
- the submit sends mode="pro" (the shared kling_mode
  map at the 1080p tier), native_audio=True and the
  aspect ratio, and drops the end frame — UnificAlly
  documents end frames as unavailable with native_audio,
  and create validation refuses one on this lane;
- references are (0, 0, 0) and the lane sits in
  TEXT_IMAGE_ONLY_MODELS: the route takes a prompt and
  frames only, like its kling_mode siblings; its voice
  references are not sold. The route publishes no prompt
  limit, so the 2,000 house cap stands;
- the std lane is untouched: 720p at 3.78c/s, silent
  as wired.

Speech on this lane is maker- and route-documented for
Pro mode but route-unproven: PAYLOAD-UNVERIFIED like the
rest of the UnificAlly submit, no proof job ran
(MODAL SPEND: NONE AUTHORIZED).

No Modal calls, no network, no generation.

Run:  modal-venv python scratch/check_kling26_pro_lane.py
"""
import ast
import sys
from pathlib import Path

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


# -- the lane and its route ----------------------------------------------

check(pricing.PROVIDER_RATES_CENTS_PER_SECOND.get("kling26_pro")
      == {"1080p": 12.6},
      "kling26_pro seeded rate is not UnificAlly's $0.126/s "
      "pro-with-native-audio rate")
check(pricing.MODEL_RESOLUTIONS.get("kling26_pro") == ("1080p",),
      "kling26_pro resolutions drifted (pro is 1080p only)")
check(app.MODEL_PROVIDER.get("kling26_pro") == "unifically",
      "kling26_pro does not route to unifically")
check(app.provider_for("kling26_pro", "1080p") == "unifically",
      "kling26_pro 1080p does not resolve to unifically")
rates = {"kling26_pro":
         pricing.PROVIDER_RATES_CENTS_PER_SECOND["kling26_pro"]}
check(app.offered_resolutions("kling26_pro", rates) == ["1080p"],
      "kling26_pro does not offer exactly the 1080p tier")
entry = next((m for m in app.MODELS if m["id"] == "kling26_pro"),
             None)
check(entry is not None and entry.get("label") == "Kling 2.6 Pro"
      and entry.get("paid_only") is True,
      "kling26_pro picker entry missing or mislabeled")
check("kling26_pro" in app.PER_SECOND_MODELS,
      "kling26_pro missing from PER_SECOND_MODELS")
check(app.native_lengths("kling26_pro") == [5, 10],
      "kling26_pro lengths are not the published 5/10 steps")
check(app.ref_caps_for("kling26_pro") == (0, 0, 0),
      "kling26_pro reference caps are not the frame-only (0, 0, 0)")
check("kling26_pro" in app.TEXT_IMAGE_ONLY_MODELS,
      "kling26_pro missing from TEXT_IMAGE_ONLY_MODELS")
check(app.prompt_max_chars("kling26_pro") == 2000,
      "kling26_pro prompt cap moved off the 2,000 house cap "
      "(the route publishes no prompt limit)")

# -- audio flags -----------------------------------------------------------

audio = app.LANE_AUDIO.get("kling26_pro") or {}
check(audio.get("native_speech") is True
      and audio.get("native_audio") is True,
      "kling26_pro is not flagged native speech + audio")

# -- the submit sends pro mode with native audio ---------------------------

check('"kling26_pro": ("kuaishou/kling-2.6-video", "kling_mode")'
      in SRC,
      "kling26_pro lost its UnificAlly model id / kling_mode style")
submit = func_src("submit_unifically_job")
check('if model == "kling26_pro":' in submit
      and 'inp["native_audio"] = True' in submit
      and 'inp["aspect_ratio"] = params["aspect_ratio"]' in submit
      and 'inp.pop("end_image_url", None)' in submit,
      "the UnificAlly submit lost the kling26_pro native_audio "
      "block")
check('if model == "kling26_pro" and end_image:' in SRC,
      "create validation lost the kling26_pro end-frame refusal")

# -- pricing picture ---------------------------------------------------------

lane = pricing.frontier_lane("kling26_pro", "1080p", rates)
check(lane["cost_cents_per_second"] == 12.61,
      "kling26_pro cost is not the UnificAlly rate plus the "
      "cut post figure")
check(lane["sell_cents_per_second"] == 15.875,
      "kling26_pro customer sell is not the 1.25x minimum")
check(lane["pricing_basis"] == "standard",
      "kling26_pro does not resolve on the standard basis")
check(lane["can_undercut"] is None
      and lane["higgsfield_effective_cents_per_second"] is None,
      "kling26_pro carries an invented Higgsfield figure")
owner_lane = pricing.frontier_lane("kling26_pro", "1080p",
                                   rates, owner=True)
check(owner_lane["sell_cents_per_second"] == 12.61,
      "kling26_pro owner rate is not the raw UnificAlly cost")
est = pricing.per_second_estimate("kling26_pro", "1080p", 10,
                                  0.0, rates)
check(est["raw_cost_cents"] == 126.1
      and est["balance_debit_cents"] == 159,
      "kling26_pro 10s estimate drifted (raw 126.1 / debit 159)")

# -- the std lane is untouched ----------------------------------------------

check(pricing.PROVIDER_RATES_CENTS_PER_SECOND.get("kling26_std")
      == {"720p": 3.78},
      "kling26_std rate moved")
std_audio = app.LANE_AUDIO.get("kling26_std") or {}
check(std_audio.get("native_speech") is False
      and std_audio.get("native_audio") is False,
      "kling26_std stopped being silent as wired")

if failures:
    print("FAIL check_kling26_pro_lane")
    for f in failures:
        print(" -", f)
    sys.exit(1)
print("PASS check_kling26_pro_lane")
