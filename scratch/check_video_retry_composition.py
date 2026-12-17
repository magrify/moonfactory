#!/usr/bin/env python3
"""A video retry makes the same job (2026-12-16).

The real params, cores, retry doors, and public shape are
extracted by AST and run against local fakes. Stored final
words, references, frames, character id, and motion subject
ride exactly. Missing or ambiguous pictures refuse before
creation. No network, Modal, provider, generation, render,
upload, payment, or spend.

Run:  modal-venv python scratch/check_video_retry_composition.py
"""
import ast
import asyncio
import base64
import copy
import json
import os
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))
import app  # noqa: E402

SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)
failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)
    return cond


def fn(name):
    for node in ast.walk(TREE):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and node.name == name:
            return textwrap.dedent(ast.get_source_segment(SRC, node))
    raise AssertionError(name)


class HTTPException(Exception):
    def __init__(self, status_code=None, detail=""):
        self.status_code, self.detail = status_code, detail


class JSONResponse:
    def __init__(self, content, status_code=200):
        self.content, self.status_code = content, status_code
        self.body = json.dumps(content)


class Req:
    def __init__(self, body=None):
        self._body = body or {}

    async def json(self):
        return dict(self._body)


jobs, meta = {}, {}
gate_texts, submits, counted, character_calls = [], [], [], []
os.environ.setdefault("FAL_KEY", "local fake")
U = {"id": "u1", "plan": "creator", "verified": True,
     "adult_confirmed_at": 1, "balance_cents": 10000000,
     "usage": {}, "characters": []}

ns = dict(vars(app))
ns.update({
    "HTTPException": HTTPException, "JSONResponse": JSONResponse,
    "jobs": jobs, "meta": meta, "users": {"id:u1": U},
    "is_paid": lambda user: True,
    "is_owner": lambda user: False,
    "enforce_prompt_gate": lambda user, lane, ip, *texts:
        gate_texts.extend(texts),
    "classify_input_images": lambda **kw: None,
    "_check_video_concurrency": lambda user, noun="videos": None,
    "_find_character": lambda user, cid:
        character_calls.append(cid) or None,
    "included_budget_remaining": lambda user: 0.0,
    "included_cost_used": lambda user: 0.0,
    "ceiling_allows": lambda user, cents: True,
    "attempt_auto_reload": lambda *a, **kw: False,
    "reload_fail_detail": lambda state, detail: detail,
    "usage": lambda user: user.setdefault("usage", {}),
    "save_user": lambda user: None,
    "_index_job": lambda job: None,
    "_store_clone_reference": lambda *a: None,
    "_comfy_maybe_trigger": lambda: None,
    "count_generation": lambda user, **kw: counted.append(1),
    "api_lane_state": lambda model: {"paused": False},
    "provider_for": lambda *a, **kw: "fal",
    "rate_table": lambda: {
        "rates": app.pricing.PROVIDER_RATES_CENTS_PER_SECOND},
    "submit_api_job": lambda job, body, params, prompt, base:
        submits.append((copy.deepcopy(job), copy.deepcopy(body),
                        copy.deepcopy(params), prompt)),
    "require_user": lambda request, session="": U,
    "_restore_house_generation": lambda parent: False,
    "_indexed_records": lambda uid, ids: [],
    "_user_job_index": lambda uid: {"ids": []},
    "_rate_limited": lambda *a: False,
    "bot_check_ok": lambda *a: True,
    "client_ip": lambda request: "127.0.0.1",
    "base_url": lambda request: "",
    "_idempotent_create": lambda user, key, body, make: make(),
    "Request": object, "Cookie": lambda default="": default,
})
for name in ("_refuse_unknown_fields", "_house_video_guard",
             "_api_job_params", "public_job", "create_api_job",
             "create_job_core", "regenerate", "retry_job"):
    exec(fn(name), ns)  # noqa: S102

real_core = ns["create_job_core"]
core_calls = []


def core_spy(user, body, base, ip, **kw):
    core_calls.append((copy.deepcopy(body), dict(kw)))
    return real_core(user, body, base, ip, **kw)


ns["create_job_core"] = core_spy


def clone_source(user, source_id):
    job = jobs.get(source_id)
    if not job or job.get("user_id") != user["id"] \
            or job.get("status") != "done":
        raise HTTPException(status_code=404, detail="unknown video")
    return job


ns["_editclone_source_job"] = clone_source
PNG = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"x" * 20).decode()
PNG2 = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"y" * 20).decode()


