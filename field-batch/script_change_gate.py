"""Opt-in /1 typed script-change review using the exact existing v2 adapter."""
from __future__ import annotations

from contextlib import ExitStack
import hashlib
import os
from pathlib import Path
import re
import stat
import types

INPUT_SCHEMA = "cue-lab-script-change-gate-input/1"
RESULT_SCHEMA = "cue-lab-script-change-gate-result/1"
ROUTES = ("inr_numeric", "inr_words", "inr_numeric_to_words", "hindi_tagged_clock", "civil_date")
DECISIONS = ("ACCEPT", "REJECT", "ABSTAIN")
FLAGS = ("lost_accept", "newly_rejected", "newly_unresolved")
MAX_ROWS = 64
MAX_TEXT_CODEPOINTS = 2048
MAX_BATCH_CODEPOINTS = 65536  # actual doubled-reference v2 transport size
MAX_SOURCE_BYTES = 32768
_V2_INPUT = "cue-lab-typed-batch-input/2"
_V2_RESULT = "cue-lab-typed-batch-result/2"
_V2_SHA256 = "37567bffe241f3b9b1f1b89ec98d365f138a0e695e10c19129d87331288f1872"
_SOURCE_ROOT = Path(__file__).absolute().parent.parent
_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", re.ASCII)
_BASE_FIELDS = frozenset({"id", "route", "reference", "baseline", "proposed"})
_CLOCK_FIELDS = _BASE_FIELDS | {"stipulated_minute"}
_DATE_FIELDS = _BASE_FIELDS | {"stipulated_date"}
_ALLOWED_FIELDS = _CLOCK_FIELDS | _DATE_FIELDS


class GateError(ValueError):
    """Fixed-code whole-change-set refusal; no caller or underlying error text."""


def _string_keys(value):
    return type(value) is dict and all(type(k) is str for k in value)


def _exact_keys(value, keys):
    return type(value) is dict and len(value) == len(keys) and _string_keys(value) and set(value) == set(keys)


def _capture_date(value):
    # The same pure Gregorian metadata domain as the original v2 adapter.
    if type(value) is not list or len(value) != 3:
        raise GateError("invalid_stipulation")
    triple = tuple(value)
    if len(triple) != 3 or any(type(x) is not int for x in triple):
        raise GateError("invalid_stipulation")
    year, month, day = triple
    if not 1 <= year <= 9999 or not 1 <= month <= 12:
        raise GateError("invalid_stipulation")
    if month == 2:
        end = 29 if year % 4 == 0 and (year % 100 != 0 or year % 400 == 0) else 28
    elif month in (4, 6, 9, 11):
        end = 30
    else:
        end = 31
    if not 1 <= day <= end:
        raise GateError("invalid_stipulation")
    return triple


def _validate(change_set):
    """Snapshot every validated row before opening even the pinned v2 source."""
    if not _exact_keys(change_set, ("schema", "rows")):
        raise GateError("invalid_gate")
    schema = change_set["schema"]
    if type(schema) is not str or schema != INPUT_SCHEMA:
        raise GateError("invalid_schema")
    rows = change_set["rows"]
    if type(rows) is not list or not 1 <= len(rows) <= MAX_ROWS:
        raise GateError("invalid_gate")
    captured = []
    seen = set()
    total = 0
    for row in rows:
        if type(row) is not dict or len(row) not in (5, 6) or not _string_keys(row):
            raise GateError("invalid_row_fields")
        fields = set(row)
        if not _BASE_FIELDS <= fields <= _ALLOWED_FIELDS:
            raise GateError("invalid_row_fields")
        route = row["route"]
        if type(route) is not str or route not in ROUTES:
            raise GateError("invalid_route")
        is_clock = route == "hindi_tagged_clock"
        is_date = route == "civil_date"
        expected = _CLOCK_FIELDS if is_clock else (_DATE_FIELDS if is_date else _BASE_FIELDS)
        if fields != expected:
            raise GateError("invalid_row_fields")
        rid = row["id"]
        if type(rid) is not str or not 1 <= len(rid) <= 64 or not _ID_RE.fullmatch(rid):
            raise GateError("invalid_id")
        if rid in seen:
            raise GateError("duplicate_id")
        seen.add(rid)
        stipulation = row["stipulated_minute"] if is_clock else None
        if is_clock and (type(stipulation) is not int or not 0 <= stipulation <= 1439):
            raise GateError("invalid_stipulation")
        if is_date:
            stipulation = _capture_date(row["stipulated_date"])
        reference, baseline, proposed = row["reference"], row["baseline"], row["proposed"]
        if any(type(s) is not str or len(s) > MAX_TEXT_CODEPOINTS
               for s in (reference, baseline, proposed)):
            raise GateError("invalid_text")
        total += 2 * len(reference) + len(baseline) + len(proposed)
        if total > MAX_BATCH_CODEPOINTS:
            raise GateError("text_budget")
        captured.append((rid, route, reference, baseline, proposed, stipulation))
    return tuple(captured)


