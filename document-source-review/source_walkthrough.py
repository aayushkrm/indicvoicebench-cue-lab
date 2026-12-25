"""One fixed constructed document-source walkthrough; not a provider client."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys

HERE = Path(__file__).absolute().parent
CONTROLS_SHA256 = "33bb1dfcb2b8883a045693c71fd25db52d24b3f0abea3ecbf4ce8265acbf62cb"
NAMES = ("review_extract.py", "fixture/constructed-mock-extract.json",
         "fixture/schema.json", "fixture/synthetic-pickup-order.pdf",
         "fixture/expected-regions.json")
CASES = ("coherent-full", "full-missing-annotations", "caller-visible-only",
         "correct-code-wrong-region", "width-loss-high-confidence")
FIELDS = ("pickup_code", "collection_date", "collection_time", "service_fee", "backup_code")
MAX_FIXED = 64 * 1024
MAX_CAPTURE = 16 * 1024  # Post-capture validation of the fixed trusted child.
TIMEOUT = 20


class WalkthroughFailure(ValueError):
    pass


def _require(condition):
    if not condition:
        raise WalkthroughFailure("walkthrough_check_failed")


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _identity(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_nlink, info.st_size,
            info.st_mtime_ns, info.st_ctime_ns)


def _fixed(name, expected):
    _require(name in (*NAMES, "source-walkthrough-controls.json"))
    path = HERE / name
    before_path = path.lstat()
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as fp:
        before = os.fstat(fp.fileno())
        _require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1
                 and 0 < before.st_size <= MAX_FIXED
                 and _identity(before) == _identity(before_path))
        data = fp.read(MAX_FIXED + 1)
        _require(_identity(before) == _identity(os.fstat(fp.fileno()))
                 == _identity(path.lstat()) and len(data) == before.st_size
                 and _sha(data) == expected)
    return data


def _wire(obj):
    return json.dumps(obj, ensure_ascii=True, allow_nan=False,
                      separators=(",", ":")).encode("ascii")


def _requests(locked, controls):
    # Derive only these explicit constructed alternatives. Never reconstruct
    # annotations from caller-visible values, choose an observed case or infer.
    mock = locked["fixture/constructed-mock-extract.json"]
    fresh = lambda: json.loads(mock)
    regions = json.loads(locked["fixture/expected-regions.json"])
    missing = fresh()
    del missing["annotations"]
    wrong = fresh()
    wrong["annotations"]["pickup_code"]["sources"][0]["bbox_norm"] = (
        regions["regions"]["collection_date"]["exact_value_text_box"])
    width = fresh()
    width["result"]["pickup_code"] = "17"
    visible = fresh()["result"]
    inners = (mock, _wire(missing), _wire(visible), _wire(wrong), _wire(width))
    pins = controls["pins"]
    for index, inner in enumerate(inners):
        is_visible = index == 2
        envelope = {
            "schema": ("cue-lab-docai-visible-fields-input/1" if is_visible else
                       "cue-lab-docai-extract-source-input/1"),
            "declared_document_sha256": pins["fixture/synthetic-pickup-order.pdf"],
            "declared_schema_sha256": pins["fixture/schema.json"],
        }
        if is_visible:
            envelope["visible_fields_json_utf8"] = inner.decode("utf-8", "strict")
        else:
            envelope.update(declared_regions_sha256=pins["fixture/expected-regions.json"],
                            minimum_confidence="0.90",
                            extract_json_utf8=inner.decode("utf-8", "strict"))
        yield _wire(envelope), inner, is_visible


def _invoke(raw):
    # Exact child path, no shell, no inherited credentials or Node preload
    # flags. Installed runtimes/PATH entries and checkout ancestors must be
    # trusted. This is not a general subprocess sandbox or streaming cap.
    paths = [p for p in os.environ.get("PATH", os.defpath).split(os.pathsep)
             if p and os.path.isabs(p)]
    _require(bool(paths))
    return subprocess.run(
        [sys.executable, "-I", "-S", "-B", str(HERE / "review_extract.py")],
        cwd=HERE.parent, env={"PATH": os.pathsep.join(paths)}, input=raw,
        capture_output=True, timeout=TIMEOUT)


def _verified_case(raw, inner, visible, expected):
    _require(_sha(raw) == expected["input_sha256"]
             and _sha(inner) == expected["inner_sha256"])
    result = _invoke(raw)
    _require(result.returncode == expected["exit"] and result.stderr == b""
             and 0 < len(result.stdout) <= MAX_CAPTURE
             and len(result.stdout) == expected["stdout_bytes"]
             and _sha(result.stdout) == expected["stdout_sha256"])
    report = json.loads(result.stdout)
    _require(report["declared_fixture_digests_match"] is True
             and report["review_status"] == expected["status"]
             and report["schema"] == ("cue-lab-docai-visible-fields-review/1" if visible
                                     else "cue-lab-docai-extract-source-review/1")
             and report["visible_fields_json_sha256" if visible else "extract_json_sha256"] == _sha(inner))
    rows = report["rows"]
    _require(tuple(row["field"] for row in rows) == FIELDS)
    decisions = [row["decision"] for row in rows]
    counts = [decisions.count(s) for s in ("ACCEPT", "REJECT", "ABSTAIN")]
    row = rows[0]
    comparison = row["comparison"]
    typed = None if comparison is None else comparison["state"].upper()
    _require(counts == expected["counts"] and sum(counts) == len(FIELDS)
             and row["literal_match"] is expected["pickup_literal_match"]
             and row["source_check"] == expected["pickup_source"]
             and typed == expected["pickup_typed"]
             and row["reason"] == expected["pickup_reason"]
             and row["decision"] == expected["pickup_decision"])
    shown = "not run" if typed is None else typed
    literal = "yes" if row["literal_match"] else "no"
    return [
        f'{expected["case"]}: A={counts[0]} R={counts[1]} U={counts[2]} | reviewer exit {result.returncode} | {report["review_status"]}',
        f'  pickup_code: literal match {literal} | {row["source_check"]} | typed {shown} | row {row["decision"]} ({row["reason"]})',
        f'  input SHA-256 {_sha(raw)}',
        f'  report SHA-256 {_sha(result.stdout)}',
    ]


def _run():
    controls = json.loads(_fixed("source-walkthrough-controls.json", CONTROLS_SHA256))
    _require(set(controls["pins"]) == set(NAMES)
             and tuple(e["case"] for e in controls["cases"]) == CASES)
    locked = {name: _fixed(name, controls["pins"][name]) for name in NAMES}
    requests = list(_requests(locked, controls))
    _require(len(requests) == len(CASES))
    lines = ["INVENTED PICKUP SLIP | local written and declared-metadata checks only",
             "Constructed values: pickup 0017; date 2027-01-08; time 21:46; INR 42.01; backup absent.",
             "Constructed confidence 0.97, authored threshold 0.90; neither is calibrated.",
             "A=ACCEPT R=REJECT U=ABSTAIN (row decisions, not overall permission)."]
    for (raw, inner, visible), expected in zip(requests, controls["cases"]):
        lines.extend(_verified_case(raw, inner, visible, expected))
    lines.append("WALKTHROUGH PASS | 5 local reviewer calls | no provider, speech, provenance proof or action authorized")
    return ("\n".join(lines) + "\n").encode("ascii")


def _error(text, code):
    try:
        os.write(2, text)
    except OSError:
        pass
    return code


def main(args):
    if args:
        return _error(b"walkthrough_no_arguments\n", 2)
    try:
        report = _run()
        _require(os.write(1, report) == len(report))
    except Exception:
        return _error(b"walkthrough_check_failed\n", 3)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
