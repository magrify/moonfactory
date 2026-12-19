"""Lab coverage (logo-labs pass, 2026-12-19).

Jack: "all models need to be showing with the logos of that
lab/parent company. why didnt suno get a logo?" mfLabFor only
mapped the open_suno prefix to Suno, so the six other Suno
lanes (cover, extend, add vocals, add instrumental, mashup,
stems) resolved to no lab and rendered with no mark, and 29
catalog models resolved to no lab at all. This check pins the
fix against the served catalog itself:

- every model id in /api/config (video, image, audio)
  resolves through the page's own mfLabFor to a lab, zero
  nulls;
- every resolved lab has a logo file in the hashed map
  (MF_LOGO_FILES), so the row or tile can actually render it;
- the new labs ride the map: suno, sonilo, vidlab, skyreels,
  happyhorse, happywan, vidra, magi, higgsfield, longcat;
- the rails no longer filter uncensored models out of the
  model lists (visibility only; the 18+ ask at Generate is
  untouched).

Run:  mf-venv python scratch/check_lab_coverage.py
"""
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "platform"))

import app  # noqa: E402

failures = []


def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        failures.append(msg)


src = (ROOT / "platform" / "app.py").read_text()
check("picker_class !== 'uncensored'" not in src,
      "no visibility filter excludes uncensored models")

# The served catalog's ids, from the real ASGI app where it
# builds locally; where it cannot (the hashed-logos check's
# convention), the same lists /api/config is built from.
try:
    from fastapi.testclient import TestClient

    client = TestClient(app.api.local(),
                        raise_server_exceptions=False)
    cfg = client.get("/api/config").json()
    ids = ([m["id"] for m in cfg["models"]]
           + [m["id"] for m in cfg["image_models"]]
           + [m["id"] for m in cfg["audio_models"]])
    print("catalog ids from the served /api/config")
except Exception as e:  # noqa: BLE001
    print("ASGI app does not build here, using the config's "
          "own source lists:", type(e).__name__, str(e)[:120])
    import pricing
    ids = ([m["id"] for m in app.MODELS]
           + ["house"] + list(pricing.IMAGE_LANES)
           + [mid for mid, lane in pricing.AUDIO_LANES.items()
              if not lane.get("utility")])
check(len(ids) > 150, f"catalog carries {len(ids)} model ids")

# The page's own mfLabFor, lifted out of APP_HTML by brace
# matching and run in node against every catalog id.
html = app.APP_HTML
start = html.index("window.mfLabFor = function (id) {")
depth = 0
end = None
for i in range(html.index("{", start), len(html)):
    if html[i] == "{":
        depth += 1
    elif html[i] == "}":
        depth -= 1
        if depth == 0:
            end = i + 1
            break
fn_src = html[start:end]
map_m = re.search(r"window\.MF_LOGO_FILES = (\{[^}]*\})", html)
logo_files = json.loads(map_m.group(1)) if map_m else {}
check(bool(logo_files), "MF_LOGO_FILES is on the page")

probe = (
    "var window = {};\n" + fn_src + "\n"
    + "var ids = " + json.dumps(ids) + ";\n"
    + "var out = {};\n"
    + "ids.forEach(function (id) { out[id] = window.mfLabFor(id); });\n"
    + "console.log(JSON.stringify(out));\n")
with tempfile.NamedTemporaryFile(
        "w", suffix=".js", delete=False) as fh:
    fh.write(probe)
    probe_path = fh.name
proc = subprocess.run(["node", probe_path],
                      capture_output=True, text=True)
check(proc.returncode == 0,
      f"mfLabFor runs in node ({proc.stderr.strip()[:160]})")
labs = json.loads(proc.stdout) if proc.returncode == 0 else {}

nulls = sorted(i for i in ids if not labs.get(i))
check(not nulls,
      f"every catalog id resolves to a lab (nulls: {nulls})")
missing = sorted({lab for lab in labs.values()
                  if lab and lab not in logo_files})
check(not missing,
      f"every resolved lab has a hashed logo file ({missing})")
for lab in ("suno", "sonilo", "vidlab", "skyreels", "happyhorse",
            "happywan", "vidra", "magi", "higgsfield", "longcat"):
    check(lab in logo_files, f"MF_LOGO_FILES carries {lab}")
for mid, lab in (("suno_cover", "suno"), ("suno_stems", "suno"),
                 ("sonilo_sfx", "sonilo"),
                 ("seed_dubbing", "bytedance"),
                 ("vidlab15", "vidlab"), ("ugc_image1", "vidlab"),
                 ("skyreels_v4_fast", "skyreels"),
                 ("happyhorse", "happyhorse"),
                 ("happywan", "happywan"), ("vidra3", "vidra"),
                 ("magi2", "magi"), ("soul2", "higgsfield"),
                 ("longcat", "longcat"), ("stock", "moonfactory")):
    check(labs.get(mid) == lab, f"{mid} resolves to {lab}")

print("FAILURES:", len(failures))
sys.exit(1 if failures else 0)
