"""Image wave B full controls. Mocks only, no network or spend."""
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
        if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name:
            return ast.get_source_segment(SRC,n)
    raise AssertionError(name)
class HTTPException(Exception):
    def __init__(self,status_code=None,detail=None):
        self.status_code=status_code; self.detail=detail
posts=[]
ns=dict(vars(app)); ns.update({
 "HTTPException":HTTPException,"jobs":{},
 "_find_character":lambda u,i:{"images":[{"b64":"a"}]},
 "enforce_prompt_gate":lambda *a:None,
 "_api_headers":lambda p:{},"_wiro_headers":lambda:{},
 "_beatapi_media_url":lambda v,k:"https://m/"+v,
 "SPICYAPI_BASE":"https://s","WIRO_BASE":"https://w",
 "UNIFICALLY_BASE":"https://u","COMETAPI_BASE":"https://c",
 "VIDLAB_BASE":"https://v",
 "_submit_post":lambda j,u,h,p:(posts.append(p) or
   {"id":"t","task_id":"t","code":1,"result":"t",
    "data":{"id":"t","taskId":"t"}}),
})
for n in ("_image_params","_image_reference_cap","_image_character",
          "_image_character_prompt","_image_reference_count",
          "_image_controls","_submit_provider_image"):
    exec(source_of(n),ns)
LANES=("seedream55_unc seedream5pro_unc zimage_unc zimage_pro_unc "
 "krea2_verite longcat qwen_edit_unc midjourney_v7 midjourney_v82 "
 "midjourney_v81 midjourney_v61 midjourney_niji7 midjourney_niji8 "
 "qwen_image20 qwen_image20_pro qwen_image30 qwen_image30_pro "
 "wan27_image wan27_image_pro mai_image26 mai_image26_flash mai_image27 "
 "mai_image27_flash hunyuan_image35 grok_imagine_image "
 "grok_imagine_image20 grok_imagine_image20_quality grok_imagine15_edit "
 "grok_imagine_unc grok_imagine20_unc kling21_image kling3_image "
 "kling3_omni_image kling4_image kling_o1_image wan26_image "
 "zimage_turbo").split()
check(controls.validate_schema() and len(LANES)==37
      and set(LANES)<=set(controls.IMAGE_CONTROLS),"lanes")
# Pin updated Dec 22, 2026: VIDEO_CONTROLS grew by the three
# registry integration lanes; the image shelf is unchanged.
# Pin updated Dec 22, 2026 (defect-fix expansion): the eight
# expansion lanes grew VIDEO_CONTROLS again (106 -> 114).
# Pin updated Dec 22, 2026 (second defect-fix pass): the
# duplicate-label resolution removed two entries (114 -> 112);
# the image shelf is unchanged.
# Pin updated Dec 22, 2026 (catalog expansion wave 2): the
# sixteen fal image lanes grew IMAGE_CONTROLS (75 -> 91).
# Pin updated Dec 22, 2026 (catalog expansion wave 3):
# nine fal video lanes grew VIDEO_CONTROLS (118 -> 127);
# the image shelf is unchanged.
# Pin updated Dec 22, 2026 (HappyWan Spicy): the SpicyAPI
# lane grew VIDEO_CONTROLS (127 -> 128); the image shelf
# is unchanged.
# Pin updated Dec 29, 2026 (MAGI-2.5): the BeatAPI lane
# grew VIDEO_CONTROLS (128 -> 129); the image shelf is
# unchanged.
# Pin updated Dec 30, 2026 (Qwen Image 3.5): the fal lane
# grew IMAGE_CONTROLS (91 -> 92).
check(len(controls.VIDEO_CONTROLS)==129
      and len(controls.IMAGE_CONTROLS)==92,"prior lanes preserved")
check(set(pricing.IMAGE_LANES)<=set(controls.IMAGE_CONTROLS),"every shelf strict")
for lane in LANES:
    flat=repr(controls.public_image(lane))
    check(not any(x in flat for x in ("submit","builder","spicyapi","vidlab",
      "unifically","wiro","cometapi","raw_","billing","output_format",
      "enable_","prompt_extend","upsample","reference_mode")),f"leak {lane} {flat}")
