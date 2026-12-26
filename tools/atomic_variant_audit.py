"""Optional retrospective audit of complete tag/body variants in fixed written controls."""
from collections import Counter
from contextlib import ExitStack
from datetime import date
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import types


ROOT = Path(__file__).absolute().parent.parent
SOURCE_BASE = "ebc9a109cfc05d95c61dd53068667eba15b9fe2e"
STATES = ("ACCEPT", "REJECT", "ABSTAIN")
ASCII = "0123456789"
DEVA = "०१२३४५६७८९"
MAX_FILE = 256 * 1024
PINS = {
    "civil-date/reviewer-controls.json": "1086f56f00798e4432fc99979af5423764220416ce72f477df149f95d0d0b711",
    "civil-date/civil_date.py": "27a8ba42eb58053b72b23d553f8bf9b6da72757d60a655a8ea4a24ea25a90336",
    "hindi-clock/reviewer-controls.json": "62cc4e42baeab444deb6bfb5c7a0b25c599641cdc675029d7cdd8b1a0ce0cb28",
    "hindi-clock/hindi_clock.py": "6a9929b113dd454665782cb62dcbf7a60e878f572aeec04c991c1752fbe2fd10",
}


class AuditFailure(Exception):
    """Fixed outward diagnostic; never expose input or source details."""


def _require(condition):
    if not condition:
        raise AuditFailure()


def _signature(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_nlink,
            info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _pinned_bytes(name):
    """Read only fixed reviewed source paths; no-follow in-checkout components."""
    _require(name in PINS)
    dflags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    fflags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
    with ExitStack() as stack:
        directory = os.open(ROOT, dflags)
        stack.callback(os.close, directory)
        parts = name.split("/")
        for component in parts[:-1]:
            child = os.open(component, dflags, dir_fd=directory)
            stack.callback(os.close, child)
            directory = child
        before = os.stat(parts[-1], dir_fd=directory, follow_symlinks=False)
        _require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1
                 and 0 < before.st_size <= MAX_FILE)
        fd = os.open(parts[-1], fflags, dir_fd=directory)
        with os.fdopen(fd, "rb") as stream:
            _require(_signature(os.fstat(stream.fileno())) == _signature(before))
            data = stream.read(MAX_FILE + 1)
            terminal = os.stat(parts[-1], dir_fd=directory, follow_symlinks=False)
            _require(len(data) == before.st_size
                     and _signature(os.fstat(stream.fileno())) == _signature(before)
                     and _signature(terminal) == _signature(before)
                     and hashlib.sha256(data).hexdigest() == PINS[name])
        return data


def _comparator(name, sources):
    module = types.ModuleType("_cue_lab_atomic_variant_comparator")
    module.__file__ = str(ROOT / name)
    exec(compile(sources[name], "<pinned_written_comparator>", "exec"), module.__dict__)
    _require(type(module.compare) is types.FunctionType)
    return module.compare


def _split_field(value, kind):
    """Preserve the exact prefix and complete body including final punctuation."""
    tags = "YMD|DMY|MDY" if kind == "civil-date" else "h23|h12"
    matching = re.fullmatch(r"((.+?) \[(" + tags + r")\]: )(.+)", value)
    _require(matching is not None)
    prefix, context, tag, body = matching.groups()
    _require(prefix + body == value)
    return prefix, context, tag, body


def _ascii_for_oracle(body):
    """Decode only exact uniform ASCII or Devanagari digits in the oracle."""
    ascii_digits = any(c in ASCII for c in body)
    deva_digits = any(c in DEVA for c in body)
    if ascii_digits == deva_digits:
        return None
    return body.translate(str.maketrans(DEVA, ASCII)) if deva_digits else body


def _date_oracle(tag, body, stipulated):
    # Independent calendar validity via the standard library, not the comparator.
    _require(type(stipulated) is list and len(stipulated) == 3
             and all(type(n) is int for n in stipulated))
    expected = date(*stipulated)
    text = _ascii_for_oracle(body)
    if text is None:
        return "ABSTAIN"
    matching = re.fullmatch(r"([0-9]+)([-/])([0-9]+)\2([0-9]+)\.", text)
    if not matching:
        return "ABSTAIN"
    parts = (matching[1], matching[3], matching[4])
    widths = (4, 2, 2) if tag == "YMD" else (2, 2, 4)
    if tuple(map(len, parts)) != widths:
        return "ABSTAIN"
    ordered = dict(zip(tag, map(int, parts)))
    try:
        actual = date(ordered["Y"], ordered["M"], ordered["D"])
    except ValueError:
        return "ABSTAIN"
    return "ACCEPT" if expected == actual else "REJECT"


def _clock_oracle(tag, body, stipulated):
    # Independently map explicit hours/daypart to a minute of day.
    _require(type(stipulated) is int and 0 <= stipulated <= 1439)
    text = _ascii_for_oracle(body)
    if text is None:
        return "ABSTAIN"
    if tag == "h23":
        matching = re.fullmatch(r"([0-9]{2}):([0-9]{2})।", text)
        if not matching:
            return "ABSTAIN"
        hour, minute = map(int, matching.groups())
        if hour > 23 or minute > 59:
            return "ABSTAIN"
    else:
        matching = re.fullmatch(r"([0-9]{1,2}):([0-9]{2}) (am|AM|pm|PM)।", text)
        if not matching:
            return "ABSTAIN"
        hour, minute = map(int, matching.groups()[:2])
        if not 1 <= hour <= 12 or minute > 59:
            return "ABSTAIN"
        hour = hour % 12 + (12 if matching[3] in ("pm", "PM") else 0)
    return "ACCEPT" if 60 * hour + minute == stipulated else "REJECT"


