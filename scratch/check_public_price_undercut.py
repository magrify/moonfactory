"""Verified public API prices read 2026-12-17.

Only losing customer cells move. Actual whole-cent debits
must win at every sold whole-second length, keep at least
25 percent over true raw cost, and leave the owner at raw.
Kling 4.5 Preview and Gemini Omni 1.1 Flash stay put because
the public figures sit below existing raw cost.
MAGI-2 left the table 2026-12-18: the FrameHush id the lane
ran on is dead on the account, and the account's live
MAGI-2 route (dmc-magi-2, $0.07/s logged in) puts raw cost
at 7.01c/s, so the 7.5c/s public figure sits below raw x
1.25 and the lane cannot beat it at the required margin;
it is pinned below as a named no-profit exception instead.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))
import pricing  # noqa: E402

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)


# model, size, old sell, new sell, public c/s, raw, lengths
CELLS = [
    ("seedance", "480p", 14.308, 7.663, 7.9, 3.51,
     list(range(4, 31)) + [45, 60, 90, 120]),
    ("seedance", "720p", 33.368, 16.49, 17.0, 4.71,
     list(range(4, 31)) + [45, 60, 90, 120]),
    ("seedance", "1080p", 76.307, 44.523, 45.9, 8.01,
     list(range(4, 31)) + [45, 60, 90, 120]),
    ("happywan", "480p", 4.538, 4.5, 4.7, 3.01,
     list(range(4, 46)) + [60, 90, 120]),
]
for model, res, old, new, public, raw, lengths in CELLS:
    lane = pricing.frontier_lane(model, res)
    check(lane["sell_cents_per_second"] == new < old,
          f"{model} {res} sell drifted")
    check(lane["cost_cents_per_second"] == raw,
          f"{model} {res} raw drifted")
    check(new >= raw * 1.25 - 1e-9,
          f"{model} {res} under 25 percent profit")
    check(pricing.frontier_lane(model, res, owner=True)
          ["sell_cents_per_second"] == raw,
          f"{model} {res} owner left raw")
    for seconds in lengths:
        debit = pricing.per_second_balance_debit_cents(
            model, res, seconds)
        check(debit < public * seconds,
              f"{model} {res} {seconds}s debit {debit} "
              f"does not beat {public * seconds}")

# Winning cells do not move.
for model, res, sell in [
        ("seedance", "4K", 133.537),
        ("happywan", "720p", 8.95),
        ("happywan", "1080p", 17.775),
        ("kling45_preview", "480p", 7.0),
        ("kling45_preview", "1080p", 25.876),
        ("omni11", "720p", 7.625),
        ("omni11", "1080p", 11.375),
        ("omni11", "4K", 22.625)]:
    check(pricing.frontier_lane(model, res)
          ["sell_cents_per_second"] == sell,
          f"{model} {res} moved")

# MAGI-2 no-profit exception (2026-12-18): raw on the only
# live FrameHush route is 7.01c/s; the 7.5c/s public figure
# is below raw x 1.25, so no sell rate can both beat it and
# keep the margin. The lane sells at the true-cost floor.
check(pricing.frontier_lane("magi2", "1080p")
      ["cost_cents_per_second"] == 7.01, "magi2 raw")
check(7.5 < 7.01 * 1.25, "magi2 public figure above floor")
check(pricing.frontier_lane("magi2", "1080p")
      ["sell_cents_per_second"] == 8.763, "magi2 sell")
check(pricing.frontier_lane("magi2", "1080p", owner=True)
      ["sell_cents_per_second"] == 7.01, "magi2 owner raw")

# Public Kling figures are below raw. Omni public run prices
# are below even three seconds of raw.
check(pricing.frontier_lane("kling45_preview", "480p")
      ["cost_cents_per_second"] == 5.51 > 4.48, "Kling draft raw")
check(pricing.frontier_lane("kling45_preview", "1080p")
      ["cost_cents_per_second"] == 20.61 > 17.91, "Kling raw")
for res, public_run in [("720p", 10), ("1080p", 15), ("4K", 30)]:
    raw = pricing.frontier_lane("omni11", res)[
        "cost_cents_per_second"]
    check(raw * 3 > public_run, f"Omni {res} raw")

# Nano Banana 3 exact 1K only, every shape.
for size, raw in pricing.IMAGE_LANES["nano_banana_3"][
        "raw_cents"].items():
    tier = size.partition("-")[0]
    charge = pricing.image_lane_charge_cents("nano_banana_3", size)
    if tier == "1K":
        check(charge == 3.125 < 3.4, f"Nano {size} charge")
        check(pricing.image_lane_charge_cents(
            "nano_banana_3", size, owner=True) == 2.5,
            f"Nano {size} owner")
    else:
        check(charge == {"2K": 4, "4K": 5, "8K": 7}[tier],
              f"Nano {size} winning cell moved")
    check(charge >= raw * 1.25 - 1e-9, f"Nano {size} profit")

if failures:
    print("FAIL")
    for failure in failures:
        print(" -", failure)
    sys.exit(1)
print("PASS check_public_price_undercut")
