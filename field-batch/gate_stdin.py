"""Bounded local JSON stdin/stdout transport for the unchanged script-change gate."""
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import types


MAX_INPUT_BYTES = 1048576
MAX_OUTPUT_BYTES = 1048576
MAX_STRUCTURAL = 4096
MAX_DEPTH = 8
MAX_INTEGER_DIGITS = 10
MAX_SOURCE_BYTES = 32768
_GATE_SHA256 = "eca93033b64b994e5dbc13b270a30360e6e3e2bb55ed9bbed2f33f77dc15fe77"
_SOURCE_ROOT = Path(__file__).absolute().parent.parent
_RESULT_SCHEMA = "cue-lab-script-change-gate-result/1"
_STATUS_EXIT = {
    "ALL_WRITTEN_CHECKS_ACCEPTED": 0,
    "BLOCK_PROPOSED_REJECT": 10,
    "REVIEW_PROPOSED_ABSTAIN": 11,
}
_INPUT_CODES = frozenset({
    "invalid_gate", "invalid_schema", "invalid_row_fields", "invalid_route",
    "invalid_id", "duplicate_id", "invalid_stipulation", "invalid_text", "text_budget",
})
_OPERATION_CODES = frozenset({"module_integrity", "comparison_failed", "unexpected_batch_result"})


class Refusal(Exception):
    """Internal fixed diagnostic and process exit; no raw exception/data text."""

    def __init__(self, code, exit_code=2):
        super().__init__(code)
        self.code = code
        self.exit_code = exit_code


def _read_stdin():
    try:
        if os.isatty(0):
            raise Refusal("stdin_tty")
        data = bytearray()
        while len(data) <= MAX_INPUT_BYTES:
            block = os.read(0, min(8192, MAX_INPUT_BYTES + 1 - len(data)))
            if not block:
                return bytes(data)
            data.extend(block)
    except Refusal:
        raise
    except Exception:
        raise Refusal("stdin_io", 3) from None
    raise Refusal("input_limit")


def _scan(text):
    """Bound nesting and structural punctuation; leave grammar to JSON."""
    quoted = escaped = False
    depth = count = 0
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
            if count > MAX_STRUCTURAL:
                raise Refusal("json_structure_limit")
            if char in "[{":
                depth += 1
                if depth > MAX_DEPTH:
                    raise Refusal("json_depth_limit")
            elif char in "]}":
                depth = max(0, depth - 1)


def _unique_object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise Refusal("duplicate_key")
        value[key] = item
    return value


def _integer(token):
    if len(token) - int(token.startswith("-")) > MAX_INTEGER_DIGITS:
        raise Refusal("integer_token_limit")
    return int(token)


def _noninteger(_token):
    raise Refusal("invalid_json_number")


def _parse(raw):
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        raise Refusal("invalid_utf8") from None
    if text.startswith("\ufeff"):
        raise Refusal("invalid_json_bom")
    _scan(text)
    try:
        return json.loads(text, strict=True, object_pairs_hook=_unique_object,
                          parse_int=_integer, parse_float=_noninteger, parse_constant=_noninteger)
    except (ValueError, RecursionError):
        raise Refusal("invalid_json") from None


