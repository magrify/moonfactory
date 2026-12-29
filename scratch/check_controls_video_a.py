"""Video wave A full controls. Mocks only, no network or spend."""
import ast
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))
import app  # noqa: E402
import controls  # noqa: E402
import pricing  # noqa: E402

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)


SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)


def source_of(name):
    for node in ast.walk(TREE):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return ast.get_source_segment(SRC, node)
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == name
                for t in node.targets):
            return ast.get_source_segment(SRC, node)
    raise AssertionError(name)


class HTTPException(Exception):
    def __init__(self, status_code=None, detail=None):
        self.status_code = status_code
        self.detail = detail


ns = dict(vars(app))
ns["HTTPException"] = HTTPException
for name in ("_api_job_params", "FRAMEHUSH_VIDEO_MODELS",
             "UNIFICALLY_VIDEO_MODELS"):
    exec(source_of(name), ns)
params = ns["_api_job_params"]


def ok(model, **body):
    body.setdefault("duration_seconds", 5)
    body.setdefault("resolution", "720p")
    return params(body, model)


def bad(model, **body):
    try:
        ok(model, **body)
    except HTTPException as exc:
        return exc.status_code == 422
    return False


# Schema, public allowlist and every migrated API lane.
check(controls.validate_schema() is True, "schema")
# Pin updated Dec 22, 2026: the registry integration lanes
# (LTX 2.3, FramePack, Mischief 1) carry their own entries.
# Pin updated Dec 22, 2026 (second defect-fix pass): the
# duplicate-label resolution removed the grok_imagine and
# gemini_omni_flash entries (114 -> 112).
# Pin updated Dec 22, 2026 (catalog expansion): six
# VidLab lanes joined VIDEO_CONTROLS (112 -> 118).
# Pin updated Dec 22, 2026 (catalog expansion wave 3):
# nine fal video lanes joined VIDEO_CONTROLS (118 -> 127).
# Pin updated Dec 22, 2026 (HappyWan Spicy): the SpicyAPI
# lane joined VIDEO_CONTROLS (127 -> 128).
# Pin updated Dec 29, 2026 (MAGI-2.5): the BeatAPI lane
# joined VIDEO_CONTROLS (128 -> 129).
check(len(controls.VIDEO_CONTROLS) == 129, "migrated count")
for lane in controls.VIDEO_CONTROLS:
    flat = repr(controls.public_video(lane))
    check(not any(x in flat for x in (
        "submit", "builder", "unifically", "vidlab", "framehush",
        "beatapi", "raw_", "billing")), f"public leak {lane} {flat}")

# Aspects, modes, defaults and strict drops.
p = ok("happywan_prime", aspect_ratio="adaptive",
       end_image_png_b64="end", controls={"audio": False})
check(p["mode"] == "image" and p["controls"] == {"audio": False},
      f"last only {p}")
p = ok("flux31_video", aspect_ratio="9:21",
       reference_image_urls=["https://x/a.png"])
check(p["mode"] == "reference" and p["aspect_ratio"] == "9:21",
      "flux shape")
check(bad("flux31_video", seed=1), "flux seed dropped")
check(bad("flux31_video", negative_prompt="x"), "flux negative")
check(bad("seedance25_boost", resolution="1080p", seed=1),
      "boost unverified seed")
check(bad("wan25", start_image_png_b64="a", end_image_png_b64="b"),
      "wan25 end dropped")
check(bad("seedance10", start_image_png_b64="a",
          end_image_png_b64="b"), "seedance10 end sent")
check(bad("wan3", reference_video_urls=["https://x/a.mp4"],
          reference_video_seconds=5), "unpriced wan3 video")
check(bad("seedance", reference_video_urls=["https://x/a.mp4"],
          reference_video_seconds=5), "unpriced seedance video")
check(bad("wan27", reference_video_urls=["https://x/a.mp4"],
          reference_video_seconds=5), "unpriced wan27 video")
check(bad("wan3_prime", end_image_png_b64="b"), "prime end")
check(bad("seedance2_mini",
          reference_audio_urls=["https://x/a.mp3"]), "audio alone")
check(ok("seedance25_flash",
         reference_audio_urls=["https://x/a.mp3"])["mode"]
      == "reference", "flash audio alone")
