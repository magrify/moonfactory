"""Local checks for the WaveSpeed catalog sweep (2026-12-18).

Jack's order: find every video and image model WaveSpeed
offers that Moonfactory does not carry, wire the genuine
gaps at the cheapest verified route, and switch any shared
model where WaveSpeed is cheaper. The full WaveSpeed
catalog (1,236 endpoints, pulled from WaveSpeed's own
public model list on 2026-12-18) collapses to endpoint
variants of models already carried, plus the gaps and
switches below. Prices were verified on WaveSpeed's own
model pages; logged-in account rates could not be read
this run (the API key lives only in the Modal secret
store and no Modal spend was authorized), so every figure
here is WaveSpeed's public list price, the basis the house
prices lanes on.

Pinned facts:

- wan3_unc and seedance25_unc switched from SpicyAPI to
  WaveSpeed: WaveSpeed list ($0.05/$0.10/$0.20 and
  $0.18/$0.36/$0.90 per second) undercuts SpicyAPI
  ($0.057/$0.114/$0.228 and $0.216/$0.432/$1.08) at every
  tier. A 10% promo was running on both pages; the lanes
  price on list, never the promo. The SpicyAPI rates are
  recorded in DISPLACED_RATES under the _spicyapi names,
  the SpicyAPI submit path and model ids stay wired as
  the spare, and the lanes' controls (sound, prompt
  expansion, seed -- the WaveSpeed spicy schemas document
  the same field names) bind to the wavespeed builder
  with spicyapi kept in the builder pair so the spare
  submit still applies them. Customer prices do not
  move: both shelves stay frozen on the SpicyAPI basis
  in SHELF_PROVIDER_RATES and the saving lands as
  margin (the house reroute rule). wan3prime_unc stays
  on SpicyAPI untouched.
- Kling O3 Standard and Pro are new lanes on WaveSpeed
  (Moonfactory carried O1 and 2.6, not O3): $0.084/s
  silent and $0.112/s with sound (Standard, sold as the
  720p tier), $0.112/s silent and $0.14/s with sound
  (Pro, sold as the 1080p tier), 3 to 15 seconds, text /
  image / reference modes. The rate rows carry the
  with-sound rates because the sound control is an
  included toggle priced on that basis (the Kling 3.0
  convention). Reference mode sells up to 7 images; the
  endpoints' optional reference video is not sold (it
  bills at 1.5x the no-sound rate, which the single rate
  row does not price). No seed field is documented, so
  none is sold. Customer price is the x1.25 minimum
  (no Higgsfield figure is recorded for O3 as a
  Moonfactory lane); the owner pays raw cost.
- Not wired, with reasons recorded in the run report:
  Sora 2 / Sora 2 Pro (WaveSpeed's own page carries a
  retirement notice saying generations may fall back to
  alternative models without notice -- a silent fallback
  is never sold here); Meta Muse Image / Video (Meta's
  terms bar resale without written authorization, and
  its geographic policy bars Muse Video 2 for Texas);
  Seedance 2.6 (wired separately the same day); the
  image-model gaps (no WaveSpeed image submit path
  exists in the codebase yet -- the Soul ID branch is
  building it).

PAYLOAD-UNVERIFIED like every lane until a funded job
proves the submit; no proof job ran (MODAL SPEND: NONE
AUTHORIZED). No Modal calls, no network, no generation.

Run:  modal-venv python scratch/check_wavespeed_catalog_lanes.py
"""
import ast
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))

import app  # noqa: E402
import controls  # noqa: E402
import pricing  # noqa: E402

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)
    return cond


SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)


def func_src(name):
    for node in ast.walk(TREE):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and node.name == name:
            return ast.get_source_segment(SRC, node) or ""
    return ""


RATES = pricing.PROVIDER_RATES_CENTS_PER_SECOND
DISPLACED = pricing.DISPLACED_RATES_CENTS_PER_SECOND \
    if hasattr(pricing, "DISPLACED_RATES_CENTS_PER_SECOND") \
    else pricing.DISPLACED_RATES

# -- the two switches -------------------------------------------------------

check(app.MODEL_PROVIDER.get("wan3_unc") == "wavespeed",
      "wan3_unc does not route to wavespeed")
