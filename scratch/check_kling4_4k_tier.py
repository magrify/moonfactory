"""Local checks for the Kling 4.0 4K tier (2026-12-02,
frontier sweep tier diff).

Kling turned on native 4K for Kling 4.0 on 2026-11-19;
the lane already carried the model on UnificAlly, whose
own Kling 4.0 page (read 2026-12-02) prices the 4K mode
at $0.441/s, under Kie's $0.495/s and fal's $0.549/s.
This pin holds the tier extension so a later edit cannot
quietly drop or reprice it:

- the seeded 4K cell is UnificAlly's plain $0.441/s (the
  with-video-element rate bills a product the lane does
  not sell: its caps are 10 images / no videos / no
  audio); the lower tiers keep their 2026-11-27 figures;
- MODEL_RESOLUTIONS sells 4K and the studio MODEL_OPTS
  offers it;
- the provider stays UnificAlly at every tier (no
  per-resolution override: the primary route itself
  sells the tier), and the UnificAlly submit's shared
  kling_mode map sends mode="4k" at this tier;
- pricing rides the standard machinery: no Higgsfield
  per-resolution figure for Kling 4.0 at 4K exists in
  the primary-read records, so the tier sells at the
  x1.25 minimum on the standard basis with can_undercut
  unanswered, and the owner pays the raw cost;
- HDR is not sold (a separate per-second add-on on the
  supplier, not a resolution tier; the submit sends no
  HDR flag).

PAYLOAD-UNVERIFIED like the rest of the UnificAlly
submit: no proof job ran (MODAL SPEND: NONE AUTHORIZED).

No Modal calls, no network, no generation.

Run:  modal-venv python scratch/check_kling4_4k_tier.py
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


# -- the tier and its route ---------------------------------------------

check(pricing.PROVIDER_RATES_CENTS_PER_SECOND.get("kling4")
      == {"720p": 12.6, "1080p": 18.9, "4K": 44.1},
      "kling4 seeded rates drifted from the UnificAlly row "
      "with the $0.441/s 4K cell")
check(pricing.MODEL_RESOLUTIONS.get("kling4")
      == ("720p", "1080p", "4K"),
      "kling4 resolutions drifted (4K tier not sold)")
check(app.MODEL_PROVIDER.get("kling4") == "unifically",
      "kling4 does not route to unifically")
for tier in ("720p", "1080p", "4K"):
    check(app.provider_for("kling4", tier) == "unifically",
          f"kling4 {tier} does not resolve to unifically")
check("kling4" not in app.SIZE_PICKER_SINGLE,
      "kling4 picker-restricted away from a priced tier")
rates = {"kling4": pricing.PROVIDER_RATES_CENTS_PER_SECOND["kling4"]}
check(app.offered_resolutions("kling4", rates)
      == ["720p", "1080p", "4K"],
      "kling4 does not offer the 4K tier")

# -- the submit sends the tier ------------------------------------------

submit = func_src("submit_unifically_job")
check('"4K": "4k"' in submit and "kling_mode" in submit,
      "the UnificAlly submit lost the 4K -> 4k mode map")
check('"kling4": ("kuaishou/kling-4.0-video", "kling_omni")' in SRC,
      "kling4 lost its UnificAlly model id / kling_omni style")
check("dynamic_range" not in submit and "hdr" not in submit.lower(),
      "the UnificAlly submit grew an HDR flag (HDR is not sold)")

# -- pricing picture ------------------------------------------------------

lane = pricing.frontier_lane("kling4", "4K", rates)
check(lane["cost_cents_per_second"] == 44.11,
      "kling4 4K cost is not the UnificAlly rate plus the cut post figure")
check(lane["sell_cents_per_second"] == 55.25,
      "kling4 4K customer sell is not the 1.25x minimum")
check(lane["pricing_basis"] == "standard",
      "kling4 4K does not resolve on the standard basis")
check(lane["can_undercut"] is None
      and lane["higgsfield_effective_cents_per_second"] is None,
      "kling4 4K carries an invented Higgsfield figure")
owner_lane = pricing.frontier_lane("kling4", "4K", rates, owner=True)
check(owner_lane["sell_cents_per_second"] == 44.11,
      "kling4 4K owner rate is not the raw UnificAlly cost")
est = pricing.per_second_estimate("kling4", "4K", 5, 0.0, rates)
check(est["raw_cost_cents"] == 220.55 and est["balance_debit_cents"] == 277,
      "kling4 4K 5s estimate drifted (raw 220.55 / debit 277)")
est_owner = pricing.per_second_estimate(
    "kling4", "4K", 5, 0.0, rates, owner=True)
check(est_owner["balance_debit_cents"] == 221,
      "kling4 4K owner 5s debit is not the raw cost rounded up")

# -- the studio offers the tier ------------------------------------------

check("kling4:" in SRC
      and "resolutions: ['720p', '1080p', '4K']" in SRC.split(
          "kling4: { durations:")[1].split("},")[0],
      "studio MODEL_OPTS lost the kling4 4K resolution")

if failures:
    print("FAIL check_kling4_4k_tier")
    for f in failures:
        print(" -", f)
    sys.exit(1)
print("PASS check_kling4_4k_tier")
