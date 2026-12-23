"""Local checks for the 3D lanes (2026-12-22, APIMODELS
lanes added 2026-12-23).

The Sume parity pass: Moonfactory gains a 3D mode with
seven fal lanes, each its own named lane at a flat price
per generation. The APIMODELS pass adds twelve more
lanes on that provider's one endpoint: Tripo H3.1, P1
and P2, Hunyuan 3D 3.6 and its Flash, and the Tripo
H3.5 pair held as the unlisted alternate route behind
fal's cheaper row. These checks pin:

- exactly the nineteen lanes, each its own lane, never
  a composite, with the APIMODELS H3.5 pair the only
  lanes marked picker_listed False;
- the raw prices read 2026-12-22 from fal's live
  catalog (Tripo $0.40, Hunyuan3D v3 $0.375, Rodin
  $0.40, Rodin Fast $0.10) and 2026-12-23 from
  APIMODELS' own docs (its textured prices at the
  endpoint defaults), the standing price shape (raw
  times FRONTIER_MIN_MARKUP, the owner at raw) and the
  exact ledger;
- the controls registry shape: no settings picks this
  pass, a 1024 character prompt cap, exactly one image
  reference on the image lanes and none on the text lanes;
- the quote math through the real core, owner at raw;
- the unproven refusal: every lane stands in
  UNPROVEN_3D_LANES, so a create refuses 503 with the
  standard words before any charge, while quotes price;
- with the unproven set emptied in the stubbed world only,
  the full create path: the exact charge, the per family
  fal payload field names (image_url for Tripo,
  input_image_url for Hunyuan, image_urls for the Rodin
  pair, prompt on text lanes and beside a Rodin picture),
  the poll, the GLB settle, the full refund on failure;
- the finished file serving: a done 3D job serves its
  FILES_DIR/{id}.glb as model/gltf-binary;
- public_job naming the lane and carrying its id.

No live job ran in this pass and no provider was charged:
every submit and poll below is faked. The payloads stay
PAYLOAD-UNVERIFIED until a funded real job proves them.
This file fails on main da22914, which has no 3D lanes.

Run:  modal-venv python scratch/check_threed_lanes.py
"""
import ast
import contextlib
import json
import sys
import tempfile
import time
import uuid
from pathlib import Path

from fastapi import HTTPException

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))

import app  # noqa: E402,F401
import controls  # noqa: E402
import pricing  # noqa: E402

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)
    return cond


SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)

# --- The lane table -------------------------------------------------
LANES = pricing.THREED_LANES
APIMODELS_EXPECTED = {
    # lane: (label, provider model id, kind, raw cents)
    "apimodels_tripo_h31_text": ("Tripo H3.1 Text to 3D",
                                 "tripo-h3.1", "text", 28.0),
    "apimodels_tripo_h31_image": ("Tripo H3.1 Image to 3D",
                                  "tripo-h3.1", "image", 42.0),
    "apimodels_tripo_h35_text": ("Tripo H3.5 Text to 3D",
                                 "tripo-h3.5", "text", 56.0),
    "apimodels_tripo_h35_image": ("Tripo H3.5 Image to 3D",
                                  "tripo-h3.5", "image", 56.0),
    "apimodels_tripo_p1_text": ("Tripo P1 Text to 3D",
                                "tripo-p1", "text", 56.0),
    "apimodels_tripo_p1_image": ("Tripo P1 Image to 3D",
                                 "tripo-p1", "image", 70.0),
    "apimodels_tripo_p2_text": ("Tripo P2 Text to 3D",
                                "tripo-p2", "text", 154.0),
    "apimodels_tripo_p2_image": ("Tripo P2 Image to 3D",
                                 "tripo-p2", "image", 154.0),
    "apimodels_hunyuan36_text": ("Hunyuan 3D 3.6 Text to 3D",
                                 "hunyuan-3d-3.6", "text", 140.0),
    "apimodels_hunyuan36_image": ("Hunyuan 3D 3.6 Image to 3D",
                                  "hunyuan-3d-3.6", "image", 140.0),
    "apimodels_hunyuan36_flash_text": (
        "Hunyuan 3D 3.6 Flash Text to 3D",
        "hunyuan-3d-3.6-flash", "text", 60.0),
    "apimodels_hunyuan36_flash_image": (
        "Hunyuan 3D 3.6 Flash Image to 3D",
        "hunyuan-3d-3.6-flash", "image", 50.0),
}
UNLISTED = {"apimodels_tripo_h35_text", "apimodels_tripo_h35_image"}
check(set(LANES) == {"tripo_h35_text", "tripo_h35_image",
                     "hunyuan3d_v3_text", "hunyuan3d_v3_image",
                     "rodin25_text", "rodin25_image",
                     "rodin25_fast"} | set(APIMODELS_EXPECTED),
      f"3d lane set drifted: {sorted(LANES)}")
