#!/usr/bin/env python3
"""Known fields a pick would drop refuse plainly (2026-12-16).

The real validators and cores are extracted by AST and run
against local fakes. Empty, null, and default values stay
accepted, and the retry, agent, and studio shapes that carry
derived or resolved fields keep working. No network, Modal,
provider, generation, render, upload to a service, or spend.

Run:  modal-venv python scratch/check_inapplicable_fields.py
"""
import ast
import asyncio
import base64
import copy
import json
import sys
import textwrap
import warnings
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))
import app  # noqa: E402
import mcp_server  # noqa: E402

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
    def __init__(self, status_code=None, detail=None):
        self.status_code, self.detail = status_code, detail


class JSONResponse:
    def __init__(self, content, status_code=200):
        self.content, self.status_code = content, status_code


def refused(call):
    try:
        call()
    except Exception as exc:  # noqa: BLE001
        return exc
    return None


def refuses(call, words, msg):
    exc = refused(call)
    detail = str(getattr(exc, "detail", exc) or "")
    check(exc is not None and words in detail,
          f"{msg}: {exc!r} {detail!r}")


jobs, meta, topic_calls, source_calls = {}, {}, [], []
shorts = SimpleNamespace(**vars(app.shorts))


def write_topic(topic, length, model):
    topic_calls.append((topic, length, model))
    return "One clear line.\nAnother clear line."


shorts.script_from_topic = write_topic
ns = dict(vars(app))
ns.update({
    "HTTPException": HTTPException, "JSONResponse": JSONResponse,
    "jobs": jobs, "meta": meta, "ip": "127.0.0.1",
    "shorts": shorts, "is_paid": lambda user: True,
    "is_owner": lambda user: False,
    "enforce_prompt_gate": lambda *a: None,
    "_decode_clone_reference": lambda value: (b"ref", "wav"),
    "included_budget_remaining": lambda user: 0.0,
    "_mcp_account_preflight": lambda user: None,
    "_mcp_free_preflight": lambda user: None,
    "_find_character": lambda user, cid: next(
        (c for c in user.get("characters") or [] if c["id"] == cid),
        None),
    "_hf_daily_used": lambda user: 0,
    "_index_job": lambda job: None,
    "_hf_maybe_trigger": lambda: None,
    "public_job": lambda job: copy.deepcopy(job),
    "count_generation": lambda user, **kw: None,
    "usage": lambda user: user.setdefault("usage", {}),
    "save_user": lambda user: None,
    "_clean_clip_options": lambda body: {
        "clip_count": 3, "length": "medium",
        "caption_style": "clean", "layout": "blur"},
    "_clip_upload_fact": lambda user, uid: (
        (_ for _ in ()).throw(HTTPException(404, "unknown upload"))),
    "_editclone_source_job": lambda user, sid: (
        source_calls.append(sid) or {
            "id": "src", "duration_seconds": 5.0,
            "source_width": 1080, "source_height": 1920}),
})
for name in ("_refuse_unknown_fields", "_house_video_guard",
             "_api_job_params", "quote_job_core", "create_job_core",
             "_mcp_video_preflight", "_image_params",
             "_clean_short_request", "_template_upload_fact",
             "create_template_core", "create_clip_core",
             "_editclone_out_seconds", "_editclone_verdict_probe",
             "_editclone_check_verdict", "_editclone_clone_plan"):
    exec(fn(name), ns)  # noqa: S102

U = {"id": "u1", "plan": "creator", "verified": True,
     "adult_confirmed_at": 1,
     "characters": [{"id": "c1", "name": "Sam", "images": [
         {"b64": "AA==", "fal_url": "https://example.test/sam.jpg"}],
         "elements": []}]}
PNG = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"x" * 20).decode()
params = ns["_api_job_params"]

# -- 1 and 3: the two lanes with no controls entry, stray seconds --
check([m for m in app.PER_SECOND_MODELS
       if app.controls.video_entry(m) is None]
      == ["kling4", "pixverse_v7"],
      "the lanes with no controls entry moved")
for model in ("kling4", "pixverse_v7"):
    base = {"duration_seconds": 10, "resolution": "720p"}
    check(params(dict(base), model)["mode"] == "text",
          f"{model} plain job broke")
    for empty in ({"seed": None}, {"seed": ""},
                  {"negative_prompt": None}, {"negative_prompt": "  "}):
        check(params({**base, **empty}, model),
              f"{model} empty {empty} refused")
    for seed in (0, 7):
        refuses(lambda m=model, b=base, s=seed: params(
            {**b, "seed": s}, m), "no seed", f"{model} seed {seed}")
    refuses(lambda m=model, b=base: params(
        {**b, "negative_prompt": "blur"}, m),
        "things to avoid", f"{model} negative prompt")
# A lane that really sends both keeps them.
check(params({"duration_seconds": 5, "resolution": "720p",
              "seed": 7, "negative_prompt": "blur"}, "wan25"),
      "a lane with a real seed and negative prompt broke")
for stray in (5, "5", 0.5):
    refuses(lambda s=stray: params(
        {"duration_seconds": 10, "resolution": "720p",
         "reference_video_seconds": s}, "pixverse_v7"),
        "need a reference video", f"stray seconds {stray!r}")
for empty in (0, 0.0, None, "", "words", -1):
    check(params({"duration_seconds": 10, "resolution": "720p",
                  "reference_video_seconds": empty},
                 "pixverse_v7")["reference_video_seconds"] == 0.0,
          f"empty seconds {empty!r} refused")
# The studio quote shape with a real video list still prices,
# and a motion form list holding one blank link is not stray.
check(params({"duration_seconds": 10, "resolution": "720p",
              "reference_video_urls": ["https://example.test/v.mp4"],
              "reference_video_seconds": 5},
             "pixverse_v7")["reference_video_seconds"] == 5.0,
      "real reference seconds broke")
regen = fn("regenerate")
check('new_body["model"] in ("kling4", "pixverse_v7")' in regen
      and 'new_body["seed"] = None' in regen
      and regen.index('new_body["seed"] = None')
      < regen.index("create_job_core("),
      "an old dropped seed still reaches a retry")

# -- 2: house picture and sound choices ------------------------------
guard = ns["_house_video_guard"]
for body in ({}, {"dynamic_range": None}, {"dynamic_range": ""},
             {"dynamic_range": "standard"}, {"native_audio": None},
             {"native_audio": True}):
    check(guard(body, "wan2.2") is None, f"house default {body}")
for body, words in (({"dynamic_range": "hdr"}, "picture choice"),
                    ({"dynamic_range": "dolby_vision"}, "picture"),
                    ({"dynamic_range": "words"}, "picture"),
                    ({"native_audio": False}, "sound off")):
    refuses(lambda b=body: guard(b, "wan2.2"), words,
            f"house choice {body}")

# -- 4 to 8: shared video pairs, clone words, MAGI-2, camera speed --
detail = app._inapplicable_video_detail
refuses(lambda: (_ for _ in ()).throw(HTTPException(
    422, detail({"character_element_ids": ["e1"]}, "seedance"))),
    "pick a character", "elements with no character")
