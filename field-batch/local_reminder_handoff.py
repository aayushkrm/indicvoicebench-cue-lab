"""Fixed invented reminder draft handoff to a real, temporary local SQLite outbox."""
from __future__ import annotations

from contextlib import closing
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import stat
import sys
import tempfile
import types

HERE = Path(__file__).absolute().parent
TASK_ID = "demo-workshop-reminder-001"
IDS = ("fee", "clock", "date")
VALUES = (8607, 1062, (2032, 9, 6))
READY = "LOCAL_DRAFT_READY_ONLY"
OPT_IN = "--commit-demo-local-draft"
CONTROL_NAME = "local-reminder-controls.json"
CONTROL_SHA = "8c716ddf2aedc4cebd9cc7a14f805d35471e3f811cd8630e11594597366a8385"
SOURCE_PINS = {
    "bound_script_review.py": "69f881bd20d563e7bd959c76d6dd3bc90fc2c17bb06348c5876d5f603c532cbd",
    "script_change_gate.py": "eca93033b64b994e5dbc13b270a30360e6e3e2bb55ed9bbed2f33f77dc15fe77",
    "typed_batch_v2.py": "37567bffe241f3b9b1f1b89ec98d365f138a0e695e10c19129d87331288f1872",
    "voice-pipeline-examples.json": "028d4cd2f08308c280f40b6408caa96f620aabc1362823cca26743075524f1c1",
}
REPORT_PINS = {
    "retained": "4dfe1cbb5d100ed23949fe72b17cc40292c733ba8b4d5464ae9f050af2d56fa3",
    "fee_changed": "493552d2ebca7eb225db0a38dca843f1908ff2e47cd96c2d2215458fcb519d9f",
    "clock_ambiguous": "8f644e1d19e2726102fe6e79b3b8dedd5113f4e9fbd16814904feecef0b6174a",
    "alternate_equivalent": "2905fee146d60a44d2e365172f0cec49f89dc3a7c3c03bd15f6fd97e7ef569c8",
}
USAGE = (b"Usage: python -I -S -B field-batch/local_reminder_handoff.py "
         b"[--commit-demo-local-draft]\n"
         b"Fixed invented written task and temporary local SQLite only. Default: no outbox action row.\n")
COLUMNS = ("task_id, proposed_utf8, proposed_sha256, baseline_sha256, bound_report_sha256, "
           "gate_source_sha256, fee_minor_units, minute_of_day, enrollment_date_iso, state")
SCHEMA = """CREATE TABLE local_draft_outbox (
 task_id TEXT NOT NULL PRIMARY KEY,
 proposed_utf8 BLOB NOT NULL,
 proposed_sha256 TEXT NOT NULL,
 baseline_sha256 TEXT NOT NULL,
 bound_report_sha256 TEXT NOT NULL,
 gate_source_sha256 TEXT NOT NULL,
 fee_minor_units INTEGER NOT NULL,
 minute_of_day INTEGER NOT NULL,
 enrollment_date_iso TEXT NOT NULL,
 state TEXT NOT NULL CHECK(state = 'LOCAL_DRAFT_READY_ONLY')
)"""


class DemoError(ValueError):
    """Fixed local demo failure, never a service or speech verdict."""


def _require(condition, code="demo_integrity"):
    if not condition:
        raise DemoError(code)


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _wire(report):
    return (json.dumps(report, ensure_ascii=True, allow_nan=False, sort_keys=True,
                       separators=(",", ":")) + "\n").encode("ascii")


def _identity(s):
    return (s.st_dev, s.st_ino, s.st_mode, s.st_nlink, s.st_size, s.st_mtime_ns, s.st_ctime_ns)


def _fixed_bytes(name, digest):
    _require(name in (*SOURCE_PINS, CONTROL_NAME), "fixed_source_refusal")
    path = HERE / name
    before_path = path.lstat()
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as fp:
        before = os.fstat(fp.fileno())
        _require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1
                 and 0 < before.st_size <= 65536
                 and _identity(before) == _identity(before_path), "fixed_source_refusal")
        raw = fp.read(65537)
        _require(_identity(before) == _identity(os.fstat(fp.fileno()))
                 == _identity(path.lstat()) and len(raw) == before.st_size
                 and _sha(raw) == digest, "fixed_source_refusal")
    return raw


