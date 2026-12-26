"""Opt-in fixed singleton-word readback of a manually selected written identifier."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import types

REFERENCE_ALPHABETS = ("ascii", "devanagari", "bengali", "gurmukhi", "gujarati",
                       "odia", "tamil", "telugu", "kannada", "malayalam")
WORD_DECLARATION = "hi-en-singletons-v1"
# Independently authored ordinary positional digit meanings, not a loaded word
# list or ITN grammar. Exactly two additional spellings; no normalization.
WORDS = {
    "zero": "0", "शून्य": "0",
    "one": "1", "एक": "1",
    "two": "2", "दो": "2",
    "three": "3", "तीन": "3",
    "four": "4", "चार": "4",
    "five": "5", "पाँच": "5", "पांच": "5",
    "six": "6", "छह": "6", "छः": "6",
    "seven": "7", "सात": "7",
    "eight": "8", "आठ": "8",
    "nine": "9", "नौ": "9",
}
MAX_INPUT_BYTES = 1024
MAX_POSITIONS = 32
SOURCE_BYTES = 6348
SOURCE_SHA256 = "3140e0948f144f10e669dc9c7324f3461a5e43c66b4cc5cc537f2b3899de5798"
USAGE = (b"Usage: python -I -S -B literal-digits/compare_word_readback.py "
         b"--reference-digits ascii --candidate-words hi-en-singletons-v1\n"
         b"Supply two UTF-8 LF-terminated lines: reference glyph token, complete candidate word sequence.\n"
         b"All valid reports require review (exit 11); nested token comparison is not a sentence verdict.\n")


class SourceIntegrity(RuntimeError):
    """Fixed local dependency error, never a readback verdict."""


def _identity(s):
    return (s.st_dev, s.st_ino, s.st_mode, s.st_nlink, s.st_size,
            s.st_mtime_ns, s.st_ctime_ns)


def _load_comparator():
    """Execute only exact captured reviewed sibling bytes in a trusted checkout."""
    try:
        fd = os.open(Path(__file__).with_name("compare_tokens.py"),
                     os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        try:
            before = os.fstat(fd)
            if (not stat.S_ISREG(before.st_mode) or before.st_nlink != 1
                    or before.st_size != SOURCE_BYTES):
                raise SourceIntegrity("source_integrity")
            raw = bytearray()
            while len(raw) <= SOURCE_BYTES:
                part = os.read(fd, SOURCE_BYTES + 1 - len(raw))
                if not part:
                    break
                raw.extend(part)
            after = os.fstat(fd)
        finally:
            os.close(fd)
        source = bytes(raw)
        if (_identity(before) != _identity(after) or len(source) != SOURCE_BYTES
                or hashlib.sha256(source).hexdigest() != SOURCE_SHA256):
            raise SourceIntegrity("source_integrity")
        module = types.ModuleType("_pinned_word_readback_compare")
        exec(compile(source, "<pinned-literal-digit-review>", "exec"), module.__dict__)
        compare = module.compare_indic_decimal_v2
        if type(compare) is not types.FunctionType:
            raise SourceIntegrity("source_integrity")
        return compare
    except (OSError, AttributeError, SyntaxError):
        raise SourceIntegrity("source_integrity") from None


def _capture(reference, candidate, reference_digits, candidate_words):
    if any(type(x) is not str for x in (reference, candidate, reference_digits, candidate_words)):
        raise TypeError("Expected four ordinary string arguments.")
    if reference_digits not in REFERENCE_ALPHABETS or candidate_words != WORD_DECLARATION:
        raise ValueError("invalid_arguments")
    if len(reference) + len(candidate) + 2 > MAX_INPUT_BYTES:
        raise ValueError("input_limit")
    if any(c in value for value in (reference, candidate) for c in ("\r", "\n")):
        raise ValueError("expected_two_lf_lines")
    try:
        n = len(reference.encode("utf-8")) + len(candidate.encode("utf-8")) + 2
    except UnicodeEncodeError:
        raise ValueError("invalid_utf8") from None
    if n > MAX_INPUT_BYTES:
        raise ValueError("input_limit")


def compare_word_readback(reference, candidate, reference_digits, candidate_words):
    """Derive only exact singleton words; every report requires context review."""
    _capture(reference, candidate, reference_digits, candidate_words)
    report = dict(schema="cue-lab-singleton-word-readback-review/1",
                  scope="manually-selected-written-digit-sequence-only",
                  context_not_evaluated=True, review_required=True,
                  declared_reference_digits=reference_digits,
                  declared_candidate_words=candidate_words,
                  derivation_status="abstain", reason="empty-candidate",
                  derived_digit_alphabet=None, derived_positions=None, token_comparison=None)
    if not candidate:
        return report
    if candidate.startswith(" ") or candidate.endswith(" ") or "  " in candidate:
        report["reason"] = "invalid-spacing"
        return report
    tokens = candidate.split(" ")
    if len(tokens) > MAX_POSITIONS:
        report["reason"] = "over-width"
        return report
    if any(word not in WORDS for word in tokens):
        report["reason"] = "unsupported-word"
        return report
    # Positional sequence, never a number or a language guess. Do not retain or
    # expose derived/reference values, even when original token equality accepts.
    derived = "".join(WORDS[word] for word in tokens)
    nested = _load_comparator()(reference, derived, reference_digits, "ascii")
    report.update(derivation_status="derived", reason="exact-singletons-derived",
                  derived_digit_alphabet="ascii", derived_positions=len(tokens),
                  token_comparison=nested)
    return report


def _emit(fd, data):
    # With a missing stdout at interpreter startup, fd 1 may since have been
    # reused. Never write a report to such a descriptor.
    if (fd == 1 and sys.stdout is None) or (fd == 2 and sys.stderr is None):
        return False
    try:
        return os.write(fd, data) == len(data)
    except OSError:
        return False


def _error(code, status):
    _emit(2, code.encode("ascii") + b"\n")
    return status


def main(args):
    if args == ["--help"]:
        return 0 if _emit(1, USAGE) else _error("output_io", 3)
    if len(args) != 4:
        return _error("invalid_arguments", 2)
    a, x, b, y = args
    if {a, b} != {"--reference-digits", "--candidate-words"}:
        return _error("invalid_arguments", 2)
    ref, words = (x, y) if a == "--reference-digits" else (y, x)
    if ref not in REFERENCE_ALPHABETS or words != WORD_DECLARATION:
        return _error("invalid_arguments", 2)
    if os.isatty(0):
        return _error("stdin_tty", 2)
    raw = bytearray()
    try:
        while len(raw) <= MAX_INPUT_BYTES:
            part = os.read(0, MAX_INPUT_BYTES + 1 - len(raw))
            if not part:
                break
            raw.extend(part)
    except OSError:
        return _error("input_io", 3)
    if len(raw) > MAX_INPUT_BYTES:
        return _error("input_limit", 2)
    if raw.count(b"\n") != 2 or not raw.endswith(b"\n") or b"\r" in raw:
        return _error("expected_two_lf_lines", 2)
    try:
        reference, candidate, _ = raw.decode("utf-8", errors="strict").split("\n")
    except UnicodeDecodeError:
        return _error("invalid_utf8", 2)
    try:
        report = compare_word_readback(reference, candidate, ref, words)
    except SourceIntegrity:
        return _error("source_integrity", 3)
    output = (json.dumps(report, ensure_ascii=True, allow_nan=False, separators=(",", ":")) + "\n").encode("ascii")
    if not _emit(1, output):
        return _error("output_io", 3)
    return 11


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
