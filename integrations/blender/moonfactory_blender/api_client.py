"""The Moonfactory API client behind the Blender add-on.

Pure Python on purpose. Nothing in this file imports Blender,
so the whole client is exercised by the tests in
integrations/blender/tests with the HTTP layer stubbed. The
Blender side (__init__.py) only renders, calls these
functions, and shows the results.

Every call carries the customer's own Moonfactory API key as
a Bearer token, against the same /api/v1 surface the website
documents. Jobs are polled, never webhooked, because the API
offers no callback.
"""

import base64
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_BASE_URL = "https://moonfactory.app"

RUNNING_STATUSES = ("queued", "running")
DONE_STATUS = "done"
ERROR_STATUSES = ("error", "failed")


class ApiError(Exception):
    """One refused or failed API call, in the API's own words
    whenever it gave any."""

    def __init__(self, status, detail):
        super().__init__(detail)
        self.status = status
        self.detail = detail


def _urllib_opener(method, url, headers, body):
    """The real transport: one blocking HTTP call. Returns
    (status, raw bytes); a refused call still returns its
    status and body so the caller can read the detail."""
    request = urllib.request.Request(url, data=body, method=method)
    for name, value in headers.items():
        request.add_header(name, value)
    try:
        with urllib.request.urlopen(request, timeout=180) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()
    except urllib.error.URLError as exc:
        raise ApiError(0, "could not reach Moonfactory. "
                          "Check your connection and try again.")


class MoonfactoryClient:
    """One customer's Moonfactory account, through their key.

    opener is the transport, a callable taking
    (method, url, headers, body bytes) and returning
    (status, raw bytes). Tests pass a fake; Blender runs get
    urllib.
    """

    def __init__(self, api_key, base_url=DEFAULT_BASE_URL,
                 opener=None, sleeper=None):
        self.api_key = (api_key or "").strip()
        self.base_url = (base_url or DEFAULT_BASE_URL).rstrip("/")
        self._opener = opener or _urllib_opener
        self._sleep = sleeper or time.sleep

    # -- transport ------------------------------------------------

    def _raw(self, method, path, body=None):
        if not self.api_key:
            raise ApiError(401, "paste your Moonfactory API key first")
        headers = {"Authorization": f"Bearer {self.api_key}"}
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        return self._opener(method, self.base_url + path, headers, data)

    def _call(self, method, path, body=None):
        status, raw = self._raw(method, path, body)
        parsed = {}
        if raw:
            try:
                parsed = json.loads(raw.decode("utf-8")) or {}
            except (ValueError, UnicodeDecodeError):
                parsed = {}
        if status >= 400:
            detail = parsed.get("detail") if isinstance(parsed, dict) \
                else ""
            raise ApiError(
                status, detail or f"Moonfactory answered {status}")
        return parsed

    # -- the catalog ------------------------------------------------

    def get_catalog(self):
        return self._call("GET", "/api/v1/models")

    @staticmethod
    def video_models(catalog):
        """(id, label) for every video lane the picker offers."""
        return [(entry.get("id"), entry.get("label") or entry.get("id"))
                for entry in catalog.get("models") or []
                if entry.get("id")]

    @staticmethod
    def threed_models(catalog):
        """(id, label) for the word driven 3D lanes. The
        picture lanes need a hosted picture address, which
        this add-on does not send, so they stay out of its
        picker."""
        return [(entry.get("id"), entry.get("label") or entry.get("id"))
                for entry in catalog.get("threed_models") or []
                if entry.get("id") and entry.get("kind") == "text"]

    # -- video previz -------------------------------------------------

    def create_video_job(self, model, prompt, png_bytes):
        """One video job whose first frame is this PNG render."""
        body = {
            "model": model,
            "prompt": prompt,
            "start_image_png_b64":
                base64.b64encode(png_bytes).decode("ascii"),
        }
        return self._call("POST", "/api/v1/jobs", body)

    # -- 3D -----------------------------------------------------------

    def quote_threed(self, model, prompt):
        body = {"threed_model": model, "prompt": prompt}
        return self._call("POST", "/api/v1/3d/quote", body)

    def create_threed_job(self, model, prompt):
        body = {"threed_model": model, "prompt": prompt}
        return self._call("POST", "/api/v1/3d", body)

    def make_threed(self, model, prompt):
        """Quote first, then submit the unchanged body, the
        same order the website's own flow teaches."""
        quote = self.quote_threed(model, prompt)
        created = self.create_threed_job(model, prompt)
        return quote, created

    # -- jobs -----------------------------------------------------------

    def get_job(self, job_id):
        return self._call("GET", f"/api/v1/jobs/{job_id}")

    def wait_for_job(self, job_id, on_status=None,
                     interval_seconds=5.0, max_polls=240):
        """Poll one job to its end. Returns the finished job
        record; a failed job raises ApiError with the job's
        own error words."""
        for _ in range(max_polls):
            job = self.get_job(job_id)
            status = job.get("status") or ""
            if on_status:
                on_status(status)
            if status == DONE_STATUS:
                return job
            if status in ERROR_STATUSES:
                raise ApiError(0, job.get("error")
                               or "the job failed on Moonfactory")
            self._sleep(interval_seconds)
        raise ApiError(0, "the job is still running. "
                          "Find it later in your Moonfactory library.")

    def download_job_file(self, job_id, dest_path):
        """The finished job's file, written to dest_path."""
        status, raw = self._raw("GET", f"/api/v1/jobs/{job_id}/file")
        if status >= 400:
            detail = ""
            try:
                detail = (json.loads(raw.decode("utf-8")) or {}
                          ).get("detail") or ""
            except (ValueError, UnicodeDecodeError):
                detail = ""
            raise ApiError(
                status, detail or f"Moonfactory answered {status}")
        dest = Path(dest_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(raw)
        return dest
