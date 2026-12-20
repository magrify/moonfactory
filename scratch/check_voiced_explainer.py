"""Voiced explainer timing and wiring checks.

No Modal, Kokoro, worker run, render, generation, or spend.
"""

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))
import app as m  # noqa: E402

APP = (ROOT / "platform" / "app.py").read_text()
WORKER = (ROOT / "worker-kaggle" / "hf_worker_kernel.py").read_text()
TREE = ast.parse(APP)

fields = m.hf_clean_fields("explainer", {
    "headline": "Why it works",
    "points": ["Fast", "Simple and clear"],
    "voice": True, "sfx": "subtle", "aspect_ratio": "16:9"})
assert fields["voice"] is True
plain = m.hf_clean_fields("explainer", {
    "headline": "Why it works", "points": ["Fast"]})
assert plain["voice"] is False
try:
    m.hf_clean_fields("explainer", {
        "headline": "No", "points": ["No"], "voice": "yes"})
    raise AssertionError("text voice flag accepted")
except ValueError:
    pass

# Real measured scene voices stretch only their own scenes.
voiced = {**fields, "voice_durations": [4.0, 1.0, 5.0]}
plan = m.hf_explainer_plan("explainer", voiced)
assert plan["hook_end"] == 4.65
assert plan["points"][0][0] == 4.65
assert round(plan["points"][1][1] - plan["points"][1][0], 2) == 5.65
assert plan["duration"] == round(plan["final_start"] + 1.6, 2)
page = m.build_hf_composition("explainer", voiced)
assert page.count('src="voice.wav"') == 1
assert 'src="sfx.wav"' not in page
sfx = m.hf_sfx_plan("explainer", voiced)
assert sfx["duration"] == plan["duration"]
assert sfx["cues"][1]["at"] == plan["points"][0][0] + 0.08

# Bad internal durations never change a composition.
bad = {**fields, "voice_durations": [999, 1, 1]}
assert m.hf_explainer_plan("explainer", bad) == \
    m.hf_explainer_plan("explainer", fields)


def func_src(name):
    for node in ast.walk(TREE):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and node.name == name:
            return ast.get_source_segment(APP, node) or ""
    return ""


create = func_src("create_template_core")
claim = func_src("hf_next_job")
quote = func_src("quote_template_core")
assert '"voiceover"' in create and "voice_child_ids" in create
assert "_restore_template_generation" in create
assert "probe_audio" in claim and "voice_durations" in claim
assert 'payload["voice_plan"]' in claim
assert 'not fields.get("voice")' in quote
assert "index: int = 0" in func_src("hf_job_voice")
assert 'job.get("voice_plan")' in WORKER
assert 'params={"index": index}' in WORKER
# Exact composer re-pin (2026-12-19): the static voice
# checkbox is gone; the explainer templates carry a Narrator
# toggle field and the payload builder reads it.
assert "{ label: 'Narrator', kind: 'toggle', key: 'voice', def: 'Off', defRaw: false }" in APP
assert "payload.voice = !!keyRaw(p, 'voice');" in APP
assert "voice true" in (ROOT / "platform" / "mcp_server.py").read_text()

assert "voiced-explainer-v1" in claim and "voiced-explainer-v1" in WORKER
assert "VOICED_TEMPLATE_POLL_LIMIT_SECONDS = 7200" in APP
# Synthetic local WAVs prove the one-track mix, with no Kokoro.
import math, subprocess, tempfile, wave
tree = ast.parse(WORKER)
fn = next(n for n in tree.body if getattr(n, "name", "") == "write_voice_wav")
ns = {"math": math, "subprocess": subprocess}
exec(compile(ast.Module([fn], []), "worker", "exec"), ns)
with tempfile.TemporaryDirectory() as td:
    td = Path(td); files = []
    for i in range(2):
        f = td / f"{i}.wav"; files.append(f)
        with wave.open(str(f), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000)
            w.writeframes(b"\x00\x10" * 12000)
    out = ns["write_voice_wav"](
        {"duration": 2.0, "segments": [
            {"index": 0, "start": .25, "duration": .5},
            {"index": 1, "start": 1.0, "duration": .5}]},
        files, None, td / "voice.wav")
    with wave.open(str(out)) as w:
        assert w.getnchannels() == 2
        assert abs(w.getnframes() / w.getframerate() - 2) < .05

print("PASS check_voiced_explainer")
