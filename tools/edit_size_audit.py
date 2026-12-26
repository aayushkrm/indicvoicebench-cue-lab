"""Optional retrospective edit-size audit of the fixed public written controls."""
from collections import Counter
from contextlib import ExitStack
from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import types


ROOT = Path(__file__).absolute().parent.parent
SOURCE_BASE = "76ec91938568c1ef82c0bd1d626c5de2f2ddfe05"
STATES = ("ACCEPT", "REJECT", "ABSTAIN")
MAX_FILE = 256 * 1024
PINS = {
    "data/examples.json": "03258460739c45763039a79f8a4af22259a16589aa35047f7be818d2d89714fe",
    "src/cue-check.js": "afc81bd4b3fcac4e9249b748c956b446eeea3877dba9349f7326300a87f82b3d",
    "currency-lab/reviewer-controls.json": "0f26179f7f8d6781ff073da525d45e8db047f6325e843de845eb069895da765a",
    "currency-lab/inr_comparator.py": "270385a1a870a0bc56d2018a4baee4fe14e8633bf8a38c852ba4c42a9884b733",
    "currency-words/reviewer-controls.json": "d1bc9b89b417b81c0982de4058f9a5c985ffd9754e14cbee4060541f6ce16989",
    "currency-words/inr_words.py": "6466f7608b2d525183c965fbf6db21d764e09932a19919ceaa3a3dc49fceab5b",
    "currency-words/reference/inr_comparator.py": "270385a1a870a0bc56d2018a4baee4fe14e8633bf8a38c852ba4c42a9884b733",
    "hindi-clock/reviewer-controls.json": "62cc4e42baeab444deb6bfb5c7a0b25c599641cdc675029d7cdd8b1a0ce0cb28",
    "hindi-clock/hindi_clock.py": "6a9929b113dd454665782cb62dcbf7a60e878f572aeec04c991c1752fbe2fd10",
    "civil-date/reviewer-controls.json": "1086f56f00798e4432fc99979af5423764220416ce72f477df149f95d0d0b711",
    "civil-date/civil_date.py": "27a8ba42eb58053b72b23d553f8bf9b6da72757d60a655a8ea4a24ea25a90336",
}


class AuditFailure(Exception):
    """Fixed outward diagnostic; no source or input text."""


def _require(condition):
    if not condition:
        raise AuditFailure()


def _signature(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_nlink,
            info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _pinned_bytes(name):
    """Fixed reviewed source paths only; no-follow all in-checkout components."""
    _require(name in PINS)
    dflags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    fflags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
    with ExitStack() as stack:
        directory = os.open(ROOT, dflags)
        stack.callback(os.close, directory)
        parts = name.split("/")
        for component in parts[:-1]:
            child = os.open(component, dflags, dir_fd=directory)
            stack.callback(os.close, child)
            directory = child
        before = os.stat(parts[-1], dir_fd=directory, follow_symlinks=False)
        _require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1
                 and 0 < before.st_size <= MAX_FILE)
        fd = os.open(parts[-1], fflags, dir_fd=directory)
        with os.fdopen(fd, "rb") as stream:
            _require(_signature(os.fstat(stream.fileno())) == _signature(before))
            data = stream.read(MAX_FILE + 1)
            terminal = os.stat(parts[-1], dir_fd=directory, follow_symlinks=False)
            _require(len(data) == before.st_size
                     and _signature(os.fstat(stream.fileno())) == _signature(before)
                     and _signature(terminal) == _signature(before)
                     and hashlib.sha256(data).hexdigest() == PINS[name])
        return data


def _python_comparator(name, sources):
    # Compile checked source bytes rather than resolving an ambient Python import.
    module = types.ModuleType("_cue_lab_edit_audit")
    module.__file__ = str(ROOT / name)  # Existing INR words code pins its fixed reference sibling.
    exec(compile(sources[name], "<pinned_written_comparator>", "exec"), module.__dict__)
    _require(type(module.compare) is types.FunctionType)
    return module.compare


# The unchanged browser Core is executed locally, not in an actual browser.
# No request, raw trace or arbitrary module/path is passed to the child.
_NODE = r"""
const fs = require('node:fs'), vm = require('node:vm');
const input = JSON.parse(fs.readFileSync(0, 'utf8'));
const context = {module: {exports: {}}};
vm.runInNewContext(input.source, context, {timeout: 1000});
const compare = context.module.exports.compare;
if (typeof compare !== 'function') process.exit(1);
const result = [];
for (const x of input.catalog.examples) {
  for (const candidate of Object.values(x.candidates)) {
    result.push(compare(x.kind, x.reference, candidate, x.cue).state.toUpperCase());
  }
}
process.stdout.write(JSON.stringify(result));
"""


def _node_states(sources, catalog):
    # Only an installed Node on absolute PATH entries; no source-local executable.
    paths = [p for p in os.environ.get("PATH", os.defpath).split(os.pathsep)
             if os.path.isabs(p)]
    found = shutil.which("node", path=os.pathsep.join(paths)) if paths else None
    _require(found is not None)
    node = Path(found).resolve(strict=True)
    _require(node.is_file() and os.access(node, os.X_OK)
             and not node.is_relative_to(ROOT.resolve(strict=True)))
    wire = json.dumps({"source": sources["src/cue-check.js"].decode("utf-8"),
                       "catalog": catalog}, ensure_ascii=True).encode("ascii")
    completed = subprocess.run([str(node), "-e", _NODE], input=wire, capture_output=True,
                               env={}, cwd="/", timeout=10)
    _require(completed.returncode == 0 and not completed.stderr
             and 0 < len(completed.stdout) <= 1024)
    states = json.loads(completed.stdout)
    _require(type(states) is list and len(states) == 18
             and all(type(s) is str and s in STATES for s in states))
    return iter(states)


