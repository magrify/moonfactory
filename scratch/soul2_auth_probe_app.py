"""Soul 2.0 custom-references auth probe (2026-12-22).

Read-only: GET /v1/custom-references/list under three header
shapes to settle which auth the endpoint accepts. Runs inside
Modal because HIGGSFIELD_API_KEY lives in the
moonfactory-providers secret; the key value is never printed,
only status codes and response shapes.
"""

import os

import modal

app = modal.App("moonfactory-soul2-auth-probe")

image = modal.Image.debian_slim(python_version="3.12").pip_install("requests")

BASE = "https://api.higgsfield.ai"


@app.function(image=image,
              secrets=[modal.Secret.from_name("moonfactory-providers")],
              timeout=120)
def probe():
    import requests

    key = os.environ.get("HIGGSFIELD_API_KEY", "")
    print("key present:", bool(key), "has colon:", ":" in key)
    if not key:
        return
    key_id, _, secret = key.partition(":")
    shapes = {
        "A_authorization_key": {
            "Authorization": f"Key {key}",
            "Content-Type": "application/json"},
        "B_hf_headers": {
            "hf-api-key": key_id, "hf-secret": secret,
            "Content-Type": "application/json"},
        "C_both": {
            "Authorization": f"Key {key}",
            "hf-api-key": key_id, "hf-secret": secret,
            "Content-Type": "application/json"},
    }
    for name, headers in shapes.items():
        try:
            resp = requests.get(
                f"{BASE}/v1/custom-references/list",
                params={"page": 1, "page_size": 5},
                headers=headers, timeout=30)
            body = None
            try:
                body = resp.json()
            except Exception:
                body = None
            shape = None
            count = None
            if isinstance(body, dict):
                shape = sorted(body.keys())
                for field in ("items", "data", "custom_references",
                              "results", "references"):
                    if isinstance(body.get(field), list):
                        count = len(body[field])
                        break
                if count is None and isinstance(body.get("total"), int):
                    count = body["total"]
            elif isinstance(body, list):
                shape = "top-level list"
                count = len(body)
            print(f"{name}: HTTP {resp.status_code} keys={shape} "
                  f"count={count}")
            if resp.status_code != 200 and body is not None:
                text = str(body)[:200]
                # Never echo anything credential-shaped.
                print(f"{name}: body[:200]={text!r}")
        except Exception as exc:
            print(f"{name}: ERROR {type(exc).__name__}: {exc}")


@app.local_entrypoint()
def main():
    probe.remote()
