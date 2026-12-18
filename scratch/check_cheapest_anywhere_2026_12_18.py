"""Cheapest-anywhere pass (2026-12-18). Mocks only, no
network or spend.

Every lane whose cheapest-anywhere route differs from the
wired route, where an existing account/key can serve it
and the route is not policy-blocked, moved to that route
at the new raw rate (customer sells at raw x 1.25 through
the standard frontier math, owner pays raw). The big block
is ToAPIs (15+ lanes). Blocked routes stay put and are
named in the build report: YouArt (no account), Higgsfield
direct (no account), Pika API Club (subscription),
PiAPI (expiring credits), Luma direct (no published
price).
"""
import ast
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))
import app, controls, pricing  # noqa: E402

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)


# -- Route map ------------------------------------------------
ROUTES = [
    (("kling3", None, "text"), "toapis"),
    (("kling3", None, "image"), "toapis"),
    (("kling3", None, "reference"), "kie"),
    (("kling3_omni", None, None), "toapis"),
    (("kling_o1", None, None), "toapis"),
    (("kling3_turbo", None, None), "toapis"),
    (("kling26_std", None, None), "toapis"),
    (("kling26_pro", None, None), "toapis"),
    (("grok", "480p", None), "toapis"),
    (("grok", "720p", None), "toapis"),
    (("grok", "1080p", None), "kie"),
    (("grok15", None, None), "toapis"),
    (("hailuo20", None, None), "toapis"),
    (("seedance15pro", None, None), "toapis"),
    (("seedance2_fast", None, "text"), "toapis"),
    (("seedance2_fast", None, "image"), "toapis"),
    (("seedance2_fast", None, "reference"), "unifically"),
    (("wan26", None, None), "toapis"),
    (("wan26_flash", None, "text"), "vidlab"),
    (("wan26_flash", None, "image"), "toapis"),
    (("wan26_flash", None, "reference"), "toapis"),
    (("veo3_fast", "720p", None), "toapis"),
    (("veo3_fast", "1080p", None), "kie"),
    (("veo3_lite", "720p", None), "toapis"),
    (("veo3_lite", "1080p", None), "toapis"),
    (("veo3_lite", "4K", None), "unifically"),
    (("ltx25_fast", None, None), "replicate"),
    (("ltx25", "720p", "text"), "kie"),
    (("ltx25", "1080p", "image"), "kie"),
    (("ltx25", "720p", "reference"), "spicyapi"),
    (("ltx25", "4K", "text"), "spicyapi"),
    (("seedance2fast_unc", None, None), "hotapi"),
    (("seedance2mini_unc", None, None), "hotapi"),
    (("seedance25_unc", None, None), "wavespeed"),
    (("wan3_unc", None, None), "wavespeed"),
    (("wan3pro_unc", None, None), "spicyapi"),
    (("vidu_q3_pro", None, None), "vidu"),
    (("vidu_q3_turbo", None, None), "vidu"),
    (("vidu_q3_mix", "720p", None), "vidu"),
    (("vidu_q3_mix", "1080p", None), "vidlab"),
    (("vidu_q4", "1080p", None), "vidu"),
    (("vidu_q4", "720p", None), "kie"),
    (("vidu_q4", "2K", None), "unifically"),
    (("wan25", "720p", None), "kie"),
    (("wan25", "1080p", None), "kie"),
    (("wan25", "480p", None), "vidlab"),
    (("wan27", None, None), "kie"),
    (("minimax_h3_max", "720p", None), "cometapi"),
    (("minimax_h3_max", "480p", None), "unifically"),
    (("minimax_h3_max", "1080p", None), "vidlab"),
    (("seedance2", "480p", None), "cometapi"),
    (("seedance2", "720p", None), "unifically"),
    (("h3_fast", None, None), "minimax"),
]
for (model, res, mode), want in ROUTES:
    got = app.provider_for(model, res, mode)
    check(got == want, f"route {model}/{res}/{mode}: {got} != {want}")
