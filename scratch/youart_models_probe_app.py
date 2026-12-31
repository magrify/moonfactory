"""YouArt models/pricing probe (2026-12-30): read-only check
of whether the stored YOUART_API_KEY works against the
platform API's GET /v1/models (models:read) and what USD
prices it lists, Seedance first. The key value never leaves
the function; only HTTP status and price data come back.
No generation, no spend.

MODAL SPEND: NONE AUTHORIZED.

Usage:
  modal run scratch/youart_models_probe_app.py
"""

import os

import modal

app = modal.App("moonfactory-youart-models-probe")
image = modal.Image.debian_slim(python_version="3.12").pip_install("requests")


@app.function(
    image=image,
    secrets=[modal.Secret.from_name("moonfactory-providers")],
    timeout=180,
)
def run() -> dict:
    import requests

    key = os.environ.get("YOUART_API_KEY") or ""
    if not key:
        return {"YOUART_API_KEY": "missing in store"}
    resp = requests.get(
        "https://platform.youart.ai/v1/models",
        headers={"Authorization": f"Bearer {key}"},
        timeout=30,
    )
    out = {"status": resp.status_code}
    if resp.status_code != 200:
        try:
            out["error"] = resp.json()
        except Exception:
            out["error"] = resp.text[:300]
        return out
    data = resp.json()
    models = data if isinstance(data, list) else (
        data.get("models") or data.get("data") or [])
    out["count"] = len(models)
    seedance = []
    others = []
    for m in models:
        mid = str(m.get("id") or m.get("model_id") or
                  m.get("name") or "")
        if "seedance" in mid.lower():
            seedance.append(m)
        else:
            others.append({
                "id": mid,
                "slug": m.get("slug"),
                "pricing": m.get("public_usd_pricing"),
            })
    out["seedance_full"] = seedance
    out["others_id_pricing"] = others
    return out


@app.local_entrypoint()
def main():
    import json

    result = run.remote()
    print(json.dumps(result, indent=1)[:60000])
