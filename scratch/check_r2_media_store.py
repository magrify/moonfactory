"""Local checks for the Cloudflare R2 media store (2026-11-28).

Jack's order: "use it instead for everything that makes sense",
then "whatever u can move to cloudflare remove from kaggle and
modal". The durable files the platform serves (finished job
outputs and derivatives, profile photos, self-hosted clone
sources) mirror into the R2 bucket "moonfactory-media" and are
served from it by signed-URL redirect, with the data volume as
the standing fallback.

Pinned here:
  * the SigV4 signer and presign shape (stdlib only, no new
    dependency in the pinned image),
  * the mirror stamp behaviour (size:mtime in the meta Dict;
    a changed file re-uploads, an unchanged one costs no call),
  * deletion forgetting the R2 copy (job deletion and the
    legal-hold plaintext removal share _unlink_job_files),
  * every user-facing file route serving through _serve_file,
    and the moonfactory-r2 secret mounted where the helpers run.

Run:  modal-venv python scratch/check_r2_media_store.py
"""
import ast
import hashlib
import hmac
import os
import sys
import tempfile
import types
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)
    return cond


SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)


def func_src(name):
    for node in ast.walk(TREE):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and node.name == name:
            return ast.get_source_segment(SRC, node) or ""
    return ""


def assign_src(name):
    for node in TREE.body:
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == name
                for t in node.targets):
            return ast.get_source_segment(SRC, node) or ""
    return ""


# ------------------------------------------------------------------
# Functional pass: exec the R2 helpers against a fake transport.
# ------------------------------------------------------------------

CALLS = []


class FakeResp:
    def __init__(self, status=200, headers=None, content=b""):
        self.status_code = status
        self.headers = headers or {}
        self.content = content


def fake_request(method, url, headers=None, data=None, timeout=None):
    CALLS.append({"method": method, "url": url,
                  "headers": headers or {}, "data": data})
    return FakeResp(200)


fake_requests = types.ModuleType("requests")
fake_requests.request = fake_request
sys.modules["requests"] = fake_requests

ns = {"os": os, "hashlib": hashlib, "hmac": hmac,
      "datetime": __import__("datetime"),
      "urllib": __import__("urllib"), "Path": Path}
import urllib.parse as _up
ns["urllib"].parse = _up
for name in ("R2_DEFAULT_BUCKET", "R2_MEDIA_TYPES"):
    exec(assign_src(name), ns)
for name in ("_r2_config", "_r2_signing_key", "_r2_request",
             "_r2_put_file", "_r2_delete", "_r2_presign_get",
             "_r2_key_for_path", "_r2_mirror", "_r2_forget"):
    src = func_src(name)
    check(bool(src), f"{name} is defined")
    exec(src, ns)

tmp = Path(tempfile.mkdtemp(prefix="r2-check-"))
ns["FILES_DIR"] = tmp
ns["meta"] = {}

# Not configured: every path is a quiet no-op.
os.environ.pop("R2_ACCESS_KEY_ID", None)
os.environ.pop("R2_SECRET_ACCESS_KEY", None)
os.environ.pop("R2_ACCOUNT_ID", None)
check(ns["_r2_config"]() is None, "no env, no config")
check(ns["_r2_mirror"](tmp / "x.mp4") is None,
      "unconfigured mirror returns None")
check(ns["_r2_presign_get"]("files/x.mp4", 60) is None,
      "unconfigured presign returns None")

# Configured.
os.environ["R2_ACCESS_KEY_ID"] = "testkeyid"
os.environ["R2_SECRET_ACCESS_KEY"] = "testsecret"
os.environ["R2_ACCOUNT_ID"] = "acct123"
cfg = ns["_r2_config"]()
check(cfg == ("testkeyid", "testsecret", "acct123",
              "moonfactory-media"),
      "config reads the moonfactory-r2 env names")

# Key mapping: only files under FILES_DIR mirror.
check(ns["_r2_key_for_path"](tmp / "abc.mp4") == "files/abc.mp4",
      "job file maps to files/<name>")
check(ns["_r2_key_for_path"](tmp / "avatars" / "u1.jpg")
      == "files/avatars/u1.jpg", "avatar maps under files/avatars")
check(ns["_r2_key_for_path"](Path("/data/clip-work/x.mp4")) is None,
      "work dirs never mirror")
check(ns["_r2_key_for_path"](tmp / ".." / "escape.mp4") is None,
      "path escapes never mirror")

# Mirror: first serve uploads and stamps, second is free,
# a changed file re-uploads.
f = tmp / "job1.mp4"
f.write_bytes(b"hello world")
CALLS.clear()
key = ns["_r2_mirror"](f)
check(key == "files/job1.mp4", "mirror returns the key")
puts = [c for c in CALLS if c["method"] == "PUT"]
check(len(puts) == 1, "first mirror uploads once")
check(puts and puts[0]["url"].endswith(
    "/moonfactory-media/files/job1.mp4"), "PUT hits the bucket path")
auth = (puts[0]["headers"].get("Authorization") or "") if puts else ""
check(auth.startswith("AWS4-HMAC-SHA256 Credential=testkeyid/"),
      "PUT is SigV4 signed with the access key id")
