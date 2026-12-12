# Moonfactory

Moonfactory is a web studio for AI video and images. It includes Create,
Clip, and Clone, a library, accounts, prepaid balance and subscriptions,
and a customer API that spends the same balance as the website.

Live app: https://moonfactory.app

## Current state

As of 2026-12-12, `main` contains 94 video models and 70 image lanes.
Each model is listed and selectable under its own name. Signed-out visitors
can open the studio; sign-in is requested at generation or another gated
action.

Free accounts get 5 watermarked generations for the life of the verified
account. Every generation counts, including Clip and images. Paid models do
not run free. Improve my prompt does not count separately.

Some newly wired provider lanes are payload-unverified. Their commit messages
and check files say so plainly. Do not describe a lane as proven until a real
paid payload has been verified.

## Spend gate

Read `SPEND-GATE.md` first.

MODAL SPEND: NONE AUTHORIZED

Nothing that costs Modal money runs without Jack's explicit approval of that
specific job and cost. Urgency is not spend approval.

## Layout

- `platform/` - the public FastAPI app, pricing, clipping, shorts, and drama
  code.
- `modal-worker/` - private Modal generation and audio workers.
- `worker-kaggle/` - Kaggle worker kernels and manifests.
- `motion/`, `workflows/`, `vendor/` - composition, workflow, and vendored
  assets.
- `scratch/check_*.py` - the regression and pin suite. Many files under
  `scratch/` are historical proofs and probes, not production entry points.
- `BUILD-LOG.md` - shipped-work history.
- `BUSINESS-RULES.md` - business rules. Where an old dated note conflicts
  with newer code, tests, or commit history, the newer record wins.

## Pricing and safety

Prices are computed in `platform/pricing.py`, not typed into pages. Public
pricing and config responses must not expose raw provider costs, margins,
routes, or provider names. Generation cost is checked before dispatch, and
an account must never be served more generation cost than it has paid net of
payment fees, subject to the stricter limits in code.

Provider accounts are pay-as-you-go. Do not add subscriptions or providers
whose purchased credits expire, except a specifically recorded exception.

## Verification

Run the check files relevant to a change, and the full suite before a ship.
A deploy is not verified from source pins alone. It needs a live fetch of the
exact surfaces touched, rendered with a real owner session where the surface
requires one, checking the markers a user would actually see.

Known baseline on 2026-12-11: 121 checks passed and 1 pre-existing
`check_scope_build` spoken-line item failed identically on pristine
`origin/main`.

## Repository discipline

- `main` is the deployed lineage. Start new work from current
  `origin/main`, not an old local worktree.
- Do not commit secrets, credentials, generated build output, or proof junk.
- Do not merge stale branches wholesale. Check whether their work was already
  cherry-picked or ported, and whether later pricing, auth, or product rules
  supersede it.
- A push is not a deploy. Deploy and spend need their own authorization.
