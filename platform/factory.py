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
  and handed in through the same door. One plug-in is the
  platform's own social discovery search: the free TikTok /
  YouTube / Reddit search tools, $0 inside their free
  limits, live when the platform's own key is in the
  moonfactory-providers secret (that key is present, so the
  route reads ready). Paid discovery SaaS is out by Jack's
  rule (2026-12-30: no paid tools for the factory): the
  article author's Klint is NOT wired, not required, and
  not a connect step anywhere in this build. No provider
  is ever called from this module; app.py performs any live
  call and this module only scores what comes back.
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
  publish, per Jack's Post flow: a Post action on anything a
  user finished making opens a platform picker, one caption
  for all or per platform, then a confirm click. Moonfactory
  is not only for videos (Jack, 2026-12-30): anything made
  here, video, image, or any other finished output, can be
  drafted to every social platform in the picker; the only
  per-platform adaptation is the caption and title limits,
  named on the draft when they are exceeded. The picker is
  social platforms only (Jack, 2026-12-30): no TV, streaming,
  or syndication destinations are offered or implied. Rows
  show the platform's real logo and its plain name only,
  never a format label. Publish routes, honestly: the $0
  hosting route (upload, host with a shareable link, edit
  title, description, tags, and thumbnail, view counts,
  delete; first 3 videos up to 2 GB free, then storage at
  $0.02 per GB per month) is ready, and it is hosting only:
  the 110+ platform distribution sometimes bundled with it
  is a separate paid plan, not included, not bought, parked
  by Jack's call. Posting to a user's own social accounts
  runs on direct per-user account connections (Wave 1,
  2026-12-30): YouTube (the platform's own Google app, the
  youtube.upload scope on a separate connect flow from
  sign-in) and LinkedIn (member posting, gated on a LinkedIn
  app's credentials in the platform secret). Wave 2 adds X:
  a separate posting connect on Moonfactory's own X app
  (tweet.write, media.write, offline.access; sign-in's
  read-only flow untouched), chunked media upload so images
  and video post through the same path, and X's pay-per-use
  price ($0.015 a post, $0.20 with a link, billed to
  Moonfactory's X developer account) named in the platform
  note and on each draft. Each user
  connects their own account; tokens are stored encrypted
  per user in the factory record, never in plaintext. A
  publish attempt on a platform whose connection step is
  missing answers with that exact blocked step instead of
  pretending. Wave 5 (2026-12-30) completes the set with
  TikTok: a connect on Moonfactory's own TikTok app
  (client key and secret; Login Kit plus the Content
  Posting API), Direct Post for video (creator info first,
  then init, chunked upload, status poll) and photo posts
  through the same API's photo mode (TikTok pulls the
  image from its public link). Until TikTok's audit of the
  app passes, TikTok itself restricts every post to
  private viewing, and the platform note says so plainly.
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
        "id": "social_search",
        "label": "Social discovery search (TikTok, YouTube, Reddit)",
        "needs": "MOONFACTORY_MONID_API_KEY",
        "note": ("Free social search tools search TikTok, "
                 "YouTube, and Reddit at $0 inside the free "
                 "limits (50 calls an hour, 200 a day, shared). "
                 "Ready when the platform's own key is in the "
                 "platform secret, and it is."),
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


# Provider ids carried by search logs saved before the
# 2026-12-30 rename, mapped to the ids used now, so old
# records and old callers keep working.
PROVIDER_ALIASES = {"monid_free_social": "social_search"}


def clean_provider_id(provider) -> str:
    """A discovery provider id, with pre-rename ids mapped to
    their current names."""
    pid = str(provider or "pasted").strip()[:40]
    return PROVIDER_ALIASES.get(pid, pid)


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

# Per-platform posting specs: social platforms only, each
# with its real logo file (platform/cinematic/logos) and its
# plain name, never a format label (Jack, 2026-12-30).
# Anything made in Moonfactory can be drafted to every one
# of them; the only limits carried here are each platform's
# own caption and title lengths.
POST_PLATFORMS = {
    "tiktok": {
        "label": "TikTok", "logo": "tiktok",
        "caption_max": 2200, "title_max": 0,
        "route": "direct", "media_kinds": ("video", "image"),
        "connect": "tiktok",
        "note": "Videos post here through Direct Post, and "
                "images post as photo posts: TikTok pulls a "
                "photo from its public link, and only from "
                "a domain verified in TikTok's developer "
                "portal. Until TikTok's audit of "
                "Moonfactory's app passes, TikTok limits "
                "posting hard: every post is private "
                "(visible only to you), your account must "
                "be set to private when you post, and at "
                "most 5 people can post through the app in "
                "a day. Public posting opens only after "
                "the audit passes.",
    },
    "instagram": {
        "label": "Instagram", "logo": "instagram",
        "caption_max": 2200, "title_max": 0,
        "route": "direct", "media_kinds": ("video", "image"),
        "connect": "meta",
        "note": "Video and images both post here. Instagram "
                "only lets professional accounts (Business "
                "or Creator) publish through its API: a "
                "personal Instagram account cannot post "
                "this way, so switch the account to a "
                "professional one in Instagram's own "
                "settings first.",
    },
    "youtube": {
        "label": "YouTube", "logo": "youtube",
        "caption_max": 5000, "title_max": 100,
        "route": "direct", "media_kinds": ("video",),
        "connect": "google",
        "note": "YouTube takes video only, by the platform's "
                "own nature: images have no YouTube "
                "destination (that blocks nothing anywhere "
                "else). The title is its own field. Uploads "
                "share one pool: 100 uploads a day across "
                "every Moonfactory customer on the project. "
                "Posts land unlisted unless a draft says "
                "public.",
    },
    "x": {
        "label": "X", "logo": "x",
        "caption_max": 280, "title_max": 0,
        "route": "direct", "media_kinds": ("video", "image"),
        "connect": "x",
        "note": "One post, 280 characters; longer text needs a "
                "thread, which a draft here will not fake. "
                "Video and images both post here. X itself "
                "bills Moonfactory's X developer account for "
                "each post: $0.015 per post, and $0.20 when "
                "the post contains a link. That is X's own "
                "pay-per-use charge, named here instead of "
                "hidden.",
        "connect_blocker": "connect your X account first. "
                "X only accepts the connection once "
                "Moonfactory's X app is set to Read and write "
                "in the X developer console; until that "
                "console step lands, X refuses the connect "
                "at its own side.",
    },
    "facebook": {
        "label": "Facebook", "logo": "facebook",
        "caption_max": 63206, "title_max": 0,
        "route": "direct", "media_kinds": ("video", "image"),
        "connect": "meta",
        "note": "Video and images both post here, to a "
                "Facebook Page you manage: Facebook's API "
                "publishes to Pages, not to personal "
                "profiles, so there is no personal-profile "
                "posting here. Posts land on the first Page "
                "the connection finds on your account.",
    },
    "linkedin": {
        "label": "LinkedIn", "logo": "linkedin",
        "caption_max": 3000, "title_max": 0,
        "route": "direct", "media_kinds": ("video", "image"),
        "connect": "linkedin",
        "note": "Video and images both post here, as posts "
                "on your own member profile. Company Page "
                "posting is a separate program and is not "
                "part of this connection.",
    },
    "threads": {
        "label": "Threads", "logo": "threads",
        "caption_max": 500, "title_max": 0,
        "route": "direct", "media_kinds": ("video", "image"),
        "connect": "threads",
        "note": "Text, images, and video all post here. A "
                "Threads connection runs out when its "
                "long-lived grant expires; when that "
                "happens, connecting again takes one click.",
    },
    "pinterest": {
        "label": "Pinterest", "logo": "pinterest",
        "caption_max": 500, "title_max": 100,
        "route": "direct", "media_kinds": ("video", "image"),
        "connect": "pinterest",
        "note": "Images and video both post here, as Pins "
                "on one of your own boards: a Pin needs a "
                "board, so the connection reads your boards "
                "and posts to the first one, and a video Pin "
                "also needs a cover image. Until Pinterest "
                "approves Moonfactory's app for Standard "
                "access, posting works only for the app "
                "owner's own linked Pinterest account (that "
                "is Pinterest's Trial access rule); every "
                "other account connects once Standard "
                "access lands.",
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


def build_post_drafts(media: dict, platforms: list,
                      caption: str = "", title: str = "",
                      overrides: dict = None, when: float = 0) -> dict:
    """The Post picker turned into per-platform drafts.

    One caption for all platforms, per-platform overrides where
    given. Anything made in Moonfactory can be drafted to
    every social platform here, whatever its kind or shape:
    there is no format gating at draft time (Jack, 2026-12-30),
    with exactly one platform-nature exception: a platform
    that takes one media kind only (YouTube takes video only)
    refuses the other kind plainly in ``refused`` at draft
    time, with the reason named, while the same item drafts
    fine everywhere else. A draft whose caption or title runs
    over the platform's
    own limit is created as ``needs_edit`` with the exact
    overage named; an unknown platform is refused plainly in
    ``refused``. Nothing here posts anything: drafts wait for
    the queue's approve step and a publish route."""
    overrides = overrides or {}
    caption = str(caption or "")[:TEXT_MAX]
    title = str(title or "")[:TITLE_MAX]
    drafts, refused = [], []
    kind = str((media or {}).get("kind") or "video")
    for platform in platforms or []:
        spec = POST_PLATFORMS.get(platform)
        if not spec:
            refused.append({"platform": platform,
                            "reason": f"{platform} is not one of "
                                      f"the social platforms in "
                                      f"the picker"})
            continue
        kinds = spec.get("media_kinds") or ("video", "image")
        if kind not in kinds:
            article = "an" if kind[:1] in "aeiou" else "a"
            refused.append({
                "platform": platform,
                "reason": f"{spec['label']} takes "
                          f"{' and '.join(kinds)} only; this "
                          f"item is {article} {kind}, and "
                          f"{article} {kind} has no "
                          f"{spec['label']} destination. Every "
                          f"other platform in the picker takes "
                          f"it as made."})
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
        if platform == "x":
            # X bills per post (pay-per-use): the draft
            # carries its own cost note from the start, so
            # the price is visible before anyone publishes.
            drafts[-1]["cost_note"] = x_post_cost(
                drafts[-1])["note"]
    return {"drafts": drafts, "refused": refused}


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


# -- direct posting: connections, tokens, publish plans ---------------------
#
# Wave 1 (2026-12-30): YouTube and LinkedIn. Wave 2 adds X
# on Moonfactory's own X app credentials (the same app the
# read-only sign-in uses; the posting connect is separate
# and asks for the write scopes). Wave 3 adds the Meta
# bundle: Instagram and Facebook on one Meta app's
# credentials, Threads on the Threads app credentials
# Meta issues inside that same app. Wave 4 adds Pinterest
# on Moonfactory's own Pinterest app credentials (API v5;
# the app starts on Trial access and needs Pinterest's
# Standard access review before real users can post at
# volume). Wave 5 adds TikTok on Moonfactory's own TikTok
# app credentials (TikTok calls them the client key and
# client secret; the app needs Login Kit plus the Content
# Posting API, the video.publish scope review, and
# TikTok's separate Direct Post audit before posts can be
# public). A platform is
# "configured" when Moonfactory's own developer app for it
# exists (YouTube rides the platform's Google app, LinkedIn
# needs its own app's credentials in the platform secret),
# and "connected" when this user has run the connect flow
# and a token record sits, encrypted, in their factory
# record. Everything below is pure: app.py owns the OAuth
# round trips, the storage, and the live HTTP (through
# platform/social_post.py), and this module shapes the
# status, the blockers, the sealed token records, and the
# exact payloads.

# Env names each connectable platform needs before its
# connect flow can answer at all.
PLATFORM_ENV = {
    "youtube": ("GOOGLE_OAUTH_CLIENT_ID",
                "GOOGLE_OAUTH_CLIENT_SECRET"),
    "linkedin": ("LINKEDIN_CLIENT_ID", "LINKEDIN_CLIENT_SECRET"),
    "x": ("X_CLIENT_ID", "X_CLIENT_SECRET"),
    # Wave 3 (Meta bundle): Facebook gates on the Meta
    # app id and secret. Instagram turned out to be its
    # own separate Meta app (created 2026-12-30), so it
    # gates on the Instagram app id and secret, falling
    # back to the Meta pair when those names are unset
    # (PLATFORM_ENV_FALLBACK below). Threads is a use
    # case inside its own Meta app but Meta issues it
    # its own app id and secret (in the app dashboard's
    # Threads settings), so Threads gates on those
    # names instead.
    "instagram": ("INSTAGRAM_APP_ID", "INSTAGRAM_APP_SECRET"),
    "facebook": ("META_APP_ID", "META_APP_SECRET"),
    "threads": ("THREADS_APP_ID", "THREADS_APP_SECRET"),
    "pinterest": ("PINTEREST_APP_ID", "PINTEREST_APP_SECRET"),
    # Wave 5: TikTok names its app credentials the client
    # key and the client secret; the gate follows TikTok's
    # own naming.
    "tiktok": ("TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET"),
}

# Alternative credential pairs: a platform also counts
# as configured when its fallback pair is fully present.
# Instagram's own app pair is primary; the shared Meta
# pair is the fallback (the wave-3 design's assumption,
# kept working for any deployment that only ever stored
# the Meta names).
PLATFORM_ENV_FALLBACK = {
    "instagram": ("META_APP_ID", "META_APP_SECRET"),
}

# The console step a not-configured platform names instead
# of pretending. Operator steps, Moonfactory's to do.
PLATFORM_SETUP_STEPS = {
    "youtube": ("YouTube posting is not switched on yet: "
                "Moonfactory's Google app still needs the "
                "YouTube Data API enabled and the YouTube "
                "upload scope added in the Google Cloud "
                "console. That is a Moonfactory console step, "
                "named here instead of faked."),
    "linkedin": ("LinkedIn posting is not switched on yet: "
                 "a LinkedIn developer app still needs to be "
                 "created and its client id and secret added "
                 "to Moonfactory's platform secret. That is a "
                 "Moonfactory console step, named here instead "
                 "of faked."),
    "x": ("X posting is not switched on yet: Moonfactory's "
          "X app credentials are missing from the platform "
          "secret, and the app itself still needs to be set "
          "to Read and write in the X developer console. "
          "Those are Moonfactory console steps, named here "
          "instead of faked."),
    "instagram": ("Instagram posting is not switched on "
                  "yet: Moonfactory still needs its own "
                  "Meta app with the Instagram use case, "
                  "App Review approval for the publish "
                  "permissions, and Business Verification, "
                  "with the Instagram app id and secret "
                  "added to Moonfactory's platform secret. "
                  "Those are Moonfactory steps, named here "
                  "instead of faked."),
    "facebook": ("Facebook posting is not switched on yet: "
                 "Moonfactory still needs its own Meta app "
                 "with the Facebook use case, App Review "
                 "approval for the publish permissions, and "
                 "Business Verification, with the Meta app "
                 "id and secret added to Moonfactory's "
                 "platform secret. Those are Moonfactory "
                 "steps, named here instead of faked."),
    "threads": ("Threads posting is not switched on yet: "
                "Moonfactory still needs its own Meta app "
                "with the Threads use case and App Review "
                "approval for the publish permissions, with "
                "the Threads app id and secret (issued "
                "inside that Meta app) added to "
                "Moonfactory's platform secret. Those are "
                "Moonfactory steps, named here instead of "
                "faked."),
    "pinterest": ("Pinterest posting is not switched on "
                  "yet: Moonfactory still needs its own "
                  "Pinterest app, created under Trial "
                  "access and then approved by Pinterest "
                  "for Standard access before real users "
                  "can post at volume, with the Pinterest "
                  "app id and secret added to "
                  "Moonfactory's platform secret. Those "
                  "are Moonfactory steps, named here "
                  "instead of faked."),
    "tiktok": ("TikTok posting is not switched on yet: "
               "Moonfactory still needs its own TikTok app "
               "with Login Kit and the Content Posting API "
               "added and Direct Post turned on, approval "
               "of the video.publish scope, and TikTok's "
               "separate Direct Post audit before posts "
               "can be public, with the TikTok client key "
               "and secret added to Moonfactory's "
               "platform secret. Those are Moonfactory "
               "steps, named here instead of faked."),
}

# The exact permission sets the Meta connect flows ask
# for, per Meta's current docs (checked 2026-12-30).
# Instagram rides the Instagram Graph API through
# Facebook Login (graph.facebook.com): the app Moonfactory
# actually got is a Facebook app with the "Manage
# messaging & content on Instagram" use case, which
# serves the Facebook-Login path, not Instagram Login.
# The user signs in with Facebook, the flow resolves
# their Pages to the linked Instagram professional
# account, and publishing runs through the IG media
# endpoints on that account: instagram_basic reads the
# account, instagram_content_publishing is the publish
# permission, pages_show_list and pages_read_engagement
# are the Page reads it stands on, and business_
# management is the fifth permission the use case
# carries. Facebook rides Facebook Login for Pages:
# pages_show_list finds the Pages, pages_read_engagement
# is the dependency the publish permission stands on,
# and pages_manage_posts is the publish permission
# itself. Threads rides its own login on the Threads
# app credentials inside its Meta app: threads_basic
# plus threads_content_publish.
META_INSTAGRAM_SCOPES = (
    "instagram_basic,instagram_content_publishing,"
    "pages_read_engagement,pages_show_list,"
    "business_management")
META_FACEBOOK_SCOPES = (
    "public_profile,pages_show_list,pages_read_engagement,"
    "pages_manage_posts")
THREADS_SCOPES = "threads_basic,threads_content_publish"

# The exact permission set the Pinterest connect flow
# asks for, per Pinterest's API v5 docs (checked
# 2026-12-30 against developers.pinterest.com and the
# v5 OpenAPI scope list): user_accounts:read reads the
# connected profile, boards:read lists the user's boards
# (a Pin needs one), boards:write is required by the
# Create Pin endpoint itself, and pins:read / pins:write
# read and create Pins (pins:write also registers video
# media uploads).
PINTEREST_SCOPES = ("user_accounts:read,boards:read,"
                    "boards:write,pins:read,pins:write")

# The exact permission set the TikTok connect flow asks
# for, per TikTok's Content Posting API docs (checked
# 2026-12-30 against developers.tiktok.com): user.info.
# basic reads the connected account's open id and display
# name for the account label, video.publish is the Direct
# Post scope (it also covers querying creator info, which
# Direct Post requires before every post), and video.
# upload is the inbox (draft) scope the same API offers;
# the connect asks for it now so a draft-mode post never
# needs a second connect, while the publish flow below
# runs Direct Post only.
TIKTOK_SCOPES = "user.info.basic,video.publish,video.upload"

# TikTok's privacy levels, most open first. A post's
# privacy must be one of the options the creator info
# query returns for that account at that moment; anything
# else is refused by TikTok as a mismatch.
TIKTOK_PRIVACY_LEVELS = ("PUBLIC_TO_EVERYONE",
                         "MUTUAL_FOLLOW_FRIENDS",
                         "FOLLOWER_OF_CREATOR",
                         "SELF_ONLY")

TOKEN_PURPOSE = "factory-social-tokens"


def platform_configured(platform: str, env) -> bool:
    """Whether Moonfactory's own app for a connectable
    platform exists, from an env lookup callable: the
    primary credential pair fully present, or the
    platform's fallback pair (PLATFORM_ENV_FALLBACK)
    fully present."""
    needs = PLATFORM_ENV.get(platform)
    if needs is None:
        return False
    if all(env(name) for name in needs):
        return True
    fallback = PLATFORM_ENV_FALLBACK.get(platform)
    return bool(fallback) and all(
        env(name) for name in fallback)


def connection_view(platform: str, env, record) -> dict:
    """One platform's connection state for one user: is the
    platform configured, is this user connected, under what
    account label, and (when not connected) the exact next
    step. ``record`` is the stored connection entry (with
    the sealed token) or None; only its public fields are
    read here."""
    spec = POST_PLATFORMS.get(platform) or {}
    label = spec.get("label") or platform
    configured = platform_configured(platform, env)
    connected = bool(record and record.get("sealed"))
    view = {
        "platform": platform,
        "label": label,
        "logo": spec.get("logo") or platform,
        "connect_built": platform in PLATFORM_ENV,
        "configured": configured,
        "connected": connected,
        "account": (record or {}).get("account") or "",
        "note": spec.get("note") or "",
    }
    if record and record.get("problem"):
        # The connect ran and the platform refused this
        # account itself (a personal Instagram account, a
        # Facebook account that manages no Page): the
        # record carries the plain reason instead of a
        # token, and it is named here, never faked past.
        view["status"] = "refused"
        view["blocker"] = str(record["problem"])
    elif connected:
        view["status"] = "connected"
        view["blocker"] = ""
    elif not view["connect_built"]:
        view["status"] = "not_built"
        view["blocker"] = (
            f"posting to your own {label} account needs the "
            f"per-user account connection, which is not built "
            f"into Moonfactory yet")
    elif not configured:
        view["status"] = "not_configured"
        view["blocker"] = PLATFORM_SETUP_STEPS[platform]
    else:
        view["status"] = "not_connected"
        view["blocker"] = spec.get("connect_blocker") or (
            f"connect your {label} account first")
    return view


def connections_view(env, records: dict) -> dict:
    """Every picker platform's connection state for one
    user. ``records`` maps platform -> stored connection
    entry (or None)."""
    records = records or {}
    return {platform: connection_view(platform, env,
                                      records.get(platform))
            for platform in POST_PLATFORMS}


def routes_status(env, records: dict = None) -> dict:
    """Distribution route status: hosting is ready when the
    platform's own key is present; direct posting is
    per-platform now, so the map carries each platform's
    connection view, and ``direct`` reads True when at
    least one platform is connected for this user."""
    platforms = connections_view(env, records or {})
    return {
        "hosting": bool(env("MOONFACTORY_MONID_API_KEY")),
        "direct": any(v["connected"] for v in platforms.values()),
        "platforms": platforms,
    }


def publish_blocker(draft: dict, routes: dict) -> str:
    """Why a publish cannot run for this draft right now, or
    "" when the draft's platform is connected for this user.
    Routes is the routes_status map: per platform it knows
    whether Moonfactory's app exists (not configured names
    the console step), whether this user is connected (not
    connected says connect first), or whether the connect
    flow itself is not built yet."""
    if draft.get("status") not in ("approved", "ready"):
        return ("this draft is not approved yet; publishing "
                "needs the approve step first")
    if draft.get("problems"):
        return "fix the named problems before publishing"
    platform = draft.get("platform") or ""
    spec = POST_PLATFORMS.get(platform) or {}
    label = spec.get("label") or platform or "it"
    views = (routes or {}).get("platforms") or {}
    view = views.get(platform)
    if view is None:
        # A routes map with no per-platform view (older
        # callers): fall back to the flat direct flag.
        if (routes or {}).get("direct"):
            return ""
        return (f"no posting route is connected for {label} "
                f"yet: posting to your own {label} account "
                f"needs the per-user account connection, "
                f"which is not built into Moonfactory yet. "
                f"That step is named here instead of faked. "
                f"The hosting route is ready, so the file "
                f"itself can be hosted with a shareable link "
                f"today.")
    if view["connected"]:
        return ""
    if view["status"] == "not_configured":
        return PLATFORM_SETUP_STEPS[platform]
    if view["status"] == "not_connected":
        if spec.get("connect_blocker"):
            return (spec["connect_blocker"] + ": use the "
                    f"Connect button by {label} in Your "
                    f"accounts on this page, then publish")
        return (f"connect your {label} account first: use "
                f"the Connect button by {label} in Your "
                f"accounts on this page, then publish")
    if view.get("blocker"):
        return view["blocker"]
    return (f"no posting route is connected for {label} yet: "
            f"posting to your own {label} account needs the "
            f"per-user account connection, which is not "
            f"built into Moonfactory yet. That step is named "
            f"here instead of faked. The hosting route is "
            f"ready, so the file itself can be hosted with "
            f"a shareable link today.")


# -- sealed per-user token records ------------------------------------------
#
# Tokens are sealed with PyNaCl's SecretBox under a key
# derived from the platform session secret for exactly this
# purpose (SHA-256 of SESSION_SECRET + the purpose string),
# so the factory Dict never holds a plaintext token and the
# sealed bytes are useless under any other purpose or
# secret. app.py owns reading SESSION_SECRET and the Dict;
# these helpers only seal and open payloads.

def _token_box(session_secret: str):
    import hashlib

    from nacl.secret import SecretBox

    key = hashlib.sha256(
        (str(session_secret) + ":" + TOKEN_PURPOSE).encode()
    ).digest()
    return SecretBox(key)


def seal_token(session_secret: str, payload: dict) -> str:
    """Seal one platform token payload (access token,
    refresh token, expiry, account identity) for storage.
    Returns base64 text; the payload never appears in it."""
    import base64

    box = _token_box(session_secret)
    raw = json.dumps(payload or {}, separators=(",", ":")).encode()
    return base64.b64encode(box.encrypt(raw)).decode()


def open_token(session_secret: str, sealed: str):
    """Open a sealed token payload, or None when the sealed
    text is missing, malformed, or was sealed under another
    secret or purpose."""
    import base64

    if not sealed:
        return None
    try:
        box = _token_box(session_secret)
        raw = box.decrypt(base64.b64decode(sealed))
        out = json.loads(raw.decode())
        return out if isinstance(out, dict) else None
    except Exception:
        return None


# -- publish payloads ---------------------------------------------------------

def youtube_privacy(draft: dict) -> str:
    """A YouTube post's privacy: unlisted unless the draft
    itself says public (Jack's default, 2026-12-30)."""
    return "public" if (draft or {}).get("privacy") == "public"         else "unlisted"


def youtube_insert_plan(draft: dict, media: dict) -> dict:
    """The videos.insert body for one approved draft: title
    (the draft's title, else the caption's first line, else
    a plain fallback), the caption as the description, and
    the privacy from youtube_privacy."""
    caption = str((draft or {}).get("caption") or "")
    title = str((draft or {}).get("title") or "").strip()
    if not title:
        title = (caption.strip().split("\n")[0] if caption.strip()
                 else "Made with Moonfactory")[:100]
    return {
        "snippet": {
            "title": title[:100],
            "description": caption[:5000],
            "categoryId": "22",
        },
        "status": {
            "privacyStatus": youtube_privacy(draft),
            "selfDeclaredMadeForKids": False,
        },
    }


def linkedin_author_urn(member_id: str) -> str:
    return f"urn:li:person:{member_id}"


def linkedin_register_body(author_urn: str, kind: str) -> dict:
    """The registerUpload body that opens a LinkedIn media
    upload for one image or video share."""
    recipe = ("urn:li:digitalmediaRecipe:feedshare-video"
              if kind == "video" else
              "urn:li:digitalmediaRecipe:feedshare-image")
    return {
        "registerUploadRequest": {
            "recipes": [recipe],
            "owner": author_urn,
            "serviceRelationships": [{
                "relationshipType": "OWNER",
                "identifier": "urn:li:userGeneratedContent",
            }],
        },
    }


def linkedin_post_plan(draft: dict, media: dict, author_urn: str,
                       asset_urn: str) -> dict:
    """The UGC post body for one approved draft: the caption
    as the commentary, the uploaded asset as the one media
    item, image and video through the same shape."""
    kind = str((media or {}).get("kind") or "video")
    return {
        "author": author_urn,
        "lifecycleState": "PUBLISHED",
        "specificContent": {
            "com.linkedin.ugc.ShareContent": {
                "shareCommentary": {
                    "text": str((draft or {}).get("caption")
                                or "")[:3000],
                },
                "shareMediaCategory": ("VIDEO" if kind == "video"
                                       else "IMAGE"),
                "media": [{"status": "READY",
                           "media": asset_urn}],
            },
        },
        "visibility": {
            "com.linkedin.ugc.MemberNetworkVisibility": "PUBLIC",
        },
    }


# -- Meta publish payloads (Wave 3) -----------------------------------------
#
# Instagram and Threads containers are built from a
# public media URL (their APIs fetch the file by link;
# app.py hands over a signed store link for the finished
# file). Facebook takes the bytes themselves, like
# LinkedIn and X. The plans below are pure shapes;
# platform/social_post.py performs the calls.

def instagram_container_plan(draft: dict, media: dict,
                             media_url: str) -> dict:
    """One Instagram container for one item: a photo by
    image_url, a video as a Reel by video_url, the draft
    caption riding on the container."""
    caption = str((draft or {}).get("caption") or "")[:2200]
    if str((media or {}).get("kind") or "video") == "video":
        return {"media_type": "REELS", "video_url": media_url,
                "caption": caption}
    return {"image_url": media_url, "caption": caption}


def instagram_carousel_plan(draft: dict,
                            child_ids: list) -> dict:
    """The parent container of an Instagram carousel: the
    child container ids joined, the caption on the
    parent."""
    return {
        "media_type": "CAROUSEL",
        "children": ",".join(str(c) for c in child_ids),
        "caption": str((draft or {}).get("caption")
                       or "")[:2200],
    }


def facebook_post_plan(draft: dict, media: dict) -> dict:
    """The form fields of one Facebook Page post: the
    caption is the photo caption, or the video
    description."""
    caption = str((draft or {}).get("caption") or "")
    if str((media or {}).get("kind") or "video") == "video":
        return {"description": caption}
    return {"caption": caption}


def threads_container_plan(draft: dict, media: dict,
                           media_url: str = "") -> dict:
    """One Threads container: TEXT when the draft carries
    no file, IMAGE or VIDEO with the file's public link,
    the caption as the post text (500 characters, the
    platform's own limit, enforced at draft time)."""
    text = str((draft or {}).get("caption") or "")[:500]
    kind = str((media or {}).get("kind") or "")
    if media_url and kind == "video":
        return {"media_type": "VIDEO", "video_url": media_url,
                "text": text}
    if media_url:
        return {"media_type": "IMAGE", "image_url": media_url,
                "text": text}
    return {"media_type": "TEXT", "text": text}


# -- Pinterest publish payloads (Wave 4) ------------------------------------
#
# A Pin is built from a board id, the draft's title and
# description (Pinterest's own limits: 100 and 500
# characters, enforced at draft time), and a media source.
# An image Pin points Pinterest at the file's public link
# (image_url, like the Meta URL flows). A video Pin rides
# Pinterest's media upload flow instead: the file is
# registered and uploaded first, and the Pin then names
# the finished media id plus a cover image link, which
# Pinterest requires for every video Pin. The plans below
# are pure shapes; platform/social_post.py performs the
# calls, and a draft whose board or cover is missing is
# refused plainly at publish time, never faked.

def pinterest_image_source(media_url: str) -> dict:
    """The media source of an image Pin: Pinterest fetches
    the image from its public link."""
    return {"source_type": "image_url", "url": media_url}


def pinterest_video_source(media_id: str,
                           cover_url: str) -> dict:
    """The media source of a video Pin: the uploaded media
    id plus the cover image link Pinterest requires."""
    return {"source_type": "video_id",
            "media_id": str(media_id),
            "cover_image_url": cover_url}


def pinterest_pin_plan(draft: dict, media: dict,
                       board_id: str,
                       media_source: dict = None) -> dict:
    """The create-Pin body for one approved draft: the
    board it lands on, the title (the draft's title, else
    the caption's first line), the caption as the
    description, and the media source when the caller has
    one ready (a video Pin's source is only known after
    the upload finishes, so its plan starts without it)."""
    caption = str((draft or {}).get("caption") or "")
    title = str((draft or {}).get("title") or "").strip()
    if not title:
        title = (caption.strip().split("\n")[0]
                 if caption.strip() else "")
    plan = {"board_id": str(board_id),
            "description": caption[:500]}
    if title:
        plan["title"] = title[:100]
    if media_source:
        plan["media_source"] = media_source
    return plan


# -- TikTok publish payloads (Wave 5) ---------------------------------------
#
# TikTok's Content Posting API, per its docs (checked
# 2026-12-30). Before every Direct Post the app queries
# creator info: the privacy level a post may use must be
# one of the options that query returns for the account,
# so the privacy choice below is clamped to those options
# and never invented. An unaudited app gets SELF_ONLY as
# its only real option (TikTok restricts unaudited posts
# to private viewing), so a draft that asks for public
# lands private until the audit passes, with the platform
# note saying so, instead of pretending otherwise.
# A video post initializes with post_info (the caption as
# the title, the privacy level, interaction switches) and
# a FILE_UPLOAD source whose chunking follows TikTok's
# own example: at 64 MB or under the file rides as one
# chunk; above that, chunks of 10 MB with the last chunk
# carrying the remainder. A photo post goes through the
# content init endpoint in photo mode instead: TikTok
# pulls the image from its public link (PULL_FROM_URL
# only; the link's domain must be verified in TikTok's
# developer portal), the caption rides as the description,
# and a title rides when the draft carries one.

# Friendly draft values for the privacy a TikTok post
# asks for, mapped to TikTok's own level names. A raw
# TikTok level name passes through untouched.
TIKTOK_PRIVACY_ALIASES = {
    "public": "PUBLIC_TO_EVERYONE",
    "friends": "MUTUAL_FOLLOW_FRIENDS",
    "followers": "FOLLOWER_OF_CREATOR",
    "private": "SELF_ONLY",
    "self_only": "SELF_ONLY",
}

TIKTOK_SINGLE_CHUNK_MAX = 64_000_000
TIKTOK_CHUNK_BYTES = 10_000_000


def tiktok_privacy_level(draft: dict, creator_info: dict) -> str:
    """The privacy level one TikTok post actually uses:
    the draft's ask (its ``privacy`` field, friendly or
    raw; default public) when the creator info options
    allow it, otherwise SELF_ONLY when that is offered,
    otherwise the first option the query returned. An
    empty options list answers "" and the caller refuses
    plainly: no option means no honest level to post
    under."""
    options = [str(o) for o in
               ((creator_info or {}).get(
                   "privacy_level_options") or [])]
    if not options:
        return ""
    want = str((draft or {}).get("privacy") or "").strip()
    want = TIKTOK_PRIVACY_ALIASES.get(want.lower(), want)
    if want in options:
        return want
    if not want and "PUBLIC_TO_EVERYONE" in options:
        return "PUBLIC_TO_EVERYONE"
    if "SELF_ONLY" in options:
        return "SELF_ONLY"
    return options[0]


def tiktok_chunking(video_size: int):
    """(chunk_size, total_chunk_count) for one video
    upload, TikTok's documented shape: a file of 64 MB
    or less rides as a single chunk the size of the
    file (TikTok's docs bless exactly that: chunk_size
    equal to video_size, total_chunk_count 1); a larger
    file rides in 10 MB chunks (inside TikTok's 5 MB to
    64 MB chunk window) counted by floor division, with
    the last chunk carrying the remainder past the even
    split, the same arithmetic as TikTok's own init
    example (50,000,123 bytes at a 10,000,000 chunk size
    is 5 chunks, the last one 10,000,123 bytes)."""
    size = max(0, int(video_size or 0))
    if size <= TIKTOK_SINGLE_CHUNK_MAX:
        return size, 1
    count = size // TIKTOK_CHUNK_BYTES
    return TIKTOK_CHUNK_BYTES, max(1, count)


def tiktok_video_plan(draft: dict, creator_info: dict,
                      video_size: int) -> dict:
    """The Direct Post video init body for one approved
    draft: post_info carries the caption as the title
    (2200 characters, TikTok's own limit, enforced at
    draft time; a draft title wins when present), the
    clamped privacy level, and the interaction switches
    opened unless the creator info says the account has
    them disabled; source_info carries the FILE_UPLOAD
    chunking for the file's size."""
    caption = str((draft or {}).get("caption") or "")
    title = str((draft or {}).get("title") or "").strip() \
        or caption
    info = creator_info or {}
    chunk_size, chunk_count = tiktok_chunking(video_size)
    return {
        "post_info": {
            "title": title[:2200],
            "privacy_level": tiktok_privacy_level(
                draft, creator_info),
            "disable_duet": bool(
                info.get("duet_disabled")),
            "disable_comment": bool(
                info.get("comment_disabled")),
            "disable_stitch": bool(
                info.get("stitch_disabled")),
            "video_cover_timestamp_ms": 1000,
        },
        "source_info": {
            "source": "FILE_UPLOAD",
            "video_size": int(video_size or 0),
            "chunk_size": chunk_size,
            "total_chunk_count": chunk_count,
        },
    }


def tiktok_photo_plan(draft: dict, creator_info: dict,
                      photo_urls: list) -> dict:
    """The photo-mode content init body for one approved
    image draft: DIRECT_POST with media_type PHOTO, the
    draft's title (90 characters, the photo post limit;
    the caption's first line when no title was given),
    the caption as the description, the clamped privacy
    level, and the image's public link as the one photo
    TikTok pulls (its domain must be verified in
    TikTok's developer portal, an app-side setup step
    the platform note names)."""
    caption = str((draft or {}).get("caption") or "")
    title = str((draft or {}).get("title") or "").strip()
    if not title:
        title = caption.strip().split("\n")[0] \
            if caption.strip() else ""
    return {
        "post_mode": "DIRECT_POST",
        "media_type": "PHOTO",
        "post_info": {
            "title": title[:90],
            "description": caption[:4000],
            "privacy_level": tiktok_privacy_level(
                draft, creator_info),
            "disable_comment": bool(
                (creator_info or {}).get(
                    "comment_disabled")),
        },
        "source_info": {
            "source": "PULL_FROM_URL",
            "photo_cover_index": 0,
            "photo_images": [str(u) for u in
                             (photo_urls or [])][:35],
        },
    }


# -- X publish payload and cost ---------------------------------------------
#
# X's API is pay-per-use (since February 2026): X bills
# Moonfactory's X developer account per post created, more
# when the post carries a link. The figures live here so
# the picker note, the draft cost note, and the checks all
# read the same numbers.

X_POST_COST = 0.015
X_POST_COST_WITH_URL = 0.20


def x_caption_has_url(caption: str) -> bool:
    return bool(re.search(r"https?://|www\.", str(caption or "")))


def x_post_cost(draft: dict) -> dict:
    """What one X post of this draft costs Moonfactory's X
    developer account, in dollars, with the plain note the
    user sees. A link in the caption puts the post on X's
    higher per-post price."""
    linked = x_caption_has_url((draft or {}).get("caption")
                                or "")
    dollars = X_POST_COST_WITH_URL if linked else X_POST_COST
    shown = "0.20" if linked else "0.015"
    return {
        "dollars": dollars,
        "with_url": linked,
        "note": (f"X charges Moonfactory's developer account "
                 f"${shown} for this post"
                 + (" because it contains a link." if linked
                    else ".")),
    }


def x_tweet_plan(draft: dict, media_ids: list = None) -> dict:
    """The create-tweet body for one approved draft: the
    caption as the text (280 characters, the platform's own
    limit, enforced at draft time) and the uploaded media
    ids attached when the draft carries a file. Images and
    video ride the same media block."""
    plan = {"text": str((draft or {}).get("caption") or "")[:280]}
    ids = [str(m) for m in (media_ids or []) if m]
    if ids:
        plan["media"] = {"media_ids": ids}
    return plan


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
  <p class="muted">Pick anything you finished making, choose the platforms,
  write one caption for all (or per platform), and confirm. Confirming
  makes per-platform drafts in the queue below. Nothing posts until a
  draft is approved and that platform is connected under Your accounts.</p>
  <h3>Your accounts</h3>
  <div id="connections"></div>
  <div id="jobs-list"></div>
  <div id="picker" style="display:none">
    <h3 id="picker-title"></h3>
    <div id="picker-platforms"></div>
    <div class="row"><button id="picker-all" class="secondary">Select all</button></div>
    <label>Caption for all platforms</label>
    <textarea id="picker-caption" rows="3"></textarea>
    <label>Title (where the platform uses one)</label>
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
  renderConnections();
  renderQueue();
  loadJobs();
  const wanted = new URLSearchParams(location.search).get('post');
  if (wanted) openPicker(wanted);
}
function renderConnections() {
  const conns = STATE.connections || {};
  $('connections').innerHTML = ['youtube', 'linkedin', 'x', 'instagram', 'facebook', 'threads', 'pinterest', 'tiktok'].map(k => {
    const c = conns[k] || {};
    const head = '<img src="/cinematic/logos/' + esc(c.logo || k) + '.svg" width="18" height="18" alt=""> <b>' + esc(c.label || k) + '</b> ';
    if (c.connected) return '<p>' + head + '<span class="badge">Connected</span> ' +
      (c.account ? '&ldquo;' + esc(c.account) + '&rdquo; ' : '') +
      ' <button class="secondary" onclick="disconnectPlatform(\\'' + k + '\\')">Disconnect</button><br>' +
      '<span class="muted">' + esc(c.note || '') + '</span></p>';
    if (c.configured) return '<p>' + head +
      '<a class="btn" href="/api/factory/connect/' + k + '/start">Connect</a><br>' +
      '<span class="muted">' + esc(c.note || '') + '</span></p>';
    return '<p>' + head + '<br><span class="err">' + esc(c.blocker || '') + '</span></p>';
  }).join('');
}
window.disconnectPlatform = async k => {
  try { await api('/api/factory/connections/' + k + '/disconnect', {method:'POST'}); await load(); }
  catch (e) { alert(e.message); }
};
function renderQueue() {
  $('queue-list').innerHTML = STATE.queue.length ? STATE.queue.slice().reverse().map(d =>
    '<div class="card"><img src="/cinematic/logos/' + esc((STATE.platforms[d.platform]||{}).logo || '') + '.svg" width="16" height="16" alt=""> <b>' + esc(d.platform_label) + '</b> <span class="badge">' + esc(d.status) + '</span>' +
    (d.title ? '<br>' + esc(d.title) : '') + '<br>' + esc(d.caption) +
    ((d.problems||[]).length ? '<br><span class="err">' + esc(d.problems.join('; ')) + '</span>' : '') +
    (d.blocker ? '<br><span class="err">' + esc(d.blocker) + '</span>' : '') +
    (d.cost_note ? '<br><span class="muted">' + esc(d.cost_note) + '</span>' : '') +
    (d.post_url ? '<br><a href="' + esc(d.post_url) + '" target="_blank" rel="noopener" style="color:#b7aaff">Posted: ' + esc(d.post_url) + '</a>' : '') +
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
    '<img src="/cinematic/logos/' + esc(STATE.platforms[k].logo) + '.svg" width="18" height="18" alt=""> ' +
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