EXPECTED = {
    # lane: (label, endpoint, kind, raw cents)
    "tripo_h35_text": ("Tripo H3.5 Text to 3D",
                       "tripo3d/h3.5/text-to-3d", "text", 40.0),
    "tripo_h35_image": ("Tripo H3.5 Image to 3D",
                        "tripo3d/h3.5/image-to-3d", "image", 40.0),
    "hunyuan3d_v3_text": ("Hunyuan3D v3 Text to 3D",
                          "fal-ai/hunyuan3d-v3/text-to-3d",
                          "text", 37.5),
    "hunyuan3d_v3_image": ("Hunyuan3D v3 Image to 3D",
                           "fal-ai/hunyuan3d-v3/image-to-3d",
                           "image", 37.5),
    "rodin25_text": ("Rodin 2.5 Text to 3D",
                     "fal-ai/hyper3d/rodin/v2.5/text-to-3d",
                     "text", 40.0),
    "rodin25_image": ("Rodin 2.5 Image to 3D",
                      "fal-ai/hyper3d/rodin/v2.5", "image", 40.0),
    "rodin25_fast": ("Rodin 2.5 Fast Image to 3D",
                     "fal-ai/hyper3d/rodin/v2.5/fast",
                     "image", 10.0),
}
for lane_id, (label, endpoint, kind, raw) in EXPECTED.items():
    lane = LANES[lane_id]
    check(lane["label"] == label
          and lane["provider"] == "fal"
          and lane["endpoint"] == endpoint
          and lane["kind"] == kind
          and lane["unit"] == "generation"
          and float(lane["raw_cents"]) == raw,
          f"3d lane drifted: {lane_id}: {lane}")
    got_raw, got_debit = pricing.threed_lane_price(lane_id)
    check(got_raw == raw
          and got_debit == raw * pricing.FRONTIER_MIN_MARKUP,
          f"3d price shape drifted: {lane_id}")
    check(pricing.threed_lane_charge_cents(lane_id)
          == pricing.exact_cents(raw * pricing.FRONTIER_MIN_MARKUP),
          f"3d charge drifted: {lane_id}")
    own_raw, own_debit = pricing.threed_lane_price(
        lane_id, owner=True)
    check(own_raw == raw and own_debit == raw
          and pricing.threed_lane_charge_cents(
              lane_id, owner=True) == raw,
          f"the owner must pay raw on {lane_id}")
check(pricing.threed_lane_charge_cents("tripo_h35_text") == 50.0
      and pricing.threed_lane_charge_cents("hunyuan3d_v3_text")
      == 46.875
      and pricing.threed_lane_charge_cents("rodin25_fast") == 12.5,
      "the pinned 3d charges drifted")
