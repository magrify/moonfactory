// Moonfactory provider balance watch.
//
// Moonfactory spends from topped up balances held at the
// providers behind its lanes. When one runs out, every lane
// riding that provider stops at once, so this Worker polls
// the checkable balances every thirty minutes on a Cron
// Trigger and emails help@moonfactory.app the first time a
// balance drops to its alert level. It is fully self
// contained. No person and no other service sits in the
// loop.
//
// A provider is checkable only when its own API documents a
// balance read (the methods below are the ones verified in
// the 2026-12-30 inventory, workspace
// sinclip/provider-balance-watch.md). Each reader returns
// the balance in US dollars, or null when the read fails
// for any reason. A failed read is never treated as a zero
// balance and never alerts. Providers with no documented
// balance read are listed in UNCHECKABLE and skipped.
//
// Alert state lives in D1, one row per provider. The
// alerted flag is written only after an email sends, so a
// failed send retries on the next run instead of being
// lost. A balance sitting low does not email again. When
// the balance rises back above its level (a top up) the
// flag clears, so the next drop emails again.
//
// Alert levels follow the standing rule of thumb, ten
// dollars of headroom, with credit balances converted at
// each provider's published rate (Kie one credit is half a
// cent, Wiro one credit is one cent).

const ALERT_TO = "help@moonfactory.app";
const ALERT_FROM = { email: "noreply@moonfactory.app", name: "Moonfactory" };
const THRESHOLD_USD = 10.0;
const KIE_USD_PER_CREDIT = 0.005;
const WIRO_USD_PER_CREDIT = 0.01;

async function getJson(url, options) {
  try {
    const resp = await fetch(url, options);
    if (!resp.ok) return null;
    return await resp.json();
  } catch (e) {
    return null;
  }
}

function num(v) {
  const n = typeof v === "string" ? parseFloat(v) : v;
  return typeof n === "number" && Number.isFinite(n) ? n : null;
}

function dig(data, paths) {
  for (const path of paths) {
    let node = data;
    let ok = true;
    for (const key of path) {
      if (node === null || typeof node !== "object" || !(key in node)) {
        ok = false;
        break;
      }
      node = node[key];
    }
    if (ok) {
      const out = num(node);
      if (out !== null) return out;
    }
  }
  return null;
}

function bearer(key) {
  return { headers: { Authorization: `Bearer ${key}` } };
}

