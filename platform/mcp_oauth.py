"""OAuth 2.1 authorization server for Moonfactory MCP.

This is deliberately narrow. ChatGPT is the client that needs it,
so client metadata accepts only ChatGPT's HTTPS documents and
callbacks, public clients with PKCE S256, one MCP scope, and tokens
bound to the exact MCP resource. The web app owns sign in and the
account record. This module owns client checks, consent requests,
authorization codes, grants, and opaque tokens in a dict-like
store. Only token digests are stored.

There is no client secret, password grant, implicit grant, client
credentials grant, open registration, or unauthenticated MCP path.
The only fetched document is an allowlisted ChatGPT client document. Access tokens last one hour. Refresh tokens rotate inside a
30 day grant, and refresh reuse revokes that grant.
"""

import base64
import hashlib
import hmac
import json
import re
import secrets
import threading
import time
import urllib.parse
import urllib.request

SCOPE = "moonfactory.mcp"
ACCESS_PREFIX = "mf_mcp_at_"
REFRESH_PREFIX = "mf_mcp_rt_"
CODE_TTL_SECONDS = 5 * 60
CONSENT_TTL_SECONDS = 10 * 60
ACCESS_TTL_SECONDS = 60 * 60
GRANT_TTL_SECONDS = 30 * 24 * 3600

_LOCK = threading.RLock()
_CALLBACK_ID = re.compile(r"[A-Za-z0-9._~-]{1,200}")
_PKCE = re.compile(r"[A-Za-z0-9._~-]{43,128}")


class OAuthError(Exception):
    def __init__(self, error, description, status=400, redirect=None,
                 state=None):
        super().__init__(description)
        self.error = error
        self.description = description
        self.status = status
        self.redirect = redirect
        self.state = state

    def body(self):
        return {"error": self.error,
                "error_description": self.description}


def _now(now=None):
    return float(time.time() if now is None else now)


def _digest(value):
    return hashlib.sha256(str(value).encode()).hexdigest()


def resource_url(base_url):
    return str(base_url).rstrip("/") + "/mcp"


def protected_resource_metadata(base_url):
    base = str(base_url).rstrip("/")
    return {
        "resource": resource_url(base),
        "authorization_servers": [base],
        "scopes_supported": [SCOPE],
        "bearer_methods_supported": ["header"],
        "resource_documentation": base + "/api-docs",
    }


def authorization_server_metadata(base_url):
    base = str(base_url).rstrip("/")
    return {
        "issuer": base,
        "authorization_endpoint": base + "/oauth/mcp/authorize",
        "token_endpoint": base + "/oauth/mcp/token",
        "revocation_endpoint": base + "/oauth/mcp/revoke",
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code",
                                  "refresh_token"],
        "code_challenge_methods_supported": ["S256"],
        "token_endpoint_auth_methods_supported": ["none"],
        "revocation_endpoint_auth_methods_supported": ["none"],
        "scopes_supported": [SCOPE],
        "authorization_response_iss_parameter_supported": True,
        "client_id_metadata_document_supported": True,
    }


def challenge_header(base_url):
    base = str(base_url).rstrip("/")
    return (
        'Bearer resource_metadata="'
        + base + '/.well-known/oauth-protected-resource", '
        + f'scope="{SCOPE}"')


def redirect_allowed(uri):
    """Only ChatGPT's stable and callback specific callbacks."""
    if not isinstance(uri, str) or len(uri) > 500:
        return False
    parsed = urllib.parse.urlparse(uri)
    if parsed.scheme != "https" or parsed.netloc != "chatgpt.com" \
            or parsed.query or parsed.fragment or parsed.username \
            or parsed.password or parsed.port:
        return False
    if parsed.path == "/connector_platform_oauth_redirect":
        return True
    prefix = "/connector/oauth/"
    return parsed.path.startswith(prefix) and bool(
        _CALLBACK_ID.fullmatch(parsed.path[len(prefix):]))