def _file_identity(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_nlink,
            info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _dir_identity(info):
    return (info.st_dev, info.st_ino, info.st_mode)


def _directory_flags():
    return os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC


def _load_v2():
    """Verify only the fixed sibling adapter, then compile its exact bytes.

    The unmodified v2 adapter independently checks its own needed sources.
    Trusted checkout ancestors, interpreter and OS remain prerequisites.
    """
    try:
        root = _SOURCE_ROOT
        with ExitStack() as closes:
            before_root = os.lstat(root)
            if not stat.S_ISDIR(before_root.st_mode):
                raise GateError("module_integrity")
            root_fd = os.open(root, _directory_flags())
            closes.callback(os.close, root_fd)
            if _dir_identity(os.fstat(root_fd)) != _dir_identity(before_root):
                raise GateError("module_integrity")
            before_dir = os.stat("field-batch", dir_fd=root_fd, follow_symlinks=False)
            if not stat.S_ISDIR(before_dir.st_mode):
                raise GateError("module_integrity")
            directory = os.open("field-batch", _directory_flags(), dir_fd=root_fd)
            closes.callback(os.close, directory)
            if _dir_identity(os.fstat(directory)) != _dir_identity(before_dir):
                raise GateError("module_integrity")
            name = "typed_batch_v2.py"
            before = os.stat(name, dir_fd=directory, follow_symlinks=False)
            if (not stat.S_ISREG(before.st_mode) or before.st_nlink != 1
                    or not 0 < before.st_size <= MAX_SOURCE_BYTES):
                raise GateError("module_integrity")
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
                         dir_fd=directory)
            closes.callback(os.close, fd)
            if _file_identity(os.fstat(fd)) != _file_identity(before):
                raise GateError("module_integrity")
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
                    or hashlib.sha256(data).hexdigest() != _V2_SHA256):
                raise GateError("module_integrity")
        module = types.ModuleType("_cue_lab_pinned_script_change_v2")
        module.__file__ = str(root / "field-batch" / "typed_batch_v2.py")
        exec(compile(bytes(data), "<cue_lab_pinned_script_change_v2>", "exec"), module.__dict__)
        compare = module.compare_batch_v2
        refusal = module.BatchError
        if (type(compare) is not types.FunctionType or type(refusal) is not type
                or not issubclass(refusal, ValueError)):
            raise GateError("module_integrity")
        return compare, refusal
    except Exception:
        raise GateError("module_integrity") from None


def _internal_id(index, side):
    return f"g{index:04d}-{side}"


def _paired_input(captured):
    rows = []
    for index, (_, route, reference, baseline, proposed, stipulation) in enumerate(captured, 1):
        for side, candidate in (("b", baseline), ("p", proposed)):
            row = {"id": _internal_id(index, side), "route": route,
                   "reference": reference, "candidate": candidate}
            if route == "hindi_tagged_clock":
                row["stipulated_minute"] = stipulation
            elif route == "civil_date":
                row["stipulated_date"] = list(stipulation)
            rows.append(row)
    return {"schema": _V2_INPUT, "rows": rows}


