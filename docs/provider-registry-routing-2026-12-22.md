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
12. **Repo app test environment** — RESOLVED by the
    integration pass (below): a pinned modal-venv inside the
    worktree runs the app-level checks; the environment gap no
    longer blocks verification.
13. **Lab marks for the two new lanes** — the FramePack and
    TBC marks in platform/cinematic/logos are simple
    monograms drawn for this pass so the frontend lab
    resolver covers both lanes. Genuine brand assets were
    not in the repo and should replace the monograms when
    sourced.
14. **Final suite classification (Dec 22, 2026)** — of the
    205 repo scratch checks plus the registry and journey
    suites, every failure seen on this branch is either fixed
    here or fails identically on pristine main 4726891 in
    this environment. The 13 pre-existing failures on main:
    cinematic_redesign, cross_container_claims, customer_copy,
    default_models, footer_center, hashed_logos, legal_pages,
    library_recent, oauth_dialog, qa_followup,
    x_telegram_auth, and image_character_elements plus
    mcp_preflight_audio_stale, whose harness gaps this branch
    also repairs so both pass here. check_output_classifier
    and check_poster_guarantee exceed the 120 second per
    check budget in this VM on main and on this branch alike
    (model files and onnxruntime are absent here); those are
    environment limits, not regressions.

## Application integration (Dec 22, 2026, second pass)

Jack's verdict on the first pass: the foundation was built but
nothing in the application used it. This pass wires the
registry into the application itself, on this branch, with
production activation still disabled.

### OpenRouter 33 reconciliation

The audit's final inventory holds 15,054 route keys; the first
registry build held 15,021 because it built routes from
route_status.csv, which descends from
expansion/final_inventory.csv — a file that never carried the
33 OpenRouter video-catalog routes. They exist only in
inputs/inventory.jsonl (with the status text "listed in
OpenRouter video catalog; priced in pricing_formulas.csv;
route row absent from expansion/final_inventory.csv") and in
the quote table (157 public-lead rows across 35 OpenRouter
video endpoints; 155 of them belong to these 33 routes). The
builder now reconciles from the inventory itself: every
inventory route key missing from route_status.csv is restored
with its endpoint verbatim, its priced_rows counted from the
quote table, and its provenance recorded. The registry ends at
15,054 routes, full parity. meta.json carries the
reconciliation route by route (openrouter_reconciliation):
alibaba/happyhorse-1.0, alibaba/happyhorse-1.1,
alibaba/happywan, alibaba/happywan-prime, alibaba/wan-3.0,
alibaba/wan-3.0-prime, black-forest-labs/flux-3-1-video,
black-forest-labs/flux-3-video,
black-forest-labs/flux-video-edit,
black-forest-labs/flux-video-upscale, bytedance/seedance-2.0,
bytedance/seedance-2.0-fast, bytedance/seedance-2.0-mini,
bytedance/seedance-2.5, bytedance/seedance-2.5-flash,
bytedance/seedance-2.6, google/veo-3.1, google/veo-3.1-fast,
google/veo-3.1-lite, heygen/avatar-iv, heygen/heygen-avatar-6,
heygen/heygen-avatar-6-turbo, heygen/heygen-video-1,
meta/muse-video-2, minimax/hailuo-2.3, minimax/hailuo-3,
minimax/hailuo-3-max, runway/aleph-2, runway/gen-4.5,
tbc/mischief-1, x-ai/grok-imagine-video,
x-ai/grok-imagine-video-1.5, x-ai/grok-imagine-video-1.5-lite.
Aliases: inputs/aliases.csv carries no OpenRouter rows, so
these endpoints have no documented alias forms; the same
products' routes on other providers are recorded per route as
sibling routes, never merged — identities stay separate. One
data quirk preserved as found: the inventory's canonical name
for runway/gen-4.5 is "runway-gen 4-5" (with a space).

### The bridge: platform/registry_bridge.py

A failure-tolerant bridge between the application and the
engine. If the registry data cannot load, every bridge call
returns None/empty and the application behaves exactly as it
did without it; problems are recorded on the module, never
raised into a customer request. It exposes shadow_decision
(the router's decision for one validated request, built from
the application's own _api_job_params output so the router
judges the exact composition the job will run), picker_entry
(the full registry record, server-side), picker_entry_served
and customer_summary (the customer-safe projections below),
lane_warnings (registry compatibility warnings), and
catalog_summary. Activation is never requested:
provider_registry raises on activation=True in this build.

### What is wired where (platform/app.py unless named)

- Imports and packaging: app.py imports registry_bridge; both
  Modal images (the app image and the clip image) package
  provider_registry.py, registry_bridge.py and
  provider_registry_data/.
- Picker (GET /api/config): every model entry carries the
  registry's served record for its lane (category, state, the
  mode names it carries, the owner rule that binds it), and
  the payload carries a provider_registry summary (11,320
  products, 15,054 routes, 5,437 quotes, posture shadow).
