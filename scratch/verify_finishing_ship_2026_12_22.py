"""Live proof for the 2026-12-22 finishing pass ship.
MODAL SPEND: NONE AUTHORIZED beyond normal serving."""
import base64, hashlib, hmac, json, time
import modal
app = modal.App("moonfactory-finishing-verify")
image = modal.Image.debian_slim(python_version="3.12").pip_install("requests")
OWNER_ID = "e573e62baeedc01b"; BASE = "https://moonfactory.app"
SECRET_SET = [modal.Secret.from_name(n) for n in ("moonfactory-secrets", "moonfactory-integrations", "moonfactory-providers", "moonfactory-kaggle")]
UA_PC = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Safari/605.1.15"}
UA_PHONE = {"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Safari/604.1"}

def _mint(owner):
    secret = owner.get("session_secret") or ""
    payload = {"uid": OWNER_ID, "exp": int(time.time()) + 7 * 24 * 3600, "ep": owner.get("session_epoch") or ""}
    raw = json.dumps(payload, separators=(",", ":")).encode(); body = base64.urlsafe_b64encode(raw).decode().rstrip("=")
    return f"{body}.{hmac.new(secret.encode(), body.encode(), hashlib.sha256).hexdigest()}"

@app.function(image=image, secrets=SECRET_SET, timeout=600)
def act():
    import requests
    owner = modal.Dict.from_name("moonfactory-users", create_if_missing=False).get(f"id:{OWNER_ID}") or {}
    # The session secret lives in the moonfactory-secrets env
    # inside the deployed app; the Dict record carries the
    # epoch only. Fall back to the env secret name the app
    # itself reads.
    import os
    secret = os.environ.get("SESSION_SECRET") or owner.get("session_secret") or ""
    cookies = {"mf_session": _mint({**owner, "session_secret": secret})}
    out = {}
    r = requests.get(BASE + "/", headers=UA_PC, timeout=120); h = r.text
    foot = h[h.rfind("<footer"):]
    out["home"] = {"http": r.status_code,
        "auth_buttons": {b: (f'id="auth-{b}"' in h) for b in ("google", "apple", "chatgpt", "microsoft", "sso", "x", "telegram")},
        "board_tabs": all(f'data-mfboard="{t}"' in h for t in ("overall", "t2v", "r2v")),
        "board_parts": {e: (f'id="{e}"' in h) for e in ("starchart-cats", "starchart-crits", "starchart-grid", "starchart-times", "starchart-h2h")},
        "vote_ui_gone": 'id="starchart-vote"' not in h and 'id="starchart-pair"' not in h,
        "vote_copy_gone": "blind votes" not in h.lower() and "ranked by votes" not in h.lower(),
        "set_map": "MF_SET_I18N" in h, "lang_cookie": "mf_lang=" in h,
        "tagline_kling3": "Strong characters, multi shot stories, native sound." in h,
        "faq_answer_id": 'id="faq-a1"' in h}
    out["footer"] = {
        "address": "539 W Commerce St Suite 4805, Dallas, TX 75208" in foot,
        "x_link": "https://x.com/moonfactoryapp" in foot,
        "kept": {k: (f'href="{k}"' in foot) for k in ("/pricing", "/library#characters", "/gallery", "/api-docs", "/acceptable-use")},
        "row2": {k: (f'href="{k}"' in foot) for k in ("/help", "/cookie-notice", "/terms", "/privacy", "/affiliate-terms", "/security")},
        "cookie_btn": 'id="foot-cookie-settings"' in foot,
        "lang_item": 'id="foot-lang"' in foot,
        "magrify": 'href="https://magrify.com"' in foot}
    r = requests.get(BASE + "/", headers=UA_PHONE, timeout=120)
    out["home_phone_http"] = r.status_code
    out["footer_phone"] = "539 W Commerce St" in r.text and 'id="foot-cookie-settings"' in r.text
    r = requests.get(BASE + "/api/config", headers=UA_PC, timeout=120)
    out["config"] = {"http": r.status_code, "oauth": (r.json() or {}).get("oauth_providers")}
    r = requests.get(BASE + "/api/star-chart", headers=UA_PC, timeout=120)
    d = r.json() if r.status_code == 200 else {}
    out["chart"] = {"http": r.status_code, "keys": sorted(d.keys()),
        "boards": {k: len(v) for k, v in (d.get("boards") or {}).items()},
        "criteria": len(d.get("criteria") or []),
        "vote_fields": any("vote" in str(x) or "win_rate" in str(x) for x in (d.get("boards") or {}).values())}
    pages = {}
    for path, marker in (("/cookie-notice", "The cookies Moonfactory sets"),
                         ("/cookie-settings", "ck-save"),
                         ("/affiliate-terms", "does not run an affiliate program today"),
                         ("/security", "Report a vulnerability"),
                         ("/.well-known/security.txt", "mailto:help@moonfactory.app")):
        rr = requests.get(BASE + path, headers=UA_PC, timeout=120)
        pages[path] = {"http": rr.status_code, "marker": marker in rr.text}
    out["pages"] = pages
    loc = {}
    # The edge serves one cached copy of each bare page to
    # every reader and does not forward mf_lang there, so
    # the pages carry a browser pass fed by /api/i18n-info;
    # the server pass answers where the cookie does arrive
    # (any query string path). Prove both.
    rr = requests.get(BASE + "/terms?live=1", headers=UA_PC, cookies={"mf_lang": "es"}, timeout=120)
    loc["terms_es_server"] = {"http": rr.status_code, "lang": '<html lang="es"' in rr.text,
                       "h1": "Términos de servicio" in rr.text,
                       "note": "la versión en inglés es la que rige" in rr.text}
    rr = requests.get(BASE + "/pricing?live=1", headers=UA_PC, cookies={"mf_lang": "de"}, timeout=120)
    loc["pricing_de_server"] = {"http": rr.status_code, "preise": "Preise" in rr.text}
    rr = requests.get(BASE + "/api/i18n-info", params={"lang": "es"}, headers=UA_PC, timeout=120)
    dd = rr.json() if rr.status_code == 200 else {}
    loc["i18n_info_es"] = {"http": rr.status_code, "dict": len(dd.get("dict") or {}),
                           "terms": (dd.get("dict") or {}).get("Terms of service"),
                           "pricing_pairs": len(dd.get("pricing") or []),
                           "note": bool(dd.get("note"))}
    rr = requests.get(BASE + "/api/i18n-info", params={"lang": "fr"}, headers=UA_PC, timeout=120)
    dd = rr.json() if rr.status_code == 200 else {}
    loc["i18n_info_fr"] = {"http": rr.status_code, "dict": len(dd.get("dict") or {}),
                           "help": (dd.get("dict") or {}).get("Help center")}
    for path in ("/terms", "/help", "/support", "/pricing", "/gallery"):
        rr = requests.get(BASE + path, headers=UA_PC, timeout=120)
        loc.setdefault("browser_pass", {})[path] = "data-mf-i18n" in rr.text
    out["localized"] = loc
    rr = requests.get(BASE + "/library", headers=UA_PC, cookies=cookies, timeout=120)
    out["library"] = {"http": rr.status_code,
                      "footer_address": "539 W Commerce St Suite 4805" in rr.text,
                      "footer_row2": "/affiliate-terms" in rr.text}
    for name in ("apple", "microsoft", "chatgpt", "sso"):
        rr = requests.get(BASE + f"/api/auth/{name}/start", headers=UA_PC, timeout=120, allow_redirects=False)
        out.setdefault("oauth_starts", {})[name] = rr.status_code
    return out

@app.local_entrypoint()
def main(): print(json.dumps(act.remote(), indent=2))
