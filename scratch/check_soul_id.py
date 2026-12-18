"""Soul ID checks. Local only, no generation or spend.

The trainer (fal-ai/flux-lora-portrait-trainer) was never the
broken half: its output is a FLUX.1 LoRA file. What was missing
is a lane that consumes it. These checks pin the whole chain:
the fal-ai/flux-lora lane exists and prices on fal's per
megapixel rule, training is on and stores its trigger word,
the Create image path stamps a trained character's weights on
the job, and the fal submit sends them as loras.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))
import app as m  # noqa: E402
import pricing  # noqa: E402

S = (ROOT / "platform/app.py").read_text()

# The consumption lane: fal's FLUX.1 [dev] with LoRAs endpoint,
# the documented inference half of the portrait trainer.
lane = pricing.IMAGE_LANES["flux_lora"]
assert lane["provider"] == "fal"
assert lane["endpoint"] == "fal-ai/flux-lora"
# fal bills $0.035 per output megapixel, rounded up to the
# next whole megapixel: under a megapixel bills one, the
# 1024x1024 square bills two.
assert lane["raw_cents"]["1024x768"] == 3.5
assert lane["raw_cents"]["768x1024"] == 3.5
assert lane["raw_cents"]["1024x1024"] == 7.0

# Owner pays raw, customers keep at least 25 percent over raw.
for size, raw in lane["raw_cents"].items():
    oraw, odebit = pricing.image_lane_price(
        "flux_lora", size, owner=True)
    assert oraw == raw and odebit == raw, (size, oraw, odebit)
    craw, cdebit = pricing.image_lane_price(
        "flux_lora", size, owner=False)
    assert craw == raw and cdebit >= raw * 1.25, (size, craw, cdebit)

# Training: on, one flat raw price, owner raw and customers at
# the standard frontier minimum markup (600 -> 750).
assert m.CHARACTER_TRAINING_READY is True
assert pricing.CHARACTER_TRAIN_MODEL == \
    "fal-ai/flux-lora-portrait-trainer"
assert pricing.CHARACTER_TRAIN_RAW_CENTS == 600.0
assert int(pricing.CHARACTER_TRAIN_RAW_CENTS
           * pricing.FRONTIER_MIN_MARKUP) == 750

# The trigger word is one derivation everywhere: the submit,
# the stored record, and the Create prompt all read it from
# the same helper, and a stored word wins over the derivation.
assert m.character_trigger_word({"id": "abcd1234ef"}) == "mfchar_abcd1234"
assert m.character_trigger_word(
    {"id": "abcd1234ef", "train_trigger_word": "mfchar_zz"}) == "mfchar_zz"

# The submit stores the trigger word on the character record.
train_src = S[S.index("def train_character"):S.index("# -- jobs")]
assert 'character["train_trigger_word"]' in train_src
assert "character_trigger_word(character)" in train_src

# Create: the Soul ID lane resolves a trained character by its
# weights, refuses an untrained one in plain words, stamps the
# weights on the job, and the fal submit sends them as loras.
assert 'lane_id == SOUL_ID_IMAGE_LANE' in S
assert '"character_lora_url"' in S
assert '"loras"' in S
assert 'job["character_lora_url"]' in S
submit_src = S[S.index("def _submit_provider_image"):
              S.index("def _settle_provider_image")]
assert '"path": job["character_lora_url"]' in submit_src
print("soul id checks pass")
