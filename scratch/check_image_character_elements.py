#!/usr/bin/env python3
"""Saved character elements in image requests. Mocks only.

No network, provider, generation, render, or spend. The real
quote and create cores run with local accounts and a mocked
submit, so count, order, gates, and exact cents are pinned.
"""

import ast
import base64
import copy
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))
import app, mcp_server, pricing  # noqa: E402

SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)
failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)


def fn(name):
    for node in ast.walk(TREE):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and node.name == name:
            return ast.get_source_segment(SRC, node)
    raise AssertionError(name)


class HTTPException(Exception):
    def __init__(self, status_code=None, detail=None):
        self.status_code = status_code
        self.detail = detail


def b64(label):
    return base64.b64encode(b"\x89PNG" + label.encode()).decode()


jobs = {}
submitted = []
classified = []
gated = []
gate_refusal = [False]
input_refusal = [None]


def enforce_gate(user, lane, ip, *words):
    gated.append((lane, words))
    if gate_refusal[0] and any("Saved elements" in w for w in words):
        raise HTTPException(400, "blocked")


def classify(**kw):
    classified.append(copy.deepcopy(kw))
    return {"score": 0.1, "flagged": False}


def submit(job, prompt, source_image=None, reference_images=None,
           dynamic_quote=None):
    submitted.append({
        "job": copy.deepcopy(job), "prompt": prompt,
        "references": list(reference_images or [])})


ns = dict(vars(app))
ns.update({
    "HTTPException": HTTPException, "jobs": jobs,
    "is_owner": lambda u: bool((u or {}).get("is_owner")),
    "is_paid": lambda u: True,
    "ceiling_allows": lambda u, raw: True,
    "enforce_prompt_gate": enforce_gate,
    "classify_input_images": classify,
    "input_gate_refusal": lambda *a: input_refusal[0],
    "stamp_input_verdict": lambda *a: None,
    "adult_gate_refusal": lambda *a: None,
    "attempt_auto_reload": lambda *a, **kw: False,
    "reload_fail_detail": lambda state, detail: detail,
    "_index_job": lambda job: None,
    "count_generation": lambda *a, **kw: None,
    "save_user": lambda u: None,
    "_submit_provider_image": submit,
    "_fail_provider_image": lambda *a: None,
    "_image_payment": lambda u: {"method": "balance",
                                 "charge_cents": 0},
})
for name in ("_refuse_unknown_fields",
             "_find_character", "_image_params",
             "_image_reference_cap", "_image_character",
             "_image_character_prompt", "_image_reference_count",
             # Dec 22, 2026: _extra_characters rides beside the
             # reference count (parity Characters), and the
             # image quote wrapper's base beside the wrapper
             # (registry integration).
             "_extra_characters",
             "_image_controls", "quote_image_core",
             "_quote_image_core_base",
             "create_image_core"):
    exec(fn(name), ns)


def account(photos=2, owner=False):
    return {
        "id": "u", "plan": "creator", "verified": True,
        "balance_cents": 10000, "net_paid_cents": 100000,
        "is_owner": owner,
        "characters": [{
            "id": "mara", "name": "Mara",
            "images": [{"b64": b64(f"photo{i}"),
                        "fal_url": f"https://private.test/{i}"}
                       for i in range(photos)],
            "elements": [
                {"id": "coat", "kind": "outfit", "name": "Red coat",
                 "description": "Long red wool coat",
                 "image": {"b64": b64("coat"),
                           "fal_url": "https://private.test/coat"}},
                {"id": "key", "kind": "prop", "name": "Brass key",
                 "description": "One old brass key"},
                {"id": "dock", "kind": "location", "name": "Dock",
                 "description": "Wooden dock at dawn",
                 "image": {"b64": b64("dock")}},
            ],
        }, {
            "id": "other", "name": "Other",
            "images": [{"b64": b64("other")}],
            "elements": [{"id": "foreign", "kind": "prop",
                          "name": "Hat", "description": "Blue hat"}],
        }],
    }


def refused(call):
    try:
        call()
    except HTTPException as exc:
        return exc
    return None


