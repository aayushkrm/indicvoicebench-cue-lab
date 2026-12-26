"""Narrow, opt-in local workshop draft storage using the pinned written gate."""
from __future__ import annotations

from contextlib import ExitStack
from datetime import date
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import types

SCHEMA_SQL = """CREATE TABLE cue_local_reminder_drafts_v1 (
 task_id TEXT NOT NULL PRIMARY KEY,
 proposed_utf8 BLOB NOT NULL,
 intent_sha256 TEXT NOT NULL,
 baseline_sha256 TEXT NOT NULL,
 proposed_sha256 TEXT NOT NULL,
 bound_report_sha256 TEXT NOT NULL,
 gate_source_sha256 TEXT NOT NULL,
 fee_minor_units INTEGER NOT NULL,
 minute_of_day INTEGER NOT NULL,
 enrollment_date_iso TEXT NOT NULL,
 state TEXT NOT NULL CHECK(state='LOCAL_DRAFT_READY_ONLY')
) STRICT
"""
_TABLE = "cue_local_reminder_drafts_v1"
_COLUMNS = ("task_id, proposed_utf8, intent_sha256, baseline_sha256, proposed_sha256, "
            "bound_report_sha256, gate_source_sha256, fee_minor_units, minute_of_day, "
            "enrollment_date_iso, state")
_SELECT = "SELECT " + _COLUMNS + " FROM main.cue_local_reminder_drafts_v1 WHERE task_id=?"
_INSERT = ("INSERT INTO main.cue_local_reminder_drafts_v1 (" + _COLUMNS +
           ") VALUES (?,?,?,?,?,?,?,?,?,?,?)")
_READY = "LOCAL_DRAFT_READY_ONLY"
_IDS = ("fee", "clock", "date")
_ROUTES = ("inr_numeric_to_words", "hindi_tagged_clock", "civil_date")
_PREFIX = ("The booking fee is ", "कार्यशाला का आरंभ समय ", "Workshop enrollment date ")
_CONTEXT = ("booking", "workshop", "workshop_enrollment")
_TRACE_SCHEMA = ("ivb-inr-word-field-comparison/1", "ivb-hindi-machine-clock-comparison/1",
                 "cue-lab-civil-date-comparison/1")
_VALUE_KEYS = ("minor_units", "minute_of_day", "ymd")
_INTENT_KEYS = ("schema", "task_id", "required_ids", "rows", "typed_values")
_CONSENT_KEYS = ("schema", "scope", "task_id", "intent_sha256", "baseline_sha256",
                 "proposed_sha256", "bound_report_sha256")
_DECISIONS = ("ACCEPT", "REJECT", "ABSTAIN")
_BOUND_SHA = "69f881bd20d563e7bd959c76d6dd3bc90fc2c17bb06348c5876d5f603c532cbd"
_GATE_SHA = "eca93033b64b994e5dbc13b270a30360e6e3e2bb55ed9bbed2f33f77dc15fe77"
_ROOT = Path(__file__).absolute().parent.parent
_DIGEST = re.compile(r"[0-9a-f]{64}", re.ASCII)
_TASK = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", re.ASCII)


class _Refusal(ValueError):
    """Fixed adapter outcome, not a comparator verdict."""


def _check(condition, outcome="REFUSED_INPUT"):
    if not condition:
        raise _Refusal(outcome)


def _keys(value, keys):
    return (type(value) is dict and len(value) == len(keys)
            and all(type(key) is str for key in value) and set(value) == set(keys))


def _digest(value):
    return type(value) is str and len(value) == 64 and _DIGEST.fullmatch(value) is not None


def _task(value):
    return type(value) is str and 1 <= len(value) <= 64 and _TASK.fullmatch(value) is not None


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _wire(value):
    return (json.dumps(value, ensure_ascii=True, allow_nan=False, sort_keys=True,
                       separators=(",", ":")) + "\n").encode("ascii")


def _ymd(value):
    _check(type(value) is list and len(value) == 3 and all(type(x) is int for x in value))
    triple = tuple(value)
    try:
        date(*triple)
    except (ValueError, OverflowError):
        raise _Refusal("REFUSED_INPUT") from None
    return triple


def _text(value):
    _check(type(value) is str and 1 <= len(value) <= 2048)
    _check(not any(x in value for x in ("\n", "\r", "\x00", "\ufeff")))
    try:
        value.encode("utf-8", errors="strict")
    except UnicodeEncodeError:
        raise _Refusal("REFUSED_INPUT") from None
    return value


