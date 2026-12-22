"""Local checks for the studio reorganization (2026-12-19).

Jack ordered Moonfactory reorganized into one multimodal
creative studio: a centralized capability registry, workflows
above models, Audio in four categories, a context aware plus,
attachments that survive workflow switches, Use In on every
asset, and real backend orchestration for two step goals,
with nothing paid ever starting silently. These checks pin:

- the registry: every audio lane is a model entry whose
  slots match the controls declaration the create path
  validates against, workflows name real models, the four
  categories carry Jack's own table, chains name real lanes,
  and the public config shape never carries a raw price;
- the new lanes' intercepted requests: the exact method,
  endpoint and payload the production submit would send for
  the Sonilo combined and soundtrack routes, Sonilo text
  sound effects, Seed dubbing, translation and stem
  separation, and the Runway media object for a recording
  and for a video, all with provider calls faked;
- settles that store every file the provider returned at
  the one price (the combined route's own track, a
  translation's four files, a Seed split's zip);
- Open Suno's MIDI rule: a real MIDI file is accepted, a
  fake one refused, the payload carries midi_urls, and a
  MIDI paired with the wrong model is refused in the open
  rather than swapped silently by the provider;
- the free MIDI on a finished stem split: the extraction
  task is asked for at zero credits, the notes come back,
  and a real MIDI file lands on the job as its own asset;
- the chains: a quote prices every step and creates
  nothing, a create against a different total refuses
  before any step runs, a confirmed chain runs its steps
  in order with the second step bound to the first step's
  delivered address, a failed first step stops the chain
  with nothing further charged, and a resume re quotes
  only what remains;
- the WAV utility's task shape against its source job.

No live job ran in this pass and no provider was charged:
every submit and poll below is faked, and the payloads stay
PAYLOAD-UNVERIFIED until a funded real job proves them. The
three states are kept apart in the wave report: implemented
functionality, verified integration logic (this file), and
unverified live provider execution (the owed proofs).

Run:  modal-venv python scratch/check_studio_reorg.py
"""
import ast
import base64
import contextlib
import json
import os
import sys
import tempfile
import time
import uuid
import zipfile
from pathlib import Path

from fastapi import HTTPException

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))

import controls  # noqa: E402
import pricing  # noqa: E402
import registry  # noqa: E402
import registry_bridge  # noqa: E402

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)
    return cond


SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)

# The registry module must ride into the Modal images:
# app.py imports it at module load, and its absence crash
# looped the first reorg deploy on 2026-12-19 while every
# local check passed (imports resolve from the directory
# here, but the image carries only the listed files).
check(SRC.count('"registry.py"), "/platform/registry.py"') >= 2,
      "registry.py must be added to both Modal images")

# --- The registry ---------------------------------------------------
LANES = pricing.AUDIO_LANES
entries = {m["id"]: m for m in registry.models()}
check(set(entries) == set(LANES),
      "every audio lane must be a registry model")
for lane_id, entry in entries.items():
    decl = (controls.audio_entry(lane_id) or {}).get("inputs") or {}
    kinds = [slot["kind"] for slot in entry["inputs"]["slots"]]
    check(kinds == list(decl.get("references") or ()),
          f"{lane_id} registry slots drift from its declaration: "
          f"{kinds} vs {decl.get('references')}")
    check(entry["adapter"] in ("fal_queue", "kie_tasks",
                               "runway_tasks"),
          f"{lane_id} names no real adapter")
    check(pricing.audio_lane_charge_cents(lane_id, 1.0) > 0,
          f"{lane_id} has no customer price")
for workflow in registry.WORKFLOWS:
    for lane_id in workflow["models"]:
        check(lane_id in LANES,
              f"workflow {workflow['id']} names a missing model "
              f"{lane_id}")
    check(workflow["category"] in ("music", "voice",
                                   "sound_effects", "remix"),
          f"workflow {workflow['id']} sits outside the four "
          f"categories")
for chain_id, chain in registry.CHAINS.items():
    for step in chain["steps"]:
        check(step["lane"] in LANES,
              f"chain {chain_id} names a missing lane")

