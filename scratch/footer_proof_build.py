"""Build the served shells for the footer proof from this
tree's app.py: the studio shell + its hashed assets, one
info page (Terms, which rides _INFO_FOOTER), the gallery
shell, the library shell (string-concatenated footer), and
the API docs page (the #agents anchor). The config served
to the studio is the live /api/config captured beside
this build when present, so the deep-link checks run
against the real catalog; otherwise the picker fixture."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "platform"))
import app  # noqa: E402

work = Path(sys.argv[1])
work.mkdir(parents=True, exist_ok=True)
(work / "shell.html").write_text(
    app._split_studio_shell(app.APP_HTML, app.APP_ETAG))
for name, (body, _mt) in app._STUDIO_ASSETS.items():
    (work / name).write_bytes(body)
(work / "terms.html").write_text(app.TERMS_HTML)
(work / "gallery.html").write_text(app.GALLERY_HTML)
(work / "library.html").write_text(app.LIBRARY_HTML)
(work / "apidocs.html").write_text(app.API_DOCS_HTML)
live = ROOT / "scratch" / ".work" / "mfconfig.json"
if live.exists():
    (work / "config.json").write_bytes(live.read_bytes())
    print("config: live capture")
else:
    src = (ROOT / "scratch" / "check_studio_library_picker.py").read_text()
    m = re.search(r"FIXTURE_CONFIG_JSON = r'''(.*?)'''", src, re.S)
    assert m, "config fixture not found"
    (work / "config.json").write_text(m.group(1))
    print("config: fixture")
print("built", work)
