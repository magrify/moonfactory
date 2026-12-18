#!/usr/bin/env python3
"""Agent characters from owned pictures. Local mocks only."""

import ast
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))
sys.path.insert(0, str(ROOT / "cli"))
import app, mcp_server  # noqa: E402
import moonfactory as cli  # noqa: E402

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
            return ast.get_source_segment(SRC, node)
    raise AssertionError(name)


class HTTPException(Exception):
    def __init__(self, status_code=None, detail=None):
        self.status_code, self.detail = status_code, detail


tmp = Path(tempfile.mkdtemp())
users, jobs, meta, held = {}, {}, {}, set()
classified, hosted = [], {"ok": True}
PNG = b"\x89PNG\r\n\x1a\nportrait"


def gate(user, lane, ip, *texts):
    if user.get("suspended") or any("BAD" in str(x) for x in texts):
        raise HTTPException(400, "refused")


ns = dict(vars(app))
ns.update({
    "HTTPException": HTTPException, "users": users, "jobs": jobs,
    "meta": meta,
    "MAX_CHARACTERS": 5, "MAX_CHARACTER_IMAGES": 10,
    "_now": lambda: 2_000_000.0, "enforce_prompt_gate": gate,
    "_rate_limited": lambda *a: False,
    "mirror_status": lambda job: job,
    "legal_hold_active": lambda job_id: job_id in held,
    "ensure_image_file": lambda job: tmp / f"{job['id']}.png",
    "_fal_upload_bytes": lambda *a: "https://hosted.test/x.png"
    if hosted["ok"] else None,
    "classify_input_images": lambda b64_images=None, **k:
        classified.append(list(b64_images or []))
        or {"flagged": False},
})
for name in (
        "save_user", "is_paid", "_public_character",
        "_character_paid", "_store_character_images",
        "_find_character", "_characters_core",
        "_character_create_seen", "_save_character_core",
        "_character_upload_rec",
        "_character_job_plan",
        "quote_character_core", "create_character_core",
        "_character_edit_record", "_character_attempt",
        "_character_attempt_seen", "_character_attempt_note",
        "_update_character_core",
        "_add_character_element_core",
        "_drama_entity_refs"):
    exec(fn(name), ns)  # noqa: S102

server = mcp_server.MoonfactoryMCP({
    "characters": ns["_characters_core"],
    "quote_character": lambda u, b: ns["quote_character_core"](
        u, b, "127.0.0.1"),
    "create_character": lambda u, b: ns["create_character_core"](
        u, b, "127.0.0.1"),
    "update_character": lambda u, cid, b:
        ns["_update_character_core"](u, cid, b, "127.0.0.1"),
    "add_character_element": lambda u, cid, b:
        ns["_add_character_element_core"](u, cid, b, "127.0.0.1"),
    "create_checks": lambda u, kind: None},
    secret=lambda: "test-secret", store=meta,
    base_url="https://moonfactory.test", now=lambda: 2_000_000.0)


def reset(**extra):
    users.clear(); jobs.clear(); meta.clear(); held.clear()
    classified.clear(); hosted["ok"] = True
    user = {"id": "u", "email": "u@example.com", "plan": "free",
            "verified": True, "net_paid_cents": 2000.0,
            "balance_cents": 1000, "free_jobs_total": 2,
            "characters": []}
    user.update(extra)
    users["id:u"] = user
    users["email:u@example.com"] = user
    jobs["img1"] = {"id": "img1", "user_id": "u", "kind": "image",
                    "status": "done"}
    (tmp / "img1.png").write_bytes(PNG)
    return user


def refused(call):
    try:
        call()
    except Exception:
        return True
    return False


body = {"name": "Mia", "description": "Red coat",
        "voice": "af_heart", "image_job_ids": ["img1"]}
user = reset()
quoted = server.call_tool(user, "quote_character", body)
check(quoted["spendable"] and quoted["balance_cents"] == 0
      and quoted["quote"]["generation_count"] == 0
      and quoted["quote"]["images"][0]["format"] == "png"
      and not users["id:u"]["characters"],
      f"character quote moved {quoted}")
check("b64" not in json.dumps(quoted)
      and "hosted.test" not in json.dumps(quoted),
      "quote leaked picture data")
approval = {"quote_token": quoted["quote_token"],
            "confirm_spend": True, "max_cents": 0,
            "idempotency_key": "character-1"}
made = server.call_tool(user, "create_character",
                        {**body, **approval})
again = server.call_tool(user, "create_character",
                         {**body, **approval})
saved = users["id:u"]["characters"]
check(made["character"]["name"] == "Mia"
      and "file_url" not in json.dumps(made)
      and again.get("idempotent_replay") and len(saved) == 1
      and classified and users["id:u"]["balance_cents"] == 1000
      and users["id:u"]["free_jobs_total"] == 2,
      "character create or replay moved")

cid = saved[0]["id"]
edited = server.call_tool(user, "update_character", {
    "character_id": cid, "description": "Blue coat"})