for lane_id, (label, model_id, kind, raw) in APIMODELS_EXPECTED.items():
    lane = LANES[lane_id]
    check(lane["label"] == label
          and lane["provider"] == "apimodels"
          and lane["endpoint"] == model_id
          and lane["kind"] == kind
          and lane["unit"] == "generation"
          and float(lane["raw_cents"]) == raw,
          f"apimodels 3d lane drifted: {lane_id}: {lane}")
    check(bool(lane.get("picker_listed", True))
          == (lane_id not in UNLISTED),
          f"apimodels 3d listing drifted: {lane_id}")
    got_raw, got_debit = pricing.threed_lane_price(lane_id)
    check(got_raw == raw
          and got_debit == raw * pricing.FRONTIER_MIN_MARKUP,
          f"apimodels 3d price shape drifted: {lane_id}")
    check(pricing.threed_lane_charge_cents(lane_id)
          == pricing.exact_cents(raw * pricing.FRONTIER_MIN_MARKUP),
          f"apimodels 3d charge drifted: {lane_id}")
    own_raw, own_debit = pricing.threed_lane_price(
        lane_id, owner=True)
    check(own_raw == raw and own_debit == raw
          and pricing.threed_lane_charge_cents(
              lane_id, owner=True) == raw,
          f"the owner must pay raw on {lane_id}")
check(pricing.threed_lane_charge_cents("apimodels_tripo_h31_text")
      == 35.0
      and pricing.threed_lane_charge_cents(
          "apimodels_hunyuan36_flash_image") == 62.5
      and pricing.threed_lane_charge_cents("apimodels_tripo_p2_text")
      == 192.5,
      "the pinned apimodels 3d charges drifted")
ALL_EXPECTED = dict(EXPECTED)
ALL_EXPECTED.update(APIMODELS_EXPECTED)

# --- The controls registry ------------------------------------------
for lane_id in ALL_EXPECTED:
    entry = controls.threed_entry(lane_id)
    check(entry is not None and entry.get("prompt_max") == 1024
          and not entry.get("controls"),
          f"3d controls drifted: {lane_id}")
    pub = controls.public_threed(lane_id)
    check(pub.get("prompt_max_chars") == 1024
          and pub.get("control_fields") == [],
          f"3d public controls drifted: {lane_id}")
    if ALL_EXPECTED[lane_id][2] == "image":
        inputs = (pub.get("inputs") or {})
        check(inputs.get("references") == ["images"]
              and inputs.get("max_images") == 1,
              f"3d image inputs drifted: {lane_id}: {inputs}")
    else:
        check(not pub.get("inputs"),
              f"a 3d text lane takes no inputs: {lane_id}")
    check(controls.validate_threed(lane_id, None, {}) == {},
          f"an empty 3d settings body must validate: {lane_id}")
    try:
        controls.validate_threed(
            lane_id, {"controls": {"bogus": 1}}, {})
        check(False, f"junk settings must refuse: {lane_id}")
    except ValueError:
        pass

# --- The unproven set -------------------------------------------------
check(set(app.UNPROVEN_3D_LANES) == set(ALL_EXPECTED),
      "every 3d lane must stand unproven until a proof run")

# --- Source pins ------------------------------------------------------
for needle in ('@web.post("/api/3d/quote")',
               '@web.post("/api/3d")',
               '"threed_models": catalog["threed_models"]',
               'job.get("kind") == "3d" and job.get("threed_model")',
               '"threed_model": job.get("threed_model") or ""',
               '"model/gltf-binary"',
               "const MODES = ['Video', 'Image', 'Audio', '3D'];",
               "MODELS3D = (c.threed_models || [])",
               "function threedBody(quote)",
               "post('/api/3d/quote', threedBody(true))",
               "if (d.kind === 'threed') { await fireThreed(d); return; }",
               "async function fireThreed(d)",
               "'3d': 3",
               "['clap', 'image', 'audio', 'cube'][j]",
               "entry3d.provider === 'apimodels'",
               "'apimodels' : 'fal'",
               '"provider": lane["provider"]',
               "https://api.apimodels.app/v1/3d/generations"):
    check(needle in SRC, f"app source lost the 3d pin: {needle}")

