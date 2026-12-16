"""Show more, one finishing chain, account deletions, CLI safety.

Live defect 2026-12-16: owner Library had 50 videos and 11
images. Show more videos went disabled and no older work came.
A section page re-fetched and mirrored the whole active set, so
stuck provider or kernel polls could hold a history read. Here
mirror_status raises on a section page and the page still
answers. The same check covers legacy records, one finishing
chain per job, deleted account fields, a key that never rides
a cross-host redirect, plain unspendable quotes, and exact
replay after an internal 500. Offline only.
"""
import ast
import importlib.util
import json
import sys
import threading
import time
import types
import urllib.request
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))
import app  # noqa: E402

spec = importlib.util.spec_from_file_location(
    "moonfactory_cli", ROOT / "cli" / "moonfactory.py")
cli = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cli)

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
            return ast.get_source_segment(SRC, node) or ""
    return ""


# -- Show more is a pure history read --------------------------------
jobs = {}
for i in range(65):
    jobs[f"v{i}"] = {"id": f"v{i}", "user_id": "u1",
                     "kind": "generation",
                     "status": "running" if i == 64 else "done",
                     "created_at": 1000 + i}
for i in range(11):
    jobs[f"im{i}"] = {"id": f"im{i}", "user_id": "u1",
                      "kind": "image", "status": "done",
                      "created_at": 2000 + i}
# One older legacy record with almost nothing on it.
jobs["v0"] = {"id": "v0", "user_id": "u1", "kind": "generation",
              "created_at": 1000}

mirrors = []
ns = {
    "jobs": jobs, "user_jobs": {}, "meta": {},
    "JOB_INDEX_ALL_KEY": app.JOB_INDEX_ALL_KEY,
    "JOB_INDEX_GLOBAL_CAP": app.JOB_INDEX_GLOBAL_CAP,
    "JOB_INDEX_FLAG": app.JOB_INDEX_FLAG,
    "_list_lock": app._list_lock,
    "_note_claimable": lambda job: None,
    "mirror_status": lambda j: mirrors.append(j["id"]) or j,
    "public_job": lambda j, queue_position=None: {
        "id": j["id"], "kind": j.get("kind")},
    "gallery_visible": lambda j, owner=None: True,
}
for name in ("_job_index_entry", "_index_job", "_unindex_job",
             "_job_index_ensure", "_user_job_index",
             "_dict_get_many", "_indexed_records",
             "_indexed_active_records", "_prune_active",
             "list_jobs_core"):
    exec(func_src(name), ns)
core = ns["list_jobs_core"]
first = core({"id": "u1"}, False)
check(len([j for j in first["jobs"] if j["kind"] != "image"]) == 50
      and first["total_videos"] == 65 and first["total_images"] == 11
      and mirrors, "first page or its active mirror is wrong")
mirrors.clear()
ns["mirror_status"] = lambda j: (_ for _ in ()).throw(
    AssertionError("section page mirrored an active job"))
ns["_indexed_active_records"] = lambda uid: (_ for _ in ()).throw(
    AssertionError("section page fetched the active set"))
page = core({"id": "u1"}, False, section="videos", offset=50)
check([j["id"] for j in page["jobs"]]
      == [f"v{i}" for i in range(14, -1, -1)]
      and page["next_offset"] is None
      and page["total_videos"] == 65,
      f"older videos do not answer plainly: {page}")
check("finally" in SRC[SRC.index("async function loadMoreJobs"):]
      .split("async function loadJobs")[0]
      and "btn.disabled = false" in SRC,
      "Show more can stay disabled after a failure")

# Legacy serializer fields never crash a page.
pj = {}
pj.update({
    "MODEL_LABELS": {}, "DEFAULT_MODEL": "wan2.2",
    "lane_audio": lambda m: {"native_speech": False},
    "job_has_thumb": lambda j: False})
exec(func_src("public_job"), pj)
legacy = pj["public_job"]({"id": "old", "kind": "generation"})
check(legacy["prompt"] == "" and legacy["lane"] == ""
      and legacy["status"] == "error" and legacy["created_at"] == 0,
      "a legacy record crashes or invents library facts")

# -- one finishing chain per job, other jobs free ---------------------
runs = []
active = [0]
peak = [0]
guard = threading.Lock()


@app._finished_file_locked
def finish(job):
    with guard:
        active[0] += 1
        peak[0] = max(peak[0], active[0])
    time.sleep(0.05)
    runs.append(job["id"])
    with guard:
        active[0] -= 1
    return job["id"]


threads = [threading.Thread(target=finish, args=({"id": "a"},))
           for _ in range(4)]
