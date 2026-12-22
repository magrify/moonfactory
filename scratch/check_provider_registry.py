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
check("main lanes 207 after integration overlay",
      len(REG.lanes["main"]) == 207)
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
      len(REG.meta["integration_lanes"]["lanes"]) == 3)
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
# 3. Seedance on main: BeatAPI preserved, FrameHush disabled
# ------------------------------------------------------------------
d = pr.route_request(REG, req())
check("seedance26 current route is BeatAPI with code cost 4.846",
      d.current["route_key"] == "beatapi::seedance-2.6" and
      abs(d.current["price_usd"] - 4.846) < 1e-9)
check("seedance26 selection stays on BeatAPI (shadow)",
      d.selected["route_key"] == "beatapi::seedance-2.6")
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
check("seedance26_flash selection stays on BeatAPI",
      d.selected["route_key"] == "beatapi::seedance-2.6-flash")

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
fal_leads = [l for l in d.leads if l["provider"] == "fal"]
check("vidu_q3 dispatch endpoint is missing: no saving can be claimed",
      d.current["endpoint"] == "" and d.recommended is None and
      fal_leads and all(l["status"] == "unverified" and
                        l["price_usd"] is None for l in fal_leads),
      str(fal_leads))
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
ok, why = pr.runtime_eligible("beatapi", 4.846, fund)
check("beatapi funded for the seedance26 job", ok, why)
ok0, _ = pr.runtime_eligible("beatapi", 4.846,
                             REG.funding({"beatapi": {
                                 "spendable_usd": 0.0,
                                 "billing_set_up": True}}))
check("zero balance makes the route runtime-ineligible", not ok0)
ok1, _ = pr.runtime_eligible("beatapi", 4.846,
                             REG.funding({"beatapi": {
                                 "spendable_usd": 50.0,
                                 "billing_set_up": True}}))
check("a top-up restores eligibility with no rebuild", ok1)
ok2, why2 = pr.runtime_eligible("framehush", 0.16, fund)
check("framehush $4.60 covers the channel 58 quote", ok2, why2)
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

print()
if FAIL:
    print(f"{len(FAIL)} FAILING: {FAIL}")
    sys.exit(1)
print("ALL CHECKS PASSED")