def client_id_allowed(client_id):
    if client_id == "https://chatgpt.com/oauth/client.json":
        return True
    if not isinstance(client_id, str):
        return False
    parsed = urllib.parse.urlparse(client_id)
    parts = parsed.path.split("/")
    return parsed.scheme == "https" and parsed.netloc == "chatgpt.com" \
        and not parsed.query and not parsed.fragment \
        and len(parts) == 4 and parts[1] == "oauth" \
        and bool(_CALLBACK_ID.fullmatch(parts[2])) \
        and parts[3] == "client.json"


def _fetch_client_document(client_id):
    """Fetch one allowlisted document. Redirects refuse."""
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None

    opener = urllib.request.build_opener(NoRedirect)
    request = urllib.request.Request(
        client_id, headers={"Accept": "application/json",
                            "User-Agent": "Moonfactory MCP"})
    with opener.open(request, timeout=5) as response:
        if response.status != 200:
            raise ValueError("client document unavailable")
        raw = response.read(32769)
    if len(raw) > 32768:
        raise ValueError("client document too large")
    return json.loads(raw)


def load_client(store, client_id, fetcher=None, now=None):
    """One validated ChatGPT CIMD client, cached for one hour."""
    if not client_id_allowed(client_id):
        return None
    current = _now(now)
    key = "mcpoauth:client:" + _digest(client_id)
    cached = store.get(key)
    if isinstance(cached, dict) \
            and float(cached.get("cached_until") or 0) > current:
        return cached.get("client")
    try:
        document = (fetcher or _fetch_client_document)(client_id)
    except Exception:
        return None
    if not isinstance(document, dict) \
            or document.get("client_id") != client_id:
        return None
    redirects = document.get("redirect_uris")
    grants = document.get("grant_types") or []
    responses = document.get("response_types") or []
    methods = document.get("token_endpoint_auth_methods_supported")
    if not isinstance(methods, list):
        methods = [document.get("token_endpoint_auth_method")]
    if not isinstance(redirects, list) or not redirects \
            or len(redirects) > 4 \
            or any(not redirect_allowed(uri) for uri in redirects) \
            or "authorization_code" not in grants \
            or "code" not in responses or "none" not in methods:
        return None
    client = {
        "client_id": client_id,
        # Identity comes from the allowlisted host, never a
        # caller supplied display name.
        "client_name": "ChatGPT",
        "redirect_uris": list(dict.fromkeys(redirects)),
        "grant_types": [x for x in grants if x in (
            "authorization_code", "refresh_token")],
        "response_types": ["code"],
        "token_endpoint_auth_method": "none",
        "scope": SCOPE,
    }
    with _LOCK:
        store[key] = {"client": client,
                      "cached_until": current + 3600}
    return client


def validate_authorization(store, params, base_url, fetcher=None):
    """Validate one authorization request before sign in or consent.

    Errors after the client and exact redirect are proven carry the
    redirect, so the web app can answer through ChatGPT with state
    and issuer. An unknown client or unregistered redirect never
    redirects anywhere.
    """
    params = {str(k): str(v) for k, v in (params or {}).items()}
    client = load_client(store, params.get("client_id") or "", fetcher)
    if not client:
        raise OAuthError("invalid_client", "unknown OAuth client")
    redirect = params.get("redirect_uri") or ""
    if redirect not in client.get("redirect_uris", []):
        raise OAuthError("invalid_request",
                         "that callback was not registered")
    state = params.get("state") or ""

    def fail(error, description):
        raise OAuthError(error, description, redirect=redirect,
                         state=state or None)

    if params.get("response_type") != "code":
        fail("unsupported_response_type", "only code is supported")
    if not 1 <= len(state) <= 512:
        fail("invalid_request", "state is required")
    challenge = params.get("code_challenge") or ""
    if params.get("code_challenge_method") != "S256" \
            or not _PKCE.fullmatch(challenge):
        fail("invalid_request", "PKCE S256 is required")
    if params.get("resource") != resource_url(base_url):
        fail("invalid_target", "that resource is not Moonfactory MCP")
    scope = (params.get("scope") or SCOPE).strip()
    if scope != SCOPE:
        fail("invalid_scope", "that scope is not available")
    return {
        "client_id": client["client_id"],
        "client_name": client.get("client_name") or "ChatGPT",
        "redirect_uri": redirect,
        "state": state,
        "code_challenge": challenge,
        "resource": resource_url(base_url),
        "scope": SCOPE,
    }


