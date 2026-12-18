"""Video wave C full controls. Mocks only, no network or spend."""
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
LANES="hailuo23 minimax_h3 luma_ray32 ltx25 ltx25_fast happyhorse pika22 vidu_q2 vidu_q3 vidu_q4 pixverse_v6 runway_gen45 vidlab15 vidlab2 vidra3 hailuo23_fast minimax_h3_max vidu_q3_pro vidu_q3_turbo vidu_q3_mix skyreels_v4_fast skyreels_v4_std pixverse_v6_max hailuo20 h3_lite h3_fast h3_max_turbo happyhorse10 magi2".split()
check(controls.validate_schema() is True and len(LANES)==29 and all(m in controls.VIDEO_CONTROLS for m in LANES),"lanes")
for lane in LANES:
    flat=repr(controls.public_video(lane))
    check(not any(x in flat for x in ("submit","builder","unifically","spicyapi","vidlab","novita","kie","raw_","billing")),f"leak {lane}")
check(app.prompt_max_chars("runway_gen45")==1000 and app.prompt_max_chars("pixverse_v6")==5000,"caps")
check(app.offered_resolutions("runway_gen45",pricing.PROVIDER_RATES_CENTS_PER_SECOND)==["720p"],"runway size")
check(app.offered_resolutions("luma_ray32",pricing.PROVIDER_RATES_CENTS_PER_SECOND)==["720p","1080p"],"luma unrechecked tier held")
check("2K" in app.offered_resolutions("vidra3",pricing.PROVIDER_RATES_CENTS_PER_SECOND),"vidra 2K")
check(bad("hailuo23",duration_seconds=6),"hailuo text")
check(ok("hailuo23",duration_seconds=6,resolution="1080p",start_image_png_b64="a")["aspect_ratio"]=="auto","hailuo 1080")
check(bad("hailuo23",duration_seconds=10,resolution="1080p",start_image_png_b64="a"),"hailuo guard")
check(ok("luma_ray32",aspect_ratio="21:9",controls={"loop":True})["controls"]["loop"],"luma loop")
check(bad("luma_ray32",duration_seconds=10,controls={"loop":True}),"loop guard")
check(bad("luma_ray32",duration_seconds=10,start_image_png_b64="a"),"luma image 10")
check(bad("luma_ray32",seed=1),"luma seed")
check(ok("ltx25",duration_seconds=7,resolution="2K",start_image_png_b64="a",end_image_png_b64="b",controls={"seed":2})["aspect_ratio"]=="auto","ltx")
check(ok("ltx25_fast",duration_seconds=10,resolution="2K",controls={"audio":False,"fps":48,"camera_motion":"static"})["controls"]["fps"]==48,"ltx fast")
check(bad("ltx25_fast",duration_seconds=12,resolution="2K"),"ltx tier")
check(bad("ltx25_fast",duration_seconds=12,controls={"fps":50}),"fps guard")
check(bad("happyhorse",reference_image_urls=["https://x/a.png"]),"horse refs held")
check(bad("pika22",start_image_png_b64="a",end_image_png_b64="b"),"pika end")
check(app.ref_caps_for("vidu_q2")==(0,0,0) and pricing.flat_clip_cost_cents("vidu_q2","720p")==30.0,"q2 priced per video")
check(ok("vidu_q3",resolution="1080p",aspect_ratio="4:3",controls={"seed":1}),"q3")
check(ok("vidu_q4",duration_seconds=16,resolution="2K",reference_image_urls=["https://x/a.png"]*15,reference_audio_urls=["https://x/a.mp3"]*3,controls={"video_format":"h265_pro"})["controls"]["enhance_prompt"],"q4 high")
check(bad("vidu_q4",reference_image_urls=["https://x/a.png"]*5),"q4 lower refs")
check(bad("vidu_q4",duration_seconds=16,start_image_png_b64="a"),"q4 lower length")
check(ok("pixverse_v6",resolution="360p",controls={"audio":False,"negative_prompt":"no text","seed":1}),"pix")
check(bad("pixverse_v6",duration_seconds=10,start_image_png_b64="a",end_image_png_b64="b"),"pix end")
check(bad("pixverse_v6_max",start_image_png_b64="a",end_image_png_b64="b"),"max end")
check(bad("runway_gen45",aspect_ratio="1:1"),"runway text square")
check(ok("runway_gen45",aspect_ratio="21:9",start_image_png_b64="a",controls={"seed":3}),"runway image")
check(ok("vidlab15",duration_seconds=10,reference_image_urls=["https://x/a.png"]*15,controls={"accent":"Texan"}),"vidlab15")
check(bad("vidlab15",duration_seconds=10,speech_script=" ".join(["word"]*26)),"script")
check(ok("vidlab2",aspect_ratio="adaptive",controls={"audio":False,"seed":1}),"vidlab2")
check(ok("vidra3",resolution="2K",aspect_ratio="adaptive",controls={"audio":False}),"vidra")
check(bad("hailuo23_fast",duration_seconds=6,start_image_png_b64="a",end_image_png_b64="b"),"fast end")
check(ok("minimax_h3_max",reference_image_urls=["https://x/a.png"]*2,reference_video_urls=["https://x/a.mp4"],reference_video_seconds=5,controls={"seed":4294967295,"prompt_expansion":"quality"}),"h3 max lower")
check(bad("minimax_h3_max",reference_image_urls=["https://x/a.png"]*3),"extra image unpriced")
check(bad("minimax_h3_max",resolution="1080p",aspect_ratio="21:9"),"h3 max 1080 shape")
check(ok("vidu_q3_mix",reference_image_urls=["https://x/a.png"]*7,controls={"seed":1}),"mix")
check(bad("vidu_q3_mix",start_image_png_b64="a"),"mix start")
check(ok("h3_lite",aspect_ratio="auto",reference_image_urls=["https://x/a.png"]*5,reference_video_urls=["https://x/a.mp4"]*3,reference_video_seconds=15),"lite")
check(ok("h3_fast",reference_image_urls=["https://x/a.png"]*9,reference_audio_urls=["https://x/a.mp3"]*3,controls={"seed":1}),"h3 fast")
check(ok("h3_max_turbo",aspect_ratio="21:9",controls={"prompt_expansion":"balanced"}),"turbo")
check(ok("happyhorse10",aspect_ratio="4:3",reference_image_urls=["https://x/a.png"]*9,controls={"seed":1}),"horse10")
check(bad("happyhorse10",start_image_png_b64="a",end_image_png_b64="b"),"horse10 end")
check(bad("happyhorse",resolution="1080p"),"horse size held")
check(bad("vidu_q4",resolution="2K",reference_audio_urls=["https://x/a.mp3"]),"q4 audio alone")
check(bad("vidu_q4",aspect_ratio="4:3",reference_image_urls=["https://x/a.png"]),"q4 lower shape")
check(ok("minimax_h3_max",resolution="1080p",aspect_ratio="1:1",start_image_png_b64="a")["aspect_ratio"]=="1:1","h3 max image shape")
check(app.VIDEO_RESOLUTION_LABELS["hailuo23"]["720p"]=="768p" and app.VIDEO_RESOLUTION_LABELS["pixverse_v6"]["480p"]=="540p" and app.VIDEO_RESOLUTION_LABELS["ltx25_fast"]["2K"]=="1440p","real labels")
check("m !== 'magi2'" in SRC and "want.model !== 'magi2'" in SRC,"magi one refs ui")
check(app.ref_caps_for("minimax_h3")==(9,3,3) and app.ref_caps_for("magi2")==(10,5,5),"frame caps")
def est(m,r,out,ref=0,mode="text",ctl=None,owner=False):
    return pricing.per_second_estimate(m,r,out,ref,mode=mode,controls=ctl or {},segments=[out],owner=owner)
