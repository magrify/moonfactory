"""Local checks for the composer's Studio library picker
(fix, 2026-12-22).

Rule: the Add media sheet's Studio library row must open
the signed in user's own Moonfactory library — the finished
jobs behind GET /api/jobs, the same owner scoped list the
Library page reads — and picking one must land it as the
selected frame media for the slot being filled (Start, End,
or a reference role), with a data URL the create body can
carry, exactly like a file picked from this device.

The defect this pins: studioLibrary used to list only
libraryFiles, the files added from this device in the
current session, so generated library media never appeared
and the button looked dead.

No Modal calls, no network: the endpoint's existence is
pinned in source, and the sheet, the job filtering, the
pick, and the landing run in node against the real composer
functions extracted from app.py, with fixture jobs and
stubbed data providers (the pattern check_library_recent
uses).

Run:  modal-venv python scratch/check_studio_library_picker.py
"""
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
SRC = (ROOT / "platform" / "app.py").read_text()

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)
    return cond


# ---------------------------------------------------------------
# Source pins: the row, the wiring, the endpoint.
# ---------------------------------------------------------------
check("btn('assets', ic('shelf') + 'Studio library', 'row')" in SRC,
      "the Add media sheet lost its Studio library row")
check("case 'assets': studioLibrary(); break;" in SRC,
      "the Studio library row no longer opens the sheet")
check("case 'libjob':" in SRC and "pickStudioJob(j)" in SRC,
      "the libjob pick action is not wired in mfxAction")
check("mfxAction(...t.action.split(':'))" in SRC,
      "the delegated click dispatch into mfxAction is gone")
# The 2026-12-22 real-browser regression pins: the pick's
# role resolution and the generic sheet's filter must be
# the one compatibility rule (studioRoleFor, built on
# matchesKind), never a kind-equality search that leaves
# listed rows unpickable on lanes without a matching role.
check("function studioRoleFor(kind, name)" in SRC,
      "studioRoleFor (the shared pick compatibility rule) is gone")
check("const role = pickRole || studioRoleFor(kind, studioJobName(j));"
      in SRC,
      "pickStudioJob no longer resolves its role via studioRoleFor")
check("jobs = jobs.filter(j => studioRoleFor(studioJobKind(j),"
      in SRC,
      "the generic sheet no longer filters its list via studioRoleFor")
check("await api('/api/jobs')" in SRC,
      "studioLibrary does not read the user's jobs from /api/jobs")
check('@web.get("/api/jobs")' in SRC and "def list_jobs_core" in SRC,
      "the owner scoped /api/jobs list behind the Library page is gone")
check("def list_jobs(" in SRC and "require_user" in SRC,
      "/api/jobs no longer requires the signed in user")


def extract_fn(name):
    """Brace-match one top level JS function out of the
    composer source."""
    marker = "function " + name + "("
    at = SRC.find(marker)
    if at < 0:
        return ""
    if SRC[max(0, at - 6):at] == "async ":
        at -= 6
    start = SRC.find("{", at)
    depth = 0
    for i in range(start, len(SRC)):
        c = SRC[i]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return SRC[at:i + 1]
    return ""


def extract_line(marker):
    at = SRC.find(marker)
    if at < 0:
        return ""
    end = SRC.find("\n", at)
    return SRC[at:end]


FNS = ["token", "roleKind", "allItems", "currentItems",
       "addItem", "matchesKind", "studioJobKind", "studioJobName",
       "studioRoleFor", "studioLibrary", "loadStudioJobs",
       "pickStudioJob", "b64Of"]
def extract_stmt(marker):
    at = SRC.find(marker)
    if at < 0:
        return ""
    end = SRC.find(";\n", at)
    return SRC[at:end + 1] if end >= 0 else ""


parts = [extract_line("const btn = (a, t"), extract_stmt("const esc =")]
for name in FNS:
    src = extract_fn(name)
    check(bool(src), "could not extract JS function " + name)
    parts.append(src)
JS = "\n".join(parts)

