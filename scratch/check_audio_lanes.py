"""Local checks for the audio lanes (2026-12-18).

Jack named five audio models from a YouArt screenshot and
ordered each wired as its own named lane at the cheapest
verified route we already hold. These checks pin:

- exactly the five named lanes, each its own lane, never a
  composite: ElevenLabs v3, Seed Audio 1.5, Seed Audio 1.0
  and MiniMax Music 2.0 on fal, Open Suno on Kie;
- the verified raw prices read 2026-12-18 from the winning
  providers' own pages (fal model pages for the four fal
  lanes, the Kie music API page for Open Suno), the standing
  price shape (raw x FRONTIER_MIN_MARKUP, owner at raw) and
  the exact sub-cent ledger, since audio units are fractions
  of a cent by nature;
- billing in each model's real unit: per 1000 characters for
  speech, per delivered output second with a hold at the
  model's own maximum for the Seed Audio lanes, per
  generation flat for the two music lanes;
- no audio lane is free and none rides the free budget: the
  config shelf marks every audio lane paid only;
- each lane's real controls only, validated through the
  shared controls registry, with customer copy carrying no
  colon, semicolon or dash;
- mocked submit and poll runs per lane: the fal queue shape
  for the four fal lanes, the Kie createTask shape for Open
  Suno, a settle that releases the unused part of an output
  second hold, and a failure that refunds in full.

No live job ran in this pass and no provider was charged:
every submit and poll below is faked. The payloads stay
PAYLOAD-UNVERIFIED until a funded real job proves them.

Run:  modal-venv python scratch/check_audio_lanes.py
"""
import ast
import contextlib
import json
import sys
import tempfile
import time
from pathlib import Path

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
LANES = pricing.AUDIO_LANES
check(set(LANES) == {"elevenlabs_v3", "seed_audio_15",
                     "seed_audio_10", "open_suno",
                     "minimax_music2"},
      f"audio lane set drifted: {sorted(LANES)}")
EXPECTED = {
    # lane: (label, provider, endpoint, unit, raw cents)
    "elevenlabs_v3": ("ElevenLabs v3", "fal",
                      "fal-ai/elevenlabs/tts/eleven-v3",
                      "1000_characters", 10.0),
    "seed_audio_15": ("Seed Audio 1.5", "fal",
                      "bytedance/seed-audio-1.5/text-to-audio",
                      "output_second", 0.25),
    "seed_audio_10": ("Seed Audio 1.0", "fal",
                      "bytedance/seed-audio-1.0",
                      "output_second", 0.3125),
    "open_suno": ("Open Suno", "kie", "ai-music-api/generate",
                  "generation", 6.0),
    "minimax_music2": ("MiniMax Music 2.0", "fal",
                       "fal-ai/minimax-music/v2",
                       "generation", 3.0),
}
for lane_id, (label, provider, endpoint, unit, raw) in EXPECTED.items():
    lane = LANES[lane_id]
    check(lane["label"] == label, f"{lane_id} label drifted")
    check(lane["provider"] == provider, f"{lane_id} provider drifted")
    check(lane["endpoint"] == endpoint, f"{lane_id} endpoint drifted")
    check(lane["unit"] == unit, f"{lane_id} unit drifted")
    check(lane["raw_cents"] == raw,
          f"{lane_id} raw price drifted: {lane['raw_cents']}")
    check(not lane.get("free"), f"{lane_id} must never be free")
check(LANES["seed_audio_15"]["max_output_seconds"] == 360,
      "Seed Audio 1.5 output cap drifted")
check(LANES["seed_audio_10"]["max_output_seconds"] == 120,
      "Seed Audio 1.0 output cap drifted")

# --- Exact price math ----------------------------------------------
check(pricing.audio_lane_quantity("elevenlabs_v3", text="x" * 2000) == 2.0,
      "character quantity must count thousands of characters")
check(pricing.audio_lane_price("elevenlabs_v3", 2.0) == (20.0, 25.0),
      "ElevenLabs v3 2000 characters must price raw 20, customer 25")
