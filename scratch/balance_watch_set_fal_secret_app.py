"""Balance-watch fal secret setter (2026-12-30): copies
FAL_BILLING_KEY from moonfactory-providers into the balance
watch Worker as a Worker secret, using the watch's own
scoped Cloudflare token (Workers Editor + D1 Write, in the
moonfactory-balance-watch secret bundle). The value never
leaves the function; only the HTTP status and a names-only
list of the Worker's secrets come back. No generation, no
spend.

MODAL SPEND: NONE AUTHORIZED.

Usage:
  modal run scratch/balance_watch_set_fal_secret_app.py
"""

import os

import modal

app = modal.App("moonfactory-balance-watch-set-fal-secret")
image = modal.Image.debian_slim(python_version="3.12").pip_install("requests")

ACCT = "aff44214f8aed10a50ec3d37dd56265a"
WORKER = "moonfactory-balance-watch"
NAME = "FAL_BILLING_KEY"


@app.function(
    image=image,
    secrets=[modal.Secret.from_name("moonfactory-providers"),
             modal.Secret.from_name("moonfactory-balance-watch")],
    timeout=180,
)
def run() -> dict:
    import requests

    token = os.environ["CF_BALANCE_WATCH_TOKEN"]
    headers = {"Authorization": f"Bearer {token}",
               "Content-Type": "application/json"}
    base = (f"https://api.cloudflare.com/client/v4/accounts/{ACCT}"
            f"/workers/scripts/{WORKER}/secrets")
    value = os.environ.get(NAME) or ""
    if not value:
        return {NAME: "missing in store"}
    resp = requests.put(base, headers=headers,
                        json={"name": NAME, "text": value,
                              "type": "secret_text"},
                        timeout=30)
    try:
        ok = bool(resp.json().get("success"))
    except Exception:
        ok = False
    out = {NAME: {"status": resp.status_code, "success": ok}}
    # Names-only confirmation of what the Worker now holds.
    listing = requests.get(base, headers=headers, timeout=30)
    try:
        names = sorted(r.get("name") for r in
                       listing.json().get("result") or [])
    except Exception:
        names = []
    out["worker_secret_names"] = names
    out["fal_present"] = NAME in names
    return out


@app.local_entrypoint()
def main():
    import json

    print(json.dumps(run.remote(), indent=2))
