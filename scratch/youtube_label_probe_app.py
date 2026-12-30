"""Live probe for the 'connectedUp' label report
(2026-12-30): read-only owner-session read of the live
youtube connection view, to see exactly what account
label the deployed app serves. Forges the owner's
session with the platform's SESSION_SECRET (the secret
never leaves the Modal function, same pattern as the
earlier factory wave probes).

MODAL SPEND: NONE AUTHORIZED. Reads only.

Usage:
  modal run scratch/youtube_label_probe_app.py
"""

import base64
import hashlib
import hmac
import json
import os
import time

import modal

app = modal.App("moonfactory-youtube-label-probe")

image = modal.Image.debian_slim(
    python_version="3.12").pip_install("requests")

users = modal.Dict.from_name("moonfactory-users",
                             create_if_missing=True)

BASE = "https://moonfactory.app"
OWNER_EMAIL = "support@magrify.com"


def make_session(user_id: str, secret: str,
                 epoch: str = "") -> str:
    payload = {"uid": user_id,
               "exp": int(time.time()) + 7 * 24 * 3600,
               "ep": epoch}
    raw = json.dumps(payload, separators=(",", ":")).encode()
    body = base64.urlsafe_b64encode(raw).decode().rstrip("=")
    sig = hmac.new(secret.encode(), body.encode(),
                   hashlib.sha256)
    return f"{body}.{sig.hexdigest()}"


@app.function(image=image, secrets=[
        modal.Secret.from_name("moonfactory-secrets")])
def probe() -> dict:
    import requests

    out = {}
    owner = users.get(f"email:{OWNER_EMAIL}")
    assert owner, "owner record missing"
    sess = requests.Session()
    sess.cookies.set("mf_session", make_session(
        owner["id"], os.environ["SESSION_SECRET"],
        owner.get("session_epoch", "")))
    state = sess.get(f"{BASE}/api/factory", timeout=30)
    out["api_factory_owner_status"] = state.status_code
    body = state.json() if state.status_code == 200 else {}
    conns = body.get("connections") or {}
    out["youtube_view"] = conns.get("youtube")
    out["all_views"] = {
        k: {"status": (v or {}).get("status"),
            "account": (v or {}).get("account")}
        for k, v in conns.items()}
    return out


@app.local_entrypoint()
def main():
    print(json.dumps(probe.remote(), indent=2))
