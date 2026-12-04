"""Local checks for free clipping (Jack's order, 2026-12-04).

The rule: free people get 5 clips, and Clip is one of the
things the 5 cover. A signed-in free account opens the Clip
tab (no upgrade wall, no plan or top-up buttons in the Clip
view), runs clip jobs end to end, and each clip job takes
one of the account's 5 free through the SAME lifetime
counter and the SAME atomic reserve the free generation
lanes use, enforced before dispatch. At the cap the refusal
is the used-up message every other free block gives. Paid
accounts clip on the rails they always took, uncounted.

Behavior is proven the way check_free_counter proves its
rules: the real defs are extracted from app.py and exec'd
against plain dicts with the network and worker edges
stubbed (the source rides in through an upload record, so
nothing is probed or downloaded; the job spawn is a
recorder). No Modal calls, no network, no renders.

Run:  modal-venv python scratch/check_clip_free.py
"""
import ast
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))

import clipping  # noqa: E402
import pricing  # noqa: E402
import secrets as pysecrets  # noqa: E402


class HTTPException(Exception):
    """The shape create_clip_core raises and these checks
    read: a status code and a detail line."""

    def __init__(self, status_code, detail=""):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail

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


# --- behavior: the real counter machinery and clip core -------------------
users = {}
meta = {}
jobs = {}
spawned = []


class FakeResponse:
    def __init__(self, content, status_code=200):
        self.content = content
        self.status_code = status_code


class FakeClipWorker:
    @staticmethod
    def spawn(job_id):
        spawned.append(job_id)


ns = {
    "users": users, "meta": meta, "jobs": jobs,
    "time": time, "threading": threading,
    "_USER_LOCKS": {}, "_USER_LOCKS_GUARD": threading.RLock(),
    "FREE_CLIPS_TOTAL": 5, "FREE_PLATFORM_TOTAL_CEILING": 100,
    "HTTPException": HTTPException, "pysecrets": pysecrets,
    "pricing": pricing, "clipping": clipping,
    "CLIP_STAGES": ("Getting the video",),
    "_now": lambda: 0.0,
    "_index_job": lambda job: None,
    "process_clip_job": FakeClipWorker,
    "public_job": lambda job: {"id": job["id"]},
    "JSONResponse": FakeResponse,
    "enforce_prompt_gate": lambda *a, **k: None,
    "attempt_auto_reload": lambda *a, **k: False,
    "reload_fail_detail": lambda state, fallback: fallback,
}
for name in ("_period", "save_user", "usage", "_user_lock",
             "free_jobs_total", "reserve_free_slot",
             "release_free_slot", "is_paid", "is_owner",
             "ceiling_allows",
             "included_cost_used", "included_budget_remaining",
             "_clip_quote_for", "create_clip_core"):
    src = func_src(name)
    check(bool(src), f"{name} exists in app.py")
    exec(src, ns)

create_clip_core = ns["create_clip_core"]
free_jobs_total = ns["free_jobs_total"]
clip_quote_for = ns["_clip_quote_for"]


def fresh_user(**over):
    user = {"id": "u1", "email": "u1@example.com", "plan": "free",
            "verified": True, "balance_cents": 0,
            "net_paid_cents": 0.0, "cost_settled_cents": 0.0,
            "usage": None, "free_jobs_total": 0}
    user.update(over)
    users[f"id:{user['id']}"] = user
    users[f"email:{user['email']}"] = user
    return user


def clip_body():
    meta["clipupload:up1"] = {
        "user_id": "u1", "path": "/data/clip-sources/up1.mp4",
        "duration": 120.0, "filename": "source.mp4"}
    return {"upload_id": "up1", "clip_count": 3,
            "length": "medium", "caption_style": "none",
            "layout": "blur"}


# (a) A free account under the limit runs a clip job, and it
# consumes one of the shared 5.
user = fresh_user()
res = create_clip_core(user, clip_body(), "127.0.0.1")
check(res.status_code == 202, "a free clip job is accepted")
check(len(jobs) == 1 and spawned == [res.content["id"]],
      "the free clip job was created and dispatched")
job = jobs[res.content["id"]]
check(job["free_tier"] is True, "the job is stamped free tier")
check(job["hold_kind"] == "free" and job["hold_amount"] == 0,
      "a free clip job holds no money")
committed = users["id:u1"]
check(free_jobs_total(committed) == 1,
      "the clip job consumed one of the shared free 5")
check(int(meta.get("freecount:total") or 0) == 1,
      "the free clip moved the platform free ceiling count")
check(int(committed.get("balance_cents") or 0) == 0,
      "no balance moved for a free clip")

# The quote a free account sees names the free rail.
q = clip_quote_for(user, 120.0)
check(q["method"] == "free",
      "a free account under the cap is quoted the free rail")

# (b) A free account at the cap is refused with the same
# used-up message the other free blocks give, and nothing is
# created or counted.
capped = fresh_user(id="u2", email="u2@example.com",
                    free_jobs_total=5)
