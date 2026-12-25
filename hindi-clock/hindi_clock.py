"""Exact machine-labelled Hindi written schedule fields only."""
from __future__ import annotations

SCHEMA = "ivb-hindi-machine-clock-comparison/1"
MAX_CODEPOINTS = 160
CONTEXTS = (
    ("workshop", "कार्यशाला का आरंभ समय"),
    ("exhibition", "प्रदर्शनी का प्रवेश समय"),
    ("reading", "पठन सत्र का आरंभ समय"),
)
MODES = ("h23", "h12")
MERIDIEMS = {"am": "am", "AM": "am", "pm": "pm", "PM": "pm"}


def _unsupported(reason, context=None, mode=None, digit_script=None):
    return {"supported": False, "reason": reason, "context": context,
            "mode": mode, "digit_script": digit_script,
            "minute_of_day": None, "canonical_ascii_hhmm": None,
            "hour_component": None, "minute_component": None, "meridiem": None}


def _digits(hour_text, minute_text):
    """Consume exactly the two allowlisted decimal sets; no Unicode normalization."""
    digits = []
    scripts = set()
    for c in hour_text + minute_text:
        n = ord(c)
        if 0x30 <= n <= 0x39:
            scripts.add("ascii")
            digits.append(n - 0x30)
        elif 0x0966 <= n <= 0x096F:
            scripts.add("devanagari")
            digits.append(n - 0x0966)
        else:
            return None, None, None, "unsupported_digit_set"
    if len(scripts) != 1:
        return None, None, None, "mixed_digit_scripts"
    split = len(hour_text)
    h = 0
    for k in digits[:split]:
        h = 10 * h + k
    m = 0
    for k in digits[split:]:
        m = 10 * m + k
    return h, m, next(iter(scripts)), None


def parse_field(value):
    """Parse only exact stipulated Hindi labels with literal machine mode tags."""
    if type(value) is not str:
        return _unsupported("non_string")
    if len(value) > MAX_CODEPOINTS:
        return _unsupported("length_cap")
    context = body = None
    for name, label in CONTEXTS:
        prefix = label + " "
        if value.startswith(prefix) and value.endswith("।"):
            context, body = name, value[len(prefix):-1]
            break
    if context is None:
        return _unsupported("context_syntax")
    mode = token = None
    for candidate_mode in MODES:
        marker = "[" + candidate_mode + "]: "
        if body.startswith(marker):
            mode, token = candidate_mode, body[len(marker):]
            break
    if mode is None:
        return _unsupported("mode_syntax", context)
    meridiem = None
    if mode == "h12":
        parts = token.split(" ")
        if len(parts) != 2 or parts[1] not in MERIDIEMS:
            return _unsupported("meridiem_syntax", context, mode)
        token, mer_text = parts
        meridiem = MERIDIEMS[mer_text]
    # For h23 a suffix or prefix would fail the exact token/width/digit grammar.
    parts = token.split(":")
    if len(parts) != 2:
        return _unsupported("clock_shape", context, mode)
    h_text, m_text = parts
    allowed_hour_width = (2,) if mode == "h23" else (1, 2)
    if len(h_text) not in allowed_hour_width or len(m_text) != 2:
        return _unsupported("clock_shape", context, mode)
    hour, minute, script, error = _digits(h_text, m_text)
    if error is not None:
        return _unsupported(error, context, mode)
    if minute > 59 or (mode == "h23" and not 0 <= hour <= 23) or (mode == "h12" and not 1 <= hour <= 12):
        return _unsupported("clock_out_of_range", context, mode, script)
    canonical_hour = hour if mode == "h23" else (hour % 12) + (12 if meridiem == "pm" else 0)
    exact = 60 * canonical_hour + minute
    # Defensive integer invariant of the declared clock cycles.
    if not 0 <= exact <= 1439:
        return _unsupported("clock_out_of_range", context, mode, script)
    return {"supported": True, "reason": "parsed_exact_machine_clock",
            "context": context, "mode": mode, "digit_script": script,
            "minute_of_day": exact,
            "canonical_ascii_hhmm": f"{canonical_hour:02d}:{minute:02d}",
            "hour_component": hour, "minute_component": minute, "meridiem": meridiem}


def compare(reference, candidate, *, stipulated_minute):
    """Compare two exact written fields; no fallback/default or partial comparison."""
    left = parse_field(reference)
    right = parse_field(candidate)
    valid_stipulation = type(stipulated_minute) is int and 0 <= stipulated_minute <= 1439
    exact = stipulated_minute if valid_stipulation else None
    if not left["supported"]:
        decision, reason = "ABSTAIN", "reference_unsupported"
    elif not valid_stipulation:
        decision, reason = "ABSTAIN", "invalid_stipulated_minute"
    elif left["minute_of_day"] != exact:
        decision, reason = "ABSTAIN", "reference_stipulation_mismatch"
    elif not right["supported"]:
        decision, reason = "ABSTAIN", "candidate_unsupported"
    elif left["context"] != right["context"]:
        decision, reason = "ABSTAIN", "context_mismatch"
    elif left["minute_of_day"] == right["minute_of_day"]:
        decision, reason = "ACCEPT", "equal_minute_of_day"
    else:
        decision, reason = "REJECT", "different_minute_of_day"
    return {"schema": SCHEMA, "decision": decision, "reason": reason,
            "stipulated_minute": exact, "reference": left, "candidate": right}
