"""Direct social posting clients (Wave 1, 2026-12-30:
YouTube uploads and LinkedIn member posts; Wave 2 adds X
posts with chunked media upload; Wave 3 adds the Meta
bundle: Instagram, Facebook Pages, and Threads; Wave 4
adds Pinterest Pins on the Pinterest API v5; Wave 5 adds
TikTok Direct Post video and photo posts on the Content
Posting API), the live HTTP half of the video factory's
distribution.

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


# -- Meta bundle (Wave 3) -----------------------------------------------------
#
# One Meta app carries three connect flows. Instagram
# rides the Instagram API with Instagram Login
# (graph.instagram.com): the user signs in with Instagram
# itself, no Facebook Page is forced into the flow, and
# only professional accounts (Business or Creator) can
# publish. Facebook rides Facebook Login (graph.facebook
# .com) and publishes to the user's Pages with Page
# tokens derived from the user token; personal-profile
# publishing is not something the API offers. Threads
# rides its own login (graph.threads.net) on the Threads
# app credentials Meta issues inside the same Meta app.
# Instagram and Threads fetch media by public URL;
# Facebook takes the bytes. Long-lived grants: Instagram
# and Threads tokens refresh in place; a Facebook user
# token that runs out needs a fresh connect.

IG_TOKEN_URL = "https://api.instagram.com/oauth/access_token"
IG_API = "https://graph.instagram.com"
FB_API = "https://graph.facebook.com"
THREADS_API = "https://graph.threads.net/v1.0"
THREADS_TOKEN_URL = "https://graph.threads.net/oauth/access_token"
THREADS_LONG_URL = "https://graph.threads.net/access_token"
THREADS_REFRESH_URL = ("https://graph.threads.net/"
                       "refresh_access_token")


def exchange_instagram_code(http, app_id: str,
                            app_secret: str, code: str,
                            redirect_uri: str) -> dict:
    """The Instagram Login flow's code exchange (short
    lived token plus the Instagram user id)."""
    resp = http.post(IG_TOKEN_URL, data={
        "client_id": app_id,
        "client_secret": app_secret,
        "grant_type": "authorization_code",
        "redirect_uri": redirect_uri,
        "code": code,
    }, timeout=30)
    if resp.status_code != 200:
        raise _fail("Instagram token exchange", resp)
    return resp.json()


def exchange_instagram_long(http, app_secret: str,
                            short_token: str) -> dict:
    """Trade the short Instagram token for the long-lived
    one (about 60 days, refreshable)."""
    resp = http.get(f"{IG_API}/access_token", params={
        "grant_type": "ig_exchange_token",
        "client_secret": app_secret,
        "access_token": short_token,
    }, timeout=30)
    if resp.status_code != 200:
        raise _fail("Instagram long token exchange", resp)
    return resp.json()


def refresh_instagram_token(http, access_token: str) -> dict:
    """Refresh a long-lived Instagram token in place."""
    resp = http.get(f"{IG_API}/refresh_access_token", params={
        "grant_type": "ig_refresh_token",
        "access_token": access_token,
    }, timeout=30)
    if resp.status_code != 200:
        raise _fail("Instagram token refresh", resp)
    return resp.json()


def instagram_profile(http, access_token: str) -> dict:
    """The connected Instagram account: user_id, username,
    and account_type (PERSONAL, BUSINESS, or CREATOR)."""
    resp = http.get(f"{IG_API}/me", params={
        "fields": "user_id,username,account_type",
        "access_token": access_token,
    }, timeout=30)
    if resp.status_code != 200:
        raise _fail("Instagram account read", resp)
    return resp.json()


def _meta_container_ready(http, base: str, container_id: str,
                          access_token: str, label: str,
                          poll_delay: float,
                          max_polls: int) -> None:
    """Poll one container until it reads FINISHED (the
    Instagram and Threads shape); an ERROR status or a
    timeout is a plain refusal naming the platform."""
    polls = 0
    while True:
        resp = http.get(f"{base}/{container_id}", params={
            "fields": "status_code,status",
            "access_token": access_token,
        }, timeout=30)
        if resp.status_code != 200:
            raise _fail(f"{label} container status", resp)
        body = resp.json() or {}
        status = str(body.get("status_code")
                     or body.get("status") or "")
        if status == "FINISHED":
            return
        if status in ("ERROR", "EXPIRED"):
            raise PublishError(
                f"{label} container ended {status}: "
                + json.dumps(body.get("error_message")
                             or body)[:300])
        polls += 1
        if polls > max_polls:
            raise PublishError(
                f"{label} container did not finish in time")
        if poll_delay:
            time.sleep(poll_delay)


def instagram_publish(http, access_token: str, ig_id: str,
                      plans: list, caption: str,
                      poll_delay: float = 2.0,
                      max_polls: int = 30) -> dict:
    """Publish one Instagram post from one or more
    container plans (factory.instagram_container_plan):
    one plan is a photo or a Reel through its own
    container; several plans become child containers
    under a CAROUSEL parent. Every container is polled
    to FINISHED before publish. Returns {"id", "url"}."""
    import factory as _factory

    if len(plans) > 1:
        child_ids = []
        for item_plan in plans:
            plan = {**item_plan, "is_carousel_item": True}
            plan.pop("caption", None)
            resp = http.post(f"{IG_API}/{ig_id}/media",
                             data={**plan,
                                   "access_token": access_token},
                             timeout=60)
            if resp.status_code not in (200, 201):
                raise _fail("Instagram carousel child", resp)
            child_id = str((resp.json() or {}).get("id") or "")
            if not child_id:
                raise PublishError(
                    "Instagram carousel child answered "
                    "without a container id")
            _meta_container_ready(http, IG_API, child_id,
                                  access_token, "Instagram",
                                  poll_delay, max_polls)
            child_ids.append(child_id)
        plan = _factory.instagram_carousel_plan(
            {"caption": caption}, child_ids)
    else:
        plan = plans[0]
    resp = http.post(f"{IG_API}/{ig_id}/media",
                     data={**plan,
                           "access_token": access_token},
                     timeout=60)
    if resp.status_code not in (200, 201):
        raise _fail("Instagram container create", resp)
    container_id = str((resp.json() or {}).get("id") or "")
    if not container_id:
        raise PublishError("Instagram container create "
                           "answered without a container id")
    _meta_container_ready(http, IG_API, container_id,
                          access_token, "Instagram",
                          poll_delay, max_polls)
    resp = http.post(f"{IG_API}/{ig_id}/media_publish",
                     data={"creation_id": container_id,
                           "access_token": access_token},
                     timeout=60)
    if resp.status_code not in (200, 201):
        raise _fail("Instagram publish", resp)
    media_id = str((resp.json() or {}).get("id") or "")
    if not media_id:
        raise PublishError("Instagram publish answered "
                           "without a media id")
    return {"id": media_id,
            "url": f"https://www.instagram.com/p/{media_id}/"}


def exchange_facebook_code(http, app_id: str,
                           app_secret: str, code: str,
                           redirect_uri: str) -> dict:
    """The Facebook Login flow's code exchange."""
    resp = http.get(f"{FB_API}/oauth/access_token", params={
        "client_id": app_id,
        "client_secret": app_secret,
        "redirect_uri": redirect_uri,
        "code": code,
    }, timeout=30)
    if resp.status_code != 200:
        raise _fail("Facebook token exchange", resp)
    return resp.json()


