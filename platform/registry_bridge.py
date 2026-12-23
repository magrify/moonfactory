"""Bridge between the Moonfactory application and the permanent
provider registry (platform/provider_registry.py).

The registry build (Dec 22, 2026) shipped as a standalone module:
correct data, correct routing rules, and no connection to the
application. This bridge is the connection. app.py imports it the
same way it imports pricing / registry / controls, and calls it
from the surfaces a customer actually touches:

  * the served config (/api/config): picker entries for the
    per-second video lanes are built from the registry's own
    records (registry lanes for the main revision), merged with
    the live pricing rates, so what the picker shows is what the
    registry knows;
  * the quote path (quote_job_core): every per-second quote
    carries the router's shadow decision for that exact request,
    so the cheapest compatible route, the leads, and any owner
    rule notes are computed against the real request;
  * the create path: the same decision is stamped on the job
    record before dispatch, so every job carries the route the
    router saw, the route that actually dispatched, and proof
    they are the same route;
  * validation: lane compatibility questions (a mode the lane
    does not carry, a dispatch conflict) are answered from the
    registry and surfaced as warnings alongside the app's own
    validation, never instead of it.

SHADOW POSTURE (the production boundary): the router is called
with activation=False, always. provider_registry.route_request
raises if activation is ever requested in this build, and this
bridge never requests it. The decision's `selected` route is
therefore structurally the current dispatch route: live traffic
dispatches exactly as it did before the registry existed, and
the decision rides along as data. Turning routing on is a
separate, later change that must remove the engine's own guard.

FAILURE POSTURE: the bridge never breaks the application. If the
registry data is missing or unreadable, every function here
returns None / empty and the app behaves exactly as it did
without the bridge. Registry problems are recorded on the
module (last_error) for diagnostics, never raised into a
customer request.

Standard library only, like the engine it wraps.
"""

import json
from pathlib import Path

import provider_registry as _engine

_REG = None
_LOAD_FAILED = False
last_error = None


def registry():
    """The loaded Registry, or None when it cannot be loaded.
    Loaded lazily, once, from the data directory packaged next
    to this module; the load is attempted again only after a
    reset (tests)."""
    global _REG, _LOAD_FAILED, last_error
    if _REG is not None:
        return _REG
    if _LOAD_FAILED:
        return None
    try:
        _REG = _engine.Registry()
    except Exception as exc:  # data missing or corrupt: the app
        _LOAD_FAILED = True     # must keep serving without it
        last_error = f"{type(exc).__name__}: {exc}"
        return None
    return _REG


def reset():
    """Drop the cached registry (tests and data rebuilds)."""
    global _REG, _LOAD_FAILED, last_error
    _REG = None
    _LOAD_FAILED = False
    last_error = None


def available() -> bool:
    return registry() is not None


# ------------------------------------------------------------------
# request construction: the application's own validated params,
# in the router's shape
# ------------------------------------------------------------------

def request_from_params(lane_id: str, params: dict,
                        revision: str = "main"):
    """Build the router's Request from _api_job_params output
    (the same params the quote and the create path already
    validated), so the router judges the exact composition the
    job will run: same mode, same resolution, same seconds,
    same inputs."""
    controls = params.get("controls") or {}
    audio = "unspecified"
    if isinstance(controls, dict):
        # The application's picked controls key the sound
        # toggle by its control id ("audio"); the provider
        # field name is "generate_audio". Read either.
        for key in ("generate_audio", "audio"):
            if key in controls:
                audio = "on" if controls.get(key) else "off"
                break
    if (params.get("speech_script") or "").strip():
        audio = "on"
    start = bool(params.get("start_image"))
    end = bool(params.get("end_image"))
    ref_images = params.get("reference_image_urls") or []
    ref_videos = params.get("reference_video_urls") or []
    ref_audios = params.get("reference_audio_urls") or []
    if start and end:
        ref_kind = "frame_pair"
    elif start:
        ref_kind = "first_frame"
    elif ref_videos:
        ref_kind = "video"
    elif ref_images:
        ref_kind = "image"
    elif ref_audios:
        ref_kind = "audio"
    else:
        ref_kind = "none"
    return _engine.Request(
        lane_id=lane_id,
        revision=revision,
        mode=params.get("mode") or "text",
        resolution=params.get("resolution") or "",
        audio=audio,
        output_seconds=float(params.get("generated_seconds") or 0),
        input_seconds=float(params.get("reference_video_seconds")
                            or 0),
        reference_kind=ref_kind,
        controls=frozenset(controls.keys())
        if isinstance(controls, dict) else frozenset(),
        chars=int(params.get("chars") or 0),
        has_image_input=bool(start or ref_images),
    )


