"""Local checks for the PhotoStudioGen-shaped sign-in dialog
and the Google social sign-in behind it (Jack, 2026-11-25).

Rules pinned here:
- The dialog carries the design Jack pointed at: the
  header's brand lockup centered over the heading (the
  moon mark beside the Moonfactory wordmark, header
  colors; the lone mark in a tile was replaced on Jack's
  order, 2026-12-22), a bold Create your account
  heading, an Already have an account? Sign in toggle line
  that swaps the dialog between create and sign in modes, a
  Continue with Google pill, an OR hairline divider, a
  Continue with email pill that opens the email form, a Need
  help? mailto, and a by-continuing line naming the Terms,
  Privacy Policy, and Acceptable Use Policy with links.
  (The decorative shield line was deleted in the text trim,
  Jack, 2026-12-04; this file pins its absence.)
- A provider button never ships dead: every provider row
  and the divider start hidden,
  and the studio shows a row only when /api/config reports
  the deployment carries that provider's credentials. (The
  X and Telegram rows were added later the same day on
  Jack's order to proceed: neither flow can supply a
  verified email, so their accounts are keyed by the
  provider's user id instead. Their wiring is pinned in
  check_x_telegram_auth.py; this file keeps the dialog and
  the Google flow.)
- The email form is the same form as before, folded: the
  acceptance checkbox lives in create mode only, sign in
  mode hides it and the Create account button, and both
  buttons keep their original handlers (pinned elsewhere).
- The Google flow is the standard authorization code flow:
  the start route 404s unconfigured, state is a server-side
  one-time nonce, the callback spends the state before the
  token exchange, only a Google-verified email resolves an
  account, a new account mirrors sign-up's record with the
  acceptance stamped and logged, an existing unverified
  account is verified by the sign-in, a parked creation
  lands on the account, and the session cookie issued is
  the login cookie.

No Modal calls, no network: the wiring is pinned in source
and the dialog in the served HTML.

Run:  modal-venv python scratch/check_oauth_dialog.py
"""
import ast
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))

import app  # noqa: E402

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)
    return cond


SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)
HTML = app.APP_HTML


def func_src(name):
    for node in ast.walk(TREE):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and node.name == name:
            return ast.get_source_segment(SRC, node) or ""
    return ""


# -- the dialog carries the design ------------------------------
auth = HTML.split('<div id="auth"', 1)[1].split(
    '<div id="adult-gate"', 1)[0]
check('class="auth-tile"' not in auth,
      "the lone mark in a tile is gone from the dialog "
      "(header lockup, Jack, 2026-12-22)")
check('class="logo auth-logo"' not in auth
      and '<span class="auth-brand">' in auth
      and "M23.3 8A16 16 0 1 0 32.6 37.5" in auth
      and "<span>Moon<em>factory</em></span>" in auth,
      "the word Moonfactory inside the dialog heading "
      "wears the header treatment: the moon mark beside "
      "it and Moon / factory split in the header's "
      "colors, with no lockup line above the heading")
check('<h2 id="auth-heading">Create your account</h2>' in auth,
      "the dialog opens on the Create your account heading")
check('<span id="auth-toggle-text">Already have an account?</span>'
      in auth and 'id="auth-mode-link">Sign in</a>' in auth,
      "the toggle line offers Sign in under the heading")
check('id="auth-google" href="/api/auth/google/start"' in auth
      and "Continue with Google" in auth,
      "the Google pill points at the OAuth start route")
check('id="auth-or"' in auth and "<span>OR</span>" in auth,
      "the OR hairline divider is present")
check('id="auth-email-toggle"' in auth
      and "Continue with email" in auth,
      "the email path opens from its own pill")
check('id="auth-x" href="/api/auth/x/start" style="display:none"'
      in auth and "Continue with X" in auth,
      "the X row exists under the Google row and starts hidden")
check('id="auth-telegram" style="display:none"' in auth
      and 'id="auth-telegram-slot"' in auth,
      "the Telegram row exists under the X row and starts "
      "hidden (the widget renders into its slot)")
check('<a href="mailto:help@moonfactory.app">Need help?</a>' in auth,
      "Need help? mails the Moonfactory help address")
check("Secure passwordless authentication" not in auth
      and 'id="auth-secure"' not in auth,
      "the shield line is deleted (text trim, 2026-12-04)")
check("By continuing, you agree to our" in auth,
      "the by-continuing line is present")
for href in ("/terms", "/privacy", "/acceptable-use"):
    check(f'href="{href}" target="_blank" rel="noopener"' in auth,
          f"the dialog links {href} in a new tab")

# -- nothing renders that cannot answer --------------------------
for el in ("auth-oauth", "auth-or"):
    check(f'id="{el}" style="display:none"' in auth,
          f"{el} starts hidden until config proves the provider")
check('id="auth-email-form" style="display:none"' in auth,
      "the email form starts folded behind its pill")
check('id="login" style="width:100%;display:none"' in auth
      and 'id="signup" style="width:100%"' in auth,
      "the dialog opens in create mode: Create account shows, "
      "Sign in waits for the toggle")