check(bad("seedance2_fast", start_image_png_b64="a",
          reference_image_urls=["https://x/a.png"]), "start plus refs")
check(bad("seedance2_fast", start_image_png_b64="a", character_id="c",
          reference_image_urls=["https://x/a.png"]),
      "character id alone hid a dropped start")
check(ok("seedance2_fast", start_image_png_b64="a",
         _character_start=True,
         reference_image_urls=["https://x/a.png"])["mode"]
      == "reference", "server character mix")
check(not app.character_references_allowed("wan27")
      and not app.character_references_allowed("seedance2", "end")
      and app.character_references_allowed("seedance2"),
      "character reference allowance")
check(bad("seedance2_fast", duration_seconds=45,
          start_image_png_b64="a", end_image_png_b64="b"),
      "chained end")
check(bad("seedance2_fast", controls={"audio": False},
          speech_script="hello"), "silent speech")
p = ok("wan27", duration_seconds=2, aspect_ratio="4:3",
       controls={"negative_prompt": "no text",
                 "prompt_extend": False, "seed": 7})
check(p["duration"] == 2 and p["controls"]["watermark"] is False,
      f"wan27 {p}")
p = ok("wan27", start_image_png_b64="a", end_image_png_b64="b")
check(p["aspect_ratio"] == "auto", "wan27 image shape")
p = ok("wan26_flash", start_image_png_b64="a",
       controls={"audio": False, "negative_prompt": "x" * 5000})
check(p["aspect_ratio"] == "auto", "flash no shape")
check(bad("wan26_flash", start_image_png_b64="a",
          controls={"negative_prompt": "x" * 5001}), "negative cap")
p = ok("wan25", start_image_png_b64="a", aspect_ratio="auto")
check(p["aspect_ratio"] == "auto", "follow input")
check(bad("seedance25_flash",
          reference_image_urls=["https://x/%s.png" % i
                                for i in range(10)],
          reference_audio_urls=["https://x/%s.mp3" % i
                                for i in range(5)],
          reference_video_urls=["https://x/%s.mp4" % i
                                for i in range(5)],
          reference_video_seconds=30, duration_seconds=4) is False,
      "flash twenty assets should pass")
check(bad("wan27", reference_image_urls=["https://x/a.png"]),
      "unpriced wan27 reference image")
check(all(app.ref_caps_for(m) == (0, 0, 0) for m in (
        "wan3_prime", "wan27", "seedance15pro",
        "seedance10pro_fast", "wan25", "wan26", "wan26_flash")),
      "no reference lane caps")
check(app.ref_caps_for("seedance") == (30, 0, 10)
      and app.editclone_clone_adaptation("seedance") == "frames",
      "clone follows priced caps")

# Exact billing. Customer shelf stays, raw follows the shape,
# silent is the new hard minimum variant, owner is raw.
def est(model, res, out, ref=0, mode="text", ctl=None, segs=None,
        owner=False):
    return pricing.per_second_estimate(
        model, res, out, ref, mode=mode, controls=ctl or {},
        segments=segs or [out], owner=owner)


e = est("flux31_video", "720p", 10)
check(round(e["raw_cost_cents"], 2) == 120.1
      and e["balance_debit_cents"] == 164, f"flux plain {e}")
e = est("flux31_video", "720p", 10, 10, "reference")
check(e["billed_seconds"] == 10 and round(e["raw_cost_cents"], 2)
      == 130.1 and e["balance_debit_cents"] == 164, f"flux ref {e}")
e = est("seedance25_boost", "1080p", 60, 10, "reference",
        segs=[30, 30])
check(round(e["raw_cost_cents"], 2) == 1450.6, f"boost chain {e}")
raw, debit = pricing.video_billing_settlement(
    e["control_billing"], 30)
check(round(raw, 2) == 640.3 and debit > raw * 1.25,
      f"boost partial {raw} {debit}")
check(pricing.video_billing_settlement(e["control_billing"], 0)
      == (0.0, 0), "failed variant charged")
e = est("wan26_flash", "1080p", 10, mode="image",
        ctl={"audio": False})
check(round(e["raw_cost_cents"], 2) == 25.1
      and e["balance_debit_cents"] >= e["raw_cost_cents"] * 1.25,
      f"silent {e}")
