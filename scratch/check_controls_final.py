"""Full controls final coverage. Mocks only, no network or spend.

Every current video and image lane is accounted for, the house
guard and the PixVerse V7 shared reference picker run on the
real code, and the config, quote, public job and studio
surfaces are scanned for private words.
"""
import ast
import json
import re
import shutil
import subprocess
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


SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)


def fn(name):
    for node in ast.walk(TREE):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and node.name == name:
            return ast.get_source_segment(SRC, node)
    raise AssertionError(name)


class HTTPException(Exception):
    def __init__(self, status_code=None, detail=None):
        self.status_code = status_code
        self.detail = detail


# -- coverage, exact ------------------------------------------------

models = [m["id"] for m in app.MODELS]
strict = set(controls.VIDEO_CONTROLS)
hard = {"kling4", "pixverse_v7"}
house = set(app.HOUSE_MODEL_PRICING_LANE)
# Pins updated Dec 22, 2026: the registry integration lanes
# (LTX 2.3, FramePack, Mischief 1) joined MODELS and
# VIDEO_CONTROLS together, 109 -> 112 and 103 -> 106.
# Pins updated Dec 22, 2026 (defect-fix expansion): eight
# more fal lanes (Grok Imagine Video, LongCat Video and its
# Distilled build, LTX 2.3 Fast, FLUX 3 Max, Hailuo 02 and
# its Pro build, Gemini Omni Flash) joined the same way,
# 112 -> 120 and 106 -> 114.
# Pins updated Dec 22, 2026 (second defect-fix pass): the
# duplicate-label resolution removed grok_imagine and
# gemini_omni_flash as lanes (identity links on grok and
# omni12 instead), 120 -> 118 and 114 -> 112.
# Pin updated Dec 22, 2026 (catalog expansion): six VidLab
# lanes joined the shelf, 118 -> 124 and 112 -> 118.
# Pin updated Dec 22, 2026 (catalog expansion wave 3):
# nine fal video lanes joined the shelf the same way,
# 124 -> 133 and 118 -> 127.
# Pin updated Dec 22, 2026 (HappyWan Spicy): the SpicyAPI
# lane joined the shelf with a controls entry the same
# way, 133 -> 134 and 127 -> 128.
# Pin updated Dec 29, 2026 (MAGI-2.5): the BeatAPI lane
# joined the shelf with a controls entry the same way,
# 134 -> 135 and 128 -> 129.
check(len(models) == 135 and len(set(models)) == 135, "video lane count")
check(len(strict) == 129 and len(hard) == 2 and len(house) == 4,
      "video coverage counts")
check(set(models) == strict | hard | house
      and not (strict & hard) and not (strict & house)
      and not (hard & house), "a video lane is missed or counted twice")
# Pin updated Dec 22, 2026: three registry integration lanes
# joined the per-second shelf (105 -> 108).
# Pin updated Dec 22, 2026 (defect-fix expansion): the eight
# expansion lanes joined the per-second shelf too (108 -> 116).
# Pin updated Dec 22, 2026 (second defect-fix pass): the two
# duplicate-label lanes left the per-second shelf (116 -> 114).
# Pin updated Dec 22, 2026 (catalog expansion): the six
# VidLab lanes are per-second lanes too (114 -> 120).
# Pin updated Dec 22, 2026 (catalog expansion wave 3):
# the nine fal lanes joined the per-second shelf too
# (120 -> 129); Vidu Q1 and Kandinsky 6 Pro ride it with
# their flat costs governing, like Vidu Q2.
# Pin updated Dec 22, 2026 (HappyWan Spicy): the SpicyAPI
# lane is a per-second lane too (129 -> 130).
# Pin updated Dec 29, 2026 (MAGI-2.5): the BeatAPI lane
# is a per-second lane too (130 -> 131); it rides the
# shelf with its flat cost governing, like Vidu Q2.
check(len(app.PER_SECOND_MODELS) == 131
      and set(app.PER_SECOND_MODELS) == strict | hard,
      "per second lanes")