def refused(call):
    try:
        call()
    except Exception as exc:  # noqa: BLE001
        return exc
    return None


def put(record):
    jobs[record["id"]] = record
    return record


def regen(record):
    put(record)
    out = asyncio.run(ns["regenerate"](record["id"], Req(), ""))
    return jobs[out["id"]]


def per_second(jid="p1", **change):
    record = {
        "id": jid, "user_id": "u1", "status": "done",
        "lane": "seedance2", "model": "seedance2",
        "prompt": "a moon", "user_prompt": "a moon",
        "duration_seconds": 5, "resolution": "720p",
        "aspect_ratio": "9:16", "segments_total": 1,
        "has_start_image": False, "has_end_frame": False,
        "reference_image_urls": [], "reference_video_urls": [],
        "reference_audio_urls": [], "reference_video_seconds": 0.0,
        "controls": {}, "native_audio": True,
        "dynamic_range": "standard"}
    record.update(change)
    return record


# -- MAGI-2 final words, exact references, no character picks --
final = ("Image 1, the character Sam\nImage 2, the red coat\n"
         "Video 1, the character sheet for Sam, it shows how "
         "the character moves and acts, the walk\n"
         "Audio 1, the calm voice\n\nThe camera dollies in. "
         "Sam walks.\nSaved elements. outfit: Coat. Red wool.")
magi = per_second(
    "magi", lane="magi2", model="magi2", prompt=final,
    user_prompt="Sam walks", resolution="1080p",
    camera_presets=["dolly-in"], character_id="c1",
    reference_image_urls=["https://x/sam.jpg", "https://x/coat.jpg"],
    reference_video_urls=["https://x/sheet.mp4"],
    reference_audio_urls=["https://x/voice.mp3"],
    reference_video_seconds=4.0)
child = regen(magi)
body, kw = core_calls[-1]
check(child["prompt"] == final and child["user_prompt"] == "Sam walks"
      and child["reference_image_urls"] == magi["reference_image_urls"]
      and child["reference_video_urls"] == magi["reference_video_urls"]
      and child["reference_audio_urls"] == magi["reference_audio_urls"]
      and child["reference_video_seconds"] == 4.0
      and child["duration_seconds"] == 5
      and child["character_id"] == "c1",
      "MAGI-2 retry changed its words, references, or seconds")
check(not any(body.get(k) for k in (
        "character_id", "character_element_ids",
        "reference_notes", "character_sheet_video"))
      and kw["_trusted_final_prompt"] == final
      and kw["_trusted_character_id"] == "c1"
      and character_calls == []
      and final in gate_texts and "Sam walks" in gate_texts,
      "MAGI-2 retry resolved picks again or skipped a gate")
check(submits[-1][3] == final,
      "the submit did not get the stored MAGI-2 words")

# An error retry and a done regenerate make the same video.
done_child = child
magi["status"] = "error"
out = asyncio.run(ns["retry_job"]("magi", Req(), ""))
error_child = jobs[out["id"]]
keys = ("model", "prompt", "user_prompt", "character_id",
        "reference_image_urls", "reference_video_urls",
        "reference_audio_urls", "reference_video_seconds",
        "duration_seconds", "resolution", "aspect_ratio",
        "has_start_image", "has_end_frame", "controls")
check(all(error_child.get(k) == done_child.get(k) for k in keys),
      "an error retry differs from a done regenerate")

# Server words past the typed cap still retry. The typed
# words meet the cap alone, exactly as the parent did.
cap = app.prompt_max_chars("seedance2")
typed = "a" * cap
long_final = typed + "\nSaved elements. prop: Lamp. Brass."
child = regen(per_second("long", prompt=long_final,
                         user_prompt=typed, character_id="c1"))
check(child["prompt"] == long_final and len(long_final) > cap,
      "final words past the typed cap refused")

# -- house camera, elements, frames, and Fun Camera --
house_final = ("The camera dollies in. Sam walks.\n"
               "Saved elements. outfit: Coat. Red wool.")
house = {"id": "house", "user_id": "u1", "status": "done",
         "lane": "production", "model": "wan2.2",
         "prompt": house_final, "user_prompt": "Sam walks",
         "camera_presets": ["dolly-in"], "camera_look": {},
         "aspect_ratio": "9:16", "segments_total": 1,
         "has_end_frame": True, "character_id": "c1",
         "start_image_png_b64": PNG, "end_image_png_b64": PNG2}
