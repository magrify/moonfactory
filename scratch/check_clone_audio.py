"""Clone source audio (2026-11-29, clone completion run).

A house Animate clone render is silent, and the finishing
chain's _process_file lays the house music bed under a
house job's picture — so a clone of a video WITH sound
used to deliver with the wrong audio entirely. The fix is
a finishing stage of its own: in ensure_processed's house
branch, after _process_file, a job stamped as a wan2.2
clone has its delivered audio replaced by its source
file's audio stream (_mux_clone_source_audio), flagged on
the record as clone_audio_status, never blocking the
delivery.

This check pins:
- the helper exists with the right ffmpeg shape (picture
  copied from the finished file, audio taken from the
  source, AAC out);
- ensure_processed calls it in the house branch, after
  _process_file, guarded on the clone stamp and wan2.2;
- the helper, driven for real on tiny fixtures: a silent
  source answers "no_source_audio" and leaves the output
  untouched; a source with a tone answers "muxed" and the
  output then carries an audio stream of the source's
  length that is not silent.

Run:  modal-venv python scratch/check_clone_audio.py
"""
import ast
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))

import app  # noqa: E402

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)
    return cond


SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)


def func_src(name):
    for node in ast.walk(TREE):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return ast.get_source_segment(SRC, node)
    raise AssertionError(f"{name} not found in app.py")


# -- the helper's shape -----------------------------------------------------

check(hasattr(app, "_mux_clone_source_audio"),
      "app._mux_clone_source_audio is missing: the clone "
      "source-audio stage is gone")
helper = func_src("_mux_clone_source_audio")
for needle in ('"-map", "0:v:0", "-map", "1:a:0"',
               '"-c:v", "copy"', '"-c:a", "aac"',
               "_has_audio_stream(source_path)",
               '"no_source_audio"', '"muxed"', '"failed"'):
    check(needle in helper,
          f"the clone audio mux lost a piece of its shape: "
          f"{needle}")

# -- the ensure_processed hook ----------------------------------------------

ensure = func_src("ensure_processed")
i_process = ensure.find("_process_file(raw_path, out_path")
i_mux = ensure.find("_mux_clone_source_audio(")
check(i_process >= 0 and i_mux > i_process,
      "ensure_processed no longer runs the clone audio mux "
      "after _process_file in the house branch")
hook = ensure[i_mux - 1500:i_mux] if i_mux >= 0 else ""
check('job.get("editclone_source_id")' in hook
      and 'job.get("model") == "wan2.2"' in hook,
      "the clone audio mux is not guarded on the clone "
      "stamp and the wan2.2 model")
check('job["clone_audio_status"] = status' in ensure,
      "the clone audio outcome is not flagged on the job "
      "record")

# -- the helper, driven for real --------------------------------------------

ns = {"Path": Path, "subprocess": subprocess,
      "_has_audio_stream": app._has_audio_stream}
exec(textwrap.dedent(helper), ns)
mux = ns["_mux_clone_source_audio"]


def make_video(path, seconds, audio):
    cmd = ["ffmpeg", "-y", "-v", "error",
           "-f", "lavfi", "-i",
           f"color=c=black:s=64x64:r=16:d={seconds}"]
    if audio:
        cmd += ["-f", "lavfi", "-i",
                f"sine=frequency=440:d={seconds}"]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p"]
    if audio:
        cmd += ["-c:a", "aac", "-shortest"]
    cmd += [str(path)]
    subprocess.run(cmd, check=True, capture_output=True)


def audio_info(path):
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a:0",
         "-show_entries", "stream=codec_name,duration",
         "-of", "csv=p=0", str(path)],
        capture_output=True, text=True)
    parts = [p for p in probe.stdout.strip().split(",") if p]
    vol = subprocess.run(
        ["ffmpeg", "-i", str(path), "-af", "volumedetect",
         "-f", "null", "-"], capture_output=True, text=True)
    mean = None
    for line in vol.stderr.splitlines():
        if "mean_volume" in line:
            mean = float(line.rsplit(":", 1)[1].strip()
                         .replace(" dB", ""))
    return parts, mean


with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    out = td / "out.mp4"
    silent_src = td / "silent.mp4"
    tone_src = td / "tone.mp4"
    make_video(out, 2, audio=False)
    make_video(silent_src, 2, audio=False)
    make_video(tone_src, 2, audio=True)
    before = out.read_bytes()
    check(mux(out, silent_src) == "no_source_audio",
          "a silent source should answer no_source_audio")
    check(out.read_bytes() == before,
          "a silent source must leave the delivered file "
          "untouched")
    check(mux(out, tone_src) == "muxed",
          "a source with sound should answer muxed")
    parts, mean = audio_info(out)
    check(len(parts) == 2 and parts[0] == "aac",
          f"the muxed file's audio stream is wrong: {parts}")
    if len(parts) == 2:
        check(abs(float(parts[1]) - 2.0) < 0.35,
              f"the muxed audio length {parts[1]} does not "
              "match the source's 2 seconds")
    check(mean is not None and mean > -60,
          f"the muxed audio reads as silent (mean {mean} dB)")
    check(mux(out, td / "gone.mp4") == "no_source_audio",
          "a missing source should answer no_source_audio, "
          "never raise")

if failures:
    print("check_clone_audio: FAIL")
    for f in failures:
        print(" -", f)
    sys.exit(1)
print("check_clone_audio: PASS")