def _decision_json(dec) -> dict:
    """A Decision as plain JSON-safe data (the dataclass carries
    the Request object; the surfaces carry data)."""
    def clean(route):
        if not route:
            return None
        return {k: v for k, v in route.items()
                if isinstance(v, (str, int, float, bool, type(None)))}
    saving = None
    if dec.recommended and dec.current:
        cur_p = dec.current.get("price_usd")
        rec_p = dec.recommended.get("price_usd")
        if cur_p is not None and rec_p is not None:
            saving = round(cur_p - rec_p, 6)
    return {
        "posture": "shadow",
        "activation": False,
        "current": clean(dec.current),
        "selected": clean(dec.selected),
        "recommended": clean(dec.recommended),
        "saving_usd": saving,
        "alternatives": [clean(a) for a in dec.alternatives],
        "leads": [clean(a) for a in dec.leads],
        "conflicts": list(dec.conflicts),
        "notes": list(dec.notes),
    }


def app_price_usd(lane_id: str, params: dict):
    """The current route's price for this exact request,
    computed by the application's own pricing functions -- the
    shared clip and segment functions the quote path itself
    runs (Dec 22, 2026, finding 1/2/3 fix):

    * a flat per-clip lane prices through
      pricing.flat_clip_raw_cents (the flat cost times the
      segment count for the length, plus its per-second
      companion where the supplier bills one), so a five
      second Vidu Q2 720p clip is $0.3005 at every audio
      posture, exactly as the application prices it;
    * a per-second lane with a billing variant (audio
      postures, route splits, reference-video rates) prices
      through pricing._video_billing_snapshot, the segment
      function _quote_for's estimate is built on, taking the
      snapshot's raw provider rates (Moonfactory's uniform
      post cost is not a provider price and never enters a
      route comparison);
    * any other per-second lane prices at the provider rate
      table's rate for the billed seconds, the same rate the
      registry's rate-table checks compare against
      (FramePack at five seconds and 720p is $0.25).

    Returns None when application pricing does not cover the
    shape (an image or audio lane, a missing rate): the
    router then falls back to the registry's code-cost table.
    An absent audio toggle is priced by the application's own
    default for the lane, never by inventing a posture: the
    snapshot machinery reads the controls exactly as the
    quote path hands them over."""
    try:
        import pricing
    except Exception:
        return None
    resolution = params.get("resolution") or ""
    out = float(params.get("generated_seconds") or 0)
    if not resolution or out <= 0:
        return None
    try:
        if pricing.flat_clip_cost_cents(lane_id, resolution) \
                is not None:
            return pricing.flat_clip_raw_cents(
                lane_id, resolution, out) / 100.0
        if lane_id not in pricing.PROVIDER_RATES_CENTS_PER_SECOND:
            return None
        ref = float(params.get("reference_video_seconds") or 0)
        snap = pricing._video_billing_snapshot(
            lane_id, resolution, params.get("mode") or "text",
            params.get("controls") or {}, ref,
            params.get("plan_segments"), out, None)
        if snap is not None:
            first = min(out, float(snap["first_seconds"]))
            cents = (
                first * float(
                    snap["raw_first_output_cents_per_second"])
                + (out - first) * float(
                    snap["raw_output_cents_per_second"])
                + ref * float(
                    snap["raw_input_cents_per_second"]))
            return cents / 100.0
        rates = pricing.rates_for_selection(
            lane_id, resolution,
            params.get("dynamic_range") or "standard")
        rate = pricing._provider_rate_cents(lane_id, resolution,
                                            rates)
        return rate * (out + ref) / 100.0
    except Exception:
        return None


