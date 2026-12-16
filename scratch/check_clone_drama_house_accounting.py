"""Clone source frames, Drama accounting, and free house restores.

Local fixtures only. No Modal call, network, provider, upload,
classifier service, generation, render, or spend.
"""
import ast
import base64
import contextlib
import copy
import shutil
import sys
import tempfile
import textwrap
from pathlib import Path
from types import SimpleNamespace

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
            return ast.get_source_segment(SRC, node) or ""
    raise AssertionError(name)


class HTTPException(Exception):
    def __init__(self, status_code=None, detail=None):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


# Source frames are judged from the exact span, before hosting.
with tempfile.TemporaryDirectory() as td:
    root = Path(td)
    work = root / "work"
    seen = []
    verdict_box = {"verdict": {"score": 1.0, "flagged": True}}

    def grab_frames(src, out, stem, duration, fractions=()):
        seen.append((Path(src).name, duration, fractions))
        Path(out).mkdir(parents=True, exist_ok=True)
        paths = []
        for i in range(len(fractions)):
            path = Path(out) / f"{stem}-{i + 1}.jpg"
            path.write_bytes(f"frame{i}".encode())
            paths.append(path)
        return paths

    def gate(probe, verdict):
        if probe["model"] == "uncensored":
            return None
        return "refused" if verdict.get("flagged") or verdict.get("error") else None

    frame_ns = {
        "Path": Path, "base64": base64, "shutil": shutil,
        "HTTPException": HTTPException, "FILES_DIR": root,
        "EDITCLONE_FRAME_FRACTIONS": (0.02, 0.35, 0.65, 0.95),
        "tempfile": SimpleNamespace(
            mkdtemp=lambda prefix, dir: str(work)),
        "clipping": SimpleNamespace(grab_frames=grab_frames),
        "classify_input_images": lambda **kw: verdict_box["verdict"],
        "input_gate_refusal": gate,
        "_editclone_verdict_probe": lambda model: {"model": model},
    }
    for name in ("_editclone_judged_source_frames",
                 "_editclone_reference_frame_verdict"):
        exec(textwrap.dedent(func_src(name)), frame_ns)
    try:
        frame_ns["_editclone_reference_frame_verdict"](
            {"id": "src"}, 15.0, "regular")
        check(False, "flagged reference frames passed a regular lane")
    except HTTPException as exc:
        check(exc.status_code == 400,
              "flagged reference frames did not refuse cleanly")
    check(seen[-1] == ("src.mp4", 15.0, (0.02, 0.35, 0.65, 0.95)),
          "reference frames were not judged from the quoted span")
    verdict = frame_ns["_editclone_reference_frame_verdict"](
        {"id": "src"}, 40.0, "uncensored")
    check(verdict["flagged"] is True and seen[-1][1] == 40.0,
          "uncensored full source verdict was lost")
    verdict_box["verdict"] = {"score": None, "error": "weights unavailable"}
    try:
        frame_ns["_editclone_reference_frame_verdict"](
            {"id": "src"}, 10.0, "regular")
        check(False, "unjudged reference frames passed a regular lane")
    except HTTPException as exc:
        check(exc.status_code == 400,
              "unjudged reference frames did not fail closed")
    check(frame_ns["_editclone_reference_frame_verdict"](
        {"id": "src"}, 10.0, "uncensored").get("error"),
        "uncensored unjudged verdict was not kept for the stamp")

# Materialization judges both, motion, and Animate. Start only
# house lanes do not receive the source and do not judge it.
events = []
clone_ns = {
    "HTTPException": HTTPException,
    "_editclone_character_b64": lambda character: "QUJD",
    "_editclone_check_verdict": lambda model, verdict: None,
    "classify_input_images": lambda **kw: {"score": 0.0, "flagged": False},
    "save_user": lambda user: None,
    "_editclone_reference_frame_verdict": lambda src, secs, model: (
        events.append(("judge", secs, model))
        or {"score": 1.0, "flagged": True}),
    "_editclone_reference_source_url": lambda src, dur, secs: (
        events.append(("host", dur, secs))
        or "https://files.example/source.mp4"),
    "_editclone_source_frame_urls": lambda src, dur, model: (
        ["https://files.example/frame.jpg"],
        {"score": 0.0, "flagged": False}),
    "_editclone_char_image_url": lambda character: "https://files.example/c.png",
    "_editclone_element_image_url": lambda element: "https://files.example/e.png",
}
for name in ("_editclone_combined_verdict", "_editclone_materialize_clone"):
    exec(textwrap.dedent(func_src(name)), clone_ns)


