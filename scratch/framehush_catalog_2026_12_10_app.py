"""FrameHush catalog read (2026-12-10): authenticated GET /v1/models
only. No task created, no credits move. Key never leaves function.
MODAL SPEND: NONE AUTHORIZED (read-only catalog probe pattern).
"""
import json, os
import modal
app = modal.App("moonfactory-framehush-catalog-20261210")
image = modal.Image.debian_slim(python_version="3.12").pip_install("requests")

@app.function(image=image, secrets=[modal.Secret.from_name("moonfactory-providers")], timeout=300)
def probe() -> dict:
    import requests
    key = os.environ.get("FRAMEHUSH_API_KEY", "")
    h = {"User-Agent": "Mozilla/5.0 (Moonfactory route audit)", "Authorization": f"Bearer {key}"}
    out = {"key_present": bool(key)}
    for name, url in (("models", "https://www.framehush.com/v1/models"),
                      ("studio_models", "https://www.framehush.com/v1/video-studio/models")):
        try:
            r = requests.get(url, headers=h, timeout=60)
            e = {"status": r.status_code, "bytes": len(r.text)}
            try: e["data"] = r.json()
            except Exception: e["text"] = r.text[:1000]
            out[name] = e
        except Exception as exc:
            out[name] = {"error": f"{type(exc).__name__}: {exc}"[:200]}
    return out

@app.local_entrypoint()
def main():
    result = probe.remote()
    open("/tmp/framehush_catalog_2026_12_10.json","w").write(json.dumps(result, indent=1, default=str))
    print("key_present", result.get("key_present"))
    for k,v in result.items():
        if isinstance(v, dict): print(k, v.get("status"), v.get("bytes"), v.get("error",""))
