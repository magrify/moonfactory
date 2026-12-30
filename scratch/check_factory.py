"""Local checks for the video factory (2026-12-30): platform/
factory.py (discovery, corpus, scripting, production planning,
distribution drafts), the MCP factory tools over stub cores,
the CLI factory commands' parser shape, and the app.py wiring
pins (routes, the Post control beside Save, factory.py in both
image file lists, the MCP service callbacks).

Zero spend throughout: no network, no Modal calls, no jobs.
Quotes run against stub cores that record what they were
handed. Run: python3 scratch/check_factory.py
"""
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))

import factory  # noqa: E402
import mcp_server  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "moonfactory_cli", ROOT / "cli" / "moonfactory.py")
cli = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cli)

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)
    return cond


# -- discovery: platforms, outliers, ranking -------------------------------

check(factory.platform_for_url(
    "https://www.tiktok.com/@c/video/1") == "tiktok", "tiktok url")
check(factory.platform_for_url(
    "https://youtu.be/abc") == "youtube", "youtu.be url")
check(factory.platform_for_url(
    "https://example.com/x") == "", "unknown host")

cand = {"url": "https://www.tiktok.com/@c/video/1", "creator": "c",
        "title": "tiny home tour nobody expected",
        "views": 2400000, "creator_baseline_views": 120000}
cleaned = factory.clean_candidate(cand)
check(cleaned["outlier"] is True and cleaned["outlier_ratio"] == 20.0,
      "20x over baseline with real views is an outlier")
small = factory.clean_candidate({**cand, "views": 400,
                                 "creator_baseline_views": 20})
check(small["outlier"] is False, "10x on 400 views is not a signal")
flat = factory.clean_candidate({**cand, "views": 130000})
check(flat["outlier"] is False, "barely over baseline is no outlier")
check(factory.clean_candidate({"url": "https://x.com/a/status/1"})[
    "platform"] == "x", "platform read from the url")

# -- corpus: judging, JSONL, matching --------------------------------------

corpus = [
    factory.corpus_entry(cand, "yes", "the tour format hooks fast", 1.0),
    factory.corpus_entry(
        {"url": "https://www.tiktok.com/@d/video/2",
         "title": "crypto giveaway scam reaction"},
        "no", "scam bait, not my niche", 2.0),
]
lines = factory.corpus_jsonl(corpus).strip().split("\n")
check(len(lines) == 2 and json.loads(lines[0])["verdict"] == "yes",
      "corpus exports one JSONL line per judgement")
check(factory.searches_jsonl([{"query": "q", "candidates": 3}])
      .strip().startswith("{"), "search log exports as JSONL")

hit = factory.corpus_match(
    {"title": "tiny home tour secrets", "hook": "tour"}, corpus)
miss = factory.corpus_match(
    {"title": "crypto giveaway winner", "hook": "scam"}, corpus)
check(hit["score"] > miss["score"], "corpus yeses pull harder than nos")
check("tour" in hit["yes_hits"], "matched yes word named")

ranked = factory.rank_candidates([flat, cand], corpus)
check(ranked[0]["url"] == cand["url"], "outlier ranks first")

# -- profile ----------------------------------------------------------------

profile = factory.clean_profile({
    "business": "RV park websites", "niche": "tiny homes",
    "voice_tone": "plain and direct", "voice_phrases": "look, here is the thing",
    "voice_avoid": "synergy", "cta": "Follow for the next tour"})
md = factory.profile_markdown(profile)
check(md.startswith("# Business") and "tiny homes" in md,
      "profile renders as business.md")

# -- scripting ---------------------------------------------------------------

script = factory.build_script(
    {"title": "Tiny home tour", "hook": "This tiny home costs less than a car",
     "points": ["It sleeps four", "The kitchen folds away"],
     "url": cand["url"]}, profile, corpus)
check(script["method"] == "deterministic_voice_template",
      "script method is named, not dressed up")
check("less than a car" in script["speech_script"],
      "hook lands in the spoken script")
check("Follow for the next tour" in script["speech_script"],
      "profile call to action closes the script")
check("synergy" not in script["speech_script"],
      "avoid words stay out")
check(len(script["beats"]) >= 3 and script["beats"][0]["role"] == "hook",
      "beats carry hook first")
check(script["source_url"] == cand["url"], "script keeps its source")

# -- production planning on the real catalog shape ---------------------------

catalog = {
    "models": [{"id": "wan2.2", "label": "Wan 2.2"},
               {"id": "seedance", "label": "Seedance 2.5"},
               {"id": "cheapvid", "label": "Cheap Vid"}],
    "image_models": [{"id": "nano_banana_pro",
                      "label": "Nano Banana Pro"},
                     {"id": "cheapimg", "label": "Cheap Img"}],
    "audio_models": [{"id": "ace", "label": "ACE-Step"}],
}
rates = {"seedance": 30.0, "wan2.2": 5.0, "cheapvid": 1.0,
         "nano_banana_pro": 9.0, "cheapimg": 2.0}
