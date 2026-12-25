"""Optional one-shot public Dictate clip client; no upload without --send."""
from __future__ import annotations

import hashlib
import http.client
import json
import math
import secrets
import ssl
import sys
import os

from http_body import ResponseFramingError, read_json_body
from transcribe import (
    AdapterError, BOUNDARY_PATTERN, HOST, KEY_ENV, KEY_HEADER, LocalParser,
    MAX_RESPONSE_BYTES, SOCKET_TIMEOUT_SECONDS, WAV_SHA256_PATTERN,
    _ExpectedWavSha256Once, _ReceiptOnce, read_owned_wav, require,
    require_no_tls_keylog, unique_json, invalid_constant, validate_key,
    validate_pcm_wav,
)

# Explicit narrower local profile. No moving alias, user prompt, vocabulary
# or context is sent. The intended cue is never provided to this service.
ENDPOINT = "/v2/dictate"
MODELS = ("dictate-v1-2026-11-04", "dictate-v1-2026-11-05")
LANGUAGE = "en-IN"
MODE = "transcribe"
STYLE = '{"preset":"clean"}'
RECEIPT_SCHEMA = "cue-lab-local-dictate-receipt/1"
DEGRADED = ("llm_timeout", "llm_error", "llm_guard_failed",
            "llm_context_limit", "asr_error", "asr_timeout")


def validate_model(model):
    require(type(model) is str and model in MODELS,
            "Select one supported dated public Dictate snapshot.")


def validate_pair(model, language, transcript, finished, degraded):
    # The clip client and local captured receipt keep their exact dated
    # snapshot allowlist. Surface validation can also be reused offline,
    # after a separate review-only schema validates its declared snapshot.
    validate_model(model)
    validate_surfaces(language, transcript, finished, degraded)


def validate_surfaces(language, transcript, finished, degraded):
    require(language is None or type(language) is str and language == LANGUAGE,
            "The Dictate result has an unsupported language field.")
    require(type(transcript) is str and type(finished) is str,
            "The Dictate result does not contain two text fields.")
    try:
        # Valid scalar Unicode only. Empty text can be a valid result.
        transcript.encode("utf-8", "strict")
        finished.encode("utf-8", "strict")
    except UnicodeError:
        raise AdapterError("The Dictate result contains invalid Unicode.") from None
    require(degraded is None or type(degraded) is str and degraded in DEGRADED,
            "The Dictate result has an unsupported degradation field.")
    require(degraded is None or transcript == finished,
            "The degraded Dictate result is inconsistent with raw fallback.")


