"""Replay only the two exact bundled, invented complete-trace cohorts."""
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import stat
import sys

from civil_date import compare

DECISIONS = ("ACCEPT", "REJECT", "ABSTAIN")
_FIXTURE_DIR = Path(__file__).absolute().parent
_FIXTURES = {
    "development": ("development-controls.json", 167463,
                    "242c359fa4fc900e55456b9e1262ed4251cc9f3ce564d54c9fe4100b90892e85", 136,
                    "cue-lab-civil-date-development-controls/1",
                    "CONSTRUCTED_WRITTEN_POLICY_DEVELOPMENT_NOT_SPEECH_OR_POPULATION_ACCURACY",
                    "cue-lab-civil-date-development-result/1",
                    "CONSTRUCTED_VISIBLE_DEVELOPMENT_FULL_TRACES_NOT_SPEECH_OR_POPULATION_ACCURACY"),
    "reviewer_visible_regression": ("reviewer-controls.json", 193816,
                    "1086f56f00798e4432fc99979af5423764220416ce72f477df149f95d0d0b711", 152,
                    "cue-lab-civil-date-reviewer-controls/1",
                    "CONSTRUCTED_VISIBLE_REVIEWER_FULL_TRACES_NOT_SPEECH_OR_POPULATION_ACCURACY",
                    "cue-lab-civil-date-reviewer-result/1",
                    "CONSTRUCTED_VISIBLE_REVIEWER_FULL_TRACES_NOT_SPEECH_OR_POPULATION_ACCURACY"),
}


def _signature(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_nlink, info.st_size,
            info.st_mtime_ns, info.st_ctime_ns)


def _regular(info, size):
    return stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size == size


def _read_fixed(name, size, digest):
    """Trusted checkout only; bounded descriptor read of one fixed adjacent fixture."""
    if (os.name != "posix" or not all(hasattr(os, k) for k in
            ("O_NOFOLLOW", "O_NONBLOCK", "O_DIRECTORY", "O_CLOEXEC"))
            or not {os.open, os.stat}.issubset(os.supports_dir_fd)
            or os.stat not in os.supports_follow_symlinks):
        raise ValueError("fixture_platform_refused")
    if size > 1024 * 1024:
        raise ValueError("fixture_integrity_refused")
    directory = fd = None
    try:
        directory = os.open(_FIXTURE_DIR, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        before = os.stat(name, dir_fd=directory, follow_symlinks=False)
        if not _regular(before, size):
            raise ValueError("fixture_integrity_refused")
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
                     dir_fd=directory)
        opened = os.fstat(fd)
        if _signature(opened) != _signature(before):
            raise ValueError("fixture_integrity_refused")
        data = bytearray()
        while len(data) <= size:
            block = os.read(fd, min(65536, size + 1 - len(data)))
            if not block:
                break
            data.extend(block)
        after = os.fstat(fd)
        named = os.stat(name, dir_fd=directory, follow_symlinks=False)
        if (len(data) != size or _signature(before) != _signature(after)
                or _signature(before) != _signature(named) or sha256(data).hexdigest() != digest):
            raise ValueError("fixture_integrity_refused")
        return bytes(data)
    except OSError:
        raise ValueError("fixture_io_refused") from None
    finally:
        if fd is not None:
            os.close(fd)
        if directory is not None:
            os.close(directory)


