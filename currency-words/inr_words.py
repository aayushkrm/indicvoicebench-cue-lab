"""Exact typed INR number words under a narrow written policy; not speech scoring."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import stat
import types

SCHEMA = "ivb-inr-word-field-comparison/1"
MAX_CODEPOINTS = 160
MAX_MINOR_UNITS = 99_999_999_999
NUMERIC_SOURCE_SHA256 = "270385a1a870a0bc56d2018a4baee4fe14e8633bf8a38c852ba4c42a9884b733"
CONTEXTS = (
    ("ticket", "The ticket price is "),
    ("deposit", "The deposit amount is "),
    ("booking", "The booking fee is "),
)
MODES = ("words", "numeric_reference_to_words")
UNITS = {word: i for i, word in enumerate(
    "one two three four five six seven eight nine".split(), 1)}
TEENS = {word: i for i, word in enumerate(
    "ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split(), 10)}
TENS = {word: i * 10 for i, word in enumerate(
    "twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}
SCALES = {"crore": 10_000_000, "lakh": 100_000, "thousand": 1000, "units": 1}
SCALE_TOKENS = {"crore": "crore", "crores": "crore",
                "lakh": "lakh", "lakhs": "lakh", "thousand": "thousand"}
SCALE_ORDER = {"crore": 0, "lakh": 1, "thousand": 2}


def _unsupported(reason, context=None, notation=None):
    return {"source": "words", "supported": False, "reason": reason,
            "context": context, "notation": notation, "minor_units": None,
            "whole_rupees": None, "paise": None, "group_coefficients": None}


def _d(tokens):
    """A strictly positive under-100 component, or None; consume all tokens."""
    if len(tokens) == 1:
        token = tokens[0]
        if token in UNITS:
            return UNITS[token]
        if token in TEENS:
            return TEENS[token]
        if token in TENS:
            return TENS[token]
        pair = token.split("-")
        if len(pair) == 2 and pair[0] in TENS and pair[1] in UNITS:
            return TENS[pair[0]] + UNITS[pair[1]]
    elif len(tokens) == 2 and tokens[0] in TENS and tokens[1] in UNITS:
        return TENS[tokens[0]] + UNITS[tokens[1]]
    return None


def _g(tokens):
    if len(tokens) >= 2 and tokens[0] in UNITS and tokens[1] == "hundred":
        h = 100 * UNITS[tokens[0]]
        tail = tokens[2:]
        if not tail:
            return h
        if tail[0] == "and":
            tail = tail[1:]
        d = _d(tail)
        return None if d is None else h + d
    return _d(tokens)


def _whole(tokens):
    """Fixed scale sequence; no recursion, carries or partially parsed return."""
    groups = dict.fromkeys(SCALES, 0)
    if tokens == ["zero"]:
        return 0, groups
    start, previous = 0, -1
    for i, token in enumerate(tokens):
        if token not in SCALE_TOKENS:
            continue
        scale = SCALE_TOKENS[token]
        order = SCALE_ORDER[scale]
        coefficient = _d(tokens[start:i])
        if order <= previous or coefficient is None:
            return None
        if token in ("crores", "lakhs") and (coefficient < 2 or i != len(tokens) - 1):
            return None
        groups[scale] = coefficient
        start, previous = i + 1, order
    remaining = tokens[start:]
    if remaining:
        if remaining[0] == "and":
            d = _d(remaining[1:]) if previous >= 0 else None
        else:
            d = _g(remaining)
        if d is None:
            return None
        groups["units"] = d
    elif previous < 0:
        return None
    return sum(groups[k] * multiplier for k, multiplier in SCALES.items()), groups


def parse_words(value):
    """An exact fixed-context word field, not a general linguistic normalizer."""
    if type(value) is not str:
        return _unsupported("non_string")
    if len(value) > MAX_CODEPOINTS:
        return _unsupported("length_cap")
    if any(not 0x20 <= ord(ch) <= 0x7E for ch in value):
        return _unsupported("disallowed_codepoint")
    if any("0" <= ch <= "9" for ch in value):
        return _unsupported("digit_surface")
    context = amount = None
    for name, prefix in CONTEXTS:
        if value.startswith(prefix) and value.endswith("."):
            context, amount = name, value[len(prefix):-1]
            break
    if context is None:
        return _unsupported("context_syntax")
    # An exact, single named currency marker partitions the whole cardinal.
    # Whitespace, punctuation and malformed tokens are never repaired.
    halves = amount.split(" Indian ")
    if len(halves) != 2 or not halves[0] or not halves[1]:
        return _unsupported("amount_notation_syntax", context)
    cardinal, currency_tail = halves
    components = currency_tail.split(" and ", 1)
    whole_unit = components[0]
    if whole_unit not in ("rupee", "rupees"):
        return _unsupported("amount_notation_syntax", context)
    notation = "named_words_components" if len(components) == 2 else "named_words_rupee"
    parsed = _whole(cardinal.split(" "))
    if parsed is None:
        return _unsupported("whole_cardinal_syntax", context, notation)
    whole, groups = parsed
    if whole_unit != ("rupee" if whole == 1 else "rupees"):
        return _unsupported("whole_unit_agreement", context, notation)

    minor = 0
    if len(components) == 2:
        minor_cardinal, sep, minor_unit = components[1].rpartition(" ")
        if not sep or not minor_cardinal or minor_unit not in ("paisa", "paise"):
            return _unsupported("amount_notation_syntax", context, notation)
        minor = 0 if minor_cardinal == "zero" else _d(minor_cardinal.split(" "))
        if minor is None:
            return _unsupported("minor_cardinal_syntax", context, notation)
        if minor_unit != ("paisa" if minor == 1 else "paise"):
            return _unsupported("minor_unit_agreement", context, notation)
    exact = 100 * whole + minor
    if not 0 <= exact <= MAX_MINOR_UNITS:
        return _unsupported("minor_unit_cap", context, notation)
    return {"source": "words", "supported": True, "reason": "parsed_exact_inr_words",
            "context": context, "notation": notation, "minor_units": exact,
            "whole_rupees": whole, "paise": minor, "group_coefficients": groups}


def _read_pinned_numeric():
    """Read and hash exactly the bundled, fixed-path reference parser before executing."""
    parent = Path(__file__).resolve().parent / "reference"
    # Avoid following a replaced reference directory or terminal symlink, and
    # never wait on a substituted pipe. Verified bytes, not a later path import,
    # are compiled. POSIX trusted local source/OS, not a general sandbox.
    d_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    f_flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    directory = os.open(parent, d_flags)
    try:
        fd = os.open("inr_comparator.py", f_flags, dir_fd=directory)
        try:
            before = os.fstat(fd)
            if not stat.S_ISREG(before.st_mode) or not 0 < before.st_size <= 32_768:
                raise ValueError("numeric_reference_integrity")
            with os.fdopen(fd, "rb", closefd=False) as fh:
                data = fh.read(32_769)
            after = os.fstat(fd)
            if (len(data) != before.st_size or before.st_size != after.st_size
                    or before.st_mtime_ns != after.st_mtime_ns
                    or hashlib.sha256(data).hexdigest() != NUMERIC_SOURCE_SHA256):
                raise ValueError("numeric_reference_integrity")
        finally:
            os.close(fd)
    finally:
        os.close(directory)
    module = types.ModuleType("_exact_pinned_numeric_reference")
    exec(compile(data, "<pinned_numeric_reference>", "exec"), module.__dict__)
    return module.parse_field


# Only exact fixed source is loaded, never a candidate-supplied path or text.
_numeric_parse_field = None


def _parse_numeric_reference(value):
    global _numeric_parse_field
    if _numeric_parse_field is None:
        _numeric_parse_field = _read_pinned_numeric()
    # Preserve every field and value from the unchanged old parser.
    return {"source": "pinned_numeric_reference", **_numeric_parse_field(value)}


def compare(reference, candidate, *, mode):
    """The mode is mandatory; no automatic cross-mode retry or partial comparison."""
    if type(mode) is not str or mode not in MODES:
        raise ValueError("unsupported_comparison_mode")
    left = parse_words(reference) if mode == "words" else _parse_numeric_reference(reference)
    right = parse_words(candidate)
    if not left["supported"] or not right["supported"]:
        decision = "ABSTAIN"
        reason = ("both_unsupported" if not left["supported"] and not right["supported"]
                  else "reference_unsupported" if not left["supported"]
                  else "candidate_unsupported")
    elif left["context"] != right["context"]:
        decision, reason = "ABSTAIN", "context_mismatch"
    elif left["minor_units"] == right["minor_units"]:
        decision, reason = "ACCEPT", "equal_minor_units"
    else:
        decision, reason = "REJECT", "different_minor_units"
    return {"schema": SCHEMA, "mode": mode, "decision": decision, "reason": reason,
            "reference": left, "candidate": right}
