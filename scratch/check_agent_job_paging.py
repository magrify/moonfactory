"""Local checks for MCP and CLI library paging, and for the
CLI file download (2026-12-16).

The website learned to page past fifty a section, but agents
still read one capped page and were told that page was the
total. Here the real list core runs behind the real MCP tool,
the CLI flags ride a mock client, and downloads stream through
mock HTTP. No Modal calls, no network, no jobs, no spend.

Run:  python3 scratch/check_agent_job_paging.py
"""
import ast
import hashlib
import importlib.util
import json
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))

import mcp_server  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "moonfactory_cli", ROOT / "cli" / "moonfactory.py")
cli = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cli)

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


# -- the real core behind the real MCP tool -------------------------------

def make_core(videos=120, images=55):
    jobs = {}
    t = 1000
    for i in range(videos):
        t += 10
        jobs[f"v{i}"] = {"id": f"v{i}", "user_id": "u1",
                         "kind": "generation", "status": "done",
                         "created_at": t}
    for i in range(images):
        t += 10
        jobs[f"im{i}"] = {"id": f"im{i}", "user_id": "u1",
                          "kind": "image", "status": "done",
                          "created_at": t}
    jobs["other"] = {"id": "other", "user_id": "u2", "kind": "image",
                     "status": "done", "created_at": 99999}
    jobs["child"] = {"id": "child", "user_id": "u1",
                     "kind": "generation", "status": "done",
                     "created_at": 99998, "short_parent": "v0"}
    ns = {
        "jobs": jobs, "user_jobs": {}, "meta": {},
        "threading": threading, "hashlib": hashlib,
        "_LIST_LOCKS": tuple(threading.RLock() for _ in range(128)),
        "JOB_INDEX_ALL_KEY": "__all__",
        "JOB_INDEX_GLOBAL_CAP": 2500,
        "JOB_INDEX_FLAG": "job_index:v1",
        "_note_claimable": lambda job: None,
        "mirror_status": lambda j: j,
        "public_job": lambda j, queue_position=None: {
            "id": j["id"], "kind": j.get("kind"),
            "created_at": j["created_at"]},
        "gallery_visible": lambda j, owner=None: True,
    }
    for name in ("_list_lock", "_job_index_entry", "_index_job",
                 "_unindex_job", "_job_index_ensure",
                 "_user_job_index", "_dict_get_many",
                 "_indexed_records", "_indexed_active_records",
                 "_prune_active", "list_jobs_core"):
        exec(func_src(name), ns)
    return ns, jobs


ns, jobs = make_core()
core = ns["list_jobs_core"]
server = mcp_server.MoonfactoryMCP(
    {"list_jobs": lambda user, section=None, offset=0, page=None:
        core(user, False, section=section, offset=offset, page=page)},
    secret=b"local-test-only", store={},
    base_url="https://moonfactory.app")
U1 = {"id": "u1"}


