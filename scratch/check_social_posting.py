"""Checks for direct social posting, Wave 1 (2026-12-30:
YouTube and LinkedIn), Wave 2 (X connect + posting with
chunked media upload), Wave 3 (the Meta bundle:
Instagram via Instagram Login, Facebook Pages via
Facebook Login, Threads on its own app credentials),
Wave 4 (Pinterest Pins on the API v5: OAuth connect with
Basic-auth token exchange, boards read at connect, image
Pins by public link, video Pins through the media upload
flow with a required cover image), and Wave 5 (TikTok
Direct Post on the Content Posting API: OAuth connect on
the client key and secret, creator info before every
post, privacy clamped to the options the account may
use (an unaudited app lands SELF_ONLY, never faked
public), video init plus chunked upload plus status
poll, and photo posts through the content init endpoint
in photo mode), all against stubbed platform HTTP.
Covers the sealed per-user token storage (never
plaintext), the token refresh, the publish blocker matrix,
the YouTube insert payload (privacy default unlisted), the
LinkedIn image and video payloads and upload flow, the
draft-time shape (an image draft to YouTube is refused
plainly while the same image drafts fine to LinkedIn), and
for X: the tweet payload with media ids, the chunked
INIT/APPEND/FINALIZE/STATUS flow for image and video, the
pay-per-use cost note ($0.015, $0.20 with a link), and the
blocker text naming the Read-and-write console step.

Zero spend, zero network: every HTTP call lands on the
recording stub below, and no real X call is ever made. Run:
python3 scratch/check_social_posting.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))

import factory  # noqa: E402
import social_post  # noqa: E402

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)
    return cond


# -- stub HTTP ---------------------------------------------------------------

class Resp:
    def __init__(self, status=200, body=None, headers=None):
        self.status_code = status
        self._body = body or {}
        self.headers = headers or {}
        self.text = json.dumps(self._body)

    def json(self):
        return self._body


class FakeHTTP:
    """Records every call and answers from a per-test
    handler(method, url, kwargs) -> Resp."""

    def __init__(self, handler):
        self.calls = []
        self.handler = handler

    def post(self, url, **kw):
        self.calls.append(("POST", url, kw))
        return self.handler("POST", url, kw)

    def put(self, url, **kw):
        self.calls.append(("PUT", url, kw))
        return self.handler("PUT", url, kw)

    def get(self, url, **kw):
        self.calls.append(("GET", url, kw))
        return self.handler("GET", url, kw)


def env_of(**values):
    return lambda name: values.get(name)


FULL_ENV = env_of(
    GOOGLE_OAUTH_CLIENT_ID="gid", GOOGLE_OAUTH_CLIENT_SECRET="gsec",
    LINKEDIN_CLIENT_ID="lid", LINKEDIN_CLIENT_SECRET="lsec",
    X_CLIENT_ID="xid", X_CLIENT_SECRET="xsec",
    META_APP_ID="maid", META_APP_SECRET="masec",
    INSTAGRAM_APP_ID="igid", INSTAGRAM_APP_SECRET="igsec",
    THREADS_APP_ID="thid", THREADS_APP_SECRET="thsec",
    PINTEREST_APP_ID="paid", PINTEREST_APP_SECRET="pasec",
    TIKTOK_CLIENT_KEY="tkkey", TIKTOK_CLIENT_SECRET="tksec",
    MOONFACTORY_MONID_API_KEY="hostkey")

# -- sealed token storage: never plaintext -----------------------------------

payload = {"access_token": "ya29.secret-access",
           "refresh_token": "1//secret-refresh",
           "expires_at": 9999999999.0}
sealed = factory.seal_token("session-secret-1", payload)
check("ya29.secret-access" not in sealed
      and "secret-refresh" not in sealed,
      "sealed token record carries no plaintext token")
opened = factory.open_token("session-secret-1", sealed)
check(opened == payload, "sealed token opens under its secret")
check(factory.open_token("another-secret", sealed) is None,
      "sealed token refuses under another secret")
check(factory.open_token("session-secret-1", "not-base64!!") is None,
      "malformed sealed text opens to None")
check(factory.open_token("session-secret-1", "") is None,
      "empty sealed text opens to None")
tampered = sealed[:10] + ("A" if sealed[10] != "A" else "B") \
    + sealed[11:]
check(factory.open_token("session-secret-1", tampered) is None,
      "tampered sealed text opens to None")

# -- blocker matrix ------------------------------------------------------------

def draft(platform, **kw):
    d = {"platform": platform, "status": "approved",
         "problems": [], "caption": "hi", "title": ""}
    d.update(kw)
    return d


no_env = factory.routes_status(env_of())
check("Google Cloud console" in factory.publish_blocker(
    draft("youtube"), no_env),
    "youtube unconfigured names the Google console step")
check("LinkedIn developer app" in factory.publish_blocker(
    draft("linkedin"), no_env),
    "linkedin unconfigured names the app creation step")

configured = factory.routes_status(FULL_ENV)
check("connect your YouTube account first" in factory.publish_blocker(
    draft("youtube"), configured),
    "youtube configured, not connected: connect first")
check("connect your LinkedIn account first" in factory.publish_blocker(
    draft("linkedin"), configured),
    "linkedin configured, not connected: connect first")
check(configured["platforms"]["youtube"]["status"] == "not_connected"
      and configured["platforms"]["linkedin"]["status"]
      == "not_connected",
      "connection views read not_connected when configured")

connected = factory.routes_status(FULL_ENV, {
    "youtube": {"sealed": sealed, "account": "My Channel"},
    "linkedin": {"sealed": sealed, "account": "Jane Pro"}})
check(factory.publish_blocker(draft("youtube"), connected) == "",
      "youtube connected: no blocker")
check(factory.publish_blocker(draft("linkedin"), connected) == "",
      "linkedin connected: no blocker")
check(connected["direct"] is True, "direct reads true once connected")
check(connected["platforms"]["youtube"]["account"] == "My Channel",
      "connection view carries the account label")
check("connect your TikTok account first" in
      factory.publish_blocker(draft("tiktok"), connected),
      "tiktok configured, not connected: connect first "
      "(its full matrix sits in the Wave 5 section below)")
check("not approved" in factory.publish_blocker(
    draft("youtube", status="draft"), connected),
    "unapproved draft blocked before any route check")
check("fix the named problems" in factory.publish_blocker(
    draft("youtube", problems=["caption too long"]), connected),
    "a draft with problems is blocked")

# -- YouTube insert payload -----------------------------------------------------

media_video = {"kind": "video", "aspect": "9:16",
               "duration_seconds": 12, "job_id": "j1"}
plan = factory.youtube_insert_plan(
    {"caption": "my caption", "title": "My Title"}, media_video)
check(plan["snippet"]["title"] == "My Title", "insert uses the title")
check(plan["snippet"]["description"] == "my caption",
      "insert uses the caption as the description")
check(plan["status"]["privacyStatus"] == "unlisted",
      "privacy defaults to unlisted")
plan = factory.youtube_insert_plan(
    {"caption": "first line\nrest", "title": "",
     "privacy": "public"}, media_video)
check(plan["status"]["privacyStatus"] == "public",
      "a draft that says public posts public")
check(plan["snippet"]["title"] == "first line",
      "title falls back to the caption's first line")
plan = factory.youtube_insert_plan({"caption": "", "title": ""},
                                   media_video)
check(plan["snippet"]["title"] == "Made with Moonfactory",
      "title falls back to a plain default")

# -- YouTube upload flow over stub HTTP ------------------------------------------

def yt_handler(method, url, kw):
    if url.startswith(social_post.YOUTUBE_UPLOAD_URL):
        return Resp(201, {}, {"Location": "https://upload.example/sess1"})
    if url == "https://upload.example/sess1":
        return Resp(201, {"id": "vid123"})
    raise AssertionError(f"unexpected call {method} {url}")


http = FakeHTTP(yt_handler)
plan = factory.youtube_insert_plan(
    {"caption": "cap", "title": "T"}, media_video)
out = social_post.youtube_upload(http, "tok", plan, b"\\x00\\x01video")
check(out == {"id": "vid123",
              "url": "https://www.youtube.com/watch?v=vid123"},
      "youtube upload returns the id and watch url")
check(http.calls[0][0] == "POST"
      and http.calls[0][2]["params"]["uploadType"] == "resumable",
      "upload opens a resumable session")
sent_plan = json.loads(http.calls[0][2]["data"].decode())
check(sent_plan["status"]["privacyStatus"] == "unlisted",
      "the session body carries the unlisted default")
check(http.calls[1][0] == "PUT"
      and http.calls[1][2]["data"] == b"\\x00\\x01video",
      "the media bytes go to the session url")

# refresh flow
def refresh_handler(method, url, kw):
    check(url == social_post.YOUTUBE_TOKEN_URL, "refresh hits token url")
    check(kw["data"]["grant_type"] == "refresh_token"
          and kw["data"]["refresh_token"] == "ref456",
          "refresh posts the refresh grant")
    return Resp(200, {"access_token": "fresh", "expires_in": 3600})


out = social_post.refresh_google_token(
    FakeHTTP(refresh_handler), "gid", "gsec", "ref456")
check(out["access_token"] == "fresh", "refresh returns the new token")


def refuse_handler(method, url, kw):
    return Resp(403, {"error": {"message": "quota out"}})


try:
    social_post.refresh_google_token(
        FakeHTTP(refuse_handler), "gid", "gsec", "ref456")
    check(False, "a refused refresh must raise")
except social_post.PublishError as exc:
    check("403" in str(exc), "a refused refresh names the answer")

# channel label
def channel_handler(method, url, kw):
    return Resp(200, {"items": [{"snippet": {"title": "My Channel"}}]})


check(social_post.youtube_channel_label(
    FakeHTTP(channel_handler), "tok") == "My Channel",
    "channel label reads the connected channel's title")

# -- LinkedIn payloads ------------------------------------------------------------

urn = factory.linkedin_author_urn("abc123")
check(urn == "urn:li:person:abc123", "author urn from the member id")
reg_video = factory.linkedin_register_body(urn, "video")
check(reg_video["registerUploadRequest"]["recipes"]
      == ["urn:li:digitalmediaRecipe:feedshare-video"],
      "video register uses the video recipe")
check(reg_video["registerUploadRequest"]["owner"] == urn,
      "register owner is the member")
reg_image = factory.linkedin_register_body(urn, "image")
check(reg_image["registerUploadRequest"]["recipes"]
      == ["urn:li:digitalmediaRecipe:feedshare-image"],
      "image register uses the image recipe")
plan_v = factory.linkedin_post_plan(
    {"caption": "vid cap"}, {"kind": "video"}, urn, "ASSET1")
check(plan_v["specificContent"]["com.linkedin.ugc.ShareContent"]
      ["shareMediaCategory"] == "VIDEO", "video plan category")
plan_i = factory.linkedin_post_plan(
    {"caption": "img cap"}, {"kind": "image"}, urn, "ASSET2")
share = plan_i["specificContent"]["com.linkedin.ugc.ShareContent"]
check(share["shareMediaCategory"] == "IMAGE", "image plan category")
check(share["shareCommentary"]["text"] == "img cap",
      "image plan carries the caption")
check(plan_i["author"] == urn
      and plan_i["lifecycleState"] == "PUBLISHED",
      "plan is the member's published post")

# -- LinkedIn publish flow over stub HTTP ------------------------------------------

def li_handler(method, url, kw):
    if url == social_post.LINKEDIN_REGISTER_URL:
        return Resp(200, {"value": {
            "asset": "urn:li:digitalmediaAsset:C5500",
            "uploadMechanism": {
                "com.linkedin.digitalmedia.uploading."
                "MediaUploadHttpRequest": {
                    "uploadUrl": "https://upload.example/li1"}}}})
    if url == "https://upload.example/li1":
        return Resp(201, {})
    if url == social_post.LINKEDIN_POSTS_URL:
        return Resp(201, {"id": "urn:li:share:777"})
    raise AssertionError(f"unexpected call {method} {url}")


for kind, plan_fn in (("image", plan_i), ("video", plan_v)):
    http = FakeHTTP(li_handler)
    register = factory.linkedin_register_body(urn, kind)
    out = social_post.linkedin_publish(
        http, "tok", urn, register, plan_fn, b"bytes-" + kind.encode())
    check(out["id"] == "urn:li:share:777"
          and out["url"].endswith("urn:li:share:777/"),
          f"linkedin {kind} publish returns the post id and url")
    post_body = json.loads(http.calls[2][2]["data"].decode())
    sent_media = (post_body["specificContent"]
                  ["com.linkedin.ugc.ShareContent"]["media"])
    check(sent_media[0]["media"] == "urn:li:digitalmediaAsset:C5500",
          f"linkedin {kind} post carries the registered asset")
    check(http.calls[1][2]["data"] == b"bytes-" + kind.encode(),
          f"linkedin {kind} bytes go to the upload url")

# member identity
def member_handler(method, url, kw):
    return Resp(200, {"sub": "abc123", "name": "Jane Pro"})


member = social_post.linkedin_member(FakeHTTP(member_handler), "tok")
check(member["sub"] == "abc123", "member read returns the member id")

# -- draft-time shape: image to YouTube refused, to LinkedIn fine -----------------

media_image = factory.media_facts({"id": "j9", "lane": "image"})
check(media_image["kind"] == "image", "image job reads as image")
built = factory.build_post_drafts(
    media_image, ["youtube", "linkedin"], caption="look", when=1)
check(len(built["drafts"]) == 1
      and built["drafts"][0]["platform"] == "linkedin",
      "the same image drafts fine to LinkedIn")
check(len(built["refused"]) == 1
      and built["refused"][0]["platform"] == "youtube"
      and "video only" in built["refused"][0]["reason"],
      "the image draft to YouTube is refused plainly at draft time")
built = factory.build_post_drafts(
    media_video, ["youtube"], caption="watch", when=1)
check(len(built["drafts"]) == 1 and not built["refused"],
      "a video drafts fine to YouTube")

# -- X blocker matrix (Wave 2) ----------------------------------------------------

check("X developer console" in factory.publish_blocker(
    draft("x"), no_env),
    "x unconfigured names the console step")
x_blocker = factory.publish_blocker(draft("x"), configured)
check("connect your X account first" in x_blocker
      and "Read and write" in x_blocker,
      "x configured, not connected: connect first, and the "
      "blocker names the Read and write permission step")
check(configured["platforms"]["x"]["status"] == "not_connected",
      "x connection view reads not_connected when configured")
check("$0.015" in configured["platforms"]["x"]["note"]
      and "$0.20" in configured["platforms"]["x"]["note"],
      "x platform note carries the pay-per-use prices")
x_connected = factory.routes_status(FULL_ENV, {
    "x": {"sealed": sealed, "account": "@maker"}})
check(factory.publish_blocker(draft("x"), x_connected) == "",
      "x connected: no blocker")
check(x_connected["platforms"]["x"]["account"] == "@maker",
      "x connection view carries the account label")

# -- X cost note --------------------------------------------------------------------

plain = factory.x_post_cost({"caption": "look at this"})
check(plain["dollars"] == 0.015 and plain["with_url"] is False
      and "$0.015" in plain["note"],
      "a plain X post costs $0.015 and the note says so")
linked = factory.x_post_cost({"caption": "see https://example.com/x"})
check(linked["dollars"] == 0.20 and linked["with_url"] is True
      and "$0.20" in linked["note"]
      and "contains a link" in linked["note"],
      "an X post with a link costs $0.20 and the note says why")
built = factory.build_post_drafts(
    media_video, ["x"], caption="plain caption", when=2)
check(built["drafts"][0].get("cost_note", "").startswith(
    "X charges Moonfactory"),
    "an X draft carries its cost note from draft time")

# -- X tweet payload ------------------------------------------------------------------

plan = factory.x_tweet_plan({"caption": "hello world"}, [])
check(plan == {"text": "hello world"},
      "a text-only tweet plan carries no media block")
plan = factory.x_tweet_plan({"caption": "with pic"}, ["111", "222"])
check(plan["media"] == {"media_ids": ["111", "222"]},
      "the tweet plan attaches the uploaded media ids")
plan = factory.x_tweet_plan({"caption": "y" * 300}, [])
check(len(plan["text"]) == 280, "tweet text caps at 280")

# -- X token exchange and refresh over stub HTTP --------------------------------------

def x_token_handler(method, url, kw):
    check(url == social_post.X_TOKEN_URL, "x token url")
    check(kw.get("auth") == ("xid", "xsec"),
          "x token call carries the app credentials as Basic auth")
    if kw["data"]["grant_type"] == "authorization_code":
        check(kw["data"]["code_verifier"] == "verifier-1",
              "the code exchange sends the PKCE verifier")
        return Resp(200, {"access_token": "x-access",
                          "refresh_token": "x-refresh",
                          "expires_in": 7200})
    check(kw["data"]["grant_type"] == "refresh_token"
          and kw["data"]["refresh_token"] == "x-refresh",
          "the refresh posts the refresh grant")
    return Resp(200, {"access_token": "x-fresh",
                      "refresh_token": "x-refresh-2",
                      "expires_in": 7200})


out = social_post.exchange_x_code(
    FakeHTTP(x_token_handler), "xid", "xsec", "code-1",
    "https://moonfactory.app/api/factory/connect/x/callback",
    "verifier-1")
check(out["access_token"] == "x-access"
      and out["refresh_token"] == "x-refresh",
      "the code exchange returns access and refresh tokens")
out = social_post.refresh_x_token(
    FakeHTTP(x_token_handler), "xid", "xsec", "x-refresh")
check(out["refresh_token"] == "x-refresh-2",
      "the refresh returns the rotated refresh token")


def x_me_handler(method, url, kw):
    return Resp(200, {"data": {"id": "42", "username": "maker",
                               "name": "Maker One"}})


me = social_post.x_user(FakeHTTP(x_me_handler), "tok")
check(me["username"] == "maker", "x account read returns the user")

# -- X chunked media upload: image and video through one path -------------------------

social_post.X_MEDIA_CHUNK_BYTES = 5


def x_upload_handler(state):
    def handler(method, url, kw):
        check(url == social_post.X_MEDIA_UPLOAD_URL,
              "media calls hit the upload url")
        if method == "GET":
            check(kw["params"]["command"] == "STATUS",
                  "processing polls STATUS")
            return Resp(200, {"media_id_string": "m-1",
                              "processing_info":
                                  {"state": "succeeded"}})
        command = kw["data"]["command"]
        if command == "INIT":
            state["category"] = kw["data"]["media_category"]
            state["type"] = kw["data"]["media_type"]
            state["total"] = kw["data"]["total_bytes"]
            return Resp(202, {"media_id_string": "m-1"})
        if command == "APPEND":
            state.setdefault("segments", []).append(
                (kw["data"]["segment_index"], kw["files"]["media"]))
            return Resp(204, {})
        if command == "FINALIZE":
            if state.get("kind") == "video":
                return Resp(200, {"media_id_string": "m-1",
                                  "processing_info":
                                      {"state": "in_progress"}})
            return Resp(200, {"media_id_string": "m-1"})
        raise AssertionError(f"unexpected command {command}")
    return handler


for kind, ctype, blob in (
        ("image", "image/png", b"\\x89PNG-image-bytes"),
        ("video", "video/mp4", b"\\x00\\x01video-bytes-here")):
    state = {"kind": kind}
    http = FakeHTTP(x_upload_handler(state))
    media_id = social_post.x_media_upload(
        http, "tok", blob, ctype, kind, poll_delay=0)
    check(media_id == "m-1", f"x {kind} upload returns the media id")
    check(state["category"] == ("tweet_video" if kind == "video"
                                else "tweet_image"),
          f"x {kind} INIT uses its media category")
    check(state["type"] == ctype
          and state["total"] == str(len(blob)),
          f"x {kind} INIT declares type and total bytes")
    joined = b"".join(seg for _i, seg in
                      sorted(state["segments"],
                             key=lambda s: int(s[0])))
    check(joined == blob, f"x {kind} APPEND segments rebuild the file")
    check(len(state["segments"]) > 1,
          f"x {kind} upload really chunks")
    if kind == "video":
        check(any(c[0] == "GET" for c in http.calls),
              "x video upload polls STATUS until processed")
    else:
        check(not any(c[0] == "GET" for c in http.calls),
              "x image upload needs no processing poll")

social_post.X_MEDIA_CHUNK_BYTES = 2_000_000


def x_fail_handler(method, url, kw):
    if kw.get("data", {}).get("command") == "INIT":
        return Resp(202, {"media_id_string": "m-9"})
    if kw.get("data", {}).get("command") == "FINALIZE":
        return Resp(200, {"media_id_string": "m-9",
                          "processing_info": {
                              "state": "failed",
                              "error": {"message": "bad media"}}})
    return Resp(204, {})


try:
    social_post.x_media_upload(
        FakeHTTP(x_fail_handler), "tok", b"zz", "video/mp4",
        "video", poll_delay=0)
    check(False, "failed media processing must raise")
except social_post.PublishError as exc:
    check("bad media" in str(exc),
          "failed media processing names X's answer")

# -- X tweet create over stub HTTP ------------------------------------------------------

def x_tweet_handler(method, url, kw):
    check(url == social_post.X_TWEETS_URL, "tweet create url")
    check(kw["json"]["media"] == {"media_ids": ["m-1"]},
          "the tweet carries the media ids")
    return Resp(201, {"data": {"id": "t-555", "text": "hi"}})


out = social_post.x_create_tweet(
    FakeHTTP(x_tweet_handler), "tok",
    factory.x_tweet_plan({"caption": "hi"}, ["m-1"]), "maker")
check(out == {"id": "t-555",
              "url": "https://x.com/maker/status/t-555"},
      "tweet create returns the id and the post url")


def x_refuse_handler(method, url, kw):
    return Resp(403, {"detail": "app is read only"})


try:
    social_post.x_create_tweet(
        FakeHTTP(x_refuse_handler), "tok", {"text": "hi"})
    check(False, "a refused tweet create must raise")
except social_post.PublishError as exc:
    check("403" in str(exc), "a refused tweet names the answer")

# -- Meta bundle blocker matrix (Wave 3) -------------------------------------------

check("Meta app" in factory.publish_blocker(
    draft("instagram"), no_env),
    "instagram unconfigured names the Meta app step")
check("Meta app" in factory.publish_blocker(
    draft("facebook"), no_env),
    "facebook unconfigured names the Meta app step")
check("Threads use case" in factory.publish_blocker(
    draft("threads"), no_env),
    "threads unconfigured names the Threads app step")
for plat, label in (("instagram", "Instagram"),
                    ("facebook", "Facebook"),
                    ("threads", "Threads")):
    check(f"connect your {label} account first" in
          factory.publish_blocker(draft(plat), configured),
          f"{plat} configured, not connected: connect first")
    check(configured["platforms"][plat]["status"]
          == "not_connected",
          f"{plat} view reads not_connected when configured")

meta_payload = {"access_token": "meta-secret-access",
                "expires_at": 9999999999.0,
                "user_id": "ig-1", "username": "maker",
                "account_type": "BUSINESS",
                "pages": [{"id": "pg-1", "name": "Maker Page",
                           "access_token": "page-secret"}]}
meta_sealed = factory.seal_token("session-secret-1",
                                 meta_payload)
check("meta-secret-access" not in meta_sealed
      and "page-secret" not in meta_sealed,
      "sealed Meta record carries no plaintext token, "
      "Page tokens included")
check(factory.open_token("session-secret-1", meta_sealed)
      == meta_payload, "sealed Meta record opens whole")
meta_connected = factory.routes_status(FULL_ENV, {
    "instagram": {"sealed": meta_sealed, "account": "@maker"},
    "facebook": {"sealed": meta_sealed,
                 "account": "Maker Page"},
    "threads": {"sealed": meta_sealed, "account": "@maker"}})
for plat in ("instagram", "facebook", "threads"):
    check(factory.publish_blocker(draft(plat),
                                  meta_connected) == "",
          f"{plat} connected: no blocker")

# A personal Instagram account is refused at connect time:
# the record carries the reason, not a token.
ig_personal = factory.routes_status(FULL_ENV, {
    "instagram": {"account": "@maker", "problem":
                  "Instagram only lets professional accounts "
                  "(Business or Creator) publish through its "
                  "API; this account is a personal account"}})
check(ig_personal["platforms"]["instagram"]["status"]
      == "refused"
      and ig_personal["platforms"]["instagram"]["connected"]
      is False,
      "personal Instagram account reads refused, not connected")
check("professional accounts" in factory.publish_blocker(
    draft("instagram"), ig_personal),
    "personal Instagram publish names the refusal")
fb_nopage = factory.routes_status(FULL_ENV, {
    "facebook": {"account": "", "problem":
                 "the connected Facebook account manages no "
                 "Page. Facebook posting goes to Pages only"}})
check("manages no Page" in factory.publish_blocker(
    draft("facebook"), fb_nopage),
    "a Facebook account with no Page names that at publish")
check("personal profiles" in configured["platforms"]
      ["facebook"]["note"],
      "facebook note says Pages only, no personal profiles")
check("professional accounts" in configured["platforms"]
      ["instagram"]["note"],
      "instagram note names the professional-account rule")
check(factory.META_INSTAGRAM_SCOPES
      == "instagram_basic,instagram_content_publishing,"
         "pages_read_engagement,pages_show_list,"
         "business_management",
      "instagram scopes are the Facebook-Login Graph set "
      "the Instagram app carries")

# Instagram's configured gate: its own app pair is
# primary, the Meta pair is the fallback, a half pair is
# neither.
meta_only = factory.routes_status(env_of(
    META_APP_ID="maid", META_APP_SECRET="masec"))
check(meta_only["platforms"]["instagram"]["status"]
      == "not_connected",
      "instagram configured on the Meta pair fallback")
ig_half = factory.routes_status(env_of(
    INSTAGRAM_APP_ID="igid"))
check(ig_half["platforms"]["instagram"]["status"]
      == "not_configured",
      "instagram not configured on a half Instagram pair")
check("pages_manage_posts" in factory.META_FACEBOOK_SCOPES
      and "pages_show_list" in factory.META_FACEBOOK_SCOPES
      and "pages_read_engagement"
      in factory.META_FACEBOOK_SCOPES,
      "facebook scopes carry the Page publish set")
check(factory.THREADS_SCOPES
      == "threads_basic,threads_content_publish",
      "threads scopes are basic plus content publish")

# -- Meta payload plans --------------------------------------------------------------

ig_img = factory.instagram_container_plan(
    {"caption": "look"}, {"kind": "image"},
    "https://cdn.example/i.png")
check(ig_img == {"image_url": "https://cdn.example/i.png",
                 "caption": "look"},
      "instagram photo container is image_url plus caption")
ig_vid = factory.instagram_container_plan(
    {"caption": "watch"}, {"kind": "video"},
    "https://cdn.example/v.mp4")
check(ig_vid["media_type"] == "REELS"
      and ig_vid["video_url"] == "https://cdn.example/v.mp4",
      "instagram video container is a Reel by video_url")
car = factory.instagram_carousel_plan({"caption": "set"},
                                      ["c1", "c2", "c3"])
check(car["media_type"] == "CAROUSEL"
      and car["children"] == "c1,c2,c3"
      and car["caption"] == "set",
      "carousel parent joins the child container ids")
fb_img = factory.facebook_post_plan({"caption": "look"},
                                    {"kind": "image"})
check(fb_img == {"caption": "look"},
      "facebook photo plan carries the caption")
fb_vid = factory.facebook_post_plan({"caption": "watch"},
                                    {"kind": "video"})
check(fb_vid == {"description": "watch"},
      "facebook video plan carries the description")
th_img = factory.threads_container_plan(
    {"caption": "look"}, {"kind": "image"},
    "https://cdn.example/i.png")
check(th_img == {"media_type": "IMAGE",
                 "image_url": "https://cdn.example/i.png",
                 "text": "look"},
      "threads image container shape")
th_vid = factory.threads_container_plan(
    {"caption": "watch"}, {"kind": "video"},
    "https://cdn.example/v.mp4")
check(th_vid["media_type"] == "VIDEO"
      and th_vid["video_url"] == "https://cdn.example/v.mp4",
      "threads video container shape")
th_txt = factory.threads_container_plan({"caption": "words"},
                                        {"kind": ""})
check(th_txt == {"media_type": "TEXT", "text": "words"},
      "threads text container shape")

# -- Meta token exchanges over stub HTTP ----------------------------------------------

def ig_token_handler(method, url, kw):
    # The Instagram flow rides the Facebook Login exchange
    # on the Instagram app's own credentials, then resolves
    # Pages to their linked Instagram accounts.
    if url == f"{social_post.FB_API}/oauth/access_token":
        if kw["params"].get("grant_type") == "fb_exchange_token":
            check(kw["params"]["client_id"] == "igid",
                  "instagram long exchange uses the "
                  "Instagram app id")
            return Resp(200, {"access_token": "ig-long",
                              "expires_in": 5184000})
        check(kw["params"]["client_id"] == "igid"
              and kw["params"]["code"] == "code-1",
              "instagram code exchange sends the Instagram "
              "app id and the code")
        return Resp(200, {"access_token": "ig-short"})
    if url == f"{social_post.FB_API}/me/accounts":
        check("instagram_business_account"
              in kw["params"]["fields"],
              "instagram page read asks for the linked "
              "Instagram account")
        return Resp(200, {"data": [
            {"id": "pg-0", "name": "No IG Page",
             "access_token": "page-tok-0"},
            {"id": "pg-1", "name": "Maker Page",
             "access_token": "page-tok",
             "instagram_business_account":
                 {"id": "4242", "username": "maker"}}]})
    raise AssertionError(f"unexpected call {method} {url}")


http = FakeHTTP(ig_token_handler)
short = social_post.exchange_facebook_code(
    http, "igid", "igsec", "code-1",
    "https://moonfactory.app/api/factory/connect/instagram/callback")
long = social_post.exchange_facebook_long(
    http, "igid", "igsec", short["access_token"])
links = social_post.instagram_pages(http,
                                    long["access_token"])
check(long["access_token"] == "ig-long"
      and len(links) == 1
      and links[0]["ig_id"] == "4242"
      and links[0]["username"] == "maker"
      and links[0]["page_access_token"] == "page-tok",
      "instagram connect resolves the Page's linked "
      "professional account, skipping Pages without one")


def fb_token_handler(method, url, kw):
    if url == f"{social_post.FB_API}/oauth/access_token":
        if kw["params"].get("grant_type") == "fb_exchange_token":
            return Resp(200, {"access_token": "fb-long",
                              "expires_in": 5184000})
        check(kw["params"]["code"] == "code-2",
              "facebook code exchange sends the code")
        return Resp(200, {"access_token": "fb-short"})
    if url == f"{social_post.FB_API}/me/accounts":
        return Resp(200, {"data": [
            {"id": "pg-1", "name": "Maker Page",
             "access_token": "page-tok"}]})
    raise AssertionError(f"unexpected call {method} {url}")


http = FakeHTTP(fb_token_handler)
short = social_post.exchange_facebook_code(
    http, "maid", "masec", "code-2",
    "https://moonfactory.app/api/factory/connect/facebook/callback")
long = social_post.exchange_facebook_long(
    http, "maid", "masec", short["access_token"])
pages = social_post.facebook_pages(http, long["access_token"])
check(pages[0]["id"] == "pg-1"
      and pages[0]["access_token"] == "page-tok",
      "facebook connect derives the Page tokens")


def th_token_handler(method, url, kw):
    if url == social_post.THREADS_TOKEN_URL:
        check(kw["data"]["client_id"] == "thid",
              "threads exchange uses the Threads app id")
        return Resp(200, {"access_token": "th-short",
                          "user_id": 777})
    if url == social_post.THREADS_LONG_URL:
        check(kw["params"]["grant_type"] == "th_exchange_token",
              "threads long exchange uses th_exchange_token")
        return Resp(200, {"access_token": "th-long",
                          "expires_in": 5184000})
    if url == f"{social_post.THREADS_API}/me":
        return Resp(200, {"id": "777", "username": "maker"})
    raise AssertionError(f"unexpected call {method} {url}")


http = FakeHTTP(th_token_handler)
short = social_post.exchange_threads_code(
    http, "thid", "thsec", "code-3",
    "https://moonfactory.app/api/factory/connect/threads/callback")
long = social_post.exchange_threads_long(
    http, "thsec", short["access_token"])
prof = social_post.threads_profile(http, long["access_token"])
check(long["access_token"] == "th-long"
      and prof["username"] == "maker",
      "threads connect exchanges and reads the account")

# -- Instagram publish flow over stub HTTP ----------------------------------------------

def ig_pub_handler(method, url, kw):
    if url == f"{social_post.FB_API}/ig-1/media":
        return Resp(200, {"id": "cont-1"})
    if url == f"{social_post.FB_API}/cont-1":
        return Resp(200, {"status_code": "FINISHED"})
    if url == f"{social_post.FB_API}/ig-1/media_publish":
        check(kw["data"]["creation_id"] == "cont-1",
              "instagram publish sends the container id")
        return Resp(200, {"id": "media-9"})
    raise AssertionError(f"unexpected call {method} {url}")


http = FakeHTTP(ig_pub_handler)
out = social_post.instagram_publish(
    http, "tok", "ig-1",
    [factory.instagram_container_plan(
        {"caption": "look"}, {"kind": "image"},
        "https://cdn.example/i.png")], "look",
    poll_delay=0)
check(out["id"] == "media-9"
      and "instagram.com/p/media-9" in out["url"],
      "instagram photo publish returns the media id and url")
sent = http.calls[0][2]["data"]
check(sent["image_url"] == "https://cdn.example/i.png"
      and sent["caption"] == "look",
      "instagram photo container carries url and caption")

http = FakeHTTP(ig_pub_handler)
out = social_post.instagram_publish(
    http, "tok", "ig-1",
    [factory.instagram_container_plan(
        {"caption": "watch"}, {"kind": "video"},
        "https://cdn.example/v.mp4")], "watch",
    poll_delay=0)
sent = http.calls[0][2]["data"]
check(sent["media_type"] == "REELS"
      and sent["video_url"] == "https://cdn.example/v.mp4",
      "instagram video container is a Reel")
check(out["id"] == "media-9", "instagram Reel publishes")


def ig_car_handler(method, url, kw):
    if url == f"{social_post.FB_API}/ig-1/media":
        data = kw["data"]
        if data.get("media_type") == "CAROUSEL":
            check(data["children"] == "kid-1,kid-2",
                  "carousel parent names its children")
            return Resp(200, {"id": "cont-car"})
        n = ig_car_handler.n = getattr(ig_car_handler, "n", 0) + 1
        check(data.get("is_carousel_item") is True
              and "caption" not in data,
              "carousel children are items without captions")
        return Resp(200, {"id": f"kid-{n}"})
    if url.endswith("/media_publish"):
        return Resp(200, {"id": "media-car"})
    if method == "GET":
        return Resp(200, {"status_code": "FINISHED"})
    raise AssertionError(f"unexpected call {method} {url}")


http = FakeHTTP(ig_car_handler)
out = social_post.instagram_publish(
    http, "tok", "ig-1",
    [factory.instagram_container_plan(
        {"caption": "set"}, {"kind": "image"},
        "https://cdn.example/1.png"),
     factory.instagram_container_plan(
        {"caption": "set"}, {"kind": "image"},
        "https://cdn.example/2.png")], "set",
    poll_delay=0)
check(out["id"] == "media-car", "instagram carousel publishes")

# -- Facebook publish flow over stub HTTP -------------------------------------------------

def fb_pub_handler(method, url, kw):
    if url == f"{social_post.FB_API}/pg-1/photos":
        check(kw["files"]["source"] == b"img-bytes",
              "facebook photo sends the bytes")
        check(kw["data"]["caption"] == "look"
              and kw["data"]["published"] == "true",
              "facebook photo carries caption and published")
        return Resp(200, {"id": "ph-1", "post_id": "pg-1_ph-1"})
    if url == f"{social_post.FB_API}/pg-1/videos":
        check(kw["files"]["source"] == b"vid-bytes",
              "facebook video sends the bytes")
        check(kw["data"]["description"] == "watch",
              "facebook video carries the description")
        return Resp(201, {"id": "vid-1"})
    raise AssertionError(f"unexpected call {method} {url}")


http = FakeHTTP(fb_pub_handler)
out = social_post.facebook_publish(
    http, "page-tok", "pg-1",
    factory.facebook_post_plan({"caption": "look"},
                               {"kind": "image"}),
    b"img-bytes", "image")
check(out["id"] == "pg-1_ph-1", "facebook photo post id")
out = social_post.facebook_publish(
    http, "page-tok", "pg-1",
    factory.facebook_post_plan({"caption": "watch"},
                               {"kind": "video"}),
    b"vid-bytes", "video")
check(out == {"id": "vid-1",
              "url": "https://www.facebook.com/watch/?v=vid-1"},
      "facebook video post returns the watch url")

# -- Threads publish flow over stub HTTP ----------------------------------------------------

def th_pub_handler(method, url, kw):
    if url == f"{social_post.THREADS_API}/777/threads":
        return Resp(200, {"id": "tc-1"})
    if url == f"{social_post.THREADS_API}/tc-1":
        return Resp(200, {"status": "FINISHED"})
    if url == f"{social_post.THREADS_API}/777/threads_publish":
        check(kw["data"]["creation_id"] == "tc-1",
              "threads publish sends the container id")
        return Resp(200, {"id": "tp-1"})
    if url == f"{social_post.THREADS_API}/tp-1":
        return Resp(200, {"permalink":
                          "https://www.threads.net/@maker/post/ABC"})
    raise AssertionError(f"unexpected call {method} {url}")


for kind, url_file in (("image", "https://cdn.example/i.png"),
                       ("video", "https://cdn.example/v.mp4")):
    http = FakeHTTP(th_pub_handler)
    plan = factory.threads_container_plan(
        {"caption": "hi"}, {"kind": kind}, url_file)
    out = social_post.threads_publish(
        http, "tok", "777", plan, poll_delay=0)
    check(out["id"] == "tp-1"
          and out["url"].endswith("/post/ABC"),
          f"threads {kind} publish returns id and permalink")
    sent = http.calls[0][2]["data"]
    key = "image_url" if kind == "image" else "video_url"
    check(sent[key] == url_file and sent["text"] == "hi",
          f"threads {kind} container carries url and text")


def th_expired_handler(method, url, kw):
    return Resp(400, {"error": {"message": "token expired"}})


try:
    social_post.refresh_threads_token(
        FakeHTTP(th_expired_handler), "old-tok")
    check(False, "an expired threads refresh must raise")
except social_post.PublishError as exc:
    check("400" in str(exc),
          "an expired threads token names the platform answer, "
          "so the caller can prompt the reconnect")

# -- Pinterest blocker matrix (Wave 4) ----------------------------------------------

check("Pinterest app" in factory.publish_blocker(
    draft("pinterest"), no_env),
    "pinterest unconfigured names the Pinterest app step")
check("Trial" in factory.publish_blocker(
    draft("pinterest"), no_env),
    "pinterest unconfigured names Trial then Standard access")
check("connect your Pinterest account first" in
      factory.publish_blocker(draft("pinterest"), configured),
      "pinterest configured, not connected: connect first")
check(configured["platforms"]["pinterest"]["status"]
      == "not_connected",
      "pinterest view reads not_connected when configured")

pin_payload = {"access_token": "pin-secret-access",
               "refresh_token": "pin-secret-refresh",
               "expires_at": 9999999999.0,
               "username": "maker",
               "board_id": "bd-1", "board_name": "Made things",
               "boards": [{"id": "bd-1",
                           "name": "Made things"}]}
pin_sealed = factory.seal_token("session-secret-1",
                                pin_payload)
check("pin-secret-access" not in pin_sealed
      and "pin-secret-refresh" not in pin_sealed,
      "sealed Pinterest record carries no plaintext token")
check(factory.open_token("session-secret-1", pin_sealed)
      == pin_payload, "sealed Pinterest record opens whole")
pin_connected = factory.routes_status(FULL_ENV, {
    "pinterest": {"sealed": pin_sealed, "account": "maker"}})
check(factory.publish_blocker(draft("pinterest"),
                              pin_connected) == "",
      "pinterest connected: no blocker")

# An account with no board is refused at connect time: the
# record carries the reason, not a token, and the note
# names the board rule and the Trial access reality.
pin_noboard = factory.routes_status(FULL_ENV, {
    "pinterest": {"account": "maker", "problem":
                  "the connected Pinterest account has no "
                  "board. A Pin needs a board to land on"}})
check(pin_noboard["platforms"]["pinterest"]["status"]
      == "refused"
      and pin_noboard["platforms"]["pinterest"]["connected"]
      is False,
      "a Pinterest account with no board reads refused, "
      "not connected")
check("no board" in factory.publish_blocker(
    draft("pinterest"), pin_noboard),
    "a Pinterest account with no board names that at publish")
check("board" in configured["platforms"]["pinterest"]["note"]
      and "Trial" in configured["platforms"]["pinterest"]
      ["note"],
      "pinterest note names the board rule and Trial access")
check(factory.PINTEREST_SCOPES
      == "user_accounts:read,boards:read,boards:write,"
         "pins:read,pins:write",
      "pinterest scopes are the v5 profile, boards, and "
      "pins set")

# -- Pinterest payload plans -----------------------------------------------------------

img_plan = factory.pinterest_pin_plan(
    {"caption": "look at this", "title": "Look"},
    {"kind": "image"}, "bd-1",
    factory.pinterest_image_source(
        "https://cdn.example/i.png"))
check(img_plan == {"board_id": "bd-1",
                   "description": "look at this",
                   "title": "Look",
                   "media_source": {
                       "source_type": "image_url",
                       "url": "https://cdn.example/i.png"}},
      "pinterest image Pin plan shape")
vid_plan = factory.pinterest_pin_plan(
    {"caption": "watch this"}, {"kind": "video"}, "bd-1")
check(vid_plan == {"board_id": "bd-1",
                   "description": "watch this",
                   "title": "watch this"},
      "pinterest video Pin plan starts without a media "
      "source and takes its title from the caption")
check(factory.pinterest_video_source(
    "med-1", "https://cdn.example/cover.png")
    == {"source_type": "video_id", "media_id": "med-1",
        "cover_image_url": "https://cdn.example/cover.png"},
    "pinterest video source carries the media id and the "
    "required cover image")

# -- Pinterest token exchange and reads over stub HTTP --------------------------------

def pin_token_handler(method, url, kw):
    if url == social_post.PINTEREST_TOKEN_URL:
        check(kw["auth"] == ("paid", "pasec"),
              "pinterest token exchange uses HTTP Basic on "
              "the app id and secret")
        if kw["data"].get("grant_type") == "refresh_token":
            check(kw["data"]["refresh_token"]
                  == "pin-secret-refresh",
                  "pinterest refresh sends the refresh token")
            return Resp(200, {"access_token": "pin-fresh",
                              "refresh_token": "pin-fresh-r",
                              "expires_in": 2592000})
        check(kw["data"]["grant_type"]
              == "authorization_code"
              and kw["data"]["code"] == "code-9",
              "pinterest code exchange posts the code")
        return Resp(200, {"access_token": "pin-access",
                          "refresh_token": "pin-refresh",
                          "expires_in": 2592000})
    if url == f"{social_post.PINTEREST_API}/user_account":
        check(kw["headers"]["Authorization"]
              == "Bearer pin-access",
              "pinterest account read carries the token")
        return Resp(200, {"username": "maker",
                          "account_type": "business"})
    if url == f"{social_post.PINTEREST_API}/boards":
        return Resp(200, {"items": [
            {"id": "bd-1", "name": "Made things"},
            {"id": "bd-2", "name": "Ideas"}]})
    raise AssertionError(f"unexpected call {method} {url}")


http = FakeHTTP(pin_token_handler)
tokens = social_post.exchange_pinterest_code(
    http, "paid", "pasec", "code-9",
    "https://moonfactory.app/api/factory/connect/pinterest/callback")
prof = social_post.pinterest_user(http,
                                  tokens["access_token"])
boards = social_post.pinterest_boards(http,
                                     tokens["access_token"])
check(prof["username"] == "maker"
      and boards[0]["id"] == "bd-1"
      and len(boards) == 2,
      "pinterest connect exchanges, reads the account, and "
      "reads the boards")
fresh = social_post.refresh_pinterest_token(
    http, "paid", "pasec", "pin-secret-refresh")
check(fresh["access_token"] == "pin-fresh",
      "pinterest refresh returns the fresh token")

# -- Pinterest publish flows over stub HTTP ----------------------------------------------

def pin_img_handler(method, url, kw):
    if url == f"{social_post.PINTEREST_API}/pins":
        check(kw["json"]["media_source"]
              == {"source_type": "image_url",
                  "url": "https://cdn.example/i.png"},
              "image Pin carries the image_url media source")
        check(kw["json"]["board_id"] == "bd-1",
              "image Pin carries the board")
        return Resp(201, {"id": "pin-1"})
    raise AssertionError(f"unexpected call {method} {url}")


out = social_post.pinterest_create_pin(
    FakeHTTP(pin_img_handler), "tok", img_plan)
check(out == {"id": "pin-1",
              "url": "https://www.pinterest.com/pin/pin-1/"},
      "image Pin create returns the id and the Pin url")


def pin_vid_handler(method, url, kw):
    if url == f"{social_post.PINTEREST_API}/media":
        check(kw["json"] == {"media_type": "video"},
              "video Pin registers a video media upload")
        return Resp(201, {"media_id": "med-1",
                          "upload_url":
                              "https://uploads.example/med-1",
                          "upload_parameters": {
                              "key": "videos/med-1.mp4",
                              "x-amz-signature": "sig"}})
    if url == "https://uploads.example/med-1":
        check(kw["files"]["file"] == b"vid-bytes",
              "video media upload sends the bytes as the "
              "file field")
        check(kw["data"]["key"] == "videos/med-1.mp4",
              "video media upload carries the register "
              "parameters")
        return Resp(204, {})
    if url == f"{social_post.PINTEREST_API}/media/med-1":
        return Resp(200, {"status": "succeeded"})
    if url == f"{social_post.PINTEREST_API}/pins":
        src = kw["json"]["media_source"]
        check(src == {"source_type": "video_id",
                      "media_id": "med-1",
                      "cover_image_url":
                          "https://cdn.example/cover.png"},
              "video Pin names the media id and the cover "
              "image")
        return Resp(201, {"id": "pin-2"})
    raise AssertionError(f"unexpected call {method} {url}")


out = social_post.pinterest_publish_video(
    FakeHTTP(pin_vid_handler), "tok", vid_plan, b"vid-bytes",
    "https://cdn.example/cover.png", poll_delay=0)
check(out == {"id": "pin-2",
              "url": "https://www.pinterest.com/pin/pin-2/"},
      "video Pin publishes through the media flow")


def pin_vid_fail_handler(method, url, kw):
    if url == f"{social_post.PINTEREST_API}/media":
        return Resp(201, {"media_id": "med-9",
                          "upload_url":
                              "https://uploads.example/med-9",
                          "upload_parameters": {}})
    if url == "https://uploads.example/med-9":
        return Resp(204, {})
    if url == f"{social_post.PINTEREST_API}/media/med-9":
        return Resp(200, {"status": "failed"})
    raise AssertionError(f"unexpected call {method} {url}")


try:
    social_post.pinterest_publish_video(
        FakeHTTP(pin_vid_fail_handler), "tok", vid_plan,
        b"vid-bytes", "https://cdn.example/cover.png",
        poll_delay=0)
    check(False, "failed media processing must raise")
except social_post.PublishError as exc:
    check("processing failed" in str(exc),
          "failed Pinterest media processing names the "
          "platform answer")

# -- TikTok blocker matrix (Wave 5) -------------------------------------------------

check("TikTok app" in factory.publish_blocker(
    draft("tiktok"), no_env),
    "tiktok unconfigured names the TikTok app step")
check("client key" in factory.publish_blocker(
    draft("tiktok"), no_env),
    "tiktok unconfigured names the client key step")
check("Direct Post audit" in factory.publish_blocker(
    draft("tiktok"), no_env),
    "tiktok unconfigured names the Direct Post audit")
check(configured["platforms"]["tiktok"]["status"]
      == "not_connected",
      "tiktok view reads not_connected when configured")

tt_payload = {"access_token": "tt-secret-access",
              "refresh_token": "tt-secret-refresh",
              "expires_at": 9999999999.0,
              "refresh_expires_at": 9999999999.0,
              "open_id": "tt-open-1",
              "display_name": "Maker One"}
tt_sealed = factory.seal_token("session-secret-1",
                               tt_payload)
check("tt-secret-access" not in tt_sealed
      and "tt-secret-refresh" not in tt_sealed,
      "sealed TikTok record carries no plaintext token")
check(factory.open_token("session-secret-1", tt_sealed)
      == tt_payload, "sealed TikTok record opens whole")
tt_connected = factory.routes_status(FULL_ENV, {
    "tiktok": {"sealed": tt_sealed, "account": "Maker One"}})
check(factory.publish_blocker(draft("tiktok"),
                              tt_connected) == "",
      "tiktok connected: no blocker")
check(tt_connected["platforms"]["tiktok"]["account"]
      == "Maker One",
      "tiktok view carries the account label")
check(factory.TIKTOK_SCOPES
      == "user.info.basic,video.publish,video.upload",
      "tiktok scopes are the profile, Direct Post, and "
      "inbox set")
tt_note = configured["platforms"]["tiktok"]["note"]
check("audit" in tt_note and "private" in tt_note
      and "5 people" in tt_note
      and "verified" in tt_note,
      "tiktok note names the audit limits and the "
      "verified-domain rule for photos")

# -- TikTok privacy choice and chunking ----------------------------------------------

AUDITED = {"privacy_level_options": [
    "PUBLIC_TO_EVERYONE", "MUTUAL_FOLLOW_FRIENDS",
    "FOLLOWER_OF_CREATOR", "SELF_ONLY"],
    "comment_disabled": False, "duet_disabled": False,
    "stitch_disabled": True, "creator_username": "maker"}
UNAUDITED = {"privacy_level_options": ["SELF_ONLY"],
             "comment_disabled": False,
             "duet_disabled": False,
             "stitch_disabled": False}
check(factory.tiktok_privacy_level({}, AUDITED)
      == "PUBLIC_TO_EVERYONE",
      "an audited account with no ask posts public")
check(factory.tiktok_privacy_level(
    {"privacy": "public"}, UNAUDITED) == "SELF_ONLY",
    "an unaudited app lands a public ask on SELF_ONLY, "
    "never faked public")
check(factory.tiktok_privacy_level(
    {"privacy": "private"}, AUDITED) == "SELF_ONLY",
    "a private ask reads SELF_ONLY")
check(factory.tiktok_privacy_level(
    {"privacy": "FOLLOWER_OF_CREATOR"}, AUDITED)
      == "FOLLOWER_OF_CREATOR",
      "a raw TikTok level passes through when offered")
check(factory.tiktok_privacy_level(
    {"privacy": "public"}, {}) == "",
    "no creator options means no honest level")
check(factory.tiktok_chunking(50000123)
      == (50000123, 1),
      "a file under 64 MB rides as one chunk its own "
      "size, as TikTok's docs bless")
check(factory.tiktok_chunking(500001230)
      == (10000000, 50),
      "a large file splits into 10 MB chunks counted by "
      "floor division, TikTok's example arithmetic")
check(factory.tiktok_chunking(1234) == (1234, 1),
      "a small file rides as one chunk its own size")
check(factory.tiktok_chunking(64000000) == (64000000, 1),
      "a file at the 64 MB line still rides as one chunk")
check(factory.tiktok_chunking(64000001)
      == (10000000, 6),
      "one byte past the line splits into chunks")

# -- TikTok payload plans ---------------------------------------------------------------

vid_plan = factory.tiktok_video_plan(
    {"caption": "my clip #fyp", "title": ""}, AUDITED,
    500001230)
check(vid_plan == {
    "post_info": {"title": "my clip #fyp",
                  "privacy_level": "PUBLIC_TO_EVERYONE",
                  "disable_duet": False,
                  "disable_comment": False,
                  "disable_stitch": True,
                  "video_cover_timestamp_ms": 1000},
    "source_info": {"source": "FILE_UPLOAD",
                    "video_size": 500001230,
                    "chunk_size": 10000000,
                    "total_chunk_count": 50}},
    "tiktok video plan shape: caption as title, switches "
    "from creator info, documented chunking")
vid_plan = factory.tiktok_video_plan(
    {"caption": "cap", "title": "Named",
     "privacy": "public"}, UNAUDITED, 100)
check(vid_plan["post_info"]["title"] == "Named"
      and vid_plan["post_info"]["privacy_level"]
      == "SELF_ONLY",
      "a video plan under an unaudited app carries the "
      "draft title and the private level")
ph_plan = factory.tiktok_photo_plan(
    {"caption": "look at this", "title": ""}, AUDITED,
    ["https://cdn.example/i.png"])
check(ph_plan == {
    "post_mode": "DIRECT_POST", "media_type": "PHOTO",
    "post_info": {"title": "look at this",
                  "description": "look at this",
                  "privacy_level": "PUBLIC_TO_EVERYONE",
                  "disable_comment": False},
    "source_info": {"source": "PULL_FROM_URL",
                    "photo_cover_index": 0,
                    "photo_images":
                        ["https://cdn.example/i.png"]}},
    "tiktok photo plan shape: photo mode, title from the "
    "caption's first line, the image link pulled")

# -- TikTok token exchange, refresh, and reads over stub HTTP ----------------------------

def tt_wrap(data):
    return {"data": data,
            "error": {"code": "ok", "message": "",
                      "log_id": "log-1"}}


def tt_token_handler(method, url, kw):
    if url == social_post.TIKTOK_TOKEN_URL:
        check(kw["data"]["client_key"] == "tkkey"
              and kw["data"]["client_secret"] == "tksec",
              "tiktok token calls carry the client key "
              "and secret in the form")
        if kw["data"].get("grant_type") == "refresh_token":
            check(kw["data"]["refresh_token"]
                  == "tt-secret-refresh",
                  "tiktok refresh sends the refresh token")
            return Resp(200, tt_wrap({
                "access_token": "tt-fresh",
                "refresh_token": "tt-fresh-r",
                "expires_in": 86400,
                "refresh_expires_in": 15552000}))
        check(kw["data"]["grant_type"]
              == "authorization_code"
              and kw["data"]["code"] == "code-7"
              and kw["data"]["redirect_uri"].endswith(
                  "/api/factory/connect/tiktok/callback"),
              "tiktok code exchange posts the code and "
              "the callback")
        return Resp(200, tt_wrap({
            "access_token": "tt-access",
            "refresh_token": "tt-refresh",
            "expires_in": 86400,
            "refresh_expires_in": 15552000,
            "open_id": "tt-open-1",
            "scope": "user.info.basic,video.publish,"
                     "video.upload"}))
    if url == social_post.TIKTOK_USER_URL:
        check(kw["headers"]["Authorization"]
              == "Bearer tt-access",
              "tiktok account read carries the token")
        check(kw["params"]["fields"]
              == "open_id,display_name",
              "tiktok account read asks for the basic "
              "profile fields")
        return Resp(200, tt_wrap({"user": {
            "open_id": "tt-open-1",
            "display_name": "Maker One"}}))
    raise AssertionError(f"unexpected call {method} {url}")


http = FakeHTTP(tt_token_handler)
tokens = social_post.exchange_tiktok_code(
    http, "tkkey", "tksec", "code-7",
    "https://moonfactory.app/api/factory/connect/tiktok/callback")
prof = social_post.tiktok_user(http,
                               tokens["access_token"])
check(tokens["open_id"] == "tt-open-1"
      and prof["display_name"] == "Maker One",
      "tiktok connect exchanges and reads the account")
fresh = social_post.refresh_tiktok_token(
    http, "tkkey", "tksec", "tt-secret-refresh")
check(fresh["access_token"] == "tt-fresh"
      and fresh["refresh_token"] == "tt-fresh-r",
      "tiktok refresh returns the fresh token pair")

# -- TikTok publish flows over stub HTTP -------------------------------------------------

CREATOR_OK = {"creator_username": "maker",
              "creator_nickname": "Maker One",
              "privacy_level_options": ["SELF_ONLY"],
              "comment_disabled": False,
              "duet_disabled": False,
              "stitch_disabled": False,
              "max_video_post_duration_sec": 600}


def tt_creator_handler(method, url, kw):
    if url.endswith("/post/publish/creator_info/query/"):
        check(kw["headers"]["Authorization"]
              == "Bearer tt-access",
              "creator info carries the token")
        return Resp(200, tt_wrap(CREATOR_OK))
    raise AssertionError(f"unexpected call {method} {url}")


creator = social_post.tiktok_creator_info(
    FakeHTTP(tt_creator_handler), "tt-access")
check(creator["privacy_level_options"] == ["SELF_ONLY"],
      "creator info returns the account's privacy options")

CHUNKS = []
POLLS = {"n": 0}


def tt_vid_handler(method, url, kw):
    if url.endswith("/post/publish/video/init/"):
        check(kw["json"]["source_info"]["chunk_size"]
              == 10,
              "video init carries the plan chunking")
        return Resp(200, tt_wrap({
            "publish_id": "pub-1",
            "upload_url": "https://upload.example/tt-1"}))
    if url == "https://upload.example/tt-1":
        CHUNKS.append((kw["headers"]["Content-Range"],
                       kw["data"]))
        return Resp(206, {})
    if url.endswith("/post/publish/status/fetch/"):
        check(kw["json"] == {"publish_id": "pub-1"},
              "status fetch carries the publish id")
        POLLS["n"] += 1
        if POLLS["n"] == 1:
            return Resp(200, tt_wrap(
                {"status": "PROCESSING_UPLOAD"}))
        return Resp(200, tt_wrap({
            "status": "PUBLISH_COMPLETE",
            "publicaly_available_post_id": [777001]}))
    raise AssertionError(f"unexpected call {method} {url}")


small_plan = {"post_info": {"title": "clip",
                            "privacy_level": "SELF_ONLY"},
              "source_info": {"source": "FILE_UPLOAD",
                              "video_size": 25,
                              "chunk_size": 10,
                              "total_chunk_count": 2}}
out = social_post.tiktok_publish_video(
    FakeHTTP(tt_vid_handler), "tt-access", small_plan,
    b"v" * 25, username="maker", poll_delay=0)
check(CHUNKS == [("bytes 0-9/25", b"v" * 10),
                 ("bytes 10-24/25", b"v" * 15)],
      "video upload PUTs the chunks in order with their "
      "Content-Range headers, the last carrying the "
      "remainder")
check(out == {"id": "777001",
              "url": "https://www.tiktok.com/@maker/"
                     "video/777001"},
      "video publish polls to PUBLISH_COMPLETE and "
      "returns the public post id and url")
check(POLLS["n"] == 2,
      "the status poll rode through PROCESSING_UPLOAD "
      "before completing")


def tt_vid_fail_handler(method, url, kw):
    if url.endswith("/post/publish/video/init/"):
        return Resp(200, tt_wrap({
            "publish_id": "pub-2",
            "upload_url": "https://upload.example/tt-2"}))
    if url == "https://upload.example/tt-2":
        return Resp(200, {})
    if url.endswith("/post/publish/status/fetch/"):
        return Resp(200, tt_wrap({
            "status": "FAILED",
            "fail_reason": "frame_rate_check_failed"}))
    raise AssertionError(f"unexpected call {method} {url}")


one_plan = {"post_info": {"title": "clip",
                          "privacy_level": "SELF_ONLY"},
            "source_info": {"source": "FILE_UPLOAD",
                            "video_size": 4,
                            "chunk_size": 4,
                            "total_chunk_count": 1}}
try:
    social_post.tiktok_publish_video(
        FakeHTTP(tt_vid_fail_handler), "tt-access",
        one_plan, b"v" * 4, poll_delay=0)
    check(False, "a FAILED publish status must raise")
except social_post.PublishError as exc:
    check("frame_rate_check_failed" in str(exc),
          "a FAILED publish names TikTok's fail reason")


def tt_refuse_handler(method, url, kw):
    # TikTok answers some refusals as HTTP 200 with a
    # non-ok error code; the client must still refuse.
    return Resp(200, {"data": {}, "error": {
        "code": "unaudited_client_can_only_post_to_"
                "private_accounts",
        "message": "Unaudited clients can only post to "
                   "private accounts.",
        "log_id": "log-9"}})


try:
    social_post.tiktok_publish_video(
        FakeHTTP(tt_refuse_handler), "tt-access", one_plan,
        b"v" * 4, poll_delay=0)
    check(False, "a non-ok TikTok error code must raise")
except social_post.PublishError as exc:
    check("unaudited_client_can_only_post_to_private_"
          "accounts" in str(exc),
          "an HTTP 200 refusal still names TikTok's error")


def tt_photo_handler(method, url, kw):
    if url.endswith("/post/publish/content/init/"):
        check(kw["json"]["media_type"] == "PHOTO"
              and kw["json"]["post_mode"] == "DIRECT_POST",
              "photo init carries photo mode and Direct "
              "Post")
        check(kw["json"]["source_info"]["photo_images"]
              == ["https://cdn.example/i.png"],
              "photo init carries the image link to pull")
        return Resp(200, tt_wrap({"publish_id": "pub-3"}))
    if url.endswith("/post/publish/status/fetch/"):
        return Resp(200, tt_wrap(
            {"status": "PUBLISH_COMPLETE"}))
    raise AssertionError(f"unexpected call {method} {url}")


out = social_post.tiktok_publish_photo(
    FakeHTTP(tt_photo_handler), "tt-access", ph_plan,
    poll_delay=0)
check(out == {"id": "pub-3", "url": ""},
      "a private photo post completes with the publish "
      "id and no public link to fake")

# -- app.py wiring pins -------------------------------------------------------------

SRC = (ROOT / "platform" / "app.py").read_text()
for marker in (
        '"https://www.googleapis.com/auth/youtube.upload ',
        '"access_type": "offline"', '"prompt": "consent"',
        '"scope": "openid profile w_member_social"',
        "LINKEDIN_CLIENT_ID", "LINKEDIN_CLIENT_SECRET",
        "factory.seal_token", "factory.open_token",
        "_publish_youtube", "_publish_linkedin",
        "social_post.youtube_upload", "social_post.linkedin_publish",
        "social_post.refresh_google_token",
        '"/api/factory/connect/youtube/start"',
        '"/api/factory/connect/linkedin/start"',
        '"connections": factory.connections_view',
        '"tweet.read tweet.write media.write "',
        '"users.read offline.access"',
        "social_post.exchange_x_code", "social_post.x_user",
        "social_post.refresh_x_token",
        "social_post.x_media_upload", "social_post.x_create_tweet",
        "_publish_x", "factory.x_tweet_plan",
        '"/api/factory/connect/x/start"',
        '"/api/factory/connect/x/callback"',
        '"https://x.com/i/oauth2/authorize',
        "META_APP_ID", "META_APP_SECRET",
        "INSTAGRAM_APP_ID", "INSTAGRAM_APP_SECRET",
        "THREADS_APP_ID", "THREADS_APP_SECRET",
        "_instagram_configured", "_instagram_app",
        "factory.META_INSTAGRAM_SCOPES",
        "factory.META_FACEBOOK_SCOPES",
        "META_FACEBOOK_CONFIG_ID",
        "override_default_response_type",
        "factory.THREADS_SCOPES",
        "social_post.instagram_pages",
        "social_post.instagram_publish",
        "social_post.exchange_facebook_code",
        "social_post.exchange_facebook_long",
        "social_post.facebook_pages",
        "social_post.facebook_publish",
        "social_post.exchange_threads_code",
        "social_post.exchange_threads_long",
        "social_post.refresh_threads_token",
        "social_post.threads_profile",
        "social_post.threads_publish",
        "_publish_instagram", "_publish_facebook",
        "_publish_threads", "_factory_media_url",
        "factory.instagram_container_plan",
        "factory.facebook_post_plan",
        "factory.threads_container_plan",
        '"/api/factory/connect/instagram/start"',
        '"/api/factory/connect/instagram/callback"',
        '"/api/factory/connect/facebook/start"',
        '"/api/factory/connect/facebook/callback"',
        '"/api/factory/connect/threads/start"',
        '"/api/factory/connect/threads/callback"',
        '"https://www.facebook.com/dialog/oauth',
        '"https://www.threads.net/oauth/authorize',
        "PINTEREST_APP_ID", "PINTEREST_APP_SECRET",
        "factory.PINTEREST_SCOPES",
        "social_post.exchange_pinterest_code",
        "social_post.refresh_pinterest_token",
        "social_post.pinterest_user",
        "social_post.pinterest_boards",
        "social_post.pinterest_create_pin",
        "social_post.pinterest_publish_video",
        "_publish_pinterest", "_factory_cover_url",
        "factory.pinterest_pin_plan",
        "factory.pinterest_image_source",
        '"/api/factory/connect/pinterest/start"',
        '"/api/factory/connect/pinterest/callback"',
        '"https://www.pinterest.com/oauth/',
        "TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET",
        "factory.TIKTOK_SCOPES",
        "social_post.exchange_tiktok_code",
        "social_post.refresh_tiktok_token",
        "social_post.tiktok_user",
        "social_post.tiktok_creator_info",
        "social_post.tiktok_publish_video",
        "social_post.tiktok_publish_photo",
        "_publish_tiktok",
        "factory.tiktok_video_plan",
        "factory.tiktok_photo_plan",
        '"/api/factory/connect/tiktok/start"',
        '"/api/factory/connect/tiktok/callback"',
        '"https://www.tiktok.com/v2/auth/authorize'):
    check(marker in SRC, f"app.py carries: {marker}")
SP_SRC = (ROOT / "platform" / "social_post.py").read_text()
check("pinterest_video_source" in SP_SRC
      and "cover_url" in SP_SRC,
      "social_post builds the video Pin source with its "
      "cover image")
check("post/publish/video/init/" in SP_SRC
      and "post/publish/content/init/" in SP_SRC
      and "post/publish/creator_info/query/" in SP_SRC
      and "post/publish/status/fetch/" in SP_SRC,
      "social_post carries the four Content Posting API "
      "endpoints")
# The X sign-in flow stays read-only and untouched.
signin = SRC.split('"/api/auth/x/start"')[1].split(
    '"/api/auth/x/callback"')[0]
check('"scope": "tweet.read users.read"' in signin
      and "tweet.write" not in signin,
      "the X sign-in flow keeps its read-only scope")
PAGE = factory.FACTORY_PAGE
for marker in ("Your accounts", "renderConnections",
               "disconnectPlatform", "Connect", "post_url",
               "['youtube', 'linkedin', 'x', 'instagram', "
               "'facebook', 'threads', 'pinterest', "
               "'tiktok']",
               "cost_note"):
    check(marker in PAGE, f"factory page carries: {marker}")
for banned in ("Monid", "VideoNest", "Instagram Reels",
               "YouTube Shorts"):
    check(banned not in PAGE, f"factory page never says: {banned}")

if failures:
    print(f"FAIL {len(failures)}")
    for failure in failures:
        print(" -", failure)
    sys.exit(1)
print("PASS check_social_posting")