def exchange_facebook_long(http, app_id: str,
                           app_secret: str,
                           short_token: str) -> dict:
    """Trade the short Facebook user token for the
    long-lived one (about 60 days)."""
    resp = http.get(f"{FB_API}/oauth/access_token", params={
        "grant_type": "fb_exchange_token",
        "client_id": app_id,
        "client_secret": app_secret,
        "fb_exchange_token": short_token,
    }, timeout=30)
    if resp.status_code != 200:
        raise _fail("Facebook long token exchange", resp)
    return resp.json()


def facebook_pages(http, access_token: str) -> list:
    """The Pages this user token can post to, each with
    its own Page access token (derived from the user
    token at read time)."""
    resp = http.get(f"{FB_API}/me/accounts", params={
        "fields": "name,id,access_token",
        "access_token": access_token,
    }, timeout=30)
    if resp.status_code != 200:
        raise _fail("Facebook Page list", resp)
    return (resp.json() or {}).get("data") or []


def facebook_publish(http, page_token: str, page_id: str,
                     plan: dict, media_bytes: bytes,
                     kind: str) -> dict:
    """One Facebook Page post with the file's bytes: a
    photo to /photos, a video to /videos, the plan's
    fields riding along. Returns {"id", "url"}."""
    if kind == "video":
        resp = http.post(f"{FB_API}/{page_id}/videos",
                         data=dict(plan),
                         files={"source": media_bytes},
                         headers={"Authorization":
                                  f"Bearer {page_token}"},
                         timeout=900)
        if resp.status_code not in (200, 201):
            raise _fail("Facebook video post", resp)
        video_id = str((resp.json() or {}).get("id") or "")
        if not video_id:
            raise PublishError("Facebook video post answered "
                               "without a video id")
        return {"id": video_id,
                "url": f"https://www.facebook.com/watch/"
                       f"?v={video_id}"}
    resp = http.post(f"{FB_API}/{page_id}/photos",
                     data={**plan, "published": "true"},
                     files={"source": media_bytes},
                     headers={"Authorization":
                              f"Bearer {page_token}"},
                     timeout=900)
    if resp.status_code not in (200, 201):
        raise _fail("Facebook photo post", resp)
    body = resp.json() or {}
    post_id = str(body.get("post_id") or body.get("id") or "")
    if not post_id:
        raise PublishError("Facebook photo post answered "
                           "without a post id")
    return {"id": post_id,
            "url": f"https://www.facebook.com/{post_id}"}


