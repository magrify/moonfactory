"""Moonfactory remote MCP server: the agent surface over the one
customer API.

There is no parallel system here, the same rule the customer API
was built on. This module owns protocol and safety shape only:
JSON-RPC, tool schemas, signed quote tokens, spend approval, and
idempotency records. Every fact and every job comes from callbacks
the web app supplies, and those callbacks are the website's own
catalog, balance, quote, create, and job cores. A job an agent
creates is a normal job in the same library, gated by the same
gates, and charged to the same topped up balance. There is no
agent wallet, no agent credit, and no free compute: a free lane
still spends the account's own free generations inside the shared
create core, exactly as it does on the website.

Spend safety, in order:

1. Generation is two calls, never one. A quote or plan call
   charges nothing, creates nothing, and answers with the exact
   quote the shared core returned plus a signed quote token that
   binds the account, the exact request, the exact quote, the
   balance cents, and a short expiry.
2. A create call must carry that token, an explicit
   ``confirm_spend: true``, a ``max_cents`` ceiling at or above
   the quoted balance cents, and an idempotency key. Anything
   missing or mismatched refuses before the create core runs.
3. The request is quoted again inside the create call, under a
   per account lock. If the price, the payment rail, or the
   account facts in the quote moved, the call refuses and the
   agent must quote again. A quote whose balance cannot cover
   the job, whose ceiling fails, or whose lane is paused gets no
   token at all, so this surface never triggers an auto reload
   an agent did not price.
4. The idempotency key is claimed before the create core runs.
   The same key with the same request replays the stored result
   and never creates or charges twice. The same key with a
   different request is a conflict. A key whose attempt failed
   or is still running never silently retries, because a create
   that died midway may already hold a charge.

Planning tools (plan_scenes, breakdown_reference,
explainer_spec, reverse_prompt) are original deterministic
builders over words the account supplied. They run no model,
read no media, fetch no address, and store nothing. Their only
money path is the quote shape above, one ordinary job at a time.

Protocol: Streamable HTTP, stateless, one JSON-RPC message per
POST, JSON answers only (no server initiated streams, so GET is
405 in the web app). The handshake revisions are served:
2025-03-26, 2025-06-18, and 2025-11-25, which is what Claude,
Codex, and Cursor negotiate today; a dual era client falls back
to the handshake here. The 2026-07-28 stateless revision is not
claimed. Auth is the existing customer API key as a Bearer
header, or a resource bound OAuth access token from
platform/mcp_oauth.py. The web app resolves either before this
module runs, on every message including initialize.
"""

import base64
import copy
import hashlib
import hmac
import inspect
import json
import math
import re
import secrets
import threading
import time

SERVER_NAME = "moonfactory"
SERVER_VERSION = "1.4.0"
SUPPORTED_PROTOCOLS = ("2025-11-25", "2025-06-18", "2025-03-26")
QUOTE_TOKEN_TTL_SECONDS = 15 * 60
IDEMPOTENCY_TTL_SECONDS = 7 * 24 * 3600
MAX_BODY_BYTES = 40 * 1024 * 1024

INSTRUCTIONS = (
    "Moonfactory creates real video and image jobs on the "
    "account behind your sign in and charges that account's "
    "normal balance. Always quote or plan first. Show the user "
    "the exact cents and any generation count, and get their "
    "clear approval before any create, execute, or render call. "
    "Never set confirm_spend on your "
    "own initiative. Reuse the same idempotency key only to "
    "retry the identical request. Planning tools charge "
    "nothing, read no media, and fetch no address. A plan is "
    "never approval, and planned jobs are created one at a "
    "time."
)


class ToolError(Exception):
    """A tool execution error: answered inside the tool result
    with isError, per the MCP tools contract, never as a
    protocol error."""

    def __init__(self, detail, status=None):
        super().__init__(detail)
        self.detail = str(detail)
        self.status = status


class InvalidParams(Exception):
    pass


# -- canonical forms, quote tokens ---------------------------------------

def _canonical(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, default=str)


def _digest(value) -> str:
    return hashlib.sha256(_canonical(value).encode()).hexdigest()


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def mint_quote_token(secret: str, claims: dict) -> str:
    body = _b64(_canonical(claims).encode())
    sig = hmac.new(secret.encode(), f"mcp-quote:{body}".encode(),
                   hashlib.sha256).hexdigest()
    return f"{body}.{sig}"


def read_quote_token(secret: str, token) -> dict:
    if not isinstance(token, str) or "." not in token:
        raise ToolError("a quote token from a fresh quote is required")
    body, sig = token.rsplit(".", 1)
    expect = hmac.new(secret.encode(), f"mcp-quote:{body}".encode(),
                      hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expect):
        raise ToolError("that quote token is not valid. Quote again")
    try:
        claims = json.loads(_unb64(body))
    except Exception:
        raise ToolError("that quote token is not valid. Quote again")
    if not isinstance(claims, dict):
        raise ToolError("that quote token is not valid. Quote again")
    return claims


# -- what a quote would really charge -------------------------------------
# The shared cores stay the only pricing authority. These readers
# only name the balance cents and the spendable fact already
# present in a core quote. The house video quote is a price table,
# so the web app supplies house_video_terms, which reads the same
# lane, rail, and price helpers the create core reads.

def _valid_cents(value) -> bool:
    return (isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(float(value)) and value >= 0)


def _valid_number(value) -> bool:
    return (isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(float(value)))


def _unavailable(detail="this model is unavailable right now"):
    return {"balance_cents": 0, "spendable": False, "detail": detail}


def _blocked_terms(quote, terms):
    """A local MCP preflight refusal keeps the exact price the
    shared core named, but it can never mint a spend token."""
    if not isinstance(quote, dict) \
            or "mcp_blocked_detail" not in quote:
        return terms
    detail = quote.get("mcp_blocked_detail")
    if not isinstance(detail, str) or not detail.strip():
        return _unavailable()
    return {"balance_cents": terms["balance_cents"],
            "spendable": False, "detail": detail}


def video_terms(service, user, body, quote) -> dict:
    if not isinstance(body, dict) or not isinstance(quote, dict):
        return _unavailable()
    if "job_price_cents" in quote:
        prices = quote.get("job_price_cents")
        if not isinstance(prices, dict) or not prices or any(
                not isinstance(lane, str) or not _valid_cents(cents)
                for lane, cents in prices.items()):
            return _unavailable()
        try:
            terms = service["house_video_terms"](user, body, quote)
        except Exception:
            return _unavailable()
        if not isinstance(terms, dict) or set(terms) != {
                "balance_cents", "spendable", "detail"} \
                or not _valid_cents(terms.get("balance_cents")) \
                or not isinstance(terms.get("spendable"), bool) \
                or not isinstance(terms.get("detail"), str):
            return _unavailable()
        return _blocked_terms(quote, dict(terms))
    payment = quote.get("payment")
    debit = quote.get("balance_debit_cents")
    if not isinstance(payment, dict) or not _valid_cents(debit) \
            or not isinstance(quote.get("lane_paused"), bool) \
            or not isinstance(quote.get("ceiling_ok"), bool):
        return _unavailable()
    method = payment.get("method")
    if quote["lane_paused"] is True:
        if method != "unavailable" or set(payment) != {"method"} \
                or debit != 0 or quote["ceiling_ok"] is not False:
            return _unavailable()
        return _blocked_terms(quote, _unavailable(
            "this model is paused right now"))
    if method == "included":
        if set(payment) != {"method", "included_debit_cents",
                            "included_budget_remaining_cents"} \
                or not _valid_cents(
                    payment.get("included_debit_cents")) \
                or not _valid_cents(payment.get(
                    "included_budget_remaining_cents")):
            return _unavailable()
        cents = 0
        detail = ("the included budget covers this job, so "
                  "the balance charge is 0 cents")
        spendable = True
    elif method in ("balance", "insufficient"):
        charge = payment.get("charge_cents")
        if not _valid_cents(charge) or charge != debit or set(
                payment) != ({"method", "charge_cents"}
                             if method == "balance" else
                             {"method", "charge_cents",
                              "balance_cents"}) or (
                method == "insufficient" and not _valid_number(
                    payment.get("balance_cents"))):
            return _unavailable()
        cents = charge
        spendable = method == "balance"
        detail = ("" if spendable else
                  "the balance cannot cover this job. Top up first")
    else:
        return _unavailable()
    if quote["ceiling_ok"] is not True:
        spendable = False
        detail = ("this job would pass what the account has "
                  "paid in. Top up first")
    return _blocked_terms(quote, {
        "balance_cents": cents, "spendable": spendable,
        "detail": detail})


def image_terms(service, user, body, quote) -> dict:
    if not isinstance(body, dict) or not isinstance(quote, dict) \
            or not _valid_cents(quote.get("price_cents")) \
            or not isinstance(quote.get("ceiling_ok"), bool):
        return _unavailable("this image model is unavailable right now")
    price = quote["price_cents"]
    if "payment" in quote:
        # The built in maker, in the exact rails _image_payment
        # can name. A missing or widened rail fails closed.
        payment = quote.get("payment")
        if not isinstance(payment, dict):
            return _unavailable(
                "this image model is unavailable right now")
        method = payment.get("method")
        if method == "free":
            if set(payment) != {"method"}:
                return _unavailable(
                    "this image model is unavailable right now")
            terms = {"balance_cents": 0,
                     "spendable": quote["ceiling_ok"] is True,
                     "detail": ("this image spends one of the "
                                "account's free generations"
                                if quote["ceiling_ok"] else
                                "the free tier is paused")}
        elif method == "included":
            if set(payment) != {"method", "included_debit_cents"} \
                    or not _valid_cents(
                        payment.get("included_debit_cents")):
                return _unavailable(
                    "this image model is unavailable right now")
            terms = {"balance_cents": 0,
                     "spendable": quote["ceiling_ok"] is True,
                     "detail": ("the included budget covers this "
                                "image, so the balance charge is "
                                "0 cents" if quote["ceiling_ok"] else
                                "this image would pass what the "
                                "account has paid in. Top up first")}
        elif method in ("balance", "insufficient"):
            charge = payment.get("charge_cents")
            if not _valid_cents(charge) or charge != price or set(
                    payment) != ({"method", "charge_cents"}
                                 if method == "balance" else
                                 {"method", "charge_cents",
                                  "balance_cents"}) or (
                    method == "insufficient"
                    and not _valid_number(
                        payment.get("balance_cents"))):
                return _unavailable(
                    "this image model is unavailable right now")
            terms = {
                "balance_cents": charge,
                "spendable": (method == "balance"
                              and quote["ceiling_ok"] is True),
                "detail": ("" if method == "balance"
                           and quote["ceiling_ok"] else
                           "this image would pass what the "
                           "account has paid in. Top up first"
                           if not quote["ceiling_ok"] else
                           "the balance cannot cover this image. "
                           "Top up first")}
        else:
            return _unavailable(
                "this image model is unavailable right now")
        return _blocked_terms(quote, terms)
    # The shelf has no payment object. Both account facts must
    # be real booleans and true, apart from the owner account
    # the create core never ceiling or balance blocks.
    if not isinstance(quote.get("balance_ok"), bool) \
            or not isinstance(quote.get("paid_only"), bool):
        return _unavailable("this image model is unavailable right now")
    try:
        owner = bool(service.get("is_owner", lambda u: False)(user))
    except Exception:
        return _unavailable("this image model is unavailable right now")
    if quote["ceiling_ok"] is not True and not owner:
        return _blocked_terms(quote, {
            "balance_cents": price, "spendable": False,
            "detail": "this image would pass what the account "
                      "has paid in. Top up first"})
    if quote["balance_ok"] is not True and not owner:
        return _blocked_terms(quote, {
            "balance_cents": price, "spendable": False,
            "detail": "the balance cannot cover this image. "
                      "Top up first"})
    return _blocked_terms(quote, {
        "balance_cents": price, "spendable": True, "detail": ""})


def template_terms(quote) -> dict:
    """A text template's exact account cost, read only from the
    shared quote core. The studio charges no balance cents, so
    approval still matters: every render counts one generation,
    an unpaid account spends a free slot, and a paid account
    spends one daily template job. Anything else fails closed."""
    payment = quote.get("payment") or {}
    method = payment.get("method")
    if quote.get("balance_cents") != 0 \
            or payment.get("charge_cents") != 0 \
            or quote.get("generation_count") != 1 \
            or method not in ("free_generation",
                              "paid_daily_template"):
        return {"balance_cents": 0, "spendable": False,
                "detail": "this template is unavailable right now"}
    if quote.get("spendable") is not True:
        return {"balance_cents": 0, "spendable": False,
                "detail": str(quote.get("detail")
                              or "this template cannot run right now")}
    return {
        "balance_cents": 0, "spendable": True,
        "detail": ("the balance charge is 0 cents. This render "
                   "spends one of the account's free generations"
                   if method == "free_generation" else
                   "the balance charge is 0 cents. This render "
                   "counts one generation and one of today's "
                   "paid template jobs"),
    }


def assembly_terms(quote) -> dict:
    """Assembly's exact account cost, read only from the
    shared quote core. It finishes clips already paid for,
    so the website takes no balance cents and no generation
    count. Anything else fails closed."""
    payment = quote.get("payment") or {}
    if quote.get("balance_cents") != 0 \
            or payment.get("charge_cents") != 0 \
            or payment.get("method") != "finishing" \
            or quote.get("generation_count") != 0:
        return {"balance_cents": 0, "spendable": False,
                "detail": "assembly is unavailable right now"}
    if quote.get("spendable") is not True:
        return {"balance_cents": 0, "spendable": False,
                "detail": str(quote.get("detail")
                              or "assembly cannot run right now")}
    return {"balance_cents": 0, "spendable": True,
            "detail": ("the balance charge is 0 cents. This "
                       "finishing step counts no generation")}


