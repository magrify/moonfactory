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

import ast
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
# per-second basis whitelist (second defect fix, Dec 22, 2026)
# ------------------------------------------------------------------

_PER_SECOND_BASIS_MARKERS = (
    "PROVIDER_RATES base rate",
    "billing_snapshot raw_output_cents_per_second",
    "raw_cents (output_second)",
)


def _basis_is_per_second(basis):
    """True only when the audit's own basis string for a
    code-cost row is a per-second billing formula. Flat
    per-clip bases ('flat per-clip raw (flat_clip_raw_cents)'),
    per-generation, per-character and input-second bases are
    native formulas of other shapes and never derive a
    per-second rate."""
    return any(m in (basis or "") for m in _PER_SECOND_BASIS_MARKERS)


# ------------------------------------------------------------------
# dispatch endpoint extraction from the application's own code
# (finding 1 fix, Dec 22, 2026)
# ------------------------------------------------------------------
# The audit fixture's dispatch maps left 137 of the sweep's
# accepted configurations with a blank endpoint: the fixture
# was extracted from an older snapshot and several providers'
# model tables never entered it. The application's CURRENT
# dispatch code (platform/app.py, the same file the Modal app
# runs) carries every one of those tables: the named provider
# maps (FAL_ENDPOINTS, VIDLAB_VIDEO_MODELS, BEATAPI_MODEL_IDS,
# ...) and the small lane->id / (lane, mode)->slug dicts inside
# each submit_<provider>_job function. The builder now reads
# them out of the live source with the AST, so a registry
# endpoint is the endpoint the application actually dispatches
# to, tagged endpoint_source "dispatch_code". Values are taken
# by literal evaluation only; nothing in app.py is executed.

_NAMED_DISPATCH_MAPS = {
    "FAL_ENDPOINTS": "fal",
    "VIDLAB_VIDEO_MODELS": "vidlab",
    "BEATAPI_MODEL_IDS": "beatapi",
    "YOUART_MODEL_IDS": "youart",
    "HIGGSFIELD_VIDEO_MODELS": "higgsfield",
    "FRAMEHUSH_VIDEO_MODELS": "framehush",
    "UNIFICALLY_VIDEO_MODELS": "unifically",
    "SPICYAPI_MODEL_IDS": "spicyapi",
    "TOAPIS_VIDEO_MODELS": "toapis",
    "WIRO_MODEL_SLUGS": "wiro",
}

# Endpoints the submit code builds without a lane table (a URL
# pattern or a payload literal), read directly from the named
# submit functions in platform/app.py on Dec 22, 2026. "*" as
# the mode fills every mode the lane record carries.
_SPECIAL_DISPATCH_ENDPOINTS = {
    # submit_novita_job posts to /v3/async/vidu-q3-turbo-{suffix}
    # with suffix t2v / i2v (f2v when an end frame rides, an
    # image-mode variant of the same endpoint family).
    ("novita", "vidu_q3", "text"): "vidu-q3-turbo-t2v",
    ("novita", "vidu_q3", "image"): "vidu-q3-turbo-i2v",
    # submit_hotapi_job posts the lane to /v1/minimax-h3-spicy
    # for every mode.
    ("hotapi", "minimax_h3_unc", "*"): "minimax-h3-spicy",
    # submit_replicate_job posts to
    # /v1/models/lightricks/ltx-2.5-fast/predictions.
    ("replicate", "ltx25_fast", "*"): "lightricks/ltx-2.5-fast",
    # submit_runway_job sends payload model "gen4.5".
    ("runway", "runway_gen45", "*"): "gen4.5",
    # submit_openrouter_job sends payload model
    # "alibaba/happyhorse-1.1".
    ("openrouter", "happyhorse", "*"): "alibaba/happyhorse-1.1",
    # submit_vidu_job's vidu_20 branch sends model "vidu2.0",
    # and a vidu_q3_pro reference job rides the turbo model
    # (the only Q3 build that takes references).
    ("vidu", "vidu_20", "*"): "vidu2.0",
    ("vidu", "vidu_q3_pro", "reference"): "viduq3-turbo",
    # _submit_kie_veo / _submit_kie_veo_lite post the unified
    # Kie model id veo-3-1 for the Veo 3.1 lanes (the tier
    # rides inside the input, not the model id).
    ("kie", "veo3", "*"): "veo-3-1",
    ("kie", "veo3_fast", "*"): "veo-3-1",
    ("kie", "veo3_lite", "*"): "veo-3-1",
    # _submit_kie_kling45 posts kling-4.5-preview/{mode}-to-video
    # for text and image; it refuses every other mode itself.
    ("kie", "kling45_preview", "text"):
        "kling-4.5-preview/text-to-video",
    ("kie", "kling45_preview", "image"):
        "kling-4.5-preview/image-to-video",
    # _submit_kie_pixverse_v7 builds pixverse-v7/{mode}-to-video.
    ("kie", "pixverse_v7", "text"): "pixverse-v7/text-to-video",
    ("kie", "pixverse_v7", "image"): "pixverse-v7/image-to-video",
    ("kie", "pixverse_v7", "reference"):
        "pixverse-v7/reference-to-video",
}


def _literal(node):
    try:
        return ast.literal_eval(node)
    except Exception:
        return None


def _absorb_endpoint_table(out, res_out, provider, table, lane_ids):
    """Absorb one dispatch table into {(provider, lane, mode):
    endpoint} (and the by-resolution variant map). Table shapes
    seen in app.py: {(lane, mode): str | {resolution: str}},
    {lane: str}, {lane: {mode: str}}, {lane: {"slug": str}},
    {lane: (endpoint, kind)}."""
    if not isinstance(table, dict):
        return
    for key, val in table.items():
        if isinstance(key, tuple) and len(key) == 2 \
                and all(isinstance(x, str) for x in key):
            lane, mode = key
            if lane not in lane_ids:
                continue
            if isinstance(val, str):
                out[(provider, lane, mode)] = val
            elif isinstance(val, dict) and val and all(
                    isinstance(v, str) for v in val.values()):
                res_out[(provider, lane, mode)] = dict(val)
            continue
        if not isinstance(key, str) or key not in lane_ids:
            continue
        lane = key
        if isinstance(val, str):
            for mode in _MODE_KEYS:
                out.setdefault((provider, lane, mode), val)
        elif isinstance(val, tuple) and val \
                and isinstance(val[0], str):
            for mode in _MODE_KEYS:
                out.setdefault((provider, lane, mode), val[0])
        elif isinstance(val, dict):
            if isinstance(val.get("slug"), str):
                for mode in _MODE_KEYS:
                    out.setdefault((provider, lane, mode),
                                   val["slug"])
            else:
                for mode, ep in val.items():
                    if mode in _MODE_KEYS and isinstance(ep, str):
                        out[(provider, lane, mode)] = ep


