"""MAI Image 2.6 pair flip back to VidLab (2026-12-18).

The all-providers logged-in sweep found both MAI Image
2.6 models DISABLED in our SpicyAPI account, with the
account prices moved UP ($0.065 flagship / $0.0195 Flash,
against the wired $0.0335 / $0.0165): both lanes were
broken on the SpicyAPI route wired 2026-11-27. This flip
restores the VidLab route pricing.py always kept as the
flip back.

Pinned facts:
- VidLab's rates, verified on VidLab's own model pages
  (docs.vidlab.ai/models/mai-image-2.6 and
  mai-image-2.6-flash, read 2026-12-18): flagship $0.04
  per image at 1k and $0.09 at 2k; Flash $0.02 at 1k and
  $0.05 at 2k, billed per image only when it succeeds.
  The figures match the displaced record the 2026-11-27
  move left, so no stale figure is reused in either
  direction: the pages were re-read for this flip.
- The size keys remap from the SpicyAPI route's five
  exact pixel sizes to VidLab's resolution tiers: the
  bare tier is the 1:1 shape and IMAGE_ASPECTS adds the
  model's six other documented ratios (16:9, 9:16, 4:3,
  3:4, 3:2, 2:3) at the same tier price, the standard
  VidLab lane shape. Picker labels carry the model's own
  published tier dims (1024x1024 at 1K, 1536x1536 at 2K).
- Money: customer debit is raw x 1.25 exactly, the
  whole-cent charge rounds up (flagship 5c / 12c, Flash
  3c / 7c), the owner pays raw. Image prices follow the
  true cost, no shelf freeze.
- The label marks follow the picker bands: the flagship
  lands $$$ at its 5c smallest-size debit, Flash stays $.
- Controls: VidLab's model pages document no output
  format field (prompt, resolution, aspect ratio, n and
  images only, and VidLab refuses a field the model does
  not take), so the SpicyAPI format control is gone; the
  prompt cap is VidLab's documented 20,000 characters.
- The SpicyAPI submit branch stays in app.py for the
  lanes still on it, but nothing routes these two lanes
  there: the lane provider field is the only route
  selector, so the disabled account state cannot poison
  a submit. The old route's last wired rates are
  recorded in DISPLACED_IMAGE_RATES_CENTS as the
  mai_image26_spicyapi rows (a flip back needs the
  account re-enabled and the prices re-read first).
- Mocked submit and poll on the VidLab branch for both
  lanes: the submit posts the VidLab generations shape
  (model id, resolution from the tier, aspect ratio from
  the shaped key, n 1) and records the task id; the poll
  settles a succeeded generation with its output URL and
  books the reported price, fails a failed one, and
  leaves a running one running.

The payloads stay PAYLOAD-UNVERIFIED, like every shelf
branch, until a funded job proves them; no live job ran
under the Modal spend gate.

Run:  mf-venv python scratch/check_mai_image_flipback.py
"""
import ast
import math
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
    return cond


SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)


def source_of(name):
    for node in ast.walk(TREE):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and node.name == name:
            return ast.get_source_segment(SRC, node)
    raise AssertionError(name)


LANES = {
    "mai_image26": ("mai-image-2.6", {"1K": 4.0, "2K": 9.0},
                    {"1K": 5, "2K": 12}, "$$$"),
    "mai_image26_flash": ("mai-image-2.6-flash",
                          {"1K": 2.0, "2K": 5.0},
                          {"1K": 3, "2K": 7}, "$"),
}
ASPECTS = ("16:9", "9:16", "4:3", "3:4", "3:2", "2:3")
SPICY_SIZES = ("1024x1024", "1024x1536", "1536x1024",
               "1344x768", "768x1344")