const READERS = {
  async wavespeed(env) {
    const data = await getJson(
      "https://api.wavespeed.ai/api/v3/balance",
      bearer(env.WAVESPEED_API_KEY));
    return dig(data, [["data", "balance"], ["balance"]]);
  },

  async eachlabs(env) {
    const data = await getJson(
      "https://api.eachlabs.ai/v1/billing/balance",
      bearer(env.EACHLABS_API_KEY));
    return dig(data, [["balance_usd"], ["data", "balance_usd"]]);
  },

  async unifically(env) {
    const data = await getJson(
      "https://api.unifically.com/v1/account",
      bearer(env.UNIFICALLY_API_KEY));
    return dig(data, [["data", "balance_usd"], ["balance_usd"]]);
  },

  async kie(env) {
    // Kie can report failure in its code field on an HTTP
    // 200, so the code is checked before the number.
    const data = await getJson(
      "https://api.kie.ai/api/v1/chat/credit",
      bearer(env.KIE_API_KEY));
    if (!data || data.code !== 200) return null;
    const credits = num(data.data);
    return credits === null ? null : credits * KIE_USD_PER_CREDIT;
  },

  async novita(env) {
    // Novita reports balances in ten-thousandths of a
    // dollar. The available balance is the spendable figure.
    const data = await getJson(
      "https://api.novita.ai/openapi/v1/billing/balance/detail",
      bearer(env.NOVITA_API_KEY));
    const raw = dig(data, [["availableBalance"],
                           ["data", "availableBalance"]]);
    return raw === null ? null : raw / 10000.0;
  },

  async cometapi(env) {
    // CometAPI's documented balance query takes the key as
    // a query parameter. The URL is built in memory only
    // and never logged.
    const url = "https://query.cometapi.com/user/quota?key="
      + encodeURIComponent(env.COMETAPI_API_KEY || "");
    const data = await getJson(url);
    return dig(data, [["total_quota"], ["data", "total_quota"]]);
  },

  async beatapi(env) {
    const data = await getJson(
      "https://api.beatapi.io/v1/usage",
      bearer(env.BEATAPI_KEY));
    return dig(data, [["credit_balance"], ["data", "credit_balance"]]);
  },

  async wiro(env) {
    // Wiro signature auth, the platform's own pattern: an
    // HMAC-SHA256 of (secret + nonce) keyed with the API
    // key, fresh per request.
    const key = env.WIRO_API_KEY || "";
    const secret = env.WIRO_API_SECRET || "";
    if (!key || !secret) return null;
    const nonce = String(Date.now());
    const enc = new TextEncoder();
    const cryptoKey = await crypto.subtle.importKey(
      "raw", enc.encode(key),
      { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
    const sigBuf = await crypto.subtle.sign(
      "HMAC", cryptoKey, enc.encode(secret + nonce));
    const signature = [...new Uint8Array(sigBuf)]
      .map((b) => b.toString(16).padStart(2, "0")).join("");
    const data = await getJson("https://api.wiro.ai/v1/Wallet/List", {
      method: "POST",
      headers: {
        "x-api-key": key,
        "x-nonce": nonce,
        "x-signature": signature,
        "Content-Type": "application/json",
      },
      body: "{}",
    });
    if (!data) return null;
    const wallets = data.wallet || (data.data && data.data.wallet) || [];
    if (Array.isArray(wallets) && wallets.length) {
      const amount = num(wallets[0].amount);
      if (amount !== null) return amount * WIRO_USD_PER_CREDIT;
    }
    return dig(data, [["planbalanceusd"], ["data", "planbalanceusd"]]);
  },

  async spicyapi(env) {
    const data = await getJson(
      "https://api.spicyapi.ai/api/v1/chat/credit",
      bearer(env.SPICYAPI_API_KEY));
    return dig(data, [["available"], ["data", "available"]]);
  },

  async openrouter(env) {
    const data = await getJson(
      "https://openrouter.ai/api/v1/credits",
      bearer(env.OPENROUTER_API_KEY));
    const total = dig(data, [["data", "total_credits"]]);
    const used = dig(data, [["data", "total_usage"]]);
    if (total === null || used === null) return null;
    return total - used;
  },
};

const PROVIDERS = [
  { id: "wavespeed", name: "WaveSpeed", keyEnv: "WAVESPEED_API_KEY",
    topup: "Top up at wavespeed.ai under Billing." },
  { id: "eachlabs", name: "EachLabs", keyEnv: "EACHLABS_API_KEY",
    topup: "Top up at eachlabs.ai under Billing." },
  { id: "unifically", name: "UnificAlly", keyEnv: "UNIFICALLY_API_KEY",
    topup: "Top up at unifically.com under Billing." },
  { id: "kie", name: "Kie", keyEnv: "KIE_API_KEY",
    topup: "Top up at kie.ai under Billing." },
  { id: "novita", name: "Novita", keyEnv: "NOVITA_API_KEY",
    topup: "Top up at novita.ai under Billing." },
  { id: "cometapi", name: "CometAPI", keyEnv: "COMETAPI_API_KEY",
    topup: "Top up at cometapi.com under Credits." },
  { id: "beatapi", name: "BeatAPI", keyEnv: "BEATAPI_KEY",
    topup: "Top up at beatapi.io under Billing." },
  { id: "wiro", name: "Wiro", keyEnv: "WIRO_API_KEY",
    topup: "Top up at wiro.ai under Wallet." },
  { id: "spicyapi", name: "SpicyAPI", keyEnv: "SPICYAPI_API_KEY",
    topup: "Top up at spicyapi.ai under Billing." },
  { id: "openrouter", name: "OpenRouter", keyEnv: "OPENROUTER_API_KEY",
    topup: "Top up at openrouter.ai under Credits." },
];

// Providers held in the same key store whose APIs document
// no balance read (checked 2026-12-30). They are watched
// by hand in the provider balance notes, never by this
// Worker, and no balance is ever guessed for them.
const UNCHECKABLE = [
  { id: "fal", reason: "No balance endpoint in fal's API docs. Dashboard only." },
  { id: "monid", reason: "No balance field in the Monid API. Dashboard only." },
  { id: "replicate", reason: "The account API returns no balance field." },
  { id: "hotapi", reason: "No documented balance endpoint. Console only." },
  { id: "higgsfield", reason: "Balance method not verified in the 2026-12-30 inventory." },
  { id: "framehush", reason: "Balance method not verified in the 2026-12-30 inventory." },
  { id: "toapis", reason: "Balance method not verified in the 2026-12-30 inventory." },
  { id: "youart", reason: "Balance method not verified in the 2026-12-30 inventory." },
  { id: "vidu", reason: "Balance method not verified in the 2026-12-30 inventory." },
  { id: "minimax", reason: "Balance method not verified in the 2026-12-30 inventory." },
  { id: "runway", reason: "Balance method not verified in the 2026-12-30 inventory." },
  { id: "piapi", reason: "Balance method not verified in the 2026-12-30 inventory." },
  { id: "vidlab", reason: "Balance method not verified in the 2026-12-30 inventory." },
];

function money(v) {
  return "$" + v.toFixed(2);
}

function buildEmail(crossings) {
  const subject = crossings.length === 1
    ? "Moonfactory provider balance is low"
    : "Moonfactory provider balances are low";
  const lines = [
    "Hello,",
    "",
    "A provider balance that Moonfactory runs on is running low.",
    "",
  ];
  for (const c of crossings) {
    lines.push(
      `${c.name} is down to ${money(c.balanceUsd)}. `
      + `The alert level is ${money(THRESHOLD_USD)}, so there is `
      + "still time to top up before it runs out.");
    lines.push(c.topup);
    lines.push("");
  }
  lines.push(
    "Moonfactory checks these balances every thirty minutes. This "
    + "message sends once each time a balance drops to its alert "
    + "level, and it comes again only after a top up and a new drop.");
  lines.push("");
  lines.push("Moonfactory");
  return { subject, text: lines.join("\n") };
}

async function ensureTable(env) {
  await env.DB.prepare(
    "CREATE TABLE IF NOT EXISTS provider_state ("
    + "provider TEXT PRIMARY KEY, "
    + "alerted INTEGER NOT NULL DEFAULT 0, "
    + "last_balance_usd REAL, "
    + "updated_at INTEGER NOT NULL DEFAULT 0)").run();
}

async function readProvider(env, cfg) {
  if (!env[cfg.keyEnv]) return { ...cfg, balanceUsd: null };
  try {
    const balanceUsd = await READERS[cfg.id](env);
    return { ...cfg, balanceUsd };
  } catch (e) {
    return { ...cfg, balanceUsd: null };
  }
}

async function runCheck(env, dryRun) {
  await ensureTable(env);
  // Ten balance reads in two groups of five, inside the
  // free plan's six simultaneous connection limit.
  const readings = [];
  for (let i = 0; i < PROVIDERS.length; i += 5) {
    const batch = PROVIDERS.slice(i, i + 5);
    readings.push(...await Promise.all(
      batch.map((cfg) => readProvider(env, cfg))));
  }

  const rows = await env.DB.prepare(
    "SELECT provider, alerted FROM provider_state").all();
  const alerted = {};
  for (const row of rows.results || []) {
    alerted[row.provider] = row.alerted ? 1 : 0;
  }

  const crossings = [];
  const rearms = [];
  for (const r of readings) {
    if (r.balanceUsd === null) continue;
    const isLow = r.balanceUsd <= THRESHOLD_USD;
    if (isLow && !alerted[r.id]) crossings.push(r);
    if (!isLow && alerted[r.id]) rearms.push(r);
  }

  const summary = {
    dry_run: dryRun,
    readings: Object.fromEntries(
      readings.map((r) => [r.id, r.balanceUsd])),
    crossings: crossings.map((c) => c.id),
    emailed: false,
  };

  let email = null;
  if (crossings.length) {
    email = buildEmail(crossings);
    summary.email_subject = email.subject;
    summary.email_body = email.text;
  }

  if (!dryRun) {
    let sent = false;
    if (email) {
      try {
        await env.EMAIL.send({
          from: ALERT_FROM,
          to: ALERT_TO,
          subject: email.subject,
          text: email.text,
        });
        sent = true;
        summary.emailed = true;
      } catch (e) {
        // A failed send leaves every flag untouched, so the
        // crossing retries on the next run.
        summary.email_error = String(e && e.message || e);
      }
    }
    const now = Math.floor(Date.now() / 1000);
    const stmts = [];
    for (const r of readings) {
      if (r.balanceUsd === null) continue;
      let flag = alerted[r.id] || 0;
      if (sent && crossings.some((c) => c.id === r.id)) flag = 1;
      if (rearms.some((c) => c.id === r.id)) flag = 0;
      stmts.push(env.DB.prepare(
        "INSERT INTO provider_state "
        + "(provider, alerted, last_balance_usd, updated_at) "
        + "VALUES (?, ?, ?, ?) "
        + "ON CONFLICT(provider) DO UPDATE SET "
        + "alerted = excluded.alerted, "
        + "last_balance_usd = excluded.last_balance_usd, "
        + "updated_at = excluded.updated_at")
        .bind(r.id, flag, r.balanceUsd, now));
    }
    if (stmts.length) await env.DB.batch(stmts);
  }
  return summary;
}

export default {
  async scheduled(event, env, ctx) {
    ctx.waitUntil((async () => {
      const summary = await runCheck(env, false);
      console.log("balance-watch", JSON.stringify(summary));
    })());
  },

  async fetch(request, env) {
    const url = new URL(request.url);
    if (request.method === "POST" && url.pathname === "/run") {
      const auth = request.headers.get("Authorization") || "";
      if (!env.RUN_KEY || auth !== `Bearer ${env.RUN_KEY}`) {
        return new Response("unauthorized", { status: 401 });
      }
      const dryRun = url.searchParams.get("dry_run") === "1";
      const summary = await runCheck(env, dryRun);
      return Response.json(summary);
    }
    if (request.method === "GET" && url.pathname === "/") {
      return new Response("moonfactory balance watch\n", {
        headers: { "Content-Type": "text/plain" },
      });
    }
    return new Response("not found", { status: 404 });
  },
};
