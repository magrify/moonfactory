"""Fix batch 3 (2026-12-19): the footer copyright line is
CENTERED on every page that carries it.

History, because this line has been ordered three ways in
two days: fix batch 2 (2026-12-18) added the line at the
footer's bottom right on the strength of a question Jack
asked about whether the line was needed at all; the bottom
right placement was never his order. Shown the live result,
he corrected it in plain words: "fucking center it." So the
line sits centered, on one unbroken line, with Magrify as a
plain dofollow link, on all four footers.

The four footers (studio, info, gallery, library) all ride
one shared rule: studio and library ride APP_HTML, the info
pages are built with _CSS by _info_page, and GALLERY_HTML
includes _CSS the same way. This check pins that structure:

- the one .foot-copy rule in _CSS centers the line
  (align-self:center and text-align:center on the column
  flex footer) and keeps white-space:nowrap;
- no other .foot-copy alignment rule anywhere in app.py
  re-rights or re-lefts it;
- every footer markup in the file carries the exact line
  with the Magrify anchor and no rel attribute at all;
- the phone rule still shrinks the line instead of
  wrapping it.

The measured position (center within a few px of the
footer container's center, one line, at 393 and 1440) is
pinned in the browser by the fixbatch spec's two footer
tests.

Run:  mf-venv python scratch/check_footer_center.py
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = (ROOT / "platform" / "app.py").read_text()

LINE = ("&copy; 2026 Moonfactory. All rights reserved. "
        'A <a href="https://magrify.com">Magrify</a> company')
fails = []


def check(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


# The shared rule centers the line and never wraps it.
rules = re.findall(r"\.foot-copy\{([^}]*)\}", APP)
check(len(rules) >= 1, "no .foot-copy rule found")
main_rule = rules[0]
check("align-self:center" in main_rule,
      f".foot-copy is not centered on the cross axis: {main_rule}")
check("text-align:center" in main_rule,
      f".foot-copy text is not centered: {main_rule}")
check("white-space:nowrap" in main_rule,
      f".foot-copy lost its one-line rule: {main_rule}")
check("flex-end" not in main_rule and "text-align:right" not in main_rule,
      f".foot-copy still carries the bottom-right treatment: {main_rule}")
for extra in rules[1:]:
    check("font-size" in extra and "align" not in extra,
          f"unexpected extra .foot-copy rule: {extra}")

# The phone rule shrinks the line to fit rather than wrap.
phone = re.search(r"@media\(max-width:740px\)\{(.*?)\n    \}", APP, re.S)
check(phone is not None and ".foot-copy{font-size:10.5px}" in phone.group(1),
      "the phone footer rule no longer shrinks the line to fit")

# Every footer in the file carries the exact line, the
# dofollow Magrify anchor, and no rel attribute.
footers = [f for f in re.findall(r"<footer>.*?</footer>", APP, re.S)
           if "foot-brand" in f]
check(len(footers) >= 4,
      f"expected at least 4 footers, found {len(footers)}")
for i, f in enumerate(footers):
    check(LINE in f, f"footer {i} does not carry the exact line")
    check("nofollow" not in f, f"footer {i} carries a nofollow")

# All four pages ride the one shared stylesheet: _info_page
# and GALLERY_HTML include _CSS, and the library page is
# built out of APP_HTML itself.
check("_CSS\n        + _INFO_CSS" in APP,
      "_info_page no longer includes the shared _CSS")
check("+ _CSS" in APP.split("GALLERY_HTML = (", 1)[1].split(")", 1)[0]
      or "_CSS" in APP[APP.index("GALLERY_HTML = ("):APP.index("GALLERY_HTML = (") + 400],
      "GALLERY_HTML no longer includes the shared _CSS")
check("S = APP_HTML" in APP,
      "_library_html no longer builds from APP_HTML")

# The footer brand lockup is the header lockup (Jack, fix
# batch 3): same 27px mark, same wordmark split and colors.
# The .foot-brand rule mirrors .logo, and every size rule
# that steps .logo down names .foot-brand alongside it, so
# the two track at every width.
brand = re.search(r"\.foot-brand\{([^}]*)\}", APP)
check(brand is not None, "no .foot-brand rule found")
if brand:
    b = brand.group(1)
    check("font-weight:800" in b and "color:var(--ink)" in b,
          f".foot-brand does not mirror the header lockup: {b}")
    check("var(--gray)" not in b,
          f".foot-brand still wears the gray-lavender: {b}")
check(".foot-brand em{font-style:normal;color:var(--accent-bright)}"
      in APP, ".foot-brand lost the header's em accent rule")
for sel in (".logo,.foot-brand{font-size:1.44rem",
            ".wordmark,.logo,.foot-brand{font-size:1.26rem",
            ".logo,.foot-brand{font-size:1.22rem",
            ".logo,.foot-brand{font-size:1.08rem"):
    check(sel in APP, f"lockup size rule missing .foot-brand: {sel}")
for i, f in enumerate(footers):
    if "+ logo" in f:
        # The library footer is built from the header's own
        # logo variable: pin that it rides unshrunk.
        check("replace('width=\"27\" height=\"27\"'" not in f
              and 'width="20" height="20"' not in f,
              f"footer {i} (library) still shrinks the mark")
    else:
        check('<svg width="27" height="27"' in f,
              f"footer {i} mark is not the header's 27px")
    check("<span>Moon<em>factory</em></span>" in f,
          f"footer {i} wordmark lacks the header's split")
check('width="20" height="20"' not in "".join(footers),
      "a footer still carries the shrunk 20px mark")

if fails:
    print(f"check_footer_center: {len(fails)} failure(s)")
    sys.exit(1)
print(f"check_footer_center: PASS ({len(footers)} footers, "
      "one centered shared rule)")
