# Moonfactory ComfyUI worker: a Kaggle kernel (script type).
#
# Renders the platform's self hosted generation lanes (the
# house Wan 2.2 video lanes Draft, Production, Effects and
# Uncut, and the house image lane, Z-Image Turbo) on Kaggle's
# free GPU quota instead of the Modal worker, per Jack's
# direction of 2026-11-19: the expensive self hosted lanes and
# the uncensored lanes run where the compute is free.
#
# The shape mirrors the HyperFrames worker beside it: the
# platform queues jobs, wakes this kernel with a version push
# when no heartbeat is fresh, and the kernel claims jobs one at
# a time through the platform's worker endpoints, renders, and
# uploads the finished file back. The worker key rides in
# this family's own tiny private dataset
# (magrify/moonfactory-comfy-key); it is read into memory only.
#
# Models live only in the Modal volume (Jack's single copy
# decision), so a session downloads the model families it
# needs from Hugging Face at job time and verifies every file
# against the manifest baked into this script (byte size for
# every file, sha256 for the assets the Modal staging pinned).
# Kaggle's session disk cannot hold every family at once, so
# families are staged on demand and the least recently used
# family is evicted when the disk needs the room; the shared
# family (text encoder, VAE, clip vision) is never evicted.
#
# The workflow builders below are the Modal worker's builders
# (modal-worker/app.py) carried over function for function, so
# a job renders the identical graph whichever host runs it.
# One deliberate difference: the Uncut lane builds its settled
# distilled_notrigger graph here (the LightX2V distilled
# template with the community NSFW LoRA pair stacked behind it
# at nodes 19 and 20, 4 steps at cfg 1.0, and the caller's
# prompt carried exactly as sent, no trigger token anywhere),
# the routing Jack settled on 2026-11-18 and the Modal worker
# resolves by its own default.
#
# The loop heartbeats from a background thread (renders run
# far longer than the platform's heartbeat staleness window),
# claims queued jobs one at a time, and shuts itself down
# after ten idle minutes plus a hard session cap, so the
# weekly free quota is spent on renders, not on waiting.

import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import traceback
import urllib.parse
from pathlib import Path

import requests

PLATFORM = "https://magrify--moonfactory-api.us-east.modal.run"
INPUT = Path("/kaggle/input")
WORKING = Path("/kaggle/working")
COMFY_DIR = WORKING / "ComfyUI"
# Model staging lives on the session's scratch disk, NOT in
# /kaggle/working: the working volume is capped near 21 GB
# (measured on the first session, 2026-11-19), while the
# model families run 12 to 71 GB staged. The scratch disk is
# the machine's overlay (terabytes free, measured the same
# day) and dies with the session, which the design already
# assumes: models download fresh every session.
SCRATCH = Path("/tmp/moonfactory-comfy")
MODELS_DIR = SCRATCH / "models"
STAGE_DIR = SCRATCH / "stage"

# Baked in by worker-kaggle/build_comfy_kernel.py from the
# repo's workflow files, the Modal worker's own literals, and
# comfy_model_manifest.json. Never edit the generated file.
WORKFLOW_TEMPLATES = json.loads(r'''__TEMPLATES_JSON__''')
MODEL_MANIFEST = json.loads(r'''__MANIFEST_JSON__''')
EFFECTS = {k: tuple(v) for k, v in
           json.loads(r'''__EFFECTS_JSON__''').items()}
LANE_DIMS = json.loads(r'''__LANE_DIMS_JSON__''')
EFFECTS_DIMS = json.loads(r'''__EFFECTS_DIMS_JSON__''')
IMAGE_DIMS = json.loads(r'''__IMAGE_DIMS_JSON__''')
FUN_CAMERA_POSES = tuple(json.loads(r'''__POSES_JSON__'''))
NEGATIVE_PROMPT = json.loads(r'''__NEGATIVE_JSON__''')

LANE_WORKFLOWS = {
    "draft": "draft_i2v_5b.json",
    "production": "prod_i2v_a14b_distilled.json",
    # The Uncut lane on this host builds from the distilled
    # template too: the settled distilled_notrigger graph is
    # that template with the NSFW pair stacked in, built by
    # build_lane_workflow below.
    "nsfw": "prod_i2v_a14b_distilled.json",
}
NSFW_LORA_HIGH = "NSFW-22-H-e8.safetensors"
NSFW_LORA_LOW = "NSFW-22-L-e8.safetensors"
NSFW_LANE = "nsfw"
# Krea 2 Verite (2026-11-21): the lane's baked negative, the
# quality half of the proven test kernel's negative (the
# test's clothing exclusion was proof-only and is not a lane
# default). The positive's trigger words are stamped by the
# platform at queue time, not here.
KREA2_NEGATIVE_PROMPT = (
    "cartoon, anime, illustration, painting, cgi, 3d render, "
    "blurry, deformed, extra limbs, watermark, text")
# LongCat-Image (2026-11-26): the negative from ComfyUI's
# official LongCat text to image template, baked the way the
# Krea lane bakes its own.
LONGCAT_NEGATIVE_PROMPT = (
    "blurry, low resolution, oversaturated, harsh lighting, "
    "messy composition, distorted face, extra fingers, bad "
    "anatomy, cheap jewelry, plastic texture, cartoon, "
    "illustration, anime, watermark, text, logo")
# The HF scan house image lanes (2026-12-04 wiring, kernel
# side landed with the dataset mounts): the four SDXL
# checkpoint lanes share the classic SDXL quality negative,
# baked the way the Krea and LongCat lanes bake theirs.
SDXL_NEGATIVE_PROMPT = (
    "lowres, bad anatomy, bad hands, text, error, missing "
    "fingers, extra digit, fewer digits, cropped, worst "
    "quality, low quality, normal quality, jpeg artifacts, "
    "signature, watermark, username, blurry, artist name")
# Lumina Image 2.0 (2026-12-04): the official example's
# negative, and the system prefix its positive prompts are
# composed with (the example exposes the prefix as part of
# the prompt text; the model was trained with it in place).
LUMINA2_NEGATIVE_PROMPT = "blurry ugly bad"
LUMINA2_PROMPT_PREFIX = (
    "You are an assistant designed to generate superior "
    "images with the superior degree of image-text "
    "alignment based on textual prompts or user prompts. "
    "<Prompt Start> ")
ASPECT_RATIOS = ("9:16", "16:9", "1:1")

# Which model families a job needs on disk before it renders.
JOB_FAMILIES = {
    "draft": ("shared", "draft"),
    "production": ("shared", "a14b"),
    "camera": ("shared", "a14b", "camera"),
    "nsfw": ("shared", "a14b"),
    "effects": ("shared", "effects"),
    "image": ("image",),
    "klein": ("klein",),
    "krea2": ("krea2",),
    "hunyuan15": ("hunyuan15",),
    "longcat": ("longcat",),
    "animate": ("shared", "animate"),
    "animate_mix": ("shared", "animate", "sam3"),
    # The HF scan house image lanes (2026-12-04): one
    # family per lane, staged from the attached Kaggle
    # datasets (see the manifest's dataset field), never
    # downloaded at job time.
    "pony": ("pony",),
    "animagine": ("animagine",),
    "realvis": ("realvis",),
    "juggernaut": ("juggernaut",),
    "lumina2": ("lumina2",),
    "auraflow": ("auraflow",),
}
# Keep at least this much disk free after staging a family.
DISK_RESERVE_BYTES = 6 * 1024 ** 3

IDLE_LIMIT_SECONDS = 600
SESSION_CAP_SECONDS = 5 * 3600
POLL_SECONDS = 20
HEARTBEAT_SECONDS = 60
# One prompt's allowance on this host class: the free T4
# renders the A14B distilled graph in roughly 75 to 90
# minutes (measured on the first proof jobs), so the poll
# timeout sits well past that, bounded by the session cap
# on one side and the platform's six hour running bound on
# the other. Raised 2026-11-30 (Mix completion run): the
# mix graph's full sampler recipe (20 steps, no distill
# LoRA) at the production shape measures about 4.5 hours
# (8,281s for 33 frames at 720p in the standalone
# iterations, so 65 frames runs near 16,300s), and the
# first platform mix proof died at the old 3 hour cap
# with the render still healthy — the job was refunded
# in full. 19,800s (5.5 hours) covers the mix render
# with headroom and stays inside the platform's six
# hour bound.
RENDER_POLL_TIMEOUT = 19800
# The standard video render bound (speed audit, 2026-12-04):
# the 19,800 second figure above is the MIX recipe's own
# bound (its full render is documented at ~4.5 hours in
# build_animate_workflow), and as the universal bound it let
# an ordinary stuck render sit for five and a half hours
# before failing. Every other video path now polls against
# this bound instead: the slowest measured standard render
# is an A14B distilled segment at 75 to 90 minutes, so two
# hours is that plus headroom, and a render stuck past it
# fails clean through the platform's restore path in
# minutes-scale time, not hours.
RENDER_POLL_TIMEOUT_STANDARD = 7_200

STARTED = time.time()


def log(msg):
    print(f"[comfy-worker] {msg}", flush=True)


def find_dataset_file(slug: str, filename: str) -> Path:
    for hit in INPUT.rglob(filename):
        if hit.parent.name == slug:
            return hit
    raise RuntimeError(f"dataset {slug} is not attached (no {filename})")


def read_key() -> str:
    try:
        from kaggle_secrets import UserSecretsClient

        # Per-family key first (MOONFACTORY_COMFY_KEY), then
        # the shared legacy name, then the dataset key file.
        for secret_name in ("MOONFACTORY_COMFY_KEY",
                            "MOONFACTORY_TEMPLATE_KEY"):
            value = UserSecretsClient().get_secret(secret_name)
            if value:
                return value.strip()
    except Exception:
        pass
    key_file = find_dataset_file("moonfactory-comfy-key", "worker_key.txt")
    return key_file.read_text().strip()


KEY = None
HEADERS = {}

def job_headers(claim_token=None):
    """Headers for one claimed job's calls: the worker key
    plus the per-job claim token when the claim issued one.
    A job claimed without a token (platform legacy mode)
    sends the key alone, exactly as before."""
    headers = dict(HEADERS)
    if claim_token:
        headers["X-Claim-Token"] = claim_token
    return headers



NOTE = {"text": "starting", "since": time.time()}
SESSION_ID = None
# Queued house jobs the platform reports on each heartbeat
# (speed audit, 2026-12-04): while work waits in the queue
# this session stays warm instead of taking the idle exit,
# because a job can be unclaimable by this session for a
# stretch (bound to a session that is still shutting down)
# and a cold start on the next claim is the 51 minute median
# wait the audit measured. The count is only trusted fresh:
# a heartbeat answer older than three cycles no longer holds
# the session open.
PENDING = {"count": 0, "at": 0.0}


def set_note(text: str):
    NOTE["text"] = text[:200]
    NOTE["since"] = time.time()
    log(f"phase: {text}")


def heartbeat():
    try:
        resp = requests.post(
            f"{PLATFORM}/api/worker/comfy/heartbeat",
            headers=HEADERS, timeout=20,
            json={"note": NOTE["text"],
                  "session": SESSION_ID,
                  "note_age_s": round(time.time() - NOTE["since"], 1),
                  "session_age_s": round(time.time() - STARTED, 1)})
        if resp.status_code == 200:
            pending = (resp.json() or {}).get("pending")
            if isinstance(pending, int):
                PENDING["count"] = pending
                PENDING["at"] = time.time()
    except Exception:
        pass