L=pricing.IMAGE_LANES
check(L["seedream5pro_unc"]["endpoint"]==
      "bytedance/seedream-5.0-pro/text-to-image","dotted slug")
# MAI pair flipped back to VidLab 2026-12-18: the size
# keys are VidLab's tiers, the bare tier plus its six
# documented ratios per tier (see check_mai_image_flipback).
_MAI_KEYS={f"{t}{s}" for t in ("1K","2K")
           for s in ("","-16:9","-9:16","-4:3","-3:4","-3:2","-2:3")}
check(set(L["mai_image26"]["raw_cents"])==_MAI_KEYS
      and set(L["mai_image26_flash"]["raw_cents"])==_MAI_KEYS,
      "mai vidlab tier keys")
check("2K" not in L["grok_imagine_image"]["raw_cents"]
      and "1K-4:3" not in L["grok_imagine_image"]["raw_cents"],"grok fake out")
check("square-3:2" not in L["qwen_image20_pro"]["raw_cents"],"qwen invalid out")
check(L["grok_imagine_image20_quality"]["raw_cents"]["1.5K-auto"]==3.5
      and "1K-19.5:9" in L["grok_imagine_image20_quality"]["raw_cents"],"grok quality")
check("2K-auto" in L["kling3_image"]["raw_cents"]
      and "2K-21:9" in L["kling_o1_image"]["raw_cents"],"kling shapes")
check(L["kling4_image"]["raw_cents"]["product_long_2K"]==69.3
      and L["kling4_image"]["raw_cents"]["web_2K"]==47.88
      and "web_2K-16:9" not in L["kling4_image"]["raw_cents"],"long pages")
check("square-16:9" in L["wan26_image"]["raw_cents"]
      and "square-16:9" in L["zimage_turbo"]["raw_cents"],"flat shapes")
def bad(fn):
    try: fn()
    except HTTPException as e: return e.status_code in (400,404,422)
    return False
ctl=ns["_image_controls"]
check(bad(lambda:ns["_image_params"]({"prompt":"x"*801,"image_model":"qwen_image20"})),"800 cap")
check(ns["_image_params"]({"prompt":"x"*20000,"image_model":"hunyuan_image35"})[0],"20000 cap")
check(bad(lambda:ctl({"controls":{"count":2}},"qwen_image20","square")),"count held")
check(bad(lambda:ctl({"seed":1},"midjourney_v82","fast")),"comet seed held")
check(bad(lambda:ctl({"reference_count":1},"qwen_image30","1K")),"unpriced refs held")
check(bad(lambda:ctl({"reference_count":1},"grok_imagine_image","1K")),"grok refs held")
check(bad(lambda:ctl({"controls":{"width":512}},"zimage_unc","1024x1024")),"both sides")
check(bad(lambda:ctl({"controls":{"mode":"elements"},"reference_count":1},
                     "kling21_image","square")),"elements unpriced held")
check(bad(lambda:ctl({"controls":{"human_fidelity":.5},"reference_count":1},
                     "kling21_image","square")),"face portrait only")
check(bad(lambda:ctl({"reference_count":4},"kling4_image","product_short_1K")),"product cap")
check(bad(lambda:ctl({"reference_count":1},"kling4_image","web_1K")),"web role needed")
check(ctl({"seed":999999999},"longcat","1024x1024")=={"seed":999999999},"house seed")
# Exact money, customer at least 25 percent over whole job raw.
for lane,size,refs,picked in (
        ("zimage_unc","1024x1024",0,{"expand_prompt":True}),
        ("zimage_turbo","square",0,{"expand_prompt":True}),
        ("kling4_image","8K",10,{}),
        ("kling4_image","product_long_2K",3,{}),
        ("mai_image26","2K-16:9",0,{})):
    raw,debit=pricing.image_lane_price(lane,size,reference_count=refs,picked=picked)
    check(debit>=raw*1.25-1e-9 and pricing.image_lane_charge_cents(
        lane,size,reference_count=refs,picked=picked)>=raw*1.25-1e-9,f"profit {lane} {size}")
    check(pricing.image_lane_price(lane,size,owner=True,reference_count=refs,
                                   picked=picked)==(raw,raw),f"owner {lane}")
