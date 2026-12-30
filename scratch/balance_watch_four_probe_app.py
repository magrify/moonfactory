"""Balance-watch four-provider probe (2026-12-30): live
read-only checks for the HotAPI, Monid, fal and Replicate
balance routes the extension build wires. Keys never leave
the function; only HTTP statuses and parsed balance figures
come back. No generation, no top-up, no paid call.

MODAL SPEND: NONE AUTHORIZED.

Usage:
  modal run scratch/balance_watch_four_probe_app.py
"""

import os

import modal

app = modal.App("moonfactory-balance-watch-four-probe")
image = modal.Image.debian_slim(python_version="3.12").pip_install("requests")

CF_ACCOUNT_KNOWN = "aff44214f8aed10a50ec3d37dd56265a"
D1_DB = "abb5249c-c344-49f8-a0da-f2bca945d30b"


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

    # HotAPI documented balance read.
    code, body = get("https://api.hotapi.ai/v1/balance",
                     {"Authorization": f"Bearer {os.environ['HOTAPI_API_KEY']}"})
    out["hotapi"] = {"status": code, "body": body}

    # Monid wallet balance with the Moonfactory key.
    code, body = get("https://api.monid.ai/v1/wallet/balance",
                     {"Authorization": f"Bearer {os.environ['MOONFACTORY_MONID_API_KEY']}"})
    out["monid"] = {"status": code, "body": body}

    # fal billing with the inference key (403 expected: the
    # key carries no billing:usage:read permission).
    code, body = get("https://api.fal.ai/v1/account/billing?expand=credits",
                     {"Authorization": f"Key {os.environ['FAL_KEY']}"})
    out["fal_inference_key"] = {"status": code,
                                "body": str(body)[:300]}

    # Replicate account + any billing surface.
    rt = {"Authorization": f"Bearer {os.environ['REPLICATE_API_TOKEN']}"}
    code, body = get("https://api.replicate.com/v1/account", rt)
    out["replicate_account"] = {
        "status": code,
        "fields": sorted(body.keys()) if isinstance(body, dict) else body,
    }
    code, body = get("https://api.replicate.com/v1/billing", rt)
    out["replicate_billing_path"] = {"status": code,
                                      "body": str(body)[:200]}

    # The store's Cloudflare account id should be the Magrify
    # account the watch Worker lives in (boolean only).
    out["cf_account_matches"] = (
        os.environ.get("CLOUDFLARE_ACCOUNT_ID") == CF_ACCOUNT_KNOWN)

    # The store's Cloudflare token should be able to read the
    # watch D1 database metadata (scope check, read only).
    code, body = get(
        f"https://api.cloudflare.com/client/v4/accounts/"
        f"{os.environ.get('CLOUDFLARE_ACCOUNT_ID')}/d1/database/{D1_DB}",
        {"Authorization": f"Bearer {os.environ['CLOUDFLARE_API_TOKEN']}"})
    out["cf_token_d1_read"] = {"status": code,
                               "success": (body or {}).get("success")}

    return out


@app.local_entrypoint()
def main():
    import json

    print(json.dumps(probe.remote(), indent=2))
