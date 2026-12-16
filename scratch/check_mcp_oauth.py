"""Local ChatGPT MCP OAuth 2.1 checks.

No network. A fixture stands in for ChatGPT's client document.
No Modal, generation, deploy, or spend.
"""

import base64
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))
import mcp_oauth  # noqa: E402
import mcp_server  # noqa: E402

failures = []
BASE = "https://moonfactory.app"
CLIENT = "https://chatgpt.com/oauth/client.json"
REDIRECT = "https://chatgpt.com/connector_platform_oauth_redirect"
NOW = 2_000_000.0
VERIFIER = "v" * 64
CHALLENGE = base64.urlsafe_b64encode(
    hashlib.sha256(VERIFIER.encode()).digest()).decode().rstrip("=")


def check(cond, msg):
    if not cond:
        failures.append(msg)


def document(client_id=CLIENT, **changes):
    doc = {
        "client_id": client_id,
        "redirect_uris": [REDIRECT],
        "client_name": "A supplied name is not identity",
        "token_endpoint_auth_method": "private_key_jwt",
        "token_endpoint_auth_methods_supported": [
            "none", "private_key_jwt"],
        "grant_types": [
            "authorization_code", "refresh_token",
            "urn:ietf:params:oauth:grant-type:jwt-bearer"],
        "response_types": ["code"],
    }
    doc.update(changes)
    return doc


def fetcher(client_id):
    return document(client_id)


def params(**changes):
    out = {
        "response_type": "code", "client_id": CLIENT,
        "redirect_uri": REDIRECT, "state": "state-1",
        "code_challenge": CHALLENGE,
        "code_challenge_method": "S256",
        "resource": BASE + "/mcp", "scope": mcp_oauth.SCOPE,
    }
    out.update(changes)
    return out


def refused(fn, msg):
    try:
        fn()
    except mcp_oauth.OAuthError as exc:
        return exc
    failures.append(msg + " was not refused")
    return None


resource = mcp_oauth.protected_resource_metadata(BASE)
server = mcp_oauth.authorization_server_metadata(BASE)
check(resource["resource"] == BASE + "/mcp"
      and resource["authorization_servers"] == [BASE],
      "protected resource metadata drifted")
check(server["issuer"] == BASE
      and server["code_challenge_methods_supported"] == ["S256"]
      and server["client_id_metadata_document_supported"] is True
      and server["authorization_response_iss_parameter_supported"]
      and "registration_endpoint" not in server,
      "authorization metadata drifted")
check('resource_metadata="' in mcp_oauth.challenge_header(BASE),
      "401 challenge lost discovery")
check(all(tool["_meta"]["securitySchemes"] == [
    {"type": "oauth2", "scopes": [mcp_oauth.SCOPE]}]
    for tool in mcp_server.TOOLS), "tool OAuth schemes drifted")

store = {}
request = mcp_oauth.validate_authorization(
    store, params(), BASE, fetcher=fetcher)
check(request["client_name"] == "ChatGPT",
      "supplied client name became identity")
check(mcp_oauth.load_client(
    {}, CLIENT, lambda _x: document(redirect_uris=[
        "https://evil.example/callback"]), NOW) is None,
    "foreign callback accepted")
check(mcp_oauth.load_client(
    {}, "https://evil.example/oauth/client.json", fetcher, NOW) is None,
    "foreign client accepted")
check(mcp_oauth.load_client(
    {}, CLIENT, lambda _x: document(
        token_endpoint_auth_methods_supported=["private_key_jwt"]),
    NOW) is None, "unsupported token auth accepted")
bad = refused(lambda: mcp_oauth.validate_authorization(
    {}, params(redirect_uri="https://chatgpt.com/other"),
    BASE, fetcher=fetcher), "unregistered redirect")
check(bad is not None and bad.redirect is None,
      "unregistered redirect received a redirect")
for changes, label in (
        ({"response_type": "token"}, "implicit flow"),
        ({"code_challenge_method": "plain"}, "plain PKCE"),
        ({"resource": BASE + "/api/v1"}, "wrong resource"),
        ({"scope": "everything"}, "wide scope"),
        ({"state": ""}, "missing state")):
    exc = refused(lambda c=changes: mcp_oauth.validate_authorization(
        {}, params(**c), BASE, fetcher=fetcher), label)
    check(exc is not None and exc.redirect == REDIRECT,
          label + " did not answer through the proven callback")

