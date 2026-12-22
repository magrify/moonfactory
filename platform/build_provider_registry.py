"""Build the permanent provider registry data files.

Offline builder for platform/provider_registry.py. It derives the
registry from the closed audit's final package (the source snapshot)
plus Jack's implementation handoff CSVs (the focused correction).
Nothing here calls a provider, spends, or touches production; it
reads CSV/JSON evidence and writes the data directory the routing
engine loads:

    platform/provider_registry_data/
        meta.json               counts, corrections, ranking, sources
        products.json           classified owner catalog (11,320)
        routes.json             route inventory (route_status rows)
        quotes.json             priced quote records (evidence classes)
        lanes.json              per-revision lane dispatch, derived
                                from each revision's dispatch code
                                fixture at build time (never keyed by
                                audit job numbers)
        channels.json           FrameHush channel records
        supplemental_routes.json  the five supplemental route records
        balances.json           funding snapshot (runtime eligibility
                                seed only; funding never gates the
                                registry itself)

Derivation rules carried from the handoff (Dec 22, 2026):

* The real endpoint is resolved from each revision's dispatch code
  BEFORE any price comparison. A missing endpoint prevents a
  savings claim.
* dispatch_endpoint_overrides.csv restores submit paths for the
  MAIN revision only (the audit builder applies them when the tag
  equals main); Branch_dispatch.csv carries the 44 restored BRANCH
  paths. Both are applied here, each to its own revision.
* The 116 input-duration corrections are ingested and marked
  applied to the code-cost table (the final package's comparisons
  already carry them; the correction rows are preserved verbatim
  in meta.json for quote-vs-settlement parity tests).
* Uncertain identities stay separate: the Wan and Kling splits are
  preserved as distinct products; no equivalence is invented
  (inputs/equivalence.csv is empty and stays that way here).
"""

import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
DEFAULT_AUDIT = Path(
    "~/workspace/moonfactory-fresh-audit-2026-12-21/consolidation/"
    "final-package/audit").expanduser()
DEFAULT_HANDOFF = Path(
    "~/workspace/moonfactory-registry-build/handoff").expanduser()
OUT = HERE / "provider_registry_data"


