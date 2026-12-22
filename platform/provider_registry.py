"""The permanent Moonfactory provider registry and routing engine.

Built December 22, 2026 from the closed provider audit's final
package plus the owner's implementation handoff. This module is
the routing layer the audit's implementation plan named first:
one registry entry per product and route, carrying its price
shape, capability vector, evidence class, and channel identity,
and a router that picks the cheapest COMPATIBLE route for a
request.

Standing rules encoded here (owner, permanent):

* Funding affects runtime eligibility ONLY. Every viable route
  is registered regardless of balance; a balance is consulted at
  route time, and a top-up restores eligibility automatically
  because eligibility is a pure function of the balances handed
  in -- there is no cached state to redeploy.
* Evidence classes never merge: actual charges, account quotes,
  public leads, and code estimates stay separate fields. A
  public lead is never auto-selected; it is reported as a lead.
* A route with no resolved endpoint cannot claim a saving.
* Compatibility requires a matched model, operation, build,
  required inputs, controls, resolution, sound, duration, and
  output count. Missing metadata makes a route UNVERIFIED for
  that dimension, never assumed-compatible.
* Uncertain identities stay separate (the Wan 2.6 Flash and
  Kling 3.0 splits). The router never merges products.
* Owner restrictions: the standard Seedream 5.0 Pro lane is
  pinned to its current route (the uncensored lane ranks
  independently); MAGI-2 is never chased to a cheaper route;
  Meta Muse products are legal-restricted (Meta resale barred,
  Muse Video 2 barred for Texas) and never routed.
* FrameHush channels 58 and 60 are DISABLED candidates: built,
  registered, never active. BeatAPI stays the route for
  compatible Seedance 2.6 / 2.6 Flash requests on main.

STOP BEFORE ACTIVATION: route_request() runs in shadow mode.
It always returns the revision's current dispatch route as the
selection, and reports what the cheapest compatible verified
route WOULD be. Nothing in this module submits, polls, charges,
or calls a provider.

Data lives in provider_registry_data/ (built by
build_provider_registry.py from the audit snapshot; rebuild
there, never by hand).
"""

import json
from dataclasses import dataclass, field
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent / "provider_registry_data"

# ------------------------------------------------------------------
# owner restrictions and pins (standing rules, named in one place)
# ------------------------------------------------------------------

# Lane pinned to its current dispatch route at lane level. The
# uncensored twin lane is a different lane and ranks on its own.
PINNED_LANES = {"seedream5pro"}

# Lanes the router never chases to a cheaper route.
NO_CHASE_LANES = {"magi2"}

# Products under legal restriction: never routed, never
# recommended. Meta's Muse family carries the catalog's
# "meta-muse" product-id prefix (the catalog's maker column is
# blank for these records; the prefix and the meta/muse route
# keys are the identity). Matched at load time so the rule
# survives catalog rebuilds; the matched set is reported in
# Registry.restricted_products for review.
LEGAL_RESTRICTION_ID_PREFIXES = ("meta-muse-",)

# FrameHush channels implemented as disabled candidates.
DISABLED_CHANNELS = {"#58", "#60"}

# The six channel-60 video-mode jobs (Main_candidates j269-j274)
# are quarantined: channel 60 accepts video references but
# excludes edits and extensions, and the operation those jobs
# represent is not established. Encoded as a capability rule on
# the channel, not as job numbers.
CHANNEL_60_QUARANTINED_MODES = {"video"}

# Wan 2.6 Flash: the captured VidLab schema for wan-2-6-flash
# requires an image (images.required=true, max 1) and has no
# prompt-only mode, while the main revision dispatches text jobs
# to it. That dispatch is a recorded conflict: the router flags
# it and never recommends the route for a request that carries
# no image. The ToAPIs image/reference modes are unaffected.
REQUIRED_IMAGE_DISPATCH_CONFLICTS = {("wan26_flash", "text"),
                                     ("wan26_flash", "video")}

_MODE_OPS_VIDEO = {"text": {"t2v"}, "image": {"i2v"},
                   "reference": {"r2v"}, "video": {"v2v"}}
_MODE_OPS_IMAGE = {"text": {"t2i"}, "image": {"i2i"}}
_PER_SECOND_UNITS = {"second", "seconds", "per_second",
                     "processing_second", "audio_second"}
