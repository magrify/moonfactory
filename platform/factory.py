"""Video factory: discovery, corpus, scripting, production
planning, and distribution drafts (2026-12-30, Jack: "can
moonfactory do all this? if not make sure it can" + "work
moonfactorys models into it too" + the Post everywhere flow).

The shape follows the 4-layer video factory in David Roberts'
@recap_david article (Dec 28, 2026): discovery finds posts far
outperforming their creator's normal, the user judges yes/no
plus one sentence why into a corpus that tunes the next search,
scripting turns an idea into a script in the user's voice,
production makes the video, distribution posts it everywhere.

Moonfactory already had production (Create/Clip/Clone/3D,
Shorts, Drama, the generation catalog, Characters/Soul) and
pieces of scripting (plan_scenes, the drama draft, the shorts
topic writer, prompt help). It had NO discovery, NO corpus, and
NO distribution. This module is the missing pure core, the way
clipping.py and shorts.py are pure cores: stdlib only, no Modal,
no network, no spend. app.py owns the storage (one per-user
record in the moonfactory-factory Dict), the endpoints, the
quote cores, and the pages.

Rules held here:

- Discovery is provider-agnostic. A provider is a name, a
  status, and a candidate source. The route that works with no
  key and no cost: user-pasted candidates (links plus the
  numbers the user or their agent read off the post), and
  candidates the user's own agent found with the free search
  tools it already has (Agent Reach, social and web search)
  and handed in through the same door. One plug-in lights up
  when the platform's own key lands in the
  moonfactory-providers secret: Monid's free social reads
  (MOONFACTORY_MONID_API_KEY; the free TikTok / YouTube /
  Reddit search tools, $0 inside their free limits). Paid
  discovery SaaS is out by Jack's rule (2026-12-30: "no paid
  tools except monid"): the article author's Klint is NOT
  wired, not required, and not a connect step anywhere in
  this build. No provider is ever called from this module;
  app.py performs any live call and this module only scores
  what comes back.
- Outlier means measured, not vibes: views divided by the
  creator's normal (baseline) views, at or over
  OUTLIER_RATIO_MIN, with a floor of absolute views so a tiny
  account's 10x on 40 views is not a signal.
- The corpus is the asset (the article's words). Every judged
  candidate is one JSONL line: the post, the verdict, and the
  user's one-sentence why. Corpus matching is deterministic
  keyword overlap between a candidate's words and the yes/no
  reasons and texts, so the next search ranks by what the user
  actually approved, and the method is named on every result
  instead of dressed up as understanding.
- Scripting is in the user's voice from their own profile and
  corpus: the deterministic builder below assembles hook,
  spoken lines, and call to action from the profile's voice
  fields and the hook patterns of corpus yeses. When the
  platform's draft text routes answer, app.py may enhance the
  draft with them (the shorts/drama drafting chain); the
  deterministic draft is always the fallback and is labelled
  with its method either way. No external scripting service.
- Production runs on Moonfactory's own catalog only. The
  production plan picks real model ids from the live catalog
  the caller passes in: Seedance 2.5 (id "seedance") is the
  flagship video default, Nano Banana Pro (id
  "nano_banana_pro") the image/cover default, the house Kokoro
  voiceover stage speaks scripts on lanes without native
  speech, and the house music bed / audio lanes supply sound.
  Cheapest-capable is the per-scene strategy when the user
  asks for it, priced by the caller's own rate function. Every
  scene plan is a normal customer API job body, quoted through
  the shared quote core before anything can be created; this
  module never creates a job and never charges anything.
- Distribution is drafts and a queue, approval before any
  publish, per Jack's Post flow: a Post action on a finished
  video or image opens a platform picker, one caption for all
  or per platform, then a confirm click. Drafts are adapted
  per platform here (aspect and format fit, caption and title
  limits) and a platform whose format cannot fit the media is
  refused plainly at draft time, never at post time. Publish
  routes, in order: (1) Monid's VideoNest posting API
  (MOONFACTORY_MONID_API_KEY; uploads and publishes a hosted
  video to 110+ platforms, first 3 videos free then per-GB on
  VideoNest's own pricing, verified on Monid's catalog
  2026-12-30) and (2) the user's own connected social
  accounts, for which Moonfactory has no in-app connector
  today. With no route configured, a publish attempt answers
  with the exact blocked step instead of pretending.
"""

import json
import re
from urllib.parse import urlparse

# -- caps -----------------------------------------------------------------

PROFILE_MAX_CHARS = 4000
CORPUS_MAX_ENTRIES = 2000
SEARCHES_MAX = 200
SWIPE_MAX = 500
SCRIPTS_MAX = 200
QUEUE_MAX = 500
CANDIDATES_MAX = 100
TITLE_MAX = 300
TEXT_MAX = 4000

OUTLIER_RATIO_MIN = 3.0
OUTLIER_VIEWS_FLOOR = 10000

# -- discovery ------------------------------------------------------------

# platform -> (host fragments that identify a post URL)
SOCIAL_HOSTS = {
    "tiktok": ("tiktok.com",),
    "instagram": ("instagram.com",),
    "youtube": ("youtube.com", "youtu.be"),
    "x": ("x.com", "twitter.com"),
    "reddit": ("reddit.com",),
    "facebook": ("facebook.com", "fb.watch"),
    "linkedin": ("linkedin.com",),
}

