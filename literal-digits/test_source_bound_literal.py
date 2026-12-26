"""Frozen authored source/span cases and exact original v2 qualification."""
from collections import Counter
from contextlib import redirect_stdout, redirect_stderr
from copy import deepcopy
import hashlib
import io
import json
import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

import source_bound_literal as bound

HERE = Path(__file__).absolute().parent
RAW = (HERE / "source-bound-literal-controls.json").read_bytes()
DATA = json.loads(RAW)
CASES = {case["id"]: case for case in DATA["cases"]}
RESULT_KEYS = ("schema", "scope", "status", "reason", "context_not_evaluated", "review_required",
               "token_comparison")
NESTED_KEYS = ("schema", "state", "reason", "reference_status", "candidate_status",
               "profile", "declared_reference_digits", "declared_candidate_digits")
ORIGINAL_LOAD = bound._load_selector


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def request(cid):
    c = CASES[cid]
    return {"reference": c["reference"], "reference_digits": c["reference_digits"],
            "source_utf8": bytes.fromhex(c["source_utf8_hex"]), "expected_source_sha256": c["expected_source_sha256"],
            "span_start_byte": c["span_start_byte"], "span_end_byte": c["span_end_byte"],
            "candidate_digits": c["candidate_digits"]}


def result(status, reason, nested=None):
    return dict(schema="cue-lab-source-bound-literal-review/1",
                scope="manually-bound-written-literal-token-only", status=status, reason=reason,
                context_not_evaluated=True, review_required=True, token_comparison=nested)


def tracking_loader(calls):
    def loader():
        calls.append("selector-load")
        m = ORIGINAL_LOAD()
        runs, shape, load = m._runs, m._shape, m._load_comparator
        def not_allowed(*args):
            raise AssertionError("whole selector must never be invoked")
        def traced_runs(text):
            calls.append("runs")
            return runs(text)
        def traced_shape(text, start, end):
            calls.append("shape")
            return shape(text, start, end)
        def traced_load():
            calls.append("comparator-load")
            compare = load()
            def traced_compare(*args):
                calls.append(("compare", args))
                return compare(*args)
            return traced_compare
        m.select_span = not_allowed
        m._runs, m._shape, m._load_comparator = traced_runs, traced_shape, traced_load
        return m
    return loader


