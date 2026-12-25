"""Opt-in exact complete-line byte binding for the original written gate."""
from __future__ import annotations

from contextlib import ExitStack
import hashlib
import os
from pathlib import Path
import re
import stat
import types

RESULT_SCHEMA = "cue-lab-bound-script-change-result/1"
_GATE_INPUT = "cue-lab-script-change-gate-input/1"
_GATE_RESULT = "cue-lab-script-change-gate-result/1"
GATE_SOURCE_SHA256 = "eca93033b64b994e5dbc13b270a30360e6e3e2bb55ed9bbed2f33f77dc15fe77"
ROUTES = ("inr_numeric", "inr_words", "inr_numeric_to_words", "hindi_tagged_clock", "civil_date")
DECISIONS = ("ACCEPT", "REJECT", "ABSTAIN")
FLAGS = ("lost_accept", "newly_rejected", "newly_unresolved")
MAX_SNAPSHOT_BYTES = 65536
MAX_ROWS = 64
MAX_TEXT_CODEPOINTS = 2048
MAX_BATCH_CODEPOINTS = 65536
MAX_SOURCE_BYTES = 32768
_SOURCE_ROOT = Path(__file__).absolute().parent.parent
_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", re.ASCII)
_SHA_RE = re.compile(r"[0-9a-f]{64}", re.ASCII)
_ARGS = frozenset({"baseline_utf8", "baseline_sha256", "proposed_utf8", "proposed_sha256", "required_ids", "rows"})
_BASE_FIELDS = frozenset({"id", "route", "reference", "baseline_span", "proposed_span"})
_CLOCK_FIELDS = _BASE_FIELDS | {"stipulated_minute"}
_DATE_FIELDS = _BASE_FIELDS | {"stipulated_date"}
_ALLOWED_FIELDS = _CLOCK_FIELDS | _DATE_FIELDS
_SPAN_FIELDS = frozenset({"start_byte", "end_byte", "sha256"})


class BoundScriptError(ValueError):
    """Fixed-code refusal, distinct from an original typed ABSTAIN decision."""


def _string_keys(value):
    return type(value) is dict and all(type(k) is str for k in value)


def _exact_keys(value, keys):
    return (type(value) is dict and len(value) == len(keys)
            and _string_keys(value) and set(value) == set(keys))


def _id_valid(value):
    return type(value) is str and 1 <= len(value) <= 64 and _ID_RE.fullmatch(value) is not None


def _digest_valid(value):
    return type(value) is str and len(value) == 64 and _SHA_RE.fullmatch(value) is not None


def _snapshot(value, digest):
    if type(value) is not bytes:
        raise BoundScriptError("invalid_snapshot")
    if not 1 <= len(value) <= MAX_SNAPSHOT_BYTES:
        raise BoundScriptError("snapshot_limit")
    if not _digest_valid(digest):
        raise BoundScriptError("invalid_snapshot_digest")
    if hashlib.sha256(value).hexdigest() != digest:
        raise BoundScriptError("snapshot_digest_mismatch")
    try:
        value.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        raise BoundScriptError("snapshot_utf8") from None
    # A deliberately narrow LF-only template transport. No normalization.
    if value.startswith(b"\xef\xbb\xbf") or b"\r" in value or b"\x00" in value:
        raise BoundScriptError("snapshot_layout")
    return value, digest


def _capture_date(value):
    # Exact original Gregorian metadata domain, not a new date parser.
    if type(value) is not list or len(value) != 3:
        raise BoundScriptError("invalid_stipulation")
    triple = tuple(value)
    if len(triple) != 3 or any(type(x) is not int for x in triple):
        raise BoundScriptError("invalid_stipulation")
    year, month, day = triple
    if not 1 <= year <= 9999 or not 1 <= month <= 12:
        raise BoundScriptError("invalid_stipulation")
    if month == 2:
        end = 29 if year % 4 == 0 and (year % 100 != 0 or year % 400 == 0) else 28
    elif month in (4, 6, 9, 11):
        end = 30
    else:
        end = 31
    if not 1 <= day <= end:
        raise BoundScriptError("invalid_stipulation")
    return triple