- Pricing (GET /api/pricing): every per-second lane entry
  carries the same served registry record; the payload
  carries the same summary.
- Quotes: the per-second quote (quote_job_core, behind both
  /api/jobs/quote and /api/v1/quote), the image quote
  (quote_image_core, wrapping _quote_image_core_base) and the
  audio quote (quote_audio_core) each carry the router's
  decision as a customer-safe summary (posture, whether a
  cheaper compatible route exists, the saving, how many
  candidates were considered, conflict count). The video quote
  also carries registry_warnings when the registry knows a
  conflict for the composition (the Wan 2.6 Flash text
  dispatch is the live example).
- Submission: create_api_job stamps the full shadow decision
  on the job record before submit_api_job runs; chain segments
  stamp their own decision in _chain_segment_done; image lane
  creates stamp theirs in create_image_core. The stamp is
  data: dispatch reads job["provider"] exactly as before, and
  the decision's selected route is that route by construction
  (fallback parity is structural, and the journeys check
  asserts it).
- Validation: _api_job_params stays authoritative; the
  registry adds warnings alongside it, never instead of it.
  New-lane validation uses the same machinery as every lane
  (duration steps and bounds, start-image-required,
  text/image-only, end-frame refusals).

Customer-surface rule (enforced by check_controls_final's
PRIVATE scan): served payloads never carry supplier names,
endpoints, route keys or money internals. That is why quotes
and picker entries carry projections, while full decisions
live only on internal job records (public_job is an allowlist
and does not pass them through).

### Lanes added by this pass

Three fal lanes the registry catalog held but the application
did not sell, wired end to end (picker entry, pricing rows,
controls entries, duration/resolution/aspect tables,
validation sets, FAL_ENDPOINTS, submit branches marked
PAYLOAD-UNVERIFIED, card taglines). Funding never gated them:
fal's balance is a runtime fact, not an implementation one.

- LTX 2.3 (ltx23): fal-ai/ltx-2.3 text and image endpoints;
  $0.08/$0.16/$0.32 per second at 1080p/1440p/2160p (sold as
  1080p/2K/4K); 6/8/10 second steps; native synchronized
  audio through the sound toggle; end frame accepted;
  prompt cap 5,000.
- FramePack (framepack): fal-ai/framepack, image only;
  $0.0333 per second at 480p, 720p at 1.5x; the schema counts
  frames (30–900 at an implied 30 per second), sold as 1–30
  whole seconds and submitted as num_frames = seconds x 30 —
  the frame-rate arithmetic is the schema's own and is
  recorded as an assumption in the submit branch; start image
  required; prompt cap 500; silent.
- Mischief 1 (mischief1): tbc/mischief-1/image-to-video;
  $0.005/$0.01 per second at 480p/720p; 3 and 5 second steps
  only; start image required; no aspect field (output follows
  the frame); silent.

The builder records the three in lanes.json as an integration
overlay (207 main lanes) with endpoint_source "dispatch_code"
and code-cost rows, and in meta.json under integration_lanes.
Product states in products.json remain the audit's.

### The parity merge

