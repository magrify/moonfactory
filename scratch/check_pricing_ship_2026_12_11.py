"""Pricing ship pin (Jack, 2026-12-11). No network, no Modal.
Public pricing carries no costs, margins or routes. The public
page states the live count, the real free terms and verified
wins only. Checkout returns speak moonfactory.app and recovery
is per session with promo codes off.
Run: modal-venv python scratch/check_pricing_ship_2026_12_11.py
"""
import json, sys
from pathlib import Path
ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))
import app, pricing  # noqa: E402

def check(cond, msg):
    if not cond:
        raise SystemExit("FAIL " + msg)

for owner in (False, True):
    blob = json.dumps(pricing.public_pricing(owner=owner))
    for bad in ("margin", "markup", "measured_cost", "floor_price",
                "post_cost", "cost_cents", "provider", "per_second_rates",
                "pricing_basis", "minimum_cents", "raw_cents", "endpoint"):
        check(bad not in blob, f"public pricing leaks {bad} owner={owner}")
src = (ROOT / "platform" / "app.py").read_text()
api = src[src.index('@web.get("/api/pricing")'):src.index('@web.get("/api/effects")')]
for bad in ("rates_cents_per_second\": state", "cost_cents_per_source",
            "can_undercut", "MODEL_PROVIDER"):
    check(bad not in api, f"/api/pricing leaks {bad}")
check('"measured_cost_cents"' not in src, "config measured cost")
full = app._pricing_page()
page = full[full.index("<h1"):]
check("<title>Moonfactory pricing</title>" in full, "title")
total = len(app.MODELS) + len(pricing.IMAGE_LANES) + 1 \
    + len(pricing.AUDIO_LANES)
for want in (f"{total} video, photo, and audio models", "5 free watermarked clips",
             "Pay per video", "Balance never expires",
             "Paid models need a payment first", "Kling 4.0",
             "November 2026"):
    check(want in page, f"page missing {want!r}")
for bad in ("Seedance", "FrameHush", "BeatAPI", "UnificAlly",
            "margin", "raw cost", "$1 "):
    check(bad not in page, f"page carries {bad}")
check('href="/pricing"' in app.APP_HTML, "studio footer pricing")
check('endswith(".modal.run")' in src and "https://moonfactory.app" in src,
      "checkout host")
check('"allow_promotion_codes": False' in src, "promo off")
check("allow_promotion_codes=True" not in src, "promo on")
check("checkout.session.expired" in src and '"opt_in"' in src, "recovery")
check(pricing.TOPUP_MIN_CENTS == 500 and min(pricing.TOPUP_PACKS_CENTS) == 500,
      "$5 minimum")
print("PASS check_pricing_ship_2026_12_11")