check(pricing.image_lane_price("zimage_unc","1024x1024",
      picked={"expand_prompt":True})[0]==1.33,"z variant")
check(abs(pricing.image_lane_price("zimage_turbo","square",
      picked={"expand_prompt":True})[0]-2.7)<1e-9,"turbo double")
check(abs(pricing.image_lane_price("kling4_image","2K",reference_count=2)[0]-5.544)<1e-9
      and pricing.image_lane_price("kling4_image","web_1K",reference_count=2)[0]==44.1,
      "kling surcharge scope")
def run(lane,size,controls_=None,refs=None,source=None):
    posts.clear()
    job={"id":"j","image_model":lane,"image_size":size,"controls":controls_ or {}}
    ns["_submit_provider_image"](job,"prompt",source_image=source,
                                 reference_images=refs)
    return posts[-1]
out=run("mai_image26","2K-16:9",{})
check(out=={"model":"mai-image-2.6","input":{"prompt":"prompt","n":1,
      "resolution":"2k","aspect_ratio":"16:9"}},f"mai vidlab {out}")
out=run("mai_image26_flash","1K",{})
check(out=={"model":"mai-image-2.6-flash","input":{"prompt":"prompt",
      "n":1,"resolution":"1k"}},f"mai flash vidlab {out}")
out=run("zimage_pro_unc","1024x1024",
        {"width":1728,"height":2560,"expand_prompt":True,"seed":4217})["input"]
check(out["width"]==1728 and out["height"]==2560 and out["seed"]==4217
      and out["enable_prompt_expansion"] is True,f"z {out}")
out=run("seedream5pro_unc","2K-21:9",
        {"thinking":False,"file_format":"png"})["input"]
check(out["enable_thinking"] is False and out["output_format"]=="png"
      and out["resolution"]=="2k",f"seedream {out}")
check(run("seedream55_unc","2K")=={"prompt":"prompt","resolution":"2k",
      "aspectRatio":"auto"},"wiro auto")
out=run("midjourney_v7","turbo-follow",{"seed":7},["a"])["input"]
check(out=={"prompt":"prompt","images":["https://m/a"],"quality":"turbo",
      "seed":7},f"mj7 {out}")
out=run("grok_imagine15_edit","match-16:9",{},["a","b"])["input"]
check(out["n"]==1 and len(out["images"])==2
      and out["aspect_ratio"]=="16:9" and "resolution" not in out,f"edit {out}")
out=run("kling21_image","square",
        {"mode":"portrait","fidelity":.5,"human_fidelity":.8},["a"])["input"]
check(out["human_fidelity"]==.8 and out["image_url"]=="https://m/a",f"portrait {out}")
out=run("kling4_image","product_medium_2K",{},["a","b"])["input"]
check(out["mode"]=="product_page" and out["page_length"]=="medium"
      and out["resolution"]=="2k" and out["aspect_ratio"]=="auto"
      and len(out["image_urls"])==2,f"product {out}")
out=run("kling4_image","web_1K",{"picture_use":"both"},["a","b"])["input"]
check(out["style_image_url"]=="https://m/a"
      and out["subject_image_url"]=="https://m/b"
      and "image_urls" not in out and "picture_use" not in out,f"web {out}")
out=run("wan26_image","square-16:9",
        {"negative_prompt":"x","expand_prompt":False,"seed":2},["a"])["input"]
check(out["prompt_extend"] is False and out["seed"]==2
      and out["image_urls"]==["https://m/a"],f"wan {out}")
out=run("grok_imagine_image","1K-3:2",{"expand_prompt":False})["input"]
check(out["upsample_prompt"] is False and "resolution" not in out,f"grok {out}")
out=run("qwen_edit_unc","match",{"seed":3},source="a")["input"]
check(out["seed"]==3 and out["image_url"]=="https://m/a",f"qwen edit {out}")
check("picked=picked_controls" in SRC and "body.reference_images = imageRefDataUrls" in SRC,
      "quote create studio seams")
check("image_raw_cents" not in source_of("public_job"),"job leak")
if failures:
    print(f"FAIL ({len(failures)})"); [print(" -",x) for x in failures]; sys.exit(1)
print("PASS check_controls_images_b")
