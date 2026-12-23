#!/usr/bin/env python3
"""Voxtral Mini TTS 3.1 lane check (2026-12-22).

Mistral direct speech wired from Mistral's own docs and
pricing page (read 2026-12-22): POST /v1/audio/speech with
model voxtral-mini-tts-3-1, input, voice_id and
response_format, the finished audio back base64 in
audio_data, 43 preset voices, expressiveness 1.0 to 4.0,
formats mp3 (default), wav, flac, opus and pcm, priced at
$13 per million characters. fal carries no Mistral models,
so Mistral direct is the only route. The account holds no
API subscription or key yet and funding never gates
wiring, so the lane lists and quotes now, creates refuse
503 before any charge as unproven, and the dispatch reads
MISTRAL_API_KEY from the secret store at runtime so the
key landing needs no redeploy. No network, no provider
call, no spend: the submit runs against stubs and the
payload stays PAYLOAD-UNVERIFIED until a funded proof job
Jack approves.

Run:  modal-venv python scratch/check_voxtral_tts.py
"""
import ast
import base64
import contextlib
import json
import os
import sys
import tempfile
import time
from pathlib import Path

from fastapi import HTTPException

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))

import app  # noqa: E402,F401
import controls  # noqa: E402
import pricing  # noqa: E402
import registry  # noqa: E402

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)
    return cond


MID = "voxtral_mini_tts_31"
SRC = (ROOT / "platform" / "app.py").read_text()

# --- The lane ---------------------------------------------------
lane = pricing.AUDIO_LANES.get(MID) or {}
check(lane.get("label") == "Voxtral Mini TTS 3.1",
      "the lane is named Voxtral Mini TTS 3.1")
check(lane.get("provider") == "mistral",
      "the lane routes to Mistral direct")
check(lane.get("endpoint") == "voxtral-mini-tts-3-1",
      "the endpoint is Mistral's model id")
check(lane.get("kind") == "speech" and lane.get("unit")
      == "1000_characters", "the lane bills speech by character")
check(lane.get("raw_cents") == 1.3,
      "$13 per million characters is 1.3 cents per thousand")
check(not lane.get("free") and not lane.get("utility"),
      "the lane is a paid shelf lane, never free")
check(MID in app.UNPROVEN_AUDIO_LANES,
      "the lane stands unproven, creates refused")
check(app.PROVIDER_KEY_ENV.get("mistral") == "MISTRAL_API_KEY",
      "the key reads from the secret store name")
check(app.MODEL_TAGLINES.get(MID)
      == "Mistral speech in 39 languages with 43 preset voices.",
      "the lane carries its card line")
check("voxtral_mini_tts_31" in SRC
      and "'voxtral_mini_tts_31'" in SRC.split("AUDIO_ORDER")[1][:400],
      "the picker order carries the lane beside ElevenLabs")
check("if (p('voxtral')) return 'mistral';" in SRC,
      "the picker row resolves to the Mistral lab")
logo = ROOT / "platform" / "cinematic" / "logos" / "mistral.svg"
check(logo.exists(), "the Mistral logo file exists")
if logo.exists():
    svg = logo.read_text()
    for color in ("#FFD800", "#FFAF00", "#FF8205", "#FA500F",
                  "#E10500"):
        check(color in svg, f"the logo carries its {color} band")
    check("<rect width=\"24\" height=\"24\"" not in svg,
          "the logo carries no white box background")

entry = registry.model_entry(MID)
check(entry["lab"] == "Mistral" and entry["categories"] == ["voice"],
      "the registry names the lab and voice category")
check(entry["adapter"] == "mistral_speech",
      "the registry names the adapter")
speak = [w for w in registry.WORKFLOWS if w["id"] == "speak_text"][0]
check(MID in speak["models"], "the Speak text workflow lists the lane")
check(any("cloning" in gap for gap in entry["known_gaps"]),
      "the unwired cloning gap is named, not hidden")

# --- Price math -------------------------------------------------
check(pricing.audio_lane_quantity(MID, text="x" * 2000) == 2.0,
      "character quantity counts thousands of characters")
check(pricing.audio_lane_price(MID, 2.0) == (2.6, 3.25),
      "2000 characters price raw 2.6, customer 3.25")
check(pricing.audio_lane_charge_cents(MID, 1.0) == 1.625,
      "1000 characters charge 1.625 cents at the standard markup")
check(pricing.audio_lane_charge_cents(MID, 1.0, owner=True) == 1.3,
      "the owner pays raw")
check(pricing.audio_lane_charge_cents(
        MID, pricing.audio_lane_quantity(MID, text="x" * 137))
      == pricing.exact_cents(1.3 * 0.137 * 1.25),
      "a 137 character job charges the exact fraction")
check(pricing.audio_lane_cap(MID) == (None, None),
      "a character lane has no hold above its exact price")

# --- Controls ---------------------------------------------------
check(controls.validate_schema() is True,
      "controls schema must validate")
