"""Local checks for the 2026-11-19 Kaggle move.

Jack's order: the expensive self hosted lanes ($$$ and $$$$
band) and the uncensored house models run on Kaggle's free
GPU quota instead of the Modal worker. This suite pins the
move's shape without any network or Modal call:

- every house video lane and the house image lane route to
  the Kaggle ComfyUI worker and never dispatch to the Modal
  worker from create_job / create_image;
- the platform carries the comfy worker endpoints (claim,
  heartbeat, images, file, fail) behind the worker key, the
  comfy trigger beside the template trigger, and the mirror's
  dead-kernel bound for comfy jobs;
- the generated kernel parses, embeds every workflow
  template and the full model manifest, and its workflow
  builders produce byte-identical graphs to the Modal
  worker's builders (parity by replay), including the Uncut
  lane's settled distilled_notrigger surgery with NO trigger
  token anywhere in the built graph;
- the manifest covers every model file the builders name,
  each with a pinned size and sha256.

Run:  modal-venv python scratch/check_kaggle_comfy.py
"""
import ast
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
PLATFORM = (ROOT / "platform" / "app.py").read_text()
WORKER = (ROOT / "modal-worker" / "app.py").read_text()
KERNEL_PATH = ROOT / "worker-kaggle" / "comfy_worker_kernel.py"
KERNEL = KERNEL_PATH.read_text()
MANIFEST = json.loads(
    (ROOT / "worker-kaggle" / "comfy_model_manifest.json").read_text())

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)
    return cond


def literal(tree, name):
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == name
                for t in node.targets):
            return ast.literal_eval(node.value)
    raise AssertionError(f"{name} not found")


PTREE = ast.parse(PLATFORM)

# --- routing -------------------------------------------------------------
lanes = literal(PTREE, "KAGGLE_COMFY_LANES")
check(lanes == ("draft", "production", "effects", "nsfw",
                "hunyuan15"),
      "KAGGLE_COMFY_LANES is exactly the house video lanes "
      "(the four Wan lanes plus HunyuanVideo 1.5, 2026-11-26)")
check("on_kaggle = lane in KAGGLE_COMFY_LANES" in PLATFORM
      and "if not on_kaggle:" in PLATFORM,
      "create_job dispatches to the Modal worker only off the Kaggle route")
check(PLATFORM.count('f"{WORKER_BASE}/jobs"') == 1,
      "exactly one Modal video dispatch remains, behind the route gate")
check('f"{WORKER_BASE}/image-jobs"' not in PLATFORM,
      "create_image no longer dispatches to the Modal worker at all")
check('"provider": "kaggle-comfy", "route": "kaggle"' in PLATFORM,
      "image jobs are stamped with the Kaggle route")
check('**({"provider": "kaggle-comfy", "route": "kaggle"}' in PLATFORM,
      "video jobs are stamped with the Kaggle route")
check(PLATFORM.count("_comfy_maybe_trigger()") >= 3,
      "creation and the mirror both wake the comfy kernel")
check("COMFY_KERNEL_SLUG = \"magrify/moonfactory-comfy-worker\""
      in PLATFORM, "the comfy kernel slug is pinned")
check('"enableGpu": gpu' in PLATFORM and "gpu=True" in PLATFORM,
      "the comfy kernel pushes with a GPU attached")
check('"/platform/comfy_worker_kernel.py"' in PLATFORM,
      "the platform image bundles the generated comfy kernel")

# --- worker endpoints ------------------------------------------------------
for route in ('"/api/worker/comfy/heartbeat"',
              '"/api/worker/comfy/jobs/next"',
              '"/api/worker/comfy/jobs/{job_id}/start-image"',
              '"/api/worker/comfy/jobs/{job_id}/end-image"',
              '"/api/worker/comfy/jobs/{job_id}/source-video"',
              '"/api/worker/comfy/jobs/{job_id}/file"',
              '"/api/worker/comfy/jobs/{job_id}/fail"'):
    check(route in PLATFORM, f"worker endpoint {route} exists")
check("def _comfy_worker_ok" in PLATFORM
      and 'return _family_worker_ok("COMFY", x_api_key)' in PLATFORM,
      "the comfy endpoints check the COMFY family worker key")
check('f"{job_id}.raw.mp4"' in PLATFORM,
      "video uploads land where the finishing chain looks")
check('f"{job_id}.png"' in PLATFORM,
      "image uploads land where the image delivery looks")
