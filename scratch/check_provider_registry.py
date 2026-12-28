"""Regression checks for the permanent provider registry and
routing engine (platform/provider_registry.py), Dec 22, 2026.

Local only, simulated submissions only: no provider calls, no
spend, no Modal. Run: python3 scratch/check_provider_registry.py
Exits non-zero on the first failing group summary.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent
                       / "platform"))
import provider_registry as pr

REG = pr.load_registry()
FAIL = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name +
          (f" -- {detail}" if detail and not cond else ""))
    if not cond:
        FAIL.append(name)


def req(**kw):
    base = dict(lane_id="seedance26", revision="main", mode="reference",
                resolution="1080p", audio="off", output_seconds=10,
                input_seconds=0, reference_kind="image",
                has_image_input=True)
    base.update(kw)
    return pr.Request(**base)


# ------------------------------------------------------------------
# 1. registry integrity and classification
# ------------------------------------------------------------------
counts = REG.classification_counts()
check("products total 11320", counts["total_records"] == 11320,
      str(counts["total_records"]))
check("unique model builds 9731",
      counts["unique_model_builds"] == 9731)
check("kinds classified",
      counts["by_kind"].get("quality_tier") == 932 and
      counts["by_kind"].get("non_model_record") == 69 and
      counts["by_kind"].get("operation") == 325 and
      counts["by_kind"].get("endpoint") == 232)
check("states classified",
      counts["by_state"] == {"proposed": 10351, "live": 841,
                             "branch_only": 74, "not_carried": 54})
check("routes inventoried 15054", len(REG.routes) == 15054)
# OpenRouter 33 reconciliation (Dec 22, 2026): the audit's final
# inventory carries 15,054 route keys; route_status.csv carried
# only 15,021 because the 33 OpenRouter video-catalog routes
# never entered expansion/final_inventory.csv. The builder now
# restores them from inputs/inventory.jsonl, endpoints verbatim,
# and meta.json records the reconciliation route by route.
_recon = REG.meta["openrouter_reconciliation"]
check("openrouter reconciliation records 33 routes",
      _recon["count"] == 33 and
      all(r["route_key"].startswith("OpenRouter::")
          for r in _recon["routes"]))
_route_keys = {r["key"] for r in REG.routes}
check("every reconciled route is in the registry",
      all(r["route_key"] in _route_keys for r in _recon["routes"]))
check("reconciled routes carry priced quote rows",
      all(r["priced_rows"] > 0 for r in _recon["routes"]))
check("reconciled routes document aliases (none exist)",
      all(r["aliases"] == [] for r in _recon["routes"]))
# Integration lanes (Dec 22, 2026): the three lanes the
# integration pass wired into the application join the main
# revision's lane table with endpoints resolved from the
# dispatch code itself.
check("main lanes 246 after integration overlays",
      len(REG.lanes["main"]) == 246)
for _lane, _mode, _endpoint in (
        ("ltx23", "text", "fal-ai/ltx-2.3/text-to-video"),
        ("ltx23", "image", "fal-ai/ltx-2.3/image-to-video"),
        ("framepack", "image", "fal-ai/framepack"),
        ("mischief1", "image", "tbc/mischief-1/image-to-video")):
    _route = REG.current_route("main", _lane, _mode)
    check(f"integration lane {_lane} {_mode} resolves",
          _route is not None
          and _route["endpoint"] == _endpoint
          and _route["endpoint_source"] == "dispatch_code")
check("integration overlay recorded in meta",
      len(REG.meta["integration_lanes"]["lanes"]) == 44)
# Catalog expansion lanes (Dec 22, 2026): six VidLab lanes
# wired into the application from the captured VidLab
# catalog join the main revision's lane table with their
# dispatch endpoints resolved.
for _lane, _mode, _endpoint in (
        ("wan4_preview", "text", "wan-4-preview"),
        ("wan4_prime", "reference", "wan-4-prime"),
        ("seedance25_priority", "image",
         "seedance-2.5-priority"),
        ("wan27_r2v", "reference", "wan-2.7-r2v"),
        ("gemini_omni", "text", "gemini-omni"),
        ("vidu_q4_preview", "image", "vidu-q4-preview")):
    _route = REG.current_route("main", _lane, _mode)
    check(f"expansion lane {_lane} {_mode} resolves",
          _route is not None
          and _route["endpoint"] == _endpoint
          and _route["endpoint_source"] == "dispatch_code")
_dec = pr.route_request(REG, pr.Request(
    lane_id="wan4_prime", mode="text", resolution="720p",
    audio="on", output_seconds=10.0))
check("wan4_prime shadow decision selects its vidlab route",
      _dec.selected["provider"] == "vidlab"
      and _dec.selected["endpoint"] == "wan-4-prime"
      and abs(_dec.selected["price_usd"] - 1.16) < 1e-9)
# Catalog expansion wave 3 (Dec 22, 2026): nine video
# lanes wired from the captured fal catalog join the main
# revision's lane table with their dispatch endpoints
# resolved from the application code.
for _lane, _mode, _endpoint in (
        ("heygen_video", "text",
         "heygen/heygen-video/text-to-video"),
        ("heygen_video", "reference",
         "heygen/heygen-video/reference-to-video"),
        ("veo3_fal", "text", "fal-ai/veo3"),
        ("veo3_fal", "image", "fal-ai/veo3/image-to-video"),
        ("veo3_fast_fal", "text", "fal-ai/veo3/fast"),
        ("pixverse_c1", "text",
         "fal-ai/pixverse/c1/text-to-video"),
        ("pixverse_c1", "reference",
         "fal-ai/pixverse/c1/reference-to-video"),
        ("hailuo02_fast", "image",
         "fal-ai/minimax/hailuo-02-fast/image-to-video"),
        ("framepack_f1", "image", "fal-ai/framepack/f1"),
        ("vidu_q1", "text", "fal-ai/vidu/q1/text-to-video"),
        ("vidu_q1", "reference",
         "fal-ai/vidu/q1/reference-to-video"),
        ("kandinsky6_pro", "text",
         "fal-ai/kandinsky6-pro/text-to-video"),
        ("ltxv13b_distilled", "text",
         "fal-ai/ltxv-13b-098-distilled"),
        ("ltxv13b_distilled", "image",
         "fal-ai/ltxv-13b-098-distilled/image-to-video")):
    _route = REG.current_route("main", _lane, _mode)
    check(f"wave 3 lane {_lane} {_mode} resolves",
          _route is not None
          and _route["endpoint"] == _endpoint
          and _route["endpoint_source"] == "dispatch_code")
_dec = pr.route_request(REG, pr.Request(
    lane_id="heygen_video", mode="text", resolution="720p",
    audio="on", output_seconds=10.0))
check("heygen_video shadow decision prices its base rate",
      _dec.selected["provider"] == "fal"
      and _dec.selected["endpoint"]
      == "heygen/heygen-video/text-to-video"
      and abs(_dec.selected["price_usd"] - 0.35) < 1e-9)
_dec = pr.route_request(REG, pr.Request(
    lane_id="veo3_fal", mode="text", resolution="720p",
    audio="off", output_seconds=8.0))
check("veo3_fal shadow decision prices its audio-off rate",
      _dec.selected["provider"] == "fal"
      and _dec.selected["endpoint"] == "fal-ai/veo3"
      and abs(_dec.selected["price_usd"] - 1.60) < 1e-9)
_dec = pr.route_request(REG, pr.Request(
    lane_id="vidu_q1", mode="text", resolution="1080p",
    audio="off", output_seconds=5.0))
check("vidu_q1 shadow decision prices its flat shape",
      _dec.selected["provider"] == "fal"
      and _dec.selected["endpoint"]
      == "fal-ai/vidu/q1/text-to-video"
      and abs(_dec.selected["price_usd"] - 0.40) < 1e-9)
# Catalog expansion wave 2 (Dec 22, 2026): sixteen image
# lanes wired from the captured fal catalog join the main
# revision's lane table as image lanes, with their dispatch
# endpoints resolved from the application code.
for _lane, _endpoint in (
        ("ideogram_v3", "fal-ai/ideogram/v3"),
        ("ideogram_v2", "fal-ai/ideogram/v2"),
        ("ideogram_v2a", "fal-ai/ideogram/v2a"),
        ("recraft_v3", "fal-ai/recraft/v3/text-to-image"),
        ("recraft_v41", "fal-ai/recraft/v4.1/text-to-image"),
        ("minimax_image01", "fal-ai/minimax/image-01"),
        ("fibo2", "bria/fibo-2/generate"),
        ("qwen_image1", "fal-ai/qwen-image"),
        ("qwen_image_2512", "fal-ai/qwen-image-2512"),
        ("hidream_i1_full", "fal-ai/hidream-i1-full"),
        ("hidream_i1_fast", "fal-ai/hidream-i1-fast"),
        ("hidream_o1", "fal-ai/hidream-o1-image"),
        ("ernie_image", "fal-ai/ernie-image"),
        ("ernie_image_turbo", "fal-ai/ernie-image/turbo"),
        ("sd35_large", "fal-ai/stable-diffusion-v35-large"),
        ("zimage_base", "fal-ai/z-image/base")):
    _route = REG.current_route("main", _lane, "text")
    check(f"image expansion lane {_lane} resolves as an image lane",
          REG.lane("main", _lane)["category"] == "image"
          and _route is not None
          and _route["endpoint"] == _endpoint
          and _route["endpoint_source"] == "dispatch_code")
for _lane, _size, _want in (
        ("ideogram_v2", "16:9", 0.08),
        ("qwen_image1", "1024x1024", 0.020972),
        ("sd35_large", "1024x1024", 0.068157)):
    _cost = REG.code_cost("main", _lane, "", _size, "")
    check(f"image expansion lane {_lane} {_size} keeps its "
          "per-image cost",
          _cost is not None
          and abs(_cost["cost_usd"] - _want) < 1e-9
          and "per_second_usd" not in _cost
          and _cost["output_seconds"] is None)
# Identity resolutions (Jack's review of 79f1448, Dec 22,
# 2026): two of the eleven integration lanes were duplicate
# customer labels for builds other lanes already sell --
# endpoint evidence settles them as alternative providers, so
# they register as identity links on the surviving lanes and
# never as lanes of their own.
check("grok_imagine is an identity link on grok, not a lane",
      REG.lane("main", "grok_imagine") is None
      and "xai-grok-imagine-video" in REG.lane_products("main", "grok")
      and REG.route_registered("fal::xai/grok-imagine-video/text-to-video"))
check("gemini_omni_flash is an identity link on omni12",
      REG.lane("main", "gemini_omni_flash") is None
      and "gemini-omni-flash-v1-2" in REG.lane_products("main", "omni12")
      and REG.route_registered(
          "fal::google/gemini-omni-flash/v1.2/text-to-video"))
check("identity resolutions recorded in meta",
      set(REG.meta["identity_resolutions"]["resolutions"])
      == {"grok_imagine", "gemini_omni_flash"})
_dec = pr.route_request(REG, pr.Request(
    lane_id="ltx23", mode="text", resolution="1080p",
    audio="on", output_seconds=10.0))
check("ltx23 shadow decision selects its fal route",
      _dec.selected["provider"] == "fal"
      and _dec.selected["price_usd"] == 0.8)
check("quotes 5437, classes separate",
      len(REG.quotes) == 5437 and
      REG.meta["counts"]["quotes_by_class"] ==
      {"account_quote": 46, "public_lead": 5391})
check("five supplemental route records",
      len(REG.supplemental) == 5 and
      any(s["endpoint"] == "kling/3.0/image-to-video"
          for s in REG.supplemental))
absent = [p for p in REG.products.values()
          if p["state"] == "proposed"
          and p["in_proposed_register"] is False]
check("four proposed records absent from the register",
      len(absent) == 4, str(len(absent)))
check("116 input-duration corrections ingested",
      REG.meta["input_duration_corrections"]["count"] == 116 and
      REG.meta["input_duration_corrections"]["applied_to_code_costs"])
check("identity splits stay separate",
      "wan-2-6-flash" in REG.products and "wan2-6-flash" in REG.products
      and "kling-v3" in REG.products and "kling-3-0" in REG.products)
check("muse products legal-restricted by rule",
      len(REG.restricted_products) == 21 and
      all(p.startswith("meta-muse-")
          for p in REG.restricted_products) and
      "meta-muse-video-2" in REG.restricted_products,
      str(len(REG.restricted_products)))

# ------------------------------------------------------------------
# 2. fallback parity: shadow routing never moves any lane
# ------------------------------------------------------------------
parity_bad = []
for revision in ("main", "branch"):
    for lane_id, lane in REG.lanes[revision].items():
        if lane_id.startswith("_"):
            continue
        for mode in lane["modes"]:
            d = pr.route_request(REG, pr.Request(
                lane_id=lane_id, revision=revision, mode=mode))
            if d.selected["route_key"] != d.current["route_key"]:
                parity_bad.append((revision, lane_id, mode))
check("fallback parity: selection == current dispatch everywhere",
      not parity_bad, str(parity_bad[:5]))

# ------------------------------------------------------------------
# 3. Seedance on main: wave 1 dispatch (FrameHush text/reference
#    and Flash 720p/1080p; BeatAPI keeps the rest), channels stay
#    disabled candidates
# ------------------------------------------------------------------
d = pr.route_request(REG, req())
# Domination wave 1 (Dec 28, 2026): seedance26 text and
# reference modes dispatch FrameHush channel 60 in the code now,
# and the registry's main record was updated to match (the
# builder's derivation applied to the new dispatch maps). The
# code-cost basis stays the BeatAPI row (the lane's pricing
# basis follows its most expensive sold mode, the image mode),
# so the recorded cost is unchanged at 4.846.
check("seedance26 current route is FrameHush with code cost 4.846",
      d.current["route_key"] == "framehush::seedance-2-6" and
      abs(d.current["price_usd"] - 4.846) < 1e-9)
check("seedance26 selection stays on the dispatch route (shadow)",
      d.selected["route_key"] == "framehush::seedance-2-6")
d_img = pr.route_request(REG, req(mode="image"))
check("seedance26 image mode still dispatches BeatAPI",
      d_img.current["route_key"] == "beatapi::seedance-2.6")
fh60 = [a for a in d.alternatives if a["route_key"] == "framehush::#60"]
check("channel 60 present as disabled candidate at $1.00-equiv tier",
      len(fh60) == 1 and fh60[0]["status"] == "disabled_candidate" and
      abs(fh60[0]["price_usd"] - 0.80) < 1e-9, str(fh60))
check("no recommendation is made for seedance26",
      d.recommended is None)

d = pr.route_request(REG, req(lane_id="seedance26_flash", mode="image",
                              resolution="720p", reference_kind="image"))
fh58 = [a for a in d.alternatives if a["route_key"] == "framehush::#58"]
check("channel 58 disabled candidate prices 720p 10s at $0.16",
      len(fh58) == 1 and abs(fh58[0]["price_usd"] - 0.16) < 1e-9 and
      fh58[0]["status"] == "disabled_candidate", str(fh58))
# Domination wave 1 (Dec 28, 2026): flash 720p and 1080p
# dispatch FrameHush channel 58 in the code; the registry's
# main record carries the resolution routes to match.
check("seedance26_flash selection follows the FrameHush "
      "resolution route",
      d.selected["route_key"] == "framehush::seedance-2-6-flash")

# channel 58 with-video rate: input seconds are free, rate doubles
d = pr.route_request(REG, req(lane_id="seedance26_flash", mode="video",
                              resolution="1080p", input_seconds=10,
                              reference_kind="video",
                              has_image_input=False))
fh58 = [a for a in d.alternatives if a["route_key"] == "framehush::#58"]
check("channel 58 video job: $0.14 x 10 output s = $1.40, input free",
      len(fh58) == 1 and abs(fh58[0]["price_usd"] - 1.40) < 1e-9,
      str(fh58))

# ------------------------------------------------------------------
# 4. channel 60 exclusions and quarantine
# ------------------------------------------------------------------
d = pr.route_request(REG, req(mode="image",
                              reference_kind="first_frame"))
fh60 = [a for a in d.alternatives if a["route_key"] == "framehush::#60"]
check("channel 60 rejects first frames",
      fh60 and fh60[0].get("compatibility") == "incompatible" and
      any("first_frame" in r for r in fh60[0]["reasons"]), str(fh60))
d = pr.route_request(REG, req(mode="video", input_seconds=10,
                              reference_kind="video",
                              has_image_input=False))
fh60 = [a for a in d.alternatives if a["route_key"] == "framehush::#60"]
check("channel 60 video jobs are quarantined",
      fh60 and fh60[0].get("compatibility") == "incompatible" and
      any("quarantined" in r for r in fh60[0]["reasons"]), str(fh60))
d = pr.route_request(REG, req(mode="reference", resolution="4K",
                              reference_kind="video", input_seconds=10))
fh60 = [a for a in d.alternatives if a["route_key"] == "framehush::#60"]
check("channel 60 reference video: output-only $0.10 x 10 = $1.00",
      fh60 and abs(fh60[0]["price_usd"] - 1.00) < 1e-9, str(fh60))

# ------------------------------------------------------------------
# 5. audio discipline on the FrameHush channels
# ------------------------------------------------------------------
d = pr.route_request(REG, req(lane_id="seedance26_flash", mode="text",
                              resolution="720p", audio="on",
                              reference_kind="none",
                              has_image_input=False))
fh58 = [a for a in d.alternatives if a["route_key"] == "framehush::#58"]
check("explicit audio request leaves channel 58 unverified",
      fh58 and fh58[0].get("compatibility") == "unverified" and
      any("audio control unverified" in r for r in fh58[0]["reasons"]),
      str(fh58))
d = pr.route_request(REG, req(lane_id="seedance26_flash", mode="text",
                              resolution="720p", audio="unspecified",
                              reference_kind="none",
                              has_image_input=False))
fh58 = [a for a in d.alternatives if a["route_key"] == "framehush::#58"]
check("unspecified audio is priceable on channel 58",
      fh58 and fh58[0].get("compatibility") == "compatible",
      str(fh58))

# ------------------------------------------------------------------
# 6. owner rules: pin, no-chase, missing endpoint, Wan conflict
# ------------------------------------------------------------------
d = pr.route_request(REG, pr.Request(lane_id="seedream5pro",
                                     mode="image", resolution="2K",
                                     audio="unspecified",
                                     output_count=1))
check("seedream 5.0 pro standard lane is pinned",
      d.recommended is None and
      any("pinned" in n for n in d.notes), str(d.notes))
d = pr.route_request(REG, pr.Request(lane_id="seedream5pro_unc",
                                     mode="image", resolution="2K",
                                     audio="unspecified",
                                     output_count=1))
check("seedream5pro_unc ranks independently (VidLab lead visible)",
      any(l["provider"] == "VidLab" for l in d.leads) and
      not any("pinned" in n for n in d.notes), str(d.leads[:2]))
d = pr.route_request(REG, pr.Request(lane_id="magi2", mode="text",
                                     resolution="1080p",
                                     audio="unspecified",
                                     output_seconds=10))
check("magi2 is never chased", d.recommended is None and
      any("never chased" in n for n in d.notes), str(d.notes))
d = pr.route_request(REG, pr.Request(lane_id="vidu_q3", mode="image",
                                     resolution="1080p", audio="off",
                                     output_seconds=10,
                                     reference_kind="image",
                                     has_image_input=True))
# Dec 22, 2026 (second fix pass): the vidu_q3 endpoint the
# first build called missing was in the application all
# along -- the lane's own Novita submit function names
# vidu-q3-turbo-i2v for image jobs. The builder now reads
# dispatch endpoints out of the submit code itself, and the
# route resolves; no cheaper verified route exists, so no
# recommendation is made.
check("vidu_q3 dispatch endpoint resolves from the submit code",
      d.current["provider"] == "novita" and
      d.current["endpoint"] == "vidu-q3-turbo-i2v" and
      d.current["endpoint_source"] == "dispatch_code" and
      d.recommended is None, str(d.current))
d = pr.route_request(REG, pr.Request(lane_id="wan26_flash", mode="text",
                                     resolution="1080p", audio="off",
                                     output_seconds=10,
                                     reference_kind="none"))
check("wan 2.6 flash text dispatch conflict is flagged",
      len(d.conflicts) == 1 and
      d.selected["route_key"] == d.current["route_key"],
      str(d.conflicts))

# ------------------------------------------------------------------
# 7. same-endpoint parity on the branch revision
# ------------------------------------------------------------------
d = pr.route_request(REG, pr.Request(
    lane_id="seedance25_unc", revision="branch", mode="image",
    resolution="1080p", audio="off", output_seconds=10,
    reference_kind="image", has_image_input=True))
same = [a for a in d.alternatives if a["status"] == "same_endpoint"]
check("branch seedance25_unc: restored endpoint kills the false flag",
      d.current["route_key"] ==
      "wavespeed::bytedance/seedance-2.5/image-to-video-spicy" and
      d.recommended is None, str(d.current))
rep = REG.meta["branch_dispatch_reproduction"]
check("branch reproduction: 44 rows, flags 40 -> 6",
      rep["restored_rows"] == 44 and
      rep["cheaper_flags_before"] == 40 and
      rep["cheaper_flags_after"] == 6, str(rep))
d = pr.route_request(REG, pr.Request(
    lane_id="seedance26", revision="branch", mode="reference",
    resolution="4K", audio="off", output_seconds=10,
    reference_kind="image", has_image_input=True))
check("branch seedance26 current dispatch IS channel 60 (per-revision)",
      d.current["provider"] == "framehush" and
      d.selected["route_key"] == d.current["route_key"],
      str(d.current))

# ------------------------------------------------------------------
# 8. funding: runtime eligibility only, top-up restores
# ------------------------------------------------------------------
fund = REG.funding()
ok, why, _est = pr.runtime_eligible("beatapi", 4.846, fund)
check("beatapi funded for the seedance26 job", ok, why)
ok0, _, _ = pr.runtime_eligible("beatapi", 4.846,
                                REG.funding({"beatapi": {
                                    "spendable_usd": 0.0,
                                    "billing_set_up": True}}))
check("zero balance makes the route runtime-ineligible", not ok0)
ok1, _, _ = pr.runtime_eligible("beatapi", 4.846,
                                REG.funding({"beatapi": {
                                    "spendable_usd": 50.0,
                                    "billing_set_up": True}}))
check("a top-up restores eligibility with no rebuild", ok1)
ok2, why2, _ = pr.runtime_eligible("framehush", 0.16, fund)
check("framehush $4.60 covers the channel 58 quote", ok2, why2)
# established-ness (second fix pass): a provider with no
# funding record at all is runtime-eligible in the catalog
# sense but its eligibility is NOT established, and the
# recommendation gate refuses to switch onto it.
oku, _, estu = pr.runtime_eligible("nowhere", 1.0, fund)
check("unknown funding is eligible but not established",
      oku and not estu)
check("funding never removes registry entries",
      REG.lane("main", "seedance26") is not None and
      len(REG.products) == 11320)

# ------------------------------------------------------------------
# 9. price shapes: input billing and the VidLab formula
# ------------------------------------------------------------------
synth = {"charge_unit": "second", "unit_price_usd": 0.10,
         "minimum_usd": None, "input_billing": "unknown",
         "ref_billing_min_ratio": None, "ref_billing_rounding": ""}
r = pr.Request(lane_id="x", mode="video", output_seconds=10,
               input_seconds=10)
cost, why = pr.price_quote(synth, r)
check("unknown input billing + input seconds is unresolved",
      cost is None and "unverified" in why, why)
synth["input_billing"] = "output_only"
cost, _ = pr.price_quote(synth, r)
check("output-only billing ignores input seconds",
      abs(cost - 1.00) < 1e-9, str(cost))
vid = {"charge_unit": "per_second", "unit_price_usd": 0.20,
       "minimum_usd": None, "input_billing": "unknown",
       "ref_billing_min_ratio": 1.6666667, "ref_billing_rounding": "ceil"}
cost, _ = pr.price_quote(vid, r)
# max(10 + 10, ceil(1.6666667 * 10)) = max(20, 17) = 20 s -> $4.00
check("vidlab reference formula: max(out+in, ceil(ratio*out))",
      abs(cost - 4.00) < 1e-9, str(cost))
r2 = pr.Request(lane_id="x", mode="video", output_seconds=10,
                input_seconds=2)
cost, _ = pr.price_quote(vid, r2)
# max(12, 17) = 17 s -> $3.40: the floor binds, as captured
check("vidlab formula floor binds on short references",
      abs(cost - 3.40) < 1e-9, str(cost))

# ------------------------------------------------------------------
# 10. missing metadata is unverified, never assumed compatible
# ------------------------------------------------------------------
bare = {"op_set": [], "resolution": "", "audio": "",
        "requires_image": False, "future_only": False}
status, reasons, _ = pr.check_quote_compatible(
    bare, pr.Request(lane_id="x", mode="text", resolution="720p",
                     audio="on"), "video")
check("empty quote metadata -> unverified", status == "unverified",
      str(reasons))
need_img = dict(bare, op_set=["t2v"], resolution="720p", audio="on",
                requires_image=True)
status, _, _ = pr.check_quote_compatible(
    need_img, pr.Request(lane_id="x", mode="text", resolution="720p",
                         audio="on", has_image_input=False), "video")
check("required image the request lacks -> incompatible",
      status == "incompatible")

# ------------------------------------------------------------------
# 11. public leads never become recommendations
# ------------------------------------------------------------------
d = pr.route_request(REG, pr.Request(lane_id="nano_banana_2",
                                     mode="image", resolution="2K",
                                     audio="unspecified",
                                     output_count=1))
check("nano banana 2: VidLab stays a public lead, not a switch",
      d.recommended is None and
      any(l["provider"] == "VidLab" and
          abs((l["price_usd"] or 0) - 0.03) < 1e-9 for l in d.leads),
      str(d.leads[:2]))

# ------------------------------------------------------------------
# 12. defect fix: resolution-level dispatch (Jack's review)
# ------------------------------------------------------------------
# The first build recorded MODEL_PROVIDER_OVERRIDES without
# resolving them, so current_route named the base provider for
# every configuration the application dispatches by resolution.
# Jack's exact cases first, then the full enumeration.
for _lane, _mode, _res, _prov in (
        ("seedance2", "text", "720p", "unifically"),
        ("seedance2", "image", "720p", "unifically"),
        ("kling4", "text", "4K", "unifically"),
        ("kling4", "image", "4K", "unifically"),
        ("grok", "text", "720p", "toapis"),
        ("grok", "image", "720p", "toapis")):
    _r = REG.current_route("main", _lane, _mode, _res)
    check(f"resolution dispatch {_lane} {_mode} {_res} -> {_prov}",
          _r is not None and _r["provider"] == _prov
          and bool(_r["endpoint"]), str(_r))
_r = REG.current_route("main", "seedance2", "text", "720p")
check("seedance2 720p endpoint is the UnificAlly dispatch slug",
      _r["endpoint"] == "bytedance/seedance-2.0-pro", str(_r))
# a mode override governs every resolution (app precedence):
# ltx25's reference mode is override-governed (SpicyAPI), so
# the builder records no resolution routes for it, while its
# text mode at 720p resolves through the resolution table to
# Kie. The lane's reference mode has no dispatch endpoint on
# any provider and zero reference capacity in the app, so the
# second fix pass classifies it unsupported -- named as such
# in the registry, never left blank.
_l25 = REG.lane("main", "ltx25")
check("ltx25 mode-overridden mode gets no resolution routes",
      "reference" not in (_l25.get("resolution_routes") or {}),
      str(_l25.get("resolution_routes")))
_r = REG.current_route("main", "ltx25", "reference")
check("ltx25 reference mode is classified unsupported",
      _r is not None and bool(_r.get("unsupported"))
      and _r["endpoint_source"] == "unsupported"
      and _r["endpoint"] == "", str(_r))
_r = REG.current_route("main", "ltx25", "text", "720p")
check("ltx25 text at 720p resolves to kie",
      _r["provider"] == "kie", str(_r))
# the full enumeration: 90 (lane, mode, resolution) shapes on
# main across exactly the 12 override lanes. The count was 80
# across 10 lanes until domination wave 1 (Dec 28, 2026) added
# seedance26_flash's FrameHush resolution routes (4 modes x
# 720p/1080p), and domination wave 3 (Dec 28, 2026) added
# kling45_preview's FrameHush 1080p route (2 modes x 1080p).
_enum = [(lid, md, res)
         for lid, lane in REG.lanes["main"].items()
         if not lid.startswith("_")
         for md, per in (lane.get("resolution_routes") or {}).items()
         for res in per]
check("resolution-routed configurations enumerate to 90 on main",
      len(_enum) == 90, str(len(_enum)))
check("resolution routing spans exactly the 12 override lanes",
      {lid for lid, _, _ in _enum} ==
      {"grok", "kling4", "kling45_preview", "ltx25",
       "minimax_h3_max", "seedance2",
       "seedance26_flash",
       "veo3_fast", "veo3_lite", "vidu_q3_mix", "vidu_q4",
       "wan25"}, str({lid for lid, _, _ in _enum}))
# route_request carries the resolution through to the record
d = pr.route_request(REG, pr.Request(
    lane_id="seedance2", mode="text", resolution="720p",
    audio="off", output_seconds=10, reference_kind="none"))
check("route_request current record names the resolution route",
      d.current["provider"] == "unifically"
      and d.selected["route_key"] == d.current["route_key"],
      str(d.current))

# ------------------------------------------------------------------
# 13. defect fix: duration scaling on per-second lanes
# ------------------------------------------------------------------
# Jack's exact case: LTX 2.3 at 1080p is $0.48 / $0.64 / $0.80
# for 6 / 8 / 10 seconds. The first build quoted the 10 second
# fixture cost ($0.80) at every duration.
for _secs, _want in ((6, 0.48), (8, 0.64), (10, 0.80)):
    d = pr.route_request(REG, pr.Request(
        lane_id="ltx23", mode="text", resolution="1080p",
        audio="on", output_seconds=_secs))
    check(f"ltx23 1080p {_secs}s prices at ${_want}",
          abs(d.current["price_usd"] - _want) < 1e-9,
          str(d.current["price_usd"]))
# the whole defect class, second fix pass (Jack's review of
# 79f1448): per-second derivation is a WHITELIST, not a
# blanket. The first fix derived a per-second rate from every
# output-only fixture row, which converted 110 flat clip
# records across seven lanes into per-second rates. Only a
# row whose captured basis is genuinely per-second (the
# app's PROVIDER_RATES table, a billing snapshot's raw
# output rate, or an output-second lane entry) may carry
# per_second_usd; flat per-clip rows never do.
_cc = REG.lanes["_code_costs"]
check("per_second_usd appears only on genuinely per-second "
      "output rows",
      all(("output_second" in r["basis"]
           or "PROVIDER_RATES" in r["basis"]
           or "raw_output_cents_per_second" in r["basis"])
          and not r["input_seconds"]
          for r in _cc.values() if "per_second_usd" in r)
      and all("per_second_usd" not in r for r in _cc.values()
              if r["basis"].startswith("flat per-clip")))
check("no input-billed code-cost row carries per_second_usd",
      all("per_second_usd" not in r for r in _cc.values()
          if r["input_seconds"]))
# Jack's exact census: the 110 flat output-only fixture rows
# across the seven lanes stay flat, lane by lane.
from collections import Counter as _Counter
_flat = _Counter()
for _k, _r in _cc.items():
    if _k.startswith("main|") \
            and _r["basis"].startswith("flat per-clip") \
            and _r["output_seconds"] and not _r["input_seconds"]:
        _flat[_k.split("|")[1]] += 1
check("the 110 flat rows across seven lanes stay flat",
      dict(_flat) == {"omni11": 24, "veo3": 18, "veo3_fast": 18,
                      "veo3_lite": 18, "veo3_lite_relaxed": 18,
                      "vidu_q2": 8, "omni10": 6}
      and sum(_flat.values()) == 110, str(dict(_flat)))
# and the audio dimension of a flat lane prices identically
# in both directions at the fixture shape: Vidu Q2's 720p
# ten-second fixture is $0.301 with audio on and with audio
# off alike. (The five-second $0.3005 case is the
# application's own flat formula and is pinned through the
# bridge in the journeys, journey J; the router had produced
# $0.1505 for explicit off from a derived per-second rate.)
for _aud in ("on", "off"):
    d = pr.route_request(REG, pr.Request(
        lane_id="vidu_q2", mode="text", resolution="720p",
        audio=_aud, output_seconds=10, reference_kind="none"))
    check(f"vidu_q2 720p 10s audio {_aud} prices at the flat "
          "$0.301",
          abs(d.current["price_usd"] - 0.301) < 1e-9,
          str(d.current))
# an input-billed fixture at a different shape: price is not
# established, never scaled.
_inp = next((k for k, r in _cc.items() if r["input_seconds"]),
            None)
if _inp:
    _rev, _lid, _md, _res, _aud = _inp.split("|")
    _row = _cc[_inp]
    d = pr.route_request(REG, pr.Request(
        lane_id=_lid, revision=_rev, mode=_md or "text",
        resolution=_res, audio=_aud,
        output_seconds=_row["output_seconds"] + 5,
        input_seconds=_row["input_seconds"],
        reference_kind="video", has_image_input=True))
    check("input-billed fixture at a new shape: price not "
          "established", d.current["price_usd"] is None
          or _lid.startswith("_"), str(d.current))

# ------------------------------------------------------------------
# 14. defect fix: a recommendation must beat the current route
# ------------------------------------------------------------------
# Jack's exact case: an $80 synthetic account quote against
# Seedance 2.6 Flash's current cost at 720p must never
# be recommended, regardless of funding. The first build
# recommended the cheapest compatible candidate without ever
# comparing it to the current route's price. (The current
# cost was $1.285 on the BeatAPI route; domination wave 1,
# Dec 28, 2026, moved 720p dispatch to FrameHush channel 58
# and the recorded current cost is now $0.32.)
_synth = {"id": "synthetic-80", "product": "seedance-2-6-flash",
          "provider": "Synthetic",
          "endpoint": "synthetic/seedance-flash",
          "operation": "t2v", "op_set": ["t2v", "i2v"],
          "resolution": "720p", "audio": "off",
          "reference_kind": "image",
          "duration_basis": "per_second",
          "input_billing": "output_only",
          "charge_unit": "per_second", "unit_price_usd": 8.0,
          "minimum_usd": None, "ref_billing_min_ratio": None,
          "ref_billing_rounding": "", "requires_image": False,
          "evidence_class": "account_quote",
          "source_status": "account", "future_only": False,
          "effective_date": "", "evidence": "regression injection"}
REG._quotes_by_product.setdefault(
    "seedance-2-6-flash", []).append(_synth)
_rich = {"synthetic": {"spendable_usd": 100000.0,
                       "billing_set_up": True}}
d = pr.route_request(REG, pr.Request(
    lane_id="seedance26_flash", mode="text", resolution="720p",
    audio="off", output_seconds=10, reference_kind="none",
    has_image_input=False), balances=_rich)
check("seedance26_flash current cost is the $0.32 FrameHush route",
      abs(d.current["price_usd"] - 0.32) < 1e-9
      and d.current["provider"] == "framehush", str(d.current))
# Second fix pass (Jack's review of 79f1448): the gate is
# stricter than price. The $80 synthetic names an endpoint
# no route inventory carries, so it is disqualified as an
# unregistered route before price is even compared -- on
# 79f1448 it was recommended outright.
check("the funded $80 alternative is never recommended",
      d.recommended is None
      and any(a["provider"] == "Synthetic"
              and a["status"] == "route_not_registered"
              and abs(a["price_usd"] - 80.0) < 1e-9
              for a in d.alternatives), str(d.alternatives))
# The positive control: a genuinely cheaper account quote on
# a REGISTERED route, verified, with established funding, IS
# recommended -- the gate is a gate, not a block. The route
# is UnificAlly's real seedance-2.6-flash inventory key. The
# control price must undercut the CURRENT route: it was
# $0.05/s against the $0.1285/s BeatAPI route, and domination
# wave 1 (Dec 28, 2026) repriced the current 720p route to
# $0.032/s on FrameHush, so the control now sits at $0.02/s
# ($0.20 for the 10-second shape).
_gate = {"id": "gate-control", "product": "seedance-2-6-flash",
         "provider": "UnificAlly",
         "endpoint": "bytedance/seedance-2.6-flash",
         "operation": "t2v", "op_set": ["t2v", "i2v"],
         "resolution": "720p", "audio": "off",
         "reference_kind": "image",
         "duration_basis": "per_second",
         "input_billing": "output_only",
         "charge_unit": "per_second", "unit_price_usd": 0.02,
         "minimum_usd": None, "ref_billing_min_ratio": None,
         "ref_billing_rounding": "", "requires_image": False,
         "evidence_class": "account_quote",
         "source_status": "verified", "future_only": False,
         "effective_date": "", "evidence": "gate positive control"}
_funded = {"unifically": {"spendable_usd": 100.0,
                          "billing_set_up": True}}
REG._quotes_by_product["seedance-2-6-flash"].append(_gate)
d = pr.route_request(REG, pr.Request(
    lane_id="seedance26_flash", mode="text", resolution="720p",
    audio="off", output_seconds=10, reference_kind="none",
    has_image_input=False), balances=_funded)
check("a cheaper quote on a registered, verified, funded "
      "route is recommended",
      d.recommended is not None
      and d.recommended["provider"] == "UnificAlly"
      and abs(d.recommended["price_usd"] - 0.20) < 1e-9,
      str(d.recommended))
# Each disqualifier independently (Jack's finding 4): the
# same control quote, one defect at a time. The clean
# control leaves the table first, so nothing else in the
# decision can be recommended while a variant is on trial.
REG._quotes_by_product["seedance-2-6-flash"] = [
    x for x in REG._quotes_by_product["seedance-2-6-flash"]
    if x["id"] != "gate-control"]

def _gate_variant(**over):
    q = dict(_gate, id="gate-variant")
    q.update(over)
    REG._quotes_by_product["seedance-2-6-flash"] = [
        x for x in REG._quotes_by_product["seedance-2-6-flash"]
        if x["id"] != "gate-variant"]
    REG._quotes_by_product["seedance-2-6-flash"].append(q)
    return pr.route_request(REG, pr.Request(
        lane_id="seedance26_flash", mode="text", resolution="720p",
        audio="off", output_seconds=10, reference_kind="none",
        has_image_input=False), balances=_funded)

def _variant_status(dec):
    return next((a["status"] for a in dec.alternatives
                 if a.get("quote_id") == "gate-variant"), None)

d = _gate_variant(endpoint="")
check("gate: a blank endpoint disqualifies",
      d.recommended is None
      and _variant_status(d) == "endpoint_missing",
      str(d.alternatives))
d = _gate_variant(source_status="paused")
check("gate: a paused route disqualifies",
      d.recommended is None
      and _variant_status(d) == "route_not_enabled",
      str(d.alternatives))
d = _gate_variant()
d = pr.route_request(REG, pr.Request(
    lane_id="seedance26_flash", mode="text", resolution="720p",
    audio="off", output_seconds=10, reference_kind="none",
    has_image_input=False),
    balances={"unifically": None})
check("gate: unknown funding disqualifies",
      d.recommended is None
      and _variant_status(d) == "eligibility_not_established",
      str(d.alternatives))
d = _gate_variant(endpoint="unregistered/seedance-flash")
check("gate: an unregistered route disqualifies",
      d.recommended is None
      and _variant_status(d) == "route_not_registered",
      str(d.alternatives))
REG._quotes_by_product["seedance-2-6-flash"] = [
    q for q in REG._quotes_by_product["seedance-2-6-flash"]
    if not q["id"].startswith(("synthetic", "gate-"))]

# ------------------------------------------------------------------
# 15. defect fix: registry integrity (whitespace)
# ------------------------------------------------------------------
# The first build split the catalog's "; "-joined fields
# without stripping: 3,751 of the 15,054 route keys and 1,283
# provider names carried a leading space, and two charge
# units a trailing one. Every reference must now be clean,
# and every product route key must resolve exactly to a
# route inventory key.
_route_keys = {r["key"] for r in REG.routes}
_padded = []
for _p in REG.products.values():
    _padded += [k for k in _p["route_keys"] if k != k.strip()]
    _padded += [k for k in _p["providers"] if k != k.strip()]
_padded += [q["charge_unit"] for q in REG.quotes
            if q["charge_unit"] != q["charge_unit"].strip()]
_padded += [r["key"] for r in REG.routes if r["key"] != r["key"].strip()]
check("no whitespace-corrupted references anywhere",
      not _padded, str(_padded[:3]))
_total_keys = sum(len(_p["route_keys"])
                  for _p in REG.products.values())
check("all 15,054 product route keys resolve exactly",
      _total_keys == 15054
      and all(k in _route_keys for _p in REG.products.values()
              for k in _p["route_keys"]), str(_total_keys))

# ------------------------------------------------------------------
# 16. defect-fix expansion lanes (Dec 22, 2026)
# ------------------------------------------------------------------
for _lane, _mode, _endpoint in (
        ("ltx23_fast", "text", "fal-ai/ltx-2.3/text-to-video/fast"),
        ("ltx23_fast", "image",
         "fal-ai/ltx-2.3/image-to-video/fast"),
        ("flux3_max", "text",
         "blackforestlabs/flux-3-max/text-to-video"),
        ("flux3_max", "image",
         "blackforestlabs/flux-3-max/image-to-video"),
        ("hailuo02", "text",
         "fal-ai/minimax/hailuo-02/standard/text-to-video"),
        ("hailuo02_pro", "image",
         "fal-ai/minimax/hailuo-02/pro/image-to-video")):
    _route = REG.current_route("main", _lane, _mode)
    check(f"expansion lane {_lane} {_mode} resolves",
          _route is not None
          and _route["endpoint"] == _endpoint
          and _route["endpoint_source"] == "dispatch_code")
# The other two expansion lanes of the first pass --
# grok_imagine and gemini_omni_flash -- are not lanes at
# all after the identity resolution (section 1): their fal
# endpoints compete as routes of the grok and omni12 lanes.
# LongCat endpoints are keyed by resolution inside the mode
for _res, _endpoint in (
        ("480p", "fal-ai/longcat-video/text-to-video/480p"),
        ("720p", "fal-ai/longcat-video/text-to-video/720p")):
    _route = REG.current_route("main", "longcat_video", "text",
                               _res)
    check(f"longcat_video text {_res} resolves its endpoint",
          _route is not None and _route["endpoint"] == _endpoint)
# no duplicate lanes for models the app already carries:
# wan27 stays on Kie and pixverse_v6 stays on VidLab.
check("wan27 is not duplicated (stays on kie)",
      REG.current_route("main", "wan27", "text")["provider"]
      == "kie")
check("pixverse_v6 is not duplicated (stays on vidlab)",
      REG.current_route("main", "pixverse_v6", "text")["provider"]
      == "vidlab")

# ------------------------------------------------------------------
# OpenRouter dispatch wiring (Dec 22, 2026, seventh pass): every
# one of the 33 reconciled OpenRouter video routes resolves
# through the bridge to the application's OpenRouter videos
# adapter with its own catalog model id (the route's endpoint,
# verbatim). Wiring is not opening: the gate evaluation keeps
# the other 32 gated on the standing rules -- public-lead
# evidence only proves nothing, and Muse Video 2 is
# legal-restricted outright -- while the HappyHorse route is
# reported as what it is, the happyhorse lane's live current
# route.
# ------------------------------------------------------------------
import registry_bridge as _bridge

_bindings = _bridge.openrouter_route_bindings()
check("openrouter dispatch bindings cover all 33 routes",
      len(_bindings) == 33, str(len(_bindings)))
_route_by_key = {r["key"]: r for r in REG.routes}
check("every binding posts its own route's model id",
      all(b["model"] == b["endpoint"]
          == _route_by_key[k]["endpoint"]
          and b["adapter"] == "openrouter_videos"
          and b["provider"] == "openrouter"
          and b["submit"] == "submit_openrouter_job"
          and b["poll"] == "mirror_openrouter_status"
          for k, b in _bindings.items()))
check("non-video OpenRouter routes have no dispatch binding",
      _bridge.route_dispatch("OpenRouter::openrouter/auto")
      is None
      and _bridge.route_dispatch("fal::fal-ai/veo3") is None
      and _bridge.route_dispatch("OpenRouter::nope/nope")
      is None)
_hh_route = REG.current_route("main", "happyhorse", "text")
_hh_binding = _bridge.route_dispatch(
    "OpenRouter::alibaba/happyhorse-1.1")
check("the happyhorse route binding is the lane's live route",
      _hh_binding is not None
      and _hh_binding["model"] == _hh_route["endpoint"]
      == "alibaba/happyhorse-1.1")
_hh_status = _bridge.route_dispatch_status(
    "OpenRouter::alibaba/happyhorse-1.1")
check("happyhorse route status names its lane as current",
      _hh_status["current_route_of"] == ["happyhorse"]
      and _hh_status["registered"] and _hh_status["enabled"])
_gated = {k: _bridge.route_dispatch_status(k)
          for k in _bindings
          if not k.endswith("alibaba/happyhorse-1.1")}
check("the other 32 routes are wired but gated",
      len(_gated) == 32
      and all(s["dispatch"] is not None
              and not s["dispatch_ready"]
              and not s["proven"]
              and s["evidence_classes"] == ["public_lead"]
              and s["current_route_of"] == []
              for s in _gated.values()),
      str([k for k, s in _gated.items() if s["dispatch_ready"]]))
_muse_status = _bridge.route_dispatch_status(
    "OpenRouter::meta/muse-video-2")
check("muse video 2 route is legal-restricted, never ready",
      _muse_status["restricted"]
      and not _muse_status["dispatch_ready"])
check("an unregistered route reports not registered",
      _bridge.route_dispatch_status(
          "OpenRouter::nope/nope")["registered"] is False)

print()
if FAIL:
    print(f"{len(FAIL)} FAILING: {FAIL}")
    sys.exit(1)
print("ALL CHECKS PASSED")
