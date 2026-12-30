"""Trimmed follow-up probe (2026-12-30): HotAPI and Monid
balance response shapes only, plus a Workers-scope check
for the store's Cloudflare token. Keys never leave the
function; only statuses, field names and balance figures
come back. Read only.

MODAL SPEND: NONE AUTHORIZED.

Usage:
  modal run scratch/balance_watch_two_probe_app.py
"""

import os

import modal

app = modal.App("moonfactory-balance-watch-two-probe")
image = modal.Image.debian_slim(python_version="3.12").pip_install("requests")

ACCT = "aff44214f8aed10a50ec3d37dd56265a"
WORKER = "moonfactory-balance-watch"


@app.function(
    image=image,
    secrets=[modal.Secret.from_name("moonfactory-providers")],
    timeout=180,
)
def probe() -> dict:
    import requests

    out = {}

    def get(url, headers=None):
        try:
            r = requests.get(url, headers=headers or {}, timeout=30)
            try:
                body = r.json()
            except Exception:
                body = {"_text": r.text[:200]}
            return r.status_code, body
        except Exception as exc:
            return None, {"_error": str(exc)[:200]}

    code, body = get("https://api.hotapi.ai/v1/balance",
                     {"Authorization": f"Bearer {os.environ['HOTAPI_API_KEY']}"})
    out["hotapi"] = {"status": code, "body": body}

    code, body = get("https://api.monid.ai/v1/wallet/balance",
                     {"Authorization": f"Bearer {os.environ['MOONFACTORY_MONID_API_KEY']}"})
    out["monid"] = {"status": code, "body": body}

    # Can the store's Cloudflare token read Worker settings?
    # (Scope check for setting Worker secrets from inside a
    # probe, the pattern the first ten secrets used.)
    code, body = get(
        f"https://api.cloudflare.com/client/v4/accounts/{ACCT}"
        f"/workers/scripts/{WORKER}/settings",
        {"Authorization": f"Bearer {os.environ['CLOUDFLARE_API_TOKEN']}"})
    out["cf_store_token_worker_settings"] = {
        "status": code, "success": (body or {}).get("success")}

    return out


@app.local_entrypoint()
def main():
    import json

    print(json.dumps(probe.remote(), indent=2))
