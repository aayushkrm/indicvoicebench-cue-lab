"""One composed invented voice-pipeline recipe; no speech or provider calls."""
from contextlib import ExitStack
import hashlib
import io
import os
import subprocess
import sys
import unittest
from unittest.mock import Mock, call, patch

import voice_pipeline_recipe as recipe


REPORT_SHA = "3f7ec7f2dfe81470dfb26c524945375f836429a08b6451a22c0b13324dda2180"


class _WriteProbe:
    # Patch only this recipe's os.write, not subprocess's real pipe I/O.
    def __init__(self, side_effect):
        self.write = Mock(side_effect=side_effect)

    def __getattr__(self, name):
        return getattr(os, name)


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
        self.assertEqual((len(actual.stdout), hashlib.sha256(actual.stdout).hexdigest()),
                         (1100, REPORT_SHA))
        arg = real_run(command + ["invented-extra"], cwd=recipe.HERE.parent, env={}, capture_output=True, timeout=10)
        self.assertEqual((arg.returncode, arg.stdout, arg.stderr), (2, b"", b"recipe_no_arguments\n"))
        # An apparently successful exit without the exact complete report, or a
        # failed child, must never yield a partially accepted example summary.
        for fault in (subprocess.CompletedProcess([], 0, b"{}\n", b""),
                      subprocess.CompletedProcess([], 3, b"partial", b"fictional diagnostic"),
                      subprocess.TimeoutExpired(["fictional"], 10)):
            with self.subTest(fault=type(fault).__name__):
                kwargs = {"side_effect": fault} if isinstance(fault, Exception) else {"return_value": fault}
                writer = _WriteProbe(lambda fd, payload: len(payload))
                with patch.object(recipe.subprocess, "run", **kwargs) as mocked, \
                     patch.object(recipe.sys, "argv", ["voice_pipeline_recipe.py"]), \
                     patch.object(recipe, "os", writer):
                    self.assertEqual(recipe.main(), 1)
                self.assertEqual(mocked.call_count, 1)
                self.assertEqual(writer.write.call_args_list, [call(2, b"recipe_check_failed\n")])

    def test_actual_closed_startup_and_disconnected_pipe(self):
        command = [sys.executable, "-I", "-S", "-B", str(recipe.HERE / "voice_pipeline_recipe.py")]
        # FD closure occurs before the recipe's interpreter starts, not after
        # allocating files/pipes that might later reuse the descriptor.
        def closed(*fds):
            launcher = "import os,sys; " + "".join(f"os.close({fd}); " for fd in fds)
            launcher += 'os.execv(sys.executable,[sys.executable,"-I","-S","-B",sys.argv[1]])'
            return [sys.executable, "-I", "-S", "-B", "-c", launcher, command[-1]]

        options = dict(cwd=recipe.HERE.parent, env={}, timeout=30)
        unavailable = subprocess.run(closed(1), capture_output=True, **options)
        self.assertEqual((unavailable.returncode, unavailable.stdout, unavailable.stderr),
                         (3, b"", b"recipe_output_failed\n"))
        for cmd, expected_err in ((command, b"recipe_output_failed\n"), (closed(2), b"")):
            reader, writer = os.pipe()
            os.close(reader)
            try:
                broken = subprocess.run(cmd, stdout=writer, stderr=subprocess.PIPE, **options)
            finally:
                os.close(writer)
            self.assertEqual((broken.returncode, broken.stdout, broken.stderr),
                             (3, None, expected_err))
        silent = subprocess.run(closed(1, 2), capture_output=True, **options)
        self.assertEqual((silent.returncode, silent.stdout, silent.stderr), (3, b"", b""))
        normal_no_diagnostic = subprocess.run(closed(2), capture_output=True, **options)
        self.assertEqual((normal_no_diagnostic.returncode, len(normal_no_diagnostic.stdout),
                          hashlib.sha256(normal_no_diagnostic.stdout).hexdigest(),
                          normal_no_diagnostic.stderr), (0, 1100, REPORT_SHA, b""))

    def test_checked_single_report_and_best_effort_diagnostics(self):
        real_run = subprocess.run
        expected = recipe._run_recipe().encode("ascii")
        self.assertEqual(hashlib.sha256(expected).hexdigest(), REPORT_SHA)
        diagnostic = b"recipe_output_failed\n"
        diverted = io.StringIO()
        wrong_fd = Mock()
        wrong_fd.fileno.return_value = 2
        for name, effect, stdout, stderr, expected_calls, status in (
            ("normal", lambda fd, data: len(data), sys.stdout, sys.stderr,
             [call(1, expected)], 0),
            ("short", lambda fd, data: len(data) - (fd == 1), sys.stdout, sys.stderr,
             [call(1, expected), call(2, diagnostic)], 3),
            ("write_exception", [BrokenPipeError("fictional"), len(diagnostic)], sys.stdout, sys.stderr,
             [call(1, expected), call(2, diagnostic)], 3),
            ("short_diagnostic", [0, 1], sys.stdout, sys.stderr,
             [call(1, expected), call(2, diagnostic)], 3),
            ("diagnostic_exception", [OSError("fictional"), OSError("fictional")], sys.stdout, sys.stderr,
             [call(1, expected), call(2, diagnostic)], 3),
            ("absent_stdout", lambda fd, data: len(data), None, sys.stderr,
             [call(2, diagnostic)], 3),
            ("diverted_stdout", lambda fd, data: len(data), diverted, sys.stderr,
             [call(2, diagnostic)], 3),
            ("wrong_fileno", lambda fd, data: len(data), wrong_fd, sys.stderr,
             [call(2, diagnostic)], 3),
            ("absent_stderr", lambda fd, data: 0, sys.stdout, None,
             [call(1, expected)], 3),
        ):
            with self.subTest(name=name):
                probe = _WriteProbe(effect)
                with ExitStack() as stack:
                    stack.enter_context(patch.object(recipe, "os", probe))
                    observed = stack.enter_context(patch.object(recipe.subprocess, "run", wraps=real_run))
                    stack.enter_context(patch.object(recipe.sys, "argv", ["voice_pipeline_recipe.py"]))
                    stack.enter_context(patch.object(recipe.sys, "stdout", stdout))
                    stack.enter_context(patch.object(recipe.sys, "stderr", stderr))
                    if name == "wrong_fileno":
                        stack.enter_context(patch.object(recipe.sys, "__stdout__", wrong_fd))
                    result = recipe.main()
                self.assertEqual(result, status)
                self.assertEqual(observed.call_count, 3)  # No replay even on output failure.
                self.assertEqual(probe.write.call_args_list, expected_calls)
        self.assertEqual(diverted.getvalue(), "")
        wrong_fd.fileno.assert_called_once_with()

        # Report-independent failure diagnostics must preserve the primary
        # status, with one attempted write at most and never any gate retry.
        for args, primary, message in ((["recipe", "extra"], 2, b"recipe_no_arguments\n"),
                                       (["recipe"], 1, b"recipe_check_failed\n")):
            for outcome, stderr in (([0], sys.stderr), ([OSError("fictional")], sys.stderr),
                                    ([], None), ([], sys.stdout)):
                with self.subTest(primary=primary, diagnostic_present=stderr is not None):
                    probe = _WriteProbe(outcome)
                    with patch.object(recipe, "os", probe), \
                         patch.object(recipe.sys, "argv", args), \
                         patch.object(recipe.sys, "stderr", stderr), \
                         patch.object(recipe, "_run_recipe", side_effect=ValueError("fictional")) as attempted:
                        result = recipe.main()
                    self.assertEqual(result, primary)
                    self.assertEqual(attempted.call_count, int(primary == 1))
                    self.assertEqual(probe.write.call_args_list,
                                     [call(2, message)] if stderr is sys.__stderr__ else [])


if __name__ == "__main__":
    unittest.main()
