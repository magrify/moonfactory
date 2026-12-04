"""Local checks for the 2026-11-26 competitive pass.

The teardown (~/workspace/sinclip/competitive-teardown-2026-11-26.md)
found two surface losses that cost nothing to close:

- the Create surface never stated the value facts that win
  the valuable axis (5 free clips, paid clips carry no
  watermark, balance never expires, finished videos stay in
  the library), while
  FrameHush's homepage leads with its price claim and
  Higgsfield's pricing page leads with its plans;
- the competitive win over Higgsfield was invisible at the
  moment of decision: the quote line gave our exact price
  but never the comparison, even though /api/pricing
  already publishes a Higgsfield effective figure per lane.

Pins:

Correction (2026-12-03, wellmade audit): the strip originally
read "Five free clips to start, and no watermark", which
paired the no-watermark claim with the free clips. The code
burns a watermark into every free-tier job (_process_file,
watermark=bool(job["free_tier"])), the Terms say free clips
are watermarked, and the paywall pane on the same page says
the same. Paid lanes are never watermarked. The strip now
attaches the claim to the paid clips, where it is true.

Superseded in part (2026-12-04): Jack ruled the studio
carries too much unnecessary text, and the value strip was
removed from the Create tab outright, with the composer
note and the per model description paragraphs. The strip
pins below now pin its absence; the Higgsfield comparison
pins stand.

- the studio HTML no longer carries the value strip
  (removed 2026-12-04, see above);
- the quote path appends the Higgsfield comparison only
  from the published per lane figures, only when the
  Higgsfield figure for the picked model and resolution
  is above our sell figure, and never for flat per clip
  lanes, whose per second figures are a worst case
  ceiling rather than a per clip comparison.

No Modal calls, no network, no paid generation.

Run:  modal-venv python scratch/check_competitive_surface.py
"""

import pathlib
import sys

APP = pathlib.Path(__file__).resolve().parent.parent / "platform" / "app.py"
SRC = APP.read_text(encoding="utf-8")

failures = []


def pin(cond, label):
    if cond:
        print("ok   -", label)
    else:
        failures.append(label)
        print("FAIL -", label)


pin('id="value-strip"' not in SRC
    and "Five free clips to start" not in SRC
    and 'id="composer-note"' not in SRC
    and 'id="model-note"' not in SRC,
    "value strip, composer note and model note are gone "
    "(Jack, 2026-12-04: too much unnecessary text)")

pin("Higgsfield would charge about $" in SRC,
    "quote path carries the Higgsfield comparison line")
pin("lane.higgsfield_effective_cents_per_second" in SRC
    and "lane.sell_cents_per_second" in SRC,
    "comparison reads the published per lane figures, nothing invented")
pin("hfRate > sellRate" in SRC,
    "comparison shows only where the Higgsfield figure is above ours")
pin("fr.cost_basis === 'flat_per_clip'" in SRC,
    "flat per clip lanes are excluded from the per second comparison")

if failures:
    print("\n%d pin(s) failed" % len(failures))
    sys.exit(1)
print("\nall competitive surface pins pass")
