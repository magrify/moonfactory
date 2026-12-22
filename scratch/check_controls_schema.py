"""Shared model settings plumbing, wave one.

Pure schema drives plus the real shared video validation,
quote and chain with stubs. No network, no generation.

Run:  modal-venv python scratch/check_controls_schema.py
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
import registry_bridge  # noqa: E402

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)
    return cond


SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)


def fn_source(name):
    for node in ast.walk(TREE):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and node.name == name:
            return ast.get_source_segment(SRC, node) or ""
    raise AssertionError(f"{name} not found")


def refused(fn):
    try:
        fn()
    except Exception as exc:
        return exc
    return None


# -- production schema and one unmigrated lane ---------------------

check(len(controls.IMAGE_CONTROLS) >= 34, "image lanes")
check(controls.validate_schema() is True, "production schema")
check(controls.public_video("kling4") == {
    "controls_version": 1, "control_fields": []}, "public video")
check(controls.public_image("house")["control_fields"][0]["id"] == "seed", "public image")
check(controls.validate_video("veo3", {}) == {}
      and controls.validate_video("veo3", {"controls": {}}) == {}
      and controls.validate_video("veo3", {"seed": 7}) == {},
      "unmigrated lane changed")
check(isinstance(refused(lambda: controls.validate_video(
          "veo3", {"controls": {"seed": 1}})), controls.ControlError),
      "unverified setting rode along")
check(isinstance(refused(lambda: controls.validate_video(
          "veo3", {"controls": []})), controls.ControlError),
      "settings list accepted")

# -- the seed setting explains itself (Jack, 2026-12-22) ------------
# A bare "Seed" label and a one line hint left customers asking
# what to type. Every production seed control now carries the
# full plain explanation, and both renderers give the empty
# field a Random placeholder.
SEED_HELP = ("Enter any number to lock the result. "
             "The same number with the same prompt and "
             "settings gives the same result again. "
             "Leave it blank and every run is random.")
seed_records = [record
                for registry in (controls.VIDEO_CONTROLS,
                                 controls.IMAGE_CONTROLS,
                                 controls.AUDIO_CONTROLS)
                for entry in registry.values()
                for record in entry.get("controls") or ()
                if record.get("id") == "seed"]
check(len(seed_records) >= 10, "production seed controls found")
check(all(record.get("help") == SEED_HELP for record in seed_records),
      "every seed control carries the full explanation")
check("f.cid === 'seed' ? 'Random' : 'Auto'" in SRC,
      "studio seed field placeholder reads Random")
check("if (f.id === 'seed') el.placeholder = 'Random';" in SRC,
      "legacy seed field placeholder reads Random")

# -- one fake family covers the schema ------------------------------

FAKE = {"fake": {"controls": (
    {"id": "seed", "type": "int", "label": "Seed",
     "help": "Use the same seed to repeat a look.",
     "optional": True, "min": 0, "max": 10, "legacy": "seed",
     "chain": "increment",
     "submit": {"builder": "fake_builder", "field": "seed"}},
    {"id": "avoid", "type": "text", "label": "Anything to avoid",
     "optional": True, "max_chars": 20, "gate_text": True,
     "legacy": "negative_prompt", "chain": "first",
     "submit": {"builder": "fake_builder",
                "field": ("input", "avoid")}},
    {"id": "sound", "type": "toggle", "label": "Model sound",
     "group": "sound", "default": True, "send_default": True,
     "submit": {"builder": "fake_builder", "field": "sound",
                "value_map": {True: "on", False: "off"}}},
    {"id": "look", "type": "select", "label": "Look",
     "optional": True, "resolutions": ("720p",),
     "options": (("soft", "Soft"), ("bold", "Bold")),
     "conflicts": ({"control": "sound", "is": False},),
     "submit": {"builder": "fake_builder", "field": "look"}},
    {"id": "strength", "type": "number", "label": "Strength",
     "optional": True, "min": 0, "max": 1, "step": 0.25,
     "requires": ({"fact": "has_start", "is": True},),
     "chain": "refuse_chained",
     "submit": {"builder": "fake_builder", "field": "strength"}},
)}}
check(controls.validate_schema(video=FAKE, image={}) is True,
      "fake schema")
public = controls.public_video("fake", FAKE)
flat = repr(public)
for private in ("submit", "billing", "builder", "fake_builder",
                "value_map", "gate_text", "legacy", "chain",
                "requires", "conflicts", "raw", "route"):
    check(private not in flat, f"public settings leak {private}")
check(public["control_fields"][3]["options"] == [
    {"value": "soft", "label": "Soft"},
    {"value": "bold", "label": "Bold"}], "public options")

facts = {"resolution": "720p", "mode": "image", "duration": 5,
         "segments": 1, "chained": False, "has_start": True}
values = controls.validate_video("fake", {
    "seed": 4, "controls": {"avoid": "  no text  ", "look": "soft",
                            "strength": 0.5}}, facts, FAKE)
check(values == {"seed": 4, "avoid": "no text", "sound": True,
                 "look": "soft", "strength": 0.5},
      f"effective settings {values}")
check(controls.gate_text_values("video", "fake", values, FAKE)
      == ("no text",), "gate words")

bad_bodies = [
    {"controls": {"seed": True}},
    {"controls": {"seed": 4.0}},
    {"controls": {"seed": 11}},
    {"controls": {"strength": math.nan}},
    {"controls": {"strength": 0.3}},
    {"controls": {"look": "vivid"}},
    {"controls": {"sound": "on"}},
    {"controls": {"avoid": "x" * 21}},
    {"controls": {"unknown": 1}},
    {"seed": 1, "controls": {"seed": 2}},
    {"controls": {"look": "soft", "sound": False}},
]
for body in bad_bodies:
    check(isinstance(refused(lambda b=body: controls.validate_video(
              "fake", b, facts, FAKE)), controls.ControlError),
          f"bad settings accepted {body}")
check(isinstance(refused(lambda: controls.validate_video(
          "fake", {"controls": {"look": "soft"}},
          {**facts, "resolution": "1080p"}, FAKE)),
      controls.ControlError), "size rule ignored")
check(isinstance(refused(lambda: controls.validate_video(
          "fake", {"controls": {"strength": 0.5}},
          {**facts, "has_start": False}, FAKE)),
      controls.ControlError), "requires rule ignored")
check(isinstance(refused(lambda: controls.validate_video(
          "fake", {"controls": {"strength": 0.5}},
          {**facts, "chained": True, "segments": 2}, FAKE)),
      controls.ControlError), "chain refusal ignored")
check(isinstance(refused(lambda: controls.validate_video(
          "fake", {"controls": {"seed": 10}},
          {**facts, "chained": True, "segments": 2}, FAKE)),
      controls.ControlError), "increment bound ignored")

for broken in (
        {"x": {"controls": ({"id": "a", "type": "int", "label": "A"},
                            {"id": "a", "type": "int", "label": "B"})}},
        {"x": {"controls": ({"id": "a", "type": "int",
                             "label": "Bad-label"},)}},
        {"x": {"controls": ({"id": "a", "type": "int", "label": "A",
                             "billing": {"kind": "addon"}},)}},
        {"x": {"controls": ({"id": "a", "type": "mystery",
                             "label": "A"},)}},
):
    check(isinstance(refused(lambda b=broken: controls.validate_schema(
              video=b, image={})), ValueError),
          f"broken schema accepted {broken}")

payload = controls.apply_controls(
    {}, "video", "fake", values, "fake_builder", registry=FAKE)
check(payload == {"seed": 4, "input": {"avoid": "no text"},
                  "sound": "on", "look": "soft", "strength": 0.5},
      f"submit payload {payload}")
later = controls.apply_controls(
    {}, "video", "fake",
    {"seed": 4, "avoid": "no text", "sound": True},
    "fake_builder", segment_index=2, registry=FAKE)
check(later == {"seed": 6, "sound": "on"}, f"chain payload {later}")
check(isinstance(refused(lambda: controls.apply_controls(
          {}, "video", "fake", {"seed": 1}, "other", registry=FAKE)),
      ValueError), "builder mismatch sent")
check(isinstance(refused(lambda: controls.apply_controls(
          {"sound": "off"}, "video", "fake", {"sound": True},
          "fake_builder", registry=FAKE)), ValueError),
      "builder field overwritten")

# -- real shared validation, quote and chain ------------------------


class PinHTTPException(Exception):
    def __init__(self, status_code=None, detail=None):
        self.status_code = status_code
        self.detail = detail


ns = dict(vars(app))
ns["HTTPException"] = PinHTTPException
exec(fn_source("_api_job_params"), ns)
params_for = ns["_api_job_params"]
p = params_for({"duration_seconds": 5, "resolution": "720p",
                "aspect_ratio": "16:9", "seed": 9}, "wan3")
check(p["controls"] == {"seed": 9} and p["controls_version"] == 1
      and p["aspect_ratio"] == "16:9", f"empty settings params {p}")
try:
    params_for({"duration_seconds": 5, "resolution": "720p",
                "controls": {"unknown": 1}}, "wan3")
    check(False, "create accepted an unverified setting")
except PinHTTPException as exc:
    check(exc.status_code == 422, "settings refusal status")

ns.update({
    "api_lane_state": lambda model: {"paused": False},
    "rate_table": lambda: {
        "rates": pricing.PROVIDER_RATES_CENTS_PER_SECOND},
    "os": SimpleNamespace(environ={"K": "1"}),
    "PROVIDER_KEY_ENV": {name: "K" for name in (
        "kie", "unifically", "framehush", "fal", "vidlab",
        "spicyapi", "beatapi", "cometapi", "openrouter",
        "novita", "runway", "hotapi", "wiro")},
    "is_owner": lambda u: False,
    "included_budget_remaining": lambda u: 0.0,
    "ceiling_allows": lambda u, cap: True,
})
exec(fn_source("_quote_for"), ns)
q = ns["_quote_for"]({"plan": "free", "balance_cents": 100000},
                     "wan3", p)
check("raw_cost_cents" not in q and "cap_cents" not in q
      and set(q["audio"]) == {"native_speech", "native_audio"}
      and q["controls"] == {"seed": 9} and q["aspect_ratio"] == "16:9",
      f"quote surface {q}")
ns["api_lane_state"] = lambda model: {"paused": True}
paused = ns["_quote_for"]({"plan": "free", "balance_cents": 0},
                          "wan3", p)
check("raw_cost_cents" not in paused and "cap_cents" not in paused
      and "note" not in paused["audio"], f"paused quote {paused}")

chain = {}
chain_ns = {
    "jobs": {}, "HTTPException": PinHTTPException,
    "_now": lambda: 1000.0,
    "controls": controls,
    # Dec 22, 2026: chain segments stamp the registry's shadow
    # decision before submitting; the extracted function reads
    # the bridge from its globals, like the real app does.
    "registry_bridge": registry_bridge,
    "_chain_segment_file": lambda job, idx, url: "seg",
    "_chain_last_frame": lambda job, idx, path: "frame",
    "submit_api_job": lambda job, body, params, prompt, base: (
        chain.update({"body": body, "params": params})),
    "fail_fal_job": lambda job: (_ for _ in ()).throw(
        AssertionError("chain failed")),
}
exec(fn_source("_chain_segment_done"), chain_ns)
chain_ns["_chain_segment_done"](
    {"id": "old", "model": "wan3", "resolution": "720p",
     "chain_index": 0, "chain_plan": [5, 5], "chain_results": [],
     "prompt": "a test prompt", "base_url": ""}, "result")
check(chain["params"]["controls"] == {}
      and chain["body"]["controls"] == {},
      f"old job chain {chain}")

# -- menus, images and surfaces --------------------------------------

rates = pricing.PROVIDER_RATES_CENTS_PER_SECOND
empty = [m for m in sorted(set(app.PER_SECOND_MODELS))
         if not app.offered_lengths(m)
         or not app.offered_resolutions(m, rates)]
check(empty == [],
      f"config menu gaps moved {empty}")
check("MODEL_OPTS" not in SRC, "stale studio menu table returned")
update = SRC.split("function updateModelUI() {", 1)[1].split(
    "$('model').addEventListener", 1)[0]
check("entry.lengths" in update and "entry.resolutions" in update
      and "if (!durs.length || !res.length)" in update
      and "pricingData" not in update.split("if (api) {", 2)[-1],
      "studio menu is not config only")
for want in ("want.controls = readControls('video')",
             "controlsKey(readControls('video'))",
             "$('aspect').value !== want.aspect_ratio",
             "controls: readControls('video')",
             "body.controls = readControls('image')",
             "renderVideoControls(b.controls || {})",
             "renderImageControls(b.controls || {})",
             "label.textContent = f.label"):
    check(want in SRC, f"studio lost {want}")
# Exact composer re-pin (2026-12-19): the static video and
# image control-fields containers are gone. One renderer
# builds every model's control fields from the served config
# controls (pinned above through model_controls) into the
# composer settings sheet, for video and image alike.
check("function renderField(f) {" in SRC
      and "function fieldsByKey() {" in SRC,
      "studio lost the composer control field renderer")
aspect_listener = SRC.split(
    "$('aspect').addEventListener('change'", 1)[1][:300]
check("fetchQuote();" in aspect_listener, "shape change does not requote")
check(SRC.count('"/platform/controls.py"') == 2,
      "controls module missing from an image")
check("**controls.public_video" in fn_source("config")
      and SRC.count("**controls.public_image") == 2,
      "config settings missing")
check('"controls": model_controls(m["id"])' in SRC
      and app.model_controls("kling4")
      and app.model_controls("pixverse_v7"),
      "shipped lane choices moved")
for name in ("_quote_for", "quote_image_core", "drama_quote"):
    body = fn_source(name)
    check('"raw_cost_cents":' not in body
          and '"cap_cents":' not in body
          and "lane_audio(model)," not in body,
          f"{name} leaks an internal quote field")
check("measured_cost_cents" not in pricing.image_quote(),
      "house image quote leaks its measured cost")
check('"worst_case_cost_cents"' in fn_source("_clip_quote_for")
      and "key != \"worst_case_cost_cents\""
      in fn_source("_clip_quote_for"),
      "clip quote leaks its worst case cost")
check('"controls": dict(params.get("controls") or {})'
      in fn_source("create_api_job"), "video job snapshot")
check(fn_source("create_image_core").count(
          '"controls": dict(picked_controls)') == 2,
      "image job snapshots")
check("control_billing" not in fn_source("public_job")
      and '"controls"' not in fn_source("public_job"),
      "public job gained private settings")

if failures:
    print(f"FAIL ({len(failures)})")
    for failure in failures:
        print(" -", failure)
    sys.exit(1)
print("PASS check_controls_schema")