child = regen(house)
check(child["prompt"] == house_final
      and child["start_image_png_b64"] == PNG
      and child["end_image_png_b64"] == PNG2
      and child["has_end_frame"] is True
      and child["character_id"] == "c1"
      and child["camera_presets"] == ["dolly-in"],
      "house retry changed words, frames, or character")

fun_final = "Sam walks.\nSaved elements. outfit: Coat. Red wool."
child = regen({**house, "id": "fun", "prompt": fun_final,
               "camera_presets": ["fun-pan-left"],
               "camera_speed": 1.5, "has_end_frame": False,
               "end_image_png_b64": None})
check(child["prompt"] == fun_final
      and child["prompt"].count("Saved elements") == 1
      and child["camera_pose"] == "Pan Left"
      and child["camera_speed"] == 1.5,
      f"Fun Camera doubled words or lost pose and speed: {child}")

# -- new per second frames store, then retry exactly --
for jid, frames in (
        ("both", {"start_image_png_b64": PNG,
                  "end_image_png_b64": PNG2}),
        ("endonly", {"end_image_png_b64": PNG2})):
    out = real_core(U, {"model": "seedance2", "prompt": "a moon",
                        "duration_seconds": 5, "resolution": "720p",
                        "aspect_ratio": "9:16", **frames}, "", "")
    made = jobs[out.content["id"]]
    check(made["has_end_frame"] is True
          and made["end_image_png_b64"] == PNG2
          and made["start_image_png_b64"] == frames.get(
              "start_image_png_b64")
          and made["has_start_image"] is bool(
              frames.get("start_image_png_b64")),
          f"new {jid} frames were not stored in house shape")
    public = ns["public_job"](made)
    check("start_image_png_b64" not in public
          and "end_image_png_b64" not in public
          and PNG2 not in json.dumps(public),
          "the public shape exposed frame bytes")
    made["status"] = "done"
    again = regen(made)
    check(again["start_image_png_b64"] == made["start_image_png_b64"]
          and again["end_image_png_b64"] == PNG2
          and again["has_end_frame"] is True,
          f"new {jid} retry changed its frames")

out = real_core(U, {"model": "seedance2", "prompt": "plain text",
                    "duration_seconds": 5, "resolution": "720p",
                    "aspect_ratio": "9:16"}, "", "")
plain = jobs[out.content["id"]]
check(plain["has_end_frame"] is False
      and plain["start_image_png_b64"] is None
      and plain["end_image_png_b64"] is None,
      "a new text job did not stamp the end fact false")

# -- missing and ambiguous pictures refuse before creation --
for record, words in (
        (per_second("noend", has_end_frame=True), "end picture"),
        (per_second("nostart", has_start_image=True), "start picture"),
        ({k: v for k, v in per_second("old").items()
          if k != "has_end_frame"}, "older video")):
    put(record)
    before = (len(core_calls), len(counted), len(submits), len(jobs),
              U["balance_cents"])
    exc = refused(lambda r=record: asyncio.run(
        ns["regenerate"](r["id"], Req(), "")))
    check(exc is not None and words in str(getattr(exc, "detail", ""))
          and before == (len(core_calls), len(counted), len(submits),
                         len(jobs), U["balance_cents"]),
          f"{record['id']} did not refuse clean before creation: {exc!r}")

# The same helper drives creation and the older record call.
params = ns["_api_job_params"]
for model, size in (("happywan_prime", "720p"),
                    ("seedance2_fast", "720p"),
                    ("seedance2_mini", "720p"),
                    ("seedance2", "720p")):
    check(app._end_frame_only_allowed(model, size)
          and params({"duration_seconds": 5, "resolution": size,
                      "end_image_png_b64": PNG}, model)["mode"]
          == "image",
          f"{model} end only shape drifted")
check(not app._end_frame_only_allowed("seedance2", "480p")
      and refused(lambda: params(
          {"duration_seconds": 5, "resolution": "480p",
           "end_image_png_b64": PNG}, "seedance2")) is not None,
      "Seedance 480p gained an end only shape")
old_text = {k: v for k, v in per_second(
    "oldtext", resolution="480p").items() if k != "has_end_frame"}
check(regen(old_text)["prompt"] == "a moon",
      "genuine older text on a lane size with no end only shape refused")
for change in ({"segments_total": 2, "duration_seconds": 30},
               {"reference_image_urls": ["https://x/a.jpg"]}):
    record = {k: v for k, v in per_second(
        "old" + str(len(jobs)), **change).items()
        if k != "has_end_frame"}
    check(refused(lambda r=record: regen(r)) is None,
          f"an unambiguous older shape refused: {change}")

