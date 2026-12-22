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