plan = factory.plan_production(script, catalog,
                               rate_of=lambda mid: rates.get(mid))
check(plan["video_model"] == "seedance",
      "flagship default is Seedance 2.5")
check(plan["cover"]["model"] == "nano_banana_pro",
      "flagship cover is Nano Banana Pro")
check(all(s["body"]["aspect"] == "9:16" for s in plan["scenes"]),
      "scenes are vertical")
check(all(s["body"]["speech_script"] for s in plan["scenes"]),
      "every scene carries its spoken line")
cheap = factory.plan_production(script, catalog, strategy="cheapest",
                                rate_of=lambda mid: rates.get(mid))
check(cheap["video_model"] == "cheapvid"
      and cheap["cover"]["model"] == "cheapimg",
      "cheapest strategy picks the cheapest priced lanes")
empty = factory.plan_production(script, {})
check(empty["gaps"], "a catalog with no lanes names its gaps")

# -- distribution: fit, limits, drafts, blockers -----------------------------

video_media = {"kind": "video", "aspect": "9:16",
               "duration_seconds": 40, "job_id": "j1"}
built = factory.build_post_drafts(
    video_media, ["tiktok", "youtube", "x", "myspace"],
    caption="x" * 300, title="t" * 120, when=3.0)
by_platform = {d["platform"]: d for d in built["drafts"]}
check(by_platform["tiktok"]["status"] == "draft", "tiktok draft fits")
check(by_platform["x"]["status"] == "needs_edit"
      and by_platform["x"]["problems"], "X caption limit named")
check(by_platform["youtube"]["status"] == "needs_edit",
      "YouTube title limit named")
check(any(r["platform"] == "myspace" for r in built["refused"]),
      "unknown platform refused plainly")
wide = factory.build_post_drafts(
    {"kind": "video", "aspect": "16:9", "job_id": "j2"}, ["tiktok"])
check(wide["drafts"] and not wide["refused"],
      "any shape of video drafts to TikTok (no format gating)")
img = factory.build_post_drafts(
    {"kind": "image", "aspect": "1:1", "job_id": "j3"},
    ["tiktok", "threads"])
check(len(img["drafts"]) == 2 and not img["refused"],
      "an image drafts to every social platform too")
labels = {k: s["label"] for k, s in factory.POST_PLATFORMS.items()}
check(labels == {"tiktok": "TikTok", "instagram": "Instagram",
                 "youtube": "YouTube", "x": "X",
                 "facebook": "Facebook", "linkedin": "LinkedIn",
                 "threads": "Threads", "pinterest": "Pinterest"},
      "picker shows plain platform names only, social only")
check(all((ROOT / "platform" / "cinematic" / "logos"
           / (s["logo"] + ".svg")).exists()
          for s in factory.POST_PLATFORMS.values()),
      "every picker platform has its real logo file")
check(not any(s["route"] == "videonest"
              for s in factory.POST_PLATFORMS.values()),
      "no draft rides the parked distribution route")

draft = dict(by_platform["tiktok"])
check(factory.publish_blocker(draft, {"direct": True}),
      "unapproved draft cannot publish")
draft["status"] = "approved"
check(factory.publish_blocker(draft, {"direct": True}) == "",
      "approved draft with a direct route has no blocker")
blocker = factory.publish_blocker(
    draft, {"hosting": True, "direct": False})
check("per-user account connection" in blocker
      and "TikTok" in blocker,
      "unbuilt direct route names the exact blocked step")
check("MOONFACTORY_MONID_API_KEY" not in blocker
      and "Monid" not in blocker and "VideoNest" not in blocker,
      "the blocker never names a vendor or a key")

status = factory.providers_status(lambda name: None)
check(all(p["configured"] for p in status
          if p["id"] in ("pasted", "agent_search")),
      "the free providers are ready with no key")
check(not any(p["id"] == "klint" for p in status),
      "no paid discovery tool is wired (Jack's no-paid rule)")
check(any(p["id"] == "social_search" for p in status),
      "the discovery search provider carries its generic id")
check(factory.clean_provider_id("monid_free_social")
      == "social_search",
      "pre-rename provider ids still resolve for stored logs")
_routes = factory.routes_status(lambda name: None)
check(_routes["hosting"] is False and _routes["direct"] is False,
      "routes dark without the key")
check(_routes["platforms"]["youtube"]["status"] == "not_configured"
      and _routes["platforms"]["linkedin"]["status"]
      == "not_configured",
      "wave 1 platforms name their console step when unconfigured")
_routes = factory.routes_status(lambda name: "k")
check(_routes["hosting"] is True and _routes["direct"] is False,
      "hosting reads ready with the platform key present")
check(_routes["platforms"]["youtube"]["status"] == "not_connected",
      "youtube reads connect-first once the Google app exists")

