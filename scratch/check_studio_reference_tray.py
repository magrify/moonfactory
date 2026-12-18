"""Local checks for the 2026-12-18 studio reference tray.

The Create panel's shared reference inputs take the shape
Jack picked from the Genjutsu sheet: one big reference
video drop zone, labelled by what a reference video does
on the picked lane and carrying that lane's real limits,
and one Attachments tray under it for reference pictures
and audio, captioned with the lane's real caps. The tray
is presentation only: it fills the same laneRefs state,
and the payload builders are pinned byte for byte below.
Mocks only, no network, no generation, no spend.

Correction (2026-12-18, studio redesign round 2): the
tray originally sat at the top of the panel, above the
prompt. Jack's round 2 order rebuilds the first screen
prompt first, Higgsfield style, with the attachments
under the composer, quiet and secondary. The panel order
pin below follows the new order. The tray itself, its
zones, its copy, and its payload path are unchanged.

Run:  mf-venv python scratch/check_studio_reference_tray.py
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))

import app  # noqa: E402
import controls  # noqa: E402

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)
    return cond


SRC = (ROOT / "platform" / "app.py").read_text()
studio = app.APP_HTML

# -- the lanes the probe renders --------------------------------
# A motion guidance lane: its reference videos carry the
# motion and camera work, with pictures and audio beside.
MOTION = "seedance25_flash"
check(controls.VIDEO_CONTROLS[MOTION]["inputs"] == {
    "end_frame": True,
    "references": ("images", "videos", "audios"),
    "reference_total": 20}, "motion lane inputs moved")
check(app.ref_caps_for(MOTION) == (10, 5, 5), "motion lane caps")
check(app.MODEL_REF_VIDEO_SECONDS_CAP[MOTION] == 30.0,
      "motion lane video seconds cap")
# A reference image lane: pictures only, no video zone.
IMAGE = "veo3"
check(controls.VIDEO_CONTROLS[IMAGE]["inputs"]["references"]
      == ("images",), "image lane inputs moved")
check(app.ref_caps_for(IMAGE) == (3, 0, 0), "image lane caps")
# The edit lane: its reference video is the video changed.
EDIT = "omni11"
check(controls.VIDEO_CONTROLS[EDIT]["inputs"]["references"]
      == ("videos",), "edit lane inputs moved")
check(app.ref_caps_for(EDIT) == (0, 1, 0), "edit lane caps")

# -- the tray markup ---------------------------------------------
for want in ('id="lane-refs"', 'id="lane-ref-video-zone"',
             'id="lane-ref-video-title"', 'id="lane-ref-video-note"',
             'id="lane-ref-video-limits"', 'id="lane-ref-video-list"',
             'id="lane-ref-tray"', 'id="lane-ref-image-zone"',
             'id="lane-ref-image-limits"', 'id="lane-ref-image-list"',
             'id="lane-ref-audio-zone"', 'id="lane-ref-audio-limits"',
             'id="lane-ref-audio-list"', 'id="lane-ref-total-note"',
             'id="lane-ref-url"', 'id="lane-ref-url-kind"',
             'id="lane-add-url"', 'id="lane-ref-msg"',
             'id="lane-ref-file"',
             "Add your characters, products or clothes",
             "Add them in order. The model reads them in that order."):
    check(want in studio, f"studio lost {want}")
for gone in ('id="lane-add-image"', 'id="lane-add-video"',
             'id="lane-add-audio"', 'id="lane-ref-list"'):
    check(gone not in studio, f"studio kept scattered input {gone}")
# The panel opens with the prompt (redesign round 2,
# 2026-12-18); the tray sits under the composer, video
# zone first and the Attachments tray under it.
check(studio.index('for="prompt"') < studio.index('id="lane-refs"'),
      "tray is not under the prompt")
check(studio.index('id="lane-ref-video-zone"')
      < studio.index('id="lane-ref-tray"'),
      "video zone is not above the tray")

# -- the payload path is the old path ------------------------------
for want in ("function laneRefFields()",
             "fields['reference_' + kind + '_urls'] = refs.map(r => r.value);",
             "fields.reference_video_seconds = refs.reduce(",
             "Object.assign(want, laneQuoteFields())",
             "restoreLaneRefs(b)",
             "This model takes up to ' + cap + ' ' + kind + ' references.",
             "This model takes up to ' + inputs.reference_total + ' references in total.",
             "lists[r.kind].appendChild(row)",
             "function readLaneRefFile(kind, f)",
             "zone.addEventListener('drop'",
             "readLaneRefFile(kind, e.dataTransfer.files[0])",
             "if (f) readLaneRefFile(laneRefFileKind, f);"):
    check(want in studio, f"studio lost {want}")

# -- new customer copy obeys the plain copy rule -------------------
copy_bits = [
    "Add your characters, products or clothes",
    "Add them in order. The model reads them in that order.",
    "Add a reference video", "Add the video you want to change",
    "Your prompt and your pictures say what changes.",
    "It uses the first 20 seconds of each video.",
    "The model follows the motion and camera work in your video.",
    "The model follows the motion in your video.",
    "The model builds from the look and motion in your video.",
    "The model builds from your video and your prompt.",
    "The model builds your clip from your video and your other references.",
    "Drop pictures here, or click to browse. Up to ",
    "Drop a clip here, or click to browse. Up to ",
    "One video in total.", "That file is not a ",
]
for words in copy_bits:
    check(words in studio, f"tray copy missing {words!r}")
    check(not any(c in words for c in ":;—–-"),
          f"tray copy breaks the plain rule {words!r}")

# -- the tray renders, in node, for the probe lanes -----------------
node = shutil.which("node")
if node:
    helper = studio.split("const LANE_REF_VIDEO_LINES", 1)[1]
    helper = "const LANE_REF_VIDEO_LINES" + helper.split(
        "\nfunction syncLaneControlsUI()", 1)[0]
    probe = helper + """
