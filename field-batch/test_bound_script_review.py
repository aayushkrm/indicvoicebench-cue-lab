"""Constructed complete-line binding checks; no speech, external I/O or provider."""
import base64
import copy
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

import bound_script_review as review

HERE = Path(__file__).absolute().parent
FIXTURE = (HERE / "bound-script-development.json").read_bytes()
FIXTURE_SHA = "6c7a0d9b52085069130d714705648554eec86739f037bde9a51dff00abd5eeb5"
GATE_BYTES = (HERE / "script_change_gate.py").read_bytes()


def digest(data):
    return hashlib.sha256(data).hexdigest()


if digest(FIXTURE) != FIXTURE_SHA or digest(GATE_BYTES) != review.GATE_SOURCE_SHA256:
    raise AssertionError("constructed fixture/source identity")
FIX = json.loads(FIXTURE)
VALID = {c["id"]: c for c in FIX["valid"]}


def case_input(case):
    inp = copy.deepcopy(case["input"])
    for side in ("baseline", "proposed"):
        key = side + "_utf8"
        value = inp.get(key)
        if type(value) is dict and set(value) == {"bytes_b64"}:
            inp[key] = base64.b64decode(value["bytes_b64"], validate=True)
    return inp


def wire(value):
    return (json.dumps(value, ensure_ascii=True, allow_nan=False,
                       separators=(",", ":")) + "\n").encode("ascii")


class _FakeGateError(ValueError):
    pass


