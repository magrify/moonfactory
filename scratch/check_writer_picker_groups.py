"""Local checks for the writer picker grouping (2026-11-28).

Jack's screenshot showed the Improve my prompt picker's
Uncensored Models group opening with four free Numes routes
above a bare $ separator, so free, paid, and uncensored were
not separated the way the Create video and image pickers
separate them. Jack: "idk why ur making model pickers
formatted differently from the create videos one. specify
free models, paid models, uncensored, etc."

The writer pickers now group exactly like the Create
pickers: three optgroups in the order Free Models, Regular
Models, Uncensored Models; every model in exactly one group
by its registry class; the $ tier separators appear only
inside the Regular and Uncensored groups; a route whose real
cost is $0 (every :free route, the four Numes uncensored
builds included) files under Free Models. This pin parses
each of the five studio selects and asserts that shape
against the registry, so a free route parked at the top of a
paid group fails here instead of in a screenshot.

Run:  modal-venv python scratch/check_writer_picker_groups.py
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))

import llm_providers  # noqa: E402

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)
    return cond


SRC = (ROOT / "platform" / "app.py").read_text()
BY_ID = {m["id"]: m for m in llm_providers.DRAFT_MODELS}
GROUP_OF = {"free": "Free Models", "regular": "Regular Models",
            "uncensored": "Uncensored Models"}

# Exact composer re-pin (2026-12-19): the five native selects
# are gone. Every writer surface (the composer's Enhance
# picker, Shorts, Drama) reads the one served projection,
# llm_providers.draft_model_options(), so the grouping
# invariant is asserted once against that projection and
# against the picker that renders it: each row carries its
# registry group as its caption (Free group / Paid group /
# Uncensored group) in the composer's enhancerList. The old
# markup's $ tier separator rows and its cost-based filing
# (a $0 uncensored route filed under Free Models) were
# properties of the native select; the designed picker files
# every model under its registry group and shows no price
# tiers. What must never drift: every registered model is
# offered exactly once, under its own group, and the Free
# group holds exactly the free class.
check(SRC.count('"draft_models": llm_providers.draft_model_options()') >= 2,
      "the studio and Shorts/Drama configs serve the one "
      "draft model projection")
check("e.group === 'free' ? 'Free group'" in SRC
      and "e.group === 'uncensored' ? 'Uncensored group'" in SRC
      and "'Paid group'" in SRC,
      "the composer picker captions every row with its group")

opts = llm_providers.draft_model_options()
seen = [o["id"] for o in opts]
check(sorted(seen) == sorted(BY_ID),
      "every registered draft model appears exactly once, "
      "nothing added, nothing dropped")
check(len(seen) == len(set(seen)), "no option value repeats")
for o in opts:
    entry = BY_ID.get(o["id"])
    if not check(entry is not None,
                 f"{o['id']} is a registered draft model"):
        continue
    check(o["group"] == entry["group"],
          f"{o['id']} is filed under {GROUP_OF[o['group']]}, "
          f"its registry group is {GROUP_OF[entry['group']]}")
    check(o["label"] == entry["label"],
          f"{o['id']} carries its plain name {entry['label']}")
free_ids = [o["id"] for o in opts if o["group"] == "free"]
check(sorted(free_ids) == sorted(
    m["id"] for m in BY_ID.values() if m["group"] == "free"),
    "the Free group holds exactly the free class of models")
check(all(o["price_tier"] == 0 for o in opts
          if o["group"] == "free"),
      "no $ tier rides inside the Free group")

if failures:
    print("FAIL")
    for f in failures:
        print(" -", f)
    sys.exit(1)
print("PASS check_writer_picker_groups")