def heartbeat_loop():
    while True:
        heartbeat()
        time.sleep(HEARTBEAT_SECONDS)


# ---------------------------------------------------------------------------
# Model staging: download the families a job needs from Hugging
# Face, verify against the manifest, evict cold families when
# the disk needs the room.
# ---------------------------------------------------------------------------

_family_used = {}


def _disk_free() -> int:
    anchor = MODELS_DIR if MODELS_DIR.exists() else SCRATCH.parent
    return shutil.disk_usage(anchor).free


def _family_bytes(family: str) -> int:
    return sum(m["size"] for m in MODEL_MANIFEST
               if m["family"] == family)


def _family_present(family: str) -> bool:
    for m in MODEL_MANIFEST:
        if m["family"] != family:
            continue
        dest = MODELS_DIR / m["dest"]
        if not dest.exists() or dest.stat().st_size != m["size"]:
            return False
    return True


def _evict(family: str):
    for m in MODEL_MANIFEST:
        if m["family"] == family:
            try:
                (MODELS_DIR / m["dest"]).unlink()
            except Exception:
                pass
    _family_used.pop(family, None)
    log(f"evicted model family {family}")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def ensure_families(families) -> int:
    """Stage any missing family from Hugging Face, verified
    against the manifest. Returns how many files were
    downloaded, so the caller can restart ComfyUI when the
    model set changed under it (its file lists are cached)."""
    set_note(f"staging families {list(families)}")
    try:
        import hf_transfer  # noqa: F401

        os.environ["HF_HUB_ENABLE_HF_TRANSFER"] = "1"
    except ImportError:
        pass
    from huggingface_hub import hf_hub_download

    downloaded = 0
    wanted = [f for f in families if not _family_present(f)]
    for family in wanted:
        need = _family_bytes(family)
        while _disk_free() < need + DISK_RESERVE_BYTES:
            candidates = [
                f for f in _family_used
                if f not in families and f != "shared"
            ]
            if not candidates:
                raise RuntimeError(
                    f"not enough disk to stage {family}: needs "
                    f"{need / 1e9:.1f} GB, free {_disk_free() / 1e9:.1f} GB")
            candidates.sort(key=lambda f: _family_used[f])
            _evict(candidates[0])
        for m in MODEL_MANIFEST:
            if m["family"] != family:
                continue
            dest = MODELS_DIR / m["dest"]
            if dest.exists() and dest.stat().st_size == m["size"]:
                continue
            if m.get("dataset"):
                # Pre-mounted weights (Jack, 2026-12-04: the
                # house lanes' files ride attached Kaggle
                # datasets, mounted at kernel start, so a job
                # never waits on a download): link the mounted
                # file into the staging tree. The size is
                # pinned by the manifest; the dataset transit
                # itself is Kaggle's own verified upload, so
                # no hash pass runs on this path (it would
                # cost the very latency the mount exists to
                # save). A missing or short mount falls
                # through to the Hugging Face download below,
                # which stays as the repair path.
                # The dataset API stores a folder's top
                # level only, so a mounted file sits under
                # its basename even when its manifest dest
                # carries a category folder; try the dest
                # path first, then the basename.
                mounted = None
                for cand in (INPUT / m["dataset"] / m["dest"],
                             INPUT / m["dataset"]
                             / Path(m["dest"]).name):
                    if cand.exists() and cand.stat().st_size \
                            == m["size"]:
                        mounted = cand
                        break
                if mounted is not None:
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    if dest.is_symlink() or dest.exists():
                        dest.unlink()
                    os.symlink(mounted, dest)
                    log(f"staged {m['dest']} from dataset "
                        f"{m['dataset']} (mounted, no download)")
                    downloaded += 1
                    continue
                log(f"dataset mount for {m['dest']} missing or "
                    f"short, falling back to download")
            set_note(f"downloading {m['dest']} "
                     f"({m['size'] / 1e9:.1f} GB)")
            log(f"downloading {m['repo']} :: {m['file']}")
            staged = hf_hub_download(
                repo_id=m["repo"], filename=m["file"],
                local_dir=str(STAGE_DIR))
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(staged, dest)
            if dest.stat().st_size != m["size"]:
                raise RuntimeError(
                    f"size mismatch for {m['dest']}: got "
                    f"{dest.stat().st_size}, manifest {m['size']}")
            if m.get("sha256") and _sha256(dest) != m["sha256"]:
                raise RuntimeError(f"sha256 mismatch for {m['dest']}")
            log(f"staged {m['dest']} ({m['size']} bytes)")
            downloaded += 1
        shutil.rmtree(STAGE_DIR, ignore_errors=True)
    for family in families:
        _family_used[family] = time.time()
    return downloaded


# ---------------------------------------------------------------------------
# Workflow builders: the Modal worker's builders, carried over
# function for function (see the header). Templates come from
# the baked WORKFLOW_TEMPLATES instead of /workflows files.
# ---------------------------------------------------------------------------

def build_image_workflow(prompt: str, seed: int, aspect: str = "9:16",
                         prefix: str = ""):
    workflow = json.loads(json.dumps(WORKFLOW_TEMPLATES["z_image_t2i.json"]))
    width, height = IMAGE_DIMS[aspect]
    for node in workflow.values():
        ct = node.get("class_type")
        inputs = node.get("inputs", {})
        if ct == "CLIPTextEncode":
            if inputs.get("text") == "PLACEHOLDER_POSITIVE_PROMPT":
                inputs["text"] = prompt
        elif ct == "KSampler":
            inputs["seed"] = seed
        elif ct == "EmptySD3LatentImage":
            inputs["width"] = width
            inputs["height"] = height
        elif ct == "SaveImage":
            inputs["filename_prefix"] = prefix or "sinclip/api_image"
    return workflow


def build_klein_image_workflow(prompt: str, seed: int,
                               width: int = 1024, height: int = 1024,
                               prefix: str = ""):
    # FLUX.2 Klein 4B (2026-11-20): the Cloudflare free lane's
    # fallback on this worker, the same model on the house
    # ComfyUI pattern. The graph is ComfyUI's official Klein
    # text-to-image template (the distilled subgraph) in API
    # form: the FP8 distilled weights, the Qwen3 4B encoder
    # loaded as type flux2, the Flux2 scheduler at 4 steps,
    # CFG guider at 1.0, and the negative taken as the zeroed
    # positive, exactly as the template wires it. The sold
    # sizes are pixel dimensions, so width and height ride in
    # directly (the scheduler takes them too: its sigmas are
    # resolution dependent).
    workflow = json.loads(
        json.dumps(WORKFLOW_TEMPLATES["flux2_klein_t2i.json"]))
    for node in workflow.values():
        ct = node.get("class_type")
        inputs = node.get("inputs", {})
        if ct == "CLIPTextEncode":
            if inputs.get("text") == "PLACEHOLDER_POSITIVE_PROMPT":
                inputs["text"] = prompt
        elif ct == "RandomNoise":
            inputs["noise_seed"] = seed
        elif ct == "EmptyFlux2LatentImage":
            inputs["width"] = width
            inputs["height"] = height
        elif ct == "Flux2Scheduler":
            inputs["width"] = width
            inputs["height"] = height
        elif ct == "SaveImage":
            inputs["filename_prefix"] = prefix or "sinclip/api_image"
    return workflow


def build_krea2_image_workflow(prompt: str, seed: int,
                               width: int = 832, height: int = 1216,
                               prefix: str = ""):
    # Krea 2 Verite (2026-11-21): the Verite realism LoRA on
    # Comfy-Org's int8 convrot build of Krea-2-Raw, the graph
    # the standalone Kaggle test proved end to end the same
    # day. UNETLoader into LoraLoaderModelOnly at the card's
    # 0.8 strength, the Qwen3VL 4B FP8 encoder loaded as type
    # krea2, the Qwen image VAE, 30 steps at cfg 4.5, euler
    # on the simple scheduler, a real negative (the lane's
    # baked quality negative), and the sold sizes as pixel
    # dimensions, the tested 832x1216 frame leading. The
    # prompt arrives with its trigger words already stamped
    # by the platform.
    workflow = json.loads(
        json.dumps(WORKFLOW_TEMPLATES["krea2_verite_t2i.json"]))
    for node in workflow.values():
        ct = node.get("class_type")
        inputs = node.get("inputs", {})
        if ct == "CLIPTextEncode":
            if inputs.get("text") == "PLACEHOLDER_POSITIVE_PROMPT":
                inputs["text"] = prompt
            elif inputs.get("text") == "PLACEHOLDER_NEGATIVE_PROMPT":
                inputs["text"] = KREA2_NEGATIVE_PROMPT
        elif ct == "KSampler":
            inputs["seed"] = seed
        elif ct == "EmptyLatentImage":
            inputs["width"] = width
            inputs["height"] = height
        elif ct == "SaveImage":
            inputs["filename_prefix"] = prefix or "sinclip/api_image"
    return workflow


def build_hunyuan_workflow(prompt: str, negative: str, seed: int,
                           aspect: str = "9:16", text_only: bool = False,
                           prefix: str = ""):
    # HunyuanVideo 1.5 (2026-11-26): Tencent's 8.3B model as a
    # house lane on this worker, from ComfyUI's official
    # Hunyuan Video 1.5 templates with the super resolution
    # stage left out. The weights are the 480p FP8 distilled
    # builds (the only FP8 builds Comfy-Org ships for these
    # modes, and the size this host class renders in sane
    # time): the text to video graph runs the CFG distilled
    # build at 20 steps with the guidance baked in (CFG 1),
    # the image to video graph runs the step distilled build
    # at 8 steps, both at shift 7 on the template's sampler
    # stack (RandomNoise, CFGGuider, KSamplerSelect euler,
    # BasicScheduler simple, SamplerCustomAdvanced). One
    # segment is 121 frames at 24 fps. The dimensions come
    # from LANE_DIMS like every house lane.
    name = "hunyuan15_t2v.json" if text_only else "hunyuan15_i2v.json"
    workflow = json.loads(json.dumps(WORKFLOW_TEMPLATES[name]))
    prefix = prefix or "sinclip/api_hunyuan15"
    width, height = LANE_DIMS["hunyuan15"][aspect]
    for node in workflow.values():
        ct = node.get("class_type")
        inputs = node.get("inputs", {})
        if ct == "CLIPTextEncode":
            if inputs.get("text") == "PLACEHOLDER_POSITIVE_PROMPT":
                inputs["text"] = prompt
            elif inputs.get("text") == "PLACEHOLDER_NEGATIVE_PROMPT":
                inputs["text"] = negative
        elif ct == "RandomNoise":
            inputs["noise_seed"] = seed
        elif ct == "EmptyHunyuanVideo15Latent":
            inputs["width"] = width
            inputs["height"] = height
        elif ct == "HunyuanVideo15ImageToVideo":
            inputs["width"] = width
            inputs["height"] = height
        elif ct == "SaveVideo":
            inputs["filename_prefix"] = prefix
    return workflow


