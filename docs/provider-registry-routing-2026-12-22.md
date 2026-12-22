# Moonfactory permanent model registry and routing system

December 22, 2026. Branch `registry-routing-2026-12-22`, built
from main tip 662fc60. Implementation phase after the closed
audit; built entirely from the final audit package and Jack's
implementation handoff. **Nothing is activated: no merge, no
deploy, no production change, no provider call, no spend.
MODAL SPEND: NONE AUTHORIZED.**

## What was added (the whole diff — purely additive)

| File | What it is |
|---|---|
| `platform/provider_registry.py` | The registry + routing engine. Stdlib only, no Modal/FastAPI imports, so it runs and tests anywhere. |
| `platform/build_provider_registry.py` | Offline builder that derives the registry data from the audit snapshot + handoff CSVs. Rebuild data there, never by hand. |
| `platform/provider_registry_data/` | The built registry: `products.json`, `routes.json`, `quotes.json`, `lanes.json`, `channels.json`, `supplemental_routes.json`, `balances.json`, `meta.json`. |
| `scratch/check_provider_registry.py` | Regression suite, simulated submissions only. 46 checks, all passing. |
| `docs/provider-registry-routing-2026-12-22.md` | This file. |

No existing file is modified. The studio's `platform/registry.py`
(capability descriptions for the composer) is untouched; this is
the provider/route layer beneath it that the audit's
implementation plan named first.

## What the registry holds

- **11,320 catalog products, classified** — by record kind
  (9,731 unique model builds, 932 quality tiers, 325 operation
  records, 232 endpoint records, 69 non-model records, 17
  workflows, 8 asset listings, 3 utilities, 3 admin endpoints)
  and by owner state (841 live, 74 branch-only, 10,351 proposed,
  54 not carried). A customer-facing model count may only be
  derived from the 9,731 unique model builds; the audit's
  "10,449 addable" figure was a mixed register (10,347 proposed
  + 48 branch-only + 54 not carried), and the four proposed
  records absent from that register are named through the
  handoff's exception list (106 membership exceptions ingested).
- **15,021 routes** inventoried with provider, endpoint,
  modalities, and status.
- **5,437 priced quotes with evidence classes kept separate**:
  46 account quotes, 5,391 public leads. Code estimates live in
  the lane code-cost table (with the 116 input-duration
  corrections applied); actual charges are not in this build at
  all. No class is ever merged into another.
- **Per-revision lane dispatch** (204 main lanes, 233 branch
  lanes), derived from each revision's own dispatch code fixture
  at build time — never keyed by audit job numbers. The main-only
  restored submit paths and the 44 restored branch paths are
  applied to their own revisions. Every mode endpoint carries a
  provenance tag (`dispatch_code`, `code_cost_record`, or
  `unresolved`); an unresolved endpoint blocks any savings claim
  for that mode.
- **FrameHush channels** (14 records; #58/#60 structured with
  capability vectors), **the five supplemental route records**
  (SpicyAPI Kling 3.0 ×3, UnificAlly ElevenLabs TTS, UnificAlly
  nano-banana), and the **funding snapshot** (runtime eligibility
  seed only).

## How routing decides

`route_request()` takes a request in the exact shape that would
be sent to an adapter (lane, revision, mode, resolution, audio,
output/input seconds, reference kind, controls, output count,
chars) and returns a decision:

