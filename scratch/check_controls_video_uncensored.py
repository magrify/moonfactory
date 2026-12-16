"""Video uncensored full controls. Mocks only, no network or spend."""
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
for n in ("_api_job_params","UNIFICALLY_VIDEO_MODELS","SPICYAPI_MODEL_IDS","SPICYAPI_AUDIO_MODELS","SPICYAPI_ASPECT_MODELS","SPICYAPI_END_FRAME_MODELS","WIRO_MODEL_SLUGS","WIRO_RESOLUTIONS"): exec(source_of(n),ns)
params=ns["_api_job_params"]
def ok(m,**b):
    b.setdefault("duration_seconds",5); b.setdefault("resolution","720p"); return params(b,m)
def bad(m,**b):
    try: ok(m,**b)
    except HTTPException as e: return e.status_code==422
    return False
LANES="wan22_unc wan3_unc minimax_h3_unc seedance25_unc vidu_q3_unc wan26_unc wan27_unc wan3pro_unc wan3prime_unc wan22_lora_unc seedance2_unc seedance2fast_unc seedance2mini_unc seedance15pro_unc ltx23_unc ltx23_lora_unc grok_unc grok15_unc".split()
check(controls.validate_schema() is True and len(LANES)==18 and all(m in controls.VIDEO_CONTROLS for m in LANES),"lanes")
for lane in LANES:
    flat=repr(controls.public_video(lane))
    check(not any(x in flat for x in ("submit","builder","spicyapi","hotapi","wiro","unifically","raw_","billing","audio_url","movement_amplitude","enable_prompt")),f"leak {lane} {flat}")
check(app.prompt_max_chars("wan26_unc")==1500 and app.prompt_max_chars("seedance25_unc")==5000 and app.prompt_max_chars("seedance2_unc")==5000,"caps")
check(not app.lane_audio("wan26_unc")["native_audio"] and not app.lane_audio("ltx23_unc")["native_speech"] and not app.lane_audio("ltx23_lora_unc")["native_audio"],"silent records")
check(app.VIDEO_RESOLUTION_LABELS["minimax_h3_unc"]["720p"]=="768p" and app.VIDEO_RESOLUTION_LABELS["vidu_q3_unc"]["480p"]=="540p","labels")
check(ok("wan22_unc",duration_seconds=8,start_image_png_b64="a",end_image_png_b64="b",controls={"prompt_expansion":True,"seed":2147483647})["aspect_ratio"]=="auto","wan22 8")
check(sum(ok("wan22_unc",duration_seconds=45,start_image_png_b64="a")["plan_segments"])==45,"wan22 chain")
check(bad("wan22_unc",duration_seconds=6,start_image_png_b64="a"),"wan22 step")
check(ok("wan3_unc",aspect_ratio="auto",start_image_png_b64="a",controls={"audio":False,"prompt_expansion":True,"seed":1}),"wan3 follow")
check(ok("wan3prime_unc",aspect_ratio="3:4",start_image_png_b64="a",controls={"audio":False}),"prime shape")
check(ok("minimax_h3_unc",duration_seconds=10,reference_image_urls=["https://x/a.png"]*4,reference_video_urls=["https://x/a.mp4"],reference_video_seconds=600,controls={"seed":2}),"h3 refs")
check(bad("minimax_h3_unc",reference_video_urls=["https://x/a.webm"],reference_video_seconds=5),"h3 format")
check(bad("minimax_h3_unc",reference_video_urls=["https://x/a.mp4"],reference_video_seconds=601),"h3 seconds")
check(ok("seedance25_unc",start_image_png_b64="a",controls={"audio":False,"seed":1})["aspect_ratio"]=="auto","s25")
check(bad("seedance25_unc",resolution="4K",start_image_png_b64="a"),"upscaled held")
check(ok("vidu_q3_unc",resolution="480p",start_image_png_b64="a",controls={"audio":False,"movement":"large"}),"vidu")
for m in ("vidu_q3_unc","wan26_unc","wan27_unc","wan22_lora_unc","ltx23_unc","ltx23_lora_unc"):
    check(bad(m,start_image_png_b64="a",end_image_png_b64="b"),f"end {m}")
    check(app.ref_caps_for(m)==(0,0,0),f"caps {m}")
