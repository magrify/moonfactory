"""Error surfacing checks (2026-11-28, Jack's site-wide fix).

The failures this pins against, both from Jack's phone on
2026-11-28:

- "Make image" on the Grok Imagine Image 2.0 lanes answered
  a raw "HTTP 500" printed under the button. The server half
  of that failure: commit 99edadc (the atomic free-slot
  reservation pass, 2026-11-27) wrapped the image shelf
  path's post-submit free counter in `if not free_reserved:`
  and added a `free_reserved` read to the submit failure
  handler, but bound the variable only inside the free lane
  branch, so every paid shelf image create died with an
  UnboundLocalError AFTER the balance debit and the provider
  submit (Modal log, POST /api/images -> 500, app.py line
  18541 in create_image_core). The client half: api() threw
  `body.detail || ('HTTP ' + r.status)`, and a 500's body
  carries no detail, so the page printed the bare status.
- "Improve my prompt" printed the browser's own "Load
  failed" the same way: a rejected fetch's TypeError message
  went straight into the page through `msg(..., e.message)`.

Pinned here:

- the image shelf branch binds free_reserved at branch
  level (beside served_free), before the free lane branch,
  so both post-submit reads are bound for every lane;
- an unhandled server error answers with the plain-words
  JSON detail, never the framework's bare text;
- the studio client carries the one shared error voice:
  api() throws only plain sentences (offline on a rejected
  fetch, httpErrText on a bad status), every raw upload
  fetch builds its error through httpErrText (the photo and
  the editclone site each on their own, and the Clip and
  four template picks through the one shared upload helper
  they collapsed into on 2026-12-16, which is why this
  counts sites by name and no longer by a bare total), no
  'HTTP ' + status construction survives anywhere, and no
  caught error's .message is read anywhere except inside
  errText itself and the exact answered-death comparisons
  that never print it;
- errText and httpErrText, extracted from the source and
  run in node, map the exact raw shapes Jack saw to the
  plain sentences and pass the app's own server messages
  through untouched.
"""

import re
import subprocess
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "platform" / "app.py"
TEXT = SRC.read_text()

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)


# -- the server half: free_reserved is bound for every lane --

core_at = TEXT.index("def create_image_core")
core = TEXT[core_at:TEXT.index("def ", core_at + 100)]
shelf = core[core.index('free_lane = bool(lane.get("free"))'):]
shelf = shelf[:shelf.index("if free_lane:")]
check("free_reserved = False" in shelf,
      "the image shelf branch no longer binds free_reserved "
      "before the free lane branch: a paid lane's create "
      "reaches the post-submit reads unbound and 500s after "
      "the charge (the 2026-11-28 Make image failure)")
check("if not free_reserved:" in core
      and "count_generation(user, free_job=served_free)" in core,
      "the shelf path's post-submit free counter changed "
      "shape; re-pin what guards it")

# -- the server half: unhandled errors answer in plain words --

check("@web.exception_handler(Exception)" in TEXT
      and "something went wrong on our side." in TEXT
      and "Try again in a moment." in TEXT,
      "the plain-words 500 handler is gone: an unhandled "
      "error would answer with the framework's bare "
      "'Internal Server Error' text again")

# -- the client half: one shared error voice --

check("'HTTP ' +" not in TEXT and '"HTTP " +' not in TEXT,
      "a raw 'HTTP ' + status construction survives in the "
      "client: a bare status can print into the page again")
check("throw new Error(ERR_OFFLINE)" in TEXT,
      "api() no longer turns a rejected fetch into the "
      "plain offline sentence")
check("const err = new Error(httpErrText(r.status, body));" in TEXT
      and "err.status = r.status;" in TEXT
      and "throw err;" in TEXT,
      "api() no longer builds its bad-status error through "
      "httpErrText")
# Every raw upload fetch, named. The five Clip and template
# sites this once counted are one shared helper now, so a
# bare total would read a consolidation as a lost error
# voice and would never notice a new site that skipped it.
# Instead the upload routes a raw fetch may name are exactly
# these, each site's own block builds its bad-status error
# through httpErrText, and the five picks all reach the
# shared helper and no other upload path.
check(sorted(re.findall(r"fetch\('([^']*upload[^']*)'", TEXT))
      == ["/api/clips/upload", "/api/editclone/upload",
          "/api/templates/upload"],
      "a raw upload fetch appeared or moved: re-pin which "
      "site it is and that its error goes through httpErrText")
