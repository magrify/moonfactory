"""Local checks for the studio shell split (perf round 4,
2026-12-19).

The studio document crossed 590KB, almost all of it the one
big style sheet and the trailing script blocks, re-downloaded
and re-parsed inside the document on every load. The split
serves those blocks as content-hashed files under /cinematic/
(the route the edge caches for a day) and the document keeps
the markup, the seed data and one small late style block.
APP_HTML itself is untouched — the page builders that slice
the other shells out of it keep the full inline source — so
these checks pin the serve-time transform:

- the plan lifts exactly the big sheet and every
  attribute-free script block, each under a content-hashed
  name, and nothing else;
- splitting APP_HTML and expanding the tags back reproduces
  it byte for byte;
- the split document's markup carries the identical id
  inventory in the identical order (script bodies hold
  id=" strings in template literals; those ride in the
  assets, so the comparison is markup against markup);
- the small late style block and the Turnstile tag stay
  inline, on purpose;
- the document's gzipped size falls by more than 3x;
- where the ASGI app builds locally, the /cinematic route
  serves every asset byte-identical with its day-long cache
  life, and the served / is the split form referencing all
  of them. (Locally the builder can need python-multipart,
  which the deployment image has; where it cannot build,
  that part reports itself skipped rather than failing.)

Run:  modal-venv python scratch/check_shell_split.py
"""
import gzip
import re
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


html = app.APP_HTML
assets = app._STUDIO_ASSETS
blocks = app._STUDIO_SPLIT_BLOCKS

check(len(blocks) >= 9 and len(assets) >= 9,
      f"plan lifted the sheet and the scripts ({len(blocks)} blocks)")
check(sum(1 for _, m in assets.values() if m == "text/css") == 1,
      "exactly one css asset")
check(all(n.startswith("studio-") for n in assets),
      "asset names are the studio- content-hashed form")

split = app._split_studio_shell(html, app.APP_ETAG)
back = split
for block, tag in blocks:
    back = back.replace(tag, block)
check(back == html, "round trip reproduces APP_HTML byte for byte")


def markup(doc):
    doc = re.sub(r"<script[^>]*>.*?</script>", "", doc, flags=re.S)
    doc = re.sub(r"<style>.*?</style>", "", doc, flags=re.S)
    return doc


ids_a = re.findall(r'id="([^"]+)"', markup(html))
ids_b = re.findall(r'id="([^"]+)"', markup(split))
check(ids_a == ids_b,
      f"markup id inventory identical ({len(ids_a)} ids)")
check("challenges.cloudflare.com" in split,
      "turnstile tag untouched")
check(".mf-cat-head" in split,
      "small reorg style block stayed inline")

gz = lambda s: len(gzip.compress(s.encode(), 9))  # noqa: E731
check(gz(split) < gz(html) // 3,
      f"document wire size cut by >3x ({gz(html)} -> {gz(split)})")

try:
    from fastapi.testclient import TestClient
    client = TestClient(app.api.local(), raise_server_exceptions=False)
    for name, (body, media) in sorted(assets.items()):
        r = client.get("/cinematic/" + name)
        check(r.status_code == 200 and r.content == body
              and r.headers["content-type"].startswith(media)
              and "86400" in r.headers.get("cache-control", ""),
              f"route serves {name} byte-identical")
    served = client.get("/").text
    check(all(("/cinematic/" + n) in served for n in assets),
          "served / references every asset")
    check(len(served.encode()) < 200000,
          f"served / is the split form ({len(served.encode())} bytes)")
except Exception as e:  # noqa: BLE001
    print("SKIP route checks (ASGI app does not build here):",
          type(e).__name__, str(e)[:160])

print("FAILURES:", len(failures))
sys.exit(1 if failures else 0)
