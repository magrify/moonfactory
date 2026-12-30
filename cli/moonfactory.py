#!/usr/bin/env python3
"""Moonfactory command line client.

Standard library only. It speaks to the remote MCP endpoint with
the same customer API key the website mints, so the CLI, agents,
the customer API, and the website all spend the one account
balance through the one set of cores. Finished files download
from the customer API with the same key.

    export MOONFACTORY_API_KEY=mf_live_...
    moonfactory.py models --kind video --query seedance
    moonfactory.py balance
    moonfactory.py characters
    moonfactory.py character quote --name Mia --image-job JOB_ID
    moonfactory.py character create --name Mia --image-job JOB_ID
    moonfactory.py character create --name Mia --photo one.jpg --photo two.jpg
    moonfactory.py character update CHARACTER_ID --description "Red coat"
    moonfactory.py character element CHARACTER_ID --kind outfit --name "Red coat"
    moonfactory.py quote video --request '{"model": "seedance",
        "prompt": "A paper boat crosses a pond at dawn",
        "duration_seconds": 5, "resolution": "720p"}'
    moonfactory.py create video --request-file job.json
    moonfactory.py jobs --section videos --offset 50
    moonfactory.py job JOB_ID --download clip.mp4
    moonfactory.py workflows list
    moonfactory.py workflows plan ad --subject "a steel bottle"
    moonfactory.py workflows run ad --subject "a steel bottle"
    moonfactory.py plan scenes --brief "A bottle fills at a spring. A hiker drinks at the summit."
    moonfactory.py plan reference --input-file shots.json
    moonfactory.py plan explainer --template explainer --fields '{"headline":"Why it works","points":"Fast\\nSimple"}'
    moonfactory.py plan reverse-prompt --description "A red boat at dawn"
    moonfactory.py template quote --template explainer --fields '{"headline":"Why it works","points":["Fast","Simple"],"sfx":"subtle"}'
    moonfactory.py template render --template explainer --fields-file fields.json
    moonfactory.py template render --template captions --file clip.mp4 --fields '{"caption":"Watch this"}'
    moonfactory.py assembly quote JOB_ID JOB_ID
    moonfactory.py assembly create JOB_ID JOB_ID
    moonfactory.py short options
    moonfactory.py short quote --script-file script.txt
    moonfactory.py short create --input-file short.json
    moonfactory.py clip options
    moonfactory.py clip quote --file long-video.mp4
    moonfactory.py clip create --upload-id UPLOAD_ID
    moonfactory.py clone quote --source-job-id JOB_ID --character-id CHARACTER_ID
    moonfactory.py clone create --source-job-id JOB_ID --character-id CHARACTER_ID --model seedance

Planning charges nothing and creates nothing. Planned jobs carry
exact quotes when asked, and each one is created on its own with
the create command's approval shape. There is no batch run.

Template renders cost 0 balance cents and one generation. They
still quote first and need the same clear approval. Assembly
finishes your own clips for 0 cents and no generation count.

Spend safety: create and workflows run always quote first and
print the exact cents. Interactively they ask before creating.
Non interactively they refuse unless --yes and --max-cents are
both given, and the server still checks the signed quote token,
the ceiling, and the idempotency key.
"""

import argparse
import hashlib
import http.client
import json
import math
import mimetypes
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

DEFAULT_BASE = "https://moonfactory.app"

# Waits before each lost response replay of one approved
# create, so two retries at most. Only a call already carrying
# a signed quote token and an idempotency key ever replays.
_APPROVED_CREATE_RETRY_DELAYS = (0.5, 1.0)
_GATEWAY_STATUSES = (502, 503, 504)


class CliError(Exception):
    pass


def _drop(path):
    try:
        os.unlink(path)
    except OSError:
        pass


class _TransportError(CliError):
    """No answer arrived at all: the connection failed, timed
    out, or died mid answer. Kept apart from a server refusal,
    because only this shape may replay an approved create."""


