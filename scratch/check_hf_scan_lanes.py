"""HF scan lane pins (2026-12-04 wiring run).

Jack's order: wire every gap from the 2026-12-04 Hugging
Face scan that has a pay-as-you-go endpoint with
non-expiring credits, plus the tiny self-host models as
house lanes. Twelve lanes landed:

Video (fal, the shared motion contract):
  wan22_animate          Wan 2.2 Animate (move)
  wan22_animate_replace  Wan 2.2 Animate Replace
  fal's own pages price both endpoints at $0.04 per
  video-second at 480p and $0.08 at 720p (read 2026-12-04,
  fal model pages and fal's pricing API).

Image (fal):
  hidream_i1   HiDream I1 Full, $0.05 per megapixel
  sana         Sana, $0.001 per megapixel
  sana15       Sana 1.5 (1.6B), $0.0075 per megapixel
  qwen_angles  Qwen Image Edit Multiple Angles (edit
               lane), $0.035 per megapixel, sold flat at
               the 1 MP rate on the "match" size

Image (house Kaggle ComfyUI worker, kaggle-comfy):
  pony_v6 (uncensored), animagine4, realvisxl,
  juggernaut_xl, lumina2, auraflow: SDXL-class and small
  checkpoints at the Krea/LongCat basis raw of 1.9 cents,
  owner pays the route's $0.

Every lane is PAYLOAD-UNVERIFIED: no proof job ran in the
wiring run (MODAL SPEND: NONE AUTHORIZED). The house
lanes' kernel graphs ride the worker-kaggle build; until
they land, those jobs fail clean at the queue bound.
"""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent
                       / "platform"))
import pricing  # noqa: E402

FAILURES = []


def check(cond, msg):
    if cond:
        print(f"  ok: {msg}")
    else:
        FAILURES.append(msg)
        print(f"  FAIL: {msg}")


print("== HF scan lanes ==")

# --- video: the two Wan 2.2 Animate motion lanes ---
for mid in ("wan22_animate", "wan22_animate_replace"):
    check(pricing.PROVIDER_RATES_CENTS_PER_SECOND.get(mid)
          == {"480p": 4.0, "720p": 8.0},
          f"{mid} raw rates moved")
    check(pricing.MODEL_RESOLUTIONS.get(mid) == ("480p", "720p"),
          f"{mid} resolutions moved")
    for res, sell in (("480p", 5.125), ("720p", 10.125)):
        lane = pricing.frontier_lane(
            mid, res, pricing.PROVIDER_RATES_CENTS_PER_SECOND)
        check(lane["sell_cents_per_second"] == sell,
              f"{mid} {res} customer sell is not {sell}c/s "
              f"(got {lane['sell_cents_per_second']})")
        check(lane["sell_cents_per_second"]
              >= lane["cost_cents_per_second"] * 1.25,
              f"{mid} {res} sell fell below the 1.25x floor")
    owner = pricing.frontier_lane(
        mid, "720p", pricing.PROVIDER_RATES_CENTS_PER_SECOND,
        owner=True)
    check(owner["sell_cents_per_second"] == 8.01,
          f"{mid} owner price is not the route cost "
          f"(got {owner['sell_cents_per_second']})")

# --- image: the fal lanes ---
FAL_IMAGE = {
    "hidream_i1": {
        "label": "HiDream I1 Full · $$$",
        "endpoint": "fal-ai/hidream-i1-full",
        "raw": {"1024x1024": 5.24, "1536x1024": 7.86,
                "1024x1536": 7.86, "2048x2048": 20.97},
        "charge": {"1024x1024": 7, "1536x1024": 10,
                   "1024x1536": 10, "2048x2048": 27},
    },
    "sana": {
        "label": "Sana · $",
        "endpoint": "fal-ai/sana",
        "raw": {"1024x1024": 0.105, "1536x1024": 0.157,
                "1024x1536": 0.157, "2048x2048": 0.419,
                "4096x4096": 1.678},
        "charge": {"1024x1024": 1, "1536x1024": 1,
                   "1024x1536": 1, "2048x2048": 1,
                   "4096x4096": 3},
    },
    "sana15": {
        "label": "Sana 1.5 · $",
        "endpoint": "fal-ai/sana/v1.5/1.6b",
        "raw": {"1024x1024": 0.786, "1536x1024": 1.18,
                "1024x1536": 1.18, "2048x2048": 3.146},
        "charge": {"1024x1024": 1, "1536x1024": 2,
                   "1024x1536": 2, "2048x2048": 4},
    },
    "qwen_angles": {
        "label": "Qwen Image Edit Multiple Angles · $$",
        "endpoint": "fal-ai/qwen-image-edit-2511-multiple-angles",
        "raw": {"match": 3.5},
        "charge": {"match": 5},
    },
}
for mid, want in FAL_IMAGE.items():
    lane = pricing.IMAGE_LANES.get(mid) or {}
    check(lane.get("label") == want["label"],
          f"{mid} label moved: {lane.get('label')!r}")
    check(lane.get("provider") == "fal",
          f"{mid} provider is not fal")
    check(lane.get("endpoint") == want["endpoint"],
          f"{mid} endpoint moved: {lane.get('endpoint')!r}")
    check(lane.get("raw_cents") == want["raw"],
          f"{mid} raw cents moved: {lane.get('raw_cents')}")
    check(not lane.get("free"),
          f"{mid} must stay a paid lane")
    for size, cents in want["charge"].items():
        got = pricing.image_lane_charge_cents(mid, size)
        check(got == cents,
              f"{mid} {size} customer charge is not {cents}c "
              f"(got {got})")
        raw, debit = pricing.image_lane_price(mid, size)
        check(abs(debit - raw * pricing.FRONTIER_MIN_MARKUP)
              < 1e-9,
              f"{mid} {size} debit is not raw x "
              f"FRONTIER_MIN_MARKUP")
