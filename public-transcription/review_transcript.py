"""Offline two-record declared intent / transcription receipt review.

Uses one exact original time/code Core comparison, never a service request.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys


INTENT_MAX = 16384
RECEIPT_MAX = 1048576
INPUT_MAX = INTENT_MAX + RECEIPT_MAX
INTENT_UNITS = 2048
STRUCTURAL_MAX = 64
WORKER_INPUT_MAX = 2097152
OUTPUT_MAX = 8192
CORE_BYTES = 4590
CORE_SHA256 = "afc81bd4b3fcac4e9249b748c956b446eeea3877dba9349f7326300a87f82b3d"
ROOT = Path(__file__).absolute().parent.parent
CORE_PATH = ROOT / "src" / "cue-check.js"
LANG_PATTERN = re.compile(r"(?:[A-Za-z]{2,3}(?:-[A-Za-z]{2})?|unknown)", re.ASCII)
INTENT_SCHEMA = "cue-lab-written-intent/1"
RESULT_SCHEMA = "cue-lab-written-transcript-review/1"
BOUND_INTENT_SCHEMA = "cue-lab-written-intent/2"
BOUND_RECEIPT_SCHEMA = "cue-lab-local-transcription-receipt/1"
BOUND_RESULT_SCHEMA = "cue-lab-written-transcript-review/2"
WAV_SHA256_PATTERN = re.compile(r"[0-9a-f]{64}", re.ASCII)
STATUS_EXIT = {"accept": 0, "reject": 10, "abstain": 11}
TRACE_FIELDS = ("state", "reason", "observed", "detail")

# Fixed worker code only. The exact SHA-checked Core bytes, not a path to
# reread, are transported as data to a fresh VM with a module binding.
STATIC_WORKER = """const fs = require('node:fs'), vm = require('node:vm');
const input = JSON.parse(fs.readFileSync(0, 'utf8'));
const moduleBinding = {exports: {}};
vm.runInNewContext(input.core, {module: moduleBinding}, {timeout: 1000});
const compare = moduleBinding.exports.compare;
if (typeof compare !== 'function' || moduleBinding.exports.MAX_TEXT_LENGTH !== 480) process.exit(3);
const result = compare(input.kind, input.reference, input.transcript, input.stipulatedCue);
process.stdout.write(JSON.stringify(result) + '\\n');"""


class Refusal(Exception):
    """Fixed, sanitized error code and exit; never pass through input/errors."""

    def __init__(self, code, exit_code=2):
        super().__init__(code)
        self.code = code
        self.exit_code = exit_code


def digest(data):
    return hashlib.sha256(data).hexdigest()


def _read_stdin():
    try:
        if os.isatty(0):
            raise Refusal("stdin_tty")
        data = bytearray()
        while len(data) <= INPUT_MAX:
            block = os.read(0, min(8192, INPUT_MAX + 1 - len(data)))
            if not block:
                return bytes(data)
            data.extend(block)
    except Refusal:
        raise
    except Exception:
        raise Refusal("stdin_io", 3) from None
    raise Refusal("input_limit")


def _split(raw):
    if len(raw) > INPUT_MAX:
        raise Refusal("input_limit")
    if raw.count(b"\n") != 2 or not raw.endswith(b"\n") or b"\r" in raw:
        raise Refusal("record_framing")
    first, second, terminal = raw.split(b"\n")
    if not first or not second or terminal:
        raise Refusal("record_framing")
    first += b"\n"
    second += b"\n"
    if len(first) > INTENT_MAX:
        raise Refusal("intent_limit")
    if len(second) > RECEIPT_MAX:
        raise Refusal("receipt_limit")
    return first, second


def _scan(text):
    """Bound flat structure; leave JSON syntax and escapes to native parser."""
    quoted = escaped = False
    count = depth = 0
    for char in text:
        if quoted:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                quoted = False
        elif char == '"':
            quoted = True
        elif char in "[]{},:":
            count += 1
            if count > STRUCTURAL_MAX:
                raise Refusal("json_structure_limit")
            if char in "[]":
                raise Refusal("json_flat_structure")
            if char == "{":
                depth += 1
                if depth > 1:
                    raise Refusal("json_flat_structure")
            elif char == "}":
                depth = max(0, depth - 1)


def _unique(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise Refusal("duplicate_key")
        obj[key] = value
    return obj


def _number(_):
    raise Refusal("invalid_json_number")


def _scalar_strings(value):
    # Flat input only. Standard JSON decodes valid escaped surrogate pairs
    # into scalars; refuse isolated surrogates instead of replacing them.
    strings = [value] if type(value) is str else (
        list(value) + [v for v in value.values() if type(v) is str]
        if type(value) is dict else [])
    try:
        for text in strings:
            text.encode("utf-8", "strict")
    except UnicodeError:
        raise Refusal("non_scalar_unicode") from None


def _parse_record(raw):
    try:
        text = raw.decode("utf-8", "strict")
    except UnicodeError:
        raise Refusal("invalid_utf8") from None
    if text.startswith("\ufeff"):
        raise Refusal("invalid_json_bom")
    _scan(text)
    try:
        value = json.loads(text, strict=True, object_pairs_hook=_unique,
                           parse_int=_number, parse_float=_number, parse_constant=_number)
    except (ValueError, RecursionError):
        raise Refusal("invalid_json") from None
    _scalar_strings(value)
    return value


def _parse_bound(first, second, intent):
    if (set(intent) != {"schema", "kind", "reference", "stipulatedCue", "expected_wav_sha256"}
            or any(type(value) is not str for value in intent.values())
            or intent["kind"] not in ("clock", "identifier")):
        raise Refusal("invalid_bound_intent")
    if any(len(intent[k].encode("utf-16-le")) // 2 > INTENT_UNITS
           for k in ("reference", "stipulatedCue")):
        raise Refusal("intent_text_limit")
    expected = intent["expected_wav_sha256"]
    if not WAV_SHA256_PATTERN.fullmatch(expected):
        raise Refusal("invalid_expected_wav_sha256")
    receipt = _parse_record(second)
    keys = {"schema", "wav_sha256", "transcript"}
    if (type(receipt) is not dict or set(receipt) not in (keys, keys | {"language_code"})
            or receipt["schema"] != BOUND_RECEIPT_SCHEMA
            or type(receipt["wav_sha256"]) is not str
            or type(receipt["transcript"]) is not str):
        raise Refusal("invalid_bound_receipt")
    language = receipt.get("language_code")
    if language is not None and (type(language) is not str or not LANG_PATTERN.fullmatch(language)):
        raise Refusal("invalid_bound_receipt")
    wav_hash = receipt["wav_sha256"]
    if not WAV_SHA256_PATTERN.fullmatch(wav_hash):
        raise Refusal("invalid_receipt_wav_sha256")
    if wav_hash != expected:
        raise Refusal("wav_digest_mismatch")
    return (intent["kind"], intent["reference"], receipt["transcript"],
            intent["stipulatedCue"], digest(first), digest(second), wav_hash)


def _parse(raw):
    first, second = _split(raw)
    intent = _parse_record(first)
    if type(intent) is dict and intent.get("schema") == BOUND_INTENT_SCHEMA:
        return _parse_bound(first, second, intent)
    if (type(intent) is not dict
            or set(intent) != {"schema", "kind", "reference", "stipulatedCue"}
            or any(type(value) is not str for value in intent.values())
            or intent["schema"] != INTENT_SCHEMA
            or intent["kind"] not in ("clock", "identifier")):
        raise Refusal("invalid_intent")
    if any(len(intent[k].encode("utf-16-le")) // 2 > INTENT_UNITS
           for k in ("reference", "stipulatedCue")):
        raise Refusal("intent_text_limit")
    receipt = _parse_record(second)
    if (type(receipt) is not dict
            or set(receipt) not in ({"transcript"}, {"transcript", "language_code"})
            or type(receipt["transcript"]) is not str):
        raise Refusal("invalid_receipt")
    language = receipt.get("language_code")
    if language is not None and (type(language) is not str or not LANG_PATTERN.fullmatch(language)):
        raise Refusal("invalid_receipt")
    return (intent["kind"], intent["reference"], receipt["transcript"],
            intent["stipulatedCue"], digest(first), digest(second))


def _identity(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_nlink, info.st_size,
            info.st_mtime_ns, info.st_ctime_ns)



def _record_path(path, role):
    # CLI options are exact; a dash-leading filename can use ./-name.
    if (type(path) is not str or not path or path.startswith("-")
            or "\x00" in path or path.rsplit(os.sep, 1)[-1] in ("", ".", "..")):
        raise Refusal(role + "_file_path")
    return path


def _read_record_file(path, role, cap):
    # Trusted checkout and caller-selected private directory ancestors. Refuse
    # special/direct symlink/hard-linked files, bound reads and detect observed
    # changes. Retain the captured bytes; do not reopen for parsing.
    try:
        selected = os.lstat(path)
        if (not stat.S_ISREG(selected.st_mode) or selected.st_nlink != 1
                or selected.st_ino == 0):
            raise Refusal(role + "_file_type")
        if selected.st_size > cap:
            raise Refusal(role + "_limit")
        identity = _identity(selected)
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
        fd = os.open(path, flags)
        try:
            if _identity(os.fstat(fd)) != identity:
                raise Refusal(role + "_file_changed", 3)
            data = bytearray()
            while len(data) <= cap:
                block = os.read(fd, min(8192, cap + 1 - len(data)))
                if not block:
                    break
                data.extend(block)
            if (len(data) != selected.st_size or len(data) > cap
                    or _identity(os.fstat(fd)) != identity
                    or _identity(os.lstat(path)) != identity):
                raise Refusal(role + "_file_changed", 3)
        finally:
            os.close(fd)
        raw = bytes(data)
        if len(raw) < 2 or raw.count(b"\n") != 1 or not raw.endswith(b"\n") or b"\r" in raw:
            raise Refusal(role + "_file_framing")
        return raw, identity
    except Refusal:
        raise
    except Exception:
        raise Refusal(role + "_file_io", 3) from None


def _recheck_record_file(path, role, identity):
    try:
        unchanged = _identity(os.lstat(path)) == identity
    except Exception:
        raise Refusal(role + "_file_changed", 3) from None
    if not unchanged:
        raise Refusal(role + "_file_changed", 3)


def _read_inputs(argv):
    if not argv:
        return _read_stdin()
    if (type(argv) not in (list, tuple) or len(argv) != 4
            or any(type(arg) is not str for arg in argv)
            or argv[0] != "--intent-file" or argv[2] != "--receipt-file"):
        raise Refusal("invalid_arguments")
    # The two roles are separately captured and independently framed before
    # the original parser/worker. Stdin is not consulted in this explicit mode.
    intent = _record_path(argv[1], "intent")
    receipt = _record_path(argv[3], "receipt")
    first, first_identity = _read_record_file(intent, "intent", INTENT_MAX)
    second, second_identity = _read_record_file(receipt, "receipt", RECEIPT_MAX)
    if first_identity[:2] == second_identity[:2]:
        raise Refusal("same_input_file")
    # Check each selected path once more before passing captured data on. This
    # is not an atomic two-file snapshot or a guarantee against hostile actors.
    _recheck_record_file(intent, "intent", first_identity)
    _recheck_record_file(receipt, "receipt", second_identity)
    return first + second


def _load_core():
    # This fixed terminal path is relative to trusted checkout ancestors.
    # Bound and capture exact bytes once, refuse special/direct symlink and
    # observed changes; only the captured checked source goes to the worker.
    try:
        selected = os.lstat(CORE_PATH)
        if (not stat.S_ISREG(selected.st_mode) or selected.st_nlink != 1
                or selected.st_size != CORE_BYTES):
            raise Refusal("core_integrity", 3)
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
        fd = os.open(CORE_PATH, flags)
        try:
            if _identity(os.fstat(fd)) != _identity(selected):
                raise Refusal("core_integrity", 3)
            data = bytearray()
            while len(data) <= CORE_BYTES:
                block = os.read(fd, min(8192, CORE_BYTES + 1 - len(data)))
                if not block:
                    break
                data.extend(block)
            if (len(data) != CORE_BYTES
                    or _identity(os.fstat(fd)) != _identity(selected)
                    or _identity(os.lstat(CORE_PATH)) != _identity(selected)
                    or digest(data) != CORE_SHA256):
                raise Refusal("core_integrity", 3)
        finally:
            os.close(fd)
        return bytes(data).decode("utf-8", "strict")
    except Exception:
        raise Refusal("core_integrity", 3) from None


def _node_path():
    try:
        # Same absolute-entry trust boundary as the release verifier.
        dirs = [p for p in os.environ.get("PATH", os.defpath).split(os.pathsep)
                if os.path.isabs(p)]
        node = shutil.which("node", path=os.pathsep.join(dirs)) if dirs else None
        if not node:
            raise Refusal("node_unavailable", 3)
        path = str(Path(node).resolve(strict=True))
        if (not os.path.isabs(path) or os.pathsep in path
                or not stat.S_ISREG(os.stat(path).st_mode) or not os.access(path, os.X_OK)):
            raise Refusal("node_unavailable", 3)
        return path
    except Exception:
        raise Refusal("node_unavailable", 3) from None


def _worker_trace(raw, kind):
    # Post-capture cap for the fixed trusted child, not a streaming pipe cap.
    try:
        if (type(raw) is not bytes or not 0 < len(raw) <= OUTPUT_MAX
                or raw.count(b"\n") != 1 or not raw.endswith(b"\n") or b"\r" in raw):
            raise Refusal("unexpected_trace", 3)
        trace = _parse_record(raw)
        if (type(trace) is not dict or set(trace) != set(TRACE_FIELDS)
                or type(trace["state"]) is not str or trace["state"] not in STATUS_EXIT
                or type(trace["reason"]) is not str
                or not re.fullmatch(r"[a-z][a-z-]{0,63}", trace["reason"], flags=re.ASCII)
                or type(trace["detail"]) is not str or len(trace["detail"]) > 512
                or any(not 32 <= ord(c) <= 126 for c in trace["detail"])):
            raise Refusal("unexpected_trace", 3)
        observed = trace["observed"]
        pattern = r"[0-9]{1,32}" if kind == "identifier" else r"(?:[01][0-9]|2[0-3]):[0-5][0-9]"
        if observed is not None and (type(observed) is not str
                                     or not re.fullmatch(pattern, observed, flags=re.ASCII)):
            raise Refusal("unexpected_trace", 3)
        return {k: trace[k] for k in TRACE_FIELDS}
    except Exception:
        raise Refusal("unexpected_trace", 3) from None


def _compare(kind, reference, transcript, cue):
    core = _load_core()
    node = _node_path()
    try:
        payload = json.dumps({"core":core, "kind":kind, "reference":reference,
                              "transcript":transcript, "stipulatedCue":cue},
                             ensure_ascii=False, allow_nan=False,
                             separators=(",", ":")).encode("utf-8", "strict")
        if len(payload) > WORKER_INPUT_MAX:
            raise Refusal("worker_input", 3)
    except Exception:
        raise Refusal("worker_input", 3) from None
    try:
        result = subprocess.run([node, "-e", STATIC_WORKER], input=payload,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                cwd=ROOT, env={}, shell=False, timeout=10, check=False)
        if result.returncode != 0:
            raise Refusal("worker_failed", 3)
    except subprocess.TimeoutExpired:
        raise Refusal("worker_timeout", 3) from None
    except Exception:
        raise Refusal("worker_failed", 3) from None
    return _worker_trace(result.stdout, kind)


def _report(kind, reference, transcript, cue, intent_hash, receipt_hash, wav_hash=None):
    comparison = _compare(kind, reference, transcript, cue)
    report = {"schema":RESULT_SCHEMA, "kind":kind, "intent_sha256":intent_hash,
              "receipt_sha256":receipt_hash, "core_sha256":CORE_SHA256,
              "comparison":comparison}
    if wav_hash is not None:
        # Equality of two declared local digests, not source authentication.
        report = {"schema":BOUND_RESULT_SCHEMA, "kind":kind, "intent_sha256":intent_hash,
                  "receipt_sha256":receipt_hash, "core_sha256":CORE_SHA256,
                  "wav_sha256":wav_hash, "local_wav_digest_match":True,
                  "comparison":comparison}
    try:
        raw = (json.dumps(report, ensure_ascii=True, allow_nan=False,
                          separators=(",", ":")) + "\n").encode("ascii")
    except Exception:
        raise Refusal("output_serialization", 3) from None
    if len(raw) > OUTPUT_MAX:
        raise Refusal("output_limit", 3)
    return raw, STATUS_EXIT[comparison["state"]]


def main(argv=None):
    try:
        raw, exit_code = _report(*_parse(_read_inputs(sys.argv[1:] if argv is None else argv)))
        try:
            if os.write(1, raw) != len(raw):
                raise Refusal("stdout_io", 3)
        except Exception:
            raise Refusal("stdout_io", 3) from None
        return exit_code
    except Refusal as refusal:
        try:
            os.write(2, (refusal.code + "\n").encode("ascii"))
        except Exception:
            pass
        return refusal.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
