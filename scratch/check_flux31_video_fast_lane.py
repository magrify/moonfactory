"""FLUX 3.1 Video Fast lane (2026-12-11 frontier auto-wire).
fal's own pages, read 2026-12-11: fast text/image
$0.10/$0.20/$0.26/$0.39, reference $0.11/$0.21/$0.28/$0.42 per
output second at 720p/1080p/1440p/2160p (LIST, not the launch
promotions); one rate row per lane, so the worst-case reference
row is carried. 5-20 whole seconds, 1-8 references total, sound
always on, no seed/negative/end frame. PAYLOAD-UNVERIFIED; no
proof job (MODAL SPEND: NONE AUTHORIZED).
No network. Run: modal-venv python scratch/check_flux31_video_fast_lane.py
"""
import ast, sys, urllib
from pathlib import Path
from types import SimpleNamespace
ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))
import app, pricing  # noqa
failures = []
def check(c, m):
    if not c: failures.append(m)
SRC = (ROOT / "platform" / "app.py").read_text(); TREE = ast.parse(SRC)
def func_src(n):
    for x in ast.walk(TREE):
        if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef)) and x.name == n:
            return ast.get_source_segment(SRC, x) or ""
    return ""
def literal_assign(n):
    for x in ast.walk(TREE):
        if isinstance(x, ast.Assign) and any(isinstance(t, ast.Name) and t.id == n for t in x.targets):
            return ast.literal_eval(x.value)
mid = "flux31_video_fast"
rates_exp = {"720p": 11.0, "1080p": 21.0, "2K": 28.0, "4K": 42.0}
costs = {"720p": 11.01, "1080p": 21.01, "2K": 28.01, "4K": 42.01}
sells = {"720p": 13.875, "1080p": 26.375, "2K": 35.125, "4K": 52.625}
check(pricing.PROVIDER_RATES_CENTS_PER_SECOND.get(mid) == rates_exp, "rates drifted")
check(pricing.MODEL_RESOLUTIONS.get(mid) == ("720p","1080p","2K","4K"), "resolutions")
check(app.MODEL_PROVIDER.get(mid) == "fal", "provider")
rates = {mid: rates_exp}
check(app.offered_resolutions(mid, rates) == ["720p","1080p","2K","4K"], "offered")
e = next((m for m in app.MODELS if m["id"] == mid), None)
check(e and e["label"] == "FLUX 3.1 Video Fast" and e["paid_only"] is True, "picker")
check(mid in app.PER_SECOND_MODELS, "per-second")
check(app.MODEL_DURATION_BOUNDS.get(mid) == (5,20), "bounds")
check(app.native_lengths(mid) == list(range(5,21)), "lengths")
check(app.ref_caps_for(mid) == (8,8,8) and app.MODEL_REF_TOTAL_CAPS.get(mid) == 8, "caps")
au = app.LANE_AUDIO.get(mid) or {}
check(au.get("native_speech") is True and au.get("native_audio") is True, "audio")
check(app.offered_resolutions(mid, pricing.PROVIDER_RATES_CENTS_PER_SECOND) == ["720p", "1080p", "2K", "4K"] and "MODEL_OPTS" not in SRC, "config size menu")
for res in rates_exp:
    lane = pricing.frontier_lane(mid, res, rates)
    check(lane["cost_cents_per_second"] == costs[res], f"{res} cost {lane}")
    check(lane["sell_cents_per_second"] == sells[res], f"{res} sell {lane}")
    check(lane["can_undercut"] is None, f"{res} invented Higgsfield")
    check(pricing.frontier_lane(mid, res, rates, owner=True)["sell_cents_per_second"] == costs[res], f"{res} owner")
# Shelf pin updated Dec 22, 2026: three registry integration lanes (LTX 2.3, FramePack, Mischief 1) joined; was 109.
# Shelf pin updated Dec 22, 2026 (second defect-fix pass): duplicate-label resolution removed grok_imagine and gemini_omni_flash as lanes; was 120.
check(len(app.MODELS) == 135, "shelf 135 (MAGI-2.5 added 2026-12-29; was 134 after HappyWan Spicy added 2026-12-22; was 133 after catalog expansion wave 3 added nine fal video lanes; was 124)")
est = pricing.per_second_estimate(mid, "720p", 10, 0.0)
check(round(est["raw_cost_cents"],2) == 110.1 and est["balance_debit_cents"] == 139, f"estimate {est}")
for mode, ep in (("text","blackforestlabs/flux-3.1/fast/text-to-video"),
                 ("image","blackforestlabs/flux-3.1/fast/image-to-video"),
                 ("reference","blackforestlabs/flux-3.1/fast/reference-to-video")):
    check(app.fal_endpoint_for(mid, mode, "720p") == ep, f"{mode} endpoint")
cap = {}
class R:
    status_code=200; text=""
    def json(self): return {"request_id":"p1","status_url":"s","response_url":"r"}
ns = {"FAL_BASE":"https://queue.fal.run","FAL_ENDPOINTS":literal_assign("FAL_ENDPOINTS"),
 "jobs":{}, "controls": app.controls,
    "apply_video_controls": app.apply_video_controls,"_fal_headers":lambda:{},"_fal_token":lambda i:"t",
 "_submit_failed":lambda j,m:(_ for _ in ()).throw(RuntimeError(m)),"urllib":urllib,
 "requests":SimpleNamespace(post=lambda url,headers=None,json=None,timeout=None: cap.update(url=url,json=json) or R())}
exec(func_src("fal_endpoint_for"), ns); exec(func_src("submit_fal_job"), ns)
BASE={"duration":10,"resolution":"2K","aspect_ratio":"16:9","mode":"text","start_image":None,
 "end_image":None,"reference_image_urls":[],"reference_video_urls":[],"reference_audio_urls":[]}
def drive(body=None,**o):
    p=dict(BASE); p.update(o)
    ns["submit_fal_job"]({"id":"pin","model":mid,"status":"queued"}, body or {}, p, "prompt", "https://example.test")
    return cap["json"]
p=drive({"seed":42})
check(p=={"prompt":"prompt","resolution":"1440p","aspect_ratio":"16:9","duration":10}, f"text payload {p}")
p=drive(mode="image",start_image="aGVsbG8=",resolution="4K")
check(p["resolution"]=="2160p" and p["image_url"].startswith("data:image/png;base64,") and "seed" not in p, "image payload")
p=drive(mode="reference",reference_image_urls=["https://x/i.png"],reference_video_urls=["https://x/v.mp4"],reference_audio_urls=["https://x/a.mp3"])
check(p["image_urls"]==["https://x/i.png"] and p["video_urls"]==["https://x/v.mp4"] and p["audio_urls"]==["https://x/a.mp3"], "ref payload")
src=func_src("submit_fal_job")
check('elif model == "flux31_video_fast":' in src and "PAYLOAD-UNVERIFIED" in src, "branch mark")
check('model in ("flux31_video", "flux31_video_fast") and end_image' in SRC, "end frame refused")
check("negative" not in p and "generate_audio" not in p and "seed" not in p, "no negative/audio/seed")
if failures:
    print("FAIL check_flux31_video_fast_lane"); [print(" -",f) for f in failures]; sys.exit(1)
print("PASS check_flux31_video_fast_lane")
