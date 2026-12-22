"""Video character gate (Jack, 2026-12-19).

Characters surfaced in the ported composer only on the
Image side: the strip carried a Character chip there and
the settings Cast group was gated by the lane's reference
capability, while Video had no chip at all and its Cast
group showed on every lane. Jack's rule: the Character
chip and the working character_id path in Video appear
and function on exactly the video lanes whose capabilities
accept references/characters, and stay absent on lanes
that take neither — the same basis the Image side uses.

The gate's single source of truth is the server's own
character_references_allowed (image reference room, minus
the text/image-only lanes and the lanes whose references
never carry a character). These pins keep the surfaces
aligned with it:

- /api/config carries the verdict per video model as
  "characters", computed by character_references_allowed;
- the verdicts themselves for the lanes that decide the
  edges: reference lanes in, prompt-only lanes out, the
  motion lanes out (video references only), the house
  Wan 2.2 lane out (no reference room), and Veo 3.1 Lite
  out despite its image caps, because its references
  never carry a character;
- the composer entry build reads the flag, videoCharOk
  prefers it and falls back to the image reference cap
  for an older cached config;
- the strip's Video branch renders the Character chip
  only under videoCharOk, opening the same editor tab
  the Image chip opens;
- videoGroups adds the Cast group only under the same
  gate, and videoBody still rides character_id and the
  picked element ids through charFields with no scrub
  stripping them (fireCreate's video scrub touches lane,
  speech and captions only).

Run:  mf-venv python scratch/check_video_character_gate.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))

import app  # noqa: E402

failures = []


def check(ok, label):
    print(("PASS " if ok else "FAIL ") + label)
    if not ok:
        failures.append(label)


src = (ROOT / "platform" / "app.py").read_text()

# The config carries the server verdict per video model.
check('"characters": character_references_allowed(' in src,
      "config entry carries the characters verdict")
check("characters: m.characters != null ? !!m.characters : null,"
      in src, "composer entry build reads the flag")

# The verdicts on the lanes that decide the edges.
for pid, want in (
        ("seedance", True), ("seedance2", True),
        ("kling4", True), ("happywan", True),
        ("pixverse_v7", True), ("veo3", True),
        ("grok", False), ("hailuo23", False),
        ("wan_motion", False), ("kling3_motion", False),
        ("omni11", False), ("wan2.2", False),
        ("veo3_lite", False)):
    check(app.character_references_allowed(pid) is want,
          "character_references_allowed(%s) is %s" % (pid, want))
check(app.ref_caps_for("veo3_lite")[0] > 0,
      "veo3_lite keeps image caps (the exclusion, not the "
      "caps, is what closes its character gate)")

# The client gate and its two surfaces.
check("function videoCharOk(x) {" in src,
      "videoCharOk gate exists")
check("if (x.characters != null) return !!x.characters;" in src,
      "gate prefers the config verdict")
check("return !!(x.refCaps && x.refCaps.images > 0);" in src,
      "gate falls back to the image reference cap")
check("if (videoCharOk(x))\n"
      "      charChip = btn('edit:Characters', ic('person') + 'Characters'"
      in src, "strip renders the Video Characters chip under the gate")
check("const at = segs.findIndex(e2 => e2.role === 'Reference');\n"
      "    if (at >= 0) segs.splice(at, 0, { role: 'Characters', html: charChip });"
      in src, "strip rides the Characters chip ahead of Refs")
check("if (videoCharOk(x)) g.Characters = characterFields();" in src,
      "video settings Characters group under the same gate")

# The payload path stays whole: charFields rides the id
# and the picked elements into the video body, and the
# create scrub never strips them.
check("body.character_id = s.charId;" in src
      and "body.character_element_ids = s.elems.slice();" in src,
      "charFields rides character_id and element ids")
video_body = src[src.index("function videoBody()"):]
video_body = video_body[:video_body.index("function cloneFields")]
check(video_body.count("charFields(body);") == 2,
      "videoBody calls charFields on both its branches")
scrub = src[src.index("if (d.body && d.kind === 'video') {"):]
scrub = scrub[:scrub.index("} else if")]
check("character" not in scrub,
      "fireCreate's video scrub never touches the character fields")

print("FAILURES:", len(failures))
sys.exit(1 if failures else 0)