for body in ({}, {"character_element_ids": []},
             {"character_element_ids": None},
             {"character_id": "c1", "character_element_ids": ["e1"]},
             {"start_image_job_id": "j1"},
             {"start_image_png_b64": PNG},
             {"start_image_job_id": "", "start_image_png_b64": PNG},
             {"start_image_job_id": "j1", "start_image_png_b64": None},
             {"speech_voice": "clone",
              "clone_reference_audio_b64": "x",
              "clone_reference_text": "hello"},
             {"clone_reference_audio_b64": "",
              "clone_reference_text": None},
             {"reference_notes": {}},
             {"reference_notes": {"images": [""], "videos": []}},
             {"reference_notes": None, "character_sheet_video": None},
             {"character_sheet_video": ""}):
    check(detail(body, "seedance") is None,
          f"valid or empty video body refused: {body}")
for body, words in (
        ({"start_image_job_id": "j1", "start_image_png_b64": PNG},
         "one start picture"),
        ({"speech_voice": "af_heart",
          "clone_reference_audio_b64": "x"}, "voice cloning only"),
        ({"clone_reference_text": "hello"}, "voice cloning only"),
        ({"reference_notes": {"images": ["the coat"]}}, "MAGI-2 only"),
        ({"character_sheet_video": 0}, "MAGI-2 only")):
    check(words in str(detail(body, "seedance")),
          f"video field accepted: {body}")
check(detail({"reference_notes": {"videos": ["the walk"]},
              "character_sheet_video": 0}, "magi2") is None,
      "MAGI-2 lost its own reference words")
# A display quote leaves create only picks alone. The agent
# working copy may hold a resolved frame beside its id.
check(detail({"clone_reference_text": "x",
              "reference_notes": {"images": ["x"]}}, "seedance",
             check_create=False) is None,
      "a display quote gained create only refusals")
check(detail({"start_image_job_id": "ready",
              "start_image_png_b64": PNG}, "seedance",
             check_start=False) is None,
      "a resolved agent frame was refused in preflight")

quote = ns["quote_job_core"]
check(quote(U, {"model": "wan2.2"})["model"] == "wan2.2",
      "a plain house quote broke")
for body, words in (
        ({"character_element_ids": ["e1"]}, "pick a character"),
        ({"start_image_job_id": "j1", "start_image_png_b64": PNG},
         "one start picture")):
    refuses(lambda b=body: quote(U, {"model": "wan2.2", **b}),
            words, f"quote pair {body}")
create = ns["create_job_core"]
for body, words in (
        ({"character_element_ids": ["e1"]}, "pick a character"),
        ({"start_image_job_id": "j1", "start_image_png_b64": PNG},
         "one start picture"),
        ({"clone_reference_text": "x"}, "voice cloning only"),
        ({"character_sheet_video": 0}, "MAGI-2 only")):
    refuses(lambda b=body: create(
        U, {"model": "wan2.2", "prompt": "a moon", **b}, "", ""),
        words, f"create field {body}")

preflight = ns["_mcp_video_preflight"]
plain = {"model": "wan2.2", "lane": "draft", "prompt": "a moon"}
check(preflight(U, dict(plain)) is None, "plain preflight broke")
check(preflight(U, {**plain, "camera_speed": ""}) is None
      and preflight(U, {**plain, "camera_speed": None}) is None,
      "an empty camera speed refused")
for body, words in (
        ({"character_element_ids": ["e1"]}, "pick a character"),
        ({"clone_reference_audio_b64": "x"}, "voice cloning only"),
        ({"reference_notes": {"images": ["x"]}}, "MAGI-2 only"),
        ({"camera_speed": 1.0}, "Fun Camera preset only"),
        ({"camera_speed": 0}, "Fun Camera preset only")):
    refuses(lambda b=body: preflight(U, {**plain, **b}), words,
            f"preflight field {body}")
check(preflight(U, {
    "model": "wan2.2", "lane": "production", "prompt": "a moon",
    "start_image_png_b64": PNG, "camera_presets": ["fun-pan-left"],
    "camera_speed": 1.0}) is None,
    "a real Fun Camera speed broke")
for name in ("create_job_core", "_mcp_video_preflight"):
    check("camera speed works with a Fun Camera preset only" in fn(name),
          f"{name} lost the camera speed refusal")

# -- 9 and 10: template boxes and direct uploads ----------------------
clean = app.hf_clean_fields
title = {"headline": "Hello", "subline": "There"}
check(clean("title", dict(title))["headline"] == "Hello",
      "a plain title broke")
check(clean("title", {**title, "caption": "", "points": [],
                      "script": None, "aspect_ratio": "9:16",
                      "sfx": "off", "voice": False,
                      "mouth_x": 50, "mouth_y": "68"}),
      "empty and default template fields refused")
for field, value in (("caption", "x"), ("cta", "x"), ("data", "A, 1"),
                     ("label", "x"), ("lines", ["x"]),
                     ("points", "x"), ("script", "x"), ("stat", "42"),
                     ("title", "x"), ("words", "x")):
    refuses(lambda f=field, v=value: clean(
        "title", {**title, f: v}), f"does not use {field}",
        f"title {field}")
refuses(lambda: clean("chart", {
    "title": "Sales", "data": "Jan, 1\nFeb, 2", "headline": "x"}),
    "does not use headline", "chart headline")
refuses(lambda: clean("chart", {
    "title": "Sales", "data": "Jan, 1\nFeb, 2", "subline": "x"}),
    "does not use subline", "chart subline")
for template in ("chart", "bars3d"):
    made = clean(template, {"title": "Sales",
                            "data": "Jan, 1\nFeb, 2"})
    # Retry and agent requests send the cleaned shape back.
    again = clean(template, {"template": template, **made})
    check(again["points"] == made["points"]
          and again["data"] == made["data"],
          f"{template} derived points no longer roundtrip")
for body, words in (({"aspect_ratio": "16:9"}, "shape choice"),
                    ({"aspect_ratio": "1:1"}, "shape choice"),
                    ({"sfx": "subtle"}, "sound effects"),
                    ({"sfx": "bold"}, "sound effects"),
                    ({"voice": True}, "voiceover"),
                    ({"mouth_x": 51}, "mouth position"),
                    ({"mouth_y": 20}, "mouth position")):
    refuses(lambda b=body: clean("title", {**title, **b}), words,
            f"title choice {body}")
check(clean("explainer", {
    "headline": "How", "points": "One\nTwo", "aspect_ratio": "16:9",
    "sfx": "bold", "voice": True})["voice"] is True,
    "an explainer lost its own choices")
check(clean("laptopreveal", {
    "headline": "Ready", "points": "Clear",
    "aspect_ratio": "16:9"})["aspect_ratio"] == "16:9"
    and clean("stickman", {
        "headline": "How", "points": "Start\nFinish",
        "aspect_ratio": "9:16", "sfx": "subtle"})["sfx"] == "subtle"
    and clean("presenter", {
        "script": "Hello", "mouth_x": 40, "mouth_y": 60,
    })["mouth_x"] == 40.0,
    "a template lost a choice it really reads")