def exchange_threads_code(http, app_id: str,
                          app_secret: str, code: str,
                          redirect_uri: str) -> dict:
    """The Threads flow's code exchange (short token plus
    the Threads user id), on the Threads app
    credentials."""
    resp = http.post(THREADS_TOKEN_URL, data={
        "client_id": app_id,
        "client_secret": app_secret,
        "grant_type": "authorization_code",
        "redirect_uri": redirect_uri,
        "code": code,
    }, timeout=30)
    if resp.status_code != 200:
        raise _fail("Threads token exchange", resp)
    return resp.json()


def exchange_threads_long(http, app_secret: str,
                          short_token: str) -> dict:
    """Trade the short Threads token for the long-lived
    one (about 60 days, refreshable)."""
    resp = http.get(THREADS_LONG_URL, params={
        "grant_type": "th_exchange_token",
        "client_secret": app_secret,
        "access_token": short_token,
    }, timeout=30)
    if resp.status_code != 200:
        raise _fail("Threads long token exchange", resp)
    return resp.json()


def refresh_threads_token(http, access_token: str) -> dict:
    """Refresh a long-lived Threads token in place; an
    expired-past-refresh token answers with an error and
    the caller names the reconnect."""
    resp = http.get(THREADS_REFRESH_URL, params={
        "grant_type": "th_refresh_token",
        "access_token": access_token,
    }, timeout=30)
    if resp.status_code != 200:
        raise _fail("Threads token refresh", resp)
    return resp.json()


def threads_profile(http, access_token: str) -> dict:
    """The connected Threads account: id and username, for
    the sealed record and the account label."""
    resp = http.get(f"{THREADS_API}/me", params={
        "fields": "id,username,name",
        "access_token": access_token,
    }, timeout=30)
    if resp.status_code != 200:
        raise _fail("Threads account read", resp)
    return resp.json()