Main moved while this branch was being built: the parity
finishing pass merged at 4726891 (OAuth for Apple, ChatGPT,
Microsoft and SSO gated on credentials, five-language
coverage including settings labels and info pages, 184 model
taglines, the Top Models arena, the Higgsfield-pattern
footer, Characters). This branch merged main in (merge commit
ac52db4, no conflicts) and keeps all of it: the three new
lanes gained taglines to satisfy the finishing pass's rule
that every lane carries one, and the registry projections
were shaped so the finishing pass's customer-facing behavior
is unchanged. Overlap for the eventual merge of this branch
back to main: none outstanding — this branch already contains
main.

### Testing environment and simulated journeys

modal-venv (inside the worktree, git-ignored by the repo's
own rules) carries the production image's pinned set (Modal,
fastapi[standard]==0.165.0, requests==2.34.2, stripe==17.1.0,
pynacl==1.6.2, pillow==13.0.0, numpy==2.5.5); `import app`
and every app-level check now run in this VM. Two stale pins
that predated this work were repaired (the composer's
dedupePickerList wrapper in check_draft_models and
check_gemini_neon_lane). Two harness gaps the parity merge
shipped were repaired the same way (OAuth helper stubs in
check_controls_final; _extra_characters extraction in
check_controls_images_a) — both failed identically on main
4726891 itself.

scratch/check_registry_integration_journeys.py drives the
actual application cores (extracted from app.py, the repo's
own harness pattern) through five journeys with the provider
boundary stubbed: A) Seedance 2.6 Flash picker, quote and
simulated BeatAPI submission with fallback parity and the
disabled #58 candidate on the record; B) LTX 2.3 picker,
quote and simulated fal submission with the wired payload;
C) FramePack's start-image refusal and its num_frames
submission; D) the Wan 2.6 Flash registry warning on a text
quote; E) image and audio quotes carrying the summary, with
the Seedream pin verified on the full server-side decision.

## Defect fix pass (Dec 22, 2026, third pass)

Jack's independent review of the integration commit found
six defects. Each is fixed in the implementation, with a
regression test that fails on the reviewed commit and passes
here. MODAL SPEND: NONE AUTHORIZED; activation stays off;
nothing here merges or deploys.

1. **Incorrect routing (resolution dispatch).** The builder
   recorded MODEL_PROVIDER_OVERRIDES but nothing resolved
   them, so `current_route` named the lane's base provider at
   every resolution. The builder now resolves per-mode
   `resolution_routes` following app.py's own precedence
   (mode override first, then the resolution override, then
   the base provider), with endpoints from the dispatch maps
   or, failing that, agreement in the code-cost table
   (tagged; disagreement stays unresolved). The engine's
   `current_route` takes the resolution and consults the
   table. Enumeration on the registry's recorded mode basis:
   80 (lane, mode, resolution) configurations per revision
   across exactly 10 lanes (grok, kling4, ltx25,
   minimax_h3_max, seedance2, veo3_fast, veo3_lite,
   vidu_q3_mix, vidu_q4, wan25). Jack's exact cases hold:
   Seedance 2.0 at 720p is UnificAlly
   (bytedance/seedance-2.0-pro), Kling 4 at 4K is UnificAlly
   (kuaishou/kling-4.0-video), Grok at 720p is ToAPIs
   (grok-video-1.0). Endpoints for the override routes on
   seedance2 480p (CometAPI), ltx25 (Kie), vidu_q4 1080p
   (Vidu), vidu_q3_mix (Vidu), wan25 (Kie) and minimax_h3_max
   720p (CometAPI) are not in the captured maps; the provider
   attribution is correct and the endpoints stay unresolved,
   which by the standing rule means no savings claim.
2. **Incorrect cost estimates (duration scaling).** The
   code-cost table keys one fixture shape per lane/mode/
   resolution/audio with no duration dimension, and the
   router quoted the fixture cost verbatim (LTX 2.3 read
   $0.80 at 6, 8 and 10 seconds). The builder now derives
   `per_second_usd` on every output-billed row (3,488-row
   table audited: every output-billed row carries it, no
   input-billed row does), and the router prices the current
   route at the requested duration. LTX 2.3 at 1080p is
   $0.48 / $0.64 / $0.80 for 6 / 8 / 10 seconds. Input-billed
   fixtures at a mismatched shape price as not established
   rather than scaling wrong.
