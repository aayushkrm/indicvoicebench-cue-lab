"""One-request, loopback-only written review for one fixed invented intent."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import socket
import stat
import sys
import time
import types
import unicodedata


HERE = Path(__file__).absolute().parent
HOST = "127.0.0.1"
ROUTE = "/review"
INPUT_SCHEMA = "cue-lab-loopback-review-input/1"
RESULT_SCHEMA = "cue-lab-loopback-review-result/1"
IDS = ("fee", "clock", "date")
ROUTES = ("inr_numeric_to_words", "hindi_tagged_clock", "civil_date")
STATES = ("ACCEPT", "REJECT", "ABSTAIN")
MAX_HEADER = 4096
MAX_BODY = 8192
MAX_LINE = 512
MAX_FIXED = 32768
ACCEPT_SECONDS = 30
READ_SECONDS = 3
WRITE_SECONDS = 3
PINS = {
    "voice-pipeline-examples.json": "028d4cd2f08308c280f40b6408caa96f620aabc1362823cca26743075524f1c1",
    "gate_stdin.py": "a4ae97786b53f5788b25049cbd397a08fa222c444a406232cdfb598c40e36cd8",
}
STATUS_EXIT = {
    "ALL_WRITTEN_CHECKS_ACCEPTED": 0,
    "BLOCK_PROPOSED_REJECT": 10,
    "REVIEW_PROPOSED_ABSTAIN": 11,
}
HTTP_REASONS = {
    200: "OK", 400: "Bad Request", 404: "Not Found", 405: "Method Not Allowed",
    408: "Request Timeout", 411: "Length Required", 413: "Content Too Large",
    415: "Unsupported Media Type", 431: "Request Header Fields Too Large",
    500: "Internal Server Error",
}


class RequestRefused(Exception):
    """Fixed HTTP status only, never raw request content."""

    def __init__(self, status=400):
        super().__init__(status)
        self.status = status


class LocalFailure(Exception):
    pass


def _require(condition):
    if not condition:
        raise LocalFailure()


def _identity(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_nlink,
            info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _fixed_bytes(name):
    """Read only fixed pinned siblings in the trusted checkout."""
    _require(name in PINS)
    directory = os.open(HERE, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        _require(os.path.samestat(os.fstat(directory), os.lstat(HERE)))
        before = os.stat(name, dir_fd=directory, follow_symlinks=False)
        _require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1
                 and 0 < before.st_size <= MAX_FIXED)
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
                     dir_fd=directory)
        with os.fdopen(fd, "rb") as source:
            _require(_identity(os.fstat(source.fileno())) == _identity(before))
            data = source.read(MAX_FIXED + 1)
            terminal = os.stat(name, dir_fd=directory, follow_symlinks=False)
            _require(len(data) == before.st_size
                     and _identity(os.fstat(source.fileno())) == _identity(before)
                     and _identity(terminal) == _identity(before)
                     and os.path.samestat(os.fstat(directory), os.lstat(HERE))
                     and hashlib.sha256(data).hexdigest() == PINS[name])
        return data
    finally:
        os.close(directory)


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise RequestRefused()
        result[key] = value
    return result


def _reject_number(_):
    raise RequestRefused()


def _parse_body(raw):
    """Exactly one shallow UTF-8 object with four string members."""
    if not 0 < len(raw) <= MAX_BODY:
        raise RequestRefused(413 if len(raw) > MAX_BODY else 400)
    try:
        text = raw.decode("utf-8", errors="strict")
        if text.startswith("\ufeff"):
            raise RequestRefused()
        depth = count = 0
        quoted = escaped = False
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
                if char in "[{":
                    depth += 1
                elif char in "]}":
                    depth -= 1
                if count > 32 or not 0 <= depth <= 1:
                    raise RequestRefused()
        result = json.loads(text, strict=True, object_pairs_hook=_unique,
                            parse_int=_reject_number, parse_float=_reject_number,
                            parse_constant=_reject_number)
        if (type(result) is not dict or set(result) != {"schema", *IDS}
                or result["schema"] != INPUT_SCHEMA):
            raise RequestRefused()
        for key in IDS:
            line = result[key]
            if (type(line) is not str or not 1 <= len(line) <= MAX_LINE or line.isspace()
                    or any(unicodedata.category(c) in ("Cc", "Cf", "Cs", "Zl", "Zp")
                           for c in line)):
                raise RequestRefused()
            line.encode("utf-8", errors="strict")
        return result
    except (UnicodeError, ValueError, RecursionError):
        raise RequestRefused() from None


def _fixed_input(candidate):
    fixture = json.loads(_fixed_bytes("voice-pipeline-examples.json"))
    case = fixture["cases"][0]
    value = case["input"]
    _require(case["id"] == "all-retained" and case["stage"] == "WRITTEN_PREFLIGHT"
             and tuple(case["required_ids"]) == IDS
             and value["schema"] == "cue-lab-script-change-gate-input/1"
             and tuple(row["id"] for row in value["rows"]) == IDS
             and tuple(row["route"] for row in value["rows"]) == ROUTES)
    for row in value["rows"]:
        row["proposed"] = candidate[row["id"]]
    return value


def _load_gate():
    # Compile the exact checked transport bytes, not an ambient import.
    data = _fixed_bytes("gate_stdin.py")
    module = types.ModuleType("_cue_lab_pinned_loopback_gate")
    module.__file__ = str(HERE / "gate_stdin.py")
    exec(compile(data, "<cue_lab_pinned_loopback_gate>", "exec"), module.__dict__)
    _require(type(module._compare) is types.FunctionType)
    return module._compare


def _envelope(status, decisions=None):
    return {"schema": RESULT_SCHEMA, "review_only": True, "action_authorized": False,
            "proposal_status": status, "decisions": decisions}


def _summarize(report):
    """Validate identities and states; never serialize the original raw traces."""
    _require(type(report) is dict
             and set(report) == {"schema", "proposal_status", "rows", "route_transitions"}
             and report["schema"] == "cue-lab-script-change-gate-result/1"
             and type(report["rows"]) is list and len(report["rows"]) == len(IDS)
             and type(report["route_transitions"]) is dict)
    decisions = {}
    for field, route, row in zip(IDS, ROUTES, report["rows"]):
        _require(type(row) is dict and set(row) == {
            "id", "route", "baseline_comparison", "proposed_comparison", "transition", "flags"
        } and row["id"] == field and row["route"] == route
            and type(row["transition"]) is dict
            and set(row["transition"]) == {"baseline", "proposed"}
            and type(row["baseline_comparison"]) is dict
            and type(row["proposed_comparison"]) is dict
            and row["baseline_comparison"]["decision"] == "ACCEPT"
            and row["transition"]["baseline"] == "ACCEPT")
        state = row["transition"]["proposed"]
        _require(type(state) is str and state in STATES
                 and row["proposed_comparison"]["decision"] == state)
        decisions[field] = state
    status = ("BLOCK_PROPOSED_REJECT" if "REJECT" in decisions.values() else
              "REVIEW_PROPOSED_ABSTAIN" if "ABSTAIN" in decisions.values() else
              "ALL_WRITTEN_CHECKS_ACCEPTED")
    _require(report["proposal_status"] == status)
    return _envelope(status, decisions)


def _review(candidate):
    value = _fixed_input(candidate)
    compare = _load_gate()
    return _summarize(compare(value))  # Exactly one unchanged pinned gate call.


def _recv(connection, amount, deadline):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError()
    connection.settimeout(remaining)
    return connection.recv(amount)


def _header_length(raw, port):
    # A deliberately narrow HTTP/1.1 request, with no proxy/chunking support.
    lines = raw.split(b"\r\n")
    match = re.fullmatch(rb"([A-Z]{1,16}) ([\x21-\x7e]{1,256}) HTTP/1\.1", lines[0])
    if not match:
        raise RequestRefused()
    method, route = match.groups()
    if method != b"POST":
        raise RequestRefused(405)
    if route != ROUTE.encode("ascii"):
        raise RequestRefused(404)
    headers = {}
    allowed = {b"host", b"content-type", b"content-length", b"connection",
               b"accept", b"user-agent", b"accept-encoding"}
    for line in lines[1:]:
        match = re.fullmatch(rb"([A-Za-z0-9-]{1,32}):([\x20-\x7e]{1,512})", line)
        if not match:
            raise RequestRefused()
        key, value = match.groups()
        key = key.lower()
        if key not in allowed or key in headers:
            raise RequestRefused()
        headers[key] = value.strip(b" ")
        if not headers[key]:
            raise RequestRefused()
    if headers.get(b"host") != f"{HOST}:{port}".encode("ascii"):
        raise RequestRefused()
    if b"connection" in headers and headers[b"connection"].lower() != b"close":
        raise RequestRefused()
    if headers.get(b"content-type") != b"application/json":
        raise RequestRefused(415)
    if b"content-length" not in headers:
        raise RequestRefused(411)
    length = headers[b"content-length"]
    if not re.fullmatch(rb"[1-9][0-9]{0,8}", length):
        raise RequestRefused()
    length = int(length)
    if length > MAX_BODY:
        raise RequestRefused(413)
    return length


def _read_request(connection, port):
    deadline = time.monotonic() + READ_SECONDS
    data = bytearray()
    while b"\r\n\r\n" not in data:
        if len(data) == MAX_HEADER:
            raise RequestRefused(431)
        block = _recv(connection, MAX_HEADER - len(data), deadline)
        if not block:
            raise RequestRefused()
        data.extend(block)
    header, _, received = data.partition(b"\r\n\r\n")
    length = _header_length(bytes(header), port)
    body = received[:length]
    while len(body) < length:
        block = _recv(connection, length - len(body), deadline)
        if not block:
            raise RequestRefused()
        body.extend(block)
    # The next bytes, if any, are not a second request or part of this body.
    return _parse_body(bytes(body))


def _wire(value):
    return (json.dumps(value, ensure_ascii=True, allow_nan=False,
                       separators=(",", ":")) + "\n").encode("ascii")


def _respond(connection, http_status, report):
    payload = _wire(report)
    header = (f"HTTP/1.1 {http_status} {HTTP_REASONS[http_status]}\r\n"
              "Content-Type: application/json\r\n"
              f"Content-Length: {len(payload)}\r\n"
              "Cache-Control: no-store\r\n"
              "Connection: close\r\n")
    if http_status == 405:
        header += "Allow: POST\r\n"
    connection.settimeout(WRITE_SECONDS)
    connection.sendall(header.encode("ascii") + b"\r\n" + payload)


def _listener():
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        listener.bind((HOST, 0))
        listener.listen(1)
        listener.settimeout(ACCEPT_SECONDS)
        return listener
    except BaseException:
        listener.close()
        raise


def _serve(listener):
    """Accept at most one connection. No request or response retries."""
    try:
        with listener:
            port = listener.getsockname()[1]
            connection, address = listener.accept()
        with connection:
            _require(address[0] == HOST)
            try:
                candidate = _read_request(connection, port)
            except RequestRefused as refusal:
                http_status, report, exit_code = refusal.status, _envelope("REQUEST_REFUSED"), 2
            except TimeoutError:
                http_status, report, exit_code = 408, _envelope("LOCAL_FAILURE"), 3
            except Exception:
                http_status, report, exit_code = 500, _envelope("LOCAL_FAILURE"), 3
            else:
                try:
                    report = _review(candidate)
                    http_status, exit_code = 200, STATUS_EXIT[report["proposal_status"]]
                except Exception:
                    http_status, report, exit_code = 500, _envelope("LOCAL_FAILURE"), 3
            _respond(connection, http_status, report)
            return exit_code
    except Exception:
        return 3


def _demo():
    # Independent authored caller surfaces: one fixed intent, not three fixture IDs.
    fee = "The booking fee is eighty six Indian rupees and seven paise."
    clock = "कार्यशाला का आरंभ समय [h12]: 5:42 pm।"
    bare = "कार्यशाला का आरंभ समय [h12]: 5:42।"
    date = "Workshop enrollment date [DMY]: 06/09/2032."
    cases = (
        (fee, clock, ("ACCEPT", "ACCEPT", "ACCEPT"), "ALL_WRITTEN_CHECKS_ACCEPTED"),
        ("The booking fee is eighty six Indian rupees and eight paise.",
         bare, ("REJECT", "ABSTAIN", "ACCEPT"), "BLOCK_PROPOSED_REJECT"),
        (fee, bare, ("ACCEPT", "ABSTAIN", "ACCEPT"), "REVIEW_PROPOSED_ABSTAIN"),
    )
    lines = ["ACTUAL LOOPBACK HTTP | invented written fields only | no provider or action"]
    for fee_line, clock_line, states, status in cases:
        with _listener() as listener:
            port = listener.getsockname()[1]
            listener.settimeout(5)
            with ThreadPoolExecutor(max_workers=1) as pool:
                server = pool.submit(_serve, listener)
                client = http.client.HTTPConnection(HOST, port, timeout=5)
                try:
                    body = _wire({"schema": INPUT_SCHEMA, "fee": fee_line,
                                  "clock": clock_line, "date": date})
                    client.request("POST", ROUTE, body=body,
                                   headers={"Content-Type": "application/json"})
                    response = client.getresponse()
                    expected = _wire(_envelope(status, dict(zip(IDS, states))))
                    _require(response.status == 200 and response.read(2048) == expected
                             and response.read(1) == b"")
                finally:
                    client.close()
                _require(server.result(timeout=10) == STATUS_EXIT[status])
        lines.append("HTTP 200 | " + " / ".join(states) + " | " + status
                     + " | review only; no action")
    return ("\n".join(lines) + "\n").encode("ascii")


def _stdout(payload):
    if sys.stdout is None or os.write(1, payload) != len(payload):
        raise LocalFailure()


def _diagnostic(code):
    try:
        if sys.stderr is not None:
            os.write(2, (code + "\n").encode("ascii"))
    except Exception:
        pass


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args not in (["--serve-once"], ["--demo"]):
        _diagnostic("invalid_arguments")
        return 2
    try:
        if args == ["--demo"]:
            _stdout(_demo())
            return 0
        with _listener() as listener:
            _stdout(f"PORT {listener.getsockname()[1]}\n".encode("ascii"))
            code = _serve(listener)
        if code == 3:
            _diagnostic("local_failure")
        return code
    except Exception:
        _diagnostic("local_failure")
        return 3


if __name__ == "__main__":
    raise SystemExit(main())