check(app.PROVIDER_KEY_ENV["toapis"] == "TOAPIS_API_KEY",
      "toapis key env")

# -- Rates and sells ------------------------------------------
R = pricing.PROVIDER_RATES_CENTS_PER_SECOND
check(R["kling3_omni"] == {"720p": 8.0, "1080p": 10.0, "4K": 30.0},
      f"omni rates {R['kling3_omni']}")
check(R["kling_o1"] == {"720p": 6.0, "1080p": 8.0}, "o1 rates")
check(R["kling3_turbo"] == {"720p": 8.0, "1080p": 10.0}, "turbo rates")
check(R["kling26_std"] == {"720p": 3.22}, "k26 std rates")
check(R["kling26_pro"] == {"1080p": 10.94}, "k26 pro rates")
check(R["grok"] == {"480p": 1.0, "720p": 1.0, "1080p": 4.0},
      "grok rates")
check(R["grok15"] == {"480p": 1.02, "720p": 1.91, "1080p": 2.4},
      "grok15 rates")
check(R["hailuo20"] == {"720p": 3.89, "1080p": 6.48}, "hailuo rates")
check(R["seedance15pro"] == {"480p": 2.04, "720p": 4.4,
                             "1080p": 10.8}, "s15pro rates")
check(R["seedance2_fast"] == {"480p": 4.16, "720p": 8.95},
      "s2fast rates")
check(R["wan26"] == {"720p": 6.0, "1080p": 10.0}, "wan26 rates")
check(R["wan26_flash"] == {"720p": 3.0, "1080p": 5.0}, "flash rates")
check(R["ltx25"] == {"720p": 7.2, "1080p": 10.2, "2K": 19.0,
                     "4K": 30.0}, "ltx25 rates")
check(R["ltx25_fast"] == {"720p": 3.0, "1080p": 6.0, "2K": 12.0,
                          "4K": 24.0}, "ltx fast rates")
check(R["seedance2fast_unc"] == {"480p": 5.3, "720p": 11.3},
      "s2fast unc rates")
check(R["seedance2mini_unc"] == {"480p": 3.0, "720p": 6.0},
      "s2mini unc rates")
check(R["seedance25_unc"] == {"480p": 18.0, "720p": 36.0,
                              "1080p": 90.0}, "s25 unc rates")
check(R["wan3_unc"] == {"480p": 5.0, "720p": 10.0, "1080p": 20.0},
      "wan3 unc rates")
check(R["wan3pro_unc"] == {"1080p": 14.4, "2K": 16.0, "4K": 18.4},
      "wan3pro unc rates")
check(R["vidu_q3_pro"] == {"480p": 4.5, "720p": 10.0,
                           "1080p": 12.0}, "q3 pro rates")
check(R["vidu_q3_turbo"] == {"480p": 3.5, "720p": 6.0,
                             "1080p": 6.5}, "q3 turbo rates")
check(R["vidu_q3_mix"] == {"720p": 12.0, "1080p": 15.0},
      "q3 mix rates")
check(R["vidu_q4"]["1080p"] == 8.0, "q4 1080p rate")
check(R["wan25"] == {"480p": 5.0, "720p": 6.0, "1080p": 10.0},
      "wan25 rates")
check(R["wan27"] == {"720p": 8.0, "1080p": 12.0}, "wan27 rates")
check(R["minimax_h3_max"]["720p"] == 6.4, "h3max 720p rate")
check(R["seedance2"]["480p"] == 6.32, "seedance2 480p rate")
check(R["h3_fast"] == {"480p": 4.0, "720p": 6.0}, "h3 fast rates")
D = pricing.DISPLACED_RATES_CENTS_PER_SECOND
check(D["kling3_omni_unifically"]["720p"] == 10.1, "omni displaced")
check(D["seedance2_fast_unifically"]["720p"] == 9.18, "s2f displaced")
check(D["wan3pro_unc_wiro"]["1080p"] == 18.0, "wan3pro displaced")