check(bad("vidu_q3_unc",start_image_png_b64="a",seed=1),"vidu seed")
check(ok("wan26_unc",start_image_png_b64="a",controls={"negative_prompt":"no text","shot_type":"multi","supplied_audio":"https://x/a.mp3","seed":1}),"wan26")
check(bad("wan26_unc",start_image_png_b64="a",controls={"supplied_audio":"https://x/a.ogg"}),"audio format")
check(bad("wan26_unc",duration_seconds=45,start_image_png_b64="a",controls={"supplied_audio":"https://x/a.mp3"}),"audio chain")
check(bad("wan27_unc",start_image_png_b64="a",controls={"audio":False,"supplied_audio":"https://x/a.wav"}),"wan27 silent supplied")
check(ok("wan27_unc",start_image_png_b64="a",controls={"negative_prompt":"x","seed":1}),"wan27")
check(ok("wan3pro_unc",resolution="1080p",aspect_ratio="adaptive",start_image_png_b64="a",end_image_png_b64="b"),"pro")
check(bad("wan3pro_unc",resolution="1080p",seed=1),"pro unconfirmed seed held")
check(ok("wan22_lora_unc",duration_seconds=8,start_image_png_b64="a",controls={"seed":1}),"lora seed")
for m in ("seedance2_unc","seedance2fast_unc","seedance2mini_unc"):
    check(ok(m,aspect_ratio="adaptive",start_image_png_b64="a",controls={"audio":False,"seed":1}),m)
check(ok("seedance15pro_unc",aspect_ratio="21:9",start_image_png_b64="a",controls={"audio":False,"camera_fixed":True,"seed":1}),"s15")
check(ok("ltx23_unc",start_image_png_b64="a",controls={"preset":"original","seed":1}),"ltx")
check(ok("ltx23_lora_unc",start_image_png_b64="a",controls={"preset":"tuned","seed":1}),"ltx lora")
check(ok("grok_unc",duration_seconds=6,aspect_ratio="2:3"),"grok shape")
check(bad("grok_unc",duration_seconds=6,start_image_png_b64="a"),"grok text only")
check(bad("grok_unc",duration_seconds=6,seed=1),"grok seed")
check(ok("grok15_unc",aspect_ratio="3:2",reference_image_urls=["https://x/a.png"]*7,controls={"audio":False}),"grok15")
check(bad("grok15_unc",reference_image_urls=["https://x/a.png"]*8),"grok15 cap")
check(ok("grok15_unc",start_image_png_b64="a")["aspect_ratio"]=="auto","grok15 image shape")
check("model in HOUSE_MODEL_PRICING_LANE" in SRC and "_house_video_guard(body, model)" in SRC and "takes no references or extra settings" in SRC,"house guard")
def est(m,r,out,ref=0,mode="image",ctl=None,owner=False):
    return pricing.per_second_estimate(m,r,out,ref,mode=mode,controls=ctl or {},segments=[out],owner=owner)
for r in ("480p","720p","1080p"):
    e=est("seedance15pro_unc",r,10,ctl={"audio":False})
    check(e["sell_cents_per_second"]>=(e["raw_cost_cents"]/10)*1.25 and e["balance_debit_cents"]>e["raw_cost_cents"],f"silent {r} {e}")
    check(est("seedance15pro_unc",r,10,ctl={"audio":False},owner=True)["balance_debit_cents"]==pricing.customer_debit_cents(e["raw_cost_cents"]),f"owner {r}")
e=est("minimax_h3_unc","720p",10,ref=600,mode="reference"); p=est("minimax_h3_unc","720p",10)
check(e["billed_seconds"]==10 and abs(e["raw_cost_cents"]-p["raw_cost_cents"])<1e-9 and e["balance_debit_cents"]==p["balance_debit_cents"],f"h3 billing {e} {p}")
posts=[]
def fake_post(job,url,headers,payload): posts.append(payload); return {"id":"t","task_id":"t","data":{"id":"t","taskId":"t"}}
ns.update({"jobs":{},"_submit_post":fake_post,"_api_headers":lambda p:{},"_wiro_headers":lambda:{},
 "_beatapi_media_url":lambda v,k: v if v.startswith("https://") else f"https://m/{k}",
 "_submit_failed":lambda j,d:(_ for _ in ()).throw(AssertionError(d)),
 "UNIFICALLY_BASE":"https://u","SPICYAPI_BASE":"https://s","KIE_BASE":"https://k","HOTAPI_BASE":"https://h","WIRO_BASE":"https://w"})
