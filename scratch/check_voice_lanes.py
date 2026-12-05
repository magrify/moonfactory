"""Local checks for the 2026-12-04 voice lanes.

Jack's order: a studio text-to-speech surface where a paying
user enters text and generates speech, the model picker
showing model names only, with Chatterbox and VibeVoice wired
as individually named paid lanes on fal. Voice is PAID only:
no free allowance coverage, no free tier access.

Pricing follows the per-unit lane rule: raw provider cost
(Chatterbox $0.025 per 1,000 characters, VibeVoice $0.04 per
minute) marked up once by the 1.25 frontier minimum, the
per-unit debit rounded UP through customer_debit_cents, so
Chatterbox sells at 4 cents per 1,000 characters and
VibeVoice at 5 cents per minute.

No Modal, no network, no generation: imports pricing and
asserts the money math directly, and reads app.py's source
for the surface, the gate, the mirror, and the file path.

Run:  modal-venv python scratch/check_voice_lanes.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))
SRC = (ROOT / "platform" / "app.py").read_text()

failures = []


def check(name, cond):
    if cond:
        print(f"PASS {name}")
    else:
        failures.append(name)
        print(f"FAIL {name}")


import pricing  # noqa: E402

# --- the two lanes, individually named, fal endpoints ------
check("voice lanes are exactly chatterbox and vibevoice",
      set(pricing.VOICE_LANES) == {"chatterbox", "vibevoice"})
check("chatterbox endpoint and label",
      pricing.VOICE_LANES["chatterbox"]["endpoint"]
      == "fal-ai/chatterbox/text-to-speech"
      and pricing.VOICE_LANES["chatterbox"]["label"]
      == "Chatterbox")
check("vibevoice endpoint and label",
      pricing.VOICE_LANES["vibevoice"]["endpoint"]
      == "fal-ai/vibevoice"
      and pricing.VOICE_LANES["vibevoice"]["label"]
      == "VibeVoice")
check("raw costs are the fal rates (2.5c per 1k chars, 4c per min)",
      pricing.VOICE_LANES["chatterbox"]["raw_cents_per_unit"] == 2.5
      and pricing.VOICE_LANES["vibevoice"]["raw_cents_per_unit"] == 4.0)

# --- the money math ----------------------------------------
check("unit charges are cost x 1.25 rounded up (4c and 5c)",
      pricing.voice_unit_charge_cents("chatterbox") == 4
      and pricing.voice_unit_charge_cents("vibevoice") == 5)
check("unit charges ride the shared rounding path",
      pricing.voice_unit_charge_cents("chatterbox")
      == pricing.customer_debit_cents(2.5 * 1.25)
      and pricing.voice_unit_charge_cents("vibevoice")
      == pricing.customer_debit_cents(4.0 * 1.25))
charge, raw, units = pricing.voice_quote_cents("chatterbox", 2500)
check("chatterbox quote: 2500 chars is 3 units, 12c, raw 7.5c",
      (charge, raw, units) == (12, 7.5, 3))
charge, raw, units = pricing.voice_quote_cents("chatterbox", 1)
check("chatterbox quote: 1 char is 1 unit, 4c",
      (charge, units) == (4, 1))
charge, raw, units = pricing.voice_settle_cents("vibevoice", 90.0)
check("vibevoice settle: 90s bills 1.5 raw min (6c), charges 2 units (10c)",
      raw == 6.0 and charge == 10 and units == 2)
charge, raw, units = pricing.voice_settle_cents("vibevoice", 20.0)
check("vibevoice settle never loses: 20s charge covers 1.25x raw",
      charge >= raw * 1.25)
check("owner unit charge is the raw cost ceiled, never under cost",
      pricing.voice_unit_charge_cents("chatterbox", owner=True) == 3
      and pricing.voice_unit_charge_cents("vibevoice", owner=True) == 4)

# --- the surface -------------------------------------------
check("studio carries the voice tab and pane",
      'id="tab-voice"' in SRC and 'id="voice-pane"' in SRC)
check("showTab knows the voice pane",
      "$('voice-pane').style.display = pane === 'voice'" in SRC
      and "$('tab-voice').onclick = () => showTab('voice');" in SRC)
check("the voice picker is filled from config voice_models",
      "cfg.voice_models" in SRC and '"voice_models"' in SRC)
check("the config voice entries carry names and unit prices only",
      '"unit_charge_cents": pricing.voice_unit_charge_cents(mid)'
      in SRC)
check("make-voice posts to the voice endpoint",
      "await api('/api/voice/jobs'" in SRC)
check("guests stop at the action on the voice tab",
      "if (!currentUser) { openAuthPanel(); return; }" in SRC)
check("voice results render with an audio player",
      "function renderVoiceResults(jobs)" in SRC
      and "renderVoiceResults(r.jobs);" in SRC
      and "document.createElement('audio')" in SRC)
check("voice jobs stay out of the video library split",
      "j.kind !== 'image' && j.kind !== 'voice'" in SRC)

# --- the server path ----------------------------------------
check("the voice route is registered",
      '@web.post("/api/voice/jobs")' in SRC)
core_start = SRC.index("def create_voice_job_core")
core = SRC[core_start:SRC.index('@web.post("/api/voice/jobs")',
                                 core_start)]
check("voice is paid only: the create core gates on is_paid",
      "if not is_paid(user) and not is_owner(user):" in core
      and '"voice needs a paid plan or credits"' in core)
check("no free allowance anywhere in the voice core",
      "reserve_free_slot" not in core
      and "FREE_CLIPS" not in core
      and "free_job=True" not in core)
check("the voice core runs the prompt gate before the charge",
      core.index("enforce_prompt_gate") < core.index("voice_quote_cents"))
check("the voice core checks the hard ceiling on raw cost",
      "ceiling_allows(user, raw)" in core)
check("submit failure refunds through the voice fail path",
      "_fail_voice_job(" in core
      and "MODEL_UNAVAILABLE" in core)
check("the mirror dispatches voice jobs to the voice mirror",
      'if job.get("kind") == "voice":\n            return mirror_voice_status(job)'
      in SRC)
check("the voice mirror polls on the fast-lane 8 second cadence",
      "def mirror_voice_status(job: dict) -> dict:" in SRC
      and 'if _now() - job.get("last_poll", 0) <= 8:' in SRC)
check("the stale reaper fails voice jobs through the voice refund",
      'if job.get("kind") == "voice":\n            _fail_voice_job('
      in SRC)
check("the fal payloads ride the documented shapes",
      'payload = {"text": text}' in SRC
      and 'payload["audio_url"] = reference_audio' in SRC
      and '"script": text, "speakers": [' in SRC)
check("finished voice files serve from the job file route",
      'if job.get("kind") == "voice":\n            path, media = ensure_voice_file(job)'
      in SRC)
check("job file cleanup knows audio suffixes",
      '".mp3", ".wav"' in SRC)
check("public_job labels a voice job with its lane name",
      'job.get("voice_label") or "Voice"' in SRC)

print()
if failures:
    print(f"{len(failures)} FAILURES")
    sys.exit(1)
print("ALL VOICE LANE CHECKS PASSED")