def build_multipart(raw, model, boundary=None):
    validate_pcm_wav(raw)
    validate_model(model)
    boundary = "cueclip-" + secrets.token_hex(24) if boundary is None else boundary
    require(type(boundary) is str and bool(BOUNDARY_PATTERN.fullmatch(boundary)),
            "Invalid multipart boundary.")
    marker = boundary.encode("ascii")
    fields = (("model", model), ("language_code", LANGUAGE),
              ("mode", MODE), ("style", STYLE))
    require(marker not in raw and all(boundary not in value for _, value in fields),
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


def _finite(value):
    result = float(value)
    if not math.isfinite(result):
        raise ValueError("invalid number")
    return result


def parse_response(raw, expected_model):
    """Project only the documented fields used for written review.

    Other response metadata is not evidence in this local reviewer, and
    is deliberately not copied, logged or interpreted.
    """
    validate_model(expected_model)
    require(type(raw) is bytes and 0 < len(raw) <= MAX_RESPONSE_BYTES,
            "The service response is missing or too large.")
    try:
        obj = json.loads(raw.decode("utf-8", "strict"), object_pairs_hook=unique_json,
                         parse_constant=invalid_constant, parse_float=_finite)
    except (UnicodeError, ValueError, RecursionError):
        raise AdapterError("The service returned invalid JSON.") from None
    fields = ("model", "language_code", "transcript", "text", "degraded")
    require(type(obj) is dict and all(k in obj for k in fields),
            "The service response does not contain a complete Dictate pair.")
    require(type(obj["model"]) is str and obj["model"] == expected_model,
            "The returned Dictate snapshot does not match the requested snapshot.")
    validate_pair(*(obj[k] for k in fields))
    return {k: obj[k] for k in fields}


def dictate_once(raw, model, key, *, connection_factory=None):
    """Exactly one explicit request to the fixed HTTPS endpoint."""
    require_no_tls_keylog()
    validate_model(model)
    validate_key(key)
    validate_pcm_wav(raw)
    require(key.encode("ascii") not in raw and
            all(key not in x for x in (model, LANGUAGE, MODE, STYLE)),
            "Credential and selected input must be distinct; upload withheld.")
    boundary, body = build_multipart(raw, model)
    headers = {"Content-Type": "multipart/form-data; boundary=" + boundary,
               "Content-Length": str(len(body)), "Accept": "application/json",
               KEY_HEADER: key}
    factory = connection_factory or http.client.HTTPSConnection
    connection = response = None
    try:
        connection = factory(HOST, port=443, timeout=SOCKET_TIMEOUT_SECONDS,
                             context=ssl.create_default_context())
        # Exact path; no trailing slash, query, redirect or retry.
        connection.request("POST", ENDPOINT, body=body, headers=headers)
        response = connection.getresponse()
        require(response.status == 200,
                "The Dictate service did not return a successful response.")
        result = parse_response(read_json_body(response, MAX_RESPONSE_BYTES), model)
        require(all(v is None or key not in v for v in result.values()),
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


def main(argv=None, *, key_reader=None, connection_factory=None, out=None, err=None):
    err = sys.stderr if err is None else err

    def emit(text):
        if out is not None:
            print(text, file=out, flush=True)
        else:
            raw = (text + "\n").encode("ascii")
            if os.write(1, raw) != len(raw):
                raise OSError("incomplete stdout")
    parser = LocalParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("wav", help="One short PCM WAV you own or may submit.")
    parser.add_argument("--model", required=True, action=_ExpectedWavSha256Once,
                        help="Explicit dated public Dictate snapshot.")
    parser.add_argument("--expected-wav-sha256", required=True, action=_ExpectedWavSha256Once,
                        help="Independent lowercase SHA-256 of the intended WAV.")
    parser.add_argument("--send", action=_ReceiptOnce, nargs=0, default=False,
                        help="Authorize exactly one public Dictate clip upload.")
    args = parser.parse_args(argv)
    try:
        validate_model(args.model)
        require(bool(WAV_SHA256_PATTERN.fullmatch(args.expected_wav_sha256)),
                "Provide an exact lowercase SHA-256 for the selected WAV.")
        raw = read_owned_wav(args.wav)
        captured = hashlib.sha256(raw).hexdigest()
        require(captured == args.expected_wav_sha256,
                "Selected WAV bytes do not match the expected SHA-256.")
        if not args.send:
            emit("Validated locally. No request sent. Use --send only if you authorize this clip upload.")
            return 0
        require_no_tls_keylog()
        reader = key_reader or os.environ.get
        key = reader(KEY_ENV)
        result = dictate_once(raw, args.model, key,
                              connection_factory=connection_factory)
        receipt = {"schema": RECEIPT_SCHEMA, "wav_sha256": captured, **result}
        report = json.dumps(receipt, ensure_ascii=True)
        # Serialization can recreate a literal ASCII key via JSON escapes.
        require(key not in report,
                "The service returned unexpected sensitive text; output withheld.")
        emit(report)
        return 0
    except AdapterError as exc:
        print(str(exc), file=err)
        return 2
    except (OSError, ValueError):
        # Output can be partial on a failed write; only use successful, fully
        # captured output from one authorized process.
        try:
            print("The local operation could not complete.", file=err)
        except (OSError, ValueError):
            pass
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
