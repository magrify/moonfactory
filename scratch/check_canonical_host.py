"""Local checks for the canonical host rule (Jack, 2026-12-15).

Customers only ever see moonfactory.app. A browser that opened
the raw modal.run deployment address is sent to the same page
on moonfactory.app, /app lands on the root studio, and the
customer API base is moonfactory.app. The Cloudflare proxy
Worker stamps every request it forwards, because Host and
X-Forwarded-Host are the origin host for proxied and direct
traffic alike; stamped traffic is always served, so the
redirect can never loop the proxy. API callbacks, webhooks,
worker calls, health checks, API key traffic, token hosted
media and assets are never pages and never move.

No Modal calls, no network. Run:
  modal-venv python scratch/check_canonical_host.py
"""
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
RAW = "magrify--moonfactory-api.us-east.modal.run"
go = app._canonical_page_redirect

# --- direct raw host pages move to moonfactory.app -------------------
check(go("GET", RAW, "/app", "", False) == "https://moonfactory.app/",
      "the raw /app address lands on the moonfactory.app root")
check(go("GET", RAW, "/", "", False) == "https://moonfactory.app/",
      "the raw root lands on moonfactory.app")
check(go("GET", RAW, "/app", "checkout=success", False)
      == "https://moonfactory.app/?checkout=success",
      "a checkout flag rides the /app redirect to the root")
check(go("GET", RAW, "/pricing", "", False)
      == "https://moonfactory.app/pricing",
      "a raw page keeps its own path")
check(go("GET", RAW, "/help/billing", "x=1", False)
      == "https://moonfactory.app/help/billing?x=1",
      "a help page keeps path and query")
check(go("HEAD", RAW + ":443", "/gallery/", "", False)
      == "https://moonfactory.app/gallery",
      "HEAD, a port and a trailing slash still canonicalize")
for page in ("/terms", "/privacy", "/acceptable-use", "/support",
             "/api-docs", "/help", "/library"):
    check(go("GET", RAW, page, "", False)
          == "https://moonfactory.app" + page,
          f"raw {page} moves to moonfactory.app")

# --- the proxy can never loop -----------------------------------------
for page in ("/", "/app", "/pricing", "/help/billing", "/gallery"):
    check(go("GET", RAW, page, "checkout=success", True) is None,
          f"stamped proxied {page} is served, never redirected")
check(go("GET", "moonfactory.app", "/app", "", False) is None,
      "the public host itself is never redirected by the guard")
check(go("GET", "localhost:8000", "/", "", False) is None,
      "a local host is untouched")

# --- machine traffic never moves --------------------------------------
for method, path in (
        ("GET", "/healthz"),
        ("GET", "/api/config"),
        ("GET", "/api/auth/google/callback"),
        ("GET", "/api/auth/x/callback"),
        ("GET", "/api/verify"),
        ("GET", "/api/auth/password-reset"),
        ("POST", "/api/stripe/webhook"),
        ("POST", "/api/nowpayments/ipn"),
        ("POST", "/api/fal/webhook/job1"),
        ("GET", "/api/worker/comfy/jobs/next"),
        ("POST", "/api/worker/comfy/heartbeat"),
        ("GET", "/api/v1/models"),
        ("POST", "/api/v1/jobs"),
        ("GET", "/api/v1/jobs/job1/file"),
        ("GET", "/hosted/sometoken.mp4"),
        ("HEAD", "/hosted/sometoken.mp4"),
        ("GET", "/gallery/job1/file"),
        ("GET", "/robots.txt"),
        ("GET", "/sitemap.xml"),
        ("GET", "/sw.js"),
        ("GET", "/og-card.png"),
        ("POST", "/"),
        ("POST", "/app"),
        ("GET", "/no-such-page"),
        ("GET", "/help/a/b")):
    check(go(method, RAW, path, "token=secret", False) is None,
          f"{method} {path} answers on the raw host exactly as before")

# --- the guard is wired, and only the guard reads the stamp -----------
check("async def canonical_host_guard" in SRC
      and "_canonical_page_redirect(" in SRC
      and "request.headers.get(_PROXY_STAMP_HEADER)" in SRC,
      "the web app runs the canonical host guard on the proxy stamp")