PROVIDERS = (
    {
        "id": "pasted",
        "label": "Pasted links and candidates",
        "needs": None,
        "note": ("Works now, no key, no cost. Paste post links "
                 "with their view counts and the creator's "
                 "normal views, or save one link at a time to "
                 "the swipe file and judge it there."),
    },
    {
        "id": "monid_free_social",
        "label": "Monid free social search (TikTok, YouTube, Reddit)",
        "needs": "MOONFACTORY_MONID_API_KEY",
        "note": ("Monid's free social tools search TikTok, "
                 "YouTube, and Reddit at $0 inside the free "
                 "limits (50 calls an hour, 200 a day, shared). "
                 "Lights up when Moonfactory's own Monid key is "
                 "in the platform secret. The Monid account "
                 "CartelBot uses is a different key; Moonfactory "
                 "needs its own."),
    },
    {
        "id": "agent_search",
        "label": "Your agent's free search (Agent Reach, social search)",
        "needs": None,
        "note": ("Works now, no key, no cost. An agent in your "
                 "own environment searches TikTok, Instagram, "
                 "YouTube, X, and Reddit with the free tools it "
                 "already has (Agent Reach, repaired 2026-12-29, "
                 "and social/web search), reads the numbers off "
                 "the posts, and hands the candidates to "
                 "find_content or the paste box here, where "
                 "they are scored the same way."),
    },
)


def platform_for_url(url: str) -> str:
    """The social platform a URL belongs to, or "" when the
    host is not one of the discovery platforms."""
    try:
        host = (urlparse(str(url or "")).netloc or "").lower()
    except Exception:
        return ""
    host = host.split("@")[-1].split(":")[0]
    if host.startswith("www."):
        host = host[4:]
    for platform, fragments in SOCIAL_HOSTS.items():
        for fragment in fragments:
            if host == fragment or host.endswith("." + fragment):
                return platform
    return ""


def outlier_ratio(candidate: dict):
    """Views over the creator's normal views, or None when
    either number is missing or unusable."""
    try:
        views = float(candidate.get("views"))
        baseline = float(candidate.get("creator_baseline_views"))
    except (TypeError, ValueError):
        return None
    if views < 0 or baseline <= 0:
        return None
    return views / baseline


def is_outlier(candidate: dict, ratio_min: float = OUTLIER_RATIO_MIN,
               views_floor: float = OUTLIER_VIEWS_FLOOR) -> bool:
    ratio = outlier_ratio(candidate)
    if ratio is None:
        return False
    try:
        views = float(candidate.get("views"))
    except (TypeError, ValueError):
        return False
    return ratio >= ratio_min and views >= views_floor


_WORD_RE = re.compile(r"[a-z0-9']+")
_STOPWORDS = frozenset(
    "a an the and or of to in on for with my i you it is was are be "
    "this that so just like really very one".split())


def keywords(text: str) -> set:
    """The content words of a text: lowercase, no stopwords,
    no one or two letter fragments."""
    return {w for w in _WORD_RE.findall(str(text or "").lower())
            if len(w) > 2 and w not in _STOPWORDS}


def clean_candidate(raw: dict) -> dict:
    """One discovery candidate, cleaned to the stored shape.
    Unknown fields are dropped, text is capped, numbers pass
    through untouched for the scorer to judge."""
    if not isinstance(raw, dict):
        raw = {}
    url = str(raw.get("url") or "").strip()[:1000]
    platform = str(raw.get("platform") or "").strip().lower()
    if platform not in SOCIAL_HOSTS:
        platform = platform_for_url(url)
    out = {
        "url": url,
        "platform": platform,
        "creator": str(raw.get("creator") or "").strip()[:120],
        "title": str(raw.get("title") or "").strip()[:TITLE_MAX],
        "hook": str(raw.get("hook") or "").strip()[:TITLE_MAX],
        "views": raw.get("views"),
        "creator_baseline_views": raw.get("creator_baseline_views"),
        "likes": raw.get("likes"),
        "posted_at": str(raw.get("posted_at") or "").strip()[:40],
    }
    ratio = outlier_ratio(out)
    out["outlier_ratio"] = round(ratio, 2) if ratio is not None else None
    out["outlier"] = is_outlier(out)
    return out


def corpus_keywords(corpus: list, verdict: str) -> set:
    """Every content word the user has attached to one verdict:
    the judged posts' titles and hooks plus their why lines."""
    words = set()
    for entry in corpus or []:
        if entry.get("verdict") != verdict:
            continue
        cand = entry.get("candidate") or {}
        words |= keywords(cand.get("title") or "")
        words |= keywords(cand.get("hook") or "")
        words |= keywords(entry.get("why") or "")
    return words


def corpus_match(candidate: dict, corpus: list) -> dict:
    """How a candidate sits against the corpus: the share of
    its content words the user has approved before (yes pull),
    the share they have rejected (no pull), and the net score
    the ranker sorts by. Deterministic keyword overlap; the
    method is named so nobody mistakes it for a model read."""
    words = (keywords(candidate.get("title") or "")
             | keywords(candidate.get("hook") or ""))
    if not words:
        return {"score": 0.0, "yes_hits": [], "no_hits": [],
                "method": "keyword_overlap"}
    yes_words = corpus_keywords(corpus, "yes")
    no_words = corpus_keywords(corpus, "no")
    yes_hits = sorted(words & yes_words)
    no_hits = sorted(words & no_words)
    score = (len(yes_hits) - len(no_hits)) / len(words)
    return {"score": round(score, 3), "yes_hits": yes_hits,
            "no_hits": no_hits, "method": "keyword_overlap"}


