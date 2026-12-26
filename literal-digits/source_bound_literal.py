"""Verify an independently pinned written line and caller-selected literal span."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import re
import stat
import types

_KEYS = ("reference", "reference_digits", "source_utf8", "expected_source_sha256",
         "span_start_byte", "span_end_byte", "candidate_digits")
_NESTED_KEYS = ("schema", "state", "reason", "reference_status", "candidate_status",
                "profile", "declared_reference_digits", "declared_candidate_digits")
_DECLARATION = re.compile(r"[a-z][a-z0-9-]{0,31}", re.ASCII)
_DIGEST = re.compile(r"[0-9a-f]{64}", re.ASCII)
_MAX_INPUT_BYTES = 16384
_SELECTOR_BYTES = 12925
_SELECTOR_SHA256 = "3449276b4a331fa1cf8d6b8e761752605fe56646cf7ded629e4179233a8959f9"
_HERE = Path(__file__).absolute().parent


class _SourceIntegrity(RuntimeError):
    """Fixed local dependency refusal."""


def _result(status, reason, nested=None):
    return {"schema": "cue-lab-source-bound-literal-review/1",
            "scope": "manually-bound-written-literal-token-only",
            "status": status, "reason": reason, "context_not_evaluated": True,
            "review_required": True, "token_comparison": nested}


def _exact_keys(value, keys):
    return (type(value) is dict and len(value) == len(keys)
            and all(type(key) is str for key in value) and set(value) == set(keys))


def _identity(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_nlink, info.st_size,
            info.st_mtime_ns, info.st_ctime_ns)


def _directory_identity(info):
    return info.st_dev, info.st_ino, info.st_mode


def _load_selector():
    """Execute only the captured exact sibling, not an ambient import."""
    name = "select_span.py"
    try:
        before_dir = _HERE.lstat()
        if not stat.S_ISDIR(before_dir.st_mode):
            raise _SourceIntegrity("source_integrity")
        directory = os.open(_HERE, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            if _directory_identity(os.fstat(directory)) != _directory_identity(before_dir):
                raise _SourceIntegrity("source_integrity")
            before = os.stat(name, dir_fd=directory, follow_symlinks=False)
            if (not stat.S_ISREG(before.st_mode) or before.st_nlink != 1
                    or before.st_size != _SELECTOR_BYTES):
                raise _SourceIntegrity("source_integrity")
            fd = os.open(name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC,
                         dir_fd=directory)
            try:
                if _identity(os.fstat(fd)) != _identity(before):
                    raise _SourceIntegrity("source_integrity")
                raw = bytearray()
                while len(raw) <= _SELECTOR_BYTES:
                    chunk = os.read(fd, _SELECTOR_BYTES + 1 - len(raw))
                    if not chunk:
                        break
                    raw.extend(chunk)
                if (_identity(os.fstat(fd)) != _identity(before)
                        or _identity(os.stat(name, dir_fd=directory, follow_symlinks=False)) != _identity(before)
                        or _directory_identity(os.fstat(directory)) != _directory_identity(before_dir)
                        or _directory_identity(_HERE.lstat()) != _directory_identity(before_dir)
                        or len(raw) != _SELECTOR_BYTES
                        or hashlib.sha256(raw).hexdigest() != _SELECTOR_SHA256):
                    raise _SourceIntegrity("source_integrity")
            finally:
                os.close(fd)
        finally:
            os.close(directory)
        module = types.ModuleType("_cue_pinned_bound_literal_selector")
        module.__file__ = str(_HERE / name)
        exec(compile(bytes(raw), "<cue_pinned_bound_literal_selector>", "exec"), module.__dict__)
        return module
    except (OSError, SyntaxError):
        raise _SourceIntegrity("source_integrity") from None


def _valid_runs(runs, length):
    if type(runs) is not list:
        return False
    last = -1
    for run in runs:
        if (type(run) is not tuple or len(run) != 2 or any(type(i) is not int for i in run)
                or not last < run[0] < run[1] <= length):
            return False
        last = run[1]
    return True


def _valid_nested(report, reference_digits, candidate_digits, starts):
    # Check only the original closed result envelope and internal status
    # relationships. The pinned v2 comparison alone decides token A/R/U.
    if not _exact_keys(report, _NESTED_KEYS):
        return False
    fixed = ("schema", "state", "reason", "reference_status", "candidate_status", "profile",
             "declared_candidate_digits")
    if any(type(report[key]) is not str for key in fixed):
        return False
    if (report["schema"] != "cue-lab-literal-digit-review/2"
            or report["profile"] != "indic-decimal-v2"
            or report["candidate_status"] != "resolved"
            or report["declared_candidate_digits"] != candidate_digits):
        return False
    ref = report["declared_reference_digits"]
    state, reason, left = report["state"], report["reason"], report["reference_status"]
    if reference_digits not in starts:
        return (ref is None and left == "unsupported-declaration"
                and (state, reason) == ("abstain", "unresolved-token"))
    if type(ref) is not str or ref != reference_digits:
        return False
    if left == "resolved":
        return (state, reason) in (("accept", "same-digit-sequence"),
                                   ("reject", "different-length"), ("reject", "different-digits"))
    return (left in ("empty-token", "over-width", "outside-declared-alphabet")
            and (state, reason) == ("abstain", "unresolved-token"))


def review_source_bound_literal(request):
    """Return fixed safe results, never a sentence verdict or action authority."""
    if not _exact_keys(request, _KEYS):
        return _result("refused_input", "invalid_type")
    ref, rd, raw, expected, start, end, cd = (request[key] for key in _KEYS)
    if (any(type(x) is not str for x in (ref, rd, expected, cd)) or type(raw) is not bytes
            or type(start) is not int or type(end) is not int):
        return _result("refused_input", "invalid_type")
    if not (_DECLARATION.fullmatch(rd) and _DECLARATION.fullmatch(cd)):
        return _result("refused_input", "invalid_declaration")
    if len(expected) != 64 or not _DIGEST.fullmatch(expected):
        return _result("refused_input", "invalid_source_digest")
    if len(ref) > _MAX_INPUT_BYTES - 2 or len(raw) > _MAX_INPUT_BYTES - 2:
        return _result("refused_input", "input_limit")
    try:
        ref_bytes = ref.encode("utf-8", errors="strict")
    except UnicodeEncodeError:
        return _result("refused_input", "invalid_utf8")
    if len(ref_bytes) + len(raw) + 2 > _MAX_INPUT_BYTES:
        return _result("refused_input", "input_limit")
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        return _result("refused_input", "invalid_utf8")
    if any(c in value for value in (ref, text) for c in ("\r", "\n")):
        return _result("refused_input", "invalid_line_framing")
    if not 0 <= start < end <= len(raw):
        return _result("refused_input", "invalid_span_range")
    if hashlib.sha256(raw).hexdigest() != expected:
        return _result("hold", "source_digest_mismatch")
    try:
        scalar_span = (len(raw[:start].decode("utf-8", errors="strict")),
                       len(raw[:end].decode("utf-8", errors="strict")))
        token = raw[start:end].decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        return _result("refused_input", "invalid_span_boundary")
    try:
        selector = _load_selector()
    except _SourceIntegrity:
        return _result("local_failure", "source_integrity")
    except Exception:
        return _result("local_failure", "local_comparison_failure")
    try:
        starts = selector.STARTS
        if type(starts) is not dict:
            raise TypeError("helper")
        if cd not in starts:
            return _result("hold", "unsupported-candidate-declaration")
        zero = starts[cd]
        if type(zero) is not int:
            raise TypeError("helper")
        runs = selector._runs(text)
        if not _valid_runs(runs, len(text)):
            raise ValueError("helper")
        if len(runs) != 1:
            return _result("hold", "no-decimal-run" if not runs else "multiple-decimal-runs")
        if scalar_span != runs[0]:
            return _result("hold", "span_not_complete_run")
        if len(token) > 32:
            return _result("hold", "over-width")
        if any(not zero <= ord(char) < zero + 10 for char in token):
            return _result("hold", "outside-declared-alphabet")
        shaped = selector._shape(text, *scalar_span)
        if type(shaped) is not bool:
            raise TypeError("helper")
        if not shaped:
            return _result("hold", "unsupported-context-shape")
        refusal = selector.SourceIntegrity
        if type(refusal) is not type or not issubclass(refusal, RuntimeError):
            raise TypeError("helper")
        try:
            comparer = selector._load_comparator()
        except refusal:
            return _result("local_failure", "source_integrity")
        if type(comparer) is not types.FunctionType:
            raise TypeError("helper")
        nested = comparer(ref, token, rd, cd)  # supplied slice, exactly one original call.
        if not _valid_nested(nested, rd, cd, starts):
            raise ValueError("helper")
        return _result("review_required", "source_span_verified", nested)
    except Exception:
        return _result("local_failure", "local_comparison_failure")

