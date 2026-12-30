"""Balance-watch secret setter (2026-12-30): copies the
HotAPI and Monid key values from moonfactory-providers into
the balance watch Worker as Worker secrets, using the
watch's own scoped Cloudflare token (Workers Editor + D1
Write, in the moonfactory-balance-watch secret bundle).
Values never leave the function; only HTTP statuses come
back. No generation, no spend.

MODAL SPEND: NONE AUTHORIZED.

Usage:
  modal run scratch/balance_watch_set_secrets_app.py
"""

import os

import modal

app = modal.App("moonfactory-balance-watch-set-secrets")
image = modal.Image.debian_slim(python_version="3.12").pip_install("requests")

ACCT = "aff44214f8aed10a50ec3d37dd56265a"
WORKER = "moonfactory-balance-watch"
COPY = ("HOTAPI_API_KEY", "MOONFACTORY_MONID_API_KEY")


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
    out = {}
    for name in COPY:
        value = os.environ.get(name) or ""
        if not value:
            out[name] = "missing in store"
            continue
        resp = requests.put(
            f"https://api.cloudflare.com/client/v4/accounts/{ACCT}"
            f"/workers/scripts/{WORKER}/secrets",
            headers=headers,
            json={"name": name, "text": value, "type": "secret_text"},
            timeout=30)
        try:
            ok = bool(resp.json().get("success"))
        except Exception:
            ok = False
        out[name] = {"status": resp.status_code, "success": ok}
    return out


@app.local_entrypoint()
def main():
    import json

    print(json.dumps(run.remote(), indent=2))
