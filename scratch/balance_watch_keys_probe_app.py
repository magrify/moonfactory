"""Balance-watch extension probe (2026-12-30): which key NAMES
relevant to the four-provider balance watch extension are
present in the moonfactory-providers secret. Names and
presence booleans only; values are never read out. No
generation, no external calls.

MODAL SPEND: NONE AUTHORIZED.

Usage:
  modal run scratch/balance_watch_keys_probe_app.py
"""

import os

import modal

app = modal.App("moonfactory-balance-watch-keys-probe")
image = modal.Image.debian_slim(python_version="3.12")

WANTED = (
    "HOTAPI_API_KEY",
    "MOONFACTORY_MONID_API_KEY",
    "MONID_API_KEY",
    "FAL_API_KEY",
    "FAL_KEY",
    "REPLICATE_API_TOKEN",
    "CLOUDFLARE_API_TOKEN",
    "CLOUDFLARE_ACCOUNT_ID",
    "CF_API_TOKEN",
    "CF_ACCOUNT_ID",
    "CLOUDFLARE_API_KEY",
    "CLOUDFLARE_EMAIL",
)


@app.function(
    image=image,
    secrets=[modal.Secret.from_name("moonfactory-providers")],
    timeout=120,
)
def probe() -> dict:
    return {name: bool(os.environ.get(name)) for name in WANTED}


@app.local_entrypoint()
def main():
    import json

    print(json.dumps(probe.remote(), indent=2))