# --- The stubbed world --------------------------------------------------
WANTED = {"_refuse_unknown_fields", "_unknown_create_fields",
          "_unknown_fields_detail", "_threed_params", "_threed_bill",
          "quote_threed_core", "create_threed_core",
          "_submit_provider_3d", "_submit_apimodels_3d",
          "_mirror_apimodels_3d", "_threed_delivery_url",
          "_settle_provider_3d", "_fail_provider_3d",
          "mirror_provider_3d", "public_job", "job_file_core"}
funcs = {}
for node in ast.walk(TREE):
    if isinstance(node, ast.FunctionDef) and node.name in WANTED:
        funcs[node.name] = ast.get_source_segment(SRC, node)
check(set(funcs) == WANTED,
      f"3d functions missing: {WANTED - set(funcs)}")

TMP = Path(tempfile.mkdtemp())
jobs = {}
users = {}
restored = []
counted = []
served = []


class Resp:
    def __init__(self, status_code=200, body=None, content=b""):
        self.status_code = status_code
        self._body = body or {}
        self.content = content

    def json(self):
        return self._body


class FakeRequests:
    """Routes every call the 3d functions make."""

    def __init__(self):
        self.posts = []
        self.mode = "ok"
        self.family = "mesh"

    def post(self, url, headers=None, json=None, timeout=None):
        self.posts.append((url, json))
        if "queue.fal.run" in url:
            return Resp(200, {"status_url": "https://q/status",
                              "response_url": "https://q/result"})
        if url == "https://api.apimodels.app/v1/3d/generations":
            return Resp(200, {"code": 200, "msg": "success",
                              "data": {"taskId": "task-1",
                                       "state": "pending"}})
        return Resp(404)

    def get(self, url, headers=None, params=None, timeout=None):
        if url == "https://api.apimodels.app/v1/3d/generations":
            if self.mode == "fail":
                return Resp(200, {"code": 200, "data": {
                    "state": "failed",
                    "failMsg": "upstream failed"}})
            return Resp(200, {"code": 200, "data": {
                "state": "completed",
                "resultUrls": [
                    "https://r2.apimodels.app/models/task-1.glb"]}})
        if url == "https://r2.apimodels.app/models/task-1.glb":
            return Resp(200, content=b"glTF-fake-model-bytes")
        if url == "https://q/status":
            if self.mode == "fail":
                return Resp(200, {"status": "FAILED"})
            return Resp(200, {"status": "COMPLETED"})
        if url == "https://q/result":
            if self.family == "glb":
                return Resp(200, {"model_glb": {
                    "url": "https://cdn/model.glb"}})
            if self.family == "urls":
                return Resp(200, {"model_urls": {
                    "glb": "https://cdn/model.glb"}})
            return Resp(200, {"model_mesh": {
                "url": "https://cdn/model.glb"}})
        if url.startswith("https://cdn/"):
            return Resp(200, content=b"glTF-fake-model-bytes")
        return Resp(404)