# Consent is one time, account bound, and browser bound.
request_id = mcp_oauth.begin_consent(
    store, "user1", request, "bind1", now=NOW)
refused(lambda: mcp_oauth.finish_consent(
    store, "user1", request_id, True, "", "wrong", now=NOW),
    "wrong browser consent")
request_id = mcp_oauth.begin_consent(
    store, "user1", request, "bind1", now=NOW)
_request, values = mcp_oauth.finish_consent(
    store, "user1", request_id, True, "epoch1", "bind1", now=NOW)
check(set(values) == {"code"}, "consent did not mint one code")
refused(lambda: mcp_oauth.finish_consent(
    store, "user1", request_id, True, "epoch1", "bind1", now=NOW),
    "consent replay")
redirect = mcp_oauth.authorization_redirect(
    BASE, REDIRECT, values, "state-1")
check("state=state-1" in redirect
      and "iss=https%3A%2F%2Fmoonfactory.app" in redirect,
      "authorization response lost state or issuer")

token_params = {
    "grant_type": "authorization_code", "client_id": CLIENT,
    "code": values["code"], "redirect_uri": REDIRECT,
    "code_verifier": VERIFIER, "resource": BASE + "/mcp",
}
tokens = mcp_oauth.exchange_code(
    store, token_params, BASE, now=NOW + 1,
    epoch_for_user=lambda _uid: "epoch1")
check(tokens["expires_in"] == 3600
      and tokens["scope"] == mcp_oauth.SCOPE,
      "access token shape drifted")
check(all(tokens[x] not in str(store)
          for x in ("access_token", "refresh_token")),
      "raw token stored")
refused(lambda: mcp_oauth.exchange_code(
    store, token_params, BASE, now=NOW + 2), "code replay")
grant = mcp_oauth.resolve_access(
    store, tokens["access_token"], BASE, now=NOW + 2)
check(grant and grant["user_id"] == "user1"
      and grant["resource"] == BASE + "/mcp",
      "access token did not resolve")
check(mcp_oauth.resolve_access(
    store, tokens["access_token"], "https://other.example",
    now=NOW + 2) is None, "wrong audience accepted")

refresh = {
    "grant_type": "refresh_token", "client_id": CLIENT,
    "refresh_token": tokens["refresh_token"],
    "resource": BASE + "/mcp",
}
rotated = mcp_oauth.refresh_tokens(
    store, refresh, BASE, now=NOW + 3,
    epoch_for_user=lambda _uid: "epoch1")
check(rotated["refresh_token"] != tokens["refresh_token"],
      "refresh did not rotate")
refused(lambda: mcp_oauth.refresh_tokens(
    store, refresh, BASE, now=NOW + 4), "refresh reuse")
check(mcp_oauth.resolve_access(
    store, rotated["access_token"], BASE, now=NOW + 4) is None,
    "refresh reuse did not revoke the grant")

# A wrong verifier burns the code. Password epoch blocks refresh.
store2 = {}
req2 = mcp_oauth.validate_authorization(
    store2, params(), BASE, fetcher=fetcher)
rid = mcp_oauth.begin_consent(store2, "u2", req2, "b", now=NOW)
_r, vals = mcp_oauth.finish_consent(
    store2, "u2", rid, True, "e1", "b", now=NOW)
bad_params = {**token_params, "code": vals["code"],
              "code_verifier": "x" * 64}
refused(lambda: mcp_oauth.exchange_code(
    store2, bad_params, BASE, now=NOW), "wrong verifier")
refused(lambda: mcp_oauth.exchange_code(
    store2, {**bad_params, "code_verifier": VERIFIER}, BASE, now=NOW),
    "burned code retry")

app = (ROOT / "platform" / "app.py").read_text()
for fact in ('"/.well-known/oauth-protected-resource"',
             '"/.well-known/oauth-authorization-server"',
             '"/oauth/mcp/authorize"', '"/oauth/mcp/token"',
             '"/api/me/mcp-connections"', "require_mcp_user",
             "mf_mcp_bind", 'user["oauth_epoch"]'):
    check(fact in app, f"app wiring lost {fact}")
check('"/oauth/mcp/register"' not in app, "open registration returned")

if failures:
    print("FAIL")
    for failure in failures:
        print("-", failure)
    sys.exit(1)
print("PASS check_mcp_oauth")
