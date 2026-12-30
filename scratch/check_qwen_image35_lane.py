"""Local checks for the Qwen Image 3.5 image lane (wired
2026-12-30, frontier auto-wire sweep).

Alibaba released Qwen Image 3.5 on 2026-12-30, a single
model for text to image, image to image and multi-turn
editing. These checks pin the wired state so a later edit
cannot quietly drop or reprice it:

- exactly one image lane carries the Qwen Image 3.5 name;
- it rides fal, the route wired for this model
  (Moonfactory already holds the fal key; the maker's own
  QwenCloud route would need a new Alibaba account);
- fal splits the model into two endpoints with identical
  output pricing (fal's own API docs for both, read
  2026-12-30): text to image at
  alibaba/qwen-image-3.5/text-to-image and edit at
  alibaba/qwen-image-3.5/edit, $0.012 per output image at
  1K and $0.024 at 2K, the edit endpoint adding $0.008
  per input image;
- one lane sells both endpoints: a plain job posts to
  the text endpoint, a job with reference pictures (up
  to 10, the endpoint's cap) posts to the edit endpoint,
  the per-picture input charge riding the shared
  reference surcharge table at 0.8c;
- two tiers sell (1K / 2K) plus the Qwen family's six
  shaped sizes per tier at the tier's price;
- the price shape is the standing one: the owner pays
  the raw provider cost, a customer pays raw x
  FRONTIER_MIN_MARKUP rounded up through the shared
  charge path, never a cent short;
- the lane is a clean paid lane whose label $ mark
  matches the tier the picker computes, and image
  submits dispatch it through the shared fal branch,
  which sends the tier as explicit image_size dimensions
  under the fal_image_size flag and switches to the edit
  endpoint when reference pictures ride.

The fal submit payload stays PAYLOAD-UNVERIFIED, like
every fal image lane, until a funded job proves it; no
live job ran under the Modal spend gate.

Run:  modal-venv python scratch/check_qwen_image35_lane.py
"""
import sys
from pathlib import Path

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

# --- the shelf shape ---------------------------------------------------

names = {lane_id: lane.get("label", "").split(" · ")[0]
         for lane_id, lane in pricing.IMAGE_LANES.items()}
pair = sorted(lid for lid, name in names.items()
              if name.startswith("Qwen Image 3.5"))
check(pair == ["qwen_image35"],
      "exactly one lane carries the Qwen Image 3.5 name")

lane = pricing.IMAGE_LANES["qwen_image35"]
check(names["qwen_image35"] == "Qwen Image 3.5",
      "qwen_image35 serves its own name Qwen Image 3.5")
check(lane.get("provider") == "fal",
      "qwen_image35 rides fal, the wired route")
check(lane.get("endpoint") == "alibaba/qwen-image-3.5/text-to-image",
      "qwen_image35 text endpoint drifted from fal's "
      "published endpoint")
check(lane.get("fal_edit_endpoint") == "alibaba/qwen-image-3.5/edit",
      "qwen_image35 edit endpoint drifted from fal's "
      "published endpoint")
check(lane.get("fal_image_size") is True,
      "qwen_image35 carries the fal_image_size flag its "
      "submit shape needs")
check(lane.get("references") is True,
      "qwen_image35 declares reference pictures")
check(not lane.get("uncensored") and not lane.get("free")
      and not lane.get("edit"),
      "qwen_image35 is a clean paid lane (references ride "
      "the lane, it is not a source-edit lane)")
check(app.image_picker_class("qwen_image35") == "paid",
      "qwen_image35 groups as paid in the image picker")
check(app.image_lane_name("qwen_image35") == "Qwen Image 3.5",
      "the picker serves the plain name Qwen Image 3.5")
check(app.image_lane_tier("qwen_image35") == 1,
      "qwen_image35 bands at tier 1")
check(lane["label"].split(" · ")[1] == "$",
      "qwen_image35 label marks match its computed tier")