fake = FakeRequests()
ns = {
    "pricing": pricing, "controls": controls, "requests": fake,
    "jobs": jobs, "users": users, "json": json, "time": time,
    "uuid": uuid,
    "HTTPException": HTTPException,
    "UNPROVEN_3D_LANES": app.UNPROVEN_3D_LANES,
    "_THREED_CREATE_FIELDS": app._THREED_CREATE_FIELDS,
    "MODEL_UNAVAILABLE": app.MODEL_UNAVAILABLE,
    "MODEL_LABELS": app.MODEL_LABELS,
    "DEFAULT_MODEL": app.DEFAULT_MODEL,
    "lane_audio": app.lane_audio,
    "FILES_DIR": TMP,
    "_fal_headers": lambda: {"Authorization": "Key test"},
    "_apimodels_headers": lambda: {"Authorization": "Bearer test"},
    "_now": time.time,
    "_user_lock": lambda uid: contextlib.nullcontext(),
    "data_volume": type("DV", (), {
        "commit": staticmethod(lambda: None),
        "reload": staticmethod(lambda: None)})(),
    "is_owner": lambda user: bool(user and user.get("is_owner")),
    "is_paid": lambda user: bool(user and user.get("paid")),
    "ceiling_allows": lambda user, raw: True,
    "attempt_auto_reload": lambda user, state, **kw: None,
    "reload_fail_detail": lambda state, fallback: fallback,
    "enforce_prompt_gate": lambda *a: None,
    "count_generation": lambda user: counted.append(user["id"]),
    "_index_job": lambda job: None,
    "save_user": lambda user: users.__setitem__(
        f"id:{user['id']}", user),
    "_gallery_feed_finished": lambda job: None,
    "_restore_generation_once": lambda job, pred, platform_slot=False:
        restored.append(job["id"]) or job.__setitem__(
            "generation_restored", True),
    "job_has_thumb": lambda job: False,
    "mirror_status": lambda job: job,
    "_media_cache": lambda job: "cache",
    "_serve_file": lambda path, media_type, filename=None,
        cache_control=None, inline=False: served.append(
            (path, media_type, filename)) or (path, media_type),
}
for name, source in funcs.items():
    exec(source, ns)  # noqa: S102 - the suite's own source, stubbed world


def fresh_user(balance=1000.0, paid=True, owner=False):
    user = {"id": "u1", "paid": paid, "is_owner": owner,
            "verified": True}
    users["id:u1"] = user
    if balance:
        pricing.credit_balance_exact(user, balance)
    return user


def expect_refusal(fn, status, why):
    try:
        fn()
    except HTTPException as exc:
        check(exc.status_code == status,
              f"{why}: wanted {status}, got {exc.status_code}")
        return exc
    check(False, why)
    return None


# --- Quotes through the real core --------------------------------------
user = fresh_user()
for lane_id in ALL_EXPECTED:
    body = {"threed_model": lane_id, "prompt": "a red chair"}
    if ALL_EXPECTED[lane_id][2] == "image":
        body = {"threed_model": lane_id,
                "reference_image_urls": ["https://cdn/pic.png"]}
    quote = ns["quote_threed_core"](user, body)
    check(quote["price_cents"]
          == pricing.threed_lane_charge_cents(lane_id)
          and quote["paid_only"] is True
          and quote["unit"] == "generation",
          f"3d quote drifted: {lane_id}: {quote}")
owner = fresh_user(owner=True)
quote = ns["quote_threed_core"](
    owner, {"threed_model": "tripo_h35_text",
            "prompt": "a red chair"})
check(quote["price_cents"] == 40.0,
      f"the owner quote must be raw: {quote}")

# --- The request shape ---------------------------------------------------
expect_refusal(
    lambda: ns["_threed_params"](
        {"threed_model": "nope", "prompt": "x"}, True),
    400, "an unknown lane must refuse")
expect_refusal(
    lambda: ns["_threed_params"](
        {"threed_model": "tripo_h35_text", "prompt": "x",
         "reference_image_urls": ["https://cdn/pic.png"]}, True),
    422, "a text lane takes no picture")
expect_refusal(
    lambda: ns["_threed_params"](
        {"threed_model": "tripo_h35_text", "prompt": ""}, True),
    422, "a text lane needs its words")
expect_refusal(
    lambda: ns["_threed_params"](
        {"threed_model": "tripo_h35_text",
         "prompt": "x" * 1025}, True),
    422, "the prompt cap must hold")
expect_refusal(
    lambda: ns["_threed_params"](
        {"threed_model": "rodin25_image"}, True),
    422, "an image lane needs its picture at create")
expect_refusal(
    lambda: ns["_threed_params"](
        {"threed_model": "rodin25_image",
         "reference_image_urls": ["https://cdn/a.png",
                                   "https://cdn/b.png"]}, True),
    422, "an image lane takes one picture")
expect_refusal(
    lambda: ns["_threed_params"](
        {"threed_model": "tripo_h35_image",
         "prompt": "words beside the picture",
         "reference_image_urls": ["https://cdn/pic.png"]}, True),
    422, "the Tripo image lane takes no words")