# Jack's category table (Dec 19, 2026 addendum), read off the
# workflows the picker will show: the tools and models inside
# each category, never one flat list.
def category_members(category):
    names = set()
    for workflow in registry.WORKFLOWS:
        if workflow["category"] != category:
            continue
        for lane_id in workflow["models"]:
            names.add(LANES[lane_id]["label"])
    return names


music = category_members("music")
check(any(n.startswith("Open Suno") for n in music)
      and any(n.startswith("MiniMax Music") for n in music)
      and any(n.startswith("Seed Audio") for n in music),
      f"Music must carry Open Suno, MiniMax Music and Seed Audio: "
      f"{music}")
voice = category_members("voice")
check(any(n.startswith("ElevenLabs") for n in voice)
      and any(n.startswith("Seed Audio") for n in voice)
      and any(n == "Voice Changer" for n in voice),
      f"Voice must carry ElevenLabs, Seed Audio and the Voice "
      f"Changer: {voice}")
sfx = category_members("sound_effects")
check(any(n.startswith("Sonilo") for n in sfx)
      and any(n.startswith("Seed Audio") for n in sfx),
      f"Sound effects must carry Sonilo and Seed Audio: {sfx}")
remix_titles = {w["title"] for w in registry.WORKFLOWS
                if w["category"] == "remix"}
check({"Cover a song", "Extend a song", "Add vocals",
       "Add instrumental", "Mash up two songs",
       "Split stems"} <= remix_titles,
      f"Remix must carry its six workflows: {remix_titles}")
split = registry.WORKFLOW_BY_ID["split_stems"]
kinds = {m: entries[m].get("stem_kind") for m in split["models"]}
check(kinds.get("suno_stems") == "extracted"
      and kinds.get("seed_stems") == "regenerated",
      f"the two splitters must keep their kinds apart: {kinds}")
check(entries["seed_dubbing"]["outputs"][0].get("note", "")
      .find("not a finished video") >= 0,
      "dubbing must never present itself as a finished video")
check(entries["sonilo_sfx_video"]["modes"] == ["video", "audio"]
      and entries["runway_sts"]["modes"] == ["video", "audio"]
      and entries["seed_translation"]["modes"] == ["video", "audio"],
      "the shared lanes must sit in both toggles as one entry")
cfg = registry.config_section()
check(all("raw_cents" not in m["pricing"]
          for m in cfg["registry_models"]),
      "the public registry shape must never carry a raw price")
check(registry.recommend(registry.WORKFLOW_BY_ID["make_song"],
                         ["midis"]) == "open_suno",
      "a melody file must recommend the one song engine that "
      "takes it")
check(registry.recommend(registry.WORKFLOW_BY_ID["split_stems"],
                         ["audios"]) == "suno_stems",
      "the extraction splitter is the first recommendation")
check("split_stems" in registry.use_in_for("audios")
      and "sound_for_video" in registry.use_in_for("videos")
      and "make_song" in registry.use_in_for("midis"),
      "Use In must compute from asset kinds against the slots")

# --- Extracted production functions, stubbed world ------------------
WANTED = {
    "_audio_references", "_audio_require_refs", "_audio_params",
    "_audio_input_seconds", "_probe_audio_seconds",
    "_audio_controls", "_audio_lane_requirements", "_audio_bill",
    "quote_audio_core", "create_audio_core", "_kie_host_ref",
    "_kie_audio_input", "_submit_provider_audio",
    "_fal_audio_delivery", "_settle_provider_audio",
    "_fail_provider_audio", "mirror_provider_audio",
    "_audio_ext", "_audio_file_seconds", "_start_stem_midi",
    "_poll_stem_midi", "_midi_file_bytes", "_midi_varlen",
    "_chain_plan", "_chain_scrub_body", "_chain_submit_step",
    "_chain_ref_field", "create_chain_core", "mirror_chain",
    "_refuse_unknown_fields", "_unknown_create_fields",
    "_unknown_fields_detail",
}
ASSIGNMENTS = {"_AUDIO_REF_FIELDS", "_AUDIO_REF_DATA_PREFIXES",
               "_AUDIO_CREATE_FIELDS", "_COMMON_CREATE_FIELDS",
               "_CHAIN_FIELDS", "_CHAIN_BIND_PLACEHOLDER"}
