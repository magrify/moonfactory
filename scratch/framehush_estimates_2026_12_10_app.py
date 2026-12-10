"""FrameHush estimate reads (2026-12-10). Estimates only, no tasks.
MODAL SPEND: NONE AUTHORIZED
"""
import json, os
import modal
app = modal.App("moonfactory-framehush-estimates-20261210")
image = modal.Image.debian_slim(python_version="3.12").pip_install("requests")
CASES=[]
def add(m,ress,durs=(5,10)):
    for r in ress:
        for d in durs: CASES.append((m,r,d))
add("kling-4.0",("720p","1080p","4K"))
add("happywan-wan4",("480p","720p","1080p"))
add("wan-3.0",("480p","720p","1080p"))
add("MiniMax-H3",("480p","720p","768p","1080p","2K"))
add("ME-MiniMax-H3-2K",("720p","1080p","2K"))
add("seedance-2-5",("480p","720p","1080p","4K"))
add("seedance-2-5-face",("480p","720p","1080p","4K"))
add("#36 \u00b7 Seedance 2.5 \u00b7 480p\u20134K \u00b7 Video ref",("480p","720p","1080p","4K"))
add("#37 \u00b7 Seedance 2.5 Flash \u00b7 480p\u2013720p \u00b7 Video ref",("480p","720p"))
add("L-Seedance-2.5-480p",("480p",))
add("L-Seedance-2.5-720p",("720p",))
add("XG-Seedance-2.0-720",("720p",))
add("\u7279\u4ef7v-sd-2.5-\u6309\u79d2",("480p","720p","1080p","4K"))
add("auto-hd",("720p","1080p","2K","4K"))
for d in (4,5,10,12,15,30):
    CASES.append(("MAGI-2","1080p",d))
    CASES.append(("magi-2-1080P","1080p",d))

@app.function(image=image, secrets=[modal.Secret.from_name("moonfactory-providers")], timeout=900)
def probe() -> dict:
    import requests
    key=os.environ.get("FRAMEHUSH_API_KEY","")
    h={"User-Agent":"Mozilla/5.0 (Moonfactory route audit)","Authorization":f"Bearer {key}","Content-Type":"application/json"}
    out={}
    for model,res,dur in CASES:
        label=f"{model}|{res}|{dur}"
        try:
            r=requests.post("https://www.framehush.com/v1/video-studio/estimate",headers=h,json={"model":model,"resolution":res,"duration":dur},timeout=40)
            out[label]=f"{r.status_code} {r.text[:500]}"
        except Exception as exc:
            out[label]=f"ERR {type(exc).__name__}: {exc}"[:200]
    return out

@app.local_entrypoint()
def main():
    result=probe.remote()
    open("/tmp/framehush_estimates_2026_12_10.json","w").write(json.dumps(result,indent=1,ensure_ascii=False))
    for k,v in result.items(): print(k,"->",v[:260])
