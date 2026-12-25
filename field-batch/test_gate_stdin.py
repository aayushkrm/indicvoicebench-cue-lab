"""Constructed CLI and FD controls. No provider, credentials, audio or human data."""
import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

import gate_stdin as cli

HERE = Path(__file__).absolute().parent
ROOT = HERE.parent
FIX = json.loads((HERE / "gate-stdin-controls.json").read_bytes())
SUCCESS = {c["id"]: c for c in FIX["successful"]}
EXPECTED = {c["id"]: c for c in FIX["successful_expected_stdout"]}
GATE_REFUSALS = {c["id"]: c for c in FIX["direct_existing_gate_refusals"]}
SCHEMA = "cue-lab-script-change-gate-input/1"
ROUTES = ("inr_numeric", "inr_words", "inr_numeric_to_words", "hindi_tagged_clock", "civil_date")
NUM = "The booking fee is INR 73.04."
WORDS = "The booking fee is seventy-three Indian rupees and four paise."
GATE_SOURCE = (HERE / "script_change_gate.py").read_bytes()
REAL_READ = os.read


def digest(data):
    return hashlib.sha256(data).hexdigest()


def raw_input(case):
    if "stdin_base64" in case:
        raw = base64.b64decode(case["stdin_base64"], validate=True)
        if len(raw) != case["stdin_bytes"] or digest(raw) != case["stdin_sha256"]:
            raise AssertionError("invented fixture identity")
        return raw
    recipe = case["stdin_recipe"]
    kind = recipe["kind"]
    if kind == "pad_existing_case_ascii_space":
        base = raw_input(SUCCESS[recipe["base_case_id"]])
        return base + b" " * (recipe["total_bytes"] - len(base))
    if kind == "flat_zero_array":
        return b"[" + b",".join([b"0"] * recipe["elements"]) + b"]"
    if kind == "literal_invalid_prefix":
        return b":" * recipe["colons"] + b"[" * recipe["open_brackets"]
    raise AssertionError("unknown fixture recipe")


def expected_stdout(name):
    e = EXPECTED[name]
    out = base64.b64decode(e["expected_stdout_base64"], validate=True)
    if len(out) != e["expected_stdout_bytes"] or digest(out) != e["expected_stdout_sha256"]:
        raise AssertionError("invented expected output identity")
    return out


def wire(value):
    return (json.dumps(value, ensure_ascii=True, allow_nan=False, separators=(",", ":")) + "\n").encode("ascii")


def run_cli(raw=None, *args, script=HERE / "gate_stdin.py", stdin=None, stdout=subprocess.PIPE):
    kwargs = {"input": raw} if stdin is None else {"stdin": stdin}
    return subprocess.run([sys.executable, "-I", "-S", "-B", str(script), *args],
                          cwd=ROOT, env={}, stdout=stdout, stderr=subprocess.PIPE, timeout=10, **kwargs)


def row(rid, route, reference, baseline, proposed, **meta):
    return dict(id=rid, route=route, reference=reference, baseline=baseline, proposed=proposed, **meta)


def envelope(rows):
    return {"schema": SCHEMA, "rows": rows}


def resource_inputs():
    def ident(i):
        return f"ID{i:02d}" + "x" * 60
    valid = envelope([row(ident(i), "inr_numeric_to_words", NUM, WORDS, WORDS) for i in range(64)])
    emoji = "\U0001f642" * 512
    escaped = envelope([row(ident(i), ROUTES[i % 5], "", emoji, emoji,
                            **({"stipulated_minute": 0} if ROUTES[i % 5] == "hindi_tagged_clock"
                               else {"stipulated_date": [1, 1, 1]} if ROUTES[i % 5] == "civil_date"
                               else {})) for i in range(64)])
    long = "x" * 2048
    sides = envelope([row(f"r{i}", "inr_numeric", long, long, long) for i in range(8)])
    return valid, escaped, sides


class FakeGateError(ValueError):
    pass


