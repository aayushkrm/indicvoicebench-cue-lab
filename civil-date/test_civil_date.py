"""Constructed local arithmetic, exact traces and refusal boundary tests."""
from copy import deepcopy
from datetime import date
from itertools import product
import io
import os
from pathlib import Path
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from unittest.mock import patch

from civil_date import compare, parse_field
import evaluate_controls as runner
from evaluate_controls import evaluate_visible_controls

CONTEXTS = (
    ("workshop_enrollment", "Workshop enrollment date"),
    ("archive_release", "Archive release date"),
    ("exhibition_opening", "Exhibition opening date"),
)
DEV = str.maketrans("0123456789", "०१२३४५६७८९")
SIDE_KEYS = {"supported", "reason", "context", "order", "separator", "digit_script",
             "ymd", "canonical_ascii_yyyy_mm_dd"}
COMPARISON_KEYS = {"schema", "decision", "reason", "stipulated_date", "reference", "candidate"}


def field(ymd, label=CONTEXTS[0][1], order="YMD", separator="-", script="ascii"):
    """Independent test renderer, no call to comparator internals."""
    y, m, d = ymd
    modes = {"YMD": (f"{y:04}", f"{m:02}", f"{d:02}"),
             "DMY": (f"{d:02}", f"{m:02}", f"{y:04}"),
             "MDY": (f"{m:02}", f"{d:02}", f"{y:04}")}
    token = separator.join(modes[order])
    if script == "devanagari":
        token = token.translate(DEV)
    return f"{label} [{order}]: {token}."


def date_or_none(year, month, day):
    try:
        return date(year, month, day)
    except ValueError:
        return None