class SourceBoundLiteralTests(unittest.TestCase):
    def verify(self, actual, expected):
        self.assertIs(type(actual), dict)
        self.assertEqual(tuple(actual), RESULT_KEYS)
        self.assertEqual(actual, expected)
        self.assertIs(actual["context_not_evaluated"], True)
        self.assertIs(actual["review_required"], True)
        nested = actual["token_comparison"]
        if nested is not None:
            self.assertIs(type(nested), dict)
            self.assertEqual(tuple(nested), NESTED_KEYS)
        return actual

    def case(self, cid, calls=None):
        value = request(cid)
        if calls is None:
            actual = bound.review_source_bound_literal(value)
        else:
            with patch.object(bound, "_load_selector", new=tracking_loader(calls)):
                actual = bound.review_source_bound_literal(value)
        return self.verify(actual, CASES[cid]["expected"])

    def valid_call(self, cid):
        calls = []
        actual = self.case(cid, calls)
        q = request(cid)
        selected = q["source_utf8"][q["span_start_byte"]:q["span_end_byte"]].decode("utf-8")
        self.assertEqual(calls, ["selector-load", "runs", "shape", "comparator-load",
                                 ("compare", (q["reference"], selected,
                                              q["reference_digits"], q["candidate_digits"]))])
        self.assertEqual(actual["token_comparison"], CASES[cid]["expected_old_detached"])
        return actual

    def hold_call(self, cid, calls_expected):
        calls = []
        actual = self.case(cid, calls)
        self.assertEqual(calls, list(calls_expected))
        self.assertIsNone(actual["token_comparison"])
        return actual

    def test_01_frozen_old_selector_and_direct_comparison_oracles(self):
        self.assertEqual(sha(RAW), "7585818304d2bbc5477db5bec72e33f855b210b4dab359df45d8e24a38b2d79e")
        self.assertEqual(len(CASES), 29)
        for name, digest in DATA["source_pins"].items():
            if name != "MANIFEST.sha256":  # Historical pre-implementation manifest pin.
                raw = (HERE.parent / name).read_bytes()
                self.assertEqual(sha(raw), digest)
                self.assertEqual(len(raw), DATA["fixed_source_bytes"][name])
        old = runpy.run_path(str(HERE / "select_span.py"))["select_span"]
        direct = runpy.run_path(str(HERE / "compare_tokens.py"))["compare_indic_decimal_v2"]
        for cid, c in CASES.items():
            with self.subTest(case=cid):
                q = request(cid); raw = q["source_utf8"]
                self.assertEqual((len(raw), sha(raw)), (c["source_byte_count"], c["source_sha256"]))
                e = c["expected_old_selector"]
                try:
                    text = raw.decode("utf-8", errors="strict")
                except UnicodeDecodeError:
                    self.assertEqual(e, {"error": "invalid_utf8"})
                    self.assertIsNone(c["expected_old_detached"])
                    continue
                args = (q["reference"], text, q["reference_digits"], q["candidate_digits"])
                if "error" in e:
                    with self.assertRaises(ValueError) as caught:
                        old(*args)
                    self.assertEqual(str(caught.exception), e["error"])
                else:
                    actual = old(*args)
                    self.assertEqual(set(actual), {"schema", "scope", "selection_status", "reason",
                                     "context_not_evaluated", "review_required", "declared_candidate_digits",
                                     "candidate_text_sha256", "selected_span", "token_comparison"})
                    self.assertEqual(actual["selection_status"], e["selection_status"])
                    self.assertEqual(actual["reason"], e["reason"])
                    self.assertEqual(actual["token_comparison"], e["token_comparison"])
                    self.assertEqual(actual["candidate_text_sha256"], c["source_sha256"])
                    self.assertIs(actual["context_not_evaluated"], True)
                    self.assertIs(actual["review_required"], True)
                    span = actual["selected_span"]
                    if e["selection_status"] == "selected":
                        self.assertEqual((span["utf8_start"], span["utf8_end"]),
                                         (e["utf8_start"], e["utf8_end"]))
                        token = raw[e["utf8_start"]:e["utf8_end"]].decode("utf-8")
                        self.assertEqual(span["token"], token)
                        self.assertEqual(direct(q["reference"], token, q["reference_digits"],
                                                q["candidate_digits"]), e["token_comparison"])
                    else:
                        self.assertIsNone(span)
                if c["expected_old_detached"] is not None:
                    token = raw[q["span_start_byte"]:q["span_end_byte"]].decode("utf-8")
                    self.assertEqual(direct(q["reference"], token, q["reference_digits"],
                                            q["candidate_digits"]), c["expected_old_detached"])

    def test_02_verified_positive_complete_caller_spans(self):
        for cid in ("ascii-retained", "devanagari-retained", "tamil-cross-reference", "bare", "width-32",
                    "stale-pin-original", "combined-cap-exact"):
            with self.subTest(case=cid):
                actual = self.valid_call(cid)
                self.assertEqual(actual["status"], "review_required")
                self.assertEqual(actual["token_comparison"]["state"], "accept")

    def test_03_verified_reject_and_nested_reference_abstention(self):
        for cid in ("width-reject", "order-reject", "nested-empty-reference", "nested-unknown-reference"):
            self.valid_call(cid)
        direct = runpy.run_path(str(HERE / "compare_tokens.py"))["compare_indic_decimal_v2"]
        q = request("ascii-retained")
        token = q["source_utf8"][q["span_start_byte"]:q["span_end_byte"]].decode("utf-8")
        for ref, reason in (("9"*33, "over-width"), ("private-word", "outside-declared-alphabet")):
            modified = dict(q, reference=ref)
            nested = direct(ref, token, q["reference_digits"], q["candidate_digits"])
            self.assertEqual((nested["state"], nested["reference_status"]), ("abstain", reason))
            self.verify(bound.review_source_bound_literal(modified),
                        result("review_required", "source_span_verified", nested))

    def test_04_stale_complete_line_and_reused_offset(self):
        a = request("stale-pin-original")
        b = request("stale-pin-different-source-same-offset-token")
        self.assertNotEqual(a["source_utf8"], b["source_utf8"])
        self.assertEqual(a["expected_source_sha256"], b["expected_source_sha256"])
        self.assertEqual((a["span_start_byte"], a["span_end_byte"]), (b["span_start_byte"], b["span_end_byte"]))
        self.assertEqual(a["source_utf8"][a["span_start_byte"]:a["span_end_byte"]],
                         b["source_utf8"][b["span_start_byte"]:b["span_end_byte"]])
        self.assertEqual(CASES["stale-pin-original"]["expected_old_selector"]["token_comparison"]["state"], "accept")
        self.assertEqual(CASES["stale-pin-different-source-same-offset-token"]["expected_old_selector"]
                         ["token_comparison"]["state"], "accept")
        self.assertEqual(CASES["stale-pin-different-source-same-offset-token"]["expected_old_detached"]["state"],
                         "accept")
        self.valid_call("stale-pin-original")
        self.hold_call("stale-pin-different-source-same-offset-token", ())
        self.hold_call("changed-source-reused-offset", ("selector-load", "runs"))

    def test_05_matching_suffix_is_not_complete_run_and_scalar_boundaries(self):
        self.assertEqual(CASES["matching-subspan-refused"]["expected_old_detached"]["state"], "accept")
        self.hold_call("matching-subspan-refused", ("selector-load", "runs"))
        self.hold_call("bisected-utf8-byte-span", ())
        q = request("ascii-retained")
        for start, end, reason in ((-1, 2, "invalid_span_range"), (2, 1, "invalid_span_range"),
                                   (1, 1, "invalid_span_range"), (0, len(q["source_utf8"])+1, "invalid_span_range"),
                                   (q["span_start_byte"]+1, q["span_end_byte"], "span_not_complete_run"),
                                   (q["span_start_byte"], q["span_end_byte"]-1, "span_not_complete_run")):
            v = dict(q, span_start_byte=start, span_end_byte=end)
            calls = []
            with patch.object(bound, "_load_selector", new=tracking_loader(calls)):
                actual = bound.review_source_bound_literal(v)
            status = "hold" if reason == "span_not_complete_run" else "refused_input"
            self.verify(actual, result(status, reason))
            self.assertEqual(calls, ["selector-load", "runs"] if status == "hold" else [])
        q = request("devanagari-retained")
        v = dict(q, span_end_byte=q["span_end_byte"]-1)
        with patch.object(bound, "_load_selector", side_effect=AssertionError("no load")) as load:
            self.verify(bound.review_source_bound_literal(v), result("refused_input", "invalid_span_boundary"))
            load.assert_not_called()

    def test_06_structural_policies_unchanged_and_no_comparison_on_holds(self):
        for cid in ("multiple-runs-same-token", "unicode17-competing-run", "mixed-glyphs", "grouped",
                    "no-decimal-run", "width-33"):
            self.hold_call(cid, ("selector-load", "runs"))
        for cid in ("adjacent-letter", "invisible-adjacency"):
            self.hold_call(cid, ("selector-load", "runs", "shape"))
        self.hold_call("native-unsupported-declaration", ("selector-load",))
        # Deliberately unsupported initial BOM/NUL and punctuation are held by
        # the pinned structure policy, never removed from the caller's source.
        q = request("ascii-retained")
        for prefix in (b"\xef\xbb\xbf", b"\x00", b"!"):
            raw = prefix + q["source_utf8"]
            v = dict(q, source_utf8=raw, expected_source_sha256=sha(raw),
                     span_start_byte=q["span_start_byte"]+len(prefix),
                     span_end_byte=q["span_end_byte"]+len(prefix))
            calls = []
            with patch.object(bound, "_load_selector", new=tracking_loader(calls)):
                self.verify(bound.review_source_bound_literal(v), result("hold", "unsupported-context-shape"))
            self.assertEqual(calls, ["selector-load", "runs", "shape"])

    def test_07_no_context_approval_or_echo_or_console_output(self):
        output, error = io.StringIO(), io.StringIO()
        with redirect_stdout(output), redirect_stderr(error):
            actual = self.valid_call("negation-not-context-approval")
            unknown_ref = self.valid_call("nested-unknown-reference")
            unknown_cd = self.hold_call("native-unsupported-declaration", ("selector-load",))
            stale = self.hold_call("stale-pin-different-source-same-offset-token", ())
            malformed = bound.review_source_bound_literal(dict(request("ascii-retained"),
                                                                candidate_digits="private value"))
        self.assertEqual(output.getvalue(), "")
        self.assertEqual(error.getvalue(), "")
        self.assertEqual(actual["token_comparison"]["state"], "accept")
        self.assertEqual(actual["status"], "review_required")
        self.assertIs(actual["context_not_evaluated"], True)
        self.assertIsNone(unknown_ref["token_comparison"]["declared_reference_digits"])
        self.verify(malformed, result("refused_input", "invalid_declaration"))
        all_output = json.dumps([actual, unknown_ref, unknown_cd, stale, malformed], ensure_ascii=True)
        for cid in ("negation-not-context-approval", "nested-unknown-reference", "native-unsupported-declaration",
                    "stale-pin-different-source-same-offset-token"):
            q = request(cid)
            self.assertNotIn(q["expected_source_sha256"], all_output)
            self.assertNotIn(q["source_utf8"].decode("utf-8"), all_output)
            if cid == "nested-unknown-reference":
                self.assertNotIn(q["reference_digits"], all_output)
            if cid == "native-unsupported-declaration":
                self.assertNotIn(q["candidate_digits"], all_output)
        for field in ("reference", "source_utf8", "expected_source_sha256", "span_start_byte", "span_end_byte",
                      "selected_span", "token_sha256", "private value"):
            self.assertNotIn('"'+field+'"', all_output)

    def test_08_strict_types_limits_framing_and_refusal_precedence(self):
        class DictSubclass(dict):
            pass
        class StrSubclass(str):
            pass
        class IntSubclass(int):
            pass
        class BytesSubclass(bytes):
            pass
        q = request("ascii-retained")
        invalid = [([], "invalid_type"), (dict(q, extra="private"), "invalid_type"),
                   ({k:v for k,v in q.items() if k != "reference"}, "invalid_type"),
                   (DictSubclass(q), "invalid_type")]
        for k, v in (("reference", StrSubclass("private")), ("reference_digits", 4),
                     ("candidate_digits", StrSubclass("ascii")), ("span_start_byte", True),
                     ("span_end_byte", IntSubclass(7)), ("source_utf8", BytesSubclass(b"private")),
                     ("source_utf8", bytearray(b"private")), ("expected_source_sha256", 1)):
            invalid.append((dict(q, **{k:v}), "invalid_type"))
        invalid.extend([
            (dict(q, candidate_digits="Ascii", expected_source_sha256="bad"), "invalid_declaration"),
            (dict(q, candidate_digits="a"*33), "invalid_declaration"),
            (dict(q, expected_source_sha256="A"*64, source_utf8=b"x"*16383), "invalid_source_digest"),
            (dict(q, expected_source_sha256="z"*64), "invalid_source_digest"),
            (dict(q, source_utf8=b"\xff"*16383), "input_limit"),
            (dict(q, reference="a"*16383), "input_limit"),
            (dict(q, reference="क"*6000), "input_limit"),
            (dict(q, reference="\ud800"), "invalid_utf8"),
            (dict(q, source_utf8=b"\xff", span_start_byte=2), "invalid_utf8"),
            (dict(q, source_utf8=b"\r", span_start_byte=2), "invalid_line_framing"),
            (dict(q, reference="a\nb"), "invalid_line_framing"),
            (dict(q, source_utf8=b""), "invalid_span_range"),
            (dict(q, span_end_byte=0, expected_source_sha256="0"*64), "invalid_span_range"),
        ])
        with patch.object(bound, "_load_selector", side_effect=AssertionError("no load")) as load:
            for v, reason in invalid:
                self.verify(bound.review_source_bound_literal(v), result("refused_input", reason))
            for cid in ("combined-cap-over", "invalid-utf8-source", "invalid-lf-source", "invalid-empty-range"):
                self.case(cid)
            stale = request("bisected-utf8-byte-span")
            stale["expected_source_sha256"] = "0"*64
            self.verify(bound.review_source_bound_literal(stale), result("hold", "source_digest_mismatch"))
            load.assert_not_called()

    def test_09_actual_pinned_source_refusal_and_unexpected_faults(self):
        q = request("ascii-retained")
        source_failure = result("local_failure", "source_integrity")
        comparison_failure = result("local_failure", "local_comparison_failure")
        exact = (HERE / "select_span.py").read_bytes()
        with tempfile.TemporaryDirectory(prefix="cue-bound-literal-source-") as name:
            p = Path(name)
            with patch.object(bound, "_HERE", p):
                self.verify(bound.review_source_bound_literal(q), source_failure)
                target = p / "select_span.py"
                target.mkdir()
                self.verify(bound.review_source_bound_literal(q), source_failure)
                target.rmdir()
                target.write_bytes(b"x" * (len(exact)+1))
                self.verify(bound.review_source_bound_literal(q), source_failure)
                target.write_bytes(b"x" * len(exact))
                self.verify(bound.review_source_bound_literal(q), source_failure)
                target.unlink()
                other = p / "other.py"; other.write_bytes(exact)
                target.symlink_to(other)
                self.verify(bound.review_source_bound_literal(q), source_failure)
                target.unlink()
                os.link(other, target)
                self.verify(bound.review_source_bound_literal(q), source_failure)
                target.unlink()
                # Exact selector, deliberately wrong fixed v2 bytes. Its own
                # explicit SourceIntegrity becomes source_integrity.
                target.write_bytes(exact)
                (p/"compare_tokens.py").write_bytes(b"not the pinned comparator")
                self.verify(bound.review_source_bound_literal(q), source_failure)
        with patch.object(bound, "_load_selector", side_effect=RuntimeError("private path")):
            self.verify(bound.review_source_bound_literal(q), comparison_failure)
        def faulty_loader(which):
            m = ORIGINAL_LOAD()
            def no_compare():
                raise RuntimeError("private helper error")
            if which == "runs":
                m._runs = lambda text: [None, None]
            elif which == "shape":
                m._shape = lambda *args: 1
            elif which == "load":
                m._load_comparator = no_compare
            elif which == "compare":
                def throwing(*args):
                    raise ValueError("private comparator detail")
                m._load_comparator = lambda: throwing
            elif which == "result":
                def wrong(*args):
                    return dict(CASES["ascii-retained"]["expected_old_detached"], token="private token")
                m._load_comparator = lambda: wrong
            elif which == "state":
                def wrong_state(*args):
                    return dict(CASES["ascii-retained"]["expected_old_detached"], state="accept", reason="different-length")
                m._load_comparator = lambda: wrong_state
            return m
        for which in ("runs", "shape", "load", "compare", "result", "state"):
            with patch.object(bound, "_load_selector", new=lambda: faulty_loader(which)):
                self.verify(bound.review_source_bound_literal(q), comparison_failure)

    def test_10_all_29_frozen_actual_results_and_exact_call_boundaries(self):
        counts, states = Counter(), Counter()
        for cid, c in CASES.items():
            calls = []
            self.case(cid, calls)
            expected = c["expected"]
            counts[expected["status"]] += 1
            nested = expected["token_comparison"]
            if nested is not None:
                states[nested["state"]] += 1
                self.assertEqual(calls[:4], ["selector-load", "runs", "shape", "comparator-load"])
                self.assertEqual(len(calls), 5)
                self.assertEqual(calls[4][0], "compare")
            else:
                self.assertNotIn("comparator-load", calls)
                self.assertFalse(any(type(x) is tuple and x[0] == "compare" for x in calls))
            if expected["status"] == "refused_input" or expected["reason"] == "source_digest_mismatch":
                self.assertEqual(calls, [])
        self.assertEqual(counts, {"review_required": 12, "hold": 12, "refused_input": 5})
        self.assertEqual(states, {"accept": 8, "reject": 2, "abstain": 2})

    def test_11_ordered_alphabet_source_bound_matrix(self):
        # Independent prospective positional glyph table, not a loaded runtime
        # alphabet or a claim that ten numeral systems are ten languages.
        alphabets = {
            "ascii": "0123456789", "devanagari": "०१२३४५६७८९", "bengali": "০১২৩৪৫৬৭৮৯",
            "gurmukhi": "੦੧੨੩੪੫੬੭੮੯", "gujarati": "૦૧૨૩૪૫૬૭૮૯", "odia": "୦୧୨୩୪୫୬୭୮୯",
            "tamil": "௦௧௨௩௪௫௬௭௮௯", "telugu": "౦౧౨౩౪౫౬౭౮౯",
            "kannada": "೦೧೨೩೪೫೬೭೮೯", "malayalam": "൦൧൨൩൪൫൬൭൮൯",
        }
        def glyphs(text, alphabet):
            return "".join(alphabet[int(c)] for c in text)
        direct = runpy.run_path(str(HERE / "compare_tokens.py"))["compare_indic_decimal_v2"]
        prefix, alternate, suffix = "अ label ".encode(), "आ label ".encode(), b" valid."
        a0, a32 = "003902", "00123456789012345678901234567890"
        self.assertEqual(len(a32), 32)
        self.assertEqual(len(prefix), len(alternate))
        pairs, rows, counts, outer = set(), [], Counter(), Counter()
        for rd, ra in alphabets.items():
            for cd, ca in alphabets.items():
                pairs.add((rd, cd))
                tok = glyphs(a0, ca).encode()
                raw = prefix + tok + suffix
                start, end = len(prefix), len(prefix) + len(tok)
                # Independent authored source lines/pins and explicit caller
                # spans. A pin is fixed from the old line for the stale case;
                # no refresh, extraction, fallback or selected-span repair.
                controls = (
                    ("retained", a0, a0, raw, sha(raw), start, end,
                     "review_required", "source_span_verified", "accept"),
                    ("changed", a0, "003903", prefix + glyphs("003903", ca).encode() + suffix,
                     None, start, end, "review_required", "source_span_verified", "reject"),
                    ("width_loss", a0, "3902", prefix + glyphs("3902", ca).encode() + suffix,
                     None, start, start + len(glyphs("3902", ca).encode()),
                     "review_required", "source_span_verified", "reject"),
                    ("max_width", a32, a32, prefix + glyphs(a32, ca).encode() + suffix,
                     None, start, start + len(glyphs(a32, ca).encode()),
                     "review_required", "source_span_verified", "accept"),
                    ("stale_line", a0, a0, alternate + tok + suffix, sha(raw), start, end,
                     "hold", "source_digest_mismatch", None),
                    ("partial", a0, a0, raw, sha(raw), start + len(ca[0].encode()), end,
                     "hold", "span_not_complete_run", None),
                    ("multiple", a0, a0, raw + b" " + ca[1].encode(), None, start, end,
                     "hold", "multiple-decimal-runs", None),
                    ("invalid_boundary", a0, a0, raw, sha(raw), 1, end,
                     "refused_input", "invalid_span_boundary", None),
                )
                for name, rv, cv, source, pin, s, e, status, reason, nested_state in controls:
                    with self.subTest(reference=rd, candidate=cd, family=name):
                        # None means this independently authored synthetic line
                        # has its own new pin, not a repair of a stale pin.
                        pin = sha(source) if pin is None else pin
                        reference, candidate = glyphs(rv, ra), glyphs(cv, ca)
                        q = {"reference": reference, "reference_digits": rd,
                             "source_utf8": source, "expected_source_sha256": pin,
                             "span_start_byte": s, "span_end_byte": e, "candidate_digits": cd}
                        nested = None
                        if nested_state is not None:
                            nested = direct(reference, candidate, rd, cd)
                            self.assertEqual(nested["state"], nested_state)
                        actual = self.verify(bound.review_source_bound_literal(q),
                                             result(status, reason, nested))
                        # The exact outer and nested field sets already rule
                        # out raw offset fields; also check text/value/hash
                        # absence on each complete serialized result.
                        serialized = json.dumps(actual, ensure_ascii=False, allow_nan=False)
                        for private in (reference, candidate, source.decode(), pin):
                            self.assertNotIn(private, serialized)
                        label = actual["token_comparison"]["state"] if nested is not None else actual["status"]
                        outer[actual["status"]] += 1
                        counts[label] += 1
                        rows.append((rd, cd, name, label, actual["reason"]))
        self.assertEqual(len(pairs), 100)
        self.assertEqual(len(rows), 800)
        self.assertEqual(outer, {"review_required": 400, "hold": 300, "refused_input": 100})
        self.assertEqual(counts, {"accept": 200, "reject": 200, "hold": 300, "refused_input": 100})
        self.assertEqual(sha(json.dumps(rows, ensure_ascii=True, separators=(",", ":")).encode()),
                         "7f197f91bb401683db3cc563eaa7ba89a9cc2fc831b9c73161bd1d67c6be624c")


if __name__ == "__main__":
    unittest.main()