def _states(counts):
    return {state: counts[state] for state in STATES}


def _cohort(kind, sources):
    is_date = kind == "civil-date"
    module = kind + ("/civil_date.py" if is_date else "/hindi_clock.py")
    field = "stipulated_date" if is_date else "stipulated_minute"
    oracle = _date_oracle if is_date else _clock_oracle
    compare = _comparator(module, sources)
    fixture = json.loads(sources[kind + "/reviewer-controls.json"])
    rows = fixture["rows" if is_date else "controls"]
    original, diagonal, crossed = Counter(), Counter(), Counter()
    inventory = Counter()
    tag_groups = {}
    seen = set()
    for row in rows:
        _require(row["id"] not in seen)
        seen.add(row["id"])
        item = row["input"] if is_date else row
        reference, candidate, stipulated = item["reference"], item["candidate"], item[field]
        kwargs = {field: stipulated}
        # Always replay the original comparator, without supplying its expected label.
        label = row["expected"]["decision"] if is_date else row["expected"]
        actual = compare(reference, candidate, **kwargs)["decision"]
        _require(actual in STATES and actual == label)
        original[actual] += 1
        if actual != "ACCEPT":
            continue

        left, lc, lt, lb = _split_field(reference, kind)
        right, rc, rt, rb = _split_field(candidate, kind)
        _require(lc == rc and oracle(lt, lb, stipulated) == oracle(rt, rb, stipulated) == "ACCEPT")
        if lt == rt:
            inventory["same_tag_accept_excluded"] += 1
            continue
        if lb == rb:
            inventory["different_tag_identical_token_accept_excluded"] += 1
            continue
        inventory["eligible_pairs"] += 1
        # The original candidate call already checked one diagonal. Check the
        # original reference as a candidate once, against the same stipulation.
        self_state = compare(reference, reference, **kwargs)["decision"]
        _require(self_state == "ACCEPT")
        diagonal[actual] += 1
        diagonal[self_state] += 1

        key = "/".join(sorted((lt, rt)))
        group = tag_groups.setdefault(key, {"pairs": 0, "off_diagonal_counts": Counter()})
        group["pairs"] += 1
        outcomes = []
        # Swap only the complete bodies; do not reconstruct, normalize or retag.
        for prefix, tag, body in ((left, lt, rb), (right, rt, lb)):
            expected = oracle(tag, body, stipulated)
            observed = compare(reference, prefix + body, **kwargs)["decision"]
            _require(observed == expected and observed in STATES)
            crossed[observed] += 1
            group["off_diagonal_counts"][observed] += 1
            outcomes.append(observed)
        inventory["pairs_with_any_nonaccept_cross"] += int(any(s != "ACCEPT" for s in outcomes))
        inventory["pairs_with_both_nonaccept_cross"] += int(all(s != "ACCEPT" for s in outcomes))

    _require(len(rows) == (152 if is_date else 72)
             and sum(original.values()) == len(rows)
             and sum(diagonal.values()) == sum(crossed.values()) == 2 * inventory["eligible_pairs"]
             and inventory["same_tag_accept_excluded"] + inventory["different_tag_identical_token_accept_excluded"]
             + inventory["eligible_pairs"] == original["ACCEPT"])
    return {
        "rows": len(rows),
        "inventory": {
            **{"original_" + state: original[state] for state in STATES},
            **{name: inventory[name] for name in (
                "same_tag_accept_excluded", "different_tag_identical_token_accept_excluded",
                "eligible_pairs", "pairs_with_any_nonaccept_cross", "pairs_with_both_nonaccept_cross")},
        },
        "diagonal_counts": _states(diagonal),
        "off_diagonal_counts": _states(crossed),
        "tag_pair_breakdown": {tag: {"pairs": group["pairs"],
                                    "off_diagonal_counts": _states(group["off_diagonal_counts"])}
                               for tag, group in tag_groups.items()},
    }


def audit():
    sources = {name: _pinned_bytes(name) for name in PINS}
    result = {kind: _cohort(kind, sources) for kind in ("civil-date", "hindi-clock")}
    _require(all(_pinned_bytes(name) == sources[name] for name in PINS))
    return {
        "scope": "CONSTRUCTED_RETROSPECTIVE_ATOMIC_VARIANT_ILLUSTRATION_NOT_SPEECH_OR_MODEL_ACCURACY",
        "source_control_base": SOURCE_BASE,
        "dependency_pins_verified_before_after": len(PINS),
        "cohorts": result,
    }


def _checked_write(stream, original, fd, payload):
    try:
        return (stream is not None and stream is original and stream.fileno() == fd
                and os.write(fd, payload) == len(payload))
    except Exception:
        return False


def main():
    if len(sys.argv) != 1:
        _checked_write(sys.stderr, sys.__stderr__, 2, b"invalid_arguments\n")
        return 2
    try:
        report = (json.dumps(audit(), ensure_ascii=True, sort_keys=True,
                             separators=(",", ":"), allow_nan=False) + "\n").encode("ascii")
        if _checked_write(sys.stdout, sys.__stdout__, 1, report):
            return 0
    except Exception:
        pass
    _checked_write(sys.stderr, sys.__stderr__, 2, b"audit_failed\n")
    return 3


if __name__ == "__main__":
    raise SystemExit(main())

