"""Image wave A full controls. Mocks only, no network or spend."""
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
posts=[]; direct=[]
class Resp:
    status_code=200
    def json(self): return {"status_url":"s","response_url":"r","data":{"task_id":"t"}}
def request_post(url,headers=None,json=None,timeout=None,**kw):
    direct.append((url,json)); return Resp()
ns=dict(vars(app)); ns.update({
 "HTTPException":HTTPException,"jobs":{},
 "requests":SimpleNamespace(post=request_post),
 "_find_character":lambda u,i:{"images":[{"b64":"a"},{"b64":"b"}]},
 "enforce_prompt_gate":lambda *a:None,
 "_fal_headers":lambda:{},"_beatapi_headers":lambda:{},
 "_api_headers":lambda p:{},"_wiro_headers":lambda:{},
 "_beatapi_media_url":lambda v,k:"https://m/"+v,
 "SPICYAPI_BASE":"https://s","WIRO_BASE":"https://w",
 "UNIFICALLY_BASE":"https://u","COMETAPI_BASE":"https://c",
 "_submit_post":lambda j,u,h,p:(posts.append(p) or
   {"id":"t","task_id":"t","request_id":"t","status_url":"s",
    "data":{"id":"t","taskId":"t"}}),
})
for n in ("_image_params","_image_reference_cap","_image_character",
          # Dec 22, 2026: the parity Characters work routes the
          # reference count through _extra_characters; extract
          # it beside the functions that call it.
          "_extra_characters",
          "_image_character_prompt","_image_reference_count",
          "_image_controls","_submit_provider_image"):
    exec(source_of(n),ns)
LANES=("nano_banana_21 nano_banana_3 nano_banana_pro nano_banana_2 "
 "gpt_image_26 gpt_image_26_sunburst soul2 nano_banana nano_banana2_lite "
 "seedream55 seedream5pro seedream50_lite seedream50_flash seedream45 "
 "seedream40 gpt_image2 gpt_image25_flare gpt_image25_sunburst flux2_pro "
 "flux2_flex flux2_max flux3_image flux31_image flux31_image_fast "
 "flux3_klein flux_kontext_pro flux3_klein_base flux2_klein9b "
 "flux2_klein4b flux1_schnell stock sdxl_ovh ugc_image1 house").split()
check(controls.validate_schema() and len(LANES)==34
      and set(LANES)<=set(controls.IMAGE_CONTROLS),"lanes")
# Pin updated Dec 22, 2026: the registry integration lanes
# added three video control entries (103 -> 106).
# Pin updated Dec 22, 2026 (defect-fix expansion): the eight
# expansion lanes added eight more (106 -> 114).
# Pin updated Dec 22, 2026 (second defect-fix pass): the
# duplicate-label resolution removed two entries (114 -> 112).
# Pin updated Dec 22, 2026 (catalog expansion): six VidLab
# lanes added six more (112 -> 118).
# Pin updated Dec 22, 2026 (catalog expansion wave 3):
# nine fal video lanes added nine more (118 -> 127).
# Pin updated Dec 22, 2026 (HappyWan Spicy): the SpicyAPI
# lane added one more (127 -> 128).
# Pin updated Dec 29, 2026 (MAGI-2.5): the BeatAPI lane
# added one more (128 -> 129).
check(len(controls.VIDEO_CONTROLS)==129,"video lanes preserved")
for lane in LANES:
    flat=repr(controls.public_image(lane))
    check(not any(x in flat for x in ("submit","builder","beatapi","vidlab",
      "unifically","higgsfield","cloudflare","ovhcloud","raw_","billing",
      "output_format","enable_prompt","extra")),f"leak {lane} {flat}")
# Documented slugs and repairs.
check([pricing.IMAGE_LANES[x]["endpoint"] for x in
       ("nano_banana_21","nano_banana_2","nano_banana","seedream55")]
      ==["nano-banana-2.1","nano-banana-2","nano-banana","seedream-5.5"],"slugs")
check("1K-2:1" not in pricing.IMAGE_LANES["seedream55"]["raw_cents"]
      and "1K-auto" in pricing.IMAGE_LANES["seedream55"]["raw_cents"],"seedream shapes")
check({"2K","3K","4K"}<=set(pricing.IMAGE_LANES["seedream50_lite"]["raw_cents"])
      and pricing.IMAGE_LANES["seedream50_lite"]["raw_cents"]["4K"]==3.0,"lite")
check(set(pricing.IMAGE_LANES["seedream45"]["raw_cents"])=={"2K","4K"},"45 no fake aspect")
check("1K-5:7" in pricing.IMAGE_LANES["flux31_image"]["raw_cents"]
      and "1K-auto" in pricing.IMAGE_LANES["flux31_image_fast"]["raw_cents"],"flux shapes")
check(ns["_image_params"]({"prompt":"x"*20000,"image_model":"gpt_image2"})[0],"prompt cap")
def bad(fn):
    try: fn()
    except HTTPException as e: return e.status_code in (400,404,422)
    return False