def short_terms(quote) -> dict:
    """A script short's exact account cost from the shared
    quote core. No balance cents, one generation, through a
    free slot or the paid daily shorts cap. Fail closed."""
    payment = quote.get("payment") or {}
    method = payment.get("method")
    if quote.get("balance_cents") != 0 \
            or payment.get("charge_cents") != 0 \
            or quote.get("generation_count") != 1 \
            or method not in ("free_generation",
                              "paid_daily_short"):
        return {"balance_cents": 0, "spendable": False,
                "detail": "shorts are unavailable right now"}
    if quote.get("spendable") is not True:
        return {"balance_cents": 0, "spendable": False,
                "detail": str(quote.get("detail")
                              or "this short cannot run right now")}
    return {"balance_cents": 0, "spendable": True,
            "detail": ("the balance charge is 0 cents. This "
                       "short spends one of the account's free "
                       "generations"
                       if method == "free_generation" else
                       "the balance charge is 0 cents. This "
                       "short counts one generation and one of "
                       "today's paid shorts")}


def clip_terms(quote) -> dict:
    """Clip's exact account cost from the shared quote core.

    A free account spends one shared generation and no cents.
    Paid rails keep their exact hold and count no generation.
    A used up free quote arrives insufficient at 0 cents.
    Anything else fails closed.
    """
    payment = quote.get("payment") or {}
    method = payment.get("method")
    cents = payment.get("charge_cents")
    count = quote.get("generation_count")
    shaped = (
        (method == "free" and count == 1 and cents == 0)
        or (method in ("included", "balance") and count == 0)
        or (method == "insufficient"
            and ((count == 0) or (count == 1 and cents == 0))))
    if not shaped \
            or not isinstance(cents, (int, float)) \
            or isinstance(cents, bool) or cents < 0 \
            or quote.get("balance_cents") != cents \
            or (method == "included" and cents != 0):
        return {"balance_cents": 0, "spendable": False,
                "detail": "clipping is unavailable right now"}
    if quote.get("spendable") is not True:
        return {"balance_cents": cents, "spendable": False,
                "detail": str(quote.get("detail")
                              or "this clip cannot run right now")}
    return {"balance_cents": cents, "spendable": True,
            "detail": ("the balance charge is 0 cents. This job "
                       "spends one of the account's free generations"
                       if method == "free" else
                       "the included budget covers this job, so "
                       "the balance charge is 0 cents"
                       if method == "included" else "")}


def clone_terms(quote) -> dict:
    """Clone's exact account cost from the shared pure quote.

    One generation on an included or balance rail. Paused,
    text only, ceiling, balance, and account refusals arrive
    unspendable and get no token. Anything else fails closed.
    """
    payment = quote.get("payment") or {}
    method = payment.get("method")
    cents = payment.get("charge_cents")
    if method not in ("included", "balance", "insufficient",
                      "unavailable") \
            or not isinstance(cents, (int, float)) \
            or isinstance(cents, bool) or cents < 0 \
            or quote.get("balance_cents") != cents \
            or quote.get("generation_count") != 1 \
            or not quote.get("plan_hash") \
            or (method in ("included", "unavailable") and cents != 0):
        return {"balance_cents": 0, "spendable": False,
                "detail": "Clone is unavailable right now"}
    if quote.get("spendable") is not True:
        return {"balance_cents": cents, "spendable": False,
                "detail": str(quote.get("detail")
                              or "this Clone cannot run right now")}
    if method not in ("included", "balance"):
        return {"balance_cents": 0, "spendable": False,
                "detail": "Clone is unavailable right now"}
    return {"balance_cents": cents, "spendable": True,
            "detail": ("the included budget covers this job, so "
                       "the balance charge is 0 cents"
                       if method == "included" else "")}


def character_terms(quote) -> dict:
    """Saving owned portraits costs no cents and no generation.
    The portraits were charged as normal image jobs. Fail closed."""
    payment = quote.get("payment") or {}
    if quote.get("balance_cents") != 0 \
            or payment.get("charge_cents") != 0 \
            or payment.get("method") != "saved_character" \
            or quote.get("generation_count") != 0:
        return {"balance_cents": 0, "spendable": False,
                "detail": "characters are unavailable right now"}
    if quote.get("spendable") is not True:
        return {"balance_cents": 0, "spendable": False,
                "detail": str(quote.get("detail")
                              or "this character cannot save right now")}
    return {"balance_cents": 0, "spendable": True,
            "detail": ("the balance charge is 0 cents. Saving "
                       "this character counts no generation")}

# -- agent workflows --------------------------------------------------------
# Real one job plans on real lanes. A plan is deterministic from
# its inputs, quoted through the shared core, and executed only
# through the same approval path as a plain create. The default
# lanes are named here and every field can be overridden; the
# quote refuses plainly if a lane is paused or a shape is wrong,
# so a plan can never promise output the platform will not make.

WORKFLOWS = {
    "ad": {
        "label": "Product ad video",
        "kind": "video",
        "about": "One short ad video for a product or offer, "
                 "built around a hook, the product in use, and "
                 "a closing shot.",
    },
    "ugc": {
        "label": "UGC style video",
        "kind": "video",
        "about": "One phone shot style creator video with a "
                 "person speaking to camera about a product.",
    },
    "product_shot": {
        "label": "Product shot image",
        "kind": "image",
        "about": "One clean studio product image for a store "
                 "page or an ad.",
    },
    "social": {
        "label": "Social post video or image",
        "kind": "either",
        "about": "One vertical social video, or one social "
                 "image when format is image.",
    },
}

_WORKFLOW_PROMPTS = {
    "ad": (
        "A polished short product ad. {subject}. Open on a "
        "striking close hook, show the product in real use with "
        "natural light and confident camera movement, and end "
        "on a clean hero shot of the product. No text, no logos "
        "drawn by the model, no watermarks.{extra}"),
    "ugc": (
        "A vertical phone video shot by a real creator at home. "
        "A friendly person holds the product and speaks to the "
        "camera like a genuine recommendation. {subject}. "
        "Natural window light, slight handheld movement, honest "
        "everyday setting, no studio gloss.{extra}"),
    "product_shot": (
        "A clean studio product photograph. {subject}. Soft "
        "even lighting, sharp detail, true color, simple "
        "background that keeps every edge of the product "
        "clear. No text, no watermarks, no extra products."
        "{extra}"),
    "social_video": (
        "A vertical social video made to stop the scroll in the "
        "first second. {subject}. Bold opening frame, clear "
        "subject the whole way through, satisfying ending that "
        "loops well. No drawn text and no watermarks.{extra}"),
    "social_image": (
        "A vertical social image made to stop the scroll. "
        "{subject}. One clear subject, strong light, clean "
        "composition with room at the top for a caption added "
        "later. No drawn text and no watermarks.{extra}"),
}


def workflow_request(args: dict):
    """(kind, request) for one workflow plan, deterministic from
    the inputs so the execute call rebuilds the exact request
    the quote token binds."""
    name = str(args.get("workflow") or "")
    if name not in WORKFLOWS:
        raise InvalidParams(
            "workflow must be one of " + ", ".join(sorted(WORKFLOWS)))
    subject = str(args.get("subject") or "").strip()
    if not subject or len(subject) > 600:
        raise InvalidParams(
            "subject is required, up to 600 characters")
    details = str(args.get("details") or "").strip()
    if len(details) > 600:
        raise InvalidParams("details must be 600 characters or fewer")
    extra = f" {details}" if details else ""
    fmt = str(args.get("format") or "").strip().lower()
    if name == "social":
        if fmt not in ("", "video", "image"):
            raise InvalidParams("format must be video or image")
        kind = fmt or "video"
        prompt = _WORKFLOW_PROMPTS[f"social_{kind}"].format(
            subject=subject, extra=extra)
    else:
        kind = WORKFLOWS[name]["kind"]
        if fmt and fmt != kind:
            raise InvalidParams(f"the {name} workflow makes a {kind}")
        prompt = _WORKFLOW_PROMPTS[name].format(
            subject=subject, extra=extra)
    overrides = args.get("request") or {}
    if not isinstance(overrides, dict):
        raise InvalidParams("request must be an object")
    if kind == "video":
        request = {
            "model": "seedance",
            "prompt": prompt,
            "duration_seconds": 5,
            "resolution": "720p",
            "aspect_ratio": "16:9" if name == "ad" else "9:16",
        }
    else:
        request = {
            "prompt": prompt,
            "image_model": "nano_banana_2",
            "image_size": "1K",
            "aspect_ratio": "1:1" if name == "product_shot" else "9:16",
        }
    request.update(copy.deepcopy(overrides))
    return name, kind, request


# -- deterministic agent planning -------------------------------------------
# Original Moonfactory code (2026-12-16). Provenance and the
# licenses of the outside projects Jack flagged as inspiration
# live in docs/agent-workflows-provenance.md. No outside code,
# prompt, asset, template, or text is used here, and no customer
# code ever runs: these builders turn words the account supplied
# into structured plans, specs, and ordinary job requests.
#
# The honest limits are part of the shape. Planning runs no
# model, reads no video or image, and fetches no address, so it
# costs no compute or tokens and charges nothing. It cannot
# understand a brief, judge a reference, or invent facts the
# inputs do not carry, and every result says which method built
# it. Money only enters through the shared quote cores, one
# ordinary job at a time. There is deliberately no multi scene
# execute: the cores have no all or nothing hold, shared refund,
# or plan record, so a batch could charge for scene one and
# refuse scene two with nothing to roll back. Each scene carries
# its own signed quote token for the existing create tool, with
# its own approval, ceiling, and idempotency key.

MAX_PLAN_SCENES = 8
MAX_REFERENCE_SHOTS = 12

_ROLE_DIRECTION = {
    "complete": "Show the whole idea in one clear continuous shot.",
    "hook": "Open on the clearest visual moment in this beat.",
    "setup": "Establish the subject and the place in this beat.",
    "develop": "Show the action in this beat moving forward.",
    "payoff": "Show the result this beat leads to.",
    "close": "End on a clean settled shot of the subject.",
}

_ROLE_CAMERA = {
    "complete": "one steady shot with a slow push in",
    "hook": "close framing, subject clear in the first second",
    "setup": "wider framing that shows subject and place",
    "develop": "medium framing that follows the action",
    "payoff": "medium close framing on the result",
    "close": "still hero framing with room around the subject",
}

# Text templates that really exist in the studio picker. A free
# spec stays text only. Quote and render also take the real upload
# templates, but only by an owned upload id the web app already
# validated. MCP never takes file bytes, local paths, or file URLs.
# The catalog and field cleaning come from the web app, so names,
# lengths, and limits can never drift from the templates.
EXPLAINER_TEMPLATES = (
    "explainer", "explainer_pop", "explainer_energy", "diagram",
    "chart", "bars3d", "story", "kinetic", "title", "promo",
    "stat", "laptopreveal", "sting", "intro", "outro",
    "turntable3d", "globe3d", "citypin3d", "house3d",
    "logodraw", "particles", "vectorscene", "stickman",
)
UPLOAD_TEMPLATES = ("captions", "presenter", "showcase3d")
TEMPLATE_TEMPLATES = EXPLAINER_TEMPLATES + UPLOAD_TEMPLATES
UPLOAD_REQUIRED_TEMPLATES = UPLOAD_TEMPLATES
UPLOAD_CAPABLE_TEMPLATES = UPLOAD_TEMPLATES + ("laptopreveal",)


def _text_arg(args, field, limit, required=False):
    value = args.get(field)
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise InvalidParams(f"{field} must be text")
    value = value.strip()
    if required and not value:
        raise InvalidParams(f"{field} is required")
    if len(value) > limit:
        raise InvalidParams(
            f"{field} must be {limit} characters or fewer")
    return value


def _bool_arg(args, field, default):
    value = args.get(field, default)
    if not isinstance(value, bool):
        raise InvalidParams(f"{field} must be true or false")
    return value


def _number_arg(args, field, low, high):
    value = args.get(field)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) \
            or not low <= float(value) <= high:
        raise InvalidParams(f"{field} must be a number from "
                            f"{low} to {high}")
    return float(value)


def _text_list(args, field, most, limit):
    value = args.get(field)
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > most:
        raise InvalidParams(
            f"{field} must be a list of at most {most} items")
    out = []
    for item in value:
        if not isinstance(item, str) or not item.strip() \
                or len(item.strip()) > limit:
            raise InvalidParams(
                f"each {field} item must be text of at most "
                f"{limit} characters")
        out.append(item.strip())
    return out


def _aspect_arg(args, default):
    value = str(args.get("aspect_ratio") or default)
    if value not in ("16:9", "9:16", "1:1"):
        raise InvalidParams("aspect_ratio must be 16:9, 9:16, or 1:1")
    return value


def _overrides(args):
    value = args.get("request") or {}
    if not isinstance(value, dict):
        raise InvalidParams("request must be an object")
    if "prompt" in value:
        raise InvalidParams(
            "request overrides cannot carry prompt. Each planned "
            "shot keeps its own prompt")
    if any(key == "url" or key.endswith(("_url", "_urls"))
           for key in value):
        raise InvalidParams(
            "planning takes no addresses. Quote a reference job "
            "directly with quote_video or quote_image instead")
    return copy.deepcopy(value)