words = mcp_server._TEMPLATE_INPUTS["fields"]["description"]
check("laptopreveal" in words and "stickman only" in words
      and "aspect ratio ride here too" not in words,
      "the agent explainer schema still sells every shape")

make_template = ns["create_template_core"]
check(make_template(U, {"template": "title", **title}, "").content,
      "a direct text template broke")
check(make_template(U, {"template": "title", "upload_id": "",
                        **title}, "").content,
      "an empty direct upload id refused")
refuses(lambda: make_template(
    U, {"template": "title", "upload_id": "u9", **title}, ""),
    "takes no upload", "a direct text template upload")

# -- 11: an image size with no model ----------------------------------
image_params = ns["_image_params"]
for body in ({"prompt": "a moon"},
             {"prompt": "a moon", "image_size": ""},
             {"prompt": "a moon", "image_size": None},
             {"prompt": "a moon", "image_model": "nano_banana_2",
              "image_size": "1K"}):
    check(image_params(body)[0] == "a moon",
          f"valid image body refused: {body}")
refuses(lambda: image_params({"prompt": "a moon", "image_size": "1K"}),
        "pick an image model", "a size with no image model")
# Pin updated Dec 22, 2026: the image quote's base core is
# _quote_image_core_base since the registry integration
# wrapped quote_image_core; the shared-params call lives
# there now, and the wrapper adds no params handling of its
# own.
check("_image_params(body)" in fn("_quote_image_core_base")
      and "_image_params(body)" in fn("create_image_core"),
      "image quote and create left the shared params")

# -- 5 and 13: shorts, with retry shapes ------------------------------
short = ns["_clean_short_request"]
script = {"script": "One clear line.\nAnother clear line."}
check(short(U, dict(script), "")["visuals"] == "stock",
      "a plain short broke")
for body in ({**script, "length_seconds": None},
             {**script, "length_seconds": ""},
             {**script, "split": "lines", "style": ""},
             {**script, "clone_reference_audio_b64": "",
              "clone_reference_text": None},
             # A stock retry. Stored style is blank, the topic
             # rides for stock search, and no length is sent.
             {**script, "topic": "small parks", "split": "auto",
              "visuals": "stock", "style": ""},
             {**script, "visuals": "ai", "style": "photo"},
             {**script, "visuals": "overlay", "style": "photo"},
             {**script, "voice": "clone",
              "clone_reference_audio_b64": "x",
              "clone_reference_text": "hello"}):
    check(short(U, body, ""), f"valid short refused: {body}")
for body, words in (
        ({**script, "length_seconds": 60}, "sets its own length"),
        ({**script, "length_seconds": 0}, "sets its own length"),
        ({**script, "visuals": "stock", "style": "photo"},
         "picture style"),
        ({**script, "style": "photo"}, "picture style"),
        ({**script, "clone_reference_audio_b64": "x"},
         "voice cloning only"),
        ({**script, "clone_reference_text": "hello"},
         "voice cloning only")):
    refuses(lambda b=body: short(U, b, ""), words,
            f"short field {body}")
before = len(topic_calls)
refuses(lambda: short(U, {"topic": "small parks", "split": "lines"},
                      ""), "pasted script only", "a topic split")
check(len(topic_calls) == before,
      "a refused topic split still ran the writing route")
check(short(U, {"topic": "small parks", "split": "auto",
                "length_seconds": 60}, "")["script_source"] == "topic"
      and len(topic_calls) == before + 1,
      "a real topic length and auto split broke")

# -- 14 and 15: clone mode, one source only ---------------------------
plan = ns["_editclone_clone_plan"]
for mode in (None, "", "move"):
    check(plan(U, {"source_job_id": "src", "character_id": "c1",
                   "model": "seedance", "mode": mode})["model"]
          == "seedance", f"clone default mode {mode!r} refused")
check(plan(U, {"source_job_id": "src", "character_id": "c1",
               "model": "wan2.2", "mode": "mix"})["clone_mode"]
      == "mix", "Wan 2.2 lost Mix")
before = len(source_calls)
for mode in ("mix", "words"):
    refuses(lambda m=mode: plan(U, {
        "source_job_id": "src", "character_id": "c1",
        "model": "seedance", "mode": m}), "Wan 2.2 only",
        f"clone mode {mode} on another model")
check(len(source_calls) == before,
      "a refused clone mode still read the source")

clip = ns["create_clip_core"]
refuses(lambda: clip(U, {"upload_id": "u9",
                         "url": "https://example.test/v.mp4"}, ""),
        "pick one video", "a Clip upload and link")
# One source passes that pair check and reaches its own lookup.
refuses(lambda: clip(U, {"upload_id": "u9", "url": ""}, ""),
        "unknown upload", "one Clip upload")
ingest = fn("create_editclone_source")
check("pick one video, a link or an upload" in ingest
      and ingest.index("pick one video")
      < ingest.index("_editclone_probe_any")
      and ingest.index("pick one video")
      < ingest.index("_idempotent_create"),
      "Clone ingest probes or claims before the one source check")

# -- coordinated wave: length, size, lane, token, voice --------------
# Length and size belong to one side of the shelf each, the
# lane is the pricing lane, a price token belongs to a size
# priced fresh, a draft model and music words belong to
# their own shorts picks, and a voice or caption style needs
# the pick it rides. Empty, null, and exact default shapes
# stay accepted on every surface, and retries and the studio
# scrub dead stored picks instead of refusing old work.
effect_id = next(iter(app.EFFECTS))
other_voice = app.ALL_SPEECH_VOICES[1]
check(other_voice not in (app.DEFAULT_SPEECH_VOICE,
                          app.CLONE_VOICE_ID),
      "the voice list moved under the voice checks")

# Per second segments and lane, the whole matrix.
for value in (None, "", 1, 1.0, "1"):
    check(detail({"segments": value}, "seedance") is None,
          f"per second segments {value!r} refused")
check(detail({}, "seedance") is None,
      "per second segments absent refused")
for value in (True, False, 1.9, "1.9", "1.0", "words", 0, 2, "2",
              -1, " ", [1], {"one": 1}):
    check("length in seconds" in str(
        detail({"segments": value}, "seedance")),
        f"per second segments {value!r} accepted")
for value in (None, "", "draft"):
    check(detail({"lane": value}, "seedance") is None,
          f"per second lane {value!r} refused")
for value in ("production", "effects", "nsfw", "ltx_unc",
              "hunyuan15", "seedance", "wan2.2", "words",
              " draft", "draft ", "DRAFT", " ", 0, True,
              ["draft"]):
    check("lane is not offered" in str(
        detail({"lane": value}, "seedance")),
        f"per second lane {value!r} accepted")