def threads_publish(http, access_token: str, user_id: str,
                    plan: dict, poll_delay: float = 2.0,
                    max_polls: int = 30) -> dict:
    """Publish one Threads post: create the container,
    poll it to FINISHED, publish it, then read the new
    post's permalink. Returns {"id", "url"}."""
    resp = http.post(f"{THREADS_API}/{user_id}/threads",
                     data={**plan,
                           "access_token": access_token},
                     timeout=60)
    if resp.status_code not in (200, 201):
        raise _fail("Threads container create", resp)
    container_id = str((resp.json() or {}).get("id") or "")
    if not container_id:
        raise PublishError("Threads container create "
                           "answered without a container id")
    _meta_container_ready(http, THREADS_API, container_id,
                          access_token, "Threads",
                          poll_delay, max_polls)
    resp = http.post(f"{THREADS_API}/{user_id}/threads_publish",
                     data={"creation_id": container_id,
                           "access_token": access_token},
                     timeout=60)
    if resp.status_code not in (200, 201):
        raise _fail("Threads publish", resp)
    post_id = str((resp.json() or {}).get("id") or "")
    if not post_id:
        raise PublishError("Threads publish answered "
                           "without a post id")
    url = ""
    try:
        got = http.get(f"{THREADS_API}/{post_id}", params={
            "fields": "permalink",
            "access_token": access_token,
        }, timeout=30)
        if got.status_code == 200:
            url = str((got.json() or {}).get("permalink")
                      or "")
    except Exception:
        url = ""
    return {"id": post_id, "url": url}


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


# -- Pinterest (Wave 4) -------------------------------------------------------
#
# The Pinterest API v5 on Moonfactory's own Pinterest app
# (app id + secret, HTTP Basic on the token endpoint).
# A Pin needs a board: the connect flow reads the user's
# boards and the publish flow posts to the first one. An
# image Pin names the file's public link and Pinterest
# fetches it. A video Pin rides the media flow instead:
# register the upload, POST the bytes to the returned
# upload URL with its upload parameters, poll the media
# until it reads succeeded, then create the Pin naming
# the media id and a cover image link (Pinterest requires
# a cover for every video Pin). The app starts on Trial
# access, where posting works only for the app owner's
# own linked account; Standard access is Pinterest's
# review, an outside step. Every call here is free.

PINTEREST_TOKEN_URL = ("https://api.pinterest.com/v5/"
                       "oauth/token")
PINTEREST_API = "https://api.pinterest.com/v5"


def exchange_pinterest_code(http, app_id: str,
                            app_secret: str, code: str,
                            redirect_uri: str) -> dict:
    """The Pinterest connect flow's code exchange (HTTP
    Basic on the app id and secret)."""
    resp = http.post(PINTEREST_TOKEN_URL, data={
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect_uri,
    }, auth=(app_id, app_secret), timeout=30)
    if resp.status_code != 200:
        raise _fail("Pinterest token exchange", resp)
    return resp.json()


def refresh_pinterest_token(http, app_id: str,
                            app_secret: str,
                            refresh_token: str) -> dict:
    """Trade a stored Pinterest refresh token for a fresh
    access token (the response carries the new refresh
    token as well)."""
    resp = http.post(PINTEREST_TOKEN_URL, data={
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
    }, auth=(app_id, app_secret), timeout=30)
    if resp.status_code != 200:
        raise _fail("Pinterest token refresh", resp)
    return resp.json()


def pinterest_user(http, access_token: str) -> dict:
    """The connected Pinterest account (username and
    account type), for the sealed record and the account
    label."""
    resp = http.get(f"{PINTEREST_API}/user_account", headers={
        "Authorization": f"Bearer {access_token}"}, timeout=30)
    if resp.status_code != 200:
        raise _fail("Pinterest account read", resp)
    return resp.json()