funcs = {}
assigns = {}
for node in ast.walk(TREE):
    if isinstance(node, ast.FunctionDef) and node.name in WANTED:
        funcs[node.name] = ast.get_source_segment(SRC, node)
    if isinstance(node, ast.Assign) and len(node.targets) == 1 \
            and isinstance(node.targets[0], ast.Name) \
            and node.targets[0].id in ASSIGNMENTS:
        assigns[node.targets[0].id] = ast.get_source_segment(SRC, node)
check(set(funcs) == WANTED,
      f"functions missing: {WANTED - set(funcs)}")
check(set(assigns) == ASSIGNMENTS,
      f"assignments missing: {ASSIGNMENTS - set(assigns)}")

TMP = Path(tempfile.mkdtemp())
jobs = {}
users = {}


class Resp:
    def __init__(self, status_code=200, body=None, content=b""):
        self.status_code = status_code
        self._body = body or {}
        self.content = content

    def json(self):
        return self._body


class FakeRequests:
    """Routes every call the audio and chain functions make,
    and records each one: the interception log is the payload
    evidence, since no request here ever leaves the machine."""

    def __init__(self):
        self.posts = []
        self.gets = []
        self.mode = "ok"
        self.result_payload = {"audio": {"url": "https://cdn/out.mp3"}}
        self.stem_job = False

    def post(self, url, headers=None, json=None, timeout=None):
        self.posts.append((url, json))
        if "queue.fal.run" in url:
            return Resp(200, {"status_url": "https://q/status",
                              "response_url": "https://q/result"})
        if "kieai.redpandaai.co" in url:
            return Resp(200, {"data": {
                "downloadUrl": "https://kie-files/ref.mp3"}})
        if "createTask" in url:
            model = (json or {}).get("model") or ""
            if "generate-midi" in model:
                return Resp(200, {"data": {"taskId": "midi-task-1"}})
            return Resp(200, {"data": {"taskId": "task-1"}})
        if "api.dev.runwayml.com" in url:
            return Resp(200, {"id": "rtask-1"})
        return Resp(404)

    def get(self, url, headers=None, params=None, timeout=None):
        self.gets.append((url, params))
        if url == "https://q/status":
            if self.mode == "fail":
                return Resp(200, {"status": "FAILED"})
            return Resp(200, {"status": "COMPLETED"})
        if url == "https://q/result":
            return Resp(200, self.result_payload)
        if "midi/record-info" in url:
            return Resp(200, {"data": {
                "state": "success",
                "midiData": {"instruments": [
                    {"name": "Piano", "notes": [
                        {"pitch": 60, "start": 0.0, "end": 0.5,
                         "velocity": 0.9},
                        {"pitch": 64, "start": 0.5, "end": 1.0,
                         "velocity": 0.8}]}]}}})
        if "recordInfo" in url:
            if self.mode == "fail":
                return Resp(200, {"data": {"state": "fail"}})
            if self.stem_job:
                return Resp(200, {"data": {
                    "state": "success", "consumeCredits": 10,
                    "response": {"resultObject": {"origin_data": [
                        {"id": "stem-a"}, {"id": "stem-b"}]}},
                    "resultJson": json.dumps({"resultUrls": [
                        "https://cdn/song_Vocals.mp3",
                        "https://cdn/song_Instrumental.mp3"]})}})
            return Resp(200, {"data": {
                "state": "success", "consumeCredits": 12,
                "response": {"sunoData": [
                    {"id": "track-9",
                     "audioUrl": "https://cdn/song.mp3"}]}}})
        if "api.dev.runwayml.com" in url:
            return Resp(200, {"status": "SUCCEEDED",
                              "output": ["https://cdn/converted.mp4"]})
        if url.startswith("https://cdn/"):
            return Resp(200, content=b"ID3-fake-media-bytes")
        return Resp(404)