def authorization_redirect(base_url, redirect, values, state=None):
    query = dict(values)
    if state:
        query["state"] = state
    query["iss"] = str(base_url).rstrip("/")
    return redirect + "?" + urllib.parse.urlencode(query)


def begin_consent(store, user_id, request, browser_bind="", now=None):
    request_id = secrets.token_urlsafe(32)
    record = {
        "user_id": str(user_id),
        "request": dict(request),
        "browser_bind": _digest(browser_bind or ""),
        "expires": _now(now) + CONSENT_TTL_SECONDS,
    }
    with _LOCK:
        store["mcpoauth:consent:" + _digest(request_id)] = record
    return request_id


def _take(store, key):
    record = store.get(key)
    if record is not None:
        try:
            del store[key]
        except KeyError:
            pass
    return record


def finish_consent(store, user_id, request_id, allowed,
                   oauth_epoch="", browser_bind="", now=None):
    """Consume one consent request and return redirect values."""
    current = _now(now)
    with _LOCK:
        record = _take(
            store, "mcpoauth:consent:" + _digest(request_id or ""))
        if not isinstance(record, dict) \
                or record.get("user_id") != str(user_id) \
                or not hmac.compare_digest(
                    str(record.get("browser_bind") or ""),
                    _digest(browser_bind or "")) \
                or float(record.get("expires") or 0) <= current:
            raise OAuthError("invalid_request",
                             "that approval request expired")
        request = record["request"]
        if not allowed:
            return request, {"error": "access_denied",
                             "error_description":
                                 "the account owner declined"}
        grant_id = secrets.token_urlsafe(24)
        grant = {
            "id": grant_id,
            "user_id": str(user_id),
            "client_id": request["client_id"],
            "client_name": request.get("client_name") or "ChatGPT",
            "scope": SCOPE,
            "resource": request["resource"],
            "oauth_epoch": str(oauth_epoch or ""),
            "created_at": current,
            "expires": current + GRANT_TTL_SECONDS,
            "revoked": False,
            "last_used_at": None,
        }
        store["mcpoauth:grant:" + grant_id] = grant
        index_key = "mcpoauth:user:" + str(user_id)
        index = [x for x in (store.get(index_key) or [])
                 if isinstance(x, str)]
        store[index_key] = index + [grant_id]
        # Dead grants leave the index. Live ones never do.
        # Keeping only the newest fifty left older grants
        # working, invisible, and impossible to disconnect.
        _repair_user_index(store, user_id, current,
                           str(oauth_epoch or ""))
        code = secrets.token_urlsafe(32)
        store["mcpoauth:code:" + _digest(code)] = {
            **request,
            "user_id": str(user_id),
            "grant_id": grant_id,
            "expires": current + CODE_TTL_SECONDS,
        }
        return request, {"code": code}


def _grant(store, grant_id, current):
    grant = store.get("mcpoauth:grant:" + str(grant_id or ""))
    if not isinstance(grant, dict) or grant.get("revoked") \
            or float(grant.get("expires") or 0) <= current:
        return None
    return grant


