"""Dynamically quoted GPT Image 2.6 images on SpicyAPI.

The 2K medium sizes have no honest shelf price. The prompt
moves the cost, so this module owns the provider half of a
fresh quote for one exact request and the unchanged submit
that spends it. The web app owns accounts, gates, stored
quote state, balance and settlement, and passes its HTTP
client and its existing auth headers in, so no credential
is read here and tests mock the wire.

Provider contract, from its own docs read 2026-12-15:

- The authenticated live catalog is the only source of
  truth for a callable model and its input schema. A model
  that is absent, disabled, unavailable or missing a field
  this platform sends fails closed here. No static schema
  snapshot ever stands in for it.
- POST /api/v1/jobs/quote prices one exact model and input,
  creates no task and reserves nothing. It answers a quote
  id, an estimated cost, a hard maximum charge and a short
  expiry. Money is a decimal string in US dollars.
- The unchanged request then goes to createTask inside the
  expiry with the quote id, the estimated cost as the
  expected cost and an idempotency key. A changed input, a
  changed price or an expired quote answers 40901 and
  charges nothing. The quote fields are never dropped to
  push a request through unpriced.
- A lost submit answer is resent with the same body and the
  same idempotency key, which returns the original task
  instead of charging twice.

Text only. The edit endpoints take reference picture
addresses, and the platform upload flow is a submit time
flow with no documented retention, so no edit is quoted
against addresses that may not hold until create.
"""

import copy
import datetime
import threading
from decimal import Decimal, InvalidOperation

MODELS = {
    "gpt_image_26": "openai/gpt-image-2.6-flare/text-to-image",
    "gpt_image_26_sunburst":
        "openai/gpt-image-2.6-sunburst/text-to-image",
}

# The catalog may be cached for up to a minute and must not
# be re-read before every task, per the provider docs. One
# container serves the web app, so one small private cache
# here is the whole cache. Prices never ride it. Only the
# model record and its schema do, and a validation refusal
# from the quote call clears the record at once.
CATALOG_CACHE_SECONDS = 60
_catalog_cache = {}
_catalog_lock = threading.Lock()


class QuoteUnavailable(Exception):
    """No trustworthy quote or submit answer right now."""


class QuoteStale(Exception):
    """The provider refused the quote as changed or expired.

    Its 40901 charges nothing, so the caller refunds in full
    and asks for a fresh quote.
    """


def _envelope(resp):
    try:
        body = resp.json() or {}
    except Exception:
        raise QuoteUnavailable("provider answer was not json") from None
    if not isinstance(body, dict):
        raise QuoteUnavailable("provider answer had no envelope")
    return body


def _money(value, field):
    if not isinstance(value, str) or not value.strip():
        raise QuoteUnavailable(f"quote {field} was not a money string")
    try:
        amount = Decimal(value.strip())
    except InvalidOperation:
        raise QuoteUnavailable(
            f"quote {field} could not be read") from None
    if not amount.is_finite() or amount < 0:
        raise QuoteUnavailable(f"quote {field} could not be read")
    return amount


def clear_catalog_cache(model=None):
    with _catalog_lock:
        if model is None:
            _catalog_cache.clear()
        else:
            _catalog_cache.pop(model, None)


def fetch_model(http, base, headers, model, now):
    """One model record from the authenticated live catalog."""
    with _catalog_lock:
        hit = _catalog_cache.get(model)
        if hit and now - hit[0] < CATALOG_CACHE_SECONDS:
            return copy.deepcopy(hit[1])
    try:
        resp = http.get(f"{base}/api/v1/models/{model}",
                        headers=headers, timeout=15)
    except Exception:
        raise QuoteUnavailable("catalog unreachable") from None
    body = _envelope(resp)
    if resp.status_code != 200 or body.get("code") != 200:
        raise QuoteUnavailable("catalog refused the model")
    data = body.get("data")
    item = None
    if isinstance(data, dict):
        if isinstance(data.get("items"), list) and data["items"]:
            item = data["items"][0]
        elif isinstance(data.get("item"), dict):
            item = data["item"]
        else:
            item = data
    if not isinstance(item, dict) or not item:
        raise QuoteUnavailable("catalog carried no model record")
    with _catalog_lock:
        _catalog_cache[model] = (now, copy.deepcopy(item))
    return item


