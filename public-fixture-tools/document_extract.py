"""One fixed invented public Extract fixture; separate explicit future calls.

Dry by default. No automatic polling, retries, redirects or generic uploads.
Captures bounded original response bytes privately, never scores extraction.
"""
from __future__ import annotations

import contextlib
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import ssl
import stat
import sys
import zlib
from decimal import Decimal, InvalidOperation

from http_body import ResponseFramingError, _headers, _read_chunked
from transport import HOST, KEY_ENV, FixtureError, read_key, require, require_no_tls_keylog

ROOT = Path(__file__).absolute().parent.parent
FIXTURES = ROOT / "public-fixture-tools" / "docai-fixture"
PDF_NAME = "synthetic-pickup-order.pdf"
PDF_SHA = "812cfeb0bd62cd09d6eb43a7a7b044353e2b21f7cb7625f629c6fba9924a59ea"
SCHEMA_SHA = "726196e6ad3ed72cc191131c39bea43dd62d030775e763b83ed1b1d45a84cfa5"
PDF_BYTES, SCHEMA_BYTES = 2449, 773
ENDPOINT = "/doc-ai/v1/job"
MAX_WIRE = MAX_JSON = 256 * 1024
TIMEOUT = 60
# The public examples show a lowercase UUID with or without a date prefix.
# A deliberately narrow path subset, not a claim about all valid service IDs.
JOB_ID = re.compile(r"(?:[0-9]{8}_)?[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.ASCII)
BOUNDARY = re.compile(r"[A-Za-z0-9_-]{20,70}", re.ASCII)
STATES = ("pending", "running", "completed", "partially_completed", "failed", "rejected")
TERMINAL = STATES[2:]
USAGE = ("Usage: python -S -B -E document_extract.py submit [--send --capture-dir PRIVATE_DIR]\n"
         "       python -S -B -E document_extract.py status --job-id JOB_ID [--send --capture-dir PRIVATE_DIR]\n"
         "       python -S -B -E document_extract.py results --job-id JOB_ID [--send --capture-dir PRIVATE_DIR]\n"
         "Dry by default. One explicitly authorized request per --send.\n")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def valid_job(value):
    return type(value) is str and bool(JOB_ID.fullmatch(value))


def parse_args(argv):
    if argv == ["--help"]:
        return None
    require(type(argv) is list and all(type(x) is str for x in argv) and bool(argv),
            "Invalid arguments. Use --help.")
    op = argv[0]
    job = None
    if op == "submit":
        rest = argv[1:]
    elif op in ("status", "results"):
        require(len(argv) >= 3 and argv[1] == "--job-id" and valid_job(argv[2]),
                "Invalid explicit job ID or arguments.")
        job, rest = argv[2], argv[3:]
    else:
        raise FixtureError("Invalid arguments. Use --help.")
    if not rest:
        return op, job, None
    require(len(rest) == 3 and rest[:2] == ["--send", "--capture-dir"] and bool(rest[2]),
            "Invalid arguments. Use --help.")
    return op, job, rest[2]


def _signature(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_nlink, info.st_size,
            info.st_mtime_ns, info.st_ctime_ns)


def _require_posix():
    require(os.name == "posix" and all(hasattr(os, x) for x in
            ("O_NOFOLLOW", "O_NONBLOCK", "O_DIRECTORY", "O_CLOEXEC", "geteuid")),
            "This local client requires checked POSIX file operations.")


def _read_fixed(path, count, expected):
    _require_posix()
    try:
        selected = os.lstat(path)
        require(stat.S_ISREG(selected.st_mode) and selected.st_nlink == 1
                and selected.st_size == count, "Fixed fixture integrity check failed.")
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
        try:
            require(_signature(os.fstat(fd)) == _signature(selected),
                    "Fixed fixture integrity check failed.")
            raw = bytearray()
            while len(raw) <= count:
                block = os.read(fd, count + 1 - len(raw))
                if not block:
                    break
                raw.extend(block)
            require(len(raw) == count and digest(raw) == expected
                    and _signature(os.fstat(fd)) == _signature(selected)
                    and _signature(os.lstat(path)) == _signature(selected),
                    "Fixed fixture integrity check failed.")
            return bytes(raw)
        finally:
            os.close(fd)
    except OSError:
        raise FixtureError("Fixed fixture integrity check failed.") from None


def load_fixture():
    return (_read_fixed(FIXTURES / PDF_NAME, PDF_BYTES, PDF_SHA),
            _read_fixed(FIXTURES / "schema.json", SCHEMA_BYTES, SCHEMA_SHA))


def _fixed_bytes(pdf, schema):
    require(type(pdf) is bytes and type(schema) is bytes
            and len(pdf) == PDF_BYTES and len(schema) == SCHEMA_BYTES
            and digest(pdf) == PDF_SHA and digest(schema) == SCHEMA_SHA,
            "Fixed fixture integrity check failed.")


def build_multipart(pdf, schema, boundary=None):
    _fixed_bytes(pdf, schema)
    boundary = "cuedoc-" + secrets.token_hex(24) if boundary is None else boundary
    require(type(boundary) is str and bool(BOUNDARY.fullmatch(boundary)), "Invalid multipart boundary.")
    marker = boundary.encode("ascii")
    fields = (("schema", schema), ("language", b"en-IN"), ("mode", b"basic"),
              ("output_format", b"json"), ("model", b"sarvam-vision-v1"),
              ("auto_orient", b"true"))
    require(marker not in pdf and all(marker not in value for _, value in fields),
            "Could not create an unambiguous multipart body.")
    body = bytearray()
    for name,value in fields:
        body.extend(b"--" + marker + b"\r\n")
        body.extend(f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode("ascii"))
        body.extend(value + b"\r\n")
    body.extend(b"--" + marker + b"\r\n")
    body.extend(b'Content-Disposition: form-data; name="file"; filename="synthetic-pickup-order.pdf"\r\n')
    body.extend(b"Content-Type: application/pdf\r\n\r\n")
    body.extend(pdf)
    body.extend(b"\r\n--" + marker + b"--\r\n")
    return boundary, bytes(body)


def _response_bytes(response):
    # Reuse the reviewed fixed header/chunk subset, including duplicate/
    # parser-defect refusal. Independent caps on received entity and decoded
    # bytes; real /results may be gzip even without an encoding request.
    h = _headers(response)
    transfer, declared = h.get("transfer-encoding"), h.get("content-length")
    encoding = h.get("content-encoding", "identity").lower()
    require(transfer is None or transfer.lower() == "chunked", "Unsupported response framing.")
    require(not (transfer is not None and declared is not None), "Conflicting response framing.")
    require(encoding in ("identity", "gzip"), "Unsupported response encoding.")
    if transfer is not None:
        wire = _read_chunked(response, MAX_WIRE)
    else:
        if declared is not None:
            require(declared.isdecimal() and len(declared) <= 10,
                    "Invalid response length.")
            n = int(declared)
            require(0 < n <= MAX_WIRE, "Response exceeds the local size limit.")
        wire = response.read(MAX_WIRE + 1)
        require(type(wire) is bytes, "Invalid response body.")
        if declared is not None:
            require(len(wire) == n, "Incomplete response body.")
    require(type(wire) is bytes and 0 < len(wire) <= MAX_WIRE,
            "Response is missing or exceeds the local size limit.")
    if encoding == "identity":
        return wire, wire, encoding
    try:
        decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
        decoded = decoder.decompress(wire, MAX_JSON + 1)
        require(0 < len(decoded) <= MAX_JSON and decoder.eof
                and not decoder.unused_data and not decoder.unconsumed_tail,
                "Invalid, oversized or unsupported gzip response.")
        return wire, decoded, encoding
    except zlib.error:
        raise FixtureError("Invalid, oversized or unsupported gzip response.") from None


def _unique(pairs):
    result = {}
    for k,v in pairs:
        require(k not in result, "Duplicate JSON fields are not accepted.")
        result[k] = v
    return result


def _number(text):
    # Preserve exact raw response bytes. No numeric semantics or confidence
    # threshold here; use bounded exact Decimal solely for JSON validation.
    if len(text) > 128:
        raise ValueError("number limit")
    value = Decimal(text)
    if not value.is_finite() or abs(value.as_tuple().exponent) > 10000:
        raise ValueError("number limit")
    return value


def _constant(_):
    raise ValueError("invalid constant")


def _json_object(raw, key):
    try:
        obj = json.loads(raw.decode("utf-8", "strict"), object_pairs_hook=_unique,
                         parse_int=_number, parse_float=_number, parse_constant=_constant)
        require(type(obj) is dict, "Expected a JSON response object.")
        # Bounded by wire size and node count. Inspect decoded strings too,
        # since JSON escapes might conceal a literal credential.
        todo = [obj]
        count = 0
        while todo:
            item = todo.pop()
            count += 1
            require(count <= 32768, "Response JSON structure exceeds the local limit.")
            if type(item) is str:
                item.encode("utf-8", "strict")
                require(key not in item, "Unexpected sensitive response; capture withheld.")
            elif type(item) is dict:
                todo.extend(item.keys())
                todo.extend(item.values())
            elif type(item) is list:
                todo.extend(item)
        return obj
    except (UnicodeError, ValueError, RecursionError, InvalidOperation):
        raise FixtureError("Invalid or unsupported JSON response.") from None


def _interpret(op, job, status, result):
    if op == "submit":
        require(status == 201 and valid_job(result.get("job_id")) and result.get("status") == "pending"
                and type(result.get("run_id")) is str and 0 < len(result["run_id"]) <= 128,
                "Unexpected job creation response; do not retry automatically.")
        return "JOB_CREATED_PENDING", 11
    if op == "results" and status == 409:
        require(result.get("code") == "RESULTS_NOT_READY"
                and ("job_id" not in result or result["job_id"] == job)
                and ("job_status" not in result or result["job_status"] in STATES),
                "Unexpected result readiness response.")
        return "HOLD_RESULTS_NOT_READY", 11
    require(status == 200 and result.get("job_id") == job,
            "Unexpected or mismatched job response.")
    state = result.get("status")
    if op == "status":
        require(result.get("pipeline") == "extract" and state in STATES,
                "Unexpected Extract status response.")
        return ("STATUS_COMPLETED_REPORTED", 0) if state == "completed" else ("HOLD_JOB_STATE", 11)
    require(result.get("type") == "extract" and state in TERMINAL,
            "Unexpected Extract result response.")
    # Do not validate result schema, sources, confidence, or file identity.
    # Return HOLD even for a completed result, pending separate review.
    return "RESULT_CAPTURED_REVIEW_REQUIRED", 11


def request_once(op, job, fixture, key, *, connection_factory=None):
    """Fixed trusted direct interface, one HTTPS operation, no retry."""
    require_no_tls_keylog()
    require(type(op) is str and op in ("submit", "status", "results"), "Unsupported operation.")
    require(type(key) is str and 1 <= len(key) <= 4096
            and all(33 <= ord(c) <= 126 for c in key), "Invalid credential format.")
    headers = {"Accept":"application/json","Accept-Encoding":"gzip, identity",
               "api-subscription-key":key}
    if op == "submit":
        require(job is None and type(fixture) is tuple and len(fixture) == 2,
                "Unsupported fixed fixture request.")
        boundary, body = build_multipart(*fixture)
        path, method, accepted = ENDPOINT + "/extract", "POST", (201,)
        require(key.encode("ascii") not in body, "Credential and selected input must be distinct.")
        headers.update({"Content-Type":"multipart/form-data; boundary=" + boundary,
                        "Content-Length":str(len(body))})
    else:
        require(fixture is None and valid_job(job), "Invalid explicit job ID.")
        path, method, body = ENDPOINT + "/" + job + "/" + op, "GET", None
        if op == "results":
            path += "?format=json"
        accepted = (200, 409) if op == "results" else (200,)
    require(key not in path, "Credential and selected input must be distinct.")
    factory = connection_factory or http.client.HTTPSConnection
    connection = response = None
    try:
        connection = factory(HOST, port=443, timeout=TIMEOUT, context=ssl.create_default_context())
        connection.request(method, path, body=body, headers=headers)
        response = connection.getresponse()
        require(response.status in accepted,
                "Unexpected HTTP response status; no automatic retry was made.")
        wire, decoded, encoding = _response_bytes(response)
        require(key.encode("ascii") not in wire and key.encode("ascii") not in decoded,
                "Unexpected sensitive response; capture withheld.")
        obj = _json_object(decoded, key)
        state, code = _interpret(op, job, response.status, obj)
        return wire, decoded, encoding, response.status, state, code
    except ResponseFramingError as exc:
        raise FixtureError(str(exc)) from None
    except (OSError, http.client.HTTPException, ssl.SSLError):
        raise FixtureError("Connection failed or timed out; no automatic retry was made.") from None
    finally:
        if response is not None:
            try: response.close()
            except (OSError, http.client.HTTPException): pass
        if connection is not None:
            try: connection.close()
            except OSError: pass


@contextlib.contextmanager
def _capture_directory(directory):
    # Only a caller-selected existing empty private directory outside the
    # release. Fixed exclusive filenames, no follow, no overwrite. A failed
    # or uncertain run may leave reserved/partial files; never retry based
    # on their existence. Trusted ancestors and local environment required.
    _require_posix()
    fd = None
    files = []
    try:
        require(type(directory) is str and os.path.isabs(directory)
                and directory.rsplit(os.sep, 1)[-1] not in ("", ".", ".."),
                "Use an absolute, empty, owner-only capture directory outside the source.")
        raw = Path(directory)
        selected = os.lstat(raw)
        resolved = raw.resolve(strict=True)
        require(resolved != ROOT.resolve() and ROOT.resolve() not in resolved.parents
                and resolved not in ROOT.resolve().parents
                and stat.S_ISDIR(selected.st_mode) and selected.st_uid == os.geteuid()
                and stat.S_IMODE(selected.st_mode) == 0o700,
                "Use an absolute, empty, owner-only capture directory outside the source.")
        fd = os.open(raw, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        before = os.fstat(fd)
        require((before.st_dev, before.st_ino, before.st_mode, before.st_uid) ==
                (selected.st_dev, selected.st_ino, selected.st_mode, selected.st_uid)
                and not os.listdir(fd), "Capture directory is unavailable or not empty.")
        # Reserve both files before credential access, never replace.
        for name in ("response.wire", "response.json"):
            file_fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                              0o600, dir_fd=fd)
            files.append(file_fd)
            info = os.fstat(file_fd)
            require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1
                    and info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) == 0o600,
                    "Cannot reserve private response capture.")
        yield fd, tuple(files)
        after = os.lstat(raw)
        require((after.st_dev, after.st_ino, after.st_mode, after.st_uid) ==
                (selected.st_dev, selected.st_ino, selected.st_mode, selected.st_uid)
                and set(os.listdir(fd)) == {"response.wire", "response.json"},
                "Capture directory changed; do not retry automatically.")
    except OSError:
        raise FixtureError("Cannot safely create or write private response capture; do not retry automatically.") from None
    finally:
        for file_fd in files:
            try: os.close(file_fd)
            except OSError: pass
        if fd is not None:
            try: os.close(fd)
            except OSError: pass


