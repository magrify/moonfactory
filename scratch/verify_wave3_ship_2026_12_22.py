"""Live proof for the 2026-12-22 catalog expansion wave 3 ship.
MODAL SPEND: NONE AUTHORIZED beyond normal serving. The one create
attempt below targets an UNPROVEN lane and must be refused by the
app's own gate before any charge."""
import base64, hashlib, hmac, json, time
import modal
app = modal.App("moonfactory-wave3-verify")
image = modal.Image.debian_slim(python_version="3.12").pip_install("requests")
OWNER_ID = "e573e62baeedc01b"; BASE = "https://moonfactory.app"
SECRET_SET = [modal.Secret.from_name(n) for n in ("moonfactory-secrets", "moonfactory-integrations", "moonfactory-providers", "moonfactory-kaggle")]
UA_PC = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Safari/605.1.15"}
NEW_LANES = ["heygen_video", "veo3_fal", "veo3_fast_fal", "pixverse_c1",
             "hailuo02_fast", "framepack_f1", "vidu_q1", "kandinsky6_pro",
             "ltxv13b_distilled"]

def _mint(owner):
    secret = owner.get("session_secret") or ""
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
    out["config"] = {"http": r.status_code,
        "video": len(models),
        "image": len(cfg.get("image_models") or []),
        "audio": len(cfg.get("audio_models") or []),
        "registry": cfg.get("provider_registry"),
        "new_lanes_present": {lid: (lid in ids) for lid in NEW_LANES}}
    POST_HDR = {**UA_PC, "Origin": BASE, "Referer": BASE + "/"}
    body = {"model": "heygen_video", "prompt": "a lighthouse at dawn",
            "duration_seconds": 5, "resolution": "720p", "aspect_ratio": "16:9"}
    r = requests.post(BASE + "/api/jobs/quote", headers=POST_HDR, cookies=cookies, json=body, timeout=120)
    q = r.json() if r.status_code == 200 else {}
    out["quote_heygen"] = {"http": r.status_code,
        "routing": q.get("routing"), "price_cents": q.get("balance_debit_cents") or q.get("price_cents")}
    body2 = {"model": "veo3_fal", "prompt": "a lighthouse at dawn",
             "duration_seconds": 8, "resolution": "720p", "aspect_ratio": "16:9"}
    r = requests.post(BASE + "/api/jobs/quote", headers=POST_HDR, cookies=cookies, json=body2, timeout=120)
    q2 = r.json() if r.status_code == 200 else {}
    out["quote_veo3_fal"] = {"http": r.status_code,
        "routing": q2.get("routing"), "price_cents": q2.get("balance_debit_cents") or q2.get("price_cents")}
    r = requests.post(BASE + "/api/jobs", headers=POST_HDR, cookies=cookies, json=body, timeout=120)
    out["create_heygen"] = {"http": r.status_code, "body": r.text[:200]}
    r = requests.get(BASE + "/api/jobs", headers=UA_PC, cookies=cookies, timeout=120)
    jobs = r.json() if r.status_code == 200 else {}
    items = jobs.get("jobs") or jobs.get("items") or []
    out["jobs_list"] = {"http": r.status_code, "count": len(items),
        "done": sum(1 for j in items if j.get("status") == "done")}
    r = requests.get(BASE + "/", headers=UA_PC, cookies=cookies, timeout=120); h = r.text
    import re as _re
    assets = _re.findall(r'(?:src|href)="(/[^"]+\.(?:js|css)[^"]*)"', h)
    js_hit = {"pickStudioJob": "pickStudioJob" in h, "libjob": "libjob" in h}
    cloud_hit = "260%20118" in h
    role_hit = "studioRoleFor" in h
    for a in assets:
        rr = requests.get(BASE + a, headers=UA_PC, timeout=120)
        if "pickStudioJob" in rr.text: js_hit["pickStudioJob"] = True
        if "libjob" in rr.text: js_hit["libjob"] = True
        if "260%20118" in rr.text: cloud_hit = True
        if "studioRoleFor" in rr.text: role_hit = True
    out["home"] = {"http": r.status_code,
        "pick_studio_job": js_hit["pickStudioJob"], "libjob": js_hit["libjob"],
        "assets_checked": len(assets), "cloud_svg_generate": cloud_hit,
        "studio_role_fix": role_hit,
        "badge": "5 FREE CLIPS" in h, "nav_pricing": 'id="nav-pricing"' in h,
        "one_header": h.count("<header") }
    r = requests.get(BASE + "/pricing", headers=UA_PC, timeout=120)
    out["pricing_http"] = r.status_code
    return out

@app.local_entrypoint()
def main(): print(json.dumps(act.remote(), indent=2))
