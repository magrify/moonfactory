"""Live proof for the 2026-12-22 OpenRouter dispatch wiring ship.
MODAL SPEND: NONE AUTHORIZED beyond normal serving. Quotes only
on proven lanes (a create on HappyHorse would be a real paid
generation and is NOT attempted); the one create attempt targets
an UNPROVEN lane and must be refused by the app's own gate before
any charge."""
import base64, hashlib, hmac, json, time
import modal
app = modal.App("moonfactory-openrouter-wiring-verify")
image = modal.Image.debian_slim(python_version="3.12").pip_install("requests")
OWNER_ID = "e573e62baeedc01b"; BASE = "https://moonfactory.app"
SECRET_SET = [modal.Secret.from_name(n) for n in ("moonfactory-secrets", "moonfactory-integrations", "moonfactory-providers", "moonfactory-kaggle")]
UA_PC = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Safari/605.1.15"}

def _mint(owner):
    secret = owner["session_secret"]
    payload = {"uid": OWNER_ID, "exp": int(time.time()) + 7 * 24 * 3600, "ep": owner.get("session_epoch") or ""}
    raw = json.dumps(payload, separators=(",", ":")).encode(); body = base64.urlsafe_b64encode(raw).decode().rstrip("=")
    return f"{body}.{hmac.new(secret.encode(), body.encode(), hashlib.sha256).hexdigest()}"

@app.function(image=image, secrets=SECRET_SET, timeout=600)
def act():
    import os, requests
    owner = modal.Dict.from_name("moonfactory-users", create_if_missing=False).get(f"id:{OWNER_ID}") or {}
    secret = os.environ.get("SESSION_SECRET") or owner.get("session_secret") or ""
    cookies = {"mf_session": _mint({**owner, "session_secret": secret})}
    out = {}
    r = requests.get(BASE + "/api/config", headers=UA_PC, cookies=cookies, timeout=120)
    cfg = r.json() if r.status_code == 200 else {}
    models = cfg.get("models") or []
    ids = {m.get("id") for m in models}
    hh = next((m for m in models if m.get("id") == "happyhorse"), {})
    out["config"] = {"http": r.status_code,
        "video": len(models),
        "image": len(cfg.get("image_models") or []),
        "audio": len(cfg.get("audio_models") or []),
        "registry": cfg.get("provider_registry"),
        "happyhorse_present": "happyhorse" in ids,
        "happyhorse_registry_modes": (hh.get("registry") or {}).get("modes")}
    POST_HDR = {**UA_PC, "Origin": BASE, "Referer": BASE + "/"}
    body = {"model": "happyhorse", "prompt": "a lighthouse at dawn",
            "duration_seconds": 5, "resolution": "720p", "aspect_ratio": "16:9"}
    r = requests.post(BASE + "/api/jobs/quote", headers=POST_HDR, cookies=cookies, json=body, timeout=120)
    q = r.json() if r.status_code == 200 else {}
    out["quote_happyhorse"] = {"http": r.status_code,
        "routing": q.get("routing"),
        "price_cents": q.get("balance_debit_cents") or q.get("price_cents")}
    body2 = {"model": "seedance26", "prompt": "a lighthouse at dawn",
             "duration_seconds": 5, "resolution": "720p", "aspect_ratio": "16:9"}
    r = requests.post(BASE + "/api/jobs/quote", headers=POST_HDR, cookies=cookies, json=body2, timeout=120)
    q2 = r.json() if r.status_code == 200 else {}
    out["quote_seedance26"] = {"http": r.status_code,
        "routing": q2.get("routing"),
        "price_cents": q2.get("balance_debit_cents") or q2.get("price_cents")}
    body3 = {"model": "mischief1", "prompt": "a lighthouse at dawn",
             "duration_seconds": 5, "resolution": "720p", "aspect_ratio": "16:9"}
    r = requests.post(BASE + "/api/jobs/quote", headers=POST_HDR, cookies=cookies, json=body3, timeout=120)
    q3 = r.json() if r.status_code == 200 else {}
    out["quote_mischief1"] = {"http": r.status_code,
        "routing": q3.get("routing"),
        "price_cents": q3.get("balance_debit_cents") or q3.get("price_cents")}
    r = requests.post(BASE + "/api/jobs", headers=POST_HDR, cookies=cookies, json=body3, timeout=120)
    out["create_mischief1"] = {"http": r.status_code, "body": r.text[:200]}
    r = requests.get(BASE + "/api/pricing", headers=UA_PC, cookies=cookies, timeout=120)
    pr = r.json() if r.status_code == 200 else {}
    out["pricing"] = {"http": r.status_code,
        "registry": pr.get("provider_registry")}
    return out

@app.local_entrypoint()
def main(): print(json.dumps(act.remote(), indent=2))