_PER_IMAGE_UNITS = {"image", "images", "per_image"}
_FLAT_UNITS = {"execution", "per-run", "per_run", "job", "request",
               "per_request", "requests", "per_job", "generation",
               "generations", "per-output-file"}
# "1000 characters " (trailing space) rode along in the first
# build as a workaround for two padded source rows; the builder
# now normalizes charge units at the source (defect fix,
# Dec 22, 2026), so the padded form is gone from the set.
_PER_1000_CHARS_UNITS = {"1000 characters",
                         "per_1k_chars", "character", "1K characters"}


# ------------------------------------------------------------------
# request
# ------------------------------------------------------------------

@dataclass
class Request:
    """One generation request, in the exact shape that would be
    sent to the selected adapter."""
    lane_id: str
    revision: str = "main"          # "main" | "branch"
    mode: str = "text"              # text|image|reference|video
    resolution: str = ""            # "720p" | "1080p" | "4K" | "2K" ...
    audio: str = "unspecified"      # on|off|unspecified
    output_seconds: float = 0.0
    input_seconds: float = 0.0      # reference video seconds
    reference_kind: str = "none"    # none|image|video|audio|
                                    # first_frame|frame_pair|edit|extend
    controls: frozenset = frozenset()   # control names the job uses
    output_count: int = 1
    chars: int = 0                  # text length for character-billed
                                    # audio (TTS / voice) requests
    has_image_input: bool = False


# ------------------------------------------------------------------
# registry
# ------------------------------------------------------------------