def _capture_intent(intent, expected):
    _check(_keys(intent, _INTENT_KEYS) and _digest(expected))
    _check(type(intent["schema"]) is str and intent["schema"] == "cue-lab-reminder-intent/1"
           and _task(intent["task_id"]))
    ids, values, rows = intent["required_ids"], intent["typed_values"], intent["rows"]
    _check(type(ids) is list and len(ids) == 3 and all(type(x) is str for x in ids))
    _check(tuple(ids) == _IDS, "HOLD_INTENT_MISMATCH")
    _check(_keys(values, ("fee_minor_units", "clock_minute_of_day", "date_ymd")))
    fee, minute, ymd = values["fee_minor_units"], values["clock_minute_of_day"], _ymd(values["date_ymd"])
    _check(type(fee) is int and 0 <= fee <= 99_999_999_999
           and type(minute) is int and 0 <= minute <= 1439)
    _check(type(rows) is list and len(rows) == 3)
    captured = []
    for i, row in enumerate(rows):
        extra = () if i == 0 else (("stipulated_minute",) if i == 1 else ("stipulated_date",))
        _check(_keys(row, ("id", "route", "reference") + extra)
               and type(row["id"]) is str and type(row["route"]) is str)
        _check((row["id"], row["route"]) == (_IDS[i], _ROUTES[i]), "HOLD_INTENT_MISMATCH")
        reference = _text(row["reference"])
        _check(reference.startswith(_PREFIX[i]), "HOLD_INTENT_MISMATCH")
        fixed = {"id": _IDS[i], "route": _ROUTES[i], "reference": reference}
        if i == 1:
            _check(type(row["stipulated_minute"]) is int and 0 <= row["stipulated_minute"] <= 1439)
            _check(row["stipulated_minute"] == minute, "HOLD_INTENT_MISMATCH")
            fixed["stipulated_minute"] = minute
        elif i == 2:
            _check(_ymd(row["stipulated_date"]) == ymd, "HOLD_INTENT_MISMATCH")
            fixed["stipulated_date"] = list(ymd)
        captured.append(fixed)
    sealed = {"schema": "cue-lab-reminder-intent/1", "task_id": intent["task_id"],
              "required_ids": list(_IDS), "rows": captured,
              "typed_values": {"fee_minor_units": fee, "clock_minute_of_day": minute,
                               "date_ymd": list(ymd)}}
    _check(_sha(_wire(sealed)) == expected, "HOLD_INTENT_MISMATCH")
    return sealed["task_id"], captured, (fee, minute, ymd)


def _capture_snapshot(raw, digest, spans):
    _check(type(raw) is bytes and 1 <= len(raw) <= 65536 and _digest(digest))
    _check(_sha(raw) == digest, "HOLD_BINDING")
    try:
        raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        raise _Refusal("REFUSED_INPUT") from None
    _check(not any(x in raw for x in (b"\r", b"\x00", b"\xef\xbb\xbf")), "HOLD_LAYOUT")
    lines = raw.split(b"\n")
    _check(len(lines) == 4 and lines[-1] == b"" and all(lines[:3]), "HOLD_LAYOUT")
    _check(_keys(spans, _IDS))
    selected, captured = [], {}
    pos = 0
    for rid, prefix, line in zip(_IDS, _PREFIX, lines):
        text = line.decode("utf-8")
        _check(len(text) <= 2048)
        _check(text.startswith(prefix), "HOLD_LAYOUT")
        span = spans[rid]
        _check(_keys(span, ("start_byte", "end_byte", "sha256"))
               and type(span["start_byte"]) is int and type(span["end_byte"]) is int
               and _digest(span["sha256"]))
        end = pos + len(line)
        _check((span["start_byte"], span["end_byte"], span["sha256"]) ==
               (pos, end, _sha(line)), "HOLD_BINDING")
        captured[rid] = {"start_byte": pos, "end_byte": end, "sha256": span["sha256"]}
        selected.append(text)
        pos = end + 1
    return tuple(selected), captured


def _capture_consent(consent):
    # Capture only the exact closed assertion; invalid assertions are never
    # forwarded, persisted or reflected, and no assertion is derived here.
    if consent is None:
        return None
    if (_keys(consent, _CONSENT_KEYS)
            and type(consent["schema"]) is str and consent["schema"] == "cue-lab-local-reminder-consent/1"
            and type(consent["scope"]) is str and consent["scope"] == "LOCAL_DRAFT_ONLY"
            and _task(consent["task_id"])
            and all(_digest(consent[k]) for k in _CONSENT_KEYS[3:])):
        return {key: consent[key] for key in _CONSENT_KEYS}
    return False