3. **Cheapest routing bug.** The recommendation picked the
   cheapest compatible candidate without comparing it to the
   current route, so a synthetic $80 account quote was
   recommended over Seedance 2.6 Flash's $1.285 current
   route. A recommendation now requires a strictly lower
   price than the current route's; at or above it the
   candidate is recorded `not_cheaper_than_current`, and
   with no established current price it is
   `saving_not_established`. The gate is a comparison, not a
   block: a genuinely cheaper compatible quote is still
   recommended (both directions are under test, with the
   expensive candidate fully funded, per Jack's case).
4. **Resolution pricing (FramePack, Mischief 1).** Both
   lanes charged per-resolution rates while their payloads
   carried no resolution, so identical payloads priced
   differently and fal served its default tier. fal's own
   endpoint docs (llms.txt, read 2026-12-22) settle it:
   FramePack's schema carries `resolution` (480p default;
   "720p generations cost 1.5x more than 480p generations")
   and `aspect_ratio`, over a $0.0333 per second base;
   Mischief 1's schema carries `resolution` (480p/720p,
   default 720p) priced $0.005 / $0.01 per second. The
   payloads now send the customer's pick, so the tiers
   differ in the request exactly as fal prices them; the
   recorded rates were fal's genuine tiers all along.
   Journey C proves the two Mischief tiers now produce
   different payloads and FramePack's carries its pick.
5. **Audio integration gap.** `create_audio_core` never
   stamped the routing decision. It now stamps the full
   shadow decision before dispatch, built from the create
   path's own prompt, references and controls, exactly as
   the video and image paths stamp theirs. Journey F runs
   the actual audio create core through the stubbed
   boundary and reads the stamp off the stored job.
6. **Registry integrity (whitespace).** The catalog CSVs
   join providers and route keys with "; "; the builder
   split without stripping, padding 3,751 of the 15,054
   route keys and 1,283 provider names with a leading space,
   and two charge units carried a trailing space. The
   builder strips on split and normalizes charge units (the
   engine's padded workaround entry is removed), and the
   registry suite now fails on any whitespace-corrupted
   reference and asserts every one of the 15,054 product
   route keys resolves exactly to a route inventory key.

**Catalog expansion.** Eight more fal lanes are wired end
to end from fal's own endpoint docs (picker, pricing,
controls, validation, submit payloads marked
PAYLOAD-UNVERIFIED): Grok Imagine Video, LongCat Video,
LongCat Video Distilled, LTX 2.3 Fast, FLUX 3 Max, MiniMax
Hailuo 02, MiniMax Hailuo 02 Pro and Gemini Omni Flash.
Main lanes 207 -> 215 in the registry; MODELS 112 -> 120 in
the application. Wan 2.7 and PixVerse V6 were candidates and
are deliberately not duplicated: the application already
carries both (Kie and VidLab routes), so their fal routes
compete as registry candidates. Hailuo 02's endpoint
renders at 768p and is sold as the platform's 720p tier,
the house convention for 768p lanes. Known unmodelled
costs, recorded rather than hidden: Grok's $0.002 image
input fee in image mode and Gemini Omni Flash's input
tokens at $1.50 per million. The catalog pin checks
(check_controls_final, check_controls_video_a,
check_inapplicable_fields) were updated for the new lanes
in their own documented pattern.

## Tests

`python3 scratch/check_provider_registry.py` — 91 checks, all
passing, simulated submissions only: registry integrity and
classification counts; the OpenRouter 33 reconciliation
(15,054 routes, endpoints verbatim, priced rows present, no
aliases documented); the integration-lane overlay (207 main
lanes, LTX 2.3 / FramePack / Mischief 1 endpoints resolved
from dispatch code, the LTX shadow decision selecting its fal
route at the code price); fallback parity across every
lane/mode on both revisions; BeatAPI preservation with
FrameHush #58/#60 as disabled candidates at the captured
prices; channel 60 exclusions and quarantine; channel 58
with-video pricing; the audio-unverified rule; the Seedream
pin and the uncensored lane's independence; MAGI-2 no-chase;
the missing-endpoint and Wan-conflict rules; same-endpoint
parity and the 44-row branch reproduction; zero-balance
ineligibility and top-up restoration against the same
registry; the input-billing shapes including the VidLab
formula and its floor; missing-metadata and required-image
discipline; public leads never becoming recommendations.