for lane_id, (endpoint, tiers, charges, marks) in LANES.items():
    lane = pricing.IMAGE_LANES[lane_id]
    check(lane.get("provider") == "vidlab",
          f"{lane_id} does not route to vidlab")
    check(lane.get("endpoint") == endpoint,
          f"{lane_id} endpoint is not {endpoint}")
    expected = {}
    for tier, raw in tiers.items():
        expected[tier] = raw
        for aspect in ASPECTS:
            expected[f"{tier}-{aspect}"] = raw
    check(lane["raw_cents"] == expected,
          f"{lane_id} size keys did not remap to the VidLab "
          "tiers at the verified rates")
    check(pricing.IMAGE_ASPECTS[lane_id] == ASPECTS,
          f"{lane_id} aspect set drifted")
    check(pricing.IMAGE_SIZE_LABELS[lane_id]
          == {"1K": "1024 x 1024", "2K": "1536 x 1536"},
          f"{lane_id} picker labels drifted")
    check(lane["label"].split(" · ")[1] == marks
          and len(marks) == app.image_lane_tier(lane_id),
          f"{lane_id} label mark does not match its tier")
    for size, raw in tiers.items():
        got_raw, debit = pricing.image_lane_price(lane_id, size)
        check(got_raw == raw
              and abs(debit - raw * pricing.FRONTIER_MIN_MARKUP)
              < 1e-9,
              f"{lane_id} customer debit at {size} is not raw "
              "x the standard frontier markup")
        check(pricing.image_lane_charge_cents(lane_id, size)
              == charges[size],
              f"{lane_id} customer charge at {size} is not "
              f"{charges[size]}c")
        raw_o, debit_o = pricing.image_lane_price(
            lane_id, size, owner=True)
        check(raw_o == raw and debit_o == raw,
              f"{lane_id} owner price at {size} is not raw")
    entry = controls.IMAGE_CONTROLS[lane_id]
    check(entry["controls"] == () and entry["inputs"] == {}
          and entry["prompt_max"] == 20000,
          f"{lane_id} controls did not shed the SpicyAPI "
          "format control / take the VidLab prompt cap")
check(controls.validate_schema(), "controls schema broken")

# displaced record: SpicyAPI rows in, VidLab rows out
disp = pricing.DISPLACED_IMAGE_RATES_CENTS
check(disp["mai_image26_spicyapi"]
      == {z: 3.35 for z in SPICY_SIZES},
      "mai_image26 SpicyAPI rates not recorded displaced")
check(disp["mai_image26_flash_spicyapi"]
      == {z: 1.65 for z in SPICY_SIZES},
      "mai_image26_flash SpicyAPI rates not recorded displaced")
check("mai_image26_vidlab" not in disp
      and "mai_image26_flash_vidlab" not in disp,
      "mai VidLab rates still recorded displaced")

# a format pick from the old route's surface is refused
class HTTPException(Exception):
    def __init__(self, status_code=None, detail=None):
        self.status_code = status_code
        self.detail = detail


ctl_ns = dict(vars(app))
ctl_ns["HTTPException"] = HTTPException
for _helper in ("_image_params", "_image_reference_cap",
                "_image_character", "_image_character_prompt",
                "_image_reference_count", "_image_controls"):
    exec(source_of(_helper), ctl_ns)


def refused(fn):
    try:
        fn()
    except HTTPException as exc:
        return exc.status_code in (400, 404, 422)
    return False


check(refused(lambda: ctl_ns["_image_controls"](
    {"controls": {"file_format": "webp"}}, "mai_image26", "1K")),
    "the shed format control is still accepted")

# -- mocked submit on the VidLab branch -------------------
posts = []
submit_ns = dict(vars(app))
submit_ns.update({
    "HTTPException": HTTPException, "jobs": {},
    "_find_character": lambda u, i: {"images": [{"b64": "a"}]},
    "enforce_prompt_gate": lambda *a: None,
    "_api_headers": lambda p: {},
    "_wiro_headers": lambda: {},
    "_beatapi_media_url": lambda v, k: "https://m/" + v,
    "SPICYAPI_BASE": "https://s", "WIRO_BASE": "https://w",
    "UNIFICALLY_BASE": "https://u", "COMETAPI_BASE": "https://c",
    "VIDLAB_BASE": "https://v",
    "_submit_post": lambda j, u, h, p: (
        posts.append((u, p)) or {"data": {"id": "gen-1"}}),
})
exec(source_of("_submit_provider_image"), submit_ns)