check(app.MODEL_PROVIDER.get("seedance25_unc") == "wavespeed",
      "seedance25_unc does not route to wavespeed")
check(RATES.get("wan3_unc")
      == {"480p": 5.0, "720p": 10.0, "1080p": 20.0},
      "wan3_unc rate is not WaveSpeed's $0.05/$0.10/$0.20 list")
check(RATES.get("seedance25_unc")
      == {"480p": 18.0, "720p": 36.0, "1080p": 90.0},
      "seedance25_unc rate is not WaveSpeed's $0.18/$0.36/$0.90 list")
check(DISPLACED.get("wan3_unc_spicyapi")
      == {"480p": 5.7, "720p": 11.4, "1080p": 22.8},
      "wan3_unc_spicyapi displaced rate missing or moved")
check(DISPLACED.get("seedance25_unc_spicyapi")
      == {"480p": 21.6, "720p": 43.2, "1080p": 108.0},
      "seedance25_unc_spicyapi displaced rate missing or moved")
check('"wan3_unc": "alibaba/wan-3.0-spicy/image-to-video"' in SRC
      and '"seedance25_unc": '
      '"bytedance/seedance-2.5-spicy/image-to-video"' in SRC,
      "the SpicyAPI spare model ids for the switched lanes are gone")

for mid, fields in (
        ("wan3_unc", (("audio", "generate_audio"),
                      ("prompt_expansion", "enable_prompt_expansion"),
                      ("seed", "seed"))),
        ("seedance25_unc", (("audio", "generate_audio"),
                            ("seed", "seed")))):
    entry = controls.VIDEO_CONTROLS.get(mid) or {}
    got = tuple((c["id"], c["submit"]["field"])
                for c in entry.get("controls") or ())
    check(got == fields, f"{mid} controls drifted: {got}")
    for c in entry.get("controls") or ():
        check(c["submit"]["builder"] == ("wavespeed", "spicyapi"),
              f"{mid} control {c['id']} is not bound to the "
              "wavespeed primary / spicyapi spare builder pair")

# Customer prices on the switched lanes do not move: their
# shelves stay frozen on the SpicyAPI basis in
# SHELF_PROVIDER_RATES (the house reroute rule), the route
# saving lands as margin, and the owner pays the new true
# WaveSpeed rate. check_post_cost_cut.py pins the debits.
SHELF = pricing.SHELF_PROVIDER_RATES_CENTS_PER_SECOND
check(SHELF.get("wan3_unc")
      == {"480p": 5.7, "720p": 11.4, "1080p": 22.8},
      "wan3_unc shelf is not frozen on the SpicyAPI basis")
check(SHELF.get("seedance25_unc")
      == {"480p": 21.6, "720p": 43.2, "1080p": 108.0},
      "seedance25_unc shelf is not frozen on the SpicyAPI basis")
for mid, sells, owners in (
        ("wan3_unc", {"480p": 7.25, "720p": 14.375,
                      "1080p": 28.626},
         {"480p": 5.01, "720p": 10.01, "1080p": 20.01}),
        ("seedance25_unc", {"480p": 27.126, "720p": 54.126,
                            "1080p": 135.125},
         {"480p": 18.01, "720p": 36.01, "1080p": 90.01})):
    rates = {mid: RATES[mid]}
    for res, want in sells.items():
        lane = pricing.frontier_lane(mid, res, rates)
        check(lane["sell_cents_per_second"] == want,
              f"{mid} {res} customer sell moved off the "
              f"frozen shelf: {lane['sell_cents_per_second']}")
        owner_lane = pricing.frontier_lane(mid, res, rates,
                                           owner=True)
        check(owner_lane["sell_cents_per_second"]
              == owners[res],
              f"{mid} {res} owner rate is not the new "
              "WaveSpeed raw plus the post figure")
prime = controls.VIDEO_CONTROLS.get("wan3prime_unc") or {}
check(all(c["submit"]["builder"] == "spicyapi"
          for c in prime.get("controls") or ()),
      "wan3prime_unc controls moved off spicyapi (shared "
      "expand-toggle helper must keep its spicyapi default)")

