"""Optional captured-WAV digest pin: invented structural bytes and mocks only."""
from __future__ import annotations

import contextlib
from email import policy
from email.parser import BytesParser
import hashlib
import http.client
import io
import json
import os
from pathlib import Path
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import transcribe as t

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CONTROLS = json.loads((HERE / "expected-wav-sha-controls.json").read_bytes())
REAL_SHA256 = hashlib.sha256
MODEL = "invented:stt"
FAKE_KEY = "INVENTED_LOCAL_TEST_SENTINEL_NOT_CREDENTIAL"
TRANSCRIPT = "Invented text response."
RESPONSE = {"transcript": TRANSCRIPT, "language_code": "en-IN"}
DRY = "Validated locally. No request sent. Use --send only if you authorize this clip upload.\n"
FLAG = "--expected-wav-sha256"
ARG_ERROR = "Invalid or incomplete arguments. Use --help."


def pcm(payload):
    # Structural sample bytes only. Never synthesize or play speech/audio.
    return (b"RIFF" + struct.pack("<I", 36 + len(payload)) + b"WAVEfmt " +
            struct.pack("<IHHIIHH", 16, 1, 1, 16000, 32000, 2, 16) +
            b"data" + struct.pack("<I", len(payload)) + payload)


WAVS = {"A": pcm(bytes(320)), "B": pcm(b"\x01\x00" + bytes(318))}
WAVS["A_TRUNCATED"] = WAVS["A"][:-1]


class MemorySocket:
    def makefile(self, *args, **kwargs):
        raw = json.dumps(RESPONSE).encode("ascii")
        return io.BytesIO(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n"
                          b"Content-Length: " + str(len(raw)).encode() + b"\r\n\r\n" + raw)


class Connection:
    def __init__(self):
        self.requests = []
        self.response = None
        self.closed = False

    def request(self, method, path, *, body, headers):
        self.requests.append((method, path, bytes(body), dict(headers)))

    def getresponse(self):
        self.response = http.client.HTTPResponse(MemorySocket())
        self.response.begin()
        return self.response

    def close(self):
        self.closed = True


def argv_for(case, path):
    model = "invalid" if case.get("invalid_model") else MODEL
    args = [str(path), "--model", model, "--language", "en-IN"]
    if case["send"]:
        args.append("--send")
    template = case["pin"]
    flag = case.get("flag_override", FLAG)
    if template == "MISSING_VALUE":
        return args + [flag]
    if template is None:
        return args
    templates = template if isinstance(template, list) else [template]
    forms = case.get("flag_forms", [case.get("flag_form", "separate")])
    for token, form in zip(templates, forms):
        value = CONTROLS["pin_templates"][token]
        args.extend([flag + "=" + value] if form == "equals" else [flag, value])
    return args


def verify_file_part(req, expected, path):
    method, endpoint, body, headers = req
    assert (method, endpoint) == ("POST", "/speech-to-text")
    assert headers["api-subscription-key"] == FAKE_KEY
    assert headers["Accept"] == "application/json"
    assert int(headers["Content-Length"]) == len(body)
    assert FAKE_KEY.encode() not in body and str(path).encode() not in body
    raw_header = ("Content-Type: " + headers["Content-Type"] +
                  "\r\nMIME-Version: 1.0\r\n\r\n").encode("ascii")
    msg = BytesParser(policy=policy.default).parsebytes(raw_header + body)
    assert msg.is_multipart()
    parts = list(msg.iter_parts())
    assert [x.get_param("name", header="content-disposition") for x in parts] == [
        "model", "mode", "language_code", "file"]
    assert [x.get_payload(decode=True) for x in parts[:3]] == [
        MODEL.encode(), b"transcribe", b"en-IN"]
    assert parts[-1].get_filename() == "clip.wav"
    assert parts[-1].get_content_type() == "audio/wav"
    assert parts[-1].get_payload(decode=True) == expected


