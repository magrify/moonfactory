"""Video wave B full controls. Mocks only, no network or spend."""
import ast, sys
from pathlib import Path
from types import SimpleNamespace
ROOT=Path(__file__).parent.parent; sys.path.insert(0,str(ROOT/"platform"))
import app, controls, pricing  # noqa
failures=[]
def check(c,m):
    if not c: failures.append(m)
SRC=(ROOT/"platform"/"app.py").read_text(); TREE=ast.parse(SRC)
def source_of(name):
    for n in ast.walk(TREE):
        if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name: return ast.get_source_segment(SRC,n)
        if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id==name for t in n.targets): return ast.get_source_segment(SRC,n)
    raise AssertionError(name)
class HTTPException(Exception):
    def __init__(self,status_code=None,detail=None): self.status_code=status_code; self.detail=detail
ns=dict(vars(app)); ns["HTTPException"]=HTTPException
for n in ("_api_job_params","UNIFICALLY_VIDEO_MODELS","SPICYAPI_MODEL_IDS","SPICYAPI_AUDIO_MODELS","SPICYAPI_ASPECT_MODELS","SPICYAPI_END_FRAME_MODELS"): exec(source_of(n),ns)
params=ns["_api_job_params"]
def ok(m,**b):
    b.setdefault("duration_seconds",5); b.setdefault("resolution","720p"); return params(b,m)
def bad(m,**b):
    try: ok(m,**b)
    except HTTPException as e: return e.status_code==422
    return False
LANES="kling26_motion kling3_motion kling3 kling4_flash kling45_preview kling3_omni kling26_std kling26_pro kling_o1 kling21 kling21_master kling25_turbo kling3_turbo veo3 veo3_fast veo3_lite veo3_lite_relaxed omni12 omni11 grok grok15 grok15_lite".split()
check(controls.validate_schema() is True and len(LANES)==22 and all(m in controls.VIDEO_CONTROLS for m in LANES),"lanes")
for lane in LANES:
    flat=repr(controls.public_video(lane))
    check(not any(x in flat for x in ("submit","builder","unifically","spicyapi","beatapi","kie","raw_","billing")),f"leak {lane}")
