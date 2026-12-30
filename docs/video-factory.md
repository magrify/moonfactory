# Moonfactory video factory: the 4 layers

Built 2026-12-30 from David Roberts' @recap_david video factory
article (Dec 28, 2026), on Jack's rules: Moonfactory's own
models are the engine, no paid tools, no spend
without approval, drafts and approval before any publish.

MODAL SPEND: NONE AUTHORIZED for the build. Everything below
was verified zero-spend (unit checks with stub cores, payload
and quote shapes only).

## What existed, what was built

| Layer | Before | Now |
|---|---|---|
| 1. Discovery | Missing: no outlier search, no corpus, no swipe file | Built: `platform/factory.py` + `/api/factory` endpoints + MCP tools + CLI |
| 2. Scripting | Partial: `plan_scenes`, the drama draft, the shorts topic writer, prompt help — no voice profile, nothing corpus-fed | Built: voice/business profile (business.md), corpus-fed deterministic script builder on the same endpoints/tools |
| 3. Production | Have: Create/Clip/Clone/3D, Shorts, Drama, templates (HyperFrames lane is Moonfactory's own), the full generation catalog, Characters/Soul, MCP/CLI workflows | Wired in: `factory_plan` turns a script's beats into per-scene job bodies on the live catalog and quotes each through the shared quote core |
| 4. Distribution | Missing: gallery + download only | Built: the Post flow (below) — per-platform drafts, a queue, approve step, and direct publish to the user's own accounts: YouTube and LinkedIn connect flows live (Wave 1), the other platforms' connections not built yet; the $0 hosting route is ready |

## Layer 1: Discovery (cost $0)

Providers, in the order the factory page lists them:

- **Pasted links and candidates** ($0, works now): paste post
  links with views and the creator's normal views, or save one
  link at a time to the swipe file.
- **Your agent's free search** ($0, works now): an agent with
  Agent Reach (repaired 2026-12-29) or social/web search finds
  posts on TikTok, Instagram, YouTube, X, and Reddit, reads the
  numbers, and hands candidates to `find_content` (MCP), the
  CLI (`factory find`), or the paste box.
- **Social discovery search** ($0 inside free limits): the
  free TikTok / YouTube / Reddit search tools, 50 calls/hour
  and 200/day shared. Ready: Moonfactory's own platform key
  is in the platform secret.

Scoring is measured, not vibes: a candidate is an **outlier**
at 3x or more of the creator's normal views with at least
10,000 views. Ranking is outliers first, then corpus pull
(deterministic keyword overlap between the candidate and the
user's yes/no reasons — the method is named on every result),
then raw ratio.

Judging is the loop: yes/no plus one sentence why, on the
factory page or through `judge_content`. Every judgement is
one corpus line; the corpus exports as `corpus.jsonl`
(Download button on the page, `/api/factory/corpus.jsonl`),
the search log as searches (same JSONL shape in the record),
and the profile renders as business.md. Back the corpus up:
it is the asset.

**Not wired, on purpose:** Klint (the article author's paid
product), Neon, and Hyperframes-the-service are not
dependencies anywhere. Jack's rule: no paid tools; free
alternatives above cover discovery, and Moonfactory's own
template lane covers the editing the article buys from
Hyperframes.

## Layer 2: Scripting (cost $0)

`factory_script` / `POST /api/factory/script` turns an idea
(title, hook, points) into a script from the account's voice
profile (tone, phrases, avoid list, hook style, call to
action) and the hook patterns of corpus yeses. The builder is
deterministic and labels its method
(`deterministic_voice_template`); it is not an external
scripting service. The output is a narration script ready for
a Shorts job or a Create speech script, beats ready for
`plan_scenes`, and a video prompt for the production plan.
Moonfactory's existing draft text routes (the shorts/drama
drafting chain, free default Nemotron 3 Ultra 550B) remain the
in-studio drafting surface; the factory script stands on its
own when they are dark.

## Layer 3: Production (Moonfactory lanes only)

`factory_plan` / `POST /api/factory/plan` plans a script on
the **live catalog**:

- Video per scene: **Seedance 2.5** (id `seedance`) by
  default — the flagship default — or the cheapest capable
  lane with `strategy: "cheapest"` (priced by the platform's
  own rate table). Scenes are 9:16 job bodies with the beat's
  spoken line as the speech script.
- Cover/thumbnail: **Nano Banana Pro** (id
  `nano_banana_pro`) by default, cheapest image lane under
  the cheapest strategy.
- Voice: the lane's native speech where it has it, otherwise
  the house **Kokoro voiceover** stage; a saved **Character /
  Soul ID** from the Library can ride any scene as its
  reference, exactly as in Create.
- Sound: the house music bed on every finished video, or an
  audio lane from the catalog (ACE-Step and friends).
- Editing: Clip (long video to captioned vertical clips),
  Clone, and the template lane are the production editors,
  unchanged.

Each scene is quoted through the shared quote core; the plan
returns per-scene quotes and a total only when every scene
quotes. Creating stays one approved job at a time through the
normal create surfaces — the plan creates nothing and
charges nothing.

**Named gaps (no Moonfactory lane exists):** none for
production. Discovery data and social posting are the two
steps with no in-house lane; both are covered above/below
without a paid dependency.

## Layer 4: Distribution — the Post flow (social only)

Jack's shape, verbatim: "after video / image generated they
can click to post everywhere they want." And his scope,
2026-12-30: social media platforms only, and Moonfactory is
not only for videos — anything made here can be posted to
any of them.

- Every finished item carries a **Post** button beside Save
  (the shared save control renders it in the studio output
  and in the Library, which is sliced from the same page).
  The factory page lists finished jobs with the same Post
  button, and a factory-produced item lands in the same
  output view with the same button.
- Post opens the picker on `/factory?post=<job_id>`: choose
  one, several, or all platforms (TikTok, Instagram, YouTube,
  X, Facebook, LinkedIn, Threads), each shown as its real
  color logo plus its plain name, never a format label. One
  caption for all or per-platform text, a title where the
  platform uses one, then **Confirm**. Nothing posts without
  that confirm click, and confirming only makes drafts.
- Anything made in Moonfactory can be drafted to every
  platform: video, image, or any other finished output, with
  no format gating at draft time — one platform-nature
  exception: YouTube takes video only, so an image draft to
  YouTube is refused plainly at draft time (the same image
  drafts fine everywhere else). The only other per-platform
  adaptation is the caption and title limits; an over-limit
  caption makes a `needs_edit` draft with the exact overage,
  which cannot be approved until fixed.
- Queue: drafts wait at `draft` → `approved` → publish.
  Publish runs only through a real route:
  1. **Hosting** (ready, $0): upload a video, host it with a
     shareable link, edit title, description, tags, and
     thumbnail, check views, delete. First 3 videos up to
     2 GB each free, then storage at $0.02/GB/month until
     deleted. Moonfactory's own platform key is in the
     platform secret, so this route reads ready. Hosting is
     not distribution: the 110+ platform distribution
     sometimes bundled with this route is a separate paid
     plan — not included, not bought, parked by Jack's call.
     No TV, streaming, or syndication destination is offered
     in the picker or implied to work.
  2. **The user's own social accounts** (direct, per-user
     connections): each user connects their own account and
     the publish call runs on their tokens, stored sealed
     (encrypted) in their factory record, never in
     plaintext. Wave 1 (2026-12-30) builds two:
     - **YouTube**: a connect flow separate from sign-in,
       riding Moonfactory's Google app with the YouTube
       upload scope only. Posts default to unlisted unless
       the draft says public. YouTube takes video only, by
       the platform's own nature; an image draft to YouTube
       is refused plainly at draft time while the same image
       drafts fine everywhere else. Uploads share one pool:
       100 uploads a day across every Moonfactory customer
       on the project.
     - **LinkedIn**: member posting (your own profile), for
       image and video shares alike, gated on a LinkedIn
       app's credentials in the platform secret; until that
       app exists the connect route 404s and the picker
       names the console step. Company Page posting is a
       separate program and is not part of this connection.
     TikTok, Instagram, X, Facebook, and Threads still need
     their per-user connections built; an approved draft's
     publish for those answers with exactly that blocked
     step, named per platform, instead of pretending.

