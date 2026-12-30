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
// The second pass (2026-12-30) added the four providers the
// first inventory misclassified. HotAPI, Monid and fal do
// document balance reads after all (fal's needs a separate
// billing scoped key, held as FAL_BILLING_KEY). Replicate
// genuinely documents none, so it is watched by ledger
// instead: an anchor balance recorded in D1, minus the
// registry priced cost of the Replicate jobs Moonfactory
// routes, which the app writes into the same D1 as spend
// events. Two app side signals ride the same event table:
// a HotAPI 402 refusal (that wallet is empty at that
// moment, whatever the next poll reads) and a Replicate
// insufficient credit error (the ledger estimate is zero
// from that moment, whatever it said before).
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
const HOTAPI_USD_PER_CREDIT = 0.001;
// The Replicate ledger is an estimate, so its alert level
// sits higher than the fleet default to absorb drift.
const REPLICATE_THRESHOLD_USD = 15.0;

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

  async hotapi(env) {
    // HotAPI's documented balance read reports the wallet in
    // dollars and in credits (1,000 credits = $1). The
    // dollar figure is the spendable one; credits are the
    // fallback. The response also names the key, so the body
    // is never logged, only the figures are read.
    const data = await getJson(
      "https://api.hotapi.ai/v1/balance",
      bearer(env.HOTAPI_API_KEY));
    const usd = dig(data, [["remaining_usd"]]);
    if (usd !== null) return usd;
    const credits = dig(data, [["remaining_credits"]]);
    return credits === null ? null : credits * HOTAPI_USD_PER_CREDIT;
  },

  async monid(env) {
    // Monid's wallet read returns the live spendable
    // balance, net of amounts held for in flight runs. The
    // Moonfactory key carries the wallet read scope.
    const data = await getJson(
      "https://api.monid.ai/v1/wallet/balance",
      bearer(env.MOONFACTORY_MONID_API_KEY));
    return dig(data, [["balance", "value"]]);
  },

  async fal(env) {
    // fal's billing read needs a key carrying the
    // billing:usage:read permission (a BILLING or READONLY
    // preset key), held separately from the inference key,
    // which gets a 403 here. Auth is the Key scheme, not
    // Bearer.
    if (!env.FAL_BILLING_KEY) return null;
    const data = await getJson(
      "https://api.fal.ai/v1/account/billing?expand=credits",
      { headers: { Authorization: `Key ${env.FAL_BILLING_KEY}` } });
    return dig(data, [["credits", "current_balance"]]);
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
  { id: "hotapi", name: "HotAPI", keyEnv: "HOTAPI_API_KEY",
    topup: "Top up at hotapi.ai under Billing. HotAPI has no auto top up, so this alert is the only warning." },
  { id: "monid", name: "Monid", keyEnv: "MOONFACTORY_MONID_API_KEY",
    topup: "Top up at app.monid.ai under Wallet." },
  { id: "fal", name: "fal", keyEnv: "FAL_BILLING_KEY",
    topup: "Top up at fal.ai under Billing." },
];

// Replicate is watched by ledger, not by a balance read
// (its API documents none). The estimate is the anchor
// recorded in D1 plus top ups recorded since, minus the
// registry priced spend the app writes as events. It takes
// part in the same alert machinery with its own higher
// level, and stays silent until the first anchor is set.
const REPLICATE_CFG = {
  id: "replicate", name: "Replicate",
  thresholdUsd: REPLICATE_THRESHOLD_USD,
  topup: "Top up at replicate.com under Billing, then record the new balance as a fresh anchor so the ledger restarts from it.",
};

// Providers held in the same key store whose APIs document
// no balance read (checked 2026-12-30). They are watched
// by hand in the provider balance notes, never by this
// Worker, and no balance is ever guessed for them.
const UNCHECKABLE = [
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
      + `The alert level is ${money(c.thresholdUsd ?? THRESHOLD_USD)}, so there is `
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
  // App side signals and ledger movements. The Moonfactory
  // app writes rows here (HotAPI 402 refusals, Replicate
  // spend and top ups, Replicate insufficient credit); the
  // Worker reads them each run. Zero rows are one shot
  // signals and are marked processed once a run has acted
  // on them; spend and top up rows stay as the ledger's
  // permanent movement record since the anchor.
  await env.DB.prepare(
    "CREATE TABLE IF NOT EXISTS provider_events ("
    + "id INTEGER PRIMARY KEY AUTOINCREMENT, "
    + "provider TEXT NOT NULL, "
    + "kind TEXT NOT NULL, "
    + "amount_usd REAL, "
    + "created_at INTEGER NOT NULL, "
    + "processed_at INTEGER)").run();
  await env.DB.prepare(
    "CREATE TABLE IF NOT EXISTS replicate_ledger ("
    + "provider TEXT PRIMARY KEY, "
    + "anchor_balance_usd REAL, "
    + "anchor_at INTEGER, "
    + "updated_at INTEGER NOT NULL DEFAULT 0)").run();
}