def rank_candidates(candidates: list, corpus: list) -> list:
    """Clean, score, and rank discovery candidates: outliers
    first, then corpus pull, then raw outlier ratio. Every
    candidate carries its numbers and its corpus match, so the
    user judges facts, not a black box ranking."""
    ranked = []
    for raw in (candidates or [])[:CANDIDATES_MAX]:
        cand = clean_candidate(raw)
        cand["corpus"] = corpus_match(cand, corpus)
        ranked.append(cand)
    ranked.sort(key=lambda c: (
        1 if c["outlier"] else 0,
        c["corpus"]["score"],
        c["outlier_ratio"] or 0), reverse=True)
    return ranked


def corpus_entry(candidate: dict, verdict: str, why: str,
                 when: float) -> dict:
    """One corpus line: the judged post, the verdict, and the
    user's one sentence why. This is the corpus.jsonl shape."""
    return {
        "candidate": clean_candidate(candidate),
        "verdict": "yes" if verdict == "yes" else "no",
        "why": str(why or "").strip()[:500],
        "judged_at": when,
    }


def corpus_jsonl(corpus: list) -> str:
    """The corpus as JSONL, one judged post per line, the
    export the article calls the asset. Back it up."""
    return "".join(
        json.dumps(entry, ensure_ascii=False) + "\n"
        for entry in corpus or [])


def searches_jsonl(searches: list) -> str:
    """The search log as JSONL: what was searched, through
    which provider, and how many candidates came back."""
    return "".join(
        json.dumps(entry, ensure_ascii=False) + "\n"
        for entry in searches or [])


# -- profile (business.md) -------------------------------------------------

PROFILE_FIELDS = (
    "business", "niche", "audience", "offers",
    "voice_tone", "voice_phrases", "voice_avoid",
    "hook_style", "cta",
)


def clean_profile(raw: dict) -> dict:
    """The business and voice profile: the business.md of the
    article, as fields. Voice fields are what scripting writes
    from; business and niche are what discovery searches for."""
    if not isinstance(raw, dict):
        raw = {}
    out = {}
    for field in PROFILE_FIELDS:
        value = raw.get(field)
        if isinstance(value, list):
            value = ", ".join(str(v) for v in value)
        out[field] = str(value or "").strip()[:1000]
    return out


def profile_markdown(profile: dict) -> str:
    """The profile rendered as the business.md document the
    article's setup keeps next to the corpus."""
    p = clean_profile(profile)
    lines = ["# Business", ""]
    for field, label in (
            ("business", "Business"), ("niche", "Niche"),
            ("audience", "Audience"), ("offers", "Offers"),
            ("voice_tone", "Voice tone"),
            ("voice_phrases", "Phrases I use"),
            ("voice_avoid", "Words I never use"),
            ("hook_style", "Hook style"), ("cta", "Call to action")):
        lines.append(f"## {label}")
        lines.append(p.get(field) or "(not set)")
        lines.append("")
    return "\n".join(lines)


# -- scripting --------------------------------------------------------------

def _split_phrases(value: str) -> list:
    return [part.strip() for part in re.split(r"[,;\n]", value or "")
            if part.strip()]


def build_script(idea: dict, profile: dict, corpus: list) -> dict:
    """A script in the user's voice from a discovered idea.

    Deterministic assembly, labelled as such: the hook follows
    the profile's hook style and borrows the opening pattern of
    the best-matching corpus yes when one exists; the spoken
    lines work the idea's own points in the profile's tone; the
    close is the profile's call to action. The result carries a
    narration script ready for a Shorts job or a Create speech
    script, beats ready for plan_scenes, and a video prompt for
    the production plan. app.py may enhance the lines with the
    platform's draft text routes and says so on the record when
    it does; this draft stands on its own when they are dark."""
    p = clean_profile(profile)
    title = str(idea.get("title") or idea.get("hook") or "").strip()
    hook = str(idea.get("hook") or "").strip() or title
    points = idea.get("points") or []
    if isinstance(points, str):
        points = [s.strip() for s in re.split(r"[\n.]", points)
                  if s.strip()]
    points = [str(pt).strip()[:300] for pt in points][:6]
    if not points and title:
        points = [title]

    yes_hooks = [str((e.get("candidate") or {}).get("hook") or "")
                 for e in corpus or [] if e.get("verdict") == "yes"]
    yes_hooks = [h for h in yes_hooks if h]
    lines = []
    if hook:
        lines.append(hook.rstrip(".") + ".")
    for point in points:
        text = point.rstrip(".")
        if not text:
            continue
        if lines and text.lower() in lines[0].lower():
            continue
        lines.append(text + ".")
    phrases = _split_phrases(p["voice_phrases"])
    if phrases and len(lines) > 1:
        lines.insert(1, phrases[0].rstrip(".") + ".")
    cta = p["cta"] or "Follow for more."
    if cta and cta.lower() not in " ".join(lines).lower():
        lines.append(cta.rstrip(".") + ".")
    avoid = {w.lower() for w in _split_phrases(p["voice_avoid"])}
    if avoid:
        lines = [" ".join(w for w in line.split()
                          if w.strip(".,!?'\"").lower() not in avoid)
                 for line in lines]
    speech = " ".join(lines)
    beats = []
    for i, line in enumerate(lines):
        beats.append({
            "beat": i + 1,
            "role": "hook" if i == 0 else (
                "close" if i == len(lines) - 1 and len(lines) > 2
                else "point"),
            "spoken_line": line,
        })
    return {
        "title": title[:TITLE_MAX],
        "source_url": str(idea.get("url") or "")[:1000],
        "hook": lines[0] if lines else "",
        "lines": lines,
        "speech_script": speech[:4000],
        "beats": beats,
        "cta": cta,
        "video_prompt": (
            f"Vertical short video, 9:16. {title}. "
            + " ".join(points[:3])
            + " Natural light, real setting, one clear subject "
              "per shot.").strip()[:2000],
        "voice_basis": {
            "tone": p["voice_tone"],
            "phrases_used": phrases[:1],
            "corpus_yes_hooks": len(yes_hooks),
        },
        "method": "deterministic_voice_template",
    }


