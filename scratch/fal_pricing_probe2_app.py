"""fal pricing probe, batch 2 (2026-12-04, HF scan wiring
run): variant endpoint ids for candidates whose bare id 404'd
in batch 1, plus a names-only listing of the provider key
names present in moonfactory-providers (names and presence
only; values are never read out). Reads only; no generation.
"""

import os
import urllib.parse
import urllib.request
import json

import modal

app = modal.App("moonfactory-fal-pricing-probe2")
image = modal.Image.debian_slim(python_version="3.12")

ENDPOINTS = (
    "fal-ai/kolors/text-to-image",
    "fal-ai/lumina-image-2.0",
    "fal-ai/bagel/text-to-image",
    "fal-ai/mochi-v1/text-to-video",
    "fal-ai/chroma/text-to-image",
    "fal-ai/qwen-image-edit-2511-multiple-angles",
    "fal-ai/chatterbox",
    "fal-ai/zonos/text-to-speech",
    "fal-ai/cosyvoice3",
    "fal-ai/wan-22-vace-fun-a14b/reference-to-video",
    "fal-ai/wan-22-vace-fun-a14b/pose",
    "fal-ai/wan-22-vace-fun-a14b/depth",
    "fal-ai/wan-vace-14b/outpainting",
    "fal-ai/longcat-video/image-to-video",
    "fal-ai/wan-2.2-s2v",
    "fal-ai/s2v",
    "fal-ai/stable-audio",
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
    key_names = sorted(
        name for name in os.environ
        if name.endswith(("_KEY", "_TOKEN", "_SECRET"))
        or name in ("FAL_KEY",))
    out = {"key_names": key_names}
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
                          "body": e.read().decode()[:200]}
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