check(pricing.audio_lane_charge_cents("elevenlabs_v3", 2.0, owner=True) == 20.0,
      "the owner pays raw on ElevenLabs v3")
check(pricing.audio_lane_cap("seed_audio_15") == (90.0, 112.5),
      "Seed Audio 1.5 hold must be its 360 second maximum")
check(pricing.audio_lane_cap("seed_audio_10") == (37.5, 46.875),
      "Seed Audio 1.0 hold must be its 120 second maximum")
check(pricing.audio_lane_price("seed_audio_15", 60.0) == (15.0, 18.75),
      "Seed Audio 1.5 at 60 seconds must price raw 15, customer 18.75")
check(pricing.audio_lane_price("seed_audio_10", 60.0) == (18.75, 23.4375),
      "Seed Audio 1.0 at 60 seconds must price raw 18.75, customer 23.4375")
check(pricing.audio_lane_charge_cents("open_suno", 1.0) == 7.5,
      "Open Suno must charge 7.5 cents a song")
check(pricing.audio_lane_charge_cents("open_suno", 1.0, owner=True) == 6.0,
      "the owner pays raw on Open Suno")
check(pricing.audio_lane_charge_cents("minimax_music2", 1.0) == 3.75,
      "MiniMax Music 2.0 must charge 3.75 cents a song")
check(pricing.audio_lane_charge_cents("minimax_music2", 1.0, owner=True) == 3.0,
      "the owner pays raw on MiniMax Music 2.0")

# --- Controls -------------------------------------------------------
check(controls.validate_schema() is True, "controls schema must validate")
BANNED = (":", ";", "-", "–", "—")
for lane_id in LANES:
    pub = controls.public_audio(lane_id)
    check(pub["controls_version"] == controls.CONTROLS_VERSION,
          f"{lane_id} public controls carry no version")
    check(pub["prompt_max_chars"], f"{lane_id} serves no prompt cap")
    for field in pub["control_fields"]:
        for text in [field["label"], field.get("help") or ""] + \
                [o["label"] for o in field.get("options") or []]:
            check(not any(b in text for b in BANNED),
                  f"{lane_id} copy carries a banned mark: {text!r}")
el = controls.validate_audio("elevenlabs_v3", {"controls": {}})
check("voice" not in el,
      "an unpicked ElevenLabs voice must stay unset so fal uses its own")
el2 = controls.validate_audio("elevenlabs_v3",
                              {"controls": {"voice": "Aria"}})
check(el2.get("voice") == "Aria", "a picked ElevenLabs voice must ride")
try:
    controls.validate_audio("elevenlabs_v3",
                            {"controls": {"voice": "Nobody"}})
    check(False, "an unknown ElevenLabs voice must be refused")
except controls.ControlError:
    pass
mm = controls.validate_audio(
    "minimax_music2",
    {"controls": {"sample_rate": "44100", "format": "flac"}})
payload = {}
controls.apply_controls(payload, "audio", "minimax_music2", mm, "fal")
check(payload == {"audio_setting": {"sample_rate": "44100",
                                     "format": "flac"}},
      f"MiniMax nested settings drifted: {payload}")
suno = controls.validate_audio("open_suno", {"controls": {}})
check(suno.get("custom_mode") is False and suno.get("model") is None
      or suno.get("suno_model") == "V6",
      "Open Suno defaults must ride along for the Kie task")

# --- Source pins -----------------------------------------------------
for needle in ('@web.post("/api/audio/quote")',
               '@web.post("/api/audio")',
               '"audio_models": catalog["audio_models"]',
               'job.get("kind") == "audio" and job.get("audio_model")',
               'id="mode-audio"', 'id="audio-opts"',
               'id="audio-control-fields"',
               "if (audioMode) return buildAudio();",
               "if (d.kind === 'audio') { await fireAudio(d); return; }"):
    check(needle in SRC, f"app source lost the audio pin: {needle}")

