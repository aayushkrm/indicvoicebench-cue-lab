"""Invented record-concordance tests only; no humans, recordings or services."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import concordance as c
import validate as v

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
FIXTURES = HERE / "fixtures"
BAD_ARG = "Invalid or incomplete arguments. Use --help."
BYTE_ERROR = "Each concordance input must be exact bounded JSON bytes."


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def encode(obj):
    return (json.dumps(obj, ensure_ascii=True, sort_keys=True) + "\n").encode("ascii")


def source(name="mixed"):
    d = FIXTURES / name
    mb, ab, bb = ((d / filename).read_bytes() for filename in
                  ("manifest.json", "a.json", "b.json"))
    return mb, sha(mb), ab, bb


def run(inputs):
    mb, pin, ab, bb = inputs
    return c.compare_records(mb, manifest_sha256=pin,
                             observations_a_bytes=ab, observations_b_bytes=bb)


def expected(name, filename="expected.json"):
    return json.loads((FIXTURES / name / filename).read_bytes())


def replace_record(inputs, side, change):
    result = list(inputs)
    idx = 2 if side == "a" else 3
    record = json.loads(result[idx])
    change(record)
    result[idx] = encode(record)
    return tuple(result)


def rebind(inputs, mb):
    pin = sha(mb)
    result = (mb, pin, inputs[2], inputs[3])
    for side in ("a", "b"):
        result = replace_record(result, side, lambda r: r.update(manifest_sha256=pin))
    return result


def modify_row(record, i, change):
    change(record["observations"][i])


def set_value(record, i, key, value):
    record["observations"][i]["perceived_field"][key] = value


def cli_args(m, pin, a, b):
    return ["--manifest", str(m), "--manifest-sha", pin,
            "--observations-a", str(a), "--observations-b", str(b)]


def call_cli(argv):
    out, err = io.StringIO(), io.StringIO()
    status = c.main(argv, out=out, err=err)
    return status, out.getvalue(), err.getvalue()


class ConcordanceTests(unittest.TestCase):
    def refusal(self, inputs, message):
        with self.assertRaises(v.ValidationError) as exc:
            run(inputs)
        self.assertEqual(str(exc.exception), message)

    def test_frozen_forward_reports(self):
        for name in ("mixed", "all-skipped", "incomplete"):
            with self.subTest(name=name):
                self.assertEqual(run(source(name)), expected(name))

    def test_frozen_swapped_reports(self):
        for name in ("mixed", "all-skipped", "incomplete"):
            mb, pin, ab, bb = source(name)
            with self.subTest(name=name):
                self.assertEqual(run((mb, pin, bb, ab)),
                                 expected(name, "expected-swapped.json"))

    def test_frozen_reformatted_record_byte_binding(self):
        mb, pin, _, bb = source()
        ab = (FIXTURES / "mixed" / "a-reformatted.json").read_bytes()
        result = run((mb, pin, ab, bb))
        self.assertEqual(result, expected("mixed", "expected-reformatted.json"))
        original = expected("mixed")
        self.assertNotEqual(result["observations_sha256"]["a"],
                            original["observations_sha256"]["a"])
        original["observations_sha256"]["a"] = result["observations_sha256"]["a"]
        self.assertEqual(original, result)

    def test_exact_invariants_and_all_status_cells(self):
        for name in ("mixed", "all-skipped", "incomplete"):
            result = run(source(name))
            kinds = result["by_field_kind"]
            self.assertEqual(sum(x["clip_rows"] for x in kinds.values()),
                             result["clip_rows"])
            self.assertEqual(result["unique_declared_audio_digests"] +
                             result["declared_repeated_digest_rows"],
                             result["clip_rows"])
            for group in kinds.values():
                matrix = group["status_pair_counts"]
                self.assertEqual(len(matrix), 4)
                self.assertTrue(all(len(row) == 4 for row in matrix))
                self.assertTrue(all(type(x) is int and x >= 0 for row in matrix for x in row))
                self.assertEqual(sum(map(sum, matrix)), group["clip_rows"])
                self.assertEqual(matrix[0][0], group["comparable"])
                self.assertEqual(group["equal_exact_report"] +
                                 group["different_exact_report"], group["comparable"])
                if name == "mixed":
                    self.assertTrue(all(x > 0 for row in matrix for x in row))

    def test_frozen_33_refusal_expectations(self):
        base = source()
        mb, pin, ab, bb = base
        cases = {}
        cases["R01"] = (mb, None, ab, bb)
        cases["R02"] = (mb, pin.upper(), ab, bb)
        cases["R03"] = (bytearray(mb), pin, ab, bb)
        cases["R04"] = (mb, pin, ab.decode(), bb)
        cases["R05"] = (mb, pin, ab, b"")
        cases["R06"] = (mb + b" ", pin, ab, bb)
        cases["R07"] = (b"\xff", sha(b"\xff"), ab, bb)
        duplicate = b'{"mode":"recorded","mode":"recorded"}'
        cases["R08"] = (duplicate, sha(duplicate), ab, bb)
        template = (ROOT / "examples" / "template-manifest.json").read_bytes()
        cases["R09"] = (template, sha(template), b"{", b"{")
        m = json.loads(mb)
        m["clips"][1]["duration_ms"] = 1501
        cases["R10"] = rebind(base, encode(m))
        cases["R11"] = replace_record(base, "b", lambda r: r.update(manifest_sha256="0"*64))
        cases["R12"] = replace_record(base, "a", lambda r: r.update(session_code="OTHER-SESSION"))
        cases["R13"] = replace_record(base, "b", lambda r: r.update(mode="template"))
        def swap_first(r):
            rows = r["observations"]
            rows[0], rows[1] = rows[1], rows[0]
        cases["R14"] = replace_record(base, "a", swap_first)
        cases["R15"] = replace_record(base, "b", lambda r: r["observations"].pop())
        cases["R16"] = replace_record(base, "a", lambda r: r["observations"][1].update(
            clip_id=r["observations"][0]["clip_id"]))
        same_code = json.loads(ab)["listener_code"]
        cases["R17"] = replace_record(base, "b", lambda r: r.update(listener_code=same_code))
        cases["R18"] = replace_record(cases["R17"], "b", lambda r: set_value(r, 0, "minute", 60))
        cases["R19"] = replace_record(base, "a", lambda r: set_value(r, 0, "hour", True))
        cases["R20"] = replace_record(base, "a", lambda r: set_value(r, 0, "minute", 1.0))
        r = json.loads(bb); set_value(r, 0, "minute", float("nan"))
        cases["R21"] = (mb, pin, ab, encode(r))
        r = json.loads(ab); set_value(r, 0, "minute", 987654321)
        extreme = encode(r).replace(b'"minute": 987654321', b'"minute": 1e9999', 1)
        cases["R22"] = (mb, pin, extreme, bb)
        cases["R23"] = replace_record(base, "a", lambda r: modify_row(
            r, 4, lambda row: row.update(perceived_words="\u200d")))
        cases["R24"] = replace_record(base, "b", lambda r: r.update({"RAW-INVENTED-SECRET": 1}))
        dup = b'{"listener_code":"DUPLICATE",' + ab.lstrip()[1:]
        cases["R25"] = (mb, pin, dup, bb)
        cases["R26"] = replace_record(base, "a", lambda r: modify_row(
            r, 0, lambda row: row.update(relation=None)))
        cases["R27"] = replace_record(base, "b", lambda r: set_value(r, 0, "daypart", None))
        cases["R28"] = replace_record(base, "a", lambda r: set_value(r, 24, "digits", 42))
        class BytesSubclass(bytes):
            pass
        cases["R29"] = (mb, pin, BytesSubclass(ab), bb)
        cases["R30"] = (mb, pin, ab, b" "*(v.MAX_JSON_BYTES+1))
        bad_a = replace_record(base, "a", lambda r: r.update(prior_exposure="INVALID"))[2]
        cases["R31"] = (mb, pin, bad_a, b"{")
        cases["R32"] = (b"", "BAD", object(), None)
        cases["R33"] = (mb, "0"*64, bytearray(ab), bb)
        frozen = json.loads((HERE / "REFUSALS.json").read_bytes())["cases"]
        self.assertEqual(len(frozen), 33)
        self.assertEqual(set(cases), {case["id"] for case in frozen})
        for case in frozen:
            with self.subTest(case=case["id"]):
                self.refusal(cases[case["id"]], case["message"])

    def test_exact_builtin_types_and_precheck_before_parse_or_hash(self):
        mb, pin, ab, bb = source()
        class StrSubclass(str):
            pass
        class BytesSubclass(bytes):
            pass
        with patch.object(c, "_sha", side_effect=AssertionError("must not hash")), \
             patch.object(c, "parse_json", side_effect=AssertionError("must not parse")):
            self.refusal((mb, StrSubclass(pin), ab, bb),
                         "Provide the previously sealed lowercase manifest SHA-256.")
            for i in (0, 2, 3):
                for value in (bytearray(mb), memoryview(mb), BytesSubclass(mb), None,
                              {}, [], "", b"", b" "*(v.MAX_JSON_BYTES+1)):
                    with self.subTest(slot=i, type=type(value).__name__):
                        items = [mb, pin, ab, bb]
                        items[i] = value
                        self.refusal(items, BYTE_ERROR)

    def test_manifest_pin_verified_before_parsing(self):
        mb, pin, ab, bb = source()
        with patch.object(c, "parse_json", side_effect=AssertionError("must not parse")):
            self.refusal((mb+b" ", pin, ab, bb),
                         "Blinded manifest bytes do not match the declared digest.")

    def test_rebound_exact_manifest_and_record_hashes(self):
        base = source()
        updated = rebind(base, base[0]+b" \n")
        result = run(updated)
        original = expected("mixed")
        self.assertNotEqual(original["manifest_sha256"], result["manifest_sha256"])
        self.assertNotEqual(original["observations_sha256"], result["observations_sha256"])
        original["manifest_sha256"] = updated[1]
        original["observations_sha256"] = {"a": sha(updated[2]), "b": sha(updated[3])}
        self.assertEqual(result, original)

    def test_exact_byte_cap_and_one_over_each_slot(self):
        base = source("all-skipped")
        for slot in (0, 2, 3):
            with self.subTest(slot=slot):
                items = list(base)
                items[slot] += b" "*(v.MAX_JSON_BYTES-len(items[slot]))
                if slot == 0:
                    items = list(rebind(items, items[0]))
                self.assertEqual(len(items[slot]), v.MAX_JSON_BYTES)
                got = run(items)
                want = expected("all-skipped")
                want["manifest_sha256"] = items[1]
                want["observations_sha256"] = {"a": sha(items[2]), "b": sha(items[3])}
                self.assertEqual(got, want)
                items[slot] += b" "
                self.refusal(items, BYTE_ERROR)

    def test_manifest_row_limit(self):
        mb, _, ab, bb = source("all-skipped")
        m, a, b = map(json.loads, (mb, ab, bb))
        sample = deepcopy(a["observations"][0])
        def make(count):
            m["clips"] = [{"clip_id": "TEST-%03d" % i, "field_kind": "identifier",
                           "audio_sha256": sha(("invented token %d" % i).encode()),
                           "duration_ms": 1} for i in range(count)]
            for r in (a, b):
                r["observations"] = [{**sample, "clip_id": clip["clip_id"]}
                                     for clip in m["clips"]]
            return rebind((None, None, encode(a), encode(b)), encode(m))
        result = run(make(256))
        self.assertEqual(result["clip_rows"], 256)
        self.assertEqual(result["unique_declared_audio_digests"], 256)
        self.assertEqual(result["declared_repeated_digest_rows"], 0)
        self.assertEqual(result["by_field_kind"]["identifier"], {
            "clip_rows": 256, "status_pair_counts": [
                [0,0,0,0], [0,0,0,0], [0,0,0,0], [0,0,0,256]],
            "comparable": 0, "equal_exact_report": 0, "different_exact_report": 0})
        self.assertEqual(result["by_field_kind"]["clock"],
                         expected("all-skipped")["by_field_kind"]["clock"])
        self.refusal(make(257), "Invalid blinded clip count.")

    def test_equal_means_literal_not_clock_conversion(self):
        base = source()
        base = replace_record(base, "a", lambda r: modify_row(r, 0, lambda row:
            row.update(perceived_field={"hour":4,"minute":17,"basis":"12h","daypart":"pm"})))
        base = replace_record(base, "b", lambda r: modify_row(r, 0, lambda row:
            row.update(perceived_field={"hour":16,"minute":17,"basis":"24h","daypart":None})))
        group = run(base)["by_field_kind"]["clock"]
        self.assertEqual((group["comparable"], group["equal_exact_report"],
                          group["different_exact_report"]), (8, 2, 6))

    def test_result_fresh_and_no_input_mutation(self):
        mb, pin, ab, bb = source()
        original_bytes = tuple((mb, pin, ab, bb))
        m, a, b = map(json.loads, (mb, ab, bb))
        before = deepcopy((m, a, b))
        first = c._report(m, a, b, pin, ab, bb)
        self.assertEqual((m, a, b), before)
        first["by_field_kind"]["clock"]["status_pair_counts"][0][0] = -1
        first["status_order"][0] = "tampered"
        first["prior_exposure"]["a"] = "tampered"
        self.assertEqual(run(original_bytes), expected("mixed"))
        self.assertEqual(original_bytes, (mb, pin, ab, bb))

    def test_closed_result_and_no_raw_values_codes_or_words(self):
        base = source()
        result = run(base)
        self.assertEqual(result, expected("mixed"))
        encoded = json.dumps(result, ensure_ascii=True)
        m, a, b = map(json.loads, (base[0],base[2],base[3]))
        for name in (m["session_code"], a["listener_code"], b["listener_code"],
                     "0042", "ALPHA-ONLY invented words", "Invented detail TOKEN_X"):
            self.assertNotIn(json.dumps(name), encoded)
        for clip in m["clips"]:
            self.assertNotIn(json.dumps(clip["clip_id"]), encoded)
            self.assertNotIn(json.dumps(clip["audio_sha256"]), encoded)
        for field in ("perceived_field", "perceived_words", "duration_ms",
                      "issue_interval_ms", "session_code", "listener_code", "clip_id"):
            self.assertNotIn(json.dumps(field), encoded)
        self.assertIs(result["human_observations_verified"], False)

    def test_exact_cli_success_and_equals_syntax(self):
        d = FIXTURES / "mixed"
        pin = source()[1]
        argv = cli_args(d/"manifest.json", pin, d/"a.json", d/"b.json")
        expected_text = json.dumps(expected("mixed"), ensure_ascii=True, sort_keys=True)+"\n"
        self.assertEqual(call_cli(argv), (0, expected_text, ""))
        equals = [argv[i]+"="+argv[i+1] for i in range(0,len(argv),2)]
        self.assertEqual(call_cli(equals), (0, expected_text, ""))

    def test_cli_exact_flags_no_duplicate_abbreviation_or_echo(self):
        argv = cli_args("invented-m.json", "0"*64, "invented-a.json", "invented-b.json")
        bad = [argv+["--manifest","RAW-ARG-TEST.json"],
               argv+["--manifest-sha="+"0"*64],
               argv+["--observations-a","RAW-ARG-TEST.json"],
               argv+["--observations-b","RAW-ARG-TEST.json"],
               ["--manif","RAW-ARG-TEST.json",*argv[2:]],
               argv[:-1], argv[2:], argv+["RAW-ARG-TEST"],
               argv+["--RAW-ARG-TEST", "x"]]
        with patch.object(c, "read_json_bytes", side_effect=AssertionError("must not read")):
            for item in bad:
                with self.subTest(case=len(item)):
                    status, out, err = call_cli(item)
                    self.assertEqual((status, out), (2, ""))
                    self.assertTrue(err.endswith(BAD_ARG+"\n"))
                    self.assertNotIn("RAW-ARG-TEST", err)
                    self.assertNotIn("invented-m.json", err)

    def test_cli_staged_reads_and_validation_order(self):
        mb, pin, ab, bb = source()
        argv = cli_args("m.json", pin, "a.json", "b.json")
        with patch.object(c, "read_json_bytes") as reader:
            bad = list(argv); bad[3] = "BAD"
            self.assertEqual(call_cli(bad)[:2], (2, ""))
            reader.assert_not_called()
        with patch.object(c, "read_json_bytes", side_effect=[mb+b" "]) as reader:
            self.assertEqual(call_cli(argv)[:2], (2, ""))
            self.assertEqual([x.args for x in reader.call_args_list], [("m.json",)])
        t = (ROOT/"examples/template-manifest.json").read_bytes()
        with patch.object(c, "read_json_bytes", side_effect=[t]) as reader:
            bad = list(argv); bad[3]=sha(t)
            self.assertEqual(call_cli(bad), (2, "", "Concordance requires a recorded-mode manifest.\n"))
            self.assertEqual([x.args for x in reader.call_args_list], [("m.json",)])
        with patch.object(c, "read_json_bytes", side_effect=[mb,b"{"]) as reader:
            self.assertEqual(call_cli(argv), (2, "", "Invalid JSON structure.\n"))
            self.assertEqual([x.args for x in reader.call_args_list], [("m.json",),("a.json",)])
        with patch.object(c, "read_json_bytes", side_effect=[mb,ab,b"{"]) as reader:
            self.assertEqual(call_cli(argv), (2, "", "Invalid JSON structure.\n"))
            self.assertEqual([x.args for x in reader.call_args_list], [("m.json",),("a.json",),("b.json",)])
        with patch.object(c, "read_json_bytes", side_effect=[mb,ab,bb]) as reader:
            self.assertEqual(call_cli(argv)[0], 0)
            self.assertEqual([x.args for x in reader.call_args_list], [("m.json",),("a.json",),("b.json",)])

    def test_cli_actual_safe_paths_and_same_input_refusal(self):
        mb, pin, ab, bb = source("all-skipped")
        with tempfile.TemporaryDirectory() as directory:
            d = Path(directory)
            m, a, b = (d/x for x in ("m.json","a.json","b.json"))
            for path, raw in ((m,mb),(a,ab),(b,bb)):
                path.write_bytes(raw)
            self.assertEqual(call_cli(cli_args(m,pin,a,b))[0], 0)
            self.assertEqual(call_cli(cli_args(m,pin,a,a)), (
                2, "", "Concordance requires distinct opaque listener codes.\n"))
            symlink = d/"RAW-PATH-SENTINEL-link.json"; symlink.symlink_to(b)
            fifo = d/"RAW-PATH-SENTINEL-fifo.json"; os.mkfifo(fifo)
            huge = d/"RAW-PATH-SENTINEL-huge.json"; huge.write_bytes(b" "*(v.MAX_JSON_BYTES+1))
            empty = d/"RAW-PATH-SENTINEL-empty.json"; empty.write_bytes(b"")
            wrong = d/"RAW-PATH-SENTINEL-wrong.txt"; wrong.write_bytes(bb)
            for path in (symlink, fifo, huge, empty, wrong, str(b)+"/",
                         str(b)+"/.", str(b)+"/..", d/"RAW-PATH-SENTINEL-missing.json"):
                with self.subTest(path_type=Path(path).name.split("-")[-1]):
                    status, out, err = call_cli(cli_args(m,pin,a,path))
                    self.assertEqual((status,out),(2,""))
                    self.assertTrue(err)
                    self.assertNotIn(str(d),err)
                    self.assertNotIn("RAW-PATH-SENTINEL",err)
            self.assertEqual((m.read_bytes(),a.read_bytes(),b.read_bytes()),(mb,ab,bb))

    def test_cli_executable_stdout_and_refusal(self):
        d = FIXTURES/"mixed"
        args = cli_args(d/"manifest.json",source()[1],d/"a.json",d/"b.json")
        cmd = [sys.executable, "-S", "-B", "-E", "-X", "utf8", "concordance.py"]
        def execute(argv):
            return subprocess.run(cmd+argv,cwd=ROOT,env={"PATH":"/usr/bin:/bin"},
                                  stdin=subprocess.DEVNULL,capture_output=True,timeout=15)
        ok = execute(args)
        self.assertEqual((ok.returncode,ok.stderr),(0,b""))
        self.assertEqual(ok.stdout,(json.dumps(expected("mixed"),sort_keys=True,
                                               ensure_ascii=True)+"\n").encode())
        dup = execute(args+["--observations-b","RAW-ARG-TEST.json"])
        self.assertEqual((dup.returncode,dup.stdout),(2,b""))
        self.assertTrue(dup.stderr.endswith((BAD_ARG+"\n").encode()))
        self.assertNotIn(b"RAW-ARG-TEST",dup.stderr)
        help_ = execute(["--help"])
        self.assertEqual((help_.returncode,help_.stderr),(0,b""))
        self.assertIn(b"--observations-a",help_.stdout)


if __name__ == "__main__":
    unittest.main()