# -- motion subject, empty typed words, character references --
for model, typed, stored in (("kling3_motion", "Sam dances",
                              "Sam dances"),
                             ("wan_motion", "", "")):
    child = regen(per_second(
        model, lane=model, model=model, prompt=stored,
        user_prompt=typed, has_start_image=True,
        start_image_png_b64=PNG,
        reference_video_urls=["https://x/drive.mp4"],
        reference_video_seconds=0.0))
    check(child["start_image_png_b64"] == PNG
          and child["reference_video_urls"]
          == ["https://x/drive.mp4"]
          and child["user_prompt"] == typed
          and child["prompt"] == stored
          and child["duration_seconds"] == 5,
          f"{model} lost its subject, driver, or empty words")

refs = ["https://x/sam.jpg", "https://x/coat.jpg",
        "https://x/room.jpg"]
child = regen(per_second(
    "refs", prompt="Sam.\nSaved elements. outfit: Coat. Red.",
    user_prompt="Sam", character_id="c1", has_start_image=True,
    start_image_png_b64=PNG, reference_image_urls=refs))
check(child["reference_image_urls"] == refs
      and len(child["reference_image_urls"]) == 3
      and child["character_id"] == "c1" and character_calls == [],
      "character references duplicated, trimmed, or resolved again")

# A flagged parent verdict cannot wash off through hosted
# references. A regular lane refuses it before a hold.
before = (len(counted), len(submits), U["balance_cents"])
exc = refused(lambda: regen(per_second(
    "flagged", reference_image_urls=refs, input_flagged=True,
    input_nsfw_score=0.99)))
check(exc is not None and before == (
    len(counted), len(submits), U["balance_cents"]),
    "a flagged parent verdict was lost or charged")

# -- a Clone retry stays the Clone it was --
# The stamp is what makes a house Wan 2.2 job an Animate
# clone. Losing it sold a plain start picture job instead.
put({"id": "src1", "user_id": "u1", "status": "done",
     "kind": "editclone"})
child = regen({**house, "id": "clonehouse", "has_end_frame": False,
               "end_image_png_b64": None,
               "editclone_source_id": "src1", "clone_mode": "mix"})
body, kw = core_calls[-1]
check(child.get("editclone_source_id") == "src1"
      and child.get("clone_mode") == "mix"
      and child["character_id"] == "c1"
      and child["start_image_png_b64"] == PNG
      and kw["_trusted_job_fields"] == {
          "editclone_source_id": "src1", "clone_mode": "mix"}
      and "editclone_source_id" not in body
      and "clone_mode" not in body,
      f"a house Clone retry lost its stamp: {child}")
child = regen(per_second(
    "cloneapi", reference_image_urls=refs, character_id="c1",
    editclone_source_id="src1", clone_mode="bogus"))
check(child.get("editclone_source_id") == "src1"
      and not child.get("clone_mode")
      and child["reference_image_urls"] == refs,
      "a per second Clone retry lost its stamp or kept a bad mode")
# A house Clone whose source is gone refuses before the core,
# a count, a submit, or money. It never runs as plain work.
before = (len(core_calls), len(counted), len(submits),
          U["balance_cents"])
exc = refused(lambda: regen(
    {**house, "id": "clonegone", "has_end_frame": False,
     "end_image_png_b64": None,
     "editclone_source_id": "gone", "clone_mode": "move"}))
check(exc is not None and before == (
        len(core_calls), len(counted), len(submits),
        U["balance_cents"]),
      f"a Clone with no source ran anyway: {exc!r}")
# Both Clone creates stamp the character from trusted fields,
# because their composed body names no character pick.
check(SRC.count('_trusted_character_id=plan["character"]["id"])')
      == 2, "a Clone create lost its character stamp")

# -- a customer body cannot name trusted fields --
for field in ("_trusted_final_prompt", "_trusted_character_id",
              "_trusted_char_verdict", "editclone_source_id",
              "clone_mode"):
    exc = refused(lambda f=field: real_core(
        U, {"model": "seedance2", "prompt": "a moon", f: "x"},
        "", ""))
    check(exc is not None and "unknown fields" in str(
        getattr(exc, "detail", "")),
        f"a customer body spoofed {field}")
check("_trusted_final_prompt" not in app._VIDEO_CREATE_FIELDS
      and "_trusted_final_prompt" not in app._COMMON_CREATE_FIELDS,
      "a trusted field joined a customer field list")

if failures:
    print("FAIL")
    for failure in failures:
        print(" -", failure)
    raise SystemExit(1)
print("check_video_retry_composition: all checks pass")