def shadow_decision(lane_id: str, params: dict,
                    balances: dict | None = None):
    """The router's shadow decision for one validated request,
    or None when the registry cannot answer (lane unknown to
    the registry, data unavailable). Activation is never
    requested: provider_registry raises on activation=True in
    this build, and this bridge passes activation=False. The
    current route's price is the application's own pricing
    for the exact request (app_price_usd); the registry's
    code-cost table is the fallback when application pricing
    does not cover the shape."""
    reg = registry()
    if reg is None:
        return None
    try:
        req = request_from_params(lane_id, params)
        dec = _engine.route_request(
            reg, req, balances=balances, activation=False,
            current_price_usd=app_price_usd(lane_id, params))
    except Exception as exc:
        global last_error
        last_error = f"{type(exc).__name__}: {exc}"
        return None
    return _decision_json(dec)


# ------------------------------------------------------------------
# picker / config surface
# ------------------------------------------------------------------

def picker_entry(lane_id: str, revision: str = "main"):
    """The registry's own record for one lane, shaped for the
    served picker: the product it belongs to, the modes it
    carries with their real dispatch endpoints, its catalog
    state, and the owner rules that bind it. None when the
    registry does not know the lane."""
    reg = registry()
    if reg is None:
        return None
    lane = reg.lane(revision, lane_id)
    if lane is None:
        return None
    modes = {}
    for mode, route in sorted(lane.get("modes", {}).items()):
        modes[mode] = {
            "provider": route.get("provider"),
            "endpoint": route.get("endpoint"),
        }
    entry = {
        "lane": lane_id,
        "product": reg.lane_product(revision, lane_id),
        "category": lane.get("category"),
        "state": lane.get("state"),
        "modes": modes,
        "source": "provider_registry",
    }
    if lane_id in _engine.PINNED_LANES:
        entry["owner_rule"] = "pinned"
    if lane_id in _engine.NO_CHASE_LANES:
        entry["owner_rule"] = "no_chase"
    return entry


def picker_entries(lane_ids, revision: str = "main") -> dict:
    """picker_entry for many lanes, keyed by lane id; lanes the
    registry does not know are simply absent."""
    out = {}
    for lane_id in lane_ids:
        entry = picker_entry(lane_id, revision)
        if entry is not None:
            out[lane_id] = entry
    return out


# ------------------------------------------------------------------
# customer-safe projections
# ------------------------------------------------------------------
# The served config, the pricing payload and the quote responses
# are customer surfaces: they never carry supplier names,
# endpoints, route keys or money internals (the rule
# scratch/check_controls_final.py enforces with its PRIVATE word
# list). The full registry records stay server-side: job records
# carry the full decision, and these projections are what the
# customer surfaces attach.

_SUPPLIER_WORDS = (
    "fal", "beatapi", "vidlab", "framehush", "spicyapi",
    "cometapi", "novita", "hotapi", "unifically", "kie",
    "wiro", "piapi", "openrouter", "replicate", "wavespeed",
    "eachlabs", "toapis", "youart", "higgsfield", "supplier",
    "kaggle", "modal",
)


def _customer_safe(text: str) -> bool:
    low = f" {text.lower()} "
    return not any(f" {w} " in low or f"{w}::" in low
                   or f"::{w}" in low for w in _SUPPLIER_WORDS) \
        and not any(w in text.lower() for w in
                    ("fal-ai", "fal.ai", "raw_cost", "raw_cents"))


def picker_entry_served(lane_id: str, revision: str = "main"):
    """The registry record for one lane, projected for the
    customer surfaces: the lane, its category and state, the
    mode names it carries, and its owner rule. No product id
    (supplier-prefixed for some catalogs), no provider, no
    endpoint."""
    entry = picker_entry(lane_id, revision)
    if entry is None:
        return None
    served = {
        "lane": entry["lane"],
        "category": entry["category"],
        "state": entry["state"],
        "modes": sorted(entry["modes"]),
        "source": "provider_registry",
    }
    if "owner_rule" in entry:
        served["owner_rule"] = entry["owner_rule"]
    return served