for t in threads:
    t.start()
for t in threads:
    t.join()
check(peak[0] == 1 and runs == ["a"] * 4,
      "the same job finished in overlapping chains")


@app._finished_file_locked
def nested(job):
    return finish(job)


check(nested({"id": "a"}) == "a", "poster nesting deadlocks")
for name in ("ensure_processed", "ensure_web_file",
             "ensure_poster", "ensure_image_file"):
    check(f"@_finished_file_locked\n    def {name}" in SRC,
          f"{name} is not under the finishing lock")

# -- deleted account fields stay deleted -----------------------------
base = {"id": "u", "balance_cents": 10,
        "pending_create": {"x": 1}, "avatar_version": 1}
stored = dict(base, balance_cents=7)
new = {"id": "u", "balance_cents": 10}
merged = app._merge_user_record(base, stored, new)
check("pending_create" not in merged
      and "avatar_version" not in merged
      and merged["balance_cents"] == 7,
      f"concurrent save resurrects deletions: {merged}")
stored2 = dict(base, avatar_version=2)
merged2 = app._merge_user_record(base, stored2, new)
check(merged2.get("avatar_version") == 2
      and "pending_create" not in merged2,
      "a stale deletion erased a concurrent change")

# -- CLI key, quote, and internal error -------------------------------
handler = cli._SafeRedirectHandler()
req = urllib.request.Request(
    "https://moonfactory.app/api/v1/jobs/x/file",
    headers={"Authorization": "Bearer secret-key"})
far = handler.redirect_request(
    req, None, 302, "Found", {},
    "https://bucket.r2.cloudflarestorage.com/x?sig=1")
check(far is not None and not far.has_header("Authorization"),
      "the customer key rides a cross-host redirect")
near = handler.redirect_request(
    req, None, 302, "Found", {}, "https://moonfactory.app/other")
check(near is not None and near.has_header("Authorization"),
      "a same-origin redirect lost the key")
down = handler.redirect_request(
    req, None, 302, "Found", {}, "http://moonfactory.app/other")
check(down is not None and not down.has_header("Authorization"),
      "the key rides a downgrade")

args = types.SimpleNamespace(yes=True, max_cents=42,
                             idempotency_key=None)
try:
    cli._spend_args(args, {"spendable": False,
                           "note": "balance too low"})
    check(False, "an unspendable quote was accepted")
except cli.CliError as exc:
    check(str(exc) == "balance too low",
          f"unspendable quote lost its reason: {exc}")
except Exception as exc:  # noqa: BLE001
    check(False, f"unspendable quote traceback: {exc!r}")
try:
    cli._spend_args(args, {"spendable": True, "balance_cents": 1})
    check(False, "a tokenless spendable quote was accepted")
except cli.CliError:
    pass


class Resp:
    def __init__(self, status, body):
        self.status = status
        self._body = body

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


answers = [
    Resp(500, json.dumps({"jsonrpc": "2.0", "id": 1, "error": {
        "code": -32603, "message": "internal"}}).encode()),
    Resp(200, json.dumps({"jsonrpc": "2.0", "id": 1, "result": {
        "structuredContent": {"id": "job1"}}}).encode()),
]
sent = []


def opener(request, timeout=None):
    sent.append(request.data)
    return answers.pop(0)


client = cli.Client("https://moonfactory.app", "k", opener=opener,
                    sleep=lambda s: None)
out = client.call("create_video", {"quote_token": "t",
                                   "idempotency_key": "key123"})
check(out == {"id": "job1"} and len(sent) == 2
      and sent[0] == sent[1],
      "an internal 500 did not replay the exact keyed create")

answers = [Resp(500, json.dumps({"error": {
    "code": -32603, "message": "internal"}}).encode())
    for _ in range(3)]
client = cli.Client("https://moonfactory.app", "k", opener=opener,
                    sleep=lambda s: None)
try:
    client.call("create_video", {"quote_token": "t",
                                 "idempotency_key": "key123"})
    check(False, "a final internal 500 was accepted")
except cli.CliError as exc:
    check("key123" in str(exc) and "unknown" in str(exc),
          f"final unknown outcome hides its key: {exc}")

# A plain read never replays a 500.
answers = [Resp(500, json.dumps({"error": {
    "code": -32603, "message": "internal"}}).encode())]
before = len(sent)
try:
    client.call("list_jobs", {})
except cli.CliError:
    pass
check(len(sent) == before + 1, "an unkeyed read replayed")

if failures:
    print("FAIL")
    for f in failures:
        print(" -", f)
    sys.exit(1)
print("PASS check_show_more_finishing_cli")