check(est("wan26_flash", "1080p", 10, mode="image",
          ctl={"audio": False}, owner=True)["balance_debit_cents"]
      == 26, "owner silent raw")
e = est("seedance25_flash", "720p", 10, mode="image")
check(round(e["raw_cost_cents"], 2) == 185.1
      and e["balance_debit_cents"] == 233, f"flash image {e}")
e = est("seedance25_flash", "720p", 60, 10, "reference",
        segs=[30, 30])
check(round(e["raw_cost_cents"], 2) == 914.0
      and e["balance_debit_cents"] == 1628,
      f"flash chained routes {e}")
check(bad("seedance25_flash", duration_seconds=60,
          aspect_ratio="adaptive"), "flash chain shape")
e = est("happywan_prime", "720p", 10, 10, "reference")
check(round(e["raw_cost_cents"], 2) == 224.1, f"happy input {e}")
for model, res, raw_want in (
        ("seedance2", "720p", 236.1),
        ("seedance2_fast", "720p", 111.7),
        ("seedance2_mini", "720p", 46.1)):
    e = est(model, res, 10, 10, "reference")
    check(round(e["raw_cost_cents"], 2) == raw_want,
          f"{model} variant {e}")
    check(e["balance_debit_cents"] >= e["raw_cost_cents"] * 1.25,
          f"{model} profit")

# Builder mocks. Every post is captured, media is a stub.
posts = []


def fake_post(job, url, headers, payload):
    posts.append(payload)
    return {"id": "task", "task_id": "task",
            "data": {"id": "task"}}


class Resp:
    status_code = 200
    text = ""

    def json(self):
        return {"request_id": "r", "data": {"id": "task"}}


ns.update({
    "jobs": {}, "_submit_post": fake_post,
    "_api_headers": lambda provider: {},
    "_beatapi_headers": lambda: {},
    "_fal_headers": lambda: {},
    "_fal_token": lambda job_id: "t",
    "_beatapi_media_url": lambda value, kind: (
        value if value.startswith("https://") else f"https://m/{kind}"),
    "_framehush_media_url": lambda value, kind: (
        value if value.startswith("https://") else f"https://m/{kind}"),
    "_submit_failed": lambda job, detail: (_ for _ in ()).throw(
        AssertionError(detail)),
    "requests": SimpleNamespace(post=lambda *a, **k: (
        posts.append(k["json"]), Resp())[1]),
    "UNIFICALLY_BASE": "https://u", "FRAMEHUSH_BASE": "https://f",
})
for name in ("submit_fal_job", "submit_beatapi_job",
             "submit_framehush_job", "submit_unifically_job",
             "submit_vidlab_job"):
    exec(source_of(name), ns)


def run(builder, model, p, chain=0):
    posts.clear()
    job = {"id": "job", "model": model, "chain_index": chain,
           "cap_raw_cents": 10000}
    if builder == "submit_fal_job":
        ns[builder](job, {}, p, "prompt", "https://base")
    else:
        ns[builder](job, {}, p, "prompt")
    return posts[-1]


p = ok("happywan_prime", aspect_ratio="adaptive",
       end_image_png_b64="end", controls={"audio": False})
out = run("submit_fal_job", "happywan_prime", p)
check(out["audio"] is False and "end_image_url" in out
      and "start_image_url" not in out and "seed" not in out,
      f"fal payload {out}")
p = ok("wan_motion", start_image_png_b64="a",
       reference_video_urls=["https://x/a.mp4"],
       reference_video_seconds=5,
       controls={"adapt_motion": False, "seed": 3})
out = run("submit_fal_job", "wan_motion", p)
check(out["adapt_motion"] is False and out["seed"] == 3,
      f"motion {out}")
p = ok("seedance2", resolution="480p", aspect_ratio="21:9",
       controls={"audio": False, "seed": 4})
out = run("submit_beatapi_job", "seedance2", p)
check(out["generate_audio"] is False and out["seed"] == 4,
      f"beat {out}")
p = ok("wan3", seed=5,
       reference_image_urls=["https://x/a.png"],
       reference_audio_urls=["https://x/a.mp3"])
out = run("submit_framehush_job", "wan3", p)
check(out["seed"] == 5 and out["image_refs"] and out["audio_refs"],
      f"framehush {out}")