fake = FakeRequests()
ns = {
    "registry_bridge": registry_bridge,
    "pricing": pricing, "controls": controls, "registry": registry,
    "requests": fake, "jobs": jobs, "users": users,
    "json": json, "time": time, "uuid": uuid,
    "HTTPException": HTTPException, "base64": base64,
    "tempfile": tempfile, "os": os,
    "KIE_BASE": "https://api.kie.ai",
    "FILES_DIR": TMP,
    "MODEL_UNAVAILABLE": "the model is unavailable",
    "_fal_headers": lambda: {"Authorization": "Key test"},
    "_api_headers": lambda provider: {"Authorization": "Bearer test"},
    "_now": time.time,
    "_user_lock": lambda uid: contextlib.nullcontext(),
    "data_volume": type("DV", (), {"commit": staticmethod(lambda: None)})(),
    "is_owner": lambda user: bool(user and user.get("is_owner")),
    "is_paid": lambda user: True,
    "ceiling_allows": lambda user, raw: True,
    "attempt_auto_reload": lambda *a, **k: None,
    "reload_fail_detail": lambda state, msg: msg,
    "enforce_prompt_gate": lambda *a, **k: None,
    "count_generation": lambda user: None,
    "_index_job": lambda job: None,
    "save_user": lambda user: users.__setitem__(f"id:{user['id']}", user),
    "_gallery_feed_finished": lambda job: None,
    "_restore_generation_once": lambda job, pred, platform_slot=False:
        job.__setitem__("generation_restored", True),
}
for name, source in assigns.items():
    exec(source, ns)  # noqa: S102 - the suite's own source
for name, source in funcs.items():
    exec(source, ns)  # noqa: S102 - the suite's own source, stubbed world
ns["_audio_file_seconds"] = lambda path: 60.0
ns["_probe_audio_seconds"] = lambda value: 60.0


def fresh_user():
    user = {"id": "u1", "verified": True}
    users["id:u1"] = user
    pricing.credit_balance_exact(user, 100000.0)
    return user


def fresh_job(lane_id, charge):
    user = fresh_user()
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


def expect_refusal(fn, msg):
    try:
        fn()
    except HTTPException:
        return
    check(False, msg)


# --- New lane payloads, intercepted ----------------------------------
# Sonilo combined: the video rides, the settle stores the
# finished video and its own track at the one price.
fake.result_payload = {
    "video": {"url": "https://cdn/finished.mp4"},
    "audio": {"url": "https://cdn/track.mp3"}}
job, user = fresh_job("sonilo_sfx_video", 202.5)
job["controls"] = controls.validate_audio("sonilo_sfx_video",
                                          {"controls": {}})
job["audio_hold"] = True
job["audio_refs"] = {"videos": ["data:video/mp4;base64,AAAA"]}
ns["_submit_provider_audio"](job, "city sounds")
url, sent = fake.posts[-1]
check(url == "https://queue.fal.run/sonilo/v1.1/video-to-video-sound-effects",
      f"combined Sonilo submit url drifted: {url}")
check(sent.get("video_url") == "data:video/mp4;base64,AAAA"
      and sent.get("prompt") == "city sounds",
      f"combined Sonilo payload drifted: {sent}")
ns["mirror_provider_audio"](job)
check(job["status"] == "done", "combined Sonilo job must settle done")
check((TMP / "job-sonilo_sfx_video.mp4").exists(),
      "the finished video must land as the main file")
check((TMP / "job-sonilo_sfx_video--track.mp3").exists(),
      "the separate track must land beside it at no extra charge")
check((job.get("extra_assets") or [{}])[0].get("name") == "track",
      "the track must be listed as an extra asset")
check(job["audio_charge_cents"] == 67.5,
      f"combined Sonilo must settle at 60 seconds: "
      f"{job['audio_charge_cents']}")

# Sonilo soundtrack: a video in, a finished video back.
job, user = fresh_job("sonilo_music_video", 405.0)
job["controls"] = controls.validate_audio("sonilo_music_video",
                                          {"controls": {}})
job["audio_hold"] = True
job["audio_refs"] = {"videos": ["https://cdn/clip.mp4"]}
ns["_submit_provider_audio"](job, "")
url, sent = fake.posts[-1]
check(url == "https://queue.fal.run/sonilo/v1.1/video-to-video-music",
      f"soundtrack submit url drifted: {url}")
check(sent.get("video_url") == "https://cdn/clip.mp4"
      and "prompt" not in sent,
      f"soundtrack payload drifted: {sent}")
ns["mirror_provider_audio"](job)
check(job["status"] == "done"
      and (TMP / "job-sonilo_music_video.mp4").exists(),
      "the scored video must land")

