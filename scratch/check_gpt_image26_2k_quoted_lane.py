#!/usr/bin/env python3
"""GPT Image 2.6 2K medium quoted sizes. Mocks only.

No network, no credentials, no spend. The real quote and
create cores, the real provider submit and poll, and the
real quote module run against one mocked HTTP wire.

Pinned facts:
- fifteen 2K medium ratios on each existing Flare and
  Sunburst lane, with no static raw cell and no invented
  pixels, and the static square price untouched;
- the live catalog schema gates every quote, and a missing
  field, a dead model or a moved enum fails closed;
- a customer debit is whole cents at 1.25 times the quoted
  hard maximum or more, the quote shown is the debit taken,
  and the same input inside the quote life answers the same
  quote word for word, which is what the agent surface
  compares at create;
- a changed input, an expired quote, a spent quote and a
  provider 40901 all charge nothing;
- the submit is the stored request unchanged, with its
  quote, its expected cost and one idempotency key, and a
  lost answer resends that same request;
- settlement books the actual cost capped at the maximum,
  the owner gets the unused maximum back, a customer keeps
  the exact quoted debit, and failure refunds in full;
- the static fal square now sends high quality and low
  reasoning in words, at its old price.
"""
import ast
import copy
import datetime
import sys
import tempfile
import threading
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))
import app, controls, pricing, spicy_image_quotes  # noqa: E402

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)


SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)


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


clock = [1760000000.0]
jobs = {}
users = {}
meta = {}


def expiry(seconds=300):
    moment = datetime.datetime.fromtimestamp(
        clock[0] + seconds, datetime.timezone.utc)
    return moment.isoformat().replace("+00:00", "Z")


def catalog_item(model):
    return {
        "model": model, "enabled": True, "available": True,
        "quantityField": "num_outputs",
        "inputSchema": {
            "type": "object", "required": ["prompt"],
            "properties": {
                "prompt": {"type": "string", "minLength": 1,
                           "maxLength": 5000},
                "resolution": {"type": "string",
                               "enum": ["1k", "2k", "4k"]},
                "aspect_ratio": {
                    "type": "string",
                    "enum": list(pricing.GPT_IMAGE_26_2K_ASPECTS)},
                "num_outputs": {"type": "integer", "minimum": 1,
                                "maximum": 10},
                "quality": {"type": "string",
                            "enum": ["low", "medium", "high",
                                     "xhigh", "max"]},
                "reasoning_effort": {"type": "string",
                                     "enum": ["low", "medium",
                                              "high"]},
                "background": {"type": "string",
                               "enum": ["auto", "transparent",
                                        "opaque"]},
                "output_format": {"type": "string",
                                  "enum": ["png", "jpeg", "webp"]},
            },
        },
    }


class Resp:
    def __init__(self, status=200, body=None, content=b""):
        self.status_code = status
        self._body = body or {}
        self.content = content
        self.text = ""

    def json(self):
        return copy.deepcopy(self._body)


class Wire:
    def __init__(self):
        self.reset()

    def reset(self):
        self.calls = []
        self.catalog_mutator = None
        self.max_charge = "0.073000"
        self.estimated = "0.073000"
        self.quote_quantity = "1"
        self.create_code = 200
        self.create_status = 202
        self.task_state = "succeeded"
        self.settled = True
        self.cost = "0.070000"
        self.quote_count = 0

    def get(self, url, headers=None, params=None, timeout=None):
        self.calls.append(("GET", url, params, headers))
        if "/api/v1/models/" in url:
            model = url.split("/api/v1/models/", 1)[1]
            item = catalog_item(model)
            if self.catalog_mutator:
                self.catalog_mutator(item)
            return Resp(200, {"code": 200, "msg": "success",
                              "data": item})
        if url.endswith("/api/v1/jobs/recordInfo"):
            data = {"taskId": params["taskId"],
                    "state": self.task_state,
                    "settled": self.settled, "cost": self.cost,
                    "output": {"assets": [
                        {"url": "https://result.test/image.png"}]}}
            return Resp(200, {"code": 200, "data": data})
        if url == "https://result.test/image.png":
            return Resp(200, {}, b"fake png bytes")
        raise AssertionError(url)

    def post(self, url, headers=None, json=None, timeout=None, **kw):
        self.calls.append(("POST", url, copy.deepcopy(json),
                           dict(headers or {})))
        if url.endswith("/api/v1/jobs/quote"):
            self.quote_count += 1
            return Resp(200, {"code": 200, "msg": "success", "data": {
                "quoteId": f"quote-{self.quote_count}",
                "model": json["model"],
                "estimatedCost": self.estimated,
                "maxCharge": self.max_charge, "currency": "USD",
                "quantity": self.quote_quantity, "unit": "per_image",
                "expiresAt": expiry()}})
        if url.endswith("/api/v1/jobs/createTask"):
            if self.create_code != 200:
                return Resp(self.create_status,
                            {"code": self.create_code, "msg": "stale"})
            return Resp(202, {"code": 200, "data": {
                "taskId": "task-1", "state": "queued",
                "estimatedCost": self.estimated}})
        if url.startswith("https://queue.fal.run/"):
            return Resp(200, {"status_url": "https://fal.test/s",
                              "response_url": "https://fal.test/r"})
        raise AssertionError(url)


