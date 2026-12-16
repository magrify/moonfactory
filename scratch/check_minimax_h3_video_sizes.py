"""MiniMax H3 video sizes.

No network. Run: modal-venv python scratch/check_minimax_h3_video_sizes.py
"""
import ast
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))
import app, pricing  # noqa: E402

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)


SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)


def func_src(name):
    for node in ast.walk(TREE):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and node.name == name:
            return ast.get_source_segment(SRC, node) or ""
    return ""


mid = "minimax_h3_unc"
sizes = ["480p", "720p", "1080p", "2K", "4K"]
check(list(pricing.MODEL_RESOLUTIONS[mid]) == sizes, "video sizes")
check(app.offered_resolutions(
    mid, pricing.PROVIDER_RATES_CENTS_PER_SECOND) == sizes,
    "offered video sizes")
check(app.ref_caps_for(mid) == (4, 1, 0), "reference limits")
check(pricing.frontier_lane(mid, "2K")["sell_cents_per_second"] == 6.375,
      "2K price")
check(pricing.frontier_lane(mid, "4K")["sell_cents_per_second"] == 12.625,
      "4K price")
check(app.offered_resolutions(
          mid, pricing.PROVIDER_RATES_CENTS_PER_SECOND)
      == ["480p", "720p", "1080p", "2K", "4K"]
      and "MODEL_OPTS" not in SRC, "config size menu")

sent = {}
ns = {
    "HOTAPI_BASE": "https://example.test",
    "_beatapi_media_url": lambda value, kind: value,
    "_api_headers": lambda provider: {},
    "_submit_failed": lambda job, msg: (_ for _ in ()).throw(
        RuntimeError(msg)),
    "_submit_post": lambda job, url, headers, payload: (
        sent.update(url=url, payload=payload) or {"id": "task"}),
    "jobs": {},
    "apply_video_controls": app.apply_video_controls,
}
exec(func_src("submit_hotapi_job"), ns)

base = {"duration": 10, "resolution": "2K", "aspect_ratio": "16:9",
        "mode": "text", "start_image": None, "end_image": None,
        "reference_image_urls": [], "reference_video_urls": []}
for size, sent_size in (("480p", "480p"), ("720p", "768p"),
                        ("1080p", "1080p"), ("2K", "2k"), ("4K", "4k")):
    params = dict(base, resolution=size)
    ns["submit_hotapi_job"]({"id": "job", "model": mid}, {}, params, "A quiet street")
    check(sent["payload"] == {
        "prompt": "A quiet street", "duration_seconds": 10,
        "resolution": sent_size, "ratio": "16:9"},
        f"{size} request {sent['payload']}")

params = dict(base, mode="reference",
              reference_image_urls=["https://example.test/image.png"],
              reference_video_urls=["https://example.test/video.mp4"])
ns["submit_hotapi_job"]({"id": "job", "model": mid}, {}, params, "A quiet street")
check(sent["payload"]["reference_image_urls"]
      == ["https://example.test/image.png"], "reference image")
check(sent["payload"]["reference_video_urls"]
      == ["https://example.test/video.mp4"], "reference video")

if failures:
    print("FAIL check_minimax_h3_video_sizes")
    for failure in failures:
        print(" -", failure)
    sys.exit(1)
print("PASS check_minimax_h3_video_sizes")
