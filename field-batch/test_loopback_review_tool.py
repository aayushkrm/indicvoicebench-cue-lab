"""Actual loopback and invented boundary checks; no provider, user data or action."""
from concurrent.futures import ThreadPoolExecutor
import copy
import errno
import http.client
import json
import os
from pathlib import Path
import re
import select
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import loopback_review_tool as tool


HERE = Path(__file__).absolute().parent
SENTINEL = "fictional-request-marker-DO-NOT-ECHO"
SCHEMA = "cue-lab-loopback-review-input/1"
RESULT = "cue-lab-loopback-review-result/1"
FEE = "The booking fee is eighty-six Indian rupees and seven paise."
CLOCK = "कार्यशाला का आरंभ समय [h23]: 17:42।"
BARE = "कार्यशाला का आरंभ समय [h12]: 5:42।"
DATE = "Workshop enrollment date [YMD]: 2032-09-06."
ALL = "ALL_WRITTEN_CHECKS_ACCEPTED"
BLOCK = "BLOCK_PROPOSED_REJECT"
HOLD = "REVIEW_PROPOSED_ABSTAIN"
FIELDS = ("fee", "clock", "date")


def _json(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _request(**updates):
    return {"schema": SCHEMA, "fee": FEE, "clock": CLOCK, "date": DATE} | updates


def _expected(status, states=None):
    value = {"schema": RESULT, "review_only": True, "action_authorized": False,
             "proposal_status": status, "decisions": dict(zip(FIELDS, states)) if states else None}
    return _json(value) + b"\n"


def _http(port, body, request=b"POST /review HTTP/1.1", extra=(), omit=(), replace=None):
    headers = {
        b"Host": f"127.0.0.1:{port}".encode("ascii"),
        b"Content-Type": b"application/json",
        b"Content-Length": str(len(body)).encode("ascii"),
    }
    for key in omit:
        del headers[key]
    headers.update(replace or {})
    return b"\r\n".join([request, *(k + b": " + v for k, v in headers.items()),
                          *extra, b"", b""]) + body


def _raw_client(port, request_parts, *, end_input=False):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as client:
        client.settimeout(4)
        client.connect(("127.0.0.1", port))
        for part in request_parts:
            client.sendall(part)
        # A complete HTTP request needs no TCP half-close. Only deliberate
        # truncated/unterminated messages need EOF; early refusal can already
        # have closed the peer. Keep reading and require a complete response.
        if end_input:
            try:
                client.shutdown(socket.SHUT_WR)
            except OSError as error:
                if error.errno not in (errno.ENOTCONN, errno.ECONNRESET, errno.EPIPE):
                    raise
        result = bytearray()
        while True:
            try:
                data = client.recv(4096)
            except ConnectionResetError:
                # A refusal can close with unread request bytes. Only accept
                # a complete, exactly declared response already delivered.
                header, delimiter, payload = result.partition(b"\r\n\r\n")
                match = re.search(rb"(?m)^Content-Length: ([0-9]+)\r?$", header)
                if delimiter and match and len(payload) == int(match[1]):
                    break
                raise
            if not data:
                break
            result.extend(data)
            if len(result) > 4096:
                raise AssertionError("unexpected response cap")
        return bytes(result)


def _ordinary_client(port, body):
    client = http.client.HTTPConnection("127.0.0.1", port, timeout=4)
    try:
        client.request("POST", "/review", body=body, headers={"Content-Type": "application/json"})
        response = client.getresponse()
        return response.status, dict(response.getheaders()), response.read(2048), response.read(1)
    finally:
        client.close()


class LoopbackReviewToolTests(unittest.TestCase):
    def _exchange(self, callback):
        with tool._listener() as listener:
            host, port = listener.getsockname()
            self.assertEqual(host, "127.0.0.1")
            self.assertGreater(port, 0)
            listener.settimeout(4)
            with ThreadPoolExecutor(max_workers=1) as pool:
                server = pool.submit(tool._serve, listener)
                result = callback(port)
                code = server.result(timeout=5)
            self.assertEqual(listener.fileno(), -1)
        return code, result

    def _decode(self, raw):
        header, delimiter, payload = raw.partition(b"\r\n\r\n")
        self.assertEqual(delimiter, b"\r\n\r\n")
        lines = header.split(b"\r\n")
        status = int(lines[0].split(b" ")[1])
        fields = dict(line.split(b": ", 1) for line in lines[1:])
        self.assertEqual(int(fields[b"Content-Length"]), len(payload))
        self.assertEqual(fields[b"Content-Type"], b"application/json")
        self.assertEqual(fields[b"Cache-Control"], b"no-store")
        self.assertEqual(fields[b"Connection"], b"close")
        self.assertNotIn(b"Access-Control-Allow-Origin", fields)
        self.assertNotIn(SENTINEL.encode(), raw)
        self.assertNotIn(b"Traceback", raw)
        return status, payload

    def _raw(self, body, *, end_input=False, **kwargs):
        code, raw = self._exchange(
            lambda port: _raw_client(port, [_http(port, body, **kwargs)], end_input=end_input))
        return code, *self._decode(raw)

    def _refused(self, result, status):
        self.assertEqual(result, (2, status, _expected("REQUEST_REFUSED")))

    def _cli(self, body, script=HERE / "loopback_review_tool.py",
             expected_exit=0, expected_status=200, expected_payload=None):
        proc = subprocess.Popen([sys.executable, "-I", "-S", "-B", str(script), "--serve-once"],
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, env={})
        try:
            self.assertTrue(select.select([proc.stdout], [], [], 5)[0])
            port_line = proc.stdout.readline()
            self.assertRegex(port_line, rb"^PORT [1-9][0-9]{0,4}\n$")
            port = int(port_line.split()[1])
            response = _ordinary_client(port, body)
            out, err = proc.communicate(timeout=5)
            self.assertEqual(proc.returncode, expected_exit)
            self.assertEqual(out, b"")
            self.assertEqual(err, b"local_failure\n" if expected_exit == 3 else b"")
            self.assertEqual(response[0], expected_status)
            self.assertEqual(response[2], expected_payload)
            self.assertEqual(response[3], b"")
            self.assertEqual(response[1]["Content-Type"], "application/json")
            self.assertEqual(int(response[1]["Content-Length"]), len(response[2]))
            self.assertEqual(response[1]["Connection"], "close")
            self.assertNotIn("Access-Control-Allow-Origin", response[1])
            self.assertNotIn(SENTINEL.encode(), response[2] + out + err)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.communicate(timeout=5)

    def test_01_actual_cli_three_semantic_outcomes(self):
        for candidate, states, status, exit_code in (
            (_request(), ("ACCEPT", "ACCEPT", "ACCEPT"), ALL, 0),
            (_request(fee="The booking fee is eighty-six Indian rupees and eight paise.",
                      clock=BARE), ("REJECT", "ABSTAIN", "ACCEPT"), BLOCK, 10),
            (_request(clock=BARE), ("ACCEPT", "ABSTAIN", "ACCEPT"), HOLD, 11),
        ):
            with self.subTest(status=status):
                self._cli(_json(candidate), expected_exit=exit_code,
                          expected_payload=_expected(status, states))

    def test_02_actual_http_old_gate_cli_parity_and_one_call(self):
        fixture = json.loads((HERE / "voice-pipeline-examples.json").read_bytes())["cases"][0]["input"]
        candidates = (
            (_request(), ALL, ("ACCEPT", "ACCEPT", "ACCEPT")),
            (_request(fee="The booking fee is eighty-six Indian rupees and six paise.",
                      clock=BARE), BLOCK, ("REJECT", "ABSTAIN", "ACCEPT")),
            (_request(clock=BARE), HOLD, ("ACCEPT", "ABSTAIN", "ACCEPT")),
            (_request(date="Workshop enrollment date [DMY]: 07/09/2032."),
             BLOCK, ("ACCEPT", "ACCEPT", "REJECT")),
            (_request(fee=SENTINEL), HOLD, ("ABSTAIN", "ACCEPT", "ACCEPT")),
            (_request(date="Workshop enrollment date [YMD]: 2032-02-30."),
             HOLD, ("ACCEPT", "ACCEPT", "ABSTAIN")),
        )
        original_loader = tool._load_gate
        for candidate, status, states in candidates:
            with self.subTest(status=status, states=states):
                exact = copy.deepcopy(fixture)
                for row in exact["rows"]:
                    row["proposed"] = candidate[row["id"]]
                old = subprocess.run([sys.executable, "-I", "-S", "-B", str(HERE / "gate_stdin.py")],
                                     input=_json(exact), capture_output=True, timeout=10, env={})
                old_report = json.loads(old.stdout)
                self.assertEqual(old.stderr, b"")
                self.assertEqual(old_report["proposal_status"], status)
                self.assertEqual(tuple(r["transition"]["proposed"] for r in old_report["rows"]), states)
                self.assertEqual(tuple(r["transition"]["baseline"] for r in old_report["rows"]), ("ACCEPT",) * 3)
                # The actual service call receives precisely the independent explicit intent.
                calls = []
                def load():
                    compare = original_loader()
                    def run(value):
                        calls.append(copy.deepcopy(value))
                        return compare(value)
                    return run
                with patch.object(tool, "_load_gate", side_effect=load) as loaded:
                    code, response = self._exchange(lambda port: _ordinary_client(port, _json(candidate)))
                self.assertEqual(code, old.returncode)
                self.assertEqual(response[0], 200)
                self.assertEqual(response[2:], (_expected(status, states), b""))
                self.assertEqual(calls, [exact])
                self.assertEqual(loaded.call_count, 1)
                self.assertNotIn(SENTINEL.encode(), response[2])

    def test_03_http_header_method_route_framing_refusals(self):
        data = _json(_request())
        cases = (
            ({"request": b"GET /review HTTP/1.1"}, 405),
            ({"request": b"PATCH /review HTTP/1.1"}, 405),
            ({"request": b"POST /review?x=1 HTTP/1.1"}, 404),
            ({"request": b"POST /else HTTP/1.1"}, 404),
            ({"request": b"POST /review HTTP/1.0"}, 400),
            ({"omit": (b"Host",)}, 400),
            ({"replace": {b"Host": b"localhost:9"}}, 400),
            ({"extra": (b"host: 127.0.0.1:9",)}, 400),
            ({"omit": (b"Content-Length",)}, 411),
            ({"replace": {b"Content-Length": b"0"}}, 400),
            ({"replace": {b"Content-Length": b"00042"}}, 400),
            ({"replace": {b"Content-Length": b"+42"}}, 400),
            ({"replace": {b"Content-Length": b"42, 42"}}, 400),
            ({"replace": {b"Content-Length": b"8193"}}, 413),
            ({"extra": (b"CONTENT-LENGTH: 42",)}, 400),
            ({"omit": (b"Content-Type",)}, 415),
            ({"replace": {b"Content-Type": b"text/plain"}}, 415),
            ({"extra": (b"Transfer-Encoding: chunked",)}, 400),
            ({"extra": (b"Expect: 100-continue",)}, 400),
            ({"extra": (b"Content-Encoding: gzip",)}, 400),
            ({"extra": (b"Connection: keep-alive",)}, 400),
            ({"extra": (b"Origin: http://example.invalid",)}, 400),
            ({"extra": (b"Bad Header: " + SENTINEL.encode(),)}, 400),
            ({"extra": (b" folded",)}, 400),
            ({"extra": (b"X-Fictional: " + SENTINEL.encode(),)}, 400),
            ({"extra": (b"User-Agent: hello\tworld",)}, 400),
        )
        with patch.object(tool, "_review", side_effect=AssertionError("must not review")) as reviewed:
            for kwargs, status in cases:
                with self.subTest(kwargs=kwargs):
                    self._refused(self._raw(data, **kwargs), status)
            for raw, status, end_input in ((b"POST /review HTTP/1.1\n\n", 400, True),
                                           (b"x" * 4096, 431, False)):
                code, wire = self._exchange(
                    lambda port: _raw_client(port, [raw], end_input=end_input))
                self._refused((code, *self._decode(wire)), status)
            self.assertEqual(reviewed.call_count, 0)

    def test_04_json_scalar_and_exact_schema_refusals_no_load(self):
        good = _json(_request())
        missing = dict(_request())
        del missing["clock"]
        malformed = (
            b"\xff", b"\xef\xbb\xbf" + good, good + b"{}", good[:-1],
            good[:-1] + b',"fe\\u0065":"duplicate"}', _json(missing),
            _json(_request(reference=SENTINEL)), _json(_request(schema="unknown")),
            _json(_request(fee=2)), _json(_request(fee=True)), _json(_request(fee=None)),
            _json(_request(fee=[FEE])), _json(_request(fee={"value": FEE})),
            b"[" * 128 + b"]" * 128,
            good.replace(b'"fee":', b'"fee":NaN,"duplicate":', 1),
            _json(_request(fee="")), _json(_request(fee="  ")),
            _json(_request(fee="a\nb")), _json(_request(fee="a\u0085b")),
            _json(_request(fee="a\u2028b")), _json(_request(fee="a\u2029b")),
            _json(_request(fee="a\u200db")), _json(_request(fee="a\x00b")),
            good[:-1] + b',"extra":"\\ud800"}',
            _json(_request(fee="x" * 513)),
        )
        with patch.object(tool, "_fixed_bytes", side_effect=AssertionError("must not load")) as loaded:
            for body in malformed:
                with self.subTest(length=len(body)):
                    self._refused(self._raw(body), 400)
            self.assertEqual(loaded.call_count, 0)

    def test_05_exact_message_and_line_caps_fragmented_utf8(self):
        # JSON trailing whitespace is still inside the declared message, not a second request.
        body = _json(_request())
        padded = body + b" " * (8192 - len(body))
        self.assertEqual(self._raw(padded), (0, 200, _expected(ALL, ("ACCEPT",) * 3)))
        # A declaration above the cap is refused before reading its body.
        # Send only the header, then actually read the fixed 413 response.
        self._refused(self._raw(b"", replace={b"Content-Length": b"8193"}), 413)
        self.assertEqual(self._raw(_json(_request(fee="x" * 512))),
                         (11, 200, _expected(HOLD, ("ABSTAIN", "ACCEPT", "ACCEPT"))))
        def fragmented(port):
            wire = _http(port, body, extra=(b"Accept: */*", b"User-Agent: local-client",
                                            b"Connection: close", b"Accept-Encoding: identity"))
            split = wire.index("का".encode("utf-8")) + 1
            return _raw_client(port, [wire[:1], wire[1:split], wire[split:]])
        code, raw = self._exchange(fragmented)
        self.assertEqual((code, *self._decode(raw)), (0, 200, _expected(ALL, ("ACCEPT",) * 3)))

    def test_06_truncated_body_closed_and_read_timeout(self):
        body = _json(_request())
        with patch.object(tool, "_review", side_effect=AssertionError("must not review")) as reviewed:
            self._refused(self._raw(body, end_input=True,
                                    replace={b"Content-Length": str(len(body) + 1).encode()}), 400)
            with patch.object(tool, "READ_SECONDS", 0.15):
                def incomplete(port):
                    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as client:
                        client.settimeout(3)
                        client.connect(("127.0.0.1", port))
                        client.sendall(b"POST /review HTTP/1.1\r\n")
                        return b"".join(iter(lambda: client.recv(4096), b""))
                code, raw = self._exchange(incomplete)
            self.assertEqual((code, *self._decode(raw)), (3, 408, _expected("LOCAL_FAILURE")))
            self.assertEqual(reviewed.call_count, 0)

    def test_07_one_declared_message_no_second_dispatch(self):
        first = _json(_request())
        other = _json(_request(fee=SENTINEL))
        with patch.object(tool, "_review", wraps=tool._review) as review:
            code, raw = self._exchange(
                lambda port: _raw_client(port, [_http(port, first) + _http(port, other)]))
        self.assertEqual((code, *self._decode(raw)), (0, 200, _expected(ALL, ("ACCEPT",) * 3)))
        self.assertEqual(review.call_count, 1)
        self.assertEqual(review.call_args.args[0], _request())

    def test_08_actual_cli_fixed_sources_tamper_and_link_refuse(self):
        for affected, variant in (("voice-pipeline-examples.json", "changed"),
                                  ("gate_stdin.py", "changed"),
                                  ("gate_stdin.py", "linked"),
                                  ("script_change_gate.py", "changed")):
            with self.subTest(affected=affected, variant=variant), tempfile.TemporaryDirectory() as work:
                source = Path(work) / "CueLab" / "field-batch"
                source.mkdir(parents=True)
                for name in ("loopback_review_tool.py", "voice-pipeline-examples.json",
                             "gate_stdin.py", "script_change_gate.py"):
                    shutil.copyfile(HERE / name, source / name)
                target = source / affected
                if variant == "linked":
                    target.rename(source / "other.py")
                    target.symlink_to("other.py")
                else:
                    target.write_bytes(target.read_bytes() + b"\n# " + SENTINEL.encode())
                self._cli(_json(_request()), script=source / "loopback_review_tool.py",
                          expected_exit=3, expected_status=500,
                          expected_payload=_expected("LOCAL_FAILURE"))

    def test_09_gate_fault_and_malformed_report_withhold_details(self):
        value = tool._fixed_input(_request())
        old = tool._load_gate()(value)
        mutations = []
        bad = copy.deepcopy(old); bad["proposal_status"] = SENTINEL; mutations.append(bad)
        bad = copy.deepcopy(old); bad["rows"][0]["id"] = SENTINEL; mutations.append(bad)
        bad = copy.deepcopy(old); bad["rows"][0]["transition"]["proposed"] = SENTINEL; mutations.append(bad)
        bad = copy.deepcopy(old); bad["rows"][0]["transition"]["baseline"] = "ABSTAIN"; mutations.append(bad)
        bad = copy.deepcopy(old); bad["rows"][1]["proposed_comparison"]["decision"] = "REJECT"; mutations.append(bad)
        for malformed in mutations + [None]:
            with patch.object(tool, "_load_gate", return_value=lambda _: malformed) as loaded:
                self.assertEqual(self._raw(_json(_request())), (3, 500, _expected("LOCAL_FAILURE")))
                self.assertEqual(loaded.call_count, 1)
        with patch.object(tool, "_load_gate", side_effect=RuntimeError(SENTINEL)):
            self.assertEqual(self._raw(_json(_request())), (3, 500, _expected("LOCAL_FAILURE")))

    def test_10_local_io_failure_refuses_and_no_retry(self):
        with patch.object(tool, "_recv", side_effect=OSError(SENTINEL)) as read:
            code, raw = self._exchange(lambda port: _raw_client(port, [b""]))
            self.assertEqual((code, *self._decode(raw)), (3, 500, _expected("LOCAL_FAILURE")))
            self.assertEqual(read.call_count, 1)
        with patch.object(tool, "_respond", side_effect=BrokenPipeError(SENTINEL)) as sent:
            with patch.object(tool, "_review", wraps=tool._review) as review:
                code, raw = self._exchange(
                    lambda port: _raw_client(port, [_http(port, _json(_request()))]))
            self.assertEqual((code, raw), (3, b""))
            self.assertEqual(sent.call_count, 1)
            self.assertEqual(review.call_count, 1)
        with tool._listener() as listener:
            listener.settimeout(0.05)
            self.assertEqual(tool._serve(listener), 3)
            self.assertEqual(listener.fileno(), -1)

    def test_11_explicit_cli_demo_lifecycle_and_port_output_failure(self):
        argv = [sys.executable, "-I", "-S", "-B", str(HERE / "loopback_review_tool.py")]
        for args in ([], ["--unknown"], ["--serve-once", "0.0.0.0"]):
            result = subprocess.run(argv + args, capture_output=True, timeout=5, env={})
            self.assertEqual((result.returncode, result.stdout, result.stderr),
                             (2, b"", b"invalid_arguments\n"))
        result = subprocess.run(argv + ["--demo"], capture_output=True, timeout=15, env={})
        self.assertEqual((result.returncode, result.stderr), (0, b""))
        self.assertEqual(result.stdout, (
            b"ACTUAL LOOPBACK HTTP | invented written fields only | no provider or action\n"
            b"HTTP 200 | ACCEPT / ACCEPT / ACCEPT | ALL_WRITTEN_CHECKS_ACCEPTED | review only; no action\n"
            b"HTTP 200 | REJECT / ABSTAIN / ACCEPT | BLOCK_PROPOSED_REJECT | review only; no action\n"
            b"HTTP 200 | ACCEPT / ABSTAIN / ACCEPT | REVIEW_PROPOSED_ABSTAIN | review only; no action\n"))
        result = subprocess.run(argv + ["--serve-once"], capture_output=True, timeout=5, env={},
                                preexec_fn=lambda: os.close(1))
        self.assertEqual((result.returncode, result.stdout, result.stderr),
                         (3, b"", b"local_failure\n"))
        with patch.object(tool, "_serve", side_effect=AssertionError("must not accept")) as serve:
            with patch.object(tool.os, "write", return_value=0):
                self.assertEqual(tool.main(["--serve-once"]), 3)
            self.assertEqual(serve.call_count, 0)


if __name__ == "__main__":
    unittest.main()

