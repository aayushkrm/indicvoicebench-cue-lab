"""Opt-in /2 offline batch adapter; the separate version-1 module remains frozen."""
from __future__ import annotations

from contextlib import ExitStack
import hashlib
import os
from pathlib import Path
import re
import stat
import types

INPUT_SCHEMA = "cue-lab-typed-batch-input/2"
RESULT_SCHEMA = "cue-lab-typed-batch-result/2"
ROUTES = ("inr_numeric", "inr_words", "inr_numeric_to_words", "hindi_tagged_clock", "civil_date")
DECISIONS = ("ACCEPT", "REJECT", "ABSTAIN")
MAX_ROWS = 128
MAX_TEXT_CODEPOINTS = 2048
MAX_BATCH_CODEPOINTS = 65536
MAX_SOURCE_BYTES = 32768
_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", re.ASCII)
_BASE_FIELDS = frozenset({"id", "route", "reference", "candidate"})
_CLOCK_FIELDS = _BASE_FIELDS | {"stipulated_minute"}
_DATE_FIELDS = _BASE_FIELDS | {"stipulated_date"}
_ALLOWED_FIELDS = _CLOCK_FIELDS | _DATE_FIELDS
# Same bounded, reviewed loader semantics as frozen v1; extended closed map.
# Fixed public source digests and module-relative root; no caller paths.
_SOURCE_ROOT = Path(__file__).absolute().parent.parent
_SOURCES = types.MappingProxyType({
    "numeric": (("currency-lab", "inr_comparator.py"),
                "270385a1a870a0bc56d2018a4baee4fe14e8633bf8a38c852ba4c42a9884b733"),
    "words": (("currency-words", "inr_words.py"),
              "6466f7608b2d525183c965fbf6db21d764e09932a19919ceaa3a3dc49fceab5b"),
    "clock": (("hindi-clock", "hindi_clock.py"),
              "6a9929b113dd454665782cb62dcbf7a60e878f572aeec04c991c1752fbe2fd10"),
    "bridge": (("currency-words", "reference", "inr_comparator.py"),
               "270385a1a870a0bc56d2018a4baee4fe14e8633bf8a38c852ba4c42a9884b733"),
    "date": (("civil-date", "civil_date.py"),
             "27a8ba42eb58053b72b23d553f8bf9b6da72757d60a655a8ea4a24ea25a90336"),
})


class BatchError(ValueError):
    """Fixed-code refusal; no caller text, IDs, paths or raw exception output."""


def _string_keys(value):
    return type(value) is dict and all(type(k) is str for k in value)


def _capture_stipulated_date(value):
    """Validate exact Gregorian metadata before reading any comparator source."""
    if type(value) is not list or len(value) != 3:
        raise BatchError("invalid_stipulation")
    triple = tuple(value)
    if len(triple) != 3 or any(type(x) is not int for x in triple):
        raise BatchError("invalid_stipulation")
    year, month, day = triple
    if not 1 <= year <= 9999 or not 1 <= month <= 12:
        raise BatchError("invalid_stipulation")
    if month == 2:
        leap = year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
        end = 29 if leap else 28
    elif month in (4, 6, 9, 11):
        end = 30
    else:
        end = 31
    if not 1 <= day <= end:
        raise BatchError("invalid_stipulation")
    return triple


def _validate(batch):
    """Snapshot and validate the entire in-memory payload before module loads."""
    if (type(batch) is not dict or len(batch) != 2 or not _string_keys(batch)
            or set(batch) != {"schema", "rows"}):
        raise BatchError("invalid_batch")
    schema = batch["schema"]
    if type(schema) is not str or schema != INPUT_SCHEMA:
        raise BatchError("invalid_schema")
    rows = batch["rows"]
    if type(rows) is not list or not 1 <= len(rows) <= MAX_ROWS:
        raise BatchError("invalid_batch")
    captured = []
    seen = set()
    total = 0
    for row in rows:
        if (type(row) is not dict or len(row) not in (4, 5)
                or not _string_keys(row)):
            raise BatchError("invalid_row_fields")
        fields = set(row)
        if not _BASE_FIELDS <= fields <= _ALLOWED_FIELDS:
            raise BatchError("invalid_row_fields")
        route = row["route"]
        if type(route) is not str or route not in ROUTES:
            raise BatchError("invalid_route")
        is_clock = route == "hindi_tagged_clock"
        is_date = route == "civil_date"
        expected_fields = _CLOCK_FIELDS if is_clock else (_DATE_FIELDS if is_date else _BASE_FIELDS)
        if fields != expected_fields:
            raise BatchError("invalid_row_fields")
        rid = row["id"]
        if type(rid) is not str or not 1 <= len(rid) <= 64 or not _ID_RE.fullmatch(rid):
            raise BatchError("invalid_id")
        if rid in seen:
            raise BatchError("duplicate_id")
        seen.add(rid)
        stipulation = row["stipulated_minute"] if is_clock else None
        if is_clock and (type(stipulation) is not int or not 0 <= stipulation <= 1439):
            raise BatchError("invalid_stipulation")
        if is_date:
            stipulation = _capture_stipulated_date(row["stipulated_date"])
        reference, candidate = row["reference"], row["candidate"]
        if (type(reference) is not str or type(candidate) is not str
                or len(reference) > MAX_TEXT_CODEPOINTS or len(candidate) > MAX_TEXT_CODEPOINTS):
            raise BatchError("invalid_text")
        total += len(reference) + len(candidate)
        if total > MAX_BATCH_CODEPOINTS:
            raise BatchError("text_budget")
        captured.append((rid, route, reference, candidate, stipulation))
    return tuple(captured)


