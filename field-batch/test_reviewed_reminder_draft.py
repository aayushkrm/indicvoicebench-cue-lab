"""Frozen authored controls and real private SQLite qualification (no external action)."""
from contextlib import closing
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import runpy
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

import reviewed_reminder_draft as draft

HERE = Path(__file__).absolute().parent
RAW = (HERE / "reusable-reminder-controls.json").read_bytes()
CONTROLS = json.loads(RAW)
CASES = {case["id"]: case for case in CONTROLS["cases"]}
IDS = ("fee", "clock", "date")
GATE_SHA = "eca93033b64b994e5dbc13b270a30360e6e3e2bb55ed9bbed2f33f77dc15fe77"
COLS = ("task_id, proposed_utf8, intent_sha256, baseline_sha256, proposed_sha256, "
        "bound_report_sha256, gate_source_sha256, fee_minor_units, minute_of_day, enrollment_date_iso, state")
ALL_A = ["ACCEPT"] * 3


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def wire(value):
    return (json.dumps(value, ensure_ascii=True, allow_nan=False, sort_keys=True,
                       separators=(",", ":")) + "\n").encode("ascii")


def kwargs(case_id, consent=True):
    case = CASES[case_id]
    intent = CONTROLS["intents"][case["intent"]]
    result = {"intent": deepcopy(intent["record"]), "expected_intent_sha256": intent["sha256"],
              "consent": deepcopy(case["hypothetical_local_consent"]) if consent else None}
    for side in ("baseline", "proposed"):
        b = case[side]
        result.update({side + "_utf8": b["utf8_text"].encode("utf-8"),
                       side + "_sha256": b["sha256"], side + "_spans": deepcopy(b["spans"])})
    return result


def bound_request(value):
    return dict(baseline_utf8=value["baseline_utf8"], baseline_sha256=value["baseline_sha256"],
                proposed_utf8=value["proposed_utf8"], proposed_sha256=value["proposed_sha256"],
                required_ids=list(IDS), rows=[
                    dict(row, baseline_span=value["baseline_spans"][row["id"]],
                         proposed_span=value["proposed_spans"][row["id"]])
                    for row in value["intent"]["rows"]])


def expected_record(case_id):
    c = CASES[case_id]
    i = CONTROLS["intents"][c["intent"]]
    v = i["record"]["typed_values"]
    return (i["record"]["task_id"], c["proposed"]["utf8_text"].encode("utf-8"), i["sha256"],
            c["baseline"]["sha256"], c["proposed"]["sha256"], c["expected_old_bound_sha256"],
            GATE_SHA, v["fee_minor_units"], v["clock_minute_of_day"],
            "%04d-%02d-%02d" % tuple(v["date_ymd"]), "LOCAL_DRAFT_READY_ONLY")


def profile(path, init=False, factory=sqlite3.Connection):
    conn = sqlite3.connect(path, isolation_level=None, autocommit=sqlite3.LEGACY_TRANSACTION_CONTROL,
                           timeout=0, factory=factory)
    try:
        conn.execute("PRAGMA main.journal_mode=DELETE")
        conn.execute("PRAGMA main.synchronous=FULL")
        conn.execute("PRAGMA trusted_schema=OFF")
        conn.execute("PRAGMA writable_schema=OFF")
        conn.execute("PRAGMA ignore_check_constraints=OFF")
        if init:
            conn.execute(draft.SCHEMA_SQL)
        return conn
    except Exception:
        conn.close()
        raise


def rows(conn):
    return conn.execute("SELECT " + COLS + " FROM main.cue_local_reminder_drafts_v1 ORDER BY task_id").fetchall()


def repin_snapshot(value, side, data):
    # Test-only caller re-stipulates an intentionally altered exact artifact.
    value[side + "_utf8"] = data
    value[side + "_sha256"] = sha(data)
    segments = data.split(b"\n")
    pos = 0
    result = {}
    for rid, segment in zip(IDS, segments):
        result[rid] = {"start_byte": pos, "end_byte": pos + len(segment), "sha256": sha(segment)}
        pos += len(segment) + 1
    value[side + "_spans"] = result


class ReviewDraftTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="cue-reviewed-local-")
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "caller.sqlite3"
        self.conn = profile(self.path, init=True)
        self.addCleanup(self.conn.close)

    def verify(self, actual, outcome, delta=0, case_id=None):
        expected = {"schema": "cue-lab-local-reminder-draft-result/1", "outcome": outcome,
                    "row_delta": delta, "gate_status": "NOT_RUN",
                    "baseline_states": None, "proposed_states": None}
        if case_id is not None:
            c = CASES[case_id]
            expected.update(gate_status=c["expected_old_status"],
                            baseline_states=c["expected_old_baseline_states"],
                            proposed_states=c["expected_old_proposed_states"])
        self.assertEqual(actual, expected)
        self.assertEqual(set(actual), set(expected))

    def call(self, case_id, outcome, delta=0, consent=True, conn=None):
        value = kwargs(case_id, consent)
        actual = draft.store_reviewed_reminder_draft(connection=self.conn if conn is None else conn, **value)
        self.verify(actual, outcome, delta, case_id)
        return actual

    def test_01_frozen_old_bound_and_direct_oracles(self):
        self.assertEqual(sha(RAW), "29f285967c387c2ca85921fe5a1130130c4d1879aec7398d413324353ef41a87")
        for path, digest in CONTROLS["source_pins"].items():
            if path != "MANIFEST.sha256":  # Historical base pin, not this new release.
                self.assertEqual(sha((HERE.parent / path).read_bytes()), digest)
        review = runpy.run_path(str(HERE / "bound_script_review.py"))["compare_bound_script_change"]
        direct = runpy.run_path(str(HERE / "script_change_gate.py"))["compare_script_change_gate"]
        for cid, c in CASES.items():
            with self.subTest(case=cid):
                v = kwargs(cid)
                self.assertEqual(sha(wire(v["intent"])), v["expected_intent_sha256"])
                for side in ("baseline", "proposed"):
                    raw = v[side + "_utf8"]
                    self.assertEqual((len(raw), sha(raw)), (c[side]["byte_count"], c[side]["sha256"]))
                    self.assertEqual(raw[-1:], b"\n")
                    pos = 0
                    for rid, line in zip(IDS, raw.split(b"\n")[:-1]):
                        self.assertEqual(v[side + "_spans"][rid],
                                         {"start_byte": pos, "end_byte": pos + len(line), "sha256": sha(line)})
                        pos += len(line) + 1
                    self.assertEqual(pos, len(raw))
                original = review(**bound_request(v))
                gate_input = {"schema": "cue-lab-script-change-gate-input/1",
                              "rows": [dict(row, baseline=a, proposed=b) for row, a, b in zip(
                                  v["intent"]["rows"], c["baseline"]["utf8_text"].splitlines(),
                                  c["proposed"]["utf8_text"].splitlines())]}
                direct_report = direct(gate_input)
                self.assertEqual(original["gate_report"], direct_report)
                self.assertEqual(sha(wire(original)), c["expected_old_bound_sha256"])
                self.assertEqual(sha(wire(direct_report)), c["expected_old_direct_sha256"])
                self.assertEqual(direct_report["proposal_status"], c["expected_old_status"])
                self.assertEqual([r["transition"]["baseline"] for r in direct_report["rows"]],
                                 c["expected_old_baseline_states"])
                self.assertEqual([r["transition"]["proposed"] for r in direct_report["rows"]],
                                 c["expected_old_proposed_states"])
                with patch.object(draft, "_load_bound", wraps=draft._load_bound) as load:
                    with patch.object(draft, "_review_once", wraps=draft._review_once) as once:
                        outcome = {"A-fee-changed": "HOLD_CORRECTION", "A-date-changed": "HOLD_CORRECTION",
                                   "A-clock-ambiguous": "HOLD_AMBIGUITY",
                                   "A-baseline-reject": "HOLD_BASELINE"}.get(cid, "HOLD_NO_LOCAL_CONSENT")
                        self.call(cid, outcome, consent=False)
                        self.assertEqual((load.call_count, once.call_count), (1, 1))
        self.assertEqual(rows(self.conn), [])

    def test_02_good_without_independent_consent(self):
        for cid in ("A-retained", "B-retained"):
            self.call(cid, "HOLD_NO_LOCAL_CONSENT", consent=False)
        self.assertEqual(rows(self.conn), [])

    def test_03_real_two_rows_close_reopen_exact(self):
        stored = self.conn.execute("SELECT sql FROM main.sqlite_schema WHERE type='table'").fetchone()[0]
        self.assertEqual(stored, draft.SCHEMA_SQL)
        self.assertEqual(len(stored), 447)
        self.assertEqual(sha(stored.encode("ascii")), "9fa9930135c095386157da7bede7bf1561fd0a5ff0768c876cb6f2ad3a788348")
        self.assertTrue(stored.endswith("\n"))
        self.call("A-retained", "LOCAL_DRAFT_READY_ONLY", 1)
        self.assertFalse(self.conn.in_transaction)
        self.assertEqual(rows(self.conn), [expected_record("A-retained")])
        self.conn.close()
        with closing(profile(self.path)) as second:
            self.assertEqual(rows(second), [expected_record("A-retained")])
            self.call("B-retained", "LOCAL_DRAFT_READY_ONLY", 1, conn=second)
            self.assertFalse(second.in_transaction)
        with closing(profile(self.path)) as third:
            self.assertEqual(rows(third), [expected_record("A-retained"), expected_record("B-retained")])

    def test_04_authorized_identical_replay_after_reopen(self):
        self.call("A-retained", "LOCAL_DRAFT_READY_ONLY", 1)
        self.call("B-retained", "LOCAL_DRAFT_READY_ONLY", 1)
        self.conn.close()
        with closing(profile(self.path)) as reopened:
            before = rows(reopened)
            changes = reopened.total_changes
            self.call("A-retained", "ALREADY_QUEUED", conn=reopened)
            self.assertFalse(reopened.in_transaction)
            self.assertEqual(reopened.total_changes, changes)
            self.assertEqual(rows(reopened), before)

    def test_05_equivalent_conflict_and_stale_consent(self):
        self.call("A-retained", "LOCAL_DRAFT_READY_ONLY", 1)
        before = rows(self.conn)
        self.call("A-alternate-equivalent", "CONFLICT")
        v = kwargs("A-alternate-equivalent")
        v["consent"] = kwargs("A-retained")["consent"]
        self.verify(draft.store_reviewed_reminder_draft(connection=self.conn, **v),
                    "HOLD_CONSENT_MISMATCH", case_id="A-alternate-equivalent")
        self.assertEqual(rows(self.conn), before)

    def test_06_reject_and_ambiguity_preserve_unrelated_row(self):
        self.call("B-retained", "LOCAL_DRAFT_READY_ONLY", 1)
        before = rows(self.conn)
        for cid, result in (("A-fee-changed", "HOLD_CORRECTION"), ("A-date-changed", "HOLD_CORRECTION"),
                            ("A-clock-ambiguous", "HOLD_AMBIGUITY")):
            self.call(cid, result)
            self.assertEqual(rows(self.conn), before)

    def test_07_original_proposal_accept_is_not_baseline_accept(self):
        self.call("A-baseline-reject", "HOLD_BASELINE")
        self.assertEqual(rows(self.conn), [])

    def test_08_full_layout_binding_refusals_before_review(self):
        original = kwargs("A-retained")
        lines = original["proposed_utf8"].split(b"\n")
        invalid = []
        for raw in (b"\n".join(lines[:2] + [b""]), b"extra\n" + original["proposed_utf8"],
                    b"\n".join([lines[0], b"", lines[2], b""]), b"\n".join([lines[1], lines[0], *lines[2:]]),
                    original["proposed_utf8"] + b"\n", original["proposed_utf8"][:-1],
                    original["proposed_utf8"].replace(b"\n", b"\r\n"), b"\xef\xbb\xbf" + original["proposed_utf8"],
                    original["proposed_utf8"].replace(b"fee", b"fe\x00e")):
            v = deepcopy(original)
            repin_snapshot(v, "proposed", raw)
            invalid.append((v, "HOLD_LAYOUT"))
        for key, sub, val in (("fee", "end_byte", 7), ("clock", "start_byte", 0), ("fee", "sha256", "0"*64)):
            v = deepcopy(original)
            v["proposed_spans"][key][sub] = val
            invalid.append((v, "HOLD_BINDING"))
        v = deepcopy(original); v["proposed_sha256"] = "0"*64
        invalid.append((v, "HOLD_BINDING"))
        v = deepcopy(original)
        v["proposed_utf8"] = v["proposed_utf8"].replace(b"twenty six", b"twenty-six")
        v["proposed_sha256"] = sha(v["proposed_utf8"])
        invalid.append((v, "HOLD_BINDING"))
        with patch.object(draft, "_load_bound", side_effect=AssertionError("unexpected review")) as load:
            for v, outcome in invalid:
                self.verify(draft.store_reviewed_reminder_draft(connection=self.conn, **v), outcome)
            load.assert_not_called()
        self.assertEqual(rows(self.conn), [])

    def test_09_independent_intent_metadata_and_role(self):
        original = kwargs("A-retained")
        variants = []
        v = deepcopy(original); v["expected_intent_sha256"] = "0"*64
        variants.append(v)
        for key, value in (("fee_minor_units", 5727), ("clock_minute_of_day", 494), ("date_ymd", [2033,11,25])):
            v = deepcopy(original); v["intent"]["typed_values"][key] = value
            variants.append(v)
        v = deepcopy(original); v["intent"]["required_ids"] = ["date", "fee", "clock"]; variants.append(v)
        v = deepcopy(original); v["intent"]["rows"][0]["route"] = "inr_numeric"; variants.append(v)
        v = deepcopy(original); v["intent"]["rows"][0]["reference"] = "The ticket price is INR 57.26."
        variants.append(v)
        for v in variants:
            self.verify(draft.store_reviewed_reminder_draft(connection=self.conn, **v), "HOLD_INTENT_MISMATCH")
        # A rehashed internally inconsistent fee cannot pass the original typed
        # reference check even when both old comparisons still accept it.
        v = deepcopy(original); v["intent"]["typed_values"]["fee_minor_units"] = 5727
        v["expected_intent_sha256"] = sha(wire(v["intent"]))
        v["consent"]["intent_sha256"] = v["expected_intent_sha256"]
        self.verify(draft.store_reviewed_reminder_draft(connection=self.conn, **v), "HOLD_INTENT_MISMATCH",
                    case_id="A-retained")
        for key, val in (("clock_minute_of_day", 494), ("date_ymd", [2033, 11, 25])):
            v = deepcopy(original); v["intent"]["typed_values"][key] = val
            v["expected_intent_sha256"] = sha(wire(v["intent"]))
            self.verify(draft.store_reviewed_reminder_draft(connection=self.conn, **v), "HOLD_INTENT_MISMATCH")
        # Other supported comparator roles are outside this fixed app grammar.
        for side in ("baseline", "proposed"):
            v = deepcopy(original)
            repin_snapshot(v, side, v[side+"_utf8"].replace(b"The booking fee is ", b"The ticket price is "))
            self.verify(draft.store_reviewed_reminder_draft(connection=self.conn, **v), "HOLD_LAYOUT")
        self.assertEqual(rows(self.conn), [])

    def test_10_consent_is_exact_separate_scope_and_artifact(self):
        v = kwargs("A-retained")
        variants = []
        for key, val in (("schema", "other"), ("scope", "SEND"), ("task_id", "workshop-reminder-B02"),
                         ("intent_sha256", "0"*64), ("baseline_sha256", "0"*64), ("proposed_sha256", "0"*64),
                         ("bound_report_sha256", "0"*64), ("scope", True), ("unexpected", "extra")):
            c = deepcopy(v["consent"]); c[key] = val; variants.append(c)
        variants.extend([True, [], kwargs("B-retained")["consent"]])
        for c in variants:
            modified = deepcopy(v); modified["consent"] = c
            self.verify(draft.store_reviewed_reminder_draft(connection=self.conn, **modified),
                        "HOLD_CONSENT_MISMATCH", case_id="A-retained")
        self.assertEqual(rows(self.conn), [])
        self.call("A-retained", "LOCAL_DRAFT_READY_ONLY", 1)

    def test_11_exact_builtins_bounds_and_sanitized_results(self):
        class FakeDict(dict):
            pass
        class FakeStr(str):
            pass
        original = kwargs("A-retained")
        variants = []
        for key, val in (("intent", FakeDict(original["intent"])), ("baseline_utf8", bytearray(b"secret")),
                         ("proposed_utf8", b"a"*65537), ("baseline_spans", []),
                         ("expected_intent_sha256", "BAD"),
                         ("baseline_sha256", FakeStr(original["baseline_sha256"]))):
            v = deepcopy(original); v[key] = val; variants.append(v)
        for key, val in (("task_id", "private/path"), ("task_id", "x"*65), ("task_id", True),
                         ("extra", "do-not-return")):
            v = deepcopy(original); v["intent"][key] = val; variants.append(v)
        for val in ("x"*2049, "\ud800", FakeStr("The booking fee is INR 57.26.")):
            v = deepcopy(original); v["intent"]["rows"][0]["reference"] = val; variants.append(v)
        v = deepcopy(original); v["intent"]["typed_values"]["fee_minor_units"] = True; variants.append(v)
        v = deepcopy(original); v["intent"]["typed_values"]["date_ymd"] = [2033,2,30]; variants.append(v)
        v = deepcopy(original); v["baseline_utf8"] = b"\xff\n"; v["baseline_sha256"] = sha(v["baseline_utf8"])
        variants.append(v)
        v = deepcopy(original); v["baseline_spans"]["fee"]["start_byte"] = False; variants.append(v)
        for v in variants:
            actual = draft.store_reviewed_reminder_draft(connection=self.conn, **v)
            self.verify(actual, "REFUSED_INPUT")
        self.assertEqual(rows(self.conn), [])

    def test_12_connection_and_fixed_storage_profile(self):
        v = kwargs("A-retained")
        self.verify(draft.store_reviewed_reminder_draft(connection=object(), **v), "REFUSED_CONNECTION")
        class OtherConnection(sqlite3.Connection):
            pass
        with closing(profile(self.path, factory=OtherConnection)) as subclass:
            self.verify(draft.store_reviewed_reminder_draft(connection=subclass, **v), "REFUSED_CONNECTION")
        closed = profile(self.path); closed.close()
        self.verify(draft.store_reviewed_reminder_draft(connection=closed, **v), "REFUSED_CONNECTION")
        for attr, bad in (("autocommit", True), ("isolation_level", ""), ("row_factory", sqlite3.Row),
                          ("text_factory", bytes)):
            with closing(profile(self.path)) as conn:
                setattr(conn, attr, bad)
                self.verify(draft.store_reviewed_reminder_draft(connection=conn, **v), "REFUSED_CONNECTION")
                self.assertEqual(getattr(conn, attr), bad)
        for sql, query, expected in (("PRAGMA main.journal_mode=WAL", "PRAGMA main.journal_mode", "wal"),
                                     ("PRAGMA main.synchronous=NORMAL", "PRAGMA main.synchronous", 1),
                                     ("PRAGMA trusted_schema=ON", "PRAGMA trusted_schema", 1),
                                     ("PRAGMA writable_schema=ON", "PRAGMA writable_schema", 1),
                                     ("PRAGMA ignore_check_constraints=ON", "PRAGMA ignore_check_constraints", 1)):
            with closing(profile(self.path)) as conn:
                conn.execute(sql)
                self.verify(draft.store_reviewed_reminder_draft(connection=conn, **v), "REFUSED_STORAGE_PROFILE")
                self.assertEqual(conn.execute(query).fetchone(), (expected,))
        self.assertEqual(rows(self.conn), [])

    def test_13_closed_dedicated_schema_and_temp_rules(self):
        v = kwargs("A-retained")
        with closing(profile(":memory:", init=True)) as conn:
            self.verify(draft.store_reviewed_reminder_draft(connection=conn, **v), "REFUSED_STORAGE_PROFILE")
        for i, ddl in enumerate(("", draft.SCHEMA_SQL.replace(" STRICT", ""),
                                 draft.SCHEMA_SQL.replace("task_id TEXT", "task_id ANY"),
                                 draft.SCHEMA_SQL.rstrip("\n"))):
            with closing(profile(Path(self.temp.name)/("schema-"+str(i)+".sqlite3"))) as conn:
                if ddl:
                    conn.execute(ddl)
                before = conn.execute("SELECT * FROM main.sqlite_schema").fetchall()
                self.verify(draft.store_reviewed_reminder_draft(connection=conn, **v), "REFUSED_STORAGE_PROFILE")
                self.assertEqual(conn.execute("SELECT * FROM main.sqlite_schema").fetchall(), before)
        for i, sql in enumerate(("CREATE VIEW extra AS SELECT 1",
                                 "CREATE TRIGGER extra AFTER INSERT ON cue_local_reminder_drafts_v1 BEGIN SELECT 1; END",
                                 "CREATE INDEX extra ON cue_local_reminder_drafts_v1(state)",
                                 "CREATE TABLE extra(x INTEGER)", "CREATE TEMP TABLE extra(x INTEGER)",
                                 "CREATE TEMP TABLE cue_local_reminder_drafts_v1(x INTEGER)",
                                 "ATTACH DATABASE ':memory:' AS extra")):
            with closing(profile(Path(self.temp.name)/("extra-"+str(i)+".sqlite3"), init=True)) as conn:
                conn.execute(sql)
                before = (conn.execute("SELECT * FROM main.sqlite_schema").fetchall(),
                          conn.execute("SELECT * FROM temp.sqlite_schema").fetchall(),
                          conn.execute("PRAGMA database_list").fetchall())
                self.verify(draft.store_reviewed_reminder_draft(connection=conn, **v), "REFUSED_STORAGE_PROFILE")
                self.assertEqual((conn.execute("SELECT * FROM main.sqlite_schema").fetchall(),
                                  conn.execute("SELECT * FROM temp.sqlite_schema").fetchall(),
                                  conn.execute("PRAGMA database_list").fetchall()), before)
                self.assertEqual(rows(conn), [])
        # Initialization of an empty temp schema is explicitly allowed.
        self.conn.execute("SELECT name FROM temp.sqlite_schema").fetchall()
        self.call("A-retained", "HOLD_NO_LOCAL_CONSENT", consent=False)

    def test_14_caller_active_transaction_not_touched(self):
        self.conn.execute("BEGIN")
        self.conn.execute("INSERT INTO main.cue_local_reminder_drafts_v1 VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                          expected_record("B-retained"))
        self.verify(draft.store_reviewed_reminder_draft(connection=self.conn, **kwargs("A-retained")),
                    "REFUSED_ACTIVE_TRANSACTION")
        self.assertTrue(self.conn.in_transaction)
        self.assertEqual(rows(self.conn), [expected_record("B-retained")])
        self.conn.execute("ROLLBACK")
        self.assertEqual(rows(self.conn), [])

    def test_15_real_commit_busy_rollback_no_retry(self):
        self.call("B-retained", "LOCAL_DRAFT_READY_ONLY", 1)
        before = rows(self.conn)
        sql, errors = [], []
        def trace(frame, event, arg):
            if event == "exception" and frame.f_code is draft._store.__code__:
                exc = arg[1]
                if isinstance(exc, sqlite3.Error):
                    errors.append(exc.sqlite_errorcode)
            return trace
        with closing(profile(self.path)) as reader:
            reader.execute("BEGIN")
            self.assertEqual(rows(reader), before)
            # Held real reader shared lock permits writer BEGIN IMMEDIATE and
            # INSERT/readback, but DELETE-journal COMMIT must fail SQLITE_BUSY.
            self.conn.set_trace_callback(sql.append)
            previous_trace = sys.gettrace()
            sys.settrace(trace)
            try:
                self.call("A-retained", "LOCAL_FAILURE")
            finally:
                sys.settrace(previous_trace)
                self.conn.set_trace_callback(None)
                reader.execute("ROLLBACK")
        self.assertEqual([x for x in sql if x in ("BEGIN IMMEDIATE", "COMMIT", "ROLLBACK")],
                         ["BEGIN IMMEDIATE", "COMMIT", "ROLLBACK"])
        self.assertEqual(sum(x.startswith("INSERT INTO main.") for x in sql), 1)
        self.assertEqual(errors, [sqlite3.SQLITE_BUSY])
        self.assertFalse(self.conn.in_transaction)
        self.assertEqual(rows(self.conn), before)
        with closing(profile(self.path)) as reopened:
            self.assertEqual(rows(reopened), before)

    def test_16_rollback_denial_and_review_faults_are_not_success(self):
        self.call("B-retained", "LOCAL_DRAFT_READY_ONLY", 1)
        before = rows(self.conn)
        trx, errors = [], []
        def trace(frame, event, arg):
            if event == "exception" and frame.f_code in (draft._store.__code__, draft._rollback.__code__):
                exc = arg[1]
                if isinstance(exc, sqlite3.Error):
                    errors.append(exc.sqlite_errorcode)
            return trace
        def authorizer(action, a, b, db, trigger):
            if action == sqlite3.SQLITE_TRANSACTION:
                trx.append(a)
                if a == "ROLLBACK":
                    return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK
        with closing(profile(self.path)) as reader:
            reader.execute("BEGIN")
            self.assertEqual(rows(reader), before)
            self.conn.set_authorizer(authorizer)
            previous_trace = sys.gettrace()
            sys.settrace(trace)
            try:
                self.call("A-retained", "STORAGE_UNCONFIRMED", None)
                self.assertTrue(self.conn.in_transaction)
                self.assertEqual(trx, ["BEGIN", "COMMIT", "ROLLBACK"])
                self.assertEqual(errors, [sqlite3.SQLITE_BUSY, sqlite3.SQLITE_AUTH])
            finally:
                sys.settrace(previous_trace)
                self.conn.set_authorizer(None)
                reader.execute("ROLLBACK")
                if self.conn.in_transaction:
                    self.conn.execute("ROLLBACK")  # caller's independent recovery
        self.assertEqual(rows(self.conn), before)
        with closing(profile(self.path)) as reopened:
            self.assertEqual(rows(reopened), before)
        for target, fault in (("_load_bound", OSError("private path")),
                              ("_review_once", ValueError("private report"))):
            with patch.object(draft, target, side_effect=fault):
                self.verify(draft.store_reviewed_reminder_draft(connection=self.conn, **kwargs("A-retained")),
                            "LOCAL_FAILURE")
        original = draft._review_once(bound_request(kwargs("A-retained")))
        corrupted = deepcopy(original)
        corrupted["gate_source_sha256"] = "0"*64
        with patch.object(draft, "_review_once", return_value=corrupted):
            self.verify(draft.store_reviewed_reminder_draft(connection=self.conn, **kwargs("A-retained")),
                        "LOCAL_FAILURE")
        # Actual source-integrity refusal without touching reviewed source:
        # point only the test's loader at a private copied, deliberately
        # modified bound source; no trusted replacement is executed.
        synthetic = Path(self.temp.name)/"source"/"field-batch"
        synthetic.mkdir(parents=True)
        (synthetic/"bound_script_review.py").write_bytes(b"raise RuntimeError('should not execute')\n")
        with patch.object(draft, "_ROOT", synthetic.parent):
            self.verify(draft.store_reviewed_reminder_draft(connection=self.conn, **kwargs("A-retained")),
                        "LOCAL_FAILURE")
        self.assertEqual(rows(self.conn), before)


if __name__ == "__main__":
    unittest.main()

