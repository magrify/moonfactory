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

Protocol: Streamable HTTP, stateless, one JSON-RPC message per
POST, JSON answers only (no server initiated streams, so GET is
405 in the web app). The handshake revisions are served:
2025-03-26, 2025-06-18, and 2025-11-25, which is what Claude,
Codex, and Cursor negotiate today; a dual era client falls back
to the handshake here. The 2026-07-28 stateless revision is not
claimed. Auth is the existing customer API key as a Bearer
header, resolved by the web app before this module runs, on
every message including initialize.
"""

import base64
import copy
import hashlib
import hmac
import json
import threading
import time

SERVER_NAME = "moonfactory"
SERVER_VERSION = "1.0.0"
SUPPORTED_PROTOCOLS = ("2025-11-25", "2025-06-18", "2025-03-26")
QUOTE_TOKEN_TTL_SECONDS = 15 * 60
IDEMPOTENCY_TTL_SECONDS = 7 * 24 * 3600
MAX_BODY_BYTES = 40 * 1024 * 1024

INSTRUCTIONS = (
    "Moonfactory creates real video and image jobs on the "
    "account behind your API key and charges that account's "
    "normal balance. Always quote or plan first. Show the user "
    "the exact cents and get their clear approval before any "
    "create or execute call. Never set confirm_spend on your "
    "own initiative. Reuse the same idempotency key only to "
    "retry the identical request."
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

def video_terms(service, user, body, quote) -> dict:
    if "job_price_cents" in quote:
        return service["house_video_terms"](user, body, quote)
    if quote.get("lane_paused"):
        return {"balance_cents": 0, "spendable": False,
                "detail": "this model is paused right now"}
    if quote.get("ceiling_ok") is False:
        return {"balance_cents": 0, "spendable": False,
                "detail": "this job would pass what the account has "
                          "paid in. Top up first"}
    payment = quote.get("payment") or {}
    method = payment.get("method")
    if method == "included":
        return {"balance_cents": 0, "spendable": True,
                "detail": "the included budget covers this job, so "
                          "the balance charge is 0 cents"}
    if method == "balance":
        return {"balance_cents": payment.get("charge_cents", 0),
                "spendable": True, "detail": ""}
    if method == "insufficient":
        return {"balance_cents": payment.get("charge_cents", 0),
                "spendable": False,
                "detail": "the balance cannot cover this job. "
                          "Top up first"}
    return {"balance_cents": 0, "spendable": False,
            "detail": "this model is unavailable right now"}


def image_terms(service, user, body, quote) -> dict:
    owner = bool(service.get("is_owner", lambda u: False)(user))
    payment = quote.get("payment")
    if isinstance(payment, dict):
        # The built in image maker names its rail outright.
        method = payment.get("method")
        if method in ("free", "included"):
            if quote.get("ceiling_ok") is False and method != "free":
                return {"balance_cents": 0, "spendable": False,
                        "detail": "this image would pass what the "
                                  "account has paid in. Top up first"}
            return {"balance_cents": 0, "spendable": True,
                    "detail": ("this image spends one of the "
                               "account's free generations"
                               if method == "free" else
                               "the included budget covers this "
                               "image, so the balance charge is "
                               "0 cents")}
        if method == "balance":
            return {"balance_cents": payment.get("charge_cents", 0),
                    "spendable": quote.get("ceiling_ok") is not False,
                    "detail": ""}
        return {"balance_cents": payment.get("charge_cents", 0),
                "spendable": False,
                "detail": "the balance cannot cover this image. "
                          "Top up first"}
    cents = quote.get("price_cents", 0)
    if quote.get("ceiling_ok") is False and not owner:
        return {"balance_cents": cents, "spendable": False,
                "detail": "this image would pass what the account "
                          "has paid in. Top up first"}
    if quote.get("balance_ok") is False and not owner and cents:
        return {"balance_cents": cents, "spendable": False,
                "detail": "the balance cannot cover this image. "
                          "Top up first"}
    return {"balance_cents": cents, "spendable": True, "detail": ""}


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


# -- the server -------------------------------------------------------------

_USER_LOCKS = {}
_USER_LOCKS_GUARD = threading.Lock()


def _user_lock(user_id):
    with _USER_LOCKS_GUARD:
        return _USER_LOCKS.setdefault(str(user_id), threading.Lock())


def _core_call(fn, *args):
    """Run one shared core. Its HTTP shaped refusals (status_code
    plus detail, duck typed so this module needs no web
    framework) become tool errors with the same plain words the
    website and the customer API answer."""
    try:
        return fn(*args)
    except ToolError:
        raise
    except Exception as exc:
        detail = getattr(exc, "detail", None)
        status = getattr(exc, "status_code", None)
        if detail is not None and status is not None:
            raise ToolError(detail, status=status)
        raise


class MoonfactoryMCP:
    def __init__(self, service: dict, secret, store, base_url: str,
                 now=None):
        self.service = service
        self._secret = secret if callable(secret) else (lambda: secret)
        self.store = store
        self.base_url = (base_url or "").rstrip("/")
        self.now = now or time.time

    # -- quoting and approval --

    def _quote(self, user, kind, request):
        if not isinstance(request, dict) or not request:
            raise InvalidParams("request must be a non empty object")
        body = copy.deepcopy(request)
        if kind == "video":
            quote = _core_call(self.service["quote_video"], user, body)
            terms = video_terms(self.service, user, request, quote)
        else:
            quote = _core_call(self.service["quote_image"], user, body)
            terms = image_terms(self.service, user, request, quote)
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
                **({"plan": _digest(extra["plan_inputs"])}
                   if extra and "plan_inputs" in extra else {}),
            })
            out["quote_expires_at"] = expires
            out["next_step"] = (
                "Show the user the exact cents. Only after their "
                "clear approval, create with this quote token, "
                "confirm_spend true, a max_cents ceiling, and a "
                "fresh idempotency key.")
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
                "that attempt already failed: "
                + str(record.get("error") or "unknown")
                + ". Use a fresh idempotency key for a new "
                  "attempt", status=409)
        raise ToolError(
            "that attempt is still running or died midway. "
            "Read your jobs before trying again with a "
            "fresh key", status=409)

    def _approved_create(self, user, args, token_kind, kind, request,
                         plan_inputs=None):
        if args.get("confirm_spend") is not True:
            raise ToolError(
                "confirm_spend must be true, and only after the "
                "user approved the exact quoted cents")
        max_cents = args.get("max_cents")
        if isinstance(max_cents, bool) \
                or not isinstance(max_cents, (int, float)) \
                or max_cents < 0:
            raise ToolError(
                "max_cents is required: the most balance cents "
                "the user approved")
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

        with _user_lock(user["id"]):
            existing = self._existing_attempt(store_key, fingerprint)
            if existing is not None:
                return existing
            # The price is read again at the last moment, under
            # the account lock: a moved price, rail, or balance
            # fact refuses instead of charging past the approval.
            quote, terms = self._quote(user, kind, request)
            if _digest(quote) != claims.get("quote") \
                    or not terms["spendable"] \
                    or float(terms["balance_cents"]) != float(
                        claims.get("cents") or 0):
                raise ToolError(
                    "the quote moved since it was approved. "
                    "Nothing was created. Quote again and get a "
                    "fresh approval", status=409)
            if self.service.get("create_checks"):
                _core_call(self.service["create_checks"], user, kind)
            self.store[store_key] = {
                "fingerprint": fingerprint, "status": "running",
                "created_at": self.now(),
                "expires": self.now() + IDEMPOTENCY_TTL_SECONDS,
            }
            try:
                create = self.service[
                    "create_video" if kind == "video" else "create_image"]
                job = _core_call(create, user, copy.deepcopy(request))
            except ToolError as exc:
                self.store[store_key] = {
                    "fingerprint": fingerprint, "status": "failed",
                    "error": exc.detail, "created_at": self.now(),
                    "expires": self.now() + IDEMPOTENCY_TTL_SECONDS,
                }
                raise
            result = {
                "job": self._job_view(job),
                "quoted_balance_cents": claims.get("cents"),
                "idempotency_key": key,
            }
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
        if job_id:
            view["file_url"] = (
                f"{self.base_url}/api/v1/jobs/{job_id}/file")
            view["file_url_note"] = (
                "Download with the same API key as a Bearer "
                "header once the job is done. The address alone "
                "opens nothing.")
        return view

    # -- tools --

    def call_tool(self, user, name, args):
        if not isinstance(args, dict):
            raise InvalidParams("arguments must be an object")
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
        if name == "quote_video":
            return self._quoted(user, "video", "video",
                                args.get("request"))
        if name == "quote_image":
            return self._quoted(user, "image", "image",
                                args.get("request"))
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
            result = _core_call(service["list_jobs"], user)
            jobs = result.get("jobs") if isinstance(result, dict) else []
            limit = args.get("limit", 20)
            if not isinstance(limit, int) or isinstance(limit, bool) \
                    or not 1 <= limit <= 100:
                raise InvalidParams("limit must be 1 to 100")
            return {"jobs": [self._job_view(j)
                             for j in (jobs or [])[:limit]],
                    "total": len(jobs or [])}
        if name == "list_workflows":
            return {"workflows": [
                {"id": key, **value} for key, value in WORKFLOWS.items()]}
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
        raise InvalidParams(f"unknown tool: {name}")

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
            if name not in TOOL_NAMES:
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
        "character_id, and the model's own controls from "
        "list_models. Image fields include prompt, image_model, "
        "image_size, aspect_ratio, reference_images, source_image, "
        "character_id, and the model's own controls. Unknown or "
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
    _tool("get_job", "Get a job",
          "One of the account's own jobs, with status and the "
          "authenticated file address. Charges nothing.",
          {"job_id": {"type": "string"}}, ["job_id"],
          read_only=True, idempotent=True),
    _tool("list_jobs", "List jobs",
          "The account's own jobs, newest surface first as the "
          "library serves them. Charges nothing.",
          {"limit": {"type": "integer", "minimum": 1, "maximum": 100}},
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
]

TOOL_NAMES = frozenset(tool["name"] for tool in TOOLS)