def picker_entries_served(lane_ids, revision: str = "main") -> dict:
    out = {}
    for lane_id in lane_ids:
        entry = picker_entry_served(lane_id, revision)
        if entry is not None:
            out[lane_id] = entry
    return out


def customer_summary(decision: dict | None) -> dict | None:
    """A shadow decision projected for a quote response: the
    posture, whether a cheaper compatible route exists in the
    registry for this exact composition and what it would save,
    and how much the router considered. No routes, no names."""
    if decision is None:
        return None
    return {
        "posture": decision["posture"],
        "cheaper_route_available":
            decision.get("recommended") is not None,
        "saving_usd": decision.get("saving_usd"),
        "candidates_considered":
            len(decision.get("alternatives") or [])
            + len(decision.get("leads") or []),
        "conflicts": len(decision.get("conflicts") or []),
    }


def catalog_summary() -> dict | None:
    """Registry totals for diagnostics surfaces: product, route
    and quote counts, the OpenRouter reconciliation, and the
    routing posture. None when the registry is unavailable."""
    reg = registry()
    if reg is None:
        return None
    meta = reg.meta
    return {
        "products": len(reg.products),
        "routes": len(reg.routes),
        "quotes": len(reg.quotes),
        "lanes_main": len(reg.lanes.get("main", {})),
        "openrouter_reconciled":
            meta.get("openrouter_reconciliation", {}).get("count"),
        "routing_posture": "shadow",
        "activation": False,
    }


# ------------------------------------------------------------------
# validation surface
# ------------------------------------------------------------------

def lane_warnings(lane_id: str, params: dict,
                  revision: str = "main") -> list:
    """Registry compatibility warnings for one validated
    request: dispatch conflicts the registry knows about (a
    text dispatch whose captured endpoint requires an image)
    and modes the registry does not carry for the lane. The
    application's own validation stays authoritative; these
    ride alongside it so a known conflict is visible at quote
    and create time instead of only in the audit."""
    reg = registry()
    if reg is None:
        return []
    warnings = []
    try:
        req = request_from_params(lane_id, params, revision)
        dec = _engine.route_request(reg, req, activation=False)
        warnings.extend(dec.conflicts)
    except Exception as exc:
        global last_error
        last_error = f"{type(exc).__name__}: {exc}"
        return warnings
    lane = reg.lane(revision, lane_id)
    if lane is not None and req.mode not in lane.get("modes", {}):
        warnings.append(
            f"the provider registry carries no {req.mode} route "
            f"for {lane_id}; the application dispatch table is "
            "the only record of this mode")
    # Warnings ride on quote responses, a customer surface: a
    # warning that names a supplier or an endpoint never rides.
    return [w for w in warnings if _customer_safe(w)]


def data_dir() -> Path:
    return Path(_engine.DATA_DIR)


# ------------------------------------------------------------------
# route dispatch wiring (Dec 22, 2026, seventh pass)
# ------------------------------------------------------------------
# The registry reconciled 33 OpenRouter video-catalog routes
# into the inventory (meta.json's openrouter_reconciliation),
# but only one of them -- alibaba/happyhorse-1.1, the
# HappyHorse lane's own route -- had an application dispatch
# path behind it; the other 32 were inventory only. This
# section wires every one of the 33 to the application's
# OpenRouter videos adapter (app.py's submit_openrouter_job /
# mirror_openrouter_status): a route dispatch binding names
# the adapter and the route's own catalog model id (its
# endpoint, verbatim), and the create path stamps that model
# id on the job (provider_model) so the submit posts the
# route's own model through the one adapter.
#
# Wiring is not opening. route_dispatch_status evaluates the
# standing gates for a route -- registered in the inventory,
# not legal-restricted, enabled, proven (an account quote or
# better behind it; a public lead never proves a route),
# priceable by the engine's own price shapes, and funded on
# an established funding picture -- and a route is
# dispatch_ready only when every gate passes. Today every
# one of the 32 carries public-lead evidence only, so all 32
# stay gated: they resolve to the dispatch path, and no
# create can reach them until a proof job (owner-approved
# spend) promotes their evidence. The HappyHorse route is
# separately live as its lane's current dispatch route,
# which the status reports as current_route_of.

