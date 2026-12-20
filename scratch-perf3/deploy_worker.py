#!/usr/bin/env python3
"""Upload the moonfactory-app-proxy Worker via the Cloudflare
API, using the stored custom.cloudflare credential through
the dynamic-credentials surrogate helper (same pattern as
the connector's cf_api.py). Multipart module upload;
metadata mirrors the live script settings read beforehand
(compatibility_date 2025-06-01, no bindings, standard).
"""
import json
import sys
import urllib.error
import urllib.request
import uuid

sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
from dynamic_credentials import add_surrogate_to_request, read_json_response

API = "https://api.cloudflare.com/client/v4"
ACCOUNT = "aff44214f8aed10a50ec3d37dd56265a"
SCRIPT = "moonfactory-app-proxy"
WORKER_JS = ("/home/hatch/workspace/moonfactory-deploy-wave-20261218/"
             "cloudflare/moonfactory-app-proxy/worker.js")

metadata = {"main_module": "worker.js",
            "compatibility_date": "2025-06-01",
            "bindings": [], "usage_model": "standard"}
boundary = "----mf" + uuid.uuid4().hex
body = b""
def part(name, ctype, data):
    global body
    body += ("--" + boundary + "\r\n"
             'Content-Disposition: form-data; name="' + name +
             '"; filename="' + name + '"\r\n'
             "Content-Type: " + ctype + "\r\n\r\n").encode()
    body += data + b"\r\n"
part("metadata", "application/json", json.dumps(metadata).encode())
part("worker.js", "application/javascript+module",
     open(WORKER_JS, "rb").read())
body += ("--" + boundary + "--\r\n").encode()

url = API + "/accounts/" + ACCOUNT + "/workers/scripts/" + SCRIPT
req = urllib.request.Request(url, data=body, method="PUT")
add_surrogate_to_request(req, "custom.cloudflare",
                         entry_name="access_token",
                         allowed_hosts=("api.cloudflare.com",))
req.add_header("Content-Type",
               "multipart/form-data; boundary=" + boundary)
try:
    with urllib.request.urlopen(req, timeout=120) as resp:
        result = read_json_response(resp)
except urllib.error.HTTPError as e:
    print("HTTP", e.code, e.read().decode("utf-8", "replace")[:2000],
          file=sys.stderr)
    raise SystemExit(1)
print("success:", result.get("success"))
print("errors:", result.get("errors"))