class DateTests(unittest.TestCase):
    def assert_invalid(self, trace, reason, **known):
        want = dict.fromkeys(SIDE_KEYS)
        want.update(supported=False, reason=reason, **known)
        self.assertEqual(trace, want)

    def assert_parsed(self, trace, ymd, context, order, separator, script):
        self.assertEqual(trace, {
            "supported": True, "reason": "parsed_exact_civil_date",
            "context": context, "order": order, "separator": separator,
            "digit_script": script, "ymd": list(ymd),
            "canonical_ascii_yyyy_mm_dd": date(*ymd).isoformat(),
        })

    def test_locked_development_complete_traces(self):
        result = evaluate_visible_controls("development")
        self.assertEqual(result["rows"], 136)
        self.assertEqual(result["decision_matches"], 136)
        self.assertEqual(result["side_full_trace_matches"], 272)
        self.assertEqual(result["side_supported_and_value_matches"], 272)
        self.assertEqual(result["full_comparison_trace_matches"], 136)
        self.assertEqual(result["observed_decision_counts"], {"ACCEPT": 24, "REJECT": 24, "ABSTAIN": 88})
        self.assertEqual(result["wrong_decisive"], 0)
        self.assertEqual(result["discordance_ids"], [])

    def test_visible_reviewer_complete_traces(self):
        result = evaluate_visible_controls("reviewer_visible_regression")
        self.assertEqual(result["rows"], 152)
        self.assertEqual(result["decision_matches"], 152)
        self.assertEqual(result["side_full_trace_matches"], 304)
        self.assertEqual(result["side_supported_and_value_matches"], 304)
        self.assertEqual(result["full_comparison_trace_matches"], 152)
        self.assertEqual(result["observed_decision_counts"], {"ACCEPT": 36, "REJECT": 24, "ABSTAIN": 92})
        self.assertEqual(result["decisive"], 60)
        self.assertEqual(result["wrong_decisive"], 0)
        self.assertEqual(result["discordance_ids"], [])
        self.assertEqual(sum(t["observed"][side]["supported"] for t in result["traces"]
                             for side in ("reference", "candidate")), 235)

    def test_fixed_cohort_refused_before_io(self):
        with patch.object(runner.os, "open", side_effect=AssertionError("must not open")):
            for cohort in (None, 1, "missing", "development/", "../development", "reviewer"):
                with self.assertRaisesRegex(ValueError, "^invalid_fixed_cohort$"):
                    evaluate_visible_controls(cohort)

    @unittest.skipUnless(os.name == "posix", "fixed replay requires POSIX")
    def test_fixed_fixture_refuses_symlink_hardlink_fifo_and_size(self):
        fixture = Path(__file__).with_name("development-controls.json").read_bytes()
        with tempfile.TemporaryDirectory() as temp:
            d = Path(temp)
            target = d / "local-copy"
            target.write_bytes(fixture)
            selected = d / "development-controls.json"
            with patch.object(runner, "_FIXTURE_DIR", d):
                selected.symlink_to(target)
                with self.assertRaisesRegex(ValueError, "^fixture_integrity_refused$"):
                    evaluate_visible_controls("development")
                selected.unlink()
                os.link(target, selected)
                with self.assertRaisesRegex(ValueError, "^fixture_integrity_refused$"):
                    evaluate_visible_controls("development")
                selected.unlink()
                os.mkfifo(selected)
                with self.assertRaisesRegex(ValueError, "^fixture_integrity_refused$"):
                    evaluate_visible_controls("development")
                selected.unlink()
                selected.write_bytes(fixture + b" ")
                with self.assertRaisesRegex(ValueError, "^fixture_integrity_refused$"):
                    evaluate_visible_controls("development")

    @unittest.skipUnless(os.name == "posix", "fixed replay requires POSIX")
    def test_fixed_fixture_refuses_digest_missing_and_directory_link(self):
        fixture = Path(__file__).with_name("development-controls.json").read_bytes()
        with tempfile.TemporaryDirectory() as temp:
            d = Path(temp) / "trusted-fixture-copy"
            d.mkdir()
            selected = d / "development-controls.json"
            with patch.object(runner, "_FIXTURE_DIR", d):
                with self.assertRaisesRegex(ValueError, "^fixture_io_refused$"):
                    evaluate_visible_controls("development")
                selected.write_bytes(b" " + fixture[1:])
                with self.assertRaisesRegex(ValueError, "^fixture_integrity_refused$"):
                    evaluate_visible_controls("development")
                selected.write_bytes(fixture)
                result = evaluate_visible_controls("development")
                self.assertEqual(result["full_comparison_trace_matches"], 136)
            link = Path(temp) / "directory-link"
            link.symlink_to(d, target_is_directory=True)
            with patch.object(runner, "_FIXTURE_DIR", link):
                with self.assertRaisesRegex(ValueError, "^fixture_io_refused$"):
                    evaluate_visible_controls("development")

    def test_fixed_cli_refuses_arguments_without_access_or_echo(self):
        out, err = io.StringIO(), io.StringIO()
        with patch.object(runner, "evaluate_visible_controls", side_effect=AssertionError("must not read")), redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(runner.main(["invented-unapproved-input"]), 2)
        self.assertEqual(out.getvalue(), "")
        self.assertEqual(err.getvalue(), "fixed_cohorts_only\n")

    def test_all_positive_four_digit_years_february_29_against_datetime(self):
        # Independent standard-library Gregorian arithmetic; not language/ASR observations.
        for year in range(1, 10000):
            trace = parse_field(field((year, 2, 29)))
            expected = date_or_none(year, 2, 29)
            if expected is None:
                self.assert_invalid(trace, "invalid_gregorian_date", context=CONTEXTS[0][0],
                                    order="YMD", separator="-", digit_script="ascii")
            else:
                self.assert_parsed(trace, (year, 2, 29), CONTEXTS[0][0], "YMD", "-", "ascii")

    def test_month_end_boundary_every_residue_in_gregorian_cycle(self):
        # 400 consecutive years × 12 months × six selected day boundaries (0, 28..32).
        for year, month, day in product(range(2000, 2400), range(1, 13), (0, 28, 29, 30, 31, 32)):
            trace = parse_field(field((year, month, day)))
            expected = date_or_none(year, month, day)
            if expected is None:
                self.assert_invalid(trace, "invalid_gregorian_date", context=CONTEXTS[0][0],
                                    order="YMD", separator="-", digit_script="ascii")
            else:
                self.assert_parsed(trace, (year, month, day), CONTEXTS[0][0], "YMD", "-", "ascii")

    def test_three_contexts_all_twelve_encodings_on_eight_valid_examples(self):
        values = [
            ((1, 1, 1), (1, 1, 2)), ((9999, 12, 31), (9999, 12, 30)),
            ((2027, 4, 3), (2027, 3, 4)), ((1900, 2, 28), (1900, 3, 1)),
            ((2000, 2, 29), (2000, 3, 1)), ((2400, 2, 29), (2400, 2, 28)),
            ((1582, 10, 10), (1582, 10, 11)), ((2026, 12, 31), (2027, 1, 1)),
        ]
        for (context, label), (anchor, changed), order, separator, script in product(
                CONTEXTS, values, ("YMD", "DMY", "MDY"), ("-", "/"), ("ascii", "devanagari")):
            reference = field(anchor, label)
            equal = compare(reference, field(anchor, label, order, separator, script), stipulated_date=list(anchor))
            different = compare(reference, field(changed, label, order, separator, script), stipulated_date=list(anchor))
            self.assertEqual(set(equal), COMPARISON_KEYS)
            self.assertEqual((equal["decision"], equal["reason"]), ("ACCEPT", "equal_civil_date"))
            self.assertEqual((different["decision"], different["reason"]), ("REJECT", "different_civil_date"))
            self.assert_parsed(equal["candidate"], anchor, context, order, separator, script)
            self.assert_parsed(different["candidate"], changed, context, order, separator, script)

    def test_order_tag_not_inferred_even_if_other_inputs_disambiguate(self):
        left = "Workshop enrollment date [DMY]: 03/04/2027."
        right = "Workshop enrollment date [MDY]: 03/04/2027."
        v = compare(left, right, stipulated_date=[2027, 4, 3])
        self.assertEqual(v["decision"], "REJECT")
        self.assertEqual(v["candidate"]["ymd"], [2027, 3, 4])
        for untyped in ("03/04/2027.", "2027-04-03.", "31/12/2027.", "13/04/2027."):
            t = compare(left, "Workshop enrollment date " + untyped, stipulated_date=[2027, 4, 3])
            self.assertEqual(t["decision"], "ABSTAIN")
            self.assert_invalid(t["candidate"], "order_syntax", context=CONTEXTS[0][0])

    def test_exact_failure_stage_and_known_metadata(self):
        ctx = CONTEXTS[0][0]
        label = CONTEXTS[0][1]
        cases = [
            (label + " [YMD]: 2027-04-03. ", "context_syntax", {}),
            (label + "  [YMD]: 2027-04-03.", "order_syntax", {"context": ctx}),
            (label + " [YMD]:  2027-04-03.", "date_shape", {"context": ctx, "order": "YMD"}),
            (label + " [YMD]:  027-04-03.", "unsupported_digit_set",
             {"context": ctx, "order": "YMD", "separator": "-"}),
            (label + " [YMD]: 2027-04/03.", "date_shape", {"context": ctx, "order": "YMD"}),
            (label + " [YMD]: 2027-4-03.", "date_shape", {"context": ctx, "order": "YMD"}),
            (label + " [YMD]: २०२7-0４-03.", "unsupported_digit_set",
             {"context": ctx, "order": "YMD", "separator": "-"}),
            (label + " [YMD]: २०२7-04-03.", "mixed_digit_scripts",
             {"context": ctx, "order": "YMD", "separator": "-"}),
            (label + " [YMD]: २०२७-०४-३१.", "invalid_gregorian_date",
             {"context": ctx, "order": "YMD", "separator": "-", "digit_script": "devanagari"}),
        ]
        for raw, reason, known in cases:
            with self.subTest(reason=reason):
                self.assert_invalid(parse_field(raw), reason, **known)

    def test_exact_unicode_allowlists_and_mixed_precedence(self):
        label = CONTEXTS[0][1]
        for c in ("０", "٠", "۰", "০", "௦", "०".translate(str.maketrans({"०": "⓪"})),
                  "⁰", "𐒠", "\u200c", "\u200f", "\u2028", "\u00a0", "\0", "\udfff", "😀"):
            # This has a mixed allowed prefix but a later outside-set codepoint.
            trace = parse_field(f"{label} [YMD]: २०२7-0{c}-03.")
            self.assert_invalid(trace, "unsupported_digit_set", context=CONTEXTS[0][0],
                                order="YMD", separator="-")
        trace = parse_field(f"{label} [MDY]: ०४/٠3/२०२७.")
        self.assert_invalid(trace, "unsupported_digit_set", context=CONTEXTS[0][0],
                            order="MDY", separator="/")

    def test_nonstring_subclass_type_gates_without_invoking_user_methods(self):
        class BadStr(str):
            def __len__(self):
                raise AssertionError("must not inspect subclass")

        class BadObject:
            def __str__(self):
                raise AssertionError("must not coerce")
            def __repr__(self):
                raise AssertionError("must not echo")
            def __len__(self):
                raise AssertionError("must not inspect nonstring")

        class BadList(list):
            def __len__(self):
                raise AssertionError("must not inspect subclass")

        class BadInt(int):
            def __eq__(self, other):
                raise AssertionError("must not invoke subclass comparison")

        for value in (BadStr(field((2027, 4, 3))), BadObject(), None, 1, True, b"date", (), [], {}):
            self.assert_invalid(parse_field(value), "non_string")
        ref = field((2027, 4, 3))
        for value in (BadList([2027, 4, 3]), [BadInt(2027), 4, 3], BadObject(),
                      (2027, 4, 3), [2027, True, 3], [2027, 4, 3.0], [2027, 4, "3"]):
            r = compare(ref, ref, stipulated_date=value)
            self.assertEqual((r["decision"], r["reason"], r["stipulated_date"]),
                             ("ABSTAIN", "invalid_stipulated_date", None))
            self.assertEqual(r["reference"]["ymd"], [2027, 4, 3])
            self.assertEqual(r["candidate"]["ymd"], [2027, 4, 3])

    def test_mandatory_stipulation_and_decision_precedence(self):
        ref = field((2027, 4, 3))
        bad = "unsupported"
        c_diff = field((2027, 4, 4))
        c_ctx = field((2027, 4, 3), CONTEXTS[1][1])
        with self.assertRaises(TypeError):
            compare(ref, ref)
        examples = [
            (bad, c_diff, None, "reference_unsupported"),
            (ref, bad, [2027, 13, 1], "invalid_stipulated_date"),
            (ref, c_ctx, [2027, 2, 29], "invalid_stipulated_date"),
            (ref, bad, [2027, 4, 4], "reference_stipulation_mismatch"),
            (ref, c_ctx, [2027, 4, 4], "reference_stipulation_mismatch"),
            (ref, bad, [2027, 4, 3], "candidate_unsupported"),
            (ref, c_ctx, [2027, 4, 3], "context_mismatch"),
        ]
        for a, b, s, reason in examples:
            r = compare(a, b, stipulated_date=s)
            self.assertEqual((r["decision"], r["reason"]), ("ABSTAIN", reason))
            self.assertEqual(r["reference"], parse_field(a))
            self.assertEqual(r["candidate"], parse_field(b))

    def test_gregorian_limits_no_year_zero_or_temporal_extensions(self):
        label = CONTEXTS[0][1]
        for ymd in ((0, 1, 1), (1, 0, 1), (9999, 13, 1), (9999, 12, 32)):
            self.assert_invalid(parse_field(field(ymd)), "invalid_gregorian_date", context=CONTEXTS[0][0],
                                order="YMD", separator="-", digit_script="ascii")
        for text in ("10000-01-01", "-0001-01-01", "2027-04-03T00:00Z", "2027-04-03+05:30",
                     "2027-04-03 to 2027-04-04", "2027-04-03 CE", "approximately 2027-04-03",
                     "not 2027-04-03", "April 3, 2027", "tomorrow"):
            self.assertFalse(parse_field(f"{label} [YMD]: {text}.")["supported"])
        self.assert_parsed(parse_field(field((1, 1, 1))), (1, 1, 1), CONTEXTS[0][0], "YMD", "-", "ascii")
        self.assert_parsed(parse_field(field((9999, 12, 31))), (9999, 12, 31), CONTEXTS[0][0], "YMD", "-", "ascii")

    def test_length_codepoints_and_no_truncation(self):
        self.assert_invalid(parse_field("😀" * 160), "context_syntax")
        self.assert_invalid(parse_field("😀" * 161), "length_cap")
        good = field((2027, 4, 3))
        self.assert_invalid(parse_field(good + "x" * (161 - len(good))), "length_cap")
        self.assertFalse(parse_field(good + " ")["supported"])

    def test_fresh_closed_outputs_no_input_mutation_or_raw_echo(self):
        ref = field((2027, 4, 3))
        stip = [2027, 4, 3]
        original = deepcopy(stip)
        first = compare(ref, ref, stipulated_date=stip)
        self.assertEqual(stip, original)
        self.assertIsNot(first["stipulated_date"], stip)
        self.assertIsNot(first["reference"]["ymd"], first["candidate"]["ymd"])
        self.assertIsNot(first["reference"]["ymd"], first["stipulated_date"])
        first["reference"]["ymd"][0] = 99
        first["stipulated_date"][2] = 0
        self.assertEqual(stip, original)
        second = compare(ref, ref, stipulated_date=stip)
        self.assertEqual(second["reference"]["ymd"], original)
        self.assertEqual(second["candidate"]["ymd"], original)
        self.assertEqual(second["stipulated_date"], original)
        trace = compare("untrusted arbitrary synthetic marker", ref, stipulated_date=["untrusted", 4, 3])
        self.assertNotIn("untrusted", repr(trace))
        self.assertEqual(set(trace), COMPARISON_KEYS)
        self.assertEqual(set(trace["reference"]), SIDE_KEYS)
        self.assertEqual(set(trace["candidate"]), SIDE_KEYS)


if __name__ == "__main__":
    unittest.main()