check('users.get(job["user_id"])' not in PLATFORM,
      "no restore path looks a user up by bare id (the Dict keys "
      "are id: and email:; a bare lookup silently skips restores)")
check("_restore_house_image(job)" in PLATFORM
      and "def _fail_comfy_job" in PLATFORM,
      "comfy failures restore through the house restore paths")
check("worker_session" in PLATFORM
      and "requeued_at" in PLATFORM
      and 'other.get("worker_session") != session' in PLATFORM,
      "a heartbeat from a different session requeues orphaned jobs")
check("X-Comfy-Session" in KERNEL and "SESSION_ID" in KERNEL,
      "the kernel identifies its session on heartbeat and claim")
check(KERNEL.count('if item.get("type") != "output":') == 2,
      "both kernel result scans (video and image) accept only "
      "history items filed under the output folder: a loader's "
      "UI preview of its input file (core LoadVideo's "
      "PreviewVideo, typed \"input\") sits in the same history "
      "outputs ahead of the saver's file, and the unguarded "
      "scan shipped the Animate clone lane's first proof "
      "(2026-11-28, job 7a0b2457886a9b4e) as the converted "
      "driving video instead of the render")
check("COMFY_DEAD_HEARTBEAT_SECONDS" in PLATFORM
      and "COMFY_QUEUED_LIMIT_SECONDS" in PLATFORM
      and "COMFY_RUNNING_LIMIT_SECONDS" in PLATFORM,
      "the mirror carries the comfy dead-kernel bounds")
check("no Modal fallback" in PLATFORM or "NO\n# Modal fallback" in PLATFORM
      or "There is NO" in PLATFORM,
      "the record in code states there is no Modal fallback")

# --- the generated kernel --------------------------------------------------
check(KERNEL.startswith("# GENERATED by worker-kaggle/build_comfy_kernel.py"),
      "the kernel on disk is the generated file")
spec = importlib.util.spec_from_file_location("comfy_kernel", KERNEL_PATH)
kernel = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kernel)

check(sorted(kernel.WORKFLOW_TEMPLATES) == sorted(
    p.name for p in (ROOT / "workflows").glob("*.json")),
    "the kernel embeds every workflow template")
check(len(kernel.MODEL_MANIFEST) == len(MANIFEST),
      "the kernel embeds the full manifest")

# Builder parity: exec the Modal worker's builders against
# the same templates and compare graphs node for node. The
# worker reads its templates from /workflows; the shim path
# resolves those reads into this repo's workflows directory.
class ShimPath(type(Path())):
    def read_text(self, *a, **k):
        s = str(self)
        if s.startswith("/workflows/"):
            return (ROOT / "workflows" / s.split("/")[-1]).read_text()
        return super().read_text(*a, **k)


worker_ns = {"Path": ShimPath, "json": json}
worker_tree = ast.parse(WORKER)
BUILDERS = {"_build_image_workflow", "_build_lane_workflow",
            "_build_firstlast_workflow", "_build_fun_camera_workflow",
            "_build_effects_workflow"}
CONSTS = {"EFFECTS", "LANE_DIMS", "EFFECTS_DIMS", "IMAGE_DIMS",
          "FUN_CAMERA_POSES", "NEGATIVE_PROMPT", "LANE_WORKFLOWS",
          "NSFW_LANE", "NSFW_TRIGGER", "NSFW_LORA_HIGH",
          "NSFW_LORA_LOW", "FUN_CAMERA_RECIPES"}
for node in worker_tree.body:
    if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id in CONSTS
            for t in node.targets):
        exec(compile(ast.Module(body=[node], type_ignores=[]),
                     "worker", "exec"), worker_ns)
    if isinstance(node, ast.FunctionDef) and node.name in BUILDERS:
        exec(compile(ast.Module(body=[node], type_ignores=[]),
                     "worker", "exec"), worker_ns)

for lane in ("draft", "production"):
    for text_only in (False, True):
        got = kernel.build_lane_workflow(
            lane, "a balloon over hills", "neg words", 777, "9:16",
            text_only=text_only, prefix="pfx")
        want = worker_ns["_build_lane_workflow"](
            lane, "a balloon over hills", "neg words", 777, "9:16",
            text_only=text_only, prefix="pfx")
        check(got == want, f"lane graph parity: {lane} text_only={text_only}")
got = kernel.build_firstlast_workflow(
    "a balloon", "neg", 5, "16:9", prefix="pfx")
want = worker_ns["_build_firstlast_workflow"](
    "a balloon", "neg", 5, "16:9", prefix="pfx")
