"""One composed invented voice-pipeline recipe; no speech or provider calls."""
import contextlib
import io
import subprocess
import sys
import unittest
from unittest.mock import patch

import voice_pipeline_recipe as recipe


class VoicePipelineRecipeTests(unittest.TestCase):
    def test_fixed_recipe_and_hold_boundaries(self):
        real_run = subprocess.run
        with patch.object(recipe.subprocess, "run", wraps=real_run) as observed:
            report = recipe._run_recipe()
            self.assertEqual(observed.call_count, 3)
            for call in observed.call_args_list:
                self.assertEqual(call.args[0], [sys.executable, "-I", "-S", "-B", str(recipe.HERE / "gate_stdin.py")])
                self.assertEqual(call.kwargs["env"], {})
                self.assertEqual(call.kwargs["cwd"], recipe.HERE.parent)
                self.assertEqual(call.kwargs["timeout"], 10)
                self.assertTrue(call.kwargs["capture_output"])
        for line in (
            "all-retained: required 3/3 | A=3 R=0 U=0 | gate exit 0 | ALL_WRITTEN_CHECKS_ACCEPTED",
            "changed-and-unresolved: required 3/3 | A=1 R=1 U=1 | gate exit 10 | BLOCK_PROPOSED_REJECT",
            "unresolved-only: required 3/3 | A=2 R=0 U=1 | gate exit 11 | REVIEW_PROPOSED_ABSTAIN",
            "missing-required-date: required 2/3 | no gate call | HOLD_REQUIRED_FIELDS_INCOMPLETE",
            "final-unavailable: required 3 | no bound final | no gate call | HOLD_NO_BOUND_FINAL",
            "final-unbound: required 3 | no bound final | no gate call | HOLD_NO_BOUND_FINAL",
        ):
            self.assertIn(line + "\n", report)
        command = [sys.executable, "-I", "-S", "-B", str(recipe.HERE / "voice_pipeline_recipe.py")]
        actual = real_run(command, cwd=recipe.HERE.parent, env={}, capture_output=True, timeout=30)
        self.assertEqual((actual.returncode, actual.stdout, actual.stderr), (0, report.encode("ascii"), b""))
        arg = real_run(command + ["invented-extra"], cwd=recipe.HERE.parent, env={}, capture_output=True, timeout=10)
        self.assertEqual((arg.returncode, arg.stdout, arg.stderr), (2, b"", b"recipe_no_arguments\n"))
        # An apparently successful exit without the exact complete report, or a
        # failed child, must never yield a partially accepted example summary.
        for fault in (subprocess.CompletedProcess([], 0, b"{}\n", b""),
                      subprocess.CompletedProcess([], 3, b"partial", b"fictional diagnostic"),
                      subprocess.TimeoutExpired(["fictional"], 10)):
            with self.subTest(fault=type(fault).__name__):
                kwargs = {"side_effect": fault} if isinstance(fault, Exception) else {"return_value": fault}
                stdout, stderr = io.StringIO(), io.StringIO()
                with patch.object(recipe.subprocess, "run", **kwargs) as mocked, \
                     patch.object(recipe.sys, "argv", ["voice_pipeline_recipe.py"]), \
                     contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                    self.assertEqual(recipe.main(), 1)
                self.assertEqual(mocked.call_count, 1)
                self.assertEqual(stdout.getvalue(), "")
                self.assertEqual(stderr.getvalue(), "recipe_check_failed\n")


if __name__ == "__main__":
    unittest.main()
