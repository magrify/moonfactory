#!/usr/bin/env python3
"""Finishing stamps merge onto the stored job. Local only.

Hashing, classification, duration, word check, captions,
voiceover, and music fallback can run long after a job copy
was read. These fixtures prove a stale copy cannot erase a
delivery, settlement, refund, newer verdict, or deletion.
"""
import ast, copy, hashlib, tempfile, threading
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).parent.parent
SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)
NODES = {}
for n in ast.walk(TREE):
    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
        NODES.setdefault(n.name, n)
def src(name): return ast.get_source_segment(SRC, NODES[name])
failures = []
def check(c, m):
    if not c: failures.append(m)

class Store(dict):
    def get(self, k, d=None): return copy.deepcopy(super().get(k, d))
    def __setitem__(self, k, v): super().__setitem__(k, copy.deepcopy(v))

jobs = Store()
locks = {}
tmp = Path(tempfile.mkdtemp())
scores = {"value": [0.1], "calls": 0, "during": None, "error": None}
def file_scores(path):
    scores["calls"] += 1
    if scores["during"]: scores["during"]()
    if scores["error"]: raise scores["error"]
    return list(scores["value"])

ns = {
    "jobs": jobs, "Path": Path, "hashlib": hashlib,
    "FILES_DIR": tmp,
    "_user_lock": lambda u: locks.setdefault(u, threading.RLock()),
    "_WORKER_ACCOUNTING_FIELDS": (
        "settled", "hold_released", "hold_kind", "hold_amount",
        "generation_restored", "charged_cents"),
    "_classifier_file_scores": file_scores,
    "OUTPUT_CLASSIFIER_ID": "clf", "OUTPUT_NSFW_FLAG_THRESHOLD": 0.7,
    "OUTPUT_CLASSIFIER_MAX_ATTEMPTS": 3, "_now": lambda: 123.0,
    "ensure_gallery_thumb": lambda *a: None,
    "ensure_job_poster": lambda *a: None,
    "clipping": SimpleNamespace(
        probe_media=lambda p: {"duration": 9.5}),
}
for name in ("_save_job_stamps", "stamp_content_hash",
             "_stamp_job_duration", "classify_job_output"):
    exec(src(name), ns)
stamp, classify = ns["stamp_content_hash"], ns["classify_job_output"]
save = ns["_save_job_stamps"]

img = tmp / "a.png"; img.write_bytes(b"finished")
# Delivered and settled while the worker copy was stale:
# only the hash and verdict move.
jobs["a"] = {"id": "a", "user_id": "u", "kind": "image",
             "status": "done", "settled": True, "charged_cents": 42,
             "result_url": "new"}
stale = {"id": "a", "user_id": "u", "kind": "image",
         "status": "running", "charged_cents": 0, "bytes": 1}
stamp(stale, img); classify(stale, img)
a = jobs["a"]
check(a["status"] == "done" and a["settled"] and a["charged_cents"] == 42
      and a["result_url"] == "new" and "bytes" not in a,
      "stale finishing copy overwrote a delivered record")
check(a["content_sha256"] == hashlib.sha256(b"finished").hexdigest()
      and a["output_nsfw_score"] == 0.1, "delivered stamps missing")

# Errored/refunded and refunded-but-running refuse late stamps.
for jid, rec in (
        ("b", {"status": "error", "hold_released": True}),
        ("c", {"status": "running", "image_refunded": True}),
        ("d", {"status": "running", "generation_restored": True})):
    jobs[jid] = {"id": jid, "user_id": "u", "kind": "image", **rec}
    late = {"id": jid, "user_id": "u", "kind": "image",
            "status": "running"}
    stamp(late, img); classify(late, img)
    check("content_sha256" not in jobs[jid]
          and "output_nsfw_score" not in jobs[jid]
          and jobs[jid]["status"] == rec["status"],
          f"late stamps landed on closed job {jid}")
check(late["generation_restored"] is True,
      "closed accounting not taken back into the stale copy")

