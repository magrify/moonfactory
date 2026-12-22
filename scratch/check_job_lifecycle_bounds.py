"""Poll bound last look, claim queues, short children, stored chains.

Offline only. No Modal, deploy, generation, render, provider,
payment, or spend.
"""
import ast
import secrets as pysecrets
import sys
import tempfile
import threading
import types
from pathlib import Path

ROOT = Path(__file__).parent.parent
SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)
failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)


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
    raise KeyError(name)


class HTTPException(Exception):
    def __init__(self, status_code=400, detail=""):
        self.status_code = status_code
        self.detail = detail


NOW = [1_000_000.0]
sys.path.insert(0, str(ROOT / "platform"))
import registry_bridge  # noqa: E402
# Dec 22, 2026: _chain_segment_done stamps the registry's
# shadow decision before submitting the next segment; the
# extracted functions read the bridge from their globals.
g = {"HTTPException": HTTPException, "_now": lambda: NOW[0],
     "pysecrets": pysecrets, "Path": Path,
     "registry_bridge": registry_bridge,
     "jobs": {}, "meta": {}}
for name in ("_poll_limit_for", "_poll_bound_start",
             "_poll_final_signature", "mirror_status",
             "_note_claimable", "_queue_klein_on_kaggle",
             "_queue_krea2_on_kaggle", "_queue_longcat_on_kaggle",
             "_check_video_concurrency", "_chain_segment_file",
             "_chain_segment_done", "_poll_done"):
    exec(func_src(name), g)

# -- the bound asks once before it fails anything --
g.update({
    "IMAGE_POLL_LIMIT_SECONDS": 1800,
    "PROVIDER_POLL_LIMIT_SECONDS": 7200,
    "HOUSE_POLL_LIMIT_SECONDS": 7200,
    "TEMPLATE_POLL_LIMIT_SECONDS": 3600,
    "VOICED_TEMPLATE_POLL_LIMIT_SECONDS": 7200,
    "URL_RESULT_PROVIDERS": ("openrouter", "fal"),
    "API_POLL_PROVIDERS": ("openrouter",),
})
polled = []
failed = []


def fake_fail(job):
    failed.append(job["id"])
    job["status"] = "error"
    g["jobs"][job["id"]] = job


g["_fail_stale_job"] = fake_fail

# An image finished while nobody read it for an hour.
job = {"id": "img1", "status": "running", "kind": "image",
       "image_model": "x", "provider": "fal", "user_id": "u1",
       "created_at": NOW[0] - 3600, "last_poll": NOW[0]}
g["jobs"]["img1"] = job
g["mirror_provider_image"] = lambda j: (
    polled.append((j["id"], j["last_poll"])),
    j.update(status="done"), g["jobs"].update({j["id"]: j}), j)[-1]
out = g["mirror_status"](job, _locked=True)
check(out["status"] == "done" and not failed,
      "an overdue finished image is delivered, not refunded")
check(polled == [("img1", 0)],
      "the last look clears the eight second throttle")

# A video still running past its bound: one look, then clean fail.
job = {"id": "vid1", "status": "running", "provider": "openrouter",
       "user_id": "u1", "provider_task_id": "t1",
       "created_at": NOW[0] - 8000, "last_poll": NOW[0]}
g["jobs"]["vid1"] = job
g["mirror_api_status"] = lambda j: (polled.append((j["id"], 0)), j)[-1]
out = g["mirror_status"](job, _locked=True)
check(out["status"] == "running" and not failed,
      "the first overdue read polls instead of failing")
out = g["mirror_status"](g["jobs"]["vid1"], _locked=True)
check(out["status"] == "error" and failed == ["vid1"],
      "no progress past the bound still fails clean")
check([x[0] for x in polled].count("vid1") == 1,
      "the bound grants one last look, not a new lease")

# Inside the bound nothing changes.
job = {"id": "vid2", "status": "running", "provider": "openrouter",
       "user_id": "u1", "created_at": NOW[0] - 60,
       "last_poll": NOW[0]}
g["jobs"]["vid2"] = job
g["mirror_status"](job, _locked=True)
check("poll_final_signature" not in g["jobs"]["vid2"],
      "a job inside its bound keeps the plain cadence")

# A late chain segment counts from its own submission.
job = {"id": "ch1", "status": "running", "provider": "openrouter",
       "user_id": "u1", "chain_plan": [15, 15], "chain_index": 1,
       "chain_results": ["stored://raw/0"],
       "created_at": NOW[0] - 9000,
       "chain_segment_started_at": NOW[0] - 600,
       "last_poll": NOW[0]}
g["jobs"]["ch1"] = job
out = g["mirror_status"](job, _locked=True)
check(out["status"] == "running"
      and "poll_final_signature" not in out,
      "a segment submitted late is not born past the bound")
check('job["chain_segment_started_at"] = _now()' in
      func_src("_chain_segment_done"),
      "submitting a segment stamps its start")

# The image mirror carries no second, sight unseen bound.
check("> 1800" not in func_src("mirror_provider_image"),
      "the provider image mirror has no duplicate bound")

# -- converted and requeued house work joins the claim queue --
locks = {}
g["_list_lock"] = lambda key: locks.setdefault(key, threading.RLock())
g["_comfy_maybe_trigger"] = lambda: None
g["job_is_nsfw"] = lambda j: False
g["meta"]["claimq:comfy"] = ["other"]
for name, args in (("_queue_klein_on_kaggle", (True,)),
                   ("_queue_krea2_on_kaggle", ()),
                   ("_queue_longcat_on_kaggle", ())):
    j = {"id": name, "status": "running", "kind": "image",
         "prompt": "a cat", "controls": {},
         "image_charge_cents": 5}
    g["jobs"][name] = j
    g[name](j, *args)
    check(name in g["meta"]["claimq:comfy"],
          f"{name} is visible without the queue draining")
    g["_note_claimable"](j)