expect_refusal(
    lambda: ns["_threed_params"](
        {"threed_model": "apimodels_tripo_h31_image",
         "prompt": "words beside the picture",
         "reference_image_urls": ["https://cdn/pic.png"]}, True),
    422, "the APIMODELS image lanes take no words")
expect_refusal(
    lambda: ns["_threed_params"](
        {"threed_model": "rodin25_image",
         "reference_image_urls": ["http://cdn/pic.png"]}, True),
    422, "a plain http picture must refuse")
params = ns["_threed_params"](
    {"threed_model": "rodin25_image", "prompt": "make it gold",
     "reference_image_urls": ["https://cdn/pic.png"]}, True)
check(params["reference_image_urls"] == ["https://cdn/pic.png"]
      and params["prompt"] == "make it gold",
      f"the Rodin pair takes words beside the picture: {params}")

# --- The unproven refusal, before any charge ------------------------------
for lane_id in ALL_EXPECTED:
    user = fresh_user()
    body = {"threed_model": lane_id, "prompt": "a red chair"}
    if ALL_EXPECTED[lane_id][2] == "image":
        body = {"threed_model": lane_id,
                "reference_image_urls": ["https://cdn/pic.png"]}
    before = pricing.balance_total_cents(user)
    exc = expect_refusal(
        lambda: ns["create_threed_core"](user, body, "127.0.0.1"),
        503, f"an unproven lane must refuse: {lane_id}")
    check(exc is not None
          and exc.detail == "This model is not open for jobs yet.",
          f"the unproven words drifted: {lane_id}")
    check(pricing.balance_total_cents(user) == before and not jobs,
          f"an unproven refusal must charge nothing: {lane_id}")

# --- The open path, in the stubbed world only ------------------------------
ns["UNPROVEN_3D_LANES"] = frozenset()

# The paid gate stands ahead of the charge too.
user = fresh_user(paid=False)
expect_refusal(
    lambda: ns["create_threed_core"](
        user, {"threed_model": "tripo_h35_text",
               "prompt": "a red chair"}, "127.0.0.1"),
    402, "an unpaid account must refuse before any charge")
check(not jobs, "an unpaid refusal must make no job")

# A short balance refuses ahead of the charge.
user = fresh_user(balance=10.0)
expect_refusal(
    lambda: ns["create_threed_core"](
        user, {"threed_model": "tripo_h35_text",
               "prompt": "a red chair"}, "127.0.0.1"),
    402, "a short balance must refuse before any charge")
check(pricing.balance_total_cents(user) == 10.0 and not jobs,
      "a short balance refusal must charge nothing")


def run_open_create(lane_id, body, family="mesh"):
    jobs.clear()
    fake.posts.clear()
    fake.mode = "ok"
    fake.family = family
    user = fresh_user()
    out = ns["create_threed_core"](user, body, "127.0.0.1")
    job = jobs[out["job_id"]]
    charge = pricing.threed_lane_charge_cents(lane_id)
    check(out["charged_cents"] == charge
          and pricing.balance_total_cents(user) == 1000.0 - charge,
          f"the open create must charge exactly once: {lane_id}")
    check(job["kind"] == "3d" and job["threed_model"] == lane_id
          and job["status"] == "running"
          and job.get("fal_status_url"),
          f"the open job record drifted: {lane_id}")
    url, sent = fake.posts[-1]
    check(url == "https://queue.fal.run/" + EXPECTED[lane_id][1],
          f"the submit url drifted: {lane_id}: {url}")
    return user, job, sent


# Text lanes send the prompt and nothing else.
for lane_id in ("tripo_h35_text", "hunyuan3d_v3_text",
                "rodin25_text"):
    _user, _job, sent = run_open_create(
        lane_id, {"threed_model": lane_id,
                  "prompt": "a red chair"})
    check(sent == {"prompt": "a red chair"},
          f"a text payload drifted: {lane_id}: {sent}")