check(got == want, "firstlast graph parity")
for recipe in ("distilled", "stock", "mid"):
    got = kernel.build_fun_camera_workflow(
        "a balloon", "neg", 5, "Orbit", camera_speed=1.25,
        aspect="9:16", prefix="pfx", camera_recipe=recipe)
    want = worker_ns["_build_fun_camera_workflow"](
        "a balloon", "neg", 5, "Orbit", camera_speed=1.25,
        aspect="9:16", prefix="pfx", camera_recipe=recipe)
    check(got == want, f"fun camera graph parity ({recipe})")
for effect in ("inflate", "cakeify", "bullet-time"):
    got = kernel.build_effects_workflow(
        "a balloon", "neg", 5, effect, aspect="16:9", prefix="pfx")
    want = worker_ns["_build_effects_workflow"](
        "a balloon", "neg", 5, effect, aspect="16:9", prefix="pfx")
    check(got == want, f"effects graph parity ({effect})")
got = kernel.build_image_workflow("a balloon", 5, "1:1", prefix="pfx")
want = worker_ns["_build_image_workflow"]("a balloon", 5, "1:1", prefix="pfx")
check(got == want, "image graph parity")

# The Uncut lane's settled shape, pinned directly: main's
# worker builder predates the routing (the live worker runs
# the nsfw-distilled branch, whose default variant resolves
# to exactly this graph), so the kernel's graph is pinned
# against the settled record instead of a replay. Distilled
# template, the NSFW pair stacked behind the LightX2V pair
# at 19/20, the sampling nodes rewired through them, and no
# trigger token anywhere in the built graph.
nsfw = kernel.build_lane_workflow(
    "nsfw", "plain words only", "neg", 1, "9:16",
    text_only=False, prefix="pfx")
check(nsfw["17"]["class_type"] == "LoraLoaderModelOnly"
      and "lightx2v" in nsfw["17"]["inputs"]["lora_name"],
      "the LightX2V pair stays at 17/18 on the Uncut lane")
check(nsfw["19"]["inputs"]["model"] == ["17", 0]
      and nsfw["20"]["inputs"]["model"] == ["18", 0],
      "the NSFW pair stacks behind the LightX2V pair")
check(nsfw["19"]["inputs"]["lora_name"] == "NSFW-22-H-e8.safetensors"
      and nsfw["20"]["inputs"]["lora_name"] == "NSFW-22-L-e8.safetensors",
      "the NSFW pair files are the settled pair")
check(nsfw["10"]["inputs"]["model"] == ["19", 0]
      and nsfw["11"]["inputs"]["model"] == ["20", 0],
      "the sampling nodes read the NSFW pair")
texts = [n["inputs"].get("text", "") for n in nsfw.values()
         if n.get("class_type") == "CLIPTextEncode"]
check("plain words only" in texts
      and all("nsfwsks" not in t for t in texts),
      "the caller's words ride untouched, no trigger token anywhere")
samplers = [n["inputs"] for n in nsfw.values()
            if n.get("class_type") == "KSamplerAdvanced"]
check(all(s.get("steps") == 4 and s.get("cfg") == 1.0 for s in samplers),
      "the Uncut lane runs the distilled 4 step recipe")
check(kernel.NEGATIVE_PROMPT == worker_ns["NEGATIVE_PROMPT"],
      "the negative prompt matches the Modal worker's")

# --- manifest coverage -----------------------------------------------------
named = set()
for build in (kernel.build_lane_workflow,):
    for lane in ("draft", "production", "nsfw"):
        g = build(lane, "p", "n", 1, "9:16", text_only=False, prefix="x")
        for n in g.values():
            for v in n.get("inputs", {}).values():
                if isinstance(v, str) and v.endswith(".safetensors"):
                    named.add(v)
g = kernel.build_fun_camera_workflow("p", "n", 1, "Orbit", prefix="x")
g2 = kernel.build_effects_workflow("p", "n", 1, "inflate", prefix="x")
g3 = kernel.build_image_workflow("p", 1, "9:16", prefix="x")
g4 = kernel.build_klein_image_workflow("p", 1, 1024, 1024, prefix="x")
g5 = kernel.build_hunyuan_workflow("p", "n", 1, "9:16",
                                   text_only=True, prefix="x")
g6 = kernel.build_hunyuan_workflow("p", "n", 1, "9:16",
                                   text_only=False, prefix="x")
