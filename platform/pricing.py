"""Moonfactory pricing, derived from measured generation costs.

Implements BUSINESS-RULES.md Rule 2 and Rule 8 in code:

- Every lane has a hard price floor: worst-case measured cost x margin
  multiplier, grossed up so Stripe's fee (2.9% + 30c) comes out of the
  price, not out of the margin.
- The Creator plan's included production seconds are not a marketing
  number. They are whatever the plan's net revenue covers at the
  production floor rate. If measured costs fall, the allowance rises on
  its own; if they rise, it shrinks before the business loses money.
- A lane whose selling price would sit below its floor is paused in
  code (LANE_PAUSED), never sold at a loss.

Measured costs (Modal list rates, from modal-worker/STATUS.md):
- Draft job (Wan 2.2 5B, one ~5 s clip): worst observed ~$0.50 per job
  including a lost attempt across the test runs.
- Production segment (Wan 2.2 A14B, 5.06 s, L40S): ~$0.15 per segment
  worst case. The lane now runs the LightX2V 4-step distilled recipe
  (20 steps -> 4, cfg 1.0, LoRA on both UNETs), benchmarked 2026-11-16
  at 216 s wall = ~$0.12 per segment with quality holding against the
  old 20-step render (23m39s wall, ~$0.77); 15 cents carries the
  cold-start variance above the verified measure.
"""

MARGIN_MULTIPLIER = 3.0
STRIPE_PCT = 0.029
STRIPE_FIXED_CENTS = 30

SEGMENT_SECONDS = 5.06

# Worst-case measured cost per job, in cents.
MEASURED_COST_CENTS = {
    "draft": 50,
    "production": 15,
    # Effects (Pass 9): priced as a Production segment. The proof
    # render's measured cost is recorded in the effects section at
    # the bottom of this file; the entry lands at the Production
    # worst case when the distilled recipe measures inside it.
    "effects": 15,
    # The house Uncut lane (2026-11-18, Jack's order): the
    # community Wan 2.2 NSFW LoRA pair on the house A14B worker.
    # Priced exactly as the house Production lane (same measured
    # cost entry, so the shared formulas give it the same job
    # price and the same raw cost for the owner).
    "nsfw": 15,
    # The LTX-2.5 Uncensored lane (2026-11-20, Jack's order): the
    # ChrisColeTech FP8 build of LTX-2.5 on the house worker,
    # Modal execution (the one house lane that stayed on Modal
    # when the others moved to the free Kaggle worker; Jack's
    # call). PROVISIONAL entry: no render has run yet, so this
    # is the pre-render estimate's worst case, not a measurement
    # — Modal's L40S list rate ($0.000542/s, the rate the entries
    # above derive from) times a 480 s worst-case wall for one
    # 5 s 720p-class clip (cold start, the 37.7 GB model set
    # loading, 8 distilled steps, joint audio/video decode)
    # = $0.26. The expected wall is about 270 s (~$0.15). The
    # approved proof render's measured wall replaces this entry
    # before the lane is promoted anywhere; the shared formulas
    # give the lane its job price and the owner this raw cost
    # in the meantime, exactly the Uncut lane's structure.
    "ltx_unc": 26,
    # HunyuanVideo 1.5 (2026-11-26, Jack's order): Tencent's
    # 8.3B model on the house Kaggle worker (the 480p FP8
    # distilled builds), priced on the Production lane's
    # serving basis like the other Kaggle house lanes: the
    # same 15 cent entry, so the shared formulas give it the
    # same 99 cent job price and the owner the same raw cost
    # per segment. PROVISIONAL in the LTX sense: no render has
    # run yet, so this is the house basis, not a measurement;
    # the first measured wall replaces it if it lands higher.
    "hunyuan15": 15,
}

CREATOR_PRICE_CENTS = 2000  # $20/mo

# One Creator month, in seconds: the paid-through stamp a
# crypto plan payment writes, and the step each renewal
# extends it by (30 days, the same month the price names).
CREATOR_MONTH_SECONDS = 30 * 24 * 3600

# Top-up packs (Jack, 2026-11-19; $250 pack and the $5
# custom minimum, Jack, 2026-11-27 round 2): the Billing
# panel presets are $5, $10, $20, $50, $100, and $250, with
# a custom amount field beside them. The smallest top up is
# $5, preset or custom, and the full picked or typed amount
# is what lands in the balance, exactly as top ups have
# always credited. The $5 minimum covers auto reload too
# (Jack, 2026-11-28, restating the round 2 order): the
# reload denominations start at $5, so no $1 reload exists
# anywhere, not in the panel picker, not at the endpoint,
# and not in a stored config that can still fire.
TOPUP_PACKS_CENTS = [500, 1000, 2000, 5000, 10000, 25000]
TOPUP_MIN_CENTS = 500
RELOAD_AMOUNTS_CENTS = [500, 1000, 2000]
# Autopay charge ceiling (Jack, 2026-11-27): one automatic
# top up triggered by a blocked job never exceeds $50. When
# a job needs more than that on top of the balance, no charge
# is attempted and the job refuses the way it always has.
AUTOPAY_MAX_CHARGE_CENTS = 5000


def valid_topup_cents(amount) -> bool:
    """A top up amount the checkout accepts: any whole cent
    amount at or above the $5 minimum (the presets are simply
    the panel's one tap versions of valid amounts)."""
    try:
        cents = int(amount)
    except (TypeError, ValueError):
        return False
    return cents >= TOPUP_MIN_CENTS


def gross_up(net_cents: float) -> int:
    """Smallest whole-cent price whose net after Stripe fees is >= net."""
    import math

    return math.ceil((net_cents + STRIPE_FIXED_CENTS) / (1 - STRIPE_PCT))


def net_of(price_cents: int) -> float:
    """Net revenue kept from a price after Stripe fees."""
    return price_cents * (1 - STRIPE_PCT) - STRIPE_FIXED_CENTS


def floor_price_cents(lane: str) -> int:
    """Hard per-job price floor for a lane (Rule 2)."""
    return gross_up(MEASURED_COST_CENTS[lane] * MARGIN_MULTIPLIER)


# Selling prices for per-job top-up charges, rounded up to a clean
# number at or above the floor.
def _round_up_price(floor_cents: int) -> int:
    for candidate in (99, 149, 199, 249, 299, 349, 399, 499, 599, 799, 999):
        if candidate >= floor_cents:
            return candidate
    return floor_cents


JOB_PRICE_CENTS = {lane: _round_up_price(floor_price_cents(lane))
                   for lane in MEASURED_COST_CENTS}


# ---------------------------------------------------------------------------
# Owner pricing exemption (Jack, 2026-11-16): Jack's own account
# (support@magrify.com, flagged is_owner on its user record) is the
# ONLY account that pays no markup. For that account every charge
# resolves to raw cost on the cheapest route: the figure the
# multipliers are applied to (MEASURED_COST_CENTS for the self-hosted
# lanes, provider rate + post cost for the per-second lanes,
# IMAGE_MEASURED_COST_CENTS for start images, CLIP_COST for
# clipping), with no margin multiplier and no Stripe gross-up. Every
# other account pays the standard prices above, unchanged. The
# helpers below take the flag explicitly; app.py reads it from the
# requesting account's record via is_owner(). Settled-cost accounting
# is untouched: it always recorded actual cost, so for the owner the
# charge now simply equals the cost that was already being settled.
# ---------------------------------------------------------------------------


def job_price_cents(lane: str, owner: bool = False) -> int:
    """The per-job balance price for a self-hosted lane: the marked-up
    JOB_PRICE_CENTS for everyone, raw measured cost for the owner."""
    if owner:
        return int(MEASURED_COST_CENTS[lane])
    return JOB_PRICE_CENTS[lane]


def job_price_table(owner: bool = False) -> dict:
    """JOB_PRICE_CENTS as the requesting account should see it."""
    return {lane: job_price_cents(lane, owner) for lane in MEASURED_COST_CENTS}


def lane_paused(lane: str) -> bool:
    """Rule 2: a lane sells only at or above its floor."""
    return JOB_PRICE_CENTS[lane] < floor_price_cents(lane)


# ---------------------------------------------------------------------------
# Per-second lanes (Wan 3.0 and Wan 3.0 Prime). Design:
# API-LANES-DESIGN.md sections 5 and 6. These lanes carry a per-second
# measured cost instead of a per-job one: the provider rate for the
# chosen resolution plus the measured local post cost per finished
# second. Included-budget debits are raw cost, because the budget
# itself is denominated in cost cents.
#
# Balance (pay-per-video) pricing follows BUSINESS-RULES Amendment 3
# (Jack, 2026-11-16): these lanes are priced to undercut Higgsfield's
# effective per-clip price for the comparable output where possible,
# NOT held to the 3x floor the self-hosted lanes use. The sell rate
# is just under Higgsfield's effective rate when that clears the hard
# minimum of cost x FRONTIER_MIN_MARKUP; otherwise the lane sells at
# the minimum and is recorded here as cannot-undercut (data, surfaced
# in /api/pricing, never user copy). The minimum is also the
# after-fees guarantee: balance is bought with a top-up whose Stripe
# fee is already paid at purchase, so a debit at cost x 1.25 nets
# positive on every job. Self-hosted lanes keep the 3x floor above.
# ---------------------------------------------------------------------------

RESOLUTIONS = ("480p", "720p", "1080p")