check((pricing.IMAGE_LANES.get("qwen_angles") or {}).get("edit")
      is True, "qwen_angles lost its edit flag")
check(pricing.IMAGE_SIZE_LABELS.get("qwen_angles")
      == {"match": "Same size as your image"},
      "qwen_angles match size label moved")

# --- image: the house kaggle-comfy lanes ---
HOUSE_IMAGE = {
    "pony_v6": ("Pony Diffusion V6 XL · $", "pony-diffusion-v6-xl",
                True),
    "animagine4": ("Animagine XL 4.0 · $", "animagine-xl-4", False),
    "realvisxl": ("RealVisXL V5.0 · $", "realvisxl-v5", False),
    "juggernaut_xl": ("Juggernaut XL v9 · $", "juggernaut-xl-v9",
                      False),
    "lumina2": ("Lumina Image 2.0 · $", "lumina-image-2", False),
    "auraflow": ("AuraFlow · $", "auraflow", False),
}
for mid, (label, endpoint, unc) in HOUSE_IMAGE.items():
    lane = pricing.IMAGE_LANES.get(mid) or {}
    check(lane.get("label") == label,
          f"{mid} label moved: {lane.get('label')!r}")
    check(lane.get("provider") == "kaggle-comfy",
          f"{mid} provider is not kaggle-comfy")
    check(lane.get("endpoint") == endpoint,
          f"{mid} endpoint moved: {lane.get('endpoint')!r}")
    check(lane.get("raw_cents") == {"1024x1024": 1.9,
                                    "832x1216": 1.9,
                                    "1216x832": 1.9},
          f"{mid} raw cents moved: {lane.get('raw_cents')}")
    check(bool(lane.get("uncensored")) == unc,
          f"{mid} uncensored flag moved")
    check(not lane.get("free") and not lane.get("edit"),
          f"{mid} must stay a paid text-to-image lane")
    for size in ("1024x1024", "832x1216", "1216x832"):
        check(pricing.image_lane_charge_cents(mid, size) == 3,
              f"{mid} {size} customer charge is not 3c")
        check(pricing.image_lane_charge_cents(
            mid, size, owner=True) == 0,
            f"{mid} {size} owner charge is not the $0 route cost")

check(len(pricing.IMAGE_LANES) == 79,
      f"image shelf count moved: {len(pricing.IMAGE_LANES)}")

# --- app.py wiring pins ---
src = (pathlib.Path(__file__).resolve().parent.parent
       / "platform" / "app.py").read_text()
for mid in ("wan22_animate", "wan22_animate_replace"):
    check(f'"{mid}": "fal",' in src,
          f"{mid} provider map entry missing")
    check(f'"{mid}": (2, 30),' in src,
          f"{mid} duration bounds missing")
    check(f'"{mid}": 30.0,' in src,
          f"{mid} reference video cap missing")
check('"fal-ai/wan/v2.2-14b/animate/move"' in src,
      "animate move endpoint missing")
check('"fal-ai/wan/v2.2-14b/animate/replace"' in src,
      "animate replace endpoint missing")
check('model in ("wan22_animate", "wan22_animate_replace")' in src,
      "animate submit branch missing")
check('"wan22_animate", "wan22_animate_replace"))' in src,
      "animate lanes missing from a motion list")
check("def _queue_house_comfy_on_kaggle" in src,
      "house comfy queue conversion missing")
for mid in HOUSE_IMAGE:
    check(f'"{mid}"' in src, f"{mid} dispatch mention missing")
check('payload["image_urls"] = [source_image]' in src,
      "fal edit lane image_urls payload missing")

if FAILURES:
    print(f"\n{len(FAILURES)} FAILURES")
    sys.exit(1)
print("\nall HF scan lane pins hold")
