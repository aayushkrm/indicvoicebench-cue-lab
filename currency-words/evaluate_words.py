"""Pure local evaluation of explicitly supplied, invented policy-label controls."""
from collections import Counter
from inr_words import compare, MODES, MAX_MINOR_UNITS

LABELS = ("ACCEPT", "REJECT", "ABSTAIN")
FIELDS = {"id", "family", "mode", "reference", "candidate", "expected",
          "expected_reference_paise", "expected_candidate_paise"}


def _side_label(value):
    return value is None or type(value) is int and 0 <= value <= MAX_MINOR_UNITS


def evaluate_controls(controls, *, cohort):
    # No data discovery or arbitrary path loading. The caller verifies exact
    # frozen dataset bytes separately, then supplies closed rows.
    if type(cohort) is not str or cohort not in ("development", "independent_reviewer"):
        raise ValueError("invalid_cohort")
    if type(controls) is not list or not 1 <= len(controls) <= 1000:
        raise ValueError("invalid_controls")
    seen = set()
    for row in controls:
        if type(row) is not dict or row.keys() != FIELDS:
            raise ValueError("invalid_control_fields")
        for name in ("id", "family"):
            if type(row[name]) is not str or not 0 < len(row[name]) <= 2048:
                raise ValueError("invalid_control_identity")
        # Permit bounded JSON scalar non-string inputs as negative controls.
        for name in ("reference", "candidate"):
            v = row[name]
            if type(v) is str:
                if len(v) > 2048:
                    raise ValueError("invalid_control_text")
            elif v is not None and type(v) not in (int, bool, float):
                raise ValueError("invalid_control_input")
        if row["id"] in seen:
            raise ValueError("duplicate_id")
        seen.add(row["id"])
        if (type(row["mode"]) is not str or row["mode"] not in MODES
                or type(row["expected"]) is not str or row["expected"] not in LABELS
                or not _side_label(row["expected_reference_paise"])
                or not _side_label(row["expected_candidate_paise"])):
            raise ValueError("invalid_control_label")
        a, b = row["expected_reference_paise"], row["expected_candidate_paise"]
        if row["expected"] == "ACCEPT" and (a is None or b is None or a != b):
            raise ValueError("inconsistent_accept_label")
        if row["expected"] == "REJECT" and (a is None or b is None or a == b):
            raise ValueError("inconsistent_reject_label")

    expected_counts, observed_counts, mode_counts = Counter(), Counter(), Counter()
    matrix = {label: {observed: 0 for observed in LABELS} for label in LABELS}
    decisions_match = sides_match = rows_match = decisive = false_decisive = 0
    results, discordances = [], []
    for row in controls:
        compared = compare(row["reference"], row["candidate"], mode=row["mode"])
        expected, observed = row["expected"], compared["decision"]
        left_match = compared["reference"]["minor_units"] == row["expected_reference_paise"]
        right_match = compared["candidate"]["minor_units"] == row["expected_candidate_paise"]
        decision_match = expected == observed
        exact_match = decision_match and left_match and right_match
        record = {"id": row["id"], "family": row["family"], "mode": row["mode"],
                  "expected": expected,
                  "expected_reference_paise": row["expected_reference_paise"],
                  "expected_candidate_paise": row["expected_candidate_paise"],
                  "comparison": compared, "decision_match": decision_match,
                  "reference_side_match": left_match, "candidate_side_match": right_match,
                  "exact_match": exact_match}
        expected_counts[expected] += 1
        observed_counts[observed] += 1
        mode_counts[row["mode"]] += 1
        matrix[expected][observed] += 1
        decisions_match += decision_match
        sides_match += int(left_match) + int(right_match)
        rows_match += exact_match
        decisive += observed != "ABSTAIN"
        false_decisive += observed != "ABSTAIN" and not decision_match
        results.append(record)
        if not exact_match:
            discordances.append(record)
    return {"schema": "ivb-inr-word-controls-report/1", "cohort": cohort,
            "status": "CONSTRUCTED_WRITTEN_POLICY_CONTROLS_ONLY",
            "actual_results_present": False, "human_observations": 0, "provider_calls": 0,
            "total": len(controls), "expected_counts": {s: expected_counts[s] for s in LABELS},
            "observed_counts": {s: observed_counts[s] for s in LABELS},
            "mode_counts": {m: mode_counts[m] for m in MODES},
            "label_by_decision": matrix, "decision_matches": decisions_match,
            "side_matches": sides_match, "side_total": 2 * len(controls),
            "exact_row_matches": rows_match, "decisive": decisive,
            "false_decisive": false_decisive, "discordances": discordances, "rows": results}