check(edited["character"]["name"] == "Mia"
      and edited["character"]["description"] == "Blue coat"
      and edited["character"]["image_count"] == 1,
      "profile edit moved")
check(refused(lambda: server.call_tool(user, "update_character", {
    "character_id": cid, "voice": "clone"})), "clone voice saved")
check(refused(lambda: server.call_tool(user, "update_character", {
    "character_id": cid, "name": "BAD"})), "bad words saved")
check(refused(lambda: server.call_tool(user, "quote_character", {
    **body, "image": "x"})), "file data accepted")

# Changed file refuses at requote.
user = reset()
quoted = server.call_tool(user, "quote_character", body)
(tmp / "img1.png").write_bytes(PNG + b"changed")
check(refused(lambda: server.call_tool(user, "create_character", {
    **body, "quote_token": quoted["quote_token"],
    "confirm_spend": True, "max_cents": 0,
    "idempotency_key": "character-2"}))
      and not users["id:u"]["characters"], "changed file saved")

for extra, label in (
        ({"net_paid_cents": 0}, "free"),
        ({"verified": False}, "unverified"),
        ({"past_due": True}, "past due"),
        ({"characters": [{"id": str(i), "name": "x"}
                         for i in range(5)]}, "cap")):
    user = reset(**extra)
    quoted = server.call_tool(user, "quote_character", body)
    check(not quoted["spendable"] and "quote_token" not in quoted,
          f"{label} character got a token")

for mutate, label in (
        (lambda: jobs["img1"].update(user_id="other"), "other"),
        (lambda: jobs["img1"].update(status="running"), "running"),
        (lambda: jobs["img1"].update(removed=True), "removed"),
        (lambda: held.add("img1"), "held"),
        (lambda: (tmp / "img1.png").write_bytes(b"RIFFwebp"), "webp")):
    user = reset(); mutate()
    check(refused(lambda: server.call_tool(
        user, "quote_character", body)), f"{label} image quoted")
user = reset()
check(refused(lambda: server.call_tool(user, "quote_character", {
    **body, "image_job_ids": ["img1", "img1"]})), "duplicate quoted")

# Hosting can fail. Stored bytes and truthful count remain.
user = reset(); hosted["ok"] = False
quoted = server.call_tool(user, "quote_character", body)
made = server.call_tool(user, "create_character", {
    **body, "quote_token": quoted["quote_token"],
    "confirm_spend": True, "max_cents": 0,
    "idempotency_key": "character-3"})
check(made["character"]["hosted_count"] == 0
      and made["character"]["image_count"] == 1,
      "hosting failure lied")

# Drama saved person lookup uses the list and stamped verdict.
character = users["id:u"]["characters"][0]
refs = ns["_drama_entity_refs"](users["id:u"], {"picture": {
    "type": "character", "character_id": character["id"]}})
check(len(refs) == 1, "drama character lookup broken")
character["input_verdict"] = {"flagged": True}
check(refused(lambda: ns["_drama_entity_refs"](
    users["id:u"], {"picture": {
        "type": "character", "character_id": character["id"]}})),
    "drama ignored character verdict")


# Local photo uploads resolve by owned id only.
user = reset()
photo = tmp / "private-photo"
photo.write_bytes(PNG + b"local")
meta["characterupload:up1"] = {
    "user_id": "u", "path": str(photo), "bytes": photo.stat().st_size,
    "format": "png", "sha256": "stored", "created_at": 1}
upload_body = {"name": "Mia", "upload_ids": ["up1"]}
quoted = server.call_tool(user, "quote_character", upload_body)
check(quoted["spendable"]
      and quoted["quote"]["images"][0]["upload_id"] == "up1"
      and str(photo) not in json.dumps(quoted)
      and "filename" not in json.dumps(quoted),
      "photo upload quote moved or leaked")
check(refused(lambda: server.call_tool(user, "quote_character", {
    **upload_body, "image_job_ids": ["img1"]})), "mixed pictures quoted")
check(refused(lambda: server.call_tool(user, "quote_character", {
    **upload_body, "path": "/tmp/x"})), "photo path accepted")
meta["characterupload:up1"]["user_id"] = "other"
check(refused(lambda: server.call_tool(
    user, "quote_character", upload_body)), "other upload quoted")
meta["characterupload:up1"]["user_id"] = "u"
photo.write_bytes(PNG + b"changed")
check(refused(lambda: server.call_tool(user, "create_character", {
    **upload_body, "quote_token": quoted["quote_token"],
    "confirm_spend": True, "max_cents": 0,
    "idempotency_key": "character-photo-changed"})),
    "changed upload saved")
quoted = server.call_tool(user, "quote_character", upload_body)
made = server.call_tool(user, "create_character", {
    **upload_body, "quote_token": quoted["quote_token"],
    "confirm_spend": True, "max_cents": 0,
    "idempotency_key": "character-photo"})