p = ok("seedance10", start_image_png_b64="a",
       controls={"camera_fixed": True, "seed": 6})
out = run("submit_unifically_job", "seedance10", p)["input"]
check(out["camera_fixed"] is True and out["seed"] == 6
      and "aspect_ratio" not in out, f"seedance1 {out}")
p = ok("wan27", start_image_png_b64="a", end_image_png_b64="b",
       controls={"negative_prompt": "no text", "seed": 7})
out = run("submit_unifically_job", "wan27", p)["input"]
check(out["mode"] == "i2v" and "ratio" not in out
      and out["last_frame_url"] and out["prompt_extend"] is True,
      f"wan27 payload {out}")
p = ok("seedance25_boost", resolution="1080p",
       reference_video_urls=["https://x/a.mp4"],
       reference_video_seconds=10, controls={"audio": False})
out = run("submit_vidlab_job", "seedance25_boost", p)["input"]
check(out["generate_audio"] is False
      and out["image_mode"] == "reference"
      and out["extra"] == {"video_seconds": 10.0}
      and "seed" not in out, f"boost payload {out}")
p = ok("wan26_flash", start_image_png_b64="a",
       controls={"audio": False, "negative_prompt": "x", "seed": 8})
out = run("submit_vidlab_job", "wan26_flash", p)["input"]
check("aspect_ratio" not in out and out["generate_audio"] is False
      and out["negative_prompt"] == "x", f"flash payload {out}")
# Chain segment keeps the snapshot.
out = run("submit_vidlab_job", "wan26_flash",
          {**p, "mode": "image", "duration": 5}, chain=1)["input"]
check(out["seed"] == 8 and out["generate_audio"] is False,
      "chain controls")

# Settlement snapshot, reported cost and partial output.
users = {"id:u": {"id": "u", "balance_cents": 0,
                  "is_owner": False, "plan": "free"}}
settle_ns = dict(ns)
settle_ns.update({
    "users": users, "jobs": {},
    "rate_table": lambda: {
        "rates": pricing.PROVIDER_RATES_CENTS_PER_SECOND},
    "save_user": lambda user: None,
    "usage": lambda user: {},
    "included_budget_used": lambda user: 0.0,
})
exec(source_of("settle_fal_job"), settle_ns)
billing = est("seedance25_boost", "1080p", 60, 10, "reference",
              segs=[30, 30])["control_billing"]
job = {"id": "j", "user_id": "u", "model": "seedance25_boost",
       "resolution": "1080p", "bill_generated_seconds": 30,
       "reference_video_seconds": 10, "control_billing": billing,
       "provider_cost_cents": 600.0, "cap_raw_cents": 2000,
       "hold_kind": "balance", "hold_amount": 3000}
settle_ns["settle_fal_job"](job)
check(job["raw_cost_cents"] == 600.0 and job["charged_cents"] > 600,
      f"reported settle {job}")
check("control_billing" not in source_of("public_job"),
      "billing snapshot leaked")

# Studio pins.
for want in ("function roles() {", "function laneRefFields()",  # exact composer: the lane-refs container is the composer reference tray (roles)
             "Object.assign(want, laneQuoteFields())",
             "laneRefsKey() !== refsKey", "...laneFields",
             "restoreLaneRefs(b)", "entry.aspects[laneMode()]",
             "[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]",
             "m === 'wan2.2' && $('lane').value === 'production'",
             "want.character_id = $('character').value",
             "clean.pop(\"reference_video_seconds\", None)"):
    check(want in SRC, f"studio lost {want}")
check('"controls": dict(parent.get("controls") or {})'
      in source_of("regenerate"), "regenerate controls")
check('job["provider"] = "vidlab"' in source_of("_chain_segment_done"),
      "flash continuation route")
check(app.VIDEO_ASPECTS["wan26_flash"]["image"] == ()
      and app.aspects_for("kling4", "4K") == app.KLING4_4K_ASPECTS
      and app.aspects_for("pixverse_v7", mode="text")
      == app.PIXVERSE_V7_ASPECTS, "shipped aspects moved")

if failures:
    print(f"FAIL ({len(failures)})")
    for failure in failures:
        print(" -", failure)
    sys.exit(1)
print("PASS check_controls_video_a")