// The Replicate ledger estimate: the anchor, plus top ups
// recorded since it, minus spend recorded since it. Any
// insufficient credit signal since the anchor zeroes the
// estimate outright. Returns null while no anchor has been
// recorded (nothing to watch yet), with the reason carried
// on the second field.
async function replicateEstimate(env) {
  const row = await env.DB.prepare(
    "SELECT anchor_balance_usd, anchor_at FROM replicate_ledger "
    + "WHERE provider = 'replicate'").first();
  if (!row || row.anchor_balance_usd === null
      || row.anchor_at === null) {
    return { estimate: null, anchored: false };
  }
  const sums = await env.DB.prepare(
    "SELECT kind, COALESCE(SUM(amount_usd), 0) AS total "
    + "FROM provider_events WHERE provider = 'replicate' "
    + "AND created_at >= ? GROUP BY kind")
    .bind(row.anchor_at).all();
  let spent = 0;
  let topped = 0;
  for (const r of sums.results || []) {
    if (r.kind === "spend") spent = r.total;
    if (r.kind === "topup") topped = r.total;
  }
  const zero = await env.DB.prepare(
    "SELECT COUNT(*) AS n FROM provider_events "
    + "WHERE provider = 'replicate' AND kind = 'zero' "
    + "AND created_at >= ?").bind(row.anchor_at).first();
  if (zero && zero.n > 0) return { estimate: 0, anchored: true };
  const estimate = row.anchor_balance_usd + topped - spent;
  // The estimate only ever falls between anchors, so a
  // negative figure reads as empty, never as credit.
  return { estimate: Math.max(0, estimate), anchored: true };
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
  // Thirteen balance reads in groups of five, inside the
  // free plan's six simultaneous connection limit.
  const readings = [];
  for (let i = 0; i < PROVIDERS.length; i += 5) {
    const batch = PROVIDERS.slice(i, i + 5);
    readings.push(...await Promise.all(
      batch.map((cfg) => readProvider(env, cfg))));
  }

  // One shot zero signals the app recorded since the last
  // run. A HotAPI 402 means that wallet refused a charge
  // for lack of credit, so this run reads HotAPI as empty
  // whatever the poll just read. Replicate's zero signal
  // acts inside its ledger estimate instead.
  const zeroRows = await env.DB.prepare(
    "SELECT id, provider FROM provider_events "
    + "WHERE kind = 'zero' AND processed_at IS NULL").all();
  const zeroEvents = zeroRows.results || [];
  if (zeroEvents.some((e) => e.provider === "hotapi")) {
    const hot = readings.find((r) => r.id === "hotapi");
    if (hot) hot.balanceUsd = 0;
  }

  // The Replicate ledger estimate joins the readings as a
  // synthetic provider, so crossings, flags and the email
  // treat it exactly like a polled balance.
  const ledger = await replicateEstimate(env);
  readings.push({ ...REPLICATE_CFG, balanceUsd: ledger.estimate });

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
    const isLow = r.balanceUsd <= (r.thresholdUsd ?? THRESHOLD_USD);
    if (isLow && !alerted[r.id]) crossings.push(r);
    if (!isLow && alerted[r.id]) rearms.push(r);
  }

  const summary = {
    dry_run: dryRun,
    readings: Object.fromEntries(
      readings.map((r) => [r.id, r.balanceUsd])),
    crossings: crossings.map((c) => c.id),
    emailed: false,
    replicate_ledger_anchored: ledger.anchored,
    zero_events_seen: zeroEvents.map((e) => e.provider),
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
    // Zero signals are spent once a run has acted on them,
    // but only when no alert email is still owed: a failed
    // send leaves them unprocessed, so the next run reads
    // the signal again and retries the alert.
    if (zeroEvents.length && (!email || sent)) {
      const marks = zeroEvents.map((e) => env.DB.prepare(
        "UPDATE provider_events SET processed_at = ? WHERE id = ?")
        .bind(now, e.id));
      await env.DB.batch(marks);
    }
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
