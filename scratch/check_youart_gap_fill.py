"""YouArt gap fill (2026-12-18): the models YouArt carries
that the catalog lacked, each wired on its cheapest verified
route. Mocks only, no network or spend. Prices verified
2026-12-18 from the providers' own pages (see pricing.py):
YouArt's API pricing page for the Seedance Omni pair and
Omni Flash 1.0, fal's model files for FLUX 3 Video and Wan
3.0 reference, WaveSpeed's model pages for the Kling O3
video field and the HappyHorse 1.0 pair, Vidu's own pricing
for the 2.0 bundles, WaveSpeed's H3 image announcement for
the MiniMax H3 image pair. Muse Video 2 and variants are
absent on purpose (Meta's terms bar resale and Texas use).
"""
import ast, sys
from pathlib import Path
from types import SimpleNamespace
ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))
import app, controls, pricing  # noqa
failures = []


def check(c, m):
    if not c:
        failures.append(m)


SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)


def source_of(name):
    for n in ast.walk(TREE):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and n.name == name:
            return ast.get_source_segment(SRC, n)
        if isinstance(n, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == name
                for t in n.targets):
            return ast.get_source_segment(SRC, n)
    raise AssertionError(name)


class HTTPException(Exception):
    def __init__(self, status_code=None, detail=None):
        self.status_code = status_code
        self.detail = detail


ns = dict(vars(app))
ns["HTTPException"] = HTTPException
for n in ("_api_job_params", "UNIFICALLY_VIDEO_MODELS",
          "SPICYAPI_MODEL_IDS", "SPICYAPI_AUDIO_MODELS",
          "SPICYAPI_ASPECT_MODELS", "SPICYAPI_END_FRAME_MODELS"):
    exec(source_of(n), ns)
params = ns["_api_job_params"]


def ok(m, **b):
    b.setdefault("duration_seconds", 5)
    b.setdefault("resolution", "720p")
    return params(b, m)


def bad(m, **b):
    try:
        ok(m, **b)
    except HTTPException as e:
        return e.status_code == 422
    return False


VIDEO = {
    "seedance25_omni": "youart", "seedance25_flash_omni": "youart",
    "omni10": "youart", "flux3_video": "fal",
    "wan3_omni_ref": "fal", "kling_o3_vref": "wavespeed",
    "happyhorse_ref": "wavespeed", "happyhorse_edit": "wavespeed",
    "vidu_20": "vidu",
}
models = {m["id"] for m in app.MODELS}
for lane, provider in VIDEO.items():
    check(lane in models, f"picker {lane}")
    check(lane in app.PER_SECOND_MODELS, f"per second {lane}")
    check(app.provider_for(lane, "720p") == provider,
          f"provider {lane}")
    check(lane in controls.VIDEO_CONTROLS, f"controls {lane}")
    check(lane in app.VIDEO_ASPECTS, f"aspects {lane}")
    check(lane in app.MODEL_DURATION_BOUNDS, f"durations {lane}")
    check(lane in app.MODEL_REF_CAPS, f"caps {lane}")
    check(lane in pricing.PROVIDER_RATES_CENTS_PER_SECOND,
          f"rates {lane}")
    check(lane in pricing.MODEL_RESOLUTIONS, f"resolutions {lane}")
    check(lane in app.LANE_AUDIO, f"audio caps {lane}")
check("muse_video2" not in models
      and not any("muse" in m for m in models),
      "Muse Video 2 stays unwired")

# -- durations, resolutions, caps --------------------------------
check(app.MODEL_DURATION_BOUNDS["seedance25_omni"] == (4, 30)
      and app.MODEL_DURATION_BOUNDS["omni10"] == (3, 10)
      and app.MODEL_DURATION_BOUNDS["flux3_video"] == (5, 20)
      and app.MODEL_DURATION_BOUNDS["wan3_omni_ref"] == (2, 30)
      and app.MODEL_DURATION_BOUNDS["vidu_20"] == (4, 8), "duration bounds")
check(app.offered_resolutions("omni10",
      pricing.PROVIDER_RATES_CENTS_PER_SECOND) == ["720p"],
      "omni10 sells 720p only")
check(app.offered_resolutions("seedance25_omni",
      pricing.PROVIDER_RATES_CENTS_PER_SECOND)
      == ["480p", "720p", "1080p"], "omni resolutions")