submit = func_src("submit_wavespeed_job")
check('"alibaba/wan-3.0/image-to-video-spicy"' in submit
      and '"bytedance/seedance-2.5/image-to-video-spicy"' in submit,
      "the wavespeed submit lost the spicy lane paths")
check('apply_video_controls(payload, job, params, "wavespeed")'
      in submit,
      "the wavespeed submit lost its controls pass")

# -- the Kling O3 lanes ------------------------------------------------------

for mid, label, res, raw, cost, sell, est_raw, est_debit in (
        ("kling_o3", "Kling O3", "720p", 11.2, 11.21, 14.125,
         112.1, 142),
        ("kling_o3_pro", "Kling O3 Pro", "1080p", 14.0, 14.01,
         17.625, 140.1, 177)):
    check(RATES.get(mid) == {res: raw},
          f"{mid} rate is not the with-sound WaveSpeed basis")
    check(pricing.MODEL_RESOLUTIONS.get(mid) == (res,),
          f"{mid} resolutions drifted")
    check(app.MODEL_PROVIDER.get(mid) == "wavespeed",
          f"{mid} does not route to wavespeed")
    check(app.provider_for(mid, res) == "wavespeed",
          f"{mid} {res} does not resolve to wavespeed")
    rates = {mid: RATES[mid]}
    check(app.offered_resolutions(mid, rates) == [res],
          f"{mid} does not offer exactly the {res} tier")
    entry = next((m for m in app.MODELS if m["id"] == mid), None)
    check(entry is not None and entry.get("label") == label
          and entry.get("paid_only") is True,
          f"{mid} picker entry missing or mislabeled")
    check(mid in app.PER_SECOND_MODELS,
          f"{mid} missing from PER_SECOND_MODELS")
    check(app.native_lengths(mid) == list(range(3, 16)),
          f"{mid} lengths are not 3 to 15 whole seconds")
    check(app.ref_caps_for(mid) == (7, 0, 0),
          f"{mid} reference caps are not (7 images, 0, 0)")
    check(app.prompt_max_chars(mid) == 2000,
          f"{mid} prompt cap moved off the 2,000 house cap "
          "(the route publishes no prompt limit)")
    audio = app.LANE_AUDIO.get(mid) or {}
    check(audio.get("native_audio") is True
          and audio.get("native_speech") is False,
          f"{mid} audio flags drifted (sound yes, speech "
          "unconfirmed on the route)")
    centry = controls.VIDEO_CONTROLS.get(mid) or {}
    cgot = tuple((c["id"], c["submit"]["builder"],
                  c["submit"]["field"])
                 for c in centry.get("controls") or ())
    check(cgot == (("audio", "wavespeed", "sound"),),
          f"{mid} controls drifted: {cgot}")
    lane = pricing.frontier_lane(mid, res, rates)
    check(lane["cost_cents_per_second"] == cost
          and lane["sell_cents_per_second"] == sell
          and lane["pricing_basis"] == "standard"
          and lane["can_undercut"] is None
          and lane["higgsfield_effective_cents_per_second"]
          is None,
          f"{mid} pricing picture drifted: {lane}")
    owner_lane = pricing.frontier_lane(mid, res, rates,
                                       owner=True)
    check(owner_lane["sell_cents_per_second"] == cost,
          f"{mid} owner rate is not the raw WaveSpeed cost")
    est = pricing.per_second_estimate(mid, res, 10, 0.0, rates)
    check(est["raw_cost_cents"] == est_raw
          and est["balance_debit_cents"] == est_debit,
          f"{mid} 10s estimate drifted: {est}")

for slug in ("kwaivgi/kling-video-o3-std/text-to-video",
             "kwaivgi/kling-video-o3-std/image-to-video",
             "kwaivgi/kling-video-o3-std/reference-to-video",
             "kwaivgi/kling-video-o3-pro/text-to-video",
             "kwaivgi/kling-video-o3-pro/image-to-video",
             "kwaivgi/kling-video-o3-pro/reference-to-video"):
    check(f'"{slug}"' in submit,
          f"the wavespeed submit lost the {slug} path")

if failures:
    print("FAIL check_wavespeed_catalog_lanes")
    for f in failures:
        print(" -", f)
    sys.exit(1)
print("PASS check_wavespeed_catalog_lanes")
