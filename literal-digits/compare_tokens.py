"""Compare two explicitly selected, written digit tokens; never parse a number."""
from __future__ import annotations

import json
import os
import re
import sys

# Fixed ordered alphabets, not Unicode-wide decimal recognition or transliteration.
ALPHABETS = {"ascii": "0123456789", "devanagari": "०१२३४५६७८९"}
# Opt-in fixed profile only. Ten positional decimal sets reviewed against
# Unicode 17.0 DerivedNumericType and CLDR 49 native numbering systems.
# No dynamic Unicode character class, default locale, or alias resolution.
PROFILE = "indic-decimal-v2"
INDIC_DECIMAL_V2 = {
    **ALPHABETS,
    "bengali": "০১২৩৪৫৬৭৮৯",       # U+09E6..U+09EF
    "gurmukhi": "੦੧੨੩੪੫੬੭੮੯",      # U+0A66..U+0A6F
    "gujarati": "૦૧૨૩૪૫૬૭૮૯",      # U+0AE6..U+0AEF
    "odia": "୦୧୨୩୪୫୬୭୮୯",          # U+0B66..U+0B6F (UCD name: Oriya)
    "tamil": "௦௧௨௩௪௫௬௭௮௯",         # U+0BE6..U+0BEF (not traditional numerals)
    "telugu": "౦౧౨౩౪౫౬౭౮౯",        # U+0C66..U+0C6F
    "kannada": "೦೧೨೩೪೫೬೭೮೯",       # U+0CE6..U+0CEF
    "malayalam": "൦൧൨൩൪൫൬൭൮൯",     # U+0D66..U+0D6F
}
MAX_DIGITS = 32
MAX_INPUT_BYTES = 1024
USAGE = (b"Usage: python -I -S -B literal-digits/compare_tokens.py "
         b"--reference-digits ascii --candidate-digits devanagari\n"
         b"Each flag may name ascii or devanagari. Supply exactly two UTF-8 lines "
         b"on finite stdin: reference token, then candidate token, each ending in LF.\n")
PROFILE_USAGE = (b"Usage: python -I -S -B literal-digits/compare_tokens.py "
                 b"--profile indic-decimal-v2 --reference-digits ascii --candidate-digits tamil\n"
                 b"Each declaration names one of ascii, devanagari, bengali, gurmukhi, "
                 b"gujarati, odia, tamil, telugu, kannada, malayalam.\n"
                 b"Supply exactly two UTF-8 lines on finite stdin: reference token, "
                 b"then candidate token, each ending in LF.\n")


def _declarations(args):
    if len(args) != 4:
        return None
    a, x, b, y = args
    if {a, b} != {"--reference-digits", "--candidate-digits"}:
        return None
    if not all(re.fullmatch(r"[a-z][a-z0-9-]{0,31}", s, re.ASCII) for s in (x, y)):
        return None
    return (x, y) if a == "--reference-digits" else (y, x)


def _read_side(text, declaration, alphabets):
    alphabet = alphabets.get(declaration)
    if alphabet is None:
        return "unsupported-declaration", None
    if not text:
        return "empty-token", None
    if len(text) > MAX_DIGITS:
        return "over-width", None
    positions = tuple(alphabet.find(c) for c in text)
    if -1 in positions:
        return "outside-declared-alphabet", None
    return "resolved", positions


def _compare(reference, candidate, reference_digits, candidate_digits, alphabets):
    left, x = _read_side(reference, reference_digits, alphabets)
    right, y = _read_side(candidate, candidate_digits, alphabets)
    if x is None or y is None:
        state, reason = "abstain", "unresolved-token"
    elif len(x) != len(y):
        state, reason = "reject", "different-length"
    elif x != y:
        state, reason = "reject", "different-digits"
    else:
        state, reason = "accept", "same-digit-sequence"
    return {"schema": "cue-lab-literal-digit-review/1", "state": state,
            "reason": reason, "reference_status": left, "candidate_status": right}


def compare(reference, candidate, reference_digits, candidate_digits):
    """Original v1 comparison: caller-selected tokens and two declared alphabets."""
    return _compare(reference, candidate, reference_digits, candidate_digits, ALPHABETS)


def compare_indic_decimal_v2(reference, candidate, reference_digits, candidate_digits):
    """Explicit v2 profile: four ordinary str arguments and ten declared alphabets."""
    if any(type(value) is not str for value in (reference, candidate, reference_digits, candidate_digits)):
        raise TypeError("Expected four ordinary string arguments.")
    report = _compare(reference, candidate, reference_digits, candidate_digits, INDIC_DECIMAL_V2)
    report["schema"] = "cue-lab-literal-digit-review/2"
    report["profile"] = PROFILE
    # Return only known fixed declaration names, not arbitrary supplied text.
    report["declared_reference_digits"] = reference_digits if reference_digits in INDIC_DECIMAL_V2 else None
    report["declared_candidate_digits"] = candidate_digits if candidate_digits in INDIC_DECIMAL_V2 else None
    return report


def _emit(fd, data):
    try:
        return os.write(fd, data) == len(data)
    except OSError:
        return False


def _error(code, status):
    _emit(2, code + b"\n")
    return status


def main(args):
    if args == ["--help"]:
        return 0 if _emit(1, USAGE) else _error(b"output_io", 3)
    profile_v2 = tuple(args[:2]) == ("--profile", PROFILE)
    if profile_v2:
        args = args[2:]
        if args == ["--help"]:
            return 0 if _emit(1, PROFILE_USAGE) else _error(b"output_io", 3)
    declared = _declarations(args)
    if declared is None:
        return _error(b"invalid_arguments", 2)
    if os.isatty(0):
        return _error(b"stdin_tty", 2)
    raw = bytearray()
    try:
        while len(raw) <= MAX_INPUT_BYTES:
            part = os.read(0, MAX_INPUT_BYTES + 1 - len(raw))
            if not part:
                break
            raw.extend(part)
    except OSError:
        return _error(b"input_io", 3)
    if len(raw) > MAX_INPUT_BYTES:
        return _error(b"input_limit", 2)
    if raw.count(b"\n") != 2 or not raw.endswith(b"\n") or b"\r" in raw:
        return _error(b"expected_two_lf_lines", 2)
    try:
        reference, candidate, _ = raw.decode("utf-8", errors="strict").split("\n")
    except UnicodeDecodeError:
        return _error(b"invalid_utf8", 2)
    comparer = compare_indic_decimal_v2 if profile_v2 else compare
    report = comparer(reference, candidate, *declared)
    output = (json.dumps(report, separators=(",", ":")) + "\n").encode("ascii")
    if not _emit(1, output):
        return _error(b"output_io", 3)
    return {"accept": 0, "reject": 10, "abstain": 11}[report["state"]]


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
