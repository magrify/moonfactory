"""Balance-watch D1 state probe (2026-12-30): reads the
provider_state schema and rows through the D1 API from
inside this function, where the scoped balance-watch
token lives. Read only. No secret values exist in D1 and
none are returned.

MODAL SPEND: NONE AUTHORIZED.

Usage:
  modal run scratch/balance_watch_state_probe_app.py
"""

import os

import modal

app = modal.App("moonfactory-balance-watch-state-probe")
image = modal.Image.debian_slim(python_version="3.12").pip_install("requests")

ACCT = "aff44214f8aed10a50ec3d37dd56265a"
DBID = "abb5249c-c344-49f8-a0da-f2bca945d30b"


@app.function(
    image=image,
    secrets=[modal.Secret.from_name("moonfactory-balance-watch")],
    timeout=180,
)
def probe() -> dict:
    import requests

    token = os.environ["CF_BALANCE_WATCH_TOKEN"]
    url = (f"https://api.cloudflare.com/client/v4/accounts/{ACCT}"
           f"/d1/database/{DBID}/query")
    headers = {"Authorization": f"Bearer {token}",
               "Content-Type": "application/json"}

    def q(sql):
        resp = requests.post(url, headers=headers,
                             json={"sql": sql}, timeout=30)
        body = resp.json()
        return {"status": resp.status_code,
                "success": body.get("success"),
                "results": (body.get("result") or [{}])[0].get("results")}

    return {
        "schema": q("PRAGMA table_info(provider_state)"),
        "rows": q("SELECT provider, alerted, alerted5, alerted3, "
                  "last_balance_usd FROM provider_state "
                  "ORDER BY provider"),
    }


@app.local_entrypoint()
def main():
    import json

    print(json.dumps(probe.remote(), indent=2))
