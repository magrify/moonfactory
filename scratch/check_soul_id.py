"""Soul ID checks. Local only, no generation or spend.

A character trainer returns a FLUX.1 LoRA weights file.
What makes Soul ID work is a lane that consumes it. The
route swapped on 2026-12-18 from fal (portrait trainer at
$6.00 flat, stills on fal-ai/flux-lora per megapixel) to
WaveSpeed: its FLUX dev LoRA trainer prices per step
(2,000 steps is the shipped setting, $2.00 flat), and its
flux-dev-lora endpoint bills a flat $0.015 per image at
any size. These checks pin the whole WaveSpeed chain: the
soul_id lane exists and prices flat, training is on at
the new price and submits the documented payload shape,
the pollers read the WaveSpeed result, the Create image
path stamps a trained character's weights on the job, and
the WaveSpeed submit sends them as loras. The fal lane
stays pinned intact for plain LoRA use. Provider HTTP is
mocked; nothing leaves the process.
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))
import requests  # noqa: E402
import app as m  # noqa: E402
import pricing  # noqa: E402

S = (ROOT / "platform/app.py").read_text()

# The consumption lane: WaveSpeed's FLUX.1 [dev] with
# LoRAs endpoint, the documented inference half of the
# WaveSpeed trainer.
lane = pricing.IMAGE_LANES["soul_id"]
assert lane["provider"] == "wavespeed"
assert lane["endpoint"] == "wavespeed-ai/flux-dev-lora"
# WaveSpeed bills a flat $0.015 per image at any size:
# every size on the lane carries the same raw figure.
assert set(lane["raw_cents"].values()) == {1.5}
assert set(lane["raw_cents"]) == {
    "1024x1024", "1024x768", "768x1024"}

# Owner pays raw, customers keep at least 25 percent over
# raw (1.5 -> 1.875, the $0.0188 customer price).
for size, raw in lane["raw_cents"].items():
    oraw, odebit = pricing.image_lane_price(
        "soul_id", size, owner=True)
    assert oraw == raw and odebit == raw, (size, oraw, odebit)
    craw, cdebit = pricing.image_lane_price(
        "soul_id", size, owner=False)
    assert craw == raw and cdebit == raw * 1.25, (size, craw, cdebit)

# The fal lane stays intact for plain LoRA use, at its
# per megapixel prices.
fal_lane = pricing.IMAGE_LANES["flux_lora"]
assert fal_lane["provider"] == "fal"
assert fal_lane["endpoint"] == "fal-ai/flux-lora"
assert fal_lane["raw_cents"]["1024x1024"] == 7.0
assert fal_lane["raw_cents"]["1024x768"] == 3.5

# Training: on, the WaveSpeed trainer, one flat raw price
# at the shipped 2,000 step setting, owner raw and
# customers at the standard frontier minimum markup
# (200 -> 250).
assert m.CHARACTER_TRAINING_READY is True
assert m.SOUL_ID_IMAGE_LANE == "soul_id"
assert pricing.CHARACTER_TRAIN_MODEL == \
    "wavespeed-ai/flux-dev-lora-trainer"
assert pricing.CHARACTER_TRAIN_RAW_CENTS == 200.0
assert pricing.CHARACTER_TRAIN_STEPS == 2000
assert int(pricing.CHARACTER_TRAIN_RAW_CENTS
           * pricing.FRONTIER_MIN_MARKUP) == 250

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

# The training submit is the documented WaveSpeed shape:
# the v3 predictions POST for the trainer model, the
# dataset as a hosted zip URL under "data", the trigger
# word, and the shipped step count. The zip rides
# WaveSpeed's own upload, and the record carries its
# provider and the result URL the pollers read.
assert 'f"{WAVESPEED_BASE}/api/v3/{pricing.CHARACTER_TRAIN_MODEL}"' \
    in train_src
assert '"data": zip_url' in train_src
assert '"steps": pricing.CHARACTER_TRAIN_STEPS' in train_src
assert "_wavespeed_upload_bytes" in train_src
assert 'character["train_provider"] = "wavespeed"' in train_src
assert 'f"{WAVESPEED_BASE}/api/v3/predictions/"' in train_src
assert 'headers=_api_headers("wavespeed")' in train_src
assert "queue.fal.run" not in train_src
assert "FAL_KEY" not in train_src

# Create: the Soul ID lane resolves a trained character by its
# weights, refuses an untrained one in plain words, stamps the
# weights on the job, and the WaveSpeed submit sends them as
# loras in the documented shape and size string.
assert 'lane_id == SOUL_ID_IMAGE_LANE' in S
assert '"character_lora_url"' in S
assert "train this character first. This model uses the " \
    "trained version of a character" in S
submit_src = S[S.index("def _submit_provider_image"):
              S.index("def _settle_provider_image")]
ws_src = submit_src[submit_src.index('provider == "wavespeed"'):
                    submit_src.index('provider == "beatapi"')]
assert '"path": job["character_lora_url"]' in ws_src
assert '"loras"' in ws_src
assert 'size.replace("x", "*")' in ws_src
assert 'f"{WAVESPEED_BASE}/api/v3/{endpoint}"' in ws_src
assert 'job["provider_task_id"] = task_id' in ws_src

# The image mirror reads the same prediction result the
# video lanes read, and settles or refunds on its states.
mirror_src = S[S.index("def mirror_provider_image"):
               S.index("def mirror_image_status")]
assert 'f"{WAVESPEED_BASE}/api/v3/predictions/"' in mirror_src
assert '"completed"' in mirror_src and "_settle_provider_image" \
    in mirror_src

# The weights finder takes the first .safetensors URL in a
# payload, wherever it nests, and nothing else.
assert m._find_lora_url(
    ["https://x/img.png", "https://x/w.safetensors"]) == \
    "https://x/w.safetensors"
assert m._find_lora_url({"a": {"url": "https://x/w.safetensors"}}) == \
    "https://x/w.safetensors"
assert m._find_lora_url(["https://x/img.png"]) is None
assert m._find_lora_url(None) is None


# -- mocked WaveSpeed training polls --------------------------------
class _Resp:
    def __init__(self, status_code, body):
        self.status_code = status_code
        self._body = body

    def json(self):
        return self._body


_calls = []
_bodies = []


def _fake_get(url, headers=None, timeout=None):
    _calls.append((url, headers))
    return _bodies.pop(0)


_real_get = requests.get
os.environ["WAVESPEED_API_KEY"] = "test-key"
requests.get = _fake_get
try:
    char = {"train_provider": "wavespeed",
            "train_status_url":
                "https://api.wavespeed.ai/api/v3/predictions/t1/result"}
    _bodies.append(_Resp(200, {"data": {
        "status": "completed",
        "outputs": ["https://cdn.example/weights.safetensors"]}}))
    state, lora = m._poll_character_training(char)
    assert (state, lora) == (
        "completed", "https://cdn.example/weights.safetensors")
    # The poll read the record's own result URL with the
    # Bearer key, and nothing else.
    assert _calls[-1][0] == char["train_status_url"]
    assert _calls[-1][1] == {"Authorization": "Bearer test-key"}

    _bodies.append(_Resp(200, {"data": {"status": "processing"}}))
    assert m._poll_character_training(char) == ("running", None)

    _bodies.append(_Resp(200, {"data": {
        "status": "failed", "error": "bad dataset"}}))
    assert m._poll_character_training(char) == ("failed", None)

    # A completed answer with no weights file in its outputs
    # completes with no URL; the callers settle that case.
    _bodies.append(_Resp(200, {"data": {
        "status": "completed", "outputs": []}}))
    assert m._poll_character_training(char) == ("completed", None)

    # An unreadable poll answers running, never failed.
    _bodies.append(_Resp(503, {}))
    assert m._poll_character_training(char) == ("running", None)
finally:
    requests.get = _real_get
    del os.environ["WAVESPEED_API_KEY"]

print("soul id checks pass")