def _planned_request(kind, prompt, aspect, overrides):
    """The same real defaults the one job workflows use, so a
    planned shot is an ordinary job the shared quote core can
    price or refuse. Overrides may pick another lane or shape."""
    if kind == "video":
        request = {"model": "seedance", "prompt": prompt,
                   "duration_seconds": 5, "resolution": "720p",
                   "aspect_ratio": aspect}
    else:
        request = {"prompt": prompt, "image_model": "nano_banana_2",
                   "image_size": "1K", "aspect_ratio": aspect}
    request.update(copy.deepcopy(overrides))
    request["prompt"] = prompt
    return request


def _roles(count):
    if count == 1:
        return ["complete"]
    if count == 2:
        return ["hook", "close"]
    if count == 3:
        return ["hook", "develop", "close"]
    if count == 4:
        return ["hook", "setup", "develop", "close"]
    return (["hook", "setup"] + ["develop"] * (count - 4)
            + ["payoff", "close"])


def _sentences(text):
    return [part.strip() for part in
            re.split(r"(?<=[.!?])\s+|\n+", text) if part.strip()]


def _chunk(items, count):
    """Contiguous chunks as even as the counts allow, in order.
    Nothing is reordered, dropped, or repeated."""
    out, start = [], 0
    for index in range(count):
        size = (len(items) - start) // (count - index)
        if (len(items) - start) % (count - index):
            size += 1
        out.append(items[start:start + size])
        start += size
    return out


def _checkpoints(quote_state, assembly=True):
    points = [
        {"id": "plan_review", "state": "awaiting_user_review",
         "detail": "Show every scene and prompt. Plan again if "
                   "anything is wrong."},
        {"id": "quotes", "state": quote_state,
         "detail": "Quotes charge nothing. Blocked jobs have no "
                   "token or price."},
        {"id": "spend_approval", "state": "required_before_each_job",
         "detail": "The user approves the exact cents of each job. "
                   "No checkpoint here approves spend by itself."},
        {"id": "execution", "state": "not_started",
         "detail": "Create one approved job at a time. Use its "
                   "token, ceiling, and idempotency key. Requote "
                   "refusals."},
        {"id": "output_review", "state": "after_each_job",
         "detail": "Read each finished job before spending on the "
                   "next one."},
    ]
    if assembly:
        points.append({
            "id": "assembly", "state": "not_included",
            "detail": "Planned clips are separate jobs. Once "
                      "they finish, quote_assembly can put your "
                      "own clips together in order."})
    return points


# -- the server -------------------------------------------------------------

_USER_LOCKS = {}
_USER_LOCKS_GUARD = threading.Lock()


def _user_lock(user_id):
    with _USER_LOCKS_GUARD:
        return _USER_LOCKS.setdefault(str(user_id), threading.Lock())


def _core_call(fn, *args, **kwargs):
    """Run one shared core. Its HTTP shaped refusals (status_code
    plus detail, duck typed so this module needs no web
    framework) become tool errors with the same plain words the
    website and the customer API answer."""
    try:
        return fn(*args, **kwargs)
    except ToolError:
        raise
    except Exception as exc:
        detail = getattr(exc, "detail", None)
        status = getattr(exc, "status_code", None)
        if detail is not None and status is not None:
            raise ToolError(detail, status=status)
        raise


def _create_checks(fn, user, kind, request):
    """Run the app's pre-create checks, handing them the exact
    quoted request when the callback accepts one, so a request
    that can only refuse (a missing source, a full shelf, a
    closed gate) refuses here, before any quote or idempotency
    record exists. Older two argument callbacks keep working:
    the shape is read from the signature, never guessed by
    catching a TypeError the checks themselves might raise.
    The request rides as a copy, so checking it can never move
    the request the create core later runs."""
    try:
        params = list(inspect.signature(fn).parameters.values())
    except (TypeError, ValueError):
        params = []
    kinds = inspect.Parameter
    positional = [p for p in params if p.kind in (
        kinds.POSITIONAL_ONLY, kinds.POSITIONAL_OR_KEYWORD)]
    if len(positional) >= 3 or any(
            p.kind is kinds.VAR_POSITIONAL for p in params):
        return _core_call(fn, user, kind, copy.deepcopy(request))
    if any(p.name == "request" and p.kind is kinds.KEYWORD_ONLY
           for p in params) or any(
            p.kind is kinds.VAR_KEYWORD for p in params):
        return _core_call(fn, user, kind,
                          request=copy.deepcopy(request))
    return _core_call(fn, user, kind)