# House length and size, every house model.
for model in app.HOUSE_MODEL_PRICING_LANE:
    for value in (None, "", 5, 5.0, "5", "5.0"):
        check(detail({"duration_seconds": value}, model) is None,
              f"{model} duration {value!r} refused")
    for value in (True, False, 4, 6, 10, 5.5, "words", 0, " ",
                  [5]):
        check("segments only" in str(
            detail({"duration_seconds": value}, model)),
            f"{model} duration {value!r} accepted")
    for value in (None, "", "720p"):
        check(detail({"resolution": value}, model) is None,
              f"{model} resolution {value!r} refused")
    for value in ("1080p", "480p", " 720p", "720p ", "720P",
                  " ", 720, True):
        check("720p only" in str(
            detail({"resolution": value}, model)),
            f"{model} resolution {value!r} accepted")
    # Segments stay the house pick itself. One clip house
    # models keep their own downstream refusal.
    check(detail({"segments": 3}, model) is None,
          f"{model} lost its segments in the shared check")

# House lanes, cross model included. Wan 2.2 sells Draft and
# Production, and the effects lane only beside a real effect.
for value in (None, "", "draft", "production"):
    check(detail({"lane": value}, "wan2.2") is None,
          f"Wan lane {value!r} refused")
for body in ({"lane": "effects", "effect": effect_id},
             {"lane": "draft", "effect": effect_id},
             {"lane": "production", "effect": effect_id}):
    check(detail(body, "wan2.2") is None,
          f"Wan effect shape refused: {body}")
for body in ({"lane": "effects"},
             {"lane": "effects", "effect": ""},
             {"lane": "effects", "effect": "  "},
             {"lane": "effects", "effect": None}):
    check("lane is not offered" in str(detail(body, "wan2.2")),
          f"the effects lane ran with no effect: {body}")
for model, canonical in app.HOUSE_MODEL_PRICING_LANE.items():
    allowed = ({None, "", "draft", "production"}
               if model == "wan2.2"
               else {None, "", "draft", canonical})
    if model != "wan2.2":
        for value in (None, "", "draft", canonical):
            check(detail({"lane": value}, model) is None,
                  f"{model} lane {value!r} refused")
    # Every other pricing lane, the model names, and junk.
    for value in (set(app.pricing.MEASURED_COST_CENTS)
                  | set(app.HOUSE_MODEL_PRICING_LANE)
                  | {"seedance", "words", " draft", "draft ",
                     "DRAFT", " ", 0, True}):
        if value in allowed:
            continue
        check("lane is not offered" in str(
            detail({"lane": value}, model)),
            f"{model} settled on lane {value!r}")
        check("lane is not offered" in str(detail(
            {"lane": value, "effect": effect_id}, model))
            or (model == "wan2.2" and value == "effects"),
            f"{model} settled on lane {value!r} beside an effect")

# The same picks refuse on a display quote, a create, and the
# agent preflight, before any price, work, or charge.
for body, words in (
        ({"model": "seedance", "duration_seconds": 5,
          "resolution": "720p", "segments": 2},
         "length in seconds"),
        ({"model": "seedance", "duration_seconds": 5,
          "resolution": "720p", "lane": "production"},
         "lane is not offered"),
        ({"model": "wan2.2", "duration_seconds": 10},
         "segments only"),
        ({"model": "wan2.2", "resolution": "1080p"}, "720p only"),
        ({"model": "wan2.2", "lane": "nsfw"},
         "lane is not offered"),
        ({"model": "wan2.2", "lane": "effects"},
         "lane is not offered"),
        ({"model": "hunyuan15", "lane": "production"},
         "lane is not offered"),
        ({"model": "ltx25_unc", "lane": "hunyuan15"},
         "lane is not offered")):
    refuses(lambda b=body: quote(U, dict(b)), words,
            f"quote dropped pick {body}")
    refuses(lambda b=body: create(
        U, {"prompt": "a moon", **b}, "", ""), words,
        f"create dropped pick {body}")
    refuses(lambda b=body: preflight(
        U, {"prompt": "a moon", **b}), words,
        f"preflight dropped pick {body}")
check(refused(lambda: quote(
    U, {"model": "wan2.2", "lane": "nsfw"})).status_code == 422,
    "a dropped lane lost its 422")
# An effect on Draft keeps its create only message, and the
# blank segment count reads as the plain one on the way there.
refuses(lambda: create(U, {
    "model": "wan2.2", "prompt": "a moon", "lane": "draft",
    "effect": effect_id, "segments": "",
    "start_image_png_b64": PNG}, "", ""),
    "Draft lane", "an effect on Draft lost its own refusal")
refuses(lambda: preflight(U, {
    "model": "wan2.2", "prompt": "a moon", "lane": "draft",
    "effect": effect_id, "start_image_png_b64": PNG}),
    "Draft lane", "preflight let an effect onto Draft")
check(preflight(U, {
    "model": "wan2.2", "prompt": "a moon", "lane": "effects",
    "effect": effect_id, "segments": "",
    "start_image_png_b64": PNG}) is None,
    "a real effect job broke in preflight")
check(SRC.count('body.get("segments") not in (None, "")') == 3,
      "a segment parser still reads a blank as a pick")

# The agent defaults. A planned video starts as Seedance at
# five seconds and 720p, so a house override of the model
# alone prices and preflights as it is, with no house list
# copied into the agent server. Ten seconds or 1080p refuse.
planned = mcp_server._planned_request(
    "video", "a moon", "9:16", {"model": "wan2.2"})
check(planned["duration_seconds"] == 5
      and planned["resolution"] == "720p"
      and quote(U, dict(planned))["model"] == "wan2.2"
      and preflight(U, dict(planned)) is None,
      "the agent house defaults broke")
for change, words in (({"duration_seconds": 10}, "segments only"),
                      ({"resolution": "1080p"}, "720p only")):
    refuses(lambda c=change: quote(U, {**planned, **c}), words,
            f"agent house quote {change}")
    refuses(lambda c=change: preflight(U, {**planned, **c}),
            words, f"agent house preflight {change}")
check("HOUSE_MODEL_PRICING_LANE" not in (
    ROOT / "platform" / "mcp_server.py").read_text(),
    "the house list was copied into the agent server")
# The house terms parser reads a blank segment count as one.
ns["ceiling_allows"] = lambda user, cost: True
exec(fn("_mcp_house_video_terms"), ns)  # noqa: S102
rich = {**U, "balance_cents": 100000}
house_quote = quote(rich, {"model": "wan2.2"})
terms = ns["_mcp_house_video_terms"]
check(terms(rich, {"model": "wan2.2", "segments": ""},
            house_quote)["balance_cents"]
      == terms(rich, {"model": "wan2.2", "segments": 1},
               house_quote)["balance_cents"] > 0,
      "the house terms blank segment count broke")
check(preflight(U, {
    "model": "seedance", "prompt": "a moon",
    "duration_seconds": 5, "resolution": "720p",
    "segments": "", "lane": "draft"}) is None,
    "a plain per second preflight broke")

# A price token belongs to a size priced fresh only. The
# dynamic lane and sizes read off the shelf itself, and no
# provider runs anywhere here.
dynamic_model, dynamic_sizes = next(
    iter(app.pricing.DYNAMIC_IMAGE_SIZES.items()))
