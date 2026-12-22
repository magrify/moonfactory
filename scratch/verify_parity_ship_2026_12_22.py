"""Live proof for the 2026-12-22 parity ship. MODAL SPEND: NONE AUTHORIZED beyond normal serving."""
import base64, hashlib, hmac, json, os, time
import modal
app = modal.App("moonfactory-parity-verify")
image = modal.Image.debian_slim(python_version="3.12").pip_install("requests")
OWNER_ID = "e573e62baeedc01b"; BASE = "https://moonfactory.app"
SECRET_SET = [modal.Secret.from_name(n) for n in ("moonfactory-secrets", "moonfactory-integrations", "moonfactory-providers", "moonfactory-kaggle")]
UA = {"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Safari/604.1"}

def _mint(owner):
    secret = os.environ.get("SESSION_SECRET", "")
    payload = {"uid": OWNER_ID, "exp": int(time.time()) + 7 * 24 * 3600, "ep": owner.get("session_epoch") or ""}
    raw = json.dumps(payload, separators=(",", ":")).encode(); body = base64.urlsafe_b64encode(raw).decode().rstrip("=")
    return f"{body}.{hmac.new(secret.encode(), body.encode(), hashlib.sha256).hexdigest()}"

@app.function(image=image, secrets=SECRET_SET, timeout=600)
def act():
    import requests
    owner = modal.Dict.from_name("moonfactory-users", create_if_missing=False).get(f"id:{OWNER_ID}") or {}
    cookies = {"mf_session": _mint(owner)}; out = {}
    r = requests.get(BASE + "/", headers=UA, timeout=120); h = r.text
    out["home"] = {"http": r.status_code,
        "badge": "5 FREE CLIPS" in h, "badge_exclaim": "FREE CLIPS!" in h,
        "get_started_btn": 'id="nav-get-started"' in h,
        "lang_btn": 'id="lang-btn"' in h, "i18n_tables": "MF_I18N" in h,
        "profile_icon": 'class="profile-icon-btn" id="nav-signin"' in h,
        "menu_library": 'id="menu-library"' in h, "menu_characters": 'id="menu-characters"' in h,
        "star_section": 'id="star-chart"' in h, "star_name": 'aria-label="Top Models"' in h,
        "faq": 'id="faq"' in h, "ready": "Are you ready?" in h,
        "unlock_line": "Every model and every feature unlocks when you top up or pick a plan." in h,
        "cards": h.count("mcard2"), "logo_map": "window.MF_LOGO_FILES" in h,
        "char_group": "g.Characters = characterFields();" in h,
        "char_picker": "data-char-toggle=" in h, "char_chips": "data-char-remove=" in h,
        "extras_field": "extra_character_ids" in h,
        "sort_wrap": "function sortGroups(g)" in h}
    mast = h[h.index('<nav class="mast-nav"'):h.index("</nav>")]
    out["mast"] = {"library_absent": 'href="/library"' not in mast,
                   "explore_no_icon": 'id="nav-explore">Explore' in mast}
    r = requests.get(BASE + "/pricing", headers=UA, timeout=120); p = r.text
    out["pricing"] = {"http": r.status_code, "faq": "Are you ready?" in p,
        "unlock_section": "Everything unlocked" in p,
        "unlock_line": "Every model and every feature unlocks when you top up or pick a plan." in p,
        "get_started": "Get started" in p}
    r = requests.get(BASE + "/api/star-chart", headers=UA, timeout=120); d = r.json()
    out["chart"] = {"http": r.status_code, "name": d.get("name"),
        "total_votes": d.get("total_votes"), "rows": len(d.get("rows") or []),
        "scores": sorted({row.get("score") for row in d.get("rows") or []})}
    r = requests.get(BASE + "/api/star-chart/pair", headers=UA, timeout=120)
    out["pair_http"] = r.status_code
    r = requests.get(BASE + "/", headers=UA, cookies=cookies, timeout=120); h2 = r.text
    out["owner_home"] = {"http": r.status_code, "studio": 'id="studio"' in h2,
        "menu_library": 'id="menu-library"' in h2}
    r = requests.get(BASE + "/api/me", cookies=cookies, timeout=120)
    out["me_http"] = r.status_code
    if r.status_code == 200:
        me = r.json(); out["me"] = {k: me.get(k) for k in ("plan", "paid_customer")}
    r = requests.get(BASE + "/api/characters", cookies=cookies, timeout=120)
    out["characters_http"] = r.status_code
    if r.status_code == 200:
        out["characters_count"] = len((r.json() or {}).get("characters") or [])
    return out

@app.local_entrypoint()
def main(): print(json.dumps(act.remote(), indent=2))
