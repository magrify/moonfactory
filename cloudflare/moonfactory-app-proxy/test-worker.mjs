// Local simulation of worker.js. No network: global fetch is stubbed
// before the Worker module is imported, and every origin call is
// captured instead of sent. Run: node test-worker.mjs
let seen = null;
let originResponse = () => new Response("ok", { status: 200 });
globalThis.fetch = async (target, init) => {
  seen = { target, init };
  return originResponse();
};
const worker = (await import("./worker.js")).default;

let failures = 0;
const check = (cond, msg) => {
  if (!cond) { failures++; console.log("FAIL", msg); }
};

// A proxied page carries the stamp, overwriting a client forgery.
await worker.fetch(new Request("https://moonfactory.app/app?checkout=success", {
  headers: { "X-Moonfactory-Proxy": "forged", "CF-Connecting-IP": "203.0.113.9" },
}));
check(seen.target === "https://magrify--moonfactory-api.us-east.modal.run/app?checkout=success",
  "page target keeps path and query");
check(seen.init.headers.get("X-Moonfactory-Proxy") === "moonfactory.app",
  "stamp is set by the Worker, client value overwritten");
check(seen.init.headers.get("X-Forwarded-Host") === "magrify--moonfactory-api.us-east.modal.run",
  "forwarded host unchanged from the live Worker");
check(seen.init.headers.get("X-Forwarded-For") === "203.0.113.9",
  "client ip still forwarded");
check(seen.init.redirect === "manual", "redirects still manual");

// API key traffic: method, Authorization and body pass through.
await worker.fetch(new Request("https://moonfactory.app/api/v1/jobs", {
  method: "POST",
  headers: { "Authorization": "Bearer test-key", "Content-Type": "application/json" },
  body: JSON.stringify({ model: "x" }),
}));
check(seen.target.endsWith("/api/v1/jobs") && seen.init.method === "POST",
  "API POST reaches the origin path");
check(seen.init.headers.get("Authorization") === "Bearer test-key",
  "Authorization untouched");
check(seen.init.headers.get("X-Moonfactory-Proxy") === "moonfactory.app",
  "API traffic stamped too (the app guard ignores /api either way)");
check(!!seen.init.body, "request body streamed");

// A relative origin redirect (the /app 301) passes back untouched,
// so the browser stays on moonfactory.app.
originResponse = () => new Response(null, {
  status: 301, headers: { Location: "/?checkout=success" } });
let resp = await worker.fetch(new Request("https://moonfactory.app/app?checkout=success"));
check(resp.status === 301 && resp.headers.get("Location") === "/?checkout=success",
  "relative /app redirect untouched");

// An absolute origin redirect is still rewritten to the apex.
originResponse = () => new Response(null, {
  status: 307,
  headers: { Location: "https://magrify--moonfactory-api.us-east.modal.run/pricing" } });
resp = await worker.fetch(new Request("https://moonfactory.app/pricing/"));
check(resp.headers.get("Location") === "https://moonfactory.app/pricing",
  "absolute origin redirect rewritten to apex");

// www still canonicalizes at the edge without an origin call.
seen = null;
resp = await worker.fetch(new Request("https://www.moonfactory.app/pricing"));
check(resp.status === 301 && resp.headers.get("Location") === "https://moonfactory.app/pricing" && seen === null,
  "www 301s to apex, origin never called");

// Edge cache: public surfaces cache, account surfaces never do.
const store = new Map();
globalThis.caches = { default: {
  match: async (k) => store.get(k.url)?.clone(),
  put: async (k, r) => store.set(k.url, r),
} };
originResponse = () => new Response("shell", { status: 200 });
seen = null;
resp = await worker.fetch(new Request("https://moonfactory.app/?prompt=hi", {
  headers: { Cookie: "mf_session=secret", Authorization: "Bearer x" } }));
check(seen && !seen.init.headers.get("Cookie") &&
  !seen.init.headers.get("Authorization") &&
  seen.target.endsWith(".modal.run/"),
  "studio shell reaches origin with no account headers or query");
seen = null;
resp = await worker.fetch(new Request("https://moonfactory.app/"));
check(seen === null && (await resp.text()) === "shell",
  "second studio load is served from the edge, origin never called");

originResponse = () => new Response("prices", { status: 200 });
seen = null;
await worker.fetch(new Request("https://moonfactory.app/api/pricing", {
  headers: { Cookie: "mf_session=secret" } }));
check(seen && seen.init.headers.get("Cookie") === "mf_session=secret",
  "signed in pricing always reaches the origin with its cookie");
check(![...store.keys()].some((k) => k.includes("/api/pricing")),
  "signed in pricing is never cached");

