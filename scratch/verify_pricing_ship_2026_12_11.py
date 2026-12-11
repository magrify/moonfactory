"""Live proof for pricing ship. MODAL SPEND: NONE AUTHORIZED beyond normal serving."""
import base64, hashlib, hmac, json, os, time
import modal
app = modal.App("moonfactory-pricing-verify")
image = modal.Image.debian_slim(python_version="3.12").pip_install("requests","stripe")
OWNER_ID="e573e62baeedc01b"; BASE="https://moonfactory.app"
SECRET_SET=[modal.Secret.from_name(n) for n in ("moonfactory-secrets","moonfactory-integrations","moonfactory-providers","moonfactory-kaggle")]
UA={"User-Agent":"Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Safari/604.1"}
def _mint(owner):
    secret=os.environ.get("SESSION_SECRET") or os.environ.get("MF_SESSION_SECRET") or ""
    payload={"uid":OWNER_ID,"exp":int(time.time())+7*24*3600,"ep":owner.get("session_epoch") or ""}
    raw=json.dumps(payload,separators=(",",":")).encode(); body=base64.urlsafe_b64encode(raw).decode().rstrip("=")
    return f"{body}.{hmac.new(secret.encode(),body.encode(),hashlib.sha256).hexdigest()}"
@app.function(image=image,secrets=SECRET_SET,timeout=600)
def act():
    import requests
    owner=modal.Dict.from_name("moonfactory-users",create_if_missing=False).get(f"id:{OWNER_ID}") or {}
    cookies={"mf_session":_mint(owner)}; out={}
    for path in ("/","/app","/pricing"):
        r=requests.get(BASE+path,headers=UA,timeout=120); h=r.text
        out[path]={"http":r.status_code,"studio":'id="studio"' in h,"auth_hidden":'id="auth" class="card" style="display:none;' in h,"pricing_title":"<title>Moonfactory pricing</title>" in h,"count164":"164 selectable" in h,"pay_per_video":"pay-per-video" in h,"kling":"Kling 4.0" in h,"beacon":"cloudflareinsights" in h,"hero_h1":"<h1>Create AI videos" in h}
    r=requests.get(BASE+"/api/pricing",headers=UA,timeout=120); out["pricing_http"]=r.status_code
    blob=r.text.lower()
    out["pricing_leaks"]=[x for x in ("margin_multiplier","measured_cost","floor_price","post_cost","cost_cents_per","frontier_min_markup","per_second_rates","pricing_basis","minimum_cents","raw_cents","rates_cents_per_second","can_undercut","framehush","beatapi","unifically") if x in blob]
    d=r.json(); out["pricing_keys"]=sorted(d); out["kling4"]= (d.get("api_lanes") or {}).get("kling4")
    r=requests.get(BASE+"/api/config",headers=UA,timeout=120); c=r.json()
    out["config"]={"http":r.status_code,"video":len(c.get("models") or []),"photo":len(c.get("image_models") or []),"measured":"measured_cost" in r.text}
    r=requests.get(BASE+"/",headers=UA,cookies=cookies,timeout=120); h=r.text
    out["owner"]={"http":r.status_code,"tabs":all(x in h for x in ('id="tab-create"','id="tab-clip"','id="tab-clone"')),"pay":'id="pay-continue"' in h,"pickers":'id="model"' in h and 'id="image-model"' in h}
    r=requests.get(BASE+"/api/me",cookies=cookies,timeout=120); me=r.json() if r.status_code==200 else {}
    out["me"]={k:me.get(k) for k in ("plan","paid_customer","free_jobs_limit")}; out["me_http"]=r.status_code
    try:
        import stripe; stripe.api_key=os.environ.get("STRIPE_SECRET_KEY","")
        eps=stripe.WebhookEndpoint.list(limit=10)
        out["webhooks"]=[{"url":e.url,"events":list(e.enabled_events),"status":e.status} for e in eps.data]
    except Exception as e:
        out["webhooks_error"]=type(e).__name__+": "+str(e)[:200]
    return out
@app.local_entrypoint()
def main(): print(json.dumps(act.remote(),indent=2))