class MoonfactoryMCP:
    def __init__(self, service: dict, secret, store, base_url: str,
                 now=None, auth_kind="api_key"):
        self.service = service
        self._secret = secret if callable(secret) else (lambda: secret)
        self.store = store
        self.base_url = (base_url or "").rstrip("/")
        self.now = now or time.time
        self.auth_kind = auth_kind

    # -- quoting and approval --

    def _quote(self, user, kind, request):
        if not isinstance(request, dict) or not request:
            raise InvalidParams("request must be a non empty object")
        body = copy.deepcopy(request)
        if kind == "video":
            quote = _core_call(self.service["quote_video"], user, body)
            terms = video_terms(self.service, user, request, quote)
        elif kind == "image":
            quote = _core_call(self.service["quote_image"], user, body)
            terms = image_terms(self.service, user, request, quote)
        elif kind == "template":
            core = self.service.get("quote_template")
            if not core:
                raise ToolError("template quotes are unavailable "
                                "right now", status=503)
            quote = _core_call(core, user, body)
            terms = template_terms(quote)
        elif kind == "assembly":
            core = self.service.get("quote_assembly")
            if not core:
                raise ToolError("assembly quotes are unavailable "
                                "right now", status=503)
            quote = _core_call(core, user, body)
            terms = assembly_terms(quote)
        elif kind == "short":
            core = self.service.get("quote_short")
            if not core:
                raise ToolError("short quotes are unavailable "
                                "right now", status=503)
            quote = _core_call(core, user, body)
            terms = short_terms(quote)
        elif kind == "clip":
            core = self.service.get("quote_clip")
            if not core:
                raise ToolError("clip quotes are unavailable "
                                "right now", status=503)
            quote = _core_call(core, user, body)
            terms = clip_terms(quote)
        elif kind == "clone":
            core = self.service.get("quote_clone")
            if not core:
                raise ToolError("Clone quotes are unavailable "
                                "right now", status=503)
            quote = _core_call(core, user, body)
            terms = clone_terms(quote)
        elif kind == "character":
            core = self.service.get("quote_character")
            if not core:
                raise ToolError("character quotes are unavailable "
                                "right now", status=503)
            quote = _core_call(core, user, body)
            terms = character_terms(quote)
        else:
            raise InvalidParams(f"unknown job kind: {kind}")
        return quote, terms

    def _quoted(self, user, token_kind, kind, request, extra=None):
        quote, terms = self._quote(user, kind, request)
        out = {
            "kind": kind,
            "request": request,
            "quote": quote,
            "balance_cents": terms["balance_cents"],
            "spendable": bool(terms["spendable"]),
            "charges_nothing": True,
        }
        if terms.get("detail"):
            out["note"] = terms["detail"]
        if extra:
            out.update(extra)
        if terms["spendable"]:
            expires = int(self.now()) + QUOTE_TOKEN_TTL_SECONDS
            out["quote_token"] = mint_quote_token(self._secret(), {
                "v": 1, "uid": user["id"], "token_kind": token_kind,
                "kind": kind, "request": _digest(request),
                "quote": _digest(quote),
                "cents": terms["balance_cents"], "exp": expires,
                "jti": secrets.token_hex(16),
                **({"plan": _digest(extra["plan_inputs"])}
                   if extra and "plan_inputs" in extra else {}),
            })
            out["quote_expires_at"] = expires
            out["next_step"] = (
                "Show 0 cents and one generation. After clear "
                "approval, create with this token, confirm_spend "
                "true, max_cents, and a fresh idempotency key."
                if kind in ("template", "short")
                or (kind == "clip"
                    and quote.get("generation_count") == 1) else
                "Show 0 cents and no generation count. After "
                "clear approval, create with this token, "
                "confirm_spend true, max_cents, and a fresh "
                "idempotency key."
                if kind in ("assembly", "character") else
                "Show the exact cents. After clear approval, "
                "create with this token, confirm_spend true, "
                "max_cents, and a fresh idempotency key.")
        return out


    def _existing_attempt(self, store_key, fingerprint):
        record = self.store.get(store_key)
        if not record or float(record.get("expires") or 0) <= self.now():
            return None
        if record.get("fingerprint") != fingerprint:
            raise ToolError(
                "that idempotency key was already used for "
                "a different request", status=409)
        if record.get("status") == "done":
            return {**record["result"], "idempotent_replay": True}
        if record.get("status") == "failed":
            raise ToolError(
                "that attempt failed. "
                + str(record.get("error") or "unknown")
                + ". Quote again. Use a fresh idempotency key",
                status=409)
        if record.get("status") == "unknown":
            raise ToolError(
                "that attempt ended unknown and may hold a "
                "charge. Read your jobs first", status=409)
        raise ToolError(
            "that attempt may still be running. Read your "
            "jobs first", status=409)

    def _approved_create(self, user, args, token_kind, kind, request,
                         plan_inputs=None):
        if args.get("confirm_spend") is not True:
            raise ToolError(
                "confirm_spend must be true, and only after the "
                "user approved the exact quoted cents")
        max_cents = args.get("max_cents")
        if isinstance(max_cents, bool) \
                or not isinstance(max_cents, (int, float)) \
                or not math.isfinite(float(max_cents)) \
                or max_cents < 0:
            raise ToolError(
                "max_cents is required. Name the approved "
                "cents ceiling")
        key = args.get("idempotency_key")
        if not isinstance(key, str) or not 8 <= len(key) <= 128:
            raise ToolError(
                "idempotency_key is required, 8 to 128 characters")
        fingerprint = _digest({"token_kind": token_kind, "kind": kind,
                               "request": request})
        store_key = ("mcpidem:" + str(user["id"]) + ":"
                     + hashlib.sha256(key.encode()).hexdigest())
        # A finished attempt replays even after its quote token
        # expires: the replay creates and charges nothing.
        existing = self._existing_attempt(store_key, fingerprint)
        if existing is not None:
            return existing
        claims = read_quote_token(self._secret(),
                                  args.get("quote_token"))
        jti = claims.get("jti")
        if not isinstance(jti, str) or not 16 <= len(jti) <= 128:
            # Tokens minted before single use quotes carry no
            # id to claim, so they can never be spent safely.
            raise ToolError(
                "that quote token is not valid. Quote again")
        quote_key = ("mcpquote:" + str(user["id"]) + ":"
                     + hashlib.sha256(jti.encode()).hexdigest())
        if claims.get("uid") != user["id"]:
            raise ToolError(
                "that quote belongs to another account. Quote again")
        if claims.get("token_kind") != token_kind \
                or claims.get("kind") != kind:
            raise ToolError(
                "that quote is for a different kind of job. "
                "Quote again")
        if float(claims.get("exp") or 0) < self.now():
            raise ToolError("that quote expired. Quote again")
        if claims.get("request") != _digest(request):
            raise ToolError(
                "the request changed after the quote. Quote the "
                "exact request you will create")
        if plan_inputs is not None \
                and claims.get("plan") != _digest(plan_inputs):
            raise ToolError(
                "the plan changed after the quote. Plan again")
        if float(max_cents) < float(claims.get("cents") or 0):
            raise ToolError(
                f"the quote is {claims.get('cents')} balance "
                f"cents, above the approved ceiling of "
                f"{max_cents}. Nothing was created")

        # The web app supplies its own account lock, so a web,
        # customer API, and agent create for one account all
        # serialize on the one lock. The module lock is only
        # the standalone fallback.
        lock = self.service.get("user_lock") or _user_lock
        with lock(user["id"]):
            existing = self._existing_attempt(store_key, fingerprint)
            if existing is not None:
                return existing
            claimed = self.store.get(quote_key)
            if claimed and float(claimed.get("expires") or 0) \
                    > self.now() \
                    and claimed.get("attempt") != store_key:
                raise ToolError(
                    "that quote was already used. Nothing was "
                    "created. Quote again", status=409)
            if self.service.get("reload_user"):
                # The snapshot taken at sign in can predate a
                # create that just spent under this same lock.
                # Requote, checks, and create all read the
                # committed account.
                fresh = self.service["reload_user"](user["id"])
                if not fresh:
                    raise ToolError(
                        "that account is unavailable right now",
                        status=503)
                user = fresh
            # The price is read again at the last moment, under
            # the account lock: a moved price, rail, or balance
            # fact refuses instead of charging past the approval.
            quote, terms = self._quote(user, kind, request)
            blocked = (quote.get("mcp_blocked_detail")
                       if isinstance(quote, dict) else None)
            if isinstance(blocked, str) and blocked.strip():
                # State moved into a local refusal between the
                # quote and this create. Name that refusal, and
                # write neither record below.
                raise ToolError(
                    "nothing was created. " + blocked, status=409)
            if _digest(quote) != claims.get("quote") \
                    or not terms["spendable"] \
                    or float(terms["balance_cents"]) != float(
                        claims.get("cents") or 0):
                raise ToolError(
                    "the quote moved. Nothing was created. "
                    "Quote again", status=409)
            if self.service.get("create_checks"):
                # Still before either record below exists: a
                # refusal here (a transient gate, a request
                # that cannot run) writes no mcpquote or
                # mcpidem record, so the same quote and key can
                # succeed once the refusal clears. Nothing is
                # released later instead, because once the
                # create core starts it may already hold a
                # charge.
                _create_checks(self.service["create_checks"],
                               user, kind, request)
            # One quote, one attempt: the quote id is claimed
            # for this exact idempotency record before the
            # create core runs, so the same approved quote
            # under a different key can never create again.
            # The same key replays or reports its own attempt.
            self.store[quote_key] = {
                "attempt": store_key, "created_at": self.now(),
                "expires": self.now() + IDEMPOTENCY_TTL_SECONDS,
            }
            self.store[store_key] = {
                "fingerprint": fingerprint, "status": "running",
                "created_at": self.now(),
                "expires": self.now() + IDEMPOTENCY_TTL_SECONDS,
            }
            try:
                create = self.service.get(f"create_{kind}")
                if not create:
                    raise ToolError(f"{kind} jobs are unavailable "
                                    "right now", status=503)
                job = _core_call(create, user, copy.deepcopy(request))
                result = {
                    ("character" if kind == "character" else "job"):
                        job if kind == "character"
                        else self._job_view(job),
                    "quoted_balance_cents": claims.get("cents"),
                    "idempotency_key": key,
                }
            except ToolError as exc:
                self.store[store_key] = {
                    "fingerprint": fingerprint, "status": "failed",
                    "error": exc.detail, "created_at": self.now(),
                    "expires": self.now() + IDEMPOTENCY_TTL_SECONDS,
                }
                raise
            except Exception as exc:
                # The core may already hold a charge, so the
                # attempt is named unknown, never left running
                # and never retried for the account.
                self.store[store_key] = {
                    "fingerprint": fingerprint, "status": "unknown",
                    "error": type(exc).__name__,
                    "created_at": self.now(),
                    "unknown_at": self.now(),
                    "expires": self.now() + IDEMPOTENCY_TTL_SECONDS,
                }
                raise
            self.store[store_key] = {
                "fingerprint": fingerprint, "status": "done",
                "result": result, "created_at": self.now(),
                "expires": self.now() + IDEMPOTENCY_TTL_SECONDS,
            }
            return result

    def _job_view(self, job):
        if not isinstance(job, dict):
            return job
        view = dict(job)
        job_id = view.get("id") or view.get("job_id")
        if job_id and self.auth_kind == "oauth":
            # The OAuth token is bound to /mcp. It must never be
            # presented as a customer API credential.
            view["library_url"] = self.base_url + "/library"
            view["file_url_note"] = (
                "Open the finished job in your Moonfactory library.")
        elif job_id:
            view["file_url"] = (
                f"{self.base_url}/api/v1/jobs/{job_id}/file")
            view["file_url_note"] = (
                "Download with the same API key. The address "
                "alone opens nothing.")
            if view.get("has_gif"):
                view["gif_url"] = (
                    f"{self.base_url}/api/v1/jobs/{job_id}/gif")
        return view

    # -- deterministic planning tools --
    # Returned, never stored: the server is stateless and a plan
    # carries the account's own words, so the decision log rides
    # in the answer instead of becoming a record nobody asked
    # Moonfactory to keep. The signed quote tokens are the only
    # state a later create needs.

    def _decision(self, decision, reason):
        return {"at": int(self.now()), "decision": decision,
                "reason": reason}

    def _quote_jobs(self, user, items, kind, wanted):
        """Quote each planned job through the shared core and
        name the total only when every job is spendable. Quotes
        are read one by one against the account as it stands
        now. They reserve nothing, so the total is the sum of
        exact quotes, never a promise that later jobs still
        quote the same after earlier ones spend."""
        if not wanted:
            return ({"quoted": False, "total_balance_cents": None,
                     "detail": "no quote was asked for, so no "
                               "price is claimed"},
                    "not_requested")
        blocked = []
        for item in items:
            try:
                job = self._quoted(user, kind, kind, item["request"])
            except ToolError as exc:
                item["job"] = {"spendable": False, "unquotable": True,
                               "balance_cents": None,
                               "detail": exc.detail,
                               "charges_nothing": True}
                blocked.append(item.get("index"))
                continue
            job["price_usable"] = bool(job["spendable"])
            item["job"] = job
            if not job["spendable"]:
                blocked.append(item.get("index"))
        if blocked or not items:
            return ({"quoted": True, "total_balance_cents": None,
                     "blocked_indexes": blocked,
                     "detail": "at least one job is blocked or "
                               "unquotable, so there is no honest "
                               "total"},
                    "blocked")
        total = sum(float(item["job"]["balance_cents"])
                    for item in items)
        if total == int(total):
            total = int(total)
        cost = {"quoted": True, "total_balance_cents": total,
                "jobs": len(items),
                "detail": "Sum of exact quotes. Nothing is "
                          "reserved. Creates quote again and refuse "
                          "if terms moved."}
        owner = bool(self.service.get("is_owner",
                                      lambda u: False)(user))
        balance = None
        try:
            view = _core_call(self.service["balance"], user)
            if isinstance(view, dict) and isinstance(
                    view.get("balance_cents"), (int, float)):
                balance = view["balance_cents"]
        except Exception:
            balance = None
        cost["balance_cents_now"] = balance
        cost["balance_covers_total"] = (
            None if owner or balance is None
            else float(balance) >= float(total))
        if cost["balance_covers_total"] is False:
            cost["detail"] += (". The balance right now does not "
                               "cover the whole total")
        return cost, "ready"

    def _plan_scenes(self, user, args):
        brief = _text_arg(args, "brief", 2000, required=True)
        beats = _text_list(args, "beats", MAX_PLAN_SCENES, 600)
        audience = _text_arg(args, "audience", 200)
        style = _text_arg(args, "style", 300)
        cta = _text_arg(args, "call_to_action", 200)
        aspect = _aspect_arg(args, "9:16")
        overrides = _overrides(args)
        count = args.get("scene_count")
        if count is not None and (isinstance(count, bool)
                                  or not isinstance(count, int)
                                  or not 1 <= count <= MAX_PLAN_SCENES):
            raise InvalidParams(
                f"scene_count must be 1 to {MAX_PLAN_SCENES}")
        log = []
        if beats:
            if count is not None and count != len(beats):
                raise InvalidParams(
                    "scene_count does not match the beats given")
            texts, method = beats, "beats the user supplied, in order"
        else:
            sentences = _sentences(brief)
            count = count or min(4, max(1, len(sentences)))
            if count <= len(sentences):
                texts = [" ".join(chunk)
                         for chunk in _chunk(sentences, count)]
                method = ("deterministic sentence split of the "
                          "brief, in order, nothing reworded")
            else:
                texts = [brief] * count
                method = ("structural template over the whole "
                          "brief, because more scenes were asked "
                          "for than the brief has sentences")
                log.append(self._decision(
                    "no new facts were invented for the extra scenes",
                    "planning runs no model and cannot understand "
                    "or extend the brief. Supply beats for exact "
                    "scene words"))
        scenes = []
        for index, (role, text) in enumerate(
                zip(_roles(len(texts)), texts), start=1):
            last = index == len(texts)
            prompt = f"{_ROLE_DIRECTION[role]} {text}"
            if style:
                prompt += f" Look and mood: {style}."
            if audience:
                prompt += f" Made for: {audience}."
            prompt += (" Keep the same subject, place, light, and "
                       "colors across the whole set. No drawn "
                       "text, logos, or watermarks.")
            if last and cta:
                prompt += (" Leave clean space at the end for a "
                           "closing line added later.")
            request = _planned_request("video", prompt, aspect,
                                       overrides)
            scene = {"index": index, "role": role,
                     "source_text": text,
                     "camera": _ROLE_CAMERA[role],
                     "duration_seconds": request.get(
                         "duration_seconds"),
                     "prompt": prompt, "request": request}
            if last and cta:
                scene["call_to_action"] = cta
                scene["call_to_action_note"] = (
                    "words for the user to add later. The model is "
                    "not asked to draw them")
            scenes.append(scene)
        cost, quote_state = self._quote_jobs(
            user, scenes, "video",
            _bool_arg(args, "quote_scenes", True))
        log += [
            self._decision("planned with " + method,
                           "free deterministic planning. No model "
                           "read the brief"),
            self._decision("one job per scene, created one at a time",
                           "the shared cores have no all or nothing "
                           "hold or shared refund for a batch"),
            self._decision("cost state: " + quote_state,
                           cost["detail"]),
        ]
        return {"plan_state": "awaiting_approval",
                "method": method, "charges_nothing": True,
                "scenes": scenes,
                "shot_list": [{"index": s["index"], "role": s["role"],
                               "camera": s["camera"],
                               "duration_seconds":
                                   s["duration_seconds"],
                               "prompt": s["prompt"]}
                              for s in scenes],
                "cost": cost,
                "checkpoints": _checkpoints(quote_state),
                "decision_log": log,
                "create_tool": "create_video",
                "limits": "No model read the brief. Audio and "
                          "editing are not planned. Clips are not "
                          "stitched and can drift."}

    def _breakdown_reference(self, user, args):
        if any(args.get(key) for key in
               ("url", "source_url", "video_url", "link")):
            raise InvalidParams(
                "this tool takes no address and fetches nothing. "
                "Supply shot words, or use Clone in the studio")
        title = _text_arg(args, "title", 200)
        aspect = _aspect_arg(args, "9:16")
        duration = _number_arg(args, "duration_seconds", 0, 3600)
        remake_subject = _text_arg(args, "remake_subject", 400)
        overrides = _overrides(args)
        source = None
        job_id = _text_arg(args, "source_job_id", 128)
        if job_id:
            job = _core_call(self.service["get_job"], user, job_id)
            source = {field: job.get(field) for field in (
                "id", "status", "kind", "model", "duration_seconds",
                "aspect_ratio", "resolution", "user_prompt",
                "prompt") if isinstance(job, dict)
                and job.get(field) is not None}
            if duration is None and isinstance(
                    source.get("duration_seconds"), (int, float)):
                duration = float(source["duration_seconds"])
            if not args.get("aspect_ratio") and source.get(
                    "aspect_ratio") in ("16:9", "9:16", "1:1"):
                aspect = source["aspect_ratio"]
        raw_shots = args.get("shots") or []
        if not isinstance(raw_shots, list) \
                or len(raw_shots) > MAX_REFERENCE_SHOTS:
            raise InvalidParams(
                f"shots must be a list of at most "
                f"{MAX_REFERENCE_SHOTS} items")
        shots, notes = [], []
        for index, raw in enumerate(raw_shots, start=1):
            if not isinstance(raw, dict):
                raise InvalidParams("each shot must be an object")
            if any(raw.get(key) for key in
                   ("url", "source_url", "video_url", "link")):
                raise InvalidParams(
                    "shots take words, never an address")
            shot = {"index": index,
                    "description": _text_arg(
                        raw, "description", 600, required=True)}
            for field in ("camera", "audio", "on_screen_text",
                          "frames"):
                value = _text_arg(raw, field, 300)
                if value:
                    shot[field] = value
            start = _number_arg(raw, "start_seconds", 0, 3600)
            end = _number_arg(raw, "end_seconds", 0, 3600)
            if start is not None and end is not None and end <= start:
                raise InvalidParams(
                    f"shot {index} ends before it starts")
            if start is not None:
                shot["start_seconds"] = start
            if end is not None:
                shot["end_seconds"] = end
            if start is not None and end is not None:
                shot["duration_seconds"] = round(end - start, 3)
            shots.append(shot)
        timed = [s for s in shots if "start_seconds" in s
                 and "end_seconds" in s]
        for first, second in zip(timed, timed[1:]):
            if second["start_seconds"] < first["end_seconds"]:
                notes.append(f"shots {first['index']} and "
                             f"{second['index']} overlap in the "
                             "times given")
            elif second["start_seconds"] > first["end_seconds"]:
                notes.append(f"a gap sits between shots "
                             f"{first['index']} and {second['index']} "
                             "in the times given")
        if duration and timed and max(
                s["end_seconds"] for s in timed) > duration:
            notes.append("a shot ends after the duration given")
        out = {"charges_nothing": True,
               "analysis": "none. No video was watched or fetched. "
                           "Only supplied words and metadata"
                           + (" and its own job record" if source
                              else ""),
               "title": title or None,
               "duration_seconds": duration,
               "aspect_ratio": aspect,
               "source_job": source, "shots": shots,
               "timing_notes": notes,
               "studio_clone_note": "Studio Clone uses a real "
                                    "source behind paid gates. "
                                    "This tool does not."}
        if not shots:
            out.update({
                "plan_state": "awaiting_shot_descriptions",
                "manual_breakdown_template": {
                    "shots": [{"description": "",
                               "start_seconds": None,
                               "end_seconds": None, "camera": "",
                               "audio": "", "on_screen_text": "",
                               "frames": ""}],
                    "how": "Watch the reference yourself and write "
                           "one shot per cut. Describe only what "
                           "you can see and hear, then call this "
                           "tool again with the shots."},
                "remake": None,
                "checkpoints": _checkpoints("not_requested"),
                "decision_log": [self._decision(
                    "returned a blank template instead of a "
                    "breakdown",
                    "no shot words were supplied and no video "
                    "can be read here")]})
            return out
        if not remake_subject:
            out.update({
                "plan_state": "breakdown_ready", "remake": None,
                "checkpoints": _checkpoints("not_requested"),
                "decision_log": [self._decision(
                    "breakdown only",
                    "no remake subject was given, so no job was "
                    "planned or quoted")]})
            return out
        scenes = []
        for shot in shots:
            prompt = (
                f"An original shot featuring {remake_subject}. "
                "Borrow only the general structure and pacing of "
                "this beat the user described: "
                f"{shot['description']} New subject, new place, "
                "new words. Do not copy identifiable people, "
                "characters, logos, dialogue, music, or on screen "
                "text from any reference.")
            if shot.get("camera"):
                prompt += f" Camera: {shot['camera']}."
            request = _planned_request("video", prompt, aspect,
                                       overrides)
            scenes.append({"index": shot["index"],
                           "reference_shot": shot["index"],
                           "reference_duration_seconds":
                               shot.get("duration_seconds"),
                           "duration_seconds": request.get(
                               "duration_seconds"),
                           "prompt": prompt, "request": request})
        cost, quote_state = self._quote_jobs(
            user, scenes, "video",
            _bool_arg(args, "quote_remake", True))
        out.update({
            "plan_state": "awaiting_approval",
            "remake": {"subject": remake_subject, "scenes": scenes,
                       "cost": cost, "create_tool": "create_video",
                       "duration_note": "Each job uses its request "
                                        "length, unless overrides "
                                        "and the lane allow another."},
            "checkpoints": _checkpoints(quote_state),
            "decision_log": [
                self._decision("original remake, structure only",
                               "the prompts refuse the reference's "
                               "people, logos, dialogue, music, "
                               "and text"),
                self._decision("one job per shot, created one at "
                               "a time",
                               "no batch hold or shared refund "
                               "exists in the shared cores"),
                self._decision("cost state: " + quote_state,
                               cost["detail"])]})
        return out

    def _clean_template(self, args, allow_upload=False):
        template_id = _text_arg(args, "template", 64, required=True)
        allowed = (TEMPLATE_TEMPLATES if allow_upload
                   else EXPLAINER_TEMPLATES)
        if template_id not in allowed:
            raise InvalidParams(
                "template must be one of " + ", ".join(allowed))
        catalog = self.service.get("template_catalog")
        clean = self.service.get("template_clean")
        if not catalog or not clean:
            raise ToolError("templates are unavailable right now",
                            status=503)
        spec = (catalog() or {}).get(template_id)
        if not spec:
            raise ToolError("that template is not in the studio "
                            "catalog right now", status=404)
        fields = args.get("fields")
        if not isinstance(fields, dict) or not fields:
            raise InvalidParams("fields must be a non empty object")
        bad = {"url", "file_url", "path", "file", "bytes", "base64",
               "data_url", "local_path"}
        if bad & (set(args) | set(fields)):
            raise InvalidParams(
                "upload first and send only its upload_id")
        if fields.get("upload_id"):
            raise InvalidParams(
                "put upload_id beside fields, not inside them")
        upload_id = _text_arg(args, "upload_id", 128)
        if upload_id and (not allow_upload
                          or template_id not in UPLOAD_CAPABLE_TEMPLATES):
            raise InvalidParams("that template takes no upload")
        if template_id in UPLOAD_REQUIRED_TEMPLATES and not upload_id:
            raise InvalidParams(
                "upload_id is required for that template")
        try:
            cleaned = clean(template_id, copy.deepcopy(fields))
        except ValueError as exc:
            raise InvalidParams(str(exc))
        return template_id, spec, cleaned, upload_id

    def _template_request(self, args):
        template_id, _spec, cleaned, upload_id = self._clean_template(
            args, allow_upload=True)
        request = {"template": template_id, **cleaned}
        if upload_id:
            request["upload_id"] = upload_id
        return request

    def _assembly_request(self, args):
        allowed = {"job_ids", "quote_token", "confirm_spend",
                   "max_cents", "idempotency_key"}
        if set(args) - allowed:
            raise InvalidParams(
                "send only job_ids. URLs, paths, and file data "
                "are never accepted")
        ids = args.get("job_ids")
        if not isinstance(ids, list) or not ids or len(ids) > 64:
            raise InvalidParams(
                "job_ids must be your finished clip ids, in order")
        clean = []
        for value in ids:
            if not isinstance(value, str) or not re.fullmatch(
                    r"[A-Za-z0-9_-]{1,128}", value.strip()):
                raise InvalidParams(
                    "every job id must be one Moonfactory job id")
            clean.append(value.strip())
        return {"job_ids": clean}

    def _short_request(self, args):
        fields = ("script", "split", "voice", "visuals", "style",
                  "music", "music_prompt", "caption_style")
        allowed = {*fields, "beat_sync", "quote_token",
                   "confirm_spend", "max_cents",
                   "idempotency_key"}
        if set(args) - allowed:
            raise InvalidParams(
                "send a finished script and short picks only. "
                "Topic writing and cloning stay on the website")
        request = {}
        for field in fields:
            value = args.get(field)
            if value is None:
                continue
            if not isinstance(value, str):
                raise InvalidParams(f"{field} must be text")
            request[field] = value
        if not request.get("script", "").strip():
            raise InvalidParams("script is required")
        if "beat_sync" in args:
            if not isinstance(args["beat_sync"], bool):
                raise InvalidParams("beat_sync must be true or false")
            request["beat_sync"] = args["beat_sync"]
        return request

    def _clip_request(self, args):
        allowed = {"upload_id", "clip_count", "length",
                   "caption_style", "layout", "quote_token",
                   "confirm_spend", "max_cents",
                   "idempotency_key"}
        if set(args) - allowed:
            raise InvalidParams(
                "send an owned upload id and Clip picks only. "
                "Links, paths, and file data are never accepted")
        upload_id = args.get("upload_id")
        if not isinstance(upload_id, str) or not re.fullmatch(
                r"[A-Za-z0-9_-]{1,128}", upload_id.strip()):
            raise InvalidParams(
                "upload_id must be one owned Moonfactory upload id")
        request = {"upload_id": upload_id.strip()}
        if "clip_count" in args:
            count = args["clip_count"]
            if count != "auto" and (
                    not isinstance(count, int)
                    or isinstance(count, bool)):
                raise InvalidParams(
                    "clip_count must be auto or a whole number")
            request["clip_count"] = count
        for field in ("length", "caption_style", "layout"):
            if field in args:
                if not isinstance(args[field], str):
                    raise InvalidParams(f"{field} must be text")
                request[field] = args[field]
        return request

    def _clone_request(self, args):
        allowed = {"source_job_id", "character_id",
                   "character_element_ids", "model", "prompt",
                   "mode", "quote_token", "confirm_spend",
                   "max_cents", "idempotency_key"}
        if set(args) - allowed:
            raise InvalidParams(
                "send owned Moonfactory ids and Clone picks "
                "only. Links, paths, and file data are never "
                "accepted")
        request = {}
        for field in ("source_job_id", "character_id"):
            value = args.get(field)
            if not isinstance(value, str) or not re.fullmatch(
                    r"[A-Za-z0-9_-]{1,128}", value.strip()):
                raise InvalidParams(
                    f"{field} must be one owned Moonfactory id")
            request[field] = value.strip()
        if "character_element_ids" in args:
            ids = args["character_element_ids"]
            if not isinstance(ids, list) or len(ids) > 8:
                raise InvalidParams(
                    "character_element_ids must hold up to "
                    "eight owned element ids")
            clean = []
            for value in ids:
                if not isinstance(value, str) or not re.fullmatch(
                        r"[A-Za-z0-9_-]{1,128}", value.strip()):
                    raise InvalidParams(
                        "every element id must be one "
                        "Moonfactory id")
                clean.append(value.strip())
            if len(set(clean)) != len(clean):
                raise InvalidParams("pick different elements")
            request["character_element_ids"] = clean
        for field in ("model", "prompt", "mode"):
            if field in args:
                if not isinstance(args[field], str):
                    raise InvalidParams(f"{field} must be text")
                request[field] = args[field]
        return request

    def _character_request(self, args):
        allowed = {"name", "description", "voice", "image_job_ids",
                   "upload_ids", "quote_token", "confirm_spend",
                   "max_cents", "idempotency_key"}
        if set(args) - allowed:
            raise InvalidParams(
                "send words and owned picture ids only. Links, "
                "paths, and file data are never accepted")
        request = {}
        for field in ("name", "description", "voice"):
            if field in args:
                if not isinstance(args[field], str):
                    raise InvalidParams(f"{field} must be text")
                request[field] = args[field]
        sources = [key for key in ("image_job_ids", "upload_ids")
                   if key in args]
        if len(sources) != 1:
            raise InvalidParams(
                "send image_job_ids or upload_ids, not both")
        field = sources[0]
        ids = args.get(field)
        if not isinstance(ids, list) or not 1 <= len(ids) <= 10:
            raise InvalidParams(
                f"{field} must hold one to ten owned pictures")
        clean = []
        for value in ids:
            if not isinstance(value, str) or not re.fullmatch(
                    r"[A-Za-z0-9_-]{1,128}", value.strip()):
                raise InvalidParams(
                    "every picture id must be one Moonfactory id")
            clean.append(value.strip())
        if len(set(clean)) != len(clean):
            raise InvalidParams("pick different pictures")
        request[field] = clean
        return request

    def _explainer_spec(self, user, args):
        template_id, spec, cleaned, _upload = self._clean_template(args)
        scenes = []
        opening = cleaned.get("headline") or cleaned.get("title")
        if opening:
            scenes.append({"role": "opening", "text": opening})
        for field in ("points", "lines", "words"):
            value = cleaned.get(field)
            if isinstance(value, str):
                scenes += [{"role": "beat", "text": line}
                           for line in value.split("\n") if line]
            elif isinstance(value, (list, tuple)):
                scenes += [{"role": "beat",
                            "text": (f"{item[0]}: {item[1]:g}"
                                     if isinstance(item, (list, tuple))
                                     and len(item) == 2
                                     else str(item))}
                           for item in value]
            if value:
                break
        for field, role in (("stat", "beat"), ("label", "beat"),
                            ("subline", "support"), ("cta", "close")):
            if cleaned.get(field):
                scenes.append({"role": role, "text": cleaned[field]})
        for index, scene in enumerate(scenes, start=1):
            scene["index"] = index
        duration = spec.get("duration")
        return {
            "spec_version": 1, "kind": "moonfactory_explainer_spec",
            "render_status": "not_rendered",
            "charges_nothing": True,
            "template": {"id": template_id, "name": spec.get("name"),
                         "duration_seconds": duration,
                         "fields": list(spec.get("fields") or [])},
            "template_request": {"template": template_id, **cleaned},
            "scenes": scenes,
            "timing": ("the template controls the timing inside "
                       "its own length. Scene times are not "
                       "invented here"
                       if duration else
                       "the template sets its length from these "
                       "fields when it renders. No length is "
                       "claimed here"),
            "how_to_render": "Quote with quote_template. Show "
                             "0 cents and the generation count. "
                             "Render only after clear approval.",
            "checkpoints": [
                {"id": "spec_review",
                 "state": "awaiting_user_review",
                 "detail": "Show the user the fields and scenes. "
                           "The studio field cleaning already "
                           "accepted them."},
                {"id": "render", "state": "quote_required",
                 "detail": "A render needs its own fresh quote "
                           "and approval, never a side effect "
                           "of a free spec."}],
            "decision_log": [self._decision(
                "spec export mapped to a real studio template",
                "planning stays free and separate from the "
                "shared quote and render cores")],
        }

    def _reverse_prompt(self, user, args):
        description = _text_arg(args, "description", 1500,
                                required=True)
        medium = str(args.get("medium") or "video")
        if medium not in ("video", "image"):
            raise InvalidParams("medium must be video or image")
        aspect = _aspect_arg(
            args, "9:16" if medium == "video" else "1:1")
        overrides = _overrides(args)
        labels = (("subject", "Subject"), ("setting", "Setting"),
                  ("action", "Action"), ("camera", "Camera"),
                  ("lighting", "Light"), ("colors", "Colors"),
                  ("mood", "Mood"), ("style", "Style"))
        supplied, missing, parts = {}, [], [description]
        for field, label in labels:
            value = _text_arg(args, field, 300)
            if value:
                supplied[field] = value
                parts.append(f"{label}: {value}.")
            else:
                missing.append(field)
        avoid = _text_arg(args, "avoid", 300)
        if avoid:
            supplied["avoid"] = avoid
            parts.append(f"Avoid: {avoid}.")
        base = " ".join(parts)
        texts = _text_list(args, "shot_descriptions",
                           MAX_REFERENCE_SHOTS, 600) or [None]
        shots = []
        for index, text in enumerate(texts, start=1):
            prompt = base + (f" This shot: {text}" if text else "")
            shots.append({"index": index,
                          "shot_description": text,
                          "prompt": prompt,
                          "request": _planned_request(
                              medium, prompt, aspect, overrides)})
        cost, quote_state = self._quote_jobs(
            user, shots, medium, _bool_arg(args, "quote", False))
        return {"plan_state": ("awaiting_approval"
                               if quote_state == "ready"
                               else "prompt_ready"),
                "charges_nothing": True,
                "seen": "nothing inferred. No media was read. Only supplied "
                        "words were used",
                "medium": medium, "prompt": base,
                "supplied": supplied, "missing_fields": missing,
                "shot_list": shots, "cost": cost,
                "create_tool": f"create_{medium}",
                "checkpoints": _checkpoints(
                    quote_state, assembly=medium == "video"
                    and len(shots) > 1),
                "decision_log": [
                    self._decision("assembled, not inferred",
                                   "missing fields are named "
                                   "instead of guessed"),
                    self._decision("cost state: " + quote_state,
                                   cost["detail"])]}

    # -- tools --

    def call_tool(self, user, name, args):
        if not isinstance(args, dict):
            raise InvalidParams("arguments must be an object")
        # Every published schema says no extra properties.
        # The server means it too, read from that one schema
        # so the lists can never drift. Inner job fields are
        # checked by the shared cores that really read them.
        properties = (_TOOL_PROPERTIES.get(name)
                      if isinstance(name, str) else None)
        if properties is not None:
            unknown = sorted(str(key) for key in args
                             if key not in properties)
            if unknown:
                raise InvalidParams(
                    "unknown fields " + ", ".join(unknown[:8]))
        service = self.service
        if name == "list_models":
            catalog = _core_call(service["catalog"], user)
            kind = str(args.get("kind") or "all")
            if kind not in ("all", "video", "image"):
                raise InvalidParams("kind must be all, video, or image")
            query = str(args.get("query") or "").strip().lower()
            limit = args.get("limit", 50)
            offset = args.get("offset", 0)
            if not isinstance(limit, int) or isinstance(limit, bool) \
                    or not 1 <= limit <= 200 \
                    or not isinstance(offset, int) \
                    or isinstance(offset, bool) or offset < 0:
                raise InvalidParams(
                    "limit must be 1 to 200 and offset 0 or more")

            def keep(entry):
                if args.get("available_only") \
                        and entry.get("available") is False:
                    return False
                return not query or query in (
                    str(entry.get("id") or "") + " "
                    + str(entry.get("label") or "")).lower()

            out = {"default_model": catalog.get("default_model")}
            if kind in ("all", "video"):
                models = [m for m in catalog.get("models") or []
                          if keep(m)]
                out["video_models"] = models[offset:offset + limit]
                out["video_total"] = len(models)
                out["house_lanes"] = catalog.get("house_lanes")
                out["effects"] = catalog.get("effects")
            if kind in ("all", "image"):
                models = [m for m in catalog.get("image_models") or []
                          if keep(m)]
                out["image_models"] = models[offset:offset + limit]
                out["image_total"] = len(models)
            return out
        if name == "get_model":
            model_id = str(args.get("model_id") or "")
            catalog = _core_call(service["catalog"], user)
            for kind, entries in (
                    ("video", catalog.get("models") or []),
                    ("image", catalog.get("image_models") or [])):
                for entry in entries:
                    if entry.get("id") == model_id:
                        return {"kind": kind, "model": entry}
            raise ToolError("no such model", status=404)
        if name == "get_balance":
            return _core_call(service["balance"], user)
        if name == "list_characters":
            if args:
                raise InvalidParams("list_characters takes no inputs")
            core = service.get("characters")
            if not core:
                raise ToolError("characters are unavailable right now",
                                status=503)
            return _core_call(core, user)
        if name == "quote_character":
            return self._quoted(user, "character", "character",
                                self._character_request(args))
        if name == "create_character":
            return self._approved_create(
                user, args, "character", "character",
                self._character_request(args))
        if name == "update_character":
            allowed = {"character_id", "name", "description", "voice"}
            if set(args) - allowed:
                raise InvalidParams(
                    "send a character id and profile words only")
            cid = args.get("character_id")
            if not isinstance(cid, str) or not re.fullmatch(
                    r"[A-Za-z0-9_-]{1,128}", cid.strip()):
                raise InvalidParams("character_id is required")
            body = {}
            for field in ("name", "description", "voice"):
                if field in args:
                    if not isinstance(args[field], str):
                        raise InvalidParams(f"{field} must be text")
                    body[field] = args[field]
            core = self.service.get("update_character")
            if not core:
                raise ToolError("characters are unavailable right now",
                                status=503)
            return {"character": _core_call(core, user, cid.strip(), body),
                    "balance_cents": 0, "generation_count": 0}
        if name == "add_character_element":
            allowed = {"character_id", "kind", "name", "description",
                       "idempotency_key"}
            if set(args) - allowed:
                raise InvalidParams(
                    "send a character id and element words only. "
                    "Pictures, links, paths, and file data stay "
                    "on the website")
            cid = args.get("character_id")
            if not isinstance(cid, str) or not re.fullmatch(
                    r"[A-Za-z0-9_-]{1,128}", cid.strip()):
                raise InvalidParams("character_id is required")
            body = {}
            for field in ("kind", "name", "description"):
                if field in args:
                    if not isinstance(args[field], str):
                        raise InvalidParams(f"{field} must be text")
                    body[field] = args[field]
            if body.get("kind") not in ("outfit", "prop", "location"):
                raise InvalidParams(
                    "kind must be outfit, prop, or location")
            if not body.get("name"):
                raise InvalidParams("name is required")
            if "idempotency_key" in args:
                key = args["idempotency_key"]
                if not isinstance(key, str) \
                        or not 8 <= len(key) <= 128:
                    raise InvalidParams(
                        "idempotency_key must hold 8 to 128 "
                        "characters")
                body["idempotency_key"] = key
            core = self.service.get("add_character_element")
            if not core:
                raise ToolError("characters are unavailable right now",
                                status=503)
            return {"character": _core_call(core, user, cid.strip(), body),
                    "balance_cents": 0, "generation_count": 0}
        if name == "quote_video":
            return self._quoted(user, "video", "video",
                                args.get("request"))
        if name == "quote_image":
            return self._quoted(user, "image", "image",
                                args.get("request"))
        if name == "quote_template":
            return self._quoted(user, "template", "template",
                                self._template_request(args))
        if name == "render_template":
            return self._approved_create(
                user, args, "template", "template",
                self._template_request(args))
        if name == "quote_assembly":
            return self._quoted(user, "assembly", "assembly",
                                self._assembly_request(args))
        if name == "create_assembly":
            return self._approved_create(
                user, args, "assembly", "assembly",
                self._assembly_request(args))
        if name == "get_short_options":
            core = service.get("short_options")
            if not core:
                raise ToolError("shorts are unavailable right now",
                                status=503)
            return _core_call(core, user)
        if name == "quote_short":
            return self._quoted(user, "short", "short",
                                self._short_request(args))
        if name == "create_short":
            return self._approved_create(
                user, args, "short", "short",
                self._short_request(args))
        if name == "get_clip_options":
            if args:
                raise InvalidParams("get_clip_options takes no inputs")
            core = service.get("clip_options")
            if not core:
                raise ToolError("clipping is unavailable right now",
                                status=503)
            return _core_call(core, user)
        if name == "quote_clip":
            return self._quoted(user, "clip", "clip",
                                self._clip_request(args))
        if name == "create_clip":
            return self._approved_create(
                user, args, "clip", "clip",
                self._clip_request(args))
        if name == "quote_clone":
            return self._quoted(user, "clone", "clone",
                                self._clone_request(args))
        if name == "create_clone":
            return self._approved_create(
                user, args, "clone", "clone",
                self._clone_request(args))
        if name in ("create_video", "create_image"):
            kind = name.split("_", 1)[1]
            request = args.get("request")
            if not isinstance(request, dict) or not request:
                raise InvalidParams("request must be a non empty object")
            return self._approved_create(user, args, kind, kind, request)
        if name == "get_job":
            job_id = str(args.get("job_id") or "")
            if not job_id:
                raise InvalidParams("job_id is required")
            return self._job_view(
                _core_call(service["get_job"], user, job_id))
        if name == "list_jobs":
            # The same library the website pages (2026-12-16).
            # No section reads the newest jobs of either kind.
            # One section with an offset walks older work a
            # page at a time, and the totals are the whole
            # library, never just the page that answered.
            limit = args.get("limit", 20)
            section = args.get("section")
            offset = args.get("offset", 0)
            if not isinstance(limit, int) or isinstance(limit, bool) \
                    or not 1 <= limit <= 100:
                raise InvalidParams("limit must be 1 to 100")
            if section not in (None, "videos", "images"):
                raise InvalidParams(
                    "section must be videos or images")
            if not isinstance(offset, int) \
                    or isinstance(offset, bool) or offset < 0:
                raise InvalidParams("offset must be 0 or more")
            if offset and not section:
                raise InvalidParams(
                    "offset needs section videos or images")
            result = _core_call(service["list_jobs"], user,
                                section, offset, limit)
            result = result if isinstance(result, dict) else {}
            jobs = result.get("jobs") or []
            out = {"jobs": [self._job_view(j)
                            for j in jobs[:limit]]}
            totals = [result.get("total_videos"),
                      result.get("total_images")]
            if all(isinstance(t, int) and not isinstance(t, bool)
                   for t in totals):
                out["total_videos"], out["total_images"] = totals
                out["total"] = sum(totals)
            else:
                out["total"] = len(jobs)
            if section:
                out.update({
                    "section": section, "offset": offset,
                    "next_offset": result.get("next_offset")})
            return out
        if name == "list_workflows":
            return {"workflows": [
                {"id": key, **value} for key, value in WORKFLOWS.items()],
                "planning_tools": [
                    {"id": "plan_scenes",
                     "about": "A brief becomes a scene and shot "
                              "plan with exact quotes, approval "
                              "checkpoints, and a decision log. "
                              "Jobs are created one at a time."},
                    {"id": "breakdown_reference",
                     "about": "Shot words the user supplied become "
                              "a breakdown and, with a new subject, "
                              "an original remake plan. No video "
                              "is watched or fetched."},
                    {"id": "explainer_spec",
                     "about": "A scene spec mapped to a real studio "
                              "template and cleaned by its own field "
                              "rules. Not a render."},
                    {"id": "reverse_prompt",
                     "about": "A description becomes a prompt and "
                              "shot list, assembled only from the "
                              "words supplied."},
                ]}
        if name in ("plan_workflow", "execute_workflow"):
            plan_inputs = {field: args.get(field) for field in (
                "workflow", "subject", "details", "format", "request")
                if args.get(field) is not None}
            wf_name, kind, request = workflow_request(args)
            if name == "plan_workflow":
                return self._quoted(user, "workflow", kind, request,
                                    extra={
                                        "workflow": wf_name,
                                        "label": WORKFLOWS[wf_name]["label"],
                                        "plan_inputs": plan_inputs,
                                        "steps": [
                                            "Quote the one real job "
                                            "below. This step is done "
                                            "and charged nothing.",
                                            "Show the user the prompt, "
                                            "the model, and the exact "
                                            "cents.",
                                            "Only after clear approval, "
                                            "execute the same plan "
                                            "inputs with the quote "
                                            "token.",
                                            "Poll get_job until the job "
                                            "is done, then download "
                                            "the file with the API key.",
                                        ]})
            return self._approved_create(
                user, args, "workflow", kind, request,
                plan_inputs=plan_inputs)
        if name == "plan_scenes":
            return self._plan_scenes(user, args)
        if name == "breakdown_reference":
            return self._breakdown_reference(user, args)
        if name == "explainer_spec":
            return self._explainer_spec(user, args)
        if name == "reverse_prompt":
            return self._reverse_prompt(user, args)
        if name in ("find_content", "judge_content", "list_corpus",
                    "factory_script", "factory_plan",
                    "make_post_drafts", "list_post_queue"):
            return self._factory_tool(user, name, args)
        raise InvalidParams(f"unknown tool: {name}")

    def _factory_tool(self, user, name, args):
        """Video factory tools (2026-12-30): discovery, the
        corpus, scripting, production planning, and post
        drafts, all over the web app's own factory cores.
        None of them charges anything: find_content scores
        candidates the caller supplies (or a configured
        provider returned), factory_plan quotes scenes through
        the shared quote cores, and make_post_drafts makes
        queue drafts that publish nothing."""
        key = {
            "find_content": "factory_discover",
            "judge_content": "factory_judge",
            "list_corpus": "factory_corpus",
            "factory_script": "factory_script",
            "factory_plan": "factory_plan",
            "make_post_drafts": "factory_post",
            "list_post_queue": "factory_queue",
        }[name]
        core = self.service.get(key)
        if not core:
            raise ToolError("the video factory is unavailable "
                            "on this surface right now",
                            status=503)
        if name in ("list_corpus", "list_post_queue"):
            return _core_call(core, user)
        return _core_call(core, user, args or {})

    # -- JSON-RPC --

    def handle(self, user, message):
        """(http_status, body or None) for one JSON-RPC message."""
        if not isinstance(message, dict):
            return 400, _rpc_error(None, -32600,
                                   "Invalid Request: one JSON-RPC "
                                   "object per POST")
        msg_id = message.get("id")
        is_notification = "id" not in message
        if message.get("jsonrpc") != "2.0" \
                or not isinstance(message.get("method"), str) \
                or (not is_notification
                    and (isinstance(msg_id, bool)
                         or not isinstance(msg_id, (str, int)))):
            return 400, _rpc_error(
                msg_id if isinstance(msg_id, (str, int)) else None,
                -32600, "Invalid Request")
        method = message["method"]
        params = message.get("params") or {}
        if not isinstance(params, dict):
            return 400, _rpc_error(msg_id, -32602,
                                   "Invalid params: params must be "
                                   "an object")
        if is_notification:
            # notifications/initialized and friends: stateless
            # here, accepted with no body per the transport.
            return 202, None
        if method == "initialize":
            asked = params.get("protocolVersion")
            return 200, _rpc_result(msg_id, {
                "protocolVersion": (
                    asked if asked in SUPPORTED_PROTOCOLS
                    else SUPPORTED_PROTOCOLS[0]),
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": SERVER_NAME,
                               "title": "Moonfactory",
                               "version": SERVER_VERSION},
                "instructions": INSTRUCTIONS,
            })
        if method == "ping":
            return 200, _rpc_result(msg_id, {})
        if method == "tools/list":
            return 200, _rpc_result(msg_id, {"tools": TOOLS})
        if method == "tools/call":
            name = params.get("name")
            if not isinstance(name, str) or name not in TOOL_NAMES:
                return 200, _rpc_error(
                    msg_id, -32602, f"Unknown tool: {name}")
            try:
                result = self.call_tool(
                    user, name, params.get("arguments") or {})
            except InvalidParams as exc:
                return 200, _rpc_error(msg_id, -32602, str(exc))
            except ToolError as exc:
                return 200, _rpc_result(msg_id, {
                    "content": [{"type": "text",
                                 "text": exc.detail}],
                    "structuredContent": {
                        "error": exc.detail,
                        **({"status": exc.status}
                           if exc.status else {})},
                    "isError": True,
                })
            return 200, _rpc_result(msg_id, {
                "content": [{"type": "text",
                             "text": json.dumps(result)}],
                "structuredContent": result,
                "isError": False,
            })
        return 200, _rpc_error(msg_id, -32601,
                               f"Method not found: {method}")