g7 = kernel.build_longcat_image_workflow("p", 1, 1024, 1024,
                                         prefix="x")
g8 = kernel.build_animate_workflow("p", "n", 1, "16:9",
                                   length=65, prefix="x")
g9 = kernel.build_animate_workflow("p", "n", 1, "16:9",
                                   length=65, prefix="x",
                                   mode="mix")
# Mix mode (2026-11-29, clone completion run): the default
# graph stays the proven Move shape (no background, no
# mask); the mix graph adds the source frames as the
# background and a SAM3_Detect mask over them, whose
# checkpoint the manifest coverage below must pin.
def _wat_inputs(g):
    for n in g.values():
        if n.get("class_type") == "WanAnimateToVideo":
            return n.get("inputs", {})
    return {}
check("background_video" not in _wat_inputs(g8)
      and "character_mask" not in _wat_inputs(g8),
      "the default animate graph changed shape: Move must "
      "stay exactly the proven graph")
check(_wat_inputs(g9).get("background_video") == ["31", 0]
      and _wat_inputs(g9).get("character_mask") == ["30", 0],
      "the mix animate graph does not wire the erased "
      "frames as background with the grown SAM3 mask "
      "(2026-11-30, mix completion run: node 31 "
      "ImageCompositeMasked fills the person region of "
      "the node 4 frames with black under node 30 "
      "GrowMask over node 25 SAM3_Detect, and that grown "
      "mask is also the character_mask — the pinned "
      "node's source sets known frames to 0 in the "
      "concat mask, so the background must read 0 and "
      "the person 1, the segmentation's own polarity; "
      "the 2026-11-29 inversion is reversed, and the "
      "dancer's copy in the straight proofs is pinned "
      "on the defects fixed with it, his pixels in "
      "the background latent and the fill color)")
def _node(g, nid):
    return g.get(nid, {})
def _sampler(g):
    for n in g.values():
        if n.get("class_type") == "KSampler":
            return n.get("inputs", {})
    return {}
check(_node(g9, "31").get("class_type")
      == "ImageCompositeMasked"
      and _node(g9, "31").get("inputs", {}).get(
          "destination") == ["4", 0]
      and _node(g9, "31").get("inputs", {}).get(
          "mask") == ["30", 0]
      and _node(g9, "30").get("class_type") == "GrowMask"
      and _node(g9, "30").get("inputs", {}).get(
          "mask") == ["25", 0],
      "the mix erasure composite is not wired: node 30 "
      "GrowMask over the SAM3 mask must drive node 31's "
      "fill of the source frames")
check(_node(g9, "29").get("class_type") == "EmptyImage"
      and _node(g9, "29").get("inputs", {}).get(
          "color") == 0,
      "the mix erasure fill must be black (color 0): "
      "the official Wan2.2 replacement plate is "
      "frame*(1-mask), black in the hole, and the "
      "2026-11-30 iterations proved the 0.5 gray fill "
      "ships a gray mannequin — the sampler passes "
      "the erased frames through untouched (out-vs-"
      "erased inside the mask 2.50 distilled, 7.49 "
      "full recipe) because gray reads as a person "
      "already standing there; black generates")
def _padded_reference_probe():
    import io

    from PIL import Image

    src = Image.new("RGB", (100, 200), (10, 10, 10))
    for y in range(30):
        for x in range(100):
            src.putpixel((x, y), (255, 0, 0))
    buf = io.BytesIO()
    src.save(buf, "PNG")
    out = kernel._pad_reference_to_frame(
        buf.getvalue(), 320, 180)
    img = Image.open(io.BytesIO(out))
    if img.size != (320, 180):
        return False
    # Fitted by height: 90x180 centered, so the red
    # head band of the portrait survives at the top
    # center; a center crop to 16:9 would have cut
    # it away entirely.
    return img.getpixel((160, 5)) == (255, 0, 0)
check(_padded_reference_probe(),
      "run_animate_job must letterbox the mix "
      "reference to the frame (kernel."
      "_pad_reference_to_frame): WanAnimateToVideo "
      "center-crops the reference to the frame, a "
      "portrait character photo loses its face to "
      "that crop, and the 2026-11-30 iterations "
      "generated the source dancer's face from his "
      "face stream until the reference was padded")
check("8" not in g9
      and _sampler(g9).get("steps") == 20
      and _sampler(g9).get("cfg") == 6.0,
      "the mix graph must run the full sampler recipe: "
      "the LightX2V step-distill LoRA node is out and "
      "the sampler runs 20 steps at cfg 6 (the "
      "distilled 6 steps at cfg 1 passed the source "
      "dancer's latent straight through)")