# -- the mode toggle and provider wiring in the studio script ----
modes = SRC.split("let authMode = 'create';", 1)[1].split(
    "// File payloads are the one thing", 1)[0]
check("create ? 'Create your account' : 'Sign in'" in modes,
      "the toggle swaps the heading wording")
check("'Already have an account?' : 'New to Moonfactory?'"
      in modes, "the toggle swaps its own line")
check("$('auth-accept-row').style.display = create ? '' : 'none'"
      in modes, "the acceptance box belongs to create mode only")
check("$('signup').style.display = create ? '' : 'none'" in modes
      and "$('login').style.display = create ? 'none' : ''" in modes,
      "each mode shows exactly its own submit button")
check("function openEmailForm()" in modes
      and "$('auth-email-toggle').onclick" in modes,
      "the email pill opens the folded form")
check("api('/api/auth/park'" in modes
      and "pending_create: serializePending(pendingCreate)" in modes,
      "the Google click parks the built creation first")
check("window.location.href = href;" in modes,
      "the Google click then follows the start route")
check("const providers = (cfg && cfg.oauth_providers) || {};"
      in modes and "const google = !!providers.google;" in modes,
      "provider visibility reads /api/config, not a guess")
check("applyOAuthProviders(); buildCatalog();" in SRC,
      "the studio applies provider visibility when config lands")
check("get('oauth') === 'error'" in modes,
      "a failed social sign in reopens the dialog with the reason")

# -- /api/config reports only what the deployment carries --------
check('"google": _google_oauth_configured(),' in SRC
      and '"x": _x_oauth_configured(),' in SRC
      and '"telegram": _telegram_configured(),' in SRC,
      "/api/config reports each provider's credential state")
helper = func_src("_google_oauth_configured")
check('os.environ.get("GOOGLE_OAUTH_CLIENT_ID")' in helper
      and 'os.environ.get("GOOGLE_OAUTH_CLIENT_SECRET")' in helper,
      "configured means both Google credentials are present")

# -- the park endpoint -------------------------------------------
park = func_src("oauth_park")
check("_clean_pending_create(body.get(\"pending_create\"))" in park,
      "the park stores a cleaned pending creation")
check('_rate_limited("oauth-park", ip, 5)' in park,
      "the park endpoint is rate limited like sign-up")
check('meta[f"oauth-park:{park_id}"]' in park,
      "the park lives server side under its own id")

# -- the start route ----------------------------------------------
start = func_src("google_oauth_start")
check("if not _google_oauth_configured():" in start
      and "status_code=404" in start,
      "the start route 404s when no credentials are carried")
check('meta[f"oauth-state:{state}"]' in start,
      "the state is a server-side nonce, not a signed guess")
check("https://accounts.google.com/o/oauth2/v2/auth" in start,
      "the start route sends the browser to Google")
check("/api/auth/google/callback" in start
      and '"scope": "openid email profile"' in start,
      "the authorize request names the callback and scopes")

# -- the callback --------------------------------------------------
cb = func_src("google_oauth_callback")
check('url="/?oauth=error"' in cb,
      "every failure lands back on the studio with the reason")
spend = cb.find('{"park": "", "expires": 0}')
exchange = cb.find("https://oauth2.googleapis.com/token")
check(-1 < spend < exchange,
      "the state is spent before the token exchange runs")
check("https://openidconnect.googleapis.com/v1/userinfo" in cb,
      "the identity comes from Google's userinfo")
check('info.get("email_verified") is not True' in cb,
      "an unverified Google email resolves nothing")
check('users.get(f"email:{email}")' in cb,
      "accounts resolve by the verified email")
check('"auth_provider": "google"' in cb and '"pw": ""' in cb,
      "a provider account carries no password")
check('"verified": True' in cb,
      "a provider-created account starts verified")
check('"terms_accepted_at": _now()' in cb
      and '"legal_version": LEGAL_VERSION' in cb,
      "a provider-created account stamps the acceptance")
check("record_acceptance(user, ACCEPTANCE_SIGNUP_LEGAL,"
      in cb and "legal_version=LEGAL_VERSION)" in cb,
      "a provider-created account joins the acceptance log")
check('user["verified"] = True' in cb,
      "an existing unverified account is verified by the "
      "sign-in")
check("_land_parked_create(user, record, request)" in cb,
      "the parked creation lands on the account")
land = func_src("_land_parked_create")
check('user["pending_create"] = pending' in land
      and '"needs_confirm"' in land
      and "mf_park_bind" in land,
      "the landing is browser-bound and lands flagged "
      "needs_confirm (security fix, 2026-11-27)")
check('resp.set_cookie(\n            "mf_session", '
      '_make_session(user["id"],' in cb
      and "max_age=7 * 24 * 3600, httponly=True, samesite=\"lax\""
      in cb,
      "the callback issues the login session cookie")

if failures:
    print("FAIL check_oauth_dialog")
    for f in failures:
        print(" -", f)
    sys.exit(1)
print("PASS check_oauth_dialog")
