"""Read-only owner-session probe of the full factory
connections board (2026-12-31): prints every platform's
status/connected/account view from GET /api/factory, to
settle whether TikTok is really connected for the owner.

MODAL SPEND: NONE AUTHORIZED. Reads only.

Usage:
  modal run scratch/board_probe_app.py
"""

import base64
import hashlib
import hmac
import json
import os
import time

import modal

app = modal.App("moonfactory-board-probe")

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
    views = {}
    for name, view in sorted(conns.items()):
        if isinstance(view, dict):
            views[name] = {k: view.get(k) for k in
                           ("status", "connected", "account",
                            "label", "configured")}
        else:
            views[name] = view
    out["connections"] = views
    return out


@app.local_entrypoint()
def main():
    print(json.dumps(probe.remote(), indent=2))