def _rpc_result(msg_id, result):
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def _rpc_error(msg_id, code, message):
    return {"jsonrpc": "2.0", "id": msg_id,
            "error": {"code": code, "message": message}}


def parse_message(raw: bytes):
    """(message, error_body): exactly one is set."""
    if len(raw or b"") > MAX_BODY_BYTES:
        return None, _rpc_error(None, -32600, "Invalid Request: "
                                              "body too large")
    try:
        return json.loads(raw or b""), None
    except Exception:
        return None, _rpc_error(None, -32700, "Parse error")


# -- tool schemas -----------------------------------------------------------

_REQUEST = {
    "type": "object",
    "description": (
        "The exact customer API request body. Video fields include "
        "model, prompt, duration_seconds, resolution, aspect_ratio, "
        "lane, segments, start_image_png_b64, end_image_png_b64, "
        "start_image_job_id, reference_image_urls, "
        "reference_video_urls, reference_audio_urls, music_prompt, "
        "speech_script, speech_voice, captions, effect, "
        "character_id, character_element_ids from "
        "list_characters, and the model's own controls from "
        "list_models. Image fields include prompt, image_model, "
        "image_size, aspect_ratio, reference_images, source_image, "
        "character_id, character_element_ids, and the model's own "
        "controls. Unknown or "
        "unsupported picks refuse plainly, never silently."),
    "additionalProperties": True,
}

