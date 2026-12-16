"""Reset siblings, OAuth epochs, template GIF parity, v1 JSON.

Offline only. No Modal, deploy, generation, render, provider,
payment, or spend.
"""
import ast
import asyncio
import hashlib
import importlib.util
import sys
import tempfile
import types
import uuid
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))
import mcp_oauth  # noqa: E402
import mcp_server  # noqa: E402
_spec = importlib.util.spec_from_file_location(
    "mf_cli", ROOT / "cli" / "moonfactory.py")
cli = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cli)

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


# -- one reset link kills its siblings, legacy links included --
user = {"id": "u1", "verified": False}
meta = {}
for name in ("link-one", "link-two"):
    meta["pwreset:" + hashlib.sha256(name.encode()).hexdigest()] = {
        "user_id": "u1", "expires": 9999}
ns = {"Request": object, "HTTPException": HTTPException,
      "hashlib": hashlib, "meta": meta, "uuid": uuid,
      "users": {"id:u1": user}, "_now": lambda: 100,
      "_hash_password": lambda p: "hashed",
      "save_user": lambda u: None, "api_keys": {},
      "api_key_revoke_all": lambda s, uid: 0}
exec(func_src("_v1_json_body"), ns)
exec(func_src("_body_text"), ns)
exec(func_src("password_reset_confirm"), ns)


def confirm(name):
    return asyncio.run(ns["password_reset_confirm"](Req(
        {"token": name, "new_password": "long-enough"})))


check(confirm("link-one") == {"status": "ok"} and user["verified"],
      "the first legacy link still works")
try:
    confirm("link-two")
    check(False, "a sibling link survived a reset")
except HTTPException as exc:
    check(exc.status_code == 400, "a sibling refuses plainly")
# A link minted under the new epoch works, then kills its own sibling.
for name in ("link-three", "link-four"):
    meta["pwreset:" + hashlib.sha256(name.encode()).hexdigest()] = {
        "user_id": "u1", "expires": 9999,
        "pwreset_epoch": user["pwreset_epoch"]}
check(confirm("link-three") == {"status": "ok"},
      "a fresh link works after a reset")
try:
    confirm("link-four")
    check(False, "a fresh sibling survived")
except HTTPException:
    pass
check('"pwreset_epoch": str(user.get("pwreset_epoch")'
      in func_src("password_reset_request"),
      "new links carry the account epoch")
check('user["pwreset_epoch"]' in func_src("set_my_password"),
      "changing the password kills open links")

# -- epoch killed OAuth grants leave the connections list --
store = {}
for gid, epoch in (("old", "before"), ("live", "now"), ("none", None)):
    grant = {"id": gid, "user_id": "u1", "client_name": "ChatGPT",
             "created_at": 1, "expires": 9999, "revoked": False,
             "last_used_at": None}
    if epoch is not None:
        grant["oauth_epoch"] = epoch
    store[f"mcpoauth:grant:{gid}"] = grant
store["mcpoauth:user:u1"] = ["old", "live", "none"]
listed = mcp_oauth.list_connections(store, "u1", now=100,
                                    oauth_epoch="now")
check([x["id"] for x in listed] == ["live"]
      and store["mcpoauth:user:u1"] == ["live"],
      "only current epoch connections list and stay indexed")
check("oauth_epoch=str(user.get("
      in func_src("list_mcp_connections"),
      "the account route passes its epoch")

# -- the template GIF reaches the API, MCP, and CLI --
with tempfile.TemporaryDirectory() as tmp:
    files = Path(tmp)
    (files / "j1.gif").write_bytes(b"GIF89a")
    jobs = {"j1": {"id": "j1", "user_id": "u1", "status": "done",
                   "gif": True},
            "j2": {"id": "j2", "user_id": "u1", "status": "done"}}
    gns = {"jobs": jobs, "HTTPException": HTTPException,
           "mirror_status": lambda j: j, "FILES_DIR": files,
           "data_volume": types.SimpleNamespace(reload=lambda: None),
           "_serve_file": lambda p, m, filename=None: (p, m, filename)}
    exec(func_src("job_gif_core"), gns)
    out = gns["job_gif_core"]({"id": "u1"}, "j1")
    check(out[1] == "image/gif" and out[2].endswith(".gif"),
          "the owner GIF serves from the shared core")
    for uid, jid in (("u2", "j1"), ("u1", "j2")):
        try:
            gns["job_gif_core"]({"id": uid}, jid)
            check(False, "a GIF crossed an account or appeared")
        except HTTPException as exc:
            check(exc.status_code == 404, "missing GIF is a plain 404")
check("job_gif_core(user, job_id)" in func_src("v1_job_gif")
      and "job_gif_core(user, job_id)" in func_src("job_gif"),
      "website and customer API share the GIF core")
mcp = mcp_server.MoonfactoryMCP({}, "x", {},
                                "https://moonfactory.app")
view = mcp._job_view({"id": "j1", "has_gif": True})
check(view["gif_url"].endswith("/api/v1/jobs/j1/gif"),
      "MCP names the GIF address for a key client")
check("gif_url" not in mcp._job_view({"id": "j2"}),
      "no GIF address is invented")
oauth = mcp_server.MoonfactoryMCP({}, "x", {},
                                  "https://moonfactory.app",
                                  auth_kind="oauth")
check("gif_url" not in oauth._job_view({"id": "j1", "has_gif": True}),
      "an OAuth token is never sent to the customer API")


class Response:
    status = 200
    headers = {"Content-Length": "6"}

    def __init__(self):
        self.chunks = [b"GIF89a"]

    def read(self, size=-1):
        return self.chunks.pop(0) if self.chunks else b""

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


with tempfile.TemporaryDirectory() as tmp:
    seen = []
    client = cli.Client(
        "https://moonfactory.app", "local-test-key",
        opener=lambda r, timeout=None: seen.append(r.full_url)
        or Response())
    target = Path(tmp, "clip.gif")
    out = client.download("j 1", str(target), "gif")
    check(out == {"downloaded_gif": str(target), "gif_bytes": 6}
          and target.read_bytes() == b"GIF89a"
          and seen[0].endswith("/api/v1/jobs/j%201/gif"),
          "the CLI downloads the GIF with a quoted id")
args = cli.build_parser().parse_args(
    ["job", "j1", "--download-gif", "clip.gif"])
check(args.download_gif == "clip.gif", "the CLI flag parses")

# -- malformed v1 JSON refuses plainly --
vns = {"Request": object, "HTTPException": HTTPException}
exec(func_src("_v1_json_body"), vns)
check(asyncio.run(vns["_v1_json_body"](Req({"a": 1}))) == {"a": 1},
      "a real object passes")
for req, words in ((Req(broken=True), "valid JSON"),
                   (Req([1, 2]), "JSON object"),
                   (Req("text"), "JSON object"),
                   (Req(None), "JSON object")):
    try:
        asyncio.run(vns["_v1_json_body"](req))
        check(False, "bad v1 JSON passed")
    except HTTPException as exc:
        check(exc.status_code == 422 and words in exc.detail,
              "bad v1 JSON is a plain 422, never a 500")
for name in ("v1_quote", "v1_quote_image", "v1_create_job",
             "v1_create_image"):
    check("_v1_json_body(request)" in func_src(name)
          and "request.json()" not in func_src(name),
          f"{name} reads its body through the guard")

if failures:
    print("FAIL")
    for f in failures:
        print(" -", f)
    sys.exit(1)
print("check_reset_oauth_gif_v1json: all checks passed")