1. **Current route first.** The revision's dispatch endpoint is
   resolved from its own code before any price is compared. A
   missing endpoint (Vidu Q3's `novita::`) ends the matter: no
   saving can be claimed.
2. **Compatibility is strict.** A candidate must match on model,
   operation, build, required inputs, controls, resolution,
   sound, duration, and output count. Missing metadata makes it
   *unverified* on that dimension, never assumed compatible.
   A route that requires an image the request does not carry is
   incompatible.
3. **Pricing uses the captured shape**: per-second output-only,
   per-second with a with-video rate (FrameHush #58; input
   seconds free), BeatAPI-style input+output billing, VidLab's
   reference formula `max(output + reference, ceil(ratio ×
   output))` at the +video_input rate, per-image, per-1,000
   characters, flat, and per-job minimums. An unknown input
   billing shape with input seconds attached is unresolved,
   never assumed free.
4. **Same-endpoint parity.** A candidate that IS the current
   dispatch endpoint is marked `same_endpoint` and can claim no
   saving. This is the mechanism behind the handoff's corrected
   branch numbers, reproduced in the data build: of the 44
   restored branch rows, 40 carried cheaper flags before
   restoration and 6 survive (the seedance25_unc text rows,
   whose restored endpoint genuinely differs).
5. **Evidence discipline.** Only a compatible, endpoint-resolved
   **account quote** on an enabled route can be *recommended*.
   Public leads are reported as leads, never switches. Code
   estimates price the current route only.
6. **Owner rules before ranking.** The standard Seedream 5.0
   Pro lane is pinned (its uncensored twin ranks independently);
   MAGI-2 is never chased; Meta Muse products (21, matched by
   the `meta-muse-` catalog prefix) are legal-restricted and
   never candidates; FrameHush #58/#60 are disabled candidates —
   priced and reported, never recommended. Channel 60 excludes
   first frames, frame pairs, edits, and extension, and its
   video-mode jobs are quarantined until the operation is
   established (a reference video is distinct from a video
   edit). On both channels, an explicit audio on/off request is
   unverified — the captured audio description is general and
   the branch lane controls expose seed alone — so those
   requests leave the channels ineligible until the payload is
   demonstrated. The Wan 2.6 Flash text/video dispatch conflict
   (the captured VidLab schema requires an image) is flagged on
   every affected decision, never silently rerouted.
7. **Funding is runtime-only.** Eligibility is a pure function
   of the balances handed in: zero balance makes a route
   runtime-ineligible for a job it cannot cover, billing not set
   up blocks, a free allowance admits, an unknown balance does
   not block. A top-up restores eligibility with the same
   registry — no rebuild, no redeploy. Funding never removes a
   registry entry.
8. **Shadow mode only.** `selected` is always the current
   dispatch route (fallback parity is structural: the suite
   asserts it for every lane and mode on both revisions).
   Passing `activation=True` raises. Activation is a separate,
   future, owner-approved step.

## Discrepancies resolved during implementation

- **Branch savings collapse, reproduced.** Restoring the 44
  branch dispatch paths drops their cheaper flags 40 → 6 within
  the supplied rows (handoff's full rerun: branch flags 54 →
  20, combined ranking 10 → 6). The four audit-package priority
  entries that do not survive are exactly the same-endpoint
  cases; the router now makes that class of false flag
  impossible by construction.
- **Catalog counts reconciled.** The 10,449 mixed register is
  decomposed and classified (see above); the owner catalog's
  10,351 proposed records are the inventory, with the four
  register-absent records identified.
- **FrameHush #58/#60 rates structured** from the Dec 22
  signed-in capture (account rates, default group), superseding
  the unattributed formatted-string rates: #58 720p $0.016/s,
  1080p $0.069/s, with-video $0.032/$0.14, input seconds free;
  #60 720p $0.05/s, 1080p $0.08/s, 4K $0.10/s, output seconds
  only for every job shape.
- **Per-revision truth.** The branch revision's own code
  already dispatches Seedance 2.6/2.6 Flash to FrameHush #60/#58
  while main dispatches to BeatAPI. The registry keeps the
  revisions separate and scopes every ranking to one revision,
  so neither fact contaminates the other.
- **Seedream 5.0 Pro endpoint provenance.** The dispatch maps
  leave the lane's endpoint blank; it is filled from the
  code-cost dispatch record and tagged `code_cost_record`,
  never silently treated as dispatch-code truth.

## Remaining blockers

1. **FrameHush #58/#60 audio payload** — branch controls expose
   seed alone; until someone demonstrates generate_audio on/off
   reaching the supported payload, both channels stay ineligible
   for explicit audio requests (and disabled regardless).
2. **Channel 60 video operation** — reference video vs edit is
   unestablished; the six video-mode jobs stay quarantined.
3. **Kling identity split** — SpicyAPI's `kling/3.0/*` routes
   are recorded but price no job; the lane product is
   `kling-v3` (ToAPIs). Owner left the split in place Dec 21.
4. **Wan identity split** — `wan-2-6-flash` vs `wan2-6-flash`
   stay separate products.
5. **Wan 2.6 Flash dispatch conflict** — main routes text jobs
   to a VidLab endpoint whose schema requires an image
   (jobs j1201–j1204 class). Flagged by the router; the product
   decision is the owner's.
6. **Vidu Q3 endpoint** — main dispatch resolves to `novita::`
   (no endpoint). No comparison is possible until the real
   endpoint is established from code.
7. **UnificAlly identity** — the signed-in account displays
   magrifywebsites@gmail.com; records say the account was
   created via GitHub under support@magrify.com; the OAuth
   provider is unconfirmed. Its prices are public list only.
8. **UnificAlly product splits** — ElevenLabs TTS prices are
   captured but the lane dispatches under product
   `tts-eleven-v3` while the inventory product is `elevenlabs`;
   no evidence ties them. The nano-banana price row carries a
   page-URL endpoint form that does not map to the inventory
   route. Both stand as unmapped evidence, by design.
9. **Unresolved lane endpoints** — 157 main and 169 branch
   lane-mode endpoints could not be resolved from the dispatch
   derivation; those modes can carry no savings claim until the
   endpoints are established from code.
10. **Uncosted picker lanes** — Hunyuan 1.5, LTX 2.5
    Uncensored, Wan 2.2, Wan 2.2 Uncut have no code rate
    anywhere; they stay listed and unpriced.
11. **Snapshot expiry** — Wiro's 32 scheduled price rises take
    effect Dec 23, 2026, 17:00 UTC; SpicyAPI/Wiro quotes are
    snapshots with evidence dates. The engine does not yet drop
    expired snapshots from ranking; the re-capture is scheduled
    (WI-2), and expiry enforcement belongs with it.
12. **Repo app test environment** — the repo's app-level
    scratch checks import FastAPI/Modal, which are not installed
    in this VM, so they cannot run here (true on main as well;
    this branch modifies no existing file). The registry suite
    is stdlib-only and runs anywhere.

## Tests

`python3 scratch/check_provider_registry.py` — 46 checks, all
passing, simulated submissions only: registry integrity and
classification counts; fallback parity across every lane/mode
on both revisions; BeatAPI preservation with FrameHush #58/#60
as disabled candidates at the captured prices; channel 60
exclusions and quarantine; channel 58 with-video pricing; the
audio-unverified rule; the Seedream pin and the uncensored
lane's independence; MAGI-2 no-chase; the missing-endpoint and
Wan-conflict rules; same-endpoint parity and the 44-row branch
reproduction; zero-balance ineligibility and top-up restoration
against the same registry; the input-billing shapes including
the VidLab formula and its floor; missing-metadata and
required-image discipline; public leads never becoming
recommendations.