for m,r,ctl in [("pixverse_v6","360p",{"audio":False}),("pixverse_v6","1080p",{"audio":False}),("pixverse_v6_max","720p",{"audio":False})]:
    e=est(m,r,5,ctl=ctl); check(e["sell_cents_per_second"]>=(e["raw_cost_cents"]/5)*1.25 and e["balance_debit_cents"]>e["raw_cost_cents"],f"silent {m} {e}")
check(pricing.PROVIDER_RATES_CENTS_PER_SECOND["vidlab15"]["720p"]==4.0,"vidlab15 cost")
e=est("vidlab15","720p",10); check(e["balance_debit_cents"]>e["raw_cost_cents"],"vidlab15 profit")
e=est("vidra3","2K",10,ref=5,mode="reference"); check(e["control_billing"]["raw_first_output_cents_per_second"]==82 and e["control_billing"]["raw_input_cents_per_second"]==82 and e["balance_debit_cents"]>e["raw_cost_cents"]*1.25,f"vidra billing {e}")
check(est("pixverse_v6","720p",5,ctl={"audio":False},owner=True)["balance_debit_cents"]==21,"owner raw")
posts=[]
def fake_post(job,url,headers,payload): posts.append(payload); return {"id":"t","task_id":"t","data":{"id":"t","taskId":"t"}}
class Resp:
    status_code=200; text=""
    def json(self): return {"data":{"id":"t"},"id":"t"}
