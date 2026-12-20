"""Stickman explainer checks (2026-12-16).

One original composition only template. Fixed shapes and escaped
words. No customer code, upload, voice, outside asset, network,
generation, or spend in these checks.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))
import app as m  # noqa: E402
import mcp_server  # noqa: E402

APP = (ROOT / "platform" / "app.py").read_text()
assert m.HF_TEMPLATES["stickman"] == {
    "name": "Stickman explainer", "duration": 12.0,
    "fields": ("headline", "points")}
assert "stickman" not in m.FORGE3D_TEMPLATES
assert mcp_server.EXPLAINER_TEMPLATES[-1] == "stickman"
assert len(mcp_server.EXPLAINER_TEMPLATES) == 23

body = {"headline": "How booking works",
        "points": "Pick your dates\nSee the full price\n"
                  "Book in minutes\nGet your confirmation",
        "color": "#6366f1"}
wide = m.hf_clean_fields("stickman", body)
assert wide["aspect_ratio"] == "16:9"
assert m.hf_template_duration("stickman", wide) == 12.0
html = m.build_hf_composition("stickman", wide)
assert html == m.build_hf_composition("stickman", dict(wide))
for frag in ('data-duration="12"', 'data-width="1920"',
             'data-height="1080"', "stick-figure",
             "stick-marker-3", "stick-point-3",
             "How booking works", "Get your confirmation",
             'attr: { x2:', "gsap.timeline"):
    assert frag in html, frag
for banned in ("<img", "<audio", "http://", "https://", "fetch(",
               "eval(", "innerHTML", "Math.random", "Date.now"):
    assert banned not in html, banned

tall = m.hf_clean_fields("stickman", {**body, "aspect_ratio": "9:16",
                                      "points": "Start here\nFinish there"})
html = m.build_hf_composition("stickman", tall)
assert 'data-width="1080"' in html and 'data-height="1920"' in html
assert "stick-point-1" in html and "stick-point-2" not in html

evil = m.build_hf_composition("stickman", m.hf_clean_fields(
    "stickman", {"headline": "<b>Hi</b>",
                 "points": "<script>x</script>\nSafe & sound"}))
assert "<script>x</script>" not in evil
assert "&lt;script&gt;" in evil and "Safe &amp; sound" in evil

def refused(changes):
    try:
        m.hf_clean_fields("stickman", {**body, **changes})
    except ValueError:
        return True
    return False

assert refused({"headline": "x" * 61})
assert refused({"headline": ""})
assert refused({"points": "Only one"})
assert refused({"points": "a\nb\nc\nd\ne"})
assert refused({"points": "x" * 65 + "\nTwo"})
assert refused({"aspect_ratio": "1:1"})
assert refused({"color": "red"})

for frag in ("{ id: 'stickman', name: 'Stickman explainer' }",
             "stickman: 'motion-fields-stickman'",
             # Exact composer re-pin (2026-12-19): the static
             # field block is gone; the entry's fields render
             # from its field table and its points ride the
             # prompt box through TPL_PROMPT_KEY.
             "stickman: [['headline', 'Headline', 'text']]",
             "stickman: 'points'",
             "model === 'stickman'",
             "payload.aspect_ratio = keyRaw(p, 'aspect_ratio') || '16:9';",
             "Twelve seconds, no voice."):
    assert frag in APP, frag
assert APP.count("{ id: 'stickman'") == 1
# The stickman entry takes no upload: it has no entry in the
# composer upload table.
_upload = APP[APP.index("const TPL_UPLOAD = {"):APP.index("};",
          APP.index("const TPL_UPLOAD = {"))]
assert "stickman" not in _upload
print("stickman template checks pass")
