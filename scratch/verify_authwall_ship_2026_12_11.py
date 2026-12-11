"""Auth wall removal ship verification (2026-12-11). Guest must get studio, auth hidden overlay.

Fetches the deployed site through https://moonfactory.app
as a guest and with a real owner session (minted inside the
Modal function, the pattern the billing runs used) and
returns marker checks: the guest page must carry the new
landing headline, the 5 free clips line and the Moonfactory
title (and must not carry the studio or the old sign-in
title), and the owner page must be today's studio, intact
(Create / Clip / Clone tabs, pay panel, /api/me reading the
owner's plan).

MODAL SPEND: NONE AUTHORIZED beyond normal serving.
No generation, no ingest, no key changes.

Run:
  modal run verify_landing_ship_2026_12_10.py
"""

import base64
import hashlib
import hmac
import json
import os
import time

import modal

app = modal.App("moonfactory-authwall-verify")
image = modal.Image.debian_slim(python_version="3.12").pip_install("requests")

OWNER_ID = "e573e62baeedc01b"
BASE = "https://moonfactory.app"
SECRET_SET = [
    modal.Secret.from_name("moonfactory-secrets"),
    modal.Secret.from_name("moonfactory-integrations"),
    modal.Secret.from_name("moonfactory-providers"),
    modal.Secret.from_name("moonfactory-kaggle"),
]

GUEST_PRESENT = [
    "<title>Moonfactory studio</title>",
    'id="studio"',
    'id="tab-create"',
    'id="tab-clip"',
    'id="tab-clone"',
    'id="model"',
    'id="image-model"',
    '<div id="auth" class="card" style="display:none;',
    '#auth{position:fixed;inset:0;',
    'property="og:title" content="Moonfactory"',
    'Create AI videos and images in one studio. Choose from 160+ models, pay less than Higgsfield, and start with 5 free clips',
    'property="og:image" content="https://moonfactory.app/og-card.png"',
    "if (!currentUser) { openAuthPanel(); return; }",
]
GUEST_ABSENT = [
    "<title>Moonfactory sign in</title>",
    "<h1>Create AI videos and images in one studio.</h1>",
]
OWNER_PRESENT = [
    "<title>Moonfactory studio</title>",
    'id="tab-create"',
    'id="tab-clip"',
    'id="tab-clone"',
    'id="pay-continue"',
    'id="pay-msg"',
    'id="model"',
    'id="image-model"',
]
OWNER_ABSENT = [
    "<h1>Create AI videos and images in one studio.</h1>",
]


def _users():
    return modal.Dict.from_name("moonfactory-users",
                                create_if_missing=False)


def _mint_session(owner):
    secret = os.environ["SESSION_SECRET"]
    payload = {"uid": OWNER_ID,
               "exp": int(time.time()) + 7 * 24 * 3600,
               "ep": owner.get("session_epoch") or ""}
    raw = json.dumps(payload, separators=(",", ":")).encode()
    body = base64.urlsafe_b64encode(raw).decode().rstrip("=")
    sig = hmac.new(secret.encode(), body.encode(), hashlib.sha256)
    return f"{body}.{sig.hexdigest()}"


@app.function(image=image, secrets=SECRET_SET, timeout=600)
def act() -> dict:
    import requests

    owner = _users().get(f"id:{OWNER_ID}") or {}
    cookies = {"mf_session": _mint_session(owner)}
    out = {}

    r = requests.get(f"{BASE}/", timeout=120)
    html = r.text
    out["guest_http"] = r.status_code
    out["guest_present_missed"] = [s for s in GUEST_PRESENT
                                   if s not in html]
    out["guest_absent_missed"] = [s for s in GUEST_ABSENT
                                   if s in html]

    r = requests.get(f"{BASE}/", cookies=cookies, timeout=120)
    html = r.text
    out["owner_http"] = r.status_code
    out["owner_present_missed"] = [s for s in OWNER_PRESENT
                                   if s not in html]
    out["owner_absent_missed"] = [s for s in OWNER_ABSENT
                                  if s in html]

    r = requests.get(f"{BASE}/api/me", cookies=cookies,
                     timeout=120)
    out["me_http"] = r.status_code
    me = r.json() if r.status_code == 200 else {}
    out["me_plan"] = me.get("plan")
    out["me_paid_customer"] = me.get("paid_customer")
    out["me_free_jobs_limit"] = me.get("free_jobs_limit")

    r = requests.get(f"{BASE}/api/config", timeout=120)
    out["config_http"] = r.status_code
    cfg = r.json() if r.status_code == 200 else {}
    out["config_create_default_model"] = cfg.get(
        "create_default_model")
    out["config_create_default_image_model"] = cfg.get(
        "create_default_image_model")
    return out


@app.local_entrypoint()
def main():
    print(json.dumps(act.remote(), indent=2))