for (const path of ["/api/me", "/api/jobs", "/api/jobs?recent=1",
                    "/api/config?x=1", "/gallery/abc/file"]) {
  seen = null;
  await worker.fetch(new Request("https://moonfactory.app" + path));
  check(seen !== null, path + " is never edge cached");
}
originResponse = () => new Response("x", {
  status: 200, headers: { "Set-Cookie": "a=b" } });
await worker.fetch(new Request("https://moonfactory.app/api/config"));
check(![...store.keys()].some((k) => k.includes("/api/config")),
  "a Set-Cookie response is never cached");

// Perf round 4: the config payload carries a five minute
// fresh life (the shell keeps its minute), so the serial
// config trip after the shell stops hitting the origin on
// most loads.
originResponse = () => new Response("cfg", { status: 200 });
seen = null;
resp = await worker.fetch(new Request("https://moonfactory.app/api/config"));
check(seen !== null &&
  resp.headers.get("Cache-Control") === "public, max-age=300",
  "config carries its five minute cache life to the browser");
seen = null;
resp = await worker.fetch(new Request("https://moonfactory.app/api/config"));
check(seen === null && (await resp.text()) === "cfg",
  "config second load is served from the edge");

// Perf round 2: the gallery payload caches like the other
// public startup payloads.
originResponse = () => new Response("feed", { status: 200 });
seen = null;
await worker.fetch(new Request("https://moonfactory.app/api/gallery"));
check(seen !== null, "gallery payload first load reaches the origin");
seen = null;
resp = await worker.fetch(new Request("https://moonfactory.app/api/gallery"));
check(seen === null && (await resp.text()) === "feed",
  "gallery payload second load is served from the edge");

// Perf round 2: a gallery thumb's 302 signpost caches, so a
// tile stops paying an origin trip to find its image.
const R2 = "https://aff44214f8aed10a50ec3d37dd56265a.r2.cloudflarestorage.com/moonfactory-media/files/abc.gthumb.jpg?X-Amz-Signature=zzz";
originResponse = () => new Response(null, {
  status: 302, headers: { Location: R2 } });
seen = null;
resp = await worker.fetch(new Request("https://moonfactory.app/gallery/abc/thumb"));
check(seen !== null && resp.status === 302 && resp.headers.get("Location") === R2,
  "thumb first load reaches the origin and passes the signpost through");
seen = null;
resp = await worker.fetch(new Request("https://moonfactory.app/gallery/abc/thumb"));
check(seen === null && resp.status === 302 && resp.headers.get("Location") === R2,
  "thumb second load is the cached signpost, origin never called");
check(resp.headers.get("Cache-Control") === "public, max-age=900",
  "thumb signpost carries its cache life to the browser");
seen = null;
await worker.fetch(new Request("https://moonfactory.app/gallery/abc/thumb?x=1"));
check(seen !== null, "a query-bearing thumb request is never cached");

// Perf round 2: an aged shell is served on sight while the
// refresh runs behind the response.
originResponse = () => new Response("shell", { status: 200 });
await worker.fetch(new Request("https://moonfactory.app/"));
const shellKey = "https://moonfactory.app/?__edge=plain";
const storedShell = store.get(shellKey);
const aged = new Response(await storedShell.clone().text(), storedShell);
aged.headers.set("x-edge-stored",
  String(Math.floor(Date.now() / 1000) - 120));
store.set(shellKey, aged);
originResponse = () => new Response("shell2", { status: 200 });
let pending = null;
resp = await worker.fetch(new Request("https://moonfactory.app/"),
  {}, { waitUntil: (p) => { pending = p; } });
check((await resp.text()) === "shell",
  "aged shell is served stale instead of waiting on the origin");
check(resp.headers.get("x-edge-stored") === null,
  "the cache stamp never reaches the client");
await pending;
seen = null;
resp = await worker.fetch(new Request("https://moonfactory.app/"));
check(seen === null && (await resp.text()) === "shell2",
  "the background refresh replaced the cached shell");

// Perf round 3: the cinematic kit assets (sky art, fonts)
// cache at the edge like the icons, so the hero's background
// stops paying an origin trip on every phone load.
originResponse = () => new Response("sky", { status: 200 });
seen = null;
resp = await worker.fetch(new Request("https://moonfactory.app/cinematic/sky.webp"));
check(seen !== null, "cinematic sky first load reaches the origin");
check(resp.headers.get("Cache-Control") === "public, max-age=86400",
  "cinematic sky carries its day-long cache life to the browser");
seen = null;
resp = await worker.fetch(new Request("https://moonfactory.app/cinematic/sky.webp"));
check(seen === null && (await resp.text()) === "sky",
  "cinematic sky second load is served from the edge");
seen = null;
await worker.fetch(new Request("https://moonfactory.app/cinematic/sky.webp?x=1"));
check(seen !== null, "a query-bearing cinematic request is never cached");

if (failures) process.exit(1);
console.log("test-worker: all checks pass");
