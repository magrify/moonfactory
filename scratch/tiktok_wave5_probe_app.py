"""Live probe for Wave 5 (TikTok direct posting,
2026-12-30): read-only owner-session checks against the
deployed app. Forges the owner's session with the
platform's SESSION_SECRET (the secret never leaves the
Modal function, the same pattern as the earlier factory
wave probes), then reads:

- GET /factory (public): 200 and the connections list
  carries tiktok.
- GET /api/factory unauthenticated: 401.
- GET /api/factory as the owner: connections.tiktok
  reads not_configured (no TIKTOK_CLIENT_KEY /
  TIKTOK_CLIENT_SECRET in the platform secret yet).
- GET /api/factory/connect/tiktok/start as the owner:
  the honest 404 while unconfigured.

MODAL SPEND: NONE AUTHORIZED. Reads only; no post, no
connect, no generation.

Usage:
  modal run scratch/tiktok_wave5_probe_app.py
"""

import base64
import hashlib
import hmac
import json
import os
import time

import modal

app = modal.App("moonfactory-tiktok-wave5-probe")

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
    page = requests.get(f"{BASE}/factory", timeout=30)
    out["factory_status"] = page.status_code
    out["factory_page_has_tiktok_row"] = (
        "'pinterest', 'tiktok'" in page.text)
    out["factory_page_has_connect_list"] = (
        "renderConnections" in page.text)

    anon = requests.get(f"{BASE}/api/factory", timeout=30)
    out["api_factory_anon_status"] = anon.status_code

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
    out["tiktok_view"] = conns.get("tiktok")
    out["connection_statuses"] = {
        k: (v or {}).get("status") for k, v in conns.items()}
    routes = body.get("routes") or {}
    out["routes"] = {"hosting": routes.get("hosting"),
                     "direct": routes.get("direct")}

    start = sess.get(
        f"{BASE}/api/factory/connect/tiktok/start",
        timeout=30, allow_redirects=False)
    out["tiktok_connect_start_status"] = start.status_code
    return out


@app.local_entrypoint()
def main():
    print(json.dumps(probe.remote(), indent=2))