# -- production planning (Moonfactory's own catalog) ------------------------

FLAGSHIP_VIDEO_MODEL = "seedance"
FLAGSHIP_IMAGE_MODEL = "nano_banana_pro"


def _pick_model(entries: list, flagship: str, strategy: str,
                rate_of=None) -> dict:
    """One model entry from a live catalog list: the flagship
    when the strategy is flagship (or as the fallback when no
    rate is known), otherwise the cheapest entry the caller's
    rate function can price."""
    entries = [e for e in entries or [] if e.get("id")]
    if not entries:
        return {}
    if strategy != "cheapest" or rate_of is None:
        for entry in entries:
            if entry.get("id") == flagship:
                return entry
        return entries[0] if strategy != "cheapest" else {}
    priced = []
    for entry in entries:
        try:
            rate = rate_of(entry.get("id"))
        except Exception:
            rate = None
        if rate is not None:
            priced.append((float(rate), entry))
    if priced:
        priced.sort(key=lambda pair: pair[0])
        return priced[0][1]
    for entry in entries:
        if entry.get("id") == flagship:
            return entry
    return entries[0]


def plan_production(script: dict, catalog: dict,
                    strategy: str = "flagship",
                    rate_of=None, seconds_per_beat: int = 5) -> dict:
    """A production plan on Moonfactory's own lanes.

    ``catalog`` is the live catalog shape (_api_catalog):
    models (video), image_models, audio_models. Each script
    beat becomes one scene job body on the picked video lane
    (text mode, 9:16, the beat's spoken line as the speech
    script, the script's video prompt as the visual prompt),
    the cover is one image job on the picked image lane, voice
    rides the lane's native speech or the house Kokoro
    voiceover stage, and sound is the house music bed or a
    picked audio lane. Bodies are quote-ready customer API
    bodies; quoting and creating stay with app.py's shared
    cores, one approved job at a time, exactly like
    plan_scenes. Steps with no Moonfactory lane are named in
    ``gaps`` instead of papered over."""
    catalog = catalog or {}
    video = _pick_model(catalog.get("models"), FLAGSHIP_VIDEO_MODEL,
                        strategy, rate_of)
    image = _pick_model(catalog.get("image_models"),
                        FLAGSHIP_IMAGE_MODEL, strategy, rate_of)
    audio_entries = [e for e in catalog.get("audio_models") or []
                     if e.get("id")]
    scenes = []
    for beat in script.get("beats") or []:
        scenes.append({
            "beat": beat.get("beat"),
            "role": beat.get("role"),
            "model": video.get("id"),
            "model_label": video.get("label") or video.get("id"),
            "body": {
                "model": video.get("id"),
                "prompt": script.get("video_prompt") or "",
                "speech_script": beat.get("spoken_line") or "",
                "duration_seconds": seconds_per_beat,
                "aspect": "9:16",
            },
        })
    gaps = []
    if not video:
        gaps.append("no video lane in the live catalog")
    if not image:
        gaps.append("no image lane in the live catalog for the cover")
    return {
        "strategy": strategy,
        "video_model": video.get("id"),
        "video_model_label": video.get("label") or video.get("id"),
        "scenes": scenes,
        "cover": {
            "model": image.get("id"),
            "model_label": image.get("label") or image.get("id"),
            "body": {
                "model": image.get("id"),
                "prompt": ("Cover image for a vertical short: "
                           + (script.get("title") or "")
                           + ". Bold, bright, one subject, "
                             "room for a title at the top."),
                "aspect": "9:16",
            },
        } if image else None,
        "voice": ("the picked lane's native speech when it has "
                  "it, otherwise the house Kokoro voiceover "
                  "stage speaks the speech script in post"),
        "sound": ("the house music bed under every finished "
                  "video"
                  + (f", or an audio lane such as "
                     f"{audio_entries[0].get('label') or audio_entries[0].get('id')}"
                     if audio_entries else "")),
        "characters": ("a saved Character or Soul ID can ride "
                       "any scene as its reference, from the "
                       "Library, exactly as in Create"),
        "gaps": gaps,
        "method": "catalog_plan_no_spend",
    }


# -- distribution -----------------------------------------------------------

# Per-platform posting specs. ``media`` fit is judged from the
# job's own facts (kind, aspect, width/height when known).
POST_PLATFORMS = {
    "tiktok": {
        "label": "TikTok", "kinds": ("video",),
        "aspects": ("9:16",), "caption_max": 2200, "title_max": 0,
        "route": "videonest",
        "note": "Vertical video. Caption carries the hashtags.",
    },
    "instagram": {
        "label": "Instagram Reels", "kinds": ("video", "image"),
        "aspects": ("9:16", "4:5", "1:1"), "caption_max": 2200,
        "title_max": 0, "route": "videonest",
        "note": "Reels take vertical video; feed images 4:5 or 1:1.",
    },
    "youtube": {
        "label": "YouTube Shorts", "kinds": ("video",),
        "aspects": ("9:16",), "caption_max": 5000, "title_max": 100,
        "route": "videonest",
        "note": "Shorts take vertical video under 3 minutes; "
                "the title is its own field.",
    },
    "x": {
        "label": "X", "kinds": ("video", "image"),
        "aspects": None, "caption_max": 280, "title_max": 0,
        "route": "videonest",
        "note": "One post, 280 characters; longer text needs a "
                "thread, which a draft here will not fake.",
    },
    "facebook": {
        "label": "Facebook", "kinds": ("video", "image"),
        "aspects": None, "caption_max": 63206, "title_max": 0,
        "route": "videonest",
        "note": "Reels and feed posts both take the file as made.",
    },
    "linkedin": {
        "label": "LinkedIn", "kinds": ("video", "image"),
        "aspects": None, "caption_max": 3000, "title_max": 0,
        "route": "videonest",
        "note": "Native video or image post.",
    },
}