quote = ns["quote_image_core"]
create = ns["create_image_core"]
user = account()
body = {"prompt": "Mara waits", "image_model": "seedream55",
        "image_size": "1K", "character_id": "mara",
        "character_element_ids": ["dock", "key", "coat", "dock"]}
q = quote(user, copy.deepcopy(body))
# Two photos and two element pictures. The words only key
# adds no picture and the duplicate dock adds nothing.
expect = pricing.image_lane_charge_cents(
    "seedream55", "1K", reference_count=4)
check(q["price_cents"] == expect,
      f"Seedream element quote moved {q} != {expect}")
before = user["balance_cents"]
made = create(user, copy.deepcopy(body), "127.0.0.1")
check(made["charged_cents"] == expect
      and before - user["balance_cents"] == expect,
      "Seedream quote and debit disagree")
check(submitted[-1]["references"] == [
        f"data:image/png;base64,{b64(x)}"
        for x in ("photo0", "dock", "coat", "photo1")],
      f"saved picture order moved {submitted[-1]['references']}")
check(classified[-1]["b64_images"] == [
        b64(x) for x in ("photo0", "dock", "coat", "photo1")],
      "sent element pictures skipped the input classifier")
check("Saved elements. location: Dock." in submitted[-1]["prompt"]
      and "prop: Brass key." in submitted[-1]["prompt"]
      and submitted[-1]["prompt"].count("location: Dock") == 1,
      "element words or picked order moved")
check(any("Saved elements" in words[0]
          for _lane, words in gated if words),
      "exact element words skipped the create gate")
check("private.test" not in repr(q) and b64("coat") not in repr(q),
      "quote leaked private character data")

# User pictures keep their room. A four picture lane sends
# the first photo and picked elements, then the user picture.
user = account()
extra = f"data:image/png;base64,{b64('user')}"
body = {"prompt": "Mara waits", "image_model": "flux3_klein",
        "image_size": "1MP", "character_id": "mara",
        "character_element_ids": ["coat", "dock"],
        "reference_images": [extra]}
q = quote(user, copy.deepcopy(body))
expect = pricing.image_lane_charge_cents(
    "flux3_klein", "1MP", reference_count=4)
check(q["price_cents"] == expect, "Klein reference rate moved")
made = create(user, copy.deepcopy(body), "127.0.0.1")
check(made["charged_cents"] == expect
      and submitted[-1]["references"] == [
          f"data:image/png;base64,{b64(x)}"
          for x in ("photo0", "coat", "dock")] + [extra],
      "lane cap or user picture room moved")

# Per picture and replacement rates stay exact for owner too.
for lane, size, refs in (("seedream55", "1K", 3),
                         ("kling4_image", "2K", 3),
                         ("flux3_klein_base", "1MP", 3)):
    user = account(photos=1, owner=True)
    q = quote(user, {"prompt": "Mara", "image_model": lane,
                     "image_size": size, "character_id": "mara",
                     "character_element_ids": ["coat", "dock"]})
    check(q["price_cents"] == pricing.image_lane_charge_cents(
        lane, size, owner=True, reference_count=refs),
        f"owner {lane} element price moved")

# Special counts still rule. Elements do not bypass them.
user = account(photos=1)
for bad, label in (
        ({"prompt": "Mara", "image_model": "kling21_image",
          "image_size": "square", "character_id": "mara",
          "character_element_ids": ["coat"],
          "controls": {"mode": "character"}}, "Kling 2.1 mode"),
        ({"prompt": "Mara", "image_model": "kling4_image",
          "image_size": "product_short_1K", "character_id": "mara",
          "character_element_ids": ["coat", "dock"],
          "reference_images": [extra]}, "Kling product count"),
        ({"prompt": "Mara", "image_model": "kling4_image",
          "image_size": "web_1K", "character_id": "mara",
          "character_element_ids": ["coat", "dock"]},
         "Kling web count")):
    check(refused(lambda bad=bad: quote(account(photos=1), bad)),
          f"{label} was bypassed")

# Ownership and shape refuse in quote and create.
base = {"prompt": "Mara", "image_model": "nano_banana_pro",
        "image_size": "1K"}