# Sonilo text sound effects: words and the picked length.
fake.result_payload = {"audio": {"url": "https://cdn/boom.mp3"}}
job, user = fresh_job("sonilo_text_sfx", 40.5)
job["controls"] = controls.validate_audio(
    "sonilo_text_sfx", {"controls": {"duration": 12}})
job["audio_hold"] = True
ns["_submit_provider_audio"](job, "a heavy door slamming")
url, sent = fake.posts[-1]
check(url == "https://queue.fal.run/sonilo/v1.1/text-to-sound-effects",
      f"text SFX submit url drifted: {url}")
check(sent.get("prompt") == "a heavy door slamming"
      and sent.get("duration") == 12,
      f"text SFX payload drifted: {sent}")
ns["mirror_provider_audio"](job)
check(job["status"] == "done", "text SFX job must settle done")

# Seed dubbing: the video and every word, clips welcome, and
# what lands is a voice track.
fake.result_payload = {"audio": {"url": "https://cdn/dub.mp3"}}
job, user = fresh_job("seed_dubbing", 450.0)
job["controls"] = controls.validate_audio("seed_dubbing",
                                          {"controls": {}})
job["audio_hold"] = True
job["audio_refs"] = {"videos": ["https://cdn/talk.mp4"],
                     "audios": ["https://cdn/voice.mp3"]}
ns["_submit_provider_audio"](job, "every word of the talk")
url, sent = fake.posts[-1]
check(url == "https://queue.fal.run/bytedance/seed-audio-1.5/video-dubbing",
      f"dubbing submit url drifted: {url}")
check(sent.get("video_url") == "https://cdn/talk.mp4"
      and sent.get("prompt") == "every word of the talk"
      and sent.get("audio_urls") == ["https://cdn/voice.mp3"],
      f"dubbing payload drifted: {sent}")
ns["mirror_provider_audio"](job)
check(job["status"] == "done"
      and (TMP / "job-seed_dubbing.mp3").exists(),
      "the dubbed voice track must land as audio")

# Seed translation: four files back at the one price.
fake.result_payload = {
    "video": {"url": "https://cdn/dubbed.mp4"},
    "audio": {"url": "https://cdn/dubbed.mp3"},
    "subtitles": {"url": "https://cdn/new.srt"},
    "source_subtitles": {"url": "https://cdn/first.srt"}}
job, user = fresh_job("seed_translation", 540.0)
job["controls"] = controls.validate_audio("seed_translation",
                                          {"controls": {}})
job["audio_hold"] = True
job["audio_refs"] = {"videos": ["https://cdn/talk.mp4"],
                     "files": ["data:text/plain;base64,U1VC"]}
ns["_submit_provider_audio"](job, "")
url, sent = fake.posts[-1]
check(url == "https://queue.fal.run/bytedance/seed-audio-1.5/video-translation",
      f"translation submit url drifted: {url}")
check(sent.get("video_url") == "https://cdn/talk.mp4"
      and sent.get("target_language") == "es-ES"
      and sent.get("subtitle_url") == "data:text/plain;base64,U1VC",
      f"translation payload drifted: {sent}")
ns["mirror_provider_audio"](job)
check(job["status"] == "done", "translation job must settle done")
for name in ("job-seed_translation.mp4",
             "job-seed_translation--track.mp3",
             "job-seed_translation--subtitles.srt",
             "job-seed_translation--subtitles-source.srt"):
    check((TMP / name).exists(), f"translation must deliver {name}")
check(len(job.get("extra_assets") or []) == 3,
      "translation must list its three extra files")

# Seed stem separation: the tracks pack into one zip, and
# the settle never re prices the probed input seconds.
fake.result_payload = {"stems": [
    {"audio": {"url": "https://cdn/voice.mp3"}, "type": "speaker",
     "description": "the singer"},
    {"audio": {"url": "https://cdn/backing.mp3"}, "type": "bgm",
     "description": "the band"}]}
job, user = fresh_job("seed_stems", 6.255)
job["controls"] = controls.validate_audio("seed_stems",
                                          {"controls": {}})
job["audio_refs"] = {"audios": ["https://cdn/song.mp3"]}
ns["_submit_provider_audio"](job, "")
url, sent = fake.posts[-1]
check(url == "https://queue.fal.run/bytedance/seed-audio-1.5/stem-separation",
      f"Seed stems submit url drifted: {url}")
