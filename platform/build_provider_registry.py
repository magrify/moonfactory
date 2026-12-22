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
        # resolution-level provider overrides are recorded, not
        # flattened: the router consults them per resolution.
        lanes[lid] = {
            "display_name": lane.get("display_name") or lid,
            "category": lane.get("category") or lane.get("kind") or "",
            "base_provider": base_provider,
            "modes": modes,
            "resolution_providers": res_overrides.get(lid) or {},
            "duration_bounds": duration_bounds.get(lid),
            "ref_caps": ref_caps.get(lid),
            "audio": lane_audio.get(lid),
            "fixture_override": fixture_overrides.get(lid),
        }
    return lanes


# ------------------------------------------------------------------
# main build
# ------------------------------------------------------------------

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
            "providers": [p for p in r["providers"].split(";") if p],
            "route_keys": [k for k in r["route_keys"].split(";") if k],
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
            "charge_unit": r["charge_unit"],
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
        code_costs[key] = {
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
