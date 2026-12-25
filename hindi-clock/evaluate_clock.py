"""Pure evaluation of explicitly supplied invented Hindi typed-clock policy controls."""
from collections import Counter
import math
from hindi_clock import compare

LABELS = ("ACCEPT", "REJECT", "ABSTAIN")
FIELDS = {"id", "family", "reference", "candidate", "stipulated_minute",
          "expected", "expected_reference_minute", "expected_candidate_minute"}


def _bound_json_value(value, depth=0):
    # Permit nonstring JSON-native negative controls, including bounded arrays
    # and objects, without string coercion or arbitrary user-defined behavior.
    t = type(value)
    if depth > 4:
        return False
    if value is None or t is bool:
        return True
    if t is str:
        return len(value) <= 2048
    if t is int:
        return value.bit_length() <= 4096
    if t is float:
        return math.isfinite(value)
    if t is list:
        return len(value) <= 32 and all(_bound_json_value(v, depth + 1) for v in value)
    if t is dict:
        return len(value) <= 32 and all(type(k) is str and len(k) <= 256 and _bound_json_value(v, depth + 1) for k, v in value.items())
    return False


def _side_label(value):
    return value is None or type(value) is int and 0 <= value <= 1439


def evaluate_controls(controls, *, cohort):
    """Closed in-memory authored rows; caller verifies frozen input identity."""
    if type(cohort) is not str or cohort not in ("development", "independent_reviewer"):
        raise ValueError("invalid_cohort")
    if type(controls) is not list or not 1 <= len(controls) <= 1000:
        raise ValueError("invalid_controls")
    seen = set()
    for row in controls:
        if type(row) is not dict or row.keys() != FIELDS:
            raise ValueError("invalid_control_fields")
        for name in ("id", "family"):
            if type(row[name]) is not str or not 0 < len(row[name]) <= 256:
                raise ValueError("invalid_control_identity")
        if row["id"] in seen:
            raise ValueError("duplicate_id")
        seen.add(row["id"])
        if not all(_bound_json_value(row[name]) for name in ("reference", "candidate", "stipulated_minute")):
            raise ValueError("invalid_control_input")
        if (type(row["expected"]) is not str or row["expected"] not in LABELS
                or not _side_label(row["expected_reference_minute"])
                or not _side_label(row["expected_candidate_minute"])):
            raise ValueError("invalid_control_label")
        a, b, s = row["expected_reference_minute"], row["expected_candidate_minute"], row["stipulated_minute"]
        if row["expected"] in ("ACCEPT", "REJECT"):
            if not (type(s) is int and 0 <= s <= 1439 and a == s and b is not None):
                raise ValueError("inconsistent_decisive_label")
            if (a == b) != (row["expected"] == "ACCEPT"):
                raise ValueError("inconsistent_decisive_label")

    expected_counts, observed_counts = Counter(), Counter()
    matrix = {label: {observed: 0 for observed in LABELS} for label in LABELS}
    decisions_match = sides_match = rows_match = decisive = false_decisive = 0
    results, discordances = [], []
    for row in controls:
        compared = compare(row["reference"], row["candidate"], stipulated_minute=row["stipulated_minute"])
        expected, observed = row["expected"], compared["decision"]
        left_match = compared["reference"]["minute_of_day"] == row["expected_reference_minute"]
        right_match = compared["candidate"]["minute_of_day"] == row["expected_candidate_minute"]
        decision_match = expected == observed
        exact_match = decision_match and left_match and right_match
        record = {"id": row["id"], "family": row["family"], "expected": expected,
                  "expected_reference_minute": row["expected_reference_minute"],
                  "expected_candidate_minute": row["expected_candidate_minute"],
                  "comparison": compared, "decision_match": decision_match,
                  "reference_side_match": left_match, "candidate_side_match": right_match,
                  "exact_match": exact_match}
        expected_counts[expected] += 1
        observed_counts[observed] += 1
        matrix[expected][observed] += 1
        decisions_match += decision_match
        sides_match += int(left_match) + int(right_match)
        rows_match += exact_match
        decisive += observed != "ABSTAIN"
        false_decisive += observed != "ABSTAIN" and not decision_match
        results.append(record)
        if not exact_match:
            discordances.append(record)
    return {"schema": "ivb-hindi-machine-clock-controls-report/1", "cohort": cohort,
            "status": "CONSTRUCTED_WRITTEN_POLICY_CONTROLS_ONLY",
            "actual_results_present": False, "human_observations": 0, "provider_calls": 0,
            "total": len(controls), "expected_counts": {s: expected_counts[s] for s in LABELS},
            "observed_counts": {s: observed_counts[s] for s in LABELS},
            "label_by_decision": matrix, "decision_matches": decisions_match,
            "side_matches": sides_match, "side_total": 2 * len(controls),
            "exact_row_matches": rows_match, "decisive": decisive,
            "false_decisive": false_decisive, "discordances": discordances, "rows": results}