class Registry:
    def __init__(self, data_dir=DATA_DIR):
        d = Path(data_dir)
        self.meta = json.loads((d / "meta.json").read_text())
        self.products = {p["id"]: p
                         for p in json.loads((d / "products.json")
                                             .read_text())}
        self.routes = json.loads((d / "routes.json").read_text())
        self.quotes = json.loads((d / "quotes.json").read_text())
        self.lanes = json.loads((d / "lanes.json").read_text())
        self.channels = json.loads((d / "channels.json").read_text())
        self.supplemental = json.loads(
            (d / "supplemental_routes.json").read_text())
        self.balance_snapshot = json.loads(
            (d / "balances.json").read_text())
        self._quotes_by_product = {}
        for q in self.quotes:
            self._quotes_by_product.setdefault(q["product"], []) \
                .append(q)
        self._route_keys_folded = {r["key"].casefold()
                                   for r in self.routes}
        # Identity links (builder-recorded, Dec 22, 2026):
        # product ids that endpoint evidence shows are the
        # SAME build as a lane's own product, sold through an
        # alternative provider (grok_imagine's fal routes are
        # the grok lane's build; the fal v1.2 Omni Flash
        # routes are omni12's build). Their quotes compete as
        # routes of the one lane at their own evidence class.
        self.identity_links = self.lanes.get("identity_links", {})
        self._lane_product = {}
        for key, cc in self.lanes.get("_code_costs", {}).items():
            rev, lane, _mode = key.split("|")[:3]
            self._lane_product.setdefault((rev, lane), cc["product"])
        self.restricted_products = {
            pid for pid in self.products
            if pid.startswith(LEGAL_RESTRICTION_ID_PREFIXES)}

    # -- inventory answers ------------------------------------------

    def classification_counts(self):
        """Product counts by record kind and owner state. The
        customer-facing model count is derived from
        unique_model_build records only; quality tiers, operation
        and endpoint records, workflows, and non-model records are
        classified separately and never inflate it."""
        kinds, states = {}, {}
        for p in self.products.values():
            kinds[p["kind"]] = kinds.get(p["kind"], 0) + 1
            states[p["state"]] = states.get(p["state"], 0) + 1
        return {"by_kind": kinds, "by_state": states,
                "unique_model_builds": kinds.get("unique_model_build", 0),
                "total_records": len(self.products)}

    def lane(self, revision, lane_id):
        return self.lanes.get(revision, {}).get(lane_id)

    def lane_product(self, revision, lane_id):
        return self._lane_product.get((revision, lane_id))

    def lane_products(self, revision, lane_id):
        """The lane's own product plus any identity-linked
        products (same build, alternative provider; see
        IDENTITY_RESOLUTIONS in the builder). Quotes for every
        product in this list compete as routes of the lane."""
        out = []
        own = self.lane_product(revision, lane_id)
        if own:
            out.append(own)
        for pid in self.identity_links.get(lane_id, []):
            if pid not in out:
                out.append(pid)
        return out

    def route_registered(self, route_key):
        """True when a route key is in the registry's route
        inventory (case-insensitive on the provider segment,
        which the inventory records in mixed case)."""
        return bool(route_key) \
            and route_key.casefold() in self._route_keys_folded

    def current_route(self, revision, lane_id, mode, resolution=""):
        """The route the lane's dispatch code selects for this
        mode and resolution. Resolution-level dispatch resolves
        the way app.py's provider_for() does: a mode override
        governs every resolution (the builder records no
        resolution routes for such modes), then the lane's
        MODEL_PROVIDER_OVERRIDES entry for the resolution, then
        the mode's base route. The first build never consulted
        the overrides, so the router named the base provider
        for configurations the application dispatches elsewhere
        (defect fix, Dec 22, 2026: Seedance 2.0 at 720p is
        UnificAlly, Kling 4 at 4K is UnificAlly, Grok at 720p
        is ToAPIs). A mode whose endpoint is itself keyed by
        resolution (LongCat) resolves through its
        resolution_endpoints table."""
        lane = self.lane(revision, lane_id)
        if not lane:
            return None
        m = lane["modes"].get(mode)
        if not m:
            return None
        if resolution:
            rr = ((lane.get("resolution_routes") or {}).get(mode)
                  or {}).get(resolution)
            if rr is not None:
                return {"provider": rr["provider"],
                        "endpoint": rr["endpoint"],
                        "endpoint_source": rr.get(
                            "endpoint_source", "unresolved"),
                        "route_key":
                            f"{rr['provider']}::{rr['endpoint']}"}
        endpoint = m["endpoint"]
        by_res = m.get("resolution_endpoints") or {}
        if by_res:
            endpoint = by_res.get(resolution) \
                or next(iter(by_res.values()), "")
        route = {"provider": m["provider"], "endpoint": endpoint,
                 "endpoint_source": m.get("endpoint_source",
                                          "unresolved"),
                 "route_key": f"{m['provider']}::{endpoint}"}
        if m.get("endpoint_source") == "unsupported":
            # The builder classified this mode unsupported:
            # the application names a provider for it but
            # carries no dispatch endpoint for it anywhere
            # (the LTX 2.5 reference rows). The record says so
            # outright instead of reading as a missing record.
            route["unsupported"] = m.get("unsupported", "")
        return route

    def code_cost(self, revision, lane_id, mode, resolution, audio):
        """The code-estimate cost for a job shape, with the 116
        input-duration corrections applied (final package table).
        Image/audio lanes record mode '' in that table.

        An 'unspecified' audio posture (the request carries no
        sound toggle) falls back to the recorded postures when
        they all price the shape identically -- the posture
        then demonstrably does not move the price -- and to
        nothing when they disagree, because an absent toggle
        does not establish which posture bills (defect fix,
        Dec 22, 2026)."""
        cc = self.lanes.get("_code_costs", {})
        for m in (mode, ""):
            row = cc.get("|".join([revision, lane_id, m,
                                   resolution, audio]))
            if row:
                return row
        if audio == "unspecified":
            agreed = []
            for m in (mode, ""):
                rows = [cc.get("|".join([revision, lane_id, m,
                                          resolution, a]))
                        for a in ("on", "off")]
                rows = [r for r in rows if r]
                if rows and all(
                        r["cost_usd"] == rows[0]["cost_usd"]
                        and r.get("per_second_usd")
                        == rows[0].get("per_second_usd")
                        for r in rows):
                    agreed.append(rows[0])
            if agreed:
                return agreed[0]
        return None

    def funding(self, balances=None):
        """Provider funding view. `balances` overrides the audit
        snapshot: {provider: {"spendable_usd": float,
        "billing_set_up": bool, "free_allowance": bool}}."""
        snap = self.balance_snapshot.get("providers", {})
        if balances is None:
            return snap
        merged = dict(snap)
        merged.update(balances)
        return merged