def _submit_provider_name(func_name):
    """submit_kie_job / _submit_kie_veo -> 'kie'; None for
    functions that are not provider submit paths."""
    n = func_name
    for prefix in ("submit_", "_submit_"):
        if n.startswith(prefix):
            rest = n[len(prefix):]
            return rest.split("_")[0] or None
    return None


def app_dispatch_endpoints(app_source, lane_ids):
    """{(provider, lane, mode): endpoint} plus a by-resolution
    table, extracted from the application's dispatch code.
    Local dicts inside a submit function count only when every
    key is a lane id (a (lane, mode) slug table) or a lane id
    mapped to a string (a model-id table), so size tables,
    resolution tables and mode tables inside the same
    functions are never mistaken for endpoints."""
    tree = ast.parse(app_source)
    out, res_out = {}, {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and len(node.targets) == 1 \
                and isinstance(node.targets[0], ast.Name) \
                and node.targets[0].id in _NAMED_DISPATCH_MAPS:
            _absorb_endpoint_table(
                out, res_out,
                _NAMED_DISPATCH_MAPS[node.targets[0].id],
                _literal(node.value), lane_ids)
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef,
                                 ast.AsyncFunctionDef)):
            continue
        provider = _submit_provider_name(node.name)
        if not provider:
            continue
        for sub in ast.walk(node):
            if not isinstance(sub, ast.Dict):
                continue
            keys = []
            ok = True
            for k in sub.keys:
                if isinstance(k, ast.Tuple) and len(k.elts) == 2:
                    pair = _literal(k)
                    if not (isinstance(pair, tuple)
                            and isinstance(pair[0], str)):
                        ok = False
                        break
                    keys.append(pair)
                elif isinstance(k, ast.Constant) \
                        and isinstance(k.value, str):
                    keys.append(k.value)
                else:
                    ok = False
                    break
            if not ok or not keys:
                continue
            if all(isinstance(k, tuple) for k in keys):
                if not all(k[0] in lane_ids for k in keys):
                    continue
            elif not all(k in lane_ids for k in keys):
                continue
            _absorb_endpoint_table(out, res_out, provider,
                                   _literal(sub), lane_ids)
    for (prov, lane, mode), ep in _SPECIAL_DISPATCH_ENDPOINTS.items():
        if mode == "*":
            for m in _MODE_KEYS:
                out.setdefault((prov, lane, m), ep)
        else:
            out[(prov, lane, mode)] = ep
    return out, res_out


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
    # Catalog expansion (2026-12-22): six VidLab lanes wired
    # into the application from VidLab's captured catalog
    # (GET /v1/models, audit capture of 2026-12-21). Rates
    # are the catalog's base per-second prices in cents;
    # the +video_input variants live in pricing.py's
    # reference table. Payloads are PAYLOAD-UNVERIFIED and
    # the lanes sit in the application's UNPROVEN_LANES, so
    # real submissions stay disabled until Jack authorizes
    # them. Gemini Omni 1.2 Flash is NOT here: the
    # application already carries that build (omni12 on
    # UnificAlly), so its VidLab route competes as a
    # registry candidate instead of a duplicate lane. Wan
    # 2.7 Video Edit is not here either: its catalog entry
    # requires a video input, a mode shape the picker does
    # not carry yet.
    "wan4_preview": {
        "display_name": "Wan 4 Preview",
        "category": "video",
        "base_provider": "vidlab",
        "product": "wan-4-preview",
        "modes": {
            "text": "wan-4-preview",
            "image": "wan-4-preview",
            "reference": "wan-4-preview",
        },
        "duration_bounds": [2, 45],
        "ref_caps": [50, 10, 10],
        "audio": {"native_speech": False, "native_audio": True,
                  "note": "generate_audio published on the "
                          "VidLab route; dialogue is not "
                          "documented in the captured catalog "
                          "(read 2026-12-21)"},
        "rates_cents": {"480p": 2.5, "720p": 5.0,
                        "1080p": 10.0},
        "cost_shape_seconds": 10.0,
    },
    "wan4_prime": {
        "display_name": "Wan 4 Prime",
        "category": "video",
        "base_provider": "vidlab",
        "product": "wan-4-prime",
        "modes": {
            "text": "wan-4-prime",
            "image": "wan-4-prime",
            "reference": "wan-4-prime",
        },
        "duration_bounds": [2, 45],
        "ref_caps": [50, 10, 10],
        "audio": {"native_speech": False, "native_audio": True,
                  "note": "generate_audio published on the "
                          "VidLab route; dialogue is not "
                          "documented in the captured catalog "
                          "(read 2026-12-21)"},
        "rates_cents": {"480p": 5.8, "720p": 11.6,
                        "1080p": 23.1},
        "cost_shape_seconds": 10.0,
    },
    "seedance25_priority": {
        "display_name": "Seedance 2.5 Priority",
        "category": "video",
        "base_provider": "vidlab",
        "product": "seedance-2-5-priority",
        "modes": {
            "text": "seedance-2.5-priority",
            "image": "seedance-2.5-priority",
            "reference": "seedance-2.5-priority",
        },
        "duration_bounds": [4, 30],
        "ref_caps": [30, 10, 10],
        "audio": {"native_speech": True, "native_audio": True,
                  "note": "Seedance native audio incl. "
                          "dialogue; generate_audio on; "
                          "priority processing tier "
                          "(captured catalog, read 2026-12-21)"},
        "rates_cents": {"480p": 9.9, "720p": 23.1,
                        "1080p": 57.2},
        "cost_shape_seconds": 10.0,
    },
    "wan27_r2v": {
        "display_name": "Wan 2.7 R2V",
        "category": "video",
        "base_provider": "vidlab",
        "product": "wan-2-7-r2v",
        "modes": {
            "text": "wan-2.7-r2v",
            "image": "wan-2.7-r2v",
            "reference": "wan-2.7-r2v",
        },
        "duration_bounds": [2, 15],
        "ref_caps": [5, 5, 0],
        "audio": {"native_speech": False, "native_audio": False,
                  "note": "the captured VidLab catalog "
                          "publishes no audio parameter for "
                          "this model (read 2026-12-21)"},
        "rates_cents": {"720p": 9.0, "1080p": 14.0},
        "cost_shape_seconds": 10.0,
    },
    "gemini_omni": {
        "display_name": "Gemini Omni",
        "category": "video",
        "base_provider": "vidlab",
        "product": "gemini-omni",
        "modes": {
            "text": "gemini-omni",
            "image": "gemini-omni",
            "reference": "gemini-omni",
        },
        "duration_bounds": [4, 10],
        "ref_caps": [7, 0, 0],
        "audio": {"native_speech": True, "native_audio": True,
                  "note": "native synchronized speech, "
                          "dialogue, and sound effects "
                          "(Google's description in the "
                          "captured VidLab catalog, read "
                          "2026-12-21)"},
        "rates_cents": {"720p": 10.0, "1080p": 10.0,
                        "4K": 23.0},
        "cost_shape_seconds": 10.0,
    },
    "vidu_q4_preview": {
        "display_name": "Vidu Q4 Preview",
        "category": "video",
        "base_provider": "vidlab",
        "product": "vidu-q4-preview",
        "modes": {
            "image": "vidu-q4-preview",
            "reference": "vidu-q4-preview",
        },
        "duration_bounds": [3, 15],
        "ref_caps": [15, 0, 0],
        "audio": {"native_speech": False, "native_audio": True,
                  "note": "sold with sound in the captured "
                          "VidLab catalog; dialogue is not "
                          "documented (read 2026-12-21)"},
        "rates_cents": {"480p": 6.0, "720p": 12.0,
                        "1080p": 13.0, "2K": 21.0,
                        "4K": 42.0},
        "cost_shape_seconds": 10.0,
    },
    # Catalog expansion wave 3 (2026-12-22): nine video
    # lanes wired into the application from fal's captured
    # endpoint schemas, pricing overrides and billing
    # records (audit expansion harvest of 2026-12-21).
    # Rates are fal's base per-second prices in cents;
    # mode and posture variants (HeyGen's reference rates,
    # the Veo pair's and PixVerse C1's audio postures) live
    # in pricing.py's variant tables, the same split the
    # wave 1 comment above records. The two flat lanes
    # carry their worst-case per-second ceilings here, so
    # the code cost at each lane's one sold shape (5
    # seconds) lands exactly on its flat per-generation
    # cost in pricing.py's FLAT_CLIP_COST_CENTS. Payloads
    # are PAYLOAD-UNVERIFIED and the lanes sit in the
    # application's UNPROVEN_LANES, so real submissions
    # stay disabled until Jack authorizes them.
    "heygen_video": {
        "display_name": "HeyGen Video",
        "category": "video",
        "base_provider": "fal",
        "product": "heygen-video",
        "modes": {
            "text": "heygen/heygen-video/text-to-video",
            "image": "heygen/heygen-video/image-to-video",
            "reference": "heygen/heygen-video/reference-to-video",
        },
        "duration_bounds": [5, 30],
        "ref_caps": [8, 8, 8],
        "audio": {"native_speech": False, "native_audio": True,
                  "note": "HeyGen Video generates its own "
                          "sound in the same pass (fal's "
                          "catalog line, read 2026-12-22); "
                          "no dialogue claim is published; "
                          "the endpoint renders 768p at the "
                          "tier the application sells as 720p"},
        "rates_cents": {"480p": 2.0, "720p": 3.5,
                        "1080p": 7.5, "2K": 7.5},
        "cost_shape_seconds": 10.0,
    },
    "veo3_fal": {
        "display_name": "Veo 3",
        "category": "video",
        "base_provider": "fal",
        "product": "veo-3",
        "modes": {
            "text": "fal-ai/veo3",
            "image": "fal-ai/veo3/image-to-video",
            "reference": "fal-ai/veo3/reference-to-video",
        },
        "duration_bounds": [4, 8],
        "ref_caps": [3, 0, 0],
        "audio": {"native_speech": True, "native_audio": True,
                  "note": "Veo 3 generates native audio "
                          "including dialogue on its fal "
                          "endpoints; fal prices the audio "
                          "postures apart ($0.40 on, $0.20 "
                          "off per second)"},
        "rates_cents": {"720p": {"on": 40.0, "off": 20.0},
                        "1080p": {"on": 40.0, "off": 20.0}},
        "cost_shape_seconds": 10.0,
    },
    "veo3_fast_fal": {
        "display_name": "Veo 3 Fast",
        "category": "video",
        "base_provider": "fal",
        "product": "veo-3-fast",
        "modes": {
            "text": "fal-ai/veo3/fast",
            "image": "fal-ai/veo3/fast/image-to-video",
            "reference": "fal-ai/veo3/fast/reference-to-video",
        },
        "duration_bounds": [4, 8],
        "ref_caps": [3, 0, 0],
        "audio": {"native_speech": True, "native_audio": True,
                  "note": "Veo 3 Fast generates native audio "
                          "including dialogue on its fal "
                          "endpoints; fal prices the audio "
                          "postures apart ($0.15 on, $0.10 "
                          "off per second)"},
        "rates_cents": {"720p": {"on": 15.0, "off": 10.0},
                        "1080p": {"on": 15.0, "off": 10.0}},
        "cost_shape_seconds": 10.0,
    },
    "pixverse_c1": {
        "display_name": "PixVerse C1",
        "category": "video",
        "base_provider": "fal",
        "product": "pixverse-c1",
        "modes": {
            "text": "fal-ai/pixverse/c1/text-to-video",
            "image": "fal-ai/pixverse/c1/image-to-video",
            "reference": "fal-ai/pixverse/c1/reference-to-video",
        },
        "duration_bounds": [1, 15],
        "ref_caps": [8, 0, 0],
        "audio": {"native_speech": False, "native_audio": True,
                  "note": "PixVerse C1 generates sound "
                          "behind its fal switch; fal prices "
                          "the postures apart at every tier "
                          "and mode; no dialogue claim is "
                          "published (read 2026-12-22); the "
                          "endpoint renders 540p at the tier "
                          "the application sells as 480p"},
        "rates_cents": {"360p": {"on": 4.0, "off": 3.0},
                        "480p": {"on": 5.0, "off": 4.0},
                        "720p": {"on": 6.5, "off": 5.0},
                        "1080p": {"on": 12.0, "off": 9.5}},
        "cost_shape_seconds": 10.0,
    },
    "hailuo02_fast": {
        "display_name": "MiniMax Hailuo 02 Fast",
        "category": "video",
        "base_provider": "fal",
        "product": "hailuo-02-fast",
        "modes": {
            "image": "fal-ai/minimax/hailuo-02-fast/image-to-video",
        },
        "duration_bounds": [6, 10],
        "ref_caps": [0, 0, 0],
        "audio": {"native_speech": False, "native_audio": False,
                  "note": "Hailuo 02 Fast publishes no audio "
                          "on its fal schema (read 2026-12-22); "
                          "it renders at 512p, sold as the "
                          "480p tier"},
        "rates_cents": {"480p": 1.7},
        "cost_shape_seconds": 10.0,
    },
    "framepack_f1": {
        "display_name": "FramePack F1",
        "category": "video",
        "base_provider": "fal",
        "product": "framepack-f1",
        "modes": {
            "image": "fal-ai/framepack/f1",
        },
        "duration_bounds": [1, 30],
        "ref_caps": [0, 0, 0],
        "audio": {"native_speech": False, "native_audio": False,
                  "note": "FramePack F1 publishes no audio "
                          "on its fal schema (read 2026-12-22); "
                          "fal's captured billing carries one "
                          "per-second price with no resolution "
                          "split"},
        "rates_cents": {"480p": 3.33, "720p": 3.33},
        "cost_shape_seconds": 10.0,
    },
    "vidu_q1": {
        "display_name": "Vidu Q1",
        "category": "video",
        "base_provider": "fal",
        "product": "vidu-q1",
        "modes": {
            "text": "fal-ai/vidu/q1/text-to-video",
            "image": "fal-ai/vidu/q1/image-to-video",
            "reference": "fal-ai/vidu/q1/reference-to-video",
        },
        "duration_bounds": [5, 5],
        "ref_caps": [8, 0, 0],
        "audio": {"native_speech": False, "native_audio": False,
                  "note": "Vidu Q1 publishes no audio on "
                          "its fal schemas (read 2026-12-22); "
                          "flat $0.40 per generation at its "
                          "one shape; fal's harvest marks the "
                          "reference endpoint as still rolling "
                          "out"},
        "rates_cents": {"1080p": 8.0},
        "cost_shape_seconds": 5.0,
    },
    "kandinsky6_pro": {
        "display_name": "Kandinsky 6 Pro",
        "category": "video",
        "base_provider": "fal",
        "product": "kandinsky-6-pro",
        "modes": {
            "text": "fal-ai/kandinsky6-pro/text-to-video",
            "image": "fal-ai/kandinsky6-pro/image-to-video",
        },
        "duration_bounds": [5, 5],
        "ref_caps": [0, 0, 0],
        "audio": {"native_speech": False, "native_audio": True,
                  "note": "Kandinsky 6 Pro generates audio "
                          "in the same pass behind its fal "
                          "switch; no dialogue claim is "
                          "published; flat per generation at "
                          "the default shape ($1.35 text, "
                          "$1.40 image), the lane's governing "
                          "cost is the higher figure"},
        "rates_cents": {"480p": 28.0},
        "cost_shape_seconds": 5.0,
    },
    "ltxv13b_distilled": {
        "display_name": "LTX Video 13B Distilled",
        "category": "video",
        "base_provider": "fal",
        "product": "ltxv-13b-098-distilled",
        "modes": {
            "text": "fal-ai/ltxv-13b-098-distilled",
            "image": "fal-ai/ltxv-13b-098-distilled/image-to-video",
        },
        "duration_bounds": [1, 60],
        "ref_caps": [0, 0, 0],
        "audio": {"native_speech": False, "native_audio": False,
                  "note": "LTX Video 13B Distilled publishes "
                          "no audio on its fal schema (read "
                          "2026-12-22); the schema counts "
                          "frames at a default 24 frames per "
                          "second"},
        "rates_cents": {"480p": 2.0, "720p": 2.0},
        "cost_shape_seconds": 10.0,
    },
    # HappyWan Spicy (2026-12-22): the unrestricted
    # HappyWan variant wired into the application on
    # SpicyAPI from the supplier's own model page and per
    # mode API pages, read 2026-12-22: $0.0663 / $0.1325 /
    # $0.265 a second at 480p / 720p / 1080p in every mode,
    # takes from 2 to 15 seconds, reference caps 7 images /
    # 10 videos / 10 audios, native audio with a
    # generate_audio switch. Payloads are
    # PAYLOAD-UNVERIFIED and the lane sits in the
    # application's UNPROVEN_LANES, so real submissions
    # stay disabled until Jack authorizes them.
    "happywan_spicy": {
        "display_name": "HappyWan Spicy",
        "category": "video",
        "base_provider": "spicyapi",
        "product": "happywan-spicy",
        "modes": {
            "text": "alibaba/happywan-spicy/text-to-video",
            "image": "alibaba/happywan-spicy/image-to-video",
            "reference": "alibaba/happywan-spicy/reference-to-video",
        },
        "duration_bounds": [2, 15],
        "ref_caps": [7, 10, 10],
        "audio": {"native_speech": True, "native_audio": True,
                  "note": "HappyWan Spicy generates native "
                          "dialogue, music and sound effects "
                          "in the same pass (SpicyAPI's model "
                          "page, read 2026-12-22); its schema "
                          "carries a generate_audio switch, "
                          "on by default"},
        "rates_cents": {"480p": 6.63, "720p": 13.25,
                        "1080p": 26.5},
        "cost_shape_seconds": 10.0,
    },
    # Voxtral Mini TTS 3.1 (2026-12-22): Mistral direct
    # speech wired from Mistral's own docs and pricing page
    # that day, $13 per million characters. The account
    # holds no API subscription or key yet and funding never
    # gates wiring, so the lane lists and quotes with
    # creates refused as unproven until a proof job Jack
    # approves. Payload is PAYLOAD-UNVERIFIED.
    "voxtral_mini_tts_31": {
        "display_name": "Voxtral Mini TTS 3.1",
        "category": "audio",
        "base_provider": "mistral",
        "product": "voxtral-mini-tts-3-1",
        "endpoint": "voxtral-mini-tts-3-1",
        "modes": {"text": "voxtral-mini-tts-3-1"},
        "duration_bounds": None,
        "ref_caps": None,
        "audio": None,
        "unit_raw": ("1000_characters", 1.3),
        "source": "platform/app.py + platform/pricing.py as "
                  "wired 2026-12-22; Mistral docs and pricing "
                  "read 2026-12-22",
    },
    # Catalog expansion wave 2 (2026-12-22): sixteen image
    # lanes wired into the application from fal's captured
    # endpoint schemas and prices (audit expansion harvest
    # of 2026-12-21). Costs are per image, keyed by the
    # sold size ("sizes": size key -> raw cents in
    # pricing.py's IMAGE_LANES): flat rates on the aspect
    # and pixel lanes, and the per-megapixel lanes priced
    # at the captured per-megapixel rate times 1024x1024's
    # exact megapixels (1.048576), the native formula
    # preserved at the sold shape. Payloads are
    # PAYLOAD-UNVERIFIED and the lanes sit in the
    # application's UNPROVEN_LANES, so real submissions
    # stay disabled until Jack authorizes them. The fal
    # Gemini image endpoints are NOT here: they are the
    # same builds the nano_banana lanes already sell, so
    # their routes compete as registry candidates. GPT
    # Image 1 is not here either: VidLab's captured catalog
    # still lists it, but Jack ordered that lane removed
    # on 2026-11-25 because OpenAI shut the model down.
    "ideogram_v3": {
        "display_name": "Ideogram V3",
        "category": "image",
        "base_provider": "fal",
        "product": "ideogram-v3",
        "endpoint": "fal-ai/ideogram/v3",
        "modes": {"text": "fal-ai/ideogram/v3",
                  "image": "fal-ai/ideogram/v3",
                  "reference": "fal-ai/ideogram/v3"},
        "duration_bounds": None,
        "ref_caps": None,
        "audio": None,
        "sizes": {"1024x1024": 3.0},
        "source": "platform/app.py + platform/pricing.py as "
                  "wired 2026-12-22; fal catalog capture read "
                  "2026-12-21",
    },
    "ideogram_v2": {
        "display_name": "Ideogram V2",
        "category": "image",
        "base_provider": "fal",
        "product": "ideogram-v2",
        "endpoint": "fal-ai/ideogram/v2",
        "modes": {"text": "fal-ai/ideogram/v2",
                  "image": "fal-ai/ideogram/v2",
                  "reference": "fal-ai/ideogram/v2"},
        "duration_bounds": None,
        "ref_caps": None,
        "audio": None,
        "sizes": {"1:1": 8.0, "16:9": 8.0, "9:16": 8.0,
                  "4:3": 8.0, "3:4": 8.0, "3:2": 8.0,
                  "2:3": 8.0, "16:10": 8.0, "10:16": 8.0,
                  "3:1": 8.0, "1:3": 8.0},
        "source": "platform/app.py + platform/pricing.py as "
                  "wired 2026-12-22; fal catalog capture read "
                  "2026-12-21",
    },
    "ideogram_v2a": {
        "display_name": "Ideogram V2A",
        "category": "image",
        "base_provider": "fal",
        "product": "ideogram-v2a",
        "endpoint": "fal-ai/ideogram/v2a",
        "modes": {"text": "fal-ai/ideogram/v2a",
                  "image": "fal-ai/ideogram/v2a",
                  "reference": "fal-ai/ideogram/v2a"},
        "duration_bounds": None,
        "ref_caps": None,
        "audio": None,
        "sizes": {"1:1": 4.0, "16:9": 4.0, "9:16": 4.0,
                  "4:3": 4.0, "3:4": 4.0, "3:2": 4.0,
                  "2:3": 4.0, "16:10": 4.0, "10:16": 4.0,
                  "3:1": 4.0, "1:3": 4.0},
        "source": "platform/app.py + platform/pricing.py as "
                  "wired 2026-12-22; fal catalog capture read "
                  "2026-12-21",
    },
    "recraft_v3": {
        "display_name": "Recraft V3",
        "category": "image",
        "base_provider": "fal",
        "product": "recraft-v3",
        "endpoint": "fal-ai/recraft/v3/text-to-image",
        "modes": {"text": "fal-ai/recraft/v3/text-to-image",
                  "image": "fal-ai/recraft/v3/text-to-image",
                  "reference": "fal-ai/recraft/v3/text-to-image"},
        "duration_bounds": None,
        "ref_caps": None,
        "audio": None,
        "sizes": {"1024x1024": 4.0},
        "source": "platform/app.py + platform/pricing.py as "
                  "wired 2026-12-22; fal catalog capture read "
                  "2026-12-21",
    },
    "recraft_v41": {
        "display_name": "Recraft V4.1",
        "category": "image",
        "base_provider": "fal",
        "product": "recraft-v4-1",
        "endpoint": "fal-ai/recraft/v4.1/text-to-image",
        "modes": {"text": "fal-ai/recraft/v4.1/text-to-image",
                  "image": "fal-ai/recraft/v4.1/text-to-image",
                  "reference": "fal-ai/recraft/v4.1/text-to-image"},
        "duration_bounds": None,
        "ref_caps": None,
        "audio": None,
        "sizes": {"1024x1024": 3.5},
        "source": "platform/app.py + platform/pricing.py as "
                  "wired 2026-12-22; fal catalog capture read "
                  "2026-12-21",
    },
    "minimax_image01": {
        "display_name": "MiniMax Image 01",
        "category": "image",
        "base_provider": "fal",
        "product": "minimax-image-01",
        "endpoint": "fal-ai/minimax/image-01",
        "modes": {"text": "fal-ai/minimax/image-01",
                  "image": "fal-ai/minimax/image-01",
                  "reference": "fal-ai/minimax/image-01"},
        "duration_bounds": None,
        "ref_caps": None,
        "audio": None,
        "sizes": {"1:1": 1.0, "16:9": 1.0, "9:16": 1.0,
                  "4:3": 1.0, "3:4": 1.0, "3:2": 1.0,
                  "2:3": 1.0, "21:9": 1.0},
        "source": "platform/app.py + platform/pricing.py as "
                  "wired 2026-12-22; fal catalog capture read "
                  "2026-12-21",
    },
    "fibo2": {
        "display_name": "FIBO 2",
        "category": "image",
        "base_provider": "fal",
        "product": "fibo-2-generate",
        "endpoint": "bria/fibo-2/generate",
        "modes": {"text": "bria/fibo-2/generate",
                  "image": "bria/fibo-2/generate",
                  "reference": "bria/fibo-2/generate"},
        "duration_bounds": None,
        "ref_caps": None,
        "audio": None,
        "sizes": {"1:1": 4.0, "16:9": 4.0, "9:16": 4.0,
                  "4:3": 4.0, "3:4": 4.0, "3:2": 4.0,
                  "2:3": 4.0, "21:9": 4.0},
        "source": "platform/app.py + platform/pricing.py as "
                  "wired 2026-12-22; fal catalog capture read "
                  "2026-12-21",
    },
    "qwen_image1": {
        "display_name": "Qwen Image",
        "category": "image",
        "base_provider": "fal",
        "product": "fal-ai-qwen-image",
        "endpoint": "fal-ai/qwen-image",
        "modes": {"text": "fal-ai/qwen-image",
                  "image": "fal-ai/qwen-image",
                  "reference": "fal-ai/qwen-image"},
        "duration_bounds": None,
        "ref_caps": None,
        "audio": None,
        "sizes": {"1024x1024": 2.0972},
        "source": "platform/app.py + platform/pricing.py as "
                  "wired 2026-12-22; fal catalog capture read "
                  "2026-12-21",
    },
    "qwen_image_2512": {
        "display_name": "Qwen Image 2512",
        "category": "image",
        "base_provider": "fal",
        "product": "fal-ai-qwen-image-2512",
        "endpoint": "fal-ai/qwen-image-2512",
        "modes": {"text": "fal-ai/qwen-image-2512",
                  "image": "fal-ai/qwen-image-2512",
                  "reference": "fal-ai/qwen-image-2512"},
        "duration_bounds": None,
        "ref_caps": None,
        "audio": None,
        "sizes": {"1024x1024": 2.0972},
        "source": "platform/app.py + platform/pricing.py as "
                  "wired 2026-12-22; fal catalog capture read "
                  "2026-12-21",
    },
    "hidream_i1_full": {
        "display_name": "HiDream I1 Full",
        "category": "image",
        "base_provider": "fal",
        "product": "fal-ai-hidream-i1-full",
        "endpoint": "fal-ai/hidream-i1-full",
        "modes": {"text": "fal-ai/hidream-i1-full",
                  "image": "fal-ai/hidream-i1-full",
                  "reference": "fal-ai/hidream-i1-full"},
        "duration_bounds": None,
        "ref_caps": None,
        "audio": None,
        "sizes": {"1024x1024": 5.2429},
        "source": "platform/app.py + platform/pricing.py as "
                  "wired 2026-12-22; fal catalog capture read "
                  "2026-12-21",
    },
    "hidream_i1_fast": {
        "display_name": "HiDream I1 Fast",
        "category": "image",
        "base_provider": "fal",
        "product": "fal-ai-hidream-i1-fast",
        "endpoint": "fal-ai/hidream-i1-fast",
        "modes": {"text": "fal-ai/hidream-i1-fast",
                  "image": "fal-ai/hidream-i1-fast",
                  "reference": "fal-ai/hidream-i1-fast"},
        "duration_bounds": None,
        "ref_caps": None,
        "audio": None,
        "sizes": {"1024x1024": 1.0486},
        "source": "platform/app.py + platform/pricing.py as "
                  "wired 2026-12-22; fal catalog capture read "
                  "2026-12-21",
    },
    "hidream_o1": {
        "display_name": "HiDream O1",
        "category": "image",
        "base_provider": "fal",
        "product": "fal-ai-hidream-o1-image",
        "endpoint": "fal-ai/hidream-o1-image",
        "modes": {"text": "fal-ai/hidream-o1-image",
                  "image": "fal-ai/hidream-o1-image",
                  "reference": "fal-ai/hidream-o1-image"},
        "duration_bounds": None,
        "ref_caps": None,
        "audio": None,
        "sizes": {"1024x1024": 1.0486},
        "source": "platform/app.py + platform/pricing.py as "
                  "wired 2026-12-22; fal catalog capture read "
                  "2026-12-21",
    },
    "ernie_image": {
        "display_name": "ERNIE Image",
        "category": "image",
        "base_provider": "fal",
        "product": "fal-ai-ernie-image",
        "endpoint": "fal-ai/ernie-image",
        "modes": {"text": "fal-ai/ernie-image",
                  "image": "fal-ai/ernie-image",
                  "reference": "fal-ai/ernie-image"},
        "duration_bounds": None,
        "ref_caps": None,
        "audio": None,
        "sizes": {"1024x1024": 3.1457},
        "source": "platform/app.py + platform/pricing.py as "
                  "wired 2026-12-22; fal catalog capture read "
                  "2026-12-21",
    },
    "ernie_image_turbo": {
        "display_name": "ERNIE Image Turbo",
        "category": "image",
        "base_provider": "fal",
        "product": "ernie-image-turbo",
        "endpoint": "fal-ai/ernie-image/turbo",
        "modes": {"text": "fal-ai/ernie-image/turbo",
                  "image": "fal-ai/ernie-image/turbo",
                  "reference": "fal-ai/ernie-image/turbo"},
        "duration_bounds": None,
        "ref_caps": None,
        "audio": None,
        "sizes": {"1024x1024": 1.0486},
        "source": "platform/app.py + platform/pricing.py as "
                  "wired 2026-12-22; fal catalog capture read "
                  "2026-12-21",
    },
    "sd35_large": {
        "display_name": "Stable Diffusion 3.5 Large",
        "category": "image",
        "base_provider": "fal",
        "product": "fal-ai-stable-diffusion-v35-large",
        "endpoint": "fal-ai/stable-diffusion-v35-large",
        "modes": {"text": "fal-ai/stable-diffusion-v35-large",
                  "image": "fal-ai/stable-diffusion-v35-large",
                  "reference": "fal-ai/stable-diffusion-v35-large"},
        "duration_bounds": None,
        "ref_caps": None,
        "audio": None,
        "sizes": {"1024x1024": 6.8157},
        "source": "platform/app.py + platform/pricing.py as "
                  "wired 2026-12-22; fal catalog capture read "
                  "2026-12-21",
    },
    "zimage_base": {
        "display_name": "Z-Image Base",
        "category": "image",
        "base_provider": "fal",
        "product": "z-image-base",
        "endpoint": "fal-ai/z-image/base",
        "modes": {"text": "fal-ai/z-image/base",
                  "image": "fal-ai/z-image/base",
                  "reference": "fal-ai/z-image/base"},
        "duration_bounds": None,
        "ref_caps": None,
        "audio": None,
        "sizes": {"1024x1024": 1.0486},
        "source": "platform/app.py + platform/pricing.py as "
                  "wired 2026-12-22; fal catalog capture read "
                  "2026-12-21",
    },
}