def _file_id(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_nlink, info.st_size,
            info.st_mtime_ns, info.st_ctime_ns)


def _dir_id(info):
    return info.st_dev, info.st_ino, info.st_mode


def _load_bound():
    # Descriptor-relative exact captured original source. The untouched bound
    # reviewer independently pins its own gate; that gate pins v2 and its routes.
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    name = "bound_script_review.py"
    with ExitStack() as stack:
        root_info = _ROOT.lstat()
        root = os.open(_ROOT, flags)
        stack.callback(os.close, root)
        _check(_dir_id(os.fstat(root)) == _dir_id(root_info), "LOCAL_FAILURE")
        before_dir = os.stat("field-batch", dir_fd=root, follow_symlinks=False)
        directory = os.open("field-batch", flags, dir_fd=root)
        stack.callback(os.close, directory)
        _check(_dir_id(os.fstat(directory)) == _dir_id(before_dir), "LOCAL_FAILURE")
        before = os.stat(name, dir_fd=directory, follow_symlinks=False)
        _check(stat.S_ISREG(before.st_mode) and before.st_nlink == 1 and
               0 < before.st_size <= 32768, "LOCAL_FAILURE")
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
                     dir_fd=directory)
        stack.callback(os.close, fd)
        _check(_file_id(os.fstat(fd)) == _file_id(before), "LOCAL_FAILURE")
        data = bytearray()
        while len(data) <= 32768:
            block = os.read(fd, min(8192, 32769 - len(data)))
            if not block:
                break
            data.extend(block)
        _check(len(data) == before.st_size and _sha(data) == _BOUND_SHA
               and _file_id(os.fstat(fd)) == _file_id(before)
               and _file_id(os.stat(name, dir_fd=directory, follow_symlinks=False)) == _file_id(before)
               and _dir_id(os.stat("field-batch", dir_fd=root, follow_symlinks=False)) == _dir_id(before_dir)
               and _dir_id(_ROOT.lstat()) == _dir_id(root_info), "LOCAL_FAILURE")
    module = types.ModuleType("_cue_pinned_reminder_bound")
    module.__file__ = str(_ROOT / "field-batch" / name)
    exec(compile(bytes(data), "<cue_pinned_reminder_bound>", "exec"), module.__dict__)
    _check(type(module.compare_bound_script_change) is types.FunctionType, "LOCAL_FAILURE")
    return module.compare_bound_script_change


def _review_once(request):
    return _load_bound()(**request)


def _typed(value, i):
    if i == 2:
        _check(type(value) is list and len(value) == 3 and all(type(x) is int for x in value),
               "LOCAL_FAILURE")
        return tuple(value)
    _check(type(value) is int, "LOCAL_FAILURE")
    return value


def _report_identity(report, request):
    _check(_keys(report, ("schema", "snapshots", "required_ids", "bindings", "gate_source_sha256",
                          "gate_report"))
           and report["schema"] == "cue-lab-bound-script-change-result/1"
           and report["gate_source_sha256"] == _GATE_SHA and report["required_ids"] == list(_IDS)
           and report["snapshots"] == {
               side: {"byte_count": len(request[side + "_utf8"]), "sha256": request[side + "_sha256"]}
               for side in ("baseline", "proposed")}
           and report["bindings"] == [
               {"id": r["id"], "baseline_span": r["baseline_span"], "proposed_span": r["proposed_span"]}
               for r in request["rows"]], "LOCAL_FAILURE")
    gate = report["gate_report"]
    _check(_keys(gate, ("schema", "proposal_status", "rows", "route_transitions"))
           and gate["schema"] == "cue-lab-script-change-gate-result/1"
           and type(gate["rows"]) is list and len(gate["rows"]) == 3, "LOCAL_FAILURE")
    old, new = [], []
    for i, row in enumerate(gate["rows"]):
        _check(_keys(row, ("id", "route", "baseline_comparison", "proposed_comparison",
                           "transition", "flags"))
               and (row["id"], row["route"]) == (_IDS[i], _ROUTES[i]), "LOCAL_FAILURE")
        states = []
        for side in ("baseline", "proposed"):
            trace = row[side + "_comparison"]
            _check(type(trace) is dict and trace.get("schema") == _TRACE_SCHEMA[i]
                   and type(trace.get("decision")) is str and trace["decision"] in _DECISIONS
                   and type(trace.get("reference")) is dict and type(trace.get("candidate")) is dict,
                   "LOCAL_FAILURE")
            if i == 0:
                _check(trace.get("mode") == "numeric_reference_to_words", "LOCAL_FAILURE")
            elif i == 1:
                _check(type(trace.get("stipulated_minute")) is int and
                       trace["stipulated_minute"] == request["rows"][i]["stipulated_minute"], "LOCAL_FAILURE")
            else:
                _check(trace.get("stipulated_date") == request["rows"][i]["stipulated_date"], "LOCAL_FAILURE")
            states.append(trace["decision"])
        _check(row["transition"] == dict(zip(("baseline", "proposed"), states)), "LOCAL_FAILURE")
        old.append(states[0])
        new.append(states[1])
    status = ("BLOCK_PROPOSED_REJECT" if "REJECT" in new else
              "REVIEW_PROPOSED_ABSTAIN" if "ABSTAIN" in new else "ALL_WRITTEN_CHECKS_ACCEPTED")
    _check(gate["proposal_status"] == status, "LOCAL_FAILURE")
    return status, old, new


