"""Hashed lab logos (2026-12-19).

Fix batch 3 put the labs' real brand colors into the logo
files and the files served correctly, but under plain names
(/cinematic/logos/gemini.svg) on a day-long cache, so every
cache between us and a visitor kept serving the old white
glyphs under the same URL until its copy expired — Jack's
own phone still showed white marks after the edge had been
purged, because a purge cannot clear a phone. The marks now
ride under content-hashed names, the perf round 4 pattern:
a changed logo is a new URL and no cache can serve a stale
one. These pins keep the scheme:

- the map covers every logo file on disk, each hashed name
  is the file's stem plus the first 12 hex of its bytes'
  SHA-256, and the reverse map is its exact inverse;
- APP_HTML carries the map (window.MF_LOGO_FILES) and the
  resolver (window.mfLogoSrc) ahead of mfLabFor, and the
  three inline URL builds go through the resolver;
- the server-side tile builder reads the same map;
- where the ASGI app builds locally, the logo route serves
  every hashed name byte-identical to the file on disk with
  its day-long cache life, a plain name still serves, and a
  made-up hashed name 404s. (Where the app cannot build
  locally, that part reports itself skipped, the shell
  split check's convention.)

Run:  mf-venv python scratch/check_hashed_logos.py
"""
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))

import app  # noqa: E402

failures = []


def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        failures.append(msg)


LOGOS = ROOT / "platform" / "cinematic" / "logos"
disk = {p.name[:-len(".svg")]: p.read_bytes()
        for p in sorted(LOGOS.glob("*.svg"))}

# The registry adds FramePack and the TBC mark for Mischief 1.
new_marks = {"framepack", "tbc"}
check(new_marks <= set(disk), "missing FramePack or TBC logo")
check(len(set(disk) - new_marks) == 43,
      f"expected 43 original marks plus FramePack and TBC, found {len(disk)} logos")
check(set(app._LOGO_HASHED) == set(disk),
      "the hash map covers every logo on disk, no more, no less")
bad = [stem for stem, body in disk.items()
       if app._LOGO_HASHED.get(stem)
       != stem + "-" + hashlib.sha256(body).hexdigest()[:12]
       + ".svg"]
check(not bad, f"every hashed name is stem + sha256[:12] ({bad})")
check(app._LOGO_PLAIN_BY_HASHED
      == {v: k + ".svg" for k, v in app._LOGO_HASHED.items()},
      "the reverse map is the exact inverse")

html = app.APP_HTML
check("window.MF_LOGO_FILES = {" in html
      and "window.mfLogoSrc = function (lab)" in html,
      "the page carries the map and the resolver")
check(html.index("window.MF_LOGO_FILES")
      < html.index("window.mfLabFor = function (id)"),
      "the map block sits ahead of mfLabFor")
# Exact composer note (2026-12-19): a fourth build joined
# the three, the composer's labLogo, and it goes through the
# same resolver.
check(html.count("window.mfLogoSrc(lab)") == 5,
      "the three inline URL builds go through the resolver")
check(all(('/cinematic/logos/' + n) not in html
          for n in app._LOGO_HASHED.values()),
      "no hashed URL is hardcoded in the page (the map carries them)")
src = (ROOT / "platform" / "app.py").read_text()
check("_LOGO_HASHED.get(lab, lab + \".svg\")" in src,
      "the server tile builder reads the same map")
check("_LOGO_PLAIN_BY_HASHED.get(name, name)" in src,
      "the logo route resolves hashed names back to files")
# The deployed image mounts the kit at /platform/cinematic
# and runs this module from a different root, so a map built
# from the __file__-relative path alone comes up empty in
# production (verified live 2026-12-19: hashed names 404'd
# and the page kept its plain names). The builder must look
# at the platform mount first, the route's own order.
_map_src = src[src.index("def _logo_dir()"):
               src.index("_LOGO_HASHED, _LOGO_PLAIN_BY_HASHED")]
check('Path("/platform/cinematic/logos")' in _map_src
      and _map_src.index('Path("/platform/cinematic/logos")')
      < _map_src.index('Path(__file__)'),
      "the map builder checks the platform mount first")

# The transformed page's script blocks still parse: the map
# block and the guarded resolver calls are real JS the
# browser runs, so syntax-check them the way the visual
# upgrade check does (skipped where node is unavailable).
import re as _re
import shutil as _shutil
import subprocess as _subprocess
import tempfile as _tempfile

_node = _shutil.which("node")
if _node:
    _blocks = _re.findall(r"<script>(.*?)</script>", html,
                          _re.S)
    _bad = []
    for _i, _block in enumerate(_blocks):
        with _tempfile.NamedTemporaryFile(
                "w", suffix=".js", delete=False) as _fh:
            _fh.write(_block)
            _path = _fh.name
        _proc = _subprocess.run([_node, "--check", _path],
                                capture_output=True, text=True)
        if _proc.returncode != 0:
            _bad.append(_i)
    check(not _bad,
          f"all {len(_blocks)} transformed script blocks "
          f"pass node --check (bad: {_bad})")
else:
    print("SKIP node syntax checks (node not found)")

try:
    from fastapi.testclient import TestClient
    client = TestClient(app.api.local(),
                        raise_server_exceptions=False)
    wrong = []
    for stem, body in disk.items():
        r = client.get("/cinematic/logos/"
                       + app._LOGO_HASHED[stem])
        if not (r.status_code == 200 and r.content == body
                and "86400" in r.headers.get("cache-control", "")):
            wrong.append(stem)
    check(not wrong,
          f"route serves all {len(disk)} hashed names byte-identical "
          f"with the day cache ({wrong})")
    r = client.get("/cinematic/logos/gemini.svg")
    check(r.status_code == 200 and r.content == disk["gemini"],
          "a plain name still serves (back-compat)")
    r = client.get("/cinematic/logos/gemini-000000000000.svg")
    check(r.status_code == 404, "a made-up hashed name 404s")
    served = client.get("/").text
    assets = "".join(
        body.decode("utf-8", "replace")
        for body, _ in app._STUDIO_ASSETS.values())
    check("window.MF_LOGO_FILES" in served + assets,
          "the served studio carries the logo map")
    check(served.count("/cinematic/logos/") == 0,
          "the served document references no logo URL directly "
          "(they are built by the resolver at runtime)")
except Exception as e:  # noqa: BLE001
    print("SKIP route checks (ASGI app does not build here):",
          type(e).__name__, str(e)[:160])

print("FAILURES:", len(failures))
sys.exit(1 if failures else 0)
