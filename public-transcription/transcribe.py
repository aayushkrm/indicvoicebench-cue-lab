"""Optional one-file transcription client for the documented public REST API.
No request or credential access unless --send is explicitly supplied.
No retries, redirects, logs, persistence, model defaults or automatic uploads.
"""
from __future__ import annotations
import argparse
import hashlib
import http.client
import json
import os
import re
import secrets
import ssl
import stat
import struct
import sys
from pathlib import Path
from http_body import ResponseFramingError, read_json_body

HOST = "api.sarvam.ai"
ENDPOINT = "/speech-to-text"
KEY_HEADER = "api-subscription-key"
KEY_ENV = "SARVAM_API_KEY"
# A deliberately narrower local input subset than the public service.
MAX_SECONDS = 30
RATES = (8000, 16000)
MAX_WAV_BYTES = 44 + max(RATES) * 2 * MAX_SECONDS
MAX_RESPONSE_BYTES = 256 * 1024
SOCKET_TIMEOUT_SECONDS = 30
MODEL_PATTERN = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,47}:[A-Za-z0-9][A-Za-z0-9_.-]{0,47}", re.ASCII)
LANG_PATTERN = re.compile(r"(?:[A-Za-z]{2,3}(?:-[A-Za-z]{2})?|unknown)", re.ASCII)
BOUNDARY_PATTERN = re.compile(r"[A-Za-z0-9_-]{20,70}", re.ASCII)
WAV_SHA256_PATTERN = re.compile(r"[0-9a-f]{64}", re.ASCII)

class AdapterError(Exception):
    """Fixed sanitized errors, never remote response bodies."""

def require(ok, message):
    if not ok:
        raise AdapterError(message)

def require_no_tls_keylog():
    # The default TLS context can enable file logging from this environment
    # variable. Refuse before context construction; never clear it in place.
    require(not os.environ.get("SSLKEYLOGFILE"), "Unset SSLKEYLOGFILE before sending.")

def validate_pcm_wav(raw):
    """Check exact RIFF PCM structure. No conversion or new audio."""
    require(isinstance(raw, bytes) and 44 < len(raw) <= MAX_WAV_BYTES,
            "Choose a non-empty short PCM WAV within the local size limit.")
    require(raw[:4] == b"RIFF" and raw[8:12] == b"WAVE",
            "Only a canonical RIFF WAV file is accepted.")
    require(struct.unpack_from("<I", raw, 4)[0] == len(raw) - 8,
            "The WAV container does not match its file length.")
    # Reject extra chunks to avoid transmitting incidental embedded metadata.
    require(raw[12:16] == b"fmt " and struct.unpack_from("<I", raw, 16)[0] == 16,
            "Only standard PCM format headers are accepted.")
    tag, channels, rate, byte_rate, align, bits = struct.unpack_from("<HHIIHH", raw, 20)
    require(tag == 1 and channels == 1 and rate in RATES and bits == 16 and
            align == 2 and byte_rate == rate * 2,
            "This client accepts mono 16-bit PCM WAV at 8 or 16 kHz only.")
    require(raw[36:40] == b"data", "Extra WAV chunks or metadata are not accepted.")
    n = struct.unpack_from("<I", raw, 40)[0]
    require(n > 0 and n % 2 == 0 and len(raw) == 44 + n,
            "The WAV sample data is empty, truncated or has trailing bytes.")
    frames = n // 2
    require(frames <= rate * MAX_SECONDS,
            "The selected clip exceeds the documented REST duration limit.")
    return frames, rate

def _file_fingerprint(info):
    # Identity + metadata from the opened regular file. No content path is
    # reopened for the upload: the exact validated bytes stay in memory.
    return (info.st_dev, info.st_ino, info.st_mode, info.st_size,
            info.st_mtime_ns, info.st_ctime_ns)

def read_owned_wav(path):
    """Read only the selected regular, bounded file; reject observed mutation."""
    try:
        # Inspect raw caller syntax before Path can discard trailing directory
        # separators or a terminal "." component.
        raw_path = os.fspath(path)
        require(isinstance(raw_path, str) and bool(raw_path),
                "Select a WAV file path.")
        syntax = raw_path.replace(os.altsep, os.sep) if os.altsep else raw_path
        require(syntax.rsplit(os.sep, 1)[-1] not in ("", ".", ".."),
                "Select one WAV file, not directory-indicating path syntax.")
        p = Path(raw_path)
        selected = os.lstat(p)
        require(stat.S_ISREG(selected.st_mode),
                "Select a regular WAV file, not a symbolic link or special file.")
        require(selected.st_ino != 0, "Cannot verify the selected file identity.")
        require(44 < selected.st_size <= MAX_WAV_BYTES, "WAV size is outside the local limit.")
        fingerprint = _file_fingerprint(selected)
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
        fd = os.open(p, flags)
        try:
            before = os.fstat(fd)
            require(stat.S_ISREG(before.st_mode) and _file_fingerprint(before) == fingerprint,
                    "The selected file changed before validation.")
            with os.fdopen(fd, "rb", closefd=False) as stream:
                raw = stream.read(MAX_WAV_BYTES + 1)
            after = os.fstat(fd)
            path_after = os.lstat(p)
            require(len(raw) == selected.st_size and
                    _file_fingerprint(after) == fingerprint and
                    _file_fingerprint(path_after) == fingerprint,
                    "The selected file changed during validation.")
        finally:
            os.close(fd)
    except (OSError, ValueError, TypeError):
        raise AdapterError("Cannot safely read the selected WAV.") from None
    validate_pcm_wav(raw)
    return raw

