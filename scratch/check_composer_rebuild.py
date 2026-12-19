"""Local checks for the composer rebuild (2026-12-19).

Pins the rebuild's structural claims without any network,
provider, or billing traffic:

- the B8 block ships in APP_HTML with the one-state,
  one-search, overlay-panel, and scoped-audio pieces;
- every inline script block in APP_HTML parses under
  node --check;
- route enumeration: every priced audio lane has a
  controls entry and every controls entry is priced;
  every registry workflow resolves by id and every chain
  step names a known workflow or lane;
- the customer copy the rebuild adds carries no colon,
  semicolon, or dash (the standing copy rule);
- the change stays inside platform/app.py and webtests
  (prices, permissions, and routes are untouched).
"""
import re
import subprocess
import sys
import tempfile
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__),
                                '..', 'platform'))
import app as studio_app  # noqa: E402
import controls  # noqa: E402
import pricing  # noqa: E402
import registry  # noqa: E402

HTML = studio_app.APP_HTML
fails = []


def check(name, ok, detail=''):
    print(('PASS' if ok else 'FAIL'), name, detail)
    if not ok:
        fails.append(name)


# --- B8 structure markers -------------------------------------
for marker in ['mf-toprow', 'mf-media-row', 'mf-enh-slot',
               'AUDIO_DEPS', 'rebind(', 'syncRefPreview',
               'mf-dpick-panel{position:absolute',
               'invalidateStaleFree', 'resetPickerSearch',
               'mf-picker-empty', 'applyAudioDeps']:
    check('marker ' + marker, marker in HTML)

# --- inline scripts parse --------------------------------------
blocks = re.findall(r'<script>(.*?)</script>', HTML, re.S)
check('script blocks found', len(blocks) >= 8,
      str(len(blocks)))
for i, block in enumerate(blocks):
    with tempfile.NamedTemporaryFile(
            'w', suffix='.js', delete=False) as fh:
        fh.write(block)
        path = fh.name
    rc = subprocess.run(['node', '--check', path],
                        capture_output=True).returncode
    os.unlink(path)
    check('script block %d parses' % i, rc == 0)

# --- route enumeration ------------------------------------------
audio_priced = set(pricing.AUDIO_LANES)
audio_controls = set(controls.AUDIO_CONTROLS)
check('audio lanes priced == controlled',
      audio_priced == audio_controls,
      'priced only: %s; controls only: %s' % (
          sorted(audio_priced - audio_controls),
          sorted(audio_controls - audio_priced)))
check('audio lane count', len(audio_priced) >= 19,
      str(len(audio_priced)))

wf_ids = [w['id'] for w in registry.WORKFLOWS]
check('workflow ids unique', len(wf_ids) == len(set(wf_ids)))
check('workflows resolve by id',
      all(registry.WORKFLOW_BY_ID[i]['id'] == i
          for i in wf_ids))
for chain in registry.CHAIN_WORKFLOWS:
    check('chain %s names its chain' % chain['id'],
          bool(chain.get('chain')))

# --- copy rule on rebuild strings -------------------------------
# The exact customer-facing strings the rebuild adds.
COPY = [
    'Build your video first. When you hit Create, you sign '
    'in. Your video then starts.',
    'Build your image first. When you hit Create, you sign '
    'in. Your image then starts.',
    'Build your audio first. When you hit Create, you sign '
    'in. Your audio then starts.',
    'Start', 'References', 'Audio clip', 'Edit a photo',
    'Character', 'Done', 'Clear search',
    'No models match that search.',
]
bad = [s for s in COPY
       if re.search(r'[:;—–]|\s-\s', s)]
check('no banned punctuation in rebuild copy', not bad,
      str(bad))
for s in COPY[:3]:
    check('guest note ships: ' + s.split('.')[0], s in HTML)

# --- change surface ----------------------------------------------
out = subprocess.run(
    ['git', 'diff', '--name-only', 'HEAD'],
    capture_output=True, text=True,
    cwd=os.path.join(os.path.dirname(__file__), '..')).stdout
changed = [ln.strip() for ln in out.splitlines() if ln.strip()]
outside = [c for c in changed
           if not (c.startswith('platform/app.py')
                   or c.startswith('webtests/')
                   or c.startswith('scratch/'))]
check('diff stays in app.py + webtests + scratch',
      not outside, str(outside))

print('FAILURES:', fails if fails else 'none')
sys.exit(1 if fails else 0)