def build_animate_workflow(prompt: str, negative: str, seed: int,
                           aspect: str = "9:16", length: int = 81,
                           prefix: str = "", mode: str = "move"):
    # Wan 2.2 Animate (2026-11-28, Clone Spec B): the house
    # clone lane. The graph is ComfyUI's official Animate
    # template flattened out of its subgraphs, in Move mode:
    # the character picture is the reference image, and the
    # source video drives it through two DWPose passes over
    # its frames (one face only, one body and hands), both
    # feeding WanAnimateToVideo. The model stack is the
    # template's own: the KJ fp8 Animate build, the LightX2V
    # rank64 step-distill LoRA and the Animate relight LoRA
    # stacked at strength 1, ModelSamplingSD3 shift 8, and
    # the distilled sampler recipe (6 steps, cfg 1, euler,
    # simple). One graph renders the whole driving video:
    # length is the source's frame count at 16 fps snapped
    # to 4n+1, computed by the caller. Dimensions come from
    # the production lane's table, the lane this job rides.
    # Mix mode (2026-11-29, clone completion run; recipe
    # completed 2026-11-30): the same graph plus the
    # template's own in-place wiring — WanAnimateToVideo
    # also takes source frames as background_video and a
    # character_mask over them, so the character performs
    # inside the source's own scene. The mask is
    # automatic: the pinned ComfyUI's core SAM3 nodes
    # segment the scaled frames from the text prompt
    # "person" (SAM3_Detect over the frame batch, the
    # checkpoint and its CLIP both from
    # sam3.1_multiplex_fp16, the shape ComfyUI's own SAM3
    # blueprint ships). No points, no editor, no per-job
    # input — the hand-seeded SAM2 mask that kept Mix out
    # of v1 is not in this path. Three further pieces the
    # mix proofs proved necessary (2026-11-30, six
    # standalone Kaggle iterations at $0): the background
    # frames are ERASED to black under the grown mask
    # before the node encodes them, so the source dancer
    # is in no conditioning stream; the mix graph runs
    # the full sampler recipe (no step-distill LoRA, 20
    # steps, cfg 6) instead of the distilled Move
    # recipe; and the caller letterboxes the reference
    # picture to the frame aspect before the job runs
    # (see run_animate_job), because the node center-
    # crops the reference to the frame and a portrait
    # character photo loses its face to that crop — with
    # the crop, every generated face was invented from
    # the source dancer's face stream; padded, the
    # reference character herself generates. The mask
    # polarity and all three fixes are pinned in the
    # mix block below and in the job runner.
    workflow = json.loads(
        json.dumps(WORKFLOW_TEMPLATES["wan_animate.json"]))
    width, height = LANE_DIMS["production"][aspect]
    for node in workflow.values():
        ct = node.get("class_type")
        inputs = node.get("inputs", {})
        if ct == "CLIPTextEncode":
            if inputs.get("text") == "PLACEHOLDER_POSITIVE_PROMPT":
                inputs["text"] = prompt
            elif inputs.get("text") == "PLACEHOLDER_NEGATIVE_PROMPT":
                inputs["text"] = negative
        elif ct == "KSampler":
            inputs["seed"] = seed
        elif ct == "WanAnimateToVideo":
            inputs["width"] = width
            inputs["height"] = height
            inputs["length"] = length
        elif ct == "ImageScale":
            inputs["width"] = width
            inputs["height"] = height
        elif ct == "VHS_VideoCombine":
            inputs["filename_prefix"] = prefix or "sinclip/api_animate"
    if mode == "mix":
        for node in workflow.values():
            ct = node.get("class_type")
            if ct == "WanAnimateToVideo":
                node["inputs"]["background_video"] = ["31", 0]
                node["inputs"]["character_mask"] = ["30", 0]
            elif ct == "LoraLoaderModelOnly" and str(
                    node["inputs"].get("lora_name", "")).startswith(
                        "WanAnimate_relight"):
                # Mix runs the full sampler recipe, not the
                # distilled one (2026-11-30, mix completion
                # run): the LightX2V step-distill LoRA (node
                # 8, deleted below) comes out of the chain and
                # the relight LoRA stacks straight onto the
                # fp8 UNET. Six steps at cfg 1 left the
                # distilled model passing the conditioning
                # latent through, the source dancer included;
                # twenty steps at cfg 6 gives the reference
                # image and the mask their trained force.
                node["inputs"]["model"] = ["7", 0]
            elif ct == "KSampler":
                node["inputs"]["steps"] = 20
                node["inputs"]["cfg"] = 6.0
        workflow.pop("8", None)
        workflow["23"] = {
            "class_type": "CheckpointLoaderSimple",
            "inputs": {"ckpt_name":
                       "sam3.1_multiplex_fp16.safetensors"},
        }
        workflow["24"] = {
            "class_type": "CLIPTextEncode",
            "inputs": {"clip": ["23", 1], "text": "person"},
        }
        workflow["25"] = {
            "class_type": "SAM3_Detect",
            "inputs": {
                "model": ["23", 0],
                "image": ["4", 0],
                "conditioning": ["24", 0],
                "threshold": 0.5,
                "refine_iterations": 2,
                "individual_masks": False,
            },
        }
        # Debug readback (2026-11-29, clone completion
        # run): the mask also goes to pictures next to the
        # render, so the kernel can measure how much of the
        # frame it covers. The first mix proof came back as
        # the source video re-encoded (mean frame diff
        # under 4 against 60+ for a real render), which is
        # what an empty mask produces: nothing marked for
        # generation, the whole frame kept as background.
        workflow["26"] = {
            "class_type": "MaskToImage",
            "inputs": {"mask": ["25", 0]},
        }
        workflow["27"] = {
            "class_type": "SaveImage",
            "inputs": {"images": ["26", 0],
                       "filename_prefix":
                           (prefix or "sinclip/api_animate")
                           + "_mask"},
        }
        # The mask chain (2026-11-30, mix completion run).
        # The polarity question is settled by the pinned
        # node's own source (comfy_extras/nodes_wan.py at
        # 7c78b56): WanAnimateToVideo starts the motion
        # span's concat mask at ones and copies the
        # character_mask into it, and WanImageToVideo in
        # the same file sets the KNOWN start frames to 0.0
        # in that mask — 0 anchors a region to the concat
        # latent, 1 marks it to generate. So the mask the
        # node consumes must read 0 on the background and
        # 1 on the person: the SAM3 segmentation's own
        # polarity, grown so the generated region fully
        # covers the figure. (The 2026-11-29 inversion is
        # reversed: its key observation, the background
        # regenerating hardest where the fed mask read 1,
        # is what 1 = generate predicts, and the straight
        # proofs' copy of the dancer is explained by the
        # two defects fixed alongside — his pixels still
        # sat in the background latent, and the distilled
        # sampler passed that latent through.)
        workflow["30"] = {
            "class_type": "GrowMask",
            "inputs": {"mask": ["25", 0],
                       "expand": max(8, round(width / 80)),
                       "tapered_corners": True},
        }
        # Erasure: the person region of the background
        # frames is filled BLACK, so no stream reaching
        # the graph carries the source dancer — the
        # background latent is erased where he stood, and
        # the pose and face streams are DWPose drawings on
        # black. The fill color is load-bearing and is the
        # official Wan2.2 replacement pipeline's own
        # choice (its background plate is frame*(1-mask),
        # which is black in the hole): the 2026-11-30
        # iteration run proved it both ways at $0 — with
        # a 0.5 gray fill the sampler passes the erased
        # frames through untouched and delivers a gray
        # mannequin (out-vs-erased inside the mask 2.50 on
        # the distilled recipe, 7.49 on the full one),
        # because a gray region reads as a gray person
        # standing there; with black the region generates
        # the reference character. The composite's source
        # is a single black frame; ImageCompositeMasked
        # repeats it across the batch.
        workflow["29"] = {
            "class_type": "EmptyImage",
            "inputs": {"width": width, "height": height,
                       "batch_size": 1, "color": 0},
        }
        workflow["31"] = {
            "class_type": "ImageCompositeMasked",
            "inputs": {"destination": ["4", 0],
                       "source": ["29", 0],
                       "x": 0, "y": 0,
                       "resize_source": False,
                       "mask": ["30", 0]},
        }
        # The erased frames are also saved next to the
        # render, the same observability the mask readback
        # gave the last run: a proof can be checked for
        # whether the dancer was actually erased before
        # the sampler ever ran.
        workflow["32"] = {
            "class_type": "SaveImage",
            "inputs": {"images": ["31", 0],
                       "filename_prefix":
                           (prefix or "sinclip/api_animate")
                           + "_erased"},
        }
    return workflow


def build_longcat_image_workflow(prompt: str, seed: int,
                                 width: int = 1024, height: int = 1024,
                                 prefix: str = ""):
    # LongCat-Image (2026-11-26): Meituan's 6B text to image
    # model (Apache 2.0), the graph from ComfyUI's official
    # LongCat template flattened out of its subgraph: the
    # BF16 weights, the Qwen2.5 VL 7B encoder loaded as type
    # longcat_image, the Flux AE VAE, CFG Norm at 1, Flux
    # Guidance at 4 on both conditionings, 20 steps at cfg 4,
    # euler on the simple scheduler, and the template's own
    # negative baked in. The sold sizes are pixel dimensions,
    # so width and height ride in directly.
    workflow = json.loads(
        json.dumps(WORKFLOW_TEMPLATES["longcat_t2i.json"]))
    for node in workflow.values():
        ct = node.get("class_type")
        inputs = node.get("inputs", {})
        if ct == "CLIPTextEncode":
            if inputs.get("text") == "PLACEHOLDER_POSITIVE_PROMPT":
                inputs["text"] = prompt
            elif inputs.get("text") == "PLACEHOLDER_NEGATIVE_PROMPT":
                inputs["text"] = LONGCAT_NEGATIVE_PROMPT
        elif ct == "KSampler":
            inputs["seed"] = seed
        elif ct == "EmptySD3LatentImage":
            inputs["width"] = width
            inputs["height"] = height
        elif ct == "SaveImage":
            inputs["filename_prefix"] = prefix or "sinclip/api_image"
    return workflow


def build_sdxl_image_workflow(template: str, prompt: str, seed: int,
                              width: int = 1024, height: int = 1024,
                              prefix: str = ""):
    # The shared SDXL checkpoint graph (2026-12-04): one
    # CheckpointLoaderSimple graph serves all four SDXL
    # house lanes; each lane's template file differs only
    # in the checkpoint it names and the sampler recipe its
    # model card prescribes, both baked into the template.
    # The classic SDXL quality negative is baked the way
    # the Krea and LongCat negatives are. The sold sizes
    # are pixel dimensions, so width and height ride in
    # directly.
    workflow = json.loads(json.dumps(WORKFLOW_TEMPLATES[template]))
    for node in workflow.values():
        ct = node.get("class_type")
        inputs = node.get("inputs", {})
        if ct == "CLIPTextEncode":
            if inputs.get("text") == "PLACEHOLDER_POSITIVE_PROMPT":
                inputs["text"] = prompt
            elif inputs.get("text") == "PLACEHOLDER_NEGATIVE_PROMPT":
                inputs["text"] = SDXL_NEGATIVE_PROMPT
        elif ct == "KSampler":
            inputs["seed"] = seed
        elif ct == "EmptyLatentImage":
            inputs["width"] = width
            inputs["height"] = height
        elif ct == "SaveImage":
            inputs["filename_prefix"] = prefix or "sinclip/api_image"
    return workflow