# --- Mocked submit, poll, settle, fail -------------------------------
WANTED = {"_audio_ext", "_submit_provider_audio",
          "_settle_provider_audio", "_fail_provider_audio",
          "mirror_provider_audio", "_audio_file_seconds"}
funcs = {}
for node in ast.walk(TREE):
    if isinstance(node, ast.FunctionDef) and node.name in WANTED:
        funcs[node.name] = ast.get_source_segment(SRC, node)
check(set(funcs) == WANTED, f"audio functions missing: {WANTED - set(funcs)}")

TMP = Path(tempfile.mkdtemp())
jobs = {}
users = {}
restored = []


class Resp:
    def __init__(self, status_code=200, body=None, content=b""):
        self.status_code = status_code
        self._body = body or {}
        self.content = content

    def json(self):
        return self._body


class FakeRequests:
    """Routes every call the audio functions make."""

    def __init__(self):
        self.posts = []
        self.mode = "ok"

    def post(self, url, headers=None, json=None, timeout=None):
        self.posts.append((url, json))
        if "queue.fal.run" in url:
            return Resp(200, {"status_url": "https://q/status",
                              "response_url": "https://q/result"})
        if "createTask" in url:
            return Resp(200, {"data": {"taskId": "task-1"}})
        return Resp(404)

    def get(self, url, headers=None, params=None, timeout=None):
        if url == "https://q/status":
            if self.mode == "fail":
                return Resp(200, {"status": "FAILED"})
            return Resp(200, {"status": "COMPLETED"})
        if url == "https://q/result":
            return Resp(200, {"audio": {"url": "https://cdn/out.mp3"}})
        if "recordInfo" in url:
            if self.mode == "fail":
                return Resp(200, {"data": {"state": "fail"}})
            return Resp(200, {"data": {
                "state": "success", "consumeCredits": 12,
                "response": {"sunoData": [
                    {"audioUrl": "https://cdn/song.mp3"}]}}})
        if url.startswith("https://cdn/"):
            return Resp(200, content=b"ID3-fake-audio-bytes")
        return Resp(404)


fake = FakeRequests()
ns = {
    "pricing": pricing, "controls": controls, "requests": fake,
    "jobs": jobs, "users": users, "json": json, "time": time,
    "KIE_BASE": "https://api.kie.ai",
    "FILES_DIR": TMP,
    "_fal_headers": lambda: {"Authorization": "Key test"},
    "_api_headers": lambda provider: {"Authorization": "Bearer test"},
    "_now": time.time,
    "_user_lock": lambda uid: contextlib.nullcontext(),
    "data_volume": type("DV", (), {"commit": staticmethod(lambda: None)})(),
    "is_owner": lambda user: bool(user and user.get("is_owner")),
    "save_user": lambda user: users.__setitem__(f"id:{user['id']}", user),
    "_gallery_feed_finished": lambda job: None,
    "_restore_generation_once": lambda job, pred, platform_slot=False:
        restored.append(job["id"]) or job.__setitem__(
            "generation_restored", True),
}
for name, source in funcs.items():
    exec(source, ns)  # noqa: S102 - the suite's own source, stubbed world
ns["_audio_file_seconds"] = lambda path: 60.0


def fresh_job(lane_id, charge):
    user = {"id": "u1"}
    users["id:u1"] = user
    pricing.credit_balance_exact(user, 1000.0)
    pricing.debit_balance_exact(user, charge)
    job = {"id": f"job-{lane_id}", "user_id": "u1", "kind": "audio",
           "audio_model": lane_id,
           "provider": pricing.AUDIO_LANES[lane_id]["provider"],
           "status": "running", "last_poll": 0,
           "audio_charge_cents": charge,
           "audio_raw_cents": charge / 1.25,
           "controls": {}, "generation_counted": True,
           "free_tier": False}
    jobs[job["id"]] = job
    return job, user


# fal speech lane: submit shape, poll, settle at the fixed price.
job, user = fresh_job("elevenlabs_v3", 25.0)
job["controls"] = controls.validate_audio(
    "elevenlabs_v3", {"controls": {"voice": "Aria"}})