check(len(pricing.IMAGE_LANES) == 91
      and set(controls.IMAGE_CONTROLS)
      == set(pricing.IMAGE_LANES) | {"house"}, "image coverage")
check(controls.validate_schema() is True, "schema and plain copy")
check(all(app.model_controls(m) for m in hard)
      and not any(app.model_controls(m) for m in strict | house),
      "hard coded lanes only")
check(app.model_controls("pixverse_v7")["reference"]["aspects"][-1]
      == "auto" and app.ref_caps_for("pixverse_v7") == (30, 5, 5),
      "PixVerse shipped config")
check(set(models) <= set(app.MODEL_REF_CAPS), "a lane keeps invented caps")
check(app.ref_caps_for("nobody") == (0, 0, 0), "unknown lane caps")
check(all(app.ref_caps_for(m) == (0, 0, 0) for m in house), "house caps")
check(all(app.ref_caps_for(m) == (0, 1, 0) for m in app.MOTION_MODELS),
      "motion caps")
for lane, entry in controls.VIDEO_CONTROLS.items():
    check("inputs" in entry, f"video inputs {lane}")
    if lane in app.MOTION_MODELS:
        continue
    refs = set((entry.get("inputs") or {}).get("references") or ())
    caps = dict(zip(("images", "videos", "audios"), app.ref_caps_for(lane)))
    check(refs == {k for k, c in caps.items() if c > 0},
          f"reference caps disagree {lane}")
check(all("inputs" in e for e in controls.IMAGE_CONTROLS.values()),
      "image inputs")
rates = pricing.PROVIDER_RATES_CENTS_PER_SECOND
empty = [m for m in app.PER_SECOND_MODELS
         if not app.offered_lengths(m)
         or not app.offered_resolutions(m, rates)]
check(empty == [], f"unpriced menus {empty}")
check(all(lane["raw_cents"] for lane in pricing.IMAGE_LANES.values()),
      "image sizes")

# -- real config, quotes, guard and public job ----------------------

ns = dict(vars(app))
ns.update({
    "HTTPException": HTTPException,
    "rate_table": lambda: {"rates": rates, "updated_at": 0},
    "api_lane_state": lambda m, t=None: {"paused": m == "vidu_q2"},
    "_google_oauth_configured": lambda: False,
    # Stubs added Dec 22, 2026: the parity finishing pass gave
    # the served config Apple and OIDC provider entries; the
    # extracted config calls these helpers, which live inside
    # api() and are not module globals.
    "_apple_configured": lambda: False,
    "_oidc_provider": lambda name: None,
    "_sso_label": lambda: "",
    "_x_oauth_configured": lambda: False,
    "_telegram_configured": lambda: False,
    "_telegram_bot_username": lambda: "",
    "stripe_mode": lambda: "off",
    "nowpayments_configured": lambda: False,
    "nowpayments_custody_configured": lambda: False,
    "os": SimpleNamespace(environ={"K": "1"}),
    "PROVIDER_KEY_ENV": {name: "K" for name in (
        "kie", "unifically", "framehush", "fal", "vidlab", "spicyapi",
        "beatapi", "cometapi", "openrouter", "novita", "runway",
        "hotapi", "wiro", "piapi", "higgsfield")},
    "is_owner": lambda u: False,
    "is_paid": lambda u: True,
    "included_budget_remaining": lambda u: 0.0,
    "ceiling_allows": lambda u, cap: True,
    "enforce_prompt_gate": lambda *a: None,
    "_find_character": lambda u, i: None,
    "free_jobs_total": lambda u: int(u.get("free_jobs_total") or 0),
})
for name in ("_refuse_unknown_fields",
             "model_lowest_sell_rate", "model_price_tier", "config",
             "_house_video_guard", "public_job", "_api_job_params",
             "_quote_for", "_image_params", "_image_reference_cap",
             "_image_character", "_image_character_prompt",
             "_image_reference_count", "_image_controls",
             "_image_payment", "quote_image_core",
             # Dec 22, 2026: quote_image_core wraps the base core
             # to attach the registry routing summary; the
             # extracted wrapper needs the base beside it.
             "_quote_image_core_base", "_clip_quote_for"):
    exec(fn(name), ns)