class BoundScriptReviewTests(unittest.TestCase):
    def refuse(self, inp, code):
        with patch.object(review, "_load_gate", side_effect=AssertionError("unexpected source read")) as load:
            with self.assertRaises(review.BoundScriptError) as caught:
                review.compare_bound_script_change(**inp)
        self.assertEqual(caught.exception.args, (code,))
        self.assertEqual(load.call_count, 0)

    def test_frozen_valid_exact_complete_results(self):
        self.assertEqual(len(VALID), 13)
        for name, case in VALID.items():
            with self.subTest(case=name):
                inp = case_input(case)
                before = copy.deepcopy(inp)
                with patch.object(review, "_load_gate", wraps=review._load_gate) as load:
                    result = review.compare_bound_script_change(**inp)
                expected = case["expected"]
                self.assertEqual(load.call_count, 1)
                self.assertEqual(inp, before)
                self.assertEqual(len(wire(result)), expected["result_bytes"])
                self.assertEqual(digest(wire(result)), expected["result_sha256"])
                gate = result["gate_report"]
                self.assertEqual(digest(wire(gate)), expected["gate_report_sha256"])
                self.assertEqual(gate["proposal_status"], expected["proposal_status"])
                self.assertEqual([r["transition"]["proposed"] for r in gate["rows"]], case["expected_decisions"])

    def test_all_frozen_refusals_before_loader(self):
        self.assertEqual(len(FIX["invalid"]), 49)
        for case in FIX["invalid"]:
            with self.subTest(case=case["id"]):
                self.refuse(case_input(case), case["expected_code"])

    def test_exact_builtin_and_keyword_invocation(self):
        class Bytes(bytes): pass
        class Str(str): pass
        class List(list): pass
        class Dict(dict): pass
        class Int(int): pass
        class TrapStr(str):
            def __eq__(self, other): raise AssertionError("coercion")
            __hash__ = str.__hash__
        source = VALID["stale-projection-practical"]
        for value, code in ((Bytes(b"some bytes"), "invalid_snapshot"),
                            (bytearray(b"some bytes"), "invalid_snapshot"),
                            (memoryview(b"some bytes"), "invalid_snapshot")):
            inp = case_input(source)
            inp["baseline_utf8"] = value
            self.refuse(inp, code)
        for key, subclass, code in (("baseline_sha256", Str, "invalid_snapshot_digest"),
                                    ("required_ids", List, "invalid_required_ids"),
                                    ("rows", List, "invalid_rows")):
            inp = case_input(source)
            inp[key] = subclass(inp[key])
            self.refuse(inp, code)
        for key, sub, code in (("object", Dict, "invalid_row_fields"),
                               ("reference", Str, "invalid_text"),
                               ("proposed_span", Dict, "invalid_span_fields")):
            inp = case_input(source)
            if key == "object":
                inp["rows"][0] = sub(inp["rows"][0])
            else:
                inp["rows"][0][key] = sub(inp["rows"][0][key])
            self.refuse(inp, code)
        inp = case_input(source)
        inp["rows"][0]["proposed_span"]["start_byte"] = Int(28)
        self.refuse(inp, "invalid_span_range")
        inp = case_input(source)
        inp["rows"][1]["stipulated_minute"] = Int(1060)
        self.refuse(inp, "invalid_stipulation")
        inp = case_input(VALID["trailing-lf"])
        inp["rows"][0]["stipulated_date"] = List(inp["rows"][0]["stipulated_date"])
        self.refuse(inp, "invalid_stipulation")
        inp = case_input(source)
        v = inp["rows"][0].pop("reference")
        inp["rows"][0][TrapStr("reference")] = v
        self.refuse(inp, "invalid_row_fields")
        with patch.object(review, "_load_gate", side_effect=AssertionError("unexpected source read")) as load:
            with self.assertRaises(review.BoundScriptError) as caught:
                review.compare_bound_script_change("invented argument")
        self.assertEqual(caught.exception.args, ("invalid_arguments",))
        self.assertEqual(load.call_count, 0)

    def test_capture_before_loader_and_exact_one_gate_call(self):
        src = VALID["all-five-routes-physical-reordering"]
        inp = case_input(src)
        original_compare, original_refusal = review._load_gate()
        captured_calls = []

        def compare(value):
            captured_calls.append(copy.deepcopy(value))
            return original_compare(value)

        def load():
            # Mutate caller-owned objects after the wrapper must have captured all.
            inp["required_ids"].clear()
            inp["rows"][0]["reference"] = "invented mutation"
            inp["rows"][0]["baseline_span"]["start_byte"] = 99999
            for row in inp["rows"]:
                if "stipulated_date" in row:
                    row["stipulated_date"][:] = [1, 1, 1]
            inp["rows"].clear()
            return compare, original_refusal

        with patch.object(review, "_load_gate", side_effect=load) as loaded:
            result = review.compare_bound_script_change(**inp)
        self.assertEqual(loaded.call_count, 1)
        self.assertEqual(len(captured_calls), 1)
        self.assertEqual(digest(wire(result)), src["expected"]["result_sha256"])
        self.assertEqual([r["id"] for r in captured_calls[0]["rows"]], result["required_ids"])
        self.assertEqual(next(r for r in captured_calls[0]["rows"] if r["id"] == "date")["stipulated_date"], [2037, 11, 4])

    def test_fixed_source_identity_and_special_paths(self):
        for kind in ("valid", "missing", "tamper", "symlink", "hardlink", "fifo", "oversize", "directory-symlink"):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                directory = root / "field-batch"
                directory.mkdir()
                p = directory / "script_change_gate.py"
                if kind not in ("missing", "fifo"):
                    p.write_bytes(GATE_BYTES)
                if kind == "tamper": p.write_bytes(GATE_BYTES + b"\n")
                elif kind == "symlink":
                    p.rename(directory / "other.py"); p.symlink_to(directory / "other.py")
                elif kind == "hardlink": os.link(p, directory / "other.py")
                elif kind == "fifo": os.mkfifo(p)
                elif kind == "oversize": p.write_bytes(b"x" * (review.MAX_SOURCE_BYTES + 1))
                elif kind == "directory-symlink":
                    directory.rename(root / "other"); directory.symlink_to(root / "other", target_is_directory=True)
                with patch.object(review, "_SOURCE_ROOT", root):
                    if kind == "valid":
                        compare, refusal = review._load_gate()
                        self.assertIs(type(compare), types.FunctionType)
                        self.assertTrue(issubclass(refusal, ValueError))
                    else:
                        with self.assertRaises(review.BoundScriptError) as caught:
                            review._load_gate()
                        self.assertEqual(caught.exception.args, ("module_integrity",))

    def test_malformed_or_inconsistent_gate_results(self):
        inp = case_input(VALID["stale-projection-practical"])
        pristine = review.compare_bound_script_change(**inp)["gate_report"]
        variants = (
            lambda r: r.__setitem__("schema", "invalid"),
            lambda r: r.__setitem__("extra", "invented"),
            lambda r: r["rows"].reverse(),
            lambda r: r["rows"].pop(),
            lambda r: r["rows"][0].__setitem__("route", "civil_date"),
            lambda r: r["rows"][0]["baseline_comparison"].__setitem__("decision", "UNKNOWN"),
            lambda r: r["rows"][0]["transition"].__setitem__("proposed", "ACCEPT"),
            lambda r: r["rows"][0]["flags"].__setitem__("lost_accept", 1),
            lambda r: r["rows"][0]["flags"].__setitem__("newly_rejected", False),
            lambda r: r["route_transitions"].pop("inr_words"),
            lambda r: r["route_transitions"]["inr_words"]["transition_counts"]["ACCEPT"].__setitem__("ACCEPT", False),
            lambda r: r["route_transitions"]["inr_numeric"]["flag_counts"].__setitem__("lost_accept", 0),
            lambda r: r.__setitem__("proposal_status", "ALL_WRITTEN_CHECKS_ACCEPTED"),
        )
        for edit in variants:
            bad = copy.deepcopy(pristine)
            edit(bad)
            calls = []

            def compare(value):
                calls.append(value)
                return bad

            with patch.object(review, "_load_gate", return_value=(compare, _FakeGateError)) as loaded:
                with self.assertRaises(review.BoundScriptError) as caught:
                    review.compare_bound_script_change(**inp)
            self.assertEqual(caught.exception.args, ("unexpected_gate_result",))
            self.assertEqual(loaded.call_count, 1)
            self.assertEqual(len(calls), 1)

    def test_closed_operation_failures_and_no_message_echo(self):
        inp = case_input(VALID["one-line-eof"])
        for error, expected in ((_FakeGateError("module_integrity"), "module_integrity"),
                                (_FakeGateError("comparison_failed"), "comparison_failed"),
                                (_FakeGateError("unexpected_batch_result"), "unexpected_gate_result"),
                                (_FakeGateError("invented raw caller string"), "gate_failure"),
                                (RuntimeError("invented raw caller string"), "gate_failure")):
            calls = []

            def compare(value):
                calls.append(value)
                raise error

            with patch.object(review, "_load_gate", return_value=(compare, _FakeGateError)) as loaded:
                with self.assertRaises(review.BoundScriptError) as caught:
                    review.compare_bound_script_change(**inp)
            self.assertEqual(caught.exception.args, (expected,))
            self.assertTrue(caught.exception.__suppress_context__)
            self.assertEqual(loaded.call_count, 1)
            self.assertEqual(len(calls), 1)
        with patch.object(review, "_load_gate", side_effect=OSError("invented path")) as loaded:
            with self.assertRaises(review.BoundScriptError) as caught:
                review.compare_bound_script_change(**inp)
        self.assertEqual(caught.exception.args, ("module_integrity",))
        self.assertEqual(loaded.call_count, 1)
        with patch.object(review, "_load_gate", return_value=(object(), _FakeGateError)):
            with self.assertRaises(review.BoundScriptError) as caught:
                review.compare_bound_script_change(**inp)
        self.assertEqual(caught.exception.args, ("module_integrity",))

    def test_fresh_metadata_and_no_raw_source_fields_added(self):
        inp = case_input(VALID["stale-projection-practical"])
        before = copy.deepcopy(inp)
        a = review.compare_bound_script_change(**inp)
        b = review.compare_bound_script_change(**inp)
        self.assertEqual(inp, before)
        self.assertEqual(a, b)
        self.assertEqual(set(a), {"schema", "snapshots", "required_ids", "bindings", "gate_source_sha256", "gate_report"})
        meta = wire({k: v for k, v in a.items() if k != "gate_report"})
        self.assertNotIn(b"Reminder draft", meta)
        self.assertNotIn(b"The booking fee", meta)
        a["required_ids"].clear(); a["bindings"][0]["baseline_span"]["start_byte"] = -1
        a["gate_report"]["rows"].clear()
        self.assertEqual(inp, before)
        self.assertEqual(digest(wire(b)), VALID["stale-projection-practical"]["expected"]["result_sha256"])

    def test_no_ambient_original_gate_import(self):
        inp = case_input(VALID["one-line-eof"])
        with patch.dict(sys.modules, {"script_change_gate": types.ModuleType("invented_ambient_gate")}):
            result = review.compare_bound_script_change(**inp)
        self.assertEqual(digest(wire(result)), VALID["one-line-eof"]["expected"]["result_sha256"])

    def test_practical_stale_pin_and_actual_written_change(self):
        inp = case_input(VALID["stale-projection-practical"])
        result = review.compare_bound_script_change(**inp)
        self.assertEqual(result["gate_report"]["proposal_status"], "BLOCK_PROPOSED_REJECT")
        self.assertEqual([r["transition"]["proposed"] for r in result["gate_report"]["rows"]], ["REJECT", "ACCEPT"])
        old = b"The booking fee is INR 62.08."
        self.assertNotIn(old, inp["proposed_utf8"])
        # Independent exact old comparator, deliberately showing the stale-input
        # scope, not a gate defect or a simulated speech result.
        compare, _ = review._load_gate()
        gate_input = review._gate_input(review._capture(inp)[2])
        gate_input["rows"][0]["proposed"] = old.decode("ascii")
        self.assertEqual(compare(gate_input)["proposal_status"], "ALL_WRITTEN_CHECKS_ACCEPTED")
        inp["rows"][0]["proposed_span"]["sha256"] = inp["rows"][0]["baseline_span"]["sha256"]
        self.refuse(inp, "span_digest_mismatch")


if __name__ == "__main__":
    unittest.main()
