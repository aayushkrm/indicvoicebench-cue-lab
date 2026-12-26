"""Frozen constructed mixed Hindi/English singleton readbacks; no speech or provider."""
import hashlib
import json
import os
from pathlib import Path
import pty
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock

import compare_word_readback as word
import compare_tokens as original

HERE = Path(__file__).resolve().parent
CLI = HERE / "compare_word_readback.py"
CONTROL_SHA = "f47b4d8ad2db4f739fda626ab1aad3149fa3518e5ac773eb705d3b25939e7d4f"
ORIGINAL_SHA = "3140e0948f144f10e669dc9c7324f3461a5e43c66b4cc5cc537f2b3899de5798"
DECLARATION = "hi-en-singletons-v1"
DEFAULT_FLAGS = ("--reference-digits", "ascii", "--candidate-words", DECLARATION)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def controls():
    raw = (HERE / "word-readback-controls.json").read_bytes()
    if sha(raw) != CONTROL_SHA:
        raise AssertionError("changed frozen controls")
    return json.loads(raw)


def pack(report):
    return (json.dumps(report, ensure_ascii=True, allow_nan=False, separators=(",", ":")) + "\n").encode("ascii")


def frame(reference, candidate):
    return (reference + "\n" + candidate + "\n").encode("utf-8")


def flags(case):
    return ("--reference-digits", case["reference_digits"], "--candidate-words", case["candidate_words"])


def run(raw, args=DEFAULT_FLAGS, cli=CLI):
    return subprocess.run([sys.executable, "-I", "-S", "-B", str(cli), *args],
                          input=raw, capture_output=True, timeout=5, env={})