def _review_values(report, values):
    # A comparator decision alone is not consent or independent intent. Check
    # both references and both candidate traces, including exact role context.
    for i, row in enumerate(report["gate_report"]["rows"]):
        for side in ("baseline", "proposed"):
            trace = row[side + "_comparison"]
            reference, candidate = trace["reference"], trace["candidate"]
            _check(reference.get("context") == _CONTEXT[i] and reference.get("supported") is True
                   and _typed(reference.get(_VALUE_KEYS[i]), i) == values[i], "HOLD_INTENT_MISMATCH")
            _check(candidate.get("context") == _CONTEXT[i], "HOLD_BINDING")
            _check(type(candidate.get("supported")) is bool, "LOCAL_FAILURE")
            if trace["decision"] == "ACCEPT":
                _check(candidate["supported"] is True and
                       _typed(candidate.get(_VALUE_KEYS[i]), i) == values[i], "HOLD_INTENT_MISMATCH")


def _result(outcome, review=None, delta=0):
    status, baseline, proposed = review or ("NOT_RUN", None, None)
    return {"schema": "cue-lab-local-reminder-draft-result/1", "outcome": outcome,
            "gate_status": status, "baseline_states": baseline, "proposed_states": proposed,
            "row_delta": delta}


def _connection_profile(conn):
    _check(type(conn) is sqlite3.Connection and hasattr(sqlite3, "LEGACY_TRANSACTION_CONTROL"),
           "REFUSED_CONNECTION")
    try:
        active = conn.in_transaction
        legacy = conn.autocommit == sqlite3.LEGACY_TRANSACTION_CONTROL
        standard = conn.isolation_level is None and conn.row_factory is None and conn.text_factory is str
    except Exception:
        raise _Refusal("REFUSED_CONNECTION") from None
    _check(not active, "REFUSED_ACTIVE_TRANSACTION")
    _check(legacy and standard, "REFUSED_CONNECTION")


def _storage_profile(conn):
    # No DDL, PRAGMA writes, path use or additional schema permission. Inspect
    # only fixed metadata of the caller's trusted dedicated on-disk database.
    try:
        dbs = conn.execute("PRAGMA database_list").fetchall()
        _check(len(dbs) in (1, 2) and dbs[0][:2] == (0, "main")
               and type(dbs[0][2]) is str and bool(dbs[0][2])
               and (len(dbs) == 1 or dbs[1] == (1, "temp", "")), "REFUSED_STORAGE_PROFILE")
        for sql, expected in (("PRAGMA main.journal_mode", "delete"), ("PRAGMA main.synchronous", 2),
                              ("PRAGMA trusted_schema", 0), ("PRAGMA writable_schema", 0),
                              ("PRAGMA ignore_check_constraints", 0)):
            _check(conn.execute(sql).fetchall() == [(expected,)], "REFUSED_STORAGE_PROFILE")
        found = conn.execute("SELECT type,name,tbl_name,sql FROM main.sqlite_schema ORDER BY type,name").fetchall()
        _check(found == [("index", "sqlite_autoindex_cue_local_reminder_drafts_v1_1", _TABLE, None),
                         ("table", _TABLE, _TABLE, SCHEMA_SQL)], "REFUSED_STORAGE_PROFILE")
        _check(conn.execute("SELECT name FROM temp.sqlite_schema LIMIT 1").fetchone() is None,
               "REFUSED_STORAGE_PROFILE")
    except _Refusal:
        raise
    except Exception:
        raise _Refusal("REFUSED_STORAGE_PROFILE") from None