check(app.ref_caps_for("wan3_omni_ref") == (10, 5, 5)
      and app.ref_caps_for("kling_o3_vref") == (4, 1, 0)
      and app.ref_caps_for("happyhorse_ref") == (9, 0, 0)
      and app.ref_caps_for("happyhorse_edit") == (5, 1, 0)
      and app.ref_caps_for("vidu_20") == (7, 0, 0), "ref caps")
check(app.MODEL_REF_VIDEO_SECONDS_CAP["wan3_omni_ref"] == 15.0
      and app.MODEL_REF_VIDEO_SECONDS_CAP["happyhorse_edit"] == 60.0,
      "ref second caps")

# -- create validation --------------------------------------------
check(bad("wan3_omni_ref"), "wan3 ref needs media")
check(ok("wan3_omni_ref", reference_image_urls=["https://x/a.png"],
         reference_video_urls=["https://x/a.mp4"],
         reference_video_seconds=5)["mode"] == "reference",
      "wan3 ref runs")
check(bad("happyhorse_ref",
          reference_video_urls=["https://x/a.mp4"],
          reference_video_seconds=5), "hh ref needs an image")
check(ok("happyhorse_ref",
         reference_image_urls=["https://x/a.png"])["mode"]
      == "reference", "hh ref runs")
check(bad("kling_o3_vref",
          reference_image_urls=["https://x/a.png"]),
      "o3 vref needs the video")
check(ok("kling_o3_vref",
         reference_video_urls=["https://x/a.mp4"],
         reference_video_seconds=5)["mode"] == "reference",
      "o3 vref runs")
check(bad("happyhorse_edit",
          reference_image_urls=["https://x/a.png"]),
      "hh edit needs the video")
check(ok("happyhorse_edit",
         reference_video_urls=["https://x/a.mp4"],
         reference_video_seconds=30)["mode"] == "reference",
      "hh edit runs")
check(bad("flux3_video", start_image_png_b64="a",
          end_image_png_b64="b"), "flux3 end frame held")
check(ok("flux3_video", start_image_png_b64="a")["mode"] == "image",
      "flux3 image runs")
check(bad("vidu_20", duration_seconds=5), "vidu steps held")
check(ok("vidu_20", duration_seconds=4)["duration"] == 4
      and ok("vidu_20", duration_seconds=8)["duration"] == 8,
      "vidu bundles run")
check(bad("vidu_20", duration_seconds=8,
          reference_image_urls=["https://x/a.png"]),
      "vidu 8s reference held")
check(ok("vidu_20", duration_seconds=4,
         reference_image_urls=["https://x/a.png"])["mode"]
      == "reference", "vidu 4s reference runs")
check(ok("omni10", reference_video_urls=["https://x/a.mp4"],
         reference_video_seconds=5)["mode"] == "reference",
      "omni10 edit runs")

# -- billing -------------------------------------------------------
def est(m, r, out, ref=0, mode="text", owner=False):
    return pricing.per_second_estimate(
        m, r, out, ref, mode=mode, controls={}, segments=[out],
        owner=owner)


e = est("seedance25_omni", "720p", 10)
check(round(e["raw_cost_cents"], 2) == 170.1
      and e["balance_debit_cents"] == 214, f"s25 omni text {e}")
e = est("seedance25_omni", "720p", 10, 10, "reference")
check(round(e["raw_cost_cents"], 2) == 221.1
      and e["balance_debit_cents"] == 277, f"s25 omni ref {e}")
e = est("seedance25_flash_omni", "720p", 10, 10, "reference")
check(round(e["raw_cost_cents"], 2) == 184.1
      and e["balance_debit_cents"] == 231, f"flash omni ref {e}")
e = est("seedance25_omni", "720p", 10, 10, "reference", owner=True)
check(e["balance_debit_cents"] == 222, f"owner at raw {e}")
e = est("wan3_omni_ref", "720p", 10, 5, "reference")
check(round(e["raw_cost_cents"], 2) == 150.1
      and e["balance_debit_cents"] == 190, f"wan3 ref {e}")
e = est("kling_o3_vref", "720p", 10, 10, "reference")
check(round(e["raw_cost_cents"], 2) == 252.2
      and e["balance_debit_cents"] == 318, f"o3 vref {e}")
e = est("happyhorse_ref", "720p", 10)
check(round(e["raw_cost_cents"], 2) == 140.1
      and e["balance_debit_cents"] == 177, f"hh ref {e}")