# Provider list rates, USD cents per billed second (output seconds
# plus reference-video input seconds). Seeded from the provider's
# published model pages, verified 2026-11-16. The platform refreshes
# this table on a schedule into its live config and pauses the lanes
# rather than quote from a table older than
# PROVIDER_RATE_STALE_SECONDS (Rule 2 auto-pause).
PROVIDER_RATES_CENTS_PER_SECOND = {
    # Wan 3.0 via FrameHush (route audit, 2026-11-26: the
    # cheapest route is primary). FrameHush's estimate endpoint,
    # read on the platform's own account, prices wan-3.0 at
    # $0.15 / $0.30 / $0.485 per 5-second clip = 3.0 / 6.0 / 9.7
    # per second, under BeatAPI's $0.284 / $0.568 / $1.088 per
    # 8-second clip (3.55 / 7.10 / 13.60, recorded in
    # DISPLACED_RATES below as wan3_beatapi); fal's route
    # (5.0 / 10.0 / 20.0) is recorded as the fallback below.
    # The customer shelf stays frozen on the BeatAPI-built
    # rates (SHELF_PROVIDER_RATES below); the saving lands
    # as margin.
    # FrameHush re-read 2026-12-10 (authenticated estimates,
    # linear 5s/10s): 2.0 / 2.8 / 3.7. Shelf stays frozen.
    "wan3": {"480p": 2.0, "720p": 2.8, "1080p": 3.7},
    # Wan 3.0 Prime via CometAPI (follow-up pass, 2026-11-16):
    # CometAPI publishes a single $0.0544/s figure with no
    # resolution split, carried flat at every resolution (flagged:
    # resolution basis unconfirmed). BeatAPI's rates (6.05 /
    # 10.50 / 21.00) are in DISPLACED_RATES below; fal's route
    # (6.8 / 14.0 / 28.0) is the fallback below.
    "wan3_prime": {"480p": 5.44, "720p": 5.44, "1080p": 5.44},
    # HappyWan via BeatAPI (2026-12-08, frontier auto-wire):
    # Alibaba released HappyWan (the fourth Wan generation,
    # ex-Black Falcon) on 2026-12-07. BeatAPI's own HappyWan
    # page (beatapi.io/happywan-api, read 2026-12-08) prices
    # the model per second at $0.0353 / $0.0706 / $0.1412 at
    # 480p / 720p / 1080p — the cheapest verified route
    # (Alibaba's list and fal's list are both $0.05 / $0.10 /
    # $0.20). Reference-video seconds bill at the same
    # per-second rate as output on this route, which is
    # exactly this table's basis; image and audio references
    # and generate_audio add $0, and failed jobs refund 100%.
    # No Higgsfield figure for HappyWan exists in the
    # recorded tables, so the lane sells at the x1.25
    # minimum with can_undercut unanswered; the owner pays
    # the raw cost.
    # FrameHush 2026-12-10: happywan-wan4 authenticated
    # estimates 3.0 / 6.0 / 9.0; its card bills reference
    # video length plus output, exactly this basis. Shelf
    # frozen on the BeatAPI row below.
    "happywan": {"480p": 3.0, "720p": 6.0, "1080p": 9.0},
    # HappyWan Spicy via SpicyAPI (2026-12-22): the
    # unrestricted HappyWan variant on the supplier's own
    # task API. Verified from the supplier's model page and
    # its per mode API pages, read 2026-12-22: $0.0663 /
    # $0.1325 / $0.265 a second at 480p / 720p / 1080p,
    # identical across the text, image and reference modes;
    # reference video seconds bill at the output rate on
    # the supplier's own terms, which is exactly this
    # table's basis, and failed or rejected tasks refund
    # automatically. No Higgsfield figure for HappyWan
    # exists in the recorded tables, so the lane sells at
    # the x1.25 minimum like the standard lane; the owner
    # pays the raw cost.
    "happywan_spicy": {"480p": 6.63, "720p": 13.25, "1080p": 26.5},
    # HappyWan Prime via fal (2026-12-08, frontier
    # auto-wire): the Prime edition (faster, same
    # capabilities) on fal's alibaba/happy-wan/prime
    # endpoints at Alibaba's list for Prime, $0.068 / $0.14 /
    # $0.28 per second at 480p / 720p / 1080p (fal's HappyWan
    # API reference, read 2026-12-08); the fal key is already
    # held. On this route reference-video INPUT bills at 60%
    # of the output rate; this table's basis bills input
    # seconds at the full output rate, which is conservative
    # (never below cost) and keeps quotes, holds and the
    # cost ceiling honest for reference jobs. Prime has no
    # published Higgsfield figure, so the lane sells at the
    # x1.25 minimum with can_undercut unanswered; the owner
    # pays the raw cost.
    "happywan_prime": {"480p": 6.8, "720p": 14.0, "1080p": 28.0},
    # FLUX 3.1 Video via fal (2026-12-10, frontier
    # auto-wire): Black Forest Labs released it 2026-12-09.
    # fal's own per-model llms.txt files (read 2026-12-10)
    # price quality text/image at $0.12 / $0.22 / $0.28 /
    # $0.41 and reference at $0.13 / $0.23 / $0.30 / $0.44
    # per output second at 720p / 1080p / 1440p / 2160p.
    # This table has one row per lane (the per-mode splits in
    # app.py split providers, not rate rows), so the row is
    # the WORST-CASE reference rate, never below raw cost in
    # any mode; text/image jobs land the small difference as
    # margin. fal does not bill reference files, while this
    # basis bills reference-video seconds at the full output
    # rate, also conservative. LIST figures, not the launch
    # promotion. fal's changelog lists only the three quality
    # endpoints, so no Fast lane is wired. No Higgsfield
    # figure is recorded; x1.25 minimum, owner raw.
    "flux31_video": {"720p": 13.0, "1080p": 23.0, "2K": 30.0, "4K": 44.0},
    # FLUX 3.1 Video Fast via fal (2026-12-11, frontier
    # auto-wire): fal's own pages (read 2026-12-11) price fast
    # text/image at $0.10 / $0.20 / $0.26 / $0.39 and reference
    # at $0.11 / $0.21 / $0.28 / $0.42 per output second at
    # 720p / 1080p / 1440p / 2160p. One row per lane, so the
    # row is the WORST-CASE reference rate, never below raw
    # cost; the displaced text/image rates above land the small
    # difference as margin. LIST figures, not the 50% promotion
    # to Dec 23 or the 25% promotion to Jan 6. No Higgsfield
    # figure is recorded; x1.25 minimum, owner raw.
    "flux31_video_fast": {"720p": 11.0, "1080p": 21.0, "2K": 28.0, "4K": 42.0},
    # Wan Motion (motion transfer) via fal: fal-ai/wan-motion
    # publishes $0.06 per video-second at 720p (fal model page,
    # read 2026-11-17). The output follows the driving video's
    # length; the rate is per output second.
    "wan_motion": {"720p": 6.0},
    # Kling motion control via UnificAlly (2026-11-27): the
    # maker's motion transfer models on the shared motion
    # input contract (subject image plus one driving video),
    # priced per output second like Wan Motion. UnificAlly
    # publishes 2.6 at $0.063/s (std 720p) / $0.1008/s (pro
    # 1080p) and 3.0 at $0.1134/s (std) / $0.1512/s (pro)
    # (its model pages, read 2026-11-27). The output follows
    # the driving video's length; the rate is per output
    # second.
    "kling26_motion": {"720p": 6.3, "1080p": 10.08},
    "kling3_motion": {"720p": 11.34, "1080p": 15.12},
    # Seedance 2.5 via FrameHush (rerouted 2026-11-26, route
    # rule: the cheapest verified route is primary): FrameHush's
    # seedance-2-5 endpoint bills per generated second at
    # $0.035 (480p) / $0.047 (720p) / $0.08 (1080p), read
    # 2026-11-26 from the platform's own signed-in account
    # (account rates equal the public rates; failed tasks are
    # not charged, the charge lands on completion, and the
    # completed response reports the exact charged_price, which
    # settlement uses, never this estimate). The route this
    # displaces is the 2026-11-16 mixed route (CometAPI at
    # 480p/720p, $0.0824 / $0.1848; BeatAPI at 1080p, $0.481);
    # those rates are recorded in DISPLACED_RATES below and
    # both submits stay wired in app.py as spares. FrameHush
    # 4K tier (wired 2026-11-27): FrameHush publishes the tier
    # at $0.09/s (read on the platform's own account through
    # its estimate endpoint, 2026-11-26), and Higgsfield's own
    # published Seedance 2.5 credit counts now include a 4K
    # count (140 credits per 5 s clip; see
    # HIGGSFIELD_EFFECTIVE_CENTS_PER_CLIP_BY_RESOLUTION), so
    # the tier prices against a measured Higgsfield figure
    # like the other three. The FrameHush submit sends the
    # resolution on every job, so the tier is a real choice
    # the moment it is priced here and listed in
    # MODEL_RESOLUTIONS.
    "seedance": {"480p": 3.5, "720p": 4.7, "1080p": 8.0,
                 "4K": 9.0},
    # Veo 3.1 via Kie (rerouted 2026-11-25, frontier coverage
    # pass): Kie bills the model flat per clip, native audio
    # included — 250 credits ($1.25) per 720p video, 255
    # credits ($1.275) per 1080p video, 370 credits ($1.85)
    # per 4K video (Kie's published Veo 3.1 pricing, read
    # 2026-11-25; the governing cost lives in
    # FLAT_CLIP_COST_CENTS below). The rate table carries only
    # the worst-case per-second ceiling, the flat cost at the
    # lane's shortest 4 s length. The route this displaces,
    # PiAPI at $0.12/s on the no-audio basis, is out under
    # Jack's no-expiring-credits rule (PiAPI credits expire);
    # its rates are recorded in DISPLACED_RATES below and its
    # submit stays wired as a spare. fal's with-audio route
    # ($0.40/s, $0.60/s at 4K) is the fallback below and now
    # covers every tier alike, 4K included.
    # Veo 3.1 (Quality) via UnificAlly (2026-11-27 route
    # audit): flat per-clip costs in FLAT_CLIP_COST_CENTS
    # below; this row is the worst-case per-second ceiling
    # (the flat cost at the 4s shortest step).
    "veo3": {"720p": 30.0, "1080p": 30.625, "4K": 45.0},
    # Veo 3.1 Fast via Kie (rerouted 2026-11-25, frontier
    # coverage pass): flat per clip with native audio — 60
    # credits ($0.30) per 720p video, 65 credits ($0.325) per
    # 1080p video, 180 credits ($0.90) per 4K video (Kie's
    # published Veo 3.1 pricing, read 2026-11-25; governing
    # cost in FLAT_CLIP_COST_CENTS below, rate table carries
    # the 4 s ceiling only). Displaces the fal per-second
    # route ($0.15/s at 720p and 1080p, $0.35/s at 4K, with
    # audio), whose rates move to the fallback table below;
    # the fal endpoints stay wired in app.py.
    "veo3_fast": {"720p": 1.75, "1080p": 8.125, "4K": 22.5},
    # Kling 3.0 via Kie (follow-up pass, 2026-11-16; round-2
    # cost correction, same day): Kie's own model page
    # (kie.ai/kling-3-0) prices kling-3.0/video per second at
    # 15.1 credits ($0.0755) at 720p and 20.2 credits ($0.101) at
    # 1080p WITHOUT audio, and 22.7 credits ($0.1135) / 30.2
    # credits ($0.151) WITH audio. This lane ships sound on (the
    # Kie submit sends sound=true), so the with-audio rates are
    # the cost basis; the $0.0755 "from" figure seeded in the
    # follow-up pass was the 720p no-audio rate and understated
    # every job the lane ran. BeatAPI's rates (11.0 / 13.0,
    # sound included) are in DISPLACED_RATES below; fal's
    # with-audio route (12.6 / 16.8) is the fallback below and
    # fal's endpoints stay wired in app.py.
    # 4K tier (2026-11-17, 4K expansion): the same Kie page
    # prices the model's 4K mode at 75.5 credits ($0.3775/s)
    # with or without audio, 3840x2160; the Kie submit sends
    # mode="4K" for the tier (app.py).
    # Mode split (Kling route hunt, 2026-11-27): text and
    # image jobs run on SpicyAPI at 10.08 / 13.44 / 33.6
    # (recorded in DISPLACED_RATES as kling3_spicyapi), the
    # cheapest verified route for those modes; this row stays
    # the Kie basis because reference jobs share it and still
    # run on Kie (SpicyAPI publishes no Kling 3.0 reference
    # endpoint), so quotes, holds and the cost ceiling never
    # understate a reference job's cost.
    "kling3": {"720p": 11.35, "1080p": 15.1, "4K": 37.75},
    # --- Full-shelf wiring, 2026-11-16 (model availability audit).
    # Every rate below is the primary supplier's published rate,
    # verified 2026-11-16; none of these lanes carries a measured
    # Higgsfield effective, so frontier_lane() sells them at the
    # hard minimum (cost x 1.25) with can_undercut unanswered.
    # Kling 4.0 via VidLab (rerouted 2026-11-23, Jack's order:
    # VidLab is the cheapest verified route): VidLab's own
    # catalog (GET /v1/models, read 2026-11-23) prices kling-4.0
    # at $0.135/s at 720p and $0.20/s at 1080p, below Kie's
    # no-input rates ($0.1425 / $0.2125, in DISPLACED_RATES
    # below as kling4_kie). Settlement uses the provider's own
    # reported charge (the generation's price_usd), never this
    # estimate. BeatAPI's with-input rates (18.0 / 28.0) are in
    # DISPLACED_RATES below.
    # Kling route hunt (2026-11-27): every other supplier's
    # live catalog was re-read and none beats VidLab for the
    # text/image basis (Kie keyframe 14.25 / 21.25, BeatAPI
    # 15.0 / 23.0, fal 15.7 / 23.5, SpicyAPI 18.84 / 28.2;
    # Eachlabs and CometAPI carry the model but publish no
    # per-second price). VidLab's own with-video-input rates
    # (8.0 / 12.0) already apply to reference jobs carrying a
    # video and settle at the reported charge. Both tiers'
    # no-input cost still exceeds Higgsfield's retail (11.063
    # / 15.979 in the policy table), so the lane stays an
    # at-cost residual: the no-profit case, reported to the
    # owner 2026-11-27.
    # Kling 4.0 via UnificAlly (2026-11-27 route audit):
    # plain generation rates; the with-source-video
    # transform rates are a different product and are not
    # the basis. Displaced VidLab rates in DISPLACED below.
    # 4K tier (2026-12-02, frontier sweep tier diff): Kling
    # turned on native 4K for Kling 4.0 on 2026-11-19 and
    # UnificAlly's own Kling 4.0 page (read 2026-12-02)
    # prices the 4K mode at $0.441/s, under Kie's $0.495/s
    # and fal's $0.549/s for the same tier; the lane's
    # UnificAlly submit already sends mode="4k" at this
    # tier (the shared kling_mode map). HDR is NOT sold:
    # it is a separate per-second add-on ($0.504/s at 4K
    # on UnificAlly), not a resolution tier, and the submit
    # sends no HDR flag. The with-video-element 4K rate
    # ($0.529/s) is not the basis: the lane sells no video
    # references (caps (10, 0, 0)), so the plain rate is
    # the honest basis for every mode sold. No Higgsfield
    # per-resolution figure for Kling 4.0 at 4K exists in
    # the primary-read records, so the tier sells at the
    # standard x1.25 minimum with can_undercut unanswered.
    # FrameHush 2026-12-10: kling-4.0 authenticated
    # estimates 3.6 / 4.3 at 720p/1080p (3-30s, 10 image
    # refs, first/last frame; lane sells no video refs).
    # No FrameHush 4K tier, so 4K stays UnificAlly 44.1
    # (app.py override). The old shelf freeze is removed
    # so the policy cap can price under Higgsfield at the
    # x1.25 minimum.
    "kling4": {"720p": 3.6, "1080p": 4.3, "4K": 44.1},
    # Kling 4.0 Flash via Kie (wired 2026-11-27, Kling route
    # hunt): Kie's catalog prices both Flash endpoints at a
    # flat $0.085/s at 720p, the lane's only tier (Kie's
    # kling-4.0/flash-keyframe-to-video and
    # kling-4.0/flash-reference-to-video entries, read
    # 2026-11-27). The reference endpoint's with-video rate
    # is $0.0565/s but bills the input duration too, so the
    # no-video rate is the honest lane basis, the same shape
    # as Kling 4.0's own reference billing note above.
    # Durations 3-20 s, native audio generated by default.
    # Higgsfield sells Flash at $0.094/s (the corrected
    # policy figure below, 2026-12-18), so the lane prices
    # at the standard x1.25 minimum and undercuts with the
    # owner's margin intact.
    # Kling 4.0 Flash via UnificAlly (2026-11-27): plain
    # 720p rate (the lane's only tier).
    "kling4_flash": {"720p": 7.56},
    # Kling 4.5 Preview via Kie (rerouted 2026-12-18,
    # cheapest-route pass): Kie's own pricing page prices
    # its two live endpoints (kling-4.5-preview/text-to-video
    # and kling-4.5-preview/image-to-video) at 8.8 credits
    # ($0.044) a second at 480p and 35.4 credits ($0.177)
    # at 1080p, text and image alike, native stereo audio
    # always on; Kie credits are pay as you go and never
    # expire (kie.ai/pricing and Kie's Kling 4.5 page, read
    # 2026-12-18). That beats the UnificAlly route the lane
    # ran on from 2026-12-15 (5.5 / 20.6, recorded in
    # DISPLACED_RATES below as kling45_preview_unifically;
    # its submit stays wired in app.py as the spare).
    # BeatAPI is cheaper still at 1080p ($0.1576/s, its
    # own platform comparison, read 2026-12-18) but its
    # account balance is $0, so Kie is the wired route.
    # No Higgsfield figure is recorded; x1.25, owner raw.
    # Domination wave 3 (2026-12-28): 1080p moved to
    # FrameHush channel 53 at $0.08/s (signed-in account
    # capture 2026-12-21, Studio estimates verified;
    # output seconds only, first and last frame carried,
    # no reference media, same as the Kie route's shape).
    # That beats BeatAPI's $0.1576/s as well as Kie's
    # $0.177/s; the Kie 1080p rate is recorded in
    # DISPLACED_RATES below as kling45_preview_kie and
    # its submit stays wired as the flip back. 480p
    # stays on Kie: $0.044/s against the channel's
    # $0.05/s.
    "kling45_preview": {"480p": 4.4, "1080p": 8.0},
    # MAGI-2 by Sand.ai via FrameHush (rerouted 2026-11-26,
    # route rule: the cheapest verified route is primary):
    # FrameHush's catalog carries the model as magi-2-1080P at
    # a flat $0.06 per generated second, 1080p only, generated
    # audio included, priced live against the platform's own
    # FrameHush account through its estimate endpoint (4s
    # $0.24, 5s $0.30, 10s $0.60, 30s $1.80, perfectly linear;
    # read 2026-11-26). That undercuts the route wired
    # 2026-11-25, Higgsfield's own API at a flat $0.08/s
    # (Higgsfield's MAGI-2 API reference,
    # open.higgsfield.ai/models/sand/magi-2, read 2026-11-25);
    # its rate is recorded in DISPLACED_RATES below as
    # magi2_higgsfield and its submit stays wired in app.py as
    # the spare. Standard pricing (Jack's ruling, 2026-11-25):
    # customers pay the normal markup through the standard
    # customer_debit_cents path like every regular lane; this
    # lane is NOT an at-cost exception and carries no
    # HIGGSFIELD_POLICY_CENTS_PER_SECOND entry. The owner pays
    # the raw rate, as on every lane. CUSTOMER SHELF FREEZE
    # (2026-11-26, Jack: "cut OUR cost, not our users'
    # prices"): the reroute does not move the customer price —
    # the shelf basis keeps the $0.08/s rate the shelf was
    # built on (SHELF_PROVIDER_RATES_CENTS_PER_SECOND below)
    # and the saving lands as margin.
    # FrameHush 2026-12-10: old magi-2-1080P is gone
    # (model_not_found); MAGI-2 is flat 23c per video,
    # 4-12s. Row is worst case 23/4 = 5.75c/s, never
    # below cost; shelf frozen at 8.0.
    # FrameHush 2026-12-18 (all-providers sweep, logged in
    # on the platform's own account): the MAGI-2 id itself
    # is now dead too (estimates return 503). The account's
    # live MAGI-2 id is dmc-magi-2 at a flat $0.07 per
    # second, fixed 1080p, so the true rate is 7.0c/s. The
    # customer shelf stays frozen at 8.0 below and the
    # public sell cap still governs the customer rate; only
    # the true cost (owner price, cost accounting) moves.
    "magi2": {"1080p": 7.0},
    # MAGI-2.5 by Sand AI via BeatAPI (2026-12-29, frontier
    # auto-wire): BeatAPI's pricing card (read 2026-12-29)
    # sells magi-2.5-beta at a flat $1.20 per video at any
    # duration (4 to 30 seconds, 1080p only, always with
    # sound; a failed task costs nothing and references
    # add nothing). The governing cost is
    # FLAT_CLIP_COST_CENTS below; this row carries only
    # the worst-case per-second ceiling, the flat cost at
    # the lane's shortest sold length (120c / 4s = 30.0c/s),
    # for the displays and pause logic that need a
    # per-second figure. The maker's own hosting is
    # Higgsfield subscription credits, which fails the
    # pay-as-you-go money rules, and no honest per-second
    # Higgsfield comparison figure exists for it, so none
    # is recorded; the lane prices at the standard x1.25
    # minimum and the owner pays the raw cost. BeatAPI's
    # key is already held.
    "magi25": {"1080p": 30.0},
    # Kling 3.0 Omni via Kie (follow-up pass, 2026-11-16): from
    # $0.0755/s (the from-price does not split standard/pro;
    # carried flat pending console confirmation). fal's with-audio
    # rates (Standard $0.112/s, Pro $0.14/s) are the fallback
    # below; fal's endpoints stay wired in app.py.
    # Round-2 note (2026-11-16): the submit sends sound=true for
    # this lane too, and third-party reads of Kie's Omni matrix
    # put its sound-on 720p rate at 18-20 credits ($0.09-0.10/s),
    # above this flat seed. The seed is NOT re-based on those
    # reads: they are estimated third-party figures, not Kie's
    # own published page, and the lane has no Higgsfield figure
    # to enforce against. It stays flagged for a Kie console
    # confirmation, the same status as before this round.
    # FINISH-RUN CORRECTION (2026-11-16): the console confirmation
    # arrived via Kie's own authenticated catalog API
    # (api.kie.ai/api/v1/models, pricingDesc for
    # kling-3.0-omni/*): with native audio 720p is 20.2 credits
    # ($0.101/s) and 1080p is 25.2 credits ($0.126/s). The submit
    # sends sound=true, so those are this lane's rates; the old
    # flat 7.55 seed priced the lane BELOW its true cost.
    # 4K tier (2026-11-17, 4K expansion): Kie's own Kling 3.0
    # Omni page (kie.ai/kling-o3) prices 4K at 75.5 credits
    # ($0.3775/s) with or without native audio, and Kie's API
    # docs give the omni resolution enum as 720p / 1080p / 4k;
    # the Kie submit sends resolution="4k" for the tier (app.py).
    "kling3_omni": {"720p": 8.0, "1080p": 10.0, "4K": 30.0},
    # Seedance 2.0 via BeatAPI (seedance-2): carried at the
    # WITH-video-input rates ($0.618 / $1.247 / $3.107 per
    # 8-second clip; no-input $0.509 / $1.027 / $2.563).
    # 4K tier (2026-11-17, 4K expansion): BeatAPI's own
    # seedance-2 page prices the 4K tier at $6.4152 per 8-second
    # clip with video input ($5.225889 without), so the
    # with-input basis carries 80.19c/s.
    # Seedance 2.0 (Pro): 480p stays on BeatAPI; 720p and
    # up moved to UnificAlly plain rates (2026-11-27 route
    # audit; the per-resolution split lives in app.py's
    # MODEL_PROVIDER_OVERRIDES). Displaced BeatAPI tiers
    # in DISPLACED below.
    "seedance2": {"480p": 6.32, "720p": 12.9, "1080p": 31.0,
                  "4K": 74.1},
    # Seedance 2.0 Fast via Kie (follow-up pass, 2026-11-16):
    # from $0.034/s, carried flat (the from-price publishes no
    # resolution split; pending console confirmation). BeatAPI's
    # with-input rates are in DISPLACED_RATES below.
    # FINISH-RUN CORRECTION (2026-11-16): Kie's catalog API
    # (bytedance/seedance-2-fast pricingDesc) splits the rate by
    # video input: 480p $0.034 with-video / $0.059 no-video;
    # 720p $0.075 with-video / $0.124 no-video. Text and image
    # modes (the common jobs) carry no video input, so the lane
    # is seeded at the no-video rates. Reference mode WITH a
    # video bills the with-video rate over input+output seconds;
    # that shape is not separately seeded (flagged, audit doc).
    # Seedance 2.0 Fast via SpicyAPI (route audit,
    # 2026-11-26): its catalog prices seedance-2.0-fast at
    # $0.04499712/s at 480p and $0.096768/s at 720p (the
    # generate_audio flag does not change the price), carried
    # as 4.5 / 9.68, under VidLab's $0.05 / $0.11 (recorded in
    # DISPLACED_RATES below as seedance2_fast_vidlab) and
    # Kie's no-video rates ($0.059 / $0.124, in DISPLACED_RATES
    # as seedance2_fast). The lane stays image-references-only
    # in app.py (IMAGE_REFS_ONLY_MODELS), which is also the
    # basis these prices were read on. The customer shelf
    # stays frozen on the VidLab-built rates
    # (SHELF_PROVIDER_RATES below).
    # Seedance 2.0 Fast via UnificAlly (2026-11-27 route
    # audit): plain rates. Displaced SpicyAPI rates in
    # DISPLACED below.
    "seedance2_fast": {"480p": 4.16, "720p": 8.95},
    # Seedance 2.0 Mini via Kie (follow-up pass, 2026-11-16):
    # from $0.012/s, carried flat on the same basis. Silent model
    # on every route. BeatAPI's with-input rates are in
    # DISPLACED_RATES below.
    # FINISH-RUN CORRECTION (2026-11-16): same catalog read
    # (bytedance/seedance-2-mini pricingDesc): 480p $0.012
    # with-video / $0.019 no-video; 720p $0.025 with-video /
    # $0.041 no-video. Seeded at the no-video rates, same basis
    # and same reference-mode flag as Fast above.
    # Seedance 2.0 Mini via UnificAlly (2026-11-27 route
    # audit): plain rates. Displaced Kie rates in
    # DISPLACED below.
    "seedance2_mini": {"480p": 1.8, "720p": 3.8},
    # Seedance 2.6 via BeatAPI (2026-12-18, frontier
    # auto-wire): BeatAPI's live rate card
    # (api.beatapi.io/v1/pricing, read 2026-12-18) prices
    # seedance-2.6 per 8-second clip at $1.570248 (720p) /
    # $3.876984 (1080p) / $6.2532 (4K) with no video input,
    # carried here per second at 19.63 / 48.46 / 78.17. The
    # with-video-input specs on the same card ($1.88496 /
    # $4.61538 / $7.73388 per 8 s) bill over the reference
    # plus output seconds; that shape is not separately
    # seeded (flagged, the same treatment as Seedance 2.0
    # Fast's reference mode above). BeatAPI's blog advertises
    # a lower launch figure ($0.174/s at 720p); the card is
    # what the API charges, so the card governs. No
    # Higgsfield figure is recorded; frontier_lane() sells
    # the lane at the hard minimum (cost x 1.25), owner raw.
    # The BeatAPI account balance is $0, so the lane is
    # dark-safe like the other unfunded lanes: a submit
    # fails clean and releases the hold.
    # Domination wave 1 (2026-12-28): text and reference
    # modes dispatch to FrameHush channel #60 under
    # app.py's per-mode override, at the account rates
    # captured signed in on 2026-12-22 (the Dec 22 audit's
    # account quotes): $0.05 / $0.08 / $0.10 per second at
    # 720p / 1080p / 4K, output seconds only, no doubled
    # with-video rate. This row stays the BeatAPI basis on
    # the Kling 3.0 precedent: the rate table is per lane,
    # not per mode, and the basis follows the most
    # expensive sold mode (image mode, which #60 cannot
    # serve because it takes no first frame), so quotes,
    # holds and the cost ceiling stay honest for image
    # jobs and the FrameHush saving lands as margin on
    # text and reference jobs.
    "seedance26": {"720p": 19.63, "1080p": 48.46, "4K": 78.17},
    # Seedance 2.6 Flash via BeatAPI (2026-12-18, frontier
    # auto-wire): the same live rate card prices
    # seedance-2.6-flash per 8-second clip at $1.028304
    # (720p) / $2.563812 (1080p) with no video input, carried
    # per second at 12.85 / 32.05; the with-input specs
    # ($1.2474 / $3.1185 per 8 s) carry the same flag as the
    # flagship's above. No Higgsfield figure is recorded;
    # x1.25 minimum, owner raw.
    # 480p tier added 2026-12-25 (frontier sweep): BeatAPI
    # added 480p to seedance-2.6-flash on 2026-12-23; its
    # live rate card (api.beatapi.io/v1/pricing, read
    # 2026-12-25) prices the 480p no-video-input spec at
    # $0.315005 per 8-second clip, carried per second at
    # 3.94; the with-input 480p spec ($0.386694 per 8 s)
    # carries the same flag as the other tiers. FLAG: the
    # same 2026-12-25 card reads lower for the existing
    # tiers ($0.653112 / $1.313172 per 8 s at 720p / 1080p)
    # than the 2026-12-18 cells seeded above; the seeded
    # cells were left unchanged this run (the customer sell
    # stays above raw cost on either reading).
    # Domination wave 1 (2026-12-28): the 720p and 1080p
    # tiers rerouted to FrameHush channel #58 under
    # app.py's per-resolution override, at the account
    # rates captured signed in on 2026-12-22 (the Dec 22
    # audit's account quotes): $0.016 / $0.069 per second
    # base, doubling to $0.032 / $0.14 when a reference
    # video rides the job, output seconds only either
    # way. This row is per lane and resolution, so the
    # two tiers are seeded at the with-video rates (the
    # worst case those tiers can bill, the FLUX 3.1
    # precedent): never below raw cost on any job shape,
    # and plain jobs land the difference as margin. The
    # customer sell follows the row down at the lane's
    # x1.25 minimum. 480p stays on BeatAPI at its seeded
    # 3.94 because #58 publishes no 480p tier; the
    # displaced BeatAPI 720p/1080p rates are recorded in
    # DISPLACED_RATES below as seedance26_flash_beatapi.
    "seedance26_flash": {"480p": 3.94, "720p": 3.2, "1080p": 14.0},
    # Veo 3.1 Lite via Kie (rerouted 2026-11-25, Jack's
    # no-expiry wins): Kie bills the model FLAT PER CLIP, not
    # per second — 30 credits ($0.15) per 720p video and 35
    # credits ($0.175) per 1080p video, native audio included
    # (Kie's own authenticated catalog
    # API, api.kie.ai/api/v1/models pricingDesc for veo-3-1,
    # read 2026-11-25; kie.ai/veo-3-1 agrees). The rate
    # table's contract is worst-case cost per billed second,
    # so the flat cost is carried here at the lane's shortest
    # sold length (4 s): 15.0 / 4 = 3.75 and 17.5 / 4 = 4.375.
    # Every longer clip costs less per second, never more.
    # The governing cost is FLAT_CLIP_COST_CENTS below: the
    # quote, the balance debit and the settle all price the
    # lane from the true per-clip figure, not from this
    # per-second ceiling. The displaced Eachlabs no-audio
    # rates ($0.03 / $0.08 per second) are in
    # DISPLACED_RATES_CENTS_PER_SECOND below as
    # veo3_lite_eachlabs; fal's with-audio rates
    # ($0.05/s at 720p, $0.08/s at 1080p) are the fallback
    # below. The old Eachlabs route was silent (the model
    # speaks natively but that tier did not); the Kie route
    # carries the model's native audio in the same pass.
    # 4K tier (2026-12-15): flat $0.75 per video on the
    # per-resolution route in app.py; 75.0 / 4 = 18.75.
    "veo3_lite": {"720p": 0.875, "1080p": 0.875, "4K": 18.75},
    # Gemini Omni 1.2 Flash via Kie (follow-up pass, 2026-11-16):
    # from $0.02/s, carried flat (the published figure's
    # resolution basis is unconfirmed). BeatAPI's rates ($0.392 /
    # $0.5824 per 8-second clip) are in DISPLACED_RATES below.
    # This is also the pinned successor lane for the Veo 3.1
    # family, whose fal endpoints carry a 2026-11-17 deprecation
    # date.
    # FINISH-RUN CORRECTION (2026-11-16): Kie's catalog API
    # (google/gemini-omni-flash-1-2 pricingDesc) resolves the
    # basis: $0.02/s is the 360P rate; 720P is $0.045/s and
    # 1080P is $0.05/s. The lane sells 720p/1080p, so it is
    # seeded at those rates (Kie stays cheapest: BeatAPI's
    # displaced rates are 4.9 / 7.28).
    # Gemini Omni 1.2 Flash via UnificAlly (2026-11-27
    # route audit). Displaced Kie rates in DISPLACED.
    "omni12": {"360p": 1.9, "720p": 4.28, "1080p": 4.75,
               "4K": 10.45},
    # Gemini Omni 1.1 Flash via YouArt (2026-12-18 route
    # swap): YouArt bills flat per run by resolution (see
    # FLAT_CLIP_COST_CENTS below), so this row carries only
    # the worst-case per-second ceiling, the flat cost at
    # the lane's shortest sold length (3 s). The displaced
    # BeatAPI per-second rates are in DISPLACED_RATES below
    # as omni11_beatapi.
    "omni11": {"360p": 1.1, "720p": 3.3333, "1080p": 5.0,
               "4K": 10.0},
    # YouArt gap fill (2026-12-18, Jack's order): the models
    # YouArt carries that the catalog lacked, each on its
    # cheapest verified route across every held provider.
    # Seedance 2.5 Pro Omni via YouArt: YouArt's own API
    # pricing page (read 2026-12-18) lists the no-input rates
    # below per second; a job carrying a reference video bills
    # input and output seconds at its cheaper with-input rates
    # (480p 6.1, 720p 11.05, 1080p 28.9), recorded in
    # _REFERENCE_VIDEO_CENTS_PER_SECOND below. The 4K tier is
    # not sold: its no-input cell ($3.80/s) sits far outside
    # the family curve and no job shape prices it honestly.
    # WaveSpeed's reference route for the same model reads
    # about $0.22/s at 720p on its list, and fal's Seedance
    # 2.5 reference endpoint is token billed, so YouArt's
    # per-second with-input row is the cheapest verified.
    "seedance25_omni": {"480p": 7.9, "720p": 17.0,
                        "1080p": 45.9},
    # Seedance 2.5 Flash Omni via YouArt, same page and same
    # shape: no-input rates here, with-input rates (480p 4.1,
    # 720p 9.2) in the reference table below. Its published
    # no-input 720p figure sits above the Pro Omni tier's;
    # the row is carried exactly as YouArt publishes it.
    "seedance25_flash_omni": {"480p": 11.0, "720p": 25.0},
    # Gemini Omni Flash (1.0) via YouArt: flat per run at
    # 720p only (see FLAT_CLIP_COST_CENTS below), so this row
    # carries only the worst-case per-second ceiling, the
    # flat cost at the lane's shortest sold length (3 s).
    # No other held provider lists the 1.0 model: Kie and
    # BeatAPI carry 1.1 and 1.2 only.
    "omni10": {"720p": 6.6667},
    # FLUX 3 Video via fal (fal's own model file for
    # blackforestlabs/flux-3/text-to-video, read 2026-12-18):
    # per second by tier, 720p 17.0, 1080p 29.0, 2K 32.0,
    # 4K 47.0, durations 5 to 20 whole seconds, sound on by
    # default. YouArt lists the model at a flat $0.30/s,
    # above fal at 720p and 1080p.
    "flux3_video": {"720p": 17.0, "1080p": 29.0, "2K": 32.0,
                    "4K": 47.0},
    # LTX 2.3 via fal (2026-12-22, registry integration; fal's
    # own docs for fal-ai/ltx-2.3, read 2026-12-22): per second
    # by tier, 1080p $0.08, 1440p $0.16, 2160p $0.32; the 2K
    # and 4K customer labels map to fal's 1440p and 2160p in
    # the submit payload, like the FLUX lanes.
    "ltx23": {"1080p": 8.0, "2K": 16.0, "4K": 32.0},
    # FramePack via fal (2026-12-22, registry integration;
    # fal's own docs for fal-ai/framepack, read 2026-12-22):
    # $0.0333 per second at 480p, 720p at 1.5 times that; the
    # row carries the exact 720p figure, never below raw.
    # Resolution fix (2026-12-22): fal's schema carries a
    # resolution field (480p default) and the submit payload
    # now sends the pick, so the tiers differ in the request
    # exactly as fal prices them.
    "framepack": {"480p": 3.33, "720p": 5.0},
    # Mischief 1 via fal (2026-12-22, registry integration;
    # fal's own docs for tbc/mischief-1/image-to-video, read
    # 2026-12-22): per second by tier, 480p $0.005, 720p $0.01,
    # 3 and 5 second clips only. Resolution fix (2026-12-22):
    # the tiers are fal's genuine per-tier prices and the
    # submit payload now sends the pick, so the tiers differ
    # in the request exactly as fal prices them.
    "mischief1": {"480p": 0.5, "720p": 1.0},
    # Defect-fix expansion lanes via fal (2026-12-22; fal's
    # own endpoint docs, read 2026-12-22). Every rate is
    # fal's list price per second at read time.
    # Grok Imagine Video: 480p $0.05, 720p $0.07; image mode
    # adds a $0.002 image input fee, below cent rounding and
    # not modelled here.
    # LongCat Video: 480p $0.025, 720p $0.04 (the 720p figure
    # is fal's own pricing line; the 480p figure is the
    # audit's captured fal rate for the 480p endpoint).
    "longcat_video": {"480p": 2.5, "720p": 4.0},
    # LongCat Video Distilled: 480p $0.005, 720p $0.01 (the
    # audit's captured fal rates for the distilled endpoints).
    "longcat_video_distilled": {"480p": 0.5, "720p": 1.0},
    # LTX 2.3 Fast: 1080p $0.06, 1440p $0.12, 2160p $0.24;
    # the 2K and 4K labels map like the base lane.
    "ltx23_fast": {"1080p": 6.0, "2K": 12.0, "4K": 24.0},
    # FLUX 3 Max: 720p $0.17, 1080p $0.29, 2K $0.40, 4K $0.80.
    "flux3_max": {"720p": 17.0, "1080p": 29.0, "2K": 40.0,
                  "4K": 80.0},
    # MiniMax Hailuo 02 Standard: $0.045. The endpoint
    # renders at 768p, sold as the platform's 720p tier like
    # every other 768p lane on the shelf. Pro (1080p): $0.08
    # (the audit's captured fal rate for the pro endpoints;
    # the standard endpoint's own docs carry the family
    # schema).
    "hailuo02": {"720p": 4.5},
    "hailuo02_pro": {"1080p": 8.0},
    # Catalog expansion wave 3 via fal (2026-12-22; fal's
    # captured endpoint schemas, pricing overrides and
    # billing records from the audit harvest, read
    # 2026-12-22). Every rate is fal's list price per
    # second at read time.
    # HeyGen Video (heygen/heygen-video, built on MiniMax
    # H3 and post-trained by HeyGen): text and image modes
    # price 480p $0.020, 768p $0.035, 1080p $0.075, 2K
    # $0.075; the 768p tier sells as the platform's 720p
    # tier like every other 768p lane on the shelf.
    # Reference mode carries its own higher rates, in the
    # variant table below.
    "heygen_video": {"480p": 2.0, "720p": 3.5, "1080p": 7.5,
                     "2K": 7.5},
    # Veo 3 via fal (fal-ai/veo3): one rate per second at
    # both resolutions, $0.20 with the audio switch off and
    # $0.40 with it on; this row carries the with-audio
    # rate and the silent table below carries the off rate.
    "veo3_fal": {"720p": 40.0, "1080p": 40.0},
    # Veo 3 Fast via fal (fal-ai/veo3/fast): $0.10 a second
    # with the audio switch off, $0.15 with it on, same
    # split as the base lane.
    "veo3_fast_fal": {"720p": 15.0, "1080p": 15.0},
    # PixVerse C1 via fal (fal-ai/pixverse/c1): the row
    # carries the with-audio rates (360p $0.040, 540p
    # $0.050, 720p $0.065, 1080p $0.120); the 540p tier
    # sells as the platform's 480p tier, the same mapping
    # the Vidu Q4 Preview lane uses for its 540p render.
    # The silent table below carries the without-audio
    # rates, identical across text, image and reference
    # modes per fal's own pricing lines.
    "pixverse_c1": {"360p": 4.0, "480p": 5.0, "720p": 6.5,
                    "1080p": 12.0},
    # MiniMax Hailuo 02 Fast via fal
    # (fal-ai/minimax/hailuo-02-fast/image-to-video):
    # $0.017 a second at 512p only; the 512p render sells
    # as the platform's 480p tier, the same mapping the
    # Hailuo 02 lane uses for its 768p render.
    "hailuo02_fast": {"480p": 1.7},
    # FramePack F1 via fal (fal-ai/framepack/f1): fal's
    # captured billing record carries one price, $0.0333 a
    # second, with no resolution split, so both tiers
    # carry it. The base FramePack lane's documented 720p
    # premium does not appear in F1's captured record and
    # is not invented here.
    "framepack_f1": {"480p": 3.33, "720p": 3.33},
    # Vidu Q1 via fal (fal-ai/vidu/q1): flat $0.40 per
    # generation at the lane's one shape (5 seconds,
    # 1080p); see FLAT_CLIP_COST_CENTS below. This row
    # carries only the worst-case per-second ceiling, the
    # flat cost at the lane's only sold length.
    "vidu_q1": {"1080p": 8.0},
    # Kandinsky 6 Pro via fal (fal-ai/kandinsky6-pro):
    # flat per generation at the lane's one shape (5
    # seconds, 480p, default steps, no upscale), $1.35
    # text and $1.40 image; see FLAT_CLIP_COST_CENTS
    # below, which carries the higher image figure as
    # the lane's one governing cost. This row carries
    # only the worst-case per-second ceiling.
    "kandinsky6_pro": {"480p": 28.0},
    # LTX Video 13B Distilled via fal
    # (fal-ai/ltxv-13b-098-distilled): $0.02 a second at
    # both of its resolutions, 480p and 720p.
    "ltxv13b_distilled": {"480p": 2.0, "720p": 2.0},
    # Wan 3.0 Omni Reference via fal (fal's own model file
    # for alibaba/wan-3.0/reference-to-video, read
    # 2026-12-18): per second by tier; reference video
    # seconds bill in addition at the same rate (the
    # reference table below carries the same figures). The
    # carried wan3 lane sells no reference videos on its
    # FrameHush route, so this lane is the reference video
    # surface for the model. YouArt's $0.06/s row names no
    # resolution tier and cannot price a lane.
    "wan3_omni_ref": {"480p": 5.0, "720p": 10.0,
                      "1080p": 20.0},
    # Kling O3 Video Reference via WaveSpeed (WaveSpeed's
    # own Kling O3 family pages, read 2026-12-18): on the
    # standard reference-to-video endpoint a guiding video
    # rides the optional video field at 1.5 times the silent
    # rate, 8.4 x 1.5 = 12.6 per second at 720p. New audio
    # generation is off while a video guides, so no sound
    # control is sold. The Pro tier's same shape reads
    # 11.2 x 1.5 = 16.8 at 1080p and is not wired here.
    "kling_o3_vref": {"720p": 12.6},
    # Happy Horse Reference via WaveSpeed (WaveSpeed's own
    # alibaba/happyhorse-1.0/reference-to-video page, read
    # 2026-12-18): 720p 14.0, 1080p 24.0 per second, one to
    # nine reference images, 3 to 15 seconds. YouArt lists
    # the same task at $0.55/s.
    "happyhorse_ref": {"720p": 14.0, "1080p": 24.0},
    # Happy Horse Edit via WaveSpeed (same maker's
    # video-edit page, read 2026-12-18): billed per SOURCE
    # second, 720p 28.0, 1080p 48.0, source seconds rounded
    # up with a 3 second minimum and a 60 second billed cap;
    # the output is at most 15 seconds. The variant branch
    # in _video_billing_snapshot governs this lane's quotes;
    # this row is the per-source-second rate it reads.
    "happyhorse_edit": {"720p": 28.0, "1080p": 48.0},
    # Vidu 2.0 via Vidu's own API (platform.vidu.com
    # pricing, read 2026-12-18; 1 credit = $0.005): clips
    # are flat priced bundles, 4 s at 720p $0.20 and 8 s at
    # 720p $0.50, carried per second at the worst bundle
    # rate (6.25) in the hailuo23 manner, settlement
    # correcting to the supplier's reported charge where one
    # exists. Reference clips price at 10.0 per second (the
    # 4 s 720p reference bundle, $0.40) in the reference
    # table below; reference jobs past 4 seconds are refused
    # at create because no 8 s reference bundle is published.
    # YouArt lists every 2.0 task at $0.09/s, above the
    # official bundles at both lengths.
    "vidu_20": {"720p": 6.25},
    # Hailuo 2.3 via Kie (follow-up pass, 2026-11-16): Kie sells
    # it per clip, from $0.15 per 6 s 768p clip, carried as
    # $0.15/6 s = 2.5c/s at the 720p tier. Kie publishes no
    # Pro/1080p price, so the lane is 720p-only until one appears
    # (MODEL_RESOLUTIONS below). The per-second carry assumes the
    # per-clip price scales with duration; settlement corrects to
    # the supplier's reported charge where one exists. The model
    # is silent on every route (no native audio). fal's per-clip
    # rates are the fallback below.
    "hailuo23": {"720p": 2.5, "1080p": 4.1667},
    # MiniMax H3 via FrameHush (route audit, 2026-11-26):
    # FrameHush's estimate endpoint, read on the platform's
    # own account, prices MiniMax-H3 at a flat $0.075 per
    # 5-second clip at every tier = 1.5 per second, under
    # BeatAPI's $0.16 / $0.24 / $0.376 per 8-second clip
    # (2.0 / 3.0 / 4.7, recorded in DISPLACED_RATES below as
    # minimax_h3_beatapi). The flat estimate is carried flat;
    # the customer shelf stays frozen on the BeatAPI-built
    # rates (SHELF_PROVIDER_RATES below).
    "minimax_h3": {"480p": 1.5, "720p": 1.5, "1080p": 1.5},
    # Grok Imagine Video 1.5 via Kie (follow-up pass, 2026-11-16):
    # Kie publishes $0.012/s at 480p and $0.0225/s at 720p, the
    # cheapest route at both resolutions. BeatAPI's rates ($0.20 /
    # $0.40 / $0.72 per 8-second clip) are in DISPLACED_RATES below.
    # 1080p tier added 2026-11-17 (Jack's order): Kie now publishes
    # 8 credits ($0.04/s) at 1080p on its own Grok Imagine Video 1.5
    # page (re-verified live 2026-11-17); no 1080p price existed
    # when the lane was first wired, so the tier was dropped then.
    "grok": {"480p": 1.0, "720p": 1.0, "1080p": 4.0},
    # Grok Imagine Video 1.5 as its own lane (2026-11-17, Jack's
    # approval): xAI's grok-imagine-video-1.5 served on Kie under
    # the model id grok-imagine-video-1-5-preview, at the same
    # published Kie rates as the lane above (2.4 / 4.5 / 8 credits
    # per second = $0.012 / $0.0225 / $0.04; Kie's own Grok Imagine
    # Video 1.5 page, read 2026-11-17). Durations 1-15 s, native
    # 1080p, native audio incl. lip-synced dialogue. fal's rates
    # ($0.08 / $0.14 / $0.25 per second) are the fallback below;
    # BeatAPI's ($0.20 / $0.40 / $0.72 per 8-second clip) are in
    # DISPLACED_RATES; xAI direct matches fal and needs an xAI key
    # the platform does not hold, so Kie is the cheapest route
    # that works with existing accounts.
    "grok15": {"480p": 1.02, "720p": 1.91, "1080p": 2.4},
    # Grok Imagine Video 1.5 Lite via fal (2026-11-17): fal's own
    # Grok Imagine page prices Lite at $0.02/s (480p) and $0.03/s
    # (720p), matching xAI's direct API exactly; Kie and BeatAPI
    # publish no Lite listing, so fal is the cheapest verified
    # route. The 1080p tier ($0.14/s) is NOT sold: xAI and fal
    # both document it as upscaled from the 720p generation, and
    # upscaled tiers are never sold as genuine (same rule as the
    # Seedance 2.5 Uncensored 4K tier below). Text and image
    # modes only, 1-15 s, native synchronized audio incl.
    # lip-synced dialogue.
    # Grok Imagine Video 1.5 Lite via UnificAlly
    # (2026-11-27 route audit): adds the 1080p tier the
    # fal route never sold. Displaced fal rates in
    # DISPLACED below.
    "grok15_lite": {"480p": 1.0, "720p": 1.5, "1080p": 7.0},
    # Luma Ray 3.2 via fal is priced per clip ($0.50 / $1.00 /
    # $2.00 at 5 s, double at 10 s): a flat per-second rate at
    # every duration, carried as published.
    "luma_ray32": {"480p": 10.0, "720p": 20.0, "1080p": 40.0},
    # LTX-2.5 via SpicyAPI (route audit, 2026-11-26): its
    # catalog prices lightricks/ltx-2.5 at $0.09 / $0.13 /
    # $0.30 per second (720p / 1080p / 4K), under fal's Pro
    # tier ($0.12 / $0.17 / $0.34, recorded in the fallback
    # table below; the fal endpoints stay wired in app.py, so
    # a fallback is a provider flip). The move also takes the
    # lane off fal's unfunded account, where it cannot run at
    # all today. The customer shelf stays frozen on the
    # fal-built rates (SHELF_PROVIDER_RATES below).
    "ltx25": {"720p": 7.2, "1080p": 10.2, "2K": 19.0, "4K": 30.0},
    # LTX-2.5 Fast via fal: $0.09/s at 720p, $0.13/s at 1080p.
    # 4K tier (2026-11-17, 4K expansion): fal's own LTX-2.5 Fast
    # page prices 4K at $0.30/s; the fal submit maps the tier to
    # its 2160p schema value like the Pro lane (app.py).
    "ltx25_fast": {"720p": 3.0, "1080p": 6.0, "2K": 12.0, "4K": 24.0},
    # HappyHorse 1.1 via OpenRouter (follow-up pass, 2026-11-16):
    # OpenRouter publishes $0.0988/s at 720p and $0.1278/s at
    # 1080p, cheaper than BeatAPI's $0.96 / $1.24 per 8-second
    # clip (DISPLACED_RATES below).
    "happyhorse": {"720p": 9.88, "1080p": 12.78},
    # Pika 2.2 via fal is priced per clip; the audit's published
    # approximations ($0.20 / $0.45 per 5-second clip, doubling
    # at 10 s) convert to these per-second rates.
    "pika22": {"720p": 4.0, "1080p": 9.0},
    # Vidu Q2 via fal (priced 2026-12-18, cheapest-route
    # pass): fal bills Q2 per finished video, not per
    # second — $0.30 for every 720p video, and at 1080p
    # $0.20 per video plus $0.10 per video second (fal's
    # own model-page wording, read 2026-12-18). The
    # governing costs live in FLAT_CLIP_COST_CENTS and
    # FLAT_CLIP_PER_SECOND_CENTS below; this row carries
    # only the worst-case per-second ceiling (the full
    # first-second cost at the lane's 1 s shortest length)
    # for the displays and pause logic that need a
    # per-second figure. The lane carried NO rate from its
    # 2026-11-16 wiring until this pass: the audit found
    # no published per-second price, an invented one would
    # sell the lane at a guessed cost, and the platform
    # pauses any model with no rates.
    "vidu_q2": {"720p": 30.0, "1080p": 30.0},
    # Vidu Q3 via Novita (follow-up pass, 2026-11-16): the first
    # published per-second route for Q3. Novita's Turbo endpoints
    # publish off-peak $0.0179/s at 540p and $0.0268/s at 720p
    # (peak $0.0536/s at 720p); the lane sends off_peak=true to
    # realize the off-peak rates, and the platform's 480p tier
    # maps to Novita's 540p tier. No Turbo 1080p rate is
    # published, so the lane tops out at 720p. The direct Vidu
    # route is wired as a spare in app.py but stays unpriced:
    # Vidu sells credits and publishes no per-second price.
    "vidu_q3": {"480p": 1.79, "720p": 2.68, "1080p": 3.57},
    # Runway Gen-4.5 direct (follow-up pass, 2026-11-16): $0.12/s
    # (12 credits/s at $0.01 per credit). The published figure has
    # no resolution split, so it is carried flat.
    "runway_gen45": {"720p": 12.0, "1080p": 12.0},
    # --- Uncensored video lanes (2026-11-17 wiring pass). Every
    # lane below is an uncensored build of its model on a
    # supplier that adds no refusal layer of its own, flagged
    # uncensored in app.py's UNCENSORED_VIDEO_MODELS. Higgsfield
    # has no uncensored shelf, so no lane here carries a
    # Higgsfield figure: frontier_lane() sells each at the
    # standard hard minimum (cost x FRONTIER_MIN_MARKUP) and the
    # owner at raw cost, like the other un-compared lanes.
    # Grok Imagine in its maker's spicy mode via Kie
    # (2026-11-27 wiring pass): the same grok-imagine
    # text-to-video slug the moderated grok lane rides, with
    # the input's mode carried as spicy on every job. Kie
    # bills the model per second at the same published rates
    # as the moderated lane (2.4 credits = $0.012/s at 480p,
    # 4.5 credits = $0.0225/s at 720p; Kie's own Grok Imagine
    # FAQ, read 2026-11-27), and failed tasks are not charged.
    # Text mode only: Kie's own image-to-video documentation
    # states spicy is not supported with external image inputs
    # and automatically switches to normal there, so the lane
    # refuses image inputs rather than sell a downgrade (the
    # one spicy image path, chaining from a Grok image task on
    # Kie, has no platform input to ride: the platform's Grok
    # image lanes run on VidLab, not Kie). The 1080p tier is
    # NOT sold: Kie's text-to-video schema tops out at 720p
    # (its 1080p rate is an image-to-video tier), so the lane
    # sells the two documented text tiers. Spicy is the
    # model's less-restrictive mode, not an unmoderated one:
    # xAI still filters some prompts server-side and those
    # tasks fail uncharged.
    "grok_unc": {"480p": 1.2, "720p": 2.25},
    # Grok Imagine Video 1.5 in its spicy preset via UnificAlly
    # (2026-11-27 provider-scan pass): the grok.com build of
    # Grok Imagine 1.5 (xai/grok-imagine-1.5-fast-video), the
    # only Grok route outside Kie whose own API reference
    # documents a less-restrictive generation mode on a newer
    # generation: its video_preset enum is custom / spicy /
    # fun / normal, with spicy documented in UnificAlly's own
    # docs as "Extremely spicy/NSFW", and its model page
    # states NSFW output comes via the presets on this build
    # only (the official 1.5 API build is safe-for-work with
    # no presets). Unlike the Kie route above, no downgrade
    # with image inputs is documented anywhere in its schema:
    # the preset rides on text, start-frame and reference
    # jobs alike, so the lane takes images (7 reference caps
    # like the moderated 1.5 lane). UnificAlly's published
    # rates for the model (its model page and pricing page,
    # read 2026-11-27): $0.04/s at 480p, $0.07/s at 720p,
    # $0.125/s at 1080p; billed per second from a prepaid
    # balance, no subscription, the balance never expires
    # (the supplier's own FAQ), failed generations are not
    # charged. Durations 1-30 s (the longest single pass of
    # any Grok route). Spicy is still the maker's
    # less-restrictive preset, not an unmoderated one: xAI
    # can filter server-side and those tasks fail uncharged.
    "grok15_unc": {"480p": 4.0, "720p": 7.0, "1080p": 12.5},
    # Wan 2.2 (uncensored build) via SpicyAPI: the supplier's
    # own catalog API, read 2026-11-17 with the stored key,
    # prices its image-to-video endpoint at $0.019/s at 480p
    # and $0.038/s at 720p. Image mode only on this supplier
    # (no text endpoint is published for the build); silent,
    # like the base model.
    "wan22_unc": {"480p": 1.9, "720p": 3.8},
    # Wan 3.0 (uncensored build) via WaveSpeed (route moved
    # from SpicyAPI 2026-12-18, WaveSpeed catalog sweep):
    # WaveSpeed's own model page for alibaba/wan-3.0/
    # image-to-video-spicy lists $0.05 / $0.10 / $0.20 per
    # second (a 10% promo currently shows $0.045 / $0.09 /
    # $0.18; the lane prices on list like every other lane).
    # SpicyAPI's $0.057 / $0.114 / $0.228 is displaced to
    # DISPLACED_RATES as wan3_unc_spicyapi. Image mode only,
    # same basis as above.
    "wan3_unc": {"480p": 5.0, "720p": 10.0, "1080p": 20.0},
    # Seedance 2.5 (uncensored build) via WaveSpeed (route
    # moved from SpicyAPI 2026-12-18, WaveSpeed catalog
    # sweep): WaveSpeed's own model page for bytedance/
    # seedance-2.5/image-to-video-spicy lists $0.18 / $0.36
    # / $0.90 per second, the same with generate_audio on
    # or off (the lane ships audio on); a 10% promo
    # currently shows $0.162 / $0.324 / $0.81 and the lane
    # prices on list. SpicyAPI's $0.216 / $0.432 / $1.08 is
    # displaced to DISPLACED_RATES as
    # seedance25_unc_spicyapi. A 4K tier exists on the new
    # route at $1.44/s and is not sold. Image mode only,
    # same basis as above.
    "seedance25_unc": {"480p": 18.0, "720p": 36.0, "1080p": 90.0},
    # Vidu Q3 (uncensored build) via SpicyAPI, same catalog
    # read: $0.0665/s at its 540p tier, $0.1425 at 720p,
    # $0.152 at 1080p. The platform's 480p tier maps to the
    # supplier's 540p tier, the same mapping the Novita Q3
    # lane uses. Image mode only, same basis as above.
    "vidu_q3_unc": {"480p": 6.65, "720p": 14.25, "1080p": 15.2},
    # MiniMax H3 (uncensored build) via HotAPI: the supplier's
    # model page, read 2026-11-17, prices $0.02/s at 480p,
    # $0.03/s at its 768p tier (the platform's 720p tier) and
    # $0.04/s at 1080p. FLAGGED: the page shows those figures
    # as struck-through promo prices against list prices of
    # $0.08 / $0.12 / $0.16 per second. The lane is seeded at
    # the current selling prices; if the promo ends, the seed
    # understates cost until it is re-read, so the funded
    # verification pass must confirm the charged rate before
    # this lane lights.
    "minimax_h3_unc": {"480p": 2.0, "720p": 3.0, "1080p": 4.0,
                       "2K": 5.0, "4K": 10.0},
    # Wan 2.6 Uncensored via SpicyAPI (route moved from Wiro
    # 2026-11-17, catalog completion pass): the supplier's
    # own model page prices $0.095/s at 720p and $0.1425/s at
    # 1080p, under the Wiro route's $0.10 / $0.15 per second
    # (recorded in DISPLACED_RATES below). Image mode only;
    # the build generates no audio (supplied-track pacing
    # only, which the platform does not send).
    "wan26_unc": {"720p": 9.5, "1080p": 14.25},
    # Wan 2.7 Uncensored via SpicyAPI (same route move): its
    # own model page prices $0.1235/s at 720p and $0.19/s at
    # 1080p, under Wiro's $0.13 / $0.20 (DISPLACED_RATES).
    # Image mode only; generate_audio on by default there.
    "wan27_unc": {"720p": 12.35, "1080p": 19.0},
    # --- SpicyAPI catalog completion (2026-11-17): the rest
    # of the supplier's spicy video families, each priced
    # from its own model page (read 2026-11-17). All are
    # image-to-video only on this supplier. Full record:
    # ~/workspace/sinclip/spicyapi-video-catalog-2026-11-17.md
    # Wan 3.0 Prime (uncensored build) via SpicyAPI:
    # $0.09 / $0.18 / $0.36 per second; generates sound by
    # default (generate_audio on in the submit wiring).
    "wan3prime_unc": {"480p": 9.0, "720p": 18.0, "1080p": 36.0},
    # Wan 2.2 LoRA (uncensored build) via SpicyAPI: $0.024/s
    # at 480p, $0.048/s at 720p, for its 5 or 8 second steps.
    # Silent. Its page also publishes a video-extend task at
    # $0.038 / $0.076 per second; the platform's chaining
    # covers longer lengths, so extend is not wired.
    # 2026-12-18 (all-providers sweep, logged in): the
    # account's own catalog prices this build at $0.0204/s
    # at 480p and $0.0408/s at 720p, 15% under the public
    # page figures above; the logged-in figures are the
    # true rates. No shelf entry exists for this lane, so
    # the customer price follows the cost down.
    "wan22_lora_unc": {"480p": 2.04, "720p": 4.08},
    # Seedance 2.0 (uncensored build) via SpicyAPI: $0.114 /
    # $0.228 / $0.57 per second. A 4K tier is published at
    # $1.14/s with no native/upscaled label on its page, so
    # it is NOT sold (genuine-4K rule); flagged in the
    # catalog record. generate_audio on.
    "seedance2_unc": {"480p": 11.4, "720p": 22.8, "1080p": 57.0},
    # Seedance 2.0 Fast (uncensored build) via SpicyAPI:
    # $0.081/s at 480p, $0.1742/s at 720p. generate_audio on.
    "seedance2fast_unc": {"480p": 5.3, "720p": 11.3},
    # Seedance 2.0 Mini (uncensored build) via SpicyAPI:
    # $0.0387/s at 480p, $0.0821/s at 720p. This build
    # generates sound (generate_audio on), unlike the
    # moderated Mini lane, which is silent on its route.
    "seedance2mini_unc": {"480p": 3.0, "720p": 6.0},
    # Seedance 1.5 Pro (uncensored build) via SpicyAPI: its
    # page splits the rate by its audio switch; the lane
    # ships audio on, so it carries the audio-on rates
    # ($0.024 / $0.052 / $0.104 per second). The audio-off
    # rates ($0.012 / $0.026 / $0.052) are the same page's
    # other column, recorded here for the day the lane ever
    # sells a silent mode.
    "seedance15pro_unc": {"480p": 2.4, "720p": 5.2, "1080p": 10.4},
    # LTX 2.3 (uncensored build) via SpicyAPI: $0.019 /
    # $0.038 / $0.057 per second. Silent: its endpoint
    # publishes no audio field.
    "ltx23_unc": {"480p": 1.9, "720p": 3.8, "1080p": 5.7},
    # LTX 2.3 LoRA (uncensored build) via SpicyAPI: $0.0285 /
    # $0.0475 / $0.0665 per second. Silent, same basis. Its
    # built-in LoRA overrides are not sent (the supplier's
    # default mix applies).
    "ltx23_lora_unc": {"480p": 2.85, "720p": 4.75, "1080p": 6.65},
    # Wan 3.0 Pro Uncensored via Wiro (the only source): per
    # run, linear in duration; the 1080p tier is $0.90 per
    # 5 s = $0.18/s. 2K ($1.00 per 5 s = $0.20/s) and 4K
    # ($1.15 per 5 s = $0.23/s) tiers wired 2026-11-17,
    # parity pass, at the supplier's own tier labels.
    "wan3pro_unc": {"1080p": 14.4, "2K": 16.0, "4K": 18.4},
    # --- VidLab wiring (2026-11-23, Jack's order). Every rate
    # below is VidLab's own catalog price (GET /v1/models, read
    # 2026-11-23), converted to cents per second. The platform
    # refresh re-reads VidLab's public catalog on the same
    # schedule and keeps these lanes' live rates fresh (app.py).
    # Settlement uses the provider's own reported charge (the
    # generation's price_usd), never this estimate.
    # VidLab 1.5: flat $0.02/s at any length; the model makes
    # fixed 10-second clips at one size, carried at the 720p
    # tier (app.py restricts the lane to 10 s and 720p).
    "vidlab15": {"720p": 4.0},  # current route rate, repaired 2026-12-15
    # VidLab 2: $0.221/s at 720p, $0.377/s at 1080p.
    "vidlab2": {"720p": 22.1, "1080p": 37.7},
    # Vidra 3.0: $0.10 / $0.23 / $0.57 / $1.54 per second at
    # 480p / 720p / 1080p / 4k (its 2k tier at $1.40 is not
    # sold; the platform has no 2K video tier on this lane).
    "vidra3": {"480p": 10.0, "720p": 23.0, "1080p": 57.0,
               "2K": 140.0, "4K": 154.0},
    # Seedance 2.5 Boost: 1080p only at $0.27/s.
    "seedance25_boost": {"1080p": 27.0},
    # Catalog expansion (2026-12-22): six more VidLab lanes
    # from the same captured catalog (GET /v1/models, audit
    # capture of 2026-12-21), converted to cents per second.
    # Wan 4 Preview $0.025 / $0.05 / $0.10 and Wan 4 Prime
    # $0.058 / $0.116 / $0.231 at 480p / 720p / 1080p.
    # Seedance 2.5 Priority $0.099 / $0.231 / $0.572 at the
    # same tiers. Wan 2.7 R2V $0.09 / $0.14 at 720p / 1080p.
    # Gemini Omni $0.10 / $0.10 / $0.23 at 720p / 1080p / 4K.
    # Vidu Q4 Preview $0.06 / $0.12 / $0.13 / $0.21 / $0.42
    # at 540p / 720p / 1080p / 2K / 4K (540p sold as 480p).
    "wan4_preview": {"480p": 2.5, "720p": 5.0, "1080p": 10.0},
    "wan4_prime": {"480p": 5.8, "720p": 11.6, "1080p": 23.1},
    "seedance25_priority": {"480p": 9.9, "720p": 23.1,
                            "1080p": 57.2},
    "wan27_r2v": {"720p": 9.0, "1080p": 14.0},
    "gemini_omni": {"720p": 10.0, "1080p": 10.0, "4K": 23.0},
    "vidu_q4_preview": {"480p": 6.0, "720p": 12.0,
                        "1080p": 13.0, "2K": 21.0, "4K": 42.0},
    # Seedance 2.5 Flash via VidLab: $0.085/s at 480p,
    # $0.185/s at 720p. This UNPAUSES the lane: it was wired
    # via WaveSpeed with no published per-second rate (see the
    # closing note this block replaced); VidLab publishes one.
    # Seedance 2.5 Flash (UnificAlly, from the 2026-11-27 route
    # check): UnificAlly's published Flash rates are $0.0416/s
    # (480p) and $0.0896/s (720p) on its model page, under
    # VidLab's 8.5/18.5 at both tiers, so the text and reference
    # modes ride UnificAlly; the image mode stays on VidLab
    # (MODEL_PROVIDER_MODE_OVERRIDES in app.py), because
    # UnificAlly's Flash schema requires BOTH a first and a
    # last frame in frame mode while the lane's image jobs
    # carry a start frame with an optional end frame. The old
    # VidLab rates are preserved in SHELF_PROVIDER_RATES and
    # DISPLACED_RATES under seedance25_flash_vidlab, so customer
    # sells stay shelf-frozen while the true cost drops.
    "seedance25_flash": {"480p": 4.16, "720p": 8.96},
    # PixVerse V6 via VidLab, UNPAUSED the same way: carried
    # at the WITH-AUDIO rates ($0.05/s at 720p, $0.10/s at
    # 1080p; the silent rates are $0.04 / $0.08) because the
    # submit sends generate_audio=true, the lane's shipped
    # shape. Its 540p tier is not sold on this lane.
    "pixverse_v6": {"360p": 3.0, "480p": 4.0, "720p": 5.0, "1080p": 10.0},
    # PixVerse V6 Max via VidLab, with-audio basis like its
    # sibling: $0.05 / $0.07 / $0.13 per second at its 540p /
    # 720p / 1080p tiers; the platform's 480p tier maps to the
    # supplier's 540p tier in the submit (app.py).
    "pixverse_v6_max": {"360p": 4.0, "480p": 5.0, "720p": 7.0, "1080p": 13.0},
    # PixVerse V7 via Kie (2026-12-15): $0.036 / $0.071 /
    # $0.142 / $0.267 per billed second at 480p / 720p /
    # 1080p / 2K, native audio included. Reference mode
    # bills the output plus the total reference video
    # length, summed and rounded up once (validation in
    # app.py); reference images and audio add nothing.
    # No Higgsfield figure is recorded; x1.25, owner raw.
    "pixverse_v7": {"480p": 3.6, "720p": 7.1, "1080p": 14.2,
                    "2K": 26.7},
    # Vidu Q4 Preview via Kie (route audit, 2026-11-26):
    # Kie's vidu-q4 pages price the tiers at $0.036 / $0.076 /
    # $0.096 per second (540p / 720p / 1080p), under VidLab's
    # $0.06 / $0.12 / $0.13 (recorded in DISPLACED_RATES below
    # as vidu_q4_vidlab). The platform's 480p tier maps to the
    # supplier's 540p tier, the same mapping the VidLab route
    # used. The customer shelf stays frozen on the VidLab-built
    # rates (SHELF_PROVIDER_RATES below).
    # 2K/4K tiers (2026-12-15): $0.152 / $0.312 per output
    # second on the per-resolution route in app.py. The
    # frozen shelf below carries only the older tiers, so
    # these price from their true rates.
    "vidu_q4": {"480p": 3.6, "720p": 7.6, "1080p": 8.0,
                "2K": 15.2, "4K": 31.2},
    # Wan 2.5 via VidLab: $0.05 / $0.08 / $0.13 per second.
    "wan25": {"480p": 5.0, "720p": 6.0, "1080p": 10.0},
    # Wan 2.6 via VidLab: $0.07/s at 720p, $0.11/s at 1080p.
    "wan26": {"720p": 6.0, "1080p": 10.0},
    # Wan 2.6 Flash via VidLab, WITH-AUDIO basis: $0.05/s at
    # 720p, $0.07/s at 1080p (silent is $0.03 / $0.05); the
    # submit sends generate_audio=true.
    "wan26_flash": {"720p": 3.0, "1080p": 5.0},
    # Wan 2.7 via VidLab: $0.09/s at 720p, $0.14/s at 1080p.
    # Wan 2.7 via UnificAlly (2026-11-27 route audit):
    # 720p ties the displaced VidLab rate, 1080p is
    # cheaper. Displaced rates in DISPLACED below.
    "wan27": {"720p": 8.0, "1080p": 12.0},
    # Kling 2.6 Standard via VidLab: flat $0.05/s, one size,
    # carried at the 720p tier.
    # Kling 2.6 Standard via UnificAlly (2026-11-27 route
    # audit): the std (720p) rate; native audio is a
    # pro-tier feature there, so the lane stays silent
    # like the VidLab route. Displaced rates below.
    "kling26_std": {"720p": 3.22},
    # Kling 2.6 Pro via UnificAlly (2026-12-02, the Pro
    # lane Jack approved after the capability pass): the
    # same model id as the std lane, in pro mode WITH
    # native_audio sent — the only 2.6 shape that speaks.
    # UnificAlly's own Kling 2.6 page (read 2026-12-02)
    # prices pro mode at $0.063/s silent and $0.126/s
    # with native audio; the lane always sends
    # native_audio, so the with-audio rate is the basis.
    # Cheapest wired route for 2.6 Pro with audio: fal
    # publishes $0.14/s with audio, CometAPI $0.133/s
    # (no voice control), Kling's own API $0.14/s. Pro
    # renders 1080p only on this route. No Higgsfield
    # figure for Kling 2.6 exists in the recorded
    # tables, so the lane sells at the x1.25 minimum
    # with can_undercut unanswered.
    "kling26_pro": {"1080p": 10.94},
    # Kling O1 via VidLab: $0.09/s at 720p, $0.12/s at 1080p.
    # Kling O1 via UnificAlly (2026-11-27 route audit).
    # Displaced VidLab rates in DISPLACED below.
    "kling_o1": {"720p": 6.0, "1080p": 8.0},
    # Kling O3 Standard and Pro via WaveSpeed (wired
    # 2026-12-18, WaveSpeed catalog sweep): a frontier model
    # Moonfactory did not carry. WaveSpeed's own model pages
    # (read 2026-12-18) price the Standard tier at $0.084/s
    # silent and $0.112/s with sound, and the Pro tier at
    # $0.112/s silent and $0.14/s with sound; the endpoints
    # take no resolution field, and Kling's O3 tiering is
    # Standard 720p and Pro 1080p (a separate 4K endpoint
    # exists on WaveSpeed and is not sold). The rows carry
    # the with-sound rates because the lane's sound control
    # is an included toggle priced on that basis, the same
    # convention as the Kling 3.0 lane. No cheaper route
    # for O3 was verified on any supplier Moonfactory
    # already uses (the anywhere sweep read Higgsfield's
    # O3 retail at $0.0945 / $0.1263 per second, above
    # these raw rates at both tiers). No Higgsfield figure
    # is recorded in the policy tables for O3 as a
    # Moonfactory lane, so the lanes sell at the x1.25
    # minimum. PAYLOAD-UNVERIFIED until a funded job proves
    # the submit.
    "kling_o3": {"720p": 11.2},
    "kling_o3_pro": {"1080p": 14.0},
    # Hailuo 2.3 Fast via VidLab: $0.04/s at its 768p tier
    # (the platform's 720p tier maps to it in the submit),
    # $0.06/s at 1080p.
    # Hailuo 2.3 Fast via UnificAlly (2026-11-27 route
    # audit): the dearest published duration variant at
    # each tier is the basis (768p 10s at 720p tier).
    # Displaced VidLab rates in DISPLACED below.
    "hailuo23_fast": {"720p": 2.88, "1080p": 4.95},
    # MiniMax H3 Max via VidLab (the HOSTED API route; the
    # H3 weights license does not govern hosted API terms):
    # $0.05 / $0.08 / $0.16 per second at 480p / its 768p tier
    # (platform 720p) / 1080p.
    # MiniMax H3 Max: 480p/720p via UnificAlly (2026-11-27
    # route audit); 1080p stays on VidLab (UnificAlly's
    # H3 Max caps at 768p, sold as the 720p tier). The
    # per-resolution split lives in app.py's
    # MODEL_PROVIDER_OVERRIDES.
    "minimax_h3_max": {"480p": 4.5, "720p": 6.4, "1080p": 16.0},
    # Vidu Q3 Pro via VidLab: $0.07 / $0.15 / $0.16 per second
    # at its 540p (platform 480p) / 720p / 1080p tiers.
    "vidu_q3_pro": {"480p": 4.5, "720p": 10.0, "1080p": 12.0},
    # Vidu Q3 Turbo via VidLab: $0.04 / $0.06 / $0.07.
    "vidu_q3_turbo": {"480p": 3.5, "720p": 6.0, "1080p": 6.5},
    # Vidu Q3 Mix via VidLab: $0.13/s at 720p, $0.15/s at
    # 1080p (reference-images model; no 540p tier published).
    "vidu_q3_mix": {"720p": 12.0, "1080p": 15.0},
    # SkyReels V4 Fast via VidLab: $0.08 / $0.11 / $0.28.
    "skyreels_v4_fast": {"480p": 8.0, "720p": 11.0, "1080p": 28.0},
    # SkyReels V4 Standard via VidLab: $0.11 / $0.14 / $0.35.
    "skyreels_v4_std": {"480p": 11.0, "720p": 14.0, "1080p": 35.0},
    # Seedance 1.5 Pro via VidLab (the moderated model; the
    # uncensored build stays on SpicyAPI): $0.03 / $0.06 /
    # $0.14 per second. This route publishes no audio switch,
    # so the lane is silent-with-voiceover here (LANE_AUDIO).
    "seedance15pro": {"480p": 2.04, "720p": 4.4, "1080p": 10.8},
    # Seedance 1.0 Pro Fast via UnificAlly (2026-11-27
    # route audit): $0.007 / $0.015 / $0.037 per second.
    # Displaced VidLab rates in DISPLACED below.
    "seedance10pro_fast": {"480p": 0.7, "720p": 1.5, "1080p": 3.7},
    # Vidu Q2 carries no fallback: its only route is the
    # fal per-video pricing recorded in the main table
    # (2026-12-18; before that pass the lane carried no
    # rate at all — no published per-second price anywhere,
    # VidLab included, as it lists no Vidu Q2).
    # UnificAlly catalog wiring (2026-11-27): lanes the
    # platform did not carry, each on its cheapest (and
    # only) route. Kling mode tiers: std bills as 720p,
    # pro as 1080p.
    "kling21": {"720p": 5.04, "1080p": 8.82},
    "kling21_master": {"1080p": 25.2},
    "kling25_turbo": {"720p": 3.78, "1080p": 6.3},
    "kling3_turbo": {"720p": 8.0, "1080p": 10.0},
    "seedance10": {"480p": 1.5, "720p": 3.0},
    "seedance10_pro": {"480p": 2.2, "720p": 3.7, "1080p": 9.0},
    "hailuo20": {"720p": 3.89, "1080p": 6.48},
    "h3_lite": {"480p": 2.25, "720p": 3.6},
    "h3_fast": {"480p": 4.0, "720p": 6.0},
    "h3_max_turbo": {"480p": 2.25, "720p": 3.6},
    "happyhorse10": {"720p": 11.9, "1080p": 20.4},
    # Veo 3.1 Lite Relaxed via UnificAlly: flat per-clip
    # costs in FLAT_CLIP_COST_CENTS below; this row is
    # the worst-case per-second ceiling (flat at 4s).
    "veo3_lite_relaxed": {"720p": 1.875, "1080p": 2.5,
                          "4K": 16.875},
}