class ExpectedWavShaTests(unittest.TestCase):
    def invoke(self, case, path):
        out, err = io.StringIO(), io.StringIO()
        key_calls, contexts, connections = [], [], []
        token = object()
        replacement = None

        def fake_key(name):
            nonlocal replacement
            key_calls.append(name)
            self.assertEqual(name, t.KEY_ENV)
            if case.get("after_hash_at_fake_key_reader_replace_path_with"):
                replacement = path.with_name("replacement.wav")
                replacement.write_bytes(WAVS["B"])
                os.replace(replacement, path)
            return FAKE_KEY

        def fake_context():
            contexts.append(True)
            return token

        def factory(host, *, port, timeout, context):
            self.assertEqual((host, port, timeout), ("api.sarvam.ai", 443, 30))
            self.assertIs(context, token)
            conn = Connection()
            connections.append(conn)
            return conn

        env = {"SSLKEYLOGFILE": "INVENTED_DEBUG_SETTING"} if case.get(
            "tls_debug_setting_nonempty") else {}
        with patch.dict(os.environ, env, clear=True):
            get = os.environ.get

            def guarded_get(name, default=None):
                if name == t.KEY_ENV:
                    raise AssertionError("Ambient credential access forbidden")
                return get(name, default)

            with contextlib.ExitStack() as stack:
                for module, name in [(socket, "socket"), (socket, "create_connection"),
                                     (socket, "getaddrinfo"), (http.client, "HTTPSConnection")]:
                    stack.enter_context(patch.object(module, name,
                        side_effect=AssertionError("Actual network forbidden")))
                stack.enter_context(patch.object(os.environ, "get", side_effect=guarded_get))
                reader = stack.enter_context(patch.object(t, "read_owned_wav", wraps=t.read_owned_wav))
                hashed = stack.enter_context(patch.object(t.hashlib, "sha256", wraps=REAL_SHA256))
                stack.enter_context(patch.object(ssl, "create_default_context", side_effect=fake_context))
                stack.enter_context(contextlib.redirect_stdout(out))
                stack.enter_context(contextlib.redirect_stderr(err))
                try:
                    code = t.main(argv_for(case, path), key_reader=fake_key,
                                  connection_factory=factory, out=out, err=err)
                except SystemExit as exc:
                    code = exc.code
                calls = (reader.call_count, hashed.call_count)
                hash_args = [call.args for call in hashed.call_args_list]
            self.assertEqual(dict(os.environ), env)
        return code, out.getvalue(), err.getvalue(), calls, hash_args, key_calls, contexts, connections

    def test_all_35_frozen_cases(self):
        self.assertEqual(len(CONTROLS["expected_cases"]), 35)
        for k in ("A", "B"):
            self.assertEqual(len(WAVS[k]), CONTROLS["wav_construction"][k]["bytes"])
            self.assertEqual(REAL_SHA256(WAVS[k]).hexdigest(),
                             CONTROLS["wav_construction"][k]["sha256"])
        for case in CONTROLS["expected_cases"]:
            with self.subTest(case=case["id"]), tempfile.TemporaryDirectory() as temp:
                path = Path(temp) / "INVENTED-SELECTED-PATH.wav"
                selection = case["selection"]
                if selection != "MISSING":
                    path.write_bytes(WAVS[selection])
                result = self.invoke(case, path)
                code, out, err, calls, hash_args, reads, contexts, connections = result
                self.assertEqual(code, case["expected_exit"])
                self.assertEqual(calls, (case["bounded_read_count"], case["new_hash_count"]))
                self.assertEqual(len(reads), case["fake_key_count"])
                self.assertEqual(len(contexts), case["mock_request_count"])
                self.assertEqual(len(connections), case["mock_request_count"])
                self.assertEqual(sum(len(x.requests) for x in connections),
                                 case["mock_request_count"])
                if hash_args:
                    self.assertEqual(hash_args, [(WAVS[selection],)])
                if code == 0:
                    self.assertEqual(err, "")
                    expected_stdout = case.get("stdout", json.dumps(RESPONSE, ensure_ascii=True) + "\n")
                    self.assertEqual(out, expected_stdout)
                else:
                    self.assertEqual(out, "")
                    self.assertEqual(err.splitlines()[-1], case["expected_error_final_line"])
                self.assertNotIn(FAKE_KEY, out + err)
                self.assertNotIn(str(path), out + err)
                for digest in [CONTROLS["pin_templates"]["A_SHA"],
                               CONTROLS["pin_templates"]["B_SHA"]]:
                    self.assertNotIn(digest, out + err)
                raw_templates = case["pin"] if isinstance(case["pin"], list) else [case["pin"]]
                for name in raw_templates:
                    value = CONTROLS["pin_templates"].get(name, "")
                    if len(value) >= 63:
                        self.assertNotIn(value, out + err)
                if connections:
                    conn = connections[0]
                    self.assertTrue(conn.closed)
                    self.assertTrue(conn.response.isclosed())
                    verify_file_part(conn.requests[0], WAVS[case["exact_multipart_file"]], path)
                if selection == "MISSING":
                    self.assertFalse(path.exists())
                else:
                    self.assertEqual(path.read_bytes(), WAVS[case.get("current_path_bytes", selection)])

    def test_actual_local_cli_preview_and_refusals(self):
        # Only local previews and invalid syntax; no --send in executable probes.
        digest_a = CONTROLS["pin_templates"]["A_SHA"]
        digest_b = CONTROLS["pin_templates"]["B_SHA"]
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "INVENTED-ENTRYPOINT.wav"
            path.write_bytes(WAVS["A"])
            command = [sys.executable, "-S", "-B", "-E", "-X", "utf8",
                       str(ROOT / "transcribe.py"), str(path), "--model", MODEL]
            def run(flags):
                return subprocess.run(command + flags, cwd=ROOT, env={"PATH": "/usr/bin:/bin"},
                                      stdin=subprocess.DEVNULL, capture_output=True, timeout=15)
            for flags in ([], [FLAG, digest_a], [FLAG + "=" + digest_a]):
                result = run(flags)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (0, DRY.encode(), b""))
            for flags, message in [
                ([FLAG, digest_b], "Selected WAV bytes do not match the expected SHA-256."),
                ([FLAG, digest_a.upper()], "Provide an exact lowercase SHA-256 for the selected WAV."),
                ([FLAG + "="], "Provide an exact lowercase SHA-256 for the selected WAV."),
                ([FLAG + "=" + digest_a, FLAG, digest_b], ARG_ERROR),
                (["--expected-wav-sha=" + digest_a], ARG_ERROR),
                ([FLAG], ARG_ERROR),
            ]:
                result = run(flags)
                self.assertEqual((result.returncode, result.stdout), (2, b""))
                self.assertEqual(result.stderr.decode().splitlines()[-1], message)
                self.assertNotIn(str(path).encode(), result.stderr)
                self.assertNotIn(digest_a.encode(), result.stderr)
                self.assertNotIn(digest_b.encode(), result.stderr)
            self.assertEqual(path.read_bytes(), WAVS["A"])

    def test_legacy_other_flag_repetition_and_no_pin_unchanged(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "legacy.wav"
            path.write_bytes(WAVS["A"])
            out, err = io.StringIO(), io.StringIO()
            with patch.object(t.hashlib, "sha256", side_effect=AssertionError("No pin hash")), \
                 patch.object(t, "read_owned_wav", wraps=t.read_owned_wav) as reader:
                code = t.main([str(path), "--model", "invalid", "--model", MODEL,
                               "--language", "invalid-00", "--language", "en-IN"],
                              key_reader=lambda *a: self.fail("Key access"),
                              connection_factory=lambda *a, **k: self.fail("Connection"),
                              out=out, err=err)
            self.assertEqual((code, out.getvalue(), err.getvalue()), (0, DRY, ""))
            reader.assert_called_once_with(str(path))


if __name__ == "__main__":
    unittest.main()