def validate_options(model, language):
    require(isinstance(model, str) and bool(MODEL_PATTERN.fullmatch(model)),
            "Provide an explicit model identifier listed in the public documentation.")
    require(language is None or isinstance(language, str) and bool(LANG_PATTERN.fullmatch(language)),
            "Provide a publicly documented language code or omit it.")

def validate_key(key):
    require(isinstance(key, str) and 1 <= len(key) <= 4096 and all(33 <= ord(c) <= 126 for c in key),
            "A non-empty valid key must be supplied through the documented environment variable.")

def build_multipart(raw, model, language, boundary=None):
    validate_pcm_wav(raw)
    validate_options(model, language)
    if boundary is None:
        boundary = "cueclip-" + secrets.token_hex(24)
    require(isinstance(boundary, str) and bool(BOUNDARY_PATTERN.fullmatch(boundary)),
            "Invalid multipart boundary.")
    marker = boundary.encode("ascii")
    fields = [("model", model), ("mode", "transcribe")]
    if language is not None:
        fields.append(("language_code", language))
    require(marker not in raw and all(boundary not in v for _, v in fields),
            "Could not create an unambiguous multipart body.")
    body = bytearray()
    for name, value in fields:
        body.extend(b"--" + marker + b"\r\n")
        body.extend(f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode("ascii"))
        body.extend(value.encode("ascii") + b"\r\n")
    body.extend(b"--" + marker + b"\r\n")
    body.extend(b'Content-Disposition: form-data; name="file"; filename="clip.wav"\r\n')
    body.extend(b"Content-Type: audio/wav\r\n\r\n")
    body.extend(raw)
    body.extend(b"\r\n--" + marker + b"--\r\n")
    return boundary, bytes(body)

def unique_json(pairs):
    result = {}
    for k, v in pairs:
        require(k not in result, "The service returned duplicate JSON fields.")
        result[k] = v
    return result

def invalid_constant(_):
    raise ValueError("invalid JSON constant")

def parse_response(raw):
    require(isinstance(raw, bytes) and 0 < len(raw) <= MAX_RESPONSE_BYTES,
            "The service response is missing or too large.")
    try:
        obj = json.loads(raw.decode("utf-8", "strict"), object_pairs_hook=unique_json,
                         parse_constant=invalid_constant)
    except (UnicodeError, ValueError, RecursionError):
        raise AdapterError("The service returned invalid JSON.") from None
    require(isinstance(obj, dict) and isinstance(obj.get("transcript"), str),
            "The service response does not contain a text transcript.")
    try:
        obj["transcript"].encode("utf-8", "strict")
    except UnicodeError:
        raise AdapterError("The service transcript contains invalid Unicode.") from None
    result = {"transcript": obj["transcript"]}
    if "language_code" in obj:
        value = obj["language_code"]
        require(value is None or isinstance(value, str) and bool(LANG_PATTERN.fullmatch(value)),
                "The service response contains an invalid language field.")
        result["language_code"] = value
    # Ignore other fields, including request identifiers.
    return result

def transcribe_once(raw, model, language, key, *, connection_factory=None):
    """Send one explicit request to the fixed HTTPS destination."""
    require_no_tls_keylog()
    validate_options(model, language)
    validate_key(key)
    require(key not in model and (language is None or key not in language),
            "Credential and public input parameters must be distinct.")
    validate_pcm_wav(raw)
    require(key.encode("ascii") not in raw,
            "Credential and selected audio bytes must be distinct; upload withheld.")
    boundary, body = build_multipart(raw, model, language)
    headers = {"Content-Type": "multipart/form-data; boundary=" + boundary,
               "Content-Length": str(len(body)), "Accept": "application/json", KEY_HEADER: key}
    factory = connection_factory or http.client.HTTPSConnection
    connection = None
    response = None
    try:
        connection = factory(HOST, port=443, timeout=SOCKET_TIMEOUT_SECONDS,
                             context=ssl.create_default_context())
        connection.request("POST", ENDPOINT, body=body, headers=headers)
        response = connection.getresponse()
        # http.client never follows redirects automatically. No remote error body is displayed.
        require(response.status == 200, "The transcription service did not return a successful response.")
        raw_response = read_json_body(response, MAX_RESPONSE_BYTES)
        result = parse_response(raw_response)
        require(key not in result["transcript"] and
                (result.get("language_code") is None or key not in result["language_code"]),
                "The service returned unexpected sensitive text; output withheld.")
        return result
    except ResponseFramingError as exc:
        raise AdapterError(str(exc)) from None
    except (OSError, http.client.HTTPException, ssl.SSLError):
        raise AdapterError("The connection failed or timed out; no automatic retry was made.") from None
    finally:
        if response is not None:
            try:
                response.close()
            except (OSError, http.client.HTTPException):
                pass
        if connection is not None:
            try:
                connection.close()
            except OSError:
                pass