def validate_input(item, model, inp):
    """Fail closed unless the live schema carries this request.

    The quote call runs the provider's own full validation
    after this, conditional branches included. This gate is
    the platform half. The exact model must be callable now,
    every field sent must exist with a shape the value fits,
    every required field must be sent, and the priced core
    must read 2K, medium and one output.
    """
    if not isinstance(item, dict) \
            or item.get("model") != model \
            or item.get("enabled") is not True \
            or item.get("available") is not True:
        raise QuoteUnavailable("model is not callable in the catalog")
    if item.get("quantityField") not in (None, "", "num_outputs"):
        raise QuoteUnavailable("model bills a field we do not send")
    if inp.get("resolution") != "2k" \
            or inp.get("quality") != "medium" \
            or inp.get("num_outputs") != 1:
        raise QuoteUnavailable("request is not one 2K medium image")
    schema = item.get("inputSchema")
    if not isinstance(schema, dict):
        raise QuoteUnavailable("catalog carried no input schema")
    properties = schema.get("properties")
    required = schema.get("required") or []
    if not isinstance(properties, dict) or not properties \
            or not isinstance(required, list) \
            or set(required) - set(inp) \
            or set(inp) - set(properties):
        raise QuoteUnavailable("live schema does not carry the request")
    for field, value in inp.items():
        prop = properties[field]
        if not isinstance(prop, dict):
            raise QuoteUnavailable("live schema field could not be read")
        enum = prop.get("enum")
        if field in ("quality", "resolution", "aspect_ratio") \
                and not enum:
            raise QuoteUnavailable("live schema names no priced choices")
        if enum is not None and value not in enum:
            raise QuoteUnavailable("live schema refuses a picked choice")
        kinds = prop.get("type")
        kinds = kinds if isinstance(kinds, list) else [kinds]
        kinds = [kind for kind in kinds if kind]
        if kinds:
            fits = (
                ("string" in kinds and isinstance(value, str))
                or ("integer" in kinds and isinstance(value, int)
                    and not isinstance(value, bool))
                or ("number" in kinds
                    and isinstance(value, (int, float))
                    and not isinstance(value, bool))
                or ("boolean" in kinds and isinstance(value, bool)))
            if not fits:
                raise QuoteUnavailable("live schema field type moved")
        if isinstance(value, str):
            if prop.get("minLength") is not None \
                    and len(value) < prop["minLength"]:
                raise QuoteUnavailable("a field is shorter than the schema")
            if prop.get("maxLength") is not None \
                    and len(value) > prop["maxLength"]:
                raise QuoteUnavailable("a field is longer than the schema")
        if isinstance(value, (int, float)) \
                and not isinstance(value, bool):
            if prop.get("minimum") is not None \
                    and value < prop["minimum"]:
                raise QuoteUnavailable("a field is under the schema floor")
            if prop.get("maximum") is not None \
                    and value > prop["maximum"]:
                raise QuoteUnavailable("a field is over the schema cap")
    return True


def _expiry(value, now):
    if not isinstance(value, str) or not value.strip():
        raise QuoteUnavailable("quote carried no expiry")
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        moment = datetime.datetime.fromisoformat(text)
    except ValueError:
        raise QuoteUnavailable("quote expiry could not be read") from None
    if moment.tzinfo is None:
        raise QuoteUnavailable("quote expiry carried no zone")
    expires = moment.timestamp()
    # Five minutes is the documented life. A quote already
    # dead or one claiming a long life is not a quote this
    # platform will spend.
    if expires <= now or expires > now + 15 * 60:
        raise QuoteUnavailable("quote expiry is outside its life")
    return expires


def request_quote(http, base, headers, model, inp, now):
    """Price one exact request. No task and no reservation."""
    try:
        resp = http.post(f"{base}/api/v1/jobs/quote", headers=headers,
                         json={"model": model,
                               "input": copy.deepcopy(inp)},
                         timeout=30)
    except Exception:
        raise QuoteUnavailable("quote unreachable") from None
    body = _envelope(resp)
    if resp.status_code != 200 or body.get("code") != 200:
        if resp.status_code == 400 or body.get("code") == 400:
            # The schema moved under the cached record. The
            # next quote reads the catalog fresh.
            clear_catalog_cache(model)
        raise QuoteUnavailable("provider would not quote the request")
    data = body.get("data")
    if not isinstance(data, dict) or data.get("model") != model \
            or data.get("currency") != "USD" \
            or not isinstance(data.get("quoteId"), str) \
            or not data["quoteId"]:
        raise QuoteUnavailable("quote answer could not be trusted")
    if data.get("unit") not in (None, "per_image", "per_request"):
        raise QuoteUnavailable("quote bills a unit we do not sell")
    if data.get("quantity") is not None \
            and _money(data["quantity"], "quantity") != 1:
        raise QuoteUnavailable("quote is not for one image")
    estimated = _money(data.get("estimatedCost"), "estimate")
    maximum = _money(data.get("maxCharge"), "maximum")
    if maximum <= 0 or estimated <= 0 or maximum < estimated:
        raise QuoteUnavailable("quote amounts could not be trusted")
    return {
        "provider_model": model,
        "input": copy.deepcopy(inp),
        "quote_id": data["quoteId"],
        "estimated_cost_usd": data["estimatedCost"],
        "max_charge_usd": data["maxCharge"],
        "expires_at": _expiry(data.get("expiresAt"), now),
    }


def quote(http, base, headers, lane_id, inp, now):
    """Live schema first, then the exact quote. Fail closed."""
    model = MODELS.get(lane_id)
    if not model:
        raise QuoteUnavailable("lane has no quoted model")
    validate_input(fetch_model(http, base, headers, model, now),
                   model, inp)
    return request_quote(http, base, headers, model, inp, now)


def submit(http, base, headers, state, idempotency_key):
    """Spend one stored quote on its unchanged request."""
    body = {
        "model": state["provider_model"],
        "input": copy.deepcopy(state["input"]),
        "quoteId": state["quote_id"],
        "expectedCost": state["estimated_cost_usd"],
    }
    sent = dict(headers)
    sent["Idempotency-Key"] = idempotency_key
    resp = None
    for _attempt in range(2):
        try:
            resp = http.post(f"{base}/api/v1/jobs/createTask",
                             headers=sent, json=copy.deepcopy(body),
                             timeout=30)
            break
        except Exception:
            # A lost answer may still be an accepted task.
            # The same body under the same key returns that
            # task and never charges twice, so one resend is
            # the documented recovery and a fresh key is not.
            resp = None
    if resp is None:
        raise QuoteUnavailable("submit unreachable")
    answer = _envelope(resp)
    if str(answer.get("code")) == "40901":
        raise QuoteStale("quote changed or expired")
    if resp.status_code not in (200, 201, 202) \
            or answer.get("code") != 200:
        raise QuoteUnavailable("provider refused the quoted request")
    data = answer.get("data") or {}
    task_id = (data.get("taskId") or data.get("task_id")
               or data.get("id"))
    if not task_id:
        raise QuoteUnavailable("submit returned no task id")
    return task_id
