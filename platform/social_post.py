"""Direct social posting clients (Wave 1, 2026-12-30):
YouTube uploads and LinkedIn member posts, the live HTTP
half of the video factory's distribution.

factory.py shapes the status, the blockers, and the exact
payloads; this module performs the calls. It takes an
``http`` object with the requests surface (post / put / get
returning objects with status_code, json(), and headers),
so app.py passes the real requests module and the checks
pass a recording stub: no call in here is ever made outside
a caller that decided to publish, and the checks make none
for real. Zero spend by construction: both platforms' APIs
are free to call.

Errors raise PublishError with the platform's own answer in
the message, so the queue can name exactly what refused.
"""

import json

YOUTUBE_TOKEN_URL = "https://oauth2.googleapis.com/token"
YOUTUBE_UPLOAD_URL = ("https://www.googleapis.com/upload/"
                      "youtube/v3/videos")
YOUTUBE_CHANNELS_URL = "https://www.googleapis.com/youtube/v3/channels"

LINKEDIN_TOKEN_URL = "https://www.linkedin.com/oauth/v2/accessToken"
LINKEDIN_USERINFO_URL = "https://api.linkedin.com/v2/userinfo"
LINKEDIN_REGISTER_URL = ("https://api.linkedin.com/v2/assets"
                         "?action=registerUpload")
LINKEDIN_POSTS_URL = "https://api.linkedin.com/v2/ugcPosts"


class PublishError(Exception):
    """A platform refused or failed a publish step; the
    message names the step and the platform's answer."""


def _fail(step: str, resp) -> PublishError:
    detail = ""
    try:
        detail = json.dumps(resp.json())[:300]
    except Exception:
        detail = (getattr(resp, "text", "") or "")[:300]
    return PublishError(
        f"{step} answered {resp.status_code}: {detail}")


def refresh_google_token(http, client_id: str, client_secret: str,
                         refresh_token: str) -> dict:
    """Trade a stored Google refresh token for a fresh
    access token. Returns the token response dict."""
    resp = http.post(YOUTUBE_TOKEN_URL, data={
        "client_id": client_id,
        "client_secret": client_secret,
        "refresh_token": refresh_token,
        "grant_type": "refresh_token",
    }, timeout=30)
    if resp.status_code != 200:
        raise _fail("Google token refresh", resp)
    return resp.json()


def exchange_google_code(http, client_id: str, client_secret: str,
                         code: str, redirect_uri: str) -> dict:
    """The YouTube connect flow's code exchange."""
    resp = http.post(YOUTUBE_TOKEN_URL, data={
        "code": code,
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
    }, timeout=30)
    if resp.status_code != 200:
        raise _fail("Google token exchange", resp)
    return resp.json()


def youtube_channel_label(http, access_token: str) -> str:
    """The connected channel's title, for the account label
    the user sees. "" when the read fails."""
    try:
        resp = http.get(
            YOUTUBE_CHANNELS_URL,
            params={"part": "snippet", "mine": "true"},
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=30)
        if resp.status_code != 200:
            return ""
        items = resp.json().get("items") or []
        if not items:
            return ""
        return str((items[0].get("snippet") or {}).get("title")
                   or "")
    except Exception:
        return ""