def clone_plan(model, adaptation, body, reference_seconds=None, slots=None):
    return {
        "model": model, "adaptation": adaptation, "body": body,
        "source": {"id": "src"}, "duration": 40.0,
        "reference_seconds": reference_seconds,
        "character": {"images": [{"b64": "QUJD"}],
                      "input_verdict": {"score": 0.0, "flagged": False}},
        "elements": [], "image_slots": slots or [],
        "character_media": True,
    }


for model, adaptation, body, seconds in (
        ("both-model", "both",
         {"reference_video_urls": ["placeholder"]}, 15.0),
        ("motion-model", "motion",
         {"reference_video_urls": ["placeholder"],
          "start_image_png_b64": "AA=="}, 30.0)):
    events.clear()
    _body, verdict = clone_ns["_editclone_materialize_clone"](
        {"id": "u"}, clone_plan(model, adaptation, body, seconds))
    check(events == [("judge", seconds, model), ("host", 40.0, seconds)]
          and verdict["flagged"] is True,
          f"{adaptation} source was not judged before hosting")

events.clear()
_body, verdict = clone_ns["_editclone_materialize_clone"](
    {"id": "u"}, clone_plan(
        "wan2.2", "animate", {"start_image_png_b64": "AA=="}))
check(events == [("judge", 40.0, "wan2.2")]
      and verdict["flagged"] is True,
      "house Animate full source was not judged")
events.clear()
clone_ns["_editclone_materialize_clone"](
    {"id": "u"}, clone_plan(
        "hunyuan15", "start", {"start_image_png_b64": "AA=="}))
check(not events, "start only house lane judged a source it never receives")

api = func_src("create_api_job")
core = func_src("create_job_core")
check('char_verdict.get("error")' in api
      and 'trusted_verdict.get("error")' in core
      and "stamp_input_verdict(job, trusted_verdict)" in core,
      "trusted Clone verdict does not stamp API and house jobs")

# Drama parent and child accounting.
users = {}
jobs = {}
dramas = {}
fake_pricing = SimpleNamespace(
    rates_for_selection=lambda *a: {},
    per_second_lane_cost_cents=lambda *a: 15.0,
    flat_clip_cost_cents=lambda *a: None,
    per_second_balance_debit_cents=(
        lambda model, res, billed, rates, owner=False: int(billed * 30)),
)


def mirror_child(child):
    if child["id"] == "landed":
        child.update(status="done", billed_seconds=20.0,
                     provider_cost_cents=999.0)
    jobs[child["id"]] = child
    return child


drama_ns = {
    "users": users, "jobs": jobs, "dramas": dramas,
    "_user_lock": lambda uid: contextlib.nullcontext(),
    "pricing": fake_pricing, "rate_table": lambda: {"rates": {}},
    "usage": lambda owner: owner["usage"],
    "included_cost_used": lambda owner: owner["usage"]["included_cost_cents"],
    "save_user": lambda owner: None,
    "drama": SimpleNamespace(DRAMA_SHOT_SECONDS=5),
    "mirror_status": mirror_child,
    "mirror_api_status": mirror_child,
    "mirror_fal_status": mirror_child,
    "mirror_beatapi_status": mirror_child,
    "API_POLL_PROVIDERS": {"kie"},
    "DRAMA_SHOT_LIFETIME_ATTEMPTS": 6,
}
for name in ("_included_epoch", "_included_epoch_current",
             "release_hold", "settle_fal_job", "_drama_child_ids",
             "_drama_note_provider_cost", "_drama_record_child_cost",
             "_drama_provider_poll", "_drama_late_pollable",
             "_drama_reconcile_child", "_drama_reconcile_shots",
             "_drama_terminal_failure", "_restore_drama_generation",
             "_drama_settle_finished"):
    exec(textwrap.dedent(func_src(name)), drama_ns)


