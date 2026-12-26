"""Fixed constructed written oracle and real temporary SQLite action-boundary tests."""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import runpy
import sqlite3
import stat
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from unittest.mock import patch

import local_reminder_handoff as demo

HERE = Path(__file__).resolve().parent
CLI = HERE / "local_reminder_handoff.py"
# Exact original bound/direct report SHA-256 values captured BEFORE implementation
# on two runtimes, using the fixed literal complete-line fixture.
ORACLE = {
    "retained": ("4dfe1cbb5d100ed23949fe72b17cc40292c733ba8b4d5464ae9f050af2d56fa3",
                 "3a98f7829c55311d811ed768a7e635578986208dd85243d174f4ffe9e1c09c4a"),
    "fee_changed": ("493552d2ebca7eb225db0a38dca843f1908ff2e47cd96c2d2215458fcb519d9f",
                    "de56ee6f37009918fddf1c129d479e3b339f4b386e834404aa7dcbff3cc857d5"),
    "clock_ambiguous": ("8f644e1d19e2726102fe6e79b3b8dedd5113f4e9fbd16814904feecef0b6174a",
                        "74ea6d7b7051d0adda10cfafbe2d5b6d909b6bc724d24890dcf3c90e038786f1"),
    "alternate_equivalent": ("2905fee146d60a44d2e365172f0cec49f89dc3a7c3c03bd15f6fd97e7ef569c8",
                             "d7ecfda638c9bd8261b4d8a1e4359fcba8a700313cf0dda0ddd7790f5fa8ea0c"),
}
CONTROL_SHA = "8c716ddf2aedc4cebd9cc7a14f805d35471e3f811cd8630e11594597366a8385"
PROPOSED_SHA = "1ba85ba8b6073d5257146b00c1272e1045577f47841a216d1e870f05e52bc3a3"
BASELINE_SHA = "9d61d6e82c7c3fdc18d86ecd9ad21f2d4e64eb2d7031a0ef6204b20401eda9ab"
ERROR = b"local_reminder_demo_failed; no automatic retry\n"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def wire(obj):
    return (json.dumps(obj, ensure_ascii=True, allow_nan=False, sort_keys=True,
                       separators=(",", ":")) + "\n").encode("ascii")


def run(args=(), mode="open", cli=CLI):
    command = [sys.executable, "-I", "-S", "-B", str(cli), *args]
    common = dict(stdin=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=15, env={})
    if mode == "open":
        return subprocess.run(command, stdout=subprocess.PIPE, **common)
    if mode == "absent":
        return subprocess.run(command, stdout=subprocess.PIPE,
                              preexec_fn=lambda: os.close(1), **common)
    reader, writer = os.pipe()
    os.close(reader)
    try:
        return subprocess.run(command, stdout=writer, **common)
    finally:
        os.close(writer)


class LocalReminderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "fixed-demo.sqlite3"
        self.controls, self.review = demo._load()

    def tearDown(self):
        self.temp.cleanup()

    def test_exact_frozen_literal_and_original_direct_bound_oracle(self):
        raw = (HERE / "local-reminder-controls.json").read_bytes()
        self.assertEqual(sha(raw), CONTROL_SHA)
        self.assertEqual(self.controls, json.loads(raw))
        self.assertEqual(self.controls["snapshots"]["retained"]["sha256"], PROPOSED_SHA)
        self.assertEqual(self.controls["snapshots"]["baseline"]["sha256"], BASELINE_SHA)
        for snapshot in self.controls["snapshots"].values():
            data = snapshot["utf8_text"].encode("utf-8")
            self.assertEqual((len(data), sha(data)), (snapshot["bytes"], snapshot["sha256"]))
            for rid, line in zip(self.controls["required_ids"], data.split(b"\n")[:-1]):
                span = snapshot["spans"][rid]
                self.assertEqual((data[span["start_byte"]:span["end_byte"]], sha(line)),
                                 (line, span["sha256"]))
        direct = runpy.run_path(str(HERE / "script_change_gate.py"))["compare_script_change_gate"]
        for case in self.controls["cases"]:
            with self.subTest(case=case["id"]):
                request = demo._request(self.controls, case["id"])
                actual = self.review.compare_bound_script_change(**request)
                base = self.controls["snapshots"]["baseline"]["utf8_text"].splitlines()
                proposed = self.controls["snapshots"][case["proposed"]]["utf8_text"].splitlines()
                independent = direct({"schema": "cue-lab-script-change-gate-input/1",
                                      "rows": [dict(row, baseline=b, proposed=p)
                                               for row, b, p in zip(self.controls["intent"], base, proposed)]})
                self.assertEqual(actual["gate_report"], independent)
                self.assertEqual((sha(wire(actual)), sha(wire(independent))), ORACLE[case["id"]])
                self.assertEqual(demo._verified_report(actual, request),
                                 (case["status"], tuple(case["states"]), ORACLE[case["id"]][0]))

    def test_real_holds_and_no_consent_never_insert(self):
        with closing(demo._new_db(self.path)) as conn:
            for name, want, letters in (
                    ("fee_changed", "HOLD_CORRECTION", "R/A/A"),
                    ("clock_ambiguous", "HOLD_AMBIGUITY", "A/U/A")):
                with self.subTest(case=name):
                    row = demo._attempt(conn, self.controls, self.review, name, True)
                    self.assertEqual((row["outcome"], row["states"], row["before"], row["after"]),
                                     (want, letters, 0, 0))
            for name, code in (("stale_snapshot", "snapshot_digest_mismatch"),
                               ("stale_span", "span_digest_mismatch"),
                               ("missing_required_date", "required_ids_mismatch")):
                with self.subTest(case=name), patch.object(self.review, "_load_gate",
                                                          side_effect=AssertionError("gate entered")) as load:
                    row = demo._attempt(conn, self.controls, self.review, name, True)
                    self.assertEqual((row["outcome"], row["binding_error"], row["gate"], row["before"], row["after"]),
                                     ("HOLD_BINDING", code, "NOT_RUN", 0, 0))
                    load.assert_not_called()
            with patch.object(self.review, "compare_bound_script_change",
                              side_effect=AssertionError("bound review entered")) as review:
                row = demo._attempt(conn, self.controls, self.review, "wrong_intent_metadata", True)
                self.assertEqual((row["outcome"], row["before"], row["after"]),
                                 ("HOLD_INTENT_MISMATCH", 0, 0))
                review.assert_not_called()
            row = demo._attempt(conn, self.controls, self.review, "retained", False)
            self.assertEqual((row["outcome"], row["states"], row["before"], row["after"]),
                             ("HOLD_NO_LOCAL_CONSENT", "A/A/A", 0, 0))
            request = demo._request(self.controls, "retained")
            forged = deepcopy(self.review.compare_bound_script_change(**request))
            # Fault injection only: a changed nested trace must fail the fixed
            # original-report digest before any consent-gated insert.
            forged["gate_report"]["rows"][0]["proposed_comparison"]["reason"] = "altered_test_trace"
            with patch.object(self.review, "compare_bound_script_change", return_value=forged):
                with self.assertRaisesRegex(demo.DemoError, "^report_integrity$"):
                    demo._attempt(conn, self.controls, self.review, "retained", True)
            self.assertEqual((demo._rows(conn), conn.total_changes), ([], 0))
        with closing(demo._connect(self.path)) as reopened:
            self.assertEqual(demo._rows(reopened), [])

    def test_real_persisted_exact_payload_replay_conflict_and_hold(self):
        payload = self.controls["snapshots"]["retained"]["utf8_text"].encode("utf-8")
        expected = ("demo-workshop-reminder-001", payload, PROPOSED_SHA, BASELINE_SHA,
                    ORACLE["retained"][0], demo.SOURCE_PINS["script_change_gate.py"],
                    8607, 1062, "2032-09-06", "LOCAL_DRAFT_READY_ONLY")
        with closing(demo._new_db(self.path)) as conn:
            row = demo._attempt(conn, self.controls, self.review, "retained", True)
            self.assertEqual((row["outcome"], row["before"], row["after"], conn.total_changes),
                             ("LOCAL_DRAFT_READY_ONLY", 0, 1, 1))
            self.assertEqual(demo._rows(conn), [expected])
        self.assertEqual((stat.S_IMODE(self.path.stat().st_mode), self.path.stat().st_nlink), (0o600, 1))
        with closing(demo._connect(self.path)) as conn:
            self.assertEqual(demo._rows(conn), [expected])
            self.assertEqual(sha(demo._rows(conn)[0][1]), PROPOSED_SHA)
            for name, result in (("retained", "ALREADY_QUEUED"),
                                 ("alternate_equivalent", "CONFLICT"),
                                 ("fee_changed", "HOLD_CORRECTION"),
                                 ("clock_ambiguous", "HOLD_AMBIGUITY"),
                                 ("stale_span", "HOLD_BINDING")):
                with self.subTest(case=name):
                    row = demo._attempt(conn, self.controls, self.review, name, True)
                    self.assertEqual((row["outcome"], row["before"], row["after"]),
                                     (result, 1, 1))
                    self.assertEqual((demo._rows(conn), conn.total_changes), ([expected], 0))
        with closing(demo._connect(self.path)) as conn:
            self.assertEqual(demo._rows(conn), [expected])

    def test_actual_sqlite_transaction_readback_failure_rolls_back(self):
        with closing(demo._new_db(self.path)) as conn:
            # Actual SQLite writes, with a test-only schema trigger making an
            # inserted row incorrect before the precommit readback. No mock state.
            conn.execute("""CREATE TRIGGER test_corrupt AFTER INSERT ON local_draft_outbox
                            BEGIN UPDATE local_draft_outbox SET proposed_utf8=X'00'
                            WHERE task_id=NEW.task_id; END""")
            with self.assertRaisesRegex(demo.DemoError, "^storage_integrity$"):
                demo._attempt(conn, self.controls, self.review, "retained", True)
            self.assertGreaterEqual(conn.total_changes, 2)
            self.assertFalse(conn.in_transaction)
            self.assertEqual(demo._rows(conn), [])
        with closing(demo._connect(self.path)) as conn:
            self.assertEqual(demo._rows(conn), [])

    def test_fixed_actual_cli_dry_opt_in_and_temporary_cleanup(self):
        p = run()
        self.assertEqual((p.returncode, p.stderr), (0, b""))
        dry = p.stdout.decode("ascii")
        self.assertIn("Local demo opt-in: no (preview)", dry)
        self.assertIn("SQLite close/reopen within this run: 0 exact action row(s).", dry)
        self.assertNotIn("LOCAL_DRAFT_READY_ONLY", dry)
        p = run((demo.OPT_IN,))
        self.assertEqual((p.returncode, p.stderr), (0, b""))
        text = p.stdout.decode("ascii")
        for pattern in (
            r"(?m)^fee_changed\s+R/A/A\s+yes\s+0->0\s+HOLD_CORRECTION$",
            r"(?m)^clock_ambiguous\s+A/U/A\s+yes\s+0->0\s+HOLD_AMBIGUITY$",
            r"(?m)^retained\s+A/A/A\s+no\s+0->0\s+HOLD_NO_LOCAL_CONSENT$",
            r"(?m)^retained\s+A/A/A\s+yes\s+0->1\s+LOCAL_DRAFT_READY_ONLY$",
            r"(?m)^retained\s+A/A/A\s+yes\s+1->1\s+ALREADY_QUEUED$",
            r"(?m)^alternate_equivalent\s+A/A/A\s+yes\s+1->1\s+CONFLICT$"):
            self.assertRegex(text, pattern)
        self.assertIn("SQLite close/reopen within this run: 1 exact action row(s).", text)
        self.assertIn("Stored payload: 181 bytes, exact captured UTF-8 match.", text)
        self.assertIn(PROPOSED_SHA, text)
        self.assertIn(ORACLE["retained"][0], text)
        self.assertIn("Private temporary database removed. No real send, payment or booking authorized.", text)
        # Observe actual lifetime of a new private temp directory without
        # enumerating unrelated temp folders or asking for a caller path.
        real = tempfile.TemporaryDirectory
        observed = []
        def record_temp(*args, **kwargs):
            temp = real(*args, **kwargs)
            observed.append(Path(temp.name))
            return temp
        with patch.object(demo.tempfile, "TemporaryDirectory", side_effect=record_temp):
            summary = demo._run_demo(True)
        self.assertEqual((summary["reopened_count"], summary["payload_bytes"], len(observed)), (1, 181, 1))
        self.assertFalse(observed[0].exists())

    def test_exact_cli_refusal_and_source_pin_before_db(self):
        for args in (("--commit",), (demo.OPT_IN, demo.OPT_IN), ("--output", "unused"),
                     ("--help", demo.OPT_IN), ("input",), (demo.OPT_IN+"=true",)):
            with self.subTest(args=args):
                p = run(args)
                self.assertEqual((p.returncode, p.stdout, p.stderr),
                                 (2, b"", b"invalid_local_reminder_arguments\n"))
        p = run(("--help",))
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, demo.USAGE, b""))
        # A changed pinned control file is refused by the actual entry point.
        bad = Path(self.temp.name) / "copy"
        bad.mkdir(mode=0o700)
        cli = bad / CLI.name
        cli.write_bytes(CLI.read_bytes())
        (bad / demo.CONTROL_NAME).write_bytes((HERE / demo.CONTROL_NAME).read_bytes() + b" ")
        p = run((demo.OPT_IN,), cli=cli)
        self.assertEqual((p.returncode, p.stdout, p.stderr), (3, b"", ERROR))
        self.assertEqual({x.name for x in bad.iterdir()}, {CLI.name, demo.CONTROL_NAME})
        with patch.object(demo, "_fixed_bytes", side_effect=demo.DemoError("fixed_source_refusal")), \
             patch.object(demo.tempfile, "TemporaryDirectory", side_effect=AssertionError("DB created")):
            with self.assertRaisesRegex(demo.DemoError, "^fixed_source_refusal$"):
                demo._run_demo(True)

    def test_actual_output_refusals_and_checked_one_shot_short_write(self):
        for mode in ("absent", "broken"):
            for args in ((), (demo.OPT_IN,)):
                with self.subTest(mode=mode, args=args):
                    p = run(args, mode)
                    self.assertEqual((p.returncode, p.stdout or b"", p.stderr), (3, b"", ERROR))
        # One real local demo execution, then a short report write. No replay.
        with patch.object(demo, "_run_demo", wraps=demo._run_demo) as work, \
             patch.object(demo.os, "write", side_effect=lambda fd, data: len(data)-1 if fd == 1 else len(data)) as write:
            self.assertEqual(demo.main([demo.OPT_IN]), 3)
        work.assert_called_once_with(True)
        self.assertEqual([x.args[0] for x in write.call_args_list], [1, 2])
        self.assertEqual(write.call_args_list[1].args[1], ERROR)
        self.assertIn(b"Stored payload: 181 bytes", write.call_args_list[0].args[1])


if __name__ == "__main__":
    unittest.main()
