"""Pin for self-serve subscription cancellation (2026-12-02).

The legal audit's finding: the live Terms (Section 9)
promise Creator "renews monthly until cancelled," but the
product had no cancellation endpoint and no cancel control
anywhere in Billing, so a customer's only route was
emailing support. The fix, per the held spec
(legal-drafts-2026-12-02/moonfactory-cancel-subscription-
fix-HELD.md): POST /api/billing/cancel-subscription and
its companion POST /api/billing/keep-subscription, plus a
cancel block in the Billing plan section.

The semantics are Jack's billing rules, exactly: cancel
at period end on every rail, no grace period, the plan
stays active to its paid-through date and ends there,
the current period is never refunded, and auto reload is
a separate feature cancelling never touches.

- A Stripe subscription is modified with
  cancel_at_period_end=True (False on undo); the period
  end Stripe reports is stored as the plan end date.
- A NOWPayments custody subscription is deleted at
  NOWPayments (DELETE /subscriptions/{id}, the Billing
  Service's documented cancel) and cleared locally, map
  included, so no later debit can land or be attributed;
  the plan ends at the paid-through stamp through the
  settler's existing no-debit lapse.
- A stamp-paid month with no subscription behind it is
  cancelled by the flag the renewal settler reads before
  its money order: it lapses at the stamp with no charge
  attempted, flags cleared.
- The webhook reconciles: a fresh subscription grant and
  a subscription deletion both clear the cancel state.

The endpoints and the settler are AST-extracted from
app.py and exercised for real below against stubs. No
real Stripe or NOWPayments call is made.
"""
import ast
import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
SRC = (ROOT / "platform" / "app.py").read_text()
TREE = ast.parse(SRC)
sys.path.insert(0, str(ROOT / "platform"))
import pricing  # noqa: E402


def fn(name):
    for node in ast.walk(TREE):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                and node.name == name:
            return ast.get_source_segment(SRC, node)
    raise AssertionError(f"function {name} not found")


def check(label, cond):
    if not cond:
        print(f"FAIL: {label}")
        sys.exit(1)
    print(f"ok: {label}")


# -- source shape ------------------------------------------------
for route in ("/api/billing/cancel-subscription",
              "/api/billing/keep-subscription"):
    check(f"route {route} exists", f'"{route}"' in SRC)

cancel_src = fn("billing_cancel_subscription")
keep_src = fn("billing_keep_subscription")
check("cancel sets cancel_at_period_end on the Stripe rail",
      "cancel_at_period_end=True" in cancel_src)
check("keep clears cancel_at_period_end on the Stripe rail",
      "cancel_at_period_end=False" in keep_src)
check("cancelling never touches auto reload",
      "auto_reload" not in cancel_src
      and "auto_reload" not in keep_src)
check("a plan-less account gets the plain refusal",
      "there is no active plan to cancel" in cancel_src)

np_cancel_src = fn("_np_cancel_subscription")
check("the crypto rail is deleted at NOWPayments",
      '"DELETE", f"/subscriptions/{sub_id}"' in np_cancel_src
      and "_np_custody_call" in np_cancel_src)
check("the delete clears the local attribution map",
      'subs.pop(str(sub_id), None)' in np_cancel_src)

settler_src = fn("settle_plan_renewal")
check("the settler honors a cancellation before any "
      "money order",
      settler_src.index('user.get("plan_cancelling")')
      < settler_src.index(
          "result, pi, paid_via = _plan_renewal_charge"))
check("the settler's cancel lapse clears the cancel state",
      'user["plan_cancel_rail"] = None' in settler_src)

pub = fn("public_user")
for field in ("plan_paid_through", "plan_renewing",
              "plan_cancelling", "plan_ends_at"):
    check(f"public_user exposes {field}", f'"{field}"' in pub)

webhook = fn("stripe_webhook")
deleted = webhook[webhook.index(
    '"customer.subscription.deleted"'):]
deleted = deleted[:deleted.index("elif etype ==")]
check("subscription deletion clears the cancel state",
      'user["plan_cancelling"] = False' in deleted
      and 'user["plan_cancel_rail"] = None' in deleted)
check("a fresh subscription grant clears the cancel state",
      'user["plan_cancelling"] = False' in webhook)