`modal-venv/bin/python scratch/check_registry_integration_journeys.py`
— the seven simulated customer journeys described above
(A-E from the integration pass; F, the audio create stamp,
and G, the eight expansion lanes, from this pass), all
passing, zero spend.

The repo's full scratch suite (218 check files) runs in
modal-venv; the integration pass's final numbers are recorded
in the delivery report for this branch. The two verify_*
scripts the parity pass added are live-proof scripts against
moonfactory.app and are not part of the offline suite.

## Registry ship and catalog expansion wave (Dec 22, 2026, fourth pass)

The registry integration merged to main (178c829) and
deployed to production the same day. Live proof, fetched
with a real owner session from inside Modal's network plus
direct live fetches: /api/config serves 118 video / 75
image / 19 audio models (212 picker entries) and the
registry summary (11,320 products, 15,054 routes, 5,437
quotes, shadow posture, activation off, 33 OpenRouter
routes reconciled). All nine integration/expansion lanes
are listed with rates and registry records; a quote on LTX
2.3 returns the shadow routing summary, and a create on it
returns 503 "This model is not open for jobs yet." The
finishing-pass surfaces (Get Started, language switcher,
Top Models, footer, Characters) verified live unchanged.

The expansion wave then added six VidLab video lanes on
branch catalog-expansion-2026-12-22, all wired end to end
from VidLab's captured catalog (GET /v1/models, audit
capture of 2026-12-21): Wan 4 Preview, Wan 4 Prime,
Seedance 2.5 Priority, Wan 2.7 R2V, Gemini Omni, and Vidu
Q4 Preview. Each carries its base per-second rates, its
+video_input reference rates where the catalog publishes
them, its published durations, aspect sets, reference
caps, prompt limits, controls, and audio posture. All six
sit in UNPROVEN_LANES: listed and quotable, real
submissions disabled until Jack authorizes them. Payloads
are PAYLOAD-UNVERIFIED. Registry lanes 213 -> 219 through
the builder overlay; video shelf 118 -> 124.

Deliberately not lanes in this wave: Gemini Omni 1.2
Flash on VidLab (the build is already sold as omni12; the
VidLab route competes as a registry candidate), Wan 2.7
Video Edit (its catalog entry requires a video input, a
mode shape the picker does not carry yet), Muse Video 2
(legal restriction stands), and the Seed Audio translation
and lip-sync kinds (no standalone lane shape for them yet).

## Catalog expansion wave 2: images (Dec 22, 2026, fifth pass)

Sixteen image lanes on branch
catalog-expansion-images-2026-12-22, wired end to end
from fal's captured endpoint schemas and prices (audit
expansion harvest of 2026-12-21): Ideogram V3, V2 and
V2A, Recraft V3 and V4.1, MiniMax Image 01, Bria FIBO 2,
Qwen Image and Qwen Image 2512, HiDream I1 Full, I1 Fast
and O1, Baidu ERNIE Image and ERNIE Image Turbo, Stable
Diffusion 3.5 Large, and Z-Image Base. Each carries a
picker entry with tagline and lab logo, per-image pricing
from the captured rates (flat rates stay flat; the nine
per-megapixel lanes sell 1024x1024 priced at the captured
per-megapixel rate times the size's exact 1.048576
megapixels, the native formula preserved at the sold
shape), controls taken from the captured schemas, and
registry overlay records on the audit's image code-cost
convention (keyed by sold size, no per-second rate). The
four aspect-ratio lanes (Ideogram V2, V2A, MiniMax Image
01, FIBO 2) sell their documented ratios as size keys and
the fal submit sends the pick as its aspect_ratio. All
sixteen sit in UNPROVEN_LANES: listed and quotable, real
submissions disabled until Jack authorizes them;
create_image_core now applies the same 503 gate the video
path applies. Payloads are PAYLOAD-UNVERIFIED. Registry
lanes 219 -> 235 through the builder overlay; image shelf
75 -> 91 in /api/config (90 lanes in pricing).