# A done Drama retake may carry a returned hold and still stamp.
jobs["e"] = {"id": "e", "user_id": "u", "kind": "image",
             "status": "done", "hold_released": True, "settled": True}
stamp({"id": "e", "user_id": "u", "kind": "image",
       "status": "running"}, img)
check(bool(jobs["e"].get("content_sha256")), "done retake lost its hash")

# Deleted stays deleted; a new Clip child keeps stamps in memory.
gone = {"id": "gone", "user_id": "u", "kind": "image", "status": "done"}
stamp(gone, img); classify(gone, img)
check("gone" not in jobs and gone.get("content_sha256")
      and gone.get("output_nsfw_score") == 0.1,
      "deleted job resurrected or new child lost in-memory stamps")

# A verdict landed first is not rescored, even from a stale copy.
jobs["f"] = {"id": "f", "user_id": "u", "kind": "image",
             "status": "done", "output_nsfw_score": 0.9,
             "output_flagged": True}
before = scores["calls"]
copy_f = {"id": "f", "user_id": "u", "kind": "image", "status": "running"}
classify(copy_f, img)
check(scores["calls"] == before and copy_f["output_nsfw_score"] == 0.9,
      "stored verdict was rescored")
# A verdict landing during scoring also wins.
jobs["g"] = {"id": "g", "user_id": "u", "kind": "image", "status": "done"}
scores["during"] = lambda: jobs.__setitem__(
    "g", {**jobs["g"], "output_nsfw_score": 0.8, "output_flagged": True})
classify({"id": "g", "user_id": "u", "kind": "image",
          "status": "running"}, img)
scores["during"] = None
check(jobs["g"]["output_nsfw_score"] == 0.8,
      "slow classifier overwrote the first verdict")

# Classifier attempts never go backward.
jobs["h"] = {"id": "h", "user_id": "u", "kind": "image",
             "status": "done", "output_classifier_attempts": 2}
scores["error"] = RuntimeError("weights missing")
classify({"id": "h", "user_id": "u", "kind": "image",
          "status": "running", "output_classifier_attempts": 0}, img)
scores["error"] = None
check(jobs["h"]["output_classifier_attempts"] == 3,
      "stale classifier attempts went backward")

# Duration and word check keep the stored value.
vid = tmp / "i.mp4"; vid.write_bytes(b"video")
jobs["i"] = {"id": "i", "user_id": "u", "status": "done",
             "duration_seconds": 4.0, "word_check_status": "passed",
             "word_check_listen_at": [], "word_check_wrong": []}
ns["_stamp_job_duration"](
    {"id": "i", "user_id": "u", "status": "running"}, vid)
late = {"id": "i", "user_id": "u", "status": "running",
        "word_check_status": "unavailable",
        "word_check_listen_at": [1], "word_check_wrong": ["x"]}
save(late, ("word_check_status", "word_check_listen_at",
            "word_check_wrong"),
     keep_existing=("word_check_status", "word_check_listen_at",
                    "word_check_wrong"))
check(jobs["i"]["duration_seconds"] == 4.0
      and jobs["i"]["word_check_status"] == "passed"
      and jobs["i"]["word_check_wrong"] == [],
      "stored duration or word check overwritten")

# Another account's record is never stamped.
jobs["j"] = {"id": "j", "user_id": "other", "kind": "image",
             "status": "done"}
stamp({"id": "j", "user_id": "u", "kind": "image"}, img)
check("content_sha256" not in jobs["j"], "cross account stamp landed")

for name in ("stamp_content_hash", "classify_job_output",
             "_stamp_job_duration", "_short_word_check",
             "_short_custom_bed_for_job", "_short_bed_for_job",
             "_voiceover_for_job", "_word_check_for_job",
             "_captions_for_job", "_bed_for_job"):
    f = src(name)
    check("_save_job_stamps" in f and 'jobs[job["id"]] = job' not in f,
          f"{name} still writes a whole stale record")

if failures:
    print("FAIL"); [print("-", x) for x in failures]; raise SystemExit(1)
print("finishing stamp guards ok")
