"""Offline independently bound intent / Dictate pair review.

No service calls, rewriting, inference from degraded text or speech scoring.
Uses the original SHA-verified time/code Core for each written surface.
"""
import json
import os
import sys

from dictate_clip import RECEIPT_SCHEMA, validate_pair, validate_surfaces
from transcribe import AdapterError
from review_transcript import (
    BOUND_INTENT_SCHEMA, CORE_SHA256, INTENT_UNITS, OUTPUT_MAX,
    STATUS_EXIT, WAV_SHA256_PATTERN, Refusal, _compare, _parse_record,
    _read_stdin, _split, digest,
)

RESULT_SCHEMA = "cue-lab-written-dictate-review/1"
# This public snapshot appears in the official product blog, but is not
# listed in the current API catalog's dated snapshots. A separate local
# caller-stipulated review format avoids treating a manually captured pair
# as a receipt from the pinned clip client. Never use it to authorize send.
REVIEW_ONLY_SCHEMA = "cue-lab-review-only-dictate-pair/1"
REVIEW_ONLY_MODEL = "dictate-v1-2026-11-11"
REVIEW_ONLY_RESULT_SCHEMA = "cue-lab-written-dictate-review-only/1"


def parse(raw):
    first, second = _split(raw)
    intent = _parse_record(first)
    keys = {"schema", "kind", "reference", "stipulatedCue", "expected_wav_sha256"}
    if (type(intent) is not dict or set(intent) != keys
            or any(type(v) is not str for v in intent.values())
            or intent["schema"] != BOUND_INTENT_SCHEMA
            or intent["kind"] not in ("clock", "identifier")):
        raise Refusal("invalid_bound_intent")
    if any(len(intent[k].encode("utf-16-le")) // 2 > INTENT_UNITS
           for k in ("reference", "stipulatedCue")):
        raise Refusal("intent_text_limit")
    expected = intent["expected_wav_sha256"]
    if not WAV_SHA256_PATTERN.fullmatch(expected):
        raise Refusal("invalid_expected_wav_sha256")
    receipt = _parse_record(second)
    fields = ("model", "language_code", "transcript", "text", "degraded")
    if type(receipt) is not dict or receipt.get("schema") not in (RECEIPT_SCHEMA, REVIEW_ONLY_SCHEMA):
        raise Refusal("invalid_dictate_receipt")
    review_only = receipt["schema"] == REVIEW_ONLY_SCHEMA
    digest_key = "declared_wav_sha256" if review_only else "wav_sha256"
    if (set(receipt) != {*fields, "schema", digest_key}
            or type(receipt[digest_key]) is not str):
        raise Refusal("invalid_dictate_receipt")
    try:
        if review_only:
            if type(receipt["model"]) is not str or receipt["model"] != REVIEW_ONLY_MODEL:
                raise Refusal("invalid_review_only_model")
            validate_surfaces(*(receipt[k] for k in fields[1:]))
        else:
            validate_pair(*(receipt[k] for k in fields))
    except AdapterError:
        raise Refusal("invalid_dictate_pair") from None
    wav_hash = receipt[digest_key]
    if not WAV_SHA256_PATTERN.fullmatch(wav_hash):
        raise Refusal("invalid_declared_wav_sha256" if review_only else "invalid_receipt_wav_sha256")
    if wav_hash != expected:
        raise Refusal("wav_digest_mismatch")
    # Keep the exact independently parsed strings, not repaired forms.
    return intent, receipt, digest(first), digest(second)


def report(intent, receipt, intent_hash, receipt_hash):
    kind, ref, cue = intent["kind"], intent["reference"], intent["stipulatedCue"]
    before = _compare(kind, ref, receipt["transcript"], cue)
    degraded = receipt["degraded"]
    if degraded is not None:
        # The second surface is raw fallback, not an observed successful
        # finishing stage. Preserve the raw trace but invent no transition.
        after = transition = flags = None
        status, exit_code = "HOLD_DEGRADED", 11
    else:
        after = _compare(kind, ref, receipt["text"], cue)
        a, b = before["state"], after["state"]
        transition = {"baseline": a, "proposed": b}
        flags = {"lost_accept": a == "accept" and b != "accept",
                 "newly_rejected": a != "reject" and b == "reject",
                 "newly_unresolved": a != "abstain" and b == "abstain"}
        if b == "accept":
            # A matching finished token does not establish that the raw
            # recognition text preserved the field. Keep both exact traces;
            # only both written checks accepting earns an accept exit.
            if a == "accept":
                status, exit_code = "BOTH_WRITTEN_CHECKS_ACCEPTED", STATUS_EXIT["accept"]
            else:
                status, exit_code = "REVIEW_ACCEPTED_FINISH_UNVERIFIED_RAW", STATUS_EXIT["abstain"]
        else:
            status = {"reject": "BLOCK_PROPOSED_REJECT",
                      "abstain": "REVIEW_PROPOSED_ABSTAIN"}[b]
            exit_code = STATUS_EXIT[b]
    # Both hashes are local declared metadata, not authenticated provider
    # lineage; raw written texts, reference, request IDs, usage stay out.
    if receipt["schema"] == REVIEW_ONLY_SCHEMA:
        result = {"schema": REVIEW_ONLY_RESULT_SCHEMA, "kind": kind,
                  "intent_sha256": intent_hash, "pair_sha256": receipt_hash,
                  "core_sha256": CORE_SHA256,
                  "declared_wav_sha256": receipt["declared_wav_sha256"],
                  "declared_wav_digest_match": True}
    else:
        result = {"schema": RESULT_SCHEMA, "kind": kind,
                  "intent_sha256": intent_hash, "receipt_sha256": receipt_hash,
                  "core_sha256": CORE_SHA256, "wav_sha256": receipt["wav_sha256"],
                  "local_wav_digest_match": True}
    result.update({"model": receipt["model"], "degraded": degraded,
                   "review_status": status, "raw_comparison": before,
                   "finished_comparison": after, "transition": transition, "flags": flags})
    try:
        raw = (json.dumps(result, ensure_ascii=True, allow_nan=False,
                          separators=(",", ":")) + "\n").encode("ascii")
    except Exception:
        raise Refusal("output_serialization", 3) from None
    if len(raw) > OUTPUT_MAX:
        raise Refusal("output_limit", 3)
    return raw, exit_code


def main(argv=None):
    try:
        if (sys.argv[1:] if argv is None else argv):
            raise Refusal("invalid_arguments")
        raw, code = report(*parse(_read_stdin()))
        try:
            if os.write(1, raw) != len(raw):
                raise Refusal("stdout_io", 3)
        except Exception:
            raise Refusal("stdout_io", 3) from None
        return code
    except Refusal as refusal:
        try:
            os.write(2, (refusal.code + "\n").encode("ascii"))
        except OSError:
            pass
        return refusal.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