The VidLab image catalog needed no new lanes: every
VidLab image build with captured per-image pricing was
already sold as a lane through another route, with the
VidLab routes registered as competing candidates.
Deliberately not lanes in this wave: GPT Image 1 (VidLab
still lists it, but Jack ordered the lane removed on
2026-11-25 because OpenAI shut the model down on
2026-10-23; the removal stays pinned in
check_gpt_image1_retired.py), the fal Gemini image
endpoints (the same builds the nano_banana lanes already
sell; their routes compete as registry candidates),
Meta Muse image products (legal restriction stands),
Nano Banana 3 SVG (an SVG-layer output shape the image
picker does not carry), Higgsfield Soul on VidLab (its
identity against the soul2 lane is unresolved), Sana
(sub-cent per-image cost at the sold sizes), FLUX 1 Dev
(overlaps the FLUX LoRA lane's build), and the
utility, upscale, eraser, LoRA-training and
endpoint-variant records, which stay in the register as
unintegrated catalog.

## Catalog expansion wave 3: video (Dec 22, 2026, sixth pass)

Nine video lanes on branch
catalog-expansion-video2-2026-12-22, wired end to end
from fal's captured endpoint schemas, pricing overrides
and billing records (audit expansion harvest of
2026-12-21). The harvest is the only complete
machine-readable spec source at scale: the other
providers' captures (Kie, WaveSpeed, EachLabs, Novita,
BeatAPI, SpicyAPI, Wiro, CometAPI, HotAPI, OpenRouter,
Replicate) are pricing rosters without parameter-level
specs, so no lane could be wired from them honestly this
wave, and the VidLab catalog was already exhausted by
wave 1 and the earlier shelves. The nine:

- HeyGen Video (heygen/heygen-video text, image and
  reference endpoints): 480p 2.0c/s, 768p 3.5c/s sold as
  the 720p tier, 1080p 7.5c/s, 2K 7.5c/s; reference mode
  carries its own rates (2.5 / 5.0 / 8.0 / 9.5c/s) in
  pricing.py's variant table with no input billing.
  Durations 5 to 30, six aspect ratios (plus adaptive in
  reference mode), seed and prompt polish controls,
  prompt cap 32,000, sound always made.
- Veo 3 and Veo 3 Fast on fal (fal-ai/veo3 and
  fal-ai/veo3/fast): the fal route for Google's Veo 3
  generation, distinct lanes from the shelf's Veo 3.1
  pair. Audio postures priced apart (Veo 3 $0.20 off /
  $0.40 on per second; Fast $0.10 / $0.15), durations
  4/6/8 as fal's string shape, end frames and image
  references like the shelf's Veo lanes.
- PixVerse C1 (fal-ai/pixverse/c1): with-audio rates
  360p 4.0, 540p 5.0 sold as 480p, 720p 6.5, 1080p
  12.0c/s; without-audio 3.0 / 4.0 / 5.0 / 9.5c/s in the
  PixVerse silent table; sound rides fal's
  generate_audio_switch field; references ride
  image_references. Durations 1 to 15, eight ratios.
- MiniMax Hailuo 02 Fast
  (fal-ai/minimax/hailuo-02-fast/image-to-video): image
  only, 512p at 1.7c/s sold as the 480p tier, durations
  "6"/"10" as strings like the Hailuo 02 pair, prompt
  required, silent.
- FramePack F1 (fal-ai/framepack/f1): image only,
  num_frames at 30 frames per second like the base
  lane; fal's captured billing carries one price
  (3.33c/s) with no resolution split, so both tiers
  carry it — the base FramePack lane's documented 720p
  premium does not appear in F1's record and is not
  invented here.
- Vidu Q1 (fal-ai/vidu/q1): flat $0.40 per generation
  at its one shape (5 seconds, 1080p) in every mode; an
  end frame dispatches to the family's start-end
  endpoint; seed and movement controls (the style
  select is not exposed because the start-end endpoint
  publishes no style field); fal's harvest marks the
  reference endpoint as still rolling out, and the
  reference endpoint's bgm toggle is not exposed.