# -- MCP factory tools over stub cores ---------------------------------------

calls = []


def stub_discover(user, body):
    calls.append(("discover", body))
    return {"candidates": factory.rank_candidates(
        body.get("candidates") or [], [])}


def stub_judge(user, body):
    calls.append(("judge", body))
    return {"corpus_size": 1}


service = {
    "factory_discover": stub_discover,
    "factory_judge": stub_judge,
    "factory_corpus": lambda user: {"corpus": corpus},
    "factory_script": lambda user, body: {"script": script},
    "factory_plan": lambda user, body: {"plan": plan},
    "factory_post": lambda user, body: {"drafts": [], "refused": []},
    "factory_queue": lambda user: {"queue": []},
}
server = mcp_server.MoonfactoryMCP(service, "s3cr3t", {}, "https://x")
user = {"id": "u1"}
for name in ("find_content", "judge_content", "list_corpus",
             "factory_script", "factory_plan", "make_post_drafts",
             "list_post_queue"):
    check(name in mcp_server.TOOL_NAMES, f"{name} is a listed tool")
out = server.call_tool(user, "find_content",
                       {"candidates": [cand]})
check(out["candidates"][0]["outlier"] is True,
      "find_content scores through the core")
out = server.call_tool(user, "judge_content",
                       {"candidate": cand, "verdict": "yes",
                        "why": "tour format"})
check(out["corpus_size"] == 1, "judge_content reaches the core")
bare = mcp_server.MoonfactoryMCP({}, "s3cr3t", {}, "https://x")
try:
    bare.call_tool(user, "find_content", {"candidates": []})
    check(False, "a missing factory core must refuse")
except mcp_server.ToolError as exc:
    check(exc.status == 503, "missing factory core refuses 503")

# -- CLI parser shape ---------------------------------------------------------

parser = cli.build_parser()
args = parser.parse_args(["factory", "find", "--query", "tiny homes"])
check(args.factory_command == "find", "cli factory find parses")
args = parser.parse_args(["factory", "judge", "--verdict", "yes",
                          "--why", "tour format",
                          "--input", '{"candidate": {"url": "https://x.com/a/status/1"}}'])
check(args.factory_command == "judge", "cli factory judge parses")
args = parser.parse_args(["factory", "post", "--job-id", "j1",
                          "--platforms", "tiktok,x"])
check(args.factory_command == "post", "cli factory post parses")

# -- app.py wiring pins --------------------------------------------------------

SRC = (ROOT / "platform" / "app.py").read_text()
for route in ('"/api/factory"', '"/api/factory/profile"',
              '"/api/factory/discover"', '"/api/factory/judge"',
              '"/api/factory/corpus.jsonl"', '"/api/factory/swipe"',
              '"/api/factory/script"', '"/api/factory/plan"',
              '"/api/factory/post"', '"/factory"',
              '"/api/factory/queue/{draft_id}/approve"',
              '"/api/factory/queue/{draft_id}/publish"'):
    check(route in SRC, f"route {route} is wired")
check(SRC.count('"/platform/factory.py"') == 2,
      "factory.py ships in both image file lists")
check('modal.Dict.from_name("moonfactory-factory"' in SRC,
      "factory store exists")
for route in ('"/api/factory/connect/youtube/start"',
              '"/api/factory/connect/youtube/callback"',
              '"/api/factory/connect/linkedin/start"',
              '"/api/factory/connect/linkedin/callback"',
              '"/api/factory/connections/{platform}/disconnect"'):
    check(route in SRC, f"route {route} is wired")
check(SRC.count('"/platform/social_post.py"') == 2,
      "social_post.py ships in both image file lists")
check("import social_post" in SRC, "social_post is imported")
check("factory.FACTORY_PAGE" in SRC, "factory page is served")
check("/factory?post=" in SRC and "post-btn" in SRC,
      "the Post action rides beside Save on finished items")
check('"factory_discover": factory_discover_core' in SRC,
      "MCP service carries the factory cores")
check("KLINT" not in SRC, "no Klint anywhere in app.py")

PAGE = factory.FACTORY_PAGE
for marker in ("Find content", "corpus.jsonl", "Post everywhere",
               "Select all", "Confirm: make the drafts",
               "Seedance 2.5", "Nano Banana Pro",
               "/cinematic/logos/"):
    check(marker in PAGE, f"factory page carries: {marker}")
for banned in ("Monid", "VideoNest", "Instagram Reels",
               "YouTube Shorts"):
    check(banned not in PAGE, f"factory page never says: {banned}")
DOCS = (ROOT / "docs" / "video-factory.md").read_text()
for banned in ("Monid", "VideoNest", "MOONFACTORY_MONID_API_KEY"):
    check(banned not in DOCS, f"factory docs never say: {banned}")

if failures:
    print(f"FAIL {len(failures)}")
    for failure in failures:
        print(" -", failure)
    sys.exit(1)
print("PASS check_factory")