wire = Wire()
ns = dict(vars(app))
ns.update({
    "HTTPException": HTTPException, "jobs": jobs, "users": users,
    "meta": meta, "requests": wire, "_now": lambda: clock[0],
    "SPICYAPI_BASE": "https://spicy.test",
    "_api_headers": lambda provider: {"Content-Type": "application/json"},
    "_fal_headers": lambda: {},
    "is_owner": lambda u: bool((u or {}).get("is_owner")),
    "is_paid": lambda u: True,
    "ceiling_allows": lambda u, raw: bool(u.get("is_owner")) or (
        float(u.get("cost_settled_cents") or 0) + float(raw)
        <= float(u.get("net_paid_cents") or 0) + 1e-9),
    "enforce_prompt_gate": lambda *a: None,
    "prompt_is_illegal": lambda text: "blocked" if "BLOCKED" in text else None,
    "classify_input_images": lambda **kw: None,
    "input_gate_refusal": lambda *a: None,
    "stamp_input_verdict": lambda *a: None,
    "_find_character": lambda u, i: None,
    "attempt_auto_reload": lambda *a, **kw: False,
    "reload_fail_detail": lambda state, detail: detail,
    "_rate_limited": lambda *a, **kw: False,
    "_index_job": lambda job: None,
    "count_generation": lambda *a, **kw: None,
    "save_user": lambda u: users.__setitem__(f"id:{u['id']}", u),
    "_image_payment": lambda u: {"method": "balance", "charge_cents": 0},
    "_dynamic_quote_locks": tuple(
        threading.Lock() for _ in range(64)),
    "FILES_DIR": Path(tempfile.mkdtemp()),
    "data_volume": SimpleNamespace(commit=lambda: None),
    "stamp_content_hash": lambda *a: None,
    "classify_job_output": lambda *a: None,
    "_gallery_feed_finished": lambda *a: None,
})
for name in ("_refuse_unknown_fields",
             "_image_params", "_image_reference_cap",
             "_image_character", "_image_character_prompt",
             "_image_reference_count", "_image_controls",
             "_dynamic_quote_lock", "_dynamic_quote_key",
             "_dynamic_image_quote", "_stored_dynamic_quote",
             "_claim_dynamic_quote", "quote_image_core",
             # Dec 22, 2026: the wrapper's base core, extracted
             # beside it (see check_controls_final).
             "_quote_image_core_base",
             "create_image_core", "_submit_provider_image",
             "_restore_generation_once",
             "_restore_free_shelf_image_generation",
             "_restore_house_generation",
             "_settle_provider_image", "_fail_provider_image",
             "mirror_provider_image"):
    exec(fn(name), ns)


def fresh_user(owner=False, balance=1000, net_paid=10000):
    jobs.clear(); users.clear(); meta.clear(); wire.reset()
    spicy_image_quotes.clear_catalog_cache()
    clock[0] = 1760000000.0
    user = {"id": "u", "plan": "creator", "verified": True,
            "balance_cents": balance, "net_paid_cents": net_paid,
            "cost_settled_cents": 0.0, "is_owner": owner}
    users["id:u"] = user
    return user


def body(prompt="a lighthouse at dusk", lane="gpt_image_26",
         size="2K-16:9", **extra):
    out = {"prompt": prompt, "image_model": lane, "image_size": size,
           "controls": {"reasoning": "low", "background": "transparent",
                        "file_format": "png"}}
    out.update(extra)
    return out


