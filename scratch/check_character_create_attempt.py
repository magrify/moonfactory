#!/usr/bin/env python3
"""A website character create attempt names its exact work.

The real route, save core, fingerprint, profile cleaner, and
public shape are extracted by AST and run against recording
fakes. The same attempt and work reads one character back.
Different work refuses before a picture is stored or judged.
No network, Modal, provider, generation, render, upload,
payment, or spend.
"""
import ast
import asyncio
import copy
import hashlib
import json
import secrets as pysecrets
import sys
import textwrap
import threading
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))
import pricing  # noqa: E402

SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)
failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)


def fn(name):
    for node in ast.walk(TREE):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and node.name == name:
            return textwrap.dedent(ast.get_source_segment(SRC, node))
    raise AssertionError(name)


class HTTPException(Exception):
    def __init__(self, status_code=None, detail=""):
        self.status_code, self.detail = status_code, detail


class Req:
    def __init__(self, body):
        self._body = body

    async def json(self):
        return copy.deepcopy(self._body)


jobs, users, calls = {}, {}, {"store": 0, "judge": 0, "save": 0}
current = [None]
locks = {}


def store_images(images):
    calls["store"] += 1
    return [{"b64": raw, "fal_url": "https://files.test/x.png"}
            for raw in images]


def judge(**kw):
    calls["judge"] += 1
    return {"score": 0.0, "flagged": False}


def save_user(user):
    calls["save"] += 1
    users[f"id:{user['id']}"] = copy.deepcopy(user)


ns = {
    "HTTPException": HTTPException, "Request": object,
    "Cookie": lambda default="": default,
    "hashlib": hashlib, "json": json, "pysecrets": pysecrets,
    "jobs": jobs, "users": users,
    "SPEECH_VOICES": ("af_heart", "am_adam"),
    "MAX_CHARACTERS": 5, "MAX_CHARACTER_IMAGES": 10,
    "CHARACTER_TRAINING_READY": False,
    "SOUL2_TRAINING_READY": True,
    "pricing": pricing,
    "require_user": lambda request, session="": current[0],
    "is_paid": lambda user: True,
    "enforce_prompt_gate": lambda *a, **k: None,
    "client_ip": lambda request: "127.0.0.1",
    "_user_lock": lambda uid: locks.setdefault(uid, threading.RLock()),
    "_store_character_images": store_images,
    "classify_input_images": judge,
    "save_user": save_user, "_now": lambda: 4_000_000.0,
}
for name in ("clean_character_profile", "_public_character",
             "_character_paid", "_character_create_fingerprint",
             "_character_create_seen", "_save_character_core",
             "create_character"):
    exec(fn(name), ns)  # noqa: S102


def account(uid="u1", characters=None):
    user = {"id": uid, "characters": characters or [],
            "balance_cents": 1000}
    users[f"id:{uid}"] = copy.deepcopy(user)
    current[0] = user
    return user


def create(body):
    return asyncio.run(ns["create_character"](Req(body), ""))


def refused(body):
    try:
        create(body)
    except HTTPException as exc:
        return exc
    return None


KEY = "attempt-key-123"
BODY = {"name": "Mia", "description": "Red coat",
        "voice": "af_heart", "images": ["QUJD", "REVG"],
        "idempotency_key": KEY}

# Same attempt, same work. One mint, one store, one judging.
account()
one = create(BODY)
before = dict(calls)
two = create({**BODY, "name": "  Mia  "})
check(one == two and calls == before
      and len(users["id:u1"]["characters"]) == 1,
      f"the same work minted or stored twice {one} {two} {calls}")
record = users["id:u1"]["characters"][0]
check(len(record["save_fingerprint"]) == 64
      and KEY not in json.dumps(record)
      and "save_fingerprint" not in one
      and "save_attempt" not in one,
      "the attempt stored a raw key or left in the answer")

# Every material change under that attempt refuses first.
for change in ({"name": "Sam"}, {"description": "Blue coat"},
               {"voice": "am_adam"}, {"images": ["QUJD"]},
               {"images": ["REVG", "QUJD"]},
               {"images": ["QUJD", "R0hJ"]}):
    before = (dict(calls), copy.deepcopy(users["id:u1"]))
    exc = refused({**BODY, **change})
    check(exc is not None and exc.status_code == 409
          and "different work" in exc.detail
          and before == (calls, users["id:u1"]),
          f"different work rode one attempt {change} {exc!r}")

# The same key on another account is that account's own work.
account("u2")
other = create(BODY)
check(other["id"] != one["id"]
      and len(users["id:u2"]["characters"]) == 1
      and users["id:u2"]["characters"][0]["save_fingerprint"]
      != record["save_fingerprint"],
      "an attempt crossed accounts")

# A finished portrait job is the attempt. Its exact save
# replays, a renamed or swapped save refuses, and another
# account's job never names work here.
account()
jobs["img1"] = {"id": "img1", "user_id": "u1", "kind": "image",
                "status": "done"}
portrait = {"name": "Mia", "description": "Red coat",
            "source_job_id": "img1", "images": ["QUJD"]}
made = create(portrait)
before = dict(calls)
check(create(portrait) == made and calls == before,
      "a lost portrait save minted twice")
for change in ({"name": "Sam"}, {"images": ["REVG"]}):
    exc = refused({**portrait, **change})
    check(exc is not None and exc.status_code == 409
          and calls == before
          and len(users["id:u1"]["characters"]) == 1,
          f"a portrait attempt took different work {change}")
account("u2")
exc = refused(portrait)
check(exc is not None and exc.status_code == 422,
      "another account's portrait named work")

# At the cap the exact replay still answers and different
# work still refuses as different work, not as a sixth mint.
full = copy.deepcopy(users["id:u1"]["characters"])
full += [{"id": f"c{i}", "name": f"C{i}", "description": "",
          "voice": "", "elements": [], "images": [],
          "train_status": "none"} for i in range(4)]
account(characters=full)
check(create(portrait)["id"] == made["id"],
      "the cap hid an exact replay")
exc = refused({**portrait, "name": "Sam"})
check(exc is not None and exc.status_code == 409,
      "the cap changed a different work refusal")

# A record from before fingerprints is adopted, never
# duplicated. No attempt at all keeps the old plain save.
legacy = {"id": "old", "name": "Mia", "description": "",
          "voice": "", "elements": [], "images": [{"b64": "QUJD"}],
          "train_status": "none",
          "save_attempt": "key:" + hashlib.sha256(
              KEY.encode()).hexdigest()}
account(characters=[legacy])
before = dict(calls)
check(create(BODY)["id"] == "old" and calls == before,
      "a legacy attempt duplicated")
plain = create({"name": "Sam", "images": ["QUJD"]})
check(plain["name"] == "Sam"
      and len(users["id:u1"]["characters"]) == 2,
      "a plain save with no attempt broke")

# Every website save names an attempt bound to its work, and
# the generated person names its own finished job.
for frag in ("source_job_id: mfState[p].personJobId",
             "mfWorkAttempt(btn, name + '|' + mfFileWork(files))",
             "mfWorkAttempt(btn, $('character-name').value",
             "libWorkAttempt(btn, $('lib-char-name').value",
             "idempotency_key: btn.dataset.attempt"):
    check(frag in SRC, f"a website save lost its attempt {frag}")
check(SRC.count("'/api/characters', { method: 'POST'") == 4
      and SRC.count("'/api/characters', charJson('POST'") == 1,
      "the website character saves moved, recheck their attempts")

if failures:
    print("FAIL check_character_create_attempt")
    for failure in failures:
        print(" -", failure)
    sys.exit(1)
print("PASS check_character_create_attempt")
