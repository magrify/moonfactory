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

Reference wave (2026-12-19) supersedes the five lane pin
above: the first declaration wave had every lane text only,
and fal's own schemas plus Kie's Suno docs proved that
wrong. The shelf now holds thirteen lanes: the original
five (Seed Audio 1.5 and 1.0 and Open Suno now declaring
the reference inputs their routes really take), the Kie
Suno upload family (cover, upload extension, add vocals,
add instrumental, mashup, stem separation priced by mode),
Sonilo video sound effects on fal, and Runway speech to
speech billed per probed input second. These checks pin
the new set, the reference declarations, the payload
shapes, the stem zip settle and the input second price.

Run:  modal-venv python scratch/check_audio_lanes.py
"""
import ast
import base64
import contextlib
import json
import os
import sys
import tempfile
import time
import zipfile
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
LANES = pricing.AUDIO_LANES
# Studio reorganization supersession (2026-12-19): the
# thirteen lane pin above grew by the lanes the Phase 1
# audit proved reachable and unwired: the Sonilo combined
# and soundtrack routes, Sonilo text sound effects, Seed
# Audio dubbing, translation and stem separation, and the
# WAV conversion utility. The thirteen original lanes are
# unchanged in name, route and price.
# Voxtral supersession (2026-12-22): Mistral direct speech
# joins the shelf as its own lane, quotable and unproven.
check(set(LANES) == {"elevenlabs_v3", "voxtral_mini_tts_31",
                     "seed_audio_15",
                     "seed_audio_10", "open_suno",
                     "minimax_music2", "suno_cover",
                     "suno_extend_upload", "suno_add_vocals",
                     "suno_add_instrumental", "suno_mashup",
                     "suno_stems", "sonilo_sfx", "runway_sts",
                     "sonilo_sfx_video", "sonilo_music_video",
                     "sonilo_text_sfx", "seed_dubbing",
                     "seed_translation", "seed_stems",
                     "suno_wav"},
      f"audio lane set drifted: {sorted(LANES)}")
EXPECTED = {
    # lane: (label, provider, endpoint, unit, raw cents)
    "elevenlabs_v3": ("ElevenLabs v3", "fal",
                      "fal-ai/elevenlabs/tts/eleven-v3",
                      "1000_characters", 10.0),
    "voxtral_mini_tts_31": ("Voxtral Mini TTS 3.1", "mistral",
                      "voxtral-mini-tts-3-1",
                      "1000_characters", 1.3),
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
    "suno_cover": ("Suno Cover", "kie",
                   "ai-music-api/upload-and-cover-audio",
                   "generation", 6.0),
    "suno_extend_upload": ("Suno Extend a Song", "kie",
                           "ai-music-api/upload-and-extend-audio",
                           "generation", 6.0),
    "suno_add_vocals": ("Suno Add Vocals", "kie",
                        "ai-music-api/add-vocals",
                        "generation", 6.0),
    "suno_add_instrumental": ("Suno Add Instrumental", "kie",
                              "ai-music-api/add-instrumental",
                              "generation", 6.0),
    "suno_mashup": ("Suno Mashup", "kie", "ai-music-api/mashup",
                    "generation", 6.0),
    "suno_stems": ("Suno Stem Splitter", "kie",
                   "ai-music-api/separate-vocals",
                   "generation", 5.0),
    "sonilo_sfx": ("Sonilo Video Sound Effects", "fal",
                   "sonilo/v1.1/video-to-sound-effects",
                   "output_second", 0.9),
    "runway_sts": ("Voice Changer", "runway", "speech_to_speech",
                   "input_second", 0.3334),
    # Reorganization lanes (2026-12-19), each read from the
    # provider's own schema and price pages that day.
    "sonilo_sfx_video": ("Sonilo Finished Video with Sound", "fal",
                         "sonilo/v1.1/video-to-video-sound-effects",
                         "output_second", 0.9),
    "sonilo_music_video": ("Sonilo Video Soundtrack", "fal",
                           "sonilo/v1.1/video-to-video-music",
                           "output_second", 0.9),
    "sonilo_text_sfx": ("Sonilo Sound Effects", "fal",
                        "sonilo/v1.1/text-to-sound-effects",
                        "output_second", 0.18),
    "seed_dubbing": ("Seed Audio Dubbing", "fal",
                     "bytedance/seed-audio-1.5/video-dubbing",
                     "output_second", 1.0),
    "seed_translation": ("Seed Audio Translation", "fal",
                         "bytedance/seed-audio-1.5/video-translation",
                         "output_second", 1.5),
    "seed_stems": ("Seed Audio Stem Splitter", "fal",
                   "bytedance/seed-audio-1.5/stem-separation",
                   "input_second", 0.0834),
    "suno_wav": ("Suno WAV Conversion", "kie",
                 "ai-music-api/convert-to-wav-format",
                 "generation", 0.2),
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
check(LANES["sonilo_sfx"]["max_output_seconds"] == 480,
      "Sonilo output cap drifted")
check(LANES["runway_sts"]["max_input_seconds"] == 600,
      "Voice Changer input cap drifted")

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
for lane_id in ("suno_cover", "suno_extend_upload", "suno_add_vocals",
                "suno_add_instrumental", "suno_mashup"):
    check(pricing.audio_lane_charge_cents(lane_id, 1.0) == 7.5,
          f"{lane_id} must charge 7.5 cents a job")
    check(pricing.audio_lane_charge_cents(lane_id, 1.0, owner=True) == 6.0,
          f"the owner pays raw on {lane_id}")
check(pricing.audio_lane_raw_cents("suno_stems", {"type": "separate_vocal"}) == 5.0,
      "stem split raw for vocals plus backing drifted")
check(pricing.audio_lane_raw_cents("suno_stems", {"type": "split_stem_advanced"}) == 10.0,
      "stem split raw for one stem drifted")
check(pricing.audio_lane_raw_cents("suno_stems", {"type": "split_stem"}) == 25.0,
      "stem split raw for all stems drifted")
check(pricing.audio_lane_charge_cents(
        "suno_stems", 1.0,
        raw_cents=pricing.audio_lane_raw_cents("suno_stems", {"type": "split_stem"})) == 31.25,
      "an all stems split must charge 31.25 cents")
check(pricing.audio_lane_cap("sonilo_sfx") == (432.0, 540.0),
      "Sonilo hold must be its 480 second maximum")
check(pricing.audio_lane_quantity("runway_sts", input_seconds=60.0) == 60.0,
      "input second quantity must count the recording seconds")
check(pricing.audio_lane_charge_cents("runway_sts", 60.0) == 25.005,
      "a 60 second voice conversion must charge 25.005 cents")
check(pricing.audio_lane_charge_cents("runway_sts", 60.0, owner=True) == 20.004,
      "the owner pays raw on the Voice Changer")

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

# --- Length controls (2026-12-22) -----------------------------------
# Exactly two lanes take a length the customer picks, each
# on its provider's own schema: Open Suno (the Kie
# duration, custom mode only) and Sonilo text sound
# effects (the fal duration). fal's live OpenAPI document
# for Seed Audio 1.5 (read 2026-12-22) carries no duration
# field, so the Seed Audio pair declares none, and
# neither does any other lane: speech follows its text,
# the upload family follows its source recording, and the
# video sound lanes follow their video.
for lane_id in LANES:
    ids = [r["id"] for r in
           (controls.audio_entry(lane_id) or {}).get("controls") or ()]
    check(("duration" in ids) == (lane_id in ("open_suno",
                                              "sonilo_text_sfx")),
          f"{lane_id} length control presence drifted: {ids}")


def _record(lane_id, cid):
    for record in (controls.audio_entry(lane_id) or {}
                   ).get("controls") or ():
        if record["id"] == cid:
            return record
    return {}


suno_dur = _record("open_suno", "duration")
check(suno_dur.get("type") == "int" and suno_dur.get("min") == 10
      and suno_dur.get("max") == 360
      and suno_dur.get("submit") == {"builder": "kie",
                                     "field": "duration"},
      f"Open Suno length record drifted: {suno_dur}")
sonilo_dur = _record("sonilo_text_sfx", "duration")
check(sonilo_dur.get("type") == "number"
      and sonilo_dur.get("min") == 0.5
      and sonilo_dur.get("max") == 180
      and sonilo_dur.get("step") == 0.5
      and sonilo_dur.get("submit") == {"builder": "fal",
                                       "field": "duration"},
      f"Sonilo length record drifted: {sonilo_dur}")
picked_fx = controls.validate_audio(
    "sonilo_text_sfx", {"controls": {"duration": 12.5}})
fx_payload = {"prompt": "rain"}
controls.apply_controls(fx_payload, "audio", "sonilo_text_sfx",
                        picked_fx, "fal")
check(fx_payload.get("duration") == 12.5,
      f"a picked Sonilo length must reach the fal payload: {fx_payload}")
unpicked_fx = controls.validate_audio(
    "sonilo_text_sfx", {"controls": {}})
fx_payload2 = {"prompt": "rain"}
controls.apply_controls(fx_payload2, "audio", "sonilo_text_sfx",
                        unpicked_fx, "fal")
check("duration" not in fx_payload2,
      "an unpicked Sonilo length must stay home")

# --- Reference declarations (2026-12-19) ------------------------------
def declared(lane_id):
    return controls.public_audio(lane_id).get("inputs") or {}

check(declared("elevenlabs_v3") == {},
      "ElevenLabs v3 must stay text only on its fal route")
check(declared("minimax_music2") == {},
      "MiniMax Music must stay text only on its fal route")
s15 = declared("seed_audio_15")
check(s15.get("references") == ["audios", "images"]
      and s15.get("max_audios") == 6 and s15.get("max_images") == 1
      and s15.get("exclusive_refs") is True,
      f"Seed Audio 1.5 declaration drifted: {s15}")
s10 = declared("seed_audio_10")
check(s10.get("max_audios") == 3 and s10.get("exclusive_refs") is True,
      f"Seed Audio 1.0 declaration drifted: {s10}")
osuno = declared("open_suno")
# Superseded 2026-12-19 by the studio reorganization: a
# MIDI file is a fourth reference kind on Open Suno, capped
# at one, its model lock enforced at create.
check(osuno.get("references") == ["images", "videos", "audios", "midis"]
      and osuno.get("max_images") == 5 and osuno.get("max_videos") == 1
      and osuno.get("max_midis") == 1
      and osuno.get("reference_total") == 10,
      f"Open Suno declaration drifted: {osuno}")
for lane_id, minimum in (("suno_cover", 1), ("suno_extend_upload", 1),
                         ("suno_add_vocals", 1),
                         ("suno_add_instrumental", 1),
                         ("suno_mashup", 2), ("suno_stems", 1)):
    decl = declared(lane_id)
    check(decl.get("references") == ["audios"]
          and decl.get("min_audios") == minimum,
          f"{lane_id} declaration drifted: {decl}")
# Superseded 2026-12-19: the voice changer takes a video
# as well as a recording, one file in all, its minimum
# counted across both kinds as Runway's reference defines.
sts_decl = declared("runway_sts")
check(sts_decl.get("references") == ["audios", "videos"]
      and sts_decl.get("min_total") == 1
      and sts_decl.get("reference_total") == 1,
      f"runway_sts declaration drifted: {sts_decl}")
check(declared("sonilo_sfx").get("min_videos") == 1,
      "Sonilo must require its video")
try:
    controls.validate_audio("suno_add_vocals", {"controls": {}})
    check(False, "add vocals must refuse a create with no title")
except controls.ControlError:
    pass
voc = controls.validate_audio(
    "suno_add_vocals",
    {"controls": {"title": "Night Drive", "style": "Synthwave",
                  "negative_tags": "silence"}})
check(voc.get("suno_model") == "V6",
      "add vocals must carry the Suno model default")
stems = controls.validate_audio("suno_stems", {"controls": {}})
check(stems.get("type") == "separate_vocal",
      "the stem split must default to vocals plus backing")
sts = controls.validate_audio("runway_sts", {"controls": {}})
check(sts.get("voice") == "victoria",
      "the Voice Changer must carry its voice default")

# --- Source pins -----------------------------------------------------
for needle in ('@web.post("/api/audio/quote")',
               '@web.post("/api/audio")',
               '"audio_models": catalog["audio_models"]',
               'job.get("kind") == "audio" and job.get("audio_model")',
               # Exact composer re-pin (2026-12-19): the
               # static audio pane is gone. Audio is the
               # composer's third mode; its lanes and
               # workflows build from the served config, its
               # control fields render through the shared
               # field renderer, and its references ride the
               # composer attachment tray.
               # Superseded 2026-12-22 by the 3D mode: the
               # composer gained a fourth mode, so the pin
               # now carries all four names.
               "const MODES = ['Video', 'Image', 'Audio', '3D'];",
               "function renderField(f) {",
               "function roles() {",
               "function renderAudioRefs()",
               "function pickAudioRefFile(kind)",
               "if (audioMode) return buildAudio();",
               "if (d.kind === 'audio') { await fireAudio(d); return; }",
               "https://kieai.redpandaai.co/api/file-base64-upload",
               "https://api.dev.runwayml.com/v1/",
               '"audio_extra_urls"'):
    check(needle in SRC, f"app source lost the audio pin: {needle}")

# --- Mocked submit, poll, settle, fail -------------------------------
WANTED = {"_audio_ext", "_fal_audio_delivery", "_submit_provider_audio",
          "_settle_provider_audio", "_fail_provider_audio",
          "mirror_provider_audio", "_audio_file_seconds",
          "_kie_audio_input", "_kie_host_ref", "_audio_bill",
          "_audio_references", "_audio_require_refs",
          "_audio_input_seconds", "_probe_audio_seconds"}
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
        self.stems = False

    def post(self, url, headers=None, json=None, timeout=None):
        self.posts.append((url, json))
        if "queue.fal.run" in url:
            return Resp(200, {"status_url": "https://q/status",
                              "response_url": "https://q/result"})
        if "kieai.redpandaai.co" in url:
            return Resp(200, {"data": {
                "downloadUrl": "https://kie-files/ref.mp3"}})
        if "createTask" in url:
            return Resp(200, {"data": {"taskId": "task-1"}})
        if "api.dev.runwayml.com" in url:
            return Resp(200, {"id": "rtask-1"})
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
            if self.stems:
                return Resp(200, {"data": {
                    "state": "success", "consumeCredits": 10,
                    "resultJson": json.dumps({"resultUrls": [
                        "https://cdn/song_Vocals.mp3",
                        "https://cdn/song_Instrumental.mp3"]})}})
            return Resp(200, {"data": {
                "state": "success", "consumeCredits": 12,
                "response": {"sunoData": [
                    {"audioUrl": "https://cdn/song.mp3"}]}}})
        if "api.dev.runwayml.com" in url:
            return Resp(200, {"status": "SUCCEEDED",
                              "output": ["https://cdn/converted.mp3"]})
        if url.startswith("https://cdn/"):
            return Resp(200, content=b"ID3-fake-audio-bytes")
        return Resp(404)


fake = FakeRequests()
ns = {
    "pricing": pricing, "controls": controls, "requests": fake,
    "jobs": jobs, "users": users, "json": json, "time": time,
    "HTTPException": HTTPException, "base64": base64,
    "tempfile": tempfile, "os": os,
    "_AUDIO_REF_FIELDS": (
        ("images", "reference_image_urls", "image"),
        ("videos", "reference_video_urls", "video"),
        ("audios", "reference_audio_urls", "audio"),
        ("midis", "reference_midi_urls", "midi"),
        ("files", "reference_file_urls", "file")),
    "_AUDIO_REF_DATA_PREFIXES": {
        "images": ("data:image/",),
        "videos": ("data:video/",),
        "audios": ("data:audio/",),
        "midis": ("data:audio/midi", "data:audio/mid",
                  "data:application/octet-stream"),
        "files": ("data:text/", "data:application/"),
    },
    "KIE_BASE": "https://api.kie.ai",
    "PROVIDER_KEY_ENV": {"mistral": "MISTRAL_API_KEY"},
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

# --- Reference wave mocked runs (2026-12-19) ---------------------------
# Seed Audio references ride the fal payload in the schema's own
# fields: clips as audio_urls, one image as image_url.
job, user = fresh_job("seed_audio_15", 112.5)
job["controls"] = controls.validate_audio("seed_audio_15", {"controls": {}})
job["audio_refs"] = {"audios": ["data:audio/mpeg;base64,AAAA",
                                "https://cdn/ref2.mp3"]}
ns["_submit_provider_audio"](job, "rain in the style of the clips")
url, sent = fake.posts[-1]
check(sent.get("audio_urls") == ["data:audio/mpeg;base64,AAAA",
                                 "https://cdn/ref2.mp3"],
      f"Seed Audio reference payload drifted: {sent}")
check("image_url" not in sent, "audio refs must not invent an image")
job, user = fresh_job("seed_audio_10", 46.875)
job["controls"] = controls.validate_audio("seed_audio_10", {"controls": {}})
job["audio_refs"] = {"images": ["data:image/png;base64,BBBB"]}
ns["_submit_provider_audio"](job, "a room like the picture")
url, sent = fake.posts[-1]
check(sent.get("image_url") == "data:image/png;base64,BBBB"
      and "audio_urls" not in sent,
      f"Seed Audio image payload drifted: {sent}")

# The reference validator reads each lane's own declaration.
refs = ns["_audio_references"](
    {"reference_audio_urls": ["https://cdn/a.mp3"]}, "suno_cover")
check(refs["audios"] == ["https://cdn/a.mp3"], "cover refs must read")
for body, lane_id, why in (
        ({"reference_audio_urls": ["https://cdn/a.mp3"],
          "reference_image_urls": ["https://cdn/a.png"]},
         "seed_audio_15", "Seed Audio takes one kind at a time"),
        ({"reference_image_urls": ["https://cdn/a.png"] * 6},
         "open_suno", "Open Suno takes five images at most"),
        ({"reference_audio_urls": ["https://cdn/a.mp3"]},
         "elevenlabs_v3", "a text only lane takes no files"),
        ({"reference_video_urls": ["https://cdn/a.mp4"]},
         "suno_cover", "a cover takes audio, not video")):
    try:
        ns["_audio_references"](body, lane_id)
        check(False, why)
    except HTTPException:
        pass
try:
    ns["_audio_require_refs"](
        "suno_mashup", {"audios": ["https://cdn/a.mp3"],
                        "videos": [], "images": []})
    check(False, "a mashup needs two recordings")
except HTTPException:
    pass
secs = ns["_audio_input_seconds"](
    {"reference_audio_seconds": 42},
    pricing.AUDIO_LANES["runway_sts"], {"audios": ["data:attached"]})
check(secs == 42.0,
      "a quote reads the measured length of the attached recording")
secs = ns["_audio_input_seconds"](
    {}, pricing.AUDIO_LANES["runway_sts"],
    {"audios": ["data:audio/mpeg;base64,AAAA"]})
check(secs == 60.0, "a create probes the recording itself")

# Open Suno references ride the simple mode, hosted first, and
# the custom only settings stay home.
job, user = fresh_job("open_suno", 7.5)
job["controls"] = controls.validate_audio("open_suno", {"controls": {}})
job["audio_refs"] = {"audios": ["data:audio/mpeg;base64,AAAA"]}
ns["_submit_provider_audio"](job, "")
url, sent = fake.posts[-1]
inp = sent.get("input") or {}
check(inp.get("audio_urls") == ["https://kie-files/ref.mp3"],
      f"Open Suno references must be hosted first: {inp}")
check(inp.get("custom_mode") is False and inp.get("model") == "V6",
      f"Open Suno references must ride the simple mode: {inp}")
check("duration" not in inp and "style_weight" not in inp
      and "audio_weight" not in inp,
      f"custom only settings must not ride with references: {inp}")

# Suno Cover: the recording is hosted, then the task carries it.
job, user = fresh_job("suno_cover", 7.5)
job["controls"] = controls.validate_audio("suno_cover", {"controls": {}})
job["audio_refs"] = {"audios": ["data:audio/mpeg;base64,AAAA"]}
ns["_submit_provider_audio"](job, "")
url, sent = fake.posts[-1]
check(sent.get("model") == "ai-music-api/upload-and-cover-audio",
      f"Suno Cover task model drifted: {sent}")
inp = sent.get("input") or {}
check(inp.get("upload_url") == "https://kie-files/ref.mp3"
      and inp.get("instrumental") is False
      and inp.get("model") == "V6",
      f"Suno Cover input drifted: {inp}")
ns["mirror_provider_audio"](job)
check(job["status"] == "done", "Suno Cover job must settle done")

# Suno Mashup: both hosted recordings ride as the list.
job, user = fresh_job("suno_mashup", 7.5)
job["controls"] = controls.validate_audio(
    "suno_mashup",
    {"controls": {"style": "Jazz", "title": "Two into One"}})
job["audio_refs"] = {"audios": ["data:audio/mpeg;base64,AAAA",
                                "https://cdn/other.mp3"]}
ns["_submit_provider_audio"](job, "")
inp = (fake.posts[-1][1] or {}).get("input") or {}
check(inp.get("upload_url_list") == ["https://kie-files/ref.mp3",
                                     "https://cdn/other.mp3"],
      f"Suno Mashup input drifted: {inp}")

# Stem split: every stem the task returns lands in one zip.
fake.stems = True
job, user = fresh_job("suno_stems", 6.25)
job["controls"] = controls.validate_audio("suno_stems", {"controls": {}})
job["audio_refs"] = {"audios": ["data:audio/mpeg;base64,AAAA"]}
ns["_submit_provider_audio"](job, "")
inp = (fake.posts[-1][1] or {}).get("input") or {}
check(inp.get("audio_url") == "https://kie-files/ref.mp3"
      and inp.get("type") == "separate_vocal",
      f"stem split input drifted: {inp}")
ns["mirror_provider_audio"](job)
check(job["status"] == "done", "stem split job must settle done")
zpath = TMP / "job-suno_stems.zip"
check(zpath.exists(), "the stems must land as one zip")
if zpath.exists():
    with zipfile.ZipFile(zpath) as zf:
        check(sorted(zf.namelist()) == ["song_Instrumental.mp3",
                                        "song_Vocals.mp3"],
              f"zip stems drifted: {zf.namelist()}")
fake.stems = False

# Sonilo: the video rides the fal payload, and the settle
# prices the delivered seconds against the hold.
job, user = fresh_job("sonilo_sfx", 540.0)
job["controls"] = controls.validate_audio("sonilo_sfx", {"controls": {}})
job["audio_hold"] = True
job["audio_refs"] = {"videos": ["data:video/mp4;base64,AAAA"]}
ns["_submit_provider_audio"](job, "city sounds")
url, sent = fake.posts[-1]
check(url == "https://queue.fal.run/sonilo/v1.1/video-to-sound-effects",
      f"Sonilo submit url drifted: {url}")
check(sent.get("video_url") == "data:video/mp4;base64,AAAA",
      f"Sonilo payload drifted: {sent}")
ns["mirror_provider_audio"](job)
check(job["status"] == "done", "Sonilo job must settle done")
check(job["audio_charge_cents"] == 67.5,
      f"Sonilo must settle at 60 delivered seconds: "
      f"{job['audio_charge_cents']}")

# Sonilo text sound effects: the picked length rides the
# fal payload, and the bill holds at the pick, because fal
# bills this endpoint per second of the duration it is
# handed (its own model page, read 2026-12-22). No pick
# keeps the maximum hold, the owner pays raw at the pick,
# and a length handed to a lane that declares none (Seed
# Audio 1.5, whose live fal schema has no such field)
# changes nothing.
bill = ns["_audio_bill"]({}, "sonilo_text_sfx", "rain",
                         picked={"duration": 12.5})
check(bill["quantity"] == 12.5 and bill["hold"] is True
      and bill["raw_cents"] == 2.25
      and bill["charge_cents"] == pricing.audio_lane_charge_cents(
          "sonilo_text_sfx", 12.5),
      f"a picked Sonilo length must price the quote: {bill}")
bill = ns["_audio_bill"]({}, "sonilo_text_sfx", "rain", picked={})
check(bill["quantity"] == 180.0
      and bill["charge_cents"] == pricing.audio_lane_cap(
          "sonilo_text_sfx")[1],
      f"an unpicked Sonilo job keeps the maximum hold: {bill}")
bill = ns["_audio_bill"]({"is_owner": True}, "sonilo_text_sfx",
                         "rain", picked={"duration": 12.5})
check(bill["charge_cents"] == 2.25,
      f"the owner pays raw at the pick: {bill}")
bill = ns["_audio_bill"]({}, "seed_audio_15", "rain",
                         picked={"duration": 30})
check(bill["quantity"] == 360.0 and bill["charge_cents"] == 112.5,
      f"a lane with no length control keeps the maximum hold: {bill}")
job, user = fresh_job("sonilo_text_sfx", 2.8125)
job["controls"] = controls.validate_audio(
    "sonilo_text_sfx", {"controls": {"duration": 12.5}})
ns["_submit_provider_audio"](job, "heavy rain on a tin roof")
url, sent = fake.posts[-1]
check(url == "https://queue.fal.run/sonilo/v1.1/text-to-sound-effects",
      f"Sonilo text effects submit url drifted: {url}")
check(sent.get("duration") == 12.5,
      f"the picked length must reach the fal payload: {sent}")
ns["mirror_provider_audio"](job)
check(job["status"] == "done",
      "Sonilo text effects job must settle done")

# Voice Changer: Runway task shape, poll, settle at the price
# the probed seconds fixed at create.
job, user = fresh_job("runway_sts", 25.005)
job["controls"] = controls.validate_audio("runway_sts", {"controls": {}})
job["audio_refs"] = {"audios": ["data:audio/mpeg;base64,AAAA"]}
ns["_submit_provider_audio"](job, "")
url, sent = fake.posts[-1]
check(url == "https://api.dev.runwayml.com/v1/speech_to_speech",
      f"Voice Changer submit url drifted: {url}")
# Superseded 2026-12-19 by the studio reorganization:
# Runway's current reference defines the media object, not
# the flat audioUri the first wave sent, so the pin below
# asserts the documented shape, audio type for a recording.
check(sent.get("model") == "eleven_multilingual_sts_v2"
      and (sent.get("media") or {}).get("type") == "audio"
      and (sent.get("media") or {}).get("uri")
      == "data:audio/mpeg;base64,AAAA"
      and (sent.get("voice") or {}).get("presetId") == "victoria"
      and sent.get("removeBackgroundNoise") is False,
      f"Voice Changer payload drifted: {sent}")
check(job.get("provider_task_id") == "rtask-1",
      "the Runway task id must stick")
ns["mirror_provider_audio"](job)
check(job["status"] == "done", "Voice Changer job must settle done")
check((TMP / "job-runway_sts.mp3").exists(),
      "the converted recording must land")

if failures:
    print("FAIL")
    for failure in failures:
        print(" -", failure)
    sys.exit(1)
print("PASS check_audio_lanes")