ns.update({"jobs":{},"_submit_post":fake_post,"_api_headers":lambda p:{},
 "_beatapi_media_url":lambda v,k: v if v.startswith("https://") else f"https://m/{k}",
 "_submit_failed":lambda j,d:(_ for _ in ()).throw(AssertionError(d)),
 "requests":SimpleNamespace(post=lambda *a,**k:(posts.append(k["json"]),Resp())[1]),
 "UNIFICALLY_BASE":"https://u","SPICYAPI_BASE":"https://s","KIE_BASE":"https://k","NOVITA_BASE":"https://n","RUNWAY_BASE":"https://r","VIDLAB_BASE":"https://v","FAL_BASE":"https://f",
 "_fal_headers":lambda:{},"_fal_token":lambda x:"t","_data_uri":lambda v:f"data:{v}"})
# fal webhook token helper may be nested in app namespace already
for n in ("submit_unifically_job","submit_spicyapi_job","submit_kie_job","submit_novita_job","submit_runway_job","submit_vidlab_job","submit_fal_job"): exec(source_of(n),ns)
def run(b,m,p,*extra):
    posts.clear(); ns[b]({"id":"j","model":m,"chain_index":0},{},p,"prompt",*extra); return posts[-1]
out=run("submit_kie_job","hailuo23",ok("hailuo23",duration_seconds=6,resolution="1080p",start_image_png_b64="a"))
check(out["model"]=="hailuo/2-3-image-to-video-standard" and out["input"]["resolution"]=="1080P" and "aspect_ratio" not in out["input"],f"kie hailuo {out}")
out=run("submit_kie_job","vidu_q4",ok("vidu_q4",reference_image_urls=["https://x/a.png"],controls={"audio":False}))["input"]
check(out["reference_image_urls"] and out["audio"] is False,f"kie q4 {out}")
out=run("submit_unifically_job","vidu_q4",ok("vidu_q4",duration_seconds=16,resolution="2K",reference_image_urls=["https://x/a.png"],reference_audio_urls=["https://x/a.mp3"],controls={"video_format":"h265"}))["input"]
check(out["reference_audio_urls"] and out["video_format"]=="h265" and out["enhance_prompt"],f"q4 {out}")
out=run("submit_unifically_job","h3_fast",ok("h3_fast",aspect_ratio="21:9",controls={"seed":9}))["input"]
check(out["aspect_ratio"]=="21:9" and out["seed"]==9,f"h3 {out}")
out=run("submit_unifically_job","hailuo20",ok("hailuo20",duration_seconds=6,start_image_png_b64="a",end_image_png_b64="b"))["input"]
check(out["start_frame_url"] and out["end_frame_url"] and out["prompt_optimizer"] and "aspect_ratio" not in out,f"h20 {out}")
out=run("submit_spicyapi_job","ltx25",ok("ltx25",duration_seconds=7,resolution="2K",start_image_png_b64="a",end_image_png_b64="b",controls={"seed":2}))["input"]
check(out["resolution"]=="2k" and out["last_image_url"] and out["seed"]==2 and "aspect_ratio" not in out,f"ltx {out}")
out=run("submit_novita_job","vidu_q3",ok("vidu_q3",resolution="1080p",controls={"seed":4}))
check(out["resolution"]=="1080p" and out["seed"]==4,f"novita {out}")
out=run("submit_runway_job","runway_gen45",ok("runway_gen45",aspect_ratio="21:9",start_image_png_b64="a",controls={"seed":3}))
check(out["ratio"]=="1584:672" and out["seed"]==3,f"runway {out}")
out=run("submit_vidlab_job","vidra3",ok("vidra3",resolution="2K",reference_video_urls=["https://x/a.mp4"],reference_video_seconds=5,controls={"audio":False}))["input"]
check(out["resolution"]=="2k" and out["image_mode"]=="reference" and out["extra"]["video_seconds"]==5 and out["generate_audio"] is False,f"vidra {out}")
out=run("submit_vidlab_job","pixverse_v6",ok("pixverse_v6",resolution="480p",controls={"audio":False,"negative_prompt":"no text"}))["input"]
check(out["resolution"]=="540p" and out["generate_audio"] is False and out["negative_prompt"],f"pix {out}")
out=run("submit_fal_job","luma_ray32",ok("luma_ray32",start_image_png_b64="a",end_image_png_b64="b"),"https://base")
check(out["duration"]=="5s" and out["end_image_url"] and "seed" not in out,f"luma {out}")
out=run("submit_fal_job","ltx25_fast",ok("ltx25_fast",duration_seconds=10,resolution="2K",controls={"fps":48,"camera_motion":"static","audio":False}),"https://base")
check(out["resolution"]=="1440p" and out["fps"]==48 and out["generate_audio"] is False,f"ltx fast {out}")
check(app.aspects_for("kling4","4K")==app.KLING4_4K_ASPECTS and app.aspects_for("pixverse_v7",mode="text")==app.PIXVERSE_V7_ASPECTS,"shipped")
check("control_billing" not in source_of("public_job"),"billing leak")
if failures:
    print(f"FAIL ({len(failures)})"); [print(" -",x) for x in failures]; sys.exit(1)
print("PASS check_controls_video_c")