check(bad(lambda:ns["_image_params"]({"prompt":"x"*5001,"image_model":"nano_banana_21"})),"prompt refusal")
ctl=ns["_image_controls"]
check(ctl({"controls":{"file_format":"jpeg"},"reference_count":14},
          "nano_banana_21","1K-auto")=={"file_format":"jpeg"},"nano ctl")
check(bad(lambda:ctl({"reference_count":15},"nano_banana_21","1K")),"cap")
check(bad(lambda:ctl({"seed":1},"nano_banana_3","1K")),"held seed")
check(bad(lambda:ctl({"controls":{"count":2}},"gpt_image2","1K")),"count held")
check(bad(lambda:ctl({},"nano_banana_pro","1K-follow")),"follow needs picture")
check(bad(lambda:ctl({"controls":{"mode":"edit"}},"ugc_image1","square")),"ugc edit needs picture")
check(bad(lambda:ctl({"controls":{"negative_prompt":"x","guidance":1}},
                     "flux3_klein_base","1MP")),"guidance conflict")
check(ctl({"seed":999999999},"house","9:16")=={"seed":999999999},"house seed")
# The character count example rides gpt_image25_flare
# since 2026-12-22: gpt_image2's wired ToAPIs route
# takes no pictures, so its registry entry declares no
# references and the count read refuses there by design.
check(ns["_image_reference_count"]({"character_id":"c","reference_images":["x"]},
                                   "gpt_image25_flare",{"id":"u"})==3,"character count")
# Exact money. Customer at least 25 percent over raw, owner raw
# figure before the whole cent balance rounding already in use.
for lane,size,refs in (("seedream55","2K-auto",10),("flux3_klein","4MP-16:9",4),
                       ("flux3_klein_base","4MP",4),("seedream50_lite","2K",0)):
    raw,debit=pricing.image_lane_price(lane,size,reference_count=refs)
    check(debit>=raw*1.25-1e-9 and pricing.image_lane_charge_cents(
        lane,size,reference_count=refs)>=raw*1.25-1e-9,f"profit {lane}")
    check(pricing.image_lane_price(lane,size,owner=True,reference_count=refs)==(raw,raw),f"owner {lane}")
check(abs(pricing.image_lane_price("seedream55","1K",reference_count=2)[0]-2.63)<1e-9,"surcharge")
check(pricing.image_lane_price("flux3_klein","1MP")[0]==0.81
      and pricing.image_lane_price("flux3_klein","1MP",reference_count=1)[0]==1.07,"klein rates")
def run(lane,size,controls_=None,refs=None):
    posts.clear(); direct.clear()
    job={"id":"j","image_model":lane,"image_size":size,"controls":controls_ or {}}
    ns["_submit_provider_image"](job,"prompt",reference_images=refs)
    return posts[-1] if posts else direct[-1][1]
out=run("nano_banana_21","1K-auto",{"file_format":"png"},["a","b"])
check(out=={"model":"nano-banana-2.1","prompt":"prompt","resolution":"1K",
 "aspect_ratio":"auto","images":["https://m/a","https://m/b"],
 "output_format":"png"},f"beat {out}")
out=run("flux31_image","1K-5:7",{"file_format":"jpeg","improve_prompt":True})
check(out=={"prompt":"prompt","resolution":"1k","aspect_ratio":"5:7",
 "output_format":"jpeg","enable_prompt_expansion":True},f"fal {out}")
out=run("ugc_image1","square-follow",{"mode":"edit"},["a"])["input"]
check(out=={"prompt":"prompt","images":["https://m/a"],"extra":{"mode":"edit"}},f"ugc {out}")
out=run("flux2_pro","1MP-16:9",{"seed":7},["a"])["input"]
check(out["n"]==1 and out["seed"]==7 and out["images"]==["https://m/a"],f"vidlab {out}")
out=run("seedream45","2K",{"file_format":"jpg"},["a"])["input"]
check("aspect_ratio" not in out and out["image_urls"]==["https://m/a"]
      and out["output_format"]=="jpg",f"ua {out}")
out=run("flux3_klein_base","1MP-16:9",
        {"negative_prompt":"x","steps":50,"guidance":3.5,"seed":2},["a"])["input"]
check(out["steps"]==50 and out["guidance"]==3.5 and out["seed"]==2,f"base {out}")
out=run("soul2","720p-16:9",{"seed":1000000,"improve_prompt":True})
check(out["seed"]==1000000 and out["enhance_prompt"] is True and out["batch_size"]==1,f"soul {out}")
check('form["seed"]' in SRC and '"negative_prompt": (job.get("controls")' in SRC,"free builders")
check("body.reference_count = imageRefDataUrls.length" in SRC
      and "body.reference_images = imageRefDataUrls" in SRC,"studio refs")
check("picked_controls" in source_of("create_image_core")
      and "not picked_controls" in source_of("create_image_core"),"stock no silent fallback")
check("image_raw_cents" not in source_of("public_job"),"job leak")
if failures:
    print(f"FAIL ({len(failures)})"); [print(" -",x) for x in failures]; sys.exit(1)
print("PASS check_controls_images_a")
