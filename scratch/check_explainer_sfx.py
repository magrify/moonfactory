"""Scene explainer and original sound effects checks.

Code only. No render, media synthesis, network, provider,
generation, or spend in these checks.
"""
import ast
import math
import random
import re
import struct
import sys
import wave
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))
import app as m  # noqa: E402
import mcp_server  # noqa: E402

APP = (ROOT / "platform" / "app.py").read_text()
WORKER = (ROOT / "worker-kaggle" / "hf_worker_kernel.py").read_text()

body = {
    "headline": "How direct booking helps a small park keep more",
    "points": "Guests see one clear price\n"
              "The park keeps the booking\n"
              "Nobody pays a marketplace cut",
}

# Existing jobs keep the tall silent shape unless sound is asked for.
plain = m.hf_clean_fields("explainer", body)
assert plain["aspect_ratio"] == "9:16" and plain["sfx"] == "off"
plain_html = m.build_hf_composition("explainer", plain)
assert 'data-width="1080"' in plain_html
assert 'data-height="1920"' in plain_html
assert "<audio" not in plain_html
assert m.hf_sfx_plan("explainer", plain) is None
for frag in ("expl-hook", "expl-scene-0", "expl-scene-2",
             "expl-final", "expl-row-2", "expl-dot-2"):
    assert frag in plain_html, frag

# Quote, create, composition, and sound all read one duration.
wide = m.hf_clean_fields(
    "explainer_pop", {**body, "aspect_ratio": "16:9", "sfx": "subtle"})
duration = m.hf_template_duration("explainer_pop", wide)
plan = m.hf_explainer_plan("explainer_pop", wide)
sfx = m.hf_sfx_plan("explainer_pop", wide)
html = m.build_hf_composition("explainer_pop", wide)
assert duration == plan["duration"] == sfx["duration"]
assert f'data-duration="{duration:g}"' in html
assert 'data-width="1920"' in html and 'data-height="1080"' in html
assert 'src="sfx.wav"' in html and "border-radius:999px" in html
assert html == m.build_hf_composition("explainer_pop", dict(wide))
assert [c["kind"] for c in sfx["cues"]] == [
    "whoosh", "pop", "pop", "pop", "chime"]
assert all(0 <= c["at"] < duration for c in sfx["cues"])
assert "hf_template_duration(\n                    template_id, fields," in APP
assert "duration = hf_template_duration(" in APP
assert "Jobs queued before reading time" in APP

# Longer reading gets more time, and energy stays quicker.
short = m.hf_clean_fields(
    "explainer", {"headline": "Fast", "points": "One\nTwo"})
long = m.hf_clean_fields("explainer", {
    "headline": " ".join(["clear"] * 14),
    "points": "\n".join(" ".join(["useful"] * 12) for _ in range(4))})
energy = m.hf_clean_fields("explainer_energy", {
    "headline": long["headline"], "points": long["points"]})
assert m.hf_template_duration("explainer", long) > \
    m.hf_template_duration("explainer", short)
assert m.hf_template_duration("explainer_energy", energy) < \
    m.hf_template_duration("explainer", long)

# Long headlines, points, and unbroken words adapt in both shapes.
for aspect, width, height in (("9:16", 1080, 1920),
                              ("16:9", 1920, 1080)):
    fields = m.hf_clean_fields("explainer", {
        "headline": "x" * 90,
        "points": "\n".join("y" * 90 for _ in range(4)),
        "aspect_ratio": aspect, "sfx": "bold"})
    page = m.build_hf_composition("explainer", fields)
    assert f'data-width="{width}"' in page
    assert f'data-height="{height}"' in page
    assert page.count("overflow-wrap:anywhere") >= 10
    assert 'src="sfx.wav"' in page
assert m._hf_wrap_count("x" * 90, 900, 50) == 3
fit = m._hf_fit_font("x" * 90, 1420, 4, (88, 78, 68, 60, 54, 48), 260)
assert m._hf_wrap_count("x" * 90, 1420, fit) * fit * 1.16 <= 260

# Escaped words only. No customer code or outside asset.
evil = m.build_hf_composition("explainer", m.hf_clean_fields(
    "explainer", {"headline": "<script>x</script>",
                  "points": "Safe & sound", "sfx": "bold"}))
assert "<script>x</script>" not in evil
assert "&lt;script&gt;" in evil and "Safe &amp; sound" in evil
for banned in ("http://", "https://", "fetch(", "eval(",
               "Math.random", "Date.now"):
    assert banned not in evil, banned


def refused(template, fields):
    try:
        m.hf_clean_fields(template, fields)
    except ValueError:
        return True
    return False


