"""Small bounded JSON transport for the three documented public fixture helpers."""
from __future__ import annotations
import argparse
from decimal import Decimal, DecimalException
import http.client
import io
import json
import os
import re
import ssl
import sys
from http_body import ResponseFramingError, read_json_body

HOST = "api.sarvam.ai"
KEY_ENV = "SARVAM_API_KEY"
DECISION_ENDPOINT = "/v2/systemone"
SYNTHESIS_ENDPOINT = "/text-to-speech"
TRANSLATION_ENDPOINT = "/translate"
MAX_REQUEST_BYTES = 8192
# Local client caps, not advertised service limits.
RESPONSE_CAPS = {DECISION_ENDPOINT: 64 * 1024, SYNTHESIS_ENDPOINT: 1400 * 1024,
                 TRANSLATION_ENDPOINT: 16 * 1024}
SOCKET_TIMEOUT_SECONDS = 60
MODEL_PATTERN = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,47}(?::[A-Za-z0-9][A-Za-z0-9_.-]{0,47})?",re.ASCII)
VERSIONED_MODEL_PATTERN = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,47}:[A-Za-z0-9][A-Za-z0-9_.-]{0,47}",re.ASCII)

class FixtureError(Exception):
    """Fixed caller-safe errors; no remote response body or credential printed."""

def require(flag, message):
    if not flag:
        raise FixtureError(message)

def require_no_tls_keylog():
    # The default TLS context can enable file logging from this environment
    # variable. Refuse before context construction; never clear it in place.
    require(not os.environ.get("SSLKEYLOGFILE"), "Unset SSLKEYLOGFILE before sending.")

def validate_model(model, *, versioned=False):
    pattern = VERSIONED_MODEL_PATTERN if versioned else MODEL_PATTERN
    require(isinstance(model,str) and bool(pattern.fullmatch(model)),
            "Supply an explicit public model identifier from the linked documentation.")

def read_key(reader=None):
    value = (reader or os.environ.get)(KEY_ENV)
    require(isinstance(value,str) and 1 <= len(value) <= 4096
            and all(33 <= ord(c) <= 126 for c in value),
            "Supply your key through the documented environment variable.")
    return value

def _unique(pairs):
    d = {}
    for k,v in pairs:
        require(k not in d,"Duplicate JSON fields are not accepted.")
        d[k] = v
    return d

def _invalid_constant(_):
    raise ValueError("invalid JSON constant")

def _decision_decimal(token):
    value=Decimal(token)
    # Decimal may return NaN on an unrepresentable finite JSON literal if
    # an ambient in-process InvalidOperation trap was disabled.
    if not value.is_finite():raise ValueError("invalid decimal literal")
    return value

def strict_json(raw,cap,*,exact_decimals=False):
    require(isinstance(raw,bytes) and 0 < len(raw) <= cap,"JSON content is missing or too large.")
    try:
        obj = json.loads(raw.decode("utf-8","strict"),object_pairs_hook=_unique,
                         parse_constant=_invalid_constant,
                         parse_float=_decision_decimal if exact_decimals else float)
    except (ValueError,UnicodeError,RecursionError,DecimalException):
        raise FixtureError("Invalid JSON content.") from None
    require(isinstance(obj,dict),"Expected a JSON object.")
    return obj

def _contains_key(data,key):
    # Reject accidental use of the credential as an input value (including
    # values that would be escaped when JSON serializes them).
    if isinstance(data,str):return key in data
    if isinstance(data,dict):return any(_contains_key(k,key) or _contains_key(v,key) for k,v in data.items())
    if isinstance(data,(list,tuple)):return any(_contains_key(v,key)for v in data)
    return False

def encode_payload(payload):
    require(isinstance(payload,dict),"Invalid request payload.")
    try:
        raw=json.dumps(payload,ensure_ascii=True,allow_nan=False,separators=(",",":")).encode("ascii")
    except (ValueError,TypeError,RecursionError):
        raise FixtureError("Could not encode the selected request.") from None
    require(0 < len(raw) <= MAX_REQUEST_BYTES,"Selected request exceeds the local size limit.")
    return raw

