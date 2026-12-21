"""Z-Image Turbo UnificAlly -> Kie swap (Jack's explicit
call, 2026-12-20). Mocks only, no network or spend.

Jack ordered the swap knowing the tradeoff: Kie's z-image
endpoint ($0.004 per image flat, verified in-account) takes
a prompt (at most 1000 chars) and an aspect_ratio in 1:1 /
4:3 / 3:4 / 16:9 / 9:16 only - no seed, no prompt_extend,
no 2:3 / 3:2 - against the UnificAlly route's all-7 ratios,
seed and prompt_extend. The lane saves about 70 percent
(1.35c to 0.4c raw; customer 1.6875c to 0.5c before the
shared rounding). The UnificAlly rate sits in
DISPLACED_IMAGE_RATES_CENTS as zimage_turbo_unifically and
its submit branch stays wired as the spare. Kie balance is
about $0.40, so the lane cannot run until Jack tops Kie up.
"""
import ast
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))
import app, controls, pricing  # noqa: E402

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)


# -- Route and rates --------------------------------------
lane = pricing.IMAGE_LANES["zimage_turbo"]
check(lane["provider"] == "kie", "zimage_turbo route")
check(lane["endpoint"] == "z-image", "zimage_turbo endpoint")
check(lane["raw_cents"]["square"] == 0.4, "zimage_turbo raw")
check(pricing.DISPLACED_IMAGE_RATES_CENTS["zimage_turbo_unifically"]
      == {"square": 1.35}, "zimage_turbo displaced rate")
raw, debit = pricing.image_lane_price("zimage_turbo", "square")
check(raw == 0.4 and abs(debit - 0.5) < 1e-9,
      f"zimage_turbo price {raw} {debit}")
check(pricing.image_lane_price("zimage_turbo", "square", owner=True)
      == (0.4, 0.4), "zimage_turbo owner raw")
# prompt_extend is gone from the lane: a picked expand no
# longer doubles the price.
check(pricing.image_lane_price(
    "zimage_turbo", "square", picked={"expand_prompt": True})[0]
    == 0.4, "zimage_turbo expand arm removed")

# -- Sold envelope follows the Kie endpoint ---------------
sizes = pricing.image_lane_sizes("zimage_turbo")
check("square-2:3" not in sizes and "square-3:2" not in sizes,
      f"zimage_turbo 2:3/3:2 still sold {sizes}")
for want in ("square", "square-4:3", "square-3:4",
             "square-16:9", "square-9:16"):
    check(want in sizes, f"zimage_turbo size {want} missing")
entry = controls.IMAGE_CONTROLS["zimage_turbo"]
check(entry["controls"] == (), "zimage_turbo controls not empty")
check(entry["prompt_max"] == 1000, "zimage_turbo prompt cap")
pub = repr(controls.public_image("zimage_turbo"))
check("seed" not in pub and "expand" not in pub,
      f"zimage_turbo public controls leak {pub}")

# -- Driven submit (mocked transport) ---------------------
SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)


def source_of(name):
    for n in ast.walk(TREE):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and n.name == name:
            return ast.get_source_segment(SRC, n)
    raise AssertionError(name)


class HTTPException(Exception):
    def __init__(self, status_code=None, detail=None):
        self.status_code = status_code
        self.detail = detail


posts = []
ns = dict(vars(app))
ns.update({
    "HTTPException": HTTPException, "jobs": {},
    "_api_headers": lambda p: {},
    "_beatapi_media_url": lambda v, k: "https://m/" + v,
    "KIE_BASE": "https://k",
    "_submit_post": lambda j, u, h, p: (
        posts.append((u, p)) or
        {"data": {"taskId": "t"}}),
})
for n in ("_image_params", "_image_reference_cap", "_image_character",
          "_image_character_prompt", "_image_reference_count",
          "_image_controls", "_submit_provider_image"):
    exec(source_of(n), ns)

job = {"id": "j", "image_model": "zimage_turbo",
       "image_size": "square-16:9", "controls": {}}
ns["_submit_provider_image"](job, "a red barn", source_image=None,
                             reference_images=None)
check(len(posts) == 1, f"zimage_turbo posts {posts}")
if posts:
    url, payload = posts[0]
    check(url == "https://k/api/v1/jobs/createTask",
          f"zimage_turbo url {url}")
    check(payload == {"model": "z-image",
                      "input": {"prompt": "a red barn",
                                "aspect_ratio": "16:9"}},
          f"zimage_turbo payload {payload}")
    check(job.get("provider_task_id") == "t", "zimage_turbo task id")

job2 = {"id": "j2", "image_model": "zimage_turbo",
        "image_size": "square", "controls": {}}
posts.clear()
ns["_submit_provider_image"](job2, "square barn", source_image=None,
                              reference_images=None)
if posts:
    check(posts[0][1]["input"]["aspect_ratio"] == "1:1",
          f"zimage_turbo square aspect {posts[0][1]}")

if failures:
    print("FAIL", len(failures))
    for f in failures:
        print(" -", f)
    sys.exit(1)
print("PASS check_zimage_turbo_kie_swap")