assert refused("explainer", {**body, "sfx": "loud"})
assert refused("explainer", {**body, "sfx": "../../x.wav"})
assert refused("explainer", {**body, "aspect_ratio": "1:1"})

# Known visual events only, in the templates named in the plan.
cases = {
    "diagram": {**body, "sfx": "subtle"},
    "kinetic": {"words": "Book more\nStay longer\nKeep more",
                "sfx": "bold"},
    "stickman": {"headline": "How it works",
                 "points": "Start here\nFinish there",
                 "sfx": "subtle"},
}
for template, raw in cases.items():
    fields = m.hf_clean_fields(template, raw)
    cue_plan = m.hf_sfx_plan(template, fields)
    page = m.build_hf_composition(template, fields)
    assert cue_plan and cue_plan["duration"] == \
        m.hf_template_duration(template, fields)
    assert 1 <= len(cue_plan["cues"]) <= 12
    assert all(0 <= c["at"] < cue_plan["duration"]
               for c in cue_plan["cues"])
    assert 'src="sfx.wav"' in page

# Scored, spoken, unknown, and unsupported work gets no extra layer.
assert m.hf_sfx_plan("story", {"sfx": "bold"}) is None
assert m.hf_sfx_plan("presenter", {"sfx": "bold"}) is None
assert m.hf_sfx_plan("captions", {"sfx": "bold"}) is None
assert refused("chart", {
    "title": "Bookings", "data": "Jan, 1\nFeb, 2", "sfx": "bold"})
assert refused("laptopreveal", {
    "headline": "Ready", "points": "Clear", "sfx": "bold"})
laptop = m.hf_clean_fields("laptopreveal", {
    "headline": "Ready", "points": "Clear"})
assert "sfx" not in laptop
assert 'src="sfx.wav"' not in m.build_hf_composition(
    "laptopreveal", {**laptop, "sfx": "bold"})

# The customer gets one level and the explainer shape, no picker bloat.
# Exact composer re-pin (2026-12-19): the static sfx select
# and aspect select are gone; the templates carry an sfx
# select field (off, subtle, bold) and the shared aspect
# field, and the payload builder reads both.
for frag in ("{ raws: ['off', 'subtle', 'bold'], key: 'sfx', def: 'Subtle', defRaw: 'subtle' }",
             "if (TPL_SFX.includes(x.pid)) payload.sfx = keyRaw(p, 'sfx') || 'subtle';",
             "payload.aspect_ratio = keyRaw(p, 'aspect_ratio') || '16:9';",
             'payload["sfx_plan"] = sfx_plan'):
    assert frag in APP, frag
assert APP.count("{ id: 'explainer'") == 1
assert "also take sfx as off, subtle, or bold" in \
    (ROOT / "platform" / "mcp_server.py").read_text()
assert "explainer" in mcp_server.EXPLAINER_TEMPLATES

# Worker synth ships in the script itself and rechecks the plan.
for frag in ("def write_sfx_wav", 'job.get("sfx_plan")',
             'job_dir / "sfx.wav"', "random.Random(20261216",
             "never normalized up", "standard library"):
    assert frag in WORKER, frag
assert "wyzowl" not in WORKER.lower()
assert "doorless" not in APP.lower().split("def _hf_explainer_page")[1] \
    .split("def _hf_diagram_page")[0]

# Exercise refusal paths without writing any media.
tree = ast.parse(WORKER)
fn = next(n for n in tree.body
          if isinstance(n, ast.FunctionDef) and n.name == "write_sfx_wav")
ns = {"math": math, "random": random, "struct": struct,
      "wave": wave, "Path": Path}
exec(compile(ast.Module(body=[fn], type_ignores=[]), "worker", "exec"), ns)
for bad in (
        None, {"level": "loud", "duration": 5, "cues": []},
        {"level": "bold", "duration": 99, "cues": [{}]},
        {"level": "bold", "duration": 5, "cues": []},
        {"level": "bold", "duration": 5,
         "cues": [{"kind": "../x", "at": 1}]},
        {"level": "bold", "duration": 5,
         "cues": [{"kind": "pop", "at": 5}]},
        {"level": "bold", "duration": 5,
         "cues": [{"kind": "pop", "at": float("nan")}]},
        {"level": "bold", "duration": 5,
         "cues": [{"kind": "pop", "at": 1}] * 13}):
    try:
        ns["write_sfx_wav"](bad, Path("/tmp/never-written.wav"))
    except RuntimeError:
        pass
    else:
        raise AssertionError(bad)
assert not Path("/tmp/never-written.wav").exists()
assert not re.search(r"requests\.|urllib|subprocess",
                     WORKER.split("def write_sfx_wav")[1]
                     .split("def write_voice_wav")[0])

print("explainer and sound effects checks pass")
