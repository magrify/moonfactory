"""Trim + flagship defaults + pay panel ship verification
(2026-12-04).

Fetches the deployed studio through https://moonfactory.app
as a guest and with a real owner session (minted inside the
Modal function, the pattern the billing runs used) and
returns marker checks: the trimmed paragraphs must be
absent, the Create defaults must read as the chosen flagship
ids, the pay panel must be served, and /api/me must read
plan creator.

MODAL SPEND: NONE AUTHORIZED beyond normal serving.
No generation, no ingest, no key changes.

Run:
  modal run verify_trim_ship_2026_12_04.py
"""

import base64
import hashlib
import hmac
import json
import os
import time

import modal

app = modal.App("moonfactory-trim-verify")
image = modal.Image.debian_slim(python_version="3.12").pip_install("requests")

OWNER_ID = "e573e62baeedc01b"
BASE = "https://moonfactory.app"
SECRET_SET = [
    modal.Secret.from_name("moonfactory-secrets"),
    modal.Secret.from_name("moonfactory-integrations"),
    modal.Secret.from_name("moonfactory-providers"),
    modal.Secret.from_name("moonfactory-kaggle"),
]

ABSENT = [
    "The full studio. Every model, custom sound, longer clips.",
    "Five free clips to start",
    "Faceless shorts are free. They count toward",
    "Make a short with a voice telling the story",
    'id="composer-note"',
    'id="model-note"',
    'id="effect-note"',
    'id="short-style-note"',
    "Effects unlock with any payment",
    "One picture is made for each line",
    "picked from the stock library",
    "stays free to try",
    ">Improve my prompt<",
    ">Improve my script<",
]
PRESENT = [
    'id="pay"',
    'id="pay-billing"',
    'id="pay-free"',
    'id="pay-back"',
    '<option value="veo3">Veo 3.1</option>',
    "Improve my prompt (Optional)",
    "Improve my script (Optional)",
    "catalogCfg.create_default_model",
    "function openPayPanel(",
    "function isPayWallError(",
    'id="tab-create"',
    'id="tab-clip"',
    'id="tab-clone"',
    'id="model"',
    'id="image-model"',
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

    for label, ck in (("guest", None), ("owner", cookies)):
        r = requests.get(f"{BASE}/", cookies=ck, timeout=120)
        html = r.text
        out[f"{label}_http"] = r.status_code
        out[f"{label}_absent_ok"] = all(s not in html for s in ABSENT)
        out[f"{label}_absent_missed"] = [s for s in ABSENT if s in html]
        out[f"{label}_present_ok"] = all(s in html for s in PRESENT)
        out[f"{label}_present_missed"] = [s for s in PRESENT if s not in html]

    r = requests.get(f"{BASE}/api/config", timeout=120)
    out["config_http"] = r.status_code
    cfg = r.json() if r.status_code == 200 else {}
    out["config_create_default_model"] = cfg.get("create_default_model")
    out["config_create_default_image_model"] = cfg.get(
        "create_default_image_model")
    out["config_default_model"] = cfg.get("default_model")
    out["config_clone_default_model"] = cfg.get("clone_default_model")

    r = requests.get(f"{BASE}/api/me", cookies=cookies, timeout=120)
    out["me_http"] = r.status_code
    me = r.json() if r.status_code == 200 else {}
    out["me_plan"] = me.get("plan")
    out["me_paid_customer"] = me.get("paid_customer")
    return out


@app.local_entrypoint()
def main():
    print(json.dumps(act.remote(), indent=2))