dynamic_size = dynamic_sizes[0]
static_size = next(
    size for size in app.pricing.image_lane_sizes(dynamic_model)
    if size not in dynamic_sizes)
for body in ({"prompt": "a moon", "image_quote_token": "x"},
             {"prompt": "a moon", "image_model": "nano_banana_2",
              "image_size": "1K", "image_quote_token": "x"},
             {"prompt": "a moon", "image_model": dynamic_model,
              "image_size": static_size,
              "image_quote_token": "x"},
             {"prompt": "a moon", "image_model": dynamic_model,
              "image_quote_token": "x"}):
    refuses(lambda b=body: image_params(dict(b)),
            "size priced fresh only", f"a dropped token {body}")
for token in (None, "", "  "):
    check(image_params({"prompt": "a moon",
                        "image_quote_token": token})[0] == "a moon"
          and image_params({
              "prompt": "a moon", "image_model": "nano_banana_2",
              "image_size": "1K",
              "image_quote_token": token})[0] == "a moon",
          f"an empty token {token!r} refused")
for body in ({"prompt": "a moon", "image_model": dynamic_model,
              "image_size": dynamic_size},
             {"prompt": "a moon", "image_model": dynamic_model,
              "image_size": dynamic_size,
              "image_quote_token": ""},
             # A quote sent again with its token in hand, and
             # a create carrying it, read the same params.
             {"prompt": "a moon", "image_model": dynamic_model,
              "image_size": dynamic_size,
              "image_quote_token": "kept"}):
    check(image_params(dict(body))[0] == "a moon",
          f"a dynamic token shape refused: {body}")
# The stored dynamic quote keeps its own rules. No token
# finds the exact quote, the right token matches, and a
# wrong or expired one is the same clean 409.
dyn_ns = dict(ns)
dyn_meta = {"k": {"token": "kept", "expires_at": 200.0}}
dyn_ns.update({"meta": dyn_meta, "_now": lambda: 100.0,
               "_dynamic_quote_key": lambda *a: ("k", "d")})
exec(fn("_stored_dynamic_quote"), dyn_ns)  # noqa: S102
stored = dyn_ns["_stored_dynamic_quote"]
check(stored(U, dynamic_model, dynamic_size, "a moon", {},
             None)[0] == "k"
      and stored(U, dynamic_model, dynamic_size, "a moon", {},
                 "kept")[0] == "k",
      "the stored dynamic quote lost a token shape")
wrong = refused(lambda: stored(
    U, dynamic_model, dynamic_size, "a moon", {}, "wrong"))
check(getattr(wrong, "status_code", None) == 409,
      f"a wrong dynamic token ran: {wrong!r}")
dyn_meta["k"] = {"token": "kept", "expires_at": 50.0}
expired = refused(lambda: stored(
    U, dynamic_model, dynamic_size, "a moon", {}, "kept"))
check(getattr(expired, "status_code", None) == 409,
      f"an expired dynamic token ran: {expired!r}")

# Shorts. A draft model works with a topic only, and music
# words work with custom music only, both before any writing.
draft_default = app.llm_providers.DRAFT_MODEL_DEFAULT
draft_other = app.llm_providers.DRAFT_MODELS[1]["id"]
check(draft_other != draft_default,
      "the draft model list moved under the shorts checks")
for value in (None, "", "  ", draft_default):
    check(short(U, {**script, "draft_model": value}, ""),
          f"a script draft model {value!r} refused")
for body in ({**script, "draft_model": draft_other},
             {**script, "topic": "small parks",
              "draft_model": draft_other}):
    exc = refused(lambda b=body: short(U, b, ""))
    check(getattr(exc, "status_code", None) == 422
          and getattr(exc, "detail", "")
          == "a draft model works with a topic only",
          f"a script draft model ran: {exc!r}")
# The agent gate stays stricter. Even the default refuses.
for value in (draft_default, draft_other):
    refuses(lambda v=value: short(
        U, {**script, "draft_model": v}, "", script_only=True),
        "finished script", f"the agent draft gate {value!r}")
before = len(topic_calls)
check(short(U, {"topic": "small parks",
                "draft_model": draft_other}, "")["draft_model"]
      == draft_other
      and len(topic_calls) == before + 1
      and topic_calls[-1][2] == draft_other,
      "a topic draft model broke or wrote twice")
for music in ("none", "house", "calm"):
    exc = refused(lambda m=music: short(U, {
        **script, "music": m, "music_prompt": "warm piano"}, ""))
    check(getattr(exc, "status_code", None) == 422
          and getattr(exc, "detail", "")
          == "music words work with custom music only",
          f"music words ran on {music}: {exc!r}")
for value in (None, "", "  "):
    check(short(U, {**script, "music": "none",
                    "music_prompt": value}, ""),
          f"empty music words {value!r} refused")
check(short(U, {**script, "music": "custom",
                "music_prompt": "warm piano"},
            "")["music_prompt"] == "warm piano",
      "custom music lost its words")
refuses(lambda: short(U, {**script, "music": "custom",
                          "music_prompt": "  "}, ""),
        "describe the music", "custom music with no words")
# A refused topic writes nothing, whichever music pick it is.
for body, words in (
        ({"topic": "small parks", "music": "none",
          "music_prompt": "warm piano"}, "custom music only"),
        ({"topic": "small parks", "music": "words"},
         "music choices")):
    before = len(topic_calls)
    refuses(lambda b=body: short(U, b, ""), words,
            f"a topic music pick {body}")
    check(len(topic_calls) == before,
          f"a refused topic still ran the writing route: {body}")
before = len(topic_calls)
check(short(U, {"topic": "small parks", "music": "custom",
                "music_prompt": "warm piano"}, "")
      and len(topic_calls) == before + 1,
      "a custom music topic broke or wrote twice")
check("custom music only" in mcp_server._SHORT_INPUTS[
    "music_prompt"]["description"],
    "the agent shorts schema still sells music words everywhere")

# A voice needs a spoken line, and a caption style past the
# plain one needs captions on. Captions with no spoken line
# stay on Seedance, because that lane speaks on its own.
for body in ({}, {"speech_voice": None}, {"speech_voice": ""},
             {"speech_voice": "  "},
             {"speech_voice": app.DEFAULT_SPEECH_VOICE},
             {"speech_voice": f" {app.DEFAULT_SPEECH_VOICE} "},
             {"speech_voice": other_voice,
              "speech_script": "hello"},
             # The clone pick keeps its downstream message.
             {"speech_voice": "clone"},
             {"speech_voice": "clone", "speech_script": "hello",
              "clone_reference_audio_b64": "x"},
             {"captions": True},
             {"captions": True, "caption_style": "karaoke"},
             {"captions": True, "caption_style": " Pop "},
             {"captions": 1, "caption_style": "karaoke"},
             {"caption_style": None}, {"caption_style": ""},
             {"caption_style": "  "},
             {"caption_style": "classic"},
             {"captions": False, "caption_style": " Classic "}):
    check(detail(body, "seedance") is None,
          f"a valid voice or caption body refused: {body}")
