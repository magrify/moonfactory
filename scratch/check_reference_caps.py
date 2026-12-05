"""Local checks for per-model reference photo caps
(Jack's order, 2026-12-05).

The rule: on the image models that take reference photos,
Moonfactory allows as many uploads per generation as that
model actually supports, no more and no less. The maximum
is the provider's documented limit for the lane's endpoint,
recorded on the lane as references_max:

- nano_banana_pro (VidLab): 14. VidLab's own docs for the
  endpoint cap the images input at 14 files.
- flux3_klein, flux3_klein_base (UnificAlly): 4 each.
  UnificAlly's model pages cap image_urls at 4.
- kling21_image (UnificAlly): 1. The sold reference modes
  take one picture (the singular image_url).
- kling3_image (UnificAlly): 1. Kling's own API for this
  model takes a single reference picture; multi-image
  reference is the Omni and O1 models.
- kling3_omni_image, kling_o1_image (UnificAlly): 10 each.
  UnificAlly's model pages cap image_urls at 10.
- wan26_image (UnificAlly): 4. Its page documents
  image_urls of 1 to 4.

The server counts a saved character's pictures and the
user's uploads together against the lane's maximum and
refuses past it with a message naming the number. The
Create UI attaches multiple photos (picker, thumbnails,
one x per photo) up to the picked model's maximum and
shows a quiet hint naming that number; the hint follows
the model pick. A reference lane with no recorded maximum
keeps the old blanket 4 server side.

The server cap is proven behaviorally: the exact cap lines
are lifted out of create_image_core and run against stub
inputs at, under, and over each lane's maximum. The rest
is source pins and the pricing table itself. No Modal
calls, no network.

Run:  modal-venv python scratch/check_reference_caps.py
"""
import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))

import pricing  # noqa: E402


class HTTPException(Exception):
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
            return ast.get_source_segment(SRC, node)
    return ""


# The verified per-lane maximums.
EXPECTED = {
    "nano_banana_pro": 14,
    "flux3_klein": 4,
    "flux3_klein_base": 4,
    "kling21_image": 1,
    "kling3_image": 1,
    "kling3_omni_image": 10,
    "kling_o1_image": 10,
    "wan26_image": 4,
}

for lane_id, want in EXPECTED.items():
    lane = pricing.IMAGE_LANES.get(lane_id) or {}
    check(lane.get("references") is True,
          f"{lane_id} no longer declares reference pictures")
    check(lane.get("references_max") == want,
          f"{lane_id} references_max is {lane.get('references_max')}, "
          f"want the verified {want}")

for lane_id, lane in pricing.IMAGE_LANES.items():
    if lane.get("references"):
        check(isinstance(lane.get("references_max"), int)
              and lane["references_max"] >= 1,
              f"{lane_id} declares references but has no usable "
              "references_max")
    if lane.get("references_required"):
        check(lane.get("references") is True
              and lane.get("references_max", 0) >= 1,
              f"{lane_id} requires references but cannot take any")

# The server cap: behavior of the exact shipped lines.
core = func_src("create_image_core")
check(core, "create_image_core not found")
cap_at = core.find('ref_max = int(lane.get("references_max") or 4)')
check(cap_at >= 0, "the create core does not read references_max")
cap_block = ""
if cap_at >= 0:
    line_start = core.rfind("\n", 0, cap_at) + 1
    lines = core[line_start:].split("\n")
    taken = []
    for line in lines:
        taken.append(line)
        if "reference pictures at a time" in line:
            break
    import textwrap
    cap_block = textwrap.dedent("\n".join(taken))
check("len(reference_b64) + len(extra_refs) > ref_max" in cap_block,
      "the cap does not count character pictures and uploads together")
check('f"up to {ref_max} reference pictures at a time"' in cap_block,
      "the refusal does not name the lane's own maximum")


def run_cap(lane, n_char, n_extra):
    ns = {"lane": lane, "HTTPException": HTTPException,
          "reference_b64": ["x"] * n_char,
          "extra_refs": ["y"] * n_extra}
    try:
        exec(cap_block, ns)
    except HTTPException as e:
        return e
    return None


for lane_id, want in EXPECTED.items():
    lane = pricing.IMAGE_LANES[lane_id]
    check(run_cap(lane, want, 0) is None,
          f"{lane_id} refuses at its own maximum of {want}")
    check(run_cap(lane, 0, want) is None,
          f"{lane_id} refuses {want} uploads with no character")
    check(run_cap(lane, want - 1, 1) is None,
          f"{lane_id} refuses a character plus uploads at {want}")
    over = run_cap(lane, want, 1)
    check(over is not None and over.status_code == 400
          and over.detail
          == f"up to {want} reference pictures at a time",
          f"{lane_id} does not refuse past {want} naming the number")
# A reference lane with no recorded maximum keeps the blanket 4.
bare = {"references": True}
check(run_cap(bare, 4, 0) is None,
      "a lane with no references_max lost the blanket 4")
over = run_cap(bare, 4, 1)
check(over is not None
      and over.detail == "up to 4 reference pictures at a time",
      "a lane with no references_max does not refuse at 5")

# The config carries the maximum so the hint is data-driven.
check('"references_max": lane.get("references_max")' in SRC,
      "/api/config does not expose references_max per image lane")

# The UI: multi attach, per-photo remove, quiet numbered hint.
check('id="image-ref-file" type="file" accept="image/png,image/jpeg" multiple'
      in SRC, "the reference file input is not multiple")
check('id="image-ref-hint"' in SRC and 'class="muted"' in SRC,
      "the reference hint element is missing")
check("'Add up to ' + max" in SRC,
      "the hint does not state the model's maximum")
check("(lane && lane.references_max) || 4" in SRC,
      "the UI maximum does not come from the config lane")
check("lane.references" in SRC and "syncImageRefUI" in SRC,
      "the reference control does not follow the picked model")
check("imageRefDataUrls.splice(i, 1)" in SRC,
      "a reference photo cannot be removed on its own")
check("body.reference_images = [...imageRefDataUrls]" in SRC,
      "the image build does not send the attached photos")
check("lane.references_required && !imageRefDataUrls.length" in SRC,
      "the reference-mode lane no longer requires a photo")
check(not re.search(r"imageRefDataUrl(?!s)", SRC),
      "the old single-slot reference state is still around")
check("> 4:" not in core.split("reference_b64")[1].split("reference_images.extend")[0]
      if "reference_images.extend" in core else True,
      "the old blanket cap is still in the create core")

if failures:
    print("FAIL check_reference_caps")
    for f in failures:
        print(" -", f)
    sys.exit(1)
print("PASS check_reference_caps")