def _load():
    # The fixture contains literal pins frozen before implementing this demo.
    # Its historical source_manifest identifies the oracle, not the current release.
    controls = json.loads(_fixed_bytes(CONTROL_NAME, CONTROL_SHA))
    _require(controls["schema"] == "cue-lab-reminder-demo-frozen-controls/1"
             and controls["task_id"] == TASK_ID and tuple(controls["required_ids"]) == IDS
             and controls["typed_values"] == {"fee_minor_units": VALUES[0],
                   "clock_minute_of_day": VALUES[1], "date_ymd": list(VALUES[2])})
    captured = {}
    for name, digest in SOURCE_PINS.items():
        _require(controls["reviewed_source"]["field-batch/" + name] == digest)
        captured[name] = _fixed_bytes(name, digest)
    # Execute only the exact captured existing bound wrapper. Its own loader
    # verifies the unchanged original gate and the gate verifies its routes.
    review = types.ModuleType("_cue_fixed_reminder_bound_review")
    review.__file__ = str(HERE / "bound_script_review.py")
    exec(compile(captured["bound_script_review.py"], "<fixed-bound-review>", "exec"),
         review.__dict__)
    _require(callable(review.compare_bound_script_change)
             and issubclass(review.BoundScriptError, ValueError))
    return controls, review


def _request(controls, case_id):
    cases = {x["id"]: x for x in controls["cases"]}
    refusals = {x["id"]: x for x in controls["refusals"]}
    _require(case_id in cases or case_id in refusals)
    case = cases.get(case_id) or refusals[case_id]
    baseline = controls["snapshots"]["baseline"]
    proposed = controls["snapshots"][case["proposed"]]
    request = {
        "baseline_utf8": baseline["utf8_text"].encode("utf-8"),
        "baseline_sha256": baseline["sha256"],
        "proposed_utf8": proposed["utf8_text"].encode("utf-8"),
        "proposed_sha256": proposed["sha256"],
        "required_ids": list(IDS),
        "rows": [dict(deepcopy(row), baseline_span=deepcopy(baseline["spans"][row["id"]]),
                      proposed_span=deepcopy(proposed["spans"][row["id"]]))
                 for row in controls["intent"]],
    }
    # Explicit, fixed negative controls; no caller-supplied values or pin repair.
    if case_id == "stale_snapshot":
        request["proposed_sha256"] = case["supplied_proposed_sha256"]
    elif case_id == "stale_span":
        request["rows"][0]["proposed_span"] = deepcopy(case["supplied_proposed_span"])
    elif case_id == "missing_required_date":
        request["rows"] = request["rows"][:2]
    elif case_id == "wrong_intent_metadata":
        request["rows"][1]["stipulated_minute"] = case["supplied_stipulated_minute"]
    return request


def _intent_matches(controls, request):
    intended = {r["id"]: r for r in controls["intent"]}
    # An omitted row remains the bound review's required-ID refusal, not a
    # guessed field. Incorrect stipulation is rejected before that review.
    return (request["required_ids"] == list(IDS)
            and all({k: v for k, v in row.items() if k not in ("baseline_span", "proposed_span")}
                    == intended.get(row["id"]) for row in request["rows"]))


def _verified_report(report, request):
    """Bind the returned original report to the exact captured task, no rescoring."""
    _require(report["schema"] == "cue-lab-bound-script-change-result/1"
             and report["gate_source_sha256"] == SOURCE_PINS["script_change_gate.py"]
             and report["required_ids"] == list(IDS)
             and report["snapshots"] == {
                 "baseline": {"byte_count": len(request["baseline_utf8"]),
                              "sha256": request["baseline_sha256"]},
                 "proposed": {"byte_count": len(request["proposed_utf8"]),
                              "sha256": request["proposed_sha256"]}}
             and report["bindings"] == [{"id": row["id"], "baseline_span": row["baseline_span"],
                                         "proposed_span": row["proposed_span"]}
                                        for row in request["rows"]])
    gate = report["gate_report"]
    rows = gate["rows"]
    _require(gate["schema"] == "cue-lab-script-change-gate-result/1"
             and tuple(r["id"] for r in rows) == IDS
             and tuple(r["route"] for r in rows) == tuple(r["route"] for r in request["rows"]))
    states = tuple(row["transition"]["proposed"] for row in rows)
    status = gate["proposal_status"]
    _require(all(s in ("ACCEPT", "REJECT", "ABSTAIN") for s in states))
    expected = ("BLOCK_PROPOSED_REJECT" if "REJECT" in states else
                "REVIEW_PROPOSED_ABSTAIN" if "ABSTAIN" in states else
                "ALL_WRITTEN_CHECKS_ACCEPTED")
    _require(status == expected)
    if status == "ALL_WRITTEN_CHECKS_ACCEPTED":
        fee, clock, date = (r["proposed_comparison"]["candidate"][key]
                            for r, key in zip(rows, ("minor_units", "minute_of_day", "ymd")))
        _require(type(fee) is int and type(clock) is int and type(date) is list
                 and all(type(v) is int for v in date)
                 and (fee, clock, tuple(date)) == VALUES)
    return status, states, _sha(_wire(report))