check("8" in g8
      and _sampler(g8).get("steps") == 6
      and _sampler(g8).get("cfg") == 1.0,
      "the Move graph changed: it must stay the proven "
      "distilled graph, LightX2V node and 6 steps at "
      "cfg 1 included")
# The HF scan house image lanes (2026-12-04): the six new
# graphs' files join the manifest coverage set, and every
# one of their manifest entries must name the Kaggle
# dataset it stages from (the pre-mounted weights rule:
# no runtime download on a job's critical path).
g10 = kernel.build_pony_image_workflow("p", 1, 1024, 1024,
                                       prefix="x")
g11 = kernel.build_animagine_image_workflow("p", 1, 1024, 1024,
                                            prefix="x")
g12 = kernel.build_realvis_image_workflow("p", 1, 1024, 1024,
                                          prefix="x")
g13 = kernel.build_juggernaut_image_workflow("p", 1, 1024, 1024,
                                             prefix="x")
g14 = kernel.build_lumina2_image_workflow("p", 1, 1024, 1024,
                                          prefix="x")
g15 = kernel.build_auraflow_image_workflow("p", 1, 1024, 1024,
                                           prefix="x")
for g in (g, g2, g3, g4, g5, g6, g7, g8, g9,
          g10, g11, g12, g13, g14, g15):
    for n in g.values():
        for v in n.get("inputs", {}).values():
            if isinstance(v, str) and v.endswith(".safetensors"):
                named.add(v)
by_dest = {e["dest"].split("/")[-1]: e for e in MANIFEST}
for name in sorted(named):
    entry = by_dest.get(name)
    check(entry is not None, f"manifest covers {name}")
    if entry:
        check(entry["size"] > 0 and len(entry["sha256"]) == 64,
              f"manifest pins size and sha256 for {name}")
for e in MANIFEST:
    if e["family"] in ("pony", "animagine", "realvis",
                       "juggernaut", "lumina2", "auraflow"):
        check(bool(e.get("dataset")),
              f"manifest entry {e['dest']} names the Kaggle "
              "dataset it stages from (pre-mounted weights, "
              "2026-12-04)")
check(kernel.HOUSE_IMAGE_LANES.keys() == {
    "pony_v6", "animagine4", "realvisxl", "juggernaut_xl",
    "lumina2", "auraflow"},
    "the kernel dispatches exactly the six HF scan house "
    "image lanes")
families = {e["family"] for e in MANIFEST}
check(families == {"shared", "draft", "a14b", "camera", "effects",
                   "image", "klein", "krea2", "hunyuan15", "longcat",
                   "animate", "sam3", "pony", "animagine", "realvis",
                   "juggernaut", "lumina2", "auraflow"},
      "the manifest stages by family")

# Every staged file must land in a model category ComfyUI
# is pointed at: setup_comfy symlinks a fixed category list
# from the staging root into ComfyUI's models dir, and a
# dest outside that list stages fine but is invisible to
# the nodes (2026-11-29: the SAM3 checkpoint staged into
# checkpoints/, which was not symlinked, and the mix proof
# died at validation with an empty ckpt list).
import ast as _ast
setup_src = None
for _node in _ast.walk(_ast.parse(KERNEL)):
    if isinstance(_node, _ast.FunctionDef) \
            and _node.name == "setup_comfy":
        setup_src = _ast.get_source_segment(KERNEL, _node)
linked = set()
if setup_src:
    for _node in _ast.walk(_ast.parse(setup_src)):
        if isinstance(_node, _ast.Tuple):
            vals = [e.value for e in _node.elts
                    if isinstance(e, _ast.Constant)
                    and isinstance(e.value, str)]
            if "diffusion_models" in vals:
                linked = set(vals)
check(bool(linked), "setup_comfy's symlink category list "
      "could not be read from the kernel")
unlinked = sorted({e["dest"].split("/")[0] for e in MANIFEST}
                  - linked)
check(not unlinked,
      f"manifest dests stage into categories ComfyUI is "
      f"never pointed at: {unlinked}")
total = sum(e["size"] for e in MANIFEST)
check(total > 100 * 1024**3,
      "the manifest carries the full model set (over 100 GB staged by family)")

if failures:
    print(f"FAIL ({len(failures)})")
    for f in failures:
        print(" -", f)
    sys.exit(1)
print("check_kaggle_comfy: all checks passed")
