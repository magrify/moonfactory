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
and the config, effects, camera preset and gallery feed
payloads. Their cookies are stripped before the origin call.
The pricing payload caches only with no cookie, because a
session can see different prices. Account, job, media,
checkout, webhook and worker traffic never caches. A deploy
is visible within a minute.

Perf round 4 (2026-12-19) gave the config payload a five
minute fresh life, the one exception to the minute above:
the measured load chain showed the config fetch, fired only
after the shell arrives, paying a full origin trip on most
loads because a minute per edge location lapses between
visits. Nothing that charges reads the cached config (quotes
and creates price at the origin), so the bounded cost is a
catalog or rate refresh taking up to five minutes to show at
one location. The shell document deliberately keeps its
minute: it is the app code itself, keyed by path alone with
no deploy cache-buster, and a longer life would strand
visitors on pre-deploy code and mask each deploy's live
check.

Perf round 2 (2026-12-18) added two things. Stale while
revalidate: an aged copy is served on sight for up to an
hour past its fresh life while one background fetch
refreshes it, so a visitor at a quiet edge location never
waits on the origin for a listed surface. And the gallery
thumb and poster signposts cache: the app answers those
paths with a 302 to a presigned storage URL, and the
redirect itself now caches for 900 seconds (the presigned
URL lives 3600), so a tile stops paying an origin trip just
to find its image.

Two zone Cache Rules (set through the API, ruleset phase
http_request_cache_settings) back this up. One gives the
thumb and poster paths a deliberate 900 second edge and
browser life for 200 and 302 responses. The other makes
browsers respect the cache life this Worker declares on the
public surfaces above, instead of the zone's 14400 second
browser default, which an outer-cache hit would otherwise
substitute.

Perf round 3 (2026-12-18) covered the cinematic kit. The
redesign's sky artwork and fonts ride /cinematic/* from the
app and were never listed here, so every phone load paid a
full origin trip for the hero's background. The prefix now
takes the same day-long fresh life plus stale while
revalidate as the icons and lottie files, a third zone rule
gives the paths a 30 day edge life (the kit files are
immutable as shipped; a redesign that changes them ships a
new name or versioned path), and the studio shell preloads
the breakpoint-appropriate sky so the fetch starts while
the page parses.