def runtime_eligible(provider, cost_usd, funding):
    """Funding decides runtime eligibility only. Returns
    (eligible, reason, established). 'Established' means the
    funding picture is actually known: a funding record
    exists, billing is set up, and a recorded balance covers
    the quote (or the route sits inside a free allowance).
    A provider with no funding record is 'unknown', not
    blocked: the registry never removes a route over funding,
    and the candidate stays on the record for engineering --
    but unknown is NOT established, and a switch is never
    recommended on an unknown funding picture (defect fix,
    Dec 22, 2026: Jack's review probes showed synthetic
    quotes with unknown funding still recommended). A top-up
    restores eligibility automatically because this is a
    pure function of the balances handed in."""
    rec = funding.get(provider.casefold())
    if rec is None:
        return True, "no funding record; eligibility unknown", False
    if rec.get("free_allowance"):
        return True, "inside the provider's free allowance", True
    if cost_usd is None:
        return True, ("no priced quote to test against the "
                      "balance"), False
    if not rec.get("billing_set_up", True):
        return False, ("billing is not set up on the provider "
                       "account"), True
    bal = rec.get("spendable_usd")
    if bal is None:
        return True, ("balance not recorded; eligibility "
                      "unknown"), False
    if bal >= cost_usd:
        return True, (f"balance ${bal:.2f} covers the "
                      f"${cost_usd:.2f} quote"), True
    return False, (f"balance ${bal:.2f} is below the "
                   f"${cost_usd:.2f} quote"), True


# ------------------------------------------------------------------
# price shapes
# ------------------------------------------------------------------

def price_quote(quote, req):
    """Price one quote record for the exact request. Returns
    (cost_usd | None, reason). Input billing is honored per the
    quote's captured shape; an unknown input-billing shape with
    input seconds attached is unresolved, never assumed free."""
    unit = quote["charge_unit"]
    price = quote["unit_price_usd"]
    if price is None:
        return None, "quote carries no unit price"
    if unit in _PER_SECOND_UNITS:
        if quote["ref_billing_min_ratio"] and req.input_seconds:
            # VidLab's captured reference-billing rule: billed
            # seconds = max(output + reference seconds (with the
            # model's rounding), ceil(min ratio x output)) at the
            # +video_input rate -- the shape these quote rows carry.
            import math
            raw = req.output_seconds + req.input_seconds
            floor = quote["ref_billing_min_ratio"] * req.output_seconds
            if quote["ref_billing_rounding"] == "ceil":
                floor = math.ceil(floor)
            billable = max(raw, floor)
        elif quote["input_billing"] == "output_only":
            billable = req.output_seconds
        elif req.input_seconds:
            return None, ("input billing shape unverified and the "
                          "request carries input seconds")
        else:
            billable = req.output_seconds
        cost = price * billable
    elif unit in _PER_IMAGE_UNITS:
        cost = price * req.output_count
    elif unit in _PER_1000_CHARS_UNITS:
        if not req.chars:
            return None, "character-billed quote needs the " \
                         "request's character count"
        cost = price * req.chars / 1000.0
    elif unit in _FLAT_UNITS:
        cost = price
    else:
        return None, f"charge unit {unit!r} needs an estimator " \
                     "this build does not carry"
    if quote["minimum_usd"]:
        cost = max(cost, quote["minimum_usd"])
    return cost, ""


# FrameHush channel capability/price tables, structured from the
# Dec 22, 2026 signed-in capture (channels.json keeps the raw
# record; these are the two channels the handoff implements).
FRAMEHUSH_CHANNELS = {
    "#58": {
        "product": "seedance-2-6-flash",
        "rates": {"720p": 0.016, "1080p": 0.069},
        "rates_with_video": {"720p": 0.032, "1080p": 0.14},
        "duration_bounds": (4, 30),
        "excluded_reference_kinds": set(),
        "quarantined_modes": set(),
        # generate_audio exists in the captured guide, but the
        # branch lane controls expose seed alone, so an explicit
        # audio on/off request cannot be demonstrated to reach a
        # supported payload: unverified, per the handoff.
        "audio_control_verified": False,
    },
    "#60": {
        "product": "seedance-2-6",
        "rates": {"720p": 0.05, "1080p": 0.08, "4K": 0.10},
        "rates_with_video": {},   # no doubled rate; output only
        "duration_bounds": (4, 30),
        # first frame / first + last frame, edit and extend are
        # NOT supported on this channel.
        "excluded_reference_kinds": {"first_frame", "frame_pair",
                                     "edit", "extend"},
        "quarantined_modes": set(CHANNEL_60_QUARANTINED_MODES),
        "audio_control_verified": False,
    },
}


