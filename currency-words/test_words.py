"""Independent arithmetic/grammar regressions with generated invented text only."""
import hashlib
import json
import os
from pathlib import Path
import random
import tempfile
import unittest
from unittest.mock import patch

import inr_words as w
from evaluate_words import evaluate_controls

HOME = Path(__file__).resolve().parent
ONE = ("", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine")
TEEN = ("ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen",
        "seventeen", "eighteen", "nineteen")
TEN = ("", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety")


def small(n, hyphen):
    if n < 10:
        return ONE[n]
    if n < 20:
        return TEEN[n-10]
    tens, units = divmod(n, 10)
    return TEN[tens] + (("-" if hyphen else " ") + ONE[units] if units else "")


def under1000(n, hyphen, internal_and):
    hundreds, remainder = divmod(n, 100)
    if not hundreds:
        return small(remainder, hyphen)
    return ONE[hundreds] + " hundred" + (
        (" and " if internal_and else " ") + small(remainder, hyphen) if remainder else "")


def render(whole, minor=0, *, hyphen=False, internal_and=False,
           residual_and=False, plural_scale=False, explicit_minor=True, context="ticket"):
    tokens = []
    remainder = whole
    for multiplier, scale in ((10**7, "crore"), (10**5, "lakh"), (1000, "thousand")):
        coefficient, remainder = divmod(remainder, multiplier)
        if coefficient:
            terminal_plural = plural_scale and not remainder and coefficient >= 2 and scale != "thousand"
            tokens.append(small(coefficient, hyphen) + " " + scale + ("s" if terminal_plural else ""))
    if remainder:
        tokens.append(("and " if residual_and and tokens and remainder < 100 else "") +
                      under1000(remainder, hyphen, internal_and))
    prefix = {"ticket": "The ticket price is ", "deposit": "The deposit amount is ",
              "booking": "The booking fee is "}[context]
    amount = (" ".join(tokens) if tokens else "zero") + (" Indian rupee" if whole == 1 else " Indian rupees")
    if explicit_minor:
        amount += " and " + (small(minor, hyphen) if minor else "zero") + (" paisa" if minor == 1 else " paise")
    return prefix + amount + "."


class Tests(unittest.TestCase):
    def expect_supported(self, field, exact):
        out = w.parse_words(field)
        self.assertTrue(out["supported"], (field, out))
        self.assertEqual(out["minor_units"], exact)
        self.assertEqual(out["whole_rupees"] * 100 + out["paise"], exact)
        self.assertEqual(sum(out["group_coefficients"][k] * multiplier
                             for k, multiplier in (("crore",10**7),("lakh",10**5),("thousand",1000),("units",1))),
                         out["whole_rupees"])
        self.assertEqual(out["source"], "words")
        return out

    def expect_unsupported(self, field, reason=None):
        out = w.parse_words(field)
        self.assertFalse(out["supported"], (field, out))
        for key in ("minor_units", "whole_rupees", "paise", "group_coefficients"):
            self.assertIsNone(out[key], (field, key))
        if reason:
            self.assertEqual(out["reason"], reason)

    def test_all_under1000_and_minor_spellings(self):
        # Every 0..999 final group under both independent conjunction/tens options.
        for n in range(1000):
            for h in (False, True):
                for a in (False, True):
                    self.expect_supported(render(n, hyphen=h, internal_and=a, explicit_minor=False),
                                          n * 100)
        # Every 0..99 paise under hyphen/space, with zero and unit agreement.
        for p in range(100):
            for h in (False, True):
                self.expect_supported(render(0, p, hyphen=h), p)

    def test_every_scale_coefficient(self):
        for mul in (10**7, 10**5, 1000):
            for n in range(1, 100):
                for h in (False, True):
                    for plural in (False, True):
                        self.expect_supported(render(mul*n, hyphen=h, plural_scale=plural, explicit_minor=False),
                                              mul*n*100)
                self.expect_supported(render(mul*n + 1, residual_and=True, explicit_minor=False), (mul*n+1)*100)

    def test_composed_indian_group_arithmetic_and_cap(self):
        # Deterministic generated format/scale exercise, not an independent holdout.
        rng = random.Random(20261226)
        for i in range(3000):
            rupees = rng.randrange(1_000_000_000)
            minor = rng.randrange(100)
            first = render(rupees, minor, hyphen=bool(i & 1),
                           internal_and=bool(i & 2), residual_and=bool(i & 4),
                           plural_scale=bool(i & 8))
            second = render(rupees, minor, hyphen=not bool(i & 1),
                            internal_and=not bool(i & 2), residual_and=not bool(i & 4),
                            plural_scale=not bool(i & 8))
            # The frozen codepoint cap applies before any partial value.
            for surface in (first, second):
                if len(surface) <= 160:
                    self.expect_supported(surface, 100*rupees + minor)
                else:
                    self.expect_unsupported(surface, "length_cap")
            result = w.compare(first, second, mode="words")
            self.assertEqual(result["decision"], "ACCEPT" if max(len(first),len(second))<=160 else "ABSTAIN")
        highest = render(999_999_999, 99, hyphen=True)
        self.expect_supported(highest, 99_999_999_999)

    def test_grammar_negative_boundaries(self):
        # Authored after policy freeze, local code-level regressions only.
        bad = (
            "one hundred crore", "one hundred lakh", "one hundred thousand",
            "one crore one crore", "one lakh two crore", "one thousand one lakh",
            "zero crore", "one lakh zero thousand", "two lakh and zero", "zero five",
            "one crores", "one lakhs", "two crores five lakh", "two lakhs one",
            "three thousands", "three hundreds", "two lakhs and four",
            "one thousand and two hundred", "one thousand and and two", "one and nine",
            "one hundred and", "one hundred and zero", "one hundred ten twenty",
            "one crore and two lakh", "one thousand and twenty and five",
            "twenty--one", "twenty- one", "twenty -one", "ten-one", "twenty-eleven",
            "twenty one two", "one and twenty", "one lakh twenty one hundred",
            "one million", "one arab", "one lac", "a thousand", "one thousandths",
            "minus one", "half", "one point one", "about ten", "one or two", "one hundred fifty-zero",
            "one  thousand", "one thousand ", " one thousand", "one, thousand",
            "One hundred", "fourty", "ninty", "ten hundred",
        )
        for cardinal in bad:
            self.expect_unsupported(f"The ticket price is {cardinal} Indian rupees.")
        for minor in ("one hundred", "zero one", "one lakh", "twenty--one", "one and nine",
                      "one point five", "one  paisa", "minus one", "half", "1"):
            self.expect_unsupported(f"The ticket price is two Indian rupees and {minor} paise.")

    def test_unit_agreement_and_zero(self):
        for whole in (0, 1, 2, 100, 10**7):
            for p in (0, 1, 2, 99):
                surface = render(whole, p)
                self.expect_supported(surface, 100*whole+p)
                wrong_rupee = surface.replace(" Indian rupee and ", " Indian rupees and ") if whole == 1 else surface.replace(" Indian rupees and ", " Indian rupee and ")
                wrong_paisa = surface.replace(" paisa.", " paise.") if p == 1 else surface.replace(" paise.", " paisa.")
                self.expect_unsupported(wrong_rupee, "whole_unit_agreement")
                self.expect_unsupported(wrong_paisa, "minor_unit_agreement")
        self.assertEqual(w.compare(render(0, explicit_minor=False), render(0), mode="words")["decision"], "ACCEPT")

    def test_context_currency_and_codepoints(self):
        base = render(21, 3)
        for value in (None, 1, 1.5, True, [], {}, b""):
            self.expect_unsupported(value, "non_string")
        for old, new in (
            ("The", "the"), ("price", "prices"), ("price is", "price may be"),
            ("Indian", "indian"), ("Indian", "INR"), ("Indian ", ""),
            ("Indian rupees", "₹"), ("Indian rupees", "US dollars"),
            ("Indian rupees", "Indian rupees INR"), (" and ", " And "),
            (" and ", " "), (".", "!"), (".", ".."), ("The ", " The "), ("The ", "The  ")):
            self.expect_unsupported(base.replace(old,new))
        for ch in ("\u00a0","\u202f","\u200b","\u202e","\u2011","\U0001f600","\ud800","\x00","\x7f","\t","\n"):
            self.expect_unsupported(base.replace("price ", "price"+ch), "disallowed_codepoint")
        self.expect_unsupported(base.replace("twenty one", "21"), "digit_surface")
        self.expect_unsupported("a"*161, "length_cap")
        self.assertNotEqual(w.parse_words("a"*160)["reason"], "length_cap")

    def test_context_mismatch_and_changed_value(self):
        for x in ("ticket", "booking", "deposit"):
            for y in ("ticket", "booking", "deposit"):
                out = w.compare(render(1234, 50, context=x), render(1234, 50, context=y), mode="words")
                self.assertEqual(out["decision"], "ACCEPT" if x == y else "ABSTAIN")
        self.assertEqual(w.compare(render(9,99),render(10,0), mode="words")["decision"], "REJECT")
        self.assertEqual(w.compare(render(9),render(9,1), mode="words")["decision"], "REJECT")
        # Unequal amounts in different supported contexts remain incomparable.
        candidate = "The booking fee is forty-three Indian rupees and one paisa."
        def expected_words_trace(context, whole):
            return {"supported": True, "reason": "parsed_exact_inr_words", "source": "words",
                    "context": context, "minor_units": whole*100+1, "notation": "named_words_components",
                    "whole_rupees": whole, "paise": 1,
                    "group_coefficients": {"crore": 0, "lakh": 0, "thousand": 0, "units": whole}}
        for mode, reference, expected_reference in (
            ("words", "The ticket price is forty-two Indian rupees and one paisa.",
             expected_words_trace("ticket", 42)),
            ("numeric_reference_to_words", "The ticket price is INR 42.01.",
             {"supported": True, "reason": "parsed_exact_inr", "source": "pinned_numeric_reference",
              "context": "ticket", "minor_units": 4201, "digit_script": "ascii",
              "grouping": "plain", "notation": "code_prefix"}),
        ):
            with self.subTest(mode=mode):
                out = w.compare(reference, candidate, mode=mode)
                self.assertEqual((out["decision"], out["reason"]), ("ABSTAIN", "context_mismatch"))
                for side, expected in (("reference", expected_reference),
                                       ("candidate", expected_words_trace("booking", 43))):
                    trace = out[side]
                    self.assertIs(trace["supported"], True)
                    self.assertIs(type(trace["minor_units"]), int)
                    self.assertEqual(trace, expected)

    def test_pinned_numeric_reference_only_and_exact_trace(self):
        numeric = w._read_pinned_numeric()
        for src in ("The ticket price is INR 1.01.", "The ticket price is ₹१.०१.",
                    "The ticket price is 1 Indian rupees and 1 paise.",
                    "The ticket price is ₹01.01."):
            result = w.compare(src, render(1,1), mode="numeric_reference_to_words")
            left = result["reference"].copy()
            self.assertEqual(left.pop("source"), "pinned_numeric_reference")
            self.assertEqual(left, numeric(src))
            self.assertEqual(result["decision"], "ACCEPT" if left["supported"] else "ABSTAIN")
        numeric_text = "The ticket price is INR 1.01."
        self.assertEqual(w.compare(numeric_text, render(1,1), mode="words")["decision"], "ABSTAIN")
        self.assertEqual(w.compare(render(1,1), render(1,1), mode="numeric_reference_to_words")["decision"], "ABSTAIN")
        for mode in w.MODES:
            self.assertEqual(w.compare(numeric_text, numeric_text, mode=mode)["decision"], "ABSTAIN")
        for mode in ("auto", None, [], True, "WORDS"):
            with self.assertRaises(ValueError):
                w.compare(render(1,1), render(1,1), mode=mode)
        with self.assertRaises(TypeError):
            w.compare(render(1,1), render(1,1))

    def test_verified_reference_refuses_replaced_bytes_and_object(self):
        original = HOME/"reference"/"inr_comparator.py"
        self.assertEqual(hashlib.sha256(original.read_bytes()).hexdigest(), w.NUMERIC_SOURCE_SHA256)
        with tempfile.TemporaryDirectory() as td:
            directory = Path(td)/"reference"
            directory.mkdir()
            target = directory/"inr_comparator.py"
            with patch.object(w, "__file__", str(Path(td)/"inr_words.py")):
                target.write_bytes(b"raise RuntimeError('MUST_NOT_EXECUTE')\n")
                with self.assertRaises(ValueError):
                    w._read_pinned_numeric()
                target.unlink()
                os.symlink(original, target)
                with self.assertRaises(OSError):
                    w._read_pinned_numeric()
                target.unlink()
                os.mkfifo(target)
                with self.assertRaises(ValueError):
                    w._read_pinned_numeric()
                target.unlink()
                target.write_bytes(original.read_bytes())
                self.assertEqual(w._read_pinned_numeric()("The ticket price is INR 0.")["minor_units"], 0)

    def test_evaluator_closed_schema_and_exact_side_checks(self):
        row = {"id":"T", "family":"test", "mode":"words",
               "reference":render(1,1), "candidate":render(1,1), "expected":"ACCEPT",
               "expected_reference_paise":101, "expected_candidate_paise":101}
        report = evaluate_controls([row], cohort="development")
        self.assertEqual(report["exact_row_matches"], 1)
        self.assertEqual(report["side_matches"], 2)
        r = {**row, "expected_reference_paise":102, "expected_candidate_paise":102}
        report = evaluate_controls([r], cohort="independent_reviewer")
        self.assertEqual(report["decision_matches"],1)
        self.assertEqual(report["side_matches"],0)
        self.assertEqual(report["exact_row_matches"],0)
        self.assertEqual(len(report["discordances"]),1)
        for rows in ([row,row], [{**row,"expected_reference_paise":True}],
                     [{**row,"expected":"REJECT"}], [{**row,"unknown":1}],
                     [{**row,"mode":"auto"}], [{**row,"reference":{}}]):
            with self.assertRaises(ValueError):
                evaluate_controls(rows, cohort="development")
        with self.assertRaises(ValueError):
            evaluate_controls([row], cohort="live")
        report = evaluate_controls([{**row, "expected":"ABSTAIN"}], cohort="development")
        self.assertEqual(report["false_decisive"],1)

    def test_exact_frozen_development_rows(self):
        raw = (HOME/"development-controls.json").read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),"b9728699740a40df121c0b50b15e305ea5bd2c16c2c7a9323be3e93f110de629")
        controls = json.loads(raw)["controls"]
        report = evaluate_controls(controls, cohort="development")
        self.assertEqual(report["total"], 130)
        self.assertEqual(report["exact_row_matches"],130)
        self.assertEqual(report["side_matches"],260)
        self.assertEqual(report["decisive"],60)
        self.assertEqual(report["false_decisive"],0)
        self.assertEqual(report["discordances"],[])

    def test_visible_reviewer_regression(self):
        raw = (HOME/"reviewer-controls.json").read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),"d1bc9b89b417b81c0982de4058f9a5c985ffd9754e14cbee4060541f6ce16989")
        controls = json.loads(raw)["controls"]
        self.assertEqual(len(controls),72)
        report = evaluate_controls(controls, cohort="independent_reviewer")
        self.assertEqual(report["expected_counts"],{"ACCEPT":18,"REJECT":18,"ABSTAIN":36})
        self.assertEqual(report["observed_counts"],report["expected_counts"])
        self.assertEqual(report["exact_row_matches"],72)
        self.assertEqual(report["decision_matches"],72)
        self.assertEqual(report["side_matches"],144)
        self.assertEqual(report["decisive"],36)
        self.assertEqual(report["false_decisive"],0)
        self.assertEqual(report["discordances"],[])
        supported = unsupported = 0
        per_mode = {mode:[0,0] for mode in w.MODES}
        pinned_numeric = w._read_pinned_numeric()
        for row, observed in zip(controls, report["rows"]):
            compared = observed["comparison"]
            per_mode[row["mode"]][0] += 1
            per_mode[row["mode"]][1] += compared["decision"] != "ABSTAIN"
            for side in ("reference","candidate"):
                trace = compared[side]
                if trace["source"] == "pinned_numeric_reference":
                    old = trace.copy()
                    old.pop("source")
                    self.assertEqual(old, pinned_numeric(row[side]))
                elif trace["supported"]:
                    groups = trace["group_coefficients"]
                    total = (10**7*groups["crore"] + 10**5*groups["lakh"] +
                             1000*groups["thousand"] + groups["units"])
                    self.assertEqual(total,trace["whole_rupees"])
                    self.assertEqual(100*total+trace["paise"],trace["minor_units"])
                    supported += 1
                else:
                    for key in ("minor_units","whole_rupees","paise","group_coefficients"):
                        self.assertIsNone(trace[key])
                    unsupported += 1
        self.assertEqual(per_mode,{"words":[45,18],"numeric_reference_to_words":[27,18]})
        self.assertEqual((supported,unsupported),(86,31))
        self.assertEqual((HOME/"reference/inr_comparator.py").read_bytes(),
                         (HOME.parent/"currency-lab/inr_comparator.py").read_bytes())


if __name__ == "__main__":
    unittest.main(verbosity=2)
