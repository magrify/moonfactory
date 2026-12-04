"""fal pricing probe (2026-12-04, HF scan wiring run): for a
list of candidate endpoint ids, ask fal's Platform pricing API
whether the endpoint exists and what its unit price is. Reads
only; no generation, no queue submits. The FAL_KEY value never
leaves the function; only endpoint ids, HTTP statuses and the
pricing JSON come back.
"""

import os
import urllib.parse
import urllib.request
import json

import modal

app = modal.App("moonfactory-fal-pricing-probe")
image = modal.Image.debian_slim(python_version="3.12")

ENDPOINTS = (
    # video
    "fal-ai/wan/v2.2-14b/animate/move",
    "fal-ai/wan/v2.2-14b/animate/replace",
    "fal-ai/wan-22-vace-fun-a14b/inpainting",
    "fal-ai/wan-22-vace-fun-a14b/outpainting",
    "fal-ai/wan-22-vace-fun-a14b",
    "fal-ai/wan-vace-14b/inpainting",
    "fal-ai/mochi-v1",
    "fal-ai/longcat-video/text-to-video",
    "fal-ai/longcat-video",
    "fal-ai/wan/v2.2/s2v",
    "alibaba/wan-2.2/speech-to-video",
    "fal-ai/latentsync",
    "fal-ai/mova",
    "fal-ai/open-sora",
    "fal-ai/bernini",
    # image
    "fal-ai/hidream-i1-full",
    "fal-ai/chroma",
    "fal-ai/kolors",
    "fal-ai/sana",
    "fal-ai/sana/v1.5/1.6b",
    "fal-ai/sana-sprint",
    "fal-ai/lumina-image",
    "fal-ai/lumina-image/v2",
    "fal-ai/aura-flow",
    "fal-ai/bagel",
    "fal-ai/pony-diffusion",
    "fal-ai/pony-diffusion-v6-xl",
    "fal-ai/animagine-xl",
    "fal-ai/animagine-xl-v4",
    "fal-ai/realvisxl",
    "fal-ai/juggernaut-xl-v9",
    "fal-ai/fast-sdxl",
    # tts / audio
    "fal-ai/chatterbox/text-to-speech",
    "fal-ai/vibevoice",
    "fal-ai/zonos",
    "fal-ai/cosyvoice",
    "fal-ai/qwen3-tts",
    "fal-ai/voxcpm",
    # face swap / qwen edit loras
    "fal-ai/face-swap",
    "fal-ai/qwen-image-edit-plus/lora",
    "fal-ai/qwen-image-edit-2511/lora",
    "fal-ai/qwen-image-edit/lora",
)


@app.function(
    image=image,
    secrets=[modal.Secret.from_name("moonfactory-providers")],
    timeout=600,
)
def probe() -> dict:
    import time

    key = os.environ.get("FAL_KEY")
    if not key:
        return {"error": "FAL_KEY not present"}
    # Per-endpoint requests, paced: a batched request 404s if
    # any single id is unknown, and an unpaced burst trips the
    # rate limit (both seen on this probe's first runs).
    out = {}
    for ep in ENDPOINTS:
        url = ("https://api.fal.ai/v1/models/pricing?endpoint_id="
               + urllib.parse.quote(ep, safe=""))
        result = None
        for attempt in range(4):
            req = urllib.request.Request(
                url, headers={"Authorization": f"Key {key}"})
            try:
                with urllib.request.urlopen(req, timeout=30) as resp:
                    result = {"status": resp.status,
                              "body": json.loads(resp.read().decode())}
                break
            except urllib.error.HTTPError as e:
                result = {"status": e.code,
                          "body": e.read().decode()[:300]}
                if e.code != 429:
                    break
            except Exception as e:  # noqa: BLE001
                result = {"status": "error", "body": str(e)[:200]}
                break
            time.sleep(8 * (attempt + 1))
        out[ep] = result
        time.sleep(1.5)
    return out


@app.local_entrypoint()
def main():
    print(json.dumps(probe.remote(), indent=2))
