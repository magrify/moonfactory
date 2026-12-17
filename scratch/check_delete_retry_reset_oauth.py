"""Job deletion, retry inputs, reset keys, older OAuth grants.

Offline only. No Modal, deploy, generation, render, provider,
payment, or spend.
"""
import ast
import asyncio
import base64
import hashlib
import json
import re
import secrets as pysecrets
import sys
import tempfile
import threading
import time
import types
import uuid
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))
import mcp_oauth  # noqa: E402

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)


SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)


def func_src(name):
    for node in ast.walk(TREE):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and node.name == name:
            out = ast.get_source_segment(SRC, node) or ""
            lines = [x for x in out.splitlines()
                     if not x.strip().startswith("@")]
            # Nested routes keep their indent. Dedent by the def.
            pad = len(lines[0]) - len(lines[0].lstrip())
            return "\n".join(x[pad:] if len(x) >= pad else x
                             for x in lines)
    return ""


class HTTPException(Exception):
    def __init__(self, status_code=400, detail=""):
        self.status_code = status_code
        self.detail = detail


# -- deletion takes derivatives, the voice clip, and own children --
FILES = Path(tempfile.mkdtemp())
for d in ("beds", "voice", "voice_clone", "voice_refs",
          "audio_worker"):
    (FILES / d).mkdir()
m = re.search(r"_JOB_FILE_SUFFIXES = \((.*?)\)", SRC, re.S)
jobs = {
    "job1": {"id": "job1", "user_id": "u1",
             "clone_children": ["vc1", "other"],
             "short_picture_jobs": ["pic1"]},
    "vc1": {"id": "vc1", "user_id": "u1", "clone_parent": "job1"},
    "pic1": {"id": "pic1", "user_id": "u1", "short_parent": "job1"},
    "other": {"id": "other", "user_id": "u2",
              "clone_parent": "job1"},
}
forgot = []
ns = {"FILES_DIR": FILES, "Path": Path, "jobs": jobs,
      "_JOB_FILE_SUFFIXES": tuple(re.findall(r'"([^"]+)"', m.group(1))),
      "_r2_forget": lambda p: forgot.append(str(p)),
      "legal_holds": {},
      "_unindex_job": lambda uid, jid: None}
for name in ("_job_file_manifest", "_unlink_job_files",
             "legal_hold_active", "_delete_own_child_jobs"):
    exec(func_src(name), ns)
made = []
for name in ("job1.mp4", "job1.web.tmp.mp4", "job1.lipsync.mp4",
             "job1.wordcheck.wav", "job1.wordfix.mp4",
             "job1.captions.ass", "job1.captioned.mp4",
             "job1.chain.mp4", "job1.chain.txt", "job1.shots.txt",
             "job1.seg2.mp4", "job1.seg2.frame.png",
             "job1.ecframe0.jpg", "job1.ecref15000.mp4",
             "pic1.png", "job12.mp4"):
    (FILES / name).write_bytes(b"x"); made.append(FILES / name)
for rel in ("voice/job1.wav", "voice_refs/job1.mp3",
            "voice_clone/vc1.wav", "beds/job1.wav"):
    (FILES / rel).write_bytes(b"x"); made.append(FILES / rel)
gone = ns["_delete_own_child_jobs"](jobs["job1"])
survivors = ns["_unlink_job_files"]("job1", jobs["job1"])
check(gone == ["vc1", "pic1"] and "other" in jobs,
      "own clone and picture children go, another account stays")
check(not survivors and all(not p.exists() for p in made[:-5]),
      "numbered and finishing derivatives go")
check((FILES / "job12.mp4").exists(),
      "a longer job id is not swept")
check(all(not (FILES / r).exists() for r in
          ("voice/job1.wav", "voice_refs/job1.mp3",
           "voice_clone/vc1.wav", "beds/job1.wav")),
      "voice, reference, clone child, and bed go")
check(any(x.endswith("voice_refs/job1.wav") for x in forgot),
      "R2 reference copies go even with no volume copy")
check("_delete_own_child_jobs(job)" in func_src("delete_job"),
      "the delete route uses the child sweep")

