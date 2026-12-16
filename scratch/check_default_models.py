"""Dec 4 Create defaults. Local source and catalog checks only."""
import sys
from pathlib import Path
ROOT=Path(__file__).parent.parent; sys.path.insert(0,str(ROOT/"platform"))
import app as m
S=(ROOT/"platform/app.py").read_text()
assert any(x["id"]=="seedance" and x["label"]=="Seedance 2.5" for x in m.MODELS)
for frag in ("const DEFAULT_VIDEO_MODEL = 'seedance';",
 "const DEFAULT_IMAGE_MODEL = 'nano_banana_pro';",
 '<option value="seedance">Seedance 2.5</option>',
 "const keep = sel.value || DEFAULT_VIDEO_MODEL;",
 "const keep = sel.value || DEFAULT_IMAGE_MODEL;",
 "selectCatalogModel(b.model || DEFAULT_VIDEO_MODEL);",
 "Paid model. Payment or a free model at Generate.",
 "if (paidCreatePick(d)) { showPayOrFree(d); return; }",
 "Your work stays here.", "Choose free", "openPanel('panel-billing')"):
    assert frag in S, frag
assert "sel.value || SHORTS_ID" not in S
assert "$('model').value = 'wan2.2'" not in S
assert "o.disabled = !paid" not in S
# Local storage holds only in-flight create attempts for
# idempotency and the one in-flight Clone upload entry,
# never a model pick or default.
_local=[x for x in S.splitlines() if "localStorage" in x]
assert _local and all("mf-create-attempts" in x or "mf-clone-upload" in x for x in _local), _local
assert any("mf-create-attempts" in x for x in _local) and any("mf-clone-upload" in x for x in _local), _local
# Session storage holds only an in-flight portrait or sheet
# attempt, never a model pick or default.
assert "mf-' + name" in S and "'mf-sheet'" in S
# Signed out, free, paid, and owner all read the same defaults.
# Only paid_customer changes price and Generate. Owner pricing
# stays in existing raw cost quote paths.
defaults=S[S.index("const DEFAULT_VIDEO_MODEL"):S.index("const DEFAULT_VIDEO_MODEL")+170]
assert "currentUser" not in defaults and "is_owner" not in defaults
assert "if (!currentUser || !currentUser.paid_customer) { q.textContent = ''; return; }" in S
assert "p === 'mf1' ? DEFAULT_VIDEO_MODEL" in S
assert S.count("paidCreatePick(d)") >= 2
print("default model checks pass")