# validation and repairs
check(app.prompt_max_chars("kling3")==2500 and app.prompt_max_chars("omni11")==5000,"prompt caps")
check(app.offered_resolutions("kling3",pricing.PROVIDER_RATES_CENTS_PER_SECOND)==["720p","1080p","4K"],"kling3 picker")
check(app.offered_resolutions("omni11",pricing.PROVIDER_RATES_CENTS_PER_SECOND)==["360p","720p","1080p","4K"],"omni11 resolutions")
p=ok("kling3",controls={"audio":False,"guidance_scale":0.7,"negative_prompt":"no text","shot_type":"multi"})
check(p["controls"]["shot_type"]=="multi","kling3 settings")
check(bad("kling3",controls={"shot_type":"customize"}),"custom shots held")
check(bad("kling3",controls={"guidance_scale":2}),"guidance bounds")
check(ok("kling3",start_image_png_b64="a",end_image_png_b64="b")["aspect_ratio"]=="auto","kling3 frame shape")
check(bad("kling26_motion",start_image_png_b64="a",reference_video_urls=["https://x/a.mp4"],reference_video_seconds=2),"motion 2s")
check(ok("kling26_motion",start_image_png_b64="a",reference_video_urls=["https://x/a.mp4"],reference_video_seconds=3)["duration"]==3,"motion 3s")
check(bad("kling3_motion",seed=1,start_image_png_b64="a",reference_video_urls=["https://x/a.mp4"],reference_video_seconds=3),"motion seed")
check(ok("kling4_flash",aspect_ratio="21:9",reference_image_urls=["https://x/a.png"]*10,controls={"audio":False})["mode"]=="reference","flash refs")
check(bad("kling4_flash",reference_video_urls=["https://x/a.mp4"],reference_video_seconds=5),"flash source held")
check(ok("kling45_preview",resolution="480p",aspect_ratio="auto")["aspect_ratio"]=="auto","45 auto")
check(bad("kling45_preview",resolution="480p",seed=1),"45 seed")
check(app.provider_for("kling3_omni","720p")=="toapis" and app.ref_caps_for("kling3_omni")==(7,0,0),"omni route")
check(bad("kling3_omni",resolution="4K",controls={"audio":False}),"omni 4K sound cell held")
check(bad("kling26_pro",resolution="1080p",start_image_png_b64="a",end_image_png_b64="b"),"pro end with sound")
check(ok("kling26_pro",resolution="1080p",start_image_png_b64="a",end_image_png_b64="b",controls={"audio":False})["controls"]=={"audio":False},"pro silent end")
check(app.ref_caps_for("kling_o1")==(7,0,0) and ok("kling_o1",reference_image_urls=["https://x/a.png"]*7),"o1 refs")
check(ok("kling21",start_image_png_b64="a",end_image_png_b64="b")["aspect_ratio"]=="auto","21 fieldless")
check(ok("kling21_master",resolution="1080p")["aspect_ratio"]=="auto","master fieldless")
check(bad("veo3",duration_seconds=8,aspect_ratio="1:1"),"veo square")
check(bad("veo3_fast",duration_seconds=8,aspect_ratio="1:1"),"veo fast square")
check(bad("veo3_lite",duration_seconds=8,reference_image_urls=["https://x/a.png"]),"lite lower refs")
check(ok("veo3_lite",duration_seconds=8,resolution="4K",reference_image_urls=["https://x/a.png"],controls={"seed":3})["controls"]["seed"]==3,"lite 4K refs")
check(bad("veo3_lite",duration_seconds=6,resolution="4K",reference_image_urls=["https://x/a.png"]),"lite 8s lock")
check(bad("veo3_lite_relaxed",duration_seconds=45,reference_image_urls=["https://x/a.png"]),"relaxed chained refs")
check(ok("omni12",aspect_ratio="auto",reference_image_urls=["https://x/a.png"]*7,controls={"seed":2147483647})["mode"]=="reference","omni12")
check(bad("omni12",reference_image_urls=["https://x/a.png"],reference_video_urls=["https://x/a.mp4"],reference_video_seconds=5),"omni12 dropped video")
check(ok("omni11",resolution="4K",reference_video_urls=["https://x/a.mp4"],reference_video_seconds=10)["mode"]=="reference","omni11 video")
check(bad("omni11",reference_image_urls=["https://x/a.png"]),"omni11 ref images held")
check(bad("omni11",reference_video_urls=["https://x/a.mp4"]*2,reference_video_seconds=5),"omni11 two videos held")
check(bad("omni11",reference_video_urls=["https://x/a.mp4"],reference_video_seconds=11),"omni11 video length held")
check(ok("omni11",seed=1)["controls"]["seed"]==1,"omni11 seed legacy")
check(ok("omni11",controls={"seed":7})["controls"]["seed"]==7,"omni11 seed")
check(bad("grok",reference_image_urls=["https://x/a.png"]),"grok dead refs")
check(bad("grok15",start_image_png_b64="a",end_image_png_b64="b"),"grok15 end")
check(ok("grok15",reference_image_urls=["https://x/a.png"]*7),"grok15 existing refs")
check(ok("grok15_lite",aspect_ratio="5:2",controls={"audio":False})["aspect_ratio"]=="5:2","grok lite shape")
check(bad("grok15_lite",start_image_png_b64="a"),"unpriced grok lite start")
check(bad("grok15_lite",duration_seconds=45),"unpriced grok lite chain")
# billing
def est(m,r,out,ref=0,mode="text",ctl=None,owner=False):
    return pricing.per_second_estimate(m,r,out,ref,mode=mode,controls=ctl or {},segments=[out],owner=owner)
for m,r,ctl,raw in [("kling3","720p",{"audio":True},45.05),("kling3","720p",{"audio":False},30.05),("kling3","4K",{"audio":False},150.05),("kling3_omni","1080p",{"audio":False},40.05),("kling3_omni","4K",{},150.05),("kling26_pro","1080p",{"audio":False},27.4)]:
    e=est(m,r,5,ctl=ctl); check(round(e["raw_cost_cents"],2)==raw and e["balance_debit_cents"]>e["raw_cost_cents"],f"billing {m} {r} {e}")
    if ctl.get("audio") is False and r!="4K": check(e["sell_cents_per_second"]>=(e["raw_cost_cents"]/5)*1.25,f"silent profit {m}")
check(est("kling3","720p",5,ctl={"audio":True})["sell_cents_per_second"]==9.666,"kling3 720 sound on ToAPIs since 2026-12-18")
e=est("omni11","4K",5,5,"reference"); check(e["billed_seconds"]==5 and round(e["raw_cost_cents"],2)==30.05 and e["balance_debit_cents"]==39 and e["sell_cents_per_second"]==7.625,f"omni11 input {e}")
e=est("omni11","720p",5); check(round(e["raw_cost_cents"],2)==10.05 and e["balance_debit_cents"]==14 and e["sell_cents_per_second"]==2.625,f"omni11 flat {e}")
check(est("kling26_pro","1080p",5,ctl={"audio":False},owner=True)["balance_debit_cents"]==28,"owner raw")
check(pricing.video_billing_settlement(e["control_billing"],0)==(0.0,0),"failed variant")
# builders
posts=[]
def fake_post(job,url,headers,payload): posts.append(payload); return {"id":"t","task_id":"t","data":{"id":"t","taskId":"t"}}
class Resp:
    status_code=200; text=""
    def json(self): return {"data":{"id":"t"}}