- Kandinsky 6 Pro (fal-ai/kandinsky6-pro): flat per
  generation at the default shape (5 seconds, 480p, 50
  steps, no upscale), $1.35 text and $1.40 image; the
  flat table is keyed by resolution, so it carries the
  higher figure as the governing cost, and the steps
  and upscale fields that would raise the price stay
  unexposed. Sound, seed and negative controls.
- LTX Video 13B Distilled
  (fal-ai/ltxv-13b-098-distilled): 2.0c/s at 480p and
  720p; num_frames at the schema's default frame_rate
  of 24, so durations sell as 1 to 60 whole seconds;
  seed and negative controls; silent.

Each lane carries a picker entry with tagline and lab
logo (HeyGen and Kandinsky Lab wear monograms drawn for
this pass, heygen.svg and kandinsky.svg, until genuine
brand assets are sourced; the other seven resolve
through the existing prefix rules), pricing from the
captured rates with native billing formulas preserved
(per-second, audio-posture and flat shapes kept as
captured), controls, duration, resolution and aspect
sets, reference caps, prompt limits, submission wiring
and registry overlay records. Registry lanes 235 -> 244
through the builder overlay; the video shelf grows by
nine in /api/config. All nine sit in UNPROVEN_LANES:
listed and quotable, real submissions disabled until
Jack authorizes them; payloads are PAYLOAD-UNVERIFIED.
Journeys grow a Journey M (picker entry, priced quote
with shadow summary, bridge decision, simulated
submission payload shapes, 503 refusal at the closed
gate), and the registry suite pins the new lanes'
endpoint resolutions and bridge prices.

Deliberately not lanes in this wave: the audio-driven
avatar family (OmniHuman v1, v1.5 and v2, HeyGen Avatar
IV, VEED Fabric 1.0, Kling AI Avatar v2 Standard and
Pro) — output length is driven by the customer's audio
file and no captured duration bound exists anywhere in
the harvest or the registry, so a per-second quote
cannot be formed honestly in the current
duration-picker shape; HeyGen Avatar 6 (its captured
billing unit is "units" with no established
denominator) and the asset-based digital-twin endpoints
(they require a trained twin id); the fal Hailuo 2.3
tiers (Standard duplicates the sold hailuo23 build,
2.3 Fast duplicates hailuo23_fast, and Pro's text schema
has no captured duration set); Ovi (resolutions are raw
pixel dimensions with no house-tier mapping and no
duration parameter); the MiniMax video-01 family (flat
per-video legacy builds with no captured duration or
resolution sets); fal's per-video-flat LTX 0.9 endpoints
(only the per-second 098 build is wired; the flat
figures do not scale with length in captured billing);
Mischief 2 (held by the Dec 22 frontier sweep: adapter
derivative, fal expiry conflict, OpenRouter terms
unverified); Meta Muse Video 2 (legal restriction
stands); duplicate builds whose fal routes stay
registry candidates (HappyHorse 1.0 and 1.1, HappyWan,
Wan 2.5, 2.6 and 2.7, the Seedance fal token-priced
routes, Kling v4, 4.5 Preview, O1, 2.5 Turbo, 3 Turbo
and Motion Control, the Grok Imagine fal endpoints,
the Gemini Omni Flash v1.1 and v1.2 fal endpoints, the
Veo 3.1 fal endpoints, the PixVerse v6 and v7 fal
routes, the LTX 2.3 22B per-megapixel endpoints and
FramePack FLF2V); and the video-to-video utilities
(upscalers, erasers, lipsync, dubbing, extend and edit
endpoints, Bria, Topaz, sync.so, Descript, LatentSync,
VEED utilities, ffmpeg-api), which have no standalone
lane shape and stay in the register as unintegrated
catalog, per the wave 1 precedent.

## OpenRouter dispatch wiring (Dec 22, 2026, seventh pass)

Jack approved wiring real OpenRouter dispatch for the 32
reconciled OpenRouter video routes that had no dispatch path
("APPROVE" -> "Wire the 32 OpenRouter routes"). Before this
pass, exactly one of the 33 reconciled routes could dispatch:
alibaba/happyhorse-1.1, the HappyHorse lane's own route, and
even it posted a model id hardcoded inside
submit_openrouter_job. The other 32 were inventory and leads
only.

What is wired now:

- **Route dispatch bindings (registry_bridge).**
  `route_dispatch(route_key)` resolves any of the 33
  reconciled routes to the application's OpenRouter videos
  adapter (submit_openrouter_job / mirror_openrouter_status
  against openrouter.ai), with the model id taken from the
  route's own registry record (its endpoint, verbatim).
  `openrouter_route_bindings()` returns all 33.
  Non-reconciled routes (the OpenRouter LLM catalog, every
  other provider) have no route-level binding; their
  dispatch stays the lanes' own recorded routes.
- **Route-driven submit (app.py).** A module-level
  OPENROUTER_MODEL_IDS table names the model for each lane
  dispatched through OpenRouter (happyhorse today), in the
  BEATAPI_MODEL_IDS / YOUART_MODEL_IDS pattern.
  submit_openrouter_job now posts the job's own route model:
  the provider_model stamped on the job first, then the lane
  table, then the HappyHorse 1.1 id the first pass hardcoded.
  create_api_job stamps provider_model from the bridge
  binding for the shadow decision's selected route whenever
  the job's provider is OpenRouter, so the wired path is
  generic: any job dispatched on a wired OpenRouter route
  posts that route's model id. For HappyHorse the stamp is
  alibaba/happyhorse-1.1 and the payload is byte-identical
  to before (Journey N proves it at the stubbed boundary,
  and proves a job stamped with bytedance/seedance-2.5's
  binding posts that model id through the same adapter).
- **The gate, evaluated per route (registry_bridge.**
  `route_dispatch_status`**)**. Registered, dispatch-wired,
  legal-restricted, enabled, proven, priceable, funded --
  the registry's standing rules at route level. A route is
  dispatch_ready only when every gate passes. Today's
  verdicts: **0 of the 32 are dispatch-ready, and the wiring
  opens none of them.** Every one of the 32 is gated first
  by evidence: all 149 quote rows behind the 33 routes are
  public leads, and a lead never proves a route (an account
  quote or a real charge does; that takes a proof job, which
  takes the owner's spend approval). On top of the evidence
  gate: the six ByteDance Seedance routes (2.0, 2.0 Fast,
  2.0 Mini, 2.5, 2.5 Flash, 2.6) and the converted-SKU
  routes (the Black Forest Labs FLUX video family, the
  x-ai Grok Imagine family, Runway Aleph 2 and Gen 4.5,
  Mischief 1) carry charge units the engine's price shapes
  cannot price (video_token; "USD (converted from cents
  sku)"; image_input; generation_minimum), so no price can
  be established for them either. The per-second routes
  (HappyHorse 1.0, HappyWan and HappyWan Prime, Wan 3.0 and
  3.0 Prime, the Veo 3.1 trio, the HeyGen four, the MiniMax
  trio) price and are funded (the OpenRouter snapshot holds
  $8.30 spendable with billing set up) but remain
  evidence-gated. meta/muse-video-2 is legal-restricted
  outright: registered and wired on the record, never a
  dispatch candidate. The HappyHorse 1.1 route itself is
  live as its lane's current dispatch route
  (current_route_of: happyhorse); its own gate record reads
  the same public-lead evidence as its siblings, which is
  why no NEW route can claim readiness from it.
- **Creates still refuse.** Nothing about the create path's
  gates changed: unproven lanes refuse before any charge
  (Journey N re-proves it on mischief1, whose product
  carries a wired OpenRouter route), shadow posture is
  untouched, and activation still raises. The
  OPENROUTER_API_KEY the HappyHorse lane uses was verified
  present in the moonfactory-providers secret store (names
  only, via the repo's key-names probe); the bindings reuse
  that same key reference through PROVIDER_KEY_ENV.

Tests: the registry suite gains the binding and gate
assertions (33 bindings, each posting its own route's model
id; the 32 gated with public-lead evidence; Muse Video 2
restricted; HappyHorse current-route), and the journeys gain
Journey N (bindings, the HappyHorse create with the stamped
model and the unchanged payload, the alternate-route submit,
the refused create). MODAL SPEND: NONE AUTHORIZED -- no
provider call of any kind was made; verification is quotes,
code paths, and refused creates only.