# --- the price shape -----------------------------------------------------
ASPECTS = ("16:9", "9:16", "4:3", "3:4", "3:2", "2:3")
for size, raw, charge in (("1K", 1.2, 2), ("2K", 2.4, 3)):
    check(lane["raw_cents"][size] == raw,
          f"qwen_image35 raw cost at {size} drifted from "
          "the fal list figure")
    got_raw, debit = pricing.image_lane_price(
        "qwen_image35", size)
    check(got_raw == raw
          and abs(debit - raw * pricing.FRONTIER_MIN_MARKUP)
          < 1e-9,
          f"qwen_image35 customer debit at {size} is not "
          "raw x the standard frontier markup")
    raw_o, debit_o = pricing.image_lane_price(
        "qwen_image35", size, owner=True)
    check(raw_o == raw and debit_o == raw,
          f"qwen_image35 owner price at {size} is not the "
          "raw provider cost")
    check(pricing.image_lane_charge_cents("qwen_image35", size)
          == charge,
          f"qwen_image35 customer charge at {size} is not "
          "the x1.25 round-up")
    for aspect in ASPECTS:
        shaped = f"{size}-{aspect}"
        check(lane["raw_cents"].get(shaped) == raw,
              f"qwen_image35 shaped size {shaped} does not "
              "ride its tier's price")
check(pricing.IMAGE_ASPECTS["qwen_image35"] == ASPECTS,
      "qwen_image35 aspect set drifted")
check(pricing.image_size_label("qwen_image35", "1K")
      == "1024 x 1024"
      and pricing.image_size_label("qwen_image35", "2K")
      == "2048 x 2048",
      "qwen_image35 size labels drifted from the tier "
      "mapping")

# --- the reference (edit endpoint) price shape ---------------------------
check(pricing.IMAGE_REFERENCE_SURCHARGE_CENTS.get(
    "qwen_image35") == 0.8,
    "qwen_image35 per-picture input surcharge drifted "
    "from fal's $0.008 figure")
got_raw, debit = pricing.image_lane_price(
    "qwen_image35", "1K", reference_count=1)
check(got_raw == 2.0 and abs(debit - 2.5) < 1e-9,
      "one reference at 1K does not price at output plus "
      "one input charge")
got_raw, _debit = pricing.image_lane_price(
    "qwen_image35", "2K", reference_count=10)
check(abs(got_raw - 10.4) < 1e-9,
      "ten references at 2K do not price at output plus "
      "ten input charges")

# --- the controls entry ----------------------------------------------------
entry = controls.image_entry("qwen_image35")
check(entry is not None, "qwen_image35 has no controls entry")
check((entry.get("inputs") or {}).get("references") == 10,
      "qwen_image35 reference cap drifted from fal's 10")
check(entry.get("prompt_max") == 5000,
      "qwen_image35 prompt cap drifted from fal's 5,000")
control_ids = [c["id"] for c in entry["controls"]]
check(control_ids == ["seed", "file_format",
                      "improve_prompt", "background"],
      "qwen_image35 controls drifted from fal's schema "
      "fields")

# --- the dispatch route ------------------------------------------------
# The image submit lives inside the api() function and branches
# on the lane's provider, so this lane dispatches through the
# shared fal branch: the fal_image_size flag sends the tier as
# explicit dimensions, and reference pictures switch the post
# to the lane's fal_edit_endpoint with hosted image_urls.
check('if provider == "fal":' in SRC
      and "https://queue.fal.run/{endpoint}" in SRC,
      "image submits dispatch fal lanes through the shared "
      "fal branch")
check('lane.get("fal_image_size")' in SRC
      and 'payload["image_size"] = {"width": width,' in SRC,
      "the fal branch no longer sends the explicit "
      "dimensions the Qwen Image 3.5 lane is priced on")
check('lane.get("fal_edit_endpoint")' in SRC
      and 'payload["image_urls"] = image_urls' in SRC
      and 'endpoint = lane["fal_edit_endpoint"]' in SRC,
      "the fal branch no longer switches to the edit "
      "endpoint when reference pictures ride")

if failures:
    print("FAIL")
    for f in failures:
        print(" -", f)
    sys.exit(1)
print("PASS check_qwen_image35_lane")