panel = SRC[SRC.index('id="panel-billing"')
            :SRC.index('id="panel-api"')]
for el in ("plan-cancel-box", "plan-cancel-btn",
           "plan-cancel-confirm", "plan-keep-btn"):
    check(f"the panel carries {el}", f'id="{el}"' in panel)
check("the panel posts to both endpoints",
      "api('/api/billing/cancel-subscription'" in SRC
      and "api('/api/billing/keep-subscription'" in SRC)
check("the studio renders the cancel block with the "
      "account read",
      "renderPlanCancel(u)" in SRC
      and "function renderPlanCancel(s)" in SRC)
check("the confirmation carries the spec's plain words",
      "Your plan stays active until " in SRC
      and "The current period is not refunded." in SRC)
check("the ending state names the end date",
      "Your plan ends on " in SRC
      and "Keep my plan" in panel)


# -- the endpoints, for real -------------------------------------
class HTTPException(Exception):
    def __init__(self, status_code=None, detail=None):
        self.status_code = status_code
        self.detail = detail


def Cookie(default=None, **kwargs):
    return default


PERIOD_END = 1893456000.0
STAMP = 1890000000.0

stripe_calls = []
custody_calls = []
ensure_calls = []
saved = []

CURRENT = {"user": None}


def require_user(request, session):
    return CURRENT["user"]


class FakeSubscription:
    def __init__(self):
        self.current_period_end = PERIOD_END


def fake_modify(sub_id, **kwargs):
    stripe_calls.append((sub_id, kwargs))
    return FakeSubscription()


fake_stripe = SimpleNamespace(
    Subscription=SimpleNamespace(modify=fake_modify))


def fake_stripe_client():
    return fake_stripe, None


def fake_custody_call(method, path, body=None, jwt=True):
    custody_calls.append((method, path))
    return {}


def fake_ensure_subscription(user, base):
    ensure_calls.append(user["id"])
    user["np_subscription_id"] = "np-sub-new"
    return "np-sub-new"


META = {"np_subscriptions": {"np-sub-1": "u-crypto"}}

ep_ns = {
    "Request": object, "Cookie": Cookie,
    "HTTPException": HTTPException,
    "require_user": require_user,
    "stripe_client": fake_stripe_client,
    "meta": META,
    "save_user": lambda u: saved.append(u["id"]),
    "base_url": lambda request: "https://example.test",
    "_np_custody_call": fake_custody_call,
    "_np_ensure_subscription": fake_ensure_subscription,
}
for name in ("_cancel_state", "_subscription_period_end",
             "_np_cancel_subscription",
             "billing_cancel_subscription",
             "billing_keep_subscription"):
    exec(fn(name), ep_ns)
cancel_ep = ep_ns["billing_cancel_subscription"]
keep_ep = ep_ns["billing_keep_subscription"]


def run(ep):
    return asyncio.run(ep(object(), ""))


# Card rail: cancel, then undo.
user = {"id": "u-card", "plan": "creator",
        "plan_paid_via": "card",
        "stripe_subscription_id": "sub_1",
        "stripe_customer_id": "cus_1"}
CURRENT["user"] = user
r = run(cancel_ep)
check("a card cancel sets cancel_at_period_end",
      stripe_calls == [("sub_1",
                        {"cancel_at_period_end": True})])
check("a card cancel answers the ending state",
      r["plan_cancelling"] is True
      and r["plan_ends_at"] == PERIOD_END
      and user["plan_cancel_rail"] == "card")
r = run(keep_ep)
check("a card undo clears cancel_at_period_end",
      stripe_calls[-1] == ("sub_1",
                           {"cancel_at_period_end": False}))
check("a card undo clears the cancel state",
      r["plan_cancelling"] is False
      and r["plan_ends_at"] is None
      and user.get("plan_cancel_rail") is None)

# Crypto rail: cancel deletes at NOWPayments, undo
# recreates on the standing sub-account.
user = {"id": "u-crypto", "plan": "creator",
        "plan_paid_via": "crypto_sub",
        "np_subscription_id": "np-sub-1",
        "plan_paid_through": STAMP}
