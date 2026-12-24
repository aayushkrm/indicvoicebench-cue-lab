"""Small bounded JSON transport for the two documented public fixture helpers."""
from __future__ import annotations
import argparse
import http.client
import json
import os
import re
import ssl
import sys

HOST = "api.sarvam.ai"
KEY_ENV = "SARVAM_API_KEY"
DECISION_ENDPOINT = "/v2/systemone"
SYNTHESIS_ENDPOINT = "/text-to-speech"
MAX_REQUEST_BYTES = 8192
# Local client caps, not advertised service limits.
RESPONSE_CAPS = {DECISION_ENDPOINT: 64 * 1024, SYNTHESIS_ENDPOINT: 1400 * 1024}
SOCKET_TIMEOUT_SECONDS = 60
MODEL_PATTERN = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,47}(?::[A-Za-z0-9][A-Za-z0-9_.-]{0,47})?",re.ASCII)
VERSIONED_MODEL_PATTERN = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,47}:[A-Za-z0-9][A-Za-z0-9_.-]{0,47}",re.ASCII)

class FixtureError(Exception):
    """Fixed caller-safe errors; no remote response body or credential printed."""

def require(flag, message):
    if not flag:
        raise FixtureError(message)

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

def strict_json(raw,cap):
    require(isinstance(raw,bytes) and 0 < len(raw) <= cap,"JSON content is missing or too large.")
    try:
        obj = json.loads(raw.decode("utf-8","strict"),object_pairs_hook=_unique,
                         parse_constant=_invalid_constant)
    except (ValueError,UnicodeError,RecursionError):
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
    require(endpoint in RESPONSE_CAPS,"Unsupported public operation.")
    require(isinstance(key,str) and 1 <= len(key) <= 4096 and
            all(33 <= ord(c) <= 126 for c in key),"Invalid credential format.")
    require(not _contains_key(payload,key),"Credential and input parameters must be distinct.")
    body=encode_payload(payload);cap=RESPONSE_CAPS[endpoint]
    headers={"Content-Type":"application/json","Accept":"application/json",
             "Content-Length":str(len(body)),"api-subscription-key":key}
    connection=None
    try:
        factory=connection_factory or http.client.HTTPSConnection
        connection=factory(HOST,port=443,timeout=SOCKET_TIMEOUT_SECONDS,
                           context=ssl.create_default_context())
        connection.request("POST",endpoint,body=body,headers=headers)
        response=connection.getresponse()
        require(response.status==200,"The public service did not return a successful response.")
        content_type=response.getheader("Content-Type")
        require(isinstance(content_type,str) and content_type.split(";",1)[0].strip().lower()=="application/json",
                "The public service did not return JSON.")
        declared=response.getheader("Content-Length")
        transfer=response.getheader("Transfer-Encoding")
        encoding=response.getheader("Content-Encoding")
        require(transfer is None or isinstance(transfer,str) and transfer.strip().lower()=="chunked",
                "Unsupported response transfer framing.")
        require(not (transfer is not None and declared is not None),"Conflicting response framing.")
        require(encoding is None or isinstance(encoding,str) and encoding.strip().lower()=="identity",
                "Unsupported response encoding.")
        if declared is not None:
            require(isinstance(declared,str) and declared.isascii() and declared.isdecimal() and len(declared)<=10,
                    "Invalid response length.")
            n=int(declared)
            require(0<n<=cap,"Response exceeds the local size limit.")
        raw=response.read(cap+1)
        if declared is not None:
            require(len(raw)==n,"Incomplete public service response.")
        return strict_json(raw,cap)
    except (OSError,http.client.HTTPException,ssl.SSLError):
        raise FixtureError("Connection failed or timed out; no automatic retry was made.") from None
    finally:
        if connection is not None:
            try:connection.close()
            except OSError:pass

def print_json(obj,out,key=None):
    # Only data explicitly selected by a helper can reach stdout.
    text=json.dumps(obj,ensure_ascii=True,allow_nan=False,sort_keys=True)
    require(key is None or key not in text,"Unexpected sensitive text; output withheld.")
    print(text,file=out)

class ExactParser(argparse.ArgumentParser):
    def __init__(self,*args,**kwargs):
        kwargs["allow_abbrev"]=False
        super().__init__(*args,**kwargs)
    def error(self,message):
        self.print_usage(sys.stderr)
        self.exit(2,"Invalid or incomplete arguments. Use --help.\n")