check(len(g["meta"]["claimq:comfy"]) ==
      len(set(g["meta"]["claimq:comfy"])),
      "noting twice never duplicates a claim")
check(SRC.count("_note_claimable(other)") == 1,
      "a heartbeat requeue joins the claim queue too")

# -- one short is one job in flight --
g.update({"CONCURRENCY_PAID": 4, "CONCURRENCY_FREE": 1,
          "is_paid": lambda u: True})
records = [{"id": "short", "status": "running", "kind": "short"}]
records += [{"id": f"pic{i}", "status": "queued", "kind": "image",
             "short_parent": "short"} for i in range(5)]
records += [{"id": "clone", "status": "running",
             "clone_parent": "short"},
            {"id": "shot", "status": "running",
             "drama_parent": "d"}]
g["_indexed_active_records"] = lambda uid: list(records)
try:
    g["_check_video_concurrency"]({"id": "u1"})
    ok = True
except HTTPException:
    ok = False
check(ok, "a short with five scene pictures leaves room to work")
records += [{"id": f"real{i}", "status": "running"}
            for i in range(3)]
try:
    g["_check_video_concurrency"]({"id": "u1"})
    ok = True
except HTTPException as exc:
    ok = exc.status_code == 429 and "4 videos" in exc.detail
check(ok, "four real jobs still fill a paid plan")
check("_check_video_concurrency(user)" in SRC
      and SRC.count("in_flight += 1") == 1,
      "drama shares the one concurrency count")

# -- downloaded chain segments are not duplicates of each other --
FILES = Path(tempfile.mkdtemp())
g.update({
    "FILES_DIR": FILES,
    "data_volume": types.SimpleNamespace(commit=lambda: None),
    "controls": types.SimpleNamespace(CONTROLS_VERSION=1),
    "_chain_last_frame": lambda j, i, p: "ZnJhbWU=",
    "settle_fal_job": lambda j: None,
    "fail_fal_job": fake_fail,
    "requests": types.SimpleNamespace(get=None),
})
submitted = []


def fake_submit(job, body, params, prompt, base):
    submitted.append((job["chain_index"], params["duration"]))
    job["provider_task_id"] = f"t{job['chain_index']}"
    g["jobs"][job["id"]] = job


g["submit_api_job"] = fake_submit
job = {"id": "hh1", "status": "running", "user_id": "u1",
       "model": "happyhorse", "prompt": "a horse",
       "resolution": "720p", "chain_plan": [15, 15, 10],
       "chain_index": 0, "chain_results": [],
       "generated_seconds": 40}
g["jobs"]["hh1"] = job
for i, blob in enumerate((b"one", b"two", b"three")):
    (FILES / "hh1.raw.mp4").write_bytes(blob)
    g["_poll_done"](g["jobs"]["hh1"], "stored://raw")
job = g["jobs"]["hh1"]
check(job["status"] == "done"
      and job["chain_results"] == ["stored://raw/0",
                                   "stored://raw/1",
                                   "stored://raw/2"],
      "three downloaded segments finish the chain")
check(submitted == [(1, 15), (2, 10)],
      "each middle segment submits the next one once")
check((FILES / "hh1.seg0.mp4").read_bytes() == b"one"
      and (FILES / "hh1.seg1.mp4").read_bytes() == b"two",
      "banked segments keep their own bytes")
check(g["_chain_segment_file"](job, 2, "stored://raw/2")
      .read_bytes() == b"three",
      "the final segment materializes from the raw file")
check(job.get("chain_segment_started_at") == NOW[0],
      "the segment start stamp is real")

# A chain already stuck with the plain marker moves again.
job = {"id": "hh2", "status": "running", "user_id": "u1",
       "model": "happyhorse", "prompt": "x", "resolution": "720p",
       "chain_plan": [15, 15], "chain_index": 1,
       "chain_results": ["stored://raw"], "generated_seconds": 30}
g["jobs"]["hh2"] = job
(FILES / "hh2.seg0.mp4").write_bytes(b"old")
(FILES / "hh2.raw.mp4").write_bytes(b"new")
g["_poll_done"](job, "stored://raw")
check(g["jobs"]["hh2"]["status"] == "done",
      "a chain stuck before the fix can finish")

# A repeated provider URL for a banked segment stays ignored.
job = {"id": "hh3", "status": "running", "user_id": "u1",
       "model": "m", "prompt": "x", "resolution": "720p",
       "chain_plan": [15, 15], "chain_index": 1,
       "chain_results": ["https://x.test/a.mp4"]}
g["jobs"]["hh3"] = job
g["_poll_done"](job, "https://x.test/a.mp4")
check(g["jobs"]["hh3"]["status"] == "running"
      and len(g["jobs"]["hh3"]["chain_results"]) == 1,
      "the same segment twice is still a duplicate")

# One segment keeps the plain marker delivery already reads.
job = {"id": "hh4", "status": "running", "user_id": "u1"}
g["jobs"]["hh4"] = job
g["_poll_done"](job, "stored://raw")
check(g["jobs"]["hh4"]["status"] == "done"
      and g["jobs"]["hh4"]["result_url"] == "stored://raw",
      "a single downloaded job is unchanged")

if failures:
    print("FAIL")
    for f in failures:
        print(" -", f)
    sys.exit(1)
print("check_job_lifecycle_bounds: all checks passed")
