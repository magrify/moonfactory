"""Laptop product reveal checks (2026-12-15).

Original composition only template in Create. No outside scene
code, customer code, repo ingest, or network voice. The optional
screenshot crosses the standard image gate and every job rides
the existing template free count path.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))
import app as m  # noqa: E402

APP = (ROOT / "platform" / "app.py").read_text()
spec = m.HF_TEMPLATES["laptopreveal"]
assert spec == {"name": "Laptop product reveal", "duration": 12.0,
                "fields": ("headline", "subline", "points")}
assert "laptopreveal" not in m.FORGE3D_TEMPLATES

body = {"headline": "Your product, ready to show",
        "subline": "One clear reason to look",
        "points": "Fast to start\nEasy to share\nBuilt for guests",
        "color": "#6366f1"}
wide = m.hf_clean_fields("laptopreveal", body)
assert wide["aspect_ratio"] == "16:9"
html = m.build_hf_composition("laptopreveal", wide)
for frag in ('data-duration="12"', 'data-width="1920"',
             'data-height="1080"', "lap-lid", "lap-point-2",
             "Your product, ready to show", "Built for guests"):
    assert frag in html, frag

tall = m.hf_clean_fields("laptopreveal", {**body, "aspect_ratio": "9:16"})
html = m.build_hf_composition("laptopreveal", tall)
assert 'data-width="1080"' in html and 'data-height="1920"' in html

shot = dict(wide, photo="abc123.png")
html = m.build_hf_composition("laptopreveal", shot)
assert '<img id="lap-shot" src="abc123.png"' in html
for bad in ("../secret.png", "https://example.com/x.png", "x.svg", 'x.png" onerror="x'):
    html = m.build_hf_composition("laptopreveal", dict(wide, photo=bad))
    assert bad not in html and "<img" not in html, bad

evil = m.build_hf_composition("laptopreveal", m.hf_clean_fields(
    "laptopreveal", {"headline": "<b>Hi</b>",
                     "points": "<script>x</script>"}))
assert "<script>x</script>" not in evil
assert "&lt;script&gt;" in evil and "innerHTML" not in evil

def refused(changes):
    try:
        m.hf_clean_fields("laptopreveal", {**body, **changes})
    except ValueError:
        return True
    return False

assert refused({"headline": "x" * 61})
assert refused({"subline": "x" * 91})
assert refused({"points": "a\nb\nc\nd"})
assert refused({"points": "x" * 49})
assert refused({"aspect_ratio": "1:1"})
assert refused({"headline": ""})

for frag in ("{ id: 'laptopreveal', name: 'Laptop product reveal' }",
             "laptopreveal: 'motion-fields-laptopreveal'",
             # Exact composer re-pin (2026-12-19): the static
             # field block and its photo input are gone; the
             # composer renders the entry's fields from its
             # field table and its upload from the upload table.
             "laptopreveal: [['headline', 'Title', 'text'], "
             "['subline', 'Subtitle', 'text'], "
             "['points', 'Key points', 'longtext']]",
             "laptopreveal: 'Screenshot'",
             "model === 'laptopreveal'", "needsLaptopUpload",
             'template_id == "laptopreveal" and body.get("upload_id")',
             "classify_input_images", "stamp_input_verdict(job, laptop_verdict)",
             'job["template"] == "laptopreveal" and job.get("upload_path")',
             '"1920x1080"', "reserve_free_slot(user)",
             "count_generation(user)"):
    assert frag in APP, frag

# Customer words added for this entry carry none of the banned
# punctuation shapes. Values and code are not customer copy.
# Exact composer re-pin (2026-12-19): the entry's customer
# words are its field table line and its upload label now.
start = APP.index("laptopreveal: [['headline'")
block = APP[start:APP.index("\n", start)]
block += APP[APP.index("laptopreveal: 'Screenshot'") - 40:
             APP.index("laptopreveal: 'Screenshot'") + 30]
for banned in ("—", "AI powered", "seamless"):
    assert banned not in block, banned
print("laptop reveal checks pass")
