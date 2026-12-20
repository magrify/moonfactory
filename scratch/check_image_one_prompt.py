#!/usr/bin/env python3
"""Image shows one prompt, and an edit lane its own instruction.

The exact sliced studio mode and image size functions run in
node against a fake page. The video prompt, its label, count,
and Improve my prompt block step aside in Image. Text to
image keeps the image form prompt. An edit lane keeps only
its instruction box. No network, Modal, provider, generation,
render, upload, payment, or spend.
"""
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
SRC = (ROOT / "platform" / "app.py").read_text()
failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)


def js_fn(name):
    start = SRC.index(f"function {name}(")
    depth = 0
    for i in range(SRC.index("{", start), len(SRC)):
        if SRC[i] == "{":
            depth += 1
        elif SRC[i] == "}":
            depth -= 1
            if not depth:
                return SRC[start:i + 1]
    raise AssertionError(name)


check(SRC.count('id="prompt"') == 1,
      "the page carries more than one prompt")
# Exact composer re-pin (2026-12-19): there are no separate
# image generation and image edit prompt boxes. The one
# shared prompt box serves every mode, and the image body
# builder reads it for generation and edit lanes alike, so
# exactly one prompt is ever usable at a time.
check(SRC.count('id="image-gen-prompt"') == 0
      and SRC.count('id="image-edit-prompt"') == 0,
      "the page carries separate image prompt boxes")
check("{ prompt: s.text, image_model: x.pid, image_size: sizeStr }" in SRC,
      "the image body does not read the one shared prompt")
check(SRC.count("? $('image-edit-prompt').value : "
                "$('image-gen-prompt').value;") == 2,
      "image quote or create stopped reading its own boxes")
for frag in (
        "promptHelp('image-gen-prompt', 'image-draft-model'",
        "promptHelp('image-edit-prompt', 'image-edit-draft-model'",
        "const DEFAULT_VIDEO_MODEL = 'seedance';",
        "const DEFAULT_IMAGE_MODEL = 'nano_banana_pro';",
        "body.character_id = $('image-character').value;",
        "pickedElementIds('image-character-elements')"):
    check(frag in SRC, f"image wiring moved {frag}")

if not shutil.which("node"):
    failures.append("node is missing, the frontend went unrun")
else:
    script = r"""
const els = new Map();
function el(id) {
  if (!els.has(id)) els.set(id, { id, style: {}, value: '',
    textContent: '', className: '', placeholder: '', children: [],
    multiple: false,
    set innerHTML(v) { this.children = []; },
    get innerHTML() { return ''; },
    appendChild(c) { this.children.push(c); },
    closest() { return el('model-row'); } });
  return els.get(id);
}
function $(id) { return el(id); }
const document = {
  querySelector(sel) { return el('q:' + sel); },
  createElement(tag) { return { tag, value: '', textContent: '' }; },
};
let imageMode = false, lane = null;
let imageRefDataUrls = [], imageRefDataUrl = null;
function buildImageModels() {}
function syncMagi2UI() {}
function updateModelUI() {}
function imageLane() { return lane; }
function syncImagePromptCap() {}
function renderImageControls() {}
function refreshImageQuote() {}
""" + js_fn("buildImageSizes") + "\n" + js_fn("setImageMode") + r"""
const bad = [];
const want = (c, m) => { if (!c) bad.push(m); };
const shown = id => $(id).style.display !== 'none';
const visiblePrompts = () => [
  shown('prompt'),
  shown('image-opts') && shown('image-gen-prompt-wrap'),
  shown('image-opts') && shown('image-edit-wrap'),
].filter(Boolean).length;

// Text to image. The whole video prompt block is gone and
// the image form prompt is the one usable prompt.
lane = { id: 'nano_banana_pro', sizes: ['1K'],
         inputs: { references: 2 } };
setImageMode(true);
buildImageSizes();
for (const id of ['prompt', 'prompt-count', 'prompt-help-wrap',
                  'magi2-tools', 'magi2-refs', 'dropzone'])
  want(!shown(id), id + ' stayed in Image');
want($('q:label[for="prompt"]').style.display === 'none',
     'the video Prompt label stayed in Image');
want(shown('image-opts') && shown('image-gen-prompt-wrap')
     && !shown('image-edit-wrap') && visiblePrompts() === 1,
     'text to image does not show exactly its own prompt');
want(shown('image-character-wrap') && shown('image-ref-wrap'),
     'character or reference picks vanished with the prompt');

// An edit lane swaps in its instruction box alone.
lane = { id: 'edit', sizes: [], edit: true, inputs: {} };
buildImageSizes();
want(!shown('image-gen-prompt-wrap') && shown('image-edit-wrap')
     && !shown('prompt') && visiblePrompts() === 1,
     'an edit lane does not show only its instruction box');

// Back to Video, the video prompt and its help return and
// the image form goes away whole.
setImageMode(false);
want(shown('prompt') && shown('prompt-count')
     && shown('prompt-help-wrap') && !shown('image-opts')
     && $('q:label[for="prompt"]').style.display === ''
     && visiblePrompts() === 1,
     'Video did not get its own prompt back alone');
if (bad.length) { console.log('BAD ' + JSON.stringify(bad)); process.exit(1); }
console.log('node image one prompt ok');
"""
    out = subprocess.run(["node", "-e", script],
                         capture_output=True, text=True)
    check(out.returncode == 0,
          f"node image prompt block: {out.stdout} {out.stderr}")

if failures:
    print("FAIL check_image_one_prompt")
    for failure in failures:
        print(" -", failure)
    sys.exit(1)
print("PASS check_image_one_prompt")
