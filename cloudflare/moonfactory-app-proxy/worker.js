const ORIGIN = "https://magrify--moonfactory-api.us-east.modal.run";
const ORIGIN_HOST = "magrify--moonfactory-api.us-east.modal.run";
const APEX = "moonfactory.app";

// Edge cache (2026-12-15). The app is one small container, so
// every uncached page and startup call starts about a second
// late, and a cold container takes several seconds. Only
// surfaces that are the same for every visitor are listed
// here, checked route by route in platform/app.py: the studio
// shell and the other static shells carry no account state
// (the account arrives later from /api/me, never cached), and
// config, effects and camera presets take no session at all.
// Their cookies and Authorization are stripped before the
// origin call, so a cached copy can never hold account data.
// /api/pricing is different: a session can see different
// prices, so it caches only with no cookie and no
// Authorization. Short lives keep a deploy or a rate refresh
// visible within a minute, the same minute the app itself
// caches its rate table. Nothing else caches, ever: no
// account, job, media, checkout, webhook or worker traffic.
//
// Perf round 4 (2026-12-19): /api/config alone takes a five
// minute fresh life. The measured load chain showed the
// config fetch, fired only after the shell arrives, paying a
// 1.1-1.4s origin trip on most loads because a 60s fresh life
// per edge location lapses between visits; five minutes
// covers the gap between one visitor's loads while the hour
// of stale-while-revalidate behind it stays as it was. The
// cost is bounded and read-only: a deploy's catalog or a
// rate refresh can take up to five minutes to show at one
// location, and nothing that charges reads this payload —
// quotes and job creates are uncached endpoints that price
// at the origin. The shell document keeps its 60s: it IS
// the app code, its edge key is the path alone with no
// deploy cache-buster in the app, so a longer fresh life
// would strand visitors on pre-deploy code after every
// deploy and mask the live check each deploy runs. Its
// stale window already shields the common case; the shell's
// real cost is its size, which is the app split's job.
const EDGE_CACHE = {
  "/": 60, "/library": 60, "/gallery": 300, "/pricing": 60,
  "/terms": 300, "/privacy": 300, "/acceptable-use": 300,
  "/support": 300, "/api-docs": 300, "/help": 300,
  "/api/config": 300, "/api/effects": 60,
  "/api/camera-presets": 60, "/api/gallery": 60,
  "/favicon.ico": 86400, "/manifest.webmanifest": 86400,
  "/og-card.png": 86400,
};
const EDGE_CACHE_PREFIXES = ["/icons/", "/lottie/", "/help/",
                             "/cinematic/"];

// Cinematic kit assets (perf round 3, 2026-12-18). The
// redesign's sky artwork and fonts ride /cinematic/*, served
// by the app, and rounds 1-2 never listed them here, so every
// phone load paid a full origin trip (0.7-1.3s warm, several
// seconds on a cold container) for the background art the
// hero paints with. They now take the same day-long fresh
// life plus stale while revalidate as the icons and lottie
// files. The kit files are immutable as shipped: a future
// redesign that changes the art or fonts ships them under a
// new name or a versioned path, never as a same-name swap,
// so a long edge life can never strand a visitor on old art.

// Stale while revalidate (perf round 2, 2026-12-18). The
// Cache API store is per edge location, so at the old shape a
// location whose copy had aged past its short life paid the
// full origin trip again, and at low traffic most locations
// sat expired most of the time: the shell measured 0.8-1.5s
// from a distant probe even after the app itself was fixed.
// Now an aged copy is served on sight for up to EDGE_STALE
// seconds past its fresh life while one background fetch
// refreshes it, so a visitor never waits on the origin for a
// listed surface unless the location has been silent longer
// than the stale window. The fresh lives above are unchanged
// (round 4's config life is the one exception, noted there),
// so a deploy or a rate refresh still lands within a minute
// for the next load after the refresh fires.
const EDGE_STALE = 3600;

// Gallery thumbs and posters (perf round 2, 2026-12-18). The
// app answers these with a 302 to a presigned storage URL, so
// every tile in the studio rail and the gallery grid used to
// pay a full origin trip just to learn where its image lives.
// The redirect itself now caches for MEDIA_TTL seconds. The
// presigned URL it points at lives 3600s from minting, so a
// redirect served at the end of its cache life still has most
// of that hour left, and the derivative behind it never
// changes for a given job. The media bytes themselves are
// untouched and still come from storage; job file downloads
// (/gallery/<id>/file) are not cached, only the thumb and
// poster signposts.
const MEDIA_PATH = /^\/gallery\/[^/]+\/(thumb|poster)$/;
const MEDIA_TTL = 900;