_OPENROUTER_ADAPTER = {
    "provider": "openrouter",
    "adapter": "openrouter_videos",
    "submit": "submit_openrouter_job",
    "poll": "mirror_openrouter_status",
    "base": "https://openrouter.ai",
}

# Source statuses that mean a route is not enabled; the same
# set the engine's recommendation gate applies
# (provider_registry._DISABLED_SOURCE_STATUSES).
_ROUTE_DISABLED_STATUSES = {"paused", "disabled", "suspended",
                            "retired", "inactive", "off"}

# Evidence classes that prove a route. Anything weaker (a
# public lead, a code estimate) is a lead, never proof: the
# engine's evidence discipline, applied at route level.
_PROVING_EVIDENCE = ("account_quote", "actual_charge")


def _route_by_key(route_key):
    """The registry's route inventory record for a route key
    (provider segment matched case-insensitively, as the
    inventory records it in mixed case), or None."""
    reg = registry()
    if reg is None or not route_key:
        return None
    folded = route_key.casefold()
    for route in reg.routes:
        if route["key"].casefold() == folded:
            return route
    return None


def _reconciliation_entry(route_key):
    """The OpenRouter reconciliation record for a route key,
    or None when the key is not one of the 33 reconciled
    OpenRouter video routes."""
    reg = registry()
    if reg is None or not route_key:
        return None
    folded = route_key.casefold()
    for entry in (reg.meta.get("openrouter_reconciliation", {})
                  .get("routes") or []):
        if entry["route_key"].casefold() == folded:
            return entry
    return None


def route_dispatch(route_key):
    """The application dispatch binding for a registered
    route: the adapter that would submit it and the model id
    it would post. Only the 33 reconciled OpenRouter video
    routes have a wired adapter in this pass; every other
    route returns None (its dispatch, if any, is a lane's own
    recorded route, not a route-level binding)."""
    route = _route_by_key(route_key)
    if route is None:
        return None
    entry = _reconciliation_entry(route_key)
    if entry is None:
        return None
    binding = dict(_OPENROUTER_ADAPTER)
    binding.update({
        "route_key": route["key"],
        "endpoint": route["endpoint"],
        "model": route["endpoint"],
        "product": entry.get("product_id"),
    })
    return binding


def openrouter_route_bindings() -> dict:
    """Every reconciled OpenRouter video route's dispatch
    binding, keyed by route key (33 entries)."""
    reg = registry()
    if reg is None:
        return {}
    out = {}
    for entry in (reg.meta.get("openrouter_reconciliation", {})
                  .get("routes") or []):
        binding = route_dispatch(entry["route_key"])
        if binding is not None:
            out[binding["route_key"]] = binding
    return out


def _route_quotes(route) -> list:
    """The registry's quote records for one route (provider
    and endpoint matched exactly, the inventory's own keys)."""
    reg = registry()
    if reg is None:
        return []
    return [q for q in reg.quotes
            if q["provider"].casefold()
            == route["provider"].casefold()
            and q["endpoint"] == route["endpoint"]]


def _canonical_route_request(quote):
    """A minimal request in the quote's own recorded shape,
    for pricing the quote through the engine's price shapes:
    one second / one output / a thousand characters, no input
    seconds (an unknown input-billing shape with input
    seconds attached is unresolved by rule, and a route gate
    must not rest on it either way)."""
    return _engine.Request(
        lane_id="(route)", mode="text",
        resolution=quote.get("resolution") or "",
        output_seconds=1.0, input_seconds=0.0,
        output_count=1, chars=1000)