# -- a password reset revokes API keys --
kns = {"hashlib": hashlib, "pysecrets": pysecrets, "uuid": uuid,
       "time": time, "threading": threading,
       "API_KEY_PREFIX": "mf_live_", "_API_KEY_LOCK": threading.Lock()}
for name in ("api_key_digest", "api_key_public_view",
             "api_key_create", "api_key_entries", "api_key_list",
             "api_key_active_count", "api_key_resolve",
             "api_key_revoke", "api_key_revoke_all"):
    exec(func_src(name), kns)
store = {}
k1, _ = kns["api_key_create"](store, "u1", "one", now=1)
k2, e2 = kns["api_key_create"](store, "u1", "two", now=2)
k3, _ = kns["api_key_create"](store, "u2", "theirs", now=3)
kns["api_key_revoke"](store, "u1", e2["id"])
check(kns["api_key_revoke_all"](store, "u1") == 1,
      "reset revokes only live keys")
check(kns["api_key_resolve"](store, k1) is None
      and kns["api_key_resolve"](store, k2) is None
      and kns["api_key_resolve"](store, k3),
      "old keys die and another account keeps its key")
check("api_key_revoke_all(api_keys" in
      func_src("password_reset_confirm"),
      "the reset route revokes keys")

# -- retry and regenerate keep stored inputs --
class Req:
    async def json(self):
        return {}


user = {"id": "u1", "verified": True, "balance_cents": 0}
captured = {}


def created(body, jid="new1"):
    captured.clear(); captured.update(body)
    return types.SimpleNamespace(body=json.dumps({"id": jid}))


(FILES / "voice_refs" / "vid1.wav").write_bytes(b"RIFFvoice")
rjobs = {"vid1": {
    "id": "vid1", "user_id": "u1", "status": "error",
    "lane": "kling4", "model": "kling4", "prompt": "p",
    "user_prompt": "p", "speech_script": "hello",
    "speech_voice": "clone", "clone_reference_ext": "wav",
    "clone_reference_text": "my line", "captions": True,
    "caption_style": "karaoke",
    "lower_third": {"name": "Sam", "sub": "Host"},
    "negative_prompt": "blur", "chain_seed": 42,
    "duration_seconds": 5, "resolution": "4K",
    "native_audio": False, "dynamic_range": "hdr",
    "aspect_ratio": "16:9", "segments_total": 1,
    "controls": {"seed": 42}}}
rns = {
    "require_user": lambda r, c="": user, "jobs": rjobs,
    "HTTPException": HTTPException, "json": json,
    "base64": base64, "FILES_DIR": FILES,
    "_restore_house_generation": lambda j: False,
    "_indexed_records": lambda uid, ids: [],
    "_user_job_index": lambda uid: {"ids": []},
    "DEFAULT_MODEL": "wan", "CLONE_VOICE_ID": "clone",
    "controls": types.SimpleNamespace(video_entry=lambda m: None),
    "_rate_limited": lambda *a: False,
    "bot_check_ok": lambda *a: True, "client_ip": lambda r: "ip",
    "base_url": lambda r: "https://x",
    "create_job_core": lambda u, b, base, ip, **kw: created(b),
    "MAX_FREE_RETRIES": 0, "users": {}, "save_user": lambda u: None,
    "Request": object, "Cookie": lambda default="": default,
    "meta": {}, "hashlib": hashlib, "_now": lambda: 99.0,
    "_user_lock": lambda uid: threading.RLock(),
    "public_job": lambda job: {"id": job["id"]},
    "JSONResponse": type("JSONResponse", (), {}),
}
for _node in TREE.body:
    if isinstance(_node, ast.Assign) and any(
            isinstance(t, ast.Name)
            and t.id in ("_COMMON_CREATE_FIELDS", "MOTION_MODELS",
                         "PER_SECOND_MODELS", "LANE_AUDIO")
            for t in _node.targets):
        exec(ast.get_source_segment(SRC, _node), rns)
for _name in ("lane_audio", "_silent_captions",
              "_end_frame_only_allowed",
              "_unknown_create_fields", "_unknown_fields_detail",
              "_refuse_unknown_fields", "_idempotent_create"):
    exec(func_src(_name), rns)