SELLS = [
    ("kling_o1", "720p", 7.625), ("kling3_turbo", "720p", 10.125),
    ("kling26_std", "720p", 4.15), ("seedance15pro", "720p", 5.625),
    ("wan26", "720p", 7.625), ("ltx25", "720p", 9.125),
    ("ltx25_fast", "720p", 3.875),
    ("seedance2fast_unc", "480p", 6.75),
    ("seedance2mini_unc", "480p", 3.875),
    ("seedance25_unc", "720p", 54.126),
    ("vidu_q3_pro", "720p", 12.625),
    ("vidu_q3_turbo", "480p", 4.5), ("vidu_q3_mix", "720p", 15.125),
    ("vidu_q4", "1080p", 10.125), ("wan25", "720p", 7.625),
    ("wan27", "720p", 10.125), ("minimax_h3_max", "720p", 8.125),
    ("seedance2", "480p", 8.025), ("h3_fast", "720p", 7.625),
    ("grok", "720p", 1.375),
]
for model, res, want in SELLS:
    got = pricing.frontier_lane(model, res)["sell_cents_per_second"]
    check(got == want, f"sell {model} {res}: {got} != {want}")
    own = pricing.frontier_lane(model, res, owner=True)
    check(own["sell_cents_per_second"] == round(
        pricing.per_second_lane_cost_cents(model, res), 3),
        f"owner raw {model} {res}")

# Variant snapshots: omni audio split, kling26 pro silent,
# wan26 flash route split.
e = pricing.per_second_estimate(
    "kling3_omni", "720p", 5, mode="text", controls={"audio": True})
check(e["sell_cents_per_second"] == 10.125,
      f"omni sound sell {e['sell_cents_per_second']}")
check(round(e["raw_cost_cents"], 2) == 40.05, "omni sound raw")
e = pricing.per_second_estimate(
    "kling3_omni", "720p", 5, mode="text", controls={"audio": False})
check(e["sell_cents_per_second"] == 7.625,
      f"omni silent sell {e['sell_cents_per_second']}")
e = pricing.per_second_estimate(
    "kling26_pro", "1080p", 5, mode="text", controls={"audio": False})
check(e["sell_cents_per_second"] == 6.963,
      f"k26pro silent sell {e['sell_cents_per_second']}")
e = pricing.per_second_estimate(
    "wan26_flash", "720p", 5, mode="image", controls={"audio": False})
check(e["sell_cents_per_second"] == 2.0,
      f"flash toapis silent sell {e['sell_cents_per_second']}")
e = pricing.per_second_estimate(
    "wan26_flash", "720p", 5, mode="text", controls={"audio": False})
check(e["sell_cents_per_second"] == 3.875,
      f"flash vidlab silent sell {e['sell_cents_per_second']}")
e = pricing.per_second_estimate(
    "wan26_flash", "720p", 5, mode="text", controls={"audio": True})
check(e["sell_cents_per_second"] == 6.375,
      f"flash vidlab sound sell {e['sell_cents_per_second']}")
e = pricing.per_second_estimate(
    "wan26_flash", "720p", 5, mode="image", controls={"audio": True})
check(e["sell_cents_per_second"] == 3.875,
      f"flash toapis sound sell {e['sell_cents_per_second']}")

# Higgsfield comparison figures corrected (2026-12-18 sweep).
HP = pricing.HIGGSFIELD_POLICY_CENTS_PER_SECOND
check(HP["kling3"]["720p"] == 10.71, "higgsfield kling3 figure")
check(HP["kling4_flash"]["720p"] == 9.4, "higgsfield flash figure")

# Flat Veo tiers on ToAPIs.
check(pricing.flat_clip_cost_cents("veo3_fast", "720p") == 14.0,
      "veo fast 720p flat")
check(pricing.flat_clip_cost_cents("veo3_lite", "720p") == 7.0,
      "veo lite 720p flat")