def price_framehush(channel_id, req):
    spec = FRAMEHUSH_CHANNELS[channel_id]
    rate = spec["rates"].get(req.resolution)
    if rate is None:
        return None, f"channel {channel_id} has no {req.resolution} tier"
    if req.reference_kind == "video" or \
            (req.mode == "video" and req.input_seconds):
        rate = spec["rates_with_video"].get(req.resolution, rate)
    # both channels bill output seconds only; input seconds free
    return rate * req.output_seconds, ""


# ------------------------------------------------------------------
# compatibility
# ------------------------------------------------------------------

def check_quote_compatible(quote, req, category):
    """Strict compatibility for a quote-backed candidate.
    Returns (status, reasons, losses): status is 'compatible',
    'unverified', or 'incompatible'."""
    reasons, losses = [], []
    ops = (_MODE_OPS_IMAGE if category == "image"
           else _MODE_OPS_VIDEO).get(req.mode, set())
    if quote["op_set"]:
        if not (set(quote["op_set"]) & ops):
            return "incompatible", \
                [f"operation mismatch: quote covers "
                 f"{'/'.join(quote['op_set'])}, request is {req.mode}"], []
    else:
        reasons.append("operation unverified on the quote record")
    if quote["resolution"]:
        if quote["resolution"] not in (req.resolution, "any"):
            return "incompatible", \
                [f"resolution mismatch: quote is "
                 f"{quote['resolution']}, request is {req.resolution}"], []
    else:
        reasons.append("resolution unverified on the quote record")
    if req.audio in ("on", "off"):
        qa = quote["audio"]
        if qa == req.audio or qa == "any":
            pass
        elif qa in ("", "any"):
            reasons.append("audio coverage unverified on the quote")
        elif not qa:
            reasons.append("audio coverage unverified on the quote")
        else:
            return "incompatible", \
                [f"audio mismatch: quote is {qa}, request is "
                 f"{req.audio}"], []
    if quote["requires_image"] and not req.has_image_input \
            and req.mode in ("text", "video"):
        return "incompatible", \
            ["the route requires an image input the request "
             "does not carry"], []
    if quote["future_only"]:
        reasons.append("quote is future-dated only")
    if reasons:
        return "unverified", reasons, losses
    return "compatible", [], losses


def check_framehush_compatible(channel_id, req):
    spec = FRAMEHUSH_CHANNELS[channel_id]
    if req.mode in spec["quarantined_modes"]:
        return "incompatible", \
            [f"channel {channel_id} {req.mode} jobs are quarantined "
             "until the operation is established (a reference video "
             "is distinct from a video edit)"], []
    if req.reference_kind in spec["excluded_reference_kinds"]:
        return "incompatible", \
            [f"channel {channel_id} does not support "
             f"{req.reference_kind}"], []
    lo, hi = spec["duration_bounds"]
    if req.output_seconds and not (lo <= req.output_seconds <= hi):
        return "incompatible", \
            [f"duration {req.output_seconds}s is outside the "
             f"channel's {lo}-{hi}s bounds"], []
    if req.audio in ("on", "off") and not spec["audio_control_verified"]:
        return "unverified", \
            ["audio control unverified: the captured description "
             "is general and the lane controls expose seed alone, "
             "so an explicit audio on/off request cannot be "
             "demonstrated to reach a supported payload"], []
    if req.resolution not in spec["rates"]:
        return "incompatible", \
            [f"channel {channel_id} has no {req.resolution} tier"], []
    return "compatible", [], []


# ------------------------------------------------------------------
# routing
# ------------------------------------------------------------------