def _span(value, source):
    if not _exact_keys(value, _SPAN_FIELDS):
        raise BoundScriptError("invalid_span_fields")
    start, end, digest = value["start_byte"], value["end_byte"], value["sha256"]
    if (type(start) is not int or type(end) is not int
            or not 0 <= start < end <= len(source)):
        raise BoundScriptError("invalid_span_range")
    if not _digest_valid(digest):
        raise BoundScriptError("invalid_span_digest")
    selected = source[start:end]
    try:
        text = selected.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        raise BoundScriptError("span_utf8_boundary") from None
    if ((start != 0 and source[start - 1] != 10)
            or (end != len(source) and source[end] != 10)
            or b"\n" in selected):
        raise BoundScriptError("span_not_complete_line")
    if hashlib.sha256(selected).hexdigest() != digest:
        raise BoundScriptError("span_digest_mismatch")
    if len(text) > MAX_TEXT_CODEPOINTS:
        raise BoundScriptError("invalid_text")
    return text, (start, end, digest)


def _check_overlap(spans):
    previous_end = 0
    for start, end, _ in sorted(spans):
        if start < previous_end:
            raise BoundScriptError("span_overlap")
        previous_end = end


def _capture(kwargs):
    baseline, baseline_sha = _snapshot(kwargs["baseline_utf8"], kwargs["baseline_sha256"])
    proposed, proposed_sha = _snapshot(kwargs["proposed_utf8"], kwargs["proposed_sha256"])
    ids = kwargs["required_ids"]
    if type(ids) is not list or not 1 <= len(ids) <= MAX_ROWS:
        raise BoundScriptError("invalid_required_ids")
    required = tuple(ids)
    seen_required = set()
    for rid in required:
        if not _id_valid(rid):
            raise BoundScriptError("invalid_id")
        if rid in seen_required:
            raise BoundScriptError("duplicate_required_id")
        seen_required.add(rid)
    rows = kwargs["rows"]
    if type(rows) is not list or not 1 <= len(rows) <= MAX_ROWS:
        raise BoundScriptError("invalid_rows")
    if len(rows) != len(required):
        raise BoundScriptError("required_ids_mismatch")
    captured = []
    seen = set()
    total = 0
    for index, row in enumerate(rows):
        if type(row) is not dict or len(row) not in (5, 6) or not _string_keys(row):
            raise BoundScriptError("invalid_row_fields")
        fields = set(row)
        if not _BASE_FIELDS <= fields <= _ALLOWED_FIELDS:
            raise BoundScriptError("invalid_row_fields")
        route = row["route"]
        if type(route) is not str or route not in ROUTES:
            raise BoundScriptError("invalid_route")
        is_clock = route == "hindi_tagged_clock"
        is_date = route == "civil_date"
        expected = _CLOCK_FIELDS if is_clock else (_DATE_FIELDS if is_date else _BASE_FIELDS)
        if fields != expected:
            raise BoundScriptError("invalid_row_fields")
        rid = row["id"]
        if not _id_valid(rid):
            raise BoundScriptError("invalid_id")
        if rid in seen:
            raise BoundScriptError("duplicate_id")
        seen.add(rid)
        if rid != required[index]:
            raise BoundScriptError("required_ids_mismatch")
        stipulation = row["stipulated_minute"] if is_clock else None
        if is_clock and (type(stipulation) is not int or not 0 <= stipulation <= 1439):
            raise BoundScriptError("invalid_stipulation")
        if is_date:
            stipulation = _capture_date(row["stipulated_date"])
        reference = row["reference"]
        if type(reference) is not str or len(reference) > MAX_TEXT_CODEPOINTS:
            raise BoundScriptError("invalid_text")
        left, left_span = _span(row["baseline_span"], baseline)
        right, right_span = _span(row["proposed_span"], proposed)
        total += 2 * len(reference) + len(left) + len(right)
        if total > MAX_BATCH_CODEPOINTS:
            raise BoundScriptError("text_budget")
        captured.append((rid, route, reference, left, right, stipulation, left_span, right_span))
    # Check complete interval sets per side without changing intent/row order.
    _check_overlap(c[6] for c in captured)
    _check_overlap(c[7] for c in captured)
    return ((len(baseline), baseline_sha), (len(proposed), proposed_sha)), required, tuple(captured)


