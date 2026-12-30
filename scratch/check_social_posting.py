"""Checks for direct social posting, Wave 1 (2026-12-30:
YouTube and LinkedIn) and Wave 2 (X connect + posting with
chunked media upload), all against stubbed platform HTTP.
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
check("per-user account connection" in factory.publish_blocker(
    draft("tiktok"), connected),
    "tiktok (connect not built) names the missing connection")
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
        '"https://x.com/i/oauth2/authorize'):
    check(marker in SRC, f"app.py carries: {marker}")
# The X sign-in flow stays read-only and untouched.
signin = SRC.split('"/api/auth/x/start"')[1].split(
    '"/api/auth/x/callback"')[0]
check('"scope": "tweet.read users.read"' in signin
      and "tweet.write" not in signin,
      "the X sign-in flow keeps its read-only scope")
PAGE = factory.FACTORY_PAGE
for marker in ("Your accounts", "renderConnections",
               "disconnectPlatform", "Connect", "post_url",
               "['youtube', 'linkedin', 'x']", "cost_note"):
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