e = est("happyhorse_edit", "720p", 15, 10, "reference")
check(round(e["raw_cost_cents"], 2) == 280.15
      and e["balance_debit_cents"] == 351, f"hh edit source {e}")
e = est("happyhorse_edit", "1080p", 15, 2, "reference")
check(round(e["raw_cost_cents"], 2) == 144.15
      and e["balance_debit_cents"] == 181, f"hh edit floor {e}")
e = est("vidu_20", "720p", 8)
check(round(e["raw_cost_cents"], 2) == 50.08
      and e["balance_debit_cents"] == 64, f"vidu 8s {e}")
e = est("vidu_20", "720p", 4, 4, "reference")
check(round(e["raw_cost_cents"], 2) == 80.04
      and e["balance_debit_cents"] == 101, f"vidu ref {e}")
check(pricing.flat_clip_cost_cents("omni10", "720p") == 20.0
      and pricing.flat_clip_segments("omni10", 10) == 1
      and pricing.flat_clip_segments("omni10", 20) == 2,
      "omni10 flat shape")
e = pricing.per_second_estimate("omni10", "720p", 5)
check(round(e["raw_cost_cents"], 2) == 20.05
      and e["balance_debit_cents"] == 26, f"omni10 quote {e}")
for lane, res in [("flux3_video", "720p"), ("flux3_video", "4K"),
                  ("wan3_omni_ref", "1080p"),
                  ("kling_o3_vref", "720p"),
                  ("happyhorse_ref", "1080p"),
                  ("happyhorse_edit", "1080p"),
                  ("vidu_20", "720p")]:
    lane_pic = pricing.frontier_lane(lane, res)
    check(lane_pic["sell_cents_per_second"]
          >= lane_pic["cost_cents_per_second"] * 1.25 - 0.01,
          f"margin {lane} {res}")
    check(pricing.frontier_lane(lane, res, owner=True)
          ["sell_cents_per_second"]
          == lane_pic["cost_cents_per_second"],
          f"owner raw {lane} {res}")

# -- image lanes ---------------------------------------------------
for lane, raw in [("minimax_h3_image", {"1K": 2.0, "2K": 6.0}),
                  ("minimax_h3_edit", {"1K": 3.0, "2K": 9.0})]:
    entry = pricing.IMAGE_LANES[lane]
    check(entry["provider"] == "wavespeed"
          and entry["raw_cents"] == raw, f"image lane {lane}")
    check(lane in controls.IMAGE_CONTROLS, f"image controls {lane}")
check(controls.IMAGE_CONTROLS["minimax_h3_edit"]["inputs"]
      == {"references": 9}, "h3 edit ref cap")
check(pricing.IMAGE_SIZE_LABELS["minimax_h3_image"]["2K"]
      == "2048 x 2048", "h3 size labels")

# -- mocked builders ------------------------------------------------
posts = []


def fake_post(job, url, headers, payload):
    posts.append((url, payload))
    return {"id": "t", "task_id": "t",
            "data": {"id": "t", "taskId": "t"}}


class Resp:
    status_code = 200
    text = ""

    def json(self):
        return {"data": {"id": "t"}}


ns.update({
    "jobs": {}, "_submit_post": fake_post,
    "_api_headers": lambda p: {},
    "_fal_token": lambda *a: "x", "_fal_headers": lambda *a: {},
    "_beatapi_media_url": lambda v, k: (
        v if v.startswith("https://") else f"https://m/{k}"),
    "_youart_media_url": lambda v, k: (
        v if v.startswith("https://") else f"https://m/{k}"),
    "_wavespeed_media_url": lambda v, k: (
        v if v.startswith("https://") else f"https://m/{k}"),
    "YOUART_BASE": "https://y",
    "YOUART_MODEL_IDS": app.YOUART_MODEL_IDS,
    "WAVESPEED_BASE": "https://w", "VIDU_BASE": "https://v",
    "_submit_failed": lambda j, d: (
        _ for _ in ()).throw(AssertionError(d)),
    "requests": SimpleNamespace(
        post=lambda *a, **k: (
            posts.append((a[0] if a else "", k.get("json"))),
            Resp())[1],
        get=lambda *a, **k: Resp()),
})
for n in ("submit_youart_job", "submit_fal_job",
          "submit_wavespeed_job", "submit_vidu_job",
          "_submit_provider_image"):
    exec(source_of(n), ns)


