# Moonfactory app proxy

The Cloudflare Worker in front of moonfactory.app. Routes
`moonfactory.app/*` and `www.moonfactory.app/*` point here.
www 301s to the apex. Everything else, every method and path,
is fetched from the app deployment with the body streamed,
redirects left manual, and an absolute origin redirect
rewritten back to the apex. Authorization and cookies pass
through untouched, so the customer API base is simply
https://moonfactory.app.

The Worker stamps every forwarded request with
`X-Moonfactory-Proxy: moonfactory.app`, overwriting anything
the client sent. Host and X-Forwarded-Host are the origin host
for proxied and direct traffic alike, so the stamp is the only
way the app can tell proxied traffic from a browser that
opened the raw deployment address. The app redirects only
unstamped browser pages on the raw host to moonfactory.app
(see `_canonical_page_redirect` in `platform/app.py`). The
stamp is a routing hint, not a credential. No auth decision
reads it.

## Deploy order

1. Deploy this Worker first. The stamp is harmless to the old
   app build.
2. Then deploy the app build that reads the stamp.

Never the other way around. An app that redirects unstamped
raw host pages, behind a Worker that does not stamp yet, would
redirect every proxied page to itself.

Rollback is the reverse. Roll the app back first. The stamp
can stay.

## Test

`node test-worker.mjs` simulates the Worker locally with the
origin fetch stubbed. No network.

## Edge cache

Public surfaces that are the same for every visitor cache at
the edge for a minute (static files for a day): the studio
shell, library and gallery shells, pricing and info pages,
and the config, effects and camera preset payloads. Their
cookies are stripped before the origin call. The pricing
payload caches only with no cookie, because a session can
see different prices. Account, job, media, checkout, webhook
and worker traffic never caches. A deploy is visible within
a minute.
