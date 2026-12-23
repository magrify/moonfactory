"""Perf round 3 pins (2026-12-18): the cinematic kit
assets must ride the edge, and the studio shell must ask
for the sky early.

Measured live before this fix: every /cinematic/* asset
(the sky artwork and the three kit fonts) paid a full
origin trip on every load, 0.7 to 1.3 seconds time to
first byte warm and several seconds on a cold container,
because rounds 1 and 2 never listed the prefix in the
proxy Worker's edge cache and the zone held the files
only incidentally. These pins keep the three parts of
the fix: the Worker prefix listing, the zone rule is
operational state (verified live, not pinnable here),
and the media-scoped preload pair in the studio shell
head that starts the right sky fetching while the page
parses instead of after its CSS.
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = (ROOT / "platform" / "app.py").read_text()
WORKER = (ROOT / "cloudflare" / "moonfactory-app-proxy"
          / "worker.js").read_text()
FAILURES = []


def check(cond, msg):
    if cond:
        print("ok -", msg)
    else:
        FAILURES.append(msg)
        print("FAIL -", msg)


check('"/cinematic/"' in WORKER
      and "EDGE_CACHE_PREFIXES" in WORKER,
      "the proxy Worker edge-caches the cinematic prefix")
check('<link rel="preload" as="image" href="/cinematic/sky.webp" '
      'media="(min-width:741px)" fetchpriority="high">' in SRC,
      "the shell preloads the wide sky above the phone breakpoint")
check('<link rel="preload" as="image" '
      'href="/cinematic/day-sky-v3.webp" '
      'media="(max-width:740px)" fetchpriority="high">' in SRC,
      "the shell preloads the daytime photo at phone widths "
      "(Jack, 2026-12-22: daytime standard for all mobile "
      "views, under the fresh v3 name so no edge or browser "
      "cache can serve an older photo)")
check(SRC.count('rel="preload" as="image"') == 2,
      "exactly the two sky preloads exist, no more")
check('"Cache-Control":\n                                     '
      '"public, max-age=86400"' in SRC
      or '"public, max-age=86400"' in SRC,
      "the cinematic route still declares its public cache life")

# -- the gallery to studio transition ----------------------
# The trip is a full page load whose boot waited on the
# config fetch before the picker, chips and catalog
# existed. The studio now applies its last config from
# localStorage on sight (under five minutes old) and
# still re-applies the fresh fetch when it lands; the
# gallery page spends its idle time warming the studio
# document and its two gating payloads.
check("localStorage.getItem('mf-config')" in SRC
      and "Date.now() - mfc.t < 300000" in SRC,
      "the studio applies a fresh-enough cached config on sight")
check("localStorage.setItem('mf-config'" in SRC
      and "JSON.stringify({ t: Date.now(), v: c })" in SRC,
      "the config fetch still lands and is cached for next time")
check(SRC.count("catalogCfg = mfc.v") == 1
      and SRC.count("mfOnConfig(); renderCryptoBilling();") == 2,
      "the cached apply runs the same landing sequence as the fetch")
gallery = SRC.split("GALLERY_HTML = (", 1)[1].split(
    "SERVICE_WORKER_JS", 1)[0]
check("l.rel = 'prefetch'; l.href = '/';" in gallery
      and "fetch('/api/config').catch(() => {});" in gallery
      and "fetch('/api/pricing').catch(() => {});" in gallery,
      "the gallery page warms the studio document, config and pricing")
check("requestIdleCallback(warm, { timeout: 3000 })" in gallery,
      "the warm-up runs on idle time, never against the gallery")

if FAILURES:
    print("FAILURES:", len(FAILURES))
    sys.exit(1)
print("check_perf_cinematic_edge: all checks pass")