def run(b, m, p, base=None):
    posts.clear()
    job = {"id": "j", "model": m, "chain_index": 0}
    if base is None:
        ns[b](job, {}, p, "prompt")
    else:
        ns[b](job, {}, p, "prompt", base)
    return posts[-1]


url, out = run("submit_youart_job", "seedance25_omni",
               ok("seedance25_omni",
                  reference_image_urls=["https://x/a.png"],
                  reference_video_urls=["https://x/a.mp4"],
                  reference_video_seconds=5,
                  reference_audio_urls=["https://x/a.mp3"],
                  controls={"seed": 7}))
check(out["model"] == "Seedance25ProOmniGenerate"
      and "mode" not in out["params"]
      and "generate_audio" not in out["params"]
      and out["params"]["duration"] == "5"
      and out["params"]["resolution"] == "720p"
      and out["params"]["seed"] == 7
      and out["inputs"]["reference_images"] == ["https://x/a.png"]
      and out["inputs"]["reference_videos"] == ["https://x/a.mp4"]
      and out["inputs"]["reference_audios"] == ["https://x/a.mp3"],
      f"youart omni payload {out}")
url, out = run("submit_youart_job", "omni10",
               ok("omni10", controls={"seed": 3}))
check(out["model"] == "GeminiOmniFlashGenerate"
      and out["params"]["mode"] == "create"
      and out["params"]["resolution"] == "720p",
      f"youart omni10 payload {out}")
url, out = run("submit_fal_job", "flux3_video",
               ok("flux3_video", controls={"audio": False}),
               base="https://fal")
check("/blackforestlabs/flux-3/text-to-video" in url
      and out["duration"] == 5
      and out["generate_audio"] is False, f"fal flux3 {url} {out}")
url, out = run("submit_fal_job", "flux3_video",
               ok("flux3_video", start_image_png_b64="a"),
               base="https://fal")
check("/blackforestlabs/flux-3/image-to-video" in url
      and out["image_url"].startswith("data:image/png"),
      f"fal flux3 image {url} {out}")
url, out = run("submit_fal_job", "wan3_omni_ref",
               ok("wan3_omni_ref",
                  reference_image_urls=["https://x/a.png"],
                  reference_video_urls=["https://x/a.mp4"],
                  reference_video_seconds=5,
                  reference_audio_urls=["https://x/a.mp3"]),
               base="https://fal")
check("/alibaba/wan-3.0/reference-to-video" in url
      and out["reference_image_urls"] == ["https://x/a.png"]
      and out["reference_video_urls"] == ["https://x/a.mp4"]
      and out["reference_audio_urls"] == ["https://x/a.mp3"],
      f"fal wan3 ref {url} {out}")
url, out = run("submit_wavespeed_job", "kling_o3_vref",
               ok("kling_o3_vref",
                  reference_video_urls=["https://x/a.mp4"],
                  reference_video_seconds=5,
                  reference_image_urls=["https://x/a.png"]))
check(url.endswith("/kwaivgi/kling-video-o3-std/reference-to-video")
      and out["video"] == "https://x/a.mp4"
      and out["images"] == ["https://x/a.png"]
      and "generate_audio" not in out, f"ws vref {url} {out}")
url, out = run("submit_wavespeed_job", "happyhorse_ref",
               ok("happyhorse_ref",
                  reference_image_urls=["https://x/a.png"]))
check(url.endswith("/alibaba/happyhorse-1.0/reference-to-video")
      and out["images"] == ["https://x/a.png"]
      and out["resolution"] == "720p"
      and out["duration"] == 5, f"ws hh ref {url} {out}")
url, out = run("submit_wavespeed_job", "happyhorse_edit",
               ok("happyhorse_edit",
                  reference_video_urls=["https://x/a.mp4"],
                  reference_video_seconds=30,
                  reference_image_urls=["https://x/a.png"]))
check(url.endswith("/alibaba/happyhorse-1.0/video-edit")
      and out["video"] == "https://x/a.mp4"
      and "duration" not in out, f"ws hh edit {url} {out}")
url, out = run("submit_vidu_job", "vidu_20",
               ok("vidu_20", duration_seconds=4))
check(url.endswith("/ent/v2/text2video")
      and out["model"] == "vidu2.0" and out["duration"] == 4
      and "audio" not in out and "off_peak" not in out,
      f"vidu20 payload {url} {out}")

# image submits ride the shared WaveSpeed image branch
img_posts = []
ns["requests"] = SimpleNamespace(
    post=lambda *a, **k: (img_posts.append(k["json"]), Resp())[1],
    get=lambda *a, **k: Resp())