meta["clipupload:up2"] = {
    "user_id": "u2", "path": "/data/clip-sources/up2.mp4",
    "duration": 120.0, "filename": "source.mp4"}
before = (len(jobs), len(spawned))
try:
    create_clip_core(capped, {"upload_id": "up2", "clip_count": 3,
                              "length": "medium",
                              "caption_style": "none",
                              "layout": "blur"}, "127.0.0.1")
    check(False, "a capped free account was allowed to clip")
except HTTPException as exc:
    check(exc.status_code == 403
          and exc.detail == "your free clips are used up. "
          "The free plan is 5 clips in total",
          "the capped refusal is the shared used-up message")
check((len(jobs), len(spawned)) == before,
      "the capped attempt created and dispatched nothing")
check(free_jobs_total(users["id:u2"]) == 5,
      "the capped attempt did not move the counter")
q = clip_quote_for(capped, 120.0)
check(q["method"] != "free",
      "a capped free account is not quoted the free rail")

# The platform free ceiling pauses free clipping the same
# way it pauses free generations.
meta["freecount:total"] = 100
third = fresh_user(id="u3", email="u3@example.com")
meta["clipupload:up3"] = {
    "user_id": "u3", "path": "/data/clip-sources/up3.mp4",
    "duration": 120.0, "filename": "source.mp4"}
try:
    create_clip_core(third, {"upload_id": "up3", "clip_count": 3,
                             "length": "medium",
                             "caption_style": "none",
                             "layout": "blur"}, "127.0.0.1")
    check(False, "free clipping ran past the platform ceiling")
except HTTPException as exc:
    check(exc.status_code == 503
          and exc.detail == "the free tier is paused",
          "the platform ceiling pauses free clipping")
meta["freecount:total"] = 1

# Paid clipping is untouched: a balance account takes the
# balance hold (2 source minutes at 5c), counts nothing.
paid = fresh_user(id="u4", email="u4@example.com",
                  net_paid_cents=2000.0, balance_cents=1000)
meta["clipupload:up4"] = {
    "user_id": "u4", "path": "/data/clip-sources/up4.mp4",
    "duration": 120.0, "filename": "source.mp4"}
res = create_clip_core(paid, {"upload_id": "up4", "clip_count": 3,
                              "length": "medium",
                              "caption_style": "none",
                              "layout": "blur"}, "127.0.0.1")
check(res.status_code == 202, "a paid clip job is accepted")
job = jobs[res.content["id"]]
check(job["free_tier"] is False
      and job["hold_kind"] == "balance"
      and job["hold_amount"] == 10,
      "the paid clip holds its quoted balance charge")
check(int(users["id:u4"].get("balance_cents") or 0) == 990,
      "the paid hold came out of the balance")
check(free_jobs_total(users["id:u4"]) == 0,
      "a paid clip job counts nothing toward the 5")
q = clip_quote_for(paid, 120.0)
check(q["method"] == "balance",
      "a paid account is quoted the balance rail")

# --- source pins ------------------------------------------------------------
check("clipping is a paid feature" not in SRC,
      "the paid-only clipping refusal is gone")
check("reserve_free_slot(user)" in func_src("create_clip_core"),
      "the clip core claims free jobs through the reserve")
check('"verify your email before creating"'
      in func_src("upload_clip_source"),
      "clip upload still requires a verified account")
check("q.method === 'free'" in SRC
      and "It uses one of your free clips." in SRC,
      "the clip charge line speaks the free rail")
check("Free accounts clip with one of their 5 free clips." in SRC,
      "the Clip pane copy names the free allowance")
check("Clipping is a paid feature" not in SRC,
      "the Clip pane no longer calls clipping a paid feature")

# --- the Clip view carries no plan or top-up buttons -------------------------
clip_block = SRC.split('id="clip-pane"', 1)[1].split('id="clone-pane"', 1)[0]
check("Get Creator" not in clip_block and "Top up" not in clip_block,
      "the Clip view renders no plan or top-up button")
check('id="upgrade-pane"' not in SRC
      and 'id="upgrade-creator"' not in SRC
      and 'id="upgrade-topup"' not in SRC,
      "the upgrade wall that stood over Clip is gone")
check("which === 'clip' ? (paidSurface" not in SRC
      and "$('upgrade-pane')" not in SRC,
      "showTab no longer routes Clip to a wall")
# The same offers stay in the views that carry them: the
# billing panel keeps its top-up amounts and its plan card,
# and Create's pay panel keeps its plans button.
check('id="panel-billing"' in SRC and 'data-topup="1000"' in SRC
      and 'id="amount-creator"' in SRC,
      "the billing panel lost its top-up or plan controls")
check('id="pay-billing"' in SRC
      and "See plans and top up" in SRC,
      "Create's pay panel lost its plans and top up button")

if failures:
    print("FAIL")
    for f in failures:
        print(" -", f)
    sys.exit(1)
print("PASS check_clip_free")
