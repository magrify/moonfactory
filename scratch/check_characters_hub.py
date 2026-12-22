"""Characters hub checks. Local only, no generation or spend."""
import sys
from pathlib import Path
ROOT=Path(__file__).parent.parent; sys.path.insert(0,str(ROOT/"platform"))
import app as m
S=(ROOT/"platform/app.py").read_text()
assert m.CHARACTER_TRAINING_READY is True
assert m.clean_character_profile({"name":"Nova","description":"Host","voice":"af_heart"})["voice"]=="af_heart"
for bad in ({"name":""},{"name":"x","voice":"clone"},{"name":"x","description":"x"*501}):
    try: m.clean_character_profile(bad); raise AssertionError(bad)
    except ValueError: pass
c={"elements":[{"id":"a","kind":"outfit","name":"Red coat","description":"Long red coat"}]}
assert m.picked_character_elements(c,["a","a"])==c["elements"]
try: m.picked_character_elements(c,["other"]); raise AssertionError("isolation")
except ValueError: pass
assert "Red coat" in m.character_element_prompt("Walk",c["elements"])
# Real caps: references fit, prompt only gets no pictures.
urls=[str(i) for i in range(20)]
fitted=m.adapt_character_references("seedance",urls,2,3)
assert len(fitted)==min(20,m.ref_caps_for("seedance")[0]-2)
assert m.adapt_character_references("grok_unc",urls)==[]
assert m.character_adaptation("grok_unc")=="prompt_only"
assert m.character_adaptation("seedance")=="references"
for frag in ('id="characters"','/api/characters/{character_id}/image/{index}',
 'Cache-Control": "private, no-store','/api/characters/{character_id}/images',
 '/api/characters/{character_id}/elements','/api/characters/{character_id}/sheets',
 "character-portrait-price","ec-portrait-price","Exact portrait price",
 "Your setup is still here","pickedElementIds('ec-character-elements')",
 "training is paused until a model can use it","No character yet. Make one here.",
 "job.get(\"user_id\") != user[\"id\"]","No facial recognition template"):
    assert frag in S, frag
# Account states share one product path. Signed out requires a
# user, free is paid gated, paid and owner use is_paid. Owner
# only changes raw cost in existing quote paths.
char=S[S.index("# -- characters"):S.index("# -- jobs",S.index("# -- characters"))]
assert "require_user" in char and "characters are a paid feature" in char
assert "is_owner" not in char.split("def train_character")[0]
assert "fal_url" not in S[S.index("def _public_character"):S.index("def _character_paid")].split("hosted_count")[0]
assert "b64" not in S[S.index('"elements": [{'):S.index('"sheet_image_job_id"')].replace('get("b64")','')
# The hub in the panel's design language (Jack, 2026-12-22):
# saved characters as photo cards with name overlays, dashed
# upload areas in place of the native file input, the panel's
# bordered fields, lavender saves, staged photo previews.
import re as _re
hub_html=S[S.index('_CHARACTERS_LIBRARY_HTML = """'):S.index("_CHARACTERS_LIBRARY_JS")]
hub_js=S[S.index("_CHARACTERS_LIBRARY_JS"):S.index("def _library_html")]
for frag in ('class="charupload" id="lib-char-drop"',
 'class="charupload" id="lib-add-drop"',
 'class="charupload" id="lib-element-drop"',
 'id="lib-char-stage"','id="lib-add-stage"','id="lib-element-stage"',
 'class="libfield" id="lib-char-name"','class="libfield" id="lib-char-desc"',
 'class="libfield" id="lib-edit-desc"','class="libfield" id="lib-char-voice"',
 'class="charcreate" id="lib-char-save"',
 'class="libbtn" id="lib-char-update"','class="libbtn" id="lib-add-photos"',
 'class="libbtn" id="lib-element-save"',
 '#characters input.libfile{display:none}',
 '#characters .libchargrid','#characters .libmanage',
 '#characters .libthumb','#characters .libbtn',
 'linear-gradient(105deg,#d6c6ff,#b89dff)'):
    assert frag in hub_html, frag
# No visible native file input in the section: every file
# input the hub carries is the hidden picker behind a
# dashed zone, and the old bare inputs are gone.
file_tags=_re.findall(r'<input[^>]*type="file"[^>]*>', hub_html)
assert len(file_tags)==3 and all('class="libfile"' in t for t in file_tags), file_tags
for gone in ('<input id="lib-char-files" type="file"',
 '<input id="lib-add-files" type="file"',
 '<input id="lib-element-file" type="file"'):
    assert gone not in hub_html, gone
for frag in ("libDropZone('lib-char-drop', 'lib-char-files', 'create', 10)",
 "libDropZone('lib-add-drop', 'lib-add-files', 'add', 10)",
 "libDropZone('lib-element-drop', 'lib-element-file', 'element', 1)",
 'e.dataTransfer.files','libStaged','libRenderStage',
 'charFilesFrom(libStaged.create, 10)','charFilesFrom(libStaged.add, 10)',
 'charFilesFrom(libStaged.element, 1)',
 "'charcard libcard'",'libchargrid',"'charmeta'",'libmanage',
 'libMarkSelected()'):
    assert frag in hub_js, frag
assert "img.style.cssText = 'width:120px;height:120px" not in hub_js
print("characters hub checks pass")
