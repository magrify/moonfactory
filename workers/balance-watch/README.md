# Provider balance watch

A self contained Cloudflare Worker that watches the topped
up balances Moonfactory spends from. Every thirty minutes
(a Cron Trigger) it reads each checkable provider's balance
and emails help@moonfactory.app once when a balance drops
to its alert level of ten dollars. Nothing else sits in the
loop. No Muse, no Modal schedule, no third party service.

## How it works

- `src/index.js` holds the provider readers, the alert
  rule, and the email copy. A provider is checkable only
  when its own API documents a balance read. The methods
  and thresholds come from the 2026-12-30 balance inventory
  (workspace `sinclip/provider-balance-watch.md`).
- Checkable today: WaveSpeed, EachLabs, UnificAlly, Kie,
  Novita, CometAPI, BeatAPI, Wiro, SpicyAPI, OpenRouter,
  HotAPI, Monid, fal.
- Replicate documents no balance read anywhere, so it is
  watched by ledger in the same D1: an anchor balance
  (recorded through the app's admin route after a dashboard
  read), plus recorded top ups, minus the registry priced
  spend of routed Replicate jobs, which the app writes as
  event rows. Its alert level is $15, higher than the fleet
  default, to absorb ledger drift. Until the first anchor
  is recorded the ledger is inactive and silent.
- The app also writes two instant signals into the event
  table: a HotAPI 402 refusal (that wallet is empty at that
  moment; the next run reads HotAPI as zero) and a
  Replicate insufficient credit error (the ledger estimate
  is zero from that moment).
- Not checkable (listed in the code and skipped): the key
  holders whose balance method was not verified in the
  inventory (Higgsfield, FrameHush, ToAPIs, YouArt, Vidu,
  MiniMax, Runway, PiAPI, VidLab).
- State lives in the D1 database `moonfactory-balance-watch`
  (table `provider_state`, one row per provider). The
  alerted flag is written only after an email sends, so a
  failed send retries on the next run. The flag clears when
  the balance rises back above the level, so a top up
  re-arms the alert.
- Email sends through the Cloudflare Email Sending binding
  from noreply@moonfactory.app to help@moonfactory.app
  only. On the free setup the destination must be a
  verified destination address in the account. The address
  was created on 2026-12-30 and stays unverified until the
  confirmation link in that mailbox is clicked. Sends fail
  until then, and because flags are only written after a
  successful send, the first real alert goes out on the
  first run after verification.

## Secrets

Provider keys are Worker secrets, set from the
moonfactory-providers store through the in-secret method.
They are never in this repo and never logged. Names:
WAVESPEED_API_KEY, EACHLABS_API_KEY, UNIFICALLY_API_KEY,
KIE_API_KEY, NOVITA_API_KEY, COMETAPI_API_KEY, BEATAPI_KEY,
WIRO_API_KEY, WIRO_API_SECRET, SPICYAPI_API_KEY,
OPENROUTER_API_KEY, HOTAPI_API_KEY,
MOONFACTORY_MONID_API_KEY, FAL_BILLING_KEY (a fal BILLING
or READONLY preset key, separate from the inference key),
and RUN_KEY (guards the on-demand run route below). The
app writes its event rows with the scoped Cloudflare token
in the moonfactory-balance-watch Modal secret (Workers
Editor and D1 Write on this account only).

## Running it by hand

POST to `/run` with the header `Authorization: Bearer
<RUN_KEY>`. Add `?dry_run=1` to evaluate against the live
balances and return what a crossing would email while
sending nothing and writing nothing. Without it the run is
live and sends on a crossing.

## Cost

Workers Free and D1 Free cover this easily. One run makes
ten balance reads in two batches of five (inside the free
plan's subrequest and connection limits), a few D1 row
writes, and at most one email. The cron runs about 1,440
times a month.