# ------------------------------------------------------------------
# identity resolutions (finding 5 fix, Dec 22, 2026)
# ------------------------------------------------------------------
# Jack's review of 79f1448 named two duplicate customer labels.
# Endpoint evidence (the dispatch ids in platform/app.py, read
# Dec 22, 2026) settles both: neither is a distinct build.
#
# * grok_imagine (fal "xai/grok-imagine-video") is xAI's Grok
#   Imagine Video, the same build the grok lane already sells
#   through ToAPIs ("grok-video-1.0") and Kie ("grok-imagine").
#   Alternative provider, not a new model.
# * gemini_omni_flash (fal "google/gemini-omni-flash/v1.2") is
#   the Gemini Omni Flash v1.2 build, the same build the
#   omni12 lane already sells through BeatAPI
#   ("gemini-omni-1.2-flash") and UnificAlly
#   ("google/gemini-omni-flash-1.2-video"). omni10 is the
#   earlier v1.0 build on YouArt and stays its own lane; the
#   fal lane's label merely collided with its name.
#
# Resolution, per the picker rule (one row per model name per
# category): the two are NOT separate customer lanes. Their
# routes stay registered in the inventory and their quote
# records stay in quotes.json under their own product ids;
# the builder links those product ids to the surviving lane
# (lanes["identity_links"]) so the router weighs the routes
# as competing routes of the one lane -- public leads at
# their evidence class, never a second picker row. This is a
# named, evidence-backed resolution for exactly these two
# lanes, not a general identity merge: the Wan and Kling
# splits stand untouched.
IDENTITY_RESOLUTIONS = {
    "grok_imagine": {
        "into_lane": "grok",
        "linked_products": ["xai-grok-imagine-video"],
        "evidence": "fal endpoint xai/grok-imagine-video is "
                    "xAI's Grok Imagine Video; the grok lane "
                    "dispatches the same build as ToAPIs "
                    "grok-video-1.0 and Kie grok-imagine "
                    "(platform/app.py dispatch ids, read "
                    "2026-12-22)",
    },
    "gemini_omni_flash": {
        "into_lane": "omni12",
        "linked_products": ["gemini-omni-flash-v1-2"],
        "evidence": "fal endpoint google/gemini-omni-flash/"
                    "v1.2 is the Gemini Omni Flash v1.2 build; "
                    "the omni12 lane dispatches the same build "
                    "as BeatAPI gemini-omni-1.2-flash and "
                    "UnificAlly google/gemini-omni-flash-1.2-"
                    "video; omni10 is the separate v1.0 build "
                    "on YouArt (platform/app.py dispatch ids, "
                    "read 2026-12-22)",
    },
}