def refused(call, status):
    try:
        call()
    except HTTPException as exc:
        return exc.status_code == status
    return False


# -- static spec and money -------------------------------------------
for lane in ("gpt_image_26", "gpt_image_26_sunburst"):
    check(pricing.IMAGE_LANES[lane]["raw_cents"] == {"1024x1024": 5.3},
          f"static cell moved {lane}")
    check(len(pricing.DYNAMIC_IMAGE_SIZES[lane]) == 15
          and pricing.image_lane_sizes(lane)[0] == "1024x1024"
          and len(pricing.image_lane_sizes(lane)) == 16, f"sizes {lane}")
    check(pricing.image_size_label(lane, "2K-16:9") == "16:9 · 2K medium",
          f"label {lane}")
    records = controls.IMAGE_CONTROLS[lane]["controls"]
    check(all(r["sizes"] == pricing.DYNAMIC_IMAGE_SIZES[lane]
              for r in records), f"control sizes {lane}")
    check(controls.validate_image(lane, {}, {"size": "1024x1024"}) == {},
          f"static controls {lane}")
    check(controls.validate_image(lane, {}, {"size": "2K-1:1"})
          == {"quality": "medium"}, f"medium default {lane}")
check(len(pricing.IMAGE_LANES) == 90, "no duplicate model lane")
check(pricing.dynamic_image_charge_cents("0.073000") == 10, "ceil 125")
check(pricing.dynamic_image_charge_cents("0.080000") == 10, "exact 125")
check(pricing.dynamic_image_charge_cents("0.071234") == 9
      and 9 >= 7.1234 * 1.25, "at least 25 percent")
check(pricing.dynamic_image_charge_cents("0.073000", owner=True) == 7.3,
      "owner maximum")
check(pricing.dynamic_image_settled_cents("0.090000", "0.073000") == 7.3,
      "settlement capped")
check(pricing.image_lane_charge_cents("gpt_image_26", "1024x1024") == 7
      and pricing.image_lane_charge_cents(
          "gpt_image_26", "1024x1024", owner=True) == 5,
      "fal square price unchanged")
check(controls.validate_schema() is True, "controls schema")

# -- quote is the debit, settlement is the actual --------------------
user = fresh_user()
quote = ns["quote_image_core"](user, body())
check(quote["price_cents"] == 10 and quote["image_quote_token"]
      and quote["quote_expires_at"] == clock[0] + 300, f"quote {quote}")
check(not any(k in quote for k in
              ("max_cents", "max_charge_usd", "provider_model", "input")),
      "quote leaks private money")
again = ns["quote_image_core"](user, body())
check(again == quote and wire.quote_count == 1,
      "re-quote inside the life is the same quote")
quote_call = [c for c in wire.calls if c[1].endswith("/jobs/quote")][0]
check(quote_call[2] == {"model": "openai/gpt-image-2.6-flare/text-to-image",
                        "input": {"prompt": "a lighthouse at dusk",
                                  "resolution": "2k",
                                  "aspect_ratio": "16:9",
                                  "num_outputs": 1, "quality": "medium",
                                  "reasoning_effort": "low",
                                  "background": "transparent",
                                  "output_format": "png"}},
      f"quoted input {quote_call[2]}")
made = ns["create_image_core"](
    user, body(image_quote_token=quote["image_quote_token"]), "127.0.0.1")
check(made["charged_cents"] == quote["price_cents"] == 10
      and pricing.balance_total_cents(user) == 990, f"debit {made} {user}")
submit = [c for c in wire.calls if c[1].endswith("/jobs/createTask")][0]
check(submit[2]["input"] == quote_call[2]["input"]
      and submit[2]["model"] == quote_call[2]["model"]
      and submit[2]["quoteId"] == "quote-1"
      and submit[2]["expectedCost"] == "0.073000"
      and submit[3]["Idempotency-Key"] == made["job_id"],
      f"unchanged submit {submit}")
job = jobs[made["job_id"]]
check(job["provider"] == "spicyapi" and job["image_raw_cents"] == 7.3,
      "job route and maximum")
wire.settled = False
check(ns["mirror_provider_image"](job)["status"] == "running",
      "unsettled success waits")
clock[0] += 9
wire.settled = True
done = ns["mirror_provider_image"](job)
check(done["status"] == "done" and done["image_raw_cents"] == 7.0
      and done["provider_settled_cents"] == 7.0
      and user["cost_settled_cents"] == 7.0
      and pricing.balance_total_cents(user) == 990,
      f"customer settlement {done} {user}")