records = (controls.audio_entry(MID) or {}).get("controls") or ()
labels = [r["label"] for r in records]
check(labels == sorted(labels),
      f"settings sit in alphabetical label order: {labels}")
check(labels == ["Expressiveness", "File type", "Language", "Voice"],
      f"only verified fields ride: {labels}")
voice = [r for r in records if r["id"] == "voice"][0]
check(len(voice["options"]) == 43,
      "all 43 documented preset voices ride")
check(voice["default"] == "voice_478" and voice["send_default"],
      "a voice always sends, as the endpoint requires one")
fmt = [r for r in records if r["id"] == "response_format"][0]
check([o[0] for o in fmt["options"]]
      == ["mp3", "wav", "flac", "opus", "pcm"]
      and fmt["default"] == "mp3",
      "the five documented formats ride, mp3 default")
picked = controls.validate_audio(MID, {"controls": {}})
check(picked.get("voice") == "voice_478"
      and picked.get("response_format") == "mp3"
      and "language" not in picked
      and "expressiveness" not in picked,
      f"defaults ride and unpicked optionals stay home: {picked}")
picked2 = controls.validate_audio(MID, {"controls": {
    "voice": "voice_3150", "language": "fr",
    "expressiveness": 2.5, "response_format": "wav"}})
payload = {"model": "voxtral-mini-tts-3-1", "input": "Bonjour"}
controls.apply_controls(payload, "audio", MID, picked2, "mistral")
check(payload == {"model": "voxtral-mini-tts-3-1",
                  "input": "Bonjour", "voice_id": "voice_3150",
                  "language": "fr", "expressiveness": 2.5,
                  "response_format": "wav"},
      f"the Mistral payload shape drifted: {payload}")
for bad in ({"voice": "voice_9999"}, {"language": "en-GB"},
            {"language": "ur"}, {"expressiveness": 9},
            {"response_format": "aac"}):
    try:
        controls.validate_audio(MID, {"controls": bad})
        check(False, f"an undocumented pick must refuse: {bad}")
    except controls.ControlError:
        pass

# --- Stubbed create, quote and dispatch -------------------------
WANTED = {"_audio_params", "_audio_references", "_audio_require_refs",
          "_audio_input_seconds", "_probe_audio_seconds",
          "_audio_lane_requirements", "_audio_controls",
          "_audio_bill", "quote_audio_core", "create_audio_core",
          "_submit_provider_audio", "_settle_provider_audio",
          "_fail_provider_audio", "_audio_ext",
          "_audio_file_seconds"}
funcs = {}
for node in ast.walk(ast.parse(SRC)):
    if isinstance(node, ast.FunctionDef) and node.name in WANTED:
        funcs[node.name] = ast.get_source_segment(SRC, node)
check(set(funcs) == WANTED, f"audio functions missing: {WANTED - set(funcs)}")

TMP = Path(tempfile.mkdtemp())
jobs, users, restored = {}, {}, []
posts = []


class Resp:
    def __init__(self, status_code=200, body=None):
        self.status_code = status_code
        self._body = body or {}
        self.content = b""

    def json(self):
        return self._body


class FakeRequests:
    def post(self, url, headers=None, json=None, timeout=None):
        posts.append((url, headers, json))
        return Resp(200, {"audio_data": base64.b64encode(
            b"ID3-voxtral-bytes").decode()})

    def get(self, url, headers=None, timeout=None):
        return Resp(404)


ns = {
    "pricing": pricing, "controls": controls,
    "requests": FakeRequests(), "jobs": jobs, "users": users,
    "json": json, "time": time, "os": os, "base64": base64,
    "HTTPException": HTTPException, "registry": registry,
    "UNPROVEN_AUDIO_LANES": app.UNPROVEN_AUDIO_LANES,
    "PROVIDER_KEY_ENV": app.PROVIDER_KEY_ENV,
    "MODEL_UNAVAILABLE": "unavailable",
    "_AUDIO_CREATE_FIELDS": app._AUDIO_CREATE_FIELDS
    if hasattr(app, "_AUDIO_CREATE_FIELDS") else None,
    "_refuse_unknown_fields": lambda body, fields: None,
    "_audio_references": None,  # replaced by the real one below
    "enforce_prompt_gate": lambda *a, **k: None,
    "is_paid": lambda user: True,
    "is_owner": lambda user: bool(user and user.get("is_owner")),
    "ceiling_allows": lambda user, raw: True,
    "attempt_auto_reload": lambda user, state, needed_cents=None: None,
    "reload_fail_detail": lambda state, detail: detail,
    "save_user": lambda user: users.__setitem__(f"id:{user['id']}", user),
    "_index_job": lambda job: None,
    "count_generation": lambda user: user.__setitem__(
        "counted", user.get("counted", 0) + 1),
    "_now": time.time,
    "_user_lock": lambda uid: contextlib.nullcontext(),
    "FILES_DIR": TMP,
    "data_volume": type("DV", (), {"commit": staticmethod(lambda: None)})(),
    "_api_headers": lambda provider: {
        "Authorization": "Bearer test", "Content-Type": "application/json"},
    "_fal_headers": lambda: {"Authorization": "Key test"},
    "KIE_BASE": "https://api.kie.ai",
    "_kie_audio_input": lambda job, prompt, picked: {},
    "_gallery_feed_finished": lambda job: None,
    "_restore_generation_once": lambda job, pred, platform_slot=False:
        restored.append(job["id"]),
    "uuid": __import__("uuid"),
}
# _audio_references reads the ref field tables from app scope
# (the same literals check_audio_lanes stubs).
ns["_AUDIO_REF_FIELDS"] = (
    ("images", "reference_image_urls", "image"),
    ("videos", "reference_video_urls", "video"),
    ("audios", "reference_audio_urls", "audio"),
    ("midis", "reference_midi_urls", "midi"),
    ("files", "reference_file_urls", "file"))
