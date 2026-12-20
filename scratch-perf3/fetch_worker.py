import sys, urllib.request, urllib.error
sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
from dynamic_credentials import add_surrogate_to_request
url = ("https://api.cloudflare.com/client/v4/accounts/"
       "aff44214f8aed10a50ec3d37dd56265a/workers/scripts/moonfactory-app-proxy")
req = urllib.request.Request(url, method="GET")
add_surrogate_to_request(req, "custom.cloudflare", entry_name="access_token",
                         allowed_hosts=("api.cloudflare.com",))
with urllib.request.urlopen(req, timeout=60) as resp:
    data = resp.read()
    print("content-type:", resp.headers.get("Content-Type"), file=sys.stderr)
open("/tmp/live_worker.txt", "wb").write(data)
print("bytes:", len(data))