check(refused(lambda: ns["create_image_core"](
    user, body(image_quote_token=quote["image_quote_token"]), "x"), 409)
    and pricing.balance_total_cents(user) == 990, "one quote one job")

# The agent surface shape: quote, compare a re-quote whole,
# then create the unchanged request with no second token.
user = fresh_user()
one = ns["quote_image_core"](user, body(lane="gpt_image_26_sunburst"))
check(ns["quote_image_core"](user, body(lane="gpt_image_26_sunburst")) == one,
      "agent re-quote")
made = ns["create_image_core"](user, body(lane="gpt_image_26_sunburst"), "x")
check(made["charged_cents"] == one["price_cents"]
      and [c for c in wire.calls if c[1].endswith("/jobs/quote")][0][2]["model"]
      == "openai/gpt-image-2.6-sunburst/text-to-image", "sunburst create")

# -- nothing charges on a bad quote ----------------------------------
user = fresh_user()
check(refused(lambda: ns["create_image_core"](user, body(), "x"), 409)
      and user["balance_cents"] == 1000 and not jobs, "no quote no charge")
quote = ns["quote_image_core"](user, body())
check(refused(lambda: ns["create_image_core"](
    user, body(prompt="a different lighthouse",
               image_quote_token=quote["image_quote_token"]), "x"), 409)
    and user["balance_cents"] == 1000, "changed prompt")
changed = body(image_quote_token=quote["image_quote_token"])
changed["controls"] = {"reasoning": "high"}
check(refused(lambda: ns["create_image_core"](user, changed, "x"), 409)
      and user["balance_cents"] == 1000, "changed settings")
clock[0] += 301
check(refused(lambda: ns["create_image_core"](
    user, body(image_quote_token=quote["image_quote_token"]), "x"), 409)
    and user["balance_cents"] == 1000, "expired quote")
check(ns["quote_image_core"](user, body())["image_quote_token"]
      != quote["image_quote_token"], "fresh quote after expiry")

user = fresh_user()
quote = ns["quote_image_core"](user, body())
wire.create_code, wire.create_status = 40901, 409
check(refused(lambda: ns["create_image_core"](
    user, body(image_quote_token=quote["image_quote_token"]), "x"), 409)
    and pricing.balance_total_cents(user) == 1000
    and list(jobs.values())[0]["status"] == "error", "40901 charges nothing")

user = fresh_user(net_paid=7)
quote = ns["quote_image_core"](user, body())
check(quote["ceiling_ok"] is False
      and refused(lambda: ns["create_image_core"](
          user, body(image_quote_token=quote["image_quote_token"]), "x"), 402)
      and user["balance_cents"] == 1000, "hard ceiling on the maximum")

# -- live schema fails closed -----------------------------------------
for label, mutate in (
        ("disabled", lambda i: i.update(enabled=False)),
        ("unavailable", lambda i: i.update(available=False)),
        ("no schema", lambda i: i.pop("inputSchema")),
        ("missing field", lambda i: i["inputSchema"]["properties"].pop(
            "reasoning_effort")),
        ("moved enum", lambda i: i["inputSchema"]["properties"][
            "resolution"].update(enum=["1k", "4k"])),
        ("new required", lambda i: i["inputSchema"].update(
            required=["prompt", "seed"])),
        ("other quantity", lambda i: i.update(quantityField="seconds"))):
    user = fresh_user()
    wire.catalog_mutator = mutate
    check(refused(lambda: ns["quote_image_core"](user, body()), 503)
          and wire.quote_count == 0 and user["balance_cents"] == 1000,
          f"schema gate {label}")
user = fresh_user()
wire.max_charge, wire.estimated = "0.070000", "0.073000"
check(refused(lambda: ns["quote_image_core"](user, body()), 503),
      "maximum under estimate")
user = fresh_user()
wire.quote_quantity = "2"
check(refused(lambda: ns["quote_image_core"](user, body()), 503),
      "quote for two images")
user = fresh_user()
check(refused(lambda: ns["quote_image_core"](
    user, body(prompt="BLOCKED words")), 400) and not wire.calls,
    "illegal words never leave to be priced")

# -- failure, owner, lost answer --------------------------------------
user = fresh_user()
quote = ns["quote_image_core"](user, body())
made = ns["create_image_core"](
    user, body(image_quote_token=quote["image_quote_token"]), "x")