POST_STATUSES = ("draft", "queued", "approved", "ready",
                 "blocked", "posted")


def media_facts(job: dict) -> dict:
    """The posting facts of a finished job, from the job
    record itself: kind, aspect, duration when known."""
    job = job or {}
    kind = "video"
    lane = str(job.get("lane") or "")
    if lane == "image" or job.get("kind") == "image" or (
            job.get("image_model") and not job.get("model")):
        kind = "image"
    aspect = str(job.get("aspect") or job.get("aspect_ratio")
                 or "9:16")
    return {"kind": kind, "aspect": aspect,
            "duration_seconds": job.get("duration_seconds"),
            "job_id": job.get("id")}


def fit_problem(spec: dict, media: dict):
    """Why this media cannot go to this platform, in plain
    words, or None when it fits. A format that cannot fit is
    refused at draft time, never discovered at post time."""
    if media.get("kind") not in spec["kinds"]:
        return (f"{spec['label']} takes "
                + " and ".join(spec["kinds"])
                + f" posts; this item is a {media.get('kind')}.")
    aspects = spec.get("aspects")
    if aspects and media.get("aspect") not in aspects:
        return (f"{spec['label']} wants "
                + " or ".join(aspects)
                + f"; this item is {media.get('aspect')}. "
                  "Remake it at the right shape in Create, "
                  "Clip, or Clone first.")
    if spec is POST_PLATFORMS["youtube"] and \
            media.get("kind") == "video":
        try:
            seconds = float(media.get("duration_seconds"))
        except (TypeError, ValueError):
            seconds = None
        if seconds is not None and seconds > 180:
            return ("YouTube Shorts takes video under 3 "
                    "minutes; this item runs "
                    f"{int(seconds)} seconds. Post it as a "
                    "regular YouTube video instead, which this "
                    "queue does not do yet.")
    return None


def build_post_drafts(media: dict, platforms: list,
                      caption: str = "", title: str = "",
                      overrides: dict = None, when: float = 0) -> dict:
    """The Post picker turned into per-platform drafts.

    One caption for all platforms, per-platform overrides where
    given. A draft whose caption or title runs over the
    platform's own limit is created as ``needs_edit`` with the
    exact overage named; a platform the media cannot fit is
    refused outright in ``refused``. Nothing here posts
    anything: drafts wait for the queue's approve step and a
    publish route."""
    overrides = overrides or {}
    caption = str(caption or "")[:TEXT_MAX]
    title = str(title or "")[:TITLE_MAX]
    drafts, refused = [], []
    for platform in platforms or []:
        spec = POST_PLATFORMS.get(platform)
        if not spec:
            refused.append({"platform": platform,
                            "reason": f"no posting route is "
                                      f"built for {platform}"})
            continue
        problem = fit_problem(spec, media)
        if problem:
            refused.append({"platform": platform,
                            "reason": problem})
            continue
        own = overrides.get(platform) or {}
        own_caption = str(own.get("caption") or caption)[:TEXT_MAX]
        own_title = str(own.get("title") or title)[:TITLE_MAX]
        problems = []
        if len(own_caption) > spec["caption_max"]:
            problems.append(
                f"caption is {len(own_caption)} characters; "
                f"{spec['label']} allows {spec['caption_max']}")
        if spec["title_max"] and len(own_title) > spec["title_max"]:
            problems.append(
                f"title is {len(own_title)} characters; "
                f"{spec['label']} allows {spec['title_max']}")
        drafts.append({
            "platform": platform,
            "platform_label": spec["label"],
            "job_id": media.get("job_id"),
            "media": media,
            "caption": own_caption,
            "title": own_title,
            "status": "needs_edit" if problems else "draft",
            "problems": problems,
            "route": spec["route"],
            "created_at": when,
        })
    return {"drafts": drafts, "refused": refused}


def publish_blocker(draft: dict, routes: dict) -> str:
    """Why a publish cannot run for this draft right now, or
    "" when a real route is configured. Routes is the status
    map app.py builds from the platform secret: videonest
    (Monid key present) and direct (a connected social account
    route, none in-app today)."""
    if draft.get("status") not in ("approved", "ready"):
        return ("this draft is not approved yet; publishing "
                "needs the approve step first")
    if draft.get("problems"):
        return "fix the named problems before publishing"
    if routes.get("videonest"):
        return ""
    return ("no posting route is connected for Moonfactory "
            "yet. The built route is Monid's VideoNest posting "
            "API: it needs Moonfactory's own Monid API key in "
            "the platform secret (MOONFACTORY_MONID_API_KEY). "
            "The Monid key CartelBot uses belongs to that "
            "product's account and is not reused here. Posting "
            "through your own connected social accounts is not "
            "built into Moonfactory yet; that is the second "
            "route, and it is named here instead of faked.")