def _distance(left, right):
    """Unit-cost token Levenshtein, cross-checked by separate full-matrix DP."""
    rolling = list(range(len(right) + 1))
    for i, a in enumerate(left, 1):
        next_row = [i]
        for j, b in enumerate(right, 1):
            next_row.append(min(rolling[j] + 1, next_row[-1] + 1,
                                rolling[j - 1] + (a != b)))
        rolling = next_row
    matrix = [[0] * (len(right) + 1) for _ in range(len(left) + 1)]
    for i in range(len(left) + 1):
        matrix[i][0] = i
    for j in range(len(right) + 1):
        matrix[0][j] = j
    for i in range(1, len(left) + 1):
        for j in range(1, len(right) + 1):
            matrix[i][j] = min(matrix[i - 1][j] + 1, matrix[i][j - 1] + 1,
                               matrix[i - 1][j - 1] + int(left[i - 1] != right[j - 1]))
    _require(matrix[-1][-1] == rolling[-1])
    return rolling[-1]


def _row(reference, candidate, expected, actual):
    # Labels validate a completed comparison; they are not comparator inputs.
    _require(type(actual) is str and actual in STATES and expected == actual)
    if type(reference) is not str or type(candidate) is not str:
        return actual, None, "non_string"
    left, right = reference.split(), candidate.split()
    if not left:
        return actual, None, "no_reference_tokens"
    return actual, Fraction(_distance(left, right), len(left)), None


def _replay(sources):
    catalog = json.loads(sources["data/examples.json"])
    actual_states = _node_states(sources, catalog)
    browser = []
    identities = set()
    for example in catalog["examples"]:
        for label, candidate in example["candidates"].items():
            identity = (example["id"], label)
            _require(identity not in identities)
            identities.add(identity)
            browser.append(_row(example["reference"], candidate, label.upper(), next(actual_states)))
    _require(next(actual_states, None) is None)
    cohorts = {"browser_catalog": browser}
    for name, key, filename, fields in (
        ("currency-lab", "cases", "inr_comparator.py", ()),
        ("currency-words", "controls", "inr_words.py", ("mode",)),
        ("hindi-clock", "controls", "hindi_clock.py", ("stipulated_minute",)),
        ("civil-date", "rows", "civil_date.py", ("stipulated_date",)),
    ):
        compare = _python_comparator(name + "/" + filename, sources)
        rows = []
        ids = set()
        for fixture in json.loads(sources[name + "/reviewer-controls.json"])[key]:
            _require(fixture["id"] not in ids)
            ids.add(fixture["id"])
            x = fixture["input"] if name == "civil-date" else fixture
            expected = fixture["expected"]["decision"] if name == "civil-date" else fixture["expected"]
            actual = compare(x["reference"], x["candidate"], **{k: x[k] for k in fields})["decision"]
            rows.append(_row(x["reference"], x["candidate"], expected, actual))
        cohorts[name] = rows
    _require([len(rows) for rows in cohorts.values()] == [18, 60, 72, 72, 152])
    return cohorts


def _summarize(rows):
    groups, values = {}, {}
    for state in STATES:
        selected = [(ratio, reason) for decision, ratio, reason in rows if decision == state]
        eligible = [ratio for ratio, reason in selected if reason is None]
        values[state] = eligible
        groups[state] = {
            "total": len(selected), "eligible": len(eligible),
            "excluded": dict(sorted(Counter(reason for _, reason in selected if reason is not None).items())),
            "pass_half": sum(r <= Fraction(1, 2) for r in eligible),
            "zero": sum(r == 0 for r in eligible),
            "min": str(min(eligible)) if eligible else None,
            "max": str(max(eligible)) if eligible else None,
        }
    accept, reject = values["ACCEPT"], values["REJECT"]
    return {
        "total": len(rows), "groups": groups,
        "same_ratio_accept_reject": [str(v) for v in sorted(set(accept) & set(reject))],
        "any_lower_is_better_cutoff_separates_all_eligible_A_R": (
            max(accept) < min(reject) if accept and reject else None),
    }


def audit():
    sources = {name: _pinned_bytes(name) for name in PINS}
    cohorts = _replay(sources)
    result = {name: _summarize(rows) for name, rows in cohorts.items()}
    excluded = [(decision, reason) for rows in cohorts.values()
                for decision, _, reason in rows if reason is not None]
    _require(len(excluded) == 7 and all(item == ("ABSTAIN", "non_string") for item in excluded))
    _require(all(_pinned_bytes(name) == sources[name] for name in PINS))
    return {
        "scope": "RETROSPECTIVE_CONSTRUCTED_VISIBLE_CONTROLS_NOT_SPEECH_OR_MODEL_ACCURACY",
        "source_control_base": SOURCE_BASE,
        "dependency_pins_verified_before_after": len(PINS),
        "screen": "token edit count / reference token count <= 1/2",
        "inventory": {"total": 374, "eligible": 367, "excluded": 7},
        "cohorts": result,
    }


def _diagnostic(code):
    try:
        if sys.stderr is not None:
            os.write(2, (code + "\n").encode("ascii"))
    except Exception:
        pass


def main():
    if len(sys.argv) != 1:
        _diagnostic("invalid_arguments")
        return 2
    try:
        report = (json.dumps(audit(), ensure_ascii=True, sort_keys=True,
                             separators=(",", ":"), allow_nan=False) + "\n").encode("ascii")
        _require(sys.stdout is not None and os.write(1, report) == len(report))
        return 0
    except Exception:
        _diagnostic("audit_failed")
        return 3


if __name__ == "__main__":
    raise SystemExit(main())