wire.task_state, wire.cost = "failed", "0.010000"
failed = ns["mirror_provider_image"](jobs[made["job_id"]])
check(failed["status"] == "error"
      and failed["provider_settled_cents"] == 1.0
      and pricing.balance_total_cents(user) == 1000
      and user["cost_settled_cents"] == 0, f"failure refund {failed} {user}")

user = fresh_user(owner=True)
quote = ns["quote_image_core"](user, body())
check(quote["price_cents"] == 7.3, "owner quoted maximum")
made = ns["create_image_core"](
    user, body(image_quote_token=quote["image_quote_token"]), "x")
check(pricing.balance_total_cents(user) == 992.7, "owner debit")
done = ns["mirror_provider_image"](jobs[made["job_id"]])
check(done["status"] == "done" and done["image_charge_cents"] == 7.0
      and pricing.balance_total_cents(user) == 993.0
      and user["cost_settled_cents"] == 7.0, f"owner actual {done} {user}")


class LostOnce:
    def __init__(self):
        self.posts = []

    def post(self, url, headers=None, json=None, timeout=None):
        self.posts.append((copy.deepcopy(json), dict(headers)))
        if len(self.posts) == 1:
            raise ConnectionError("lost")
        return Resp(202, {"code": 200, "data": {"taskId": "task-9"}})


lost = LostOnce()
state = {"provider_model": "m", "input": {"prompt": "x"},
         "quote_id": "q", "estimated_cost_usd": "0.070000"}
check(spicy_image_quotes.submit(
    lost, "https://spicy.test", {}, state, "job-9") == "task-9"
    and lost.posts[0] == lost.posts[1]
    and lost.posts[0][1]["Idempotency-Key"] == "job-9",
    "lost answer resends the same request")

# -- static lane, caps and refusals -----------------------------------
user = fresh_user()
static = {"prompt": "a cat", "image_model": "gpt_image_26_sunburst",
          "image_size": "1024x1024"}
check(ns["quote_image_core"](user, static)["price_cents"] == 7
      and not wire.calls, "static quote local and unchanged")
made = ns["create_image_core"](user, static, "x")
fal = [c for c in wire.calls if "queue.fal.run" in c[1]][0]
check(made["charged_cents"] == 7 and fal[2] == {
    "prompt": "a cat", "num_images": 1,
    "image_size": {"width": 1024, "height": 1024},
    "quality": "high", "reasoning_effort": "low"}, f"fal payload {fal}")
check(len(ns["_image_params"](body(prompt="x" * 5000))[0]) == 5000,
      "dynamic prompt cap")
check(refused(lambda: ns["_image_params"](
    {"prompt": "x" * 1001, "image_model": "gpt_image_26",
     "image_size": "1024x1024"}), 422), "static prompt cap kept")
bad = body(); bad["controls"] = {"background": "transparent",
                                 "file_format": "jpeg"}
check(refused(lambda: ns["quote_image_core"](user, bad), 422),
      "transparent jpeg")
check(refused(lambda: ns["quote_image_core"](
    user, body(reference_count=1)), 422), "references unsold for now")

# -- surfaces ----------------------------------------------------------
for needle in ('"dynamic_quote_sizes": list(',
               '"dynamic_quote_prompt_max_chars":',
               "pricing.image_lane_sizes(mid)",
               "body.image_quote_token = imageQuote.token",
               "$('image-gen-prompt').addEventListener('input'",
               "The exact price is being checked",
               "dynamic_quote_sizes. Quote",
               "Send image_quote_token with the",
               'key.startswith("imagequote:")',
               "this size needs a fresh price",
               '"spicy_image_quotes.py"'):
    check(needle in SRC, f"surface missing {needle}")
check(SRC.count('"spicy_image_quotes.py"') == 2, "both images carry it")
check("return quote_image_core(user, body)" in fn("quote_image")
      and "return quote_image_core(user, body)" in fn("v1_quote_image"),
      "one quote core")
check("0.073" not in (ROOT / "platform" / "pricing.py").read_text()
      and "0.073" not in (ROOT / "platform"
                          / "spicy_image_quotes.py").read_text(),
      "no hardcoded public price")

if failures:
    print(f"FAIL ({len(failures)})")
    for failure in failures:
        print(" -", failure)
    sys.exit(1)
print("PASS check_gpt_image26_2k_quoted_lane")