job = {"id": "j", "image_model": "minimax_h3_image",
       "image_size": "2K", "controls": {}}
ns["_submit_provider_image"](job, "prompt")
check(img_posts[-1].get("resolution") == "2k"
      and job.get("provider_task_id") == "t",
      f"h3 image submit {img_posts}")
job = {"id": "j", "image_model": "minimax_h3_edit",
       "image_size": "1K", "controls": {}}
ns["_submit_provider_image"](
    job, "prompt", reference_images=["https://x/a.png"])
check(img_posts[-1].get("resolution") == "1k"
      and img_posts[-1].get("images") == ["https://x/a.png"],
      f"h3 edit submit {img_posts}")

# -- mocked polls, one new lane per provider ----------------------
done = []
ns.update({
    "_poll_gate": lambda j: True,
    "_now": lambda: 10 ** 9,
    "_poll_done": lambda j, url, **k: done.append((j["model"], url)),
    "_poll_fail": lambda j, d: done.append((j["model"], "fail")),
    "_poll_retry_or_fail": lambda j: done.append(
        (j["model"], "retry")),
    "_note_unparsed": lambda j, p, s, d: done.append(
        (j["model"], "unparsed")),
    "_note_unparsed": lambda j, p, s, d: done.append(
        (j["model"], "unparsed")),
    "fail_fal_job": lambda j: done.append((j["model"], "fail")),
    "_settle_provider_image": lambda j, url: done.append(
        (j["image_model"], url)),
    "_fail_provider_image": lambda j, d: done.append(
        (j["image_model"], "fail")),
})
for n in ("mirror_youart_status", "mirror_fal_status",
          "mirror_wavespeed_status", "mirror_vidu_status",
          "mirror_provider_image", "_youart_result"):
    exec(source_of(n), ns)


class PollResp:
    def __init__(self, body):
        self.status_code = 200
        self._body = body

    def json(self):
        return self._body


def poll(fn_name, job, bodies):
    done.clear()
    queue = list(bodies)
    ns["requests"] = SimpleNamespace(
        get=lambda *a, **k: PollResp(queue.pop(0)),
        post=lambda *a, **k: PollResp({}))
    ns[fn_name](job)
    return done


job = {"id": "j", "model": "seedance25_omni", "status": "running",
       "provider_task_id": "t"}
out = poll("mirror_youart_status", job, [
    {"status": "succeeded",
     "outputs": {"edge-out": {"url": "https://x/v.mp4",
                              "duration": 5}},
     "usd_cost": 1.7}])
check(out == [("seedance25_omni", "https://x/v.mp4")],
      f"youart poll {out}")
job = {"id": "j", "model": "flux3_video", "status": "running",
       "provider_task_id": "t", "provider_status_url": "https://s",
       "provider_response_url": "https://r", "last_poll": 0}
out = poll("mirror_fal_status", job, [
    {"status": "COMPLETED"},
    {"video": {"url": "https://x/v.mp4"}, "duration": 5}])
check(out == [("flux3_video", "https://x/v.mp4")],
      f"fal poll {out}")
job = {"id": "j", "model": "kling_o3_vref", "status": "running",
       "provider_task_id": "t"}
out = poll("mirror_wavespeed_status", job, [
    {"data": {"status": "completed",
              "outputs": ["https://x/v.mp4"]}}])
check(out == [("kling_o3_vref", "https://x/v.mp4")],
      f"wavespeed poll {out}")
job = {"id": "j", "model": "vidu_20", "status": "running",
       "provider_task_id": "t"}
out = poll("mirror_vidu_status", job, [
    {"state": "success",
     "creations": [{"url": "https://x/v.mp4"}]}])
check(out == [("vidu_20", "https://x/v.mp4")], f"vidu poll {out}")
job = {"id": "j", "model": "minimax_h3_image",
       "image_model": "minimax_h3_image", "status": "running",
       "provider": "wavespeed", "provider_task_id": "t",
       "last_poll": 0}
out = poll("mirror_provider_image", job, [
    {"data": {"status": "completed",
              "outputs": ["https://x/i.png"]}}])
check(any(url == "https://x/i.png" for _, url in out),
      f"h3 image poll {out}")

if failures:
    print(f"FAIL ({len(failures)})")
    for x in failures:
        print(" -", x)
    sys.exit(1)
print("PASS check_youart_gap_fill")