def pinterest_boards(http, access_token: str) -> list:
    """The connected account's boards (id and name each):
    a Pin needs a board, so connect and publish both read
    this list."""
    resp = http.get(f"{PINTEREST_API}/boards", params={
        "page_size": 50,
    }, headers={"Authorization": f"Bearer {access_token}"},
        timeout=30)
    if resp.status_code != 200:
        raise _fail("Pinterest board list", resp)
    return (resp.json() or {}).get("items") or []


def pinterest_create_pin(http, access_token: str,
                         plan: dict) -> dict:
    """Create one Pin from factory.pinterest_pin_plan.
    Returns {"id", "url"} for the stored draft."""
    resp = http.post(f"{PINTEREST_API}/pins", headers={
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
    }, json=plan, timeout=60)
    if resp.status_code not in (200, 201):
        raise _fail("Pinterest Pin create", resp)
    pin_id = str((resp.json() or {}).get("id") or "")
    if not pin_id:
        raise PublishError("Pinterest Pin create answered "
                           "without a Pin id")
    return {"id": pin_id,
            "url": f"https://www.pinterest.com/pin/{pin_id}/"}


def pinterest_publish_video(http, access_token: str,
                            plan: dict, media_bytes: bytes,
                            cover_url: str,
                            poll_delay: float = 2.0,
                            max_polls: int = 30) -> dict:
    """Publish one video Pin: register the media upload,
    POST the bytes to the upload URL with its parameters,
    poll the media until Pinterest reads it succeeded,
    then create the Pin with the video media source (the
    media id plus the cover image link Pinterest
    requires). ``plan`` is factory.pinterest_pin_plan
    without a media source; it is filled in here. Returns
    {"id", "url"}."""
    import factory as _factory

    headers = {"Authorization": f"Bearer {access_token}",
               "Content-Type": "application/json"}
    resp = http.post(f"{PINTEREST_API}/media",
                     headers=headers,
                     json={"media_type": "video"}, timeout=60)
    if resp.status_code not in (200, 201):
        raise _fail("Pinterest media register", resp)
    body = resp.json() or {}
    media_id = str(body.get("media_id") or "")
    upload_url = str(body.get("upload_url") or "")
    upload_params = body.get("upload_parameters") or {}
    if not media_id or not upload_url:
        raise PublishError("Pinterest media register "
                           "answered without a media id or "
                           "upload URL")
    up = http.post(upload_url, data=dict(upload_params),
                   files={"file": media_bytes}, timeout=900)
    if up.status_code not in (200, 201, 204):
        raise _fail("Pinterest media upload", up)
    polls = 0
    while True:
        got = http.get(f"{PINTEREST_API}/media/{media_id}",
                       headers=headers, timeout=30)
        if got.status_code != 200:
            raise _fail("Pinterest media status", got)
        status = str((got.json() or {}).get("status") or "")
        if status == "succeeded":
            break
        if status == "failed":
            raise PublishError(
                "Pinterest media processing failed: "
                + json.dumps(got.json())[:300])
        polls += 1
        if polls > max_polls:
            raise PublishError(
                "Pinterest media did not finish in time")
        if poll_delay:
            time.sleep(poll_delay)
    plan = dict(plan)
    plan["media_source"] = _factory.pinterest_video_source(
        media_id, cover_url)
    return pinterest_create_pin(http, access_token, plan)


# -- TikTok (Wave 5) ----------------------------------------------------------
#
# The Content Posting API on Moonfactory's own TikTok app
# (client key + client secret; Login Kit is the connect).
# Direct Post runs in four steps per TikTok's docs: query
# creator info (required before every post; it returns the
# privacy levels this account may use, and an unaudited
# app's posts are restricted to private viewing by
# TikTok itself), initialize the post, transfer the file
# when there is one, then poll the publish status until
# PUBLISH_COMPLETE or FAILED. A video initializes on the
# video init endpoint with a FILE_UPLOAD source and rides
# chunked PUTs to the returned upload URL; a photo post
# initializes on the content init endpoint in photo mode
# and TikTok pulls the image from its public link (no
# bytes move). TikTok wraps every answer in a data object
# plus an error object whose code reads "ok" on success,
# sometimes under an HTTP 200, so the checks below read
# both. Every call here is free.

