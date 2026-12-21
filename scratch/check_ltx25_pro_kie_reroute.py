"""Cheapest-route wave 3 (2026-12-20). Mocks only, no
network or spend.

LTX 2.5 Pro rerouted VidLab -> Kie: the logged-in Kie
sweep read Kie's own LTX 2.5 Pro prices at $0.072 (720p)
/ $0.102 (1080p) a second against VidLab's $0.16 / $0.23,
on the same sold envelope (durations 6 / 8 / 10, seed,
the lane's three shapes inside Kie's five, a start image
with an optional end frame, no reference mode on either
route). The VidLab rates sit in FALLBACK and DISPLACED
and its submit spec stays wired as the spare. The lane
sells at the x1.25 minimum on the new cost (no
Higgsfield figure is recorded): 9.125c at 720p, 12.875c
at 1080p, down from 20.125c / 28.875c.
"""
import ast
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))
import app, controls, pricing  # noqa: E402

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)


# -- Route and rates --------------------------------------
check(app.provider_for("ltx25_pro") == "kie", "ltx25_pro route")
check(app.provider_for("ltx25_pro", "720p") == "kie",
      "ltx25_pro 720p route")
check(app.provider_for("ltx25_pro", "1080p", "text") == "kie",
      "ltx25_pro text route")
rates = pricing.PROVIDER_RATES_CENTS_PER_SECOND["ltx25_pro"]
check(rates == {"720p": 7.2, "1080p": 10.2}, f"ltx25_pro rates {rates}")
check(pricing.FALLBACK_PROVIDER_RATES_CENTS_PER_SECOND["ltx25_pro"]
      == {"720p": 16.0, "1080p": 23.0}, "ltx25_pro fallback rates")
check(pricing.DISPLACED_RATES_CENTS_PER_SECOND["ltx25_pro_vidlab"]
      == {"720p": 16.0, "1080p": 23.0}, "ltx25_pro displaced rates")
check(pricing.frontier_lane("ltx25_pro", "720p")
      ["sell_cents_per_second"] == 9.125, "ltx25_pro 720p sell")
check(pricing.frontier_lane("ltx25_pro", "1080p")
      ["sell_cents_per_second"] == 12.875, "ltx25_pro 1080p sell")
check(pricing.frontier_lane("ltx25_pro", "720p", owner=True)
      ["sell_cents_per_second"] == 7.21, "ltx25_pro 720p owner raw")
check(pricing.frontier_lane("ltx25_pro", "1080p", owner=True)
      ["sell_cents_per_second"] == 10.21, "ltx25_pro 1080p owner raw")
check(pricing.per_second_estimate("ltx25_pro", "720p", 8)
      ["balance_debit_cents"] == 73, "ltx25_pro 720p 8s debit")
check(pricing.per_second_estimate("ltx25_pro", "1080p", 8)
      ["balance_debit_cents"] == 103, "ltx25_pro 1080p 8s debit")
# The sold envelope is unchanged by the reroute.
check(pricing.MODEL_RESOLUTIONS["ltx25_pro"] == ("720p", "1080p"),
      "ltx25_pro resolutions")

# -- Controls follow the route ----------------------------
entry = controls.video_entry("ltx25_pro")
seed = [c for c in entry["controls"] if c["id"] == "seed"]
check(len(seed) == 1 and seed[0]["submit"]["builder"] == "kie",
      "ltx25_pro seed builder")

# -- Mocked Kie submit ------------------------------------
SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)


def source_of(name):
    for node in ast.walk(TREE):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return ast.get_source_segment(SRC, node)
    raise AssertionError(name)


check("_submit_kie_ltx25_pro(job, params, prompt)" in SRC,
      "ltx25_pro kie dispatch")

posts = []
ns = dict(vars(app))


def fake_apply(payload, job, params, builder_key):
    assert builder_key == "kie", builder_key
    return controls.apply_controls(
        payload, "video", job["model"],
        params.get("controls") or {}, builder_key)


ns.update({
    "jobs": {}, "KIE_BASE": "https://api.kie.ai",
    "_api_headers": lambda p: {},
    "_beatapi_media_url": lambda v, k: f"https://media/{k}.png",
    "_submit_post": lambda j, u, h, p: (
        posts.append((u, p)), {"data": {"taskId": "t1"}})[1],
    "_submit_failed": lambda j, d: (_ for _ in ()).throw(
        AssertionError(d)),
    "apply_video_controls": fake_apply,
})
exec(source_of("_submit_kie_ltx25_pro"), ns)
submit = ns["_submit_kie_ltx25_pro"]

# Text job: slug, tier, shape, duration, no frames.
job = {"id": "j1", "model": "ltx25_pro"}
submit(job, {"mode": "text", "duration": 8,
             "aspect_ratio": "16:9", "resolution": "720p",
             "controls": {}}, "a prompt")
url, payload = posts[-1]
check(url == "https://api.kie.ai/api/v1/jobs/createTask", "kie url")
check(payload["model"] == "ltx/2-5-pro-text-to-video",
      f"text slug {payload['model']}")
inp = payload["input"]
check(inp["resolution"] == "720p" and inp["duration"] == 8
      and inp["aspect_ratio"] == "16:9", f"text input {inp}")
check("first_frame" not in inp and "seed" not in inp,
      "text input carries no frame or seed")
check(job["provider_task_id"] == "t1", "task id recorded")

# Image job with an end frame and a picked seed.
job = {"id": "j2", "model": "ltx25_pro"}
submit(job, {"mode": "image", "duration": 6,
             "aspect_ratio": "9:16", "resolution": "1080p",
             "start_image": "raw-start", "end_image": "raw-end",
             "controls": {"seed": 42}}, "a prompt")
url, payload = posts[-1]
check(payload["model"] == "ltx/2-5-pro-image-to-video",
      f"image slug {payload['model']}")
inp = payload["input"]
check(inp["first_frame"] == "https://media/first-frame.png",
      "first frame rides")
check(inp["last_frame"] == "https://media/last-frame.png",
      "last frame rides")
check(inp["seed"] == 42, f"seed applied {inp.get('seed')}")
check(inp["resolution"] == "1080p", "1080p tier rides")

# Reference mode fails clean: the lane sells none.
try:
    submit({"id": "j3", "model": "ltx25_pro"},
           {"mode": "reference", "duration": 8,
            "aspect_ratio": "16:9", "resolution": "720p",
            "controls": {}}, "a prompt")
    check(False, "reference job should fail")
except AssertionError as exc:
    check("no kie route" in str(exc), f"reference fail {exc}")

if failures:
    print("FAIL")
    for failure in failures:
        print(" -", failure)
    sys.exit(1)
print("PASS check_ltx25_pro_kie_reroute")