def _file_identity(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_nlink,
            info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _dir_identity(info):
    return (info.st_dev, info.st_ino, info.st_mode)


def _directory_flags():
    return os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC


def _read_fixed(root_fd, source_key):
    """Read only a closed, pinned source key using fixed descriptor-relative paths."""
    if source_key not in _SOURCES:
        raise BatchError("module_integrity")
    parts, expected = _SOURCES[source_key]
    with ExitStack() as closes:
        directory = root_fd
        for name in parts[:-1]:
            before_dir = os.stat(name, dir_fd=directory, follow_symlinks=False)
            if not stat.S_ISDIR(before_dir.st_mode):
                raise BatchError("module_integrity")
            child = os.open(name, _directory_flags(), dir_fd=directory)
            closes.callback(os.close, child)
            if _dir_identity(os.fstat(child)) != _dir_identity(before_dir):
                raise BatchError("module_integrity")
            directory = child
        name = parts[-1]
        before = os.stat(name, dir_fd=directory, follow_symlinks=False)
        if (not stat.S_ISREG(before.st_mode) or before.st_nlink != 1
                or not 0 < before.st_size <= MAX_SOURCE_BYTES):
            raise BatchError("module_integrity")
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
                     dir_fd=directory)
        closes.callback(os.close, fd)
        opened = os.fstat(fd)
        if _file_identity(opened) != _file_identity(before):
            raise BatchError("module_integrity")
        data = bytearray()
        while len(data) <= MAX_SOURCE_BYTES:
            block = os.read(fd, min(8192, MAX_SOURCE_BYTES + 1 - len(data)))
            if not block:
                break
            data.extend(block)
        after = os.fstat(fd)
        terminal = os.stat(name, dir_fd=directory, follow_symlinks=False)
        if (len(data) != before.st_size or len(data) > MAX_SOURCE_BYTES
                or _file_identity(after) != _file_identity(before)
                or _file_identity(terminal) != _file_identity(before)
                or hashlib.sha256(data).hexdigest() != expected):
            raise BatchError("module_integrity")
        return bytes(data)


def _load_routes(routes):
    """Verify required original sources before executing any, then compile exact bytes."""
    required = set()
    if "inr_numeric" in routes:
        required.add("numeric")
    if "inr_words" in routes or "inr_numeric_to_words" in routes:
        required.add("words")
    if "inr_numeric_to_words" in routes:
        required.add("bridge")
    if "hindi_tagged_clock" in routes:
        required.add("clock")
    if "civil_date" in routes:
        required.add("date")
    # The caller cannot supply a source path. Trust the reviewed checkout's
    # ancestors/OS; refuse a replaced terminal root/directory/file.
    try:
        root = _SOURCE_ROOT
        with ExitStack() as closes:
            before = os.lstat(root)
            if not stat.S_ISDIR(before.st_mode):
                raise BatchError("module_integrity")
            root_fd = os.open(root, _directory_flags())
            closes.callback(os.close, root_fd)
            if _dir_identity(os.fstat(root_fd)) != _dir_identity(before):
                raise BatchError("module_integrity")
            sources = {key: _read_fixed(root_fd, key) for key in _SOURCES if key in required}
        modules = {}
        for key, data in sources.items():
            if key == "bridge":
                # Precheck; the unchanged word comparator performs its own
                # separate lazy pinned read/compile when using that mode.
                continue
            parts, _ = _SOURCES[key]
            module = types.ModuleType("_cue_lab_batch_" + key)
            module.__file__ = str(root.joinpath(*parts))
            exec(compile(data, "<cue_lab_pinned_" + key + ">", "exec"), module.__dict__)
            modules[key] = module.compare
        return modules
    except Exception:
        raise BatchError("module_integrity") from None


def compare_batch_v2(batch):
    """Return unchanged routed traces and route counts, or refuse the whole batch."""
    rows = _validate(batch)
    modules = _load_routes(frozenset(row[1] for row in rows))
    counts = {route: {decision: 0 for decision in DECISIONS} for route in ROUTES}
    compared = []
    for rid, route, reference, candidate, stipulation in rows:
        try:
            if route == "inr_numeric":
                trace = modules["numeric"](reference, candidate)
            elif route == "inr_words":
                trace = modules["words"](reference, candidate, mode="words")
            elif route == "inr_numeric_to_words":
                trace = modules["words"](reference, candidate, mode="numeric_reference_to_words")
            elif route == "hindi_tagged_clock":
                trace = modules["clock"](reference, candidate, stipulated_minute=stipulation)
            elif route == "civil_date":
                trace = modules["date"](reference, candidate, stipulated_date=list(stipulation))
            else:  # Captured rows have already passed the closed route guard.
                raise BatchError("comparison_failed")
        except Exception:
            raise BatchError("comparison_failed") from None
        if (type(trace) is not dict or type(trace.get("decision")) is not str
                or trace["decision"] not in DECISIONS):
            raise BatchError("unexpected_comparison")
        counts[route][trace["decision"]] += 1
        compared.append({"id": rid, "route": route, "comparison": trace})
    return {"schema": RESULT_SCHEMA, "rows": compared, "route_counts": counts}
