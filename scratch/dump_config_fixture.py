"""Dump the branch's real audio config shape for the webtests.

The preview server serves a production config captured
before the reorganization, so the browser specs stub the
config route with the captured payload merged over this
fixture: the audio models and the studio registry section
exactly as this branch's /api/config builds them, read from
the same pricing, controls and registry modules the server
imports. Nothing here is a copy kept by hand.

Run:  modal-venv python scratch/dump_config_fixture.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))

import controls  # noqa: E402
import pricing  # noqa: E402
import registry  # noqa: E402

audio_models = [
    {"id": mid,
     "label": lane["label"],
     "kind": lane["kind"],
     "unit": lane["unit"],
     "paid_only": True,
     "free": False,
     "price_cents": (
         pricing.audio_lane_cap(mid)[1]
         if lane["unit"] == "output_second"
         else pricing.audio_lane_charge_cents(mid, 1.0)),
     "rate_cents": lane["raw_cents"]
     * pricing.FRONTIER_MIN_MARKUP,
     "max_output_seconds": lane.get("max_output_seconds"),
     "prompt_optional": bool(lane.get("prompt_optional")),
     "takes_lyrics": lane.get(
         "takes_lyrics", lane["kind"] == "music"),
     "prompt_label": lane.get("prompt_label") or (
         "Words to speak" if lane["kind"] == "speech"
         else "Describe the sound"
         if lane["kind"] == "scene"
         else "Style" if mid == "minimax_music2"
         else "Song idea"),
     **controls.public_audio(mid),
     "modes": registry.model_entry(mid)["modes"],
     "categories": registry.model_entry(mid)["categories"],
     "outputs": registry.model_entry(mid)["outputs"],
     "stem_kind": registry.model_entry(mid).get("stem_kind")}
    for mid, lane in pricing.AUDIO_LANES.items()
    if not lane.get("utility")
]

out = {"audio_models": audio_models,
       "studio": registry.config_section()}
target = ROOT / "webtests" / "fixtures" / "studio-config.json"
target.parent.mkdir(parents=True, exist_ok=True)
target.write_text(json.dumps(out, indent=1))
print(f"wrote {target} with {len(audio_models)} audio models "
      f"and {len(out['studio']['workflows'])} workflows")