ns["_submit_provider_audio"](job, "hello world")
url, sent = fake.posts[-1]
check(url == "https://queue.fal.run/fal-ai/elevenlabs/tts/eleven-v3",
      f"ElevenLabs submit url drifted: {url}")
check(sent.get("text") == "hello world" and sent.get("voice") == "Aria",
      f"ElevenLabs payload drifted: {sent}")
ns["mirror_provider_audio"](job)
check(job["status"] == "done", "ElevenLabs job must settle done")
check((TMP / "job-elevenlabs_v3.mp3").exists(), "ElevenLabs file must land")
check(pricing.balance_total_cents(user) == 975.0,
      "a fixed price lane must not move the balance at settle")

# fal output second lane: the hold releases down to the real seconds.
job, user = fresh_job("seed_audio_15", 112.5)
job["controls"] = controls.validate_audio("seed_audio_15", {"controls": {}})
job["audio_hold"] = True
ns["_submit_provider_audio"](job, "rain on a tin roof")
url, sent = fake.posts[-1]
check(sent.get("prompt") == "rain on a tin roof",
      f"Seed Audio payload drifted: {sent}")
ns["mirror_provider_audio"](job)
check(job["status"] == "done", "Seed Audio 1.5 job must settle done")
check(job.get("duration_seconds") == 60.0, "settle must record the seconds")
check(job["audio_charge_cents"] == 18.75,
      f"Seed Audio 1.5 must settle at 60 seconds: {job['audio_charge_cents']}")
check(pricing.balance_total_cents(user) == 1000.0 - 18.75,
      "the unused hold must come back at settle")

# fal failure: full refund, generation restored once.
fake.mode = "fail"
job, user = fresh_job("seed_audio_10", 46.875)
job["controls"] = controls.validate_audio("seed_audio_10", {"controls": {}})
ns["_submit_provider_audio"](job, "a kettle whistling")
ns["mirror_provider_audio"](job)
check(job["status"] == "error", "a failed Seed Audio job must error")
check(pricing.balance_total_cents(user) == 1000.0,
      "a failed audio job must refund in full")
check(restored == ["job-seed_audio_10"],
      f"the counted generation must come back once: {restored}")
fake.mode = "ok"

# fal music lane: lyrics ride their own field.
job, user = fresh_job("minimax_music2", 3.75)
job["controls"] = controls.validate_audio("minimax_music2", {"controls": {}})
job["audio_lyrics"] = "la la la the chorus line"
ns["_submit_provider_audio"](job, "warm folk with fiddle")
url, sent = fake.posts[-1]
check(sent.get("lyrics_prompt") == "la la la the chorus line",
      f"MiniMax lyrics drifted: {sent}")
ns["mirror_provider_audio"](job)
check(job["status"] == "done", "MiniMax Music job must settle done")

# Kie music lane: createTask shape, recordInfo poll, credit readback.
job, user = fresh_job("open_suno", 7.5)
job["controls"] = controls.validate_audio("open_suno", {"controls": {}})
ns["_submit_provider_audio"](job, "a song about the road")
url, sent = fake.posts[-1]
check(url == "https://api.kie.ai/api/v1/jobs/createTask",
      f"Open Suno submit url drifted: {url}")
check(sent.get("model") == "ai-music-api/generate",
      f"Open Suno task model drifted: {sent}")
inp = sent.get("input") or {}
check(inp.get("prompt") == "a song about the road"
      and inp.get("custom_mode") is False
      and inp.get("instrumental") is False
      and inp.get("model") == "V6",
      f"Open Suno input drifted: {inp}")
check(job.get("provider_task_id") == "task-1", "Open Suno task id must stick")
ns["mirror_provider_audio"](job)
check(job["status"] == "done", "Open Suno job must settle done")
check(job.get("provider_settled_cents") == 6.0,
      "Kie credits must read back at half a cent each")

if failures:
    print("FAIL")
    for failure in failures:
        print(" -", failure)
    sys.exit(1)
print("PASS check_audio_lanes")