def drama_parent(job_id, hold_kind="balance", hold=440):
    owner = {"id": "u", "balance_cents": 0, "cost_settled_cents": 0.0,
             "usage": {"included_cost_cents": float(hold),
                       "included_seconds": 0.0}}
    users["id:u"] = owner
    job = {
        "id": job_id, "user_id": "u", "model": "grok15",
        "resolution": "720p", "duration_seconds": 20,
        "reference_video_seconds": 0.0, "hold_kind": hold_kind,
        "hold_amount": hold, "cap_raw_cents": 220.0,
        "quoted_raw_cents": 200.0, "quoted_balance_debit_cents": 400,
        "drama_quoted_raw_cents": 200.0,
        "drama_quoted_balance_debit_cents": 400,
        "drama_shot_quoted_raw_cents": 50.0,
        "drama_shot_quoted_balance_debit_cents": 101,
    }
    jobs[job_id] = job
    return owner, job


owner, job = drama_parent("zero")
drama_ns["_drama_settle_finished"](
    job, {"id": "d0", "shots": [{"status": "failed"}]}, owner)
check(job["bill_generated_seconds"] == 0.0
      and job["raw_cost_cents"] == 0.0 and job["charged_cents"] == 0
      and owner["balance_cents"] == 440,
      "Drama with no finished shots did not return the full hold")

owner, job = drama_parent("missing")
drama_ns["_drama_settle_finished"](job, None, owner)
check(job["charged_cents"] == 0 and owner["balance_cents"] == 440,
      "missing Drama record stranded the parent hold")

owner, job = drama_parent("partial")
child = {"id": "landed", "user_id": "u", "drama_parent": "partial",
         "status": "running", "provider": "kie",
         "provider_task_id": "t", "model": "grok15",
         "resolution": "720p", "duration_seconds": 5,
         "reference_video_seconds": 0.0, "hold_kind": "drama",
         "hold_amount": 0, "cap_raw_cents": 55.0,
         "quoted_raw_cents": 50.0}
jobs["landed"] = child
rec = {"id": "d1", "shots": [
    {"status": "making", "child_job_id": "landed"},
    {"status": "failed"}, {"status": "ready"}, {"status": "ready"}]}
drama_ns["_drama_settle_finished"](job, rec, owner)
check(rec["shots"][0]["status"] == "done"
      and job["bill_generated_seconds"] == 5.0
      and job["raw_cost_cents"] == 50.0
      and job["charged_cents"] == 101
      and owner["balance_cents"] == 339,
      "Drama partial lost a landed child or exceeded its shot quote")

owner, job = drama_parent("full", hold_kind="included", hold=220.0)
rec = {"id": "d2", "shots": [
    {"status": "done", "billed_seconds": 20.0,
     "provider_cost_cents": 999.0} for _ in range(4)]}
drama_ns["_drama_settle_finished"](job, rec, owner)
check(job["bill_generated_seconds"] == 20.0
      and job["raw_cost_cents"] == 200.0
      and job["budget_cost_cents"] == 200.0
      and owner["usage"]["included_cost_cents"] == 200.0,
      "full Drama exceeded the episode quote")

owner, _job = drama_parent("child-parent")
child = {"id": "shot", "user_id": "u", "model": "grok15",
         "resolution": "720p", "duration_seconds": 5,
         "result_duration": 20, "reference_video_seconds": 0.0,
         "provider_cost_cents": 999.0, "hold_kind": "drama",
         "hold_amount": 0, "cap_raw_cents": 55.0,
         "quoted_raw_cents": 50.0, "quoted_balance_debit_cents": 101}