def _dispatch(captured):
    compare, refusal = _load_v2()
    paired = _paired_input(captured)
    try:
        return compare(paired)  # Exactly one unchanged public v2 call.
    except refusal as error:
        args = error.args
        if type(args) is tuple and len(args) == 1 and type(args[0]) is str:
            if args[0] in ("module_integrity", "comparison_failed"):
                raise GateError(args[0]) from None
        raise GateError("unexpected_batch_result") from None
    except Exception:
        raise GateError("comparison_failed") from None


def _checked_traces(result, captured):
    """Validate complete v2 envelope, ordered identity, decisions and counts.

    Inner comparison traces belong to the pinned comparators and are returned
    unchanged. This is not validation of arbitrary hostile in-process objects.
    """
    if not _exact_keys(result, ("schema", "rows", "route_counts")):
        raise GateError("unexpected_batch_result")
    schema = result["schema"]
    if type(schema) is not str or schema != _V2_RESULT:
        raise GateError("unexpected_batch_result")
    rows = result["rows"]
    if type(rows) is not list or len(rows) != 2 * len(captured):
        raise GateError("unexpected_batch_result")
    observed = {route: {decision: 0 for decision in DECISIONS} for route in ROUTES}
    traces = []
    for index, (_, route, _, _, _, _) in enumerate(captured, 1):
        for offset, side in enumerate(("b", "p")):
            row = rows[2 * (index - 1) + offset]
            if not _exact_keys(row, ("id", "route", "comparison")):
                raise GateError("unexpected_batch_result")
            rid, returned_route = row["id"], row["route"]
            if (type(rid) is not str or rid != _internal_id(index, side)
                    or type(returned_route) is not str or returned_route != route):
                raise GateError("unexpected_batch_result")
            trace = row["comparison"]
            if (type(trace) is not dict or type(trace.get("decision")) is not str
                    or trace["decision"] not in DECISIONS):
                raise GateError("unexpected_batch_result")
            observed[route][trace["decision"]] += 1
            traces.append(trace)
    counts = result["route_counts"]
    if not _exact_keys(counts, ROUTES):
        raise GateError("unexpected_batch_result")
    for route in ROUTES:
        if not _exact_keys(counts[route], DECISIONS):
            raise GateError("unexpected_batch_result")
        for decision in DECISIONS:
            count = counts[route][decision]
            if type(count) is not int or count < 0 or count != observed[route][decision]:
                raise GateError("unexpected_batch_result")
    return tuple(traces)


def compare_script_change_gate(change_set):
    """Review baseline/proposed written fields against one shared typed intent."""
    captured = _validate(change_set)
    traces = _checked_traces(_dispatch(captured), captured)
    route_transitions = {
        route: {
            "transition_counts": {old: {new: 0 for new in DECISIONS} for old in DECISIONS},
            "flag_counts": {flag: 0 for flag in FLAGS},
        } for route in ROUTES
    }
    rows = []
    proposal_decisions = set()
    for index, (rid, route, _, _, _, _) in enumerate(captured):
        baseline, proposed = traces[2 * index:2 * index + 2]
        old, new = baseline["decision"], proposed["decision"]
        proposal_decisions.add(new)
        flags = {
            "lost_accept": old == "ACCEPT" and new != "ACCEPT",
            "newly_rejected": old != "REJECT" and new == "REJECT",
            "newly_unresolved": old != "ABSTAIN" and new == "ABSTAIN",
        }
        route_transitions[route]["transition_counts"][old][new] += 1
        for flag, active in flags.items():
            route_transitions[route]["flag_counts"][flag] += int(active)
        rows.append({"id": rid, "route": route, "baseline_comparison": baseline,
                     "proposed_comparison": proposed,
                     "transition": {"baseline": old, "proposed": new}, "flags": flags})
    status = ("BLOCK_PROPOSED_REJECT" if "REJECT" in proposal_decisions else
              "REVIEW_PROPOSED_ABSTAIN" if "ABSTAIN" in proposal_decisions else
              "ALL_WRITTEN_CHECKS_ACCEPTED")
    return {"schema": RESULT_SCHEMA, "proposal_status": status, "rows": rows,
            "route_transitions": route_transitions}
