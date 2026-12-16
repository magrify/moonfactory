"""Password change keys, live delete guard, agent templates, types.

Offline only. No Modal, deploy, generation, render, provider,
payment, or spend.
"""
import ast
import asyncio
import sys
import threading
import uuid
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))
import mcp_server  # noqa: E402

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
            pad = len(lines[0]) - len(lines[0].lstrip())
            return "\n".join(x[pad:] if len(x) >= pad else x
                             for x in lines)
    return ""


class HTTPException(Exception):
    def __init__(self, status_code=400, detail=""):
        self.status_code = status_code
        self.detail = detail


class Req:
    def __init__(self, body=None, broken=False):
        self.body, self.broken = body, broken

    async def json(self):
        if self.broken:
            raise ValueError("bad json")
        return self.body


def refuses(fn, status, msg):
    try:
        fn()
        check(False, msg)
    except HTTPException as exc:
        check(exc.status_code == status, msg)


# -- changing a password revokes keys, a first password does not --
revoked = []
user = {"id": "u1", "pw": "old-hash"}


class Resp:
    def __init__(self, body):
        self.body = body

    def set_cookie(self, *a, **k):
        pass


ns = {"Request": object, "HTTPException": HTTPException, "uuid": uuid,
      "Cookie": lambda default="": default,
      "require_user": lambda r, c: user,
      "_check_password": lambda p, h: p == "old-password",
      "_hash_password": lambda p: "new-hash",
      "save_user": lambda u: None, "api_keys": {},
      "api_key_revoke_all": lambda s, uid: revoked.append(uid),
      "JSONResponse": Resp, "_make_session": lambda i, e: "s"}
for name in ("_v1_json_body", "_body_text", "set_my_password"):
    exec(func_src(name), ns)
asyncio.run(ns["set_my_password"](Req(
    {"current_password": "old-password",
     "new_password": "long-enough"}), ""))
check(revoked == ["u1"] and user["pw"] == "new-hash",
      "a password change left standing API keys live")
user.clear()
user.update({"id": "u1"})
asyncio.run(ns["set_my_password"](Req(
    {"new_password": "long-enough"}), ""))
check(revoked == ["u1"],
      "setting a first password revoked keys just minted")
refuses(lambda: asyncio.run(ns["set_my_password"](
    Req(broken=True), "")), 422, "broken auth JSON was not a 422")
refuses(lambda: asyncio.run(ns["set_my_password"](
    Req({"new_password": 12345678}), "")), 422,
    "a numeric password was not a 422")
refuses(lambda: asyncio.run(ns["set_my_password"](
    Req(["x"]), "")), 422, "a list auth body was not a 422")
for name in ("signup", "login", "oauth_park", "telegram_login",
             "password_reset_request", "password_reset_confirm",
             "adult_confirm", "set_handle", "create_api_key"):
    check("_v1_json_body(request)" in func_src(name)
          and "request.json()" not in func_src(name),
          f"{name} still reads a bare JSON body")
check("len(email) > 254" in func_src("login"),
      "an oversized login email can still become a meta key")

# -- live work cannot be deleted, shared sources survive --
jobs = {
    "live": {"id": "live", "user_id": "u1", "kind": "video",
             "status": "running", "hold_amount": 50},
    "parent": {"id": "parent", "user_id": "u1", "kind": "template",
               "status": "error", "upload_path": "/tmp/shared.png"},
    "retry": {"id": "retry", "user_id": "u1", "kind": "template",
              "status": "queued", "upload_path": "/tmp/shared.png"},
    "solo": {"id": "solo", "user_id": "u1", "kind": "template",
             "status": "done", "upload_path": "/tmp/solo.png",
             "content_sha256": "x"},
}
unlinked = []
dns = {"Request": object, "HTTPException": HTTPException,
       "Cookie": lambda default="": default, "jobs": jobs,
       "require_user": lambda r, c: {"id": "u1"},
       "_user_job_index": lambda uid: {
           "ids": [[k, 0, "", True] for k in jobs]},
       "_dict_get_many": lambda store, keys: [store.get(k)
                                              for k in keys],
       "write_job_tombstone": lambda j: None,
       "_unindex_job": lambda u, j: None,
       "_gallery_cache_clear": lambda j: None,
       "legal_hold_active": lambda j: False,
       "_delete_own_child_jobs": lambda j: None,
       "_unlink_job_files": lambda j, job=None: unlinked.append(
           (j, (job or {}).get("upload_path"))),
       "stamp_content_hash": lambda j, p: None,
       "FILES_DIR": Path("/tmp"),
       "data_volume": SimpleNamespace(commit=lambda: None),
       "_user_lock": lambda uid: threading.RLock(),
       "_list_lock": lambda key: threading.RLock(),
       "meta": {}, "_now": lambda: 2_000_000.0}
