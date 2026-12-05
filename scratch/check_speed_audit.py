"""Local checks for the 2026-12-04 speed audit fixes.

The audit (~/workspace/sinclip/moonfactory-speed-audit-2026-12-04.md)
measured: house-lane claim waits with a ~51 minute median
because the kernel is usually not running and a failed wake
waited for the next nudge; a 19,800 second render poll bound
that let stuck renders sit for five and a half hours; eight
Nov 16 zombie jobs still marked live because the mirror only
runs on records somebody reads; job records with no
started_at/finished_at; every page and API call starting
~1s late with the edge caching nothing and a 95 KB
/api/config; and a 10 second full-list status poll that
left finished jobs reaching the user ~11 seconds late.

These checks pin the fixes' shapes in the kernel template
and app.py. No Modal, no network, no generation.

Run:  modal-venv python scratch/check_speed_audit.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
APP = (ROOT / "platform" / "app.py").read_text()
KERNEL = (ROOT / "worker-kaggle" / "comfy_kernel_template.py").read_text()

failures = []


def check(name, cond):
    if cond:
        print(f"PASS {name}")
    else:
        failures.append(name)
        print(f"FAIL {name}")


# --- C1: wake retries + keep-warm ---------------------------
check("the wake retries on a 60s cadence while the last wake errored",
      "COMFY_TRIGGER_RETRY_SECONDS = 60" in APP
      and 'if meta.get("comfy:last_trigger_error"):' in APP
      and "interval = COMFY_TRIGGER_RETRY_SECONDS" in APP)
check("a successful wake clears the trigger error",
      'meta["comfy:last_trigger_error"] = ""' in APP)
check("the heartbeat answers the queued house job count",
      'return {"ok": True, "pending": pending}' in APP
      and 'other.get("provider") == "kaggle-comfy"' in APP)
check("the kernel reads the pending count off its heartbeat",
      'PENDING = {"count": 0, "at": 0.0}' in KERNEL
      and '(resp.json() or {}).get("pending")' in KERNEL)
check("the kernel holds its idle exit while jobs are pending",
      'if PENDING["count"] > 0' in KERNEL
      and 'and time.time() - PENDING["at"] < 180:' in KERNEL)

# --- C2: the render poll bound ------------------------------
check("the standard render bound is 7,200s, the mix bound stays 19,800s",
      "RENDER_POLL_TIMEOUT = 19800" in KERNEL
      and "RENDER_POLL_TIMEOUT_STANDARD = 7_200" in KERNEL)
check("run_workflow defaults to the standard bound",
      "timeout: float = RENDER_POLL_TIMEOUT_STANDARD" in KERNEL
      and "deadline = time.time() + timeout" in KERNEL)
check("only the mix path passes the long bound",
      'timeout=(RENDER_POLL_TIMEOUT if mode == "mix"' in KERNEL)

# --- C3: the stale-record reaper ----------------------------
check("the reaper exists and is throttled",
      "def sweep_stale_jobs() -> int:" in APP
      and "STALE_SWEEP_INTERVAL_SECONDS = 120" in APP)
check("the reaper's only rulebook is the mirror",
      "mirror_status(job)" in APP[APP.index("def sweep_stale_jobs"):APP.index("def mirror_status")])
check("the reaper rides job list reads and worker heartbeats",
      APP.count("sweep_stale_jobs()") >= 3)

# --- C4: generation timing stamps ---------------------------
check("mirror_status is a wrapper that stamps finished_at",
      "def _mirror_status_inner(job: dict) -> dict:" in APP
      and 'job["finished_at"] = _now()' in APP)
check("the mirror preamble stamps started_at for running jobs",
      'job["started_at"] = float(' in APP)
check("the comfy claim stamps started_at at the transition",
      'job["started_at"] = _now()' in APP)
check("the worker sighting stamps started_at",
      'job["started_at"] = _now()' in APP[APP.rindex("remote = resp.json()"):APP.rindex("remote = resp.json()") + 800])

# --- C5: edge caching + the config trim ---------------------
check("the edge cache middleware covers the audited public set",
      all(p in APP for p in (
          '"/": "public, max-age=60, stale-while-revalidate=300"',
          '"/api/config": "public, max-age=60, stale-while-revalidate=300"',
          '"/og-card.png": "public, max-age=86400'))
      and '"/gallery"' not in APP[APP.index("EDGE_CACHE_HEADERS"):APP.index("edge_cache_headers")])
check("a response that sets a cookie is never marked cacheable",
      '"set-cookie" not in response.headers' in APP)
check("the config ships size label overrides only",
      APP.count("pricing.image_size_label_overrides(") >= 2
      and "def image_size_label_overrides" in (ROOT / "platform" / "pricing.py").read_text())
check("the studio computes the mechanical size labels itself",
      "function imageSizeLabel(lane, s)" in APP
      and "o.textContent = imageSizeLabel(lane, s);" in APP)

# --- C6: the light status endpoint + the fast watcher -------
check("the status endpoint is registered before the job_id read",
      APP.index('@web.post("/api/jobs/status")')
      < APP.index('@web.get("/api/jobs/{job_id}")'))
check("the status answer carries status fields only",
      '"status": job["status"],' in APP
      and '"stage": job.get("stage"),' in APP)
check("the studio watcher polls statuses every 4 seconds",
      "setTimeout(pollJobStatuses, 4000)" in APP
      and "trackActiveJobs(r.jobs);" in APP
      and "await api('/api/jobs/status'" in APP)

print()
if failures:
    print(f"{len(failures)} FAILURES")
    sys.exit(1)
print("ALL SPEED AUDIT CHECKS PASSED")