class SingletonReadbackTests(unittest.TestCase):
    def test_exact_frozen_vocabulary_and_profiles(self):
        data = controls()
        self.assertEqual(len(data["cases"]), 76)
        self.assertEqual(sum(c["derivation_status"] == "derived" for c in data["cases"]), 47)
        self.assertEqual(data["candidate_declarations"], [DECLARATION])
        self.assertEqual(word.WORD_DECLARATION, DECLARATION)
        self.assertEqual(set(word.REFERENCE_ALPHABETS), set(data["reference_declarations"]))
        self.assertEqual(set(word.REFERENCE_ALPHABETS), set(original.INDIC_DECIMAL_V2))
        expected = {r["word"]: r["digit"] for r in data["authored_singletons"][DECLARATION]}
        self.assertEqual(len(expected), 22)
        self.assertEqual(word.WORDS, expected)
        self.assertEqual(word.MAX_INPUT_BYTES, 1024)
        self.assertEqual(word.MAX_POSITIONS, 32)
        self.assertEqual(sha((HERE / "compare_tokens.py").read_bytes()), ORIGINAL_SHA)
        self.assertEqual(word.SOURCE_SHA256, ORIGINAL_SHA)
        self.assertEqual(word.SOURCE_BYTES, 6348)

    def test_all_frozen_direct_reports_and_exact_old_comparator_parity(self):
        nested_counts = {"accept": 0, "reject": 0, "abstain": 0}
        for c in controls()["cases"]:
            with self.subTest(case=c["id"]):
                actual = word.compare_word_readback(c["reference"], c["candidate"],
                                                    c["reference_digits"], c["candidate_words"])
                self.assertEqual(actual, c["expected_future_report"])
                wire = pack(actual)
                self.assertEqual((len(wire), sha(wire)),
                                 (c["expected_future_stdout_bytes"], c["expected_future_stdout_sha256"]))
                self.assertTrue(actual["context_not_evaluated"] and actual["review_required"])
                self.assertNotIn("state", actual)
                self.assertNotIn("reference", actual)
                self.assertNotIn("candidate", actual)
                self.assertNotIn("derived_token", actual)
                self.assertNotIn("candidate_sha256", actual)
                if c["derived_ascii_oracle"] is not None:
                    # Explicit independently authored ASCII test oracle, not
                    # derived using the helper or its WORDS mapping.
                    nested = original.compare_indic_decimal_v2(
                        c["reference"], c["derived_ascii_oracle"], c["reference_digits"], "ascii")
                    self.assertEqual(actual["token_comparison"], nested)
                    nested_counts[nested["state"]] += 1
                else:
                    self.assertIsNone(actual["derived_digit_alphabet"])
                    self.assertIsNone(actual["derived_positions"])
                    self.assertIsNone(actual["token_comparison"])
        self.assertEqual(nested_counts, {"accept": 32, "reject": 8, "abstain": 7})

    def test_all_frozen_actual_cli_exact_bytes_and_review_exit(self):
        for c in controls()["cases"]:
            with self.subTest(case=c["id"]):
                p = run(frame(c["reference"], c["candidate"]), flags(c))
                self.assertEqual((p.returncode, p.stderr), (11, b""))
                self.assertEqual(json.loads(p.stdout), c["expected_future_report"])
                self.assertEqual((len(p.stdout), sha(p.stdout)),
                                 (c["expected_future_stdout_bytes"], c["expected_future_stdout_sha256"]))
        mixed = next(c for c in controls()["cases"] if c["id"] == "mixed-leading-zero-0048")
        p = run(frame(mixed["reference"], mixed["candidate"]),
                ("--candidate-words", DECLARATION, "--reference-digits", mixed["reference_digits"]))
        self.assertEqual((p.returncode, p.stderr, sha(p.stdout)),
                         (11, b"", mixed["expected_future_stdout_sha256"]))

    def test_exact_invocation_wire_help_and_noninteractive_stdin(self):
        data = controls()
        for c in data["wire_refusals"]:
            p = run(bytes.fromhex(c["hex"]))
            self.assertEqual((p.returncode, p.stdout, p.stderr), (2, b"", c["expected_stderr"].encode("ascii")), c["id"])
        for c in data["argument_refusals"]:
            p = run(b"unused\nunused\n", tuple(c["argv"]))
            self.assertEqual((p.returncode, p.stdout, p.stderr), (2, b"", b"invalid_arguments\n"), c["argv"])
        p = run(b"", ("--help",))
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, word.USAGE, b""))
        master, slave = pty.openpty()
        try:
            p = subprocess.run([sys.executable, "-I", "-S", "-B", str(CLI), *DEFAULT_FLAGS],
                               stdin=slave, capture_output=True, timeout=5, env={})
            self.assertEqual((p.returncode, p.stdout, p.stderr), (2, b"", b"stdin_tty\n"))
        finally:
            os.close(master)
            os.close(slave)

    def test_direct_contract_no_load_refusal_and_one_original_call(self):
        class Trap(str):
            def __eq__(self, _): raise AssertionError("hostile equality")
            def __hash__(self): raise AssertionError("hostile hash")
            def encode(self, *a, **k): raise AssertionError("hostile encode")
        with patch.object(word, "_load_comparator", side_effect=AssertionError("unexpected load")) as load:
            for c in controls()["cases"]:
                if c["derivation_status"] == "abstain":
                    self.assertEqual(word.compare_word_readback(c["reference"], c["candidate"],
                                                               c["reference_digits"], c["candidate_words"]),
                                     c["expected_future_report"])
            # Invalid values must never lead to a loader call. The candidate
            # refusal wins over unsupported (but correctly framed) reference.
            result = word.compare_word_readback("not digits", "unknown", "ascii", DECLARATION)
            self.assertEqual((result["reason"], result["token_comparison"]), ("unsupported-word", None))
            for idx in range(4):
                for invalid in (None, True, 0, [], {}, b"0", Trap("ascii")):
                    args = ["0", "zero", "ascii", DECLARATION]
                    args[idx] = invalid
                    with self.assertRaisesRegex(TypeError, "^Expected four ordinary string arguments[.]$"):
                        word.compare_word_readback(*args)
            for args, error in (
                (["0", "unknown", "latn", DECLARATION], "invalid_arguments"),
                (["0", "zero", "ascii", "hindi-singletons"], "invalid_arguments"),
                (["0\r", "zero", "ascii", DECLARATION], "expected_two_lf_lines"),
                (["0", "zero\none", "ascii", DECLARATION], "expected_two_lf_lines"),
                (["\ud800", "zero", "ascii", DECLARATION], "invalid_utf8"),
                (["0", "\udfff", "ascii", DECLARATION], "invalid_utf8"),
                (["0"*1019, "zero", "ascii", DECLARATION], "input_limit"),
                (["क"*341, "zero", "ascii", DECLARATION], "input_limit"),
            ):
                with self.assertRaisesRegex(ValueError, "^" + error + "$"):
                    word.compare_word_readback(*args)
            load.assert_not_called()
        for id_ in ("mixed-leading-zero-0048", "ref-empty", "ref-width"):
            c = next(row for row in controls()["cases"] if row["id"] == id_)
            expected = c["expected_future_report"]["token_comparison"]
            compare = Mock(return_value=expected)
            with patch.object(word, "_load_comparator", return_value=compare) as load:
                report = word.compare_word_readback(c["reference"], c["candidate"],
                                                    c["reference_digits"], c["candidate_words"])
                self.assertEqual(report, c["expected_future_report"])
                load.assert_called_once_with()
                compare.assert_called_once_with(c["reference"], c["derived_ascii_oracle"],
                                               c["reference_digits"], "ascii")

    def test_actual_fixed_source_refusal_and_no_load_candidate_hold(self):
        valid = frame("0048", "zero शून्य चार eight")
        invalid = frame("0048", "zero शून्य 4 eight")
        derived = next(c for c in controls()["cases"] if c["id"] == "mixed-leading-zero-0048")
        refused = next(c for c in controls()["cases"] if c["id"] == "mixed-glyph-word-refused")
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            cli = root / CLI.name
            cli.write_bytes(CLI.read_bytes())
            source = root / "compare_tokens.py"
            old = (HERE / "compare_tokens.py").read_bytes()
            p = run(valid, cli=cli)
            self.assertEqual((p.returncode, p.stdout, p.stderr), (3, b"", b"source_integrity\n"))
            p = run(invalid, cli=cli)
            self.assertEqual((p.returncode, sha(p.stdout), p.stderr),
                             (11, refused["expected_future_stdout_sha256"], b""))
            for altered in (b"x", b"x" + old[1:]):
                source.write_bytes(altered)
                p = run(valid, cli=cli)
                self.assertEqual((p.returncode, p.stdout, p.stderr), (3, b"", b"source_integrity\n"))
                source.unlink()
            target = root / "target"
            target.write_bytes(old)
            for kind in ("symlink", "hardlink", "fifo", "directory"):
                if kind == "symlink":
                    source.symlink_to(target)
                elif kind == "hardlink":
                    os.link(target, source)
                elif kind == "fifo":
                    os.mkfifo(source)
                else:
                    source.mkdir()
                p = run(valid, cli=cli)
                self.assertEqual((p.returncode, p.stdout, p.stderr), (3, b"", b"source_integrity\n"), kind)
                if kind == "directory":
                    source.rmdir()
                else:
                    source.unlink()
            source.write_bytes(old)
            p = run(valid, cli=cli)
            self.assertEqual((p.returncode, sha(p.stdout), p.stderr),
                             (11, derived["expected_future_stdout_sha256"], b""))

    def test_checked_actual_stdout_failures_and_safe_local_io(self):
        command = [sys.executable, "-I", "-S", "-B", str(CLI), *DEFAULT_FLAGS]
        data = frame("0048", "zero शून्य चार eight")
        absent = subprocess.run(command, input=data, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, preexec_fn=lambda: os.close(1),
                                timeout=5, env={})
        self.assertEqual((absent.returncode, absent.stdout, absent.stderr), (3, b"", b"output_io\n"))
        reader, writer = os.pipe()
        os.close(reader)
        try:
            broken = subprocess.run(command, input=data, stdout=writer, stderr=subprocess.PIPE,
                                    timeout=5, env={})
        finally:
            os.close(writer)
        self.assertEqual((broken.returncode, broken.stderr), (3, b"output_io\n"))
        # Absent default stdout must not write to a potentially reused fd 1.
        with patch.object(word.sys, "stdout", None), patch.object(word.os, "write") as write:
            self.assertFalse(word._emit(1, b"not emitted"))
            write.assert_not_called()
        missing_both = subprocess.run(command, input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                      preexec_fn=lambda: (os.close(1), os.close(2)), timeout=5, env={})
        self.assertEqual((missing_both.returncode, missing_both.stdout, missing_both.stderr), (3, b"", b""))
        # Actual main's one checked write of a complete derived report, with
        # only stdin/fd output faulted (real comparator source reads unchanged).
        read = os.read
        chunks = iter((data, b""))
        def read_stdin(fd, n):
            return next(chunks) if fd == 0 else read(fd, n)
        with patch.object(word.os, "isatty", return_value=False), \
             patch.object(word.os, "read", side_effect=read_stdin), \
             patch.object(word.os, "write", side_effect=lambda fd, raw: len(raw)-1 if fd == 1 else len(raw)) as write:
            self.assertEqual(word.main(list(DEFAULT_FLAGS)), 3)
        self.assertEqual([x.args[0] for x in write.call_args_list], [1, 2])
        self.assertEqual(write.call_args_list[1].args[1], b"output_io\n")
        expected = next(c for c in controls()["cases"] if c["id"] == "mixed-leading-zero-0048")
        self.assertEqual(sha(write.call_args_list[0].args[1]), expected["expected_future_stdout_sha256"])
        with patch.object(word.os, "isatty", return_value=False), \
             patch.object(word.os, "read", side_effect=OSError("private io marker")), \
             patch.object(word, "_emit", return_value=True) as emit:
            self.assertEqual(word.main(list(DEFAULT_FLAGS)), 3)
            emit.assert_called_once_with(2, b"input_io\n")


if __name__ == "__main__":
    unittest.main()