def _file_identity(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_nlink,
            info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _dir_identity(info):
    return (info.st_dev, info.st_ino, info.st_mode)


def _directory_flags():
    return os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC


def _load_gate():
    """Same fixed descriptor/identity pin as the unchanged stdin gate loader."""
    try:
        root = _SOURCE_ROOT
        with ExitStack() as closes:
            before_root = os.lstat(root)
            if not stat.S_ISDIR(before_root.st_mode):
                raise BoundScriptError("module_integrity")
            root_fd = os.open(root, _directory_flags())
            closes.callback(os.close, root_fd)
            if _dir_identity(os.fstat(root_fd)) != _dir_identity(before_root):
                raise BoundScriptError("module_integrity")
            before_dir = os.stat("field-batch", dir_fd=root_fd, follow_symlinks=False)
            if not stat.S_ISDIR(before_dir.st_mode):
                raise BoundScriptError("module_integrity")
            directory = os.open("field-batch", _directory_flags(), dir_fd=root_fd)
            closes.callback(os.close, directory)
            if _dir_identity(os.fstat(directory)) != _dir_identity(before_dir):
                raise BoundScriptError("module_integrity")
            name = "script_change_gate.py"
            before = os.stat(name, dir_fd=directory, follow_symlinks=False)
            if (not stat.S_ISREG(before.st_mode) or before.st_nlink != 1
                    or not 0 < before.st_size <= MAX_SOURCE_BYTES):
                raise BoundScriptError("module_integrity")
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
                         dir_fd=directory)
            closes.callback(os.close, fd)
            if _file_identity(os.fstat(fd)) != _file_identity(before):
                raise BoundScriptError("module_integrity")
            data = bytearray()
            while len(data) <= MAX_SOURCE_BYTES:
                block = os.read(fd, min(8192, MAX_SOURCE_BYTES + 1 - len(data)))
                if not block:
                    break
                data.extend(block)
            terminal = os.stat(name, dir_fd=directory, follow_symlinks=False)
            terminal_dir = os.stat("field-batch", dir_fd=root_fd, follow_symlinks=False)
            if (len(data) != before.st_size or len(data) > MAX_SOURCE_BYTES
                    or _file_identity(os.fstat(fd)) != _file_identity(before)
                    or _file_identity(terminal) != _file_identity(before)
                    or _dir_identity(terminal_dir) != _dir_identity(before_dir)
                    or _dir_identity(os.lstat(root)) != _dir_identity(before_root)
                    or hashlib.sha256(data).hexdigest() != GATE_SOURCE_SHA256):
                raise BoundScriptError("module_integrity")
        module = types.ModuleType("_cue_lab_pinned_bound_script_gate")
        module.__file__ = str(root / "field-batch" / "script_change_gate.py")
        exec(compile(bytes(data), "<cue_lab_pinned_bound_script_gate>", "exec"), module.__dict__)
        compare = module.compare_script_change_gate
        refusal = module.GateError
        if (type(compare) is not types.FunctionType or type(refusal) is not type
                or not issubclass(refusal, ValueError)):
            raise BoundScriptError("module_integrity")
        return compare, refusal
    except Exception:
        raise BoundScriptError("module_integrity") from None


def _gate_input(captured):
    rows = []
    for rid, route, reference, left, right, stipulation, _, _ in captured:
        row = {"id": rid, "route": route, "reference": reference,
               "baseline": left, "proposed": right}
        if route == "hindi_tagged_clock":
            row["stipulated_minute"] = stipulation
        elif route == "civil_date":
            row["stipulated_date"] = list(stipulation)
        rows.append(row)
    return {"schema": _GATE_INPUT, "rows": rows}


def _dispatch(value):
    try:
        loaded = _load_gate()
        if type(loaded) is not tuple or len(loaded) != 2:
            raise BoundScriptError("module_integrity")
        compare, refusal = loaded
        if (type(compare) is not types.FunctionType or type(refusal) is not type
                or not issubclass(refusal, ValueError)):
            raise BoundScriptError("module_integrity")
    except Exception:
        raise BoundScriptError("module_integrity") from None
    try:
        return compare(value)  # Exactly one original gate call, no retry.
    except refusal as error:
        args = error.args
        if type(args) is tuple and len(args) == 1 and type(args[0]) is str:
            if args[0] in ("module_integrity", "comparison_failed"):
                raise BoundScriptError(args[0]) from None
            if args[0] == "unexpected_batch_result":
                raise BoundScriptError("unexpected_gate_result") from None
        raise BoundScriptError("gate_failure") from None
    except Exception:
        raise BoundScriptError("gate_failure") from None


def _check_result(condition):
    if not condition:
        raise BoundScriptError("unexpected_gate_result")


