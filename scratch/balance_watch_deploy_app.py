"""Balance-watch deploy driver (2026-12-30): uploads the
Worker's src/index.js through the Cloudflare API from
inside this function, where the scoped balance-watch token
lives. The token never leaves the function and no secret
value is read or returned: the script's current bindings
are read back from its settings (names and types only,
secret values are never exposed there) and sent back with
the upload, so the Worker secrets, the D1 binding and the
email binding all carry over untouched. Cron schedules
live outside the script upload and are read back after to
prove they are intact.

MODAL SPEND: NONE AUTHORIZED.

Usage:
  uvx modal run scratch/balance_watch_deploy_app.py
"""

import modal

app = modal.App("moonfactory-balance-watch-deploy")
image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install("requests")
    .add_local_file(
        "workers/balance-watch/src/index.js", "/index.js")
)

ACCT = "aff44214f8aed10a50ec3d37dd56265a"
WORKER = "moonfactory-balance-watch"
BASE = f"https://api.cloudflare.com/client/v4/accounts/{ACCT}"


@app.function(
    image=image,
    secrets=[modal.Secret.from_name("moonfactory-balance-watch")],
    timeout=300,
)
def deploy() -> dict:
    import json
    import os

    import requests

    token = os.environ["CF_BALANCE_WATCH_TOKEN"]
    headers = {"Authorization": f"Bearer {token}"}
    out = {}

    settings = requests.get(
        f"{BASE}/workers/scripts/{WORKER}/settings",
        headers=headers, timeout=30)
    out["settings_status"] = settings.status_code
    body = settings.json() if settings.status_code == 200 else {}
    bindings = (body.get("result") or {}).get("bindings") or []
    out["bindings_before"] = [
        {"name": b.get("name"), "type": b.get("type")}
        for b in bindings]

    with open("/index.js", "rb") as fh:
        code = fh.read()
    metadata = {
        "main_module": "index.js",
        "compatibility_date": "2026-12-01",
        "bindings": bindings,
    }
    resp = requests.put(
        f"{BASE}/workers/scripts/{WORKER}",
        headers=headers,
        files={
            "metadata": (None, json.dumps(metadata),
                         "application/json"),
            "index.js": ("index.js", code,
                         "application/javascript+module"),
        },
        timeout=120)
    out["deploy_status"] = resp.status_code
    try:
        out["deploy_success"] = resp.json().get("success")
    except Exception:
        out["deploy_success"] = None

    after = requests.get(
        f"{BASE}/workers/scripts/{WORKER}/settings",
        headers=headers, timeout=30)
    abody = after.json() if after.status_code == 200 else {}
    out["bindings_after"] = [
        {"name": b.get("name"), "type": b.get("type")}
        for b in (abody.get("result") or {}).get("bindings") or []]

    sched = requests.get(
        f"{BASE}/workers/scripts/{WORKER}/schedules",
        headers=headers, timeout=30)
    sbody = sched.json() if sched.status_code == 200 else {}
    out["schedules"] = (sbody.get("result") or {}).get("schedules")

    root = requests.get(
        "https://moonfactory-balance-watch.mute-sky-66a2.workers.dev/",
        timeout=30)
    out["root_status"] = root.status_code
    out["root_text"] = root.text[:60]
    return out


@app.local_entrypoint()
def main():
    import json

    print(json.dumps(deploy.remote(), indent=2))
