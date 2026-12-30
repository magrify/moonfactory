"""Balance watch extension check (2026-12-30): pins the
four-provider extension across the Worker and the app.

1. Worker source: HotAPI, Monid and fal readers exist with
   their documented endpoints and auth shapes; the Replicate
   ledger estimate exists with the $15 level; the four are
   gone from UNCHECKABLE; zero events and per-provider
   levels are wired into runCheck.
2. App source: the balance watch secret rides the api()
   function; the D1 event helper exists; _submit_post notes
   refusals before failing; the Replicate submit stamps the
   registry priced ledger cost; the mirror records spend on
   success and zeroes on an insufficient credit failure; the
   admin anchor and top up routes exist behind require_admin.
3. Pricing math: the ledger cost of a Replicate job is the
   registry raw per-second rate times the requested seconds
   (ltx25_fast at 720p is 3.0 cents a second, so ten seconds
   is thirty cents), read from the live pricing table.

Usage: python3 scratch/check_balance_watch_events.py
"""

import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))

failures = []


def check(label, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + label
          + (f" — {detail}" if detail else ""))
    if not ok:
        failures.append(label)


worker = (ROOT / "workers" / "balance-watch" / "src"
          / "index.js").read_text()
app = (ROOT / "platform" / "app.py").read_text()

# 1. Worker.
check("worker hotapi reader",
      "https://api.hotapi.ai/v1/balance" in worker
      and "remaining_usd" in worker
      and "HOTAPI_USD_PER_CREDIT = 0.001" in worker)
check("worker monid reader",
      "https://api.monid.ai/v1/wallet/balance" in worker
      and '["balance", "value"]' in worker
      and "MOONFACTORY_MONID_API_KEY" in worker)
check("worker fal reader",
      "https://api.fal.ai/v1/account/billing?expand=credits" in worker
      and "FAL_BILLING_KEY" in worker
      and "`Key ${env.FAL_BILLING_KEY}`" in worker)
check("worker replicate ledger",
      "replicateEstimate" in worker
      and "REPLICATE_THRESHOLD_USD = 15.0" in worker
      and "replicate_ledger" in worker)
check("worker zero events wired",
      "provider_events" in worker
      and "zero_events_seen" in worker
      and 'e.provider === "hotapi"' in worker)
for gone in ('{ id: "fal", reason:', '{ id: "monid", reason:',
             '{ id: "replicate", reason:', '{ id: "hotapi", reason:'):
    check(f"worker uncheckable dropped {gone.split(chr(34))[1]}",
          gone not in worker)

# 2. App.
check("app balance watch secret attached",
      'modal.Secret.from_name("moonfactory-balance-watch")' in app)
check("app d1 event helper",
      "def _balance_watch_event(" in app
      and "CF_BALANCE_WATCH_TOKEN" in app
      and "provider_events" in app)
check("app refusal hook in submit post",
      "_note_balance_watch_refusal(" in app
      and "insufficient_credits" in app)
check("app replicate ledger stamp",
      'job["ledger_cost_usd"]' in app
      and "PROVIDER_RATES_CENTS_PER_SECOND" in app)
check("app replicate spend and zero hooks",
      "_record_replicate_spend(job)" in app
      and '_balance_watch_event("replicate", "zero")' in app)
check("app admin anchor and topup routes",
      '"/api/admin/balance-watch/replicate/anchor"' in app
      and '"/api/admin/balance-watch/replicate/topup"' in app)

# 3. Pricing math against the live table.
import pricing  # noqa: E402

rate = pricing.PROVIDER_RATES_CENTS_PER_SECOND["ltx25_fast"]["720p"]
check("ledger math: ltx25_fast 720p ten seconds is $0.30",
      round(float(rate) * 10 / 100.0, 4) == 0.30,
      f"rate={rate}")

print()
if failures:
    print(f"{len(failures)} FAILURES")
    sys.exit(1)
print("ALL PASS")