for n in ("submit_unifically_job","submit_spicyapi_job","submit_kie_job","submit_hotapi_job","submit_wiro_job"): exec(source_of(n),ns)
def run(b,m,p):
    posts.clear(); ns[b]({"id":"j","model":m,"chain_index":0},{},p,"prompt"); return posts[-1]
out=run("submit_spicyapi_job","wan3_unc",ok("wan3_unc",aspect_ratio="auto",start_image_png_b64="a",controls={"audio":False,"prompt_expansion":True,"seed":1}))["input"]
check("aspect_ratio" not in out and out["generate_audio"] is False and out["enable_prompt_expansion"] and out["seed"]==1,f"wan3 {out}")
out=run("submit_spicyapi_job","wan26_unc",ok("wan26_unc",start_image_png_b64="a",controls={"negative_prompt":"x","shot_type":"multi","supplied_audio":"https://x/a.mp3"}))["input"]
check("generate_audio" not in out and "aspect_ratio" not in out and out["audio_url"] and out["shot_type"]=="multi",f"wan26 {out}")
out=run("submit_spicyapi_job","vidu_q3_unc",ok("vidu_q3_unc",resolution="480p",start_image_png_b64="a",controls={"movement":"small","audio":False}))["input"]
check(out["resolution"]=="540p" and out["movement_amplitude"]=="small" and "bgm" not in out,f"vidu {out}")
out=run("submit_spicyapi_job","seedance15pro_unc",ok("seedance15pro_unc",aspect_ratio="adaptive",start_image_png_b64="a",controls={"audio":False,"camera_fixed":True}))["input"]
check(out["aspect_ratio"]=="adaptive" and out["camera_fixed"] and out["generate_audio"] is False,f"s15 {out}")
out=run("submit_spicyapi_job","ltx23_unc",ok("ltx23_unc",start_image_png_b64="a",controls={"preset":"original","seed":3}))["input"]
check(out["preset"]=="original" and out["seed"]==3 and "generate_audio" not in out,f"ltx {out}")
out=run("submit_hotapi_job","minimax_h3_unc",ok("minimax_h3_unc",reference_video_urls=["https://x/a.mp4"],reference_video_seconds=600,controls={"seed":4}))
check(out["resolution"]=="768p" and out["seed"]==4 and out["reference_video_urls"],f"hot {out}")
out=run("submit_wiro_job","wan3pro_unc",ok("wan3pro_unc",resolution="1080p",aspect_ratio="adaptive",start_image_png_b64="a",end_image_png_b64="b"))
check(out["ratio"]=="adaptive" and out["inputImageLast"] and out["audioEnabled"]=="true",f"wiro {out}")
out=run("submit_kie_job","grok_unc",ok("grok_unc",duration_seconds=6,aspect_ratio="2:3"))["input"]
check(out["aspect_ratio"]=="2:3" and out["mode"]=="spicy" and out["duration"]=="6",f"kie {out}")
out=run("submit_unifically_job","grok15_unc",ok("grok15_unc",aspect_ratio="2:3",reference_image_urls=["https://x/1.png","https://x/2.png"],controls={"audio":False}))["input"]
check(out["audio"] is False and out["image_urls"]==["https://x/1.png","https://x/2.png"] and out["video_preset"]=="spicy",f"grok15 {out}")
check(app.aspects_for("kling4","4K")==app.KLING4_4K_ASPECTS and app.aspects_for("pixverse_v7",mode="text")==app.PIXVERSE_V7_ASPECTS,"shipped")
check("control_billing" not in source_of("public_job"),"billing leak")
if failures:
    print(f"FAIL ({len(failures)})"); [print(" -",x) for x in failures]; sys.exit(1)
print("PASS check_controls_video_uncensored")