class _MultipartBody:
    """One file part, read in chunks instead of held in memory."""

    def __init__(self, head, handle, tail):
        self._parts = [head, handle, tail]
        self._index = 0

    def read(self, size=-1):
        if size is None or size < 0:
            chunks = []
            while True:
                chunk = self.read(1024 * 1024)
                if not chunk:
                    return b"".join(chunks)
                chunks.append(chunk)
        while self._index < len(self._parts):
            part = self._parts[self._index]
            if isinstance(part, bytes):
                chunk, self._parts[self._index] = part[:size], part[size:]
            else:
                chunk = part.read(size)
            if chunk:
                return chunk
            self._index += 1
        return b""

    def close(self):
        self._parts[1].close()


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Never carry the customer key to another origin.

    Finished files can redirect to signed storage. urllib
    keeps Authorization across hosts by default, which would
    hand that storage the customer's Moonfactory key. Same
    scheme and host keeps it. Anything else drops it.
    """

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(
            req, fp, code, msg, headers, newurl)
        if new is None:
            return None
        old = urllib.parse.urlsplit(req.full_url)
        target = urllib.parse.urlsplit(new.full_url)
        if (old.scheme.lower(), old.netloc.lower()) != (
                target.scheme.lower(), target.netloc.lower()):
            new.remove_header("Authorization")
        return new


def _upload_attempt(scope, key):
    """The upload half of one user named attempt.

    Only a key the user supplied names an upload, scoped so
    the create key itself never rides another claim. No key
    keeps the exact old upload. Nothing is stored here, and
    a file is never deduped by its name or size alone.
    """
    if not key:
        return None
    return hashlib.sha256(
        (scope + "-upload\0" + str(key)).encode()).hexdigest()


class Client:
    def __init__(self, base, api_key, opener=None, sleep=None):
        self.base = base.rstrip("/")
        self.api_key = api_key
        self._open = opener or urllib.request.build_opener(
            _SafeRedirectHandler()).open
        self._sleep = sleep or time.sleep
        self._id = 0

    def _request(self, method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(
            self.base + path, data=data, method=method,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
                "MCP-Protocol-Version": "2025-11-25",
            })
        try:
            try:
                with self._open(request, timeout=120) as response:
                    return response.status, response.read()
            except urllib.error.HTTPError as exc:
                return exc.code, exc.read()
        except urllib.error.URLError as exc:
            raise _TransportError(
                f"could not reach {self.base}: {exc.reason}")
        except (OSError, http.client.HTTPException) as exc:
            # A timeout or a connection lost mid answer can
            # arrive raw instead of wrapped in a URLError.
            raise _TransportError(
                f"could not reach {self.base}: {exc}")

    def call(self, tool, arguments=None):
        self._id += 1
        payload = {
            "jsonrpc": "2.0", "id": self._id, "method": "tools/call",
            "params": {"name": tool, "arguments": arguments or {}},
        }
        # One approved create whose answer was lost may replay,
        # and so may one keyed character element. Nothing
        # else may. The server claims a create key before its
        # core runs and stores an element key with the element,
        # so the same key and request can only replay that
        # attempt, never create, charge, or add twice. The
        # payload above is built once and resent exactly,
        # never with a fresh key. Quotes and reads carry no
        # token and key, uploads never pass through here, and
        # a refusal the server actually answered is an
        # answer, not a lost one.
        replayable = bool(
            isinstance(arguments, dict)
            and arguments.get("idempotency_key")
            and (arguments.get("quote_token")
                 or tool == "add_character_element"))
        delays = _APPROVED_CREATE_RETRY_DELAYS if replayable else ()
        unknown_note = (
            f". The outcome is unknown. Keep idempotency key "
            f"{arguments['idempotency_key']} and check your jobs "
            f"before trying that exact attempt again"
            if replayable else "")
        for attempt in range(len(delays) + 1):
            try:
                status, raw = self._request("POST", "/mcp", payload)
            except _TransportError as exc:
                if attempt >= len(delays):
                    if replayable:
                        raise _TransportError(
                            f"{exc}{unknown_note}") from exc
                    raise
                self._sleep(delays[attempt])
                continue
            try:
                message = json.loads(raw or b"{}")
            except Exception:
                message = None
            if not isinstance(message, dict):
                # A gateway page or a cut body, not a tool
                # answer. Gateway statuses and a bare 500 may
                # mean the keyed core already ran, so only
                # those replay the exact payload.
                if (status in _GATEWAY_STATUSES or status == 500) \
                        and attempt < len(delays):
                    self._sleep(delays[attempt])
                    continue
                raise CliError(f"the server answered HTTP {status} "
                               "with a body that is not JSON"
                               + (unknown_note if status >= 500
                                  else ""))
            result = message.get("result")
            result = result if isinstance(result, dict) else {}
            structured = result.get("structuredContent")
            structured = structured if isinstance(
                structured, dict) else {}
            rpc_error = message.get("error")
            rpc_error = rpc_error if isinstance(
                rpc_error, dict) else None
            refused = rpc_error is not None \
                or bool(result.get("isError"))
            internal = status == 500 and rpc_error is not None \
                and rpc_error.get("code") == -32603
            if (((status in _GATEWAY_STATUSES or status == 500)
                    and not refused)
                    or internal) and attempt < len(delays):
                # A 500 internal error is not a refusal. The
                # keyed core may have created the job before
                # the answer died, and the exact replay is
                # how the server reports that one attempt.
                self._sleep(delays[attempt])
                continue
            if status == 401:
                raise CliError("a valid API key is required. Check "
                               "MOONFACTORY_API_KEY")
            if rpc_error is not None:
                raise CliError(str(rpc_error.get("message")
                                   or "the server refused the call")
                               + (unknown_note if internal else ""))
            if result.get("isError"):
                raise CliError(str(structured.get("error")
                                   or "the tool refused the call"))
            if status >= 400:
                raise CliError(f"the server answered HTTP {status}"
                               + (unknown_note if status >= 500
                                  else ""))
            return structured

    def _upload(self, path, endpoint, attempt_key=None):
        """Upload one local file through the customer API.

        The server owns every size, quota, kind, and duration
        check. MCP receives only the returned owned upload id.
        The file streams, so a long Clip source is never held
        whole in memory.
        """
        try:
            handle = open(path, "rb")
            size = os.fstat(handle.fileno()).st_size
        except OSError as exc:
            raise CliError(f"could not read {path}: {exc}")
        name = os.path.basename(path).replace('"', "").replace(
            "\r", "").replace("\n", "") or "upload"
        boundary = "moonfactory-" + uuid.uuid4().hex
        kind = mimetypes.guess_type(name)[0] or "application/octet-stream"
        head = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; '
            f'filename="{name}"\r\n'
            f"Content-Type: {kind}\r\n\r\n").encode()
        tail = f"\r\n--{boundary}--\r\n".encode()
        body = _MultipartBody(head, handle, tail)
        request = urllib.request.Request(
            self.base + endpoint, data=body,
            method="POST", headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": (
                    "multipart/form-data; boundary=" + boundary),
                "Content-Length": str(len(head) + size + len(tail)),
                "Accept": "application/json",
                **({"Idempotency-Key": attempt_key}
                   if attempt_key else {}),
            })
        try:
            try:
                with self._open(request, timeout=300) as response:
                    status, raw = response.status, response.read()
            except urllib.error.HTTPError as exc:
                status, raw = exc.code, exc.read()
            except urllib.error.URLError as exc:
                raise CliError(
                    f"could not reach {self.base}: {exc.reason}")
        finally:
            body.close()
        try:
            result = json.loads(raw or b"{}")
        except Exception:
            result = {}
        if status >= 400 or not result.get("upload_id"):
            raise CliError(str(result.get("detail")
                               or f"the upload answered HTTP {status}"))
        return result

    def upload_template(self, path, attempt_key=None):
        return self._upload(path, "/api/v1/templates/upload",
                            _upload_attempt("template", attempt_key))

    def upload_clip(self, path, attempt_key=None):
        return self._upload(path, "/api/v1/clips/upload",
                            _upload_attempt("clip", attempt_key))

    def upload_character(self, path, attempt_key=None, index=0):
        # One derived key per photo place, so a lost answer
        # on the second photo never reads the first one back
        # and no two photos share a claim.
        return self._upload(
            path, "/api/v1/characters/upload",
            _upload_attempt(f"character-{index}", attempt_key))

    def download(self, job_id, path, what="file"):
        """Stream one finished file to disk (2026-12-16).

        A long video is never held whole in memory. Bytes land
        in a part file beside the target and move over it only
        once the whole answer arrived, so a cut download never
        leaves a short file looking finished and never ruins
        a file already there. A named length must match.
        """
        request = urllib.request.Request(
            self.base + "/api/v1/jobs/"
            + urllib.parse.quote(str(job_id), safe="")
            + ("/gif" if what == "gif" else "/file"),
            method="GET",
            headers={"Authorization": f"Bearer {self.api_key}",
                     "Accept": "*/*"})
        try:
            response = self._open(request, timeout=300)
        except urllib.error.HTTPError as exc:
            response = exc
        except urllib.error.URLError as exc:
            raise _TransportError(
                f"could not reach {self.base}: {exc.reason}")
        except (OSError, http.client.HTTPException) as exc:
            raise _TransportError(
                f"could not reach {self.base}: {exc}")
        with response:
            status = getattr(response, "status", None) \
                or getattr(response, "code", 0)
            if status >= 400:
                try:
                    detail = json.loads(
                        response.read(65536)).get("detail")
                except Exception:
                    detail = None
                raise CliError(str(
                    detail or f"the file answered HTTP {status}"))
            headers = getattr(response, "headers", None) or {}
            try:
                named = int(headers.get("Content-Length"))
            except (TypeError, ValueError):
                named = None
            part = f"{path}.part-{uuid.uuid4().hex}"
            total = 0
            try:
                with open(part, "wb") as handle:
                    while True:
                        chunk = response.read(1024 * 1024)
                        if not chunk:
                            break
                        handle.write(chunk)
                        total += len(chunk)
                if named is not None and total != named:
                    raise CliError(
                        "the download arrived short. Nothing "
                        "was kept. Try again")
                os.replace(part, path)
            except CliError:
                _drop(part)
                raise
            except (OSError, http.client.HTTPException) as exc:
                _drop(part)
                raise CliError(
                    f"the download did not finish: {exc}")
        if what == "gif":
            return {"downloaded_gif": path, "gif_bytes": total}
        return {"downloaded": path, "bytes": total}


def _request_body(args):
    if getattr(args, "request_file", None):
        with open(args.request_file) as handle:
            text = handle.read()
    elif getattr(args, "request", None):
        text = args.request
    else:
        return None
    try:
        body = json.loads(text)
    except Exception as exc:
        raise CliError(f"the request is not valid JSON: {exc}")
    if not isinstance(body, dict):
        raise CliError("the request must be a JSON object")
    return body


def _json_object(text, what):
    try:
        body = json.loads(text)
    except Exception as exc:
        raise CliError(f"the {what} is not valid JSON: {exc}")
    if not isinstance(body, dict):
        raise CliError(f"the {what} must be a JSON object")
    return body


def _input_body(args):
    """Complex planning inputs (beats, shots, overrides) ride in
    one JSON object. Plain flags overlay it, so a script can keep
    a shots file and change one fact per run."""
    if getattr(args, "input_file", None):
        with open(args.input_file) as handle:
            return _json_object(handle.read(), "input")
    if getattr(args, "input", None):
        return _json_object(args.input, "input")
    return {}


def _overlay(body, **flags):
    body.update({key: value for key, value in flags.items()
                 if value is not None})
    return body


def _approve(quoted, args, ask=input, interactive=None):
    """The cents ceiling the person approved, or a refusal.
    Never invents approval: a script must say --yes and name its
    ceiling, a person at a terminal is asked with the exact
    cents in front of them."""
    if not quoted.get("spendable"):
        raise CliError(quoted.get("note")
                       or "this quote cannot be created right now")
    cents = quoted.get("balance_cents", 0)
    if args.yes:
        if args.max_cents is None:
            raise CliError("--yes needs --max-cents, the most "
                           "balance cents you approve")
        if not math.isfinite(float(args.max_cents)) \
                or float(args.max_cents) < 0:
            raise CliError("--max-cents must be a finite cents "
                           "ceiling. Nothing was created")
        if float(args.max_cents) < float(cents):
            raise CliError(f"the quote is {cents} balance cents, "
                           f"above your ceiling of {args.max_cents}. "
                           "Nothing was created")
        return args.max_cents
    if interactive is None:
        interactive = sys.stdin.isatty()
    if not interactive:
        raise CliError("not a terminal. Pass --yes and "
                       "--max-cents. Nothing was created")
    print(json.dumps(quoted, indent=2), file=sys.stderr)
    count = (quoted.get("quote") or {}).get("generation_count")
    extra = f" and {count} generation" if count == 1 else ""
    answer = ask(f"Create this job for {cents} balance cents{extra}? "
                 "[y/N] ").strip().lower()
    if answer not in ("y", "yes"):
        raise CliError("not approved. Nothing was created")
    return cents


def _spend_args(args, quoted, ask=input, interactive=None):
    # Approve first. An unspendable quote carries no token
    # on purpose, and reading the token first turned its
    # plain reason into a KeyError traceback.
    ceiling = _approve(quoted, args, ask, interactive)
    token = quoted.get("quote_token")
    if not isinstance(token, str) or not token:
        raise CliError("the quote came back without its token. "
                       "Nothing was created")
    return {
        "quote_token": token,
        "confirm_spend": True,
        "max_cents": ceiling,
        "idempotency_key": args.idempotency_key or uuid.uuid4().hex,
    }


def run(args, client, ask=input, interactive=None):
    if args.command == "models":
        return client.call("list_models", {
            key: value for key, value in {
                "kind": args.kind, "query": args.query,
                "available_only": args.available_only or None,
                "limit": args.limit, "offset": args.offset,
            }.items() if value is not None})
    if args.command == "model":
        return client.call("get_model", {"model_id": args.model_id})
    if args.command == "balance":
        return client.call("get_balance")
    if args.command == "characters":
        return client.call("list_characters")
    if args.command == "character":
        if args.character_command == "update":
            return client.call("update_character", _overlay(
                {}, character_id=args.character_id, name=args.name,
                description=args.description, voice=args.voice))
        if args.character_command == "element":
            return client.call("add_character_element", _overlay(
                {}, character_id=args.character_id, kind=args.kind,
                name=args.name, description=args.description,
                idempotency_key=(getattr(args, "idempotency_key", None)
                                 or uuid.uuid4().hex)))
        inputs = _overlay(
            _input_body(args), name=args.name,
            description=args.description, voice=args.voice,
            image_job_ids=args.image_job or None,
            upload_ids=args.upload_id or None)
        if args.photo:
            if inputs.get("image_job_ids") or inputs.get("upload_ids"):
                raise CliError(
                    "pass photos, upload ids, or image jobs, not a mix")
            if not 1 <= len(args.photo) <= 10:
                raise CliError("pass one to ten photos")
            inputs["upload_ids"] = [
                client.upload_character(
                    path, getattr(args, "idempotency_key", None),
                    index)["upload_id"]
                for index, path in enumerate(args.photo)]
        if bool(inputs.get("image_job_ids")) == bool(
                inputs.get("upload_ids")):
            raise CliError(
                "pass photos, upload ids, or image jobs, not a mix")
        if not inputs.get("name"):
            raise CliError("pass --name, or one --input object")
        quoted = client.call("quote_character", inputs)
        if args.character_command == "quote":
            return quoted
        return client.call("create_character", {
            **inputs, **_spend_args(args, quoted, ask, interactive)})
    if args.command == "jobs":
        return client.call("list_jobs", {
            key: value for key, value in {
                "limit": args.limit,
                "section": getattr(args, "section", None),
                "offset": getattr(args, "offset", 0) or None,
            }.items() if value is not None})
    if args.command == "job":
        job = client.call("get_job", {"job_id": args.job_id})
        if args.download:
            job = {**job, **client.download(args.job_id,
                                            args.download)}
        if getattr(args, "download_gif", None):
            job = {**job, **client.download(args.job_id,
                                            args.download_gif,
                                            "gif")}
        return job
    if args.command in ("quote", "create"):
        body = _request_body(args)
        if body is None:
            raise CliError("pass --request JSON or --request-file")
        quoted = client.call(f"quote_{args.kind}", {"request": body})
        if args.command == "quote":
            return quoted
        return client.call(f"create_{args.kind}", {
            "request": body,
            **_spend_args(args, quoted, ask, interactive)})
    if args.command == "template":
        body = _input_body(args)
        fields = None
        if args.fields_file:
            with open(args.fields_file) as handle:
                fields = _json_object(handle.read(), "fields")
        elif args.fields:
            fields = _json_object(args.fields, "fields")
        upload_id = getattr(args, "upload_id", None)
        if getattr(args, "file", None) and upload_id:
            raise CliError("pass --file or --upload-id, not both")
        if getattr(args, "file", None):
            upload_id = client.upload_template(
                args.file,
                getattr(args, "idempotency_key", None))["upload_id"]
        inputs = _overlay(body, template=args.template, fields=fields,
                          upload_id=upload_id)
        if not inputs.get("template") or not isinstance(
                inputs.get("fields"), dict) or not inputs["fields"]:
            raise CliError("pass --template and --fields JSON, "
                           "--fields-file, or one --input object")
        quoted = client.call("quote_template", inputs)
        if args.template_command == "quote":
            return quoted
        return client.call("render_template", {
            **inputs, **_spend_args(args, quoted, ask, interactive)})
    if args.command == "assembly":
        inputs = {"job_ids": list(args.job_ids)}
        quoted = client.call("quote_assembly", inputs)
        if args.assembly_command == "quote":
            return quoted
        return client.call("create_assembly", {
            **inputs, **_spend_args(args, quoted, ask, interactive)})
    if args.command == "short":
        if args.short_command == "options":
            return client.call("get_short_options")
        body = _input_body(args)
        script = args.script
        if args.script_file:
            if script:
                raise CliError("pass --script or --script-file, not both")
            with open(args.script_file) as handle:
                script = handle.read()
        inputs = _overlay(body, script=script)
        if not str(inputs.get("script") or "").strip():
            raise CliError("pass --script, --script-file, or "
                           "one --input object with a script")
        quoted = client.call("quote_short", inputs)
        if args.short_command == "quote":
            return quoted
        return client.call("create_short", {
            **inputs, **_spend_args(args, quoted, ask, interactive)})
    if args.command == "clip":
        if args.clip_command == "options":
            return client.call("get_clip_options")
        body = _input_body(args)
        if "duration_seconds" in body:
            # The upload itself prices a Clip. A duration
            # beside it refuses here, before any file goes up.
            raise CliError(
                "duration_seconds is a plain quote on its own. "
                "Leave it out beside a link or an upload")
        upload_id = args.upload_id
        if args.file and upload_id:
            raise CliError("pass --file or --upload-id, not both")
        if args.file:
            upload_id = client.upload_clip(
                args.file,
                getattr(args, "idempotency_key", None))["upload_id"]
        inputs = _overlay(body, upload_id=upload_id)
        if not inputs.get("upload_id"):
            raise CliError("pass --file, --upload-id, or one "
                           "--input object with an upload id")
        quoted = client.call("quote_clip", inputs)
        if args.clip_command == "quote":
            return quoted
        return client.call("create_clip", {
            **inputs, **_spend_args(args, quoted, ask, interactive)})
    if args.command == "clone":
        inputs = _overlay(
            _input_body(args), source_job_id=args.source_job_id,
            character_id=args.character_id,
            character_element_ids=args.element_id or None,
            model=args.model, prompt=args.prompt, mode=args.mode)
        if not inputs.get("source_job_id") \
                or not inputs.get("character_id"):
            raise CliError(
                "pass --source-job-id and --character-id, or "
                "one --input object with both owned ids")
        quoted = client.call("quote_clone", inputs)
        if args.clone_command == "quote":
            return quoted
        return client.call("create_clone", {
            **inputs, **_spend_args(args, quoted, ask, interactive)})
    if args.command == "workflows":
        if args.workflow_command == "list":
            return client.call("list_workflows")
        inputs = {key: value for key, value in {
            "workflow": args.workflow, "subject": args.subject,
            "details": args.details, "format": args.format,
            "request": _request_body(args),
        }.items() if value is not None}
        quoted = client.call("plan_workflow", inputs)
        if args.workflow_command == "plan":
            return quoted
        return client.call("execute_workflow", {
            **inputs, **_spend_args(args, quoted, ask, interactive)})
    if args.command == "plan":
        body = _input_body(args)
        if args.plan_command == "scenes":
            return client.call("plan_scenes", _overlay(
                body, brief=args.brief, scene_count=args.scene_count,
                audience=args.audience, style=args.style,
                call_to_action=args.call_to_action,
                aspect_ratio=args.aspect_ratio,
                quote_scenes=False if args.no_quote else None))
        if args.plan_command == "reference":
            return client.call("breakdown_reference", _overlay(
                body, title=args.title,
                duration_seconds=args.duration_seconds,
                source_job_id=args.source_job_id,
                remake_subject=args.remake_subject,
                aspect_ratio=args.aspect_ratio,
                quote_remake=False if args.no_quote else None))
        if args.plan_command == "explainer":
            return client.call("explainer_spec", _overlay(
                body, template=args.template,
                fields=(_json_object(args.fields, "fields")
                        if args.fields else None)))
        if args.plan_command == "reverse-prompt":
            return client.call("reverse_prompt", _overlay(
                body, description=args.description,
                medium=args.medium, aspect_ratio=args.aspect_ratio,
                quote=True if args.quote else None))
    if args.command == "factory":
        if args.factory_command == "find":
            body = _input_body(args)
            candidates = body.get("candidates")
            if candidates is None and body.get("candidate"):
                candidates = [body["candidate"]]
            return client.call("find_content", _overlay(
                {}, query=args.query, provider=args.provider,
                candidates=candidates))
        if args.factory_command == "judge":
            body = _input_body(args)
            return client.call("judge_content", _overlay(
                body, verdict=args.verdict, why=args.why))
        if args.factory_command == "corpus":
            return client.call("list_corpus")
        if args.factory_command == "script":
            body = _input_body(args)
            idea = body.get("idea") or body
            return client.call("factory_script", {"idea": idea})
        if args.factory_command == "plan":
            body = _input_body(args)
            return client.call("factory_plan", _overlay(
                body, strategy=args.strategy))
        if args.factory_command == "post":
            return client.call("make_post_drafts", _overlay(
                {}, job_id=args.job_id,
                platforms=(args.platforms.split(",")
                           if args.platforms else None),
                caption=args.caption, title=args.title))
        if args.factory_command == "queue":
            return client.call("list_post_queue")
    raise CliError("unknown command")


def _spend_flags(parser):
    parser.add_argument("--yes", action="store_true",
                        help="approve without asking. Needs "
                             "--max-cents")
    parser.add_argument("--max-cents", type=float, default=None,
                        help="the most balance cents you approve")
    parser.add_argument("--idempotency-key", default=None,
                        help="reuse only to retry the identical "
                             "request")


def _upload_key_flag(parser):
    # A quote that uploads first may name that upload, and
    # nothing more. No spend flag rides a quote, the key
    # never reaches the quote call, and nothing is stored.
    parser.add_argument(
        "--idempotency-key", default=None,
        help="name the upload attempt. Reuse it only with "
             "the same files in the same order. The same "
             "key may ride the create that follows")


def _request_flags(parser):
    parser.add_argument("--request", default=None,
                        help="request body as JSON")
    parser.add_argument("--request-file", default=None,
                        help="file holding the request body JSON")


def build_parser():
    parser = argparse.ArgumentParser(
        prog="moonfactory",
        description="Create Moonfactory video and image jobs "
                    "from the command line.")
    parser.add_argument("--base-url",
                        default=os.environ.get(
                            "MOONFACTORY_BASE_URL", DEFAULT_BASE))
    sub = parser.add_subparsers(dest="command", required=True)

    models = sub.add_parser("models", help="list the catalog")
    models.add_argument("--kind", choices=("all", "video", "image"),
                        default="all")
    models.add_argument("--query", default=None)
    models.add_argument("--available-only", action="store_true")
    models.add_argument("--limit", type=int, default=50)
    models.add_argument("--offset", type=int, default=0)

    model = sub.add_parser("model", help="one model's controls")
    model.add_argument("model_id")
    sub.add_parser("balance", help="plan and balance")
    sub.add_parser("characters",
                   help="saved character and element ids")
    character = sub.add_parser(
        "character", help="save or edit one character")
    characters = character.add_subparsers(
        dest="character_command", required=True)
    for name, help_text in (
            ("quote", "check owned pictures. Photos upload first"),
            ("create", "quote, ask, then save one character")):
        command = characters.add_parser(name, help=help_text)
        command.add_argument("--name", default=None)
        command.add_argument("--description", default=None)
        command.add_argument("--voice", default=None,
                             help="a stock voice from characters")
        command.add_argument("--image-job", action="append",
                             default=None,
                             help="one finished image job id. Repeat it")
        command.add_argument("--photo", action="append", default=None,
                             help="one local PNG or JPEG. Repeat it. "
                                  "It uploads first")
        command.add_argument("--upload-id", action="append",
                             default=None,
                             help="one owned photo upload id. Repeat it")
        command.add_argument("--input", default=None)
        command.add_argument("--input-file", default=None)
        if name == "create":
            _spend_flags(command)
        else:
            _upload_key_flag(command)
    update = characters.add_parser(
        "update", help="edit name, notes, or stock voice")
    update.add_argument("character_id")
    update.add_argument("--name", default=None)
    update.add_argument("--description", default=None)
    update.add_argument("--voice", default=None)
    element = characters.add_parser(
        "element", help="add one words only outfit, prop, or location")
    element.add_argument("character_id")
    element.add_argument("--kind", required=True,
                         choices=("outfit", "prop", "location"))
    element.add_argument("--name", required=True)
    element.add_argument("--description", default=None)
    element.add_argument("--idempotency-key", default=None,
                         help="reuse only to retry the identical "
                              "request")

    jobs = sub.add_parser("jobs", help="list your jobs")
    jobs.add_argument("--limit", type=int, default=20)
    jobs.add_argument("--section", choices=("videos", "images"),
                      default=None,
                      help="page one section of your library")
    jobs.add_argument("--offset", type=int, default=0,
                      help="start here. Needs --section. The "
                           "answer names next_offset")
    job = sub.add_parser("job", help="one job, or its file")
    job.add_argument("job_id")
    job.add_argument("--download", default=None,
                     help="write the finished file here")
    job.add_argument("--download-gif", default=None,
                     help="write the template GIF here, when "
                          "the job has one")

    for name, help_text in (
            ("quote", "exact price, charges nothing"),
            ("create", "quote, ask, then create")):
        command = sub.add_parser(name, help=help_text)
        command.add_argument("kind", choices=("video", "image"))
        _request_flags(command)
        if name == "create":
            _spend_flags(command)

    template = sub.add_parser(
        "template", help="studio templates")
    templates = template.add_subparsers(dest="template_command",
                                        required=True)
    for name, help_text in (
            ("quote", "exact template quote, creates nothing"),
            ("render", "quote, ask, then queue one template")):
        command = templates.add_parser(name, help=help_text)
        command.add_argument("--template", default=None,
                             help="one studio template")
        command.add_argument("--fields", default=None,
                             help="the template fields as JSON")
        command.add_argument("--fields-file", default=None,
                             help="file holding the template fields JSON")
        command.add_argument("--input", default=None,
                             help="full template and fields object as JSON")
        command.add_argument("--input-file", default=None,
                             help="file holding the full input JSON")
        command.add_argument("--file", default=None,
                             help="local clip or photo to upload first")
        command.add_argument("--upload-id", default=None,
                             help="an owned template upload id")
        if name == "render":
            _spend_flags(command)
        else:
            _upload_key_flag(command)

    assembly = sub.add_parser(
        "assembly", help="put your finished clips together")
    assemblies = assembly.add_subparsers(
        dest="assembly_command", required=True)
    for name, help_text in (
            ("quote", "check clips, creates nothing"),
            ("create", "quote, ask, then queue one movie")):
        command = assemblies.add_parser(name, help=help_text)
        command.add_argument(
            "job_ids", nargs="+",
            help="your finished clip ids, in movie order")
        if name == "create":
            _spend_flags(command)

    short = sub.add_parser("short", help="faceless script shorts")
    shorts = short.add_subparsers(dest="short_command", required=True)
    shorts.add_parser("options", help="voices, styles, and caps")
    for name, help_text in (
            ("quote", "exact short quote, creates nothing"),
            ("create", "quote, ask, then queue one short")):
        command = shorts.add_parser(name, help=help_text)
        command.add_argument("--script", default=None,
                             help="the finished words to speak")
        command.add_argument("--script-file", default=None,
                             help="file holding the finished script")
        command.add_argument("--input", default=None,
                             help="full short picks object as JSON")
        command.add_argument("--input-file", default=None,
                             help="file holding the full input JSON")
        if name == "create":
            _spend_flags(command)

    clip = sub.add_parser("clip", help="clip one owned upload")
    clips = clip.add_subparsers(dest="clip_command", required=True)
    clips.add_parser("options", help="counts, lengths, and styles")
    for name, help_text in (
            ("quote", "exact Clip quote, creates nothing"),
            ("create", "quote, ask, then queue one Clip job")):
        command = clips.add_parser(name, help=help_text)
        command.add_argument("--file", default=None,
                             help="local video to upload first")
        command.add_argument("--upload-id", default=None,
                             help="an owned Clip upload id")
        command.add_argument("--input", default=None,
                             help="full Clip picks object as JSON")
        command.add_argument("--input-file", default=None,
                             help="file holding the full input JSON")
        if name == "create":
            _spend_flags(command)
        else:
            _upload_key_flag(command)

    clone = sub.add_parser(
        "clone", help="clone one owned video with a character")
    clones = clone.add_subparsers(dest="clone_command", required=True)
    for name, help_text in (
            ("quote", "exact Clone quote, creates nothing"),
            ("create", "quote, ask, then queue one Clone job")):
        command = clones.add_parser(name, help=help_text)
        command.add_argument("--source-job-id", default=None,
                             help="one of your finished video ids")
        command.add_argument("--character-id", default=None,
                             help="one saved character id")
        command.add_argument("--element-id", action="append",
                             default=None,
                             help="saved element id, repeatable")
        command.add_argument("--model", default=None,
                             help="video model id")
        command.add_argument("--prompt", default=None,
                             help="optional Clone words")
        command.add_argument("--mode", choices=("move", "mix"),
                             default=None,
                             help="house Wan 2.2 mode")
        command.add_argument("--input", default=None,
                             help="full Clone picks object as JSON")
        command.add_argument("--input-file", default=None,
                             help="file holding the full input JSON")
        if name == "create":
            _spend_flags(command)

    workflows = sub.add_parser("workflows", help="agent workflows")
    flows = workflows.add_subparsers(dest="workflow_command",
                                     required=True)
    flows.add_parser("list", help="list workflows")
    for name, help_text in (
            ("plan", "plan and quote, charges nothing"),
            ("run", "plan, ask, then execute")):
        command = flows.add_parser(name, help=help_text)
        command.add_argument(
            "workflow", choices=("ad", "ugc", "product_shot",
                                 "social"))
        command.add_argument("--subject", required=True)
        command.add_argument("--details", default=None)
        command.add_argument("--format", choices=("video", "image"),
                             default=None)
        _request_flags(command)
        if name == "run":
            _spend_flags(command)

    plan = sub.add_parser(
        "plan", help="free planning, charges and creates nothing")
    plans = plan.add_subparsers(dest="plan_command", required=True)

    def plan_flags(command, aspect=True):
        command.add_argument("--input", default=None,
                             help="full input body as JSON")
        command.add_argument("--input-file", default=None,
                             help="file holding the input body JSON")
        if aspect:
            command.add_argument(
                "--aspect-ratio", choices=("16:9", "9:16", "1:1"),
                default=None)
        return command

    scenes = plan_flags(plans.add_parser(
        "scenes", help="a brief becomes scenes with exact quotes"))
    scenes.add_argument("--brief", default=None)
    scenes.add_argument("--scene-count", type=int, default=None)
    scenes.add_argument("--audience", default=None)
    scenes.add_argument("--style", default=None)
    scenes.add_argument("--call-to-action", default=None)
    scenes.add_argument("--no-quote", action="store_true",
                        help="plan words only, claim no price")

    reference = plan_flags(plans.add_parser(
        "reference",
        help="break down shot words you supply, or plan an "
             "original remake"))
    reference.add_argument("--title", default=None)
    reference.add_argument("--duration-seconds", type=float,
                           default=None)
    reference.add_argument("--source-job-id", default=None,
                           help="one of your own jobs, record "
                                "facts only")
    reference.add_argument("--remake-subject", default=None)
    reference.add_argument("--no-quote", action="store_true")

    explainer = plan_flags(plans.add_parser(
        "explainer",
        help="a scene spec for a real studio template, not a "
             "render"), aspect=False)
    explainer.add_argument("--template", default=None)
    explainer.add_argument("--fields", default=None,
                           help="the template fields as JSON")

    reverse = plan_flags(plans.add_parser(
        "reverse-prompt",
        help="a description becomes a prompt and shot list"))
    reverse.add_argument("--description", default=None)
    reverse.add_argument("--medium", choices=("video", "image"),
                         default=None)
    reverse.add_argument("--quote", action="store_true",
                         help="also quote each shot exactly")

    factory_cmd = sub.add_parser(
        "factory", help="the video factory: discovery, corpus, "
                        "scripting, production plans, post drafts")
    factories = factory_cmd.add_subparsers(
        dest="factory_command", required=True)
    find = factories.add_parser(
        "find", help="score candidates against outliers and "
                     "the corpus, charges nothing")
    find.add_argument("--query", default=None)
    find.add_argument("--provider", default=None)
    find.add_argument("--input", default=None,
                      help="JSON object with a candidates list")
    find.add_argument("--input-file", default=None)
    judge = factories.add_parser(
        "judge", help="judge one candidate into the corpus")
    judge.add_argument("--verdict", choices=("yes", "no"),
                       required=True)
    judge.add_argument("--why", default=None,
                       help="one sentence why")
    judge.add_argument("--input", default=None,
                       help="JSON object with the candidate")
    judge.add_argument("--input-file", default=None)
    factories.add_parser(
        "corpus", help="the corpus, searches, swipe file, and "
                       "saved scripts")
    script = factories.add_parser(
        "script", help="an idea becomes a script in your voice")
    script.add_argument("--input", default=None,
                        help="JSON object holding the idea")
    script.add_argument("--input-file", default=None)
    plan = factories.add_parser(
        "plan", help="plan and quote production on Moonfactory "
                     "lanes, charges nothing")
    plan.add_argument("--strategy",
                      choices=("flagship", "cheapest"),
                      default=None)
    plan.add_argument("--input", default=None,
                      help="JSON object holding the script")
    plan.add_argument("--input-file", default=None)
    post = factories.add_parser(
        "post", help="make per-platform post drafts for a "
                     "finished job, posts nothing")
    post.add_argument("--job-id", required=True)
    post.add_argument("--platforms", default=None,
                      help="comma separated: tiktok,instagram,"
                           "youtube,x,facebook,linkedin,threads")
    post.add_argument("--caption", default=None)
    post.add_argument("--title", default=None)
    factories.add_parser(
        "queue", help="the post queue with statuses and "
                      "blockers")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    api_key = os.environ.get("MOONFACTORY_API_KEY", "")
    if not api_key:
        print("Set MOONFACTORY_API_KEY first.",
              file=sys.stderr)
        return 2
    try:
        result = run(args, Client(args.base_url, api_key))
    except CliError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