No live post was made in this build: the publish calls are
proven against stubbed platform HTTP in
`scratch/check_social_posting.py`, and the first live post
waits for Jack connecting his own account.

## Surfaces

- Page: `https://moonfactory.app/factory`
- REST: `/api/factory` (state), `PUT /api/factory/profile`,
  `POST /api/factory/discover|judge|swipe|script|plan|post`,
  `GET /api/factory/corpus.jsonl`,
  `POST /api/factory/queue/{id}/approve|publish`,
  `GET /api/factory/connect/youtube|linkedin/start|callback`,
  `POST /api/factory/connections/{platform}/disconnect`
- MCP tools: `find_content`, `judge_content`, `list_corpus`,
  `factory_script`, `factory_plan`, `make_post_drafts`,
  `list_post_queue` — all charge nothing.
- CLI: `moonfactory factory find|judge|corpus|script|plan|post|queue`
- Storage: one per-user record in the `moonfactory-factory`
  Modal Dict.
- Checks: `scratch/check_factory.py`,
  `scratch/check_social_posting.py` (plus `check_mcp_cli`
  and `check_agent_plans` updated/passing).

## Cost ledger

| Step | Tool | Cost |
|---|---|---|
| Discovery search | Pasted candidates / agent's Agent Reach + social search | $0 |
| Discovery search (optional) | Free social search tools | $0 inside free limits |
| Outlier scoring, corpus, ranking | `platform/factory.py`, in-house | $0 |
| Scripting | In-house builder + existing free draft chain | $0 |
| Production planning/quotes | Shared quote cores | $0 |
| Production generation | Moonfactory lanes (Seedance 2.5, Nano Banana Pro, Kokoro, house bed, Clip/Clone) | Normal lane prices, only on approved creates — none run in this build |
| Post drafts + queue | In-house | $0 |
| Hosting (shareable link, metadata edits, views) | Platform hosting route | $0: first 3 videos up to 2 GB free, then $0.02/GB/month storage |
| Posting to a user's own YouTube / LinkedIn account | Direct platform APIs on the user's own connected tokens | $0 per post; YouTube uploads share a 100/day project pool |
| Posting to TikTok / Instagram / X / Facebook / Threads | Per-user account connection | Not built yet; publish names the blocked step |

No other paid dependency exists in the factory. Any layer
that only worked through a paid tool would count as not
completed; none does.