def youtube_upload(http, access_token: str, plan: dict,
                   media_bytes: bytes,
                   content_type: str = "video/mp4") -> dict:
    """One resumable videos.insert: open the session with
    the plan body, then PUT the bytes to the session URL.
    Returns {"id", "url"} for the stored draft."""
    resp = http.post(
        YOUTUBE_UPLOAD_URL,
        params={"uploadType": "resumable",
                "part": "snippet,status"},
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json; charset=UTF-8",
            "X-Upload-Content-Type": content_type,
            "X-Upload-Content-Length": str(len(media_bytes)),
        },
        data=json.dumps(plan).encode(),
        timeout=60)
    if resp.status_code not in (200, 201):
        raise _fail("YouTube upload session", resp)
    session_url = (resp.headers or {}).get("Location") or \
        (resp.headers or {}).get("location")
    if not session_url:
        raise PublishError("YouTube upload session answered "
                           "without a session URL")
    put = http.put(session_url, headers={
        "Content-Type": content_type,
        "Content-Length": str(len(media_bytes)),
    }, data=media_bytes, timeout=900)
    if put.status_code not in (200, 201):
        raise _fail("YouTube upload", put)
    video_id = str(put.json().get("id") or "")
    if not video_id:
        raise PublishError("YouTube upload answered without "
                           "a video id")
    return {"id": video_id,
            "url": f"https://www.youtube.com/watch?v={video_id}"}


def exchange_linkedin_code(http, client_id: str,
                           client_secret: str, code: str,
                           redirect_uri: str) -> dict:
    """The LinkedIn connect flow's code exchange."""
    resp = http.post(LINKEDIN_TOKEN_URL, data={
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect_uri,
        "client_id": client_id,
        "client_secret": client_secret,
    }, headers={"Content-Type":
                "application/x-www-form-urlencoded"},
        timeout=30)
    if resp.status_code != 200:
        raise _fail("LinkedIn token exchange", resp)
    return resp.json()


def linkedin_member(http, access_token: str) -> dict:
    """The connected member's identity (OpenID userinfo):
    sub (the member id the author URN is built from) and
    name (the account label)."""
    resp = http.get(LINKEDIN_USERINFO_URL, headers={
        "Authorization": f"Bearer {access_token}"}, timeout=30)
    if resp.status_code != 200:
        raise _fail("LinkedIn member read", resp)
    return resp.json()


def linkedin_publish(http, access_token: str, author_urn: str,
                     register_body: dict, post_plan: dict,
                     media_bytes: bytes) -> dict:
    """One LinkedIn member post with one media item: register
    the upload, PUT the bytes to the upload URL, then create
    the post with the returned asset. ``post_plan`` is
    factory.linkedin_post_plan with a placeholder asset;
    the real asset URN is filled in here. Returns
    {"id", "url"}."""
    headers = {"Authorization": f"Bearer {access_token}",
               "Content-Type": "application/json",
               "X-Restli-Protocol-Version": "2.0.0"}
    resp = http.post(LINKEDIN_REGISTER_URL, headers=headers,
                     data=json.dumps(register_body).encode(),
                     timeout=60)
    if resp.status_code not in (200, 201):
        raise _fail("LinkedIn media register", resp)
    upload = ((resp.json().get("value") or {})
              .get("uploadMechanism") or {})
    mechanism = (upload.get(
        "com.linkedin.digitalmedia.uploading.MediaUploadHttpRequest")
        or {})
    upload_url = mechanism.get("uploadUrl") or ""
    asset = (resp.json().get("value") or {}).get("asset") or ""
    if not upload_url or not asset:
        raise PublishError("LinkedIn media register answered "
                           "without an upload URL or asset")
    put = http.put(upload_url, headers={
        "Authorization": f"Bearer {access_token}",
    }, data=media_bytes, timeout=900)
    if put.status_code not in (200, 201, 204):
        raise _fail("LinkedIn media upload", put)
    plan = json.loads(json.dumps(post_plan))
    media = (plan["specificContent"]
             ["com.linkedin.ugc.ShareContent"]["media"])
    media[0]["media"] = asset
    post = http.post(LINKEDIN_POSTS_URL, headers=headers,
                     data=json.dumps(plan).encode(), timeout=60)
    if post.status_code not in (200, 201):
        raise _fail("LinkedIn post", post)
    post_id = str(post.json().get("id") or "")
    if not post_id:
        raise PublishError("LinkedIn post answered without "
                           "a post id")
    return {"id": post_id,
            "url": f"https://www.linkedin.com/feed/update/{post_id}/"}