const store = {};
const $ = id => store[id] || (store[id] = {textContent: '', style: {}});
function run(entry, inputs) {
  for (const k of Object.keys(store)) delete store[k];
  syncLaneRefTrayText(entry, inputs);
  const snap = {};
  for (const k of Object.keys(store)) {
    snap[k] = {text: store[k].textContent,
               display: store[k].style.display || ''};
  }
  return snap;
}
const out = {
  motion: run({id: 'seedance25_flash',
    ref_caps: {images: 10, videos: 5, audios: 5},
    ref_video_seconds_cap: 30},
    {references: ['images', 'videos', 'audios'], reference_total: 20}),
  image: run({id: 'veo3', ref_caps: {images: 3, videos: 0, audios: 0},
    ref_video_seconds_cap: 15}, {references: ['images']}),
  edit: run({id: 'omni11', ref_caps: {images: 10, videos: 3, audios: 0},
    ref_video_seconds_cap: 15}, {references: ['images', 'videos']}),
  limits: [laneRefVideoLimits(5, 30), laneRefVideoLimits(1, 30),
           laneRefVideoLimits(3, 15), laneRefVideoLimits(2, 0)],
};
console.log(JSON.stringify(out));
"""
    proc = subprocess.run([node, "-e", probe],
                          capture_output=True, text=True)
    check(proc.returncode == 0, f"node probe failed {proc.stderr}")
    if proc.returncode == 0:
        out = json.loads(proc.stdout or "{}")
        motion = out.get("motion", {})
        check(motion.get("lane-ref-video-title", {}).get("text")
              == "Add a reference video", f"motion title {motion}")
        check(motion.get("lane-ref-video-note", {}).get("text")
              == "The model follows the motion and camera work in your video.",
              f"motion note {motion}")
        check(motion.get("lane-ref-video-limits", {}).get("text")
              == "Up to 5 videos in total. Up to 30 seconds of video in total.",
              f"motion limits {motion}")
        check(motion.get("lane-ref-image-limits", {}).get("text")
              == "Drop pictures here, or click to browse. Up to 10 images.",
              f"motion image limits {motion}")
        check(motion.get("lane-ref-audio-limits", {}).get("text")
              == "Drop a clip here, or click to browse. Up to 5 audio files.",
              f"motion audio limits {motion}")
        check(motion.get("lane-ref-total-note", {}).get("text")
              == "Up to 20 references in total."
              and motion["lane-ref-total-note"].get("display") == "",
              f"motion total note {motion}")
        image = out.get("image", {})
        check(image.get("lane-ref-image-limits", {}).get("text")
              == "Drop pictures here, or click to browse. Up to 3 images.",
              f"image limits {image}")
        check("lane-ref-video-title" not in image
              and "lane-ref-audio-limits" not in image,
              f"image lane painted video or audio {image}")
        check(image.get("lane-ref-total-note", {}).get("display")
              == "none", f"image total note {image}")
        edit = out.get("edit", {})
        check(edit.get("lane-ref-video-title", {}).get("text")
              == "Add the video you want to change",
              f"edit title {edit}")
        check(edit.get("lane-ref-video-limits", {}).get("text")
              == "Up to 3 videos in total. Up to 15 seconds of video in total.",
              f"edit limits {edit}")
        check(out.get("limits") == [
            "Up to 5 videos in total. Up to 30 seconds of video in total.",
            "One video in total. Up to 30 seconds of video in total.",
            "Up to 3 videos in total. Up to 15 seconds of video in total.",
            "Up to 2 videos in total."],
            f"limits builder {out.get('limits')}")

if failures:
    print(f"FAIL ({len(failures)})")
    for failure in failures:
        print(" -", failure)
    sys.exit(1)
print("PASS check_studio_reference_tray")
