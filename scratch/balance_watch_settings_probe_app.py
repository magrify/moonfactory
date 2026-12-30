"""Balance-watch settings probe (2026-12-30): reads the
Worker's binding names and types and its cron schedules
through the Cloudflare API from inside this function,
where the scoped balance-watch token lives. Secret values
are never exposed by the settings endpoint and none are
returned here. Read only.

MODAL SPEND: NONE AUTHORIZED.

Usage:
  modal run scratch/balance_watch_settings_probe_app.py
"""

import os

import modal

app = modal.App("moonfactory-balance-watch-settings-probe")
image = modal.Image.debian_slim(python_version="3.12").pip_install("requests")

ACCT = "aff44214f8aed10a50ec3d37dd56265a"
WORKER = "moonfactory-balance-watch"
BASE = f"https://api.cloudflare.com/client/v4/accounts/{ACCT}"


@app.function(
    image=image,
    secrets=[modal.Secret.from_name("moonfactory-balance-watch")],
    timeout=180,
)
def probe() -> dict:
    import requests

    headers = {"Authorization":
               f"Bearer {os.environ['CF_BALANCE_WATCH_TOKEN']}"}
    out = {}
    resp = requests.get(
        f"{BASE}/workers/scripts/{WORKER}/settings",
        headers=headers, timeout=30)
    body = resp.json() if resp.status_code == 200 else {}
    out["bindings"] = [
        {"name": b.get("name"), "type": b.get("type")}
        for b in (body.get("result") or {}).get("bindings") or []]
    resp = requests.get(
        f"{BASE}/workers/scripts/{WORKER}/schedules",
        headers=headers, timeout=30)
    body = resp.json() if resp.status_code == 200 else {}
    out["schedules"] = (body.get("result") or {}).get("schedules")
    return out


@app.local_entrypoint()
def main():
    import json

    print(json.dumps(probe.remote(), indent=2))