check(pricing.flat_clip_cost_cents("veo3_lite", "1080p") == 7.0,
      "veo lite 1080p flat")
check(pricing.flat_clip_cost_cents("veo3_fast", "1080p") == 32.5,
      "veo fast 1080p stays kie")
check(app._duration_shape("veo3_fast", "720p") == ([8], [8]),
      "veo fast 720p shape")
check(app._duration_shape("veo3_lite", "1080p") == ([8], [8]),
      "veo lite 1080p shape")
check(app.duration_plan("veo3_fast", 8, "720p")["segments"] == [8],
      "veo fast 720p plan")
check(app.duration_plan("veo3_fast", 4, "1080p")["segments"] == [4],
      "veo fast 1080p plan")
try:
    app.duration_plan("veo3_fast", 4, "720p")
    check(False, "veo fast 720p 4s must refuse")
except ValueError:
    pass

# Image lanes.
G = pricing.IMAGE_LANES["gpt_image2"]
check(G["provider"] == "toapis"
      and set(G["raw_cents"].values()) == {1.5},
      f"gpt_image2 lane {G}")
K = pricing.IMAGE_LANES["flux_kontext_pro"]
check(K["provider"] == "kie"
      and set(K["raw_cents"].values()) == {2.5},
      f"kontext lane {K}")

# Controls follow the new routes.
builders = {r["submit"]["builder"]
            for r in controls.video_entry("kling3")["controls"]}
check(builders == {"toapis"}, f"kling3 control builders {builders}")
# Omni and Kling 2.6 Pro keep their sound records on the
# UnificAlly builder so the spare submit still applies
# them; the ToAPIs submit reads the pick directly.
for lane in ("kling3_omni", "kling26_pro"):
    builders = {r["submit"]["builder"]
                for r in controls.video_entry(lane)["controls"]}
    check(builders == {"unifically"},
          f"{lane} control builders {builders}")

# -- Mocked submits -------------------------------------------
SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)


def source_of(name):
    for node in ast.walk(TREE):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return ast.get_source_segment(SRC, node)
    raise AssertionError(name)


posts = []
ns = dict(vars(app))
ns.update({
    "jobs": {},
    "TOAPIS_BASE": "https://api.toapis.com",
    "REPLICATE_BASE": "https://api.replicate.com",
    "KIE_BASE": "https://api.kie.ai",
    "VIDU_BASE": "https://api.vidu.com",
    "MINIMAX_BASE": "https://api.minimax.io",
    "HOTAPI_BASE": "https://api.hotapi.ai",
    "_api_headers": lambda p: {},
    "_beatapi_media_url": lambda v, k: f"https://media/{k}.png",
    "_data_uri": lambda v: "data:image/png;base64,x",
    "_submit_post": lambda j, u, h, p: (
        posts.append((u, p)), {"data": {"id": "t1", "taskId": "t1",
                                        "task_id": "t1"}})[1],
    "_submit_failed": lambda j, d: (_ for _ in ()).throw(
        AssertionError(d)),
    "apply_video_controls": lambda p, j, pr, b: p,
})
for _node in ast.walk(TREE):
    if isinstance(_node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "TOAPIS_VIDEO_MODELS"
            for t in _node.targets):
        ns["TOAPIS_VIDEO_MODELS"] = ast.literal_eval(_node.value)
for name in ("submit_toapis_job", "submit_replicate_job",
             "submit_vidu_job", "submit_minimax_job",
             "submit_hotapi_job", "submit_kie_job"):
    exec(source_of(name), ns)


def params(**kw):
    base = {"mode": "text", "resolution": "720p", "duration": 5,
            "aspect_ratio": "16:9", "start_image": None,
            "end_image": None, "reference_image_urls": [],
            "reference_video_urls": [], "reference_audio_urls": [],
            "controls": {}}
    base.update(kw)
    return base


ns["submit_toapis_job"]({"id": "j1", "model": "kling3"},
                        {}, params(controls={"audio": True}), "p")
