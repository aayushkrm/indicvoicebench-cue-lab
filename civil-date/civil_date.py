"""Pure finite comparator for exact invented machine-tagged Gregorian date fields."""
from __future__ import annotations

SCHEMA = "cue-lab-civil-date-comparison/1"
MAX_CODEPOINTS = 160
CONTEXTS = (
    ("workshop_enrollment", "Workshop enrollment date"),
    ("archive_release", "Archive release date"),
    ("exhibition_opening", "Exhibition opening date"),
)
ORDERS = ("YMD", "DMY", "MDY")


def _unsupported(reason, context=None, order=None, separator=None, digit_script=None):
    return {
        "supported": False,
        "reason": reason,
        "context": context,
        "order": order,
        "separator": separator,
        "digit_script": digit_script,
        "ymd": None,
        "canonical_ascii_yyyy_mm_dd": None,
    }


def _valid_gregorian(year, month, day):
    """Integer Gregorian date validity, not historical calendar or timestamp conversion."""
    if not 1 <= year <= 9999 or not 1 <= month <= 12:
        return False
    if month == 2:
        leap = year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
        last_day = 29 if leap else 28
    elif month in (4, 6, 9, 11):
        last_day = 30
    else:
        last_day = 31
    return 1 <= day <= last_day


def _digits(parts):
    """Decode only the two exact decimal sets, preserving outside-set precedence."""
    scripts = set()
    numbers = []
    for part in parts:
        number = 0
        for c in part:
            n = ord(c)
            if 0x30 <= n <= 0x39:
                scripts.add("ascii")
                digit = n - 0x30
            elif 0x0966 <= n <= 0x096F:
                scripts.add("devanagari")
                digit = n - 0x0966
            else:
                return None, None, "unsupported_digit_set"
            number = number * 10 + digit
        numbers.append(number)
    if len(scripts) != 1:
        return None, None, "mixed_digit_scripts"
    return numbers, next(iter(scripts)), None


def parse_field(value):
    """Parse only the exact stipulated whole-field format; never repair input."""
    if type(value) is not str:
        return _unsupported("non_string")
    if len(value) > MAX_CODEPOINTS:
        return _unsupported("length_cap")

    context = body = None
    for key, label in CONTEXTS:
        prefix = label + " "
        if value.startswith(prefix) and value.endswith("."):
            context, body = key, value[len(prefix):-1]
            break
    if context is None:
        return _unsupported("context_syntax")

    order = token = None
    for proposed in ORDERS:
        marker = "[" + proposed + "]: "
        if body.startswith(marker):
            order, token = proposed, body[len(marker):]
            break
    if order is None:
        return _unsupported("order_syntax", context)

    # Separator recognition is part of the complete shape stage.
    counts = (token.count("-"), token.count("/"))
    if counts == (2, 0):
        separator = "-"
    elif counts == (0, 2):
        separator = "/"
    else:
        return _unsupported("date_shape", context, order)
    parts = token.split(separator)
    required_widths = (4, 2, 2) if order == "YMD" else (2, 2, 4)
    if tuple(len(part) for part in parts) != required_widths:
        return _unsupported("date_shape", context, order)

    numbers, digit_script, error = _digits(parts)
    if error is not None:
        return _unsupported(error, context, order, separator)
    if order == "YMD":
        year, month, day = numbers
    elif order == "DMY":
        day, month, year = numbers
    else:
        month, day, year = numbers

    if not _valid_gregorian(year, month, day):
        return _unsupported("invalid_gregorian_date", context, order, separator, digit_script)

    return {
        "supported": True,
        "reason": "parsed_exact_civil_date",
        "context": context,
        "order": order,
        "separator": separator,
        "digit_script": digit_script,
        "ymd": [year, month, day],
        "canonical_ascii_yyyy_mm_dd": f"{year:04d}-{month:02d}-{day:02d}",
    }


def _stipulation(value):
    """Snapshot only an exact JSON-style list of three exact integers."""
    if type(value) is not list:
        return None
    if len(value) != 3:
        return None
    triple = list(value)
    if len(triple) != 3 or any(type(n) is not int for n in triple):
        return None
    if not _valid_gregorian(*triple):
        return None
    return triple


def compare(reference, candidate, *, stipulated_date):
    """Compare supported dates only after the independent reference guard passes."""
    left = parse_field(reference)
    right = parse_field(candidate)
    exact = _stipulation(stipulated_date)
    if not left["supported"]:
        decision, reason = "ABSTAIN", "reference_unsupported"
    elif exact is None:
        decision, reason = "ABSTAIN", "invalid_stipulated_date"
    elif left["ymd"] != exact:
        decision, reason = "ABSTAIN", "reference_stipulation_mismatch"
    elif not right["supported"]:
        decision, reason = "ABSTAIN", "candidate_unsupported"
    elif left["context"] != right["context"]:
        decision, reason = "ABSTAIN", "context_mismatch"
    elif left["ymd"] == right["ymd"]:
        decision, reason = "ACCEPT", "equal_civil_date"
    else:
        decision, reason = "REJECT", "different_civil_date"
    return {
        "schema": SCHEMA,
        "decision": decision,
        "reason": reason,
        "stipulated_date": exact,
        "reference": left,
        "candidate": right,
    }
