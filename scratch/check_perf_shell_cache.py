"""Perf fix pins (2026-12-18): the studio page must never
compute its gallery seed inside the request, and the
gallery serve path must not pay a serial store round
trip per item.

Measured live before this fix: GET / time to first byte
32 to 68 seconds on slow-store loads, /api/gallery 46
to 48 seconds on every call (three serial round trips
per item: job, legal hold, owner). These pins keep the
structure that fixed both: the seeded shell behind a
stale-while-revalidate cache with a time-boxed cold
path, and the visibility re-check reading its records
in batches while applying gallery_visible's unchanged
rules.
"""
import pathlib
import re
import sys

SRC = pathlib.Path(__file__).resolve().parents[1].joinpath(
    "platform", "app.py").read_text()
FAILURES = []


def check(cond, msg):
    if cond:
        print("ok -", msg)
    else:
        FAILURES.append(msg)
        print("FAIL -", msg)


def func_src(name):
    m = re.search(r"\n    def " + name + r"\(.*?(?=\n    def |\n    @web|\Z)",
                  SRC, re.S)
    return m.group(0) if m else ""


# -- the shell cache --------------------------------------
check("def _studio_shell_cached(" in SRC
      and "def _studio_shell_kick(" in SRC,
      "the seeded shell is served through the shell cache")
check("_studio_shell_cached(\n                html_text, etag)"
      in SRC or "_studio_shell_cached(" in func_src("_shell_page"),
      "_shell_page routes the studio shell through the cache")
check("STUDIO_SHELL_CACHE_SECONDS = 45" in SRC
      and "STUDIO_SHELL_COLD_WAIT_SECONDS = 2.0" in SRC,
      "the cache window and the cold wait cap are pinned")
kick = func_src("_studio_shell_kick")
check("_seeded_studio_shell(" in kick
      and "threading.Thread" in kick,
      "the seed recomputes on a background thread, "
      "never inside a request")
cached = func_src("_studio_shell_cached")
check("thread.join(STUDIO_SHELL_COLD_WAIT_SECONDS)" in cached
      and "return fallback_html, fallback_etag" in cached,
      "a cold container time-boxes the first seed and "
      "falls back to the plain shell")
check(">= STUDIO_SHELL_CACHE_SECONDS:" in cached
      and "_studio_shell_kick()" in cached,
      "a stale shell serves while the refresh runs "
      "(stale-while-revalidate)")

# -- the seed transform itself is untouched ----------------
seed = func_src("_seeded_studio_shell")
check("gallery_visible(job)" in seed,
      "the seed still applies the plain visibility verdict")

# -- the batched gallery re-check ---------------------------
gv = func_src("gallery_visible")
check("hold_active=None" in gv
      and "if hold_active is None:" in gv
      and "legal_hold_active(job.get(\"id\") or \"\")" in gv,
      "gallery_visible takes a prefetched hold verdict "
      "and reads the store exactly as before without one")
items = func_src("_gallery_visible_items")
# The jobs and holds batches are submitted to a thread
# pool by reference (pool.submit(_dict_get_many, ...)),
# so the pin counts mentions, not call sites (perf fix
# follow-up, 2026-12-18).
check(items.count("_dict_get_many") >= 3,
      "the re-check batch-fetches jobs, holds and owners")
check("jobs.get(" not in items and "users.get(" not in items
      and "legal_holds.get(" not in items,
      "the re-check makes no serial per-item store reads")
check("hold_active=" in items and "gallery_visible(" in items,
      "the re-check passes prefetched verdicts into "
      "gallery_visible")

print()
if FAILURES:
    print(f"{len(FAILURES)} FAILURES")
    sys.exit(1)
print("all perf shell cache checks passed")