def providers_status(env) -> list:
    """Discovery providers with live status from an env
    lookup callable (os.environ.get in app.py, a dict in
    tests)."""
    out = []
    for provider in PROVIDERS:
        needs = provider["needs"]
        configured = True if needs is None else bool(env(needs))
        out.append({**provider, "configured": configured,
                    "status": "ready" if configured
                    else "needs_key"})
    return out


def routes_status(env) -> dict:
    """Distribution route status from an env lookup."""
    return {
        "videonest": bool(env("MOONFACTORY_MONID_API_KEY")),
        "direct": False,
    }


# -- the /factory page -------------------------------------------------------
# One page for the whole factory: profile, discovery, corpus,
# scripting, production planning, the Post picker, and the
# post queue. It talks only to the /api/factory endpoints and
# /api/jobs above it in app.py. Plain dark page in the
# studio's colors; no build step, no framework.

FACTORY_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Video Factory - Moonfactory</title>
<style>
  body { background:#0b0b12; color:#eeeef4; font-family:system-ui, sans-serif;
         margin:0; padding:20px 16px 60px; }
  main { max-width:860px; margin:0 auto; }
  h1 { font-size:26px; } h2 { font-size:19px; margin-top:34px; }
  .muted { color:#a7a7ba; } .card { background:#15151f; border:1px solid #26263a;
    border-radius:12px; padding:14px; margin:10px 0; }
  input, textarea, select { width:100%; box-sizing:border-box; background:#0e0e16;
    color:#eeeef4; border:1px solid #33334d; border-radius:8px; padding:9px;
    margin:4px 0 10px; font:inherit; }
  button, .btn { background:#6d5cff; color:#fff; border:0; border-radius:8px;
    padding:9px 14px; font:inherit; cursor:pointer; text-decoration:none;
    display:inline-block; }
  button.secondary, .btn.secondary { background:#23233a; }
  .row { display:flex; gap:8px; flex-wrap:wrap; align-items:center; }
  .badge { background:#2b2b45; border-radius:20px; padding:2px 9px; font-size:12px; }
  .badge.hot { background:#7a4b12; } .err { color:#ff9c9c; white-space:pre-wrap; }
  .ok { color:#9fe8b1; } label { font-size:13px; color:#c9c9da; }
  .plat { display:inline-flex; gap:6px; align-items:center; background:#1d1d2e;
    border-radius:8px; padding:7px 10px; margin:3px; }
  .plat input { width:auto; margin:0; }
  pre { white-space:pre-wrap; word-break:break-word; }
</style>
</head>
<body>
<main>
<h1>Video Factory</h1>
<p class="muted">Find what is blowing up, judge it into your corpus, script it
in your voice, make it with Moonfactory's own models, then post it everywhere.
<a href="/" style="color:#b7aaff">Back to the studio</a></p>
<div id="signin" class="card" style="display:none">You are signed out.
<a href="/" style="color:#b7aaff">Sign in in the studio</a>, then come back.</div>

<h2>1. Your business and voice</h2>
<div class="card" id="profile-card">
  <div id="profile-fields"></div>
  <button id="profile-save">Save profile</button>
  <span id="profile-msg"></span>
  <details><summary class="muted">business.md</summary><pre id="profile-md"></pre></details>
</div>

<h2>2. Discovery</h2>
<div class="card">
  <div id="providers"></div>
  <label>Search words (logged with the search)</label>
  <input id="disc-query" placeholder="e.g. tiny homes tour hook">
  <label>Candidates as JSON: a list of posts with url, creator, title, hook,
  views, and creator_baseline_views (the creator's normal views)</label>
  <textarea id="disc-json" rows="7" placeholder='[{"url":"https://www.tiktok.com/@c/video/1","creator":"c","title":"...","views":2400000,"creator_baseline_views":120000}]'></textarea>
  <button id="disc-run">Find content</button>
  <span id="disc-msg"></span>
  <div id="disc-results"></div>
</div>
<div class="card">
  <label>Save one by link (swipe file)</label>
  <input id="swipe-url" placeholder="https://...">
  <button id="swipe-save" class="secondary">Save to swipe file</button>
  <span id="swipe-msg"></span>
  <div id="swipe-list"></div>
</div>

<h2>3. Corpus</h2>
<div class="card">
  <p class="muted">Every yes and no you judge, with your one sentence why.
  The corpus tunes the next search and the next script. Back it up:
  it is the one file you cannot get back.</p>
  <p><span id="corpus-count"></span>
  <a class="btn secondary" href="/api/factory/corpus.jsonl">Download corpus.jsonl</a></p>
  <div id="corpus-list"></div>
</div>

<h2>4. Scripting</h2>
<div class="card">
  <label>Idea title</label><input id="idea-title">
  <label>Hook</label><input id="idea-hook">
  <label>Points, one per line</label><textarea id="idea-points" rows="4"></textarea>
  <button id="script-run">Write the script in my voice</button>
  <span id="script-msg"></span>
  <div id="script-out"></div>
</div>

<h2>5. Production plan (Moonfactory models)</h2>
<div class="card">
  <p class="muted">The script's beats become scenes on Moonfactory's own
  lanes, quoted exactly before anything can be created. Quotes only here:
  nothing is created and nothing is charged.</p>
  <label>Model strategy</label>
  <select id="plan-strategy">
    <option value="flagship">Flagship (Seedance 2.5 video, Nano Banana Pro cover)</option>
    <option value="cheapest">Cheapest capable lane per scene</option>
  </select>
  <button id="plan-run">Plan and quote</button>
  <span id="plan-msg"></span>
  <div id="plan-out"></div>
</div>

<h2>6. Post everywhere</h2>
<div class="card" id="post-card">
  <p class="muted">Pick a finished video or image, choose the platforms,
  write one caption for all (or per platform), and confirm. Confirming
  makes per-platform drafts in the queue below. Nothing posts until a
  draft is approved and a posting route is connected.</p>
  <div id="jobs-list"></div>
  <div id="picker" style="display:none">
    <h3 id="picker-title"></h3>
    <div id="picker-platforms"></div>
    <div class="row"><button id="picker-all" class="secondary">Select all</button></div>
    <label>Caption for all platforms</label>
    <textarea id="picker-caption" rows="3"></textarea>
    <label>Title (YouTube Shorts uses it)</label>
    <input id="picker-title-input">
    <div id="picker-overrides"></div>
    <button id="picker-confirm">Confirm: make the drafts</button>
    <span id="picker-msg"></span>
    <div id="picker-out"></div>
  </div>
</div>

<h2>7. Post queue</h2>
<div class="card"><div id="queue-list"></div></div>
</main>
<script>
const $ = id => document.getElementById(id);
async function api(path, opts) {
  const r = await fetch(path, Object.assign({headers:{'Content-Type':'application/json'}}, opts || {}));
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.detail || ('request failed ' + r.status));
  return d;
}
function esc(s){ return String(s == null ? '' : s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c])); }
let STATE = null, lastScript = null, postJobId = null;

const PROFILE_LABELS = {business:'Business', niche:'Niche', audience:'Audience',
  offers:'Offers', voice_tone:'Voice tone', voice_phrases:'Phrases I use (comma separated)',
  voice_avoid:'Words I never use (comma separated)', hook_style:'Hook style', cta:'Call to action'};

async function load() {
  try { STATE = await api('/api/factory'); }
  catch (e) { $('signin').style.display = 'block'; return; }
  const pf = $('profile-fields'); pf.innerHTML = '';
  Object.keys(PROFILE_LABELS).forEach(k => {
    const l = document.createElement('label'); l.textContent = PROFILE_LABELS[k];
    const i = document.createElement('input'); i.id = 'pf-' + k; i.value = STATE.profile[k] || '';
    pf.appendChild(l); pf.appendChild(i);
  });
  $('profile-md').textContent = STATE.profile_markdown;
  $('providers').innerHTML = STATE.providers.map(p =>
    '<p>' + esc(p.label) + ' <span class="badge">' + (p.configured ? 'ready' : 'needs a key') + '</span><br>' +
    '<span class="muted">' + esc(p.note) + '</span></p>').join('');
  $('corpus-count').textContent = STATE.corpus.length + ' judged posts in the corpus.';
  $('corpus-list').innerHTML = STATE.corpus.slice(-20).reverse().map(e =>
    '<p><span class="badge">' + esc(e.verdict) + '</span> ' + esc((e.candidate||{}).title || (e.candidate||{}).url || '') +
    '<br><span class="muted">' + esc(e.why || '') + '</span></p>').join('');
  $('swipe-list').innerHTML = STATE.swipe.slice(-10).reverse().map(c =>
    '<p>' + esc(c.platform) + ' ' + esc(c.title || c.url) + '</p>').join('');
  renderQueue();
  loadJobs();
  const wanted = new URLSearchParams(location.search).get('post');
  if (wanted) openPicker(wanted);
}
function renderQueue() {
  $('queue-list').innerHTML = STATE.queue.length ? STATE.queue.slice().reverse().map(d =>
    '<div class="card"><b>' + esc(d.platform_label) + '</b> <span class="badge">' + esc(d.status) + '</span>' +
    (d.title ? '<br>' + esc(d.title) : '') + '<br>' + esc(d.caption) +
    ((d.problems||[]).length ? '<br><span class="err">' + esc(d.problems.join('; ')) + '</span>' : '') +
    (d.blocker ? '<br><span class="err">' + esc(d.blocker) + '</span>' : '') +
    '<br><button class="secondary" onclick="approveDraft(\\'' + d.id + '\\')">Approve</button> ' +
    '<button onclick="publishDraft(\\'' + d.id + '\\')">Publish</button></div>').join('')
    : '<p class="muted">No drafts yet.</p>';
}
window.approveDraft = async id => {
  try { await api('/api/factory/queue/' + id + '/approve', {method:'POST'}); await load(); }
  catch (e) { alert(e.message); }
};
window.publishDraft = async id => {
  try { await api('/api/factory/queue/' + id + '/publish', {method:'POST'}); await load(); }
  catch (e) { alert(e.message); await load(); }
};
async function loadJobs() {
  let jobs = [];
  try { const d = await api('/api/jobs'); jobs = d.jobs || d || []; } catch (e) { return; }
  const done = (Array.isArray(jobs) ? jobs : []).filter(j => j.status === 'done');
  $('jobs-list').innerHTML = done.length ? done.slice(0, 30).map(j =>
    '<p>' + esc(j.model || j.kind || 'Item') + ' <span class="muted">' + esc(j.id) + '</span> ' +
    '<button class="secondary" onclick="openPicker(\\'' + j.id + '\\')">Post</button></p>').join('')
    : '<p class="muted">No finished jobs yet. Make one in Create, Clip, Clone, Shorts, or Drama and it lands here with a Post button, the same one beside Save on the item itself.</p>';
}
window.openPicker = jobId => {
  postJobId = jobId;
  $('picker').style.display = 'block';
  $('picker-title').textContent = 'Post ' + jobId;
  $('picker-platforms').innerHTML = Object.keys(STATE.platforms).map(k =>
    '<label class="plat"><input type="checkbox" class="plat-check" value="' + k + '"> ' +
    esc(STATE.platforms[k].label) + '</label>').join('');
  $('picker-overrides').innerHTML = '';
  $('picker').scrollIntoView({behavior:'smooth'});
};
$('picker-all').onclick = () => document.querySelectorAll('.plat-check').forEach(c => c.checked = true);
$('picker-confirm').onclick = async () => {
  const platforms = [...document.querySelectorAll('.plat-check')].filter(c => c.checked).map(c => c.value);
  if (!platforms.length) { $('picker-msg').textContent = 'Pick at least one platform.'; return; }
  try {
    const d = await api('/api/factory/post', {method:'POST', body: JSON.stringify({
      job_id: postJobId, platforms: platforms,
      caption: $('picker-caption').value, title: $('picker-title-input').value})});
    $('picker-out').innerHTML =
      d.drafts.map(x => '<p class="ok">Draft made: ' + esc(x.platform_label) + ' (' + esc(x.status) + ')</p>').join('') +
      d.refused.map(x => '<p class="err">Refused ' + esc(x.platform) + ': ' + esc(x.reason) + '</p>').join('');
    await load();
  } catch (e) { $('picker-msg').textContent = e.message; }
};
$('profile-save').onclick = async () => {
  const body = {};
  Object.keys(PROFILE_LABELS).forEach(k => body[k] = $('pf-' + k).value);
  try { const d = await api('/api/factory/profile', {method:'PUT', body: JSON.stringify(body)});
    $('profile-md').textContent = d.profile_markdown; $('profile-msg').textContent = 'Saved.'; }
  catch (e) { $('profile-msg').textContent = e.message; }
};
$('disc-run').onclick = async () => {
  let candidates;
  try { candidates = JSON.parse($('disc-json').value || '[]'); }
  catch (e) { $('disc-msg').textContent = 'That JSON does not parse.'; return; }
  try {
    const d = await api('/api/factory/discover', {method:'POST', body: JSON.stringify({
      query: $('disc-query').value, provider: 'pasted', candidates: candidates})});
    $('disc-results').innerHTML = d.candidates.map((c, i) =>
      '<div class="card"><b>' + esc(c.title || c.url) + '</b><br>' +
      '<span class="badge">' + esc(c.platform) + '</span> ' +
      (c.outlier ? '<span class="badge hot">outlier ' + esc(c.outlier_ratio) + 'x</span>' : '<span class="badge">ratio ' + esc(c.outlier_ratio == null ? 'unknown' : c.outlier_ratio) + 'x</span>') +
      ' <span class="badge">corpus ' + esc(c.corpus.score) + '</span><br>' +
      '<span class="muted">' + esc(c.url) + '</span><br>' +
      '<input id="why-' + i + '" placeholder="One sentence: why yes or no">' +
      '<button onclick="judge(' + i + ',\\'yes\\')">Yes</button> ' +
      '<button class="secondary" onclick="judge(' + i + ',\\'no\\')">No</button></div>').join('');
    window._cands = d.candidates;
    $('disc-msg').textContent = d.candidates.length + ' candidates ranked.';
    await load();
  } catch (e) { $('disc-msg').textContent = e.message; }
};
window.judge = async (i, verdict) => {
  try { await api('/api/factory/judge', {method:'POST', body: JSON.stringify({
      candidate: window._cands[i], verdict: verdict, why: $('why-' + i).value})});
    await load(); } catch (e) { alert(e.message); }
};
$('swipe-save').onclick = async () => {
  try { await api('/api/factory/swipe', {method:'POST', body: JSON.stringify({url: $('swipe-url').value})});
    $('swipe-msg').textContent = 'Saved.'; await load(); }
  catch (e) { $('swipe-msg').textContent = e.message; }
};
$('script-run').onclick = async () => {
  const idea = { title: $('idea-title').value, hook: $('idea-hook').value,
    points: $('idea-points').value.split('\\n').filter(Boolean) };
  try { const d = await api('/api/factory/script', {method:'POST', body: JSON.stringify({idea: idea})});
    lastScript = d.script;
    $('script-out').innerHTML = '<div class="card"><b>' + esc(d.script.title) + '</b><pre>' +
      esc(d.script.speech_script) + '</pre><p class="muted">Method: ' + esc(d.script.method) +
      '. Beats: ' + d.script.beats.length + '. Use the speech script in a Short or as a Create speech script.</p></div>';
  } catch (e) { $('script-msg').textContent = e.message; }
};
$('plan-run').onclick = async () => {
  if (!lastScript) { $('plan-msg').textContent = 'Write a script first.'; return; }
  try { const d = await api('/api/factory/plan', {method:'POST', body: JSON.stringify({
      script: lastScript, strategy: $('plan-strategy').value})});
    const p = d.plan;
    $('plan-out').innerHTML = '<div class="card">Video lane: <b>' + esc(p.video_model_label || '') + '</b><br>' +
      'Cover: <b>' + esc((p.cover||{}).model_label || 'none') + '</b><br>' +
      p.scene_quotes.map(q => 'Scene ' + q.beat + ' on ' + esc(q.model || '') + ': ' +
        (q.refused ? '<span class="err">' + esc(q.refused) + '</span>' : 'quoted') + '<br>').join('') +
      'Total balance cents if every scene is created: ' + esc(p.total_balance_cents == null ? 'not quotable as a set' : p.total_balance_cents) +
      '<br><span class="muted">' + esc(p.note) + ' Voice: ' + esc(p.voice) + ' Sound: ' + esc(p.sound) + '</span></div>';
  } catch (e) { $('plan-msg').textContent = e.message; }
};
load();
</script>
</body>
</html>
"""