# Fallback supplier data, kept for the record and never shown to
# users: Seedance 2.5 via fal costs $0.215/s (480p) and $0.462/s
# (720p) with no 1080p tier (the lane's primary is FrameHush
# since 2026-11-26; before that the mixed CometAPI/BeatAPI
# route, whose rates sit in DISPLACED_RATES below). The Wan and Kling 3.0 rows are
# the fal routes those lanes ran on before the 2026-11-16 route
# rule made BeatAPI primary; their fal endpoints stay wired in
# app.py, so a fallback is a provider flip, not a rebuild. The
# Seedance 2.0 rows are fal's published text-to-video rates from
# the 2026-11-16 audit, recorded in case that family's primary
# lane ever needs a fallback wiring. If a primary supplier ever
# goes away, this table is the starting point.
FALLBACK_PROVIDER_RATES_CENTS_PER_SECOND = {
    "seedance": {"480p": 21.5, "720p": 46.2},
    # LTX-2.5 via fal, Pro tier ($0.12 / $0.17 / $0.34 per
    # second): the lane's primary until the 2026-11-26 route
    # audit moved it to SpicyAPI; the fal endpoints stay
    # wired in app.py.
    "ltx25": {"720p": 12.0, "1080p": 17.0, "4K": 34.0},
    "wan3": {"480p": 5.0, "720p": 10.0, "1080p": 20.0},
    "wan3_prime": {"480p": 6.8, "720p": 14.0, "1080p": 28.0},
    "kling3": {"720p": 12.6, "1080p": 16.8},
    "seedance2": {"480p": 30.34, "720p": 30.34, "1080p": 30.34},
    "seedance2_fast": {"720p": 24.34},
    "seedance2_mini": {"720p": 20.34},
    # fal rates displaced by the 2026-11-16 follow-up pass when
    # those lanes moved to cheaper primaries (Kie, PiAPI,
    # Eachlabs). Their fal endpoints stay wired in app.py where
    # they exist, so a fallback is a provider flip, not a rebuild.
    "kling3_omni": {"720p": 11.2, "1080p": 14.0},
    "hailuo23": {"720p": 5.6, "1080p": 8.2},
    # veo3's rows are fal's with-audio rates ($0.40/s, $0.60/s
    # at 4K): the fallback since the lane moved to Kie's flat
    # per-clip pricing on 2026-11-25 (the fal route served the
    # lane's 4K tier until then via MODEL_PROVIDER_OVERRIDES).
    "veo3": {"720p": 40.0, "1080p": 40.0, "4K": 60.0},
    # Veo 3.1 Fast via fal, with audio ($0.15/s at 720p and
    # 1080p, $0.35/s at 4K): the lane's primary until the
    # 2026-11-25 move to Kie's flat per-clip pricing; the fal
    # endpoints stay wired in app.py as the fallback.
    "veo3_fast": {"720p": 15.0, "1080p": 15.0, "4K": 35.0},
    "veo3_lite": {"720p": 5.0, "1080p": 8.0},
    # Grok Imagine Video 1.5 via fal (2026-11-17): fal's own
    # page prices the 1.5 endpoints at $0.08 / $0.14 / $0.25 per
    # second (text / image / reference modes at 480p; input
    # images add $0.01 each on the image-led modes, absorbed in
    # the post cost like the other lanes). Recorded as the
    # fallback for the grok15 lane, whose primary is Kie.
    "grok15": {"480p": 8.0, "720p": 14.0, "1080p": 25.0},
}

# Rates displaced by the 2026-11-16 follow-up pass to a cheaper
# primary on a NON-fal supplier, plus spare-route rates, kept for
# the record exactly like the fal fallback table above. Nothing
# reads this table; it exists so a route flip never has to
# re-derive a published price.
DISPLACED_RATES_CENTS_PER_SECOND = {
    # BeatAPI rates displaced by the 2026-11-26 route audit's
    # FrameHush moves (Wan 3.0 and MiniMax H3; the suppliers'
    # model ids stay wired in app.py, so a flip back is a
    # provider change, not a rebuild).
    "wan3_beatapi": {"480p": 3.55, "720p": 7.1, "1080p": 13.6},
    "minimax_h3_beatapi": {"480p": 2.0, "720p": 3.0, "1080p": 4.7},
    # BeatAPI rates displaced by Kie / CometAPI / OpenRouter.
    "wan3_prime": {"480p": 6.05, "720p": 10.5, "1080p": 21.0},
    "kling3": {"720p": 11.0, "1080p": 13.0},
    # SpicyAPI's Kling 3.0 rates (live catalog, Kling route
    # hunt 2026-11-27): the wired route for the lane's text and
    # image modes under app.py's per-mode split, recorded here
    # because the lane's PROVIDER_RATES row stays the Kie basis
    # (reference mode shares the row and still runs on Kie).
    # With audio: $0.1008 / $0.1344 per second at 720p / 1080p,
    # $0.336 at 4K either way. (Historical note: this entry
    # predates the 2026-12-18 ToAPIs switch; SpicyAPI no
    # longer serves the lane's text and image modes.)
    "kling3_spicyapi": {"720p": 10.08, "1080p": 13.44, "4K": 33.6},
    "kling4": {"720p": 18.0, "1080p": 28.0},
    # BeatAPI's Seedance 2.6 Flash rates at 720p / 1080p,
    # displaced 2026-12-28 (domination wave 1) by the
    # FrameHush #58 move recorded at the lane's row above.
    # BeatAPI's submit stays wired in app.py: it still
    # serves the lane's 480p tier and is the flip back for
    # the two moved tiers.
    "seedance26_flash_beatapi": {"720p": 12.85, "1080p": 32.05},
    "seedance": {"720p": 19.4},
    "seedance2_fast": {"480p": 6.072, "720p": 12.251},
    # VidLab rates displaced by the 2026-11-26 route audit's
    # SpicyAPI move for Seedance 2.0 Fast.
    "seedance2_fast_vidlab": {"480p": 5.0, "720p": 11.0},
    # VidLab rates displaced by the same audit's Kie move for
    # Vidu Q4 Preview.
    "vidu_q4_vidlab": {"480p": 6.0, "720p": 12.0, "1080p": 13.0},
    # VidLab rates displaced by the 2026-11-27 UnificAlly move
    # for Seedance 2.5 Flash (text and reference modes; the
    # image mode still runs on VidLab under the per-mode
    # split in app.py).
    "seedance25_flash_vidlab": {"480p": 8.5, "720p": 18.5},
    "seedance2_mini": {"480p": 3.283, "720p": 7.363},
    "omni12": {"720p": 4.9, "1080p": 7.28},
    # BeatAPI's Gemini Omni 1.1 Flash rates ($0.48 / $0.72 /
    # $1.44 per 8-second clip), displaced by YouArt's flat
    # per-run prices 2026-12-18. BeatAPI's submit stays
    # wired in app.py as the flip back.
    "omni11_beatapi": {"720p": 6.0, "1080p": 9.0, "4K": 18.0},
    "grok": {"480p": 2.5, "720p": 5.0, "1080p": 9.0},
    # BeatAPI's published rates for its grok-imagine-video-1.5
    # model id ($0.20 / $0.40 / $0.72 per 8-second clip),
    # displaced by Kie for the grok15 lane exactly as for the
    # lane above; the supplier id is recorded in app.py's
    # BEATAPI_MODEL_IDS so a flip needs no re-derivation.
    "grok15": {"480p": 2.5, "720p": 5.0, "1080p": 9.0},
    "happyhorse": {"720p": 12.0, "1080p": 15.5},
    # Spare route: MiniMax direct for H3 (768P flagship $0.08/s).
    # BeatAPI stays primary; the direct submit/poll functions are
    # wired in app.py and this is the published rate if the lane
    # ever flips.
    "minimax_h3_direct": {"720p": 8.0},
    # Uncensored-lane routes displaced by the 2026-11-17 pass
    # (cheapest route wired primary; these stay for the record).
    # HotAPI's Wan 3.0 (uncensored build) route: $0.075/s at
    # 480p from its published guide (its higher tiers were not
    # read; SpicyAPI is cheaper at the tier that was).
    "wan3_unc": {"480p": 7.5},
    # SpicyAPI rates displaced by the 2026-12-18 WaveSpeed
    # move for the two uncensored lanes below (the SpicyAPI
    # submit path and its model ids stay wired in app.py as
    # the spare route): Wan 3.0 spicy at $0.057 / $0.114 /
    # $0.228 per second and Seedance 2.5 spicy at $0.216 /
    # $0.432 / $1.08 per second.
    "wan3_unc_spicyapi": {"480p": 5.7, "720p": 11.4,
                          "1080p": 22.8},
    "seedance25_unc_spicyapi": {"480p": 21.6, "720p": 43.2,
                                "1080p": 108.0},
    # HotAPI's Wan 2.7 (uncensored build) route: $0.26/s at
    # 720p and $0.40/s at 1080p from its published guide.
    "wan27_unc": {"720p": 26.0, "1080p": 40.0},
    # Wiro routes displaced 2026-11-17 when the Wan 2.6 / 2.7
    # uncensored lanes moved to cheaper SpicyAPI rates (the
    # Wiro submit path stays wired in app.py as the spare).
    # Wiro priced per run, linear in duration: 2.6 at 720p
    # $0.50/$1.00/$1.50 and 1080p $0.75/$1.50/$2.25 for
    # 5/10/15 s; 2.7 at 720p $0.65/$1.30/$1.95 and 1080p
    # $1.00/$2.00/$3.00, carried per-second as before.
    "wan26_unc_wiro": {"720p": 10.0, "1080p": 15.0},
    "wan27_unc_wiro": {"720p": 13.0, "1080p": 20.0},
    # SpicyAPI's MiniMax H3 (uncensored build) rates, read
    # from its own model page 2026-11-17: $0.038/s at 480p,
    # $0.057 at its 540p tier (no platform tier), $0.084 at
    # its 768p tier (the platform's 720p), $0.152 at 1080p.
    # NOT wired: the lane's HotAPI route is cheaper at every
    # comparable tier (see the lane's rate entry above), so
    # the lane stays on HotAPI and these stay for the record.
    "minimax_h3_unc_spicyapi": {"480p": 3.8, "720p": 8.4,
                                "1080p": 15.2},
    # Kie routes displaced 2026-11-23 when the Kling 4.0 and
    # Seedance 2.0 Fast lanes moved to cheaper VidLab primaries
    # (the Kie submit paths stay wired in app.py as spares).
    "kling4_kie": {"720p": 14.25, "1080p": 21.25},
    "seedance2_fast_kie": {"480p": 5.9, "720p": 12.4},
    # Eachlabs rates displaced 2026-11-25 when Veo 3.1 Lite
    # moved to Kie's flat per-clip pricing (the Eachlabs
    # submit path stays wired in app.py as the spare). These
    # are the no-audio per-second rates the lane ran on from
    # the 2026-11-16 follow-up pass.
    "veo3_lite_eachlabs": {"720p": 3.0, "1080p": 8.0},
    # PiAPI rates displaced 2026-11-25 when Veo 3.1 moved to
    # Kie's flat per-clip pricing: $0.12/s flat at 720p and
    # 1080p on the NO-AUDIO basis (its with-audio rate was
    # $0.24/s), the route the lane ran on from the 2026-11-16
    # follow-up pass. Record only: PiAPI is out under Jack's
    # no-expiring-credits rule, so this route does not come
    # back; the PiAPI submit stays wired in app.py as a spare
    # for the record, like the other displaced routes.
    "veo3_piapi": {"720p": 12.0, "1080p": 12.0},
    # Seedance 2.5 routes displaced 2026-11-26 when the lane
    # moved to FrameHush's cheaper per-second endpoint: the
    # CometAPI tiers the lane ran on from the 2026-11-16
    # follow-up pass (its own models API "Actual price /
    # second": 80% of the official $0.103 / $0.231) and the
    # BeatAPI 1080p tier (BeatAPI's displaced 720p rate is the
    # plain "seedance" entry above). Both submits stay wired
    # in app.py as spares, so a flip back needs no
    # re-derivation.
    "seedance_cometapi": {"480p": 8.24, "720p": 18.48},
    "seedance_beatapi": {"1080p": 48.1},
    # Higgsfield's own MAGI-2 API rate, displaced 2026-11-26
    # when the lane moved to FrameHush's magi-2-1080P endpoint
    # ($0.06/s against this flat $0.08/s, generated audio
    # included on both routes). The Higgsfield submit stays
    # wired in app.py as the spare: it lights again if a
    # HIGGSFIELD_API_KEY ever lands in the secret store and
    # the lane is pointed back.
    "magi2_higgsfield": {"1080p": 8.0},
    # UnificAlly route audit (2026-11-27): rates displaced
    # by the swaps to UnificAlly. The displaced submits
    # stay wired in app.py as spares where the route has
    # one (VidLab specs, the fal endpoint, the Kie submit).
    "seedance10pro_fast_vidlab": {"480p": 1.5, "720p": 3.0,
                                  "1080p": 6.0},
    "seedance2_beatapi": {"720p": 15.593, "1080p": 38.842,
                          "4K": 80.19},
    "seedance2_fast_spicyapi": {"480p": 4.5, "720p": 9.68},
    "seedance2_mini_kie": {"480p": 1.9, "720p": 4.1},
    "hailuo23_fast_vidlab": {"720p": 4.0, "1080p": 6.0},
    "minimax_h3_max_vidlab": {"480p": 5.0, "720p": 8.0},
    "omni12_kie": {"720p": 4.5, "1080p": 5.0},
    "grok15_lite_fal": {"480p": 2.0, "720p": 3.0},
    "veo3_kie": {"720p": 31.25, "1080p": 31.875, "4K": 46.25},
    "kling4_vidlab": {"720p": 13.5, "1080p": 20.0},
    "kling4_flash_kie": {"720p": 8.5},
    # UnificAlly rates displaced 2026-12-18 when Kling 4.5
    # Preview moved to Kie's cheaper endpoints (the
    # UnificAlly submit stays wired in app.py as the spare).
    "kling45_preview_unifically": {"480p": 5.5, "1080p": 20.6},
    # Kling 4.5 Preview's Kie rate at 1080p, displaced by
    # FrameHush channel 53 (domination wave 3, 2026-12-28).
    "kling45_preview_kie": {"1080p": 17.7},
    # Cheapest-anywhere pass (2026-12-18): rates displaced
    # when the lanes below moved to their cheapest routes
    # (ToAPIs, Kie, Replicate, HotAPI, WaveSpeed, Vidu
    # official, CometAPI, MiniMax direct). The displaced
    # submits stay wired in app.py as spares where they
    # exist.
    "kling3_omni_unifically": {"720p": 10.1, "1080p": 12.6,
                               "4K": 37.75},
    "kling_o1_unifically": {"720p": 7.56, "1080p": 10.08},
    "kling3_turbo_unifically": {"720p": 10.08, "1080p": 12.6},
    "kling26_std_unifically": {"720p": 3.78},
    "kling26_pro_unifically": {"1080p": 12.6},
    "grok15_kie": {"480p": 1.2, "720p": 2.25, "1080p": 4.0},
    "hailuo20_unifically": {"720p": 5.04, "1080p": 7.35},
    "seedance15pro_vidlab": {"480p": 3.0, "720p": 6.0,
                             "1080p": 14.0},
    "seedance2_fast_unifically": {"480p": 4.44, "720p": 9.18},
    "wan26_vidlab": {"720p": 7.0, "1080p": 11.0},
    "wan27_unifically": {"720p": 9.0, "1080p": 13.5},
    "ltx25_fast_fal": {"720p": 9.0, "1080p": 13.0,
                       "2K": 19.0, "4K": 30.0},
    "seedance2fast_unc_spicyapi": {"480p": 8.1, "720p": 17.42},
    "seedance2mini_unc_spicyapi": {"480p": 3.87, "720p": 8.21},
    "seedance25_unc_spicyapi": {"480p": 21.6, "720p": 43.2,
                                "1080p": 108.0},
    "wan3_unc_spicyapi": {"480p": 5.7, "720p": 11.4,
                          "1080p": 22.8},
    "wan3pro_unc_wiro": {"1080p": 18.0, "2K": 20.0, "4K": 23.0},
    "vidu_q3_pro_vidlab": {"480p": 7.0, "720p": 15.0,
                           "1080p": 16.0},
    "vidu_q3_turbo_vidlab": {"480p": 4.0, "720p": 6.0,
                             "1080p": 7.0},
    "vidu_q3_mix_vidlab": {"720p": 13.0, "1080p": 15.0},
    "wan25_vidlab": {"480p": 5.0, "720p": 8.0, "1080p": 13.0},
    "h3_fast_unifically": {"480p": 4.14, "720p": 7.2},
    "kling_o1_vidlab": {"720p": 9.0, "1080p": 12.0},
    "kling26_std_vidlab": {"720p": 5.0},
    "wan27_vidlab": {"720p": 9.0, "1080p": 14.0},
}

# Resolutions each per-second model can actually be ordered at.
# Models absent here accept every entry in RESOLUTIONS.
MODEL_RESOLUTIONS = {
    "seedance": ("480p", "720p", "1080p", "4K"),
    "seedance2": ("480p", "720p", "1080p", "4K"),
    "seedance26": ("720p", "1080p", "4K"),
    "seedance26_flash": ("480p", "720p", "1080p"),
    "veo3": ("720p", "1080p", "4K"),
    "veo3_fast": ("720p", "1080p", "4K"),
    "kling3": ("720p", "1080p", "4K"),
    "kling4": ("720p", "1080p", "4K"),
    "kling4_flash": ("720p",),
    "kling45_preview": ("480p", "1080p"),
    # Vidu Q2 sells only the tiers fal prices per video
    # (2026-12-18): the flat 720p tier and the 1080p
    # flat-plus-per-second tier. fal's Q2 tiers are 360p /
    # 520p / 720p / 1080p, so the shelf's 480p tier has no
    # fal per-video price and is not offered on this lane
    # rather than priced by invention.
    "vidu_q2": ("720p", "1080p"),
    "kling3_omni": ("720p", "1080p", "4K"),
    "seedance2_fast": ("480p", "720p"),
    "seedance2_mini": ("480p", "720p"),
    "veo3_lite": ("720p", "1080p", "4K"),
    "omni12": ("360p", "720p", "1080p", "4K"),
    "omni11": ("360p", "720p", "1080p", "4K"),
    # YouArt gap fill (2026-12-18): the tiers each new lane
    # sells, per the route notes at the rate rows above.
    "seedance25_omni": ("480p", "720p", "1080p"),
    "seedance25_flash_omni": ("480p", "720p"),
    "omni10": ("720p",),
    "flux3_video": ("720p", "1080p", "2K", "4K"),
    # Registry integration lanes (2026-12-22): the sizes each
    # model really makes on its fal route.
    "ltx23": ("1080p", "2K", "4K"),
    "framepack": ("480p", "720p"),
    "mischief1": ("480p", "720p"),
    "longcat_video": ("480p", "720p"),
    "longcat_video_distilled": ("480p", "720p"),
    "ltx23_fast": ("1080p", "2K", "4K"),
    "flux3_max": ("720p", "1080p", "2K", "4K"),
    "hailuo02": ("720p",),
    "hailuo02_pro": ("1080p",),
    # Catalog expansion wave 3 lanes (2026-12-22): the
    # tiers each model really makes on its fal route.
    # HeyGen's 768p tier sells as 720p; Hailuo 02 Fast's
    # 512p render sells as 480p; PixVerse C1's 540p tier
    # sells as 480p.
    "heygen_video": ("480p", "720p", "1080p", "2K"),
    "veo3_fal": ("720p", "1080p"),
    "veo3_fast_fal": ("720p", "1080p"),
    "pixverse_c1": ("360p", "480p", "720p", "1080p"),
    "hailuo02_fast": ("480p",),
    "framepack_f1": ("480p", "720p"),
    "vidu_q1": ("1080p",),
    "kandinsky6_pro": ("480p",),
    "ltxv13b_distilled": ("480p", "720p"),
    "wan3_omni_ref": ("480p", "720p", "1080p"),
    "kling_o3_vref": ("720p",),
    "happyhorse_ref": ("720p", "1080p"),
    "happyhorse_edit": ("720p", "1080p"),
    "vidu_20": ("720p",),
    "hailuo23": ("720p", "1080p"),
    "luma_ray32": ("720p", "1080p"),
    "ltx25": ("720p", "1080p", "2K", "4K"),
    "ltx25_fast": ("720p", "1080p", "2K", "4K"),
    "happyhorse": ("720p",),  # larger size field unconfirmed
    "pika22": ("720p", "1080p"),
    "grok": ("480p", "720p", "1080p"),
    "grok15": ("480p", "720p", "1080p"),
    # Lite sells only its genuine tiers: its 1080p is upscaled
    # from 720p on every route (see the rate entry above).
    "grok15_lite": ("480p", "720p", "1080p"),
    "vidu_q3": ("480p", "720p", "1080p"),
    "runway_gen45": ("720p",),
    # Grok Imagine spicy sells only the two tiers Kie's
    # text-to-video schema documents (its 1080p is an
    # image-to-video tier; see the rate entry above).
    "grok_unc": ("480p", "720p"),
    # Grok Imagine 1.5 spicy sells all three tiers its
    # UnificAlly schema documents (480p / 720p / 1080p).
    "grok15_unc": ("480p", "720p", "1080p"),
    "wan22_unc": ("480p", "720p"),
    "wan3_unc": ("480p", "720p", "1080p"),
    "seedance25_unc": ("480p", "720p", "1080p"),
    "vidu_q3_unc": ("480p", "720p", "1080p"),
    "minimax_h3_unc": ("480p", "720p", "1080p", "2K", "4K"),
    "wan26_unc": ("720p", "1080p"),
    "wan27_unc": ("720p", "1080p"),
    "wan3pro_unc": ("1080p", "2K", "4K"),
    "wan3prime_unc": ("480p", "720p", "1080p"),
    "wan22_lora_unc": ("480p", "720p"),
    "seedance2_unc": ("480p", "720p", "1080p"),
    "seedance2fast_unc": ("480p", "720p"),
    "seedance2mini_unc": ("480p", "720p"),
    "seedance15pro_unc": ("480p", "720p", "1080p"),
    "ltx23_unc": ("480p", "720p", "1080p"),
    "ltx23_lora_unc": ("480p", "720p", "1080p"),
    "wan_motion": ("720p",),
    "kling26_motion": ("720p", "1080p"),
    "kling3_motion": ("720p", "1080p"),
    # VidLab lanes (2026-11-23): the tiers each lane sells.
    # vidu_q4 gains its 480p tier here (VidLab publishes the
    # 540p rate the platform tier maps to).
    "vidlab15": ("720p",),
    "vidlab2": ("720p", "1080p"),
    "vidra3": ("480p", "720p", "1080p", "2K", "4K"),
    "seedance25_boost": ("1080p",),
    "wan4_preview": ("480p", "720p", "1080p"),
    "wan4_prime": ("480p", "720p", "1080p"),
    "seedance25_priority": ("480p", "720p", "1080p"),
    "wan27_r2v": ("720p", "1080p"),
    "gemini_omni": ("720p", "1080p", "4K"),
    "vidu_q4_preview": ("480p", "720p", "1080p", "2K", "4K"),
    "seedance25_flash": ("480p", "720p"),
    "pixverse_v6": ("360p", "480p", "720p", "1080p"),
    "pixverse_v6_max": ("360p", "480p", "720p", "1080p"),
    "pixverse_v7": ("480p", "720p", "1080p", "2K"),
    "vidu_q4": ("480p", "720p", "1080p", "2K", "4K"),
    "wan25": ("480p", "720p", "1080p"),
    "wan26": ("720p", "1080p"),
    "wan26_flash": ("720p", "1080p"),
    "wan27": ("720p", "1080p"),
    "kling26_std": ("720p",),
    "kling26_pro": ("1080p",),
    # HappyWan and HappyWan Prime (2026-12-08): both
    # editions sell all three tiers on their wired routes
    # (BeatAPI for HappyWan, fal for Prime).
    "happywan": ("480p", "720p", "1080p"),
    "happywan_prime": ("480p", "720p", "1080p"),
    # HappyWan Spicy (2026-12-22): the SpicyAPI route sells
    # all three tiers in every mode (its API pages, read
    # 2026-12-22).
    "happywan_spicy": ("480p", "720p", "1080p"),
    # FLUX 3.1 Video (2026-12-10): fal's 720p/1080p/1440p/
    # 2160p enum, sold under the platform's 2K/4K names.
    "flux31_video": ("720p", "1080p", "2K", "4K"),
    "flux31_video_fast": ("720p", "1080p", "2K", "4K"),
    "kling_o1": ("720p", "1080p"),
    # Kling O3 (2026-12-18): the WaveSpeed endpoints take
    # no resolution field; Standard renders 720p and Pro
    # renders 1080p on Kling's own O3 tiering.
    "kling_o3": ("720p",),
    "kling_o3_pro": ("1080p",),
    "hailuo23_fast": ("720p", "1080p"),
    "minimax_h3_max": ("480p", "720p", "1080p"),
    "vidu_q3_pro": ("480p", "720p", "1080p"),
    "vidu_q3_turbo": ("480p", "720p", "1080p"),
    "vidu_q3_mix": ("720p", "1080p"),
    "skyreels_v4_fast": ("480p", "720p", "1080p"),
    "skyreels_v4_std": ("480p", "720p", "1080p"),
    "seedance15pro": ("480p", "720p", "1080p"),
    "seedance10pro_fast": ("480p", "720p", "1080p"),
    # MAGI-2 (2026-11-25): 1080p is the model's only
    # resolution on Higgsfield's API.
    "magi2": ("1080p",),
    # MAGI-2.5 (2026-12-29): 1080p is the model's only
    # resolution on the BeatAPI route too.
    "magi25": ("1080p",),
    # UnificAlly catalog wiring (2026-11-27).
    "kling21": ("720p", "1080p"),
    "kling21_master": ("1080p",),
    "kling25_turbo": ("720p", "1080p"),
    "kling3_turbo": ("720p", "1080p"),
    "seedance10": ("480p", "720p"),
    "seedance10_pro": ("480p", "720p", "1080p"),
    "hailuo20": ("720p", "1080p"),
    "h3_lite": ("480p", "720p"),
    "h3_fast": ("480p", "720p"),
    "h3_max_turbo": ("480p", "720p"),
    "happyhorse10": ("720p", "1080p"),
    "veo3_lite_relaxed": ("720p", "1080p", "4K"),
}
PROVIDER_RATE_STALE_SECONDS = 24 * 3600

# Flat per-clip provider costs, in cents per finished clip at
# any sold duration, for lanes whose supplier bills per
# generation rather than per second. The per-second rate table
# cannot express these honestly (a flat $0.15 clip costs
# 3.75c/s at 4 seconds and 1.875c/s at 8), so the quote, the
# balance debit and the settle price these lanes from this
# table; the rate table carries only the worst-case per-second
# ceiling (the flat cost at the lane's shortest sold length)
# for the displays and pause logic that need a per-second
# figure. Post cost still applies per finished second on top.
FLAT_CLIP_COST_CENTS = {
    # Veo 3.1 Lite via Kie (2026-11-25): 30 credits ($0.15)
    # per 720p video, 35 credits ($0.175) per 1080p video,
    # native audio included (Kie's authenticated catalog
    # pricingDesc for veo-3-1, read 2026-11-25). The price
    # buys ONE native-length video; a longer job the platform
    # chains from native segments is that many videos, priced
    # per segment by flat_clip_raw_cents below.
    "veo3_lite": {"720p": 7.0, "1080p": 7.0, "4K": 75.0},
    # Veo 3.1 (Quality) via Kie (2026-11-25): 250 credits
    # ($1.25) per 720p video, 255 credits ($1.275) per 1080p
    # video, 370 credits ($1.85) per 4K video, native audio
    # included (Kie's published Veo 3.1 pricing, read
    # 2026-11-25). One price buys one native-length video;
    # chained lengths price per segment, as for the Lite.
    # Veo 3.1 (Quality) via UnificAlly (2026-11-27 route
    # audit): $1.20 / $1.225 / $1.80 per video, native
    # audio included. Displaced Kie flat costs were
    # 125.0 / 127.5 / 185.0 (see DISPLACED veo3_kie for
    # the per-second ceilings).
    "veo3": {"720p": 120.0, "1080p": 122.5, "4K": 180.0},
    # Veo 3.1 Lite Relaxed via UnificAlly (2026-11-27):
    # the relaxed-queue Lite variant at $0.075 / $0.10 /
    # $0.675 per video, far under the standard Lite lane.
    "veo3_lite_relaxed": {"720p": 7.5, "1080p": 10.0,
                          "4K": 67.5},
    # Veo 3.1 Fast via Kie (2026-11-25): 60 credits ($0.30)
    # per 720p video, 65 credits ($0.325) per 1080p video,
    # 180 credits ($0.90) per 4K video, native audio included
    # (same published Kie pricing, read 2026-11-25).
    "veo3_fast": {"720p": 14.0, "1080p": 32.5, "4K": 90.0},
    # Gemini Omni 1.1 Flash via YouArt (2026-12-18): flat
    # per run by resolution, from YouArt's own API pricing
    # page and the model's API page, read 2026-12-18
    # ($0.033 / $0.10 / $0.15 / $0.30 per run). One price
    # buys one native-length video (3 to 10 s); chained
    # lengths price per segment, as for the Veo lanes.
    "omni11": {"360p": 3.3, "720p": 10.0, "1080p": 15.0,
               "4K": 30.0},
    # Vidu Q2 via fal (priced 2026-12-18, cheapest-route
    # pass): $0.30 for every 720p video, flat. The 1080p
    # figure here is only the flat part of fal's hybrid
    # price ($0.20 per video plus $0.10 per video second);
    # the per-second part rides in
    # FLAT_CLIP_PER_SECOND_CENTS below and folds into the
    # raw cost in flat_clip_raw_cents, so no surface ever
    # prices a 1080p Q2 job from this figure alone.
    "vidu_q2": {"720p": 30.0, "1080p": 20.0},
    # Gemini Omni Flash (1.0) via YouArt (2026-12-18): flat
    # $0.20 per run at 720p, from YouArt's own API pricing
    # page, read 2026-12-18. One price buys one
    # native-length video (3 to 10 s); chained lengths price
    # per segment, as for the Omni 1.1 lane above.
    "omni10": {"720p": 20.0},
    # Vidu Q1 via fal (2026-12-22, catalog expansion wave
    # 3): flat $0.40 for every generation at every mode
    # (fal's own pricing line for the family, read
    # 2026-12-22: "For 5s video your request will cost
    # $0.40"). One price buys one 5 second 1080p video.
    "vidu_q1": {"1080p": 40.0},
    # Kandinsky 6 Pro via fal (2026-12-22, catalog
    # expansion wave 3): flat per generation at the
    # default shape (5 seconds, 480p, 50 steps, no
    # upscale), $1.35 from the text endpoint and $1.40
    # from the image endpoint per fal's own pricing
    # lines. The table is keyed by resolution, not by
    # mode, so it carries the higher image figure as the
    # lane's one governing cost, the same worst-case
    # pattern the Vidu Q2 hybrid uses; the per-step and
    # upscale fields that would raise the price are not
    # exposed as controls, so no job can cost more.
    "kandinsky6_pro": {"480p": 140.0},
    # MAGI-2.5 via BeatAPI (2026-12-29): flat $1.20 per
    # video at any duration (BeatAPI's pricing card, spec
    # magi-2.5-beta-call, read 2026-12-29), 1080p only,
    # sound always included, references add nothing and a
    # failed task costs nothing. One price buys one
    # native-length video (4 to 30 seconds).
    "magi25": {"1080p": 120.0},
}

