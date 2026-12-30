"""Checks for direct social posting, Wave 1 (2026-12-30):
YouTube and LinkedIn connect + publish, all against stubbed
platform HTTP. Covers the sealed per-user token storage
(never plaintext), the token refresh, the publish blocker
matrix, the YouTube insert payload (privacy default
unlisted), the LinkedIn image and video payloads and upload
flow, and the draft-time shape: an image draft to YouTube
is refused plainly (video only, by the platform's nature)
while the same image drafts fine to LinkedIn.

Zero spend, zero network: every HTTP call lands on the
recording stub below. Run:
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
        '"connections": factory.connections_view'):
    check(marker in SRC, f"app.py carries: {marker}")
PAGE = factory.FACTORY_PAGE
for marker in ("Your accounts", "renderConnections",
               "disconnectPlatform", "Connect", "post_url"):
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