def _file_identity(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_nlink,
            info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _dir_identity(info):
    return (info.st_dev, info.st_ino, info.st_mode)


def _directory_flags():
    return os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC


def _load_gate():
    """Fixed sibling source only; no ambient import or cache registration."""
    try:
        root = _SOURCE_ROOT
        with ExitStack() as closes:
            before_root = os.lstat(root)
            if not stat.S_ISDIR(before_root.st_mode):
                raise Refusal("module_integrity", 3)
            root_fd = os.open(root, _directory_flags())
            closes.callback(os.close, root_fd)
            if _dir_identity(os.fstat(root_fd)) != _dir_identity(before_root):
                raise Refusal("module_integrity", 3)
            before_dir = os.stat("field-batch", dir_fd=root_fd, follow_symlinks=False)
            if not stat.S_ISDIR(before_dir.st_mode):
                raise Refusal("module_integrity", 3)
            directory = os.open("field-batch", _directory_flags(), dir_fd=root_fd)
            closes.callback(os.close, directory)
            if _dir_identity(os.fstat(directory)) != _dir_identity(before_dir):
                raise Refusal("module_integrity", 3)
            name = "script_change_gate.py"
            before = os.stat(name, dir_fd=directory, follow_symlinks=False)
            if (not stat.S_ISREG(before.st_mode) or before.st_nlink != 1
                    or not 0 < before.st_size <= MAX_SOURCE_BYTES):
                raise Refusal("module_integrity", 3)
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
                         dir_fd=directory)
            closes.callback(os.close, fd)
            if _file_identity(os.fstat(fd)) != _file_identity(before):
                raise Refusal("module_integrity", 3)
            data = bytearray()
            while len(data) <= MAX_SOURCE_BYTES:
                block = os.read(fd, min(8192, MAX_SOURCE_BYTES + 1 - len(data)))
                if not block:
                    break
                data.extend(block)
            terminal = os.stat(name, dir_fd=directory, follow_symlinks=False)
            terminal_dir = os.stat("field-batch", dir_fd=root_fd, follow_symlinks=False)
            if (len(data) != before.st_size or len(data) > MAX_SOURCE_BYTES
                    or _file_identity(os.fstat(fd)) != _file_identity(before)
                    or _file_identity(terminal) != _file_identity(before)
                    or _dir_identity(terminal_dir) != _dir_identity(before_dir)
                    or _dir_identity(os.lstat(root)) != _dir_identity(before_root)
                    or hashlib.sha256(data).hexdigest() != _GATE_SHA256):
                raise Refusal("module_integrity", 3)
        module = types.ModuleType("_cue_lab_pinned_stdin_gate")
        module.__file__ = str(root / "field-batch" / "script_change_gate.py")
        exec(compile(bytes(data), "<cue_lab_pinned_stdin_gate>", "exec"), module.__dict__)
        compare = module.compare_script_change_gate
        refusal = module.GateError
        if (type(compare) is not types.FunctionType or type(refusal) is not type
                or not issubclass(refusal, ValueError)):
            raise Refusal("module_integrity", 3)
        return compare, refusal
    except Exception:
        raise Refusal("module_integrity", 3) from None


def _compare(value):
    compare, gate_error = _load_gate()
    try:
        return compare(value)
    except gate_error as error:
        args = error.args
        if type(args) is tuple and len(args) == 1 and type(args[0]) is str:
            if args[0] in _INPUT_CODES:
                raise Refusal(args[0]) from None
            if args[0] in _OPERATION_CODES:
                raise Refusal(args[0], 3) from None
        raise Refusal("gate_failure", 3) from None
    except Exception:
        raise Refusal("gate_failure", 3) from None


def _encode(report):
    if (type(report) is not dict or len(report) != 4
            or not all(type(key) is str for key in report)
            or set(report) != {"schema", "proposal_status", "rows", "route_transitions"}
            or type(report["schema"]) is not str or report["schema"] != _RESULT_SCHEMA
            or type(report["proposal_status"]) is not str
            or report["proposal_status"] not in _STATUS_EXIT
            or type(report["rows"]) is not list or type(report["route_transitions"]) is not dict):
        raise Refusal("unexpected_gate_result", 3)
    try:
        payload = (json.dumps(report, ensure_ascii=True, allow_nan=False,
                              separators=(",", ":")) + "\n").encode("ascii")
    except Exception:
        raise Refusal("output_serialization", 3) from None
    if len(payload) > MAX_OUTPUT_BYTES:
        raise Refusal("output_limit", 3)
    return payload, _STATUS_EXIT[report["proposal_status"]]


def main(argv=None):
    """CLI entry point, returning its fixed process exit code."""
    try:
        arguments = sys.argv[1:] if argv is None else argv
        if arguments:
            raise Refusal("invalid_arguments")
        payload, exit_code = _encode(_compare(_parse(_read_stdin())))
        try:
            if os.write(1, payload) != len(payload):
                raise Refusal("stdout_io", 3)
        except Exception:
            raise Refusal("stdout_io", 3) from None
        return exit_code
    except Refusal as error:
        try:
            os.write(2, (error.code + "\n").encode("ascii"))
        except Exception:
            pass
        return error.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
