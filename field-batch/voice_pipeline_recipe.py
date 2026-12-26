"""Execute only the bundled invented written-field pipeline placement example."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys

HERE = Path(__file__).absolute().parent
EXAMPLES_SHA256 = "028d4cd2f08308c280f40b6408caa96f620aabc1362823cca26743075524f1c1"
GATE_STDIN_SHA256 = "a4ae97786b53f5788b25049cbd397a08fa222c444a406232cdfb598c40e36cd8"
EXPECTED_IDS = ("fee", "clock", "date")
EXPECTED_CASES = ("all-retained", "changed-and-unresolved", "unresolved-only",
                  "missing-required-date", "final-unavailable", "final-unbound")
MAX_FIXED_FILE = 32 * 1024
MAX_CAPTURE = 1024 * 1024  # post-read validation, not a streaming output limit
TIMEOUT = 10


class _RecipeError(ValueError):
    pass


def _require(condition):
    if not condition:
        raise _RecipeError("recipe_check_failed")


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _fixed_bytes(name, digest):
    # Only the two fixed adjacent files are read. The verified checkout and
    # nonconcurrent trusted caller/ancestors remain prerequisites.
    _require(name in ("voice-pipeline-examples.json", "gate_stdin.py"))
    fd = os.open(HERE / name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as source:
        before = os.fstat(source.fileno())
        _require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1
                 and 0 < before.st_size <= MAX_FIXED_FILE)
        data = source.read(MAX_FIXED_FILE + 1)
        after = os.fstat(source.fileno())
        identity = lambda s: (s.st_dev, s.st_ino, s.st_mode, s.st_nlink,
                              s.st_size, s.st_mtime_ns, s.st_ctime_ns)
        _require(identity(before) == identity(after) and len(data) == before.st_size
                 and _sha(data) == digest)
    return data


def _wire(value):
    return (json.dumps(value, ensure_ascii=True, allow_nan=False,
                       separators=(",", ":")) + "\n").encode("ascii")


def _completed_report(case, raw):
    expected = case["expected"]
    _require(_sha(raw) == expected["stdin_sha256"])
    # The sibling CLI is already independently reviewed and pins its own gate.
    # This small fixed example does not provide a general bounded subprocess
    # or prevent same-user concurrent source replacement or arbitrary OS access.
    result = subprocess.run([sys.executable, "-I", "-S", "-B", str(HERE / "gate_stdin.py")],
                            cwd=HERE.parent, env={}, input=raw, capture_output=True,
                            timeout=TIMEOUT)
    _require(result.returncode == expected["gate_exit"] and result.stderr == b""
             and len(result.stdout) <= MAX_CAPTURE
             and len(result.stdout) == expected["stdout_bytes"]
             and _sha(result.stdout) == expected["stdout_sha256"])
    report = json.loads(result.stdout.decode("ascii"))
    rows = report["rows"]
    _require(report["schema"] == "cue-lab-script-change-gate-result/1"
             and report["proposal_status"] == expected["proposal_status"]
             and tuple(row["id"] for row in rows) == EXPECTED_IDS
             and [row["transition"]["baseline"] for row in rows] == ["ACCEPT"] * 3
             and [row["transition"]["proposed"] for row in rows] == expected["decisions"]
             and [row["proposed_comparison"]["reason"] for row in rows] == expected["comparison_reasons"]
             and [row["proposed_comparison"]["candidate"][key]
                  for row, key in zip(rows, ("minor_units", "minute_of_day", "ymd"))]
             == expected["candidate_values"])
    decisions = expected["decisions"]
    counts = [decisions.count(state) for state in ("ACCEPT", "REJECT", "ABSTAIN")]
    lines = [f'{case["id"]}: required 3/3 | A={counts[0]} R={counts[1]} U={counts[2]} | '
             f'gate exit {result.returncode} | {report["proposal_status"]}']
    for row in rows:
        trace = row["proposed_comparison"]
        reason = trace["reason"]
        if trace["candidate"]["supported"] is False:
            reason += "; " + trace["candidate"]["reason"]
        lines.append(f'  {row["id"]}: {row["transition"]["baseline"]} -> '
                     f'{row["transition"]["proposed"]} ({reason})')
    return lines


def _example_lines(case):
    # These are fixture-only metadata, not an authenticated speech event or a
    # supported interchange format. No finality check can infer from text.
    _require(tuple(case["required_ids"]) == EXPECTED_IDS)
    expected = case["expected"]
    stage = case["stage"]
    if stage in ("RECOGNITION_FINAL_UNAVAILABLE", "RECOGNITION_FINAL_UNBOUND"):
        _require(case["input"] is None and expected == {
            "gate_exit": None, "proposal_status": None, "hold": "NO_BOUND_FINAL"})
        return [f'{case["id"]}: required 3 | no bound final | no gate call | HOLD_NO_BOUND_FINAL'], 0
    _require(stage == "WRITTEN_PREFLIGHT")
    supplied = tuple(row["id"] for row in case["input"]["rows"])
    if supplied != EXPECTED_IDS:
        _require(supplied == ("fee", "clock") and expected == {
            "gate_exit": None, "proposal_status": None, "hold": "REQUIRED_FIELDS_INCOMPLETE"})
        return [f'{case["id"]}: required 2/3 | no gate call | HOLD_REQUIRED_FIELDS_INCOMPLETE'], 0
    return _completed_report(case, _wire(case["input"])), 1


def _run_recipe():
    examples = json.loads(_fixed_bytes("voice-pipeline-examples.json", EXAMPLES_SHA256))
    _fixed_bytes("gate_stdin.py", GATE_STDIN_SHA256)
    cases = examples["cases"]
    _require(tuple(case["id"] for case in cases) == EXPECTED_CASES)
    lines = ["INVENTED WRITTEN PROJECTIONS ONLY | no speech, model or action"]
    calls = []
    for case in cases:
        example, invoked = _example_lines(case)
        lines.extend(example)
        calls.append(invoked)
    _require(calls == [1, 1, 1, 0, 0, 0])
    lines.append("RECIPE PASS | 3 local gate calls; 3 held before gate | no action authorized")
    return "\n".join(lines) + "\n"


def _checked_write(stream, original, fd, payload):
    """One direct CLI write; never fall back to a reused fd or text buffer."""
    try:
        if stream is None or stream is not original or stream.fileno() != fd:
            return False
        return os.write(fd, payload) == len(payload)
    except Exception:
        return False


def _diagnostic(payload):
    # Best effort only; its failure cannot replace the primary exit or retry.
    _checked_write(sys.stderr, sys.__stderr__, 2, payload)


def main():
    if len(sys.argv) != 1:
        _diagnostic(b"recipe_no_arguments\n")
        return 2
    try:
        report = _run_recipe()
    except Exception:
        # No arbitrary exception, path, payload or subprocess diagnostic echoed.
        _diagnostic(b"recipe_check_failed\n")
        return 1
    try:
        payload = report.encode("ascii")
        if payload.endswith(b"\n") and _checked_write(sys.stdout, sys.__stdout__, 1, payload):
            return 0
    except Exception:
        pass
    # The complete report could not be emitted. Never rerun the recipe or
    # attempt to undo partial bytes already accepted by the local descriptor.
    _diagnostic(b"recipe_output_failed\n")
    return 3


if __name__ == "__main__":
    raise SystemExit(main())
