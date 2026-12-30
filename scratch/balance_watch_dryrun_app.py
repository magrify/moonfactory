"""Balance-watch dry run driver (2026-12-30): rotates the
Worker's RUN_KEY in secret (the value never leaves this
function; it exists only as a Worker secret afterwards),
then calls the Worker's on-demand run route in dry run
mode and returns the summary. Dry run sends nothing and
writes nothing; it only reads the live balances.

MODAL SPEND: NONE AUTHORIZED.

Usage:
  modal run scratch/balance_watch_dryrun_app.py
"""

import os

import modal

app = modal.App("moonfactory-balance-watch-dryrun")
image = modal.Image.debian_slim(python_version="3.12").pip_install("requests")

ACCT = "aff44214f8aed10a50ec3d37dd56265a"
WORKER = "moonfactory-balance-watch"
WORKER_URL = "https://moonfactory-balance-watch.mute-sky-66a2.workers.dev"


@app.function(
    image=image,
    secrets=[modal.Secret.from_name("moonfactory-balance-watch")],
    timeout=300,
)
def run() -> dict:
    import requests
    import secrets as pysecrets

    token = os.environ["CF_BALANCE_WATCH_TOKEN"]
    run_key = pysecrets.token_urlsafe(32)
    resp = requests.put(
        f"https://api.cloudflare.com/client/v4/accounts/{ACCT}"
        f"/workers/scripts/{WORKER}/secrets",
        headers={"Authorization": f"Bearer {token}",
                 "Content-Type": "application/json"},
        json={"name": "RUN_KEY", "text": run_key,
              "type": "secret_text"},
        timeout=30)
    if resp.status_code not in (200, 201):
        return {"run_key_set": resp.status_code}
    # A fresh secret can take a few seconds to reach the
    # edge; retry the run call while it settles.
    import time

    resp = None
    for attempt in range(5):
        resp = requests.post(
            f"{WORKER_URL}/run?dry_run=1",
            headers={"Authorization": f"Bearer {run_key}"},
            timeout=240)
        if resp.status_code != 401:
            break
        time.sleep(15)
    try:
        summary = resp.json()
    except Exception:
        summary = {"_text": resp.text[:500]}
    return {"run_key_set": resp.status_code and 201,
            "run_status": resp.status_code, "summary": summary}


@app.local_entrypoint()
def main():
    import json

    print(json.dumps(run.remote(), indent=2))