# Per-second companions to a flat per-clip cost, in cents
# per finished second, for a lane whose supplier bills a
# flat fee plus a per-second rate on the same job. Only
# lanes named here pay one; it folds into the raw cost in
# flat_clip_raw_cents (billed once on the finished
# seconds, never per chained segment), so the quote, the
# hold and the settle all carry it.
FLAT_CLIP_PER_SECOND_CENTS = {
    # Vidu Q2 at 1080p on fal (2026-12-18): $0.10 for
    # every video second, on top of the $0.20 per video
    # in FLAT_CLIP_COST_CENTS above (fal's own model-page
    # wording, read 2026-12-18).
    "vidu_q2": {"1080p": 10.0},
}


def flat_clip_per_second_cents(model: str, resolution: str):
    """The per-second companion to a lane's flat per-clip
    cost, or None where the lane bills flat only."""
    return (FLAT_CLIP_PER_SECOND_CENTS.get(model) or {}).get(
        resolution)

# The native segment lengths a flat-per-clip lane's price
# buys, per model: the lengths one flat-priced generation
# can be. A job longer than the longest is chained from
# these segments by the app layer, so its flat cost is the
# per-clip cost times the segment count.
FLAT_CLIP_STEPS = {
    "veo3_lite": (4, 6, 8),
    "veo3": (4, 6, 8),
    "veo3_lite_relaxed": (4, 6, 8),
    "veo3_fast": (4, 6, 8),
    "omni11": (3, 4, 5, 6, 7, 8, 9, 10),
    # Vidu Q2 (2026-12-18): one generation is any whole
    # length from 1 to 10 seconds, so every sold native
    # length is a step and a longer chained job is that
    # many separately billed videos.
    "vidu_q2": (1, 2, 3, 4, 5, 6, 7, 8, 9, 10),
    "omni10": (3, 4, 5, 6, 7, 8, 9, 10),
    # Vidu Q1 and Kandinsky 6 Pro (2026-12-22, catalog
    # expansion wave 3): one generation is exactly 5
    # seconds on both fal endpoints, so 5 is the only
    # native length either lane sells.
    "vidu_q1": (5,),
    "kandinsky6_pro": (5,),
    # MAGI-2.5 (2026-12-29): one generation is any whole
    # length from 4 to 30 seconds, so every sold native
    # length is a step and one flat price buys any of them.
    "magi25": (4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15,
               16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26,
               27, 28, 29, 30),
}


def flat_clip_cost_cents(model: str, resolution: str):
    """The flat per-clip provider cost for a lane billed per
    generation, or None for the per-second lanes. This is the
    governing cost wherever a lane appears in both tables."""
    return (FLAT_CLIP_COST_CENTS.get(model) or {}).get(resolution)


def flat_clip_segments(model: str, seconds: float) -> int:
    """How many flat-priced generations a job of this length
    takes on a flat-per-clip lane: one at any single native
    length; past the longest, the fewest native segments
    summing exactly to the length (the same composition the
    app layer's duration plan makes). A length no exact
    composition makes (the app refuses those lengths) is
    carried at the ceiling count, so the figure never
    understates the cost."""
    steps = FLAT_CLIP_STEPS.get(model)
    if not steps:
        raise ValueError(f"no flat clip steps for {model}")
    total = int(round(float(seconds)))
    if total <= 0:
        return 1
    best = {0: 0}
    for amount in range(1, total + 1):
        for step in steps:
            if step <= amount and (amount - step) in best:
                candidate = best[amount - step] + 1
                if amount not in best or candidate < best[amount]:
                    best[amount] = candidate
    if total in best:
        return best[total]
    import math

    return max(1, math.ceil(total / max(steps)))


def flat_clip_raw_cents(model: str, resolution: str,
                        seconds: float) -> float:
    """The true raw cost of one flat-per-clip job of this
    length: the per-clip cost times the generations the
    length takes, plus post per finished second."""
    flat = flat_clip_cost_cents(model, resolution)
    if flat is None:
        raise ValueError(
            f"no flat clip cost for {model} at {resolution}")
    raw = flat * flat_clip_segments(model, seconds) \
        + POST_COST_CENTS_PER_SECOND * float(seconds)
    per_second = flat_clip_per_second_cents(model, resolution)
    if per_second is not None:
        # A flat-plus-per-second lane (Vidu Q2 at 1080p):
        # the per-second part bills on the finished
        # seconds, once, not per chained segment.
        raw += per_second * float(seconds)
    return raw


def _flat_clip_picture(model: str, resolution: str,
                       output_seconds: float, rates=None,
                       owner: bool = False) -> dict:
    """The money picture for one flat-per-clip job: raw cost
    (the flat clip cost times the generations the length
    takes, plus post per finished second), the balance debit
    at the standard rule (cost x FRONTIER_MIN_MARKUP through
    the shared rounding path; the owner pays raw cost), and
    the effective sell rate per second at this duration for
    the payloads that speak per-second. The
    Higgsfield cap is frontier_lane's own verdict for the
    lane, applied to the job's total: the cap is a property
    of the lane's pricing posture (its worst-case per-second
    figures against Higgsfield's), not of one job's length —
    a flat job's per-second equivalent falls as the clip
    lengthens and spikes below the lane's shortest real
    length, so judging the cap per job would let the same
    lane flip bases between durations. Where frontier_lane
    puts the lane on an at-cost basis, the job sells at raw
    cost (or raw cost grossed up by the Stripe percentage fee
    on the residual basis), never below cost."""
    if flat_clip_cost_cents(model, resolution) is None:
        raise ValueError(
            f"no flat clip cost for {model} at {resolution}")
    seconds = float(output_seconds)
    if seconds <= 0:
        raise ValueError("flat clip picture needs a duration")
    raw = flat_clip_raw_cents(model, resolution, seconds)
    if owner:
        return {
            "raw_cost_cents": raw,
            "balance_debit_cents": customer_debit_cents(raw),
            "sell_cents_per_second": round(raw / seconds, 3),
            "pricing_basis": "standard",
        }
    # The customer sell total is built on the shelf raw (the
    # frozen pre-cut post figure), so the post cut moves no
    # flat-lane price either; raw above stays the true cost for
    # the owner picture and for accounting.
    shelf_raw = raw + (SHELF_POST_COST_CENTS_PER_SECOND
                       - POST_COST_CENTS_PER_SECOND) * seconds
    sell_total = shelf_raw * FRONTIER_MIN_MARKUP
    basis = frontier_lane(model, resolution, rates)["pricing_basis"]
    if basis == "at_cost_residual":
        sell_total = shelf_raw / (1 - STRIPE_PCT)
    elif basis == "debit_safe_undercut":
        sell_total = shelf_raw
    return {
        "raw_cost_cents": raw,
        "balance_debit_cents": customer_debit_cents(sell_total),
        "sell_cents_per_second": round(sell_total / seconds, 3),
        "pricing_basis": basis,
    }


# Local post cost per finished second for per-second-lane outputs,
# in cents. Re-measured end to end 2026-11-26 (the owner's
# cost-cutting pass): the whole finishing chain for an API-lane
# job — the download, the loudnorm/mux pass (video stream copy,
# audio only), the SHA-256 stamp, the output classifier's frame
# grabs and ONNX inferences, the probes — totals roughly 2 to
# 3.5 CPU core-seconds per JOB on this workspace's cores (a 5 s
# 480p clip ~2.1, an 8 s 720p clip ~3.3, classifier inference
# estimated at the top of its range), which at Modal's published
# CPU price ($0.047 per core-hour) is about 0.0006c per finished
# second. The 0.1c/s figure carried since 2026-11-16 was a
# deliberate pad, roughly 150x the measured compute. The constant
# now sits at 0.01c/s: a 10x cut that still covers the padded
# worst case (a short 1080p clip, sparse keyframes, ~0.0015c/s)
# several times over. This is the TRUE cost: it is what the
# owner pays and what settled-cost accounting records. The
# optional GPU upscale pass is not sold on these lanes yet and
# is not in here.
POST_COST_CENTS_PER_SECOND = 0.01

# The shelf post figure, frozen at the pre-cut 0.1c/s (Jack,
# 2026-11-26: "cut OUR cost, not our users' prices"). Customer
# sell rates keep being built on a cost basis that carries THIS
# post figure, exactly as they were before the cut, so no
# customer price moves; the savings land as margin, the same
# shape as the FrameHush route swap. Only the true-cost side
# (owner price, cost accounting, hold caps) uses the cut figure
# above. The two figures differ by a constant 0.09c/s, so a
# future provider rate change flows through both bases alike.
SHELF_POST_COST_CENTS_PER_SECOND = 0.1

# Shelf provider rates frozen per lane (2026-11-26): where a
# cheaper route takes over a lane but the customer shelf price
# must not move (Jack: "cut OUR cost, not our users' prices"),
# the shelf basis keeps the provider rate the shelf price was
# built on and the route saving lands as margin — the same
# decoupling the shelf post figure above applies platform-
# wide, one level down. MAGI-2's shelf was built on
# Higgsfield's direct $0.08/s; the lane now runs on FrameHush
# at $0.06/s, which PROVIDER_RATES carries as the true rate
# (the owner price and all cost accounting use it).
SHELF_PROVIDER_RATES_CENTS_PER_SECOND = {
    "magi2": {"1080p": 8.0},
    # Route audit (2026-11-26): Wan 3.0 and MiniMax H3 moved
    # to FrameHush at lower true rates (PROVIDER_RATES above);
    # their shelves were built on the BeatAPI rates and stay
    # frozen there, so no customer price moves.
    "wan3": {"480p": 3.55, "720p": 7.1, "1080p": 13.6},
    # HappyWan shelf built on BeatAPI (2026-12-10 reroute).
    "happywan": {"480p": 3.53, "720p": 7.06, "1080p": 14.12},
    "minimax_h3": {"480p": 2.0, "720p": 3.0, "1080p": 4.7},
    # LTX-2.5's shelf was built on fal's Pro rates; the lane
    # now runs on SpicyAPI at the lower true rates above.
    "ltx25": {"720p": 7.2, "1080p": 10.2, "4K": 34.0},
    # Seedance 2.0 Fast's shelf was built on VidLab's rates;
    # the lane now runs on SpicyAPI at the lower true rates.
    "seedance2_fast": {"480p": 4.16, "720p": 8.95},
    # Vidu Q4 Preview's shelf was built on VidLab's rates;
    # the lane now runs on Kie at the lower true rates.
    "vidu_q4": {"480p": 6.0, "720p": 12.0, "1080p": 8.0},
    # Seedance 2.5 Flash's shelf was built on VidLab's rates;
    # the lane's text and reference modes now run on
    # UnificAlly at the lower true rates (2026-11-27 route
    # check), so no customer price moves.
    "seedance25_flash": {"480p": 8.5, "720p": 18.5},
    # WaveSpeed catalog sweep (2026-12-18): Wan 3.0 spicy
    # and Seedance 2.5 spicy moved from SpicyAPI to cheaper
    # WaveSpeed rates (PROVIDER_RATES carries the true
    # rates, and the owner pays them); their shelves were
    # built on the SpicyAPI rates and stay frozen there,
    # so no customer price moves on the swap and the route
    # saving lands as margin, like every reroute above.
    "wan3_unc": {"480p": 5.7, "720p": 11.4, "1080p": 22.8},
    "seedance25_unc": {"480p": 21.6, "720p": 43.2,
                       "1080p": 108.0},
    # UnificAlly route audit (2026-11-27): shelves built
    # on the displaced routes' rates, frozen so no
    # customer price moves on the swaps. Lanes whose swap
    # changes only some tiers carry the full old row.
    "seedance10pro_fast": {"480p": 1.5, "720p": 3.0,
                           "1080p": 6.0},
    "seedance2": {"480p": 6.32, "720p": 15.593,
                  "1080p": 38.842, "4K": 80.19},
    "seedance2_mini": {"480p": 1.9, "720p": 4.1},
    "hailuo23_fast": {"720p": 4.0, "1080p": 6.0},
    "minimax_h3_max": {"480p": 5.0, "720p": 6.4,
                       "1080p": 16.0},
    "omni12": {"720p": 4.5, "1080p": 5.0},
    "grok15_lite": {"480p": 2.0, "720p": 3.0},
    "kling4_flash": {"720p": 8.5},
    "kling_o1": {"720p": 6.0, "1080p": 8.0},
    "kling26_std": {"720p": 3.22},
    "wan27": {"720p": 8.0, "1080p": 12.0},
}

# Built-in lip sync (Jack's product rule, 2026-11-17): every video
# where someone or something is talking gets its mouth matched to
# the audio, automatically, as part of the finishing pipeline. It
# is not an option and not an upsell. The stage runs on fal's Sync
# Lipsync v2 (fal-ai/sync-lipsync/v2), the cheapest reliable hosted
# route with a published per-second price: $0.05 per output second
# (fal model page, read 2026-11-17). The cost folds into the quote,
# the hold and the pre-dispatch ceiling like any other cost; the
# customer side carries the standard frontier minimum markup, the
# owner pays raw cost, and it is never sold below cost.
LIPSYNC_CENTS_PER_SECOND = 5.0
LIPSYNC_MODEL = "fal-ai/sync-lipsync/v2"


# Character identity training (2026-11-17; route swapped
# 2026-12-18): the Soul ID trainer is WaveSpeed's FLUX dev
# LoRA trainer (wavespeed-ai/flux-dev-lora-trainer). Its
# price is per training step (WaveSpeed model page, read
# 2026-12-18): 1,000 steps $1.00, 2,000 steps $2.00,
# 5,000 steps $5.00. The shipped setting is 2,000 steps,
# $2.00 flat per character. One-time per character; the
# customer charge is the raw cost at the standard frontier
# minimum markup ($2.50), the owner pays raw cost. Trained
# stills generate on the soul_id lane
# (wavespeed-ai/flux-dev-lora, $0.015 per image at any
# size), which takes the trainer's weights file as its
# loras input. The first route (fal's portrait trainer at
# $6.00 flat, stills on the flux_lora lane) is retired for
# characters: the fal lane stays for plain LoRA use, and
# records trained on fal keep their fal poll path.
CHARACTER_TRAIN_MODEL = "wavespeed-ai/flux-dev-lora-trainer"
CHARACTER_TRAIN_RAW_CENTS = 200.0
CHARACTER_TRAIN_STEPS = 2000


# Soul 2.0 character training (2026-12-22, Jack's call):
# Higgsfield trains a Soul ID for Soul 2 through
# POST /v1/custom-references with model_version "v2", at
# $2.50 per reference on Higgsfield's own API list (read
# 2026-11-28, recorded on the soul2 lane below). Jack set
# the customer charge at exactly that $2.50 per character
# trained, which is also the raw cost, so the owner and a
# customer are charged the same and no markup rides it. A
# failed training charges nothing: the charge refunds in
# full, like the Soul ID trainer above.
SOUL2_TRAIN_RAW_CENTS = 250.0
SOUL2_TRAIN_CHARGE_CENTS = 250
SOUL2_TRAIN_MODEL_VERSION = "v2"


def lip_sync_costs(output_seconds: float, owner: bool = False):
    """(raw_cents, balance_debit_cents) for the built-in lip sync
    stage on a job of the given output length."""
    raw = LIPSYNC_CENTS_PER_SECOND * float(output_seconds)
    debit = raw if owner else raw * FRONTIER_MIN_MARKUP
    return raw, debit


# Hard per-job spend cap = estimate x tolerance (Rule 3). The cap is
# what gets held before dispatch; settling never exceeds it.
HOLD_TOLERANCE = 1.1

# --- Amendment 3 frontier pricing -------------------------------------
# Hard minimum markup on per-second lanes: never sell a second below
# cost x 1.25. Where Higgsfield's effective price clears that
# minimum, the sell rate sits just under it (UNDERCUT_FRACTION of
# their rate); where it does not, the minimum binds.
FRONTIER_MIN_MARKUP = 1.25
UNDERCUT_FRACTION = 0.97

# Higgsfield's effective price for one comparable clip, in cents, on
# the comparison basis used across PARITY-PROGRAM.md: 5 seconds,
# 720p, with audio, at Plus monthly credit rates (~$0.049/credit).
# Wan 3.0: 9 credits -> $0.44 (PARITY-PROGRAM.md s.2). Wan 3.0 Prime:
# 15 credits at the same credit rate -> $0.74 (Higgsfield credit
# tables, read 2026-11). Both sit BELOW what the 3x floor charged
# (152c and 212c per 5 s clip from balance), and Wan 3.0's sits below
# raw provider cost itself, which is why the minimum binds there.
CLIP_BASIS_SECONDS = 5.0
HIGGSFIELD_EFFECTIVE_CENTS_PER_CLIP = {
    "wan3": 44.0,
    "wan3_prime": 74.0,
    # Seedance 2.5 is Higgsfield's flagship lane: about $1.72 per
    # 5 s 720p clip on the same credit math (PARITY-PROGRAM.md).
    "seedance": 172.0,
    # Veo 3.1, Veo 3.1 Fast and Kling 3.0 deliberately carry no
    # effective figure: the parity research supplies none for them,
    # and an invented one would poison the undercut test. Their
    # lanes price at the 1.25x minimum until a measured Higgsfield
    # effective exists.
}

# Per-resolution overrides, added by the 2026-11-16 pricing audit.
# The clip table above is a single 720p figure per model; other
# resolutions were scaled from it by the provider-rate ratio. That
# scaling is wrong where Higgsfield publishes its own
# per-resolution credit counts, because Higgsfield's resolution
# multipliers are its own, not the provider's. Published counts
# (Higgsfield's pricing-page table and Generate-button reads,
# 2026-11-03 to 2026-11-09, converted at the same Plus monthly
# credit rate as the table above, $59 / 1200 credits = 4.9167c):
# Seedance 2.5 charges 15 credits per 5 s clip at 480p and 80 at
# 1080p, against 35 at 720p (a 2.29x step the provider-rate ratio
# overstated as 2.62x, which had the 1080p lane selling ABOVE
# Higgsfield's effective price, and the 480p lane too); Wan 3.0
# charges 17.5 credits per 5 s at 1080p. Cells recorded here
# replace the scaled figure outright; every other cell keeps the
# scaled figure.
# Seedance 2.5's 4K count is 140 credits per 5 s clip
# (Higgsfield's own MCP connector guide, read 2026-11-27: a
# 10 s Seedance 2.5 clip costs 280 credits in 4K at
# Higgsfield's standard credit rates, the same rates its 720p
# and 1080p counts above come from), recorded here when the
# 4K tier was wired on 2026-11-27.
HIGGSFIELD_EFFECTIVE_CENTS_PER_CLIP_BY_RESOLUTION = {
    "seedance": {"480p": 73.75, "1080p": 393.33, "4K": 688.33},
    # 480p pinned 2026-12-10 at the prior 4.4c/s figure:
    # FrameHush rate ratios moved, Higgsfield did not.
    "wan3": {"480p": 22.0, "1080p": 86.04},
}

# Round 2 (2026-11-16, Jack's strengthened rule): EVERY public
# price must be cheaper than Higgsfield's, no matter what — or
# at raw provider cost where undercutting with a markup is
# impossible but raw cost is still below Higgsfield's price.
# Never below raw cost. A lane whose raw cost meets or exceeds
# Higgsfield's price even at cost is flagged (pricing_basis
# "at_cost_residual" in the frontier_lane payload) and priced
# at the cheapest non-losing figure: raw cost grossed up by the
# Stripe percentage fee only (Jack's restatement, 2026-11-19;
# the round-2 text here said "priced at cost" — see the
# frontier_lane cap for the current treatment). The x1.25
# minimum yields where it blocks this rule.
#
# The table below carries Higgsfield's effective per-second
# price for the compared lanes that are NOT in the Amendment 3
# target tables above. It is comparison-and-cap only: adding a
# lane here can only lower or confirm its sell rate, never raise
# it (lanes in the target tables price toward 0.97x Higgsfield;
# these stay at the x1.25 minimum unless the cap binds). Figures
# are Higgsfield's published credit counts converted at the same
# Plus monthly rate as the audit (4.9167c per credit), per
# second:
# - Kling 3.0: $0.1071/s at 720p WITH sound, $0.0714/s with
#   sound off (cheapest-anywhere sweep, read 2026-12-18; the
#   earlier 9.833c figure was stale). The policy figure is the
#   with-sound one, the comparable product. Its 1080p sound-on
#   count is unpublished, so that tier carries no figure
#   (round-1 audit: NOCOMP).
# - Kling 4.0: 11.25 credits per 5 s at 720p, 16.25 at 1080p.
# - Kling 4.0 Flash: $0.094/s at 720p (cheapest-anywhere
#   sweep, read 2026-12-18; the $0.1475/s figure recorded
#   2026-11-27 was stale).
# - Seedance 2.0: ~22 credits per 5 s at 720p (21.633). At 1080p
#   the more recent read governs (CamClo, crawled 2026-11-13:
#   ~60 credits -> 59.0); an October 2026 read (~45 credits ->
#   44.25) conflicts and is recorded in the audit doc — the
#   lane's floor sell sits under the governing figure either
#   way it is read for 720p, and under the CamClo figure at
#   1080p.
# - Veo 3.1: ~40 credits per 4 s (49.167). Veo 3.1 Fast: ~16
#   credits per 4 s (19.667). Veo 3.1 Lite: 12 credits per 8 s
#   at 720p (7.375). Grok Imagine: 22.5 credits per 5 s at 720p
#   (22.125).
HIGGSFIELD_POLICY_CENTS_PER_SECOND = {
    "kling3": {"720p": 10.71},
    "kling4": {"720p": 11.063, "1080p": 15.979},
    "kling4_flash": {"720p": 9.4},
    "seedance2": {"720p": 21.633, "1080p": 59.0},
    "veo3": {"720p": 49.167, "1080p": 49.167},
    "veo3_fast": {"720p": 19.667, "1080p": 19.667},
    "veo3_lite": {"720p": 7.375},
    "grok": {"720p": 22.125},
    # The grok15 lane prices against the same Higgsfield shelf
    # product (Grok Imagine at 22.5 credits per 5 s at 720p);
    # Lite carries no Higgsfield figure anywhere in the
    # primary-read records, so it prices at the x1.25 minimum.
    "grok15": {"720p": 22.125},
}


# Public API price caps read 2026-12-17. These are customer
# sell caps, not provider routes. Only cells whose actual
# whole-cent debit lost are listed. Seedance 2.5 takes the
# established 0.97 undercut of 7.9, 17.0 and 45.9c/s. Its 4K
# cell already wins and stays put. MAGI-2 takes true cost
# x1.25, 7.2c/s against 7.5. HappyWan 480p published under
# 4.7c/s but rounded to 19c for four seconds against 18.8c,
# so 4.5 is the highest rate whose shortest debit wins. Its
# other cells already win. Kling 4.5 Preview and Gemini Omni
# 1.1 Flash have no caps here because the public figures sit
# below our existing raw cost. A cap can only lower a sell
# rate, and the true-cost x1.25 floor still governs if a
# refreshed route gets dearer.
PUBLIC_PRICE_SELL_CAPS_CENTS_PER_SECOND = {
    "seedance": {"480p": 7.663, "720p": 16.49, "1080p": 44.523},
    "magi2": {"1080p": 7.2},
    "happywan": {"480p": 4.5},
}


def _higgsfield_policy_cents_per_second(model, resolution):
    """The round-2 comparison figure for a lane outside the
    Amendment 3 target tables, or None where no published
    Higgsfield figure exists for that cell."""
    return HIGGSFIELD_POLICY_CENTS_PER_SECOND.get(
        model, {}).get(resolution)


def _higgsfield_effective_cents_per_second(model, resolution, table):
    """Higgsfield's effective price per second for the comparable
    output, or None where no figure exists. A recorded
    per-resolution figure wins; otherwise the model's 720p clip
    figure scales by the provider-rate ratio, the same shape as
    before."""
    by_res = HIGGSFIELD_EFFECTIVE_CENTS_PER_CLIP_BY_RESOLUTION.get(
        model, {})
    if resolution in by_res:
        return by_res[resolution] / CLIP_BASIS_SECONDS
    eff = HIGGSFIELD_EFFECTIVE_CENTS_PER_CLIP.get(model)
    if eff is None:
        return None
    return (
        eff / CLIP_BASIS_SECONDS
        * float(table[model][resolution])
        / float(table[model]["720p"])
    )


def _ceil3(value: float) -> float:
    """Round UP to 3 decimals: a published minimum or sell rate is
    never a rounding hair below the exact figure it claims. The
    wan3 480p minimum is exactly 4.5625, which round() published
    as 4.562, a sell rate technically under the 1.25x floor (the
    per-job balance debit ceils to whole cents, so no job ever
    actually charged under the floor; this makes the published
    rate itself exact)."""
    import math

    return math.ceil(value * 1000) / 1000.0


def frontier_lane(model: str, resolution: str, rates=None,
                  owner: bool = False) -> dict:
    """The Amendment 3 price picture for one per-second lane at one
    resolution: provider cost per second, Higgsfield's effective
    per-second price for the comparable output, the hard minimum,
    the balance sell rate, and whether the lane can actually
    undercut. Higgsfield's effective price is documented on the
    720p basis; other resolutions scale it by the provider rate
    ratio, the same shape as Higgsfield's own credit table.
    Round 2 (2026-11-16) adds the at-cost cap and the
    pricing_basis field; see HIGGSFIELD_POLICY_CENTS_PER_SECOND.
    For the owner account (owner=True) the sell rate is the raw
    cost itself: no markup, per the owner pricing exemption."""
    table = rates if rates is not None else PROVIDER_RATES_CENTS_PER_SECOND
    cost = per_second_lane_cost_cents(model, resolution, table)
    # Customer sell math runs on the SHELF cost basis (the frozen
    # pre-cut post figure), so the 2026-11-26 post cut moves no
    # customer price; only the reported true cost and the owner
    # price below use the cut figure.
    shelf_cost = per_second_shelf_cost_cents(model, resolution, table)
    minimum = shelf_cost * FRONTIER_MIN_MARKUP
    higgsfield = _higgsfield_effective_cents_per_second(
        model, resolution, table)
    if owner:
        picture = {
            "cost_cents_per_second": round(cost, 3),
            "minimum_cents_per_second": round(minimum, 3),
            "sell_cents_per_second": round(cost, 3),
            "can_undercut": None,
        }
        picture["higgsfield_effective_cents_per_second"] = (
            round(higgsfield, 3) if higgsfield is not None else None
        )
        return picture
    # Round 2 (2026-11-16): the comparison figure is the
    # Amendment 3 target-table figure where one exists, else the
    # policy-table figure. Target-table lanes price toward 0.97x
    # Higgsfield exactly as before; every other lane sells at the
    # hard minimum. The cap below then applies to BOTH: where
    # the resulting sell rate would sit at or above Higgsfield's
    # figure, the lane drops toward cost to undercut — at the
    # debit-safe rate where cost allows (pricing_basis
    # "debit_safe_undercut"; "at_cost_undercut" through
    # 2026-11-26, when it sold at shelf cost exactly), or
    # flagged as a residual exception where even raw cost
    # meets or exceeds Higgsfield's price ("at_cost_residual").
    # A lane forced onto its hard minimum a hair UNDER the
    # figure takes the same debit-safe rate when the minimum
    # itself is not a whole cent (see the follow-up branch
    # below). The cap never prices below cost.
    policy = _higgsfield_policy_cents_per_second(model, resolution)
    effective = higgsfield if higgsfield is not None else policy
    at_hard_minimum = False
    if higgsfield is not None:
        target = higgsfield * UNDERCUT_FRACTION
        if target >= minimum:
            sell, can_undercut = target, True
        else:
            sell, can_undercut = minimum, False
            at_hard_minimum = True
    else:
        # No target-table figure: the lane sells at the hard
        # minimum. Where no policy figure exists either, the
        # undercut question stays honestly unanswered rather than
        # pricing against an invented competitor figure.
        sell, can_undercut = minimum, None
    basis = "standard"
    if effective is not None and sell >= effective:
        if shelf_cost >= effective:
            # Residual exception, restated by Jack 2026-11-19:
            # raw cost alone meets or exceeds Higgsfield's price,
            # so the lane sells at the cheapest figure that does
            # not lose money — raw cost grossed up by the Stripe
            # percentage fee only. Balance is prepaid (top-ups and
            # plan payments), so the fixed per-transaction fee is
            # a pack-level cost the platform already carries; the
            # per-second share of the fee is the 2.9% percentage,
            # and cost / (1 - pct) is the smallest rate whose net
            # after that fee is the cost itself. Selling at exact
            # raw cost (the round-2 treatment) netted the platform
            # a hair under cost on every prepaid second. The lane
            # stays above Higgsfield and stays flagged
            # (at_cost_residual); it is named to Jack, never sold
            # below cost, and clears the moment a cheaper route
            # or a Higgsfield price rise lets it undercut.
            sell = _ceil3(shelf_cost / (1 - STRIPE_PCT))
            basis = "at_cost_residual"
        else:
            # Debit-safe undercut (2026-11-27, the owner's
            # beat-Higgsfield rule: beat Higgsfield at every
            # price unless that leaves no profit, ideally with
            # at least 25% profit over cost). The round-2
            # treatment sold this branch at shelf cost exactly
            # (basis "at_cost_undercut" through 2026-11-26).
            # On a lane whose shelf basis is frozen above a
            # cheaper true route (Wan 3.0 after the 2026-11-26
            # FrameHush reroute), shelf cost sits only ~20%
            # over TRUE cost, under the owner's 25% target at
            # nearly every duration, even though Higgsfield's
            # figure leaves room above it. The lane now sells
            # at the highest rate that keeps the ACTUAL
            # whole-cent debit under Higgsfield's figure at
            # every billed length: a rate at or below the
            # largest whole cent strictly under Higgsfield's
            # per-second figure gives ceil(rate x d) <= that
            # cent x d < Higgsfield x d at every duration
            # d >= 1, so the undercut holds at the debit level,
            # not just on the published rate (the failure the
            # 2026-11-26 teardown's debit note recorded). The
            # standard minimum caps the rate from above and
            # the shelf cost floors it, so the rate never
            # drops below the old at-cost figure.
            import math

            debit_safe_cap = float(math.ceil(effective) - 1)
            sell = max(shelf_cost, min(minimum, debit_safe_cap))
            basis = "debit_safe_undercut"
        can_undercut = sell < effective
    elif (effective is not None and at_hard_minimum
          and shelf_cost < effective):
        # The same debit-safe treatment for a lane the
        # target table forces onto its hard minimum BELOW
        # Higgsfield's figure (2026-11-27 follow-up; the
        # first pass measured this cell out of scope and
        # recorded the crossing). Wan 3.0 1080p sells at
        # its minimum, 17.125c/s, because the 0.97x target
        # (16.692) sits under the minimum; the published
        # rate reads as an undercut of Higgsfield's
        # 17.208, but the minimum is not a whole cent, so
        # whole-cent rounding flips the actual debit over
        # Higgsfield's total at short billed lengths (2s:
        # 35c against 34.42c; 3s: 52c against 51.62c; 4s:
        # 69c against 68.83c; 9s: 155c against 154.87c).
        # Where the minimum itself exceeds the debit-safe
        # cap, the lane takes the same rate as the branch
        # above — the largest whole cent strictly under
        # Higgsfield's figure, capped by the standard
        # minimum and floored at shelf cost (17.0c/s here,
        # about a 75% margin over the lane's true cost) —
        # so the debit undercuts at every duration. Lanes
        # selling at the 0.97x target (Wan 3.0 Prime,
        # Seedance 2.5 480p) never sit on their minimum
        # and are untouched: their debits already undercut
        # at every sold duration.
        import math

        debit_safe_cap = float(math.ceil(effective) - 1)
        if minimum > debit_safe_cap:
            sell = max(shelf_cost, min(minimum, debit_safe_cap))
            basis = "debit_safe_undercut"
        can_undercut = sell < effective
    elif effective is not None and can_undercut is None:
        can_undercut = sell < effective
    # Published minimum (Jack, 2026-12-03): on the debit-safe
    # undercut basis the sell is set by the Higgsfield cap, not
    # by the shelf minimum, and for Wan 3.0 the shelf basis is
    # a displaced pre-reroute route (BeatAPI, displaced by the
    # 2026-11-26 FrameHush reroute), so the shelf-derived
    # minimum published a floor the lane does not use, sitting
    # above its own sell (the stale figure against a 4.0 sell
    # at 480p). Jack ruled that figure should not appear
    # anywhere: on
    # this basis the published minimum is the true-cost floor,
    # true cost x FRONTIER_MIN_MARKUP (3.763 at 480p). The
    # internal minimum above still drives the sell computation
    # exactly as before, so no sell or debit moves.
    public_cap = PUBLIC_PRICE_SELL_CAPS_CENTS_PER_SECOND.get(
        model, {}).get(resolution)
    if public_cap is not None:
        capped = max(float(public_cap),
                     cost * FRONTIER_MIN_MARKUP)
        if capped < sell:
            sell = capped
            basis = "public_price_undercut"
            if effective is not None:
                can_undercut = sell < effective
    published_minimum = minimum
    if basis in ("debit_safe_undercut", "public_price_undercut"):
        published_minimum = cost * FRONTIER_MIN_MARKUP
    picture = {
        "cost_cents_per_second": round(cost, 3),
        "higgsfield_effective_cents_per_second": (
            round(effective, 3) if effective is not None else None),
        "minimum_cents_per_second": _ceil3(published_minimum),
        "sell_cents_per_second": _ceil3(sell),
        "can_undercut": can_undercut,
        "pricing_basis": basis,
    }
    flat = flat_clip_cost_cents(model, resolution)
    if flat is not None:
        # A flat-per-clip lane: the per-second figures above
        # are the worst-case ceiling at the lane's shortest
        # sold length; the governing per-clip cost rides along
        # so the pricing payload never presents the ceiling as
        # the price of a longer clip.
        picture["flat_clip_cost_cents"] = flat
        picture["cost_basis"] = "flat_per_clip"
    return picture


def customer_debit_cents(amount: float) -> int:
    """The one rounding path for a customer's final debit
    (Jack, 2026-11-23): a fractional cent figure rounds UP to
    the next whole cent, never down, so the charged price is
    never a cent short of the figure the price was built from
    (for a standard lane, 1.25x raw cost). The quote, the
    creation estimate and the settle all resolve a customer
    debit through this function, so the displayed price and
    the charged price cannot disagree. The hairline epsilon
    keeps a mathematically whole figure that floats a hair
    above itself (59.000000000001) from rounding up a phantom
    cent; a figure a hair below whole (58.999999999999) still
    rounds up to the whole cent it names."""
    import math

    return int(math.ceil(float(amount) - 1e-9))


# Exact sub-cent ledger (Jack, 2026-12-15). Whole-cent
# rounding above stays the rule for every cell Moonfactory
# already wins: if we beat Higgsfield, we do not cut. Exact
# billing exists only for named losing rounding cells
# (EXACT_IMAGE_LANES, Soul 2.0), where a 0.4 cent image
# rounded to 1 cent lost to Higgsfield's 0.615 cent figure.
# Balance keeps its whole cents in balance_cents and the
# remainder in balance_subcent_units, 10000 units per cent,
# so every existing whole-cent top up, hold and charge
# preserves the fraction untouched.
SUBCENT_UNITS_PER_CENT = 10000
EXACT_IMAGE_LANES = frozenset({"soul2"})
# Nano Banana 3 1K joined 2026-12-17. Raw x1.25 is 3.125c,
# under the verified public 3.4c figure, but whole-cent
# rounding charged 4c and lost. Its winning 2K, 4K and 8K
# cells keep whole cents.
EXACT_IMAGE_CELLS = frozenset({("nano_banana_3", "1K")})


def exact_cents(amount: float) -> float:
    """An exact debit, rounded up only to the ledger unit."""
    import math

    units = math.ceil(float(amount) * SUBCENT_UNITS_PER_CENT - 1e-6)
    return units / SUBCENT_UNITS_PER_CENT


def balance_total_cents(user: dict):
    """Whole balance plus its sub-cent remainder. An int when
    no fraction exists, so old records read exactly as before."""
    units = int(user.get("balance_subcent_units") or 0)
    whole = int(user.get("balance_cents", 0))
    return whole if not units else whole + units / SUBCENT_UNITS_PER_CENT


def _set_balance_units(user: dict, total_units: int) -> None:
    whole, units = divmod(int(total_units), SUBCENT_UNITS_PER_CENT)
    user["balance_cents"] = whole
    user["balance_subcent_units"] = units


def _balance_units(user: dict) -> int:
    return (int(user.get("balance_cents", 0)) * SUBCENT_UNITS_PER_CENT
            + int(user.get("balance_subcent_units") or 0))


def debit_balance_exact(user: dict, amount_cents) -> None:
    """Take an exact or whole-cent charge from balance."""
    units = round(float(amount_cents) * SUBCENT_UNITS_PER_CENT)
    _set_balance_units(user, _balance_units(user) - units)


def credit_balance_exact(user: dict, amount_cents) -> None:
    """Return an exact or whole-cent charge to balance."""
    units = round(float(amount_cents) * SUBCENT_UNITS_PER_CENT)
    _set_balance_units(user, _balance_units(user) + units)