def _decision(trace):
    _check_result(_string_keys(trace))
    state = trace.get("decision")
    _check_result(type(state) is str and state in DECISIONS)
    return state


def _checked_report(report, captured):
    _check_result(_exact_keys(report, ("schema", "rows", "proposal_status", "route_transitions")))
    _check_result(type(report["schema"]) is str and report["schema"] == _GATE_RESULT)
    status, rows = report["proposal_status"], report["rows"]
    _check_result(type(status) is str and status in ("BLOCK_PROPOSED_REJECT", "REVIEW_PROPOSED_ABSTAIN", "ALL_WRITTEN_CHECKS_ACCEPTED"))
    _check_result(type(rows) is list and len(rows) == len(captured))
    matrices = {route: {old: {new: 0 for new in DECISIONS} for old in DECISIONS} for route in ROUTES}
    counts = {route: {flag: 0 for flag in FLAGS} for route in ROUTES}
    proposed_states = set()
    for row, (rid, route, *_) in zip(rows, captured):
        _check_result(_exact_keys(row, ("id", "route", "baseline_comparison", "proposed_comparison", "transition", "flags")))
        _check_result(type(row["id"]) is str and row["id"] == rid
                      and type(row["route"]) is str and row["route"] == route)
        old = _decision(row["baseline_comparison"])
        new = _decision(row["proposed_comparison"])
        transition = row["transition"]
        _check_result(_exact_keys(transition, ("baseline", "proposed"))
                      and type(transition["baseline"]) is str and transition["baseline"] == old
                      and type(transition["proposed"]) is str and transition["proposed"] == new)
        expected_flags = {"lost_accept": old == "ACCEPT" and new != "ACCEPT",
                          "newly_rejected": old != "REJECT" and new == "REJECT",
                          "newly_unresolved": old != "ABSTAIN" and new == "ABSTAIN"}
        flags = row["flags"]
        _check_result(_exact_keys(flags, FLAGS))
        for key, expected in expected_flags.items():
            _check_result(type(flags[key]) is bool and flags[key] is expected)
            counts[route][key] += int(expected)
        matrices[route][old][new] += 1
        proposed_states.add(new)
    transitions = report["route_transitions"]
    _check_result(_exact_keys(transitions, ROUTES))
    for route in ROUTES:
        data = transitions[route]
        _check_result(_exact_keys(data, ("transition_counts", "flag_counts")))
        matrix = data["transition_counts"]
        _check_result(_exact_keys(matrix, DECISIONS))
        for old in DECISIONS:
            _check_result(_exact_keys(matrix[old], DECISIONS))
            for new in DECISIONS:
                count = matrix[old][new]
                _check_result(type(count) is int and count == matrices[route][old][new])
        flags = data["flag_counts"]
        _check_result(_exact_keys(flags, FLAGS))
        for key in FLAGS:
            _check_result(type(flags[key]) is int and flags[key] == counts[route][key])
    expected = ("BLOCK_PROPOSED_REJECT" if "REJECT" in proposed_states else
                "REVIEW_PROPOSED_ABSTAIN" if "ABSTAIN" in proposed_states else
                "ALL_WRITTEN_CHECKS_ACCEPTED")
    _check_result(status == expected)
    return report  # Complete original result, not rewritten or re-scored.


def _span_metadata(span):
    start, end, digest = span
    return {"start_byte": start, "end_byte": end, "sha256": digest}


def compare_bound_script_change(*args, **kwargs):
    """Keyword-only bound review of caller-declared LF lines; no extraction/repair."""
    if args or not _exact_keys(kwargs, _ARGS):
        raise BoundScriptError("invalid_arguments")
    snapshots, required, captured = _capture(kwargs)
    value = _gate_input(captured)
    original = _dispatch(value)
    try:
        report = _checked_report(original, captured)
    except Exception:
        raise BoundScriptError("unexpected_gate_result") from None
    return {
        "schema": RESULT_SCHEMA,
        "snapshots": {name: {"byte_count": count, "sha256": digest}
                      for name, (count, digest) in zip(("baseline", "proposed"), snapshots)},
        "required_ids": list(required),
        "bindings": [{"id": c[0], "baseline_span": _span_metadata(c[6]),
                       "proposed_span": _span_metadata(c[7])} for c in captured],
        "gate_source_sha256": GATE_SOURCE_SHA256,
        "gate_report": report,
    }