TIKTOK_TOKEN_URL = ("https://open.tiktokapis.com/v2/"
                    "oauth/token/")
TIKTOK_API = "https://open.tiktokapis.com/v2"
TIKTOK_USER_URL = ("https://open.tiktokapis.com/v2/"
                   "user/info/")


def _tiktok_data(step: str, resp) -> dict:
    """One TikTok answer's data object, or a PublishError
    naming the step and TikTok's own error: TikTok answers
    some refusals as HTTP 200 with a non-ok error code, so
    both are read."""
    try:
        body = resp.json() or {}
    except Exception:
        body = {}
    error = body.get("error") or {}
    code = str(error.get("code") or "")
    if resp.status_code != 200 or (code and code != "ok"):
        detail = json.dumps(error)[:300] if error else (
            getattr(resp, "text", "") or "")[:300]
        raise PublishError(
            f"{step} answered {resp.status_code}: {detail}")
    return body.get("data") or {}


def _tiktok_headers(access_token: str) -> dict:
    return {"Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json; charset=UTF-8"}


def exchange_tiktok_code(http, client_key: str,
                         client_secret: str, code: str,
                         redirect_uri: str) -> dict:
    """The TikTok connect flow's code exchange (the app
    credentials ride the form; TikTok names the id the
    client key). Returns the token data: access token,
    refresh token, both lifetimes, the open id, and the
    granted scope."""
    resp = http.post(TIKTOK_TOKEN_URL, data={
        "client_key": client_key,
        "client_secret": client_secret,
        "code": code,
        "grant_type": "authorization_code",
        "redirect_uri": redirect_uri,
    }, headers={"Content-Type":
                "application/x-www-form-urlencoded"},
        timeout=30)
    return _tiktok_data("TikTok token exchange", resp)


def refresh_tiktok_token(http, client_key: str,
                         client_secret: str,
                         refresh_token: str) -> dict:
    """Trade a stored TikTok refresh token for a fresh
    access token (the response carries a new refresh
    token as well; refresh tokens live 180 days)."""
    resp = http.post(TIKTOK_TOKEN_URL, data={
        "client_key": client_key,
        "client_secret": client_secret,
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
    }, headers={"Content-Type":
                "application/x-www-form-urlencoded"},
        timeout=30)
    return _tiktok_data("TikTok token refresh", resp)


def tiktok_user(http, access_token: str) -> dict:
    """The connected TikTok account's open id and display
    name (the user.info.basic fields), for the sealed
    record and the account label."""
    resp = http.get(TIKTOK_USER_URL, params={
        "fields": "open_id,display_name",
    }, headers={"Authorization": f"Bearer {access_token}"},
        timeout=30)
    data = _tiktok_data("TikTok account read", resp)
    return data.get("user") or {}


def tiktok_creator_info(http, access_token: str) -> dict:
    """The creator info Direct Post requires before
    every post: the account's name, the privacy levels
    it may use right now, its interaction switches, and
    its maximum video duration."""
    resp = http.post(
        f"{TIKTOK_API}/post/publish/creator_info/query/",
        headers=_tiktok_headers(access_token), data=b"{}",
        timeout=30)
    return _tiktok_data("TikTok creator info", resp)


def _tiktok_poll_status(http, access_token: str,
                        publish_id: str,
                        poll_delay: float,
                        max_polls: int) -> dict:
    """Poll one publish until TikTok reads it
    PUBLISH_COMPLETE (the final status data rides back)
    or FAILED (a plain refusal naming TikTok's fail
    reason)."""
    polls = 0
    while True:
        resp = http.post(
            f"{TIKTOK_API}/post/publish/status/fetch/",
            headers=_tiktok_headers(access_token),
            json={"publish_id": publish_id}, timeout=30)
        data = _tiktok_data("TikTok publish status", resp)
        status = str(data.get("status") or "")
        if status == "PUBLISH_COMPLETE":
            return data
        if status == "FAILED":
            raise PublishError(
                "TikTok publishing failed: "
                + str(data.get("fail_reason") or "unknown"))
        polls += 1
        if polls > max_polls:
            raise PublishError(
                "TikTok publishing did not finish in time")
        if poll_delay:
            time.sleep(poll_delay)