@dataclass
class Decision:
    request: Request
    current: dict                 # the revision's dispatch route
    selected: dict                # shadow mode: always `current`
    recommended: dict = None      # cheapest verified candidate
    alternatives: list = field(default_factory=list)
    leads: list = field(default_factory=list)
    conflicts: list = field(default_factory=list)
    notes: list = field(default_factory=list)


def _current_price(cc, req):
    """The current route's price for THIS request shape.

    The code-cost table records one fixture shape per lane,
    mode, resolution and audio posture. A fixture that bills
    output seconds only carries its per-second rate (the
    builder derives it), and the price scales to the requested
    duration: LTX 2.3 at 1080p is $0.48 at 6 seconds, $0.64 at
    8 and $0.80 at 10. The first build quoted the fixture cost
    verbatim at every duration (defect fix, Dec 22, 2026). A
    fixture that bills input seconds is shape-bound: at any
    other shape its price is not established, and the router
    says so instead of scaling it wrong. With no duration on
    the request, the fixture shape stands as recorded."""
    if cc is None:
        return None, ""
    out = float(req.output_seconds or 0)
    inp = float(req.input_seconds or 0)
    f_out = float(cc.get("output_seconds") or 0)
    f_in = float(cc.get("input_seconds") or 0)
    per = cc.get("per_second_usd")
    if out and f_out and per is not None and not f_in and not inp:
        return round(per * out, 6), ""
    if out and f_out and (abs(out - f_out) > 1e-9
                          or abs(inp - f_in) > 1e-9):
        return None, ("current route price is recorded at a "
                      "different shape (its billing formula is "
                      "not a per-second rate that scales); not "
                      "established for this request shape")
    return cc["cost_usd"], ""


# Source statuses that mean a route is not enabled. A quote
# whose source record carries one of these never grounds a
# recommendation, whatever its price (defect fix, Dec 22,
# 2026: a synthetic quote marked paused was recommended).
_DISABLED_SOURCE_STATUSES = {"paused", "disabled", "suspended",
                             "retired", "inactive", "off"}


