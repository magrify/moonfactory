"""Meta/TikTok app wiring probe (2026-12-30): the key NAMES
present in the moonfactory-providers secret, names only —
values are never read out. Used to sequence the Meta app
credential merge after the concurrent TikTok merge and to
verify all ten new names coexist at the end.

MODAL SPEND: NONE AUTHORIZED.

Usage:
  modal run scratch/meta_apps_names_probe_app.py
"""

import os

import modal

app = modal.App("moonfactory-meta-apps-names-probe")
image = modal.Image.debian_slim(python_version="3.12")

SKIP_PREFIXES = ("MODAL_", "LC_", "LANG")


@app.function(
    image=image,
    secrets=[modal.Secret.from_name("moonfactory-providers")],
    timeout=120,
)
def probe() -> dict:
    names = sorted(
        name for name in os.environ
        if not name.startswith(SKIP_PREFIXES))
    return {"count": len(names), "names": names}


@app.local_entrypoint()
def main():
    import json

    print(json.dumps(probe.remote(), indent=2))