def build_pony_image_workflow(prompt: str, seed: int,
                              width: int = 1024, height: int = 1024,
                              prefix: str = ""):
    # Pony Diffusion V6 XL (2026-12-04): PurpleSmartAI's
    # SDXL fine-tune (CDLA-Permissive-2.0), the card's own
    # recipe baked into the template (Euler ancestral,
    # 25 steps, cfg 7).
    return build_sdxl_image_workflow(
        "pony_t2i.json", prompt, seed, width, height, prefix)


def build_animagine_image_workflow(prompt: str, seed: int,
                                   width: int = 1024,
                                   height: int = 1024,
                                   prefix: str = ""):
    # Animagine XL 4.0 (2026-12-04): Cagliostro Labs'
    # anime SDXL (OpenRAIL++), the card's recipe baked
    # into the template (Euler ancestral, 25 steps, cfg 5).
    return build_sdxl_image_workflow(
        "animagine_t2i.json", prompt, seed, width, height, prefix)


def build_realvis_image_workflow(prompt: str, seed: int,
                                 width: int = 1024,
                                 height: int = 1024,
                                 prefix: str = ""):
    # RealVisXL V5.0 (2026-12-04): SG161222's photoreal
    # SDXL (OpenRAIL++), the card's recipe baked into the
    # template (DPM++ 2M Karras, 30 steps, cfg 6).
    return build_sdxl_image_workflow(
        "realvis_t2i.json", prompt, seed, width, height, prefix)


def build_juggernaut_image_workflow(prompt: str, seed: int,
                                    width: int = 1024,
                                    height: int = 1024,
                                    prefix: str = ""):
    # Juggernaut XL v9 (2026-12-04): RunDiffusion's
    # cinematic photoreal SDXL (CreativeML OpenRAIL-M),
    # the card's recipe baked into the template (DPM++ 2M
    # Karras, 30 steps, cfg 6).
    return build_sdxl_image_workflow(
        "juggernaut_t2i.json", prompt, seed, width, height, prefix)


def build_lumina2_image_workflow(prompt: str, seed: int,
                                 width: int = 1024,
                                 height: int = 1024,
                                 prefix: str = ""):
    # Lumina Image 2.0 (2026-12-04): Alpha-VLLM's 2.6B
    # text to image model (Apache-2.0), the split-file
    # form of Comfy-Org's official example: the BF16
    # diffusion model, the Gemma 2 2B encoder loaded as
    # type lumina2, the Flux AE VAE, ModelSamplingAuraFlow
    # at the example's shift 6, res_multistep on the
    # simple scheduler at 25 steps and cfg 4. The
    # positive carries the official example's system
    # prefix (the model was trained with it in place) and
    # the negative is the example's own, both baked here
    # the way the Krea lane bakes its stamps.
    workflow = json.loads(
        json.dumps(WORKFLOW_TEMPLATES["lumina2_t2i.json"]))
    for node in workflow.values():
        ct = node.get("class_type")
        inputs = node.get("inputs", {})
        if ct == "CLIPTextEncode":
            if inputs.get("text") == "PLACEHOLDER_POSITIVE_PROMPT":
                inputs["text"] = LUMINA2_PROMPT_PREFIX + prompt
            elif inputs.get("text") == "PLACEHOLDER_NEGATIVE_PROMPT":
                inputs["text"] = LUMINA2_NEGATIVE_PROMPT
        elif ct == "KSampler":
            inputs["seed"] = seed
        elif ct == "EmptySD3LatentImage":
            inputs["width"] = width
            inputs["height"] = height
        elif ct == "SaveImage":
            inputs["filename_prefix"] = prefix or "sinclip/api_image"
    return workflow


def build_auraflow_image_workflow(prompt: str, seed: int,
                                  width: int = 1024,
                                  height: int = 1024,
                                  prefix: str = ""):
    # AuraFlow v0.3 (2026-12-04): fal's fully open
    # flow-matching model (Apache-2.0), fal's own ComfyUI
    # workflow shape: the all-in-one checkpoint (model,
    # encoder and VAE in one file), ModelSamplingAuraFlow
    # at shift 1.73, uni_pc on the normal scheduler at
    # 25 steps and cfg 3.5, and the empty negative the
    # reference workflow ships.
    workflow = json.loads(
        json.dumps(WORKFLOW_TEMPLATES["auraflow_t2i.json"]))
    for node in workflow.values():
        ct = node.get("class_type")
        inputs = node.get("inputs", {})
        if ct == "CLIPTextEncode":
            if inputs.get("text") == "PLACEHOLDER_POSITIVE_PROMPT":
                inputs["text"] = prompt
        elif ct == "KSampler":
            inputs["seed"] = seed
        elif ct == "EmptyLatentImage":
            inputs["width"] = width
            inputs["height"] = height
        elif ct == "SaveImage":
            inputs["filename_prefix"] = prefix or "sinclip/api_image"
    return workflow


def build_lane_workflow(lane: str, prompt: str, negative: str, seed: int,
                        aspect: str = "9:16", text_only: bool = False,
                        prefix: str = ""):
    workflow = json.loads(json.dumps(WORKFLOW_TEMPLATES[LANE_WORKFLOWS[lane]]))
    prefix = prefix or f"sinclip/api_{lane}"
    width, height = LANE_DIMS[lane][aspect]
    for node in workflow.values():
        ct = node.get("class_type")
        inputs = node.get("inputs", {})
        if ct == "CLIPTextEncode":
            if inputs.get("text") == "PLACEHOLDER_POSITIVE_PROMPT":
                inputs["text"] = prompt
            elif inputs.get("text") == "PLACEHOLDER_NEGATIVE_PROMPT":
                inputs["text"] = negative
        elif ct == "KSampler":
            inputs["seed"] = seed
        elif ct == "KSamplerAdvanced":
            inputs["noise_seed"] = seed
        elif ct == "WanImageToVideo":
            inputs["width"] = width
            inputs["height"] = height
            if text_only:
                inputs.pop("start_image", None)
        elif ct == "VHS_VideoCombine":
            inputs["filename_prefix"] = prefix
    if lane == NSFW_LANE:
        # The settled distilled_notrigger graph (Jack,
        # 2026-11-18): the distilled template carries its
        # LightX2V pair as authored (nodes 17 and 18, high
        # noise and low noise); the NSFW pair stacks behind
        # that pair at the next free node ids (19 and 20 on
        # this template), H behind the high noise expert's
        # LightX2V node and L behind the low noise one,
        # strength 1.0, and each ModelSamplingSD3 is rewired
        # through its expert's NSFW node: UNET, LightX2V,
        # NSFW, sampling. The prompt is the caller's words
        # exactly as sent: no trigger token is prepended on
        # this host, ever (the token typeset itself onto the
        # picture on the distilled recipe; that is why the
        # settled routing drops it).
        high_lora = low_lora = None
        for nid, n in workflow.items():
            if n.get("class_type") != "LoraLoaderModelOnly":
                continue
            name = str(n.get("inputs", {}).get("lora_name") or "")
            if "lightx2v" in name and "high_noise" in name:
                high_lora = nid
            elif "lightx2v" in name and "low_noise" in name:
                low_lora = nid
        if high_lora is None or low_lora is None:
            raise RuntimeError(
                "distilled template does not carry its LightX2V pair")
        used = {int(n) for n in workflow if str(n).isdigit()}
        high_nsfw = str(max(used) + 1)
        low_nsfw = str(max(used) + 2)
        workflow[high_nsfw] = {
            "class_type": "LoraLoaderModelOnly",
            "inputs": {
                "lora_name": NSFW_LORA_HIGH,
                "model": [high_lora, 0], "strength_model": 1.0,
            },
        }
        workflow[low_nsfw] = {
            "class_type": "LoraLoaderModelOnly",
            "inputs": {
                "lora_name": NSFW_LORA_LOW,
                "model": [low_lora, 0], "strength_model": 1.0,
            },
        }
        for node in workflow.values():
            if node.get("class_type") == "ModelSamplingSD3":
                src = node.get("inputs", {}).get("model") or []
                if src and str(src[0]) == str(high_lora):
                    node["inputs"]["model"] = [high_nsfw, 0]
                elif src and str(src[0]) == str(low_lora):
                    node["inputs"]["model"] = [low_nsfw, 0]
    if text_only:
        for nid in [k for k, n in workflow.items()
                    if n.get("class_type") == "LoadImage"]:
            del workflow[nid]
    return workflow


def build_firstlast_workflow(prompt: str, negative: str, seed: int,
                             aspect: str = "9:16", prefix: str = ""):
    workflow = json.loads(
        json.dumps(WORKFLOW_TEMPLATES["firstlast_chain.json"]))
    width, height = LANE_DIMS["production"][aspect]
    workflow["19"] = {
        "class_type": "LoraLoaderModelOnly",
        "inputs": {
            "lora_name": "wan2.2_i2v_lightx2v_4steps_lora_v1_high_noise.safetensors",
            "model": ["1", 0], "strength_model": 1.0,
        },
    }
    workflow["20"] = {
        "class_type": "LoraLoaderModelOnly",
        "inputs": {
            "lora_name": "wan2.2_i2v_lightx2v_4steps_lora_v1_low_noise.safetensors",
            "model": ["2", 0], "strength_model": 1.0,
        },
    }
    for node in workflow.values():
        ct = node.get("class_type")
        inputs = node.get("inputs", {})
        if ct == "CLIPTextEncode":
            if inputs.get("text") == "PLACEHOLDER_POSITIVE_PROMPT":
                inputs["text"] = prompt
            elif inputs.get("text") == "PLACEHOLDER_NEGATIVE_PROMPT":
                inputs["text"] = negative
        elif ct == "ModelSamplingSD3":
            inputs["model"] = [("19" if inputs.get("model") == ["1", 0]
                                else "20"), 0]
        elif ct == "WanFirstLastFrameToVideo":
            inputs["width"] = width
            inputs["height"] = height
        elif ct == "KSamplerAdvanced":
            inputs["noise_seed"] = seed
            inputs["cfg"] = 1.0
            inputs["steps"] = 4
            if inputs.get("start_at_step") == 0:
                inputs["end_at_step"] = 2
            else:
                inputs["start_at_step"] = 2
                inputs["end_at_step"] = 4
        elif ct == "VHS_VideoCombine":
            inputs["filename_prefix"] = prefix or "sinclip/api_firstlast"
    return workflow