_APPROVAL = {
    "quote_token": {
        "type": "string",
        "description": "The token from the fresh quote of this "
                       "exact request."},
    "confirm_spend": {
        "type": "boolean",
        "description": "True only after the user approved the "
                       "exact quoted cents."},
    "max_cents": {
        "type": "number", "minimum": 0,
        "description": "The most balance cents the user approved."},
    "idempotency_key": {
        "type": "string", "minLength": 8, "maxLength": 128,
        "description": "Fresh per attempt. The same key with the "
                       "same request replays the result and never "
                       "charges twice."},
}

_WORKFLOW_INPUTS = {
    "workflow": {"type": "string",
                 "enum": sorted(WORKFLOWS)},
    "subject": {"type": "string", "maxLength": 600,
                "description": "The product, offer, or subject, "
                               "in plain concrete words."},
    "details": {"type": "string", "maxLength": 600,
                "description": "Optional setting, audience, style, "
                               "or must show facts."},
    "format": {"type": "string", "enum": ["video", "image"],
               "description": "Social only. The other workflows "
                              "have one real format."},
    "request": {**_REQUEST,
                "description": "Optional overrides merged over the "
                               "plan's real default request, such "
                               "as another model, size, or length."},
}


def _tool(name, title, description, properties, required,
          read_only=False, destructive=False, idempotent=False):
    return {
        "name": name, "title": title, "description": description,
        "inputSchema": {"type": "object", "properties": properties,
                        "required": required,
                        "additionalProperties": False},
        "annotations": {"title": title, "readOnlyHint": read_only,
                        "destructiveHint": destructive,
                        "idempotentHint": idempotent,
                        "openWorldHint": False},
        "_meta": {"securitySchemes": [
            {"type": "oauth2", "scopes": ["moonfactory.mcp"]}]},
    }