def add_integration_lanes(lanes):
    """Merge INTEGRATION_LANES into the main revision's lane
    table and code-cost rows. Returns the overlay record for
    meta.json. Lanes named in IDENTITY_RESOLUTIONS are not
    added as lanes: they are alternative providers for a
    build an existing lane already sells, so they register
    as identity links on the surviving lane instead."""
    overlay = []
    identity_links = {}
    for lane_id, spec in INTEGRATION_LANES.items():
        merged = IDENTITY_RESOLUTIONS.get(lane_id)
        if merged:
            identity_links.setdefault(
                merged["into_lane"], set()).update(
                merged["linked_products"])
            overlay.append({
                "lane_id": lane_id,
                "product": spec["product"],
                "provider": spec["base_provider"],
                "modes": sorted(spec["modes"]),
                "merged_into": merged["into_lane"],
                "linked_products": merged["linked_products"],
                "evidence": merged["evidence"],
                "source": "identity resolution, Dec 22, 2026 "
                          "(finding 5): alternative provider "
                          "for an existing lane's build, kept "
                          "as competing routes, never a "
                          "duplicate customer lane",
            })
            continue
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
            "category": spec["category"],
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
        if spec.get("unit_raw"):
            # Audio character lanes (2026-12-22): one code
            # cost row on the audit's own audio convention,
            # the raw price of one billing unit with the
            # native per character formula preserved exactly,
            # the same shape the frozen build carries for
            # ElevenLabs v3.
            unit, raw_cents = spec["unit_raw"]
            key = "|".join(["main", lane_id, "", "", ""])
            lanes["_code_costs"][key] = {
                "cost_usd": round(raw_cents / 100.0, 6),
                "basis": f"lane entry raw_cents ({unit})",
                "product": spec["product"],
                "dispatch_route":
                    f"{spec['base_provider']}::{spec['endpoint']}",
                "output_seconds": None,
                "input_seconds": None,
                "corrections_applied": True,
            }
        elif spec.get("sizes"):
            # Image lanes (catalog expansion wave 2,
            # 2026-12-22): per-image costs keyed by the sold
            # size, on the audit's own image convention (the
            # rows the frozen build already carries for the
            # image lanes): no mode, no audio posture, no
            # per-second rate, no output seconds. The native
            # per-image formula is preserved exactly.
            for size_key, raw_cents in spec["sizes"].items():
                key = "|".join(["main", lane_id, "", size_key, ""])
                lanes["_code_costs"][key] = {
                    "cost_usd": round(raw_cents / 100.0, 6),
                    "basis": "lane entry raw_cents (generation)",
                    "product": spec["product"],
                    "dispatch_route":
                        f"{spec['base_provider']}::{spec['endpoint']}",
                    "output_seconds": None,
                    "input_seconds": None,
                    "corrections_applied": True,
                }
        else:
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
            "source": spec.get(
                "source",
                "platform/app.py + platform/pricing.py "
                "as wired 2026-12-22; fal docs read "
                "2026-12-22"),
        })
    lanes["identity_links"] = {
        lane: sorted(products)
        for lane, products in identity_links.items()}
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
        # Second defect fix (Dec 22, 2026, Jack's review of
        # 79f1448): the first version derived the rate from
        # EVERY output-only row, which converted 110 flat
        # per-clip records across seven lanes (vidu_q2, the
        # Veo 3.1 family, omni10, omni11) into per-second
        # rates -- a five second Vidu Q2 clip read $0.1505
        # instead of its flat $0.3005. Native billing formulas
        # are preserved: a per-second rate is derived ONLY
        # from a basis that is itself per-second (the provider
        # rate table, a billing snapshot's output rate, or a
        # lane entry priced per output second). Flat per-clip
        # rows, per-generation rows, per-character rows and
        # input-second rows carry no derived rate; the router
        # prices them at their recorded shape or says the
        # price is not established, and the application bridge
        # prices flat lanes through pricing.flat_clip_raw_cents
        # itself.
        if row["input_seconds"] is None and row["output_seconds"] \
                and _basis_is_per_second(row["basis"]):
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

    # Dispatch-code endpoint fill (finding 1 fix, Dec 22,
    # 2026): the audit fixture's maps left endpoints blank
    # that the application's CURRENT dispatch code carries
    # outright (the fal tuple table, the Kie slug table, the
    # per-provider model-id tables inside the submit
    # functions). Extract them from platform/app.py itself and
    # fill every blank the code resolves, tagged
    # "dispatch_code" -- the same provenance the integration
    # lanes carry, because it is the same evidence: the code
    # that actually dispatches. A blank that survives this
    # fill is a genuine exception and stays "unresolved".
    app_source = (HERE / "app.py").read_text()
    all_lane_ids = set(INTEGRATION_LANES)
    for tag in ("main", "branch"):
        all_lane_ids.update(lanes[tag])
    app_eps, app_res_eps = app_dispatch_endpoints(app_source,
                                                  all_lane_ids)
    for tag in ("main", "branch"):
        for lid, lane in lanes[tag].items():
            for md, mode in lane["modes"].items():
                if mode["endpoint"]:
                    continue
                ep = app_eps.get((mode["provider"], lid, md))
                if ep:
                    mode["endpoint"] = ep
                    mode["endpoint_source"] = "dispatch_code"
                    continue
                by_res = app_res_eps.get((mode["provider"],
                                          lid, md))
                if by_res:
                    mode["resolution_endpoints"] = dict(by_res)
                    mode["endpoint_source"] = "dispatch_code"
            for md, per in (lane.get("resolution_routes")
                            or {}).items():
                for res, rr in per.items():
                    if rr["endpoint"]:
                        continue
                    ep = app_eps.get((rr["provider"], lid, md))
                    if ep:
                        rr["endpoint"] = ep
                        rr["endpoint_source"] = "dispatch_code"
    # Unsupported-mode classification (Dec 22, 2026): a mode a
    # lane's mode override names a provider for, that the
    # fixture carries no dispatch for, and that NO provider's
    # dispatch code carries an endpoint for, is not a blank --
    # it is a mode the application does not offer. The four
    # LTX 2.5 reference rows are the case Jack named: the app
    # exposes only text and image endpoints for ltx25 and its
    # reference capacity is zero, so reference requests are
    # refused at validation. Record the mode explicitly as
    # unsupported (provider from the override, endpoint blank
    # by classification, never routed) instead of leaving it
    # indistinguishable from a missing record.
    for tag, fx_name in (("main", "code_fixture.json"),
                         ("branch", "code_fixture_branch.json")):
        fixture = json.loads((inputs / fx_name).read_text())
        fmaps = {ent.get("name", ""): ent.get("value")
                 for ent in fixture.get("dispatch_maps", [])}
        mode_overrides = fmaps.get(
            "MODEL_PROVIDER_MODE_OVERRIDES") or {}
        ref_caps_map = fmaps.get("MODEL_REF_CAPS") or {}
        for lid, lane in lanes[tag].items():
            for md, prov in (mode_overrides.get(lid)
                             or {}).items():
                if md in lane["modes"]:
                    continue
                if any(key[1] == lid and key[2] == md
                       for key in app_eps):
                    continue
                caps = ref_caps_map.get(lid)
                lane["modes"][md] = {
                    "provider": prov,
                    "endpoint": "",
                    "endpoint_source": "unsupported",
                    "unsupported": (
                        "the application names this provider "
                        "for the mode but carries no dispatch "
                        "endpoint for it on any provider"
                        + (" and the lane's reference capacity "
                           "is zero" if caps == [0, 0, 0] else "")
                        + "; the mode is refused at validation "
                          "and is classified unsupported, "
                          "never routed"),
                }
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
        "identity_resolutions": {
            "note": "Duplicate-label resolutions from Jack's "
                    "review of 79f1448 (Dec 22, 2026), settled "
                    "on endpoint evidence: grok_imagine and "
                    "gemini_omni_flash are alternative "
                    "providers for builds the grok and omni12 "
                    "lanes already sell, so they register as "
                    "identity links (competing routes) on the "
                    "surviving lanes, never as duplicate "
                    "customer lanes. Named for exactly these "
                    "two; the Wan and Kling identity splits "
                    "stand untouched.",
            "resolutions": IDENTITY_RESOLUTIONS,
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