check(puts and puts[0]["data"] == b"hello world",
      "PUT carries the file bytes")
CALLS.clear()
check(ns["_r2_mirror"](f) == key and not CALLS,
      "stamped mirror costs no network call")
f.write_bytes(b"hello world, longer")
os.utime(f, (2_000_000_000, 2_000_000_000))
CALLS.clear()
ns["_r2_mirror"](f)
check(len([c for c in CALLS if c["method"] == "PUT"]) == 1,
      "a changed file re-uploads")

# Forget: DELETE goes out and the stamp goes away.
CALLS.clear()
ns["_r2_forget"](f)
check(len([c for c in CALLS if c["method"] == "DELETE"]) == 1,
      "forget deletes the object")
check("r2:files/job1.mp4" not in ns["meta"],
      "forget clears the mirror stamp")

# Presign: shape and signature verify by recomputation.
url = ns["_r2_presign_get"](
    "files/job1.mp4", 3600, content_type="video/mp4",
    disposition='inline; filename="moonfactory-job1.mp4"',
    cache_control="private, max-age=31536000, immutable")
check(url is not None and url.startswith(
    "https://acct123.r2.cloudflarestorage.com/"
    "moonfactory-media/files/job1.mp4?"), "presign URL shape")
q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
check(q.get("X-Amz-Expires") == ["3600"], "presign carries the TTL")
check(q.get("response-content-type") == ["video/mp4"],
      "presign carries the type override")
check(q.get("response-content-disposition")
      == ['inline; filename="moonfactory-job1.mp4"'],
      "presign carries the disposition override")
check(q.get("response-cache-control")
      == ["private, max-age=31536000, immutable"],
      "presign carries the cache override")
sig = q["X-Amz-Signature"][0]
params = {k: v[0] for k, v in q.items() if k != "X-Amz-Signature"}
qs = urllib.parse.urlencode(sorted(params.items()),
                            quote_via=urllib.parse.quote)
canon = ("GET\n/moonfactory-media/files/job1.mp4\n" + qs
         + "\nhost:acct123.r2.cloudflarestorage.com\n\nhost\n"
           "UNSIGNED-PAYLOAD")
day = params["X-Amz-Date"][:8]
scope = f"{day}/auto/s3/aws4_request"
sts = (f"AWS4-HMAC-SHA256\n{params['X-Amz-Date']}\n{scope}\n"
       + hashlib.sha256(canon.encode()).hexdigest())
expect = hmac.new(ns["_r2_signing_key"]("testsecret", day),
                  sts.encode(), hashlib.sha256).hexdigest()
check(hmac.compare_digest(sig, expect),
      "presign signature verifies against the secret")

# ------------------------------------------------------------------
# Source pins: wiring, mounts, fallbacks.
# ------------------------------------------------------------------

check("boto3" not in SRC, "no new dependency in the pinned image")
check('os.environ.get("R2_ACCESS_KEY_ID"' in SRC
      and 'os.environ.get("R2_SECRET_ACCESS_KEY"' in SRC,
      "credentials come from the moonfactory-r2 secret env")

check("moonfactory-r2" in SRC.split("def api(")[0]
      .rsplit("@app.function", 1)[-1],
      "the web function mounts moonfactory-r2")
ec_src = func_src("process_editclone_job")
check("moonfactory-r2" in SRC.split("def process_editclone_job")[0]
      .rsplit("@app.function", 1)[-1],
      "the editclone worker mounts moonfactory-r2")

serve = func_src("_serve_file")
check("_r2_mirror" in serve and "_r2_presign_get" in serve
      and "RedirectResponse" in serve and "FileResponse" in serve,
      "_serve_file redirects to R2 and falls back to FileResponse")

for route in ("job_file_core", "job_gif_core", "job_poster", "job_thumb",
              "gallery_file", "gallery_poster", "gallery_thumb",
              "profile_photo"):
    check("_serve_file(" in func_src(route),
          f"{route} serves through _serve_file")

# The /hosted capability route is the one deliberate
# exception (completion run, 2026-11-29): provider
# downloaders probe with HEAD and refuse redirects, and
# the R2 presigned URL is method-bound (a HEAD against it
# is a 403), so a hosted clone source was undownloadable
# to UnificAlly (job efd02a34afa42538). The route serves
# the volume bytes itself and answers HEAD; the mint
# still mirrors to R2 (pinned just below).
hosted_src = func_src("hosted_file")
check("_serve_file(" not in hosted_src
      and "FileResponse" in hosted_src
      and '"HEAD"' in hosted_src,
      "hosted_file serves its bytes directly and answers "
      "HEAD (the provider-fetcher exception)")

check("_r2_mirror" in func_src("_hosted_url_for"),
      "hosted mints upload to R2")
check("_r2_forget" in func_src("_unlink_job_files"),
      "job file deletion forgets the R2 copies")
check("_r2_forget" in func_src("remove_profile_photo"),
      "avatar removal forgets the R2 copy")
check("_r2_mirror" in func_src("set_profile_photo"),
      "avatar upload mirrors to R2")

if failures:
    print(f"FAIL ({len(failures)})")
    for f_ in failures:
        print(" -", f_)
    sys.exit(1)
print("check_r2_media_store: all pins hold")