_PLAN_REQUEST = {
    **_REQUEST,
    "description": ("Optional overrides merged over every planned "
                    "job, such as another model, size, or length. "
                    "Prompt is refused here, because each shot "
                    "keeps its own."),
}
_ASPECT = {"type": "string", "enum": ["16:9", "9:16", "1:1"]}
_TEMPLATE_INPUTS = {
    "template": {"type": "string",
                 "enum": list(EXPLAINER_TEMPLATES)},
    "fields": {"type": "object",
               "description": ("The template's own fields, such as "
                               "headline and points for explainer, "
                               "title and data for chart, or title "
                               "and lines for story. Points, lines, "
                               "and words take one item per row or "
                               "a list. Color and gif ride here too. "
                               "A wide or tall aspect ratio works for "
                               "the explainer templates, laptopreveal, "
                               "and stickman only. Explainer, "
                               "diagram, kinetic, and stickman templates "
                               "also take sfx as off, subtle, or bold. No "
                               "upload is accepted."),
               "additionalProperties": True},
}
_RENDER_TEMPLATE_INPUTS = {
    "template": {"type": "string",
                 "enum": list(TEMPLATE_TEMPLATES)},
    "fields": {
        "type": "object",
        "description": ("The template's own fields. Explainer takes "
                        "headline and points. Captions takes caption. "
                        "Presenter takes script and optional mouth_x "
                        "and mouth_y. Showcase takes headline and "
                        "optional subline. Explainers can take "
                        "voice true. Color and gif ride here too."),
        "additionalProperties": True},
    "upload_id": {
        "type": "string", "maxLength": 128,
        "description": ("An owned Moonfactory template upload id. "
                        "Required for captions, presenter, and "
                        "showcase3d. Optional for laptopreveal. "
                        "Never a URL, path, or file data.")},
}


_ASSEMBLY_INPUTS = {
    "job_ids": {
        "type": "array", "minItems": 2, "maxItems": 12,
        "items": {"type": "string", "maxLength": 128},
        "description": ("Two to twelve of your own finished "
                        "Moonfactory video job ids, in movie "
                        "order. Never a URL, path, or file data.")},
}


_SHORT_INPUTS = {
    "script": {"type": "string",
               "description": "The finished words to speak."},
    "split": {"type": "string"},
    "voice": {"type": "string",
              "description": "A non clone voice from "
                             "get_short_options."},
    "visuals": {"type": "string",
                "enum": ["stock", "ai", "overlay"]},
    "style": {"type": "string"},
    "music": {"type": "string"},
    "music_prompt": {"type": "string", "maxLength": 300,
                     "description": "The music words, custom "
                                    "music only."},
    "caption_style": {"type": "string"},
    "beat_sync": {"type": "boolean"},
}


_CLIP_INPUTS = {
    "upload_id": {
        "type": "string", "maxLength": 128,
        "description": ("An owned Moonfactory Clip upload id. "
                        "Never a URL, path, or file data.")},
    "clip_count": {
        "description": "Auto or one to six clips.",
        "anyOf": [{"type": "string", "enum": ["auto"]},
                  {"type": "integer", "minimum": 1, "maximum": 6}]},
    "length": {"type": "string",
               "enum": ["auto", "short", "medium", "long"]},
    "caption_style": {"type": "string",
                      "description": "A style from get_clip_options."},
    "layout": {"type": "string",
               "description": "A layout from get_clip_options."},
}


_CLONE_INPUTS = {
    "source_job_id": {
        "type": "string", "maxLength": 128,
        "description": ("One of your own finished Moonfactory "
                        "video job ids. Never a URL, path, or "
                        "file data.")},
    "character_id": {
        "type": "string", "maxLength": 128,
        "description": "One saved character id from list_characters."},
    "character_element_ids": {
        "type": "array", "maxItems": 8,
        "items": {"type": "string", "maxLength": 128},
        "description": "Saved element ids for that character."},
    "model": {
        "type": "string",
        "description": ("A video model id from list_models. "
                        "Text only models cannot Clone and "
                        "refuse at quote.")},
    "prompt": {"type": "string",
               "description": "Optional Clone words."},
    "mode": {"type": "string", "enum": ["move", "mix"],
             "description": "House Wan 2.2 Clone mode only."},
}


_CHARACTER_INPUTS = {
    "name": {"type": "string", "maxLength": 60},
    "description": {"type": "string", "maxLength": 500},
    "voice": {"type": "string",
              "description": "A stock voice from list_characters."},
    "image_job_ids": {
        "type": "array", "minItems": 1, "maxItems": 10,
        "items": {"type": "string", "maxLength": 128},
        "description": ("One to ten of your own finished Moonfactory "
                        "image job ids, in picture order. Use this "
                        "or upload_ids, not both. Never a URL, path, "
                        "or file data.")},
    "upload_ids": {
        "type": "array", "minItems": 1, "maxItems": 10,
        "items": {"type": "string", "maxLength": 128},
        "description": ("One to ten owned Moonfactory character "
                        "photo upload ids, in picture order. Use "
                        "this or image_job_ids, not both. Never a "
                        "URL, path, or file data.")},
}