def route_dispatch_status(route_key, balances=None):
    """The standing gates for one route, evaluated from the
    registry's own records: registered, dispatch-wired,
    legal-restricted, enabled, proven (evidence), priceable,
    funded -- plus the lanes, if any, whose CURRENT dispatch
    route this is. dispatch_ready only when every gate
    passes. None when the registry is unavailable."""
    reg = registry()
    if reg is None:
        return None
    route = _route_by_key(route_key)
    status = {
        "route_key": route_key,
        "registered": route is not None,
        "dispatch": None,
        "product": None,
        "restricted": False,
        "enabled": False,
        "evidence_classes": [],
        "proven": False,
        "priceable": False,
        "price_usd": None,
        "funded": False,
        "funding_note": "",
        "current_route_of": [],
        "dispatch_ready": False,
        "reasons": [],
    }
    if route is None:
        status["reasons"].append(
            "route is not in the registry's route inventory")
        return status
    binding = route_dispatch(route_key)
    status["dispatch"] = binding
    if binding is None:
        status["reasons"].append(
            "no application dispatch adapter is wired for "
            "this route")
    entry = _reconciliation_entry(route_key)
    product = entry.get("product_id") if entry else None
    status["product"] = product
    if product in reg.restricted_products:
        status["restricted"] = True
        status["reasons"].append(
            "product is legal-restricted (owner rule); it is "
            "never routed and never a dispatch candidate")
    # The lanes whose current dispatch route this is (main
    # revision lane modes and resolution routes).
    target = f"{route['provider']}::{route['endpoint']}".casefold()
    for lane_id, lane in (reg.lanes.get("main") or {}).items():
        hit = False
        for mode_rec in (lane.get("modes") or {}).values():
            rk = (f"{mode_rec.get('provider') or ''}::"
                  f"{mode_rec.get('endpoint') or ''}").casefold()
            if rk == target:
                hit = True
                break
        if not hit:
            for mode_routes in (lane.get("resolution_routes")
                                or {}).values():
                for rr in (mode_routes or {}).values():
                    rk = (f"{rr.get('provider') or ''}::"
                          f"{rr.get('endpoint') or ''}").casefold()
                    if rk == target:
                        hit = True
                        break
                if hit:
                    break
        if hit:
            status["current_route_of"].append(lane_id)
    quotes = _route_quotes(route)
    disabled_src = [q for q in quotes
                    if (q.get("source_status") or "")
                    .strip().casefold()
                    in _ROUTE_DISABLED_STATUSES]
    status["enabled"] = (
        (route.get("status") or "").strip().casefold()
        not in _ROUTE_DISABLED_STATUSES and not disabled_src)
    if not status["enabled"]:
        status["reasons"].append(
            "route or its quote sources carry a disabled "
            "status; a route that is not enabled cannot "
            "dispatch")
    classes = sorted({q["evidence_class"] for q in quotes})
    status["evidence_classes"] = classes
    status["proven"] = any(c in _PROVING_EVIDENCE
                            for c in classes)
    if not status["proven"]:
        status["reasons"].append(
            "evidence is public-lead only; a route is proven "
            "by an account quote or a real charge, never by a "
            "lead")
    best = None
    for q in quotes:
        price, _why = _engine.price_quote(
            q, _canonical_route_request(q))
        if price is not None and (best is None or price < best):
            best = price
    status["priceable"] = best is not None
    status["price_usd"] = best
    if not status["priceable"]:
        status["reasons"].append(
            "no quote for this route prices through the "
            "engine's price shapes (its charge unit has no "
            "estimator in this build), so no price can be "
            "established for it")
    ok, why, established = _engine.runtime_eligible(
        route["provider"], best, reg.funding(balances))
    status["funded"] = bool(ok and established)
    status["funding_note"] = why
    if not status["funded"]:
        status["reasons"].append(f"funding: {why}")
    status["dispatch_ready"] = bool(
        status["registered"] and binding is not None
        and not status["restricted"] and status["enabled"]
        and status["proven"] and status["priceable"]
        and status["funded"])
    return status