def build_fun_camera_workflow(prompt: str, negative: str, seed: int,
                              camera_pose: str, camera_speed: float = 1.0,
                              aspect: str = "9:16", prefix: str = "",
                              camera_recipe: str = "distilled"):
    if camera_recipe not in ("distilled", "stock", "mid"):
        raise ValueError(f"unknown camera_recipe: {camera_recipe}")
    workflow = json.loads(
        json.dumps(WORKFLOW_TEMPLATES["fun_camera_i2v.json"]))
    width, height = LANE_DIMS["production"][aspect]
    for node in workflow.values():
        ct = node.get("class_type")
        inputs = node.get("inputs", {})
        if ct == "CLIPTextEncode":
            if inputs.get("text") == "PLACEHOLDER_POSITIVE_PROMPT":
                inputs["text"] = prompt
            elif inputs.get("text") == "PLACEHOLDER_NEGATIVE_PROMPT":
                inputs["text"] = negative
        elif ct == "WanCameraEmbedding":
            inputs["camera_pose"] = camera_pose
            inputs["speed"] = camera_speed
            inputs["width"] = width
            inputs["height"] = height
        elif ct == "LoraLoaderModelOnly":
            if camera_recipe == "distilled":
                inputs["strength_model"] = 1.0
            elif camera_recipe == "mid":
                inputs["strength_model"] = 0.5
        elif ct == "KSamplerAdvanced":
            inputs["noise_seed"] = seed
            if camera_recipe == "distilled":
                inputs["cfg"] = 1.0
                inputs["steps"] = 4
                if inputs.get("start_at_step") == 0:
                    inputs["end_at_step"] = 2
                else:
                    inputs["start_at_step"] = 2
                    inputs["end_at_step"] = 4
            elif camera_recipe == "mid":
                inputs["cfg"] = 2.0
                inputs["steps"] = 10
                if inputs.get("start_at_step") == 0:
                    inputs["end_at_step"] = 5
                else:
                    inputs["start_at_step"] = 5
                    inputs["end_at_step"] = 10
        elif ct == "VHS_VideoCombine":
            inputs["filename_prefix"] = prefix or "sinclip/api_funcamera"
    return workflow


def build_effects_workflow(subject: str, negative: str, seed: int,
                           effect: str, aspect: str = "9:16",
                           prefix: str = ""):
    lora_name, template = EFFECTS[effect]
    workflow = json.loads(
        json.dumps(WORKFLOW_TEMPLATES["effects_i2v.json"]))
    width, height = EFFECTS_DIMS[aspect]
    prompt = template.replace("{subject}", subject)
    for node in workflow.values():
        ct = node.get("class_type")
        inputs = node.get("inputs", {})
        if ct == "CLIPTextEncode":
            if inputs.get("text") == "PLACEHOLDER_POSITIVE_PROMPT":
                inputs["text"] = prompt
            elif inputs.get("text") == "PLACEHOLDER_NEGATIVE_PROMPT":
                inputs["text"] = negative
        elif ct == "LoraLoaderModelOnly":
            if inputs.get("lora_name") == "PLACEHOLDER_EFFECT_LORA":
                inputs["lora_name"] = lora_name
            else:
                inputs["strength_model"] = 1.0
        elif ct == "KSampler":
            inputs["seed"] = seed
            inputs["steps"] = 6
            inputs["cfg"] = 1.0
            inputs["sampler_name"] = "euler"
        elif ct == "WanImageToVideo":
            inputs["width"] = width
            inputs["height"] = height
        elif ct == "VHS_VideoCombine":
            inputs["filename_prefix"] = prefix or "sinclip/api_effects"
    return workflow


# ---------------------------------------------------------------------------
# ComfyUI: cloned into the session, launched headless on the
# local port, driven through its HTTP API exactly as the Modal
# worker's class drives it. Low VRAM mode is on: Kaggle's free
# GPUs carry 16 GB, a class below the Modal worker's L40S, and
# the A14B fp8 experts only fit with offloading.
# ---------------------------------------------------------------------------

COMFY_BASE = "http://127.0.0.1:8188"
_comfy_proc = None


def setup_comfy() -> dict:
    info = {"gpu": None, "torch": None, "disk_free_gb": None}
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total",
             "--format=csv,noheader"],
            capture_output=True, text=True, timeout=30)
        info["gpu"] = ((out.stdout or "").strip().splitlines()
                       or [None])[0]
    except Exception:
        pass
    log(f"gpu: {info['gpu']}")
    info["disk_free_gb"] = round(_disk_free() / 1e9, 1)
    log(f"disk free at start: {info['disk_free_gb']} GB")
    if not (COMFY_DIR / "main.py").exists():
        log("cloning ComfyUI")
        subprocess.run(
            ["git", "clone",
             "https://github.com/comfyanonymous/ComfyUI.git",
             str(COMFY_DIR)], check=True, timeout=900)
        # Pin the clone to a commit: a floating HEAD clone
        # would run whatever upstream serves on session day.
        subprocess.run(
            ["git", "-C", str(COMFY_DIR), "checkout", "-q",
             "7c78b5641ab2d6cb7f7766a183a8a43a59de0a8b"], check=True, timeout=300)
    # The clone persists in the working volume between
    # sessions but pip installs land in the session's own
    # environment, which does not: the requirements install
    # runs every session (pip skips what is already
    # satisfied). The second live session died on exactly
    # this, ComfyUI up against a missing torchsde.
    req = (COMFY_DIR / "requirements.txt").read_text().splitlines()
    try:
        import torch

        info["torch"] = torch.__version__
        if not torch.cuda.is_available():
            raise RuntimeError("torch is present but CUDA is not")
        # The session image's torch drives ComfyUI fine and
        # reinstalling it would eat the session; drop the
        # torch lines from the requirements instead. Matched
        # by exact package name: a prefix match also drops
        # torchsde, which ComfyUI imports at startup (the
        # third live session died on exactly that).
        def _pkg_name(line):
            return line.strip().lower().split("=")[0].split(
                "<")[0].split(">")[0].split("[")[0].strip()

        req = [ln for ln in req
               if _pkg_name(ln) not in (
                   "torch", "torchvision", "torchaudio")]
        log(f"using the session image's torch {info['torch']}")
    except ImportError:
        log("no torch in the session image, installing from "
            "ComfyUI's requirements")
    # Both requirements installs (ComfyUI's own and the
    # VideoHelperSuite's) read files inside clones pinned to
    # commits above, so their contents are transitively
    # pinned by those checkouts.
    req_path = WORKING / "comfy-requirements.txt"
    req_path.write_text("\n".join(req))
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "-q",
         "-r", str(req_path)], check=True, timeout=1800)
    vhs = COMFY_DIR / "custom_nodes" / "ComfyUI-VideoHelperSuite"
    if not vhs.exists():
        subprocess.run(
            ["git", "clone",
             "https://github.com/Kosinkadink/ComfyUI-VideoHelperSuite.git",
             str(vhs)], check=True, timeout=600)
        subprocess.run(
            ["git", "-C", str(vhs), "checkout", "-q",
             "775ae691ecbab6a6d09a2c186f95d130cf8a10d3"], check=True, timeout=300)
    vhs_req = vhs / "requirements.txt"
    if vhs_req.exists():
        subprocess.run(
            [sys.executable, "-m", "pip", "install", "-q",
             "-r", str(vhs_req)], check=True, timeout=900)
    # comfyui_controlnet_aux carries the DWPose preprocessor
    # the Animate lane's pose and face passes run on
    # (2026-11-28, Clone Spec B). Pinned to the commit the
    # official Animate template's nodes were authored
    # against; its own model files (the yolox detector and
    # the DWPose estimator) download into the pack's ckpts
    # directory on first use, inside this same clone.
    aux = COMFY_DIR / "custom_nodes" / "comfyui_controlnet_aux"
    if not aux.exists():
        subprocess.run(
            ["git", "clone",
             "https://github.com/Fannovel16/comfyui_controlnet_aux.git",
             str(aux)], check=True, timeout=600)
        subprocess.run(
            ["git", "-C", str(aux), "checkout", "-q",
             "59b027e088c1c8facf7258f6e392d16d204b4d27"],
            check=True, timeout=300)
    aux_req = aux / "requirements.txt"
    if aux_req.exists():
        subprocess.run(
            [sys.executable, "-m", "pip", "install", "-q",
             "-r", str(aux_req)], check=True, timeout=900)
    if not shutil.which("ffmpeg"):
        # The combine nodes shell out to ffmpeg; where the
        # session image lacks it, drop in the static binary
        # imageio-ffmpeg ships and put it on PATH for every
        # child process.
        log("no ffmpeg on PATH, installing imageio-ffmpeg")
        subprocess.run(
            [sys.executable, "-m", "pip", "install", "-q",
             "imageio-ffmpeg==0.8.1"], check=True, timeout=600)
        import imageio_ffmpeg

        bin_dir = WORKING / "bin"
        bin_dir.mkdir(parents=True, exist_ok=True)
        target = bin_dir / "ffmpeg"
        shutil.copy(imageio_ffmpeg.get_ffmpeg_exe(), target)
        target.chmod(0o755)
        os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ["PATH"]
        log(f"ffmpeg ready at {target}")
    # Point ComfyUI's model categories at the staged families,
    # the Modal worker's symlink pattern.
    models_dir = COMFY_DIR / "models"
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    for category in ("diffusion_models", "text_encoders", "vae",
                     "clip_vision", "loras", "checkpoints"):
        target = MODELS_DIR / category
        target.mkdir(parents=True, exist_ok=True)
        link = models_dir / category
        if link.is_symlink() or link.exists():
            if link.is_dir() and not link.is_symlink():
                shutil.rmtree(link)
            else:
                link.unlink()
        os.symlink(target, link)
    start_comfy()
    return info


COMFY_LOG = WORKING / "comfyui.log"

# Launch flag sets, tried in order (2026-11-28, the render
# speed pass). The A14B experts are 14 GB each on a 16 GB
# card, so every step streams weights from system RAM over
# PCIe; --lowvram is what makes that fit at all, and
# --async-offload overlaps the streaming with compute
# instead of serializing them. The pinned ComfyUI build may
# predate the flag, and an unknown flag kills the process at
# startup, so the first set that actually serves the API
# wins and today's known-good set is the final fallback: a
# build without the flag boots exactly as it did before.
COMFY_FLAG_SETS = (
    ("--lowvram", "--async-offload"),
    ("--lowvram",),
)