def rows(path):
    with open(path, newline="", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


# ------------------------------------------------------------------
# lane dispatch derivation (mirrors audit builders/build_jobs.py)
# ------------------------------------------------------------------

_PROVIDER_MAP_SUFFIXES = ("_VIDEO_MODELS", "_MODEL_IDS", "_MODEL_SLUGS",
                          "_MODELS")
_MAP_SKIP_PROVIDERS = {"model", "house", "prompt", "lane", "video",
                       "beatapi_resolution", "kie_veo", "ids"}
_MODE_KEYS = {"text", "image", "reference", "video"}


def _map_provider(map_name):
    n = map_name
    for suf in _PROVIDER_MAP_SUFFIXES:
        if n.endswith(suf):
            n = n[: -len(suf)]
            break
    return n.casefold()


def _endpoint_from_value(v):
    if isinstance(v, str):
        return v
    if isinstance(v, dict):
        for k in ("slug", "id", "model", "name", "endpoint"):
            if isinstance(v.get(k), str):
                return v[k]
    if isinstance(v, list):
        for x in v:
            if isinstance(x, str):
                return x
    return ""


def lane_maps(lane):
    out = {}
    for ent in lane.get("provider_endpoint_dispatch", []):
        out[ent.get("map", "")] = ent.get("value")
    return out


def lane_endpoints(lane):
    """(endpoints_by_provider, endpoints_by_mode) from dispatch maps."""
    endpoints, by_mode = {}, {}
    for ent in lane.get("provider_endpoint_dispatch", []):
        mn = ent.get("map", "")
        if mn == "MODEL_PROVIDER":
            continue
        pv = _map_provider(mn)
        if not pv or pv in _MAP_SKIP_PROVIDERS:
            continue
        val = ent.get("value")
        if isinstance(val, dict) and val and \
                all(isinstance(x, str) for x in val.values()) and \
                set(val) <= _MODE_KEYS:
            for md, ep in val.items():
                by_mode[(pv, md)] = ep
            endpoints.setdefault(pv, next(iter(val.values())))
        else:
            ep = _endpoint_from_value(val)
            if ep:
                endpoints.setdefault(pv, ep)
    return endpoints, by_mode


def build_lanes(fixture, tag, endpoint_overrides, branch_restored):
    """Derive per-lane dispatch for one revision from its code fixture.

    endpoint_overrides: {(lane, mode): endpoint} applied to main only.
    branch_restored: {(lane, mode): (provider, endpoint)} from the
    handoff's Branch_dispatch.csv, applied to branch only.
    """
    maps = {}
    for ent in fixture.get("dispatch_maps", []):
        maps[ent.get("name", "")] = ent.get("value")
    model_provider = maps.get("MODEL_PROVIDER") or {}
    res_overrides = maps.get("MODEL_PROVIDER_OVERRIDES") or {}
    mode_overrides = maps.get("MODEL_PROVIDER_MODE_OVERRIDES") or {}
    duration_bounds = maps.get("MODEL_DURATION_BOUNDS") or {}
    ref_caps = maps.get("MODEL_REF_CAPS") or {}
    lane_audio = maps.get("LANE_AUDIO") or {}
    fixture_overrides = {o["lane_id"]: o
                         for o in fixture.get("dispatch_overrides", [])}

    lanes = {}
    for lane in fixture.get("lanes", []):
        lid = lane.get("lane_id")
        if not lid:
            continue
        endpoints, by_mode = lane_endpoints(lane)
        base_provider = model_provider.get(lid) or \
            lane.get("base_provider") or ""
        modes = {}
        mode_set = set()
        for (pv, md) in by_mode:
            if pv == base_provider:
                mode_set.add(md)
        if not mode_set:
            mode_set = {"text", "image", "reference", "video"}
        for md in sorted(mode_set):
            provider = (mode_overrides.get(lid) or {}).get(md) \
                or base_provider
            endpoint = by_mode.get((provider, md)) \
                or endpoints.get(provider, "")
            if tag == "main" and (lid, md) in endpoint_overrides:
                endpoint = endpoint_overrides[(lid, md)]
            if tag == "branch" and (lid, md) in branch_restored:
                provider, endpoint = branch_restored[(lid, md)]
            modes[md] = {"provider": provider, "endpoint": endpoint}
        # Resolution-level dispatch (defect fix, Dec 22, 2026):
        # app.py's provider_for() resolves a lane's provider by
        # mode override first, then the resolution override in
        # MODEL_PROVIDER_OVERRIDES, then the base provider. The
        # first registry build recorded the overrides without
        # ever resolving them, so the router named the base
        # provider for 67 lane/mode/resolution configurations
        # the application actually dispatches elsewhere (Jack's
        # review: Seedance 2.0 at 720p is UnificAlly, Kling 4
        # at 4K is UnificAlly, Grok at 720p is ToAPIs). Resolve
        # them here, per mode, following the application's own
        # precedence: a mode with a mode override is governed
        # by it at every resolution and gets no resolution
        # routes. Endpoints come from the override provider's
        # dispatch maps for the mode; the code-cost fill in
        # main() resolves the rest or leaves them unresolved.
        res_ov = res_overrides.get(lid) or {}
        resolution_routes = {}
        for md in modes:
            if md in (mode_overrides.get(lid) or {}):
                continue
            if tag == "branch" and (lid, md) in branch_restored:
                continue
            per = {}
            for res, prov in res_ov.items():
                if not prov or prov == base_provider:
                    continue
                per[res] = {
                    "provider": prov,
                    "endpoint": by_mode.get((prov, md))
                    or endpoints.get(prov, ""),
                }
            if per:
                resolution_routes[md] = per
        lanes[lid] = {
            "display_name": lane.get("display_name") or lid,
            "category": lane.get("category") or lane.get("kind") or "",
            "base_provider": base_provider,
            "modes": modes,
            "resolution_providers": res_ov,
            "resolution_routes": resolution_routes,
            "duration_bounds": duration_bounds.get(lid),
            "ref_caps": ref_caps.get(lid),
            "audio": lane_audio.get(lid),
            "fixture_override": fixture_overrides.get(lid),
        }
    return lanes


# ------------------------------------------------------------------
# main build
# ------------------------------------------------------------------

# ------------------------------------------------------------------
# integration lanes (Dec 22, 2026)
# ------------------------------------------------------------------
# Lanes wired into the application by the registry integration
# pass, after the audit froze. Their dispatch facts live in the
# application's own code (platform/app.py FAL_ENDPOINTS and
# submit branches, platform/pricing.py rate rows), read from
# fal's published docs on 2026-12-22. They join the main
# revision's lane table with endpoint_source "dispatch_code"
# (the endpoints are literally in the dispatch code now) and
# code-cost rows on the audit's own convention: the cost of a
# 10 second job at the base rate, except Mischief 1, whose
# schema caps clips at 5 seconds, so its rows price its real
# maximum shape. Product states in products.json stay exactly
# as the audit classified them; this overlay is recorded in
# meta.json as integration_lanes.

INTEGRATION_LANES = {
    "ltx23": {
        "display_name": "LTX 2.3",
        "category": "video",
        "base_provider": "fal",
        "product": "fal-ai-ltx-2-3",
        "modes": {
            "text": "fal-ai/ltx-2.3/text-to-video",
            "image": "fal-ai/ltx-2.3/image-to-video",
        },
        "duration_bounds": [6, 10],
        "ref_caps": [0, 0, 0],
        "audio": {"native_speech": False, "native_audio": True,
                  "note": "LTX 2.3 generates synchronized audio "
                          "in the same pass on its fal endpoints "
                          "(fal's own docs, read 2026-12-22)"},
        # resolution -> cents per second (pricing.py rows)
        "rates_cents": {"1080p": 8.0, "2K": 16.0, "4K": 32.0},
        "cost_shape_seconds": 10.0,
    },
    "framepack": {
        "display_name": "FramePack",
        "category": "video",
        "base_provider": "fal",
        "product": "fal-ai-framepack",
        "modes": {"image": "fal-ai/framepack"},
        "duration_bounds": [1, 30],
        "ref_caps": [0, 0, 0],
        "audio": {"native_speech": False, "native_audio": False,
                  "note": "FramePack publishes no audio on its "
                          "fal schema (read 2026-12-22)"},
        "rates_cents": {"480p": 3.33, "720p": 5.0},
        "cost_shape_seconds": 10.0,
    },
    "mischief1": {
        "display_name": "Mischief 1",
        "category": "video",
        "base_provider": "fal",
        "product": "tbc-mischief-1",
        "modes": {"image": "tbc/mischief-1/image-to-video"},
        "duration_bounds": [3, 5],
        "ref_caps": [0, 0, 0],
        "audio": {"native_speech": False, "native_audio": False,
                  "note": "Mischief 1 publishes no audio on its "
                          "fal schema (read 2026-12-22)"},
        "rates_cents": {"480p": 0.5, "720p": 1.0},
        "cost_shape_seconds": 5.0,
    },
    # Defect-fix pass expansion (Dec 22, 2026): eight more fal
    # lanes wired into the application from fal's own published
    # endpoint docs (llms.txt per endpoint, read 2026-12-22).
    # Rates are fal's list prices at read time; payloads are
    # PAYLOAD-UNVERIFIED until a proof job runs (no spend was
    # authorized). Funding never gates inclusion. Wan 2.7 and
    # PixVerse V6 were candidates for this wave and are NOT
    # here: the application already carries both (wan27 on Kie,
    # pixverse_v6 on VidLab), so their fal routes compete as
    # registry candidates instead of duplicate lanes. LongCat
    # takes longcat_video because "longcat" is the house image
    # lane.
    "grok_imagine": {
        "display_name": "Grok Imagine Video",
        "category": "video",
        "base_provider": "fal",
        "product": "xai-grok-imagine-video",
        "modes": {
            "text": "xai/grok-imagine-video/text-to-video",
            "image": "xai/grok-imagine-video/image-to-video",
        },
        "duration_bounds": [1, 15],
        "ref_caps": [0, 0, 0],
        "audio": {"native_speech": False, "native_audio": True,
                  "note": "Grok Imagine Video generates audio "
                          "with the video; fal also bills a "
                          "$0.002 image input fee in image mode, "
                          "below the app's cent rounding and not "
                          "modelled in the rate rows"},
        "rates_cents": {"480p": 5.0, "720p": 7.0},
        "cost_shape_seconds": 10.0,
    },
    "longcat_video": {
        "display_name": "LongCat Video",
        "category": "video",
        "base_provider": "fal",
        "product": "fal-ai-longcat-video",
        "modes": {
            "text": {"480p": "fal-ai/longcat-video/text-to-video/480p",
                     "720p": "fal-ai/longcat-video/text-to-video/720p"},
            "image": {"480p": "fal-ai/longcat-video/image-to-video/480p",
                      "720p": "fal-ai/longcat-video/image-to-video/720p"},
        },
        "duration_bounds": [1, 32],
        "ref_caps": [0, 0, 0],
        "audio": {"native_speech": False, "native_audio": False,
                  "note": "LongCat publishes no audio on its "
                          "fal schema (read 2026-12-22)"},
        "rates_cents": {"480p": 2.5, "720p": 4.0},
        "cost_shape_seconds": 10.0,
    },
    "longcat_video_distilled": {
        "display_name": "LongCat Video Distilled",
        "category": "video",
        "base_provider": "fal",
        "product": "fal-ai-longcat-video-distilled",
        "modes": {
            "text": {"480p": "fal-ai/longcat-video/distilled/text-to-video/480p",
                     "720p": "fal-ai/longcat-video/distilled/text-to-video/720p"},
            "image": {"480p": "fal-ai/longcat-video/distilled/image-to-video/480p",
                      "720p": "fal-ai/longcat-video/distilled/image-to-video/720p"},
        },
        "duration_bounds": [1, 32],
        "ref_caps": [0, 0, 0],
        "audio": {"native_speech": False, "native_audio": False,
                  "note": "LongCat Distilled publishes no audio "
                          "on its fal schema (read 2026-12-22)"},
        "rates_cents": {"480p": 0.5, "720p": 1.0},
        "cost_shape_seconds": 10.0,
    },
    "ltx23_fast": {
        "display_name": "LTX 2.3 Fast",
        "category": "video",
        "base_provider": "fal",
        "product": "lightricks-ltx-2-3-fast",
        "modes": {
            "text": "fal-ai/ltx-2.3/text-to-video/fast",
            "image": "fal-ai/ltx-2.3/image-to-video/fast",
        },
        "duration_bounds": [6, 10],
        "ref_caps": [0, 0, 0],
        "audio": {"native_speech": False, "native_audio": True,
                  "note": "LTX 2.3 Fast carries the same "
                          "generate_audio switch as LTX 2.3; "
                          "durations past 10 seconds are only "
                          "supported at 1080p, so the lane sells "
                          "6 to 10 seconds, valid at every tier"},
        "rates_cents": {"1080p": 6.0, "2K": 12.0, "4K": 24.0},
        "cost_shape_seconds": 10.0,
    },
    "flux3_max": {
        "display_name": "FLUX 3 Max",
        "category": "video",
        "base_provider": "fal",
        "product": "blackforestlabs-flux-3-max",
        "modes": {
            "text": "blackforestlabs/flux-3-max/text-to-video",
            "image": "blackforestlabs/flux-3-max/image-to-video",
        },
        "duration_bounds": [5, 20],
        "ref_caps": [0, 0, 0],
        "audio": {"native_speech": False, "native_audio": True,
                  "note": "FLUX 3 Max carries a generate_audio "
                          "switch on its fal endpoints"},
        "rates_cents": {"720p": 17.0, "1080p": 29.0, "2K": 40.0,
                        "4K": 80.0},
        "cost_shape_seconds": 10.0,
    },
    "hailuo02": {
        "display_name": "MiniMax Hailuo 02",
        "category": "video",
        "base_provider": "fal",
        "product": "hailuo-02-standard",
        "modes": {
            "text": "fal-ai/minimax/hailuo-02/standard/text-to-video",
            "image": "fal-ai/minimax/hailuo-02/standard/image-to-video",
        },
        "duration_bounds": [6, 10],
        "ref_caps": [0, 0, 0],
        "audio": {"native_speech": False, "native_audio": False,
                  "note": "Hailuo 02 Standard publishes no audio "
                          "on its fal schema (read 2026-12-22); "
                          "it renders at 768p"},
        "rates_cents": {"720p": 4.5},
        "cost_shape_seconds": 10.0,
    },
    "hailuo02_pro": {
        "display_name": "MiniMax Hailuo 02 Pro",
        "category": "video",
        "base_provider": "fal",
        "product": "hailuo-02-pro",
        "modes": {
            "text": "fal-ai/minimax/hailuo-02/pro/text-to-video",
            "image": "fal-ai/minimax/hailuo-02/pro/image-to-video",
        },
        "duration_bounds": [6, 6],
        "ref_caps": [0, 0, 0],
        "audio": {"native_speech": False, "native_audio": False,
                  "note": "Hailuo 02 Pro renders at 1080p; fal's "
                          "family docs bar 10 second clips at "
                          "1080p, so the lane sells 6 seconds"},
        "rates_cents": {"1080p": 8.0},
        "cost_shape_seconds": 6.0,
    },
    "gemini_omni_flash": {
        "display_name": "Gemini Omni Flash",
        "category": "video",
        "base_provider": "fal",
        "product": "gemini-omni-flash-1-2",
        "modes": {
            "text": "google/gemini-omni-flash/v1.2/text-to-video",
            "image": "google/gemini-omni-flash/v1.2/image-to-video",
        },
        "duration_bounds": [3, 15],
        "ref_caps": [0, 0, 0],
        "audio": {"native_speech": False, "native_audio": True,
                  "note": "Gemini Omni Flash generates native "
                          "audio in the same pass, included in "
                          "the per-second rate; fal also bills "
                          "input tokens at $1.50 per million, "
                          "which the rate rows do not model"},
        "rates_cents": {"360p": 2.73, "720p": 8.19, "1080p": 12.29,
                        "4K": 24.57},
        "cost_shape_seconds": 10.0,
    },
}


def add_integration_lanes(lanes):
    """Merge INTEGRATION_LANES into the main revision's lane
    table and code-cost rows. Returns the overlay record for
    meta.json."""
    overlay = []
    for lane_id, spec in INTEGRATION_LANES.items():
        mode_records = {}
        for mode, endpoint in spec["modes"].items():
            if isinstance(endpoint, dict):
                # the endpoint itself is keyed by resolution
                # (LongCat); the router resolves it per request
                mode_records[mode] = {
                    "provider": spec["base_provider"],
                    "endpoint": "",
                    "endpoint_source": "dispatch_code",
                    "resolution_endpoints": dict(endpoint),
                }
            else:
                mode_records[mode] = {
                    "provider": spec["base_provider"],
                    "endpoint": endpoint,
                    "endpoint_source": "dispatch_code",
                }
        lanes["main"][lane_id] = {
            "display_name": spec["display_name"],
            "category": "video",
            "base_provider": spec["base_provider"],
            "modes": mode_records,
            "resolution_providers": {},
            "resolution_routes": {},
            "duration_bounds": spec["duration_bounds"],
            "ref_caps": spec["ref_caps"],
            "audio": spec["audio"],
            "fixture_override": None,
            "integration_lane": "2026-12-22",
        }
        seconds = spec["cost_shape_seconds"]
        for mode, endpoint in spec["modes"].items():
            for resolution, cents in spec["rates_cents"].items():
                # a rate may carry both audio postures
                # (PixVerse V6); a plain rate prices both alike
                postures = cents if isinstance(cents, dict) \
                    else {"on": cents, "off": cents}
                for audio in ("on", "off"):
                    rate = postures[audio]
                    ep = endpoint[resolution] \
                        if isinstance(endpoint, dict) else endpoint
                    key = "|".join(["main", lane_id, mode,
                                    resolution, audio])
                    lanes["_code_costs"][key] = {
                        "cost_usd": round(rate * seconds / 100.0, 6),
                        "basis": "PROVIDER_RATES base rate "
                                 "(integration lane, wired "
                                 "2026-12-22)",
                        "product": spec["product"],
                        "dispatch_route":
                            f"{spec['base_provider']}::{ep}",
                        "output_seconds": seconds,
                        "input_seconds": None,
                        "per_second_usd": rate / 100.0,
                        "corrections_applied": True,
                    }
        overlay.append({
            "lane_id": lane_id,
            "product": spec["product"],
            "provider": spec["base_provider"],
            "modes": sorted(spec["modes"]),
            "source": "platform/app.py + platform/pricing.py "
                      "as wired 2026-12-22; fal docs read "
                      "2026-12-22",
        })
    return overlay


def main(argv):
    audit = Path(argv[1]) if len(argv) > 1 else DEFAULT_AUDIT
    handoff = Path(argv[2]) if len(argv) > 2 else DEFAULT_HANDOFF
    inputs, outputs = audit / "inputs", audit / "outputs"
    OUT.mkdir(parents=True, exist_ok=True)

    # ---- products: owner catalog, classified ----------------------
    exceptions = {r["product_id"]: r
                  for r in rows(handoff / "Catalog_exceptions.csv")}
    products = []
    for r in rows(outputs / "owner_catalog.csv"):
        pid = r["product_id"]
        exc = exceptions.get(pid)
        products.append({
            "id": pid,
            "name": r["model_or_record"],
            "kind": r["kind"],
            "category": r["category"],
            "maker": r["maker"],
            "state": r["state"],
            # The catalog CSVs join these fields with "; " (a
            # semicolon and a space), so every value after the
            # first carried a leading space in the first build:
            # 3,751 of the 15,054 route keys and 1,283 provider
            # names. Strip on split (defect fix, Dec 22, 2026);
            # the registry suite's integrity check fails if a
            # padded reference ever comes back.
            "providers": [p.strip() for p in r["providers"].split(";")
                          if p.strip()],
            "route_keys": [k.strip() for k in r["route_keys"].split(";")
                           if k.strip()],
            "exclusion_reason": r["exclusion_reason"] or "",
            # membership in the audit's proposed register, where the
            # handoff's exception list disagrees with the catalog
            "in_proposed_register": (exc["in_proposed_register"] == "True")
            if exc else None,
        })
    (OUT / "products.json").write_text(json.dumps(products))

    # ---- route inventory ------------------------------------------
    routes = [{
        "key": r["route_key"],
        "provider": r["provider"],
        "endpoint": r["provider_id"],
        "modalities": r["modalities"],
        "status": r["statuses"],
        "priced_rows": int(r["priced_rows"] or 0),
    } for r in rows(inputs / "route_status.csv")]

    # ---- OpenRouter 33 reconciliation (Dec 22, 2026) ---------------
    # route_status.csv descends from expansion/final_inventory.csv,
    # which never carried the 33 OpenRouter video-catalog routes.
    # The audit's own inventory (inputs/inventory.jsonl route keys,
    # 15,054 routes) DOES carry them, and outputs/quotes.csv prices
    # every one (157 public-lead rows). The first registry build
    # therefore landed at 15,021 routes; Jack caught the gap
    # against the final inventory's 15,054. Reconcile here, from
    # the inventory itself: every inventory route key missing from
    # route_status.csv is restored with its endpoint preserved,
    # its priced_rows counted from the quote table, and its
    # provenance recorded. No endpoint is renamed and no identity
    # is merged: inputs/aliases.csv carries no OpenRouter rows, so
    # these endpoints have no documented alias forms; the same
    # products' routes on other providers are sibling routes under
    # the product record, not aliases, and stay separate.
    inv_products = {}
    inv_routes = {}
    for line in (inputs / "inventory.jsonl").read_text().splitlines():
        if not line.strip():
            continue
        prod = json.loads(line)
        inv_products[prod["product_id"]] = prod
        for prov in prod.get("providers", []):
            for key in prov.get("route_keys", []):
                inv_routes[key] = (prod["product_id"], prov)
    quote_counts = {}
    for r in rows(outputs / "quotes.csv"):
        k = (r["provider"], r["endpoint_id"])
        quote_counts[k] = quote_counts.get(k, 0) + 1
    known = {r["key"] for r in routes}
    reconciliation = []
    for key in sorted(inv_routes):
        if key in known:
            continue
        pid, prov = inv_routes[key]
        prod = inv_products[pid]
        siblings = sorted(
            k for p in prod.get("providers", [])
            for k in p.get("route_keys", []) if k != key)
        row = {
            "key": key,
            "provider": prov["provider"],
            "endpoint": prov["provider_id"],
            "modalities": ";".join(prod.get("modes", [])),
            "status": "listed",
            "priced_rows": quote_counts.get(
                (prov["provider"], prov["provider_id"]), 0),
            "reconciled": "inventory_only",
            "inventory_status": prov.get("route_status", ""),
        }
        routes.append(row)
        reconciliation.append({
            "route_key": key,
            "product_id": pid,
            "product_name": prod["canonical_name"],
            "kind": prod["kind"],
            "category": prod["category"],
            "endpoint": prov["provider_id"],
            "priced_rows": row["priced_rows"],
            "inventory_status": prov.get("route_status", ""),
            "aliases": [],
            "alias_note": "inputs/aliases.csv carries no "
                          "OpenRouter rows; the endpoint is the "
                          "provider's catalog model id and has no "
                          "documented alias form",
            "sibling_routes_same_product": siblings,
        })
    routes.sort(key=lambda r: r["key"])
    (OUT / "routes.json").write_text(json.dumps(routes))

    # ---- quotes (evidence classes stay separate) -------------------
    quotes = []
    for r in rows(outputs / "quotes.csv"):
        quotes.append({
            "id": r["quote_id"],
            "product": r["product_id"],
            "provider": r["provider"],
            "endpoint": r["endpoint_id"],
            "operation": r["operation"],
            "op_set": [s for s in r["op_set"].split(";") if s],
            "resolution": r["resolution"],
            "audio": r["audio"],
            "reference_kind": r["reference_kind"],
            "duration_basis": r["duration_basis"],
            "input_billing": r["input_billing"] or "unknown",
            # two rows carried "1000 characters " with a
            # trailing space in the source CSV (defect fix,
            # Dec 22, 2026); normalized here, and the engine's
            # padded workaround entry is gone.
            "charge_unit": r["charge_unit"].strip(),
            "unit_price_usd": float(r["unit_price_usd"])
            if r["unit_price_usd"] else None,
            "minimum_usd": float(r["minimum_usd"])
            if r["minimum_usd"] else None,
            "ref_billing_min_ratio": float(r["ref_billing_min_ratio"])
            if r["ref_billing_min_ratio"] else None,
            "ref_billing_rounding": r["ref_billing_rounding"] or "",
            "requires_image": r["requires_image"] == "true",
            # public -> public lead; account -> account quote.
            # Code estimates and actual charges live elsewhere and
            # are never merged into this table.
            "evidence_class": "account_quote" if r["price_kind"] == "account"
            else "public_lead",
            "source_status": r["source_status"],
            "future_only": r["future_only"] == "true",
            "effective_date": r["effective_date"] or "",
            "evidence": r["evidence_pointer"],
        })
    (OUT / "quotes.json").write_text(json.dumps(quotes))

    # ---- lanes per revision ----------------------------------------
    endpoint_overrides = {
        (r["lane_id"], r["mode"]): r["endpoint"]
        for r in rows(inputs / "dispatch_endpoint_overrides.csv")}
    branch_rows = rows(handoff / "Branch_dispatch.csv")
    branch_restored = {}
    for r in branch_rows:
        prov, _, ep = r["restored_route"].partition("::")
        branch_restored[(r["lane_id"], r["mode"])] = (prov, ep)
    lanes = {}
    for tag, fx_name in (("main", "code_fixture.json"),
                         ("branch", "code_fixture_branch.json")):
        fixture = json.loads((inputs / fx_name).read_text())
        lanes[tag] = build_lanes(fixture, tag, endpoint_overrides,
                                 branch_restored)

    # code-cost table (evidence class: code estimate, with the 116
    # input-duration corrections applied by the final package).
    code_costs = {}
    for r in rows(outputs / "job_comparisons.csv"):
        if not r["code_cost_usd"]:
            continue
        key = "|".join([r["fixture"], r["lane_id"], r["mode"],
                        r["resolution"], r["audio"]])
        row = {
            "cost_usd": float(r["code_cost_usd"]),
            "basis": r["code_cost_basis"],
            "product": r["product_id"],
            "dispatch_route": r["dispatch_route"],
            "output_seconds": float(r["output_seconds"])
            if r["output_seconds"] else None,
            "input_seconds": float(r["input_seconds"])
            if r["input_seconds"] else None,
            "corrections_applied": True,
        }
        # Duration scaling (defect fix, Dec 22, 2026): a row
        # whose fixture job bills output seconds only carries
        # its per-second rate, so the router can price the
        # current route at the requested duration instead of
        # quoting the fixture's 10 second shape at every length
        # (LTX 2.3 read $0.80 at 6, 8 and 10 seconds). Rows
        # that bill input seconds keep no rate: their cost is
        # shape-bound and the router says so rather than
        # scaling them wrong.
        if row["input_seconds"] is None and row["output_seconds"]:
            row["per_second_usd"] = round(
                row["cost_usd"] / row["output_seconds"], 9)
        code_costs[key] = row
    lanes["_code_costs"] = code_costs

    # Endpoint provenance fill: where a revision's dispatch maps
    # leave an endpoint blank, fall back to the lane+mode dispatch
    # route recorded by the code-cost table (itself derived from
    # the same code) -- only when every record for that lane+mode
    # agrees on one endpoint for the same provider. The fill is
    # tagged, never silent; a disagreement stays blank and becomes
    # a blocker, because a missing endpoint prevents a claim.
    for tag in ("main", "branch"):
        for lid, lane in lanes[tag].items():
            for md, mode in lane["modes"].items():
                if mode["endpoint"]:
                    mode["endpoint_source"] = "dispatch_code"
                    continue
                found = set()
                for key, cc in code_costs.items():
                    parts = key.split("|")
                    # image/audio lane jobs record mode '' in the
                    # comparison table; those rows fill any mode of
                    # the lane when the mode-specific rows are absent
                    if parts[0] == tag and parts[1] == lid \
                            and parts[2] in (md, ""):
                        prov, _, ep = cc["dispatch_route"].partition("::")
                        if ep and prov == mode["provider"]:
                            found.add(ep)
                if len(found) == 1:
                    mode["endpoint"] = found.pop()
                    mode["endpoint_source"] = "code_cost_record"
                else:
                    mode["endpoint_source"] = "unresolved"
            # the same fill for resolution-level routes: an
            # endpoint the dispatch maps do not carry is taken
            # from the code-cost rows for that exact lane, mode
            # and resolution when they agree on one endpoint
            # for the override provider.
            for md, per in (lane.get("resolution_routes")
                            or {}).items():
                for res, rr in per.items():
                    if rr["endpoint"]:
                        rr["endpoint_source"] = "dispatch_code"
                        continue
                    found = set()
                    for key, cc in code_costs.items():
                        parts = key.split("|")
                        if parts[0] == tag and parts[1] == lid \
                                and parts[2] == md \
                                and parts[3] == res:
                            prov, _, ep = \
                                cc["dispatch_route"].partition("::")
                            if ep and prov == rr["provider"]:
                                found.add(ep)
                    if len(found) == 1:
                        rr["endpoint"] = found.pop()
                        rr["endpoint_source"] = "code_cost_record"
                    else:
                        rr["endpoint_source"] = "unresolved"
    integration_overlay = add_integration_lanes(lanes)
    (OUT / "lanes.json").write_text(json.dumps(lanes))

    # ---- FrameHush channels -----------------------------------------
    channels = []
    for r in rows(outputs / "framehush_channel_records.csv"):
        channels.append({
            "channel": r["channel"],
            "full_api_id": r["full_api_id"],
            "product": r["product"],
            "status": r["status"],
            "tiers": r["tiers"],
            "billing_basis": r["billing_basis"],
            "sound": r["sound"],
            "reference_rules": r["reference_rules"],
            "key_group": r["key_group_for_rates"],
            "capture": r["capture"],
        })
    (OUT / "channels.json").write_text(json.dumps(channels))

    # ---- the five supplemental route records -------------------------
    supplemental = []
    for r in rows(outputs / "route_records_v2.csv"):
        supplemental.append({
            "provider": r["provider"],
            "endpoint": r["endpoint_id"],
            "status": r["status"],
            "prices": r["prices"],
            "identity": r["identity"],
            "effect": r["effect"],
            "capture": r["capture"],
        })
    (OUT / "supplemental_routes.json").write_text(
        json.dumps(supplemental))

    # ---- funding snapshot (runtime eligibility seed only) -----------
    balances = json.loads((inputs / "balances.json").read_text())
    (OUT / "balances.json").write_text(json.dumps({
        "evidence_date": balances.get("evidence_date"),
        "provenance": balances.get("provenance"),
        "providers": balances.get("providers"),
    }))

    # ---- corrections + handoff summaries ------------------------------
    corrections = rows(outputs / "input_duration_corrections.csv")
    main_candidates = rows(handoff / "Main_candidates.csv")
    ranking = rows(handoff / "Ranking.csv")
    states = rows(handoff / "Catalog_states.csv")
    flags_before = sum(1 for r in branch_rows
                       if r["cheaper_before"] == "yes")
    flags_after = sum(1 for r in branch_rows
                      if r["cheaper_after"] == "yes")
    kinds, state_counts = {}, {}
    for p in products:
        kinds[p["kind"]] = kinds.get(p["kind"], 0) + 1
        state_counts[p["state"]] = state_counts.get(p["state"], 0) + 1
    meta = {
        "built_from": {
            "audit_package": "final-package/audit (audit closed "
                             "Dec 22, 2026)",
            "handoff": "Moonfactory implementation handoff, "
                       "Dec 22, 2026",
            "main_revision": "662fc60",
        },
        "counts": {
            "products": len(products),
            "products_by_kind": kinds,
            "products_by_state": state_counts,
            "routes": len(routes),
            "quotes": len(quotes),
            "quotes_by_class": {
                c: sum(1 for q in quotes if q["evidence_class"] == c)
                for c in ("account_quote", "public_lead")},
            "lanes_main": len(lanes["main"]),
            "lanes_branch": len(lanes["branch"]),
            "framehush_channels": len(channels),
            "supplemental_routes": len(supplemental),
            "catalog_exceptions": len(exceptions),
        },
        "catalog_states": states,
        "input_duration_corrections": {
            "count": len(corrections),
            "applied_to_code_costs": True,
            "rows": corrections,
        },
        "branch_dispatch_reproduction": {
            "restored_rows": len(branch_rows),
            "cheaper_flags_before": flags_before,
            "cheaper_flags_after": flags_after,
            "note": "Restoring the 44 branch dispatch paths removes "
                    "the savings flags whose 'alternative' was the "
                    "lane's own restored endpoint (same-endpoint "
                    "parity). The surviving flags are the seedance25_"
                    "unc text rows, whose restored endpoint differs "
                    "from the candidate. Combined with the main "
                    "rerun, branch flags fell 54 -> 20 and the "
                    "combined ranking fell 10 -> 6 (handoff).",
        },
        "ranking": ranking,
        "main_candidates": main_candidates,
        "integration_lanes": {
            "note": "Lanes wired into the application by the "
                    "registry integration pass (Dec 22, 2026), "
                    "after the audit froze. Dispatch facts from "
                    "the application's own code and fal's "
                    "published docs; product states in "
                    "products.json remain the audit's.",
            "lanes": integration_overlay,
        },
        "openrouter_reconciliation": {
            "count": len(reconciliation),
            "note": "Routes present in the audit inventory "
                    "(inputs/inventory.jsonl, 15,054 route keys) "
                    "but absent from route_status.csv, restored "
                    "Dec 22, 2026 so the registry matches the "
                    "final inventory exactly. All 33 are "
                    "OpenRouter video-catalog routes. Endpoints "
                    "preserved verbatim; priced_rows counted "
                    "from outputs/quotes.csv; no aliases exist "
                    "for these endpoints in inputs/aliases.csv.",
            "routes": reconciliation,
        },
    }
    (OUT / "meta.json").write_text(json.dumps(meta, indent=1))
    print(json.dumps(meta["counts"], indent=1))
    print("branch flags:", flags_before, "->", flags_after,
          "| corrections:", len(corrections))


if __name__ == "__main__":
    main(sys.argv)
