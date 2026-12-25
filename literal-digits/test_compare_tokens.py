import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

import compare_tokens as tool


CLI = Path(__file__).with_name("compare_tokens.py").resolve()
FLAGS = ("--reference-digits", "ascii", "--candidate-digits", "devanagari")
SCHEMA = "cue-lab-literal-digit-review/1"


def run(raw, flags=FLAGS):
    return subprocess.run([sys.executable, "-I", "-S", "-B", str(CLI), *flags],
                          input=raw, capture_output=True, timeout=5, check=False)


def packed(state, reason, left="resolved", right="resolved"):
    report = dict(schema=SCHEMA, state=state, reason=reason,
                  reference_status=left, candidate_status=right)
    return (json.dumps(report, separators=(",", ":")) + "\n").encode("ascii")


class LiteralDigits(unittest.TestCase):
    def exact(self, value, code, output, error=b"", flags=FLAGS):
        p = run(value, flags)
        self.assertEqual((p.returncode, p.stdout, p.stderr), (code, output, error))

    def test_documented_cli_and_width_sensitive_outcomes(self):
        self.exact("0048\n००४८\n".encode(), 0, packed("accept", "same-digit-sequence"))
        self.exact("0048\n४८\n".encode(), 10, packed("reject", "different-length"))
        self.exact("0048\n००८४\n".encode(), 10, packed("reject", "different-digits"))
        self.exact("0048\n०0४८\n".encode(), 11, packed("abstain", "unresolved-token", right="outside-declared-alphabet"))
        # The same literal bytes do not pass if the second declaration says Devanagari.
        self.exact(b"0048\n0048\n", 11, packed("abstain", "unresolved-token", right="outside-declared-alphabet"))
        self.exact("००४८\n0048\n".encode(), 0, packed("accept", "same-digit-sequence"),
                   flags=("--candidate-digits", "ascii", "--reference-digits", "devanagari"))

    def test_digit_positions_across_all_ordered_alphabet_pairs(self):
        # Independent code point ranges from the two published Unicode charts.
        for left, lzero in (("ascii", 0x30), ("devanagari", 0x966)):
            for right, rzero in (("ascii", 0x30), ("devanagari", 0x966)):
                for i in range(10):
                    for j in range(10):
                        report = tool.compare(chr(lzero+i), chr(rzero+j), left, right)
                        self.assertEqual(report["state"], "accept" if i == j else "reject")
                ordered = "".join(chr(lzero+i) for i in range(10))
                native = "".join(chr(rzero+i) for i in range(10))
                self.assertEqual(tool.compare(ordered, native, left, right)["state"], "accept")
                self.assertEqual(tool.compare(ordered, native[::-1], left, right)["state"], "reject")

    def test_no_normalization_guessing_or_partial_extraction(self):
        for x in ("००४८ ", " ००४८", "००-४८", "+००४८", "००.४८", "००\u200d४८", "००\u200c४८",
                  "\ufeff००४८", "००४८\u2028", "००\x00४८", "০০৪৮", "００４８", "0०४८", "४ आठ", "the code is ००४८"):
            with self.subTest(candidate=x):
                self.exact(("0048\n"+x+"\n").encode(), 11, packed("abstain", "unresolved-token", right="outside-declared-alphabet"))
        self.exact(b"\n\n", 11, packed("abstain", "unresolved-token", "empty-token", "empty-token"))
        self.exact(b"\n7\n", 11, packed("abstain", "unresolved-token", "unsupported-declaration", "outside-declared-alphabet"),
                   flags=("--reference-digits", "future-alphabet", "--candidate-digits", "devanagari"))
        self.exact(b"0048\n0048\n", 11, packed("abstain", "unresolved-token", "unsupported-declaration", "unsupported-declaration"),
                   flags=("--reference-digits", "unknown", "--candidate-digits", "unknown"))

    def test_semantic_width_and_wire_boundaries(self):
        self.exact(("0"*32+"\n"+"०"*32+"\n").encode(), 0, packed("accept", "same-digit-sequence"))
        self.exact(("0"*33+"\n"+"०"*32+"\n").encode(), 11, packed("abstain", "unresolved-token", left="over-width"))
        self.exact(("0\n"+"०"*33+"\n").encode(), 11, packed("abstain", "unresolved-token", right="over-width"))
        self.exact(b"0\n"+b"0"*1021+b"\n", 11, packed("abstain", "unresolved-token", right="over-width"))
        self.exact(b"0\n"+b"0"*1022+b"\n", 2, b"", b"input_limit\n")

    def test_framing_encoding_and_arguments_never_echo_inputs(self):
        for raw in (b"", b"1234\n", b"1234\n5678", b"1234\n5678\nextra", b"0\n0\n\n", b"0\r\n0\r\n"):
            self.exact(raw, 2, b"", b"expected_two_lf_lines\n")
        self.exact(b"0\n\xff\n", 2, b"", b"invalid_utf8\n")
        self.exact(b"\xed\xa0\x80\n0\n", 2, b"", b"invalid_utf8\n")
        for flags in ((), FLAGS[:2], FLAGS + ("extra",), ("--ref", "ascii", "--candidate-digits", "devanagari"),
                      ("--reference-digits", "ascii", "--reference-digits", "ascii"),
                      ("--reference-digits", "ascii", "--candidate-digits", "私密"),
                      ("--reference-digits", "ascii", "--candidate-digits", "a"*33)):
            self.exact(b"private-token\nprivate-token\n", 2, b"", b"invalid_arguments\n", flags)
        self.exact(b"unused", 0, tool.USAGE, flags=("--help",))

    def test_read_write_and_tty_fail_without_success(self):
        with patch.object(tool.os, "isatty", return_value=True), patch.object(tool.os, "read", side_effect=AssertionError), patch.object(tool, "_emit", return_value=True) as emit:
            self.assertEqual(tool.main(FLAGS), 2)
            emit.assert_called_once_with(2, b"stdin_tty\n")
        with patch.object(tool.os, "isatty", return_value=False), patch.object(tool.os, "read", side_effect=[b"001\n", OSError()]), patch.object(tool, "_emit", return_value=True) as emit:
            self.assertEqual(tool.main(FLAGS), 3)
            emit.assert_called_once_with(2, b"input_io\n")
        # Short output writes never become a valid exit; the caller must discard partial stdout.
        with patch.object(tool.os, "isatty", return_value=False), patch.object(tool.os, "read", side_effect=[b"0\n0\n", b""]), patch.object(tool.os, "write", side_effect=[1, 10]) as write:
            self.assertEqual(tool.main(FLAGS), 3)
            self.assertEqual(write.call_args.args, (2, b"output_io\n"))


if __name__ == "__main__":
    unittest.main()
