"""Local checks for the Nano Banana 3 image lane (wired
2026-12-09, frontier auto-wire sweep).

Google released Nano Banana 3 (Gemini API model
gemini-nano-banana-3, stable) on 2026-12-08, the successor
to the carried Nano Banana 2.1 lane. These checks pin the
wired state so a later edit cannot quietly drop or reprice
it:

- exactly one image lane carries the Nano Banana 3 name,
  under its own name, beside the carried 2.1 lane;
- it rides BeatAPI's fixed per-image Beta route
  (nano-banana-3-beta), the cheapest verified flat route:
  BeatAPI's own Nano Banana 3 page (read 2026-12-09) prices
  it at $0.025 per image at 1K and 2K, $0.035 at 4K and
  $0.050 at 8K, under Google's own Standard list at every
  tier; BeatAPI's per-token route for the same model is
  expressly estimate-priced and is not the route sold;
- four tiers sell (1K / 2K / 4K / 8K, 8K new in this
  generation) plus the family's thirteen shaped sizes per
  tier at the tier's price, the price riding the tier
  alone;
- the price shape is the standing one: the owner pays the
  raw provider cost, a customer pays raw x
  FRONTIER_MIN_MARKUP rounded up through the shared charge
  path, never a cent short;
- the lane is a clean paid text to image lane whose label
  $ marks match the tier the picker computes, and image
  submits dispatch it through the shared BeatAPI branch,
  which posts the lane's endpoint as the model to
  /v1/images/tasks with the tier as resolution and the
  shape as aspect_ratio.

The BeatAPI submit payload stays PAYLOAD-UNVERIFIED, like
every BeatAPI image lane, until a funded job proves it; no
live job ran under the Modal spend gate.

Run:  modal-venv python scratch/check_nano_banana3_lane.py
"""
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

# --- the shelf shape -------------------------------------------------

names = {lane_id: lane.get("label", "").split(" · ")[0]
         for lane_id, lane in pricing.IMAGE_LANES.items()}
pair = sorted(lid for lid, name in names.items()
              if name == "Nano Banana 3")
check(pair == ["nano_banana_3"],
      "exactly the one lane carries the Nano Banana 3 name")

ASPECTS = ("16:9", "9:16", "4:3", "3:4", "3:2", "2:3",
           "4:5", "5:4", "21:9", "4:1", "1:4", "8:1", "1:8")
RAWS = {"1K": 2.5, "2K": 2.5, "4K": 3.5, "8K": 5.0}
CHARGES = {"1K": 3.125, "2K": 4, "4K": 5, "8K": 7}

lane_id = "nano_banana_3"
lane = pricing.IMAGE_LANES[lane_id]
check(lane.get("provider") == "beatapi",
      "nano_banana_3 rides BeatAPI, the cheapest verified "
      "flat route")
check(lane.get("endpoint") == "nano-banana-3-beta",
      "nano_banana_3 endpoint drifted from the flat Beta "
      "model ID BeatAPI's page names")
check(not lane.get("uncensored") and not lane.get("free")
      and not lane.get("edit") and not lane.get("references"),
      "nano_banana_3 is a clean paid text to image lane")
check(app.image_picker_class(lane_id) == "paid",
      "nano_banana_3 groups as paid in the image picker")
check(app.image_lane_name(lane_id) == "Nano Banana 3",
      "the picker serves the plain name Nano Banana 3")
check(app.image_lane_tier(lane_id) == 2,
      "nano_banana_3 bands at tier 2")
check(lane["label"].split(" · ")[1] == "$$",
      "nano_banana_3 label marks match its computed tier")

# --- the price shape -------------------------------------------------
for size, raw in RAWS.items():
    check(lane["raw_cents"][size] == raw,
          f"nano_banana_3 raw cost at {size} drifted from "
          "the BeatAPI flat Beta figure")
    got_raw, debit = pricing.image_lane_price(lane_id, size)
    check(got_raw == raw
          and abs(debit - raw * pricing.FRONTIER_MIN_MARKUP)
          < 1e-9,
          f"nano_banana_3 customer debit at {size} is not "
          "raw x the standard frontier markup")
    raw_o, debit_o = pricing.image_lane_price(
        lane_id, size, owner=True)
    check(raw_o == raw and debit_o == raw,
          f"nano_banana_3 owner price at {size} is not the "
          "raw provider cost")
    check(pricing.image_lane_charge_cents(lane_id, size)
          == CHARGES[size],
          f"nano_banana_3 customer charge at {size} is not "
          "the x1.25 round-up")
    # The shaped sizes ride the tier's price alone.
    for aspect in ASPECTS:
        shaped = f"{size}-{aspect}"
        check(lane["raw_cents"].get(shaped) == raw,
              f"nano_banana_3 shaped size {shaped} does not "
              "ride its tier's price")
check(pricing.IMAGE_ASPECTS[lane_id] == ASPECTS,
      "nano_banana_3 aspect set drifted from the family's "
      "thirteen")
check(pricing.image_size_label(lane_id, "1K")
      == "1024 x 1024"
      and pricing.image_size_label(lane_id, "8K")
      == "8192 x 8192",
      "nano_banana_3 size labels drifted from Google's "
      "tier mapping")

# --- the dispatch route ------------------------------------------------
# The image submit lives inside the api() function and branches
# on the lane's provider, so this lane dispatches through the
# shared BeatAPI branch, which posts the lane's endpoint as the
# model to /v1/images/tasks with the tier as resolution and the
# shape as aspect_ratio.
check('elif provider == "beatapi":' in SRC
      and 'f"{BEATAPI_BASE}/v1/images/tasks"' in SRC
      and 'beat_body = {"model": endpoint, "prompt": prompt}'
      in SRC
      and 'beat_body["resolution"] = tier' in SRC,
      "image submits no longer dispatch BeatAPI lanes "
      "through the shared branch this lane is priced on")

if failures:
    print("FAIL")
    for f in failures:
        print(" -", f)
    sys.exit(1)
print("PASS check_nano_banana3_lane")