check(SRC.count("_PROXY_STAMP_HEADER") == 2,
      "the proxy stamp is a routing hint only; no auth decision reads it")

# --- /app is a redirect, returns land on the root ---------------------
studio = SRC.split("def studio(", 1)[1].split("def pricing_page", 1)[0]
check("status_code=301" in studio and "request.url.query" in studio
      and "_shell_page" not in studio,
      "/app 301s to the root with its query kept")
for gone in ('"/app?', "{base}/app?", 'href="/app"',
             '"start_url": "/app"', "caches.match('/app')",
             "location.assign('/app')", "location.replace('/app')"):
    check(gone not in SRC, f"nothing customer facing still points at {gone}")
check(SRC.count('{base}/?checkout=success') == 5
      and SRC.count('{base}/?checkout=cancel') == 5,
      "every checkout return lands on the root")
check('url="/?verified=1"' in SRC and SRC.count('url="/?oauth=error"') == 4,
      "email verify and every OAuth failure lands on the root "
      "(Google, X, the shared OIDC callback, Apple)")
check('"/", "/pricing", "/gallery"' in SRC,
      "the sitemap no longer lists /app")
# Registered callback addresses are untouched.
check('/api/auth/google/callback"' in SRC
      and '/api/auth/x/callback"' in SRC,
      "the registered OAuth callback paths did not move")
# The legacy /app session cookie is still expired on logout.
check("Path=/app" in SRC, "logout still expires the legacy /app cookie")

# --- the customer API base is moonfactory.app -------------------------
check("<pre>https://moonfactory.app</pre>" in SRC
      and "curl -X POST https://moonfactory.app/api/v1/jobs" in SRC,
      "the API docs print moonfactory.app as the base")
check("const text = 'https://moonfactory.app';" in SRC,
      "the studio copy button copies moonfactory.app")
for surface, html in (("studio", app.APP_HTML),
                      ("api docs", app.API_DOCS_HTML)):
    check("modal.run" not in html,
          f"the {surface} never shows the raw deployment address")
# The raw address stays only where machines need it: the token
# hosted media base providers fetch and the GPU worker base.
check(SRC.count("magrify--moonfactory-api.us-east.modal.run") == 1,
      "the raw app address survives only as the hosted media base")

# --- the middleware itself, extracted and driven ----------------------
import ast
import asyncio
from types import SimpleNamespace


def _func_src(name):
    for node in ast.walk(ast.parse(SRC)):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and node.name == name:
            return ast.get_source_segment(SRC, node) or ""
    return ""


class _Redirect:
    def __init__(self, url, status_code=307):
        self.url = url
        self.status_code = status_code


_ns = {"RedirectResponse": _Redirect, "Request": object,
       "_canonical_page_redirect": go,
       "_PROXY_STAMP_HEADER": app._PROXY_STAMP_HEADER}
exec(_func_src("canonical_host_guard"), _ns)


async def _next(request):
    return "served"


def _run(method, path, query="", headers=None):
    req = SimpleNamespace(
        method=method, headers=headers or {"host": RAW},
        url=SimpleNamespace(path=path, query=query))
    return asyncio.new_event_loop().run_until_complete(
        _ns["canonical_host_guard"](req, _next))


_r = _run("GET", "/app", "checkout=success")
check(getattr(_r, "status_code", None) == 301
      and _r.url == "https://moonfactory.app/?checkout=success",
      "the middleware 301s a direct raw /app to the public root")
check(_run("GET", "/app", "", {"host": RAW,
                               "x-moonfactory-proxy": "moonfactory.app"})
      == "served",
      "the middleware serves stamped proxied traffic")
check(_run("POST", "/api/stripe/webhook") == "served"
      and _run("GET", "/healthz") == "served",
      "the middleware serves webhooks and health checks")

if failures:
    print("FAIL")
    for f in failures:
        print(" -", f)
    sys.exit(1)
print("check_canonical_host: all checks pass")