for body, words in (
        ({"speech_voice": other_voice}, "a voice needs a spoken line"),
        ({"speech_voice": other_voice, "speech_script": "  "},
         "a voice needs a spoken line"),
        ({"speech_voice": other_voice, "speech_script": None},
         "a voice needs a spoken line"),
        ({"speech_voice": "words"}, "a voice needs a spoken line"),
        ({"caption_style": "words"}, "caption styles on the list"),
        ({"captions": True, "caption_style": " KaraokeX "},
         "caption styles on the list"),
        ({"caption_style": 123}, "caption styles on the list"),
        ({"caption_style": "karaoke"},
         "a caption style needs captions on"),
        ({"captions": False, "caption_style": "pop"},
         "a caption style needs captions on"),
        ({"captions": 0, "caption_style": "KARAOKE"},
         "a caption style needs captions on"),
        ({"captions": "", "caption_style": " pop "},
         "a caption style needs captions on")):
    check(words in str(detail(body, "seedance")),
          f"a voice or caption field accepted: {body}")
# Captions on a lane with no speech or audio of its own need
# the spoken line they would show. A real line, captions off,
# native audio, and native speech all keep their old shape,
# and a sound off pick does not turn a native lane silent.
silent_words = "captions on this model need a spoken line"
for body in ({"captions": True},
             {"captions": 1, "caption_style": "karaoke"},
             {"captions": True, "speech_script": None},
             {"captions": True, "speech_script": ""},
             {"captions": True, "speech_script": "  "},
             {"captions": True, "speech_script": 123}):
    check(detail(body, "wan2.2") == silent_words,
          f"silent Wan captions accepted: {body}")
check(detail({"captions": True}, "hailuo23") == silent_words,
      "silent per second captions accepted")
check(detail({"captions": True, "caption_style": "words"},
             "wan2.2") == "pick one of the caption styles on the list",
      "a bad caption style lost its own refusal")
for body in ({}, {"captions": False}, {"captions": 0},
             {"captions": ""}, {"captions": None},
             {"captions": True, "speech_script": "hello"},
             {"captions": True, "speech_script": " hello ",
              "caption_style": "karaoke"}):
    check(detail(body, "wan2.2") is None,
          f"a valid silent lane caption body refused: {body}")
check(app._silent_captions("wan2.2", True, None)
      and not app._silent_captions("wan2.2", False, None)
      and not app._silent_captions("wan2.2", True, " hello ")
      and app._silent_captions("wan2.2", True, 123),
      "the silent captions helper read a line wrong")
native_audio = [model["id"] for model in app.MODELS
                if not app.lane_audio(model["id"])["native_speech"]
                and app.lane_audio(model["id"])["native_audio"]]
# Pin updated Dec 22, 2026: the registry integration added
# LTX 2.3, a native-audio lane with no speech claim, ahead of
# the Kling motion lanes in MODELS order.
# Pin updated Dec 22, 2026 (defect-fix expansion): Grok
# Imagine Video, LTX 2.3 Fast, FLUX 3 Max and Gemini Omni
# Flash joined the native-audio lanes in MODELS order.
# Pin updated Dec 22, 2026 (second defect-fix pass): the
# duplicate-label resolution removed grok_imagine and
# gemini_omni_flash as lanes (their fal routes compete
# inside the grok and omni12 lanes), so they leave this
# list; the surviving lanes' audio records are unchanged.
# Pin updated Dec 22, 2026 (catalog expansion): Wan 4
# Preview, Wan 4 Prime and Vidu Q4 Preview joined the
# native-audio lanes in MODELS order (native audio with
# no speech claim); the other three expansion lanes make
# no such claim or claim speech instead.
# Pin updated Dec 22, 2026 (catalog expansion wave 3):
# HeyGen Video, PixVerse C1 and Kandinsky 6 Pro joined
# the native-audio lanes in MODELS order (native audio
# with no speech claim); the wave's other six lanes are
# silent or claim speech instead.
check(native_audio == ["ltx23", "ltx23_fast",
                       "flux3_max",
                       "heygen_video", "pixverse_c1",
                       "kandinsky6_pro",
                       "kling26_motion", "kling3_motion",
                       "kling_o3_vref", "happyhorse_edit",
                       "vidu_q2", "vidlab2", "vidra3",
                       "wan4_preview", "wan4_prime",
                       "vidu_q4_preview",
                       "kling_o3", "kling_o3_pro",
                       "minimax_h3_max"],
      f"the native audio lanes moved: {native_audio}")
for model in native_audio:
    check(detail({"captions": True, "caption_style": "karaoke"},
                 model) is None
          and detail({"captions": True, "native_audio": False},
                     model) is None,
          f"{model} native audio captions changed")
check(detail({"captions": True, "caption_style": "karaoke"},
             "seedance") is None
      and detail({"captions": True, "native_audio": False},
                 "seedance") is None,
      "native speech captions changed")
# The whole shelf, read off the shelf and its audio record.
check([model["id"] for model in app.MODELS]
      and {model["id"] for model in app.MODELS}
      == set(app.LANE_AUDIO),
      "the shelf and its audio record no longer line up")
for model in (model["id"] for model in app.MODELS):
    audio = app.lane_audio(model)
    wanted = (silent_words
              if not audio["native_speech"]
              and not audio["native_audio"] else None)
    check(detail({"captions": True}, model) == wanted
          and detail({"captions": True,
                      "speech_script": "hello"}, model) is None
          and detail({"captions": False}, model) is None,
          f"{model} captions do not follow its audio record")

# A display quote leaves the create only picks alone, and
# still reads the length, size, and lane it prices.
check(detail({"speech_voice": other_voice,
              "caption_style": "karaoke", "captions": False},
             "seedance", check_create=False) is None
      and "length in seconds" in str(detail(
          {"segments": 2}, "seedance", check_create=False))
      and "lane is not offered" in str(detail(
          {"lane": "nsfw"}, "wan2.2", check_create=False)),
      "a display quote read the wrong picks")
check(quote(U, {"model": "wan2.2", "speech_voice": other_voice,
                "caption_style": "karaoke",
                "captions": False})["model"] == "wan2.2",
      "a display quote gained create only refusals")
# Silent captions are create only too. The display quote
# still prices the same job at the same price.
check(detail({"captions": True, "caption_style": "karaoke"},
             "wan2.2", check_create=False) is None
      and quote(U, {"model": "wan2.2", "captions": True,
                    "caption_style": "karaoke"})
      == quote(U, {"model": "wan2.2"}),
      "a silent caption display quote or its price changed")