def _rollback(conn):
    try:
        conn.execute("ROLLBACK")
        return not conn.in_transaction
    except Exception:
        return False


def _store(conn, record):
    # These are the adapter's own literal transactions only. COMMIT failure
    # with a still-active transaction gets one rollback; a failed/uncertain
    # rollback or a COMMIT error after the transaction ends is unconfirmed.
    committing = False
    try:
        conn.execute("BEGIN IMMEDIATE")
        _check(conn.in_transaction, "LOCAL_FAILURE")
        _storage_profile(conn)
        found = conn.execute(_SELECT, (record[0],)).fetchone()
        if found is not None:
            outcome = "ALREADY_QUEUED" if found == record else "CONFLICT"
            return (outcome, 0) if _rollback(conn) else ("STORAGE_UNCONFIRMED", None)
        conn.execute(_INSERT, record)
        _check(conn.execute(_SELECT, (record[0],)).fetchone() == record, "LOCAL_FAILURE")
        committing = True
        conn.execute("COMMIT")
        return ("STORAGE_UNCONFIRMED", None) if conn.in_transaction else (_READY, 1)
    except Exception:
        try:
            active = conn.in_transaction
        except Exception:
            return "STORAGE_UNCONFIRMED", None
        if active:
            return ("LOCAL_FAILURE", 0) if _rollback(conn) else ("STORAGE_UNCONFIRMED", None)
        return ("STORAGE_UNCONFIRMED", None) if committing else ("LOCAL_FAILURE", 0)


def store_reviewed_reminder_draft(*, connection, intent, expected_intent_sha256, baseline_utf8,
                                 baseline_sha256, proposed_utf8, proposed_sha256,
                                 baseline_spans, proposed_spans, consent):
    """Return a fixed local-only result; no path, delivery API or supplied report."""
    review = None
    try:
        _connection_profile(connection)
        task_id, rows, values = _capture_intent(intent, expected_intent_sha256)
        baseline_text, left = _capture_snapshot(baseline_utf8, baseline_sha256, baseline_spans)
        proposed_text, right = _capture_snapshot(proposed_utf8, proposed_sha256, proposed_spans)
        _check(sum(2 * len(r["reference"]) + len(a) + len(b)
                   for r, a, b in zip(rows, baseline_text, proposed_text)) <= 65536)
        approval = _capture_consent(consent)
        request = {"baseline_utf8": baseline_utf8, "baseline_sha256": baseline_sha256,
                   "proposed_utf8": proposed_utf8, "proposed_sha256": proposed_sha256,
                   "required_ids": list(_IDS),
                   "rows": [dict(row, baseline_span=left[row["id"]], proposed_span=right[row["id"]])
                            for row in rows]}
        _storage_profile(connection)
        report = _review_once(request)
        review = _report_identity(report, request)
        _review_values(report, values)
        if review[1] != ["ACCEPT"] * 3:
            return _result("HOLD_BASELINE", review)
        if review[0] == "BLOCK_PROPOSED_REJECT":
            return _result("HOLD_CORRECTION", review)
        if review[0] == "REVIEW_PROPOSED_ABSTAIN":
            return _result("HOLD_AMBIGUITY", review)
        if approval is None:
            return _result("HOLD_NO_LOCAL_CONSENT", review)
        report_sha = _sha(_wire(report))
        exact = {"schema": "cue-lab-local-reminder-consent/1", "scope": "LOCAL_DRAFT_ONLY",
                 "task_id": task_id, "intent_sha256": expected_intent_sha256,
                 "baseline_sha256": baseline_sha256, "proposed_sha256": proposed_sha256,
                 "bound_report_sha256": report_sha}
        _check(approval == exact, "HOLD_CONSENT_MISMATCH")
        record = (task_id, proposed_utf8, expected_intent_sha256, baseline_sha256, proposed_sha256,
                  report_sha, _GATE_SHA, values[0], values[1], date(*values[2]).isoformat(), _READY)
    except _Refusal as error:
        return _result(error.args[0], review)
    except Exception:
        return _result("LOCAL_FAILURE", review)
    outcome, delta = _store(connection, record)
    return _result(outcome, review, delta)

