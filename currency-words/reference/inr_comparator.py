"""Typed INR written-field equality within an intentionally narrow policy.

Pure standard-library code, no network, I/O, model calls or transaction behavior.
See POLICY.md. No general semantic entailment.
"""
from __future__ import annotations
import re
import unicodedata

SCHEMA = "ivb-inr-written-field-comparison/1"
MAX_CODEPOINTS = 160
MAX_INTEGER_DIGITS = 9
MAX_MINOR_UNITS = 99999999999
CONTEXTS = (
    ("ticket", "The ticket price is ", "."),
    ("deposit", "The deposit amount is ", "."),
    ("booking", "The booking fee is ", "."),
)
ASCII = "0123456789"
DEVA = "०१२३४५६७८९"
DEVA_MAP = str.maketrans(DEVA, ASCII)
S = r"[ \u00A0\u202F]"
# Numeric captures first isolate exact notation. All use ASCII after explicit digit map.
N = r"([0-9.,]+)"
R = rf"Indian{S}rupees?"
P = r"([0-9.,]+)"
AMOUNT_FORMS = (
    ("symbol_prefix", re.compile(rf"₹{S}?{N}"), False),
    ("code_prefix", re.compile(rf"INR{S}{N}"), False),
    ("code_suffix", re.compile(rf"{N}{S}INR"), False),
    ("named_rupee", re.compile(rf"{N}{S}{R}"), False),
    ("named_components", re.compile(rf"{N}{S}{R}{S}and{S}{P}{S}(?:paisa|paise)"), True),
)
PLAIN = re.compile(r"0|[1-9][0-9]{0,8}")
WESTERN = re.compile(r"[1-9][0-9]{0,2}(?:,[0-9]{3})+")
INDIAN = re.compile(r"[1-9][0-9]?(?:,[0-9]{2})*,[0-9]{3}")
FRACTION = re.compile(r"[0-9]{1,2}")


def _unsupported(reason, context=None, script=None, notation=None):
    return {
        "supported": False, "reason": reason, "context": context,
        "digit_script": script, "notation": notation, "grouping": None,
        "minor_units": None,
    }


def _integer(s):
    """Return (value, grouping, reason), never remove commas before validating syntax."""
    if PLAIN.fullmatch(s):
        return int(s), "plain", None
    # Digit-count cap before integer conversion, but after exact grouping match for success.
    w = bool(WESTERN.fullmatch(s))
    i = bool(INDIAN.fullmatch(s))
    if not (w or i):
        # Distinguish an ungrouped otherwise-valid overlong integer from other syntax.
        if re.fullmatch(r"[1-9][0-9]+", s) and len(s) > MAX_INTEGER_DIGITS:
            return None, None, "integer_digit_cap"
        return None, None, "integer_syntax"
    digits = s.replace(",", "")
    if len(digits) > MAX_INTEGER_DIGITS:
        return None, None, "integer_digit_cap"
    return int(digits), ("indian_western" if i and w else "indian" if i else "western"), None


def parse_field(value):
    """Parse only the exact policy-supported contexts and INR amount forms."""
    if type(value) is not str:
        return _unsupported("non_string")
    if len(value) > MAX_CODEPOINTS:
        return _unsupported("length_cap")
    if any(unicodedata.category(ch).startswith("C") for ch in value):
        return _unsupported("disallowed_codepoint")

    context = amount = None
    for ctx, prefix, suffix in CONTEXTS:
        if value.startswith(prefix) and value.endswith(suffix):
            context = ctx
            amount = value[len(prefix):-len(suffix)]
            break
    if context is None:
        return _unsupported("context_syntax")
    if not amount:
        return _unsupported("empty_amount", context)

    has_ascii = any(ch in ASCII for ch in amount)
    has_deva = any(ch in DEVA for ch in amount)
    if any(unicodedata.category(ch).startswith("N") and ch not in ASCII and ch not in DEVA for ch in amount):
        return _unsupported("unsupported_numeric_script", context)
    if has_ascii and has_deva:
        return _unsupported("mixed_digit_scripts", context)
    if not (has_ascii or has_deva):
        return _unsupported("no_supported_digits", context)
    script = "devanagari" if has_deva else "ascii"
    # All accepted digits on this side use the same script. No other normalization.
    a = amount.translate(DEVA_MAP) if has_deva else amount

    for notation, pattern, components in AMOUNT_FORMS:
        match = pattern.fullmatch(a)
        if not match:
            continue
        whole_text = match.group(1)
        if components:
            # Integral rupees + explicit 1–2 digit component only.
            if "." in whole_text:
                return _unsupported("fraction_with_paise_component", context, script, notation)
            paise_text = match.group(2)
            if not FRACTION.fullmatch(paise_text):
                return _unsupported("paise_component_syntax", context, script, notation)
            minor = int(paise_text)
        else:
            integer_and_fraction = whole_text.split(".")
            if len(integer_and_fraction) == 1:
                minor = 0
            elif len(integer_and_fraction) == 2 and FRACTION.fullmatch(integer_and_fraction[1]):
                minor = int(integer_and_fraction[1].ljust(2, "0"))
                whole_text = integer_and_fraction[0]
            else:
                return _unsupported("decimal_syntax", context, script, notation)
        whole, grouping, reason = _integer(whole_text)
        if reason is not None:
            return _unsupported(reason, context, script, notation)
        minor_units = whole * 100 + minor
        # Integer-only computation; cap is invariant of grammar.
        if not 0 <= minor_units <= MAX_MINOR_UNITS:
            return _unsupported("minor_unit_cap", context, script, notation)
        return {
            "supported": True, "reason": "parsed_exact_inr",
            "context": context, "digit_script": script, "notation": notation,
            "grouping": grouping, "minor_units": minor_units,
        }

    return _unsupported("amount_notation_syntax", context, script)


def compare(reference, candidate):
    """Exact supported-field equality, conservative abstention otherwise."""
    left = parse_field(reference)
    right = parse_field(candidate)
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
    return {"schema": SCHEMA, "decision": decision, "reason": reason,
            "reference": left, "candidate": right}