for body, words in (
        ({"speech_voice": other_voice},
         "a voice needs a spoken line"),
        ({"caption_style": "karaoke", "captions": False},
         "a caption style needs captions on"),
        ({"captions": True, "caption_style": "karaoke"},
         silent_words),
        ({"caption_style": "words"}, "caption styles on the list"),
        ({"speech_voice": "clone"},
         "voice cloning needs a spoken line")):
    refuses(lambda b=body: create(
        U, {"model": "wan2.2", "prompt": "a moon", **b}, "", ""),
        words, f"create voice or caption {body}")
    refuses(lambda b=body: preflight(
        U, {"model": "wan2.2", "prompt": "a moon", **b}),
        words, f"preflight voice or caption {body}")
check(preflight(U, {"model": "wan2.2", "prompt": "a moon",
                    "captions": True, "speech_script": "hello",
                    "caption_style": "karaoke"}) is None
      and preflight(U, {"model": "wan2.2", "prompt": "a moon",
                        "speech_voice": other_voice,
                        "speech_script": "hello"}) is None,
      "captions with a spoken line or a voiced line broke")

# Retries, run for real against a capturing create. A chained
# per second record, a probed house record, every canonical
# house lane, an effect, and a Fun Camera job all come back
# as bodies the shared check accepts, dead picks scrubbed.
class FakeRequest:
    def __init__(self, body=None):
        self._body = body or {}

    async def json(self):
        return dict(self._body)


retry_jobs, retry_bodies, short_bodies = {}, [], []
retry_ns = dict(ns)
retry_ns.update({
    "Request": object, "Cookie": lambda default="": default,
    "jobs": retry_jobs, "users": {},
    "require_user": lambda request, session="": U,
    "_restore_house_generation": lambda parent: False,
    "_restore_short_generation": lambda parent: None,
    "_indexed_records": lambda user_id, ids: [],
    "_user_job_index": lambda user_id: {"ids": []},
    "_rate_limited": lambda *a: False,
    "bot_check_ok": lambda *a: True,
    "base_url": lambda request: "",
    "client_ip": lambda request: "",
    "_idempotent_create": lambda user, key, body, make: make(),
    "create_job_core": lambda user, body, base, ip, **kw: (
        retry_bodies.append(copy.deepcopy(body))
        or SimpleNamespace(body=json.dumps({"id": "child"}))),
    "create_short_core": lambda user, body, ip: (
        short_bodies.append(copy.deepcopy(body))
        or SimpleNamespace(body=json.dumps({"id": "shortchild"}))),
})
exec(fn("regenerate"), retry_ns)  # noqa: S102
exec(fn("retry_job"), retry_ns)  # noqa: S102


def retried(record):
    retry_jobs.clear()
    retry_jobs[record["id"]] = record
    asyncio.run(retry_ns["regenerate"](
        record["id"], FakeRequest(), ""))
    return retry_bodies[-1]


def video_record(**change):
    return {"id": "old", "user_id": U["id"], "status": "done",
            "lane": "draft", "prompt": "a moon",
            "model": "wan2.2", "segments_total": 1,
            "aspect_ratio": "9:16", **change}


made = retried(video_record(
    model="seedance", lane="seedance", segments_total=4,
    duration_seconds=60, resolution="720p",
    speech_voice=other_voice, speech_script="",
    captions=False, caption_style="karaoke"))
check(made["segments"] is None and made["lane"] is None
      and made["duration_seconds"] == 60
      and made["speech_voice"] is None
      and made["caption_style"] is None
      and detail(made, "seedance") is None,
      f"a chained per second retry kept a dead pick: {made}")
made = retried(video_record(
    model="hunyuan15", lane="hunyuan15", segments_total=3,
    duration_seconds=5.37, resolution="1080p",
    speech_voice="clone", speech_script=None,
    captions=False, caption_style="pop"))
check(made["duration_seconds"] is None
      and made["resolution"] is None
      and made["segments"] == 3 and made["lane"] == "hunyuan15"
      and made["speech_voice"] is None
      and "clone_reference_audio_b64" not in made
      and made["caption_style"] is None
      and detail(made, "hunyuan15") is None,
      f"a probed house retry kept a dead pick: {made}")
for model, canonical in app.HOUSE_MODEL_PRICING_LANE.items():
    if model == "wan2.2":
        continue
    made = retried(video_record(
        model=model, lane=canonical, duration_seconds=15,
        resolution="1080p",
        start_image_png_b64=PNG))
    check(made["lane"] == canonical
          and detail(made, model) is None,
          f"a {model} retry lost its canonical lane: {made}")
made = retried(video_record(
    lane="effects", effect=effect_id, start_image_png_b64=PNG,
    duration_seconds=5.37, resolution="1080p",
    speech_voice=other_voice, speech_script="hello",
    captions=True, caption_style="karaoke"))
check(made["lane"] == "effects" and made["effect"] == effect_id
      and made["speech_voice"] == other_voice
      and made["caption_style"] == "karaoke"
      and detail(made, "wan2.2") is None,
      f"an effect retry broke: {made}")
made = retried(video_record(
    lane="production", camera_presets=["fun-pan-left"],
    camera_speed=1.0, start_image_png_b64=PNG,
    duration_seconds=5.37, resolution="1080p",
    captions=True, caption_style="pop"))
check(made["lane"] == "production"
      and made["camera_presets"] == ["fun-pan-left"]
      and made["captions"] is False
      and made["caption_style"] is None
      and detail(made, "wan2.2") is None,
      f"a Fun Camera retry kept silent captions: {made}")
# The same dead pick on a silent per second record leaves
# before its style is read. Native audio and native speech
# records keep captions with no spoken line, sound off
# included, and the effect record above keeps a silent lane
# line and its captions.
made = retried(video_record(
    model="hailuo23", lane="hailuo23", duration_seconds=5,
    resolution="720p", speech_script="  ",
    captions=True, caption_style="karaoke"))
check(made["captions"] is False
      and made["caption_style"] is None
      and detail(made, "hailuo23") is None,
      f"a silent per second retry kept captions: {made}")
for model in ("vidlab2", "seedance"):
    made = retried(video_record(
        model=model, lane=model, duration_seconds=5,
        resolution="720p", native_audio=False,
        captions=True, caption_style="pop"))
    check(made["captions"] is True
          and made["caption_style"] == "pop"
          and made["native_audio"] is False
          and detail(made, model) is None,
          f"a {model} retry lost native captions: {made}")
# A short retry sends its written words and no draft model.
retry_jobs.clear()
retry_jobs["oldshort"] = {
    "id": "oldshort", "user_id": U["id"], "status": "error",
    "kind": "short", "short_lines": ["One clear line.",
                                     "Another clear line."],
    "short_topic": "small parks", "short_split": "auto",
    "short_visuals": "stock", "short_style": "",
    "short_music": "none", "music_prompt": "",
    "short_draft_model": draft_other}
asyncio.run(retry_ns["retry_job"]("oldshort", FakeRequest(), ""))
check("draft_model" not in short_bodies[-1]
      and short(U, dict(short_bodies[-1]), "")["topic"]
      == "small parks",
      f"a short retry kept its draft model: {short_bodies[-1]}")

