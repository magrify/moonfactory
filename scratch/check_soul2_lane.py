"""Local checks for the Soul 2.0 image lane (2026-11-28).

Jack heard Higgsfield's Soul 2.0 is dirt cheap and unreal for
AI UGC, asked whether Moonfactory carries it (it did not), and
ordered the direct Higgsfield API wired with a one-off
exception to the no-expiring-credits rule (the API balance
expires 12 months after each top-up; every other route was
checked in the 2026-11-28 route audit and none carries the
model). These checks pin the wired state:

- the Soul 2.0 lane carries its own name under its own id,
  never folded into a composite (the Soul ID character lane
  joined it under its own distinct name on 2026-12-18);
- the lane rides Higgsfield's direct API at the published
  rates ($0.0032 per image at 720p, $0.0057 at 1080p, read
  from Higgsfield's own model pages 2026-11-28);
- the price shape is the standing one: the owner pays the raw
  provider cost, billed exact on the sub-cent ledger since
  2026-12-15. Customer 720p stays raw x FRONTIER_MIN_MARKUP
  at 0.4 cents. At 1080p the 1.25x floor yields where it
  blocked undercutting, so raw plus Stripe's percentage fee
  bills 0.5871 cents, never below raw;
- the lane is a clean paid text to image lane at the $ tier,
  shaped over Higgsfield's six non-square ratios;
- image submits dispatch it through the Higgsfield branch
  (the documented Soul V2 body) and polls read the
  status_url the submit returns, the MAGI-2 envelope shape;
- the lane rides the existing Higgsfield credential: the
  provider's key env is HIGGSFIELD_API_KEY and the header
  builder sends the documented "Key KEY_ID:KEY_SECRET".

The submit payload stays PAYLOAD-UNVERIFIED until a funded
HIGGSFIELD_API_KEY proves it; no key was in the secret store
when this lane was wired, and the $5 minimum top-up is the
owner's payment step, so no live job ran in this pass.

Run:  modal-venv python scratch/check_soul2_lane.py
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


# --- the shelf shape ---------------------------------------------------
names = {lane_id: lane.get("label", "").split(" · ")[0]
         for lane_id, lane in pricing.IMAGE_LANES.items()}
soul = sorted(lid for lid, name in names.items()
              if name.startswith("Soul"))
check(soul == ["soul2", "soul_id"],
      "exactly two lanes carry the Soul name, soul2 and soul_id "
      "(Soul ID, the character lane, joined 2026-12-18)")
check(names["soul2"] == "Soul 2.0",
      "the lane serves its own name Soul 2.0")
check(names["soul_id"] == "Soul ID",
      "the character lane serves its own name Soul ID")

lane = pricing.IMAGE_LANES["soul2"]
check(lane.get("provider") == "higgsfield",
      "soul2 rides Higgsfield's direct API")
check(lane.get("endpoint") == "higgsfield-ai/soul/v2/standard",
      "soul2 endpoint drifted from the documented Soul V2 path")
check(not lane.get("uncensored") and not lane.get("free")
      and not lane.get("edit") and not lane.get("references"),
      "soul2 is a clean paid text to image lane")
check(app.image_picker_class("soul2") == "paid",
      "soul2 groups as paid in the image picker")
check(app.image_lane_name("soul2") == "Soul 2.0",
      "the picker serves the plain name Soul 2.0")
check(app.image_lane_tier("soul2") == 1,
      "soul2 bands at the $ tier like its label says")

# --- sizes: two tiers over the six non-square ratios -------------------
for tier in ("720p", "1080p"):
    check(tier in lane["raw_cents"], f"soul2 sells the {tier} tier")
    for aspect in ("16:9", "9:16", "4:3", "3:4", "3:2", "2:3"):
        check(f"{tier}-{aspect}" in lane["raw_cents"],
              f"soul2 sells {tier} at {aspect}")
check(pricing.IMAGE_ASPECTS.get("soul2")
      == ("16:9", "9:16", "4:3", "3:4", "3:2", "2:3"),
      "soul2's aspect set drifted from Higgsfield's ratios")

# --- the price shape ----------------------------------------------------
for size, raw in (("720p", 0.32), ("1080p", 0.57)):
    check(lane["raw_cents"][size] == raw,
          f"soul2 raw cost at {size} drifted from Higgsfield's "
          "published rate")
    got_raw, debit = pricing.image_lane_price("soul2", size)
    expected = (raw * pricing.FRONTIER_MIN_MARKUP if size == "720p"
                else raw / (1 - pricing.STRIPE_PCT))
    check(got_raw == raw and abs(debit - expected) < 1e-9,
          f"soul2 customer debit at {size} drifted from policy")
    raw_o, debit_o = pricing.image_lane_price(
        "soul2", size, owner=True)
    check(raw_o == raw and debit_o == raw,
          f"soul2 owner price at {size} is not the raw "
          "provider cost")
check([pricing.image_lane_charge_cents("soul2", s)
       for s in ("720p", "1080p")] == [0.4, 0.5871],
      "soul2 customer charge is not exact policy price "
      "(0.4 / 0.5871 cents, 2026-12-15)")

# --- the credential ------------------------------------------------------
check(app.PROVIDER_KEY_ENV.get("higgsfield") == "HIGGSFIELD_API_KEY",
      "the higgsfield provider does not read HIGGSFIELD_API_KEY")
headers_src = func_src("_api_headers")
check('provider == "higgsfield"' in headers_src
      and '"Authorization": f"Key {key}"' in headers_src,
      "_api_headers no longer sends the documented Higgsfield "
      "Key header")

# --- the dispatch route ---------------------------------------------------
submit_src = func_src("_submit_provider_image")
check('elif provider == "higgsfield":' in submit_src,
      "image submits have no Higgsfield branch")
check('"resolution": tier' in submit_src
      and '"aspect_ratio": aspect or "1:1"' in submit_src
      and '"batch_size": 1' in submit_src
      and 'controls.apply_controls(' in submit_src,
      "the Higgsfield image submit no longer sends the "
      "documented Soul V2 body")
check('job["provider_status_url"] = status_url' in submit_src,
      "the Higgsfield image submit does not keep the status_url")

mirror_src = func_src("mirror_provider_image")
check('elif provider == "higgsfield":' in mirror_src,
      "image polls have no Higgsfield branch")
check('job.get("provider_status_url")' in mirror_src
      and 'get("images")' in mirror_src,
      "the Higgsfield image poll no longer reads the "
      "status_url or the images result list")

if failures:
    print("FAIL")
    for f in failures:
        print(" -", f)
    sys.exit(1)
print("PASS check_soul2_lane")