def post_json(endpoint,payload,key,*,connection_factory=None):
    """One explicit request only, capped JSON, verified TLS, fixed destination."""
    require_no_tls_keylog()
    require(endpoint in RESPONSE_CAPS,"Unsupported public operation.")
    if endpoint == TRANSLATION_ENDPOINT:
        # The translation path is intentionally narrower than a generic
        # transport. Even direct use must match this frozen invented request.
        require(type(endpoint) is str and type(payload) is dict,
                "Unsupported fixed translation fixture request.")
        captured = payload.copy()
        require(all(type(k) is str and type(v) is str for k,v in captured.items()),
                "Unsupported fixed translation fixture request.")
        selected = captured.get("numerals_format")
        require(selected in ("international","native"),
                "Unsupported fixed translation fixture request.")
        fixed = {"input":"The parcel locker PIN is 0048.",
                 "source_language_code":"en-IN","target_language_code":"hi-IN",
                 "model":"mayura:v1","mode":"formal","numerals_format":selected}
        require(captured == fixed, "Unsupported fixed translation fixture request.")
        # Send the newly constructed ordinary fixed map, never the caller's
        # mutable map or a custom string with overloaded equality. This is a
        # narrow trusted-Python interface, not a sandbox for in-process code.
        payload = fixed
    require(isinstance(key,str) and 1 <= len(key) <= 4096 and
            all(33 <= ord(c) <= 126 for c in key),"Invalid credential format.")
    require(not _contains_key(payload,key),"Credential and input parameters must be distinct.")
    body=encode_payload(payload);cap=RESPONSE_CAPS[endpoint]
    headers={"Content-Type":"application/json","Accept":"application/json",
             "Content-Length":str(len(body)),"api-subscription-key":key}
    connection=None
    response=None
    try:
        factory=connection_factory or http.client.HTTPSConnection
        connection=factory(HOST,port=443,timeout=SOCKET_TIMEOUT_SECONDS,
                           context=ssl.create_default_context())
        connection.request("POST",endpoint,body=body,headers=headers)
        response=connection.getresponse()
        require(response.status==200,"The public service did not return a successful response.")
        raw=read_json_body(response,cap)
        # Only Decisions retains exact fractional literals until typed range
        # validation. Default/catalog/synthesis JSON keeps its former types.
        return strict_json(raw,cap,exact_decimals=endpoint==DECISION_ENDPOINT)
    except ResponseFramingError as exc:
        raise FixtureError(str(exc)) from None
    except (OSError,http.client.HTTPException,ssl.SSLError):
        raise FixtureError("Connection failed or timed out; no automatic retry was made.") from None
    finally:
        if response is not None:
            try:response.close()
            except (OSError,http.client.HTTPException):pass
        if connection is not None:
            try:connection.close()
            except OSError:pass

def print_json(obj,out,key=None):
    # Only data explicitly selected by a helper can reach stdout.
    text=json.dumps(obj,ensure_ascii=True,allow_nan=False,sort_keys=True)
    require(key is None or key not in text,"Unexpected sensitive text; output withheld.")
    print(text,file=out)


class ReportOutputError(Exception):
    """The local JSON report could not be completely emitted."""


def emit_report(obj,out,key=None):
    """Use the existing checked serializer, then write one complete report."""
    staged=io.StringIO()
    print_json(obj,staged,key)
    text=staged.getvalue()
    try:
        # A missing CPython stdout at startup may leave fd 1 free for reuse.
        # Do not write to whatever object later occupies that descriptor.
        if out is None:
            raise OSError("stdout unavailable")
        if out is sys.__stdout__:
            data=text.encode("ascii")
            if os.write(1,data)!=len(data):
                raise OSError("incomplete stdout")
        else:
            # Honor caller-provided/redirected text streams without dropping
            # their output, and require both a full write and a successful flush.
            if out.write(text)!=len(text):
                raise OSError("incomplete output stream")
            out.flush()
    except (OSError,ValueError,TypeError):
        raise ReportOutputError("report output unavailable") from None


def report_output_failure(err,*,inspect_output=False):
    """A fixed best-effort local diagnostic; never replay a request."""
    message=("Local output unavailable; inspect the selected WAV directory before any retry; no automatic retry was made.\n"
             if inspect_output else "Local output unavailable; no automatic retry was made.\n")
    try:
        if err is not None and err is sys.__stderr__:
            os.write(2,message.encode("ascii"))
        elif err is not None:
            err.write(message)
            err.flush()
    except (OSError,ValueError,TypeError):
        pass
    return 3


class ExactParser(argparse.ArgumentParser):
    def __init__(self,*args,**kwargs):
        kwargs["allow_abbrev"]=False
        super().__init__(*args,**kwargs)
    def error(self,message):
        self.print_usage(sys.stderr)
        self.exit(2,"Invalid or incomplete arguments. Use --help.\n")