ns.update({"jobs":{},"_submit_post":fake_post,"_api_headers":lambda p:{},"_beatapi_headers":lambda:{},
 "_beatapi_media_url":lambda v,k: v if v.startswith("https://") else f"https://m/{k}",
 "_youart_media_url":lambda v,k: v if v.startswith("https://") else f"https://m/{k}",
 "YOUART_BASE":"https://y","YOUART_MODEL_IDS":{"omni11":"GeminiOmni11FlashGenerate"},
 "_submit_failed":lambda j,d:(_ for _ in ()).throw(AssertionError(d)),
 "requests":SimpleNamespace(post=lambda *a,**k:(posts.append(k["json"]),Resp())[1]),
 "UNIFICALLY_BASE":"https://u","SPICYAPI_BASE":"https://s","TOAPIS_BASE":"https://t",
 "TOAPIS_VIDEO_MODELS":{"kling3":"kling-v3"}})
for n in ("submit_unifically_job","submit_spicyapi_job","submit_beatapi_job","submit_youart_job","submit_toapis_job"): exec(source_of(n),ns)
def run(b,m,p):
    posts.clear(); ns[b]({"id":"j","model":m,"chain_index":0},{},p,"prompt"); return posts[-1]
out=run("submit_toapis_job","kling3",ok("kling3",start_image_png_b64="a",end_image_png_b64="b",controls={"audio":False,"guidance_scale":0.7,"shot_type":"multi"}))
check(out["model"]=="kling-v3" and out["audio"] is False and out["metadata"]["cfg_scale"]==0.7 and out["multi_shot"] is True and [f["role"] for f in out["image_with_roles"]]==["first_frame","last_frame"],f"toapis {out}")
out=run("submit_unifically_job","kling26_pro",ok("kling26_pro",resolution="1080p",start_image_png_b64="a",end_image_png_b64="b",controls={"audio":False}))["input"]
check(out["start_frame_url"] and out["end_frame_url"] and out["native_audio"] is False and "aspect_ratio" not in out,f"pro {out}")
out=run("submit_unifically_job","kling25_turbo",ok("kling25_turbo",aspect_ratio="1:1"))["input"]
check(out["aspect_ratio"]=="1:1",f"25 {out}")
out=run("submit_unifically_job","kling3_turbo",ok("kling3_turbo",start_image_png_b64="a"))["input"]
check("start_frame_url" in out and "start_image_url" not in out,f"turbo {out}")
out=run("submit_unifically_job","kling3_omni",ok("kling3_omni",reference_image_urls=["https://x/a.png"],controls={"audio":False}))
check(out["model"]=="kuaishou/kling-3.0-omni-video" and out["input"]["video_mode"]=="elements" and out["input"]["native_audio"] is False,f"omni {out}")
out=run("submit_unifically_job","kling4_flash",ok("kling4_flash",start_image_png_b64="a",controls={"audio":False}))["input"]
check("start_frame_url" in out and out["native_audio"] is False,f"flash {out}")
out=run("submit_unifically_job","omni12",ok("omni12",controls={"seed":9,"allow_audio_filtered":True}))["input"]
check(out["seed"]==9 and out["allow_audio_filtered"] is True,f"omni12 {out}")
out=run("submit_unifically_job","veo3_lite_relaxed",ok("veo3_lite_relaxed",duration_seconds=8,reference_image_urls=["https://x/a.png"],controls={"seed":2}))["input"]
check(out["reference_image_urls"] and out["seed"]==2,f"relaxed {out}")
out=run("submit_unifically_job","grok15_lite",ok("grok15_lite",aspect_ratio="2:3",controls={"audio":False}))["input"]
check(out["audio"] is False and out["aspect_ratio"]=="2:3",f"lite {out}")
out=run("submit_youart_job","omni11",ok("omni11",controls={"seed":11}))
check(out["model"]=="GeminiOmni11FlashGenerate" and out["params"]["mode"]=="create" and out["params"]["duration"]=="5" and out["params"]["resolution"]=="720p" and out["params"]["seed"]==11 and "inputs" not in out,f"youart text {out}")
out=run("submit_youart_job","omni11",ok("omni11",resolution="4K",start_image_png_b64="a",end_image_png_b64="b"))
check(out["params"]["mode"]=="animate" and out["params"]["resolution"]=="4k" and out["inputs"]["first_frame"]=="https://m/first-frame" and out["inputs"]["end_frame"]=="https://m/last-frame",f"youart frames {out}")
out=run("submit_youart_job","omni11",ok("omni11",reference_video_urls=["https://x/a.mp4"],reference_video_seconds=5))
check(out["params"]["mode"]=="edit" and out["inputs"]=={"video":"https://x/a.mp4"},f"youart edit {out}")
check("upscaled" in SRC and app.aspects_for("kling4","4K")==app.KLING4_4K_ASPECTS and app.aspects_for("pixverse_v7",mode="text")==app.PIXVERSE_V7_ASPECTS,"shipped lanes")
check("control_billing" not in source_of("public_job"),"billing leak")
if failures:
    print(f"FAIL ({len(failures)})"); [print(" -",x) for x in failures]; sys.exit(1)
print("PASS check_controls_video_b")
