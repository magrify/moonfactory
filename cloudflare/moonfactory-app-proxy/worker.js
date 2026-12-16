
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
const EDGE_CACHE = {
  "/": 60, "/library": 60, "/gallery": 300, "/pricing": 60,
  "/terms": 300, "/privacy": 300, "/acceptable-use": 300,
  "/support": 300, "/api-docs": 300, "/help": 300,
  "/api/config": 60, "/api/effects": 60,
  "/api/camera-presets": 60,
  "/favicon.ico": 86400, "/manifest.webmanifest": 86400,
  "/og-card.png": 86400,
};
const EDGE_CACHE_PREFIXES = ["/icons/", "/lottie/", "/help/"];

function edgeTtl(request, url) {
  if (request.method !== "GET") return 0;
  if (url.pathname === "/api/pricing") {
    return !url.search && !request.headers.get("Cookie") &&
      !request.headers.get("Authorization") ? 60 : 0;
  }
  // The studio shell is one static page; its query (a prompt,
  // a verified or checkout flag) is read by the page itself,
  // so the shell caches by path alone. Everything else must
  // arrive query free.
  if (url.search && url.pathname !== "/") return 0;
  if (EDGE_CACHE[url.pathname]) return EDGE_CACHE[url.pathname];
  if (EDGE_CACHE_PREFIXES.some((x) => url.pathname.startsWith(x))) {
    return url.pathname.startsWith("/help/") ? 300 : 86400;
  }
  return 0;
}

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    if (url.hostname === "www." + APEX) {
      url.hostname = APEX;
      return Response.redirect(url.toString(), 301);
    }
    const ttl = edgeTtl(request, url);
    // The origin gzips by Accept-Encoding, so the encoding
    // class rides the cache key and a gzipped copy is never
    // served to a client that did not ask for it.
    const gzip = /\bgzip\b/.test(request.headers.get("Accept-Encoding") || "");
    const cacheKey = ttl ? new Request(
      "https://" + APEX + url.pathname + "?__edge=" + (gzip ? "gzip" : "plain")) : null;
    const cache = ttl && typeof caches !== "undefined" ? caches.default : null;
    if (cache) {
      const hit = await cache.match(cacheKey);
      if (hit) return hit;
    }
    const target = ORIGIN + url.pathname + (ttl ? "" : url.search);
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
    if (ttl) {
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
    if (cache && out.status === 200 && !out.headers.has("Set-Cookie")) {
      out.headers.set("Cache-Control", "public, max-age=" + ttl);
      const put = cache.put(cacheKey, out.clone());
      if (ctx && ctx.waitUntil) ctx.waitUntil(put); else await put;
    }
    return out;
  }
};

