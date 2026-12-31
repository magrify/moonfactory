"""Live probe for the Facebook Login for Business
config id wiring (2026-12-30): owner-session read of the
live factory board for facebook, instagram, and threads
(expect configured / not_connected), plus a no-follow
read of each connect/start route. For facebook the
redirect must name the Pages app id AND carry
config_id 2424570041649217 with
override_default_response_type=true and NO scope
parameter (Meta's rule: config_id replaces scope). App
and configuration ids are public identifiers (they
appear in the OAuth URLs themselves); no secret value
is read or printed. The owner session is forged with
the platform's SESSION_SECRET inside the Modal function
only, the same pattern as the earlier factory wave
probes.

MODAL SPEND: NONE AUTHORIZED. Reads only; no connect is
completed and no post is attempted.

Usage:
  modal run scratch/facebook_config_id_live_probe_app.py
"""

import base64
import hashlib
import hmac
import json
import os
import time
import urllib.parse

import modal

app = modal.App("moonfactory-facebook-config-id-live-probe")

image = modal.Image.debian_slim(
    python_version="3.12").pip_install("requests")

users = modal.Dict.from_name("moonfactory-users",
                             create_if_missing=True)

BASE = "https://moonfactory.app"
OWNER_EMAIL = "support@magrify.com"

# The app ids the console issued (public identifiers).
EXPECT = {
    "facebook": ("www.facebook.com", "3922698874572581"),
    "instagram": ("www.facebook.com", "1176155808525258"),
    "threads": ("www.threads.net", "4544376455828262"),
}
FB_CONFIG_ID = "2424570041649217"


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
    for plat in EXPECT:
        view = conns.get(plat) or {}
        out[f"{plat}_view"] = {
            k: view.get(k) for k in
            ("status", "configured", "connected", "label")}
    for plat, (host, app_id) in EXPECT.items():
        resp = sess.get(
            f"{BASE}/api/factory/connect/{plat}/start",
            allow_redirects=False, timeout=30)
        loc = resp.headers.get("Location") or ""
        parsed = urllib.parse.urlparse(loc)
        params = urllib.parse.parse_qs(parsed.query)
        entry = {
            "status": resp.status_code,
            "host_ok": parsed.netloc == host,
            "client_id_ok":
                (params.get("client_id") or [""])[0] == app_id,
            "scope": (params.get("scope") or [""])[0],
        }
        if plat == "facebook":
            entry["config_id_ok"] = (
                (params.get("config_id") or [""])[0]
                == FB_CONFIG_ID)
            entry["override_ok"] = (
                (params.get(
                    "override_default_response_type")
                 or [""])[0] == "true")
            entry["scope_absent"] = "scope" not in params
        out[f"{plat}_start"] = entry
    return out


@app.local_entrypoint()
def main():
    print(json.dumps(probe.remote(), indent=2))
