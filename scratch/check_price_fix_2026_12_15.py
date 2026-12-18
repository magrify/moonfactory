"""Price fix checks, 2026-12-15. If we beat them, do not cut.

Exact sub-cent billing only for Soul 2.0, the losing rounding
cell. Kling 3.0 720p sound text and image at the cheapest
non-losing figure. Every other image charge keeps the old
whole-cent formula, and the Dec 10 winning video cells keep
their exact sell rates.
"""
import math
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))
import pricing  # noqa: E402

failures = []
def check(cond, msg):
    if not cond:
        failures.append(msg)

# Soul exact, customer and owner. The 1.25x floor yields
# only at 1080p, where it blocked the monthly undercut:
# 0.57 / 0.971 = 0.5870237c, exact ledger 0.5871c. No video
# finishing cost rides an image. Soul 720p already won.
check(pricing.image_lane_charge_cents("soul2", "720p") == 0.4, "soul 720")
check(pricing.image_lane_charge_cents("soul2", "1080p") == 0.5871, "soul 1080")
check(pricing.image_lane_charge_cents("soul2", "720p", owner=True) == 0.32, "soul owner")
check(pricing.image_lane_charge_cents("soul2", "1080p", owner=True) == 0.57,
      "soul 1080 owner")
check(0.4 < 0.615, "soul 720 does not beat Higgsfield figure")
check(0.5871 < 0.59 < 0.6146, "soul 1080 does not beat monthly figures")
check(0.5871 * (1 - pricing.STRIPE_PCT) >= 0.57,
      "soul 1080 below raw after Stripe percentage")
for size in pricing.IMAGE_LANES["soul2"]["raw_cents"]:
    tier = size.partition("-")[0]
    check(pricing.image_lane_charge_cents("soul2", size)
          == (0.4 if tier == "720p" else 0.5871),
          f"soul variant moved {size}")
    check(pricing.image_lane_charge_cents("soul2", size, owner=True)
          == (0.32 if tier == "720p" else 0.57),
          f"soul owner variant moved {size}")

# Ledger: fraction survives whole-cent moves, refund exact.
u = {"balance_cents": 500}
pricing.debit_balance_exact(u, 0.4)
check(pricing.balance_total_cents(u) == 499.6, f"ledger debit {u}")
u["balance_cents"] = int(u["balance_cents"]) - 59  # old whole-cent charge
check(pricing.balance_total_cents(u) == 440.6, f"fraction lost {u}")
pricing.credit_balance_exact(u, 0.4)
check(pricing.balance_total_cents(u) == 441, f"ledger refund {u}")
check(isinstance(pricing.balance_total_cents({"balance_cents": 5}), int),
      "old record not int")
pricing.debit_balance_exact(u, 0.5871)
check(pricing.balance_total_cents(u) == 440.4129, f"soul ledger debit {u}")
pricing.credit_balance_exact(u, 0.5871)
check(pricing.balance_total_cents(u) == 441, f"soul ledger refund {u}")

# No winning image cell cut: all non-exact charges equal the
# pre-fix whole-cent formula.
for lane_id, lane in pricing.IMAGE_LANES.items():
    if lane_id in pricing.EXACT_IMAGE_LANES:
        continue
    for size in lane["raw_cents"]:
        if (lane_id, size.partition("-")[0]) in pricing.EXACT_IMAGE_CELLS:
            continue  # later losing cell, own check
        _raw, debit = pricing.image_lane_price(lane_id, size)
        check(pricing.image_lane_charge_cents(lane_id, size)
              == pricing.customer_debit_cents(debit),
              f"image cell moved {lane_id} {size}")

# Dec 10 winning video cells, exact sell rates before this fix.
WINNING = {
    ("wan3", "720p"): 8.0, ("wan3", "1080p"): 17.0,
    ("kling4", "720p"): 4.625, ("kling4", "1080p"): 5.5,
}
for (m, r), sell in WINNING.items():
    got = pricing.frontier_lane(m, r)["sell_cents_per_second"]
    check(got == sell, f"winning cell moved {m} {r}: {got} != {sell}")

# Kling 3.0 720p sound: text/image cheapest non-losing,
# reference unchanged. Silent text/image moved to the
# ToAPIs basis 2026-12-18 (cheapest-route pass): 7.513.
for mode in ("text", "image"):
    e = pricing.per_second_estimate("kling3", "720p", 5, mode=mode,
                                    controls={"audio": True})
    check(e["sell_cents_per_second"] == 10.485, f"kling3 {mode} {e}")
    check(e["balance_debit_cents"] == 53, f"kling3 debit {mode}")
    check(e["sell_cents_per_second"] * (1 - pricing.STRIPE_PCT) >= 10.18 - 1e-9,
          "kling3 below cost plus Stripe percentage")
ref = pricing.per_second_estimate("kling3", "720p", 5, mode="reference",
                                  controls={"audio": True})
check(ref["sell_cents_per_second"] == 11.792, "kling3 reference moved")
silent = pricing.per_second_estimate("kling3", "720p", 5, mode="text",
                                     controls={"audio": False})
check(silent["sell_cents_per_second"] == 7.513, "kling3 silent moved")

# Picker display (2026-12-15 follow-up): the shelf figure
# menus and pricing payloads show for Kling 3.0 720p is the
# real default text/image sound quote, not the reference
# shelf row. Display only, so the shelf row and the reference
# and silent charges above stay exact, and every other lane
# still displays its frontier rate.
shown = pricing.displayed_sell_cents_per_second("kling3", "720p")
check(shown == 10.485, f"kling3 picker figure {shown}")
check(min(pricing.displayed_sell_cents_per_second("kling3", r)
          for r in ("720p", "1080p", "4K")) == 10.485,
      "kling3 lowest picker rate moved")
check(pricing.frontier_lane("kling3", "720p")["sell_cents_per_second"]
      == 11.792, "kling3 shelf row moved")
check(ref["balance_debit_cents"] == 59, "kling3 reference debit moved")
check(pricing.public_pricing()["frontier_lanes"]["kling3"]["720p"]
      ["sell_cents_per_second"] == 10.485, "public pricing picker figure")
check(pricing.displayed_sell_cents_per_second("kling3", "720p", owner=True)
      == 10.09, "kling3 owner display")
for m, rs in pricing.PROVIDER_RATES_CENTS_PER_SECOND.items():
    for r in rs:
        if (m, r) == ("kling3", "720p"):
            continue
        check(pricing.displayed_sell_cents_per_second(m, r)
              == pricing.frontier_lane(m, r)["sell_cents_per_second"],
              f"display moved {m} {r}")

# App wiring pins.
SRC = (ROOT / "platform" / "app.py").read_text()
for needle in ("pricing.debit_balance_exact(user, charge)",
               "pricing.credit_balance_exact(owner, charge)",
               '"balance_subcent_units"',
               "pricing.displayed_sell_cents_per_second(\n"
               "                    model_id, res, table[\"rates\"])",
               '"sell_cents_per_second": displayed,',
               "(q.price_cents / 100).toFixed(6)"):
    check(needle in SRC, f"app missing {needle}")

if failures:
    print("FAIL"); [print(" -", f) for f in failures]; sys.exit(1)
print("PASS price fix 2026-12-15")
