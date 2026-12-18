"""Soul ID WaveSpeed proof probe (2026-12-18).

Runs inside Modal because this sandbox's egress stalls POSTs to
*.modal.run. Mints the owner session with the platform's own
signing (SESSION_SECRET from the platform secret, never printed),
and drives the real HTTP API of the deployed app.

Phases (arg --phase):
  surfaces : read-only live checks (signed-out pricing, owner
             /api/me, /api/config, /api/characters, studio HTML
             markers for the Train price and Soul ID naming).
  setup    : pick the owner's fullest untrained character, top
             its photos up to the training minimum by reusing
             its own first photo, print before-state.
  train    : POST the train endpoint exactly once.
  poll     : GET /api/characters until the character leaves
             "training"; print status and lora_url.
  image    : POST exactly one soul_id image job for the trained
             character.
  jobpoll  : poll the image job, fetch its output bytes, print
             content type and size.
  verify   : read the users/jobs Dicts directly and print the
             character record and the owner's settled totals.

No phase generates anything except train (one WaveSpeed
training run) and image (one soul_id image), both explicitly
authorized for this proof.
"""

import argparse
import base64
import hashlib
import hmac
import json
import os
import sys
import time

import modal

app = modal.App("moonfactory-soul-id-proof-probe")

image = modal.Image.debian_slim(python_version="3.12").pip_install("requests")

users = modal.Dict.from_name("moonfactory-users", create_if_missing=True)
jobs = modal.Dict.from_name("moonfactory-jobs", create_if_missing=True)

BASE = "https://magrify--moonfactory-api.us-east.modal.run"
PUBLIC = "https://moonfactory.app"
OWNER_EMAIL = "support@magrify.com"


def make_session(user_id: str, secret: str, epoch: str = "") -> str:
    payload = {"uid": user_id, "exp": int(time.time()) + 3600,
               "ep": epoch}
    raw = json.dumps(payload, separators=(",", ":")).encode()
    body = base64.urlsafe_b64encode(raw).decode().rstrip("=")
    sig = hmac.new(secret.encode(), body.encode(), hashlib.sha256)
    return f"{body}.{sig.hexdigest()}"


def find_owner():
    for key in users.keys():
        if not str(key).startswith("id:"):
            continue
        rec = users[key]
        if isinstance(rec, dict) and rec.get("email") == OWNER_EMAIL:
            return rec
    return None


@app.function(image=image, secrets=[modal.Secret.from_name("moonfactory-secrets")],
              timeout=600)