exec(func_src("regenerate"), rns)
asyncio.run(rns["regenerate"]("vid1", Req(), ""))
check(base64.b64decode(captured["clone_reference_audio_b64"])
      == b"RIFFvoice"
      and captured["clone_reference_text"] == "my line",
      "a cloned voice video retries with its kept recording")
check(captured["caption_style"] == "karaoke"
      and captured["lower_third"]["name"] == "Sam"
      and captured["negative_prompt"] == "blur"
      and captured["seed"] is None
      and captured["native_audio"] is False
      and captured["dynamic_range"] == "hdr",
      "caption, title, sound, and picture picks stay, and a "
      "seed Kling never sent leaves the retry")
rjobs["vid1"] = {**rjobs["vid1"], "speech_voice": None,
                 "has_start_image": True}
try:
    asyncio.run(rns["regenerate"]("vid1", Req(), ""))
    check(False, "a missing start picture must refuse")
except HTTPException as exc:
    check(exc.status_code == 422 and "start picture" in exc.detail,
          "a missing start picture is named, never dropped")

meta = {}
photo = FILES / "photo.jpg"; photo.write_bytes(b"photo")
clip = FILES / "clip.mp4"; clip.write_bytes(b"clip")
tjobs = {
    "s1": {"id": "s1", "user_id": "u1", "status": "error",
           "kind": "short", "short_lines": ["a", "b"],
           "short_topic": "trains", "speech_voice": "af_heart"},
    "t1": {"id": "t1", "user_id": "u1", "status": "error",
           "kind": "template", "template": "presenter",
           "hf_fields": {"script": "hi"},
           "upload_path": str(photo)},
    "t2": {"id": "t2", "user_id": "u1", "status": "error",
           "kind": "template", "template": "captions",
           "hf_fields": {}, "upload_path": str(clip),
           "source_duration": 12.0},
}
tns = {**rns, "jobs": tjobs, "meta": meta, "Path": Path,
       "pysecrets": pysecrets, "_now": lambda: 99,
       "_restore_short_generation": lambda j: False,
       "DEFAULT_SPEECH_VOICE": "af_heart",
       "create_short_core": lambda u, b, ip: created(b, "s2"),
       "create_template_core": lambda u, b, ip: created(b, "t9")}
exec(func_src("retry_job"), tns)
asyncio.run(tns["retry_job"]("s1", Req(), ""))
check(captured["topic"] == "trains" and captured["script"] == "a\nb",
      "a short keeps its topic and exact words")
asyncio.run(tns["retry_job"]("t1", Req(), ""))
rec = meta[f"templateupload:{captured['upload_id']}"]
check(rec["kind"] == "image" and rec["path"] == str(photo),
      "a presenter keeps its photo")
asyncio.run(tns["retry_job"]("t2", Req(), ""))
rec = meta[f"templateupload:{captured['upload_id']}"]
check(rec["kind"] == "video" and rec["duration"] == 12.0,
      "captions retry in the record shape creation checks")

# -- older OAuth grants stay visible and disconnectable --
store = {}
for i in range(55):
    gid = f"g{i}"
    store[f"mcpoauth:grant:{gid}"] = {
        "id": gid, "user_id": "u1", "client_name": "ChatGPT",
        "created_at": i, "expires": 9999, "revoked": False,
        "last_used_at": None}
store["mcpoauth:grant:theirs"] = {
    "id": "theirs", "user_id": "u2", "created_at": 0,
    "expires": 9999, "revoked": False}
store["mcpoauth:grant:g54"]["revoked"] = True
store["mcpoauth:user:u1"] = [f"g{i}" for i in range(5, 55)]
listed = mcp_oauth.list_connections(store, "u1", now=100)
check(len(listed) == 54 and listed[0]["id"] == "g0",
      "grants pushed out of the old fifty are visible again")
check("theirs" not in [x["id"] for x in listed]
      and len(store["mcpoauth:user:u1"]) == 54,
      "the repaired index holds only this account live grants")
check(mcp_oauth.revoke_connection(store, "u1", "g0", now=100),
      "an older grant can be disconnected")
check("[-50:]" not in (ROOT / "platform" / "mcp_oauth.py").read_text(),
      "new grants never push live grants out")

if failures:
    print("FAIL")
    for f in failures:
        print(" -", f)
    sys.exit(1)
print("check_delete_retry_reset_oauth: all checks passed")
