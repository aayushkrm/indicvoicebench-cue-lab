"""Preview one fixed invented Mayura request; only --send authorizes one."""
from __future__ import annotations

import hashlib
import io
import os
import sys
from fixtures import select_fixture
from transport import (ExactParser, FixtureError, TRANSLATION_ENDPOINT, encode_payload,
                       post_json, print_json, read_key, require, require_no_tls_keylog)

FORMATS = {"international": "ascii", "native": "devanagari"}


def build_payload(numerals_format):
    require(numerals_format in FORMATS, "Choose an explicit documented numeral format.")
    row = select_fixture("code-a")
    require(row["kind"] == "identifier" and len(row["reference"]) <= 1000,
            "Unexpected fixed identifier fixture.")
    return ({
        "input": row["reference"],
        "source_language_code": "en-IN",
        "target_language_code": "hi-IN",
        "model": "mayura:v1",
        "mode": "formal",
        "numerals_format": numerals_format,
    }, row["cue"])


def parse_translation(obj, key):
    # A narrow, bounded local subset of the documented successful response,
    # not validation of translation language, semantics, or identifier presence.
    require(type(obj) is dict and set(obj) == {"request_id", "translated_text", "source_language_code"},
            "Unexpected translation response fields.")
    request_id = obj["request_id"]
    text = obj["translated_text"]
    require(request_id is None or type(request_id) is str and 0 < len(request_id) <= 128
            and all(32 <= ord(c) <= 126 for c in request_id),
            "Unexpected translation request identifier.")
    require(obj["source_language_code"] == "en-IN", "Unexpected translation source language.")
    require(type(text) is str and 0 < len(text) <= 4096
            and any(not c.isspace() and c not in "\u200c\u200d" for c in text)
            and all(not (ord(c) < 32 or 127 <= ord(c) <= 159 or 0xd800 <= ord(c) <= 0xdfff) for c in text),
            "Unexpected translated text.")
    # Check the decoded string as well as print_json's serialized output
    # guard: JSON escaping can otherwise hide a literal credential match.
    require(key not in text, "Unexpected sensitive text; output withheld.")
    # Request identifiers are not necessary for this local review.
    return {"translated_text": text, "source_language_code": "en-IN"}


def _emit_report(report, out, key=None):
    if out is not None and out is not sys.__stdout__:
        # Keep caller-supplied or redirected Python text streams unchanged.
        print_json(report, out, key)
        return
    # Stage the original serializer and its disclosure guard before touching
    # stdout. A buffered print can report success when fd 1 is absent or fail
    # only at interpreter shutdown. Do not retry a partial write or the request.
    staged = io.StringIO()
    print_json(report, staged, key)
    data = staged.getvalue().encode("ascii")
    if out is None or os.write(1, data) != len(data):
        raise OSError("translation report output unavailable")


def main(argv=None, *, key_reader=None, connection_factory=None, out=None, err=None):
    argv = sys.argv[1:] if argv is None else argv
    out = sys.stdout if out is None else out
    err = sys.stderr if err is None else err
    parser = ExactParser(description=__doc__)
    parser.add_argument("--numerals-format", required=True, choices=tuple(FORMATS),
                        help="Declared target digit representation, not an observed result.")
    parser.add_argument("--send", action="store_true",
                        help="Authorize one request for this fixed invented fixture.")
    # Exactly one selection and optional final consent flag. No duplicate,
    # abbreviated or unknown options, positional text, stdin or URL/key override.
    if argv != ["--help"] and not (len(argv) == 2 and argv[0] == "--numerals-format"
                                  or len(argv) == 3 and argv[0] == "--numerals-format" and argv[2] == "--send"):
        parser.error("invalid argument shape")
    args = parser.parse_args(argv)
    try:
        payload, reference = build_payload(args.numerals_format)
        body = encode_payload(payload)
        report = {
            "fixture": "code-a",
            "status": "local_preview_no_request",
            "scope": "Invented fixture only; no provider request, credential access, or translation-quality result.",
            "request_preview": {"method": "POST", "url": "https://api.sarvam.ai" + TRANSLATION_ENDPOINT,
                                "content_type": "application/json",
                                "json": payload, "json_sha256": hashlib.sha256(body).hexdigest(),
                                "input_characters": len(payload["input"])},
            "manual_token_review": {"reference_token": reference, "reference_digits": "ascii",
                                    "requested_candidate_digits": FORMATS[args.numerals_format],
                                    "limits": "Caller must select the corresponding complete literal token; no extraction or surrounding-meaning judgment."},
        }
        if not args.send:
            _emit_report(report, out)
            return 0
        require_no_tls_keylog()
        key = read_key(key_reader)
        obj = post_json(TRANSLATION_ENDPOINT, payload, key, connection_factory=connection_factory)
        report["status"] = "translation_response_manual_review"
        report["scope"] = "One invented fixture; structural response checks only, no automatic token extraction, language verification, or translation-quality result."
        report["translation"] = parse_translation(obj, key)
        _emit_report(report, out, key)
        return 0
    except FixtureError as exc:
        print(str(exc), file=err)
        return 2
    except (OSError, UnicodeError):
        message = "Local output unavailable; no automatic retry was made."
        try:
            if err is not None and err is sys.__stderr__:
                os.write(2, (message + "\n").encode("ascii"))
            elif err is not None:
                print(message, file=err)
        except (OSError, ValueError):
            pass  # The diagnostic channel is best effort; never retry the request.
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
