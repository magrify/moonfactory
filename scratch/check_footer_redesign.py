"""Footer redesign (Jack, 2026-12-22): "improve our footer to
be like theirs too ours is messy looking. dont forget or leave
out any of the nonduplicate footer links."

The footer now follows the Higgsfield structure in Moonfactory
colors: a contained band of tidy link columns grouped by kind
(Product, Resources, Legal) beside the brand lockup, a bottom
row inside the band with the Dallas address on the left and
the socials on the right, then a separate darker utility bar
carrying the centered copyright line and the utility links.

This check pins, for EVERY footer the app serves (info,
studio, gallery, library):

- the full pre-redesign link inventory, deduplicated: every
  href below must be present in every footer, and the studio
  footer must keep its i18n ids and its Cookie Settings
  button (the standalone shells keep the /cookie-settings
  link, as before);
- the new structure: .foot-band, .foot-cols with the three
  labelled columns, .foot-base (address left, socials right),
  .foot-bar holding .foot-copy and the .foot-row2 utility nav;
- the shared CSS: the band/column/bar rules exist in _CSS,
  the utility nav wraps and centers (the old flat row clipped
  off the left edge of Jack's screenshot), and the phone rule
  stacks the columns to two;
- the copyright line stays centered on one line with the
  dofollow Magrify anchor (the standing rule from fix batch 3).

Run:  python3 scratch/check_footer_redesign.py
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = (ROOT / "platform" / "app.py").read_text()

fails = []


def check(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL:", msg)


# The deduplicated pre-redesign inventory (label, href). Every
# entry must survive in every footer.
INVENTORY = [
    ("Pricing", "/pricing"),
    ("Characters", "/library#characters"),
    ("Explore", "/gallery"),
    ("Gallery", "/gallery"),
    ("API docs", "/api-docs"),
    ("Acceptable use", "/acceptable-use"),
    ("Support", "/support"),
    ("Magrify (copyright)", "https://magrify.com"),
    ("Help center", "/help"),
    ("Cookie Notice", "/cookie-notice"),
    ("Terms", "/terms"),
    ("Privacy", "/privacy"),
    ("Affiliate Terms", "/affiliate-terms"),
    ("Report a vulnerability", "/security"),
    ("X social", "https://x.com/moonfactoryapp"),
]
ADDR = "539 W Commerce St Suite 4805, Dallas, TX 75208"

# Collect the four footers. Three are contiguous markup; the
# library footer is string-concatenated around the logo
# variable, so its source form carries escaped quotes —
# unescape every block and dedupe.
footers = [f.replace('\\"', '"')
           for f in re.findall(r"<footer>.*?</footer>", APP, re.S)
           if "foot-brand" in f]
check(len(footers) == 4,
      f"expected 4 footers (info, studio, gallery, library), "
      f"found {len(footers)}")

for i, f in enumerate(footers):
    for label, href in INVENTORY:
        check(f'href="{href}"' in f,
              f"footer {i} lost inventoried link {label} ({href})")
    check(ADDR in f, f"footer {i} lost the Dallas address")
    check("English" in f and "foot-lang" in f,
          f"footer {i} lost the language item")
    check("Cookie Settings" in f,
          f"footer {i} lost the Cookie Settings item")
    check('class="foot-copy"' in f or "foot-copy" in f,
          f"footer {i} lost the copyright line")
    # Structure: band, columns, base row, utility bar.
    for cls in ("foot-band", "foot-cols", "foot-brandcol",
                "foot-base", "foot-bar", "foot-row2"):
        check(cls in f, f"footer {i} lacks the .{cls} structure")
    check(f.count('class="foot-col"') == 3,
          f"footer {i} does not carry exactly three link columns")
    for head in ("Product", "Resources", "Legal"):
        check(f'<span class="foot-head">{head}</span>' in f,
              f"footer {i} lacks the {head} column header")
    # The base row orders address before socials.
    check(f.index("foot-addr") < f.index("foot-social"),
          f"footer {i} base row is not address-then-socials")
    # The bar orders the copyright line before the utility nav.
    check(f.index("foot-copy") < f.index("foot-row2"),
          f"footer {i} bar is not copyright-then-utility")
    check("nofollow" not in f, f"footer {i} carries a nofollow")

# The studio footer keeps its i18n ids and button behaviors.
studio = next(f for f in footers if 'id="foot-pricing"' in f)
for fid in ("foot-pricing", "foot-characters", "foot-explore",
            "foot-gallery", "foot-api", "foot-aup", "foot-support",
            "foot-rights", "foot-company-pre", "foot-company-post",
            "foot-lang", "foot-lang-flag", "foot-lang-name",
            "foot-help", "foot-cookie-notice", "foot-cookie-settings",
            "foot-terms", "foot-privacy", "foot-affiliate",
            "foot-report"):
    check(f'id="{fid}"' in studio, f"studio footer lost id {fid}")
check('<button type="button" class="foot-linkbtn" '
      'id="foot-cookie-settings">' in studio,
      "studio Cookie Settings is no longer the preferences button")

# Shared CSS structure in _CSS.
for rule in (".foot-band{max-width:1280px",
             ".foot-cols{display:grid",
             "grid-template-columns:1.5fr 1fr 1fr 1fr",
             ".foot-col{display:flex;flex-direction:column",
             ".foot-head{",
             ".foot-base{display:flex",
             "justify-content:space-between",
             ".foot-bar{background:rgba(255,255,255,.025)"):
    check(rule in APP, f"shared CSS lost the rule: {rule}")
links_rule = re.search(r"\.foot-links\{([^}]*)\}", APP)
check(links_rule and "flex-wrap:wrap" in links_rule.group(1)
      and "justify-content:center" in links_rule.group(1),
      "the utility nav no longer wraps centered (the overflow "
      "in Jack's screenshot)")
check("footer{max-width:960px" not in APP,
      "the old narrow stacked footer rule is still present")
phone = re.search(r"@media\(max-width:740px\)\{(.*?)\n    \}",
                  APP, re.S)
check(phone is not None
      and ".foot-cols{grid-template-columns:1fr 1fr}" in phone.group(1),
      "the phone rule no longer stacks the footer columns")

# Copyright: centered, one line, dofollow (fix batch 3 rule).
rules = re.findall(r"\.foot-copy\{([^}]*)\}", APP)
check(rules and "align-self:center" in rules[0]
      and "text-align:center" in rules[0]
      and "white-space:nowrap" in rules[0],
      "the copyright line lost its centered one-line rule")

if fails:
    print(f"check_footer_redesign: {len(fails)} failure(s)")
    sys.exit(1)
print(f"check_footer_redesign: PASS ({len(footers)} footers, "
      f"{len(INVENTORY)} inventoried links each, "
      "Higgsfield-pattern structure)")
