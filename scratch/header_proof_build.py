"""Build the served shell + assets for the header proof
from this tree's app.py, reusing the studio library
check's config fixture byte for byte."""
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
src = (ROOT / "scratch" / "check_studio_library_picker.py").read_text()
m = re.search(r"FIXTURE_CONFIG_JSON = r'''(.*?)'''", src, re.S)
assert m, "config fixture not found"
(work / "config.json").write_text(m.group(1))
print("built", work)
