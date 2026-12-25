"""Actual fixed example and local failure controls, no provider interactions."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import source_walkthrough as w


class SourceWalkthroughTests(unittest.TestCase):
    def run_cli(self, *args):
        path = os.pathsep.join(p for p in os.environ.get("PATH", os.defpath).split(os.pathsep)
                               if p and os.path.isabs(p))
        return subprocess.run([sys.executable, "-I", "-S", "-B", str(w.HERE / "source_walkthrough.py"), *args],
                              env={"PATH": path}, input=b"", capture_output=True, timeout=30)

    def test_exact_actual_five_case_summary(self):
        p = self.run_cli()
        self.assertEqual((p.returncode, p.stderr), (0, b""))
        self.assertEqual(hashlib.sha256(p.stdout).hexdigest(),
                         "5a8f341faa6d51d4ac533c41ecaa042b35fa74e452344a7188350a75029a2f61")
        lines = p.stdout.decode("ascii").splitlines()
        self.assertIn("caller-visible-only: A=5 R=0 U=0 | reviewer exit 11 | HOLD_MISSING_ANNOTATIONS", lines)
        self.assertIn("full-missing-annotations: A=0 R=0 U=5 | reviewer exit 11 | HOLD_UNRESOLVED_SOURCE_REVIEW", lines)
        self.assertIn("correct-code-wrong-region: A=4 R=0 U=1 | reviewer exit 11 | HOLD_UNRESOLVED_SOURCE_REVIEW", lines)
        self.assertIn("width-loss-high-confidence: A=4 R=1 U=0 | reviewer exit 10 | BLOCK_DOCUMENT_FIELD_REJECT", lines)
        self.assertEqual(sum("input SHA-256" in line for line in lines), 5)
        self.assertEqual(sum("report SHA-256" in line for line in lines), 5)

    def test_arguments_refused_before_any_review(self):
        p = self.run_cli("SYNTHETIC_IGNORED_ARGUMENT")
        self.assertEqual((p.returncode, p.stdout, p.stderr),
                         (2, b"", b"walkthrough_no_arguments\n"))
        with patch.object(w, "_run", side_effect=AssertionError("unexpected review")) as run, \
             patch.object(w.os, "write", return_value=25):
            self.assertEqual(w.main(["anything"]), 2)
            run.assert_not_called()

    def test_all_fixed_source_pins_before_child(self):
        for selected in (*w.NAMES, "source-walkthrough-controls.json"):
            with self.subTest(selected=selected), tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                for name in (*w.NAMES, "source-walkthrough-controls.json"):
                    dest = folder / name
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(w.HERE / name, dest)
                with (folder / selected).open("ab") as fp:
                    fp.write(b"\n")
                with patch.object(w, "HERE", folder), patch.object(w, "_invoke") as invoke:
                    with self.assertRaises(w.WalkthroughFailure):
                        w._run()
                    invoke.assert_not_called()

    def test_symlink_or_extra_child_output_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "source-walkthrough-controls.json").symlink_to(w.HERE / "source-walkthrough-controls.json")
            with patch.object(w, "HERE", folder), patch.object(w, "_invoke") as invoke:
                with self.assertRaises(OSError):
                    w._run()
                invoke.assert_not_called()
        for result in (
            subprocess.CompletedProcess([], 3, b"", b"synthetic error"),
            subprocess.CompletedProcess([], 0, b"{}", b""),
            subprocess.CompletedProcess([], 0, b"x" * (w.MAX_CAPTURE + 1), b""),
        ):
            writes = []
            def fake_write(fd, value):
                writes.append((fd, value))
                return len(value)
            with self.subTest(exit=result.returncode), patch.object(w, "_invoke", return_value=result) as invoke, \
                 patch.object(w.os, "write", side_effect=fake_write):
                self.assertEqual(w.main([]), 3)
                invoke.assert_called_once()
                self.assertEqual(writes, [(2, b"walkthrough_check_failed\n")])

    def test_final_output_short_or_failed_is_not_success(self):
        for action in (1, OSError("synthetic write failure")):
            writes = []
            def fake_write(fd, value):
                writes.append((fd, value))
                if fd == 1:
                    if isinstance(action, Exception):
                        raise action
                    return action
                return len(value)
            with self.subTest(action=type(action).__name__), patch.object(w, "_run", return_value=b"synthetic summary\n"), \
                 patch.object(w.os, "write", side_effect=fake_write):
                self.assertEqual(w.main([]), 3)
                self.assertEqual(writes[-1], (2, b"walkthrough_check_failed\n"))


if __name__ == "__main__":
    unittest.main()