# Tripo image sends image_url, and no prompt rides along.
_user, _job, sent = run_open_create(
    "tripo_h35_image",
    {"threed_model": "tripo_h35_image",
     "reference_image_urls": ["https://cdn/pic.png"]})
check(sent == {"image_url": "https://cdn/pic.png"},
      f"the Tripo image payload drifted: {sent}")

# Hunyuan image sends input_image_url.
_user, _job, sent = run_open_create(
    "hunyuan3d_v3_image",
    {"threed_model": "hunyuan3d_v3_image",
     "reference_image_urls": ["https://cdn/pic.png"]},
    family="glb")
check(sent == {"input_image_url": "https://cdn/pic.png"},
      f"the Hunyuan image payload drifted: {sent}")

# The Rodin pair sends image_urls, words only when written.
_user, _job, sent = run_open_create(
    "rodin25_image",
    {"threed_model": "rodin25_image", "prompt": "make it gold",
     "reference_image_urls": ["https://cdn/pic.png"]})
check(sent == {"image_urls": ["https://cdn/pic.png"],
               "prompt": "make it gold"},
      f"the Rodin image payload drifted: {sent}")
_user, _job, sent = run_open_create(
    "rodin25_fast",
    {"threed_model": "rodin25_fast",
     "reference_image_urls": ["https://cdn/pic.png"]})
check(sent == {"image_urls": ["https://cdn/pic.png"]},
      f"the Rodin fast payload drifted: {sent}")

# --- The APIMODELS open path, in the stubbed world only -------------------
def run_open_create_apimodels(lane_id, body):
    jobs.clear()
    fake.posts.clear()
    fake.mode = "ok"
    fake.family = "mesh"
    user = fresh_user()
    out = ns["create_threed_core"](user, body, "127.0.0.1")
    job = jobs[out["job_id"]]
    charge = pricing.threed_lane_charge_cents(lane_id)
    check(out["charged_cents"] == charge
          and pricing.balance_total_cents(user) == 1000.0 - charge,
          f"the apimodels create must charge exactly once: {lane_id}")
    check(job["kind"] == "3d" and job["threed_model"] == lane_id
          and job["provider"] == "apimodels"
          and job["status"] == "running"
          and job.get("apimodels_task_id") == "task-1",
          f"the apimodels job record drifted: {lane_id}")
    url, sent = fake.posts[-1]
    check(url == "https://api.apimodels.app/v1/3d/generations",
          f"the apimodels submit url drifted: {lane_id}: {url}")
    return user, job, sent


# A text lane sends the model id, the prompt and the
# textured flag the lane price is built on.
_user, _job, sent = run_open_create_apimodels(
    "apimodels_tripo_h31_text",
    {"threed_model": "apimodels_tripo_h31_text",
     "prompt": "a red chair"})
check(sent == {"model": "tripo-h3.1", "texture": True,
               "prompt": "a red chair"},
      f"the apimodels text payload drifted: {sent}")

# An image lane sends the model id and the one picture.
_user, _job, sent = run_open_create_apimodels(
    "apimodels_tripo_p1_image",
    {"threed_model": "apimodels_tripo_p1_image",
     "reference_image_urls": ["https://cdn/pic.png"]})
check(sent == {"model": "tripo-p1", "texture": True,
               "image_url": "https://cdn/pic.png"},
      f"the apimodels image payload drifted: {sent}")

# The unlisted H3.5 alternate route submits too, under
# the same model id, when the stubbed world opens it.
_user, _job, sent = run_open_create_apimodels(
    "apimodels_tripo_h35_text",
    {"threed_model": "apimodels_tripo_h35_text",
     "prompt": "a red chair"})
check(sent == {"model": "tripo-h3.5", "texture": True,
               "prompt": "a red chair"},
      f"the apimodels alternate payload drifted: {sent}")