HARNESS = r"""
// ---- stubs: data providers and DOM seams only ----
const ic = () => '';
let sheet = { open: false, title: '', html: '' };
function $(q) {
  if (q === '#sheet') return { get open() { return sheet.open; } };
  if (q === '#sheetTitle') return { get textContent() { return sheet.title; } };
  return null;
}
function openSheet(title, html) {
  sheet.title = title; sheet.html = html; sheet.open = true;
}
function closeSheet() { sheet.open = false; }
let toasts = [], draws = 0;
function toast(t) { toasts.push(t); }
function draw() { draws++; }
let s = { start: null, end: null, files: [], values: {}, raw: {} };
let pickRole = '';
let libraryFiles = [];
let studioJobs = [];
let studioSheetSeq = 0;
function roles() {
  // The default lane's real role shape (Seedance 2.5 in
  // the served config: Start/End/Reference are image
  // roles, Audio is an audio role, and there is NO video
  // role — ref_caps.videos is 0). The 2026-12-22 browser
  // failure lived exactly here: a stub with a Video role
  // hid it.
  return [
    { name: 'Start', kind: 'image', max: 1 },
    { name: 'End', kind: 'image', max: 1 },
    { name: 'Reference', kind: 'image', max: 4, plural: 'images' },
    { name: 'Audio', kind: 'audio', max: 10, plural: 'audios' },
  ];
}
function entry() { return {}; }
const FIXTURE = { jobs: [
  { id: 'jobvid1', kind: 'seedance', status: 'done',
    model: 'Seedance 2.5', prompt: 'waves on a beach' },
  { id: 'jobimg1', kind: 'image', status: 'done',
    model: 'First frame', prompt: 'a red barn at dawn' },
  { id: 'jobaud1', kind: 'audio', status: 'done',
    model: 'ElevenLabs v3', prompt: 'a calm narrator' },
  { id: 'jobrun1', kind: 'image', status: 'running',
    model: 'First frame', prompt: 'not ready yet' },
], total_videos: 1, total_images: 2 };
async function api(path) {
  if (path === '/api/jobs') return FIXTURE;
  throw new Error('nope');
}
async function fetch(url) {
  return { ok: true, blob: async () => ({ fake: url }) };
}
class FileReader {
  readAsDataURL(blob) {
    this.result = 'data:image/png;base64,QUJD';
    queueMicrotask(() => this.onload && this.onload());
  }
}
// ---- the journey ----
const fails = [];
const ok = (c, m) => { if (!c) fails.push(m); };
const flush = async () => {
  for (let i = 0; i < 8; i++) await new Promise(r => setImmediate(r));
};
(async () => {
  // Open the sheet for the Start frame slot, as the Add
  // media sheet's Studio library row does (case 'assets').
  pickRole = 'Start';
  studioLibrary();
  ok(sheet.open && sheet.title === 'Studio library',
     'sheet did not open as Studio library');
  ok(sheet.html.includes('Loading your library'),
     'sheet did not show its loading state');
  await flush();
  // The finished image job is offered; the video job is
  // filtered out by the Start slot's kind, and the still
  // running image job is filtered out by its status.
  ok(sheet.html.includes('libjob:'), 'no library job row rendered');
  ok(sheet.html.includes('a red barn at dawn'),
     'the finished image job is not listed');
  ok(!sheet.html.includes('waves on a beach'),
     'a video job was offered for an image frame slot');
  ok(!sheet.html.includes('not ready yet'),
     'an unfinished job was offered');
  ok(studioJobs.length === 1 && studioJobs[0].id === 'jobimg1',
     'studioJobs does not hold exactly the fitting done job');
  // Pick it, as the libjob action does.
  await pickStudioJob(studioJobs[0]);
  await flush();
  ok(s.start && s.start.role === 'Start',
     'the pick did not land as the Start frame');
  ok(s.start && s.start.url === '/api/jobs/jobimg1/file',
     'the landed item does not point at the job file');
  ok(s.start && b64Of(s.start) === 'QUJD',
     'the landed item carries no submittable image data');
  ok(!sheet.open, 'the sheet stayed open after the pick');
  // The same pick fills the End slot when that is the role.
  s = { start: null, end: null, files: [], values: {}, raw: {} };
  pickRole = 'End';
  studioLibrary();
  await flush();
  await pickStudioJob(studioJobs[0]);
  await flush();
  ok(s.end && s.end.role === 'End' && !s.start,
     'the pick did not land as the End frame');
  // Journey B — the generic Add media entry (no preset
  // role), the path the real browser click-through took
  // on 2026-12-22. On the default lane's role shape the
  // finished video fits no slot: it must not be listed as
  // a pickable row at all (on the old code it was listed,
  // and its pick only toasted and died). The image and
  // audio jobs are listed, and picking each through the
  // rendered row's own data-action index lands it in its
  // slot.
  s = { start: null, end: null, files: [], values: {}, raw: {} };
  pickRole = '';
  studioLibrary();
  await flush();
  ok(!sheet.html.includes('waves on a beach'),
     'generic sheet lists a video no slot on this lane can take');
  ok(sheet.html.includes('a red barn at dawn')
     && sheet.html.includes('a calm narrator'),
     'generic sheet lost a pickable image or audio job');
  ok(studioJobs.length === 2
     && studioJobs.every(j => j.kind !== 'seedance'),
     'studioJobs holds an unpickable job in the generic sheet');
  const rowFor = txt => {
    const m = sheet.html.match(
      new RegExp('data-action="libjob:(\\d+)"[^>]*>(?:(?!</button>).)*'
        + txt.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')));
    return m ? Number(m[1]) : -1;
  };
  const imgK = rowFor('a red barn at dawn');
  ok(imgK >= 0 && studioJobs[imgK] && studioJobs[imgK].id === 'jobimg1',
     'the rendered image row does not map to the image job');
  await pickStudioJob(studioJobs[imgK]);
  await flush();
  ok(s.start && s.start.role === 'Start',
     'generic pick of the image job did not land as Start');
  ok(!sheet.open, 'the sheet stayed open after the generic image pick');
  s = { start: null, end: null, files: [], values: {}, raw: {} };
  studioLibrary();
  await flush();
  const audK = rowFor('a calm narrator');
  ok(audK >= 0 && studioJobs[audK] && studioJobs[audK].id === 'jobaud1',
     'the rendered audio row does not map to the audio job');
  await pickStudioJob(studioJobs[audK]);
  await flush();
  ok(s.files.length === 1 && s.files[0].role === 'Audio',
     'generic pick of the audio job did not land in the Audio role');
  ok(!sheet.open, 'the sheet stayed open after the generic audio pick');
  if (fails.length) {
    console.log('JOURNEY FAIL\n' + fails.join('\n'));
    process.exit(1);
  }
  console.log('JOURNEY PASS');
})().catch(e => { console.log('JOURNEY ERROR ' + e.stack); process.exit(1); });
"""

with tempfile.NamedTemporaryFile(
        "w", suffix=".mjs", delete=False) as fh:
    fh.write(JS + "\n" + HARNESS)
    path = fh.name
run = subprocess.run(["node", path], capture_output=True, text=True,
                     timeout=120)
out = run.stdout + run.stderr
check("JOURNEY PASS" in out,
      "node journey failed:\n" + out.strip()[-3000:])

if failures:
    print("FAILURES:", len(failures))
    for f in failures:
        print(" -", f)
    sys.exit(1)
print("ALL CHECKS PASSED")