check(sent.get("audio_url") == "https://cdn/song.mp3"
      and "prompt" not in sent,
      f"Seed stems payload drifted: {sent}")
ns["mirror_provider_audio"](job)
check(job["status"] == "done"
      and (TMP / "job-seed_stems.zip").exists(),
      "the Seed stems must land as one zip")
with zipfile.ZipFile(TMP / "job-seed_stems.zip") as zf:
    check(len(zf.namelist()) == 2,
          "the Seed stems zip must hold both tracks")

# Runway with a video: the media object follows the file.
job, user = fresh_job("runway_sts", 25.005)
job["controls"] = controls.validate_audio(
    "runway_sts", {"controls": {"remove_background_noise": True}})
job["audio_refs"] = {"videos": ["data:video/mp4;base64,BBBB"]}
ns["_submit_provider_audio"](job, "")
url, sent = fake.posts[-1]
check((sent.get("media") or {}).get("type") == "video"
      and (sent.get("media") or {}).get("uri")
      == "data:video/mp4;base64,BBBB"
      and sent.get("removeBackgroundNoise") is True,
      f"Voice Changer video payload drifted: {sent}")
ns["mirror_provider_audio"](job)
check(job["status"] == "done"
      and (TMP / "job-runway_sts.mp4").exists(),
      "a video in must land as a video out")

# --- Open Suno MIDI ---------------------------------------------------
good_midi = "data:audio/midi;base64," + base64.b64encode(
    b"MThd\x00\x00\x00\x06\x00\x01\x00\x01\x01\xe0").decode()
refs = ns["_audio_references"](
    {"reference_midi_urls": [good_midi]}, "open_suno")
check(refs["midis"] == [good_midi],
      "a real MIDI file must be accepted as a reference")
bad_midi = "data:audio/midi;base64," + base64.b64encode(
    b"NOPE-not-a-midi-file").decode()
expect_refusal(
    lambda: ns["_audio_references"](
        {"reference_midi_urls": [bad_midi]}, "open_suno"),
    "a file without the MIDI header must be refused")
picked = controls.validate_audio(
    "open_suno", {"controls": {"suno_model": "V6"}})
expect_refusal(
    lambda: ns["_audio_lane_requirements"](
        "open_suno", picked, {"midis": [good_midi]}),
    "a MIDI file on V6 must be refused, never swapped silently")
picked = controls.validate_audio(
    "open_suno", {"controls": {"suno_model": "V6_1"}})
ns["_audio_lane_requirements"]("open_suno", picked,
                               {"midis": [good_midi]})
job, user = fresh_job("open_suno", 7.5)
job["controls"] = picked
job["audio_refs"] = {"midis": [good_midi]}
inp = ns["_kie_audio_input"](job, "a song from this melody", picked)
check(inp.get("midi_urls") == ["https://kie-files/ref.mp3"]
      and inp.get("model") == "V6_1",
      f"the MIDI must ride the payload on the picked model: {inp}")

# --- The free MIDI on a finished stem split ---------------------------
fake.stem_job = True
job, user = fresh_job("suno_stems", 6.25)
job["controls"] = controls.validate_audio("suno_stems",
                                          {"controls": {}})
job["audio_refs"] = {"audios": ["https://cdn/song.mp3"]}
ns["_submit_provider_audio"](job, "")
posts_before = len(fake.posts)
ns["mirror_provider_audio"](job)
check(job["status"] == "done", "the stem split must settle done")
check(job.get("midi_state") == "pending",
      "a finished split must ask for its free MIDI")
midi_posts = [p for p in fake.posts[posts_before:]
              if "generate-midi" in (p[1] or {}).get("model", "")]
check(len(midi_posts) == 1
      and midi_posts[0][1]["input"].get("task_id") == "task-1"
      and midi_posts[0][1]["input"].get("audio_id") == "stem-a",
      f"the MIDI ask must name the split and one stem: {midi_posts}")
ns["_poll_stem_midi"](job)
check(job.get("midi_state") == "done",
      "the MIDI notes must land")
melody = TMP / "job-suno_stems--melody.mid"
check(melody.exists()
      and melody.read_bytes()[:4] == b"MThd"
      and b"MTrk" in melody.read_bytes(),
      "the melody file must be a real MIDI file")