def route_request(reg, req, balances=None, activation=False,
                  current_price_usd=None):
    """Route one request in shadow mode. With activation=False
    (the only mode this build ships), `selected` is always the
    revision's current dispatch route: fallback parity with
    today's behavior is structural, not a test artifact.

    `current_price_usd` lets the application bridge hand in
    the current route's price computed by the application's
    own pricing functions (pricing.per_second_estimate's raw
    basis, pricing.flat_clip_raw_cents for flat lanes) for the
    exact request shape. The audit's code-cost table records
    one fixture shape per lane and cannot price every
    accepted shape; when the bridge supplies the application
    price it governs, marked evidence class
    'application_pricing', and the table remains the fallback
    for standalone use."""
    if activation:
        raise ValueError("activation is not authorized in this "
                         "build; the router runs in shadow mode")
    funding = reg.funding(balances)
    lane = reg.lane(req.revision, req.lane_id)
    if lane is None:
        raise KeyError(f"lane {req.lane_id!r} not in the "
                       f"{req.revision} revision registry")
    category = lane["category"]
    product = reg.lane_product(req.revision, req.lane_id)
    cur = reg.current_route(req.revision, req.lane_id, req.mode,
                            req.resolution)
    cc = reg.code_cost(req.revision, req.lane_id, req.mode,
                       req.resolution, req.audio)
    cur_price, cur_price_note = _current_price(cc, req)
    evidence = "code_estimate" if cc else None
    if current_price_usd is not None:
        cur_price = float(current_price_usd)
        cur_price_note = ""
        evidence = "application_pricing"
    current = dict(cur or {})
    current.update({
        "price_usd": cur_price,
        "evidence_class": evidence,
        "product": product,
    })
    dec = Decision(request=req, current=current, selected=dict(current))
    if cur_price_note:
        dec.notes.append(cur_price_note)
    if cur and cur.get("unsupported"):
        dec.notes.append(
            f"{req.lane_id} {req.mode} is classified "
            "unsupported: the application carries no dispatch "
            "endpoint for this mode and refuses it at "
            "validation; the record is kept for engineering "
            "and never routed")

    if (req.lane_id, req.mode) in REQUIRED_IMAGE_DISPATCH_CONFLICTS \
            and not req.has_image_input:
        dec.conflicts.append(
            f"{req.lane_id} {req.mode} dispatch targets an endpoint "
            "whose captured schema requires an image, and the "
            "request carries none; the dispatch is left as-is and "
            "flagged, never silently rerouted")
    if product in reg.restricted_products:
        dec.notes.append("product is legal-restricted; it stays on "
                         "its current route and is never a candidate")
        return dec
    if req.lane_id in PINNED_LANES:
        dec.notes.append("lane is pinned to its current route at "
                         "lane level (owner rule); alternatives are "
                         "reported but never recommended")
    if req.lane_id in NO_CHASE_LANES:
        dec.notes.append("lane is never chased to a cheaper route "
                         "(owner rule)")

    candidates = []

    # -- quote-backed candidates for the lane's product -----------
    # Identity-linked products (same build, alternative
    # provider) compete as routes of this lane too, at their
    # own evidence class.
    _quote_pool = []
    for _pid in reg.lane_products(req.revision, req.lane_id):
        _quote_pool.extend(reg._quotes_by_product.get(_pid, []))
    for q in _quote_pool:
        # The FrameHush #58/#60 quote rows are the disabled
        # channels in flat form; the structured channel candidates
        # below carry their capability rules (exclusions,
        # quarantine, audio), so the flat rows never compete as
        # ordinary candidates.
        if q["provider"] == "FrameHush" and \
                q["endpoint"].split(" ")[0] in DISABLED_CHANNELS:
            continue
        route_key = f"{q['provider'].casefold()}::{q['endpoint']}"
        if cur and route_key == cur["route_key"]:
            candidates.append({
                "route_key": route_key, "provider": q["provider"],
                "endpoint": q["endpoint"], "status": "same_endpoint",
                "evidence_class": q["evidence_class"],
                "price_usd": None,
                "reasons": ["candidate is the current dispatch "
                            "endpoint; same-endpoint parity, no "
                            "saving can be claimed"]})
            continue
        status, reasons, losses = check_quote_compatible(q, req,
                                                         category)
        price, price_reason = (None, "")
        if status == "compatible":
            price, price_reason = price_quote(q, req)
            if price is None:
                status, reasons = "unverified", [price_reason]
        cand = {"route_key": route_key, "provider": q["provider"],
                "endpoint": q["endpoint"], "status": status,
                "evidence_class": q["evidence_class"],
                "source_status": q.get("source_status", ""),
                "price_usd": price, "reasons": reasons,
                "losses": losses, "quote_id": q["id"]}
        if q["evidence_class"] == "public_lead":
            cand["status"] = "lead" if status == "compatible" \
                else status
            dec.leads.append(cand)
        else:
            candidates.append(cand)

    # -- FrameHush disabled candidates (main revision only; on ---
    # -- branch they are the current dispatch, not candidates) ---
    if req.revision == "main" and product in (
            "seedance-2-6-flash", "seedance-2-6"):
        for cid, spec in FRAMEHUSH_CHANNELS.items():
            if spec["product"] != product:
                continue
            status, reasons, _losses = check_framehush_compatible(cid, req)
            price = None
            if status in ("compatible", "unverified"):
                price, _ = price_framehush(cid, req)
            candidates.append({
                "route_key": f"framehush::{cid}",
                "provider": "FrameHush", "endpoint": cid,
                "status": "disabled_candidate",
                "evidence_class": "account_quote",
                "price_usd": price,
                "reasons": reasons + ["channel is a disabled "
                                      "candidate: built and "
                                      "registered, never active"],
                "compatibility": status})

    # -- recommendation: cheapest compatible account-quote route --
    # -- that is REGISTERED in the route inventory, ENABLED, -----
    # -- endpoint-resolved on both sides, runtime-eligible on ---
    # -- an ESTABLISHED funding picture, cheaper than the -------
    # -- current route, and not barred by a pin / no-chase / ----
    # -- restriction. Every disqualifier is independent and -----
    # -- recorded on the candidate; a disqualified candidate -----
    # -- stays in alternatives for engineering, never as a -------
    # -- recommendation (defect fix, Dec 22, 2026: synthetic -----
    # -- quotes with a blank endpoint, a paused source status, ---
    # -- an unregistered route, or unknown funding were all ------
    # -- recommended by the previous build). ----------------------
    best = None
    for cand in candidates:
        if cand["status"] == "same_endpoint":
            dec.alternatives.append(cand)
            continue
        if cand["status"] == "disabled_candidate":
            dec.alternatives.append(cand)
            continue
        if cand.get("compatibility", cand["status"]) != "compatible" \
                and cand["status"] != "compatible":
            dec.alternatives.append(cand)
            continue
        if cand["price_usd"] is None:
            dec.alternatives.append(cand)
            continue
        disqualifier = None
        if not cand["endpoint"]:
            disqualifier = (
                "endpoint_missing",
                "the candidate route carries no endpoint; a "
                "route with no resolved endpoint cannot be "
                "recommended")
        elif not reg.route_registered(cand["route_key"]):
            disqualifier = (
                "route_not_registered",
                "the candidate route is not in the registry's "
                "route inventory; only a registered route can "
                "be recommended")
        elif (cand.get("source_status") or "").strip().casefold() \
                in _DISABLED_SOURCE_STATUSES:
            disqualifier = (
                "route_not_enabled",
                f"the candidate's source status is "
                f"{cand.get('source_status')!r}; a route that "
                "is not enabled cannot be recommended")
        if disqualifier:
            cand["status"] = disqualifier[0]
            cand.setdefault("reasons", []).append(disqualifier[1])
            dec.alternatives.append(cand)
            continue
        ok, why, established = runtime_eligible(
            cand["provider"], cand["price_usd"], funding)
        cand.setdefault("reasons", []).append(f"funding: {why}")
        if not ok:
            cand["status"] = "runtime_ineligible"
            dec.alternatives.append(cand)
            continue
        if not established:
            cand["status"] = "eligibility_not_established"
            cand["reasons"].append(
                "runtime eligibility is not established: the "
                "funding picture for this provider is unknown, "
                "so no savings claim can rest on it")
            dec.alternatives.append(cand)
            continue
        if best is None or cand["price_usd"] < best["price_usd"]:
            if best is not None:
                dec.alternatives.append(best)
            best = cand
        else:
            dec.alternatives.append(cand)
    if best is not None:
        if req.lane_id in PINNED_LANES or req.lane_id in NO_CHASE_LANES:
            best["status"] = "held_by_owner_rule"
            dec.alternatives.append(best)
        elif product in reg.restricted_products:
            best["status"] = "restricted"
            dec.alternatives.append(best)
        elif not (cur or {}).get("endpoint"):
            # A runtime savings claim needs BOTH endpoints:
            # the candidate's (checked above) and the current
            # route's. An unresolved current endpoint means
            # the dispatch being compared against is itself
            # not established.
            best["status"] = "saving_not_established"
            best.setdefault("reasons", []).append(
                "the current route's endpoint is not resolved, "
                "so no switch can be recommended against it")
            dec.alternatives.append(best)
        elif cur_price is None:
            # A saving cannot be claimed against a current
            # price that is not established for this shape.
            best["status"] = "saving_not_established"
            best.setdefault("reasons", []).append(
                "the current route's price is not established "
                "for this request shape, so no saving can be "
                "claimed")
            dec.alternatives.append(best)
        elif best["price_usd"] >= cur_price - 1e-12:
            # Cheapest is not the same as cheaper (defect fix,
            # Dec 22, 2026): the first build recommended the
            # cheapest compatible candidate without ever
            # comparing it to the current route, so an $80
            # alternative could be recommended over a $1.285
            # current route. A recommendation now requires a
            # strictly lower price than the current route's,
            # whatever the funding picture looks like.
            best["status"] = "not_cheaper_than_current"
            best.setdefault("reasons", []).append(
                "not cheaper than the current route; no switch "
                "is recommended")
            dec.notes.append(
                "the cheapest compatible alternative is not "
                "cheaper than the current route; no switch is "
                "recommended")
            dec.alternatives.append(best)
        else:
            best["status"] = "recommended"
            dec.recommended = best
    dec.alternatives.sort(key=lambda c: (c["price_usd"] is None,
                                         c["price_usd"] or 0))
    return dec


def load_registry(data_dir=DATA_DIR):
    return Registry(data_dir)
