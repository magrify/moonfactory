"""Direct social posting clients (Wave 1, 2026-12-30:
YouTube uploads and LinkedIn member posts; Wave 2 adds X
posts with chunked media upload), the live HTTP half of
the video factory's distribution.

factory.py shapes the status, the blockers, and the exact
payloads; this module performs the calls. It takes an
``http`` object with the requests surface (post / put / get
returning objects with status_code, json(), and headers),
so app.py passes the real requests module and the checks
pass a recording stub: no call in here is ever made outside
a caller that decided to publish, and the checks make none
for real. YouTube and LinkedIn calls are free; X calls are
pay-per-use on Moonfactory's X developer account, which is
why nothing in here runs outside an approved publish.

Errors raise PublishError with the platform's own answer in
the message, so the queue can name exactly what refused.
"""

import json
import time

YOUTUBE_TOKEN_URL = "https://oauth2.googleapis.com/token"
YOUTUBE_UPLOAD_URL = ("https://www.googleapis.com/upload/"
                      "youtube/v3/videos")
YOUTUBE_CHANNELS_URL = "https://www.googleapis.com/youtube/v3/channels"

LINKEDIN_TOKEN_URL = "https://www.linkedin.com/oauth/v2/accessToken"
LINKEDIN_USERINFO_URL = "https://api.linkedin.com/v2/userinfo"
LINKEDIN_REGISTER_URL = ("https://api.linkedin.com/v2/assets"
                         "?action=registerUpload")
LINKEDIN_POSTS_URL = "https://api.linkedin.com/v2/ugcPosts"

X_TOKEN_URL = "https://api.x.com/2/oauth2/token"
X_ME_URL = "https://api.x.com/2/users/me"
X_TWEETS_URL = "https://api.x.com/2/tweets"
X_MEDIA_UPLOAD_URL = "https://api.x.com/2/media/upload"
X_MEDIA_CHUNK_BYTES = 2_000_000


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


# -- X (Wave 2) ---------------------------------------------------------------
#
# The posting connect is Moonfactory's own X app asking for
# the write scopes on its own flow; the read-only sign-in
# flow in app.py is a different grant and stays untouched.
# Media rides X's chunked upload (INIT / APPEND / FINALIZE,
# then STATUS until processing finishes): images and video
# go through the same path, only the media category and
# type differ, and the returned media id attaches to the
# tweet. Every call here bills Moonfactory's X developer
# account under X's pay-per-use pricing when it runs for
# real; the checks run it against a stub only.

def exchange_x_code(http, client_id: str, client_secret: str,
                    code: str, redirect_uri: str,
                    code_verifier: str) -> dict:
    """The X posting connect flow's code exchange (OAuth 2.0
    with PKCE, confidential client: HTTP Basic on the app
    credentials, the verifier in the form)."""
    resp = http.post(X_TOKEN_URL, data={
        "code": code,
        "grant_type": "authorization_code",
        "redirect_uri": redirect_uri,
        "code_verifier": code_verifier,
    }, auth=(client_id, client_secret), timeout=30)
    if resp.status_code != 200:
        raise _fail("X token exchange", resp)
    return resp.json()


def refresh_x_token(http, client_id: str, client_secret: str,
                    refresh_token: str) -> dict:
    """Trade a stored X refresh token (the offline.access
    grant) for a fresh access token. X rotates the refresh
    token: the response carries the new one."""
    resp = http.post(X_TOKEN_URL, data={
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
    }, auth=(client_id, client_secret), timeout=30)
    if resp.status_code != 200:
        raise _fail("X token refresh", resp)
    return resp.json()


def x_user(http, access_token: str) -> dict:
    """The connected X account's identity (id, username,
    name), for the sealed record and the account label."""
    resp = http.get(X_ME_URL, headers={
        "Authorization": f"Bearer {access_token}"}, timeout=30)
    if resp.status_code != 200:
        raise _fail("X account read", resp)
    return (resp.json() or {}).get("data") or {}