config = ns["config"]()
check(len(config["models"]) == 135 and len(config["image_models"]) == 92,
      "config counts")
served = {m["id"]: m for m in config["models"]}
check(all(served[m]["ref_caps"] == {"images": 0, "videos": 0, "audios": 0}
          for m in house), "served house caps")
check(served["wan_motion"]["ref_caps"]
      == {"images": 0, "videos": 1, "audios": 0}, "served motion caps")
check(served["pixverse_v7"]["controls"] == app.model_controls("pixverse_v7")
      and served["kling4"]["controls"] == app.model_controls("kling4"),
      "shipped controls moved")

user = {"id": "u", "plan": "free", "balance_cents": 100000}
params = ns["_api_job_params"]({
    "duration_seconds": 5, "resolution": "720p", "aspect_ratio": "auto",
    "reference_image_urls": ["https://x/a.png"],
    "reference_video_urls": ["https://x/a.mp4"],
    "reference_audio_urls": ["https://x/a.mp3"],
    "reference_video_seconds": 4.2, "native_audio": False,
}, "pixverse_v7")
check(params["mode"] == "reference" and params["aspect_ratio"] == "auto"
      and params["reference_video_seconds"] == 5.0
      and params["controls"] == {}, f"PixVerse reference params {params}")
quotes = [ns["_quote_for"](user, "pixverse_v7", params)]
for lane, body in (
        ("kling4", {"duration_seconds": 5, "resolution": "720p"}),
        ("wan3", {"duration_seconds": 5, "resolution": "720p",
                  "controls": {"seed": 9}})):
    quotes.append(ns["_quote_for"](
        user, lane, ns["_api_job_params"](body, lane)))
quotes.append(ns["quote_image_core"](user, {
    "prompt": "a cat", "image_model": "nano_banana_21",
    "image_size": next(iter(
        pricing.IMAGE_LANES["nano_banana_21"]["raw_cents"]))}))
quotes.append(ns["quote_image_core"](user, {"prompt": "a cat"}))
quotes.append(ns["_clip_quote_for"](user, 600))

guard = ns["_house_video_guard"]
for lane in sorted(house):
    guard({}, lane)
    guard({"controls": {}, "seed": 3, "negative_prompt": "blur"}, lane)
    for body in ({"controls": {"seed": 1}}, {"controls": {"unknown": 1}},
                 {"controls": []}, {"controls": "x"},
                 {"reference_image_urls": ["https://x/a.png"]},
                 {"reference_video_urls": ["https://x/a.mp4"]},
                 {"reference_audio_urls": ["https://x/a.mp3"]}):
        try:
            guard(body, lane)
            check(False, f"house guard dropped {lane} {body}")
        except HTTPException as exc:
            check(exc.status_code == 422, f"house guard status {lane}")
check("_house_video_guard(body, model)" in fn("create_job_core")
      and "_house_video_guard(body, model)" in fn("quote_job_core"),
      "house guard wiring")

job = ns["public_job"]({
    "id": "j", "lane": "wan3", "model": "wan3", "prompt": "a cat",
    "status": "done", "created_at": 1, "controls": {"seed": 9},
    "control_billing": {"raw": 1}, "provider": "private",
    "provider_task_id": "private", "provider_error": "private",
    "cost_cents": 12, "image_raw_cents": 3, "route": "private",
    "internal_error": "private", "user_id": "u"})

