"""Prospective literal concordance of two valid blinded record structures.

No audio, reference labels, semantic normalization, identity verification,
network or quality/accuracy inference. Use only trusted local code and private
caller-selected manifest and observation JSON.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys

from validate import (
    MAX_JSON_BYTES, STATUSES, ValidationError, digest, parse_json,
    read_json_bytes, require, validate_manifest, validate_observations,
)

_SCOPE = ("Counts of paired report structures and literal typed reports only. "
          "Audio digests are declared metadata; no hearing, distinct people, "
          "blindness, correctness, semantic equivalence or speech/model quality "
          "is verified.")
_FIELDS = ("clock", "identifier")
_BYTE_ERROR = "Each concordance input must be exact bounded JSON bytes."
_ARGUMENT_ERROR = "Invalid or incomplete arguments. Use --help."


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _check_digest(value):
    require(type(value) is str and digest(value),
            "Provide the previously sealed lowercase manifest SHA-256.")


def _check_bytes(raw):
    require(type(raw) is bytes and 0 < len(raw) <= MAX_JSON_BYTES, _BYTE_ERROR)


def _manifest(raw, manifest_sha256):
    require(_sha(raw) == manifest_sha256,
            "Blinded manifest bytes do not match the declared digest.")
    m = validate_manifest(parse_json(raw))
    require(m["mode"] == "recorded",
            "Concordance requires a recorded-mode manifest.")
    return m


def _record(raw, m, manifest_sha256):
    record = parse_json(raw)
    validate_observations(record, m, manifest_sha256)
    return record


def _typed_report(row, kind):
    field = row["perceived_field"]
    if kind == "clock":
        return (field["hour"], field["minute"], field["basis"],
                field["daypart"], row["relation"])
    return (field["digits"], row["relation"])


def _report(m, a, b, manifest_sha256, raw_a, raw_b):
    # Both records have already been independently and completely validated.
    require(a["listener_code"] != b["listener_code"],
            "Concordance requires distinct opaque listener codes.")
    by_kind = {
        kind: {
            "clip_rows": 0,
            "status_pair_counts": [[0 for _ in STATUSES] for _ in STATUSES],
            "comparable": 0,
            "equal_exact_report": 0,
            "different_exact_report": 0,
        }
        for kind in _FIELDS
    }
    for clip, row_a, row_b in zip(m["clips"], a["observations"], b["observations"]):
        kind = clip["field_kind"]
        group = by_kind[kind]
        i, j = STATUSES.index(row_a["status"]), STATUSES.index(row_b["status"])
        group["clip_rows"] += 1
        group["status_pair_counts"][i][j] += 1
        if row_a["status"] == row_b["status"] == "reported":
            group["comparable"] += 1
            key = ("equal_exact_report" if _typed_report(row_a, kind) ==
                   _typed_report(row_b, kind) else "different_exact_report")
            group[key] += 1
    count = len(m["clips"])
    unique = len({clip["audio_sha256"] for clip in m["clips"]})
    return {
        "schema": "cue-lab-listener-concordance/1",
        "status": "paired_record_structure_valid",
        "human_observations_verified": False,
        "manifest_sha256": manifest_sha256,
        "observations_sha256": {"a": _sha(raw_a), "b": _sha(raw_b)},
        "prior_exposure": {"a": a["prior_exposure"], "b": b["prior_exposure"]},
        "clip_rows": count,
        "unique_declared_audio_digests": unique,
        "declared_repeated_digest_rows": count - unique,
        "status_order": list(STATUSES),
        "by_field_kind": by_kind,
        "scope": _SCOPE,
    }


def compare_records(manifest_bytes, *, manifest_sha256, observations_a_bytes,
                    observations_b_bytes):
    """Return fresh literal report counts from exact bounded JSON bytes.

    The caller supplies the previously sealed manifest digest. A/B are ordered
    inputs; differing opaque codes do not prove separate people. Raises the
    existing sanitized ValidationError for invalid input. No bytes are read
    from files or sent elsewhere by this interface.
    """
    _check_digest(manifest_sha256)
    for raw in (manifest_bytes, observations_a_bytes, observations_b_bytes):
        _check_bytes(raw)
    m = _manifest(manifest_bytes, manifest_sha256)
    a = _record(observations_a_bytes, m, manifest_sha256)
    b = _record(observations_b_bytes, m, manifest_sha256)
    return _report(m, a, b, manifest_sha256, observations_a_bytes,
                   observations_b_bytes)


class _ArgumentError(Exception):
    """Fixed parser failure, with no echoed argument content."""


class _ExactParser(argparse.ArgumentParser):
    def error(self, message):
        raise _ArgumentError(_ARGUMENT_ERROR) from None


class _Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest, None) is not None:
            parser.error(_ARGUMENT_ERROR)
        setattr(namespace, self.dest, values)


def _parser():
    p = _ExactParser(prog="concordance.py", description=__doc__,
                     allow_abbrev=False)
    p.add_argument("--manifest", action=_Once, required=True,
                   help="Explicit blinded manifest JSON.")
    p.add_argument("--manifest-sha", action=_Once, required=True,
                   help="Previously sealed SHA-256 of the exact manifest.")
    p.add_argument("--observations-a", action=_Once, required=True,
                   help="Explicit first observation JSON.")
    p.add_argument("--observations-b", action=_Once, required=True,
                   help="Explicit second observation JSON.")
    return p


def main(argv=None, *, out=None, err=None):
    out = sys.stdout if out is None else out
    err = sys.stderr if err is None else err
    p = _parser()
    try:
        args = p.parse_args(argv)
    except _ArgumentError:
        p.print_usage(file=err)
        print(_ARGUMENT_ERROR, file=err)
        return 2
    try:
        _check_digest(args.manifest_sha)
        mb = read_json_bytes(args.manifest)
        m = _manifest(mb, args.manifest_sha)
        raw_a = read_json_bytes(args.observations_a)
        a = _record(raw_a, m, args.manifest_sha)
        raw_b = read_json_bytes(args.observations_b)
        b = _record(raw_b, m, args.manifest_sha)
        result = _report(m, a, b, args.manifest_sha, raw_a, raw_b)
    except ValidationError as exc:
        print(str(exc), file=err)
        return 2
    print(json.dumps(result, ensure_ascii=True, sort_keys=True), file=out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