for extra_body, status, label in (
        ({"character_element_ids": ["coat"]}, 422, "no character"),
        ({"character_id": "missing"}, 404, "another account"),
        ({"character_id": "mara",
          "character_element_ids": ["foreign"]}, 422, "foreign element"),
        ({"character_id": "mara",
          "character_element_ids": "coat"}, 422, "bad element shape"),
        ({"character_id": "mara",
          "character_element_ids": ["coat"] * 9}, 422, "nine elements")):
    for call in (lambda b: quote(account(), b),
                 lambda b: create(account(), b, "127.0.0.1")):
        exc = refused(lambda call=call, extra_body=extra_body:
                      call({**base, **extra_body}))
        check(exc and exc.status_code == status,
              f"{label} did not refuse exactly")

# No reference, dynamic, edit, and house lanes refuse plainly.
for bad, label in (
        ({"prompt": "Mara", "image_model": "gpt_image_26",
          "image_size": "2K-16:9", "character_id": "mara",
          "character_element_ids": ["coat"]}, "dynamic"),
        ({"prompt": "Mara", "image_model": "qwen_edit_unc",
          "image_size": pricing.image_lane_sizes("qwen_edit_unc")[0],
          "character_id": "mara"}, "edit"),
        ({"prompt": "Mara", "character_id": "mara",
          "character_element_ids": ["coat"]}, "house")):
    check(refused(lambda bad=bad: quote(account(), copy.deepcopy(bad))),
          f"{label} quote silently dropped a character")
    check(refused(lambda bad=bad: create(
        account(), copy.deepcopy(bad), "127.0.0.1")),
        f"{label} create silently dropped a character")

# The lane prompt cap covers saved words in both cores.
long_body = {"prompt": "x" * 760, "image_model": "qwen_image20",
             "image_size": "square", "character_id": "mara",
             "character_element_ids": ["coat"]}
check(refused(lambda: quote(account(), copy.deepcopy(long_body))),
      "quote ignored the composed prompt cap")
check(refused(lambda: create(
    account(), copy.deepcopy(long_body), "127.0.0.1")),
    "create ignored the composed prompt cap")

# Gate and input refusals happen before debit and submit.
for mode in ("words", "picture"):
    user = account()
    before = user["balance_cents"]
    sent = len(submitted)
    gate_refusal[0] = mode == "words"
    input_refusal[0] = "blocked" if mode == "picture" else None
    exc = refused(lambda: create(user, {**base,
                                        "character_id": "mara",
                                        "character_element_ids": ["coat"]},
                                 "127.0.0.1"))
    check(exc and user["balance_cents"] == before
          and len(submitted) == sent,
          f"{mode} refusal charged or submitted")
gate_refusal[0] = False
input_refusal[0] = None

# Studio, MCP, CLI docs, and API docs name the same request.
# Exact composer re-pin (2026-12-19): the static image form
# selects are gone. The character pick and the element picks
# are composer state (charId and elems) carried into the
# image body by charFields. Characters panel re-pin
# (2026-12-22): character_id is the scene Lead — charFields
# derives it from effectiveLead(), and syncLead keeps the
# Lead equal to s.charId, so the named character is the
# same pick this pin always guarded.
for needle in ("body.character_id = lead;",
               "if (s.elems && s.elems.length) body.character_element_ids = s.elems.slice();",
               "body.character_element_ids = pickedElementIds('image-character-elements')",
               "Saved characters and picked elements can"):
    check(needle in SRC, f"studio or API docs lost {needle}")
check("character_element_ids" in mcp_server._REQUEST["description"]
      and "video and" in next(
          t["description"] for t in mcp_server.TOOLS
          if t["name"] == "list_characters"),
      "MCP does not name image elements")
docs = (ROOT / "docs" / "agents-mcp-cli.md").read_text()
check("Picked outfits, props, and places ride both" in docs,
      "agent docs do not name image elements")
# 2026-12-18: the ToAPIs exclusion pin is retired.
# Jack's cheapest-route order wires ToAPIs in code;
# the deploy gate stays a separate decision.
check("toapis" in SRC.lower(), "ToAPIs wiring missing")

if failures:
    print("FAIL check_image_character_elements")
    for failure in failures:
        print("-", failure)
    raise SystemExit(1)
print("PASS check_image_character_elements")