def per_second_balance_debit_cents(model: str, resolution: str,
                                   billed_seconds: float, rates=None,
                                   owner: bool = False) -> int:
    """What a per-second job charges prepaid balance: the Amendment 3
    sell rate for the lane times the billed seconds, rounded up
    through the shared customer rounding path. The owner pays
    raw cost instead (owner pricing exemption). A flat-per-clip
    lane prices from its per-clip cost instead (the flat cost
    plus post per billed second through the same standard
    rule), so its debit does not grow with the clip's length
    the way a per-second lane's does."""
    if flat_clip_cost_cents(model, resolution) is not None:
        return _flat_clip_picture(
            model, resolution, billed_seconds, rates=rates,
            owner=owner)["balance_debit_cents"]
    sell = frontier_lane(
        model, resolution, rates, owner=owner
    )["sell_cents_per_second"]
    return customer_debit_cents(sell * float(billed_seconds))


def production_cost_per_second() -> float:
    """Measured production cost per second, cents."""
    return MEASURED_COST_CENTS["production"] / SEGMENT_SECONDS


def included_budget_cents() -> float:
    """The Creator plan's one included render budget, in cents of
    measured cost: net plan revenue divided by the margin
    multiplier. Every lane debits this same budget at its own
    per-second cost (Rule 3 amendment, 2026-11-16)."""
    return net_of(CREATOR_PRICE_CENTS) / MARGIN_MULTIPLIER


def _provider_rate_cents(model: str, resolution: str, rates=None) -> float:
    """The provider's raw per-second rate for one lane at one
    resolution. Raises ValueError for a model or resolution the
    rate table does not carry, so an unorderable combination
    fails as a validation error instead of a KeyError."""
    table = rates if rates is not None else PROVIDER_RATES_CENTS_PER_SECOND
    try:
        return float(table[model][resolution])
    except (KeyError, TypeError, ValueError):
        raise ValueError(
            f"no provider rate for {model} at {resolution}"
        ) from None


# Kling 4.0 4K picture choices (2026-12-15): the wired
# 4K route prices HDR and Dolby Vision as their own
# per-second rates, above the standard 4K cell in the
# rate table. Only those two choices carry a figure here.
# Standard always reads the rate table in hand, so a
# refreshed standard rate never fights a frozen copy.
KLING4_4K_DYNAMIC_RANGE_CENTS_PER_SECOND = {
    "hdr": 50.4,
    "dolby_vision": 54.2,
}
DYNAMIC_RANGES = ("standard", "hdr", "dolby_vision")


def rates_for_selection(model: str, resolution: str,
                        dynamic_range: str = "standard",
                        rates=None) -> dict:
    """The rate table one job prices from. Every job but a
    Kling 4.0 4K HDR or Dolby Vision job reads the table in
    hand unchanged. Those two read a copy whose Kling 4.0
    4K cell is the exact selected picture rate, so the
    quote, the hold, the ceiling and the settle all run
    the standard pricing machinery on the selected rate
    and can never disagree. The shared table is never
    mutated."""
    table = rates if rates is not None else PROVIDER_RATES_CENTS_PER_SECOND
    selected = KLING4_4K_DYNAMIC_RANGE_CENTS_PER_SECOND.get(
        dynamic_range or "standard")
    if model != "kling4" or resolution != "4K" or selected is None:
        return table
    copied = {m: dict(cells) for m, cells in table.items()}
    copied.setdefault("kling4", {})["4K"] = selected
    return copied


def per_second_lane_cost_cents(model: str, resolution: str, rates=None) -> float:
    """Worst-case TRUE cost per billed second for a per-second
    lane: the provider rate plus the measured post cost
    (POST_COST_CENTS_PER_SECOND). This is the owner price basis
    and the settled-cost accounting basis."""
    return _provider_rate_cents(model, resolution, rates) \
        + POST_COST_CENTS_PER_SECOND


def _shelf_provider_rate_cents(model: str, resolution: str, rates=None) -> float:
    """The provider rate the customer shelf basis carries for
    one lane: the lane's frozen shelf rate where one is
    recorded in SHELF_PROVIDER_RATES_CENTS_PER_SECOND (it wins
    over any rate table, seed or live), else the lane's rate
    from the table in hand."""
    frozen = SHELF_PROVIDER_RATES_CENTS_PER_SECOND.get(
        model, {}).get(resolution)
    if frozen is not None:
        return float(frozen)
    return _provider_rate_cents(model, resolution, rates)


def per_second_shelf_cost_cents(model: str, resolution: str, rates=None) -> float:
    """The cost basis customer sell rates are built on: the
    shelf provider rate plus the FROZEN shelf post figure
    (SHELF_POST_COST_CENTS_PER_SECOND). Identical to the true
    cost until the 2026-11-26 post cut; since then it sits a
    constant 0.09c/s above the true cost, which is exactly the
    margin the cut creates. A lane whose route got cheaper
    under a shelf freeze (SHELF_PROVIDER_RATES_CENTS_PER_SECOND)
    sits higher above its true cost by the route saving too.
    Never use this for accounting."""
    return _shelf_provider_rate_cents(model, resolution, rates) \
        + SHELF_POST_COST_CENTS_PER_SECOND


# Exact video rate variants (full controls wave A,
# 2026-12-15). The lane table above keeps one worst case or
# plain row per lane for menus and the frozen customer shelf.
# These records price only the shape a job really ordered.
# Reference media rides the first native segment alone, so a
# reference rate never prices later chain segments. Customer
# shelf rates do not move here. The one new customer variant
# is silent Wan 2.6 Flash, sold at the standard hard minimum.
_FLUX_PLAIN_CENTS_PER_SECOND = {
    "flux31_video": {"720p": 12.0, "1080p": 22.0,
                     "2K": 28.0, "4K": 41.0},
    "flux31_video_fast": {"720p": 10.0, "1080p": 20.0,
                          "2K": 26.0, "4K": 39.0},
}
_REFERENCE_VIDEO_CENTS_PER_SECOND = {
    "seedance2": {"720p": 11.8, "1080p": 29.4, "4K": 60.8},
    "seedance2_fast": {"480p": 2.82, "720p": 5.58},
    "seedance2_mini": {"480p": 1.1, "720p": 2.3},
    "seedance25_boost": {"1080p": 16.0},
    # YouArt gap fill (2026-12-18): with-video-input rates.
    # The Seedance Omni pair bills input and output seconds
    # at these figures whenever a reference video rides
    # (YouArt's own API pricing page, read 2026-12-18).
    "seedance25_omni": {"480p": 6.1, "720p": 11.05,
                        "1080p": 28.9},
    "seedance25_flash_omni": {"480p": 4.1, "720p": 9.2},
    # Wan 3.0 Omni Reference on fal bills the reference
    # videos' seconds in addition to the output at the same
    # per-second rate, so the figures repeat the lane row.
    "wan3_omni_ref": {"480p": 5.0, "720p": 10.0,
                      "1080p": 20.0},
    # Vidu 2.0 reference clips on Vidu's own pricing: the
    # 4 s 720p reference bundle is $0.40, 10.0 per second.
    "vidu_20": {"720p": 10.0},
    # Exact video input variant. Its route minimum was not
    # in the audit, so the held cap and reported cost still
    # govern settlement.
    "vidra3": {"480p": 7.0, "720p": 14.0, "1080p": 34.0,
               "2K": 82.0, "4K": 91.0},
    # Catalog expansion (2026-12-22): the +video_input
    # variants of the new VidLab lanes, from the same
    # captured catalog. Wan 4 Preview bills video input at
    # its base rates; Prime and Priority publish lower
    # with-video rates.
    "wan4_preview": {"480p": 2.5, "720p": 5.0, "1080p": 10.0},
    "wan4_prime": {"480p": 4.6, "720p": 9.3, "1080p": 18.5},
    "seedance25_priority": {"480p": 6.49, "720p": 16.5,
                            "1080p": 37.4},
}
_WAN26_FLASH_SILENT_CENTS_PER_SECOND = {"720p": 3.0, "1080p": 4.0}
# Wan 2.6 Flash on ToAPIs (cheapest-anywhere pass,
# 2026-12-18): image and reference jobs run wan2.6-flash
# there; text jobs cannot (the supplier errors on a
# prompt-only request) and stay on VidLab, priced from
# the tables below. ToAPIs silent is 1.5c / 2.5c; its
# with-audio basis (3.0c / 5.0c) is the lane row above.
_WAN26_FLASH_TOAPIS_SILENT_CENTS_PER_SECOND = {
    "720p": 1.5, "1080p": 2.5}
_WAN26_FLASH_TEXT_CENTS_PER_SECOND = {
    "720p": 5.0, "1080p": 7.0}
_SEEDANCE15PRO_UNC_SILENT_CENTS_PER_SECOND = {
    "480p": 1.2, "720p": 2.6, "1080p": 5.2}
_SEEDANCE25_FLASH_IMAGE_CENTS_PER_SECOND = {
    "480p": 8.5, "720p": 18.5}
# Video wave B exact cells, wired routes read 2026-12-15.
# Lane rows keep the frozen customer shelf basis. A snapshot
# carries the raw cell a job really ordered. Silent is the
# only new customer variant in these families. Kling 3.0 4K
# costs the same either way, so its shelf does not move.
# Kling 3.0 Omni 4K has no sound combination cell and sells
# no sound pick there.
_KLING3_CENTS_PER_SECOND = {
    "720p": (6.72, 10.08), "1080p": (8.96, 13.44),
    "4K": (33.6, 33.6)}
# ToAPIs kling-v3 cells (cheapest-route fold-in,
# 2026-12-18): (silent, with audio) per second by mode
# tier, std / pro / 4k. Restored here: the fold-in's
# snapshot block referenced this table but its
# definition was lost in the cherry-pick conflict
# resolution.
_TOAPIS_KLING3_CENTS_PER_SECOND = {
    "720p": (6.0, 9.0), "1080p": (8.0, 12.0),
    "4K": (30.0, 30.0)}

_PIXVERSE_SILENT_CENTS_PER_SECOND = {
    "pixverse_v6": {"360p": 2.0, "480p": 3.0, "720p": 4.0,
                    "1080p": 8.0},
    "pixverse_v6_max": {"360p": 3.0, "480p": 4.0, "720p": 5.0,
                        "1080p": 10.0},
    # PixVerse C1 via fal (2026-12-22, catalog expansion
    # wave 3): the without-audio rates (360p $0.030, 540p
    # $0.040 sold as 480p, 720p $0.050, 1080p $0.095),
    # identical across text, image and reference modes.
    "pixverse_c1": {"360p": 3.0, "480p": 4.0, "720p": 5.0,
                    "1080p": 9.5}}
# Veo 3 and Veo 3 Fast via fal (2026-12-22, catalog
# expansion wave 3): the audio-off rates per second; the
# lane rows in PROVIDER_RATES carry the audio-on rates
# ($0.40 and $0.15), the off rates are $0.20 and $0.10 at
# both resolutions.
_VEO3_FAL_SILENT_CENTS_PER_SECOND = {
    "veo3_fal": {"720p": 20.0, "1080p": 20.0},
    "veo3_fast_fal": {"720p": 10.0, "1080p": 10.0}}
# HeyGen Video via fal (2026-12-22, catalog expansion
# wave 3): reference mode prices its own per-second
# rates (480p $0.025, 768p $0.050 sold as 720p, 1080p
# $0.080, 2K $0.095) with no separate input billing;
# text and image modes price from the lane row.
_HEYGEN_VIDEO_REFERENCE_CENTS_PER_SECOND = {
    "480p": 2.5, "720p": 5.0, "1080p": 8.0, "2K": 9.5}
_KLING3_OMNI_CENTS_PER_SECOND = {
    # ToAPIs kling-v3-omni (cheapest-anywhere pass,
    # 2026-12-18): (silent, with audio) per second by mode
    # tier, std / pro / 4k. The displaced UnificAlly cells
    # were (7.56, 10.08), (10.08, 12.6), (37.8, 37.8).
    "720p": (6.0, 8.0), "1080p": (8.0, 10.0),
    "4K": (30.0, 30.0)}


def _video_billing_snapshot(model, resolution, mode, controls,
                            reference_video_seconds, segments,
                            output_seconds, rates):
    controls = controls or {}
    ref = float(reference_video_seconds or 0.0)
    plan = [float(x) for x in (segments or ()) if float(x) > 0]
    first = plan[0] if plan else float(output_seconds)
    def base_rate():
        return _provider_rate_cents(model, resolution, rates)

    raw_first = raw_rest = raw_input = None
    customer_input = True
    sell = None
    if model in _FLUX_PLAIN_CENTS_PER_SECOND and mode:
        raw_rest = _FLUX_PLAIN_CENTS_PER_SECOND[model][resolution]
        raw_first = base_rate() if mode == "reference" else raw_rest
        raw_input = 0.0
        customer_input = False
    elif model == "happywan_prime" and ref > 0:
        raw_first = raw_rest = base_rate()
        raw_input = round(raw_rest * 0.6, 10)
    elif model in ("seedance25_omni", "seedance25_flash_omni",
                   "vidu_20") and ref > 0:
        # These lanes carry their cheaper no-input (or plain
        # text) row as the base, and a job with a reference
        # video bills input and first-segment output seconds
        # at the with-input rate in the reference table. The
        # stored sell rate prices that exact shape at the
        # standard markup over its own raw (the
        # spread-the-total shape Happy Horse Edit uses
        # below); pricing it off the base row would charge
        # the wrong basis in both directions. Chained
        # segments continue at the base rate, as the
        # reference rides the first segment only.
        with_rate = (
            _REFERENCE_VIDEO_CENTS_PER_SECOND[model][resolution])
        raw_first = raw_input = with_rate
        raw_rest = base_rate()
        customer_input = True
        raw_total = (
            first * raw_first
            + (float(output_seconds) - first) * raw_rest
            + ref * raw_input
            + float(output_seconds)
            * POST_COST_CENTS_PER_SECOND)
        billed = float(output_seconds) + ref
        sell = (_ceil3(raw_total * FRONTIER_MIN_MARKUP / billed)
                if billed > 0 else 0.0)
    elif ref > 0 and resolution in (
            _REFERENCE_VIDEO_CENTS_PER_SECOND.get(model) or {}):
        raw_first = raw_input = (
            _REFERENCE_VIDEO_CENTS_PER_SECOND[model][resolution])
        raw_rest = base_rate()
    elif model == "seedance25_flash" and (
            mode == "image" or len(plan) > 1):
        # Image jobs and chain continuations run the image
        # route recorded in the app. Its rate was already the
        # frozen shelf basis, while the lane row carries the
        # cheaper text and reference route. A chained text or
        # reference job prices its first segment and reference
        # video there, then later output on the image route.
        raw_rest = _SEEDANCE25_FLASH_IMAGE_CENTS_PER_SECOND[resolution]
        raw_first = raw_rest if mode == "image" else base_rate()
        raw_input = 0.0 if mode == "image" else base_rate()
        customer_input = mode != "image"
    elif model in ("kling3", "kling3_omni") and mode:
        cells = (_KLING3_CENTS_PER_SECOND if model == "kling3"
                 else _KLING3_OMNI_CENTS_PER_SECOND)
        silent, sounding = cells[resolution]
        shelf_raw = silent if controls.get("audio") is False else sounding
        toapis = model == "kling3" and mode in ("text", "image")
        if toapis:
            silent, sounding = _TOAPIS_KLING3_CENTS_PER_SECOND[resolution]
        is_silent = controls.get("audio") is False
        raw_first = raw_rest = silent if is_silent else sounding
        raw_input = 0.0
        customer_input = False
        if is_silent and resolution != "4K":
            if toapis:
                # Cheapest-route pass (2026-12-18): the
                # silent tier sells on the active ToAPIs
                # basis, the route's true cost (raw plus
                # the true post figure) at the standard
                # markup — 7.513c at 720p, 10.013c at
                # 1080p — so the 720p silent tier beats
                # Higgsfield's corrected figures with the
                # full margin
                # instead of riding the frozen Kie shelf
                # basis (8.525 / 11.326) the route
                # displaced. (The route hunt's shorthand
                # was raw x 1.25, 7.5c; the sell carries
                # the post figure like every other sell,
                # so it lands a hair over.) Reference
                # jobs still run on Kie and keep the
                # frozen shelf treatment below.
                sell = _ceil3(
                    (silent + POST_COST_CENTS_PER_SECOND)
                    * FRONTIER_MIN_MARKUP)
            else:
                # A cheaper route never cuts a frozen video shelf.
                sell = _ceil3(
                    (shelf_raw + SHELF_POST_COST_CENTS_PER_SECOND)
                    * FRONTIER_MIN_MARKUP)
        elif (toapis and resolution == "720p" and not is_silent):
            # 9.666c a second reads under Higgsfield's
            # corrected with-sound figure (10.71c, 2026-12-18)
            # at every whole length, with room to spare. True finishing is
            # 0.01c a second, so 9.666 x 0.971 - 9.01 leaves
            # 0.376c a second before debit rounding.
            sell = 9.666
    elif model == "kling26_pro" and controls.get("audio") is False:
        # ToAPIs kling-v2-6 pro silent (cheapest-anywhere
        # pass, 2026-12-18); the with-audio basis is the
        # lane row (10.94c). The displaced UnificAlly
        # silent figure was 6.3c.
        raw_first = raw_rest = 5.47
        raw_input = 0.0
        customer_input = False
        sell = _ceil3((raw_rest + SHELF_POST_COST_CENTS_PER_SECOND)
                      * FRONTIER_MIN_MARKUP)
    elif model == "omni11" and ref > 0:
        # The wired route says input route and reference
        # count do not change its per second output price.
        raw_first = raw_rest = base_rate()
        raw_input = 0.0
        customer_input = False
    elif model == "happyhorse_edit" and ref > 0:
        # WaveSpeed bills the SOURCE video's seconds (rounded
        # up, a 3 second minimum, a 60 second billed cap),
        # never the output's; the output runs at most 15
        # seconds whatever the source. Raw is the billed
        # source seconds at the tier rate plus post on the
        # output seconds. The stored sell rate spreads that
        # total, grossed at the standard markup, over the
        # billed seconds the shared settlement multiplies
        # (output plus source), so the customer debit lands
        # at the same markup over raw as every other lane
        # even though the two lengths differ.
        rate = base_rate()
        ref = min(max(ref, 3.0), 60.0)
        raw_total = (ref * rate + float(output_seconds)
                     * POST_COST_CENTS_PER_SECOND)
        billed = float(output_seconds) + ref
        sell = (_ceil3(raw_total * FRONTIER_MIN_MARKUP / billed)
                if billed > 0 else 0.0)
        raw_first = raw_rest = 0.0
        raw_input = rate
        customer_input = True
    elif model in _PIXVERSE_SILENT_CENTS_PER_SECOND \
            and controls.get("audio") is False:
        raw_first = raw_rest = (
            _PIXVERSE_SILENT_CENTS_PER_SECOND[model][resolution])
        raw_input = 0.0
        customer_input = False
        sell = _ceil3((raw_rest + SHELF_POST_COST_CENTS_PER_SECOND)
                      * FRONTIER_MIN_MARKUP)
    elif model in _VEO3_FAL_SILENT_CENTS_PER_SECOND \
            and controls.get("audio") is False:
        # Veo 3 and Veo 3 Fast via fal (2026-12-22,
        # catalog expansion wave 3): the audio switch
        # halves the per-second rate on fal's route; the
        # lane row carries the with-audio rate.
        raw_first = raw_rest = (
            _VEO3_FAL_SILENT_CENTS_PER_SECOND[model][resolution])
        raw_input = 0.0
        customer_input = False
        sell = _ceil3((raw_rest + SHELF_POST_COST_CENTS_PER_SECOND)
                      * FRONTIER_MIN_MARKUP)
    elif model == "heygen_video" and mode == "reference":
        # HeyGen Video via fal (2026-12-22, catalog
        # expansion wave 3): reference mode bills its own
        # per-second rates with no input charge; the
        # reference media ride inside the rate, so a job
        # with reference videos prices exactly like one
        # with reference images.
        raw_first = raw_rest = (
            _HEYGEN_VIDEO_REFERENCE_CENTS_PER_SECOND[resolution])
        raw_input = 0.0
        customer_input = False
    elif model == "seedance15pro_unc" \
            and controls.get("audio") is False:
        raw_first = raw_rest = (
            _SEEDANCE15PRO_UNC_SILENT_CENTS_PER_SECOND[resolution])
        raw_input = 0.0
        customer_input = False
        sell = _ceil3((raw_rest + SHELF_POST_COST_CENTS_PER_SECOND)
                      * FRONTIER_MIN_MARKUP)
    elif model == "minimax_h3_unc" and ref > 0:
        # Reference inputs bill output seconds only. The
        # shortest sold clip also reaches the task minimum.
        raw_first = raw_rest = base_rate()
        raw_input = 0.0
        customer_input = False
    elif model == "wan26_flash" and mode:
        # Route-split lane (2026-12-18): text jobs run on
        # VidLab, image and reference jobs on ToAPIs, and
        # each side prices from its own route's rates.
        if mode == "text":
            if controls.get("audio") is False:
                raw_first = raw_rest = (
                    _WAN26_FLASH_SILENT_CENTS_PER_SECOND[resolution])
            else:
                raw_first = raw_rest = (
                    _WAN26_FLASH_TEXT_CENTS_PER_SECOND[resolution])
            raw_input = 0.0
            customer_input = False
            sell = _ceil3(
                (raw_rest + SHELF_POST_COST_CENTS_PER_SECOND)
                * FRONTIER_MIN_MARKUP)
        elif controls.get("audio") is False:
            raw_first = raw_rest = (
                _WAN26_FLASH_TOAPIS_SILENT_CENTS_PER_SECOND[
                    resolution])
            raw_input = 0.0
            customer_input = False
            sell = _ceil3(
                (raw_rest + SHELF_POST_COST_CENTS_PER_SECOND)
                * FRONTIER_MIN_MARKUP)
        else:
            return None
    else:
        return None
    if sell is None:
        sell = frontier_lane(
            model, resolution, rates)["sell_cents_per_second"]
    return {
        "kind": "video_variant",
        "raw_first_output_cents_per_second": float(raw_first),
        "raw_output_cents_per_second": float(raw_rest),
        "raw_input_cents_per_second": float(raw_input),
        "post_cents_per_second": POST_COST_CENTS_PER_SECOND,
        "sell_cents_per_second": float(sell),
        "first_seconds": float(first),
        "reference_video_seconds": ref,
        "customer_input_seconds": bool(customer_input),
        "reported_includes": True,
    }


def video_billing_settlement(snapshot, output_seconds,
                             owner=False):
    """Raw and balance debit from a stored video variant.

    Delivered output prices the first segment at its ordered
    rate and later output at the plain rate. Reference video
    charges once when at least one segment delivered, because
    it was sent once. The owner debit is raw. A customer
    debit reads the sell rate stored at creation, so a later
    table change cannot reprice the job.
    """
    output = max(0.0, float(output_seconds or 0.0))
    if not snapshot or output <= 0:
        return 0.0, 0
    first = min(output, float(snapshot["first_seconds"]))
    ref = float(snapshot.get("reference_video_seconds") or 0.0)
    raw = (
        first * float(snapshot["raw_first_output_cents_per_second"])
        + (output - first)
        * float(snapshot["raw_output_cents_per_second"])
        + ref * float(snapshot["raw_input_cents_per_second"])
        + output * float(snapshot["post_cents_per_second"]))
    if owner:
        return raw, customer_debit_cents(raw)
    billed = output + (
        ref if snapshot.get("customer_input_seconds") else 0.0)
    return raw, customer_debit_cents(
        float(snapshot["sell_cents_per_second"]) * billed)


def per_second_estimate(model: str, resolution: str, output_seconds: float,
                        reference_video_seconds: float = 0.0, rates=None,
                        owner: bool = False, lip_sync: bool = False,
                        voice_clone: bool = False, mode: str = None,
                        controls: dict = None, segments=None) -> dict:
    """The exact quote for a per-second-lane job (amended Rule 3):
    raw cost, the balance debit at the Amendment 3 sell rate, and
    the hold caps. The included-budget side is untouched by the
    amendment: budget debits stay denominated at raw cost. For the
    owner the sell rate is raw cost, so the debit and the balance
    hold cap both resolve to cost (owner pricing exemption). When
    the job carries speech on a lane that does not speak natively,
    the built-in lip sync stage's cost folds in on the output
    seconds (never on reference seconds). The balance debit is a
    whole number of cents: every component resolves through the
    shared customer rounding path, exactly as the settle
    recomputes it, so the quote and the charge cannot disagree.
    When the job picks voice cloning, the one-time clone price
    folds into the quote, the caps and the debit the same way
    (Jack, 2026-11-23: part of the one generate price, never a
    separate fee); its raw basis joins the raw cost so the
    included-budget side carries it too. The owner pays the
    clone route's true raw cost, $0."""
    import math

    billed = float(output_seconds) + float(reference_video_seconds)
    flat = flat_clip_cost_cents(model, resolution)
    billing = None if flat is not None else _video_billing_snapshot(
        model, resolution, mode, controls,
        reference_video_seconds, segments, output_seconds, rates)
    if flat is not None or (
            billing is not None and not billing["customer_input_seconds"]):
        # A flat supplier bills the generation itself, never
        # the reference material, so billed seconds are the
        # output length alone.
        billed = float(output_seconds)
    if flat is not None:
        # A flat-per-clip lane: raw cost is the per-clip cost
        # plus post on the output seconds (a flat supplier
        # bills the generation, not the reference material),
        # and the sell rate shown is the effective per-second
        # figure at this duration, so the quote, the caps and
        # the settle all describe the same per-clip price.
        raw = _flat_clip_picture(
            model, resolution, output_seconds, rates=rates,
            owner=owner)["raw_cost_cents"]
    else:
        raw = per_second_lane_cost_cents(
            model, resolution, rates) * billed
    debit = per_second_balance_debit_cents(
        model, resolution, billed, rates, owner=owner
    )
    if billing is not None:
        raw, debit = video_billing_settlement(
            billing, output_seconds, owner=owner)
    if lip_sync:
        lip_raw, lip_debit = lip_sync_costs(output_seconds, owner=owner)
        raw += lip_raw
        debit += customer_debit_cents(lip_debit)
    if voice_clone:
        raw += VOICE_CLONE_RAW_CENTS
        debit += voice_clone_price_cents(owner=owner)
    if flat is not None:
        sell = _flat_clip_picture(
            model, resolution, output_seconds, rates=rates,
            owner=owner)["sell_cents_per_second"]
    elif billing is not None:
        sell = (video_billing_settlement(
                    billing, output_seconds, owner=True)[0]
                / billed if owner
                else billing["sell_cents_per_second"])
    else:
        sell = frontier_lane(
            model, resolution, rates, owner=owner
        )["sell_cents_per_second"]
    return {
        "billed_seconds": billed,
        "raw_cost_cents": raw,
        "sell_cents_per_second": sell,
        "balance_debit_cents": debit,
        "lip_sync_cents": (
            lip_sync_costs(output_seconds, owner=owner)[0]
            if lip_sync else 0.0),
        "voice_clone_cents": (
            voice_clone_price_cents(owner=owner)
            if voice_clone else 0),
        "cap_raw_cents": raw * HOLD_TOLERANCE,
        "cap_balance_cents": math.ceil(
            max(sell * billed, debit) * HOLD_TOLERANCE),
        # Private estimate fact for the job record. Quote
        # surfaces pick customer fields and never serve it.
        "control_billing": billing,
    }


def displayed_sell_cents_per_second(model: str, resolution: str,
                                    rates=None,
                                    owner: bool = False) -> float:
    """The per-second figure menus and pricing payloads show.

    This is the lane shelf rate, with one display correction:
    Kling 3.0 at 720p defaults to a text job with model sound,
    and text and image jobs really quote the variant rate from
    per_second_estimate, below the reference route the shelf
    row carries. Showing the shelf row there overstated the
    default job. Display only: frontier_lane and every quote,
    hold and settlement keep their exact existing prices, so
    reference and silent jobs still charge what they charged.
    """
    if model == "kling3" and resolution == "720p":
        return round(per_second_estimate(
            model, resolution, 5, rates=rates, owner=owner,
            mode="text", controls={"audio": True},
        )["sell_cents_per_second"], 3)
    return frontier_lane(
        model, resolution, rates, owner=owner
    )["sell_cents_per_second"]