class GateStdinTests(unittest.TestCase):
    def mock_main(self, raw=b"{}", *, load=None, compare=None, args=(), tty=False, read_error=None,
                  max_chunk=8192, write_error=None, short_fd=None):
        """Inject only FD calls and, optionally, fixed loader result."""
        captured = bytearray(raw)
        requests, writes = [], []
        def read(fd, count):
            # Preserve actual descriptor reads for the real pinned loaders.
            if fd != 0:
                return REAL_READ(fd, count)
            requests.append(count)
            self.assertGreater(count, 0)
            self.assertLessEqual(count, 8192)
            if read_error is not None and len(requests) > read_error:
                raise OSError("fictional-path-error")
            result = bytes(captured[:min(count, max_chunk)])
            del captured[:len(result)]
            return result
        def write(fd, payload):
            writes.append((fd, payload))
            if write_error == fd:
                raise BrokenPipeError("fictional-path-error")
            if short_fd == fd:
                return len(payload) - 1
            return len(payload)
        if compare is not None:
            self.assertIsNone(load)
            load = Mock(return_value=(compare, FakeGateError))
        if load is None:
            load = Mock(side_effect=AssertionError("source must not load"))
        with patch.object(cli.os, "isatty", side_effect=tty if isinstance(tty, Exception) else None,
                          return_value=tty), patch.object(cli.os, "read", side_effect=read), \
                patch.object(cli.os, "write", side_effect=write), patch.object(cli, "_load_gate", load):
            result = cli.main(list(args))
        return result, requests, writes, bytes(captured), load

    def check_refusal(self, result, exit_code, code):
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (exit_code, b"", (code + "\n").encode("ascii")))

    def mock_refusal(self, outcome, exit_code, code, *, loaded=False):
        result, _, writes, _, load = outcome
        self.assertEqual((result, writes), (exit_code, [(2, (code + "\n").encode("ascii"))]))
        self.assertEqual(load.call_count, int(loaded))

    def test_actual_subprocess_all_successes(self):
        self.assertEqual(len(SUCCESS), 14)
        self.assertEqual(set(SUCCESS), set(EXPECTED))
        for name, c in SUCCESS.items():
            with self.subTest(name=name):
                actual = run_cli(raw_input(c))
                e = EXPECTED[name]
                self.assertEqual(digest(raw_input(c)), e["stdin_sha256"])
                self.assertEqual(len(raw_input(c)), e["stdin_bytes"])
                self.assertEqual((actual.returncode, actual.stdout, actual.stderr),
                                 (c["expected_exit"], expected_stdout(name), b""))
                self.assertEqual(json.loads(actual.stdout)["proposal_status"], c["expected_status"])

    def test_actual_subprocess_all_refusals(self):
        self.assertEqual(len(FIX["refusals"]), 62)
        for c in FIX["refusals"]:
            with self.subTest(name=c["id"]):
                actual = run_cli(raw_input(c))
                self.check_refusal(actual, c["expected_exit"], c["expected_stderr_code"])

    def test_parse_refusals_never_load_source(self):
        count = 0
        for c in FIX["refusals"]:
            if c["id"] in GATE_REFUSALS:
                continue
            with self.subTest(name=c["id"]):
                self.mock_refusal(self.mock_main(raw_input(c)), c["expected_exit"], c["expected_stderr_code"])
                count += 1
        self.assertEqual(count, 44)

    def test_json_valid_gate_refusals_never_load_v2(self):
        self.assertEqual(len(GATE_REFUSALS), 18)
        compare, error = cli._load_gate()
        sentinel = Mock(side_effect=AssertionError("v2 must not load"))
        with patch.dict(compare.__globals__, {"_load_v2": sentinel}):
            for c in FIX["refusals"]:
                if c["id"] not in GATE_REFUSALS:
                    continue
                with self.subTest(name=c["id"]):
                    exact = Mock(wraps=compare)
                    loader = Mock(return_value=(exact, error))
                    self.mock_refusal(self.mock_main(raw_input(c), load=loader), 2,
                                      c["expected_stderr_code"], loaded=True)
                    exact.assert_called_once()
            sentinel.assert_not_called()

    def test_arguments_before_tty_read_and_source(self):
        for arg in ("--help", "--output", "invented.json", ""):
            with self.subTest(arg=arg):
                with patch.object(cli.os, "isatty", side_effect=AssertionError("no tty")), \
                        patch.object(cli.os, "read", side_effect=AssertionError("no read")), \
                        patch.object(cli, "_load_gate", side_effect=AssertionError("no source")), \
                        patch.object(cli.os, "write", side_effect=lambda fd, b: len(b)) as write:
                    self.assertEqual(cli.main([arg]), 2)
                    write.assert_called_once_with(2, b"invalid_arguments\n")
                self.check_refusal(run_cli(b"{}", arg), 2, "invalid_arguments")

    def test_tty_and_input_io_boundaries(self):
        # Actual terminal descriptor: should return without waiting for a line.
        self.mock_refusal(self.mock_main(tty=True), 2, "stdin_tty")
        master, slave = os.openpty()
        try:
            self.check_refusal(run_cli(stdin=slave), 2, "stdin_tty")
        finally:
            os.close(slave)
            os.close(master)
        self.mock_refusal(self.mock_main(tty=OSError("fictional")), 3, "stdin_io")
        self.mock_refusal(self.mock_main(b"{", read_error=1), 3, "stdin_io")
        # Real closed FD0 in a child, not a mock of Python's os.read.
        code = "import os,runpy,sys; os.close(0); sys.argv=[sys.argv[1]]; runpy.run_path(sys.argv[0],run_name='__main__')"
        actual = subprocess.run([sys.executable, "-I", "-S", "-B", "-c", code, str(HERE / "gate_stdin.py")],
                                cwd=ROOT, env={}, input=b"", capture_output=True, timeout=10)
        self.check_refusal(actual, 3, "stdin_io")

    def test_split_chunks_exact_eof_and_one_unmodified_gate_call(self):
        # Split UTF-8 and escapes in a real authored input into individual bytes.
        case = SUCCESS["literal-utf8-hindi"]
        raw = raw_input(case)
        compare, error = cli._load_gate()
        checked = Mock(wraps=compare)
        loader = Mock(return_value=(checked, error))
        out = self.mock_main(raw, max_chunk=1, load=loader)
        self.assertEqual((out[0], out[2], out[3]), (case["expected_exit"],
                         [(1, expected_stdout(case["id"]))], b""))
        self.assertEqual(len(out[1]), len(raw) + 1)
        self.assertTrue(all(n == 8192 for n in out[1]))
        loader.assert_called_once_with()
        checked.assert_called_once_with(case["parsed_gate_input"])

    def test_read_cap_no_remainder(self):
        raw = b" " * (1048577 + 222)
        out = self.mock_main(raw)
        self.mock_refusal(out, 2, "input_limit")
        self.assertEqual(sum(out[1]), 1048577)
        self.assertEqual(out[1][-1], 1)
        self.assertEqual(out[3], b" " * 222)

    def test_source_pin_real_tamper_and_special_paths(self):
        raw = raw_input(SUCCESS["accepted-with-prior-rejection"])
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp) / "release"
            batch = base / "field-batch"
            batch.mkdir(parents=True)
            script = batch / "gate_stdin.py"
            script.write_bytes((HERE / "gate_stdin.py").read_bytes())
            gate = batch / "script_change_gate.py"
            other = Path(temp) / "other"
            other.write_bytes(GATE_SOURCE)
            def refusal(label):
                with self.subTest(kind=label):
                    self.check_refusal(run_cli(raw, script=script), 3, "module_integrity")
            refusal("missing")
            gate.write_bytes(GATE_SOURCE + b"\n# invented tamper\n")
            refusal("tamper")
            gate.unlink()
            gate.write_bytes(b"x" * 32769)
            refusal("oversized")
            gate.unlink()
            gate.symlink_to(other)
            refusal("symlink")
            gate.unlink()
            os.link(other, gate)
            refusal("hardlink")
            gate.unlink()
            os.mkfifo(gate)
            refusal("fifo")
            gate.unlink()
            gate.mkdir()
            refusal("directory")
            gate.rmdir()
            gate.write_bytes(GATE_SOURCE)
            # Exact copied successful path, all needed original public sources only.
            for rel in ("field-batch/typed_batch_v2.py", "currency-lab/inr_comparator.py",
                        "currency-words/inr_words.py", "currency-words/reference/inr_comparator.py",
                        "hindi-clock/hindi_clock.py", "civil-date/civil_date.py"):
                p = base / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes((ROOT / rel).read_bytes())
            exact = run_cli(raw, script=script)
            self.assertEqual((exact.returncode, exact.stdout, exact.stderr),
                             (0, expected_stdout("accepted-with-prior-rejection"), b""))
            # A symlinked field-batch directory must not serve as fixed source.
            relocated = base / "relocated"
            batch.rename(relocated)
            batch.symlink_to(relocated, target_is_directory=True)
            refusal("directory symlink")

    def test_source_compile_interface_and_no_ambient_import(self):
        raw = raw_input(SUCCESS["accepted-with-prior-rejection"])
        with patch("builtins.compile", side_effect=SyntaxError("fictional path")):
            with self.assertRaises(cli.Refusal) as err:
                cli._load_gate()
            self.assertEqual((err.exception.code, err.exception.exit_code), ("module_integrity", 3))
        with patch("builtins.compile", return_value=compile("compare_script_change_gate=3; GateError=ValueError", "<invented>", "exec")):
            with self.assertRaises(cli.Refusal) as err:
                cli._load_gate()
            self.assertEqual((err.exception.code, err.exception.exit_code), ("module_integrity", 3))
        path_before = list(sys.path)
        ambient = types.ModuleType("script_change_gate")
        ambient.compare_script_change_gate = Mock(side_effect=AssertionError("ambient import"))
        with patch.dict(sys.modules, {"script_change_gate": ambient}):
            compare, error = cli._load_gate()
            self.assertIs(sys.modules["script_change_gate"], ambient)
            self.assertNotIn("_cue_lab_pinned_stdin_gate", sys.modules)
            self.assertEqual(sys.path, path_before)
            self.assertEqual(wire(compare(json.loads(raw))), expected_stdout("accepted-with-prior-rejection"))
            ambient.compare_script_change_gate.assert_not_called()
            self.assertTrue(issubclass(error, ValueError))

    def test_exact_gate_error_mapping(self):
        good = raw_input(SUCCESS["clock-review"])
        for codes, code_exit in ((cli._INPUT_CODES, 2), (cli._OPERATION_CODES, 3)):
            for code in sorted(codes):
                with self.subTest(code=code):
                    f = Mock(side_effect=FakeGateError(code))
                    self.mock_refusal(self.mock_main(good, compare=f), code_exit, code, loaded=True)
                    f.assert_called_once()
        class NoString(Exception):
            def __str__(self):
                raise AssertionError("must not stringify raw exception")
        for error in (FakeGateError("invented secret"), FakeGateError("invalid_gate", "path"),
                      FakeGateError(), FakeGateError(7), NoString("invented raw detail")):
            with self.subTest(error=type(error).__name__):
                f = Mock(side_effect=error)
                self.mock_refusal(self.mock_main(good, compare=f), 3, "gate_failure", loaded=True)
                f.assert_called_once()

    @staticmethod
    def good_report():
        return {"schema": "cue-lab-script-change-gate-result/1",
                "proposal_status": "ALL_WRITTEN_CHECKS_ACCEPTED", "rows": [], "route_transitions": {}}

    def test_malformed_return_envelopes(self):
        class SubDict(dict):
            pass
        good = self.good_report()
        examples = [None, [], SubDict(good), {**good, "extra": "invented"},
                    {k: v for k, v in good.items() if k != "rows"},
                    {**good, "schema": "wrong"}, {**good, "schema": 1},
                    {**good, "proposal_status": "unknown"}, {**good, "proposal_status": []},
                    {**good, "rows": {}}, {**good, "route_transitions": []}]
        for i, report in enumerate(examples):
            with self.subTest(case=i):
                f = Mock(return_value=report)
                self.mock_refusal(self.mock_main(compare=f), 3, "unexpected_gate_result", loaded=True)
                f.assert_called_once()

    def test_serialization_failure_before_stdout(self):
        circular = []
        circular.append(circular)
        for value in (object(), float("nan"), float("inf"), circular):
            f = Mock(return_value={**self.good_report(), "rows": [value]})
            self.mock_refusal(self.mock_main(compare=f), 3, "output_serialization", loaded=True)
            f.assert_called_once()
        # Encoder recursion limits vary with Python/runtime. Exercise the actual
        # refusal path with the prescribed mocked encoder exception, not an
        # assumed depth at which every standard-library encoder must fail.
        f = Mock(return_value=self.good_report())
        with patch.object(cli.json, "dumps", side_effect=RecursionError("invented")):
            self.mock_refusal(self.mock_main(compare=f), 3, "output_serialization", loaded=True)
        f.assert_called_once()

    def test_exact_and_over_output_cap(self):
        report = {**self.good_report(), "rows": [""]}
        pad = 1048576 - len(wire(report))
        report["rows"] = ["x" * pad]
        payload = wire(report)
        self.assertEqual(len(payload), 1048576)
        f = Mock(return_value=report)
        result = self.mock_main(compare=f)
        self.assertEqual((result[0], result[2]), (0, [(1, payload)]))
        report["rows"][0] += "x"
        self.mock_refusal(self.mock_main(compare=f), 3, "output_limit", loaded=True)

    def test_stdout_short_closed_and_stderr_failure_no_retry(self):
        report = self.good_report()
        for kwargs in ({"short_fd": 1}, {"write_error": 1}):
            f = Mock(return_value=report)
            out = self.mock_main(compare=f, **kwargs)
            self.assertEqual((out[0], out[2]), (3, [(1, wire(report)), (2, b"stdout_io\n")]))
            f.assert_called_once()
        for args, code in (({"raw": b"!"}, b"invalid_json\n"),
                           ({"raw": b"{}", "read_error": 0}, b"stdin_io\n")):
            for failure in ({"short_fd": 2}, {"write_error": 2}):
                out = self.mock_main(**args, **failure)
                self.assertEqual((out[0], out[2]), (2 if "read_error" not in args else 3, [(2, code)]))

    def test_actual_closed_and_nonblocking_short_stdout(self):
        # Real pipe with no reader, then a real nonblocking almost-full pipe.
        raw = raw_input(SUCCESS["accepted-with-prior-rejection"])
        rfd, wfd = os.pipe()
        os.close(rfd)
        try:
            actual = run_cli(raw, stdout=wfd)
            self.assertEqual((actual.returncode, actual.stderr), (3, b"stdout_io\n"))
        finally:
            os.close(wfd)
        rfd, wfd = os.pipe()
        try:
            os.set_blocking(wfd, False)
            pipe_buf = os.fpathconf(wfd, "PC_PIPE_BUF")
            total = 0
            while True:
                try:
                    total += os.write(wfd, b"X" * pipe_buf)
                except BlockingIOError:
                    break
            self.assertGreaterEqual(total, pipe_buf)
            self.assertEqual(len(os.read(rfd, pipe_buf)), pipe_buf)
            # More than PIPE_BUF returned by real gate; caller doesn't drain during delivery.
            inp = wire(resource_inputs()[0])
            actual = run_cli(inp, stdout=wfd)
            self.assertEqual((actual.returncode, actual.stderr), (3, b"stdout_io\n"))
            os.close(wfd)
            wfd = None
            remaining = bytearray()
            while True:
                data = os.read(rfd, 8192)
                if not data:
                    break
                remaining.extend(data)
            self.assertEqual(remaining[:total - pipe_buf], b"X" * (total - pipe_buf))
            delivered = remaining[total - pipe_buf:]
            # POSIX may refuse a nonblocking write, or deliver a short prefix.
            # If partial data exists, verify its exact prefix and no successful report.
            compare, _ = cli._load_gate()
            expected = wire(compare(resource_inputs()[0]))
            self.assertLess(len(delivered), len(expected))
            self.assertEqual(delivered, expected[:len(delivered)])
        finally:
            if wfd is not None:
                os.close(wfd)
            os.close(rfd)

    def test_representative_resource_probes_exact_frozen_outputs(self):
        self.assertEqual(len(FIX["representative_resource_probes"]), 3)
        for value, probe in zip(resource_inputs(), FIX["representative_resource_probes"]):
            with self.subTest(name=probe["id"]):
                raw = wire(value)
                self.assertEqual(len(raw), probe["canonical_escaped_input_bytes"])
                self.assertEqual(digest(raw), probe["canonical_escaped_input_sha256"])
                self.assertEqual(sum(2 * len(r["reference"]) + len(r["baseline"]) + len(r["proposed"])
                                     for r in value["rows"]), probe["doubled_reference_codepoints"])
                result = run_cli(raw)
                self.assertEqual((result.returncode, result.stderr), (probe["would_be_exit"], b""))
                self.assertEqual(len(result.stdout), probe["exact_output_bytes_including_lf"])
                self.assertEqual(digest(result.stdout), probe["exact_output_sha256"])
                self.assertEqual(json.loads(result.stdout)["proposal_status"], probe["status"])

    def test_above_doubled_reference_budget_refuses_before_v2(self):
        above = envelope(resource_inputs()[2]["rows"] + [row("extra", "inr_numeric", "", "x", "")])
        raw = wire(above)
        self.check_refusal(run_cli(raw), 2, "text_budget")
        compare, error = cli._load_gate()
        sentinel = Mock(side_effect=AssertionError("no v2 read"))
        with patch.dict(compare.__globals__, {"_load_v2": sentinel}):
            self.mock_refusal(self.mock_main(raw, load=Mock(return_value=(compare, error))),
                              2, "text_budget", loaded=True)
        sentinel.assert_not_called()

    def test_frozen_recipe_inventory_and_gate_pin(self):
        self.assertEqual(digest(GATE_SOURCE), FIX["gate_sha256"])
        self.assertEqual(cli._GATE_SHA256, FIX["gate_sha256"])
        self.assertEqual({r["id"] for r in FIX["boundary_recipes"]}, {
            "args-before-tty-read", "tty-before-read", "input-isatty-error", "chunked-reads-and-eof",
            "input-io-error-after-prefix", "read-cap-no-remainder", "parse-refusal-before-source",
            "source-pin-refusals", "gate-error-map", "malformed-return-envelope",
            "serialization-bad-nested-value", "output-byte-cap-exact/above", "stdout-short-or-closed",
            "stderr-failure", "representative-max64-valid-words", "max64-escaped-aggregate",
            "max-per-side-eight-rows", "above-doubled-ref-transport-via-json",
        })


if __name__ == "__main__":
    unittest.main()