def submit(lane_id, size):
    posts.clear()
    job = {"id": "j", "image_model": lane_id, "image_size": size,
           "controls": {}}
    submit_ns["_submit_provider_image"](job, "prompt")
    return job, posts[-1]


job, (url, payload) = submit("mai_image26", "2K-16:9")
check(url == "https://v/v1/generations",
      f"flagship submit went to {url}")
check(payload == {"model": "mai-image-2.6",
                  "input": {"prompt": "prompt", "n": 1,
                            "resolution": "2k",
                            "aspect_ratio": "16:9"}},
      f"flagship submit payload drifted: {payload}")
check(job["provider_task_id"] == "gen-1",
      "flagship submit recorded no task id")
job, (url, payload) = submit("mai_image26", "1K")
check(payload == {"model": "mai-image-2.6",
                  "input": {"prompt": "prompt", "n": 1,
                            "resolution": "1k"}},
      f"flagship bare tier payload drifted: {payload}")
job, (url, payload) = submit("mai_image26_flash", "2K-2:3")
check(payload == {"model": "mai-image-2.6-flash",
                  "input": {"prompt": "prompt", "n": 1,
                            "resolution": "2k",
                            "aspect_ratio": "2:3"}},
      f"flash submit payload drifted: {payload}")
check(job["provider_task_id"] == "gen-1",
      "flash submit recorded no task id")

# -- mocked poll on the VidLab branch ---------------------
polls = []
settled = {}


class Resp:
    def __init__(self, body):
        self.status_code = 200
        self._body = body

    def json(self):
        return self._body


class FakeRequests:
    body = {}

    @staticmethod
    def get(url, headers=None, timeout=None):
        polls.append(url)
        return Resp(FakeRequests.body)


mirror_ns = dict(vars(app))
mirror_ns.update({
    "jobs": {}, "requests": FakeRequests, "math": math,
    "_now": lambda: 1000.0,
    "_api_headers": lambda p: {},
    "VIDLAB_BASE": "https://v",
    "_settle_provider_image": lambda job, url: settled.update(
        url=url),
    "_fail_provider_image": lambda job, msg: settled.update(
        failed=msg),
})
exec(source_of("mirror_provider_image"), mirror_ns)


def poll(body):
    polls.clear()
    settled.clear()
    FakeRequests.body = body
    job = {"id": "j", "provider": "vidlab",
           "provider_task_id": "gen-1", "status": "running",
           "last_poll": 0}
    mirror_ns["jobs"]["j"] = job
    return mirror_ns["mirror_provider_image"](job)


out = poll({"data": {"status": "succeeded",
                     "outputs": [{"url": "https://cdn/i.png"}],
                     "price_usd": 0.09}})
check(polls == ["https://v/v1/generations/gen-1"],
      f"poll went to {polls}")
check(settled.get("url") == "https://cdn/i.png",
      f"succeeded generation did not settle: {settled}")
check(out.get("provider_settled_cents") == 9.0,
      f"reported price not booked: {out}")
out = poll({"data": {"status": "failed"}})
check("failed" in settled and "url" not in settled,
      f"failed generation did not fail clean: {settled}")
out = poll({"data": {"status": "processing"}})
check(out["status"] == "running" and not settled,
      f"running generation moved: {out} {settled}")

# the SpicyAPI branch survives for its remaining lanes,
# and no mai job can reach it (the provider field routes)
check('elif provider == "spicyapi":' in SRC,
      "the shared SpicyAPI image branch is gone")
check('elif provider == "vidlab":' in SRC,
      "the VidLab image branch is gone")

if failures:
    print(f"FAIL ({len(failures)})")
    for failure in failures:
        print(" -", failure)
    sys.exit(1)
print("PASS check_mai_image_flipback")