def creator_included_production_seconds() -> int:
    """Production seconds the Creator plan can include at the floor.

    Net plan revenue divided by the per-second floor cost of the
    production lane (measured cost x multiplier, per second).
    """
    net = net_of(CREATOR_PRICE_CENTS)
    floor_cost_per_second = (
        MEASURED_COST_CENTS["production"] * MARGIN_MULTIPLIER / SEGMENT_SECONDS
    )
    return int(net // floor_cost_per_second)


def public_pricing(owner: bool = False) -> dict:
    """Everything the pricing page is allowed to say, computed here so
    no page ever hardcodes a number the formula would contradict.
    With owner=True the sell figures resolve to raw cost (owner
    pricing exemption) for the owner's own session only.

    Leak fix (Jack, 2026-12-11): this payload carries customer
    prices and plan figures only. Raw and provider costs, margin
    and markup multipliers, measured costs, floor prices, post
    costs, provider rate tables and route details stay internal
    and never ride a public response, owner session included.
    The frontier picture is reduced to the sell rate, the
    Higgsfield comparison figure the studio already shows, and
    whether the lane prices flat per clip."""
    def _lane(model, res):
        picture = frontier_lane(model, res, owner=owner)
        out = {
            "sell_cents_per_second": displayed_sell_cents_per_second(
                model, res, owner=owner),
            "higgsfield_effective_cents_per_second":
                picture.get("higgsfield_effective_cents_per_second"),
            "flat_per_clip": picture.get("cost_basis") == "flat_per_clip",
        }
        return out

    return {
        "creator_price_cents": CREATOR_PRICE_CENTS,
        "creator_included_production_seconds": creator_included_production_seconds(),
        "job_price_cents": job_price_table(owner),
        "topup_packs_cents": TOPUP_PACKS_CENTS,
        "segment_seconds": SEGMENT_SECONDS,
        "lanes_paused": {lane: lane_paused(lane) for lane in MEASURED_COST_CENTS},
        "included_budget_cents": round(included_budget_cents(), 2),
        "clipping": {
            "included_cents_per_source_minute": CLIP_INCLUDED_CENTS_PER_MINUTE,
            "balance_cents_per_source_minute": clip_balance_rate_cents(owner),
            "max_source_seconds": CLIP_MAX_SOURCE_SECONDS,
            "max_upload_bytes": CLIP_MAX_UPLOAD_BYTES,
            "max_clips_per_job": CLIP_MAX_CLIPS_PER_JOB,
        },
        "image": {
            "price_cents": image_price_cents(owner),
        },
        "voice_clone_price_cents": voice_clone_price_cents(owner),
        "frontier_lanes": {
            model: {
                res: _lane(model, res)
                for res in PROVIDER_RATES_CENTS_PER_SECOND[model]
            }
            for model in set(HIGGSFIELD_EFFECTIVE_CENTS_PER_CLIP)
            | set(HIGGSFIELD_POLICY_CENTS_PER_SECOND)
        },
    }


# ---------------------------------------------------------------------------
# Clipping (CLIPPING-DESIGN.md section 6). Cost measured in the design's
# smoke test and production estimate: worst case 0.3 cents per source
# minute all in (CPU compute about 0.20, hosted picking about 0.02,
# storage and egress about 0.02, retries absorbed). The Rule 2 floor at
# the 3x multiplier is therefore 0.9 cents per source minute, which is
# exactly the rate the Creator plan's shared included budget is debited
# at (marketed as up to 300 clipping minutes a month). Balance users pay
# 5 cents per source minute, about half of the main competitor's
# effective 9.7 cents and about 16x worst-case cost. Free accounts
# clip against the shared lifetime allowance instead of paying
# (Jack, 2026-12-04). Source minutes are the probed duration rounded
# up to whole minutes. Amendment 2's hard ceiling applies to paid
# jobs with the worst-case cost figure below.
# ---------------------------------------------------------------------------

CLIP_COST_CENTS_PER_MINUTE = 0.3
CLIP_INCLUDED_CENTS_PER_MINUTE = 0.9
CLIP_BALANCE_CENTS_PER_MINUTE = 5.0
CLIP_MAX_SOURCE_SECONDS = 3 * 3600
CLIP_MAX_UPLOAD_BYTES = 2 * 1024 ** 3
CLIP_MAX_CLIPS_PER_JOB = 6


def clip_source_minutes(duration_seconds: float) -> int:
    """Source minutes billed for a clip job: probed duration rounded
    up to whole minutes, at least one."""
    import math

    return max(1, math.ceil(float(duration_seconds) / 60.0))


def clip_balance_rate_cents(owner: bool = False) -> float:
    """The per-source-minute balance rate for clipping: the standard
    rate for everyone, raw cost for the owner (owner exemption)."""
    return CLIP_COST_CENTS_PER_MINUTE if owner else CLIP_BALANCE_CENTS_PER_MINUTE


def clip_quote(duration_seconds: float, owner: bool = False) -> dict:
    import math

    minutes = clip_source_minutes(duration_seconds)
    return {
        "source_minutes": minutes,
        "included_debit_cents": round(minutes * CLIP_INCLUDED_CENTS_PER_MINUTE, 2),
        "balance_charge_cents": int(math.ceil(minutes * clip_balance_rate_cents(owner))),
        "worst_case_cost_cents": round(minutes * CLIP_COST_CENTS_PER_MINUTE, 2),
        "max_source_seconds": CLIP_MAX_SOURCE_SECONDS,
        "max_upload_bytes": CLIP_MAX_UPLOAD_BYTES,
        "max_clips_per_job": CLIP_MAX_CLIPS_PER_JOB,
    }


# ---------------------------------------------------------------------------
# Start-image generation (PARITY-PROGRAM Pass 3). The lane runs
# Z-Image Turbo on the house worker, which moved from Modal to
# Kaggle's free compute on 2026-11-19, so its real marginal cost
# is $0 per image. The 5 cent "measured cost" it carried before
# (and the 47 cent flat price grossed up from it) was an
# accounting carryover from a 2026-11-16 Modal L40S measurement,
# not a real cost. On Jack's order (2026-11-20) the lane sits in
# the image picker's Free Models group at $0, like the other
# $0-cost free lanes: customer price 0, owner price 0, no quote
# above 0 and no hold. Creations still count toward the user's
# 5 free generations, exactly like every other generation, and
# free accounts' start images still count against the free
# ceilings (5 lifetime per account, platform-wide total in
# config) exactly as before.
# ---------------------------------------------------------------------------

IMAGE_MEASURED_COST_CENTS = 0.0
IMAGE_PRICE_CENTS = (
    0 if IMAGE_MEASURED_COST_CENTS == 0
    else gross_up(IMAGE_MEASURED_COST_CENTS * MARGIN_MULTIPLIER))


# ---------------------------------------------------------------------------
# Effects (PARITY-PROGRAM Pass 9, pulled forward). A self-hosted
# lane (Wan 2.1 I2V 480p base plus one effect LoRA per job), so
# Rule 2 applies in full. The lane renders with the effects app's
# fast preset: the LightX2V 2.1 step-distill LoRA at strength 1.0,
# 6 steps, euler, cfg 1.0 (the stock recipe is 20 steps at cfg 6).
# Measured 2026-11-16 (two proof renders through the platform,
# Inflate on the balloon benchmark, 480x832, seed 12345): 101.5 s
# and 93.6 s of worker wall on L40S; the worse of the two is
# EFFECTS_MEASURED_SECONDS, which is $0.055 at the L40S list rate
# of $0.000542/s. That measure sits inside the Production lane's
# 15 cent worst case, so effects price exactly as Production
# segments: MEASURED_COST_CENTS["effects"] = 15, the balance price
# is JOB_PRICE_CENTS["effects"] (the same 99 cents the formula
# gives Production), and a Creator's included budget debits at the
# raw carried cost, 15 cents per effect. If a later measure ever
# pushes the lane past 15 cents, this entry must rise before the
# lane sells another job (Rule 2).
# ---------------------------------------------------------------------------

EFFECTS_MEASURED_SECONDS = 101.5


def image_price_cents(owner: bool = False) -> int:
    """The balance price for one start image: the floor price for
    everyone, raw measured cost for the owner (owner exemption)."""
    import math

    if owner:
        return int(math.ceil(IMAGE_MEASURED_COST_CENTS))
    return IMAGE_PRICE_CENTS


# The curated image shelf (Jack, 2026-11-17): a few of the best
# image models only, priced per image. raw = the provider's
# published per-image price on the wired route (provider pages
# read 2026-11-17); the customer price is raw x
# FRONTIER_MIN_MARKUP, the owner pays raw, never below cost.
# Higgsfield sells images for credits, not a flat price: on its
# Plus plan ($0.049 per credit) Nano Banana Pro costs 2 credits
# (about $0.098) per image, which the BeatAPI route undercuts.
# Every endpoint slug and payload here is PAYLOAD-UNVERIFIED
# until a real job proves it. Jack funded the SpicyAPI account
# on 2026-11-17, so the SpicyAPI lanes can run; he tests them
# himself. The other providers' balances are still $0, so
# their lanes can only fail clean until funded.
# Label $ tier marks (Jack, 2026-11-19): image lanes carry
# their own fixed bands, read on the lane's customer price per
# image at its smallest size: $ up to 3c, $$ above 3c up to
# 4.5c, $$$ above 4.5c up to 10c, $$$$ above 10c. (The video
# picker's per second bands in app.py are separate and did
# not change.) Marks sit behind a bullet separator
# ("Name · $$"), the one format the whole shelf reads. Every
# lane's mark is recomputed from its served customer price
# and set to the band it lands in.
IMAGE_LANES = {
    "nano_banana_21": {
        "label": "Nano Banana 2.1 · $", "provider": "beatapi",
        "endpoint": "nano-banana-2.1",
        "raw_cents": {"1K": 1.6, "2K": 1.8, "4K": 3.5},
    },
    "nano_banana_3": {
        # Nano Banana 3 (frontier sweep, 2026-12-09): Google
        # released Nano Banana 3 (Gemini API model
        # gemini-nano-banana-3, stable) on 2026-12-08, its
        # successor to the carried 2.1 lane: object-level
        # edits, transparent backgrounds, layer splits and a
        # new 8K tier. Route search on each supplier's own
        # published pricing (read 2026-12-09): BeatAPI, a
        # supplier Moonfactory already holds a key for and
        # the route its Nano Banana 2 / 2.1 lanes already
        # ride, sells the model two ways on its own Nano
        # Banana 3 page — an official per-token route
        # (nano-banana-3, per-image rows expressly labelled
        # estimates, the token-billed class this platform
        # does not price lanes on) and a fixed per-image
        # Beta route (nano-banana-3-beta) at $0.025 per
        # image at 1K and 2K, $0.035 at 4K and $0.050 at
        # 8K, up to 14 reference images included and failed
        # jobs refunded in full. The lane rides the flat
        # Beta route: it beats Google's own Standard list
        # ($0.0336 / $0.0504 / $0.1134 / $0.3402) at every
        # tier and beats Kie's third-party-benchmarked flat
        # figures ($0.02 / $0.03 / $0.045 / $0.09, never read
        # on Kie's own model page this run) at 2K, 4K and
        # 8K. The endpoint is the model ID BeatAPI's page
        # names for the flat route. The shared BeatAPI image
        # branch sends prompt, resolution tier and aspect
        # ratio only, so the lane sells text to image like
        # its BeatAPI siblings: reference pictures, layer
        # splits, upscale and the transparent-background
        # flag are documented on the route but not sold (no
        # platform surface sends them on this branch, and a
        # lane that somehow carries references fails clean
        # rather than dropping them). PAYLOAD-UNVERIFIED
        # like every BeatAPI image lane until a real job
        # proves it; no proof job ran (MODAL SPEND: NONE
        # AUTHORIZED).
        "label": "Nano Banana 3 · $$", "provider": "beatapi",
        "endpoint": "nano-banana-3-beta",
        "raw_cents": {"1K": 2.5, "2K": 2.5, "4K": 3.5, "8K": 5.0},
    },
    "nano_banana_pro": {
        "label": "Nano Banana Pro · $$$", "provider": "vidlab",
        "endpoint": "nano-banana-pro",
        # Reference images (2026-11-27): the lane takes
        # pictures alongside the prompt (the model's images
        # input on VidLab, the same shape its edit lanes
        # send), which is what the guided movie flow's start
        # frame step rides: the picked character's pictures
        # plus a product photo go in, the frame with the
        # product in hand comes out. The pictures are judged
        # by the input classifier at creation like any edit
        # lane's source, and the price stays per image.
        "references": True,
        # Rerouted to VidLab 2026-11-23 (cheapest route):
        # VidLab's catalog prices it at $0.04 per image at 1K
        # and 2K and $0.08 at 4K, under BeatAPI's $0.05 / $0.05
        # / $0.10 (BeatAPI route kept in app.py as the spare).
        # VidLab publishes seven aspect ratios for the model;
        # the lane's aspect set narrows to those in
        # IMAGE_ASPECTS below.
        "raw_cents": {"1K": 4.0, "2K": 4.0, "4K": 8.0},
    },
    "nano_banana_2": {
        "label": "Nano Banana 2 · $", "provider": "beatapi",
        "endpoint": "nano-banana-2",
        "raw_cents": {"1K": 2.0, "2K": 3.5, "4K": 4.0},
    },
    "gpt_image_26": {
        # fal bills this model per token; the raw figure is
        # fal's own published measured cost for a high-quality
        # 1024x1024 Flare image (about $0.053), the only size
        # sold until the funded pass measures the real charge.
        "label": "GPT Image 2.6 Flare · $$$", "provider": "fal",
        "endpoint": "openai/gpt-image-2.6/flare/text-to-image",
        "raw_cents": {"1024x1024": 5.3},
    },
    "gpt_image_26_sunburst": {
        # GPT Image 2.6 Sunburst (wired 2026-11-25, frontier
        # coverage pass): the detail tier of OpenAI's 2.6 pair,
        # carried as its own lane beside the Flare lane above.
        # OpenAI bills Sunburst and Flare on the identical
        # token card, and fal serves both, so the raw figure
        # is the same measured high-quality 1024x1024 cost
        # (about $0.053) the Flare lane carries, on the same
        # single size until the funded pass measures the real
        # charge. VidLab's catalog carries no 2.6 tier (read
        # 2026-11-23), so fal is the cheapest wired route.
        "label": "GPT Image 2.6 Sunburst · $$$", "provider": "fal",
        "endpoint": "openai/gpt-image-2.6/sunburst/text-to-image",
        "raw_cents": {"1024x1024": 5.3},
    },
    "flux_lora": {
        # FLUX LoRA stills (2026-12-18): fal's FLUX.1 [dev]
        # with LoRAs endpoint (fal-ai/flux-lora). It takes a
        # weights file as its loras input, one entry of
        # {path, scale}. fal bills $0.035 per output
        # megapixel, rounded up to the next whole megapixel
        # (fal model page, read 2026-12-18): the two sub
        # megapixel sizes bill one megapixel, the 1024x1024
        # square bills two. This lane carried the character
        # flow for a day; the flow moved to the cheaper
        # soul_id lane below the same day, and this lane
        # stays for plain LoRA use (a job with no character
        # picked is a plain FLUX.1 [dev] still either way).
        # PAYLOAD-UNVERIFIED like the other fal image lanes
        # until a funded job proves it.
        "label": "FLUX LoRA · $$", "provider": "fal",
        "endpoint": "fal-ai/flux-lora",
        "raw_cents": {"1024x1024": 7.0, "1024x768": 3.5,
                      "768x1024": 3.5},
    },
    "soul_id": {
        # Soul ID stills (2026-12-18): WaveSpeed's FLUX.1
        # [dev] with LoRAs endpoint (wavespeed-ai/flux-dev-lora),
        # the inference half of the WaveSpeed character
        # trainer. The trainer's output (a .safetensors
        # weights file URL) is exactly this endpoint's loras
        # input, one entry of {path, scale}. WaveSpeed bills
        # a flat $0.015 per image at any size (its model
        # page, read 2026-12-18), so every size on the lane
        # carries the same raw figure; customers pay it at
        # the standard frontier minimum markup ($0.0188).
        # A job that picks a trained character sends that
        # character's weights; a job with no character
        # picked is a plain FLUX.1 [dev] still.
        # PAYLOAD-UNVERIFIED like the other WaveSpeed paths
        # until a funded job proves it.
        "label": "Soul ID · $", "provider": "wavespeed",
        "endpoint": "wavespeed-ai/flux-dev-lora",
        "raw_cents": {"1024x1024": 1.5, "1024x768": 1.5,
                      "768x1024": 1.5},
    },
    "soul2": {
        # Soul 2.0 (wired 2026-11-28, Jack's order): Higgsfield's
        # own photoreal-people image model, on Higgsfield's direct
        # API -- the only route that carries it (fal, Kie,
        # FrameHush, UnificAlly, BeatAPI and CometAPI were all
        # checked in the 2026-11-28 route audit and none list it).
        # Higgsfield's published API rates (its own model pages,
        # read 2026-11-28): $0.0032 per image at 720p and $0.0057
        # at 1080p, pay as you go from a prepaid USD balance, no
        # subscription. Jack granted a one-off exception to the
        # no-expiring-credits rule for this provider: its balance
        # expires 12 months after each top-up. The lane rides the
        # existing Higgsfield client shape (the magi2_higgsfield
        # video spare): Authorization "Key KEY_ID:KEY_SECRET" from
        # HIGGSFIELD_API_KEY, submit returns a request_id and a
        # status_url, a completed poll carries the images list.
        # At these rates the customer charge rounds to 1 cent at
        # both tiers through the shared round-up path; that is
        # the recorded reality of whole-cent pricing, not a
        # pricing choice. Soul ID character training for this
        # lane (upstream: POST /v1/custom-references, $2.50 per
        # reference on the API list) is wired (2026-12-22,
        # Jack's call): a character trains for Soul 2 at
        # exactly that $2.50, charged to the customer per
        # character (see SOUL2_TRAIN_* in this file).
        # PAYLOAD-UNVERIFIED until a funded key proves the
        # submit, like the lanes before it.
        "label": "Soul 2.0 · $", "provider": "higgsfield",
        "endpoint": "higgsfield-ai/soul/v2/standard",
        "raw_cents": {"720p": 0.32, "1080p": 0.57},
    },
    "seedream55_unc": {
        "label": "Seedream 5.5 · $$", "provider": "wiro",
        "uncensored": True,
        "endpoint": "bytedance/seedream-5-5-uncensored",
        # Wiro's own model page (read 2026-11-17) sells three
        # resolutions: 1k $0.028, 1.5k $0.028, 2k $0.043. Only 2K
        # was wired before, and at the 1K price; corrected here.
        # Wiro's +25% rise took effect 2026-12-23 17:00 UTC
        # (model-changes page re-read that day, Recent Price
        # Changes): 1k/1.5k $0.035, 2k $0.05375 per run.
        "raw_cents": {"1K": 3.5, "1.5K": 3.5, "2K": 5.375},
    },
    "seedream5pro_unc": {
        "label": "Seedream 5.0 Pro · $$",
        "provider": "spicyapi",
        "uncensored": True,
        "endpoint": "bytedance/seedream-5.0-pro/text-to-image",
        # SpicyAPI's own model page (read 2026-11-17): 1k $0.036,
        # 1.5k $0.040, 2k $0.072. The 1.5k tier was not wired.
        "raw_cents": {"1K": 3.6, "1.5K": 4.0, "2K": 7.2},
    },
    "zimage_unc": {
        "label": "Z-Image · $", "provider": "spicyapi",
        "uncensored": True,
        "endpoint": "alibaba/z-image-spicy/text-to-image",
        # SpicyAPI's own model page (read 2026-11-17): no
        # resolution tiers at all; width and height are set
        # independently, 256-1536 px each, at one flat $0.01235
        # per image. The picker offers four pixel sizes, all at
        # the flat raw price; the submit sends width/height.
        # Variant verdict (2026-11-17): this endpoint IS the
        # base "Z-Image Spicy" from Jack's screenshots, not the
        # Pro; the wired price matches its published $0.01235.
        # Shape pass (2026-11-19): true 16:9 and 9:16 sizes
        # join the list, inside the same 256-1536 px range at
        # the same flat price (width and height move nothing).
        "raw_cents": {"1024x1024": 1.235, "1024x1536": 1.235,
                      "1536x1024": 1.235, "1536x1536": 1.235,
                      "1536x864": 1.235, "864x1536": 1.235},
    },
    "zimage_pro_unc": {
        "label": "Z-Image Pro · $", "provider": "spicyapi",
        "uncensored": True,
        "endpoint": "alibaba/z-image-spicy-pro/text-to-image",
        # SpicyAPI's own model page (read 2026-11-17): the Pro
        # tier of the Z-Image line. Same shape as the base tier
        # (width and height set independently, no tiers) but
        # 256-2560 px each, at one flat $0.019 per image. The
        # picker offers six pixel sizes at the flat raw price;
        # the submit sends width/height on the same z-image
        # branch as the base tier.
        "raw_cents": {"1024x1024": 1.9, "1024x1536": 1.9,
                      "1536x1024": 1.9, "2048x2048": 1.9,
                      "2560x1440": 1.9, "1440x2560": 1.9},
    },
    "krea2_verite": {
        # Krea 2 Verite (2026-11-21): the Verite realism
        # LoRA (f23gg/Krea-2-NSFW-V5) on Comfy-Org's int8
        # convrot build of Krea-2-Raw, running on the house
        # Kaggle ComfyUI worker like the house image lane,
        # not on a provider API. The lane rides the shelf
        # for its picker entry, its paid gate and its per
        # image charge, then converts to the house job shape
        # at submit (see _queue_krea2_on_kaggle in app.py).
        # The raw figure is a price basis, not a provider
        # bill: it matches the Z-Image Pro uncensored lane's
        # raw, so the customer price takes the same shape
        # (raw x FRONTIER_MIN_MARKUP = 2.375c, the $ band).
        # The route's true raw cost is $0 on Kaggle's free
        # compute, and that is what the owner pays
        # (image_lane_price returns $0 for the owner on a
        # kaggle-comfy lane). The LoRA carries no license
        # statement; Jack ordered the wiring knowing that
        # (2026-11-21), and the lane never lists in the
        # public gallery. Text to image only, no edit mode.
        # The tested frame leads the sizes; all three sell
        # at the one flat raw, like the Z-Image lanes.
        "label": "Krea 2 Verite · $", "provider": "kaggle-comfy",
        "uncensored": True,
        "endpoint": "krea2-verite",
        "raw_cents": {"832x1216": 1.9, "1024x1024": 1.9,
                      "1216x832": 1.9},
    },
    "longcat": {
        # LongCat-Image (2026-11-26, Jack's order): Meituan's
        # 6B text to image model (Apache 2.0), notably strong
        # at rendering text inside images, running on the
        # house Kaggle ComfyUI worker like the Krea lane
        # above, not on a provider API. The lane rides the
        # shelf for its picker entry, its paid gate and its
        # per image charge, then converts to the house job
        # shape at submit (see _queue_longcat_on_kaggle in
        # app.py). The raw figure is a price basis, not a
        # provider bill: it matches the Krea lane's raw, so
        # the customer price takes the same shape (raw x
        # FRONTIER_MIN_MARKUP = 2.375c, the $ band). The
        # route's true raw cost is $0 on Kaggle's free
        # compute, and that is what the owner pays
        # (image_lane_price returns $0 for the owner on a
        # kaggle-comfy lane). A clean lane: no uncensored
        # flag, so the regular gallery and input rules apply.
        # Text to image only, no edit mode. All three sizes
        # sell at the one flat raw, like the Krea lane.
        "label": "LongCat-Image · $", "provider": "kaggle-comfy",
        "endpoint": "longcat-image",
        "raw_cents": {"1024x1024": 1.9, "832x1216": 1.9,
                      "1216x832": 1.9},
    },
    "qwen_edit_unc": {
        "label": "Qwen Image Edit · $$$",
        "provider": "spicyapi",
        "uncensored": True,
        "endpoint": "alibaba/qwen-image-spicy-edit/edit",
        # SpicyAPI's own model page (read 2026-11-17): an EDIT
        # model, not text-to-image. One source image (image_url)
        # plus one plain-English edit instruction, $0.038 flat
        # per edit. The endpoint declares no size fields at
        # all; the output keeps the source image's size, so the
        # only size sold is "match" and the picker says so.
        "edit": True,
        "raw_cents": {"match": 3.8},
    },
    # The free image lanes (2026-11-20): Cloudflare Workers
    # AI, raw cost $0 inside the account's free daily neuron
    # allowance (10,000 neurons, resetting 00:00 UTC), so both
    # lanes honestly sit in the picker's Free Models group.
    # Cloudflare's own neuron rates (pricing page read
    # 2026-11-20): FLUX.2 Klein 4B meters 26.05 neurons per
    # output 512x512 tile (a 1024x1024 image is 4 tiles,
    # 104.2 neurons, about 95 images a day); FLUX.1 Schnell
    # meters 4.80 per tile plus 9.60 per step per tile (172.8
    # neurons at the 4 steps the lane runs, about 57 a day).
    # Both models are Apache 2.0 and Cloudflare's terms give
    # the customer all IP rights in outputs with no training
    # on inputs. The account is on Workers PAID, where usage
    # past the free allowance would bill at $0.011 per 1,000
    # neurons, so the platform tracks the day's neurons
    # itself and stops this route before the allowance is
    # spent (see _cf_neuron_* in app.py): the cap, not the
    # plan, is what keeps the route at $0. API shapes probed
    # live 2026-11-20: Klein takes a multipart form (prompt,
    # width, height, optional edit image) and answers JSON
    # with a base64 JPEG; Schnell takes JSON {prompt, steps}
    # only and always answers a 1024x1024 JPEG.
    "flux2_klein4b": {
        "label": "FLUX.2 Klein 4B", "provider": "cloudflare",
        "endpoint": "@cf/black-forest-labs/flux-2-klein-4b",
        "free": True, "picker_order": 1,
        "raw_cents": {"1024x1024": 0.0, "1024x768": 0.0,
                      "768x1024": 0.0},
    },
    "flux1_schnell": {
        "label": "FLUX.1 Schnell", "provider": "cloudflare",
        "endpoint": "@cf/black-forest-labs/flux-1-schnell",
        "free": True, "picker_order": 2,
        # Schnell's API takes no size: every image is
        # 1024x1024, so that is the only size sold.
        "raw_cents": {"1024x1024": 0.0},
    },
    # The stock photo lane (Jack, 2026-11-20): not a
    # generation model at all. The picker entry returns a
    # real stock photo matching the description, delivered
    # through the same image path as a generated image.
    # Three free stock sources stand behind the one entry,
    # searched in order: Pexels (25,000 requests a month on
    # the key the shorts lane already rides), then Unsplash
    # and Pixabay once their keys are stored
    # (UNSPLASH_ACCESS_KEY, PIXABAY_API_KEY); a source with
    # no key yet is skipped silently. Stock costs the
    # platform nothing inside the sources' free quotas, so
    # the lane sits in Free Models honestly at raw cost $0.
    # It sells one size because a found photo arrives at
    # the size the source serves, not a size the platform
    # picks. The create flow searches before any job
    # exists, so a description with no match fails clean
    # there, no job, no count, no charge (see create_image
    # in app.py).
    "stock": {
        "label": "Stock image", "provider": "pexels",
        "endpoint": "search",
        "free": True, "picker_order": 3,
        "raw_cents": {"large": 0.0},
    },
    # The OVHcloud free image lane (2026-11-20): SDXL on
    # OVHcloud AI Endpoints, priced at 0 EUR in OVHcloud's
    # own catalog with no credit pool behind it, so the
    # lane sits in Free Models honestly at raw cost $0.
    # The route is rate limited, not metered: 2 requests a
    # minute anonymously, 400 a minute with a project key
    # (OVH_AI_API_KEY, sent as the Bearer token the moment
    # one is stored). The platform enforces the pace itself
    # and fails clean past it, never spilling to a paid
    # route (see _ovh_rate_* in app.py). The endpoint
    # answers a 1024x1024 PNG to a prompt and an optional
    # negative prompt (probed live 2026-11-20, anonymous,
    # HTTP 200), so 1024x1024 is the one size sold. The
    # model's license is OpenRAIL++ (commercial use
    # allowed). OVHcloud lists the model as retiring on
    # Feb 10, 2027.
    "sdxl_ovh": {
        "label": "SDXL", "provider": "ovhcloud",
        "endpoint": "https://stable-diffusion-xl.endpoints.kepler.ai.cloud.ovh.net/api/text2image",
        "free": True, "picker_order": 4,
        "raw_cents": {"1024x1024": 0.0},
    },
    # --- VidLab image lanes (2026-11-23, Jack's order: the
    # models Moonfactory does not have yet, wired via VidLab
    # as the cheap route). Every price is VidLab's own catalog
    # figure (GET /v1/models, read 2026-11-23); the endpoint
    # is the VidLab model id the submit sends. Customer price
    # is raw x FRONTIER_MIN_MARKUP via image_lane_price, the
    # owner pays raw. Lanes whose maker publishes no
    # resolution tiers sell one flat size keyed "square" (the
    # model's aspect ratios ride IMAGE_ASPECTS below).
    "ugc_image1": {
        "label": "VidLab UGC Image 1 · $$$$", "provider": "vidlab",
        "endpoint": "ugc-image-1",
        # VidLab's own UGC image model: $0.09 flat per image.
        "raw_cents": {"square": 9.0},
    },
    "nano_banana": {
        "label": "Nano Banana · $", "provider": "beatapi",
        "endpoint": "nano-banana",
        # Rerouted to BeatAPI (route audit follow-up,
        # 2026-11-27): BeatAPI's offers price the original
        # Nano Banana at $0.015 flat per image, half VidLab's
        # $0.03 (recorded in DISPLACED_IMAGE_RATES_CENTS below
        # as nano_banana_vidlab; the VidLab submit branch
        # stays wired as the flip back). The customer price
        # follows the cost down (the owner's ruling,
        # 2026-11-27: image prices follow cost).
        "raw_cents": {"square": 1.5},
    },
    "nano_banana2_lite": {
        "label": "Nano Banana 2 Lite · $", "provider": "vidlab",
        "endpoint": "nano-banana-2-lite",
        "raw_cents": {"1K": 2.0},
    },
    "seedream55": {
        # The moderated Seedream 5.5 (the uncensored build
        # above stays on Wiro), rerouted to BeatAPI (route
        # audit follow-up, 2026-11-27): BeatAPI's offers
        # price it at $0.014 at 1k and 1.5k and $0.024 at 2k,
        # under VidLab's $0.016 / $0.016 / $0.028 (recorded
        # in DISPLACED_IMAGE_RATES_CENTS below as
        # seedream55_vidlab; the VidLab submit branch stays
        # wired as the flip back) and Wiro's $0.028 / $0.028
        # / $0.043 for the same tiers. The customer price
        # follows the cost down (the owner's ruling,
        # 2026-11-27: image prices follow cost).
        "label": "Seedream 5.5 · $", "provider": "beatapi",
        "endpoint": "seedream-5.5",
        "raw_cents": {"1K": 1.49, "1.5K": 1.49, "2K": 2.64},
    },
    "minimax_h3_image": {
        # MiniMax H3 Image via WaveSpeed (YouArt gap fill,
        # 2026-12-18): WaveSpeed's own H3 image announcement
        # (read 2026-12-18) prices its text-to-image endpoint
        # flat per image, $0.02 at 1K and $0.06 at 2K, under
        # YouArt's $0.06 flat at an unstated tier and under
        # MiniMax's own token-derived 4K figure. Kie's
        # lower figures appear only in third-party roundups,
        # never on a Kie page, so they do not govern. The
        # edit endpoint is its own lane below because
        # WaveSpeed prices it higher.
        "label": "MiniMax H3 Image · $", "provider": "wavespeed",
        "endpoint": "wavespeed-ai/minimax-h3/text-to-image",
        "raw_cents": {"1K": 2.0, "2K": 6.0},
    },
    "minimax_h3_edit": {
        # MiniMax H3 Image Edit via WaveSpeed (same
        # announcement): the image-edit endpoint takes up to
        # 9 reference images and prices flat per image,
        # $0.03 at 1K and $0.09 at 2K.
        "label": "MiniMax H3 Image Edit · $",
        "provider": "wavespeed",
        "endpoint": "wavespeed-ai/minimax-h3/image-edit",
        "raw_cents": {"1K": 3.0, "2K": 9.0},
    },
    "seedream5pro": {
        # The moderated Seedream 5.0 Pro (uncensored build
        # stays on SpicyAPI): $0.04 flat across 1k / 1.5k /
        # 2k on VidLab.
        "label": "Seedream 5.0 Pro · $$$", "provider": "vidlab",
        "endpoint": "seedream-5.0-pro",
        "raw_cents": {"1K": 4.0, "1.5K": 4.0, "2K": 4.0},
    },
    "seedream50_lite": {
        "label": "Seedream 5.0 Lite · $$$", "provider": "vidlab",
        "endpoint": "seedream-5.0-lite",
        # Current route table, 2026-12-15. 2K, 3K and 4K
        # are each $0.03 for one image.
        "raw_cents": {"2K": 3.0, "3K": 3.0, "4K": 3.0},
    },
    "seedream50_flash": {
        # Rerouted to UnificAlly (2026-11-27 catalog audit):
        # flat $0.0162 at every resolution and its docs
        # state reference images are not charged, against
        # VidLab's $0.02 square; re-keyed to its 1K/1.5K/2K
        # tiers.
        "label": "Seedream 5.0 Flash · $",
        "provider": "unifically",
        "endpoint": "bytedance/seedream-5.0-flash",
        "ua_style": "sized",
        "raw_cents": {"1K": 1.62, "1.5K": 1.62, "2K": 1.62},
    },
    "seedream45": {
        # Rerouted to UnificAlly (2026-11-27 catalog audit):
        # one flat $0.036 at its 2K/4K resolutions against
        # VidLab's $0.04 square; re-keyed to the real tiers.
        "label": "Seedream 4.5 · $$", "provider": "unifically",
        "endpoint": "bytedance/seedream-4.5",
        "ua_style": "sized",
        "raw_cents": {"2K": 3.6, "4K": 3.6},
    },
    "seedream40": {
        # Rerouted to UnificAlly (2026-11-27 catalog audit):
        # one flat $0.027 at its 1K/2K/4K resolutions against
        # VidLab's $0.029 square; the tiers are real choices
        # on this route, so the lane re-keys to them.
        "label": "Seedream 4.0 · $$", "provider": "unifically",
        "endpoint": "bytedance/seedream-4.0",
        "ua_style": "sized",
        "raw_cents": {"1K": 2.7, "2K": 2.7, "4K": 2.7},
    },
    "gpt_image2": {
        "label": "GPT Image 2 · $$", "provider": "toapis",
        "endpoint": "gpt-image-2",
        # $0.015 per image at every tier on ToAPIs
        # (cheapest-anywhere pass, 2026-12-18; ToAPIs' own
        # published flat rate). The displaced VidLab rate
        # was $0.03 per image at every tier.
        "raw_cents": {"1K": 1.5, "2K": 1.5, "4K": 1.5},
    },
    # GPT Image 1 was REMOVED from the shelf 2026-11-25
    # (Jack's order): OpenAI shut the model down on
    # 2026-10-23, so the lane could only ever fail. A dead
    # lane is not left listed for customers to pick. Old job
    # records still carry image_model "gpt_image1"; every
    # read path resolves lanes with .get, so they render in
    # libraries and history exactly as before. The frontier
    # sweep must never re-wire it (maker-shutdown model;
    # ledger row records the removal).
    "gpt_image25_flare": {
        "label": "GPT Image 2.5 Flare · $", "provider": "vidlab",
        "endpoint": "gpt-image-2.5-flare",
        "raw_cents": {"1K": 2.0, "2K": 2.0, "4K": 3.0},
    },
    "gpt_image25_sunburst": {
        "label": "GPT Image 2.5 Sunburst · $", "provider": "vidlab",
        "endpoint": "gpt-image-2.5-sunburst",
        "raw_cents": {"1K": 2.0, "2K": 2.0, "4K": 3.0},
    },
    "flux2_pro": {
        "label": "Flux 2 Pro · $$", "provider": "vidlab",
        "endpoint": "flux-2-pro",
        # Priced per megapixel tier: $0.03 / $0.05 / $0.06 /
        # $0.08 at 1mp / 2mp / 3mp / 4mp.
        "raw_cents": {"1MP": 3.0, "2MP": 5.0, "3MP": 6.0,
                      "4MP": 8.0},
    },
    "flux2_flex": {
        "label": "Flux 2 Flex · $$$", "provider": "vidlab",
        "endpoint": "flux-2-flex",
        "raw_cents": {"1MP": 5.0, "2MP": 10.0, "3MP": 15.0,
                      "4MP": 20.0},
    },
    "flux2_max": {
        "label": "Flux 2 Max · $$$", "provider": "vidlab",
        "endpoint": "flux-2-max",
        "raw_cents": {"1MP": 7.0, "2MP": 10.0, "3MP": 13.0,
                      "4MP": 16.0},
    },
    "flux3_image": {
        "label": "Flux 3 · $$$", "provider": "spicyapi",
        "endpoint": "black-forest-labs/flux-3-image/text-to-image",
        # Rerouted to SpicyAPI (route audit follow-up,
        # 2026-11-27): its catalog prices the text-to-image
        # build per pixel variant, $0.0408 at 1024, $0.0595
        # at 1536, $0.085 at 2048 and $0.51595 at 4096,
        # under VidLab's $0.05 / $0.07 / $0.10 / $0.61
        # (recorded in DISPLACED_IMAGE_RATES_CENTS below as
        # flux3_image_vidlab; the VidLab submit branch stays
        # wired as the flip back). The 768-square variant
        # ($0.03485) is not sold, as before. The customer
        # price follows the cost down (the owner's ruling,
        # 2026-11-27: image prices follow cost).
        "raw_cents": {"1K": 4.08, "1.5K": 5.95, "2K": 8.5,
                      "4K": 51.6},
    },
    "flux31_image": {
        # FLUX 3.1 Image (frontier sweep, 2026-12-04):
        # Black Forest Labs released FLUX 3.1 Image on
        # 2026-12-03, the successor to the Flux 3 lane above,
        # in two modes with the same features: quality and
        # fast. fal is the cheapest verified route: fal's own
        # model pages (read 2026-12-04) price both modes at
        # exactly BFL's list figures, $0.03 / $0.06 / $0.28
        # per image at 1K / 2K / 4K for quality and $0.015 /
        # $0.04 / $0.11 for fast, and Moonfactory already
        # holds the fal key. Prices are the LIST figures:
        # BFL's launch promotion (50% off to 2026-12-17,
        # 25% off to 2026-12-31) is temporary, so the lane
        # prices on list and the promotion only widens the
        # margin while it lasts. fal splits the modes into
        # separate endpoints with no mode field; size rides
        # its resolution enum ("1k" / "2k" / "4k") and the
        # shaped sizes ride aspect_ratio, both sent by the
        # fal branch under the fal_resolution flag (fal's
        # schema for this model has no image_size and no
        # num_images field). Text to image only: the edit
        # endpoints exist on fal but this platform's fal
        # branch carries no image inputs, the same posture
        # as the other fal image lanes. PAYLOAD-UNVERIFIED
        # like every fal image lane until a real job proves
        # it; no proof job ran (MODAL SPEND: NONE
        # AUTHORIZED).
        "label": "Flux 3.1 · $$", "provider": "fal",
        "endpoint": "blackforestlabs/flux-3.1/text-to-image",
        "fal_resolution": True,
        "raw_cents": {"1K": 3.0, "2K": 6.0, "4K": 28.0},
    },
    "flux31_image_fast": {
        # FLUX 3.1 Image Fast (frontier sweep, 2026-12-04):
        # the fast mode of the same 2026-12-03 Black Forest
        # Labs release, carried as its own lane beside the
        # quality lane above, the MAI Image 2.7 / Flash
        # pattern. Same fal route and the same reasoning:
        # fal's own pages price it at BFL's list figures,
        # $0.015 / $0.04 / $0.11 per image at 1K / 2K / 4K.
        "label": "Flux 3.1 Fast · $", "provider": "fal",
        "endpoint": "blackforestlabs/flux-3.1/fast/text-to-image",
        "fal_resolution": True,
        "raw_cents": {"1K": 1.5, "2K": 4.0, "4K": 11.0},
    },
    "flux3_klein": {
        # Rerouted to UnificAlly (2026-11-27 catalog audit):
        # priced on its published WITH-REFERENCE cells (the
        # dearest sold mode; text-to-image cells are lower),
        # re-keyed to the route's megapixel tiers.
        "label": "Flux 3 Klein · $", "provider": "unifically",
        "endpoint": "black-forest-labs/flux-3-image-klein",
        "ua_style": "mp",
        "references": True,
        "raw_cents": {"0.6MP": 0.72, "1MP": 0.81, "2MP": 0.99,
                      "4MP": 1.34},
    },
    "flux_kontext_pro": {
        "label": "Flux Kontext Pro · $$$", "provider": "kie",
        "endpoint": "flux-kontext-pro",
        # $0.025 per image on Kie (cheapest-anywhere pass,
        # 2026-12-18; Kie's own flux-kontext-pro rate). The
        # displaced VidLab rate was $0.04 per image.
        "raw_cents": {"square": 2.5},
    },
    "midjourney_v7": {
        # Midjourney V7 prices by speed mode, not size: relax
        # $0.06, fast $0.07, turbo $0.13. The size keys are
        # the mode values the submit sends as its quality.
        "label": "Midjourney V7 · $$$", "provider": "vidlab",
        "endpoint": "midjourney-v7",
        "raw_cents": {"relax": 6.0, "fast": 7.0, "turbo": 13.0},
    },
    "midjourney_v82": {
        # Midjourney V8.2 via CometAPI (frontier pass,
        # 2026-11-27): Midjourney's current default version
        # (since 2026-07-24) had no lane here; the only
        # Midjourney lane was V7 on VidLab above. Midjourney
        # sells no API of its own, Kie removed Midjourney in
        # 2025 and fal never carried it; CometAPI relays it
        # (POST /mj/submit/imagine, the version riding the
        # prompt as its native --v flag, the bot and speed
        # mode carried on the lane and size key) and the
        # platform already holds a CometAPI key for the Wan
        # 3.0 Prime lane. CometAPI prices the imagine
        # operation by speed mode, not by version: its live
        # catalog (read 2026-11-27) lists mj_fast_imagine
        # at $0.105 per task and mj_turbo_imagine at
        # $0.315, each with the 0.8 pricing ratio its
        # storefront applies, rendering $0.084 / $0.252
        # payable per task; the rendered figures are the
        # raw cost on every CometAPI version lane (V8.2,
        # V8.1, V6.1, Niji 7 below). No relax imagine model
        # exists in CometAPI's catalog, so relax does not
        # sell on these lanes. One imagine task returns one
        # 2x2 grid image, the same deliverable as the VidLab
        # V7 lane. PAYLOAD-UNVERIFIED until a funded job
        # proves the submit; no proof job ran under the
        # Modal spend gate.
        "label": "Midjourney V8.2 · $$$$",
        "provider": "cometapi",
        "endpoint": "mj/submit/imagine",
        "mj_bot": "MID_JOURNEY", "mj_version": "--v 8.2",
        "raw_cents": {"fast": 8.4, "turbo": 25.2},
    },
    "midjourney_v81": {
        # Midjourney V8.1 via CometAPI (frontier pass,
        # 2026-11-27): the prior version of the current
        # line (default 2026-06-10 to 2026-07-23), carried
        # as its own lane beside V8.2 on the same relay and
        # the same per mode figures as the V8.2 lane above.
        "label": "Midjourney V8.1 · $$$$",
        "provider": "cometapi",
        "endpoint": "mj/submit/imagine",
        "mj_bot": "MID_JOURNEY", "mj_version": "--v 8.1",
        "raw_cents": {"fast": 8.4, "turbo": 25.2},
    },
    "midjourney_v61": {
        # Midjourney V6.1 via CometAPI (frontier pass,
        # 2026-11-27): the legacy version CometAPI's own
        # imagine documentation uses as its worked example
        # (--v 6.1), carried as its own lane on the same
        # relay and the same per mode figures as above.
        "label": "Midjourney V6.1 · $$$$",
        "provider": "cometapi",
        "endpoint": "mj/submit/imagine",
        "mj_bot": "MID_JOURNEY", "mj_version": "--v 6.1",
        "raw_cents": {"fast": 8.4, "turbo": 25.2},
    },
    "midjourney_niji7": {
        # Niji 7 via CometAPI (frontier pass, 2026-11-27):
        # the current Niji anime line (January 2026),
        # carried as its own lane on the same relay: the
        # NIJI_JOURNEY bot with its --niji 7 flag, at the
        # same per mode figures as the Midjourney lanes
        # above. Niji 8 is carried as its own lane below.
        "label": "Niji 7 · $$$$", "provider": "cometapi",
        "endpoint": "mj/submit/imagine",
        "mj_bot": "NIJI_JOURNEY", "mj_version": "--niji 7",
        "raw_cents": {"fast": 8.4, "turbo": 25.2},
    },
    "midjourney_niji8": {
        # Niji 8 via CometAPI (frontier sweep, 2026-11-29):
        # Midjourney and Spellbrush launched Niji V8 on
        # 2026-11-24; the 2026-11-27 pass left it unwired
        # because no API route existed then. Midjourney
        # still sells no API of its own. The one provider
        # that has documented Niji 8 support end to end,
        # Legnext (its Niji 8 page, probed against the live
        # upstream 2026-11-25), is out under the money
        # rules: its Terms of Service (section 5, read
        # 2026-11-29) expire purchased credits 12 months
        # after issue. The wired route is the same CometAPI
        # imagine relay as the Niji 7 lane above: the
        # NIJI_JOURNEY bot with the model's native --niji 8
        # flag riding the prompt, at CometAPI's rendered
        # fast figure ($0.084 per task, the catalog read of
        # 2026-11-27; the relay prices by speed mode, not
        # by version). FAST ONLY: Niji 8 has no turbo mode
        # yet (Legnext's probed parameter reference rejects
        # --turbo, --draft and --hd on Niji 8 before
        # submission), so no turbo size sells here, unlike
        # the other CometAPI lanes. One imagine task
        # returns one 2x2 grid image, the same deliverable
        # as the other Midjourney lanes. PAYLOAD-UNVERIFIED
        # until a funded job proves the submit; no proof
        # job ran under the Modal spend gate.
        "label": "Niji 8 · $$$$", "provider": "cometapi",
        "endpoint": "mj/submit/imagine",
        "mj_bot": "NIJI_JOURNEY", "mj_version": "--niji 8",
        "raw_cents": {"fast": 8.4},
    },
    "qwen_image20": {
        "label": "Qwen Image 2.0 · $$", "provider": "vidlab",
        "endpoint": "qwen-image-2.0",
        "raw_cents": {"square": 3.0},
    },
    "qwen_image20_pro": {
        # Rerouted to UnificAlly (2026-11-27 catalog audit):
        # its single published flat rate $0.0675 against
        # VidLab's $0.07 (the 2.0 family's docs carry no
        # per-input billing note, unlike the 3.0 family's).
        "label": "Qwen Image 2.0 Pro · $$$",
        "provider": "unifically",
        "endpoint": "alibaba/qwen-image-2.0-pro",
        "ua_style": "flat",
        "raw_cents": {"square": 6.75},
    },
    "qwen_image30": {
        "label": "Qwen Image 3.0 · $$", "provider": "vidlab",
        "endpoint": "qwen-image-3.0",
        "raw_cents": {"1K": 3.0, "2K": 3.0},
    },
    "qwen_image30_pro": {
        "label": "Qwen Image 3.0 Pro · $$$", "provider": "vidlab",
        "endpoint": "qwen-image-3.0-pro",
        "raw_cents": {"1K": 4.0, "2K": 8.0},
    },
    "qwen_image35": {
        # Qwen Image 3.5 (frontier auto-wire, 2026-12-30):
        # Alibaba released Qwen Image 3.5 on 2026-12-30, a
        # single model for text to image, image to image and
        # multi-turn editing: up to 10 reference images,
        # native RGBA transparent backgrounds, output up to
        # 4.2 megapixels with aspect ratios from 1:8 to 8:1.
        # fal carries it day one and is the route wired
        # here (Moonfactory already holds the fal key; the
        # maker's own QwenCloud route would need a new
        # Alibaba account and key). fal splits the model
        # into two endpoints with identical output pricing:
        # alibaba/qwen-image-3.5/text-to-image and
        # alibaba/qwen-image-3.5/edit. fal's own API docs
        # for both endpoints (read 2026-12-30) price output
        # at $0.012 per image at 1K and $0.024 at 2K; the
        # edit endpoint adds $0.008 per input image, which
        # rides IMAGE_REFERENCE_SURCHARGE_CENTS below at
        # 0.8c per picture. One lane sells both: a plain
        # job posts to the text endpoint, a job carrying
        # reference pictures posts to the edit endpoint
        # with the pictures as image_urls (the fal branch
        # switches on the lane's fal_edit_endpoint). fal's
        # schema takes the size as explicit dimensions, so
        # the fal branch sends the tier's pixel dimensions
        # under the fal_image_size flag: the tier's long
        # side (1024 at 1K, 2048 at 2K) with the picked
        # ratio's short side, inside the schema's
        # 512x512 to 2048x2048 total-pixel bounds. The
        # prompt cap is fal's documented 5,000 characters.
        # PAYLOAD-UNVERIFIED like every fal image lane
        # until a funded job proves the submit; no proof
        # job ran (MODAL SPEND: NONE AUTHORIZED).
        "label": "Qwen Image 3.5 · $", "provider": "fal",
        "endpoint": "alibaba/qwen-image-3.5/text-to-image",
        "fal_edit_endpoint": "alibaba/qwen-image-3.5/edit",
        "fal_image_size": True,
        "references": True,
        "raw_cents": {"1K": 1.2, "2K": 2.4},
    },
    "wan27_image": {
        "label": "Wan 2.7 Image · $$", "provider": "vidlab",
        "endpoint": "wan-2.7-image",
        "raw_cents": {"square": 3.0},
    },
    "wan27_image_pro": {
        "label": "Wan 2.7 Image Pro · $$$", "provider": "vidlab",
        "endpoint": "wan-2.7-image-pro",
        "raw_cents": {"square": 7.0},
    },
    "mai_image26": {
        # Flipped back to VidLab (2026-12-18, all-providers
        # logged-in sweep): SpicyAPI disabled this model in
        # our account and its account prices moved UP to
        # $0.065, so the SpicyAPI route wired 2026-11-27 is
        # dead. VidLab's own model page (docs.vidlab.ai/
        # models/mai-image-2.6, read 2026-12-18) prices the
        # model at $0.04 per image at 1k and $0.09 at 2k,
        # billed per image only when it succeeds. The size
        # keys remap from the SpicyAPI route's exact pixel
        # sizes to VidLab's resolution tiers: the bare tier
        # is the 1:1 shape and IMAGE_ASPECTS below adds the
        # model's six other documented ratios (16:9, 9:16,
        # 4:3, 3:4, 3:2, 2:3) at the same tier price. The
        # displaced SpicyAPI rates sit in
        # DISPLACED_IMAGE_RATES_CENTS below as
        # mai_image26_spicyapi. The customer price follows
        # the true cost (the owner's ruling, 2026-11-27:
        # image prices follow cost).
        "label": "MAI Image 2.6 · $$$", "provider": "vidlab",
        "endpoint": "mai-image-2.6",
        "raw_cents": {"1K": 4.0, "2K": 9.0},
    },
    "mai_image26_flash": {
        # Flipped back to VidLab (2026-12-18, all-providers
        # logged-in sweep): SpicyAPI disabled this model in
        # our account and its account prices moved UP to
        # $0.0195, so the SpicyAPI route wired 2026-11-27 is
        # dead. VidLab's own model page (docs.vidlab.ai/
        # models/mai-image-2.6-flash, read 2026-12-18)
        # prices the model at $0.02 per image at 1k and
        # $0.05 at 2k, billed per image only when it
        # succeeds. The size keys remap to VidLab's tiers
        # exactly as on the flagship lane above; the
        # displaced SpicyAPI rates sit in
        # DISPLACED_IMAGE_RATES_CENTS below as
        # mai_image26_flash_spicyapi.
        "label": "MAI Image 2.6 Flash · $",
        "provider": "vidlab",
        "endpoint": "mai-image-2.6-flash",
        "raw_cents": {"1K": 2.0, "2K": 5.0},
    },
    "mai_image27": {
        # MAI Image 2.7 (frontier sweep, 2026-11-27): Microsoft's
        # successor to the 2.6 pair above, released 2026-11-17 and
        # carried here as its own lane the moment a wired supplier
        # listed it. fal is the cheapest verified route: fal's own
        # token card ($34 per million output image tokens; a
        # 1024x1024 image measures 1,024 tokens, $0.034816) and
        # LiteLLM's fal price read ($0.0349 per image, checked
        # 2026-11-27) agree, and both sit far under SpicyAPI's
        # $0.084 at 1K. fal bills per token, so like the GPT Image
        # 2.6 fal lanes the only size sold is the measured
        # 1024x1024 until a funded pass measures the real charge
        # at other sizes. PAYLOAD-UNVERIFIED like every fal image
        # lane until a real job proves it; no proof job ran under
        # the Modal spend gate.
        "label": "MAI Image 2.7 · $$", "provider": "fal",
        "endpoint": "microsoft/mai-image-2.7/text-to-image",
        "raw_cents": {"1024x1024": 3.49},
    },
    "mai_image27_flash": {
        # MAI Image 2.7 Flash (frontier sweep, 2026-11-27): the
        # speed tier of the same 2026-11-17 Microsoft release,
        # carried as its own lane beside the flagship. Same fal
        # route and same reasoning: fal's token card ($10 per
        # million output image tokens, $0.01024 at 1024x1024) and
        # LiteLLM's fal read ($0.0103 per image, checked
        # 2026-11-27) agree, under SpicyAPI's $0.030 at 1K. Only
        # the measured 1024x1024 size sells, as on the flagship.
        "label": "MAI Image 2.7 Flash · $", "provider": "fal",
        "endpoint": "microsoft/mai-image-2.7/flash/text-to-image",
        "raw_cents": {"1024x1024": 1.03},
    },
    "hunyuan_image35": {
        "label": "Hunyuan Image 3.5 Preview · $$",
        "provider": "vidlab",
        "endpoint": "hunyuan-image-3.5-preview",
        "raw_cents": {"1K": 3.0, "2K": 3.0, "4K": 4.0},
    },
    "grok_imagine_image": {
        # Rerouted to UnificAlly (2026-11-27 catalog audit):
        # flat $0.01 per image against VidLab's $0.02 (the
        # displaced rates sit in DISPLACED_IMAGE_RATES_CENTS).
        # The censored lane: the submit sends enable_nsfw
        # off. The customer price follows the cost down.
        "label": "Grok Imagine Image · $",
        "provider": "unifically",
        "endpoint": "xai/grok-imagine-1.0-image",
        # The route takes no resolution. The stable key names
        # its one flat output, never a fake larger tier.
        "raw_cents": {"1K": 1.0},
    },
    "grok_imagine_image20": {
        "label": "Grok Imagine Image 2.0 · $", "provider": "vidlab",
        "endpoint": "grok-imagine-image-2.0",
        "raw_cents": {"1K": 2.0, "1.5K": 2.0, "2K": 2.0},
    },
    "grok_imagine_image20_quality": {
        # Rerouted to UnificAlly (2026-11-27 catalog audit):
        # the standard channel's medium-quality cells, 1K
        # $0.03 / 2K $0.04, against VidLab's $0.05 / $0.07.
        # The submit sends quality "medium" and the tier as
        # the resolution (ua_style grok_quality).
        "label": "Grok Imagine Image 2.0 Quality · $$",
        "provider": "unifically",
        "endpoint": "xai/grok-imagine-2.0-image",
        "ua_style": "grok_quality",
        "raw_cents": {"1K": 3.0, "1.5K": 3.5, "2K": 4.0},
    },
    "grok_imagine15_edit": {
        # Up to four input pictures at $0.02 flat, follow the
        # first picture or one documented shape (2026-12-15).
        "label": "Grok Imagine 1.5 Edit · $", "provider": "vidlab",
        "endpoint": "grok-imagine-1.5-edit",
        "references": True, "references_required": True,
        "raw_cents": {"match": 2.0},
    },
    "grok_imagine_unc": {
        # Grok Imagine Image on the maker's less-restrictive
        # channel via UnificAlly (2026-11-27 provider-scan
        # pass): the supplier's own parameter table for
        # xai/grok-imagine-1.0-image documents enable_nsfw
        # ("Allow NSFW content generation") beside the
        # nsfw_check toggle, and its Grok Imagine pricing
        # guide states that setting enable_nsfw moves the
        # request to a separate generation channel. The lane
        # sends enable_nsfw on every job and carries the
        # uncensored flag (the Uncensored picker group and
        # the 18+ gate read it), under the plain model name
        # like every uncensored lane. Flat $0.01 per image
        # (the supplier's published rate, read 2026-11-27);
        # the channel takes no resolution choice, so the
        # single 1K tier sells, shaped by the aspect ratios
        # the model documents (IMAGE_ASPECTS below).
        # UnificAlly is prepaid balance, no subscription,
        # and the balance never expires (its own FAQ).
        "label": "Grok Imagine Image · $", "provider": "unifically",
        "endpoint": "xai/grok-imagine-1.0-image",
        "uncensored": True,
        "raw_cents": {"1K": 1.0},
    },
    "grok_imagine20_unc": {
        # Grok Imagine Image 2.0, spicy (2026-11-27, Jack's
        # order): the same UnificAlly route with enable_nsfw on
        # every job, which switches the request to the model's
        # grok.com channel: NSFW allowed, rendered at low
        # quality / 1k in one of eight ratios (1:1, 2:3, 3:2,
        # 4:3, 9:16, 16:9, 21:9, 5:2). UnificAlly publishes no
        # per-image price for the NSFW channel itself; its
        # model page states the NSFW channel renders "at the
        # low 1k tier", so the provider cost basis is the
        # cheapest documented 2.0 cell, low x 1k = $0.02 per
        # image (2.0 raw cents). Owner pays that cost; the
        # customer price follows the shared x1.25 round-up.
        # The lane sends no quality or resolution fields (the
        # channel rejects them with a 422) and no reference
        # images (text-to-image only, like the 1.0 spicy lane).
        "label": "Grok Imagine Image 2.0 · $",
        "provider": "unifically",
        "endpoint": "xai/grok-imagine-2.0-image",
        "uncensored": True,
        "raw_cents": {"1K": 2.0},
    },
    # UnificAlly catalog wiring (2026-11-27): image lanes
    # the platform did not carry, each under its own name.
    "flux3_klein_base": {
        # FLUX 3 Klein's full (base) model: priced on its
        # published with-reference cells, references on.
        "label": "Flux 3 Klein Base · $$",
        "provider": "unifically",
        "endpoint": "black-forest-labs/flux-3-image-klein-base",
        "ua_style": "mp",
        "references": True,
        "raw_cents": {"0.6MP": 1.34, "1MP": 1.88,
                      "2MP": 4.02, "4MP": 5.90},
    },
    "flux2_klein9b": {
        # FLUX.2 Klein 9B, text-to-image only in this
        # surface: UnificAlly adds an unquantified
        # per-reference charge on its FLUX.2 routes, so
        # reference jobs are not sold on it.
        "label": "Flux 2 Klein 9B · $", "provider": "unifically",
        "endpoint": "black-forest-labs/flux.2-klein-9b",
        "ua_style": "mp",
        "raw_cents": {"0.6MP": 1.2, "1MP": 1.2, "2MP": 1.36,
                      "4MP": 1.52},
    },
    "kling21_image": {
        # Kling 2.1 Image (2026-11-27): UnificAlly's surface
        # for this model is reference modes only (restyle /
        # portrait / character / elements), every mode driven
        # by reference pictures, with no resolution tiers at
        # all (its docs page, read 2026-11-27), so the lane
        # carries one flat size like the other tier-less
        # lanes. The platform sells the single-picture modes
        # through its reference pictures: the first reference
        # rides as the mode's image_url in character mode
        # (subject-driven generation, the platform
        # references' own meaning), and a create with no
        # reference picture refuses (references_required).
        # Elements mode (2-4 element URLs plus optional
        # scene and style URLs) is a different input surface
        # and is not sold on this lane. Price: UnificAlly
        # publishes the model from $0.0252 per generation
        # (its pricing page and Kling hub, read 2026-11-27;
        # Kling's official image-to-image rate $0.028 less
        # the supplier's 10%), flat per image at the
        # reference-mode price.
        "label": "Kling 2.1 Image · $$",
        "provider": "unifically",
        "endpoint": "kuaishou/kling-2.1-image",
        "ua_style": "kling_refimg",
        "ua_reference_mode": "character",
        "references": True,
        "references_required": True,
        "raw_cents": {"square": 2.52},
    },
    "kling3_image": {
        "label": "Kling 3.0 Image · $$",
        "provider": "unifically",
        "endpoint": "kuaishou/kling-3.0-image",
        "ua_style": "kling_image",
        "references": True,
        "raw_cents": {"1K": 2.52, "2K": 2.52},
    },
    "kling3_omni_image": {
        "label": "Kling 3.0 Omni Image · $$",
        "provider": "unifically",
        "endpoint": "kuaishou/kling-3.0-omni-image",
        "ua_style": "kling_image",
        "references": True,
        "raw_cents": {"1K": 2.52, "2K": 2.52, "4K": 5.04},
    },
    "kling4_image": {
        # Standard one image plus the one page long modes
        # below the aspect expansion. Series and count above
        # one wait for multiple file delivery.
        "label": "Kling 4.0 Image · $$$",
        "provider": "unifically",
        "endpoint": "kuaishou/kling-4.0-image",
        "ua_style": "kling_image",
        "ua_mode": "standard",
        "raw_cents": {"2K": 5.04, "4K": 7.56, "8K": 12.6},
    },
    "kling_o1_image": {
        "label": "Kling O1 Image · $$", "provider": "unifically",
        "endpoint": "kuaishou/kling-o1-image",
        "ua_style": "kling_image",
        "references": True,
        "raw_cents": {"1K": 2.52, "2K": 2.52},
    },
    "wan26_image": {
        # Wan 2.6 Image publishes no resolution choice;
        # text-to-image plus edit/style jobs ride its
        # image_urls (1-4).
        "label": "Wan 2.6 Image · $$", "provider": "unifically",
        "endpoint": "alibaba/wan-2.6-image",
        "ua_style": "flat",
        "references": True,
        "raw_cents": {"square": 2.7},
    },
    "zimage_turbo": {
        # The standard Z-Image Turbo lane (the SpicyAPI
        # spicy variants already ride as zimage_unc /
        # zimage_pro_unc). Text-to-image only: the model
        # takes no input images, and prompt_extend stays
        # off (it would double the cost).
        "label": "Z-Image Turbo · $", "provider": "unifically",
        "endpoint": "alibaba/z-image-turbo",
        "ua_style": "flat",
        "raw_cents": {"square": 1.35},
    },
    # Catalog expansion wave 2 (2026-12-22): sixteen image
    # lanes wired from fal's captured endpoint schemas and
    # prices (audit expansion/fal capabilities harvest of
    # 2026-12-21). Every lane sits in UNPROVEN_LANES in
    # app.py: listed and quotable, real submissions disabled
    # until Jack authorizes them. Payloads
    # PAYLOAD-UNVERIFIED until a proof job runs. GPT Image 1
    # is NOT here: VidLab's captured catalog still lists it,
    # but Jack ordered that lane removed on 2026-11-25
    # because OpenAI shut the model down on 2026-10-23 (the
    # removal is pinned in check_gpt_image1_retired.py), and
    # a stale catalog listing does not revive it.
    "ideogram_v3": {
        # Ideogram V3 on fal (captured schema and price,
        # 2026-12-21): a flat $0.03 per image at any size;
        # the lane sells fal's square HD shape, sent as
        # explicit dimensions like the GPT Image lanes.
        "label": "Ideogram V3 · $$", "provider": "fal",
        "endpoint": "fal-ai/ideogram/v3",
        "raw_cents": {"1024x1024": 3.0},
    },
    "ideogram_v2": {
        # Ideogram V2 on fal: a flat $0.08 per image; the
        # schema takes an aspect_ratio and no size, so the
        # size keys are the documented ratios themselves and
        # the submit sends the pick as its aspect_ratio
        # (the fal_aspect lane flag below in app.py).
        "label": "Ideogram V2 · $$$", "provider": "fal",
        "endpoint": "fal-ai/ideogram/v2",
        "fal_aspect": True,
        "raw_cents": {"1:1": 8.0, "16:9": 8.0, "9:16": 8.0,
                      "4:3": 8.0, "3:4": 8.0, "3:2": 8.0,
                      "2:3": 8.0, "16:10": 8.0, "10:16": 8.0,
                      "3:1": 8.0, "1:3": 8.0},
    },
    "ideogram_v2a": {
        # Ideogram V2A on fal: the faster V2 line, a flat
        # $0.04 per image on the same aspect_ratio shape.
        "label": "Ideogram V2A · $$$", "provider": "fal",
        "endpoint": "fal-ai/ideogram/v2a",
        "fal_aspect": True,
        "raw_cents": {"1:1": 4.0, "16:9": 4.0, "9:16": 4.0,
                      "4:3": 4.0, "3:4": 4.0, "3:2": 4.0,
                      "2:3": 4.0, "16:10": 4.0, "10:16": 4.0,
                      "3:1": 4.0, "1:3": 4.0},
    },
    "recraft_v3": {
        # Recraft V3 on fal: a flat $0.04 per image; the
        # schema's image_size takes explicit dimensions.
        "label": "Recraft V3 · $$$", "provider": "fal",
        "endpoint": "fal-ai/recraft/v3/text-to-image",
        "raw_cents": {"1024x1024": 4.0},
    },
    "recraft_v41": {
        # Recraft V4.1 on fal: a flat $0.035 per image on
        # the same image_size shape as V3.
        "label": "Recraft V4.1 · $$", "provider": "fal",
        "endpoint": "fal-ai/recraft/v4.1/text-to-image",
        "raw_cents": {"1024x1024": 3.5},
    },
    "minimax_image01": {
        # MiniMax Image 01 on fal: a flat $0.01 per image;
        # the schema takes an aspect_ratio and no size, so
        # the size keys are its documented ratios.
        "label": "MiniMax Image 01 · $", "provider": "fal",
        "endpoint": "fal-ai/minimax/image-01",
        "fal_aspect": True,
        "raw_cents": {"1:1": 1.0, "16:9": 1.0, "9:16": 1.0,
                      "4:3": 1.0, "3:4": 1.0, "3:2": 1.0,
                      "2:3": 1.0, "21:9": 1.0},
    },
    "fibo2": {
        # Bria FIBO 2 on fal (its generate endpoint): a flat
        # $0.04 per image; the schema takes an aspect_ratio,
        # so the size keys are the documented ratios the
        # lane sells.
        "label": "FIBO 2 · $$$", "provider": "fal",
        "endpoint": "bria/fibo-2/generate",
        "fal_aspect": True,
        "raw_cents": {"1:1": 4.0, "16:9": 4.0, "9:16": 4.0,
                      "4:3": 4.0, "3:4": 4.0, "3:2": 4.0,
                      "2:3": 4.0, "21:9": 4.0},
    },
    # The per-megapixel fal lanes below sell one size,
    # 1024x1024 (1.048576 megapixels), priced at the
    # captured per-megapixel rate times the size's exact
    # megapixels: the native per-megapixel formula,
    # preserved exactly at the sold shape, and the submit
    # sends the explicit dimensions fal bills on.
    "qwen_image1": {
        # Qwen Image (the original) on fal at $0.02 per
        # megapixel (captured, 2026-12-21).
        "label": "Qwen Image · $", "provider": "fal",
        "endpoint": "fal-ai/qwen-image",
        "raw_cents": {"1024x1024": 2.0972},
    },
    "qwen_image_2512": {
        # Qwen Image 2512 on fal at $0.02 per megapixel.
        "label": "Qwen Image 2512 · $", "provider": "fal",
        "endpoint": "fal-ai/qwen-image-2512",
        "raw_cents": {"1024x1024": 2.0972},
    },
    "hidream_i1_full": {
        # HiDream I1 Full on fal at $0.05 per megapixel.
        "label": "HiDream I1 Full · $$$", "provider": "fal",
        "endpoint": "fal-ai/hidream-i1-full",
        "raw_cents": {"1024x1024": 5.2429},
    },
    "hidream_i1_fast": {
        # HiDream I1 Fast on fal at $0.01 per megapixel.
        "label": "HiDream I1 Fast · $", "provider": "fal",
        "endpoint": "fal-ai/hidream-i1-fast",
        "raw_cents": {"1024x1024": 1.0486},
    },
    "hidream_o1": {
        # HiDream O1 Image on fal at $0.01 per megapixel.
        "label": "HiDream O1 · $", "provider": "fal",
        "endpoint": "fal-ai/hidream-o1-image",
        "raw_cents": {"1024x1024": 1.0486},
    },
    "ernie_image": {
        # Baidu ERNIE Image on fal at $0.03 per megapixel.
        "label": "ERNIE Image · $$", "provider": "fal",
        "endpoint": "fal-ai/ernie-image",
        "raw_cents": {"1024x1024": 3.1457},
    },
    "ernie_image_turbo": {
        # Baidu ERNIE Image Turbo on fal at $0.01 per
        # megapixel.
        "label": "ERNIE Image Turbo · $", "provider": "fal",
        "endpoint": "fal-ai/ernie-image/turbo",
        "raw_cents": {"1024x1024": 1.0486},
    },
    "sd35_large": {
        # Stable Diffusion 3.5 Large on fal at $0.065 per
        # megapixel.
        "label": "Stable Diffusion 3.5 Large · $$$",
        "provider": "fal",
        "endpoint": "fal-ai/stable-diffusion-v35-large",
        "raw_cents": {"1024x1024": 6.8157},
    },
    "zimage_base": {
        # Z-Image Base on fal at $0.01 per megapixel (the
        # base build; the Turbo build rides its own lanes).
        "label": "Z-Image Base · $", "provider": "fal",
        "endpoint": "fal-ai/z-image/base",
        "raw_cents": {"1024x1024": 1.0486},
    },
}


# Displaced image rates (cents per image): the raw costs a
# lane carried on the route a reroute moved it off, recorded
# the way DISPLACED_RATES_CENTS_PER_SECOND records the video
# lanes' old routes. The old provider's submit branch stays
# wired in app.py, so a flip back is restoring the lane's
# provider / endpoint / raw_cents from the row here. Image
# customer prices are NOT shelf frozen (the owner's ruling,
# 2026-11-27: image prices follow cost down), so no shelf
# table accompanies this one.
DISPLACED_IMAGE_RATES_CENTS = {
    # VidLab rates displaced by the 2026-11-27 route audit
    # follow-up (BeatAPI for the first two, SpicyAPI for
    # Flux 3 Image).
    "nano_banana_vidlab": {"square": 3.0},
    "seedream55_vidlab": {"1K": 1.6, "1.5K": 1.6, "2K": 2.8},
    "flux3_image_vidlab": {"1K": 5.0, "1.5K": 7.0, "2K": 10.0,
                           "4K": 61.0},
    # SpicyAPI rates displaced by the 2026-12-18 flip back
    # to VidLab: the all-providers logged-in sweep found
    # both MAI Image 2.6 models disabled in our SpicyAPI
    # account, with the account prices moved up to $0.065 /
    # $0.0195. The rows record the last wired rates (flat
    # at any of the route's five exact sizes); a flip back
    # needs the account re-enabled and the prices re-read
    # first.
    "mai_image26_spicyapi": {"1024x1024": 3.35,
                             "1024x1536": 3.35,
                             "1536x1024": 3.35,
                             "1344x768": 3.35,
                             "768x1344": 3.35},
    "mai_image26_flash_spicyapi": {"1024x1024": 1.65,
                                   "1024x1536": 1.65,
                                   "1536x1024": 1.65,
                                   "1344x768": 1.65,
                                   "768x1344": 1.65},
    # VidLab rates displaced by the 2026-11-27 UnificAlly
    # catalog audit swaps.
    "grok_imagine_image_vidlab": {"1K": 2.0, "2K": 2.0},
    "grok_imagine_image20_quality_vidlab": {"1K": 5.0,
                                            "2K": 7.0},
    "qwen_image20_pro_vidlab": {"square": 7.0},
    "seedream40_vidlab": {"square": 2.9},
    "seedream45_vidlab": {"square": 4.0},
    "seedream50_flash_vidlab": {"square": 2.0},
    "flux3_klein_vidlab": {"1K": 1.0, "1.5K": 2.0, "2K": 2.0,
                           "4K": 4.0},
}


# Picker labels (Jack, 2026-11-17): sizes are shown as real pixel
# dimensions, never as 1K/2K/4K labels ("nobody knows what K
# means"). Each dimension is the provider's own published output
# for that size at the aspect the submits use (the providers'
# default, square unless a lane says otherwise): Google's Gemini
# image-generation table for the Nano Banana tiers (1:1 rows:
# 1024x1024 / 2048x2048 / 4096x4096), the Seedream family's
# published square presets for the Seedream tiers (1K 1024x1024,
# 2K 2048x2048; the 1.5K tier is the one fal's Seedream pricing
# bounds at 1536x1536, inside BytePlus's <=2.61MP band for the
# tier), and the worker's IMAGE_DIMS for the house lane aspects.
IMAGE_SIZE_LABELS = {
    "house": {"9:16": "720 x 1280", "16:9": "1280 x 720",
              "1:1": "960 x 960"},
    "nano_banana_21": {"1K": "1024 x 1024", "2K": "2048 x 2048",
                       "4K": "4096 x 4096"},
    "nano_banana_3": {"1K": "1024 x 1024", "2K": "2048 x 2048",
                      "4K": "4096 x 4096", "8K": "8192 x 8192"},
    "nano_banana_pro": {"1K": "1024 x 1024", "2K": "2048 x 2048",
                        "4K": "4096 x 4096"},
    "nano_banana_2": {"1K": "1024 x 1024", "2K": "2048 x 2048",
                      "4K": "4096 x 4096"},
    "seedream55_unc": {"1K": "Auto shape · 1K",
                       "1.5K": "Auto shape · 1.5K",
                       "2K": "Auto shape · 2K"},
    "seedream5pro_unc": {"1K": "1024 x 1024", "1.5K": "1536 x 1536",
                         "2K": "2048 x 2048"},
    # Qwen Image Edit declares no sizes: the output keeps the
    # source image's dimensions, and the picker says exactly
    # that instead of inventing pixel sizes.
    "qwen_edit_unc": {"match": "Same size as your image"},
    # The stock lane's one size is the rendition Pexels
    # serves for a found photo; the picker says Large rather
    # than inventing pixel dimensions for someone else's
    # photograph.
    "stock": {"large": "Large"},
    # VidLab lanes (2026-11-23): tier dims follow the same
    # published square presets as the families above; the
    # word keys name what the key actually chooses (a quality
    # tier, a speed mode, a megapixel count, or the square
    # base of a flat lane).
    "nano_banana": {"square": "Square"},
    "nano_banana2_lite": {"1K": "1024 x 1024"},
    "seedream55": {"1K": "1024 x 1024", "1.5K": "1536 x 1536",
                   "2K": "2048 x 2048"},
    "minimax_h3_image": {"1K": "1024 x 1024",
                         "2K": "2048 x 2048"},
    "minimax_h3_edit": {"1K": "1024 x 1024",
                        "2K": "2048 x 2048"},
    "seedream5pro": {"1K": "1024 x 1024", "1.5K": "1536 x 1536",
                     "2K": "2048 x 2048"},
    "seedream50_lite": {"4K": "4096 x 4096"},
    "seedream50_flash": {"1K": "1024 x 1024",
                         "1.5K": "1536 x 1536",
                         "2K": "2048 x 2048"},
    "seedream45": {"2K": "2048 x 2048", "4K": "4096 x 4096"},
    "seedream40": {"1K": "1024 x 1024", "2K": "2048 x 2048",
                   "4K": "4096 x 4096"},
    "gpt_image2": {"1K": "1024 x 1024", "2K": "2048 x 2048",
                   "4K": "4096 x 4096"},
    "gpt_image25_flare": {"1K": "1024 x 1024", "2K": "2048 x 2048",
                          "4K": "4096 x 4096"},
    "gpt_image25_sunburst": {"1K": "1024 x 1024",
                             "2K": "2048 x 2048",
                             "4K": "4096 x 4096"},
    "flux2_pro": {"1MP": "1 megapixel", "2MP": "2 megapixels",
                  "3MP": "3 megapixels", "4MP": "4 megapixels"},
    "flux2_flex": {"1MP": "1 megapixel", "2MP": "2 megapixels",
                   "3MP": "3 megapixels", "4MP": "4 megapixels"},
    "flux2_max": {"1MP": "1 megapixel", "2MP": "2 megapixels",
                  "3MP": "3 megapixels", "4MP": "4 megapixels"},
    "flux3_image": {"1K": "1024 x 1024", "1.5K": "1536 x 1536",
                    "2K": "2048 x 2048", "4K": "4096 x 4096"},
    # MAI Image 2.6 pair (2026-12-18): the model's own
    # published tier table (its parameter reference: 1:1 at
    # 1K is 1024x1024, at 2K is 1536x1536, under its
    # 2,359,296 total pixel cap), not the Seedream presets.
    "mai_image26": {"1K": "1024 x 1024", "2K": "1536 x 1536"},
    "mai_image26_flash": {"1K": "1024 x 1024",
                          "2K": "1536 x 1536"},
    # BFL's own tier mapping for FLUX 3.1 (its pricing FAQ:
    # 1K is about 1 MP, 2K about 4 MP, 4K about 16 MP), so
    # the square dimensions are the same figures as above.
    "flux31_image": {"1K": "1024 x 1024", "2K": "2048 x 2048",
                     "4K": "4096 x 4096"},
    "flux31_image_fast": {"1K": "1024 x 1024",
                          "2K": "2048 x 2048",
                          "4K": "4096 x 4096"},
    "flux3_klein": {"0.6MP": "0.6 megapixels",
                    "1MP": "1 megapixel", "2MP": "2 megapixels",
                    "4MP": "4 megapixels"},
    "flux3_klein_base": {"0.6MP": "0.6 megapixels",
                         "1MP": "1 megapixel",
                         "2MP": "2 megapixels",
                         "4MP": "4 megapixels"},
    "flux2_klein9b": {"0.6MP": "0.6 megapixels",
                      "1MP": "1 megapixel",
                      "2MP": "2 megapixels",
                      "4MP": "4 megapixels"},
    "kling21_image": {"square": "Square",
                      "square-21:9": "21:9", "square-16:9": "16:9",
                      "square-9:16": "9:16", "square-1:1": "1:1",
                      "square-4:3": "4:3", "square-3:4": "3:4",
                      "square-3:2": "3:2", "square-2:3": "2:3"},
    "kling3_image": {"1K": "1024 x 1024", "2K": "2048 x 2048"},
    "kling3_omni_image": {"1K": "1024 x 1024",
                          "2K": "2048 x 2048",
                          "4K": "4096 x 4096"},
    "kling4_image": {"2K": "2048 x 2048", "4K": "4096 x 4096",
                     "8K": "8192 x 8192",
                     "product_short_1K": "Short product page · 1K",
                     "product_short_2K": "Short product page · 2K",
                     "product_medium_1K": "Medium product page · 1K",
                     "product_medium_2K": "Medium product page · 2K",
                     "product_long_1K": "Long product page · 1K",
                     "product_long_2K": "Long product page · 2K",
                     "web_1K": "Web design page · 1K",
                     "web_2K": "Web design page · 2K"},
    "kling_o1_image": {"1K": "1024 x 1024",
                       "2K": "2048 x 2048"},
    "wan26_image": {"square": "Square"},
    "zimage_turbo": {"square": "Square"},
    "flux_kontext_pro": {"square": "Square"},
    "midjourney_v7": {"relax": "Relax speed", "fast": "Fast speed",
                      "turbo": "Turbo speed"},
    "midjourney_v82": {"fast": "Fast speed", "turbo": "Turbo speed"},
    "midjourney_v81": {"fast": "Fast speed", "turbo": "Turbo speed"},
    "midjourney_v61": {"fast": "Fast speed", "turbo": "Turbo speed"},
    "midjourney_niji7": {"fast": "Fast speed",
                         "turbo": "Turbo speed"},
    "midjourney_niji8": {"fast": "Fast speed"},
    "qwen_image20": {"square": "Square"},
    "qwen_image20_pro": {"square": "Square"},
    "qwen_image30": {"1K": "1024 x 1024", "2K": "2048 x 2048"},
    "qwen_image30_pro": {"1K": "1024 x 1024", "2K": "2048 x 2048"},
    "qwen_image35": {"1K": "1024 x 1024", "2K": "2048 x 2048"},
    "wan27_image": {"square": "Square"},
    "wan27_image_pro": {"square": "Square"},
    "hunyuan_image35": {"1K": "1024 x 1024", "2K": "2048 x 2048",
                        "4K": "4096 x 4096"},
    "grok_imagine_image": {"1K": "Square"},
    "grok_imagine_image20": {"1K": "1024 x 1024",
                             "1.5K": "1536 x 1536",
                             "2K": "2048 x 2048"},
    "grok_imagine_image20_quality": {"1K": "1024 x 1024",
                                     "1.5K": "1536 x 1536",
                                     "2K": "2048 x 2048"},
    "grok_imagine15_edit": {"match": "Same size as your image"},
    "ugc_image1": {"square": "Square"},
    # Catalog expansion wave 2 (2026-12-22): the word keys
    # name what the key chooses (a ratio on the fal_aspect
    # lanes), and the pixel keys carry their dimensions.
    "ideogram_v3": {"1024x1024": "1024 x 1024"},
    "ideogram_v2": {"1:1": "1:1", "16:9": "16:9", "9:16": "9:16",
                    "4:3": "4:3", "3:4": "3:4", "3:2": "3:2",
                    "2:3": "2:3", "16:10": "16:10",
                    "10:16": "10:16", "3:1": "3:1", "1:3": "1:3"},
    "ideogram_v2a": {"1:1": "1:1", "16:9": "16:9", "9:16": "9:16",
                     "4:3": "4:3", "3:4": "3:4", "3:2": "3:2",
                     "2:3": "2:3", "16:10": "16:10",
                     "10:16": "10:16", "3:1": "3:1", "1:3": "1:3"},
    "recraft_v3": {"1024x1024": "1024 x 1024"},
    "recraft_v41": {"1024x1024": "1024 x 1024"},
    "minimax_image01": {"1:1": "1:1", "16:9": "16:9",
                        "9:16": "9:16", "4:3": "4:3", "3:4": "3:4",
                        "3:2": "3:2", "2:3": "2:3", "21:9": "21:9"},
    "fibo2": {"1:1": "1:1", "16:9": "16:9", "9:16": "9:16",
              "4:3": "4:3", "3:4": "3:4", "3:2": "3:2",
              "2:3": "2:3", "21:9": "21:9"},
    "qwen_image1": {"1024x1024": "1024 x 1024"},
    "qwen_image_2512": {"1024x1024": "1024 x 1024"},
    "hidream_i1_full": {"1024x1024": "1024 x 1024"},
    "hidream_i1_fast": {"1024x1024": "1024 x 1024"},
    "hidream_o1": {"1024x1024": "1024 x 1024"},
    "ernie_image": {"1024x1024": "1024 x 1024"},
    "ernie_image_turbo": {"1024x1024": "1024 x 1024"},
    "sd35_large": {"1024x1024": "1024 x 1024"},
    "zimage_base": {"1024x1024": "1024 x 1024"},
}


# Aspect shapes on the tier priced lanes (provider research,
# 2026-11-19): BeatAPI's Nano Banana image docs and SpicyAPI's
# Seedream 5.0 Pro page publish an aspect ratio input beside
# the resolution tier, and both price by the tier alone (the
# ratio never changes the price), so every published shape at
# a tier sells at that tier's raw price. The size key names
# both halves: "1K-16:9" is the 1K tier at 16:9, and the
# submits split the key back into resolution + aspect_ratio.
# BeatAPI publishes the same fifteen ratios for Nano Banana
# 2.1 and 2; the Pro drops the four banner ratios (1:4, 4:1,
# 1:8, 8:1). SpicyAPI publishes fifteen ratios for Seedream
# 5.0 Pro. "auto" is not a size and is never offered. Exact
# pixels per shape are the model's own choice on these
# routes (BeatAPI says so in words), so shaped sizes are
# labeled by ratio and tier below, never invented dimensions.
# The lanes NOT here stay as they are, on their providers'
# own published facts: Wiro's Seedream 5.5 page names an
# aspect input but publishes neither its values nor a per
# tier price table; fal's GPT Image publishes token pricing
# and measured examples only, no per size price; the Z-Image
# lanes already sell real pixel shapes at one flat price; the
# Qwen edit endpoint publishes no size inputs at all.
IMAGE_ASPECTS = {
    "nano_banana_21": ("16:9", "9:16", "4:3", "3:4", "3:2", "2:3",
                       "4:5", "5:4", "21:9", "4:1", "1:4", "8:1",
                       "1:8", "auto"),
    # Nano Banana 3 on BeatAPI (2026-12-09): BeatAPI's own
    # page for the model publishes the same aspect set as
    # its 2.1 page (14 presets plus auto; the square and
    # auto ride the tier keys, so the shaped set is the
    # same thirteen non-square ratios as the 2.1 lane).
    "nano_banana_3": ("16:9", "9:16", "4:3", "3:4", "3:2", "2:3",
                      "4:5", "5:4", "21:9", "4:1", "1:4", "8:1",
                      "1:8"),
    "nano_banana_2": ("16:9", "9:16", "4:3", "3:4", "3:2", "2:3",
                      "4:5", "5:4", "21:9", "4:1", "1:4", "8:1",
                      "1:8"),
    # Nano Banana Pro rerouted to VidLab 2026-11-23: VidLab
    # publishes only these six non-square ratios for the
    # model, so the lane's set narrows from BeatAPI's nine.
    "nano_banana_pro": ("16:9", "9:16", "4:3", "3:4", "3:2", "2:3",
                        "follow"),
    "seedream5pro_unc": ("16:9", "9:16", "4:3", "3:4", "3:2", "2:3",
                         "4:5", "5:4", "21:9", "9:21", "2:1", "1:2",
                         "3:1", "1:3"),
    # VidLab image lanes (2026-11-23): every VidLab image
    # model publishes the same seven aspect ratios (1:1 plus
    # these six), except Seedream 5.5, which adds 21:9, 2:1
    # and 1:2. The edit lane takes no aspects.
    "ugc_image1": ("16:9", "9:16", "4:3", "3:4", "3:2", "2:3", "follow"),
    "nano_banana": ("16:9", "9:16", "4:3", "3:4", "3:2", "2:3"),
    "nano_banana2_lite": ("16:9", "9:16", "4:3", "3:4", "3:2", "2:3"),
    "seedream55": ("16:9", "9:16", "4:3", "3:4", "3:2", "2:3",
                   "21:9", "auto"),
    "seedream5pro": ("16:9", "9:16", "4:3", "3:4", "3:2", "2:3"),
    "seedream50_lite": ("16:9", "9:16", "4:3", "3:4", "3:2", "2:3"),
    "seedream50_flash": ("16:9", "9:16", "4:3", "3:4", "3:2", "2:3",
                         "21:9"),
    "gpt_image2": ("16:9", "9:16", "4:3", "3:4", "3:2", "2:3"),
    "gpt_image25_flare": ("16:9", "9:16", "4:3", "3:4", "3:2", "2:3"),
    "gpt_image25_sunburst": ("16:9", "9:16", "4:3", "3:4", "3:2",
                             "2:3"),
    # Soul 2.0 (2026-11-28): Higgsfield documents seven aspect
    # ratios for the model; the bare tier is the square, so the
    # shaped set is the other six, the standard set.
    "soul2": ("16:9", "9:16", "4:3", "3:4", "3:2", "2:3"),
    "flux2_pro": ("16:9", "9:16", "4:3", "3:4", "3:2", "2:3"),
    "flux2_flex": ("16:9", "9:16", "4:3", "3:4", "3:2", "2:3"),
    "flux2_max": ("16:9", "9:16", "4:3", "3:4", "3:2", "2:3"),
    "flux3_image": ("16:9", "9:16", "4:3", "3:4", "3:2", "2:3"),
    # MAI Image 2.6 pair on VidLab (flipped back
    # 2026-12-18): VidLab's model pages publish the same
    # seven ratios as every VidLab image model (1:1 plus
    # these six).
    "mai_image26": ("16:9", "9:16", "4:3", "3:4", "3:2", "2:3"),
    "mai_image26_flash": ("16:9", "9:16", "4:3", "3:4", "3:2",
                          "2:3"),
    # FLUX 3.1 on fal takes these ratios in its aspect_ratio
    # enum (fal's schema, read 2026-12-04); the standard set.
    "flux31_image": ("auto", "21:9", "2:1", "16:9", "3:2", "7:5", "4:3", "5:4",
                      "1:1", "4:5", "3:4", "5:7", "2:3", "9:16", "1:2"),
    "flux31_image_fast": ("auto", "21:9", "2:1", "16:9", "3:2", "7:5", "4:3", "5:4",
                      "1:1", "4:5", "3:4", "5:7", "2:3", "9:16", "1:2"),
    "flux3_klein": ("21:9", "16:9", "4:3", "1:1", "3:4",
                    "9:16", "9:21"),
    "flux3_klein_base": ("21:9", "16:9", "4:3", "1:1", "3:4",
                         "9:16", "9:21"),
    "flux2_klein9b": ("21:9", "16:9", "4:3", "1:1", "3:4",
                      "9:16", "9:21"),
    # Kling 2.1 Image's documented eight ratios (its docs
    # page, read 2026-11-27); the plain square key is the
    # 1:1 shape, the aspect keys carry the rest.
    "kling21_image": ("21:9", "16:9", "9:16", "1:1", "4:3",
                      "3:4", "3:2", "2:3"),
    "kling3_image": ("16:9", "9:16", "1:1", "4:3", "3:4",
                     "3:2", "2:3", "21:9", "auto"),
    "kling3_omni_image": ("16:9", "9:16", "1:1", "4:3", "3:4",
                          "3:2", "2:3", "21:9", "auto"),
    "kling4_image": ("16:9", "9:16", "1:1", "4:3", "3:4",
                     "3:2", "2:3", "21:9", "auto"),
    "kling_o1_image": ("16:9", "9:16", "1:1", "4:3", "3:4",
                       "3:2", "2:3", "21:9", "auto"),
    "flux_kontext_pro": ("16:9", "9:16", "4:3", "3:4", "3:2", "2:3"),
    "midjourney_v7": ("16:9", "9:16", "4:3", "3:4", "3:2", "2:3", "follow"),
    # CometAPI Midjourney lanes (2026-11-27): Midjourney
    # takes the same six non-square ratios through its
    # native --ar flag, and the relay prices by speed
    # mode alone, so every shape sells at its mode's raw
    # price, the V7 lane's shape on its new route.
    "midjourney_v82": ("16:9", "9:16", "4:3", "3:4", "3:2", "2:3"),
    "midjourney_v81": ("16:9", "9:16", "4:3", "3:4", "3:2", "2:3"),
    "midjourney_v61": ("16:9", "9:16", "4:3", "3:4", "3:2", "2:3"),
    "midjourney_niji7": ("16:9", "9:16", "4:3", "3:4", "3:2",
                         "2:3"),
    # Niji 8 (2026-11-29): the same six ratios ride its
    # native --ar flag (its probed parameter reference
    # documents --ar as supported); the price rides the
    # fast mode alone, as on the lane above.
    "midjourney_niji8": ("16:9", "9:16", "4:3", "3:4", "3:2",
                         "2:3"),
    "qwen_image20": ("16:9", "9:16", "4:3", "3:4", "3:2", "2:3", "follow"),
    "qwen_image20_pro": ("16:9", "9:16", "4:3", "3:4"),
    "qwen_image30": ("16:9", "9:16", "4:3", "3:4", "3:2", "2:3"),
    "qwen_image30_pro": ("16:9", "9:16", "4:3", "3:4", "3:2", "2:3"),
    # Qwen Image 3.5 on fal (2026-12-30): fal's schema
    # takes explicit dimensions at any ratio from 1:8 to
    # 8:1; the lane sells the Qwen family's standard six
    # shaped ratios per tier at the tier price, the fal
    # branch converting each to the tier's dimensions.
    "qwen_image35": ("16:9", "9:16", "4:3", "3:4", "3:2", "2:3"),
    "wan27_image": ("16:9", "9:16", "4:3", "3:4", "3:2", "2:3", "follow"),
    "wan27_image_pro": ("16:9", "9:16", "4:3", "3:4", "3:2", "2:3", "follow"),
    "hunyuan_image35": ("16:9", "9:16", "4:3", "3:4", "3:2", "2:3", "follow"),
    "grok_imagine_image": ("16:9", "9:16", "3:2", "2:3"),
    "grok_imagine_image20": ("16:9", "9:16", "4:3", "3:4", "3:2",
                             "2:3", "follow"),
    "grok_imagine_image20_quality": ("16:9", "9:16", "4:3", "3:4",
                                     "3:2", "2:3", "2:1", "1:2",
                                     "19.5:9", "9:19.5", "20:9",
                                     "9:20", "21:9", "5:2", "auto"),
    "grok_imagine15_edit": ("1:1", "16:9", "9:16", "3:2", "2:3"),
    "wan26_image": ("2:3", "3:2", "3:4", "4:3", "9:16", "16:9"),
    "zimage_turbo": ("2:3", "3:2", "3:4", "4:3", "9:16", "16:9"),
    # The UnificAlly NSFW channel's documented shapes for
    # Grok Imagine Image (its five ratios are 1:1 plus these
    # four; the plain tier is the square).
    "grok_imagine_unc": ("16:9", "9:16", "3:2", "2:3"),
    # The 2.0 spicy channel's documented eight ratios (the
    # five classic shapes plus 4:3, 21:9 and 5:2).
    "grok_imagine20_unc": ("16:9", "9:16", "3:2", "2:3", "4:3",
                           "1:1", "21:9", "5:2"),
}

for _lane_id, _aspects in IMAGE_ASPECTS.items():
    _lane = IMAGE_LANES[_lane_id]
    _expanded = {}
    for _tier, _raw in list(_lane["raw_cents"].items()):
        _expanded[_tier] = _raw
        for _aspect in _aspects:
            _expanded[f"{_tier}-{_aspect}"] = _raw
    _lane["raw_cents"] = _expanded
del _lane_id, _aspects, _lane, _expanded, _tier, _raw, _aspect

# Kling 4.0 one page modes, exact route cells read
# 2026-12-15. Added after the aspect expansion because a
# long page must stay auto and takes no shaped size.
IMAGE_LANES["kling4_image"]["raw_cents"].update({
    "product_short_1K": 18.9, "product_short_2K": 22.68,
    "product_medium_1K": 37.8, "product_medium_2K": 44.1,
    "product_long_1K": 63.0, "product_long_2K": 69.3,
    "web_1K": 44.1, "web_2K": 47.88})

# GPT Image 2.6 at 2K medium (2026-12-15) has no shelf
# price at all. The prompt itself moves the provider cost,
# so a static raw_cents cell would be a guess. These sizes
# ride beside each existing model lane and sell only from
# a fresh provider quote for the exact request, whose hard
# maximum is the price basis in the helpers below. The
# provider calls the tier about 3.7 megapixels and does
# not promise exact pixels, so the labels name the ratio,
# the tier and the quality and nothing more. Text only for
# now. Reference pictures need public addresses at quote
# time, and the platform upload flow is a submit time flow
# with no documented retention, so edits stay unsold here
# rather than quoted against addresses that may not hold.
GPT_IMAGE_26_2K_ASPECTS = (
    "1:1", "16:9", "9:16", "4:3", "3:4", "3:2", "2:3",
    "21:9", "9:21", "2:1", "1:2", "3:1", "1:3", "5:4", "4:5")
DYNAMIC_IMAGE_SIZES = {
    lane: tuple(f"2K-{aspect}"
                for aspect in GPT_IMAGE_26_2K_ASPECTS)
    for lane in ("gpt_image_26", "gpt_image_26_sunburst")
}
DYNAMIC_IMAGE_PROMPT_MAX_CHARS = 5000


def image_lane_sizes(lane_id: str) -> list:
    """Every size a lane sells, static cells first."""
    return (list(IMAGE_LANES[lane_id]["raw_cents"])
            + list(DYNAMIC_IMAGE_SIZES.get(lane_id) or ()))


def is_dynamic_image_size(lane_id: str, size: str) -> bool:
    return size in (DYNAMIC_IMAGE_SIZES.get(lane_id) or ())


def _usd_decimal(value):
    """One provider money string as an exact Decimal.

    The provider sends money as decimal strings on purpose,
    so a float here is a contract break, never a price to
    round through binary floating point.
    """
    from decimal import Decimal, InvalidOperation

    if not isinstance(value, str) or not value.strip():
        raise ValueError("provider money must be a decimal string")
    try:
        amount = Decimal(value.strip())
    except InvalidOperation:
        raise ValueError("provider money could not be read") from None
    if not amount.is_finite() or amount < 0:
        raise ValueError("provider money could not be read")
    return amount


def _ledger_cents(amount) -> float:
    from decimal import Decimal, ROUND_CEILING

    return float((amount * 100).quantize(
        Decimal("0.0001"), rounding=ROUND_CEILING))


def dynamic_image_max_cents(max_charge_usd: str) -> float:
    """The quoted hard maximum in cents, up to the ledger unit."""
    return _ledger_cents(_usd_decimal(max_charge_usd))


def dynamic_image_charge_cents(max_charge_usd: str,
                               owner: bool = False):
    """The exact debit one dynamically quoted image takes.

    A customer pays whole cents at 1.25 times the quoted
    hard maximum, rounded up, so the quoted debit is final
    even though the provider may settle under its maximum.
    The owner is debited the hard maximum itself and the
    unused part comes back at settlement, which leaves the
    raw actual cost and never a markup.
    """
    from decimal import ROUND_CEILING

    maximum = _usd_decimal(max_charge_usd)
    if maximum <= 0:
        raise ValueError("a quoted image needs a positive maximum")
    if owner:
        return _ledger_cents(maximum)
    return int((maximum * 125).to_integral_value(
        rounding=ROUND_CEILING))


def dynamic_image_settled_cents(cost_usd: str,
                                max_charge_usd: str) -> float:
    """Settled provider cost in cents, capped at the quote."""
    return _ledger_cents(min(_usd_decimal(cost_usd),
                             _usd_decimal(max_charge_usd)))


def image_size_label(lane_id: str, size: str) -> str:
    """The picker label for one size: real pixel dimensions
    where the provider publishes them; a shaped tier size is
    labeled by its ratio and tier, the terms its provider
    actually publishes for it."""
    if is_dynamic_image_size(lane_id, size):
        return f"{size.split('-', 1)[1]} · 2K medium"
    labels = IMAGE_SIZE_LABELS.get(lane_id) or {}
    if size in labels:
        return labels[size]
    if size.endswith("-auto"):
        return "Auto shape · " + size[:-5]
    if size.endswith("-follow"):
        tier = size[:-7]
        return "Follow your picture" + ("" if tier == "square"
                                        else " · " + tier)
    if "-" in size and ":" in size:  # a tier-aspect key
        tier, aspect = size.split("-", 1)
        return f"{aspect} · {tier}"
    if "x" in size:  # pixel-keyed sizes (GPT Image, Z-Image)
        return size.replace("x", " x ")
    return size


# Exact reference pricing read 2026-12-15. A surcharge is
# raw cents for each picture. A rate table replaces the text
# tier when any picture rides. Lanes absent here include
# their sold pictures in the one image price.
IMAGE_REFERENCE_SURCHARGE_CENTS = {"seedream55": 0.57,
                                   "kling4_image": 0.252,
                                   # Qwen Image 3.5's fal edit
                                   # endpoint bills $0.008 per
                                   # input image on top of the
                                   # output price (fal's API
                                   # docs, read 2026-12-30).
                                   "qwen_image35": 0.8}
IMAGE_REFERENCE_RAW_CENTS = {
    "flux3_klein": {"0.6MP": 0.80, "1MP": 1.07, "2MP": 1.07,
                    "4MP": 1.61},
    "flux3_klein_base": {"0.6MP": 2.95, "1MP": 3.75, "2MP": 5.63,
                         "4MP": 7.78},
}


def image_lane_price(model: str, size: str, owner: bool = False,
                     reference_count: int = 0, picked=None):
    """(raw provider cost, customer debit) in cents per image."""
    raw = float(IMAGE_LANES[model]["raw_cents"][size])
    # Exact prompt expansion variants read 2026-12-15.
    if (picked or {}).get("expand_prompt"):
        if model == "zimage_unc":
            raw = 1.33
        elif model == "zimage_turbo":
            raw *= 2
    if reference_count:
        table = IMAGE_REFERENCE_RAW_CENTS.get(model)
        if table:
            raw = float(table[size.partition("-")[0]])
        # Kling 4.0 charges each standard reference. Its one
        # page cells already carry their required pictures.
        if not (model == "kling4_image" and size.startswith(
                ("product_", "web_"))):
            raw += (IMAGE_REFERENCE_SURCHARGE_CENTS.get(model, 0.0)
                    * int(reference_count))
    if owner and IMAGE_LANES[model]["provider"] == "kaggle-comfy":
        # A lane on the house Kaggle worker (Krea 2 Verite)
        # costs the platform $0 on free compute, so the
        # owner's at-cost price is $0; the entry's raw figure
        # is the customer price basis, set to match the
        # comparable uncensored lanes.
        return 0.0, 0.0
    if owner:
        return raw, raw
    if model == "soul2" and size.partition("-")[0] == "1080p":
        # Policy exception (Jack, 2026-12-15): the 1.25x
        # floor yields where it blocks undercutting, never
        # below raw and never a loss after fees. Soul 1080p
        # raw is 0.57c; 1.25x is 0.7125c, above Higgsfield's
        # 0.59-0.6146c monthly figures. This uses the same
        # prepaid cost-plus-fees treatment as the video
        # exceptions, raw grossed up by Stripe's 2.9%
        # percentage only: 0.57 / 0.971 = 0.5870237c, which
        # the exact ledger rounds up to 0.5871c. Stripe's
        # fixed fee is a top-up-level cost, and the hard
        # per-account ceiling never serves raw cost above
        # payments net of the full card fee. Images incur no
        # per-second video finishing cost, so none is added.
        # Soul 720p already wins and stays at 1.25x.
        return raw, raw / (1 - STRIPE_PCT)
    return raw, raw * FRONTIER_MIN_MARKUP


def image_lane_charge_cents(model: str, size: str,
                            owner: bool = False,
                            reference_count: int = 0, picked=None) -> int:
    """The final integer cents one shelf image debits, through
    the one shared rounding path (Jack, 2026-11-23): the image
    quote endpoint returns this figure and image creation
    charges this figure, so the displayed price and the charge
    cannot disagree. A customer pays the 1.25x figure rounded
    UP whenever it lands on a fraction, never a cent short;
    the owner pays the provider's raw price exactly as
    image_lane_price returns it (whole cents on every lane,
    so his rounding is the identity it has always been)."""
    _raw, debit = image_lane_price(
        model, size, owner=owner, reference_count=reference_count,
        picked=picked)
    if model in EXACT_IMAGE_LANES or \
            (model, size.partition("-")[0]) in EXACT_IMAGE_CELLS:
        # Soul 2.0 and named exact cells only. Customer 0.4c
        # at 720p and 0.5871c at 1080p, owner raw 0.32c and
        # 0.57c. The exact
        # ledger rounds the 1080p fee floor up, never down.
        # No winning image cell moves.
        return exact_cents(debit)
    if owner:
        return int(round(debit))
    return customer_debit_cents(debit)


def image_quote(owner: bool = False) -> dict:
    return {
        "price_cents": image_price_cents(owner),
    }


# --- Audio lanes (2026-12-18) ------------------------------------
# Jack's order: the five audio models from his YouArt
# screenshot (ElevenLabs v3, Seed Audio 1.5, Seed Audio 1.0,
# Open Suno, MiniMax Music 2.0) as named lanes in the Create
# studio's audio category, each on the cheapest verified
# route the platform already holds. Every lane bills in the
# model's own unit and every audio lane is an exact-ledger
# lane: the rates are fractions of a cent per unit, so the
# whole-cent rounding path would misprice nearly every job.
# The customer pays raw x FRONTIER_MIN_MARKUP through
# exact_cents, the owner pays raw. Nothing audio is free and
# no audio lane carries a free flag: a paid account pays from
# balance, and a clean submit counts one generation like a
# paid shelf image does.
#
# Route audit (each supplier's own pages, read 2026-12-18):
# - ElevenLabs v3: fal sells it at $0.10 per 1,000 characters
#   (fal's model page); WaveSpeed sells the same model at
#   $0.20 per 1,000 characters; YouArt's API price table
#   carries no ElevenLabs row at all (the name appears only
#   in its consumer app). fal wins.
# - Seed Audio 1.0: fal bills $0.1875 per minute of output
#   audio (fal's model page), which is 0.3125 cents per
#   output second; WaveSpeed bills $0.00375 per second of a
#   duration the caller picks, dearer per second and billed
#   on the pick rather than the result; YouArt's API table
#   wants a flat $0.30 per run. fal wins on the model's own
#   unit, the second of audio actually delivered.
# - Seed Audio 1.5: fal bills $0.15 per minute of output on
#   its text-to-audio endpoint (fal's model page), 0.25 cents
#   per output second; WaveSpeed bills $0.006 per second of
#   a picked duration; YouArt's API table wants a flat $0.60
#   per run. fal wins.
# - MiniMax Music 2.0: fal and WaveSpeed both sell one
#   generation at $0.03 (each one's own model page). The tie
#   goes to fal, whose queue transport the shelf already
#   runs; YouArt's API table wants $0.06 per run.
# - Open Suno: Kie's music API sells one generate request at
#   12 credits, about $0.06 at Kie's own credit price of
#   $0.005 (kie.ai/music-api, read 2026-12-18), returning
#   several track variations; YouArt's API table sells its
#   suno-v5 at $0.12 per run. Kie wins. Suno has no official
#   self-serve API; Kie is the route the platform already
#   holds for it.
# Output-second lanes hold the model's own maximum output
# at create (the cap is the most a job can cost, the Rule 3
# shape) and settle on the seconds the delivered file
# actually runs, releasing the rest. PAYLOAD-UNVERIFIED like
# every new lane until a funded job proves the submit.
#
# Reference wave (2026-12-19): the five lanes above were
# declared text only, and that declaration was wrong for
# three of them. fal's own schemas for Seed Audio 1.0 and
# 1.5 take reference audio and a reference image, and Kie's
# Suno generate takes image, video, audio and MIDI
# references in its simple mode. The Kie Suno family also
# sells the upload workflows below on the same createTask
# envelope at the same credit price (kie.ai/music-api and
# docs.kie.ai, read 2026-12-19): a cover, an upload
# extension, added vocals, an added instrumental and a
# mashup at 12 credits (6 cents) each, and stem separation
# priced by mode (separate_vocal 10 credits, split stem
# advanced 20, split stem 50). Sonilo's video to sound
# effects lane on fal bills $0.009 per output second on
# Sonilo's own pricing page, under the same output second
# hold and settle shape as the Seed Audio lanes. Runway's
# API sells ElevenLabs speech to speech at 1 credit per 3
# seconds of input audio, 1 credit being $0.01 on Runway's
# own API pricing, so the lane bills per input second the
# server probes from the attached recording itself.
AUDIO_LANES = {
    "elevenlabs_v3": {
        "label": "ElevenLabs v3", "provider": "fal",
        "endpoint": "fal-ai/elevenlabs/tts/eleven-v3",
        "kind": "speech",
        "unit": "1000_characters", "raw_cents": 10.0,
    },
    # Voxtral Mini TTS 3.1 (2026-12-22): Mistral direct is
    # the only route (fal carries no Mistral models, checked
    # 2026-12-22). Mistral's own pricing and release note
    # price it at $13 per million characters, which is 1.3
    # cents per thousand characters in this table's unit.
    # The account holds no API key or subscription yet and
    # funding never gates wiring, so the lane lists and
    # quotes now and creates stay refused as unproven until
    # a proof job Jack approves.
    "voxtral_mini_tts_31": {
        "label": "Voxtral Mini TTS 3.1", "provider": "mistral",
        "endpoint": "voxtral-mini-tts-3-1",
        "kind": "speech",
        "unit": "1000_characters", "raw_cents": 1.3,
    },
    "seed_audio_15": {
        "label": "Seed Audio 1.5", "provider": "fal",
        "endpoint": "bytedance/seed-audio-1.5/text-to-audio",
        "kind": "scene",
        "unit": "output_second", "raw_cents": 0.25,
        "max_output_seconds": 360,
    },
    "seed_audio_10": {
        "label": "Seed Audio 1.0", "provider": "fal",
        "endpoint": "bytedance/seed-audio-1.0",
        "kind": "scene",
        "unit": "output_second", "raw_cents": 0.3125,
        "max_output_seconds": 120,
    },
    "open_suno": {
        "label": "Open Suno", "provider": "kie",
        "endpoint": "ai-music-api/generate",
        "kind": "music",
        "unit": "generation", "raw_cents": 6.0,
    },
    "minimax_music2": {
        "label": "MiniMax Music 2.0", "provider": "fal",
        "endpoint": "fal-ai/minimax-music/v2",
        "kind": "music",
        "unit": "generation", "raw_cents": 3.0,
    },
    "suno_cover": {
        "label": "Suno Cover", "provider": "kie",
        "endpoint": "ai-music-api/upload-and-cover-audio",
        "kind": "music",
        "unit": "generation", "raw_cents": 6.0,
        "prompt_optional": True,
    },
    "suno_extend_upload": {
        "label": "Suno Extend a Song", "provider": "kie",
        "endpoint": "ai-music-api/upload-and-extend-audio",
        "kind": "music",
        "unit": "generation", "raw_cents": 6.0,
        "prompt_optional": True,
    },
    "suno_add_vocals": {
        "label": "Suno Add Vocals", "provider": "kie",
        "endpoint": "ai-music-api/add-vocals",
        "kind": "music",
        "unit": "generation", "raw_cents": 6.0,
        "prompt_optional": True,
    },
    "suno_add_instrumental": {
        "label": "Suno Add Instrumental", "provider": "kie",
        "endpoint": "ai-music-api/add-instrumental",
        "kind": "music",
        "unit": "generation", "raw_cents": 6.0,
        "prompt_optional": True,
    },
    "suno_mashup": {
        "label": "Suno Mashup", "provider": "kie",
        "endpoint": "ai-music-api/mashup",
        "kind": "music",
        "unit": "generation", "raw_cents": 6.0,
        "prompt_optional": True,
    },
    "suno_stems": {
        "label": "Suno Stem Splitter", "provider": "kie",
        "endpoint": "ai-music-api/separate-vocals",
        "kind": "music",
        "unit": "generation", "raw_cents": 5.0,
        "raw_cents_by_control": {
            "control": "type",
            "values": {"separate_vocal": 5.0,
                       "split_stem_advanced": 10.0,
                       "split_stem": 25.0}},
        "prompt_optional": True, "takes_lyrics": False,
        "prompt_label": "Song to split",
    },
    "sonilo_sfx": {
        "label": "Sonilo Video Sound Effects", "provider": "fal",
        "endpoint": "sonilo/v1.1/video-to-sound-effects",
        "kind": "scene",
        "unit": "output_second", "raw_cents": 0.9,
        "max_output_seconds": 480,
        "prompt_optional": True,
    },
    "runway_sts": {
        "label": "Voice Changer", "provider": "runway",
        "endpoint": "speech_to_speech",
        "kind": "speech",
        "unit": "input_second", "raw_cents": 0.3334,
        "max_input_seconds": 600,
        "prompt_optional": True, "takes_lyrics": False,
        "prompt_label": "Recording to convert",
    },
    # Studio reorganization lanes (2026-12-19): the Sonilo
    # combined and music routes and the three Seed Audio 1.5
    # endpoints the first audio wave left unwired, each read
    # from the provider's own schema and price pages that
    # day. Sonilo bills per second of video on fal at $0.009
    # for both video routes and $0.0018 per output second
    # for text sound effects. Seed dubbing is $0.60 a minute,
    # translation $0.90 a minute and stem separation $0.05
    # a minute of source audio on fal.
    "sonilo_sfx_video": {
        "label": "Sonilo Finished Video with Sound", "provider": "fal",
        "endpoint": "sonilo/v1.1/video-to-video-sound-effects",
        "kind": "scene",
        "unit": "output_second", "raw_cents": 0.9,
        "max_output_seconds": 180,
        "prompt_optional": True, "takes_lyrics": False,
        "prompt_label": "Video to add sound to",
    },
    "sonilo_music_video": {
        "label": "Sonilo Video Soundtrack", "provider": "fal",
        "endpoint": "sonilo/v1.1/video-to-video-music",
        "kind": "scene",
        "unit": "output_second", "raw_cents": 0.9,
        "max_output_seconds": 360,
        "prompt_optional": True, "takes_lyrics": False,
        "prompt_label": "Video to score",
    },
    "sonilo_text_sfx": {
        "label": "Sonilo Sound Effects", "provider": "fal",
        "endpoint": "sonilo/v1.1/text-to-sound-effects",
        "kind": "scene",
        "unit": "output_second", "raw_cents": 0.18,
        "max_output_seconds": 180,
        "takes_lyrics": False,
        "prompt_label": "Describe the sound",
    },
    "seed_dubbing": {
        "label": "Seed Audio Dubbing", "provider": "fal",
        "endpoint": "bytedance/seed-audio-1.5/video-dubbing",
        "kind": "speech",
        "unit": "output_second", "raw_cents": 1.0,
        "max_output_seconds": 360,
        "takes_lyrics": False,
        "prompt_label": "Every word spoken in the video",
    },
    "seed_translation": {
        "label": "Seed Audio Translation", "provider": "fal",
        "endpoint": "bytedance/seed-audio-1.5/video-translation",
        "kind": "scene",
        "unit": "output_second", "raw_cents": 1.5,
        "max_output_seconds": 360,
        "prompt_optional": True, "takes_lyrics": False,
        "prompt_label": "Video to translate",
    },
    "seed_stems": {
        "label": "Seed Audio Stem Splitter", "provider": "fal",
        "endpoint": "bytedance/seed-audio-1.5/stem-separation",
        "kind": "music",
        "unit": "input_second", "raw_cents": 0.0834,
        "max_input_seconds": 360,
        "prompt_optional": True, "takes_lyrics": False,
        "prompt_label": "Recording to split",
    },
    # A utility, never a shelf lane: converting one finished
    # Suno song or stem to WAV on Kie costs $0.002 a request
    # (0.4 credits at half a cent, docs.kie.ai read
    # 2026-12-19). It rides the audio job pipeline under its
    # own name so the charge, the poll and the delivery are
    # the same machinery as every other audio job.
    "suno_wav": {
        "label": "Suno WAV Conversion", "provider": "kie",
        "endpoint": "ai-music-api/convert-to-wav-format",
        "kind": "music",
        "unit": "generation", "raw_cents": 0.2,
        "utility": True,
        "prompt_optional": True, "takes_lyrics": False,
    },
}


def audio_lane_quantity(lane_id: str, text: str = "",
                        output_seconds: float = 0.0,
                        input_seconds: float = 0.0) -> float:
    """How many of the lane's billing units one job carries:
    thousands of characters for the speech lane, one for a
    per generation lane, the delivered seconds for an output
    second lane, and the attached recording's own seconds
    for an input second lane."""
    lane = AUDIO_LANES[lane_id]
    if lane["unit"] == "1000_characters":
        return len(text or "") / 1000.0
    if lane["unit"] == "output_second":
        return float(output_seconds or 0.0)
    if lane["unit"] == "input_second":
        return float(input_seconds or 0.0)
    return 1.0


def audio_lane_raw_cents(lane_id: str, picked: dict = None) -> float:
    """The lane's raw cents for one unit, or for the job a
    settings pick prices: a lane whose provider charges by a
    mode the customer picks (stem separation) carries its
    per pick raw prices on the lane, resolved here so the
    quote and the create read the same figure."""
    lane = AUDIO_LANES[lane_id]
    by_control = lane.get("raw_cents_by_control")
    if by_control and picked:
        value = picked.get(by_control["control"])
        if value in by_control["values"]:
            return float(by_control["values"][value])
    return float(lane["raw_cents"])


def audio_lane_price(lane_id: str, quantity: float,
                     owner: bool = False, raw_cents: float = None):
    """(raw provider cost, customer debit) in cents for the
    given number of the lane's billing units, before the
    exact ledger rounding the charge path applies."""
    base = float(AUDIO_LANES[lane_id]["raw_cents"]) \
        if raw_cents is None else float(raw_cents)
    raw = base * float(quantity)
    if owner:
        return raw, raw
    return raw, raw * FRONTIER_MIN_MARKUP


def audio_lane_charge_cents(lane_id: str, quantity: float,
                            owner: bool = False,
                            raw_cents: float = None) -> float:
    """The exact cents one audio job debits: every audio lane
    rides the exact ledger, so a fraction of a cent is charged
    as the fraction it is, rounded up only to the ledger unit.
    The quote returns this figure and creation charges this
    figure, so the two cannot disagree."""
    _raw, debit = audio_lane_price(
        lane_id, quantity, owner=owner, raw_cents=raw_cents)
    return exact_cents(debit)


def audio_lane_cap(lane_id: str, owner: bool = False):
    """(raw, charge) at the most one job on this lane can
    cost: the fixed quantity for a character or generation
    lane is the job itself, so only an output second lane has
    a cap above its settle-as-you-go price, at the model's
    own maximum output length."""
    lane = AUDIO_LANES[lane_id]
    if lane["unit"] == "output_second":
        quantity = float(lane["max_output_seconds"])
        raw, _debit = audio_lane_price(lane_id, quantity,
                                       owner=owner)
        return raw, audio_lane_charge_cents(
            lane_id, quantity, owner=owner)
    return None, None


# Voice cloning (2026-11-21): CosyVoice zero-shot cloning on
# the house Kaggle voice worker, wired as the "Voice cloning"
# pick in the voice picker. Same economics as the Krea 2
# Verite lane above: the run itself costs $0 on Kaggle's free
# compute, and the nominal raw basis matches the comparable
# uncensored lanes' 1.9 cents, so the customer price is that
# basis marked up once by the frontier minimum, debited once
# per job that uses cloning, never per line. The owner pays
# the route's true raw cost, $0.
VOICE_CLONE_RAW_CENTS = 1.9


def voice_clone_price_cents(owner: bool = False) -> int:
    """The integer cents one job using voice cloning debits:
    the nominal basis marked up once by the frontier minimum
    (2 cents), or the true raw cost for the owner ($0 on the
    Kaggle route)."""
    if owner:
        return 0
    return int(round(VOICE_CLONE_RAW_CENTS * FRONTIER_MIN_MARKUP))


# 3D model generation (2026-12-22, the Sume parity pass):
# text to 3D and image to 3D on fal, the one wired provider
# whose live catalog publishes a price for every endpoint
# below. Each lane is flat priced per generation at the
# schema's default settings, read from fal's live OpenAPI
# schemas and its live catalog prices that day: Tripo H3.5
# bills $0.40 at its defaults (texture on, standard texture
# and geometry quality), Hunyuan3D v3 bills $0.375 at its
# default Normal generate type with PBR off, Rodin 2.5
# bills $0.40 on its text and image routes and $0.10 on its
# fast image route. Every lane delivers one GLB file. The
# lanes open quotable and unproven: a create is refused
# before any charge until a proof run lands, the standing
# UNPROVEN pattern.
THREED_LANES = {
    "tripo_h35_text": {
        "label": "Tripo H3.5 Text to 3D", "provider": "fal",
        "endpoint": "tripo3d/h3.5/text-to-3d",
        "kind": "text",
        "unit": "generation", "raw_cents": 40.0,
    },
    "tripo_h35_image": {
        "label": "Tripo H3.5 Image to 3D", "provider": "fal",
        "endpoint": "tripo3d/h3.5/image-to-3d",
        "kind": "image",
        "unit": "generation", "raw_cents": 40.0,
        "prompt_optional": True,
    },
    "hunyuan3d_v3_text": {
        "label": "Hunyuan3D v3 Text to 3D", "provider": "fal",
        "endpoint": "fal-ai/hunyuan3d-v3/text-to-3d",
        "kind": "text",
        "unit": "generation", "raw_cents": 37.5,
    },
    "hunyuan3d_v3_image": {
        "label": "Hunyuan3D v3 Image to 3D", "provider": "fal",
        "endpoint": "fal-ai/hunyuan3d-v3/image-to-3d",
        "kind": "image",
        "unit": "generation", "raw_cents": 37.5,
        "prompt_optional": True,
    },
    "rodin25_text": {
        "label": "Rodin 2.5 Text to 3D", "provider": "fal",
        "endpoint": "fal-ai/hyper3d/rodin/v2.5/text-to-3d",
        "kind": "text",
        "unit": "generation", "raw_cents": 40.0,
    },
    "rodin25_image": {
        "label": "Rodin 2.5 Image to 3D", "provider": "fal",
        "endpoint": "fal-ai/hyper3d/rodin/v2.5",
        "kind": "image",
        "unit": "generation", "raw_cents": 40.0,
        "prompt_optional": True,
    },
    "rodin25_fast": {
        "label": "Rodin 2.5 Fast Image to 3D", "provider": "fal",
        "endpoint": "fal-ai/hyper3d/rodin/v2.5/fast",
        "kind": "image",
        "unit": "generation", "raw_cents": 10.0,
        "prompt_optional": True,
    },
}


# APIMODELS (2026-12-23): one pay as you go key routes
# six more 3D models on a single endpoint,
# POST https://api.apimodels.app/v1/3d/generations, with
# the model id in the body and the task polled on the
# same address. Prices read from APIMODELS' own docs
# that day (apimodels.app/docs/tripo-3d and
# apimodels.app/docs/hunyuan-3d), each lane flat priced
# at the endpoint's default settings, and the default
# there is textured, so each lane's raw figure is its
# textured price for its input kind. The untextured
# draft prices sit below the lane prices and wait for a
# settings pass: Tripo H3.1 drafts at $0.14 from words
# and $0.28 from a picture, Hunyuan 3D 3.6 Flash at
# $0.30 from words and $0.20 from a picture, the rest in
# the same docs tables. Failed generations are never
# charged by this provider, and a parameter error is
# refused before any charge, so a failed job costs the
# house nothing on these lanes. Tripo H3.5 already
# stands on the shelf through fal at $0.40 raw, cheaper
# than APIMODELS' $0.56, so the APIMODELS H3.5 pair is
# wired as the alternate route and stays out of the
# picker: one model, one listed row, the standing rule.
# Hunyuan 3D 3.6 is a newer model than fal's Hunyuan3D
# v3, not the same model twice, so both stand listed.
APIMODELS_THREED_LANES = {
    "apimodels_tripo_h31_text": {
        "label": "Tripo H3.1 Text to 3D",
        "provider": "apimodels",
        "endpoint": "tripo-h3.1",
        "kind": "text",
        "unit": "generation", "raw_cents": 28.0,
    },
    "apimodels_tripo_h31_image": {
        "label": "Tripo H3.1 Image to 3D",
        "provider": "apimodels",
        "endpoint": "tripo-h3.1",
        "kind": "image",
        "unit": "generation", "raw_cents": 42.0,
        "prompt_optional": True,
    },
    "apimodels_tripo_h35_text": {
        "label": "Tripo H3.5 Text to 3D",
        "provider": "apimodels",
        "endpoint": "tripo-h3.5",
        "kind": "text",
        "unit": "generation", "raw_cents": 56.0,
        "picker_listed": False,
    },
    "apimodels_tripo_h35_image": {
        "label": "Tripo H3.5 Image to 3D",
        "provider": "apimodels",
        "endpoint": "tripo-h3.5",
        "kind": "image",
        "unit": "generation", "raw_cents": 56.0,
        "prompt_optional": True,
        "picker_listed": False,
    },
    "apimodels_tripo_p1_text": {
        "label": "Tripo P1 Text to 3D",
        "provider": "apimodels",
        "endpoint": "tripo-p1",
        "kind": "text",
        "unit": "generation", "raw_cents": 56.0,
    },
    "apimodels_tripo_p1_image": {
        "label": "Tripo P1 Image to 3D",
        "provider": "apimodels",
        "endpoint": "tripo-p1",
        "kind": "image",
        "unit": "generation", "raw_cents": 70.0,
        "prompt_optional": True,
    },
    "apimodels_tripo_p2_text": {
        "label": "Tripo P2 Text to 3D",
        "provider": "apimodels",
        "endpoint": "tripo-p2",
        "kind": "text",
        "unit": "generation", "raw_cents": 154.0,
    },
    "apimodels_tripo_p2_image": {
        "label": "Tripo P2 Image to 3D",
        "provider": "apimodels",
        "endpoint": "tripo-p2",
        "kind": "image",
        "unit": "generation", "raw_cents": 154.0,
        "prompt_optional": True,
    },
    "apimodels_hunyuan36_text": {
        "label": "Hunyuan 3D 3.6 Text to 3D",
        "provider": "apimodels",
        "endpoint": "hunyuan-3d-3.6",
        "kind": "text",
        "unit": "generation", "raw_cents": 140.0,
    },
    "apimodels_hunyuan36_image": {
        "label": "Hunyuan 3D 3.6 Image to 3D",
        "provider": "apimodels",
        "endpoint": "hunyuan-3d-3.6",
        "kind": "image",
        "unit": "generation", "raw_cents": 140.0,
        "prompt_optional": True,
    },
    "apimodels_hunyuan36_flash_text": {
        "label": "Hunyuan 3D 3.6 Flash Text to 3D",
        "provider": "apimodels",
        "endpoint": "hunyuan-3d-3.6-flash",
        "kind": "text",
        "unit": "generation", "raw_cents": 60.0,
    },
    "apimodels_hunyuan36_flash_image": {
        "label": "Hunyuan 3D 3.6 Flash Image to 3D",
        "provider": "apimodels",
        "endpoint": "hunyuan-3d-3.6-flash",
        "kind": "image",
        "unit": "generation", "raw_cents": 50.0,
        "prompt_optional": True,
    },
}
THREED_LANES.update(APIMODELS_THREED_LANES)


def threed_lane_price(lane_id: str, owner: bool = False):
    """(raw provider cost, customer debit) in cents for one
    3D generation: every 3D lane is flat priced per job, so
    the quote and the create read the same figure."""
    raw = float(THREED_LANES[lane_id]["raw_cents"])
    if owner:
        return raw, raw
    return raw, raw * FRONTIER_MIN_MARKUP


def threed_lane_charge_cents(lane_id: str, owner: bool = False) -> float:
    """The exact cents one 3D job debits, on the exact
    ledger like every other shelf."""
    _raw, debit = threed_lane_price(lane_id, owner=owner)
    return exact_cents(debit)