function edgePlan(request, url) {
  if (request.method !== "GET") return null;
  if (url.pathname === "/api/pricing") {
    return !url.search && !request.headers.get("Cookie") &&
      !request.headers.get("Authorization")
      ? { ttl: 60, stale: EDGE_STALE, statuses: [200] } : null;
  }
  if (MEDIA_PATH.test(url.pathname)) {
    return !url.search
      ? { ttl: MEDIA_TTL, stale: 0, statuses: [200, 302] } : null;
  }
  // The studio shell is one static page; its query (a prompt,
  // a verified or checkout flag) is read by the page itself,
  // so the shell caches by path alone. Everything else must
  // arrive query free.
  if (url.search && url.pathname !== "/") return null;
  let ttl = EDGE_CACHE[url.pathname] || 0;
  if (!ttl && EDGE_CACHE_PREFIXES.some((x) => url.pathname.startsWith(x))) {
    ttl = url.pathname.startsWith("/help/") ? 300 : 86400;
  }
  return ttl ? { ttl: ttl, stale: EDGE_STALE, statuses: [200] } : null;
}

function unstamp(resp) {
  const copy = new Response(resp.body, resp);
  copy.headers.delete("x-edge-stored");
  return copy;
}

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    if (url.hostname === "www." + APEX) {
      url.hostname = APEX;
      return Response.redirect(url.toString(), 301);
    }
    const plan = edgePlan(request, url);
    // The origin gzips by Accept-Encoding, so the encoding
    // class rides the cache key and a gzipped copy is never
    // served to a client that did not ask for it.
    const gzip = /\bgzip\b/.test(request.headers.get("Accept-Encoding") || "");
    const cacheKey = plan ? new Request(
      "https://" + APEX + url.pathname + "?__edge=" + (gzip ? "gzip" : "plain")) : null;
    const cache = plan && typeof caches !== "undefined" ? caches.default : null;

    const fetchOrigin = async () => {
      const target = ORIGIN + url.pathname + (plan ? "" : url.search);
      const headers = new Headers(request.headers);
      const clientIp = request.headers.get("CF-Connecting-IP");
      if (clientIp) headers.set("X-Forwarded-For", clientIp);
      headers.set("X-Forwarded-Host", ORIGIN_HOST);
      headers.set("X-Forwarded-Proto", "https");
      headers.set("X-Forwarded-Port", "443");
      // Stamp proxied traffic so the origin can tell it from a
      // browser that opened the raw modal.run address. Host and
      // X-Forwarded-Host are both the origin host either way, so
      // without this stamp the origin redirect would loop every
      // proxied page. set() overwrites anything the client sent.
      // This must be live before the app build that reads it.
      headers.set("X-Moonfactory-Proxy", APEX);
      if (request.headers.get("Origin")) headers.set("Origin", ORIGIN);
      const referer = request.headers.get("Referer");
      if (referer) {
        try {
          const r = new URL(referer);
          if (r.hostname === APEX || r.hostname === "www." + APEX) {
            headers.set("Referer", ORIGIN + r.pathname + r.search);
          }
        } catch (e) {}
      }
      headers.delete("CF-Connecting-IP");
      headers.delete("CF-IPCountry");
      headers.delete("CF-Ray");
      headers.delete("CF-Visitor");
      if (plan) {
        // A public surface never needs an account, and a
        // revalidation header would only earn a 304 that
        // cannot be cached.
        headers.delete("Cookie");
        headers.delete("Authorization");
        headers.delete("If-None-Match");
        headers.delete("If-Modified-Since");
      }
      const init = { method: request.method, headers: headers, redirect: "manual" };
      if (request.method !== "GET" && request.method !== "HEAD") {
        init.body = request.body;
        init.duplex = "half";
      }
      const resp = await fetch(target, init);
      const out = new Response(resp.body, resp);
      const loc = out.headers.get("Location");
      if (loc && loc.indexOf(ORIGIN) === 0) {
        out.headers.set("Location", "https://" + APEX + loc.slice(ORIGIN.length));
      }
      return out;
    };

    const storeCopy = async (out) => {
      if (!plan.statuses.includes(out.status) ||
          out.headers.has("Set-Cookie")) return;
      out.headers.set("Cache-Control", "public, max-age=" + plan.ttl);
      const stored = out.clone();
      stored.headers.set("x-edge-stored",
                         String(Math.floor(Date.now() / 1000)));
      try {
        const put = cache.put(cacheKey, stored);
        if (ctx && ctx.waitUntil) ctx.waitUntil(put); else await put;
      } catch (e) {}
    };

    if (cache) {
      const hit = await cache.match(cacheKey);
      if (hit) {
        const t0 = parseInt(hit.headers.get("x-edge-stored") || "", 10);
        const age = isNaN(t0) ? Infinity
          : Math.floor(Date.now() / 1000) - t0;
        if (age <= plan.ttl) return unstamp(hit);
        if (age <= plan.ttl + plan.stale) {
          // Serve the aged copy now; refresh it behind the
          // response so the next visitor gets the fresh one.
          const reval = (async () => {
            try { await storeCopy(await fetchOrigin()); }
            catch (e) {}
          })();
          if (ctx && ctx.waitUntil) ctx.waitUntil(reval);
          return unstamp(hit);
        }
      }
    }
    const out = await fetchOrigin();
    if (cache) await storeCopy(out);
    return out;
  }
};
