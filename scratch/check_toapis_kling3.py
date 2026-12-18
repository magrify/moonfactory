"""ToAPIs Kling 3.0 active route. Mocks only, no network or spend."""
import ast
import os
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))
os.environ.pop("TOAPIS_API_KEY", None)
import app, pricing  # noqa: E402

failures = []
def check(cond, msg):
    if not cond:
        failures.append(msg)

def est(res, mode="text", audio=True, seconds=5, owner=False):
    return pricing.per_second_estimate(
        "kling3", res, seconds, mode=mode,
        controls={"audio": audio}, owner=owner)

old = {("720p","text",True):10.485,("720p","image",True):10.485,
 ("720p","reference",True):11.792,("720p","text",False):7.513,
 ("720p","image",False):7.513,("720p","reference",False):8.525,
 ("1080p","text",True):19.0,("1080p","image",True):19.0,
 ("1080p","reference",True):19.0,("1080p","text",False):10.013,
 ("1080p","image",False):10.013,("1080p","reference",False):11.326,
 ("4K","text",True):47.313,("4K","image",True):47.313,
 ("4K","reference",True):47.313,("4K","text",False):47.313,
 ("4K","image",False):47.313,("4K","reference",False):47.313}
if True:
    check(app.provider_for("kling3", "720p", "text") == "toapis", "text route")
    check(app.provider_for("kling3", "4K", "image") == "toapis", "image route")
    check(app.provider_for("kling3", "720p", "reference") == "kie", "ref route")
    raw = {"720p": (6.01, 9.01), "1080p": (8.01, 12.01),
           "4K": (30.01, 30.01)}
    for res, (silent, sound) in raw.items():
        for mode in ("text", "image"):
            check(round(est(res, mode, False)["raw_cost_cents"] / 5, 2) == silent,
                  f"silent raw {res} {mode}")
            check(round(est(res, mode, True)["raw_cost_cents"] / 5, 2) == sound,
                  f"sound raw {res} {mode}")
            check(round(est(res, mode, True, owner=True)
                        ["sell_cents_per_second"], 2) == sound,
                  f"owner raw {res} {mode}")
    # Only losing 720p sound text/image customer cells move
    # on the sound side. Silent text/image cells moved to
    # the ToAPIs basis 2026-12-18 (cheapest-route pass):
    # 7.513 at 720p, 10.013 at 1080p; silent reference
    # cells keep the frozen Kie shelf (8.525 / 11.326).
    for key, sell in old.items():
        got = est(key[0], key[1], key[2])["sell_cents_per_second"]
        want = 9.666 if key[0] == "720p" and key[1] != "reference" and key[2] else sell
        check(got == want, f"shelf {key}: {got} != {want}")
    check(pricing.displayed_sell_cents_per_second("kling3", "720p") == 9.666,
          "picker")
    for seconds in range(3, 121):
        debit = pricing.customer_debit_cents(9.666 * seconds)
        check(debit < 9.833 * seconds, f"debit loses at {seconds}s")
        check(debit * (1 - pricing.STRIPE_PCT) > 9.01 * seconds,
              f"debit below cost at {seconds}s")
    check(round(9.666 * 0.971 - 9.01, 3) == 0.376, "profit")

# Mock the exact builder and poller from app.py.
SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)
def source_of(name):
    for node in ast.walk(TREE):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return ast.get_source_segment(SRC, node)
    raise AssertionError(name)

posts, done, failed = [], [], []
ns = dict(vars(app))
_TOAPIS_MODELS = None
for _node in ast.walk(TREE):
    if isinstance(_node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "TOAPIS_VIDEO_MODELS"
            for t in _node.targets):
        _TOAPIS_MODELS = ast.literal_eval(_node.value)
ns.update({
    "TOAPIS_VIDEO_MODELS": _TOAPIS_MODELS,
    "jobs": {}, "TOAPIS_BASE": "https://api.toapis.com",
    "_api_headers": lambda p: {},
    "_beatapi_media_url": lambda v, k: f"https://media/{k}.png",
    "_submit_post": lambda j, u, h, p: (posts.append((u, p)), {"id": "t1"})[1],
    "_submit_failed": lambda j, d: (_ for _ in ()).throw(AssertionError(d)),
    "_poll_gate": lambda j: True,
    "_poll_done": lambda j, u: done.append(u),
    "_poll_fail": lambda j, d: failed.append(d),
    "_poll_retry_or_fail": lambda j: failed.append("retry"),
    "_note_unparsed": lambda *a: failed.append("unparsed"),
})
for name in ("submit_toapis_job", "mirror_toapis_status"):
    exec(source_of(name), ns)

params = {"mode": "image", "resolution": "1080p", "duration": 7,
          "aspect_ratio": "auto", "start_image": "a", "end_image": "b",
          "controls": {"audio": False, "guidance_scale": 0.7,
                       "negative_prompt": "no text", "shot_type": "multi"}}
ns["submit_toapis_job"]({"id": "j", "model": "kling3", "chain_index": 0},
                        {}, params, "prompt")
url, out = posts[-1]
check(url.endswith("/v1/videos/generations"), "submit url")
check(out["model"] == "kling-v3" and out["mode"] == "pro"
      and out["duration"] == 7 and out["audio"] is False, f"payload {out}")
check(out["image_with_roles"] == [
    {"url": "https://media/first-frame.png", "role": "first_frame"},
    {"url": "https://media/last-frame.png", "role": "last_frame"}], "roles")
check(out["metadata"] == {"cfg_scale": 0.7, "negative_prompt": "no text"},
      "metadata")
check(out["multi_shot"] is True and out["shot_type"] == "intelligence", "shots")
check("aspect_ratio" not in out, "image shape sent")

params.update({"mode": "text", "resolution": "4K", "aspect_ratio": "1:1",
               "controls": {"audio": True, "shot_type": "single"}})
ns["submit_toapis_job"]({"id": "j2", "model": "kling3"}, {}, params, "p")
out = posts[-1][1]
check(out["mode"] == "4k" and out["aspect_ratio"] == "1:1"
      and "multi_shot" not in out, f"text payload {out}")

class Resp:
    status_code = 200
    def json(self):
        return {"data": {"status": "completed",
                "result": {"data": [{"url": "https://files/x.mp4"}]}}}
ns["requests"] = SimpleNamespace(get=lambda *a, **k: Resp())
ns["mirror_toapis_status"]({"id": "j", "provider_task_id": "t1",
                            "status": "running"})
check(done == ["https://files/x.mp4"] and not failed, "poll")
check('"toapis": "TOAPIS_API_KEY"' in SRC
      and "submit_toapis_job(job, body, params, prompt)" in SRC
      and "return mirror_toapis_status(job)" in SRC, "dispatch")

if failures:
    print("FAIL"); [print(" -", x) for x in failures]; sys.exit(1)
print("PASS ToAPIs Kling 3.0")