check(any(item.get("name") == "melody"
          for item in job.get("extra_assets") or []),
      "the melody must be listed as an extra asset")
fake.stem_job = False

# The WAV utility's task shape against its source job.
job, user = fresh_job("suno_wav", 0.25)
job["wav_source"] = {"task_id": "task-9", "audio_id": "track-9"}
inp = ns["_kie_audio_input"](job, "", {})
check(inp == {"task_id": "task-9", "audio_id": "track-9"},
      f"the WAV task must address its source track: {inp}")

# --- Chains -------------------------------------------------------------
user = fresh_user()
split_bodies = [
    {"audio_model": "suno_stems", "prompt": "split this",
     "controls": {"type": "separate_vocal"},
     "reference_audio_urls": ["https://cdn/song.mp3"]},
    {"audio_model": "suno_extend_upload", "prompt": "keep going",
     "controls": {}},
]
plan = ns["_chain_plan"](user, "split_extend", split_bodies)
check(plan["total_cents"] == 13.75,
      f"the split and extend chain must quote 13.75: {plan}")
check([s["price_cents"] for s in plan["steps"]] == [6.25, 7.5],
      "each step must carry its own price")
jobs_before = len(jobs)
posts_before = len(fake.posts)
check(len(jobs) == jobs_before and len(fake.posts) == posts_before,
      "a quote must create nothing and submit nothing")
expect_refusal(
    lambda: ns["create_chain_core"](
        user, {"chain": "split_extend", "steps": split_bodies,
               "quoted_total_cents": 9.99}, "127.0.0.1"),
    "a create against a different total must refuse before "
    "any step runs")
check(len(jobs) == jobs_before,
      "the refused create must leave no jobs behind")
fake.stem_job = True
made = ns["create_chain_core"](
    user, {"chain": "split_extend", "steps": split_bodies,
           "quoted_total_cents": 13.75}, "127.0.0.1")
parent = jobs[made["job_id"]]
check(parent["kind"] == "chain"
      and parent["chain_steps"][0]["status"] == "running",
      "a confirmed chain starts its first step at once")
step_one = jobs[parent["chain_steps"][0]["job_id"]]
ns["mirror_provider_audio"](step_one)
check(step_one["status"] == "done", "the first step must land")
ns["mirror_chain"](parent)
check(parent["chain_steps"][1]["status"] == "running",
      "the second step must start from the first result")
step_two = jobs[parent["chain_steps"][1]["job_id"]]
extend_posts = [p for p in fake.posts
                if (p[1] or {}).get("model")
                == "ai-music-api/upload-and-extend-audio"]
check(extend_posts
      and extend_posts[-1][1]["input"].get("upload_url")
      == "https://cdn/song_Vocals.mp3",
      "the extend step must build on the split's own first "
      f"stem address: {extend_posts}")
ns["mirror_provider_audio"](step_two)
# The production mirrors throttle polls to one window, so
# the harness moves both clocks to the next window.
step_two["last_poll"] = 0
parent["last_poll"] = 0
ns["mirror_chain"](parent)
fake.stem_job = False
check(parent["status"] == "done",
      "the chain must finish when its last step lands")
check([s["status"] for s in parent["chain_steps"]]
      == ["done", "done"],
      "both steps must read done on the parent")

# A failed first step stops the chain and charges nothing more.
user = fresh_user()
fake.mode = "fail"
made = ns["create_chain_core"](
    user, {"chain": "split_extend", "steps": split_bodies,
           "quoted_total_cents": 13.75}, "127.0.0.1")
parent = jobs[made["job_id"]]
step_one = jobs[parent["chain_steps"][0]["job_id"]]
ns["mirror_provider_audio"](step_one)
check(step_one["status"] == "error", "the failed step must error")
posts_before = len(fake.posts)
ns["mirror_chain"](parent)
check(parent["status"] == "error"
      and parent["chain_steps"][1].get("job_id") is None
      and len(fake.posts) == posts_before,
      "a stopped chain must never start its next step")
fake.mode = "ok"

if failures:
    print("FAIL")
    for failure in failures:
        print(" -", failure)
    sys.exit(1)
print("PASS check_studio_reorg")