url, out = posts[-1]
check(url.endswith("/v1/videos/generations"), "toapis url")
check(out["model"] == "kling-v3" and out["mode"] == "std",
      f"toapis kling3 {out}")
check(out["client_business_id"] == "j1-0", "toapis business id")

ns["submit_toapis_job"](
    {"id": "j2", "model": "wan26_flash"}, {},
    params(mode="image", start_image="a", controls={"audio": False}),
    "p")
url, out = posts[-1]
check(out["model"] == "wan2.6-flash" and out["audio"] is False
      and out["image_urls"] == ["https://media/first-frame.png"],
      f"toapis flash {out}")

ns["submit_toapis_job"](
    {"id": "j3", "model": "veo3_lite"}, {},
    params(mode="image", resolution="1080p", start_image="a"), "p")
url, out = posts[-1]
check(out["model"] == "veo3.1-lite" and out["duration"] == 8
      and out["metadata"]["resolution"] == "1080p"
      and out["metadata"]["generation_type"] == "frame",
      f"toapis veo lite {out}")

ns["submit_toapis_job"](
    {"id": "j4", "model": "grok15"}, {},
    params(mode="reference", reference_image_urls=["r"]), "p")
url, out = posts[-1]
check(out["video_generation_mode"] == "reference_images_to_video",
      f"toapis grok15 {out}")

ns["submit_toapis_job"]({"id": "j5", "model": "hailuo20"}, {},
                        params(), "p")
url, out = posts[-1]
check(out["model"] == "MiniMax-Hailuo-02"
      and out["resolution"] == "768P", f"toapis hailuo {out}")

ns["submit_replicate_job"]({"id": "j6", "model": "ltx25_fast"},
                            {}, params(), "p")
url, out = posts[-1]
check("lightricks/ltx-2.5-fast/predictions" in url
      and out["input"]["resolution"] == "720p",
      f"replicate {url} {out}")

ns["submit_vidu_job"]({"id": "j7", "model": "vidu_q3_pro"}, {},
                       params(), "p")
url, out = posts[-1]
check(url.endswith("/ent/v2/text2video")
      and out["model"] == "viduq3-pro" and out["off_peak"] is False,
      f"vidu pro {out}")
ns["submit_vidu_job"]({"id": "j8", "model": "vidu_q3_pro"}, {},
                       params(mode="reference",
                              reference_image_urls=["r"]), "p")
url, out = posts[-1]
check(out["model"] == "viduq3-turbo", f"vidu pro reference {out}")

ns["submit_minimax_job"]({"id": "j9", "model": "h3_fast"}, {},
                          params(), "p")
url, out = posts[-1]
check(out["model"] == "MiniMax-H3-Highspeed"
      and out["resolution"] == "768P", f"minimax {out}")

ns["submit_hotapi_job"]({"id": "j10", "model": "seedance2fast_unc"},
                         {}, params(mode="image", start_image="a"),
                         "p")
url, out = posts[-1]
check(url.endswith("/v1/seedance-2.0-fast-spicy/image-to-video")
      and out["resolution"] == "720p", f"hotapi {url} {out}")

ns["submit_kie_job"]({"id": "j11", "model": "wan27"}, {},
                      params(), "p")
url, out = posts[-1]
check(out["model"] == "wan/2-7-text-to-video"
      and out["input"]["resolution"] == "720p"
      and out["input"]["generate_audio"] is True, f"kie wan27 {out}")

# Image submit branches exist for the two new image routes.
img_src = source_of("_submit_provider_image")
check('"flux1-kontext"' in img_src, "kie image branch")
check("/v1/images/generations" in img_src, "toapis image branch")
check('provider == "toapis"' in source_of("mirror_provider_image"),
      "toapis image mirror")

if failures:
    print("FAIL")
    [print(" -", x) for x in failures]
    sys.exit(1)
print("PASS cheapest anywhere 2026-12-18")