jobs["shot"] = child
drama_ns["settle_fal_job"](child)
check(child["raw_cost_cents"] == 50.0 and owner["balance_cents"] == 0,
      "Drama child moved money or recorded above its quote")

retake = {"id": "retake", "user_id": "u", "status": "running",
          "hold_kind": "balance", "hold_amount": 17}
jobs["retake"] = retake
drama_ns["release_hold"](retake)
drama_ns["release_hold"](retake)
check(owner["balance_cents"] == 17,
      "unlanded retake hold did not return exactly once")

# Deletion settles a done normal shot cost only, but never
# polls or settles a paid retake. An unsettled retake hold
# returns whether the stored retake is running or done.
mirror_calls = []
delete_ns = dict(drama_ns)
delete_ns.update({
    "HTTPException": HTTPException, "Request": object,
    "Cookie": lambda default="": default,
    "require_user": lambda request, mf_session: {"id": "u"},
    "mirror_status": lambda child: (
        mirror_calls.append(child["id"]) or child),
    "stamp_content_hash": lambda job, path: None,
    "FILES_DIR": Path(tempfile.gettempdir()),
    "write_job_tombstone": lambda job: None,
    "_unindex_job": lambda user_id, job_id: None,
    "legal_hold_active": lambda job_id: False,
    "_unlink_job_files": lambda job_id, child=None: None,
    "_gallery_cache_clear": lambda job_id: None,
    "data_volume": SimpleNamespace(commit=lambda: None),
})
exec(func_src("_note_daily_cap_deletion"), delete_ns)
exec(func_src("_delete_own_child_jobs"), delete_ns)
exec(textwrap.dedent(func_src("delete_job")), delete_ns)


def delete_episode(parent_id, retake_status, hold, normal=False):
    owner["balance_cents"] = 0
    parent = {"id": parent_id, "user_id": "u", "kind": "drama",
              "status": "running", "settled": True,
              "drama_id": f"rec-{parent_id}"}
    retake_child = {
        "id": f"retake-{parent_id}", "user_id": "u",
        "kind": "drama_retake", "status": retake_status,
        "model": "grok15", "resolution": "720p",
        "duration_seconds": 5, "reference_video_seconds": 0.0,
        "hold_kind": "balance", "hold_amount": hold,
        "cap_raw_cents": 55.0, "quoted_raw_cents": 50.0,
        "quoted_balance_debit_cents": hold}
    shots = []
    normal_child = None
    if normal:
        normal_child = {
            "id": f"shot-{parent_id}", "user_id": "u",
            "kind": "drama_shot", "status": "done",
            "model": "grok15", "resolution": "720p",
            "duration_seconds": 5, "result_duration": 5,
            "reference_video_seconds": 0.0,
            "hold_kind": "drama", "hold_amount": 0,
            "cap_raw_cents": 55.0, "quoted_raw_cents": 50.0}
        jobs[normal_child["id"]] = normal_child
        shots.append({"status": "done",
                      "child_job_id": normal_child["id"]})
    jobs[parent_id] = parent
    jobs[retake_child["id"]] = retake_child
    dramas[parent["drama_id"]] = {
        "id": parent["drama_id"], "shots": shots,
        "retake_child_id": retake_child["id"]}
    delete_ns["delete_job"](parent_id, object(), "")
    return retake_child, normal_child


mirror_calls.clear()
retake_child, normal_child = delete_episode(
    "delete-running", "running", 111, normal=True)
check(not mirror_calls
      and normal_child.get("settled") is True
      and "charged_cents" not in normal_child
      and retake_child.get("hold_released") is True
      and not retake_child.get("settled")
      and "charged_cents" not in retake_child
      and owner["balance_cents"] == 111,
      "Drama deletion polled or charged a running retake")
retake_child, _normal = delete_episode("delete-done", "done", 77)
check(retake_child.get("hold_released") is True
      and not retake_child.get("settled")
      and "charged_cents" not in retake_child
      and owner["balance_cents"] == 77,
      "Drama deletion charged a landed unsettled retake")