TOOLS = [
    _tool("list_models", "List models",
          "The real Moonfactory catalog for this account, with each "
          "model's sizes, lengths, controls, and availability. "
          "Charges nothing.",
          {"kind": {"type": "string",
                    "enum": ["all", "video", "image"]},
           "query": {"type": "string"},
           "available_only": {"type": "boolean"},
           "limit": {"type": "integer", "minimum": 1, "maximum": 200},
           "offset": {"type": "integer", "minimum": 0}},
          [], read_only=True, idempotent=True),
    _tool("get_model", "Get one model",
          "One model's full catalog entry and controls. Charges "
          "nothing.",
          {"model_id": {"type": "string"}}, ["model_id"],
          read_only=True, idempotent=True),
    _tool("get_balance", "Get balance",
          "The account's plan, balance cents, free generations, "
          "and included budget. Charges nothing.",
          {}, [], read_only=True, idempotent=True),
    _tool("list_characters", "List saved characters",
          "Your saved characters and element ids for video and "
          "image requests. No picture data. "
          "Charges nothing.",
          {}, [], read_only=True, idempotent=True),
    _tool("quote_character", "Quote saving a character",
          "Check one to ten owned finished image jobs or photo "
          "uploads for a saved character. 0 cents and no "
          "generation. Saves nothing. A finished file cache may fill.",
          _CHARACTER_INPUTS, ["name"],
          read_only=True, idempotent=True),
    _tool("create_character", "Save a character",
          "SAVES A REAL CHARACTER. The balance charge is 0 cents "
          "and it counts no generation. Saves the exact quoted "
          "owned pictures only with the fresh quote token, the "
          "user's explicit approval, their cents ceiling, and an "
          "idempotency key.",
          {**_CHARACTER_INPUTS, **_APPROVAL},
          ["name", *_APPROVAL],
          destructive=True, idempotent=True),
    _tool("update_character", "Edit a character profile",
          "CHANGES A REAL CHARACTER. Name, notes, and linked stock "
          "voice only, when the user asks. 0 cents and no "
          "generation. Picture changes, sheets, training, and "
          "deletion stay on the website.",
          {"character_id": {"type": "string", "maxLength": 128},
           "name": _CHARACTER_INPUTS["name"],
           "description": _CHARACTER_INPUTS["description"],
           "voice": _CHARACTER_INPUTS["voice"]},
          ["character_id"], destructive=True, idempotent=True),
    _tool("add_character_element", "Add a character element",
          "CHANGES A REAL CHARACTER. Adds one words only outfit, "
          "prop, or location when the user asks. 0 cents and no "
          "generation. Send an idempotency key and reuse it only "
          "for the identical retry. Element pictures "
          "and deletion stay on the website.",
          {"character_id": {"type": "string", "maxLength": 128},
           "kind": {"type": "string",
                    "enum": ["outfit", "prop", "location"]},
           "name": {"type": "string", "maxLength": 60},
           "description": {"type": "string", "maxLength": 300},
           "idempotency_key": {"type": "string", "minLength": 8,
                               "maxLength": 128}},
          ["character_id", "kind", "name"], destructive=True),
    _tool("quote_video", "Quote a video",
          "The exact quote for one video request plus a signed "
          "quote token when the account can pay it. Charges "
          "nothing and creates nothing.",
          {"request": _REQUEST}, ["request"],
          read_only=True, idempotent=True),
    _tool("quote_image", "Quote an image",
          "The exact quote for one image request plus a signed "
          "quote token when the account can pay it. Charges "
          "nothing and creates nothing.",
          {"request": _REQUEST}, ["request"],
          read_only=True, idempotent=True),
    _tool("create_video", "Create a video",
          "SPENDS MONEY. Creates the exact quoted video job only "
          "with the fresh quote token, the user's explicit spend "
          "approval, their cents ceiling, and an idempotency key.",
          {"request": _REQUEST, **_APPROVAL},
          ["request", *_APPROVAL], destructive=True, idempotent=True),
    _tool("create_image", "Create an image",
          "SPENDS MONEY. Creates the exact quoted image job only "
          "with the fresh quote token, the user's explicit spend "
          "approval, their cents ceiling, and an idempotency key.",
          {"request": _REQUEST, **_APPROVAL},
          ["request", *_APPROVAL], destructive=True, idempotent=True),
    _tool("quote_template", "Quote a template",
          "Quote a real studio template. Upload templates take "
          "only an owned upload id. 0 cents and one generation. "
          "Charges nothing.",
          _RENDER_TEMPLATE_INPUTS, ["template", "fields"],
          read_only=True, idempotent=True),
    _tool("render_template", "Render a template",
          "CREATES A REAL JOB AND COUNTS ONE GENERATION. The "
          "balance charge is 0 cents. Queues the exact quoted "
          "studio template only with the fresh quote token, the "
          "user's explicit approval, their cents ceiling, and an "
          "idempotency key. An unpaid account spends one free "
          "generation. A paid account spends one daily template "
          "job.",
          {**_RENDER_TEMPLATE_INPUTS, **_APPROVAL},
          ["template", "fields", *_APPROVAL],
          destructive=True, idempotent=True),
    _tool("quote_assembly", "Quote putting clips together",
          "Check two to twelve of your own finished clips, in "
          "order. 0 cents and no generation count. Charges "
          "nothing and creates nothing.",
          _ASSEMBLY_INPUTS, ["job_ids"],
          read_only=True, idempotent=True),
    _tool("create_assembly", "Put clips together",
          "CREATES A REAL MOVIE JOB. The balance charge is 0 "
          "cents and it counts no generation. Queues the exact "
          "quoted clips only with the fresh quote token, the "
          "user's explicit approval, their cents ceiling, and "
          "an idempotency key.",
          {**_ASSEMBLY_INPUTS, **_APPROVAL},
          ["job_ids", *_APPROVAL],
          destructive=True, idempotent=True),
    _tool("get_short_options", "Get short options",
          "Voices, visuals, styles, music, captions, limits, "
          "and account caps for script shorts. Charges nothing.",
          {}, [], read_only=True, idempotent=True),
    _tool("quote_short", "Quote a script short",
          "Quote a finished script. 0 cents and one generation. "
          "Length is an estimate. AI pictures can fall back to "
          "stock footage. Charges nothing.",
          _SHORT_INPUTS, ["script"],
          read_only=True, idempotent=True),
    _tool("create_short", "Create a script short",
          "CREATES A REAL JOB AND COUNTS ONE GENERATION. The "
          "balance charge is 0 cents. Queues the exact quoted "
          "script only with the fresh quote token, the user's "
          "explicit approval, their cents ceiling, and an "
          "idempotency key.",
          {**_SHORT_INPUTS, **_APPROVAL},
          ["script", *_APPROVAL],
          destructive=True, idempotent=True),
    _tool("get_clip_options", "Get Clip options",
          "Clip counts, lengths, captions, layouts, and limits. "
          "Charges nothing.",
          {}, [], read_only=True, idempotent=True),
    _tool("quote_clip", "Quote a Clip job",
          "Quote clipping one owned upload. Links stay on the "
          "website. Free accounts use one of their 5 clips. "
          "Charges nothing.",
          _CLIP_INPUTS, ["upload_id"],
          read_only=True, idempotent=True),
    _tool("create_clip", "Create a Clip job",
          "SPENDS MONEY, INCLUDED BUDGET, OR ONE FREE "
          "GENERATION. Queues the exact "
          "quoted owned upload only with the fresh quote token, "
          "the user's explicit approval, their cents ceiling, "
          "and an idempotency key.",
          {**_CLIP_INPUTS, **_APPROVAL},
          ["upload_id", *_APPROVAL],
          destructive=True, idempotent=True),
    _tool("quote_clone", "Quote a Clone job",
          "Quote one owned finished video with one saved "
          "character. The pure plan fetches, judges, trims, "
          "hosts, and writes nothing. Text only models refuse. "
          "Charges nothing.",
          _CLONE_INPUTS, ["source_job_id", "character_id"],
          read_only=True, idempotent=True),
    _tool("create_clone", "Create a Clone job",
          "SPENDS MONEY OR INCLUDED BUDGET AND COUNTS ONE "
          "GENERATION. Queues the exact quoted owned source "
          "and character only with the fresh quote token, the "
          "user's explicit approval, their cents ceiling, and "
          "an idempotency key. Auto reload never fires.",
          {**_CLONE_INPUTS, **_APPROVAL},
          ["source_job_id", "character_id", *_APPROVAL],
          destructive=True, idempotent=True),
    _tool("get_job", "Get a job",
          "One of the account's own jobs, with status and the "
          "authenticated file address. Charges nothing.",
          {"job_id": {"type": "string"}}, ["job_id"],
          read_only=True, idempotent=True),
    _tool("list_jobs", "List jobs",
          "The account's own jobs, newest first as the library "
          "serves them. Totals cover the whole library. Send "
          "section videos or images with an offset to page "
          "older work. next_offset names the next page. "
          "Charges nothing.",
          {"limit": {"type": "integer", "minimum": 1, "maximum": 100},
           "section": {"type": "string",
                       "enum": ["videos", "images"]},
           "offset": {"type": "integer", "minimum": 0}},
          [], read_only=True, idempotent=True),
    _tool("list_workflows", "List workflows",
          "The ad, UGC, product shot, and social workflows. "
          "Charges nothing.",
          {}, [], read_only=True, idempotent=True),
    _tool("plan_workflow", "Plan a workflow",
          "Builds one real job plan on a real lane and quotes it "
          "exactly. Charges nothing and creates nothing.",
          _WORKFLOW_INPUTS, ["workflow", "subject"],
          read_only=True, idempotent=True),
    _tool("execute_workflow", "Execute a workflow",
          "SPENDS MONEY. Executes the exact quoted plan only with "
          "the fresh quote token, the user's explicit spend "
          "approval, their cents ceiling, and an idempotency key.",
          {**_WORKFLOW_INPUTS, **_APPROVAL},
          ["workflow", "subject", *_APPROVAL],
          destructive=True, idempotent=True),
    _tool("plan_scenes", "Plan scenes from a brief",
          "Free planning. No model reads the brief. Supplied "
          "beats win. Else sentences split, or a template holds a short brief. Returns "
          "scenes, checkpoints, and exact quotes by default. A "
          "total needs every scene spendable. Charges nothing. "
          "Create one approved scene at a time.",
          {"brief": {"type": "string", "maxLength": 2000},
           "beats": {"type": "array", "maxItems": MAX_PLAN_SCENES,
                     "items": {"type": "string", "maxLength": 600},
                     "description": "Exact scene words, in order. "
                                    "The surest way to control "
                                    "the plan."},
           "scene_count": {"type": "integer", "minimum": 1,
                           "maximum": MAX_PLAN_SCENES},
           "audience": {"type": "string", "maxLength": 200},
           "style": {"type": "string", "maxLength": 300},
           "call_to_action": {"type": "string", "maxLength": 200,
                              "description": "Closing words for "
                                             "the user to add "
                                             "later, never drawn "
                                             "by the model."},
           "aspect_ratio": _ASPECT,
           "quote_scenes": {"type": "boolean",
                            "description": "True by default."},
           "request": _PLAN_REQUEST},
          ["brief"], read_only=True),
    _tool("breakdown_reference", "Break down a reference",
          "Free planning from supplied shot words. No video is "
          "watched or fetched. No shots returns a blank template. "
          "A remake subject plans an original remake. Charges "
          "nothing. Create one approved job at a time.",
          {"title": {"type": "string", "maxLength": 200},
           "duration_seconds": {"type": "number", "minimum": 0,
                                "maximum": 3600},
           "aspect_ratio": _ASPECT,
           "source_job_id": {"type": "string", "maxLength": 128,
                             "description": "One of the account's "
                                            "own jobs. Its record "
                                            "facts only, never its "
                                            "file."},
           "shots": {"type": "array",
                     "maxItems": MAX_REFERENCE_SHOTS,
                     "items": {"type": "object",
                               "properties": {
                                   "description": {
                                       "type": "string",
                                       "maxLength": 600},
                                   "start_seconds": {
                                       "type": "number"},
                                   "end_seconds": {
                                       "type": "number"},
                                   "camera": {"type": "string",
                                              "maxLength": 300},
                                   "audio": {"type": "string",
                                             "maxLength": 300},
                                   "on_screen_text": {
                                       "type": "string",
                                       "maxLength": 300},
                                   "frames": {
                                       "type": "string",
                                       "maxLength": 300,
                                       "description":
                                           "The user's own "
                                           "words about the "
                                           "frames."}},
                               "required": ["description"],
                               "additionalProperties": False}},
           "remake_subject": {"type": "string", "maxLength": 400},
           "quote_remake": {"type": "boolean",
                            "description": "True by default."},
           "request": _PLAN_REQUEST},
          [], read_only=True),
    _tool("explainer_spec", "Explainer scene spec",
          "A free scene spec for a text only template. Fields use "
          "template rules. This is not a render. Quote and render "
          "separately. Charges nothing.",
          _TEMPLATE_INPUTS,
          ["template", "fields"], read_only=True, idempotent=True),
    _tool("reverse_prompt", "Reverse prompt and shot list",
          "Build a prompt and shot list from supplied words. "
          "Nothing was seen or inferred. Quotes only when quote "
          "is true. Charges nothing.",
          {"description": {"type": "string", "maxLength": 1500},
           "medium": {"type": "string", "enum": ["video", "image"]},
           "aspect_ratio": _ASPECT,
           "subject": {"type": "string", "maxLength": 300},
           "setting": {"type": "string", "maxLength": 300},
           "action": {"type": "string", "maxLength": 300},
           "camera": {"type": "string", "maxLength": 300},
           "lighting": {"type": "string", "maxLength": 300},
           "colors": {"type": "string", "maxLength": 300},
           "mood": {"type": "string", "maxLength": 300},
           "style": {"type": "string", "maxLength": 300},
           "avoid": {"type": "string", "maxLength": 300},
           "shot_descriptions": {
               "type": "array", "maxItems": MAX_REFERENCE_SHOTS,
               "items": {"type": "string", "maxLength": 600}},
           "quote": {"type": "boolean",
                     "description": "False by default."},
           "request": _PLAN_REQUEST},
          ["description"], read_only=True),
    _tool("find_content", "Find content (discovery)",
          "Score and rank candidate posts for the video "
          "factory's discovery layer: outlier ratio (views "
          "over the creator's normal views) plus the account's "
          "own corpus pull. Candidates are supplied by the "
          "caller (pasted links and numbers, or a configured "
          "provider's results); nothing is fetched and nothing "
          "is charged.",
          {"query": {"type": "string", "maxLength": 300},
           "provider": {"type": "string", "maxLength": 40},
           "candidates": {"type": "array", "maxItems": 100,
                          "items": {"type": "object"}}},
          [], read_only=True),
    _tool("judge_content", "Judge a post into the corpus",
          "Record a yes or no verdict plus one sentence why "
          "for one candidate post. The entry joins the "
          "account's corpus and tunes every later find_content "
          "ranking and factory_script. Charges nothing.",
          {"candidate": {"type": "object"},
           "verdict": {"type": "string", "enum": ["yes", "no"]},
           "why": {"type": "string", "maxLength": 500}},
          ["candidate", "verdict"], read_only=True),
    _tool("list_corpus", "List the corpus",
          "The account's judged corpus, search log, swipe "
          "file, saved scripts, and post queue, with provider "
          "and posting route status. Charges nothing.",
          {}, [], read_only=True),
    _tool("factory_script", "Write a script in the user's voice",
          "Turn an idea (title, hook, points) into a script "
          "from the account's voice profile and corpus yeses: "
          "spoken lines, beats for plan_scenes, and a video "
          "prompt. Saved on the account. Charges nothing.",
          {"idea": {"type": "object"}}, ["idea"],
          read_only=True),
    _tool("factory_plan", "Plan production on Moonfactory lanes",
          "Plan a factory script's production on Moonfactory's "
          "own catalog: one video lane per scene (Seedance 2.5 "
          "flagship by default, or the cheapest capable lane), "
          "a Nano Banana Pro cover by default, house voiceover "
          "and music stages named, and an exact quote per scene "
          "through the shared quote core. Quotes only: creates "
          "nothing, charges nothing.",
          {"script": {"type": "object"},
           "strategy": {"type": "string",
                        "enum": ["flagship", "cheapest"]}},
          ["script"], read_only=True),
    _tool("make_post_drafts", "Make post drafts for a finished job",
          "The Post flow as a tool: per-platform drafts for "
          "one of the account's finished jobs, anything they "
          "made (video, image, or any other output), for the "
          "social platforms only, each shown by its plain "
          "name. Caption and title limits are named on the "
          "draft when exceeded. Drafts only: nothing posts, "
          "and publishing needs an approved draft plus a "
          "connected posting route. Charges nothing.",
          {"job_id": {"type": "string", "maxLength": 64},
           "platforms": {"type": "array", "maxItems": 7,
                         "items": {"type": "string"}},
           "caption": {"type": "string", "maxLength": 4000},
           "title": {"type": "string", "maxLength": 300}},
          ["job_id", "platforms"], read_only=True),
    _tool("list_post_queue", "List the post queue",
          "The account's post drafts with their statuses and "
          "any named blockers. Charges nothing.",
          {}, [], read_only=True),
]

TOOL_NAMES = frozenset(tool["name"] for tool in TOOLS)
_TOOL_PROPERTIES = {
    tool["name"]: frozenset(tool["inputSchema"]["properties"])
    for tool in TOOLS}