CURRENT["user"] = user
r = run(cancel_ep)
check("a crypto cancel deletes the subscription at "
      "NOWPayments",
      custody_calls == [("DELETE", "/subscriptions/np-sub-1")])
check("a crypto cancel clears the local record and map",
      user["np_subscription_id"] is None
      and "np-sub-1" not in META["np_subscriptions"])
check("a crypto cancel ends at the paid-through stamp",
      r["plan_cancelling"] is True
      and r["plan_ends_at"] == STAMP
      and user["plan_cancel_rail"] == "crypto")
r = run(keep_ep)
check("a crypto undo recreates the subscription",
      ensure_calls == ["u-crypto"]
      and user["np_subscription_id"] == "np-sub-new"
      and r["plan_cancelling"] is False)

# Stamp rail: no subscription anywhere; the flag is the
# cancel and nothing external is called.
stripe_calls.clear()
custody_calls.clear()
user = {"id": "u-stamp", "plan": "creator",
        "plan_paid_via": "crypto",
        "plan_paid_through": STAMP,
        "balance_cents": 5000}
CURRENT["user"] = user
r = run(cancel_ep)
check("a stamp cancel calls no rail",
      stripe_calls == [] and custody_calls == [])
check("a stamp cancel ends at the stamp",
      r["plan_cancelling"] is True
      and r["plan_ends_at"] == STAMP
      and user["plan_cancel_rail"] == "stamp")
r = run(keep_ep)
check("a stamp undo just drops the flag",
      r["plan_cancelling"] is False
      and stripe_calls == [] and custody_calls == [])

# Refusals and no-ops.
CURRENT["user"] = {"id": "u-free", "plan": "free"}
try:
    run(cancel_ep)
    check("a free account cannot cancel", False)
except HTTPException as e:
    check("a free account cannot cancel",
          e.status_code == 422)
CURRENT["user"] = {"id": "u-bare", "plan": "creator",
                    "plan_paid_via": "card"}
try:
    run(cancel_ep)
    check("a plan nothing renews cannot cancel", False)
except HTTPException as e:
    check("a plan nothing renews cannot cancel",
          e.status_code == 422)
r = run(keep_ep)
check("keep with nothing standing is a clean no-op",
      r["plan_cancelling"] is False)


# -- the settler, for real ---------------------------------------
NOW_BOX = {"t": STAMP + 60}
charge_calls = []


def fake_charge(user, amount_cents, card_ok=True):
    charge_calls.append(user["id"])
    return "unpaid", None, None


settle_ns = {
    "pricing": pricing, "meta": {},
    "_now": lambda: NOW_BOX["t"],
    "_plan_renewal_charge": fake_charge,
    "add_net_paid": lambda u, g: None,
    "_record_stripe_credit": lambda *a, **k: None,
    "save_user": lambda u: None,
}
exec(fn("settle_plan_renewal"), settle_ns)
settle = settle_ns["settle_plan_renewal"]


def stamp_user(**over):
    user = {"id": "u-settle", "plan": "creator",
            "plan_paid_via": "crypto",
            "plan_paid_through": STAMP,
            "balance_cents": 0, "usage": {}}
    user.update(over)
    return user


user = stamp_user(plan_cancelling=True, plan_ends_at=STAMP,
                  plan_cancel_rail="stamp")
settle(user)
check("a cancelled stamp month lapses at the stamp",
      user["plan"] == "free"
      and user["plan_paid_through"] is None)
check("a cancelled month is never charged",
      charge_calls == [])
check("the lapse clears the cancel state",
      user["plan_cancelling"] is False
      and user["plan_ends_at"] is None
      and user["plan_cancel_rail"] is None)

settle_ns["meta"] = {}
user = stamp_user(id="u-settle-crypto",
                  plan_paid_via="crypto_sub",
                  np_subscription_id=None,
                  plan_cancelling=True, plan_ends_at=STAMP,
                  plan_cancel_rail="crypto")
settle(user)
check("a cancelled crypto month lapses at the stamp",
      user["plan"] == "free" and charge_calls == [])

settle_ns["meta"] = {}
user = stamp_user(id="u-settle-ctl")
settle(user)
check("an uncancelled month still reaches the money "
      "order (control)",
      charge_calls == ["u-settle-ctl"])

print("check_cancel_subscription: all ok")