def call(args=None, user=U1):
    _status, body = server.handle(user, {
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": "list_jobs", "arguments": args or {}}})
    return body


def ok(args=None, user=U1):
    result = call(args, user).get("result") or {}
    check(not result.get("isError"),
          f"list_jobs {args} errored: {result.get('structuredContent')}")
    return result.get("structuredContent") or {}


first = ok()
check(len(first["jobs"]) == 20 and first["total"] == 175
      and first["total_videos"] == 120
      and first["total_images"] == 55
      and "next_offset" not in first,
      "the plain agent list caps its total at the page")
check(first["jobs"][0]["id"] == "im54",
      "the plain agent list is not newest first")
check(len(ok({"limit": 100})["jobs"]) == 100,
      "an agent cannot ask for a hundred newest jobs")

seen, offset = [], 0
while offset is not None:
    page = ok({"section": "videos", "offset": offset, "limit": 30})
    check(page["section"] == "videos" and page["offset"] == offset
          and page["total"] == 175
          and all(j["kind"] != "image" for j in page["jobs"]),
          f"the video page at {offset} carries the wrong shape")
    seen += [j["id"] for j in page["jobs"]]
    offset = page["next_offset"]
check(seen == [f"v{i}" for i in range(119, -1, -1)],
      "agent pages do not reach every video once, newest first")
tail = ok({"section": "images", "offset": 50, "limit": 100})
check([j["id"] for j in tail["jobs"]]
      == [f"im{i}" for i in range(4, -1, -1)]
      and tail["next_offset"] is None,
      "the last agent image page is wrong")
check(ok({"section": "videos", "offset": 999})["jobs"] == []
      and ok({"section": "videos",
              "offset": 999})["next_offset"] is None,
      "a page past the end does not answer safely")
check([j["id"] for j in ok(user={"id": "u2"})["jobs"]] == ["other"],
      "agent paging leaks another account")
for bad in ({"limit": 0}, {"limit": 101}, {"limit": True},
            {"section": "clips"}, {"section": "videos", "offset": -1},
            {"section": "videos", "offset": "50"}, {"offset": 50}):
    body = call(bad)
    check(body.get("error", {}).get("code") == -32602,
          f"bad paging {bad} was not refused plainly")

# One record gone behind the index. The read prunes it, and the
# walk still reaches every live job once.
ns2, jobs2 = make_core(videos=12, images=0)
core = ns2["list_jobs_core"]
server.service["list_jobs"] = (
    lambda user, section=None, offset=0, page=None:
        core(user, False, section=section, offset=offset, page=page))
ok({"section": "videos", "limit": 5})  # build the index
del jobs2["v9"]
seen, offset = [], 0
while offset is not None:
    page = ok({"section": "videos", "offset": offset, "limit": 5})
    seen += [j["id"] for j in page["jobs"]]
    offset = page["next_offset"]
check(seen == [f"v{i}" for i in range(11, -1, -1) if i != 9],
      f"a missing record repeats or skips a job: {seen}")

# The website shape is untouched. Fifty a section, recent three.
ns3, _jobs3 = make_core()
full = ns3["list_jobs_core"](U1, False)
check(len(full["jobs"]) == 100 and full["total_videos"] == 120,
      "the website library page changed size")
check(len(ns3["list_jobs_core"](U1, True, page=100)["jobs"]) == 6,
      "a page size widened the studio recent cut")
check(len(ns3["list_jobs_core"](U1, False, section="videos",
                               page="junk")["jobs"]) == 50,
      "a bad page size does not fall back to fifty")

tool = [t for t in mcp_server.TOOLS if t["name"] == "list_jobs"][0]
check(set(tool["inputSchema"]["properties"])
      == {"limit", "section", "offset"}
      and "next_offset" in tool["description"],
      "the list_jobs schema hides paging")
check("page=page" in func_src("_mcp_server"),
      "the app wiring does not pass agent paging to the core")
check("r.next_offset" in SRC and "next_offset names the next page" in SRC,
      "the library pager or the API docs lost next_offset")

# -- CLI flags --------------------------------------------------------------

calls = []


class FakeClient:
    def call(self, name, args=None):
        calls.append((name, args))
        return {"ok": name}


parser = cli.build_parser()
cli.run(parser.parse_args(["jobs"]), FakeClient())
check(calls[-1] == ("list_jobs", {"limit": 20}),
      "plain CLI jobs changed shape")
cli.run(parser.parse_args(
    ["jobs", "--section", "images", "--offset", "50",
     "--limit", "30"]), FakeClient())
check(calls[-1] == ("list_jobs", {"limit": 30, "section": "images",
                                  "offset": 50}),
      "CLI jobs paging flags do not reach the tool")

# -- CLI download streams, and a cut file keeps nothing ---------------------

class Response:
    def __init__(self, chunks, status=200, headers=None, fail=False):
        self.chunks, self.status = list(chunks), status
        self.headers, self.fail, self.sizes = headers or {}, fail, []

    def read(self, size=-1):
        self.sizes.append(size)
        if self.fail and not self.chunks:
            raise OSError("connection lost")
        return self.chunks.pop(0) if self.chunks else b""

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def client_for(response, seen=None):
    def opener(request, timeout=None):
        if seen is not None:
            seen.append((request.full_url, timeout))
        return response
    return cli.Client("https://moonfactory.app", "local-test-key",
                      opener=opener)


with tempfile.TemporaryDirectory() as tmp:
    target = Path(tmp, "clip.mp4")
    response = Response([b"a" * 7, b"b" * 5],
                        headers={"Content-Length": "12"})
    seen = []
    out = client_for(response, seen).download("job 1/x", str(target))
    check(out == {"downloaded": str(target), "bytes": 12}
          and target.read_bytes() == b"a" * 7 + b"b" * 5
          and response.sizes and all(s > 0 for s in response.sizes),
          "the download does not stream in bounded chunks")
    check(seen[0][0].endswith("/api/v1/jobs/job%201%2Fx/file"),
          "the job id is not quoted into the file address")

    for response, why in (
            (Response([b"short"], headers={"Content-Length": "99"}),
             "short"),
            (Response([b"part"], fail=True), "cut"),
            (Response([json.dumps({"detail": "no such job"}).encode()],
                      status=404), "refused")):
        try:
            client_for(response).download("job9", str(target))
            check(False, f"a {why} download was kept")
        except cli.CliError as exc:
            check(why != "refused" or "no such job" in str(exc),
                  "a refused download lost the server words")
        check(target.read_bytes() == b"a" * 7 + b"b" * 5
              and not list(Path(tmp).glob("*.part-*")),
              f"a {why} download ruined the old file or left a part")

if failures:
    print(f"FAIL ({len(failures)})")
    for failure in failures:
        print(" -", failure)
    sys.exit(1)
print("PASS check_agent_job_paging")
