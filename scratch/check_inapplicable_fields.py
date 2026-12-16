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
import base64
import copy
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
check("_image_params(body)" in fn("quote_image_core")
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