def _comfy_wait_up(timeout: float) -> bool:
    """Wait for the ComfyUI API of the process just launched.
    False when the process died or the window ran out."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if _comfy_proc.poll() is not None:
            return False
        try:
            r = requests.get(f"{COMFY_BASE}/system_stats",
                             timeout=5)
            if r.status_code == 200:
                return True
        except requests.RequestException:
            pass
        time.sleep(3)
    return False


def start_comfy():
    global _comfy_proc
    for flags in COMFY_FLAG_SETS:
        log_fh = open(COMFY_LOG, "ab")
        _comfy_proc = subprocess.Popen(
            [sys.executable, "main.py", "--listen", "127.0.0.1",
             "--port", "8188", *flags, "--disable-auto-launch"],
            cwd=str(COMFY_DIR),
            stdout=log_fh, stderr=subprocess.STDOUT)
        # A flag the pinned build does not know kills the
        # process inside seconds; a slow first boot gets the
        # long window only on the final, known-good set.
        window = 600 if flags == COMFY_FLAG_SETS[-1] else 120
        if _comfy_wait_up(window):
            log(f"ComfyUI is up (flags: {' '.join(flags)})")
            return
        tail = ""
        try:
            tail = COMFY_LOG.read_bytes()[-3000:].decode(
                "utf-8", "replace")
        except Exception:
            pass
        log(f"ComfyUI did not come up with flags {flags}; "
            f"log tail: {tail[-400:]}")
        try:
            _comfy_proc.kill()
        except Exception:
            pass
    raise RuntimeError("ComfyUI API did not come up in time")


def restart_comfy():
    """Restart ComfyUI after new models were staged, so its
    cached file lists see them."""
    global _comfy_proc
    log("restarting ComfyUI for newly staged models")
    try:
        _comfy_proc.terminate()
        _comfy_proc.wait(timeout=30)
    except Exception:
        try:
            _comfy_proc.kill()
        except Exception:
            pass
    start_comfy()


def check_nodes(workflow: dict):
    """Fail the job clean, naming the node, when this ComfyUI
    build does not register a class the workflow needs.

    A slow answer is not a missing node (2026-11-28, the
    Spec B proof): the first Animate jobs died on a bare
    15s read timeout from this check and from the history
    poll below. ComfyUI's server stalls well past 15s
    while it is busy (a restart settling, a heavy graph
    executing, an 18 GB model loading), and a stalled
    request says nothing about the registry. Transport
    failures retry with patience; only a completed
    response that lacks the class names it missing."""
    wanted = {n.get("class_type") for n in workflow.values()}
    for ct in sorted(wanted):
        got = None
        answered = False
        for _attempt in range(5):
            try:
                r = requests.get(
                    f"{COMFY_BASE}/object_info/{ct}", timeout=60)
            except requests.exceptions.RequestException:
                time.sleep(5)
                continue
            answered = True
            got = r.json().get(ct) if r.status_code == 200 \
                else None
            break
        if answered and not got:
            raise RuntimeError(f"ComfyUI node not registered: {ct}")
        if not answered:
            raise RuntimeError(
                f"ComfyUI did not answer for node check: {ct}")


def run_workflow(workflow: dict, image_bytes=None, image_name: str = "",
                 images: dict = None,
                 timeout: float = RENDER_POLL_TIMEOUT_STANDARD) -> bytes:
    """Submit one patched workflow and return the produced
    video as bytes. The Modal worker's run_workflow, verbatim
    in shape. The poll bound defaults to the standard render
    bound; the mix recipe passes its own long bound, the one
    path whose measured render runs to hours."""
    import uuid

    input_dir = COMFY_DIR / "input"
    input_dir.mkdir(parents=True, exist_ok=True)
    if images:
        for name, data in images.items():
            (input_dir / name).write_bytes(data)
    elif image_bytes is not None:
        (input_dir / image_name).write_bytes(image_bytes)

    payload = {"prompt": workflow, "client_id": str(uuid.uuid4())}
    r = requests.post(f"{COMFY_BASE}/prompt", json=payload, timeout=30)
    if r.status_code != 200:
        raise RuntimeError(
            f"ComfyUI /prompt returned {r.status_code}: {r.text[:2000]}")
    data = r.json()
    set_note(f"rendering prompt {data.get('prompt_id')}")
    if data.get("node_errors"):
        raise RuntimeError(f"ComfyUI rejected workflow: {data['node_errors']}")
    prompt_id = data["prompt_id"]
    log(f"submitted prompt {prompt_id}")

    deadline = time.time() + timeout
    entry = None
    while time.time() < deadline:
        # A stalled poll is not a failed render: while a
        # heavy graph executes, the local server can take
        # far longer than one read timeout to answer, and
        # the graph keeps running either way (2026-11-28,
        # the Spec B proof jobs died on exactly this).
        # Tolerate transport failures until the deadline;
        # only ComfyUI's own error status fails the job.
        try:
            r = requests.get(
                f"{COMFY_BASE}/history/{prompt_id}", timeout=60)
            r.raise_for_status()
            history = r.json()
        except requests.exceptions.RequestException as exc:
            log(f"history poll stalled ({exc}); still waiting")
            time.sleep(3)
            continue
        if prompt_id in history:
            candidate = history[prompt_id]
            status = candidate.get("status", {})
            if status.get("status_str") == "error":
                raise RuntimeError(f"ComfyUI execution error: {status}")
            if candidate.get("outputs"):
                entry = candidate
                break
        time.sleep(3)
    if entry is None:
        raise TimeoutError(f"prompt {prompt_id} did not finish in time")

    # Only an item ComfyUI filed under the output folder is
    # the render. Loader nodes publish UI previews of their
    # input files in the same history outputs (core
    # LoadVideo returns a PreviewVideo of the input file, a
    # "videos" item typed "input"), and the scan below walks
    # nodes in execution order, so a loader's preview wins
    # over the saver's file whenever a graph loads a video.
    # That is exactly how the Animate clone lane shipped its
    # first completed proof (2026-11-28, job
    # 7a0b2457886a9b4e): the graph ran 87 minutes and the
    # kernel uploaded the converted driving video it had
    # written into the input folder itself, unread render
    # and all. The type check is the whole fix: every saver
    # the house graphs end in (VHS_VideoCombine with
    # save_output on, core SaveVideo, SaveImage) files its
    # result as "output"; previews file as "input" or
    # "temp" and can no longer pose as results.
    for node_output in entry.get("outputs", {}).values():
        for key in ("gifs", "videos", "images"):
            for item in node_output.get(key, []):
                if item.get("type") != "output":
                    continue
                filename = item.get("filename", "")
                if filename.endswith((".mp4", ".webm")):
                    path = (COMFY_DIR / item.get("type", "output")
                            / item.get("subfolder", "") / filename)
                    log(f"reading output {path}")
                    return path.read_bytes()
    raise RuntimeError(f"No video file in ComfyUI outputs: {entry.get('outputs')}")


def run_image_workflow(workflow: dict):
    """The image twin of run_workflow: returns (png bytes,
    execution seconds)."""
    import uuid

    payload = {"prompt": workflow, "client_id": str(uuid.uuid4())}
    r = requests.post(f"{COMFY_BASE}/prompt", json=payload, timeout=30)
    if r.status_code != 200:
        raise RuntimeError(
            f"ComfyUI /prompt returned {r.status_code}: {r.text[:2000]}")
    data = r.json()
    set_note(f"rendering prompt {data.get('prompt_id')}")
    if data.get("node_errors"):
        raise RuntimeError(f"ComfyUI rejected workflow: {data['node_errors']}")
    prompt_id = data["prompt_id"]
    log(f"submitted image prompt {prompt_id}")

    started = time.time()
    deadline = started + 1800
    entry = None
    while time.time() < deadline:
        # Same stall tolerance as the video poll above: a
        # slow local server must not fail a running render.
        try:
            r = requests.get(
                f"{COMFY_BASE}/history/{prompt_id}", timeout=60)
            r.raise_for_status()
            history = r.json()
        except requests.exceptions.RequestException as exc:
            log(f"image history poll stalled ({exc}); waiting")
            time.sleep(2)
            continue
        if prompt_id in history:
            candidate = history[prompt_id]
            status = candidate.get("status", {})
            if status.get("status_str") == "error":
                raise RuntimeError(f"ComfyUI execution error: {status}")
            if candidate.get("outputs"):
                entry = candidate
                break
        time.sleep(2)
    if entry is None:
        raise TimeoutError(f"image prompt {prompt_id} did not finish in time")
    exec_seconds = time.time() - started

    # Same guard as run_workflow's scan, for the same
    # reason: a LoadImage preview is a .png typed "input"
    # sitting in these same outputs ahead of the saver's
    # file, and an image graph that loads its subject
    # would hand back the unedited input as its result.
    # Only the output folder's files are results.
    for node_output in entry.get("outputs", {}).values():
        for item in node_output.get("images", []):
            if item.get("type") != "output":
                continue
            filename = item.get("filename", "")
            if filename.endswith(".png"):
                path = (COMFY_DIR / item.get("type", "output")
                        / item.get("subfolder", "") / filename)
                log(f"reading output {path}")
                return path.read_bytes(), exec_seconds
    raise RuntimeError(f"No image file in ComfyUI outputs: {entry.get('outputs')}")


# ---------------------------------------------------------------------------
# Job execution: the Modal worker's run_job dispatcher, with
# the segment chain and the stitch carried over. A segment
# that fails after at least one completed delivers the
# completed segments as a partial job, exactly as on Modal.
# ---------------------------------------------------------------------------

def download_job_image(job_id: str, which: str, claim_token=None):
    resp = requests.get(
        f"{PLATFORM}/api/worker/comfy/jobs/{job_id}/{which}",
        headers=job_headers(claim_token), timeout=300)
    resp.raise_for_status()
    return resp.content


def download_job_source_video(job_id: str, claim_token=None):
    """A clone job's source video, served by the platform
    itself (2026-11-28, Clone Spec B): the kernel pulls the
    driving video down the same claim-bound worker channel
    as the start and end images. No file host and no
    provider storage sits in this path."""
    resp = requests.get(
        f"{PLATFORM}/api/worker/comfy/jobs/{job_id}/source-video",
        headers=job_headers(claim_token), timeout=600)
    resp.raise_for_status()
    return resp.content


def _mix_mask_coverage(job_id: str):
    """The white fraction of a mix job's SAM3 debug mask
    pictures, or None when they have not been written yet
    (2026-11-29, clone completion run): the mix graph saves
    its character mask as pictures next to the render, and
    a coverage of zero means the detector found nothing,
    which leaves the whole frame marked as known
    background and the render comes back as the source
    video re-encoded."""
    import glob as _glob

    files = sorted(_glob.glob(str(
        COMFY_DIR / "output" / "sinclip"
        / f"api_animate_{job_id}_mask*.png")))
    if not files:
        return None
    from PIL import Image
    import numpy as _np

    picks = files[:: max(1, len(files) // 8)][:8]
    fracs = []
    for path in picks:
        arr = _np.asarray(Image.open(path).convert("L"),
                          dtype=_np.float32) / 255.0
        fracs.append(float((arr > 0.5).mean()))
    return sum(fracs) / len(fracs)


def _pad_reference_to_frame(data: bytes, width: int,
                            height: int) -> bytes:
    """Letterbox the character picture to the job's
    frame size (2026-11-30, Mix completion run):
    WanAnimateToVideo scales the reference image to the
    frame with a center crop, so a portrait character
    photo loses everything outside the middle band —
    for the owner character that band is chest to
    thighs, and every Mix iteration with the cropped
    reference generated a face invented from the source
    dancer's face stream (his dark hair, his features)
    while her top, inside the crop, came out right.
    The official Wan2.2 pipeline pads the reference to
    the frame size instead (padding_resize); fitting
    the whole picture inside the frame on a black
    canvas makes the node's crop a no-op and the whole
    character, face included, reaches the reference
    latent. Mix only: Move's input handling is the
    proven shape and does not change."""
    import io

    from PIL import Image

    img = Image.open(io.BytesIO(data)).convert("RGB")
    scale = min(width / img.width, height / img.height)
    fitted = img.resize(
        (max(1, round(img.width * scale)),
         max(1, round(img.height * scale))))
    canvas = Image.new("RGB", (width, height), (0, 0, 0))
    canvas.paste(fitted, ((width - fitted.width) // 2,
                          (height - fitted.height) // 2))
    out = io.BytesIO()
    canvas.save(out, "PNG")
    return out.getvalue()


def run_animate_job(job: dict) -> dict:
    """Wan 2.2 Animate clone (2026-11-28, Clone Spec B): one
    graph over the whole driving video, no segment chain.
    The source arrives at whatever frame rate and size the
    user uploaded; Animate consumes frames at 16 fps at the
    job's dimensions, so the kernel converts first (frame
    rate, scale and center crop, the tail padded with the
    last frame) to exactly the graph's length in frames:
    the source's 16 fps frame count snapped to 4n+1."""
    import re
    import tempfile

    job_id = job["id"]
    prompt = job.get("prompt") or ""
    negative = job.get("negative_prompt") or NEGATIVE_PROMPT
    seed = int(job.get("seed") or 12345)
    aspect = job.get("aspect_ratio") or "9:16"
    segments = int(job.get("segments") or 1)
    # Clone mode (2026-11-29, clone completion run): "move"
    # is the proven Spec B shape and stays the default;
    # "mix" adds the SAM3 family to the staging set and the
    # in-place wiring to the graph (see
    # build_animate_workflow). The platform stamps the mode
    # on the claim payload; anything else reads as move.
    mode = job.get("clone_mode") or "move"
    if mode not in ("move", "mix"):
        mode = "move"
    families = JOB_FAMILIES["animate_mix" if mode == "mix"
                            else "animate"]
    if ensure_families(families):
        restart_comfy()
    if not job.get("has_start_image"):
        raise RuntimeError(
            "the animate lane needs the character picture")
    start_bytes = download_job_image(
        job_id, "start-image", job.get("claim_token"))
    source = download_job_source_video(job_id, job.get("claim_token"))

    render_started = time.time()
    workdir = Path(tempfile.mkdtemp(prefix=f"job_{job_id}_"))
    raw_path = workdir / "source_raw.mp4"
    raw_path.write_bytes(source)
    probe = subprocess.run(
        ["ffmpeg", "-i", str(raw_path)],
        capture_output=True, text=True, timeout=60)
    match = re.search(r"Duration: (\d+):(\d+):([\d.]+)",
                      probe.stderr or "")
    if not match:
        raise RuntimeError(
            "the source video's length could not be read")
    duration = (int(match.group(1)) * 3600 + int(match.group(2)) * 60
                + float(match.group(3)))
    width, height = LANE_DIMS["production"][aspect]
    frames = max(1, int(round(duration * 16)))
    length = max(5, 4 * round((frames - 1) / 4) + 1)
    conv_path = workdir / "source_16fps.mp4"
    proc = subprocess.run(
        ["ffmpeg", "-y", "-i", str(raw_path),
         "-vf", (f"fps=16,scale={width}:{height}:"
                 "force_original_aspect_ratio=increase,"
                 f"crop={width}:{height},"
                 "tpad=stop_mode=clone:stop_duration=2"),
         "-frames:v", str(length), "-c:v", "libx264",
         "-preset", "veryfast", "-crf", "16", "-an",
         str(conv_path)],
        capture_output=True, text=True, timeout=600)
    if proc.returncode != 0 or not conv_path.exists():
        raise RuntimeError(
            f"source convert failed: {proc.stderr[-200:]}")
    if mode == "mix":
        start_bytes = _pad_reference_to_frame(
            start_bytes, width, height)
    workflow = build_animate_workflow(
        prompt, negative, seed, aspect, length,
        prefix=f"sinclip/api_animate_{job_id}", mode=mode)
    video_name = f"job_{job_id}_source.mp4"
    image_name = f"job_{job_id}_animate.png"
    for node in workflow.values():
        if node.get("class_type") == "LoadVideo":
            node["inputs"]["file"] = video_name
        elif node.get("class_type") == "LoadImage":
            node["inputs"]["image"] = image_name
    check_nodes(workflow)
    mask_stop = None
    if mode == "mix":
        # Publish the mask coverage in the session note as
        # soon as the mask pictures land, long before the
        # render finishes (2026-11-29, clone completion
        # run): an empty mask is the one mix failure that
        # looks exactly like success from the outside.
        mask_stop = threading.Event()

        def _watch_mask():
            while not mask_stop.wait(20):
                try:
                    frac = _mix_mask_coverage(job_id)
                except Exception:
                    frac = None
                if frac is not None:
                    set_note(f"mix mask coverage {frac:.3f}")
                    log(f"job {job_id}: mix mask coverage "
                        f"{frac:.3f}")
                    return

        threading.Thread(target=_watch_mask,
                         daemon=True).start()
    video = run_workflow(
        workflow,
        images={video_name: conv_path.read_bytes(),
                image_name: start_bytes},
        timeout=(RENDER_POLL_TIMEOUT if mode == "mix"
                 else RENDER_POLL_TIMEOUT_STANDARD))
    if mask_stop is not None:
        mask_stop.set()
    return {
        "data": video,
        "render_seconds": round(time.time() - render_started, 1),
        "segments_done": segments,
        "partial": False,
        "partial_error": "",
    }