def _x_media_id(body: dict):
    body = body or {}
    for key in ("media_id_string", "media_id"):
        if body.get(key):
            return str(body[key])
    data = body.get("data") or {}
    if data.get("id"):
        return str(data["id"])
    return ""


def _x_processing_info(body: dict) -> dict:
    body = body or {}
    if body.get("processing_info"):
        return body["processing_info"]
    return (body.get("data") or {}).get("processing_info") or {}


def x_media_upload(http, access_token: str, media_bytes: bytes,
                   content_type: str, kind: str,
                   poll_delay: float = 2.0,
                   max_polls: int = 30) -> str:
    """One chunked media upload: INIT declares the file,
    APPEND sends it in segments, FINALIZE closes it, and
    STATUS is polled while X processes it (video). Images
    and video share this path. Returns the media id string
    the tweet attaches."""
    headers = {"Authorization": f"Bearer {access_token}"}
    category = ("tweet_video" if kind == "video"
                else "tweet_image")
    resp = http.post(X_MEDIA_UPLOAD_URL, headers=headers, data={
        "command": "INIT",
        "total_bytes": str(len(media_bytes)),
        "media_type": content_type,
        "media_category": category,
    }, timeout=60)
    if resp.status_code not in (200, 201, 202):
        raise _fail("X media upload INIT", resp)
    media_id = _x_media_id(resp.json())
    if not media_id:
        raise PublishError("X media upload INIT answered "
                           "without a media id")
    total = len(media_bytes)
    index = 0
    offset = 0
    while offset < total:
        chunk = media_bytes[offset:offset + X_MEDIA_CHUNK_BYTES]
        resp = http.post(X_MEDIA_UPLOAD_URL, headers=headers,
                         data={"command": "APPEND",
                               "media_id": media_id,
                               "segment_index": str(index)},
                         files={"media": chunk}, timeout=300)
        if resp.status_code not in (200, 201, 204):
            raise _fail("X media upload APPEND", resp)
        offset += len(chunk)
        index += 1
    resp = http.post(X_MEDIA_UPLOAD_URL, headers=headers, data={
        "command": "FINALIZE", "media_id": media_id,
    }, timeout=60)
    if resp.status_code not in (200, 201, 202):
        raise _fail("X media upload FINALIZE", resp)
    info = _x_processing_info(resp.json())
    polls = 0
    while info and info.get("state") in ("pending",
                                         "in_progress"):
        if polls >= max_polls:
            raise PublishError(
                "X media processing did not finish in time")
        if poll_delay:
            time.sleep(poll_delay)
        resp = http.get(X_MEDIA_UPLOAD_URL, headers=headers,
                        params={"command": "STATUS",
                                "media_id": media_id},
                        timeout=60)
        if resp.status_code != 200:
            raise _fail("X media upload STATUS", resp)
        info = _x_processing_info(resp.json())
        polls += 1
    if info and info.get("state") == "failed":
        raise PublishError(
            "X media processing failed: "
            + json.dumps(info.get("error") or info)[:300])
    return media_id


def x_create_tweet(http, access_token: str, plan: dict,
                   username: str = "") -> dict:
    """Create one tweet from factory.x_tweet_plan. Returns
    {"id", "url"} for the stored draft."""
    resp = http.post(X_TWEETS_URL, headers={
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
    }, json=plan, timeout=60)
    if resp.status_code not in (200, 201):
        raise _fail("X post create", resp)
    data = (resp.json() or {}).get("data") or {}
    tweet_id = str(data.get("id") or "")
    if not tweet_id:
        raise PublishError("X post create answered without "
                           "a tweet id")
    if username:
        url = f"https://x.com/{username}/status/{tweet_id}"
    else:
        url = f"https://x.com/i/web/status/{tweet_id}"
    return {"id": tweet_id, "url": url}