def _live_user_grants(store, user_id, current, oauth_epoch=None):
    """Every live grant one account holds, index or not.

    The old index kept fifty ids, so a grant pushed out of it
    still answered tokens while the account area could not
    see or disconnect it. The grant records themselves are
    the truth. A store that can list keys is read for them,
    and the index still covers a store that cannot.
    """
    ids = [x for x in (store.get(
        "mcpoauth:user:" + str(user_id)) or [])
        if isinstance(x, str)]
    # Only an index at the old cap can have lost a grant.
    # Smaller accounts keep the cheap indexed read.
    keys = []
    if len(ids) >= 50:
        try:
            keys = list(store.keys())
        except Exception:
            keys = []
    prefix = "mcpoauth:grant:"
    ids += [key[len(prefix):] for key in keys
            if isinstance(key, str) and key.startswith(prefix)]
    grants = []
    for grant_id in dict.fromkeys(ids):
        grant = _grant(store, grant_id, current)
        if grant and grant.get("user_id") == str(user_id) \
                and (oauth_epoch is None
                     or str(grant.get("oauth_epoch") or "")
                     == str(oauth_epoch)):
            grants.append(grant)
    return sorted(grants,
                  key=lambda g: float(g.get("created_at") or 0))


def _repair_user_index(store, user_id, current, oauth_epoch=None):
    grants = _live_user_grants(store, user_id, current, oauth_epoch)
    store["mcpoauth:user:" + str(user_id)] = [
        grant["id"] for grant in grants]
    return grants


def _issue_tokens(store, grant, current):
    access = ACCESS_PREFIX + secrets.token_urlsafe(32)
    refresh = REFRESH_PREFIX + secrets.token_urlsafe(32)
    access_expires = min(current + ACCESS_TTL_SECONDS,
                         float(grant["expires"]))
    common = {
        "grant_id": grant["id"],
        "user_id": grant["user_id"],
        "client_id": grant["client_id"],
        "resource": grant["resource"],
        "scope": SCOPE,
    }
    store["mcpoauth:access:" + _digest(access)] = {
        **common, "expires": access_expires}
    store["mcpoauth:refresh:" + _digest(refresh)] = {
        **common, "expires": float(grant["expires"]),
        "status": "live"}
    return {
        "access_token": access,
        "token_type": "Bearer",
        "expires_in": max(1, int(access_expires - current)),
        "refresh_token": refresh,
        "scope": SCOPE,
    }


def _token_client(store, params, base_url):
    if not client_id_allowed(params.get("client_id") or ""):
        raise OAuthError("invalid_client", "unknown OAuth client",
                         status=401)
    client = {"client_id": params["client_id"]}
    if params.get("resource") != resource_url(base_url):
        raise OAuthError("invalid_target",
                         "that resource is not Moonfactory MCP")
    scope = str(params.get("scope") or "").strip()
    if scope and scope != SCOPE:
        raise OAuthError("invalid_scope", "that scope is not available")
    return client


def exchange_code(store, params, base_url, now=None, epoch_for_user=None):
    current = _now(now)
    client = _token_client(store, params, base_url)
    with _LOCK:
        # A presented code is spent even when another fact is wrong.
        # That leaves no replay or verifier guessing path.
        record = _take(
            store, "mcpoauth:code:" + _digest(params.get("code") or ""))
        if not isinstance(record, dict) \
                or float(record.get("expires") or 0) <= current \
                or record.get("client_id") != client["client_id"] \
                or record.get("redirect_uri") != params.get("redirect_uri") \
                or record.get("resource") != resource_url(base_url):
            raise OAuthError("invalid_grant",
                             "that authorization code is not valid")
        verifier = str(params.get("code_verifier") or "")
        if not _PKCE.fullmatch(verifier):
            raise OAuthError("invalid_grant",
                             "that authorization code is not valid")
        challenge = base64.urlsafe_b64encode(
            hashlib.sha256(verifier.encode()).digest()
        ).decode().rstrip("=")
        if not hmac.compare_digest(
                challenge, str(record.get("code_challenge") or "")):
            raise OAuthError("invalid_grant",
                             "that authorization code is not valid")
        grant = _grant(store, record.get("grant_id"), current)
        if not grant or (epoch_for_user is not None and epoch_for_user(
                grant["user_id"]) != grant.get("oauth_epoch")):
            raise OAuthError("invalid_grant",
                             "that authorization code is not valid")
        return _issue_tokens(store, grant, current)