def _connect(path):
    # mode=rw never creates a missing database. The path is from this demo's
    # own freshly created private directory, not supplied by a caller.
    return sqlite3.connect(path.as_uri() + "?mode=rw", uri=True, isolation_level=None)


def _new_db(path):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    os.close(fd)
    conn = _connect(path)
    try:
        conn.execute(SCHEMA)
        info = path.stat()
        _require(stat.S_ISREG(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o600
                 and info.st_nlink == 1)
    except Exception:
        conn.close()
        raise
    return conn


def _rows(conn):
    return conn.execute("SELECT " + COLUMNS + " FROM local_draft_outbox ORDER BY task_id").fetchall()


def _enqueue(conn, record):
    """Actual transaction in the fixed local demo table; no update/overwrite."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        before = _rows(conn)
        if before:
            _require(len(before) == 1 and before[0][0] == TASK_ID, "storage_integrity")
            conn.rollback()
            return "ALREADY_QUEUED" if before == [record] else "CONFLICT"
        conn.execute("INSERT INTO local_draft_outbox (" + COLUMNS + ") VALUES (?,?,?,?,?,?,?,?,?,?)",
                     record)
        _require(_rows(conn) == [record], "storage_integrity")
        conn.commit()
        return READY
    except Exception:
        if conn.in_transaction:
            conn.rollback()
        raise


def _attempt(conn, controls, review, case_id, consent):
    _require(type(consent) is bool)
    request = _request(controls, case_id)
    before = _rows(conn)
    row = {"case": case_id, "consent": consent, "before": len(before),
           "gate": "NOT_RUN", "states": None, "binding_error": None,
           "proposal_sha256": None, "bound_report_sha256": None}
    if not _intent_matches(controls, request):
        outcome = "HOLD_INTENT_MISMATCH"
    else:
        try:
            # One original bound review of captured exact bytes, not a pasted
            # or mocked result. Original bind refusals never load the gate.
            report = review.compare_bound_script_change(**request)
        except review.BoundScriptError as exc:
            code = exc.args[0]
            _require(code in ("snapshot_digest_mismatch", "span_digest_mismatch",
                              "required_ids_mismatch"), "bound_review_failure")
            row["binding_error"] = code
            outcome = "HOLD_BINDING"
        else:
            status, states, digest = _verified_report(report, request)
            # This regression pin is an additional guard for the fixed demo, not
            # the decision oracle or permission to write.
            _require(REPORT_PINS.get(case_id) == digest, "report_integrity")
            letters = {"ACCEPT": "A", "REJECT": "R", "ABSTAIN": "U"}
            row.update(gate=status, states="/".join(letters[s] for s in states),
                       proposal_sha256=request["proposed_sha256"], bound_report_sha256=digest)
            if status == "BLOCK_PROPOSED_REJECT":
                outcome = "HOLD_CORRECTION"
            elif status == "REVIEW_PROPOSED_ABSTAIN":
                outcome = "HOLD_AMBIGUITY"
            elif not consent:
                outcome = "HOLD_NO_LOCAL_CONSENT"
            else:
                record = (TASK_ID, request["proposed_utf8"], request["proposed_sha256"],
                          request["baseline_sha256"], digest, SOURCE_PINS["script_change_gate.py"],
                          VALUES[0], VALUES[1], "%04d-%02d-%02d" % VALUES[2], READY)
                outcome = _enqueue(conn, record)
    after = _rows(conn)
    if outcome == READY:
        _require(not before and after == [record], "storage_integrity")
    else:
        _require(after == before, "storage_integrity")
    row.update(after=len(after), outcome=outcome)
    return row


def _run_demo(consent):
    controls, review = _load()
    _require(type(consent) is bool)
    steps = []
    # Fixed POSIX temporary storage, no caller-selected location or existing DB.
    with tempfile.TemporaryDirectory(prefix="cue-reminder-local-", dir="/tmp") as name:
        directory = Path(name)
        _require(stat.S_IMODE(directory.stat().st_mode) == 0o700)
        path = directory / "draft.sqlite3"
        with closing(_new_db(path)) as conn:
            for case in ("fee_changed", "clock_ambiguous", "stale_snapshot", "stale_span",
                         "missing_required_date", "wrong_intent_metadata"):
                steps.append(_attempt(conn, controls, review, case, consent))
            steps.append(_attempt(conn, controls, review, "retained", False))
            _require(not _rows(conn))
            if consent:
                steps.append(_attempt(conn, controls, review, "retained", True))
            committed = _rows(conn)
            _require(len(committed) == int(consent))
        # Query the real persisted file after closing the writer.
        with closing(_connect(path)) as conn:
            reopened = _rows(conn)
            _require(reopened == committed, "storage_integrity")
            if consent:
                retained = controls["snapshots"]["retained"]
                _require(reopened[0][1] == retained["utf8_text"].encode("utf-8")
                         and _sha(reopened[0][1]) == reopened[0][2] == retained["sha256"]
                         and reopened[0][4] == REPORT_PINS["retained"], "storage_integrity")
                proposed_sha, bound_sha = reopened[0][2], reopened[0][4]
                steps.append(_attempt(conn, controls, review, "retained", True))
                steps.append(_attempt(conn, controls, review, "alternate_equivalent", True))
                steps.append(_attempt(conn, controls, review, "fee_changed", True))
            else:
                proposed_sha = bound_sha = None
            _require(_rows(conn) == reopened, "storage_integrity")
        expected = ["HOLD_CORRECTION", "HOLD_AMBIGUITY", "HOLD_BINDING", "HOLD_BINDING",
                    "HOLD_BINDING", "HOLD_INTENT_MISMATCH", "HOLD_NO_LOCAL_CONSENT"]
        if consent:
            expected += [READY, "ALREADY_QUEUED", "CONFLICT", "HOLD_CORRECTION"]
        _require([r["outcome"] for r in steps] == expected)
        result = {"steps": steps, "reopened_count": len(reopened),
                  "reopened_exact": True, "payload_bytes": len(reopened[0][1]) if reopened else 0,
                  "proposed_sha256": proposed_sha,
                  "bound_report_sha256": bound_sha}
    _require(not directory.exists(), "cleanup_failure")
    return result


def _render(result, consent):
    lines = ["CUE LAB | LOCAL REMINDER DRAFT HANDOFF",
             "Invented written task: INR 86.07 | 17:42 | 2032-09-06",
             "Actual temporary SQLite state; no speech, provider or external action.",
             "A=accepted written field; R=rejected; U=unresolved.",
             "Local demo opt-in: " + ("yes" if consent else "no (preview)"),
             "",
             "CASE                    WRITTEN STATES   CONSENT   ROWS    OUTCOME",
             "--------------------------------------------------------------------------"]
    for row in result["steps"]:
        lines.append(f'{row["case"]:<23} {row["states"] or "NOT RUN":<16} '
                     f'{"yes" if row["consent"] else "no":<9} {row["before"]}->{row["after"]:<4}   '
                     f'{row["outcome"]}')
        if row["binding_error"]:
            lines.append("  binding refused: " + row["binding_error"])
    lines += ["", f'SQLite close/reopen within this run: {result["reopened_count"]} exact action row(s).']
    if consent:
        lines += [f'Stored payload: {result["payload_bytes"]} bytes, exact captured UTF-8 match.',
                  "Stored exact proposed SHA-256: " + result["proposed_sha256"],
                  "Stored bound-report SHA-256:   " + result["bound_report_sha256"]]
    lines += ["Private temporary database removed. No real send, payment or booking authorized."]
    return ("\n".join(lines) + "\n").encode("ascii")


def _emit(data):
    if sys.stdout is None or os.write(1, data) != len(data):
        raise OSError("report output unavailable")


def _error(message, code):
    try:
        if sys.stderr is not None:
            os.write(2, message)
    except OSError:
        pass
    return code


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv not in ([], [OPT_IN], ["--help"]):
        return _error(b"invalid_local_reminder_arguments\n", 2)
    try:
        if argv == ["--help"]:
            _emit(USAGE)
        else:
            consent = argv == [OPT_IN]
            _emit(_render(_run_demo(consent), consent))
    except (DemoError, OSError, sqlite3.Error):
        return _error(b"local_reminder_demo_failed; no automatic retry\n", 3)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