ns["_AUDIO_REF_DATA_PREFIXES"] = {
    "images": ("data:image/",), "videos": ("data:video/",),
    "audios": ("data:audio/",),
    "midis": ("data:audio/midi", "data:audio/mid",
              "data:application/octet-stream"),
    "files": ("data:text/", "data:application/")}
for name, source in funcs.items():
    exec(source, ns)  # noqa: S102 - the suite's own source, stubbed world
ns["_audio_file_seconds"] = lambda path: 3.0
# The routing stamp is shadow data and never gates a create.
import registry_bridge  # noqa: E402
ns["registry_bridge"] = registry_bridge

user = {"id": "u1", "verified": True}
users["id:u1"] = user
pricing.credit_balance_exact(user, 1000.0)
body = {"audio_model": MID, "prompt": "x" * 2000, "controls": {}}
quote = ns["quote_audio_core"](user, dict(body))
check(quote["price_cents"] == 3.25 and quote["hold"] is False
      and quote["unit"] == "1000_characters"
      and quote["paid_only"] is True,
      f"the quote prices 2000 characters exactly: {quote}")
check(pricing.balance_total_cents(user) == 1000.0,
      "a quote never charges")

# Unproven: create refuses 503 before any charge or call.
try:
    ns["create_audio_core"](user, dict(body), "127.0.0.1")
    check(False, "an unproven create must refuse")
except HTTPException as exc:
    check(exc.status_code == 503
          and exc.detail == "This model is not open for jobs yet.",
          f"the unproven refusal shape drifted: {exc.detail}")
check(pricing.balance_total_cents(user) == 1000.0 and not posts
      and not jobs, "the unproven refusal charges and calls nothing")

# Open but keyless: still refuses before any charge or call.
ns["UNPROVEN_AUDIO_LANES"] = frozenset()
saved = os.environ.pop("MISTRAL_API_KEY", None)
try:
    ns["create_audio_core"](user, dict(body), "127.0.0.1")
    check(False, "a keyless create must refuse")
except HTTPException as exc:
    check(exc.status_code == 503, "the keyless refusal is a 503")
check(pricing.balance_total_cents(user) == 1000.0 and not posts,
      "the keyless refusal charges and calls nothing")

# Open with a key: exact charge, documented payload, settle
# from the synchronous bytes, one counted generation.
os.environ["MISTRAL_API_KEY"] = "test-key"
try:
    result = ns["create_audio_core"](user, dict(body), "127.0.0.1")
finally:
    if saved is None:
        os.environ.pop("MISTRAL_API_KEY", None)
    else:
        os.environ["MISTRAL_API_KEY"] = saved
check(result["charged_cents"] == 3.25,
      f"the create charges the quoted figure: {result}")
check(pricing.balance_total_cents(user) == 1000.0 - 3.25,
      "the balance moves by the exact charge once")
url, headers, sent = posts[-1]
check(url == "https://api.mistral.ai/v1/audio/speech",
      f"the dispatch address drifted: {url}")
check(sent == {"model": "voxtral-mini-tts-3-1",
               "input": "x" * 2000, "voice_id": "voice_478",
               "response_format": "mp3"},
      f"the dispatch payload drifted: {sent}")
job = jobs[result["job_id"]]
check(job["status"] == "done" and job["audio_ext"] == "mp3",
      f"the synchronous answer settles done: {job['status']}")
check((TMP / f"{job['id']}.mp3").read_bytes() == b"ID3-voxtral-bytes",
      "the decoded audio lands as the job file")
check(user.get("counted") == 1 and job.get("generation_counted"),
      "one generation counts, like every paid audio job")
check(users["id:u1"].get("cost_settled_cents") == 2.6,
      "the raw cost books once at settle")

if failures:
    print("FAILURES:")
    for failure in failures:
        print(" -", failure)
    sys.exit(1)
print("check_voxtral_tts: all checks pass")