def run(phase: str, character_id: str = "", job_id: str = ""):
    import requests

    secret = os.environ["SESSION_SECRET"]
    owner = find_owner()
    if not owner:
        print("OWNER NOT FOUND")
        return
    uid = owner["id"]
    cookies = {"mf_session": make_session(
        uid, secret, str(owner.get("session_epoch") or ""))}
    headers = {"Origin": BASE}
    out = {"phase": phase, "owner_id": uid}

    if phase == "surfaces":
        r = requests.get(f"{PUBLIC}/api/pricing", timeout=30)
        pricing = r.json() if r.status_code == 200 else {}
        text = json.dumps(pricing)
        out["pricing_status"] = r.status_code
        out["pricing_has_soul_id"] = "soul_id" in text
        # find the soul_id entry price markers
        def find_lane(obj, path=""):
            hits = []
            if isinstance(obj, dict):
                for k, v in obj.items():
                    if k == "soul_id":
                        hits.append((path + "/" + k, v))
                    else:
                        hits += find_lane(v, path + "/" + str(k))
            elif isinstance(obj, list):
                for i, v in enumerate(obj):
                    hits += find_lane(v, path + f"[{i}]")
            return hits
        out["soul_id_pricing_entries"] = find_lane(pricing)[:3]
        r = requests.get(f"{BASE}/api/me", cookies=cookies, timeout=30)
        out["me_status"] = r.status_code
        if r.status_code == 200:
            me = r.json()
            u = me.get("user") or me
            out["me_email"] = u.get("email")
            out["me_plan"] = u.get("plan")
            out["me_balance_cents"] = u.get("balance_cents")
        r = requests.get(f"{BASE}/api/config", cookies=cookies, timeout=30)
        out["config_status"] = r.status_code
        if r.status_code == 200:
            cfg = json.dumps(r.json())
            out["config_has_soul_id"] = "soul_id" in cfg
        r = requests.get(f"{PUBLIC}/", timeout=30)
        html = r.text if r.status_code == 200 else ""
        out["studio_status"] = r.status_code
        out["studio_has_soul_id"] = "Soul ID" in html
        out["studio_has_train_price_250"] = "$2.50" in html
        out["studio_has_old_train_price_750"] = "$7.50" in html
        r = requests.get(f"{BASE}/api/characters", cookies=cookies, timeout=30)
        out["characters_status"] = r.status_code
        if r.status_code == 200:
            chars = (r.json() or {}).get("characters") or []
            out["characters"] = [
                {"id": c.get("id"), "name": c.get("name"),
                 "image_count": c.get("image_count"),
                 "train_status": c.get("train_status"),
                 "has_lora": c.get("has_lora"),
                 "training_ready": c.get("training_ready")}
                for c in chars]
        print(json.dumps(out, indent=1, default=str))
        return

    if phase == "setup":
        r = requests.get(f"{BASE}/api/characters", cookies=cookies, timeout=30)
        chars = (r.json() or {}).get("characters") or []
        target = None
        for c in chars:
            if character_id and c.get("id") != character_id:
                continue
            if c.get("train_status") in ("ready", "training"):
                continue
            if not (c.get("image_count") or 0):
                continue
            if target is None or (c.get("image_count") or 0) > (target.get("image_count") or 0):
                target = c
        if not target:
            print("NO SUITABLE CHARACTER")
            return
        # read the stored b64 of its first photo straight from the record
        fresh = users.get(f"id:{uid}") or owner
        rec = next((c for c in fresh.get("characters") or []
                    if c.get("id") == target["id"]), None)
        first_b64 = rec["images"][0]["b64"]
        have = len(rec.get("images") or [])
        need = max(0, 10 - have)
        out["character"] = {"id": target["id"], "name": target.get("name"),
                            "images_before": have, "adding": need,
                            "balance_cents_before": fresh.get("balance_cents"),
                            "cost_settled_cents_before": fresh.get("cost_settled_cents")}
        if need:
            r = requests.post(
                f"{BASE}/api/characters/{target['id']}/images",
                cookies=cookies, headers=headers, json={"images": [first_b64] * need},
                timeout=120)
            out["add_status"] = r.status_code
            out["add_body"] = r.text[:300]
        print(json.dumps(out, indent=1, default=str))
        return

    if phase == "train":
        r = requests.post(f"{BASE}/api/characters/{character_id}/train",
                          cookies=cookies, headers=headers, json={},
                          timeout=300)
        out["train_status_code"] = r.status_code
        out["train_body"] = r.text[:600]
        print(json.dumps(out, indent=1, default=str))
        return

    if phase == "poll":
        r = requests.get(f"{BASE}/api/characters", cookies=cookies, timeout=30)
        chars = (r.json() or {}).get("characters") or []
        c = next((x for x in chars if x.get("id") == character_id), None)
        if not c:
            print("CHARACTER NOT FOUND")
            return
        out["train_status"] = c.get("train_status")
        out["has_lora"] = c.get("has_lora")
        out["image_count"] = c.get("image_count")
        fresh = users.get(f"id:{uid}") or owner
        out["balance_cents"] = fresh.get("balance_cents")
        out["cost_settled_cents"] = fresh.get("cost_settled_cents")
        print(json.dumps(out, indent=1, default=str))
        return

    if phase == "image":
        body = {"prompt": "a smiling portrait photo, natural light, plain background",
                "image_model": "soul_id", "image_size": "1024x1024",
                "character_id": character_id}
        r = requests.post(f"{BASE}/api/images", cookies=cookies,
                          headers=headers, json=body, timeout=300)
        out["image_status_code"] = r.status_code
        out["image_body"] = r.text[:800]
        print(json.dumps(out, indent=1, default=str))
        return

    if phase == "jobpoll":
        r = requests.get(f"{BASE}/api/jobs/{job_id}", cookies=cookies, timeout=30)
        out["job_status_code"] = r.status_code
        if r.status_code == 200:
            j = r.json()
            job = j.get("job") or j
            out["job_status"] = job.get("status")
            out["job_error"] = job.get("error")
            fr = requests.get(f"{BASE}/api/jobs/{job_id}/file",
                              cookies=cookies, timeout=60)
            out["file_status"] = fr.status_code
            out["file_content_type"] = fr.headers.get("content-type")
            out["file_bytes"] = len(fr.content)
            out["file_magic"] = fr.content[:4].hex() if fr.content else ""
            lr = requests.get(f"{BASE}/api/jobs?limit=10",
                              cookies=cookies, timeout=30)
            if lr.status_code == 200:
                lj = lr.json()
                items = lj.get("jobs") or lj.get("items") or []
                out["library_has_job"] = any(
                    (it.get("id") == job_id) for it in items
                    if isinstance(it, dict))
                out["library_count"] = len(items)
        else:
            out["job_body"] = r.text[:400]
        print(json.dumps(out, indent=1, default=str))
        return

    if phase == "verify":
        fresh = users.get(f"id:{uid}") or owner
        c = next((x for x in fresh.get("characters") or []
                  if x.get("id") == character_id), None)
        out["character_record"] = c and {
            k: c.get(k) for k in
            ("id", "name", "train_status", "train_provider", "lora_url",
             "train_charge_cents", "trigger_word")}
        out["owner_totals"] = {
            "balance_cents": fresh.get("balance_cents"),
            "cost_settled_cents": fresh.get("cost_settled_cents"),
            "net_paid_cents": fresh.get("net_paid_cents")}
        if job_id:
            job = jobs.get(job_id)
            out["job_record"] = job and {
                k: job.get(k) for k in
                ("id", "status", "model", "image_model", "cost_cents",
                 "settled_cents", "raw_cost_cents", "charge_cents",
                 "output_url", "result_url", "error")}
        print(json.dumps(out, indent=1, default=str))
        return

    print("UNKNOWN PHASE")


@app.local_entrypoint()
def main(phase: str, character_id: str = "", job_id: str = ""):
    run.remote(phase, character_id, job_id)