def run_video_job(job: dict) -> dict:
    if job.get("has_source_video"):
        # A Wan 2.2 clone from the Clone tab (2026-11-28,
        # Clone Spec B): the platform stamps the source on
        # the job record and the kernel pulls it down its
        # own channel. Animate consumes the whole video in
        # one graph, so this path never enters the segment
        # chain below.
        return run_animate_job(job)
    import tempfile

    job_id = job["id"]
    lane = job["lane"]
    prompt = job.get("prompt") or ""
    negative = job.get("negative_prompt") or NEGATIVE_PROMPT
    seed = int(job.get("seed") or 12345)
    aspect = job.get("aspect_ratio") or "9:16"
    segments = int(job.get("segments") or 1)
    effect = job.get("effect") or ""
    camera_pose = job.get("camera_pose") or ""
    families = JOB_FAMILIES["camera" if camera_pose else
                             ("effects" if effect else lane)]
    if ensure_families(families):
        restart_comfy()

    start_bytes = None
    end_bytes = None
    if job.get("has_start_image"):
        start_bytes = download_job_image(
            job_id, "start-image", job.get("claim_token"))
    if job.get("has_end_image"):
        end_bytes = download_job_image(
            job_id, "end-image", job.get("claim_token"))
    if lane == "production" and not start_bytes and not camera_pose:
        raise RuntimeError("the production lane needs a start image")
    if lane == NSFW_LANE and not start_bytes:
        raise RuntimeError("the nsfw lane needs a start image")
    if effect and not start_bytes:
        raise RuntimeError("effects need a start image")

    render_started = time.time()
    workdir = Path(tempfile.mkdtemp(prefix=f"job_{job_id}_"))
    seg_paths = []
    failure = None
    for i in range(segments):
        is_last = i == segments - 1
        use_firstlast = bool(end_bytes) and is_last and lane == "production"
        prefix = f"sinclip/api_{lane}_{job_id}_seg{i + 1}"
        seg_seed = seed + i
        try:
            if effect:
                workflow = build_effects_workflow(
                    prompt, negative, seg_seed, effect, aspect, prefix)
                image_name = f"job_{job_id}_seg{i + 1}.png"
                for node in workflow.values():
                    if node.get("class_type") == "LoadImage":
                        node["inputs"]["image"] = image_name
                check_nodes(workflow)
                video = run_workflow(workflow, image_bytes=start_bytes,
                                     image_name=image_name)
            elif camera_pose:
                workflow = build_fun_camera_workflow(
                    prompt, negative, seg_seed, camera_pose,
                    float(job.get("camera_speed") or 1.0), aspect,
                    prefix, job.get("camera_recipe") or "distilled")
                image_name = f"job_{job_id}_seg{i + 1}.png"
                for node in workflow.values():
                    if node.get("class_type") == "LoadImage":
                        node["inputs"]["image"] = image_name
                check_nodes(workflow)
                video = run_workflow(workflow, image_bytes=start_bytes,
                                     image_name=image_name)
            elif use_firstlast:
                workflow = build_firstlast_workflow(
                    prompt, negative, seg_seed, aspect, prefix)
                start_name = f"job_{job_id}_seg{i + 1}_start.png"
                end_name = f"job_{job_id}_seg{i + 1}_end.png"
                for node in workflow.values():
                    if node.get("class_type") == "LoadImage":
                        if "PLACEHOLDER_START_IMAGE" in str(
                                node["inputs"].get("image", "")):
                            node["inputs"]["image"] = start_name
                        elif "PLACEHOLDER_END_IMAGE" in str(
                                node["inputs"].get("image", "")):
                            node["inputs"]["image"] = end_name
                check_nodes(workflow)
                video = run_workflow(
                    workflow,
                    images={start_name: start_bytes, end_name: end_bytes})
            elif lane == "hunyuan15":
                # HunyuanVideo 1.5 (2026-11-26): its own pair
                # of graphs (text to video, image to video),
                # picked per segment by whether a start frame
                # exists, exactly the house chaining shape: a
                # later segment always continues from the last
                # frame of the one before, so it always runs
                # the image graph. The model's own negative is
                # empty unless the caller wrote one.
                text_only = start_bytes is None
                workflow = build_hunyuan_workflow(
                    prompt, job.get("negative_prompt") or "",
                    seg_seed, aspect, text_only=text_only,
                    prefix=prefix)
                check_nodes(workflow)
                if text_only:
                    video = run_workflow(workflow)
                else:
                    image_name = f"job_{job_id}_seg{i + 1}.png"
                    for node in workflow.values():
                        if node.get("class_type") == "LoadImage":
                            node["inputs"]["image"] = image_name
                    video = run_workflow(workflow,
                                         image_bytes=start_bytes,
                                         image_name=image_name)
            else:
                text_only = start_bytes is None
                workflow = build_lane_workflow(
                    lane, prompt, negative, seg_seed, aspect,
                    text_only=text_only, prefix=prefix)
                check_nodes(workflow)
                if text_only:
                    video = run_workflow(workflow)
                else:
                    image_name = f"job_{job_id}_seg{i + 1}.png"
                    for node in workflow.values():
                        if node.get("class_type") == "LoadImage":
                            node["inputs"]["image"] = image_name
                    video = run_workflow(workflow, image_bytes=start_bytes,
                                         image_name=image_name)
        except Exception as exc:  # noqa: BLE001 - partial delivery below
            failure = exc
            break
        seg_path = workdir / f"seg{i + 1}.mp4"
        seg_path.write_bytes(video)
        seg_paths.append(seg_path)
        log(f"job {job_id}: segment {i + 1} of {segments} done")
        if not is_last:
            last_png = workdir / f"seg{i + 1}_last.png"
            proc = subprocess.run(
                ["ffmpeg", "-y", "-sseof", "-0.1", "-i", str(seg_path),
                 "-frames:v", "1", str(last_png)],
                capture_output=True, text=True, timeout=120)
            if proc.returncode != 0 or not last_png.exists():
                failure = RuntimeError(
                    f"last-frame extract failed: {proc.stderr[-200:]}")
                break
            start_bytes = last_png.read_bytes()
    if not seg_paths:
        raise failure or RuntimeError("no segment rendered")
    if len(seg_paths) == 1:
        final = seg_paths[0].read_bytes()
    else:
        parts = [seg_paths[0]]
        for idx, seg_path in enumerate(seg_paths[1:], start=2):
            trimmed = workdir / f"seg{idx}_trim.mp4"
            proc = subprocess.run(
                ["ffmpeg", "-y", "-i", str(seg_path),
                 "-vf", "select='gte(n\\,1)'", "-vsync", "vfr",
                 "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                 "-an", str(trimmed)],
                capture_output=True, text=True, timeout=600)
            if proc.returncode != 0:
                raise RuntimeError(
                    f"stitch trim failed: {proc.stderr[-200:]}")
            parts.append(trimmed)
        listfile = workdir / "concat.txt"
        listfile.write_text("".join(f"file '{p}'\n" for p in parts))
        out_path = workdir / "stitched.mp4"
        proc = subprocess.run(
            ["ffmpeg", "-y", "-f", "concat", "-safe", "0",
             "-i", str(listfile), "-c", "copy", str(out_path)],
            capture_output=True, text=True, timeout=600)
        if proc.returncode != 0 or not out_path.exists():
            proc = subprocess.run(
                ["ffmpeg", "-y", "-f", "concat", "-safe", "0",
                 "-i", str(listfile), "-c:v", "libx264",
                 "-preset", "veryfast", "-crf", "18", "-an",
                 str(out_path)],
                capture_output=True, text=True, timeout=600)
            if proc.returncode != 0 or not out_path.exists():
                raise RuntimeError(
                    f"stitch failed: {proc.stderr[-200:]}")
        final = out_path.read_bytes()
    return {
        "data": final,
        "render_seconds": round(time.time() - render_started, 1),
        "segments_done": len(seg_paths),
        "partial": failure is not None,
        "partial_error": (f"{type(failure).__name__}: {failure}"[:300]
                          if failure is not None else ""),
    }


# The HF scan house image lanes (2026-12-04): image_model
# -> (builder, families, default size). One dispatch shape
# for all six, the LongCat branch's discipline: stage the
# family (from the attached datasets, see ensure_families),
# restart ComfyUI when the model set changed under it,
# render, and let the caller's upload carry the result.
HOUSE_IMAGE_LANES = {
    "pony_v6": (build_pony_image_workflow, JOB_FAMILIES["pony"],
                "1024x1024"),
    "animagine4": (build_animagine_image_workflow,
                   JOB_FAMILIES["animagine"], "1024x1024"),
    "realvisxl": (build_realvis_image_workflow,
                  JOB_FAMILIES["realvis"], "1024x1024"),
    "juggernaut_xl": (build_juggernaut_image_workflow,
                      JOB_FAMILIES["juggernaut"], "1024x1024"),
    "lumina2": (build_lumina2_image_workflow,
                JOB_FAMILIES["lumina2"], "1024x1024"),
    "auraflow": (build_auraflow_image_workflow,
                 JOB_FAMILIES["auraflow"], "1024x1024"),
}


def run_image_job(job: dict) -> dict:
    house_lane = HOUSE_IMAGE_LANES.get(job.get("image_model") or "")
    if house_lane is not None:
        builder, families, default_size = house_lane
        if ensure_families(families):
            restart_comfy()
        started = time.time()
        width, height = 1024, 1024
        try:
            w_s, h_s = str(
                job.get("image_size") or default_size).split("x", 1)
            width, height = int(w_s), int(h_s)
        except Exception:
            pass
        workflow = builder(
            job.get("prompt") or "", int(job.get("seed") or 12345),
            width, height,
            prefix=f"sinclip/api_image_{job['id']}")
        check_nodes(workflow)
        data, exec_seconds = run_image_workflow(workflow)
        return {
            "data": data,
            "render_seconds": round(time.time() - started, 1),
            "exec_seconds": round(float(exec_seconds or 0), 1),
            "segments_done": 1,
            "partial": False,
            "partial_error": "",
        }
    if job.get("image_model") == "longcat":
        # LongCat-Image (2026-11-26): the clean Apache 2.0
        # house image lane on this worker. Same discipline as
        # the branches below: stage the family, restart
        # ComfyUI when the model set changed under it, render,
        # and let the caller's upload carry the result. The
        # sold sizes are pixel dimensions on the job record.
        if ensure_families(JOB_FAMILIES["longcat"]):
            restart_comfy()
        started = time.time()
        width, height = 1024, 1024
        try:
            w_s, h_s = str(
                job.get("image_size") or "1024x1024").split("x", 1)
            width, height = int(w_s), int(h_s)
        except Exception:
            pass
        workflow = build_longcat_image_workflow(
            job.get("prompt") or "", int(job.get("seed") or 12345),
            width, height,
            prefix=f"sinclip/api_image_{job['id']}")
        check_nodes(workflow)
        data, exec_seconds = run_image_workflow(workflow)
        return {
            "data": data,
            "render_seconds": round(time.time() - started, 1),
            "exec_seconds": round(float(exec_seconds or 0), 1),
            "segments_done": 1,
            "partial": False,
            "partial_error": "",
        }
    if job.get("image_model") == "krea2_verite":
        # Krea 2 Verite (2026-11-21): the uncensored Krea 2
        # lane on this worker. Same discipline as the Klein
        # branch below: stage the family, restart ComfyUI
        # when the model set changed under it, render, and
        # let the caller's upload carry the result. The sold
        # sizes are pixel dimensions on the job record; the
        # tested frame is the fallback.
        if ensure_families(JOB_FAMILIES["krea2"]):
            restart_comfy()
        started = time.time()
        width, height = 832, 1216
        try:
            w_s, h_s = str(
                job.get("image_size") or "832x1216").split("x", 1)
            width, height = int(w_s), int(h_s)
        except Exception:
            pass
        workflow = build_krea2_image_workflow(
            job.get("prompt") or "", int(job.get("seed") or 12345),
            width, height,
            prefix=f"sinclip/api_image_{job['id']}")
        check_nodes(workflow)
        data, exec_seconds = run_image_workflow(workflow)
        return {
            "data": data,
            "render_seconds": round(time.time() - started, 1),
            "exec_seconds": round(float(exec_seconds or 0), 1),
            "segments_done": 1,
            "partial": False,
            "partial_error": "",
        }
    if job.get("image_model") == "flux2_klein4b":
        # The FLUX.2 Klein 4B fallback (2026-11-20): the
        # Cloudflare free lane's jobs land here once the day's
        # neuron allowance is spent. Same worker discipline as
        # the house image: stage the family, restart ComfyUI
        # when the model set changed under it, render, and let
        # the caller's upload carry the result. The sold sizes
        # are pixel dimensions on the job record.
        if ensure_families(JOB_FAMILIES["klein"]):
            restart_comfy()
        started = time.time()
        width, height = 1024, 1024
        try:
            w_s, h_s = str(
                job.get("image_size") or "1024x1024").split("x", 1)
            width, height = int(w_s), int(h_s)
        except Exception:
            pass
        workflow = build_klein_image_workflow(
            job.get("prompt") or "", int(job.get("seed") or 12345),
            width, height,
            prefix=f"sinclip/api_image_{job['id']}")
        check_nodes(workflow)
        data, exec_seconds = run_image_workflow(workflow)
        return {
            "data": data,
            "render_seconds": round(time.time() - started, 1),
            "exec_seconds": round(float(exec_seconds or 0), 1),
            "segments_done": 1,
            "partial": False,
            "partial_error": "",
        }
    if ensure_families(JOB_FAMILIES["image"]):
        restart_comfy()
    started = time.time()
    workflow = build_image_workflow(
        job.get("prompt") or "", int(job.get("seed") or 12345),
        job.get("aspect_ratio") or "9:16",
        prefix=f"sinclip/api_image_{job['id']}")
    check_nodes(workflow)
    data, exec_seconds = run_image_workflow(workflow)
    return {
        "data": data,
        "render_seconds": round(time.time() - started, 1),
        "exec_seconds": round(float(exec_seconds or 0), 1),
        "segments_done": 1,
        "partial": False,
        "partial_error": "",
    }


# ---------------------------------------------------------------------------
# Platform client and the main loop.
# ---------------------------------------------------------------------------

def upload_result(job_id: str, result: dict, gpu_name,
                  claim_token=None):
    headers = job_headers(claim_token)
    headers["X-Comfy-Render-Seconds"] = str(result["render_seconds"])
    headers["X-Comfy-Segments-Done"] = str(result["segments_done"])
    headers["X-Comfy-Partial"] = "1" if result["partial"] else "0"
    if result.get("partial_error"):
        headers["X-Comfy-Partial-Error"] = urllib.parse.quote(
            result["partial_error"], safe="")[:280]
    if result.get("exec_seconds") is not None:
        headers["X-Comfy-Exec-Seconds"] = str(result["exec_seconds"])
    if gpu_name:
        headers["X-Comfy-Gpu"] = urllib.parse.quote(gpu_name, safe="")[:120]
    resp = requests.post(
        f"{PLATFORM}/api/worker/comfy/jobs/{job_id}/file",
        headers=headers, data=result["data"], timeout=900)
    resp.raise_for_status()


def fail_job(job_id: str, message: str, claim_token=None):
    try:
        requests.post(f"{PLATFORM}/api/worker/comfy/jobs/{job_id}/fail",
                      headers=job_headers(claim_token),
                      json={"error": message[:280]},
                      timeout=30)
    except Exception:
        pass


def main():
    global KEY, HEADERS, SESSION_ID
    import uuid

    SESSION_ID = uuid.uuid4().hex
    set_note("setup: ComfyUI and requirements")
    KEY = read_key()
    HEADERS = {"X-API-Key": KEY, "X-Comfy-Session": SESSION_ID}
    threading.Thread(target=heartbeat_loop, daemon=True).start()
    heartbeat()
    info = setup_comfy()
    idle = 0
    heartbeat()
    log("poll loop started")
    while True:
        if time.time() - STARTED > SESSION_CAP_SECONDS:
            log("session cap reached, shutting down")
            return
        try:
            resp = requests.get(f"{PLATFORM}/api/worker/comfy/jobs/next",
                                headers={**HEADERS, "X-Claim-Bind": "1"},
                                timeout=30)
            resp.raise_for_status()
            job = resp.json().get("job")
        except Exception as exc:
            log(f"claim failed: {exc}")
            job = None
        if not job:
            if PENDING["count"] > 0 \
                    and time.time() - PENDING["at"] < 180:
                # Jobs are waiting on the platform side:
                # stay warm for the claim instead of taking
                # the idle exit (keep-warm, speed audit
                # 2026-12-04). The session cap above still
                # bounds the stay.
                idle = 0
                time.sleep(POLL_SECONDS)
                continue
            idle += POLL_SECONDS
            if idle >= IDLE_LIMIT_SECONDS:
                log("idle limit reached, shutting down")
                return
            time.sleep(POLL_SECONDS)
            continue
        idle = 0
        try:
            log(f"job {job['id']}: claimed ({job.get('kind')}, "
                f"lane {job.get('lane')})")
            if job.get("kind") == "image":
                result = run_image_job(job)
            else:
                result = run_video_job(job)
            set_note(f"uploading job {job['id']}")
            log(f"job {job['id']}: uploading result")
            upload_result(job["id"], result, info.get("gpu"),
                          job.get("claim_token"))
            log(f"job {job['id']}: done in "
                f"{result['render_seconds']}s")
        except Exception:
            message = traceback.format_exc()[-280:]
            log(f"job {job['id']}: failed: {message}")
            fail_job(job["id"], message, job.get("claim_token"))


if __name__ == "__main__":
    main()