# -- leakage and copy -----------------------------------------------
# Payment names, the bot check, the public price comparison and
# the account owner flag are customer surfaces by design. The
# generation suppliers, routes, private money fields, secret
# names and owner pricing words are not.
PRIVATE = (
    "unifically", "framehush", "spicyapi", "beatapi", "cometapi",
    "novita", "hotapi", "fal.ai", "fal-ai", "kaggle", "raw_cost",
    "raw costs", "raw_cents", "control_billing", "cap_cents",
    "worst_case", "measured_cost", "supplier", "secret store",
    "moonfactory-providers", "at cost figure", "owner exemption",
    "margin multiplier", "1.25x", "provider_task_id",
    "provider_error", "internal_error",
)
for label, payload in (("config", config), ("quotes", quotes),
                       ("public job", job)):
    flat = json.dumps(payload).lower()
    check(not any(w in flat for w in PRIVATE),
          f"{label} leaks {[w for w in PRIVATE if w in flat]}")
    check(not re.search(r"\b(kie|wiro|modal|piapi|ovhcloud)\b", flat),
          f"{label} names a supplier")
check("controls" not in job and "provider" not in job
      and "route" not in job and "user_id" not in job, "public job keys")
for name in ("drama_quote", "_quote_for", "quote_image_core",
             "_clip_quote_for"):
    body = fn(name)
    check('"raw_cost_cents":' not in body and '"cap_cents":' not in body
          and '"worst_case_cost_cents":' not in body,
          f"{name} serves a private money field")

studio = app.APP_HTML
flat = studio.lower()
check(not any(w in flat for w in PRIVATE),
      f"studio leaks {[w for w in PRIVATE if w in flat]}")
check(not re.search(r"\b(kie|wiro|modal|piapi|ovhcloud|comfy)\b", flat),
      "studio names a supplier")
# New controls copy carries no colon, semicolon or dash. The
# schema check above holds every label, help line and option.
for words in ("this model takes no references or extra settings",):
    check(words in SRC and not any(c in words for c in ":;—–-"),
          f"copy rule {words}")
# Exact composer re-pin (2026-12-19): the old lane-refs help
# line "Add references in order." went with the static block.
# The ordering rule it announced is now structural: the
# composer sends the reference tray in tray order.
check("body.reference_images = refs.map(urlOf);" in SRC,
      "references ride the payload in tray order")

# -- the shared picker logic itself, in node ------------------------

for want in ("function laneInputs(entry)",
             "const inputs = laneInputs(entry);",
             "if (!laneInputs(entry).references) return {};",
             "const pixMode = laneRefs.length ? 'reference' : 'text';",
             "laneInputs(entry).references) {"):
    check(want in studio, f"studio lost {want}")
node = shutil.which("node")
if node:
    helper = studio.split("function laneInputs(entry) {", 1)[1]
    helper = "function laneInputs(entry) {" + helper.split(
        "\nfunction syncLaneControlsUI()", 1)[0]
    probe = helper + """
const pix = {id:'pixverse_v7', controls:{reference:{aspects:['auto']}},
  ref_caps:{images:30, videos:5, audios:5}};
const out = [laneInputs(pix), laneInputs({id:'kling4', ref_caps:{images:10}}),
  laneInputs({id:'wan3', inputs:{references:['images']}}),
  laneInputs({id:'wan2.2', ref_caps:{images:0}}), laneInputs(null)];
console.log(JSON.stringify(out));
"""
    proc = subprocess.run([node, "-e", probe],
                          capture_output=True, text=True)
    check(proc.returncode == 0 and json.loads(proc.stdout or "[]") == [
        {"references": ["images", "videos", "audios"]}, {},
        {"references": ["images"]}, {}, {}],
        f"laneInputs {proc.stdout} {proc.stderr}")

if failures:
    print(f"FAIL ({len(failures)})")
    for failure in failures:
        print(" -", failure)
    sys.exit(1)
print("PASS check_controls_final")
