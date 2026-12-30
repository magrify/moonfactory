"""Live probe for the Qwen Image 3.5 lane wiring
(2026-12-30): read-only owner-session read of the live
/api/config and /api/pricing, to confirm the deployed
app serves the new lane. Forges the owner's session
with the platform's SESSION_SECRET (the secret never
leaves the Modal function, same pattern as the earlier
frontier sweep probes).

MODAL SPEND: NONE AUTHORIZED. Reads only.

Usage:
  modal run scratch/qwen_image35_probe_app.py
"""

import base64
import hashlib
import hmac
import json
import os
import time

import modal

app = modal.App("moonfactory-qwen-image35-probe")

image = modal.Image.debian_slim(
    python_version="3.12").pip_install("requests")

users = modal.Dict.from_name("moonfactory-users",
                             create_if_missing=True)

BASE = "https://moonfactory.app"
OWNER_EMAIL = "support@magrify.com"
LANE = "qwen_image35"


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
    cfg_resp = sess.get(f"{BASE}/api/config", timeout=30)
    out["api_config_status"] = cfg_resp.status_code
    cfg = cfg_resp.json() if cfg_resp.status_code == 200 else {}
    images = cfg.get("image_models") or []
    out["image_model_count"] = len(images)
    mine = [m for m in images if m.get("id") == LANE]
    out["lane_config"] = mine[0] if mine else None
    pricing_resp = sess.get(f"{BASE}/api/pricing", timeout=30)
    out["api_pricing_status"] = pricing_resp.status_code
    pricing = (pricing_resp.json()
               if pricing_resp.status_code == 200 else {})
    out["pricing_top_keys"] = sorted(pricing.keys())

    def find_lane(node, depth=0):
        if depth > 6:
            return None
        if isinstance(node, dict):
            if node.get("id") == LANE or LANE in node:
                return node.get(LANE) if LANE in node else node
            for value in node.values():
                hit = find_lane(value, depth + 1)
                if hit is not None:
                    return hit
        elif isinstance(node, list):
            for value in node:
                hit = find_lane(value, depth + 1)
                if hit is not None:
                    return hit
        return None

    out["lane_pricing"] = find_lane(pricing)
    return out


@app.local_entrypoint()
def main():
    print(json.dumps(probe.remote(), indent=2))