def _tiktok_result(publish_id: str, status_data: dict,
                   username: str = "") -> dict:
    """The stored draft's result: the public post id when
    TikTok hands one back (its status answer spells the
    field publicaly_available_post_id; a private post has
    none, and then the publish id is the record and there
    is no public link to show)."""
    post_ids = status_data.get(
        "publicaly_available_post_id") or []
    post_id = str(post_ids[0]) if post_ids else ""
    if post_id and username:
        return {"id": post_id,
                "url": f"https://www.tiktok.com/"
                       f"@{username}/video/{post_id}"}
    return {"id": post_id or publish_id, "url": ""}


def tiktok_publish_video(http, access_token: str,
                         plan: dict, media_bytes: bytes,
                         content_type: str = "video/mp4",
                         username: str = "",
                         poll_delay: float = 2.0,
                         max_polls: int = 60) -> dict:
    """Publish one video by Direct Post: initialize from
    factory.tiktok_video_plan, PUT the file to the
    returned upload URL in the plan's chunks (each with
    its Content-Range; the upload URL lives one hour),
    then poll the publish status to its end. Returns
    {"id", "url"} for the stored draft."""
    resp = http.post(
        f"{TIKTOK_API}/post/publish/video/init/",
        headers=_tiktok_headers(access_token), json=plan,
        timeout=60)
    data = _tiktok_data("TikTok video init", resp)
    publish_id = str(data.get("publish_id") or "")
    upload_url = str(data.get("upload_url") or "")
    if not publish_id or not upload_url:
        raise PublishError("TikTok video init answered "
                           "without a publish id or "
                           "upload URL")
    source = (plan or {}).get("source_info") or {}
    chunk_size = int(source.get("chunk_size")
                     or len(media_bytes))
    chunk_count = int(source.get("total_chunk_count") or 1)
    total = len(media_bytes)
    for index in range(chunk_count):
        start = index * chunk_size
        end = total - 1 if index == chunk_count - 1 \
            else start + chunk_size - 1
        chunk = media_bytes[start:end + 1]
        put = http.put(upload_url, headers={
            "Content-Type": content_type,
            "Content-Length": str(len(chunk)),
            "Content-Range": f"bytes {start}-{end}/{total}",
        }, data=chunk, timeout=900)
        if put.status_code not in (200, 201, 206):
            raise _fail("TikTok video upload", put)
    status = _tiktok_poll_status(http, access_token,
                                 publish_id, poll_delay,
                                 max_polls)
    return _tiktok_result(publish_id, status, username)


def tiktok_publish_photo(http, access_token: str,
                         plan: dict, username: str = "",
                         poll_delay: float = 2.0,
                         max_polls: int = 60) -> dict:
    """Publish one photo post by Direct Post: initialize
    from factory.tiktok_photo_plan on the content init
    endpoint (TikTok pulls the image from its public
    link itself; no bytes move), then poll the publish
    status to its end. Returns {"id", "url"}."""
    resp = http.post(
        f"{TIKTOK_API}/post/publish/content/init/",
        headers=_tiktok_headers(access_token), json=plan,
        timeout=60)
    data = _tiktok_data("TikTok photo init", resp)
    publish_id = str(data.get("publish_id") or "")
    if not publish_id:
        raise PublishError("TikTok photo init answered "
                           "without a publish id")
    status = _tiktok_poll_status(http, access_token,
                                 publish_id, poll_delay,
                                 max_polls)
    return _tiktok_result(publish_id, status, username)
