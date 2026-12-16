"""Local checks for the FLUX 3.1 image lanes (wired
2026-12-04, frontier auto-wire sweep).

Black Forest Labs released FLUX 3.1 Image on 2026-12-03 as
the successor to the carried Flux 3 lane, in two modes with
the same features: quality and fast. These checks pin the
wired state so a later edit cannot quietly drop or reprice
them:

- exactly two image lanes carry the Flux 3.1 name, the
  quality mode and its Fast mode, each under its own name;
- both ride fal, the cheapest verified route (fal's own
  model pages, read 2026-12-04, price both modes at exactly
  BFL's list figures, and Moonfactory already holds the fal
  key);
- the prices are the LIST figures, not BFL's launch
  promotion (50% off to 2026-12-17, 25% off to 2026-12-31):
  the promotion is temporary, so the lanes price on list and
  it only widens the margin while it lasts;
- three tiers sell (1K / 2K / 4K) plus the standard six
  shaped sizes per tier at the tier's price, the price
  riding the tier alone;
- the price shape is the standing one: the owner pays the
  raw provider cost, a customer pays raw x
  FRONTIER_MIN_MARKUP rounded up through the shared charge
  path, never a cent short;
- both lanes are clean paid text to image lanes whose label
  $ marks match the tier the picker computes, and image
  submits dispatch them through the shared fal branch,
  which sends the tier as the resolution enum value and the
  shape as aspect_ratio under the lanes' fal_resolution
  flag (fal's schema for this model has no image_size and
  no num_images field).

The fal submit payload stays PAYLOAD-UNVERIFIED, like every
fal image lane, until a funded job proves it; no live job
ran under the Modal spend gate.

Run:  modal-venv python scratch/check_flux31_lanes.py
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

# --- the 3.1 shelf shape ---------------------------------------------

names = {lane_id: lane.get("label", "").split(" · ")[0]
         for lane_id, lane in pricing.IMAGE_LANES.items()}
pair = sorted(lid for lid, name in names.items()
              if name.startswith("Flux 3.1"))
check(pair == ["flux31_image", "flux31_image_fast"],
      "exactly the quality and Fast lanes carry the Flux "
      "3.1 name")

ASPECTS = ("auto", "21:9", "2:1", "16:9", "3:2", "7:5", "4:3", "5:4", "1:1", "4:5", "3:4", "5:7", "2:3", "9:16", "1:2")
for lane_id, tier_name, endpoint, raws, tier, marks, charges in (
        ("flux31_image", "Flux 3.1",
         "blackforestlabs/flux-3.1/text-to-image",
         {"1K": 3.0, "2K": 6.0, "4K": 28.0}, 2, "$$",
         {"1K": 4, "2K": 8, "4K": 35}),
        ("flux31_image_fast", "Flux 3.1 Fast",
         "blackforestlabs/flux-3.1/fast/text-to-image",
         {"1K": 1.5, "2K": 4.0, "4K": 11.0}, 1, "$",
         {"1K": 2, "2K": 5, "4K": 14})):
    lane = pricing.IMAGE_LANES[lane_id]
    check(names[lane_id] == tier_name,
          f"{lane_id} serves its own name {tier_name}")
    check(lane.get("provider") == "fal",
          f"{lane_id} rides fal, the cheapest verified route")
    check(lane.get("endpoint") == endpoint,
          f"{lane_id} endpoint drifted from {endpoint}")
    check(lane.get("fal_resolution") is True,
          f"{lane_id} carries the fal_resolution flag its "
          "submit shape needs")
    check(not lane.get("uncensored") and not lane.get("free")
          and not lane.get("edit"),
          f"{lane_id} is a clean paid text to image lane")
    check(app.image_picker_class(lane_id) == "paid",
          f"{lane_id} groups as paid in the image picker")
    check(app.image_lane_name(lane_id) == tier_name,
          f"the picker serves the plain name {tier_name}")
    check(app.image_lane_tier(lane_id) == tier,
          f"{lane_id} bands at tier {tier}")
    check(lane["label"].split(" · ")[1] == marks,
          f"{lane_id} label marks match its computed tier")

    # --- the price shape -------------------------------------------
    for size, raw in raws.items():
        check(lane["raw_cents"][size] == raw,
              f"{lane_id} raw cost at {size} drifted from "
              "the fal list figure")
        got_raw, debit = pricing.image_lane_price(lane_id, size)
        check(got_raw == raw
              and abs(debit - raw * pricing.FRONTIER_MIN_MARKUP)
              < 1e-9,
              f"{lane_id} customer debit at {size} is not raw "
              "x the standard frontier markup")
        raw_o, debit_o = pricing.image_lane_price(
            lane_id, size, owner=True)
        check(raw_o == raw and debit_o == raw,
              f"{lane_id} owner price at {size} is not the "
              "raw provider cost")
        check(pricing.image_lane_charge_cents(lane_id, size)
              == charges[size],
              f"{lane_id} customer charge at {size} is not "
              "the x1.25 round-up")
        # The shaped sizes ride the tier's price alone.
        for aspect in ASPECTS:
            shaped = f"{size}-{aspect}"
            check(lane["raw_cents"].get(shaped) == raw,
                  f"{lane_id} shaped size {shaped} does not "
                  "ride its tier's price")
    check(pricing.IMAGE_ASPECTS[lane_id] == ASPECTS,
          f"{lane_id} aspect set drifted")
    check(pricing.image_size_label(lane_id, "1K")
          == "1024 x 1024"
          and pricing.image_size_label(lane_id, "4K")
          == "4096 x 4096",
          f"{lane_id} size labels drifted from BFL's tier "
          "mapping")

# --- the dispatch route ------------------------------------------------
# The image submit lives inside the api() function and branches
# on the lane's provider, so the 3.1 lanes dispatch through the
# shared fal branch, which posts to fal's queue; under the
# fal_resolution flag it sends the tier as the resolution enum
# and the shape as aspect_ratio, with no num_images field.
check('if provider == "fal":' in SRC
      and "https://queue.fal.run/{endpoint}" in SRC,
      "image submits dispatch fal lanes through the shared "
      "fal branch")
check('lane.get("fal_resolution")' in SRC
      and '"resolution": tier.lower()' in SRC
      and 'payload["aspect_ratio"] = aspect' in SRC,
      "the fal branch no longer sends the resolution enum "
      "shape the FLUX 3.1 lanes are priced on")

if failures:
    print("FAIL")
    for f in failures:
        print(" -", f)
    sys.exit(1)
print("PASS check_flux31_lanes")
