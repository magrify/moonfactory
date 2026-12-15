
const ORIGIN = "https://magrify--moonfactory-api.us-east.modal.run";
const ORIGIN_HOST = "magrify--moonfactory-api.us-east.modal.run";
const APEX = "moonfactory.app";

export default {
  async fetch(request) {
    const url = new URL(request.url);
    if (url.hostname === "www." + APEX) {
      url.hostname = APEX;
      return Response.redirect(url.toString(), 301);
    }
    const target = ORIGIN + url.pathname + url.search;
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
  }
};