for start, end, routes, site in (
        ("$('photo-file').addEventListener('change'",
         "\n$('photo-remove')", ("fetch('/api/me/photo'",), "photo"),
        ("async function mfSendUpload(slot, file, attempt) {",
         "\nfunction mfUploadRefused",
         ("fetch('/api/clips/upload', opts)",
          "fetch('/api/templates/upload', opts)"),
         "shared Clip and template upload"),
        ("async function ecUploadCloneFile(file, fileKey, digest) {",
         "\nasync function ecIngestCloneUpload",
         ("fetch('/api/editclone/upload'",), "editclone upload")):
    at = TEXT.index(start)
    block = TEXT[at:TEXT.index(end, at)]
    check(all(r in block for r in routes)
          and "if (!r.ok)" in block
          and block.count("httpErrText(r.status, q)") == 1,
          f"the {site} site no longer builds its error "
          "through httpErrText")
    if site.startswith("shared"):
        # The mend reads the status beside the plain detail,
        # so the helper must keep carrying it, the api() shape.
        check("const err = new Error(httpErrText(r.status, q));" in block
              and "err.status = r.status;" in block
              and "throw err;" in block,
              "the shared upload helper dropped the status its "
              "answered-death check reads")
check(re.findall(r"mfPickedUpload\('(\w+)',", TEXT)
      == ["clip", "captions", "presenter", "showcase3d",
          "laptopreveal"],
      "a Clip or template pick left the shared upload helper, "
      "or a sixth one joined it unpinned")
check(TEXT.count("httpErrText(r.status, q)") == 3,
      "the raw fetch error sites are no longer the three "
      "named above")

# No caught error's .message prints outside errText itself.
errtext_at = TEXT.index("function errText(e) {")
errtext_end = TEXT.index("\n}", errtext_at)
outside = TEXT[:errtext_at] + TEXT[errtext_end:]
# mfDeadUpload compares the two answered details the Clip,
# Clone, and template facts answer, each beside its exact
# status. It never prints the message. Those exact
# comparisons, and the Clip changed link one below, are
# the only reads outside errText.
dead_at = TEXT.index("function mfDeadUpload(slot, e) {")
dead = TEXT[dead_at:TEXT.index("\n}", dead_at)]
check(dead.count("e.message") == 2
      and "slot === 'clip' || slot === 'clone'" in dead
      and "e.status === 404 && e.message === 'unknown upload'" in dead
      and "e.status === 422" in dead
      and "e.message === 'that upload could not be found'" in dead
      and "msg(" not in dead and "alert(" not in dead,
      "mfDeadUpload is no longer the two exact answered-death "
      "comparisons, so its .message reads are not excused")
outside = outside.replace(dead, "", 1)
# clipChangedLink is the same shape for the one answered
# Clip link change, its exact status and detail, printed
# nowhere.
changed_at = TEXT.index("function clipChangedLink(e) {")
changed = TEXT[changed_at:TEXT.index("\n}", changed_at)]
check(changed.count("e.message") == 1
      and "e.status === 409" in changed
      and ("e.message === 'that video changed length. "
           "Check the new price and try again.'") in changed
      and "msg(" not in changed and "alert(" not in changed,
      "clipChangedLink is no longer the one exact answered "
      "comparison, so its .message read is not excused")
outside = outside.replace(changed, "", 1)
check("e.message" not in outside and "err.message" not in outside,
      "a caught error's .message is printed outside errText "
      "somewhere: a raw browser error (Load failed) can "
      "reach the page again")

# -- behavior: run the real helpers in node --

helpers = TEXT[TEXT.index("const ERR_OFFLINE"):errtext_end + 2]
driver = helpers + """
const cases = [
  [errText(new TypeError('Load failed')),
   'That did not go through. Check your connection and try again.'],
  [errText(new TypeError('Failed to fetch')),
   'That did not go through. Check your connection and try again.'],
  [errText(new Error('HTTP 500')),
   'Something went wrong on our side. Try again in a moment.'],
  [errText(new Error('your balance is too low for this image. Top up first')),
   'your balance is too low for this image. Top up first'],
  [errText(new Error('')), 'That did not go through. Try again.'],
  [httpErrText(500, {detail: 'Internal Server Error'}),
   'Something went wrong on our side. Try again in a moment.'],
  [httpErrText(402, {detail: 'top up first'}), 'top up first'],
  [httpErrText(422, {detail: [{loc: ['body']}]}),
   'That did not go through. Try again.'],
  [httpErrText(404, {}), 'That did not go through. Try again.'],
];
let bad = 0;
for (const [got, want] of cases) {
  if (got !== want) { bad++; console.log('MISMATCH', JSON.stringify(got), '!=', JSON.stringify(want)); }
}
process.exit(bad ? 1 : 0);
"""
proc = subprocess.run(["node", "-e", driver],
                      capture_output=True, text=True, timeout=60)
check(proc.returncode == 0,
      "errText/httpErrText behavior drifted from the plain "
      f"sentences: {proc.stdout.strip()} {proc.stderr.strip()}")

if failures:
    print("check_error_surfacing: FAIL")
    for f in failures:
        print(" -", f)
    sys.exit(1)
print("check_error_surfacing: PASS")
