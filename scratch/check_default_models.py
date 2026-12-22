"""Dec 4 Create defaults. Local source and catalog checks only."""
import re
import sys
from pathlib import Path
ROOT=Path(__file__).parent.parent; sys.path.insert(0,str(ROOT/"platform"))
import app as m
S=(ROOT/"platform/app.py").read_text()
assert any(x["id"]=="seedance" and x["label"]=="Seedance 2.5" for x in m.MODELS)
for frag in ("const DEFAULT_VIDEO_MODEL = 'seedance';",
 "const DEFAULT_IMAGE_MODEL = 'nano_banana_pro';",
 # Exact composer re-pin (2026-12-19): the picker is built
 # from the served catalog, so the Seedance 2.5 entry reaches
 # it through the catalog builder below (the MODELS assert
 # above pins the id and label it carries).
 "VIDEOS.push({ pid: m.id, name: m.label, kind: 'video',",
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
# idempotency, the one Clone upload entry, and the five
# Clip and template upload slots, never a model pick or
# default. The slots reach storage through one shared
# helper under a variable key, so the variable is allowed
# only inside that helper, only while the slot keys are
# exactly the five approved ones, only while every caller
# hands it a slot's own key, and only while the entry shape
# (a digest, an upload id or one in-flight attempt, and an
# expiry, nothing else) stays pinned by the upload cache
# check that runs it.
_slots=S[S.index("const MF_UPLOAD_SLOTS = {"):]
_slots=_slots[:_slots.index("\n};")]
assert dict(re.findall(r"^  (\w+): \{ store: '([^']+)'", _slots, re.M)) == {
 "clip": "mf-clip-upload",
 "captions": "mf-template-captions-upload",
 "presenter": "mf-template-presenter-upload",
 "showcase3d": "mf-template-showcase3d-upload",
 "laptopreveal": "mf-template-laptopreveal-upload"}, _slots
_shape=(ROOT/"scratch/check_clip_template_upload_cache.py").read_text()
assert "'digest,expires,uploadId'" in _shape and "'attempt,digest,expires'" in _shape
_at=S.index("function mfStoredUpload(store) {")
_helper=S[_at:S.index("function mfDeadUpload", _at)]
_helper_local=[x for x in _helper.splitlines() if "localStorage" in x]
assert _helper_local and all(re.search(r"localStorage\.(getItem|setItem|removeItem)\(store[,)]", x) for x in _helper_local), _helper_local
_local=[x for x in S.replace(_helper, "", 1).splitlines() if "localStorage" in x]
# Perf round 3 exception (2026-12-18): 'mf-config' lines are
# also allowed. The exception is narrow by construction: the
# stored value is the anonymous /api/config payload, identical
# for every visitor, holding no model pick, no default and no
# account data, read once at boot when under five minutes old
# and overwritten by the fresh fetch on every load. The guard
# above still bars every other key, and the two call sites are
# counted exactly so a third cannot slip in under the key.
# Exact composer exception (2026-12-19): the approved
# reference composer autosaves the working draft under
# 'moonfactory-draft' and the Library draft list under
# 'moonfactory-library-drafts'. A draft holds the in-progress
# prompt, settings and the selected entry index of an
# unfinished creation; it is not a stored default. The
# DEFAULT_VIDEO_MODEL / DEFAULT_IMAGE_MODEL constants above
# remain the only defaults, they are never written to
# storage, and a first visit with no draft still opens on
# them for signed out, free, paid and owner alike.
# QA audit follow-up exception (2026-12-20): 'mf-use-prompt'
# and 'mf-reuse-job' are one-shot handoffs, not storage. A
# tap on Explore's Use prompt or a library card's Reuse
# settings writes the record, the studio reads it once at
# boot and removes it in the same step. Neither key holds
# a model pick or a default, and a first visit with
# neither key still opens on the constants above.
# Higgsfield parity exception (2026-12-22): 'mf-lang' is
# the language switcher's stored UI language. It holds a
# language code only, no model pick, no default and no
# account data, and a first visit with no key still opens
# on the constants above in English.
assert _local and all("mf-create-attempts" in x or "mf-config" in x
                      or "moonfactory-draft" in x
                      or "moonfactory-library-drafts" in x
                      or "mf-use-prompt" in x
                      or "mf-reuse-job" in x
                      or "mf-lang" in x
                      for x in _local), _local
assert S.count("localStorage.getItem('mf-config')") == 1
assert S.count("localStorage.setItem('mf-config'") == 1
assert S.count("const EC_UPLOAD_HOME = { store: 'mf-clone-upload' };") == 1
# No caller names a key of its own: home is the one slot
# lookup, Clone reads its one named home, and the two
# direct clears read a slot's own key.
_calls=S
for _def in ("function mfStoredUpload(store)",
             "function mfSaveUpload(store, entry)",
             "function mfClearUpload(store)",
             "function mfUploadRefused(home, digest, e)"):
    assert _def in _calls, _def
    _calls=_calls.replace(_def, "", 1)
assert set(re.findall(r"mf(?:Stored|Save|Clear)Upload\(([^,)]+)", _calls)) == {
 "home.store", "MF_UPLOAD_SLOTS.clip.store",
 "MF_UPLOAD_SLOTS[d.body.template].store", "EC_UPLOAD_HOME.store"}
assert set(re.findall(r"mfUploadRefused\(([^,)]+)", _calls)) == {"home", "EC_UPLOAD_HOME"}
assert S.count("const home = MF_UPLOAD_SLOTS[slot];") == 1 and S.count("const home") == 1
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