create_drama = func_src("create_drama_core")
create_shot = func_src("_drama_create_shot_job")
retake_src = func_src("retake_drama_core")
delete_src = func_src("delete_job")
mirror_drama = func_src("_mirror_drama_status_locked")
check("drama_shot_quoted_raw_cents" in create_drama
      and "drama_shot_quoted_raw_cents" in create_shot,
      "Drama quotes are not stamped on parent and child")
check("_trusted_already_counted=True" in retake_src
      and "if not _trusted_already_counted:" in api,
      "Drama retake counts the same episode again")
check("release_hold(child)" in delete_src
      and "_drama_settle_finished(job, rec, user)" in mirror_drama,
      "Drama delete or missing record can strand a hold")

# Free house generation restoration.
users = {}
jobs = {}
meta = {"freecount:total": 10}
house_ns = {
    "users": users, "jobs": jobs, "meta": meta,
    "_user_lock": lambda uid: contextlib.nullcontext(),
    "usage": lambda owner: owner["usage"],
    "free_jobs_total": lambda owner: int(owner.get("free_jobs_total") or 0),
    "included_cost_used": lambda owner: owner["usage"]["included_cost_cents"],
    "save_user": lambda owner: None,
}
for name in ("_included_epoch", "_included_epoch_current",
             "_restore_generation_once", "_restore_house_generation",
             "_restore_house_image",
             "_restore_house_video"):
    exec(textwrap.dedent(func_src(name)), house_ns)

owner = {"id": "u", "balance_cents": 0, "free_jobs_total": 5,
         "cost_settled_cents": 0.0,
         "usage": {"free_jobs": 5, "included_cost_cents": 0.0,
                   "included_seconds": 0.0}}
users["id:u"] = owner
free_video = {"id": "free-video", "user_id": "u", "status": "error",
              "free_tier": True, "charged_cents": 0}
jobs[free_video["id"]] = copy.deepcopy(free_video)
house_ns["_restore_house_video"](free_video)
house_ns["_restore_house_video"](free_video)
duplicate = {"id": "free-video", "user_id": "u", "status": "error",
             "free_tier": True, "charged_cents": 0}
house_ns["_restore_house_video"](duplicate)
check(owner["free_jobs_total"] == 4
      and owner["usage"]["free_jobs"] == 4
      and meta["freecount:total"] == 9,
      "failed free house video did not restore exactly once")

free_image = {"id": "free-image", "user_id": "u", "kind": "image",
              "status": "error", "free_tier": True, "charged_cents": 0}
jobs[free_image["id"]] = copy.deepcopy(free_image)
house_ns["_restore_house_image"](free_image)
check(owner["free_jobs_total"] == 3 and meta["freecount:total"] == 8,
      "failed free house image did not restore its generation")

paid = {"id": "paid", "user_id": "u", "status": "error",
        "free_tier": False, "charged_cents": 25, "cost_cents": 10.0}
owner["cost_settled_cents"] = 10.0
jobs["paid"] = copy.deepcopy(paid)
house_ns["_restore_house_video"](paid)
check(owner["balance_cents"] == 25 and owner["free_jobs_total"] == 2
      and meta["freecount:total"] == 8,
      "paid house restore did not return only its account count")
for job in (
        {"id": "done", "user_id": "u", "status": "done", "free_tier": True},
        {"id": "template", "user_id": "u", "kind": "template",
         "status": "error", "free_tier": True}):
    jobs[job["id"]] = copy.deepcopy(job)
    check(not house_ns["_restore_house_generation"](job),
          "house restore touched a done or non house job")
check("_restore_house_generation(parent)" in func_src("regenerate")
      and "_restore_house_generation(parent)" in func_src("retry_job"),
      "older failed free house records do not restore before retry")

if failures:
    print("FAIL check_clone_drama_house_accounting")
    for failure in failures:
        print(" -", failure)
    sys.exit(1)
print("PASS check_clone_drama_house_accounting")