def _load_visible(cohort):
    if type(cohort) is not str or cohort not in _FIXTURES:
        raise ValueError("invalid_fixed_cohort")
    name, size, digest, n, schema, classification, out_schema, out_classification = _FIXTURES[cohort]
    try:
        doc = json.loads(_read_fixed(name, size, digest))
    except (UnicodeError, json.JSONDecodeError):
        raise ValueError("fixture_structure_refused") from None
    keys = {"schema", "classification", "rows"}
    if cohort == "reviewer_visible_regression":
        keys.add("counts")
    if (type(doc) is not dict or set(doc) != keys or doc["schema"] != schema
            or doc["classification"] != classification or type(doc["rows"]) is not list
            or len(doc["rows"]) != n):
        raise ValueError("fixture_structure_refused")
    expected_keys = {"schema", "decision", "reason", "stipulated_date", "reference", "candidate"}
    side_keys = {"supported", "reason", "context", "order", "separator", "digit_script",
                 "ymd", "canonical_ascii_yyyy_mm_dd"}
    seen = set()
    rows = []
    input_keys = {"reference", "candidate", "stipulated_date"}
    for row in doc["rows"]:
        if cohort == "development":
            if type(row) is not dict or set(row) != input_keys | {"id", "family", "expected"}:
                raise ValueError("fixture_structure_refused")
            family = row["family"]
            inputs = {k: row[k] for k in input_keys}
        else:
            if type(row) is not dict or set(row) != {"id", "group", "input", "expected"}:
                raise ValueError("fixture_structure_refused")
            family = row["group"]
            inputs = row["input"]
            if type(inputs) is not dict or set(inputs) != input_keys:
                raise ValueError("fixture_structure_refused")
        if (type(row["id"]) is not str or not 0 < len(row["id"]) <= 32 or row["id"] in seen
                or type(family) is not str or not 0 < len(family) <= 128):
            raise ValueError("fixture_structure_refused")
        expected = row["expected"]
        if (type(expected) is not dict or set(expected) != expected_keys
                or expected["schema"] != "cue-lab-civil-date-comparison/1"
                or expected["decision"] not in DECISIONS
                or any(type(expected[k]) is not dict or set(expected[k]) != side_keys
                       for k in ("reference", "candidate"))):
            raise ValueError("fixture_structure_refused")
        seen.add(row["id"])
        rows.append((row["id"], family, inputs, expected))
    if cohort == "reviewer_visible_regression" and doc["counts"] != dict(Counter(row[3]["decision"] for row in rows)):
        raise ValueError("fixture_structure_refused")
    return rows, digest, out_schema, out_classification


def evaluate_visible_controls(cohort):
    """Fixed constructed cohorts; expected values never enter the comparator."""
    rows, digest, schema, classification = _load_visible(cohort)
    matrix = {a: {b: 0 for b in DECISIONS} for a in DECISIONS}
    traces = []
    decisions = sides = support_and_values = wrong_decisive = 0
    for identity, family, inputs, expected in rows:
        observed = compare(inputs["reference"], inputs["candidate"], stipulated_date=inputs["stipulated_date"])
        matrix[expected["decision"]][observed["decision"]] += 1
        decisions += expected["decision"] == observed["decision"]
        wrong_decisive += observed["decision"] != "ABSTAIN" and observed["decision"] != expected["decision"]
        for key in ("reference", "candidate"):
            sides += expected[key] == observed[key]
            support_and_values += (expected[key]["supported"] == observed[key]["supported"]
                                   and expected[key]["ymd"] == observed[key]["ymd"])
        traces.append({"id": identity, "family": family, "expected": expected,
                       "observed": observed, "full_trace_match": expected == observed})
    pred = Counter(t["observed"]["decision"] for t in traces)
    return {
        "schema": schema, "classification": classification, "fixture_sha256": digest,
        "rows": len(rows), "matrix_expected_by_observed": matrix,
        "observed_decision_counts": {d: pred[d] for d in DECISIONS},
        "decisive": pred["ACCEPT"] + pred["REJECT"], "wrong_decisive": wrong_decisive,
        "decision_matches": decisions, "side_supported_and_value_matches": support_and_values,
        "side_full_trace_matches": sides,
        "full_comparison_trace_matches": sum(t["full_trace_match"] for t in traces),
        "discordance_ids": [t["id"] for t in traces if not t["full_trace_match"]], "traces": traces,
    }


def main(argv):
    # No path, filter, external data or arbitrary cohort argument is accepted.
    if argv:
        print("fixed_cohorts_only", file=sys.stderr)
        return 2
    try:
        reports = {key: evaluate_visible_controls(key) for key in _FIXTURES}
    except ValueError as exc:
        # Only fixed loader refusal codes are produced; don't expose arbitrary errors.
        allowed = {"fixture_platform_refused", "fixture_integrity_refused",
                   "fixture_structure_refused", "fixture_io_refused", "invalid_fixed_cohort"}
        print(str(exc) if str(exc) in allowed else "fixture_refused", file=sys.stderr)
        return 1
    print(json.dumps({key: {k: v for k, v in report.items() if k != "traces"}
                      for key, report in reports.items()}, indent=2, sort_keys=True))
    return 1 if any(report["discordance_ids"] for report in reports.values()) else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