def refresh_tokens(store, params, base_url, now=None, epoch_for_user=None):
    current = _now(now)
    client = _token_client(store, params, base_url)
    token = str(params.get("refresh_token") or "")
    if not token.startswith(REFRESH_PREFIX):
        raise OAuthError("invalid_grant", "that refresh token is not valid")
    key = "mcpoauth:refresh:" + _digest(token)
    with _LOCK:
        record = store.get(key)
        if not isinstance(record, dict) \
                or float(record.get("expires") or 0) <= current \
                or record.get("client_id") != client["client_id"] \
                or record.get("resource") != resource_url(base_url):
            raise OAuthError("invalid_grant",
                             "that refresh token is not valid")
        grant = _grant(store, record.get("grant_id"), current)
        if record.get("status") != "live":
            if grant:
                grant["revoked"] = True
                store["mcpoauth:grant:" + grant["id"]] = grant
            raise OAuthError("invalid_grant",
                             "that refresh token is not valid")
        if not grant or (epoch_for_user is not None and epoch_for_user(
                grant["user_id"]) != grant.get("oauth_epoch")):
            raise OAuthError("invalid_grant",
                             "that refresh token is not valid")
        record["status"] = "used"
        store[key] = record
        return _issue_tokens(store, grant, current)


def resolve_access(store, token, base_url, now=None):
    current = _now(now)
    if not isinstance(token, str) or not token.startswith(ACCESS_PREFIX):
        return None
    with _LOCK:
        record = store.get("mcpoauth:access:" + _digest(token))
        if not isinstance(record, dict) \
                or float(record.get("expires") or 0) <= current \
                or record.get("resource") != resource_url(base_url) \
                or record.get("scope") != SCOPE:
            return None
        grant = _grant(store, record.get("grant_id"), current)
        if not grant or grant.get("user_id") != record.get("user_id") \
                or grant.get("client_id") != record.get("client_id"):
            return None
        if current - float(grant.get("last_used_at") or 0) >= 300:
            grant["last_used_at"] = current
            store["mcpoauth:grant:" + grant["id"]] = grant
        return dict(grant)


def revoke_token(store, params, now=None):
    """RFC 7009 shape for a public client. Unknown tokens still pass."""
    current = _now(now)
    if not client_id_allowed(params.get("client_id") or ""):
        raise OAuthError("invalid_client", "unknown OAuth client",
                         status=401)
    client = {"client_id": params["client_id"]}
    token = str(params.get("token") or "")
    with _LOCK:
        for kind in ("access", "refresh"):
            key = f"mcpoauth:{kind}:" + _digest(token)
            record = store.get(key)
            if isinstance(record, dict) \
                    and record.get("client_id") == client["client_id"]:
                grant = _grant(store, record.get("grant_id"), current)
                if grant:
                    grant["revoked"] = True
                    store["mcpoauth:grant:" + grant["id"]] = grant
                return


def list_connections(store, user_id, now=None, oauth_epoch=None):
    """Live connections only. A grant minted under an older
    account epoch already fails every token check, so listing
    it showed a connection that no longer works."""
    current = _now(now)
    with _LOCK:
        grants = _repair_user_index(store, user_id, current,
                                    oauth_epoch)
    return [{
        "id": grant["id"],
        "client_name": grant.get("client_name") or "ChatGPT",
        "scope": SCOPE,
        "created_at": grant.get("created_at"),
        "last_used_at": grant.get("last_used_at"),
        "expires": grant.get("expires"),
    } for grant in grants]


def revoke_connection(store, user_id, grant_id, now=None):
    with _LOCK:
        grant = _grant(store, grant_id, _now(now))
        if not grant or grant.get("user_id") != str(user_id):
            return False
        grant["revoked"] = True
        store["mcpoauth:grant:" + grant["id"]] = grant
        return True