# The poll settles an APIMODELS job: the GLB lands and
# the balance stays put.
user, job, _sent = run_open_create_apimodels(
    "apimodels_hunyuan36_flash_text",
    {"threed_model": "apimodels_hunyuan36_flash_text",
     "prompt": "a stone fox"})
ns["mirror_provider_3d"](job)
check(job["status"] == "done",
      "a finished apimodels job must settle done")
check((TMP / f"{job['id']}.glb").read_bytes()
      == b"glTF-fake-model-bytes", "the apimodels GLB must land")
check(pricing.balance_total_cents(user) == 1000.0 - 75.0,
      "an apimodels settle must not move the balance again")
pub = ns["public_job"](job)
check(pub["model"] == "Hunyuan 3D 3.6 Flash Text to 3D"
      and pub["threed_model"] == "apimodels_hunyuan36_flash_text",
      f"public_job must name the apimodels lane: {pub['model']}")

# A failed APIMODELS poll refunds in full and restores
# the generation.
restored.clear()
user, job, _sent = run_open_create_apimodels(
    "apimodels_tripo_h31_text",
    {"threed_model": "apimodels_tripo_h31_text",
     "prompt": "a red chair"})
fake.mode = "fail"
ns["mirror_provider_3d"](job)
check(job["status"] == "error", "a failed apimodels job must error")
check(pricing.balance_total_cents(user) == 1000.0,
      "a failed apimodels job must refund in full")
check(restored == [job["id"]],
      f"the apimodels generation must come back once: {restored}")
fake.mode = "ok"

# The poll settles: the GLB lands, the balance stays put,
# and the finished job serves its file as gltf binary.
user, job, _sent = run_open_create(
    "tripo_h35_text", {"threed_model": "tripo_h35_text",
                       "prompt": "a red chair"})
ns["mirror_provider_3d"](job)
check(job["status"] == "done", "a finished 3d job must settle done")
check((TMP / f"{job['id']}.glb").read_bytes()
      == b"glTF-fake-model-bytes", "the GLB file must land")
check(pricing.balance_total_cents(user) == 950.0,
      "a flat lane must not move the balance at settle")
pub = ns["public_job"](job)
check(pub["model"] == "Tripo H3.5 Text to 3D"
      and pub["threed_model"] == "tripo_h35_text",
      f"public_job must name the 3d lane: {pub['model']}")
got = ns["job_file_core"](user, job["id"])
check(got[1] == "model/gltf-binary"
      and str(got[0]).endswith(".glb"),
      f"the 3d file must serve as gltf binary: {got}")

# The model_urls fallback shape settles too.
user, job, _sent = run_open_create(
    "rodin25_text", {"threed_model": "rodin25_text",
                     "prompt": "a brass lamp"}, family="urls")
ns["mirror_provider_3d"](job)
check(job["status"] == "done",
      "the model_urls fallback must settle")

# A failed poll refunds in full and restores the generation.
restored.clear()
user, job, _sent = run_open_create(
    "hunyuan3d_v3_text", {"threed_model": "hunyuan3d_v3_text",
                          "prompt": "a stone fox"}, family="glb")
fake.mode = "fail"
ns["mirror_provider_3d"](job)
check(job["status"] == "error", "a failed 3d job must error")
check(pricing.balance_total_cents(user) == 1000.0,
      "a failed 3d job must refund in full")
check(restored == [job["id"]],
      f"the counted generation must come back once: {restored}")

# The owner creates at raw cost.
jobs.clear()
owner = fresh_user(owner=True)
out = ns["create_threed_core"](
    owner, {"threed_model": "rodin25_fast",
            "reference_image_urls": ["https://cdn/pic.png"]},
    "127.0.0.1")
check(out["charged_cents"] == 10.0
      and pricing.balance_total_cents(owner) == 990.0,
      f"the owner must create at raw cost: {out}")

if failures:
    print("FAIL")
    for failure in failures:
        print(" -", failure)
    sys.exit(1)
print("PASS check_threed_lanes")