exec(func_src("_note_daily_cap_deletion"), dns)
exec(func_src("delete_job"), dns)
refuses(lambda: dns["delete_job"]("live", object(), ""), 409,
        "a running job could be deleted out from under its hold")
check(jobs["live"]["hold_amount"] == 50 and not unlinked,
      "a refused delete still changed the job or its files")
check(dns["delete_job"]("parent", object(), "")
      == {"status": "deleted"}
      and unlinked[-1] == ("parent", None),
      "deleting a parent took the source under its retry")
check(dns["delete_job"]("solo", object(), "")
      == {"status": "deleted"}
      and unlinked[-1] == ("solo", "/tmp/solo.png"),
      "an unshared source stayed behind after deletion")
check('"created_at": _now()' in SRC
      and '"bytes": (Path(str(parent["upload_path"]))' in SRC,
      "the Clip retry upload record lost its stamps")

# -- the ten text studio templates reach agents --
for template_id in ("sting", "intro", "outro", "turntable3d",
                    "globe3d", "citypin3d", "house3d", "logodraw",
                    "particles", "vectorscene"):
    check(template_id in mcp_server.TEMPLATE_TEMPLATES
          and f'"{template_id}": {{' in SRC,
          f"{template_id} is a studio template agents cannot reach")
check(len(mcp_server.EXPLAINER_TEMPLATES) == 23
      and len(set(mcp_server.TEMPLATE_TEMPLATES)) == 26,
      "the agent template list drifted from the 26 studio ones")
docs = (ROOT / "docs" / "agents-mcp-cli.md").read_text()
check("`vectorscene`" in docs, "the agent docs lost the new templates")

# -- wrong JSON types refuse plainly before any core work --
tns = {"HTTPException": HTTPException}
for _node in TREE.body:
    if isinstance(_node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id in (
                "_COMMON_CREATE_FIELDS", "_VIDEO_CREATE_FIELDS")
            for t in _node.targets):
        exec(ast.get_source_segment(SRC, _node), tns)
for name in ("_unknown_create_fields", "_unknown_fields_detail",
             "_refuse_unknown_fields", "quote_job_core",
             "create_job_core", "_image_params"):
    exec(func_src(name), tns)
refuses(lambda: tns["quote_job_core"]({}, {"model": ["seedance"]}),
        422, "a list model in a quote was not a 422")
refuses(lambda: tns["create_job_core"](
    {}, {"prompt": 123}, "", ""), 422,
    "a numeric video prompt was not a 422")
refuses(lambda: tns["create_job_core"](
    {}, {"prompt": "x", "speech_voice": ["a"]}, "", ""), 422,
    "a list speech voice was not a 422")
refuses(lambda: tns["_image_params"]({"prompt": 123}), 422,
        "a numeric image prompt was not a 422")
refuses(lambda: tns["_image_params"](
    {"prompt": "x", "aspect_ratio": ["9:16"]}), 422,
    "a list aspect ratio was not a 422")
server = object.__new__(mcp_server.MoonfactoryMCP)
status, body = server.handle({}, {
    "jsonrpc": "2.0", "id": 1, "method": "tools/call",
    "params": {"name": ["get_job"], "arguments": {}}})
check(status == 200 and body["error"]["code"] == -32602,
      "a list MCP tool name crashed instead of refusing")

if failures:
    print("FAIL")
    for f in failures:
        print(" -", f)
    sys.exit(1)
print("check_password_delete_templates_types: all checks passed")