cid = made["character"]["id"]
check(made["character"]["image_count"] == 1 and classified,
      "photo character did not save through shared core")

# Words only elements use the website core and stay non idempotent.
added = server.call_tool(user, "add_character_element", {
    "character_id": cid, "kind": "outfit", "name": "Red coat",
    "description": "Long wool coat"})
check(added["balance_cents"] == 0
      and added["generation_count"] == 0
      and added["character"]["elements"][0]["kind"] == "outfit"
      and not added["character"]["elements"][0]["has_image"],
      "words element moved")
for bad in ({"image": "x"}, {"upload_id": "up1"}, {"url": "x"},
            {"path": "x"}, {"job_id": "img1"}):
    check(refused(lambda bad=bad: server.call_tool(
        user, "add_character_element", {
            "character_id": cid, "kind": "prop", "name": "Key",
            **bad})), f"element accepted {bad}")
check(refused(lambda: server.call_tool(user, "add_character_element", {
    "character_id": cid, "kind": "hat", "name": "Hat"})),
    "bad element kind saved")
check(refused(lambda: server.call_tool(user, "add_character_element", {
    "character_id": cid, "kind": "prop", "name": "BAD"})),
    "bad element words saved")
users["id:u"]["characters"][0]["elements"] = [
    {"id": str(i), "kind": "prop", "name": "x"} for i in range(8)]
check(refused(lambda: server.call_tool(user, "add_character_element", {
    "character_id": cid, "kind": "prop", "name": "Ninth"})),
    "element cap moved")

upload_src = fn("_character_upload_core")
check('"characterupload:"' in SRC
      and "MAX_IMAGE_BYTES" in upload_src
      and "_upload_quota_allows" in upload_src
      and "_validate_image_b64" in upload_src
      and "filename" not in upload_src.split("meta[", 1)[1]
      and '"/api/v1/characters/upload"' in SRC
      and "require_api_user(authorization)" in fn(
          "v1_upload_character_photo"),
      "character upload route lost a gate")

class Fake:
    def __init__(self):
        self.calls = []

    def call(self, tool, args=None):
        self.calls.append((tool, args or {}))
        if tool == "quote_character":
            return {"spendable": True, "balance_cents": 0,
                    "quote_token": "tok",
                    "quote": {"generation_count": 0}}
        return {"ok": tool}

    def upload_character(self, path, attempt_key=None, index=0):
        self.calls.append(("upload_character", path))
        return {"upload_id": f"up{len(self.calls)}"}


fake = Fake()
args = cli.build_parser().parse_args([
    "character", "create", "--name", "Mia",
    "--image-job", "img1", "--yes", "--max-cents", "0"])
check(cli.run(args, fake) == {"ok": "create_character"}
      and [x[0] for x in fake.calls]
      == ["quote_character", "create_character"],
      "CLI character flow moved")
check(cli.run(cli.build_parser().parse_args(["characters"]),
              Fake()) == {"ok": "list_characters"},
      "CLI list broke")
fake = Fake()
args = cli.build_parser().parse_args([
    "character", "create", "--name", "Mia", "--photo", "one.jpg",
    "--photo", "two.jpg", "--yes", "--max-cents", "0"])
check(cli.run(args, fake) == {"ok": "create_character"}
      and [x[0] for x in fake.calls] == [
          "upload_character", "upload_character",
          "quote_character", "create_character"]
      and fake.calls[2][1]["upload_ids"] == ["up1", "up2"],
      "CLI local photos moved")
check(refused(lambda: cli.run(cli.build_parser().parse_args([
    "character", "quote", "--name", "Mia", "--photo", "one.jpg",
    "--image-job", "img1"]), Fake())), "CLI mixed pictures")
fake = Fake()
args = cli.build_parser().parse_args([
    "character", "element", "cid", "--kind", "prop",
    "--name", "Brass key"])
check(cli.run(args, fake) == {"ok": "add_character_element"}
      and fake.calls[0][1]["kind"] == "prop", "CLI element moved")
check("_save_character_core(\n                fresh, profile, images, attempt, fingerprint)"
      in fn("create_character"), "website save core split")
tools = {x["name"]: x for x in mcp_server.TOOLS}
check(tools["quote_character"]["annotations"]["readOnlyHint"]
      and tools["create_character"]["annotations"]["destructiveHint"]
      and tools["update_character"]["annotations"]["destructiveHint"]
      and tools["add_character_element"]["annotations"]["destructiveHint"]
      and not tools["add_character_element"]["annotations"][
          "idempotentHint"],
      "character annotations moved")
# 2026-12-18: the ToAPIs exclusion pin is retired.
# Jack's cheapest-route order wires ToAPIs in code;
# the deploy gate stays a separate decision.
check("toapis" in SRC.lower(), "ToAPIs wiring missing")

if failures:
    print("FAIL check_character_mcp")
    for failure in failures:
        print("-", failure)
    raise SystemExit(1)
print("PASS check_character_mcp")
