"""Balance-watch deploy driver (2026-12-30): uploads the
Worker's src/index.js through the Cloudflare API from
inside this function, where the scoped balance-watch token
lives. The token never leaves the function and no secret
value is returned. The script upload API demands a text
for every secret binding (error 10021 otherwise), so each
secret binding read back from the script settings is
filled from the moonfactory-providers store, which is
where those Worker secrets were copied from in the first
place. RUN_KEY exists only as a Worker secret, so it is
rotated to a fresh value minted inside the function, the
same treatment the dry run driver gives it. If any other
secret name is missing from the store the deploy aborts
before uploading, so no secret can be wiped by accident.
The D1 and email bindings pass through from the settings
read back. Cron schedules live outside the script upload
and are read back after to prove they are intact.

MODAL SPEND: NONE AUTHORIZED.

Usage:
  modal run scratch/balance_watch_deploy_app.py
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
    secrets=[modal.Secret.from_name("moonfactory-providers"),
             modal.Secret.from_name("moonfactory-balance-watch")],
    timeout=300,
)
def deploy() -> dict:
    import json
    import os
    import secrets as pysecrets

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

    missing = []
    for b in bindings:
        if b.get("type") != "secret_text":
            continue
        name = b.get("name")
        if name == "RUN_KEY":
            b["text"] = pysecrets.token_urlsafe(32)
        elif os.environ.get(name):
            b["text"] = os.environ[name]
        else:
            missing.append(name)
    out["secrets_filled"] = [
        b.get("name") for b in bindings
        if b.get("type") == "secret_text"]
    if missing:
        out["aborted_missing_in_store"] = missing
        return out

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
        dbody = resp.json()
        out["deploy_success"] = dbody.get("success")
        out["deploy_errors"] = dbody.get("errors")
        out["deploy_messages"] = dbody.get("messages")
    except Exception:
        out["deploy_success"] = None
        out["deploy_errors"] = resp.text[:400]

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