def _write_capture(directory_fd, files, wire, decoded):
    for name, fd, data in zip(("response.wire","response.json"),files,(wire,decoded)):
        offset = 0
        while offset < len(data):
            written = os.write(fd, data[offset:])
            require(written > 0, "Incomplete private capture; do not retry automatically.")
            offset += written
        os.fsync(fd)
        info = os.fstat(fd)
        require(info.st_size == len(data) and info.st_nlink == 1
                and info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) == 0o600
                and _signature(os.stat(name,dir_fd=directory_fd,follow_symlinks=False)) == _signature(info),
                "Private capture integrity check failed; do not retry automatically.")


def main(argv=None, *, key_reader=None, connection_factory=None, out=None, err=None):
    argv = sys.argv[1:] if argv is None else argv
    err = sys.stderr if err is None else err
    def emit(message):
        if out is not None:
            print(message, file=out, flush=True)
        else:
            data = (message + "\n").encode("ascii")
            if os.write(1, data) != len(data):
                raise OSError("incomplete stdout")
    try:
        args = parse_args(argv)
        if args is None:
            emit(USAGE.rstrip("\n"))
            return 0
        op, job, directory = args
        fixture = load_fixture() if op == "submit" else None
        summary = {"operation":op,"scope":"transport only; no source or field verification"}
        if fixture is not None:
            summary.update({"fixture_pdf_sha256":PDF_SHA,"schema_sha256":SCHEMA_SHA,
                            "language":"en-IN","mode":"basic","output_format":"json",
                            "model":"sarvam-vision-v1","auto_orient":True})
        else:
            summary["declared_job_id_sha256"] = digest(job.encode("ascii"))
        if directory is None:
            summary["status"] = "LOCAL_PREVIEW_NO_REQUEST"
            emit(json.dumps(summary,ensure_ascii=True))
            return 0
        require_no_tls_keylog()
        with _capture_directory(directory) as (directory_fd,files):
            key = read_key(key_reader)
            wire, decoded, encoding, http_status, status, code = request_once(
                op,job,fixture,key,connection_factory=connection_factory)
            _write_capture(directory_fd,files,wire,decoded)
        summary.update({"status":status,"http_status":http_status,"content_encoding":encoding,
                        "wire_bytes":len(wire),"wire_sha256":digest(wire),
                        "json_bytes":len(decoded),"json_sha256":digest(decoded)})
        # No raw response, IDs, paths, values or credentials printed.
        report = json.dumps(summary,ensure_ascii=True)
        require(key not in report, "Unexpected sensitive output; report withheld.")
        emit(report)
        return code
    except FixtureError as exc:
        try: print(str(exc),file=err)
        except OSError: pass
        return 2
    except (OSError,ValueError):
        try: print("Local output failure; do not retry automatically.",file=err)
        except OSError: pass
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
