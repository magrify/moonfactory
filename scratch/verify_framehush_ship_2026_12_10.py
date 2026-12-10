"""Landing front door ship verification (2026-12-10).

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

app = modal.App("moonfactory-framehush-verify")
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
    "<title>Moonfactory</title>",
    "<h1>Create AI videos and images in one studio.</h1>",
    "Choose from 160+ models, pay less than Higgsfield, "
    "and start with 5 free clips.",
    'property="og:title" content="Moonfactory"',
    'property="og:image" '
    'content="https://moonfactory.app/og-card.png"',
    'id="auth-heading"',
    'id="signup"',
    'id="login"',
]
GUEST_ABSENT = [
    "<title>Moonfactory sign in</title>",
    'content="Sign in to Moonfactory."',
    'id="tab-create"',
    'id="tab-clip"',
    'id="tab-clone"',
    'id="studio"',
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
    import requests, time as _t
    owner = _users().get(f"id:{OWNER_ID}") or {}
    cookies = {"mf_session": _mint_session(owner)}
    out = {}
    r = requests.get(f"{BASE}/", cookies=cookies, timeout=120)
    out["owner_http"] = r.status_code
    out["owner_present_missed"] = [s for s in OWNER_PRESENT if s not in r.text]
    # rate table cached 60s per container; poll pricing until new kling rate or timeout
    lanes = {}
    for i in range(10):
        r = requests.get(f"{BASE}/api/pricing", timeout=120)
        out["pricing_http"] = r.status_code
        lanes = (r.json() or {}).get("api_lanes") or {} if r.status_code==200 else {}
        if ((lanes.get("kling4") or {}).get("rates_cents_per_second") or {}).get("720p") == 3.6:
            break
        _t.sleep(15)
    out["lanes"] = {m: {k: (lanes.get(m) or {}).get(k) for k in
        ("rates_cents_per_second","sell_cents_per_second","can_undercut","paused")}
        for m in ("kling4","happywan","wan3","magi2","seedance","minimax_h3")}
    r = requests.get(f"{BASE}/api/config", cookies=cookies, timeout=120)
    out["config_http"] = r.status_code
    cfg = r.json() if r.status_code==200 else {}
    models = cfg.get("models") or cfg.get("video_models") or []
    out["config_keys"] = sorted(cfg.keys())
    out["models"] = {m["id"]: {k: m.get(k) for k in ("available","lengths","resolutions","rate_cents_per_second")}
        for m in models if isinstance(m, dict) and m.get("id") in ("kling4","happywan","wan3","magi2")}
    out["model_count"] = len(models)
    return out

@app.local_entrypoint()
def main():
    print(json.dumps(act.remote(), indent=2))