class LocalParser(argparse.ArgumentParser):
    def error(self, message):
        # Avoid echoing unexpected values from mistaken command-line arguments.
        self.print_usage(sys.stderr)
        self.exit(2, "Invalid or incomplete arguments. Use --help.\n")

class _ExpectedWavSha256Once(argparse.Action):
    """Reject duplicate optional byte pins without changing older flags."""
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest, None) is not None:
            parser.error("Duplicate expected WAV SHA-256.")
        setattr(namespace, self.dest, values)


class _ReceiptOnce(argparse.Action):
    """Reject duplicate explicit local receipt opt-in only."""
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest, False):
            parser.error("Duplicate receipt option.")
        setattr(namespace, self.dest, True)


def _emit_line(line, out, err):
    # The real CLI writes one exact ASCII line. A buffered print can silently
    # succeed when fd 1 is absent or fail only at interpreter shutdown.
    text = line + "\n"
    try:
        # A missing interpreter stdout may leave fd 1 free for reuse.
        if out is None:
            raise OSError("stdout unavailable")
        if out is sys.__stdout__:
            data = text.encode("ascii")
            if os.write(1, data) != len(data):
                raise OSError("incomplete stdout")
        else:
            # Preserve caller-supplied/redirected Python text-stream content,
            # requiring a complete write and successful flush.
            if out.write(text) != len(text):
                raise OSError("incomplete output stream")
            out.flush()
        return 0
    except (OSError, ValueError, TypeError):
        message = "Local output unavailable; no automatic retry was made.\n"
        try:
            if err is not None and err is sys.__stderr__:
                os.write(2, message.encode("ascii"))
            elif err is not None:
                err.write(message)
                err.flush()
        except (OSError, ValueError, TypeError):
            pass  # The diagnostic channel is best effort.
        # Neither the partial line nor the optional request is retried.
        return 3


def main(argv=None, *, key_reader=None, connection_factory=None, out=None, err=None):
    out = sys.stdout if out is None else out
    err = sys.stderr if err is None else err
    parser = LocalParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("wav", help="One short WAV you own or have permission to submit.")
    parser.add_argument("--model", required=True, help="Explicit publicly documented model identifier.")
    parser.add_argument("--language", help="Optional publicly documented input-language code.")
    parser.add_argument("--expected-wav-sha256", action=_ExpectedWavSha256Once,
                        help="Optional exact lowercase SHA-256 of the intended WAV bytes.")
    parser.add_argument("--send", action="store_true",
                        help="Authorize one upload of the selected audio to the public service.")
    parser.add_argument("--receipt", action=_ReceiptOnce, nargs=0, default=False,
                        help="Opt in to a local captured-WAV receipt; requires --send and --expected-wav-sha256.")
    args = parser.parse_args(argv)
    try:
        validate_options(args.model, args.language)
        expected = args.expected_wav_sha256
        if expected is not None:
            require(bool(WAV_SHA256_PATTERN.fullmatch(expected)),
                    "Provide an exact lowercase SHA-256 for the selected WAV.")
        require(not args.receipt or (args.send and expected is not None),
                "Use --receipt only with --send and --expected-wav-sha256.")
        raw = read_owned_wav(args.wav)
        captured_sha = None
        if expected is not None:
            # Bind the exact captured bytes, never a second pathname read.
            captured_sha = hashlib.sha256(raw).hexdigest()
            require(captured_sha == expected,
                    "Selected WAV bytes do not match the expected SHA-256.")
        if not args.send:
            return _emit_line("Validated locally. No request sent. Use --send only if you authorize this clip upload.", out, err)
        require_no_tls_keylog()
        reader = key_reader or os.environ.get
        key = reader(KEY_ENV)
        result = transcribe_once(raw, args.model, args.language, key,
                                 connection_factory=connection_factory)
        if args.receipt:
            # Local envelope only: the matching digest came from the captured
            # input bytes already passed to transcribe_once, not the response
            # or a second pathname read. No provider-attested provenance.
            local = {"schema": "cue-lab-local-transcription-receipt/1",
                     "wav_sha256": captured_sha, "transcript": result["transcript"]}
            if "language_code" in result:
                local["language_code"] = result["language_code"]
            result = local
        # Reversible ASCII JSON escapes terminal controls; no automatic file output.
        report = json.dumps(result, ensure_ascii=True)
        require(key not in report,
                "The service returned unexpected sensitive text; output withheld.")
        return _emit_line(report, out, err)
    except AdapterError as exc:
        print(str(exc), file=err)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