# Drama captions need a spoken line in the cleaned
# storyboard. The real storyboard cleaner and create core
# run here, so whitespace is no line, and a refusal lands
# before the content gate, the hold, a job, or a shot.
drama_jobs, drama_plans = {}, {}
drama_gates, drama_holds, drama_shots = [], [], []
drama_ns = dict(ns)
drama_ns.update({
    "jobs": drama_jobs, "dramas": drama_plans, "users": {},
    "api_lane_state": lambda model: {"paused": False},
    "enforce_prompt_gate": lambda *a: drama_gates.append(a),
    "_drama_entity_refs": lambda user, entity: [],
    "classify_input_images": lambda **kw: "clean",
    "input_gate_refusal": lambda *a: None,
    "_check_video_concurrency": lambda user: None,
    "_drama_estimate": lambda user, seconds: {
        "cap_raw_cents": 30, "raw_cost_cents": 30,
        "balance_debit_cents": 40},
    "_drama_hold_rails": lambda user, est: (
        drama_holds.append(user["id"]) or ("balance", 40)),
    "stamp_input_verdict": lambda job, verdict: None,
    "_drama_create_shot_job": lambda user, parent, rec, shot:
        drama_shots.append(parent["id"]),
})
exec(fn("create_drama_core"), drama_ns)  # noqa: S102


def drama_body(name, lines, captions):
    drama_plans[name] = {
        "id": name, "user_id": U["id"], "source_text": "A walk",
        "title": "Moon", "summary": "Sam walks home",
        "parent_job_id": None}
    return {
        "drama_id": name, "captions": captions,
        "entities": {
            "people": [{
                "name": "Sam", "description": "A tall host",
                "picture": {"type": "character",
                            "character_id": "c1"},
                "approved": True}],
            "place": {"name": "Moon", "description": "Bright",
                      "approved": True}},
        "shots": [{
            "action": f"Sam walks through shot {index + 1}",
            "people": ["Sam"], "spoken_line": line,
            "speaker": "Sam"} for index, line in enumerate(lines)]}


make_drama = drama_ns["create_drama_core"]
for name, lines in (("empty", [""] * 4),
                    ("spaces", ["  "] * 4)):
    before = (len(drama_gates), len(drama_holds),
              len(drama_jobs), len(drama_shots))
    exc = refused(lambda n=name, rows=lines: make_drama(
        U, drama_body(n, rows, True), "", ""))
    check(getattr(exc, "status_code", None) == 422
          and getattr(exc, "detail", "")
          == "Captions need at least one spoken line. "
             "Add a line or turn captions off."
          and before == (len(drama_gates), len(drama_holds),
                         len(drama_jobs), len(drama_shots))
          and drama_plans[name]["parent_job_id"] is None,
          f"Drama captions with {name} lines ran or held: {exc!r}")
made = make_drama(U, drama_body(
    "one-line", ["", "", "Hello there.", ""], True), "", "")
check(made.status_code == 202 and made.content["captions"] is True
      and len(drama_holds) == 1 and len(drama_shots) == 1,
      f"Drama captions with one line broke: {made.content}")
made = make_drama(U, drama_body("off", [""] * 4, False), "", "")
check(made.status_code == 202 and made.content["captions"] is False
      and len(drama_holds) == 2 and len(drama_shots) == 2,
      f"a Drama episode with captions off broke: {made.content}")

# The studio. Only Wan 2.2 sends a lane, a guided clip sends
# no lane at all, and one scrub at the send covers a fresh
# build and a parked creation alike.
clip_body = SRC[SRC.index("function mfClipBody"):
                SRC.index("async function mfQuoteClip")]
check("body.lane" not in clip_body and "lane:" not in clip_body,
      "a guided clip sends a lane again")
check("...(model === 'wan2.2'" in SRC
      and "? { lane: selectedEffect ? 'effects' : $('lane').value } : {})"
      in SRC,
      "the studio sends the hidden lane select on a house model")
fire = SRC[SRC.index("async function fireCreate"):
           SRC.index("// After any sign in")]
for words in ("isHouseModel(d.body.model) && d.body.model !== 'wan2.2'",
              "delete d.body.lane;",
              "d.body.speech_voice !== 'clone'",
              "d.body.speech_voice = '';",
              "if (!d.body.captions) d.body.caption_style = '';",
              "delete d.body.draft_model;",
              "if (d.body.music !== 'custom') delete d.body.music_prompt;"):
    check(words in fire and fire.index(words)
          < fire.index("await api(d.endpoint"),
          f"the studio send scrub lost {words!r}")
check("String(d.body.speech_script || '').trim()" in fire
      and "String(d.body.script || '').trim()" in fire,
      "the studio scrub stopped reading the words themselves")

# The Clip website quote. The picks stay out of the price and
# the answer by design, and a pick nobody can run refuses
# before a link is probed. The real cleaner and price run
# here, past the fake the create checks above ride.
clip_ns = dict(ns)
probes = []
clip_ns.update({
    "Request": object, "Cookie": lambda default="": default,
    "require_user": lambda request, session="": U,
    "ceiling_allows": lambda user, cost: True,
    "free_jobs_total": lambda user: 0,
    "clip_probe": SimpleNamespace(remote=lambda url: (
        probes.append(url)
        or {"duration": 600, "title": "A video"})),
})
for name in ("_clean_clip_options", "_clip_quote_source",
             "_clip_quote_for", "quote_clip"):
    exec(fn(name), clip_ns)  # noqa: S102


def clip_quote(body):
    return asyncio.run(clip_ns["quote_clip"](
        FakeRequest(body), ""))


plain_clip = clip_quote({"duration_seconds": 600})
picked_clip = clip_quote({
    "duration_seconds": 600, "clip_count": 6, "length": "long",
    "caption_style": "hype", "layout": "zoom"})
check(picked_clip == plain_clip
      and picked_clip["balance_charge_cents"]
      == plain_clip["balance_charge_cents"] > 0,
      "real Clip picks moved the website quote or its shape")
link = "https://www.youtube.com/watch?v=abc123"
for body, words in (
        ({"clip_count": 99}, "clip count"),
        ({"length": "words"}, "length must be"),
        ({"caption_style": "words"}, "caption style must be"),
        ({"layout": "words"}, "layout must be")):
    before = len(probes)
    refuses(lambda b=body: clip_quote({"url": link, **b}), words,
            f"a Clip quote pick {body}")
    check(len(probes) == before,
          f"an invalid Clip pick still probed the link: {body}")
check(clip_quote({"url": link, "clip_count": "auto"})["title"]
      == "A video" and len(probes) == 1,
      "a real Clip link quote broke")

# The studio JS regex escapes and the worker ffmpeg escape
# are real backslashes in the strings, with no SyntaxWarning.
for rel in ("platform/app.py", "modal-worker/app.py"):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        compile((ROOT / rel).read_text(), rel, "exec")
    check(not [w for w in caught
               if issubclass(w.category, SyntaxWarning)],
          f"{rel} still carries a SyntaxWarning")

if failures:
    print("FAIL")
    for failure in failures:
        print(" -", failure)
    sys.exit(1)
print("check_inapplicable_fields: all checks passed")
