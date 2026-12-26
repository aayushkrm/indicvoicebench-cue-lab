"""Offline mock-wire and actual entry-point controls for one fixed request."""
from __future__ import annotations

import contextlib
import hashlib
import http.client
import io
import json
import os
from pathlib import Path
import runpy
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import fixtures
import translation_preview as cli
import transport as t

SCRIPT = Path(cli.__file__).resolve()
TOKEN_CLI = SCRIPT.parent.parent / "literal-digits" / "compare_tokens.py"
MOCK_KEY = "FICTIONAL_MOCK_CREDENTIAL"
BODY_TEXT = "The parcel locker PIN is 0048."


def expected(fmt):
    return {"input": BODY_TEXT, "source_language_code": "en-IN",
            "target_language_code": "hi-IN", "model": "mayura:v1",
            "mode": "formal", "numerals_format": fmt}


def declared_body(fmt):
    return json.dumps(expected(fmt), ensure_ascii=True, separators=(",", ":")).encode("ascii")


def obj(text="पार्सल लॉकर का पिन ००४८ है।", request_id="FICTIONAL-ID", source="en-IN"):
    return {"request_id": request_id, "translated_text": text, "source_language_code": source}


def bin_json(value):
    return json.dumps(value, ensure_ascii=True, separators=(",", ":")).encode("ascii")


class FakeSocket:
    def __init__(self, raw):
        self.raw = raw
    def makefile(self, mode):
        if mode != "rb":
            raise AssertionError("Unexpected mock socket mode")
        return io.BytesIO(self.raw)


def raw_response(body, *, head=None, status=b"200 OK"):
    if head is None:
        head = b"Content-Type: application/json\r\nContent-Length: " + str(len(body)).encode("ascii") + b"\r\n"
    response = http.client.HTTPResponse(FakeSocket(b"HTTP/1.1 "+status+b"\r\n"+head+b"\r\n"+body))
    response.begin()
    return response


class FakeConnection:
    def __init__(self, response, error=None):
        self.response = response
        self.error = error
        self.requests = []
        self.closed = False
    def request(self, method, path, body, headers):
        self.requests.append((method, path, body, headers))
        if self.error:
            raise self.error
    def getresponse(self):
        return self.response
    def close(self):
        self.closed = True



class ExplicitStream(io.StringIO):
    """Constructed caller stream faults; no network or external output."""
    def __init__(self, mode):
        super().__init__()
        self.mode = mode
        self.writes = self.flushes = 0
        if mode == "closed":
            self.close()
    def write(self, text):
        self.writes += 1
        if self.mode == "typeerror-write":
            raise TypeError("INVENTED_OUTPUT_FAILURE")
        return super().write(text[:-1] if self.mode == "short" else text)
    def flush(self):
        self.flushes += 1
        if self.mode == "flush":
            raise OSError("INVENTED_OUTPUT_FAILURE")
        if self.mode == "typeerror-flush":
            raise TypeError("INVENTED_OUTPUT_FAILURE")
        return super().flush()


class TranslationTests(unittest.TestCase):
    def setUp(self):
        # Even with a mistaken call path, this process may not open a real
        # HTTPS connection or any socket / DNS. Clear inherited env before
        # TLS context use; no ambient key or TLS logging.
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.dict(os.environ, {"TMPDIR":os.environ.get("TMPDIR","/tmp")}, clear=True))
        for target in ("http.client.HTTPSConnection", "socket.socket", "socket.getaddrinfo"):
            self.stack.enter_context(patch(target, side_effect=AssertionError("Real network forbidden")))

    def invoke(self, args, response=None, *, key=MOCK_KEY, failure=None):
        output, error = io.StringIO(), io.StringIO()
        reads, factories = [], []
        connection = FakeConnection(response, error=failure)
        def reader(name):
            reads.append(name)
            return key
        def factory(host, **kwargs):
            factories.append((host, kwargs))
            return connection
        result = cli.main(args, key_reader=reader, connection_factory=factory, out=output, err=error)
        return result, output.getvalue(), error.getvalue(), reads, factories, connection

    def assert_one(self, run, fmt, *, key=MOCK_KEY, response=None):
        _, _, _, reads, factories, conn = run
        self.assertEqual(reads, [t.KEY_ENV])
        self.assertEqual(len(factories), 1)
        host, kwargs = factories[0]
        self.assertEqual(host, "api.sarvam.ai")
        self.assertEqual(set(kwargs), {"port", "timeout", "context"})
        self.assertEqual((kwargs["port"], kwargs["timeout"]), (443, 60))
        ctx = kwargs["context"]
        self.assertTrue(ctx.check_hostname)
        self.assertEqual(ctx.verify_mode, t.ssl.CERT_REQUIRED)
        self.assertIsNone(ctx.keylog_filename)
        self.assertEqual(conn.requests, [("POST", "/translate", declared_body(fmt),
            {"Content-Type": "application/json", "Accept": "application/json",
             "Content-Length": str(len(declared_body(fmt))), "api-subscription-key": key})])
        self.assertTrue(conn.closed)
        if response is not None:
            self.assertTrue(response.isclosed())

    def test_actual_dry_cli_both_formats(self):
        for fmt, alphabet in (("international","ascii"), ("native","devanagari")):
            with self.subTest(fmt=fmt):
                p = subprocess.run([sys.executable,"-S","-B","-E",str(SCRIPT),"--numerals-format",fmt],
                                   input=b"", capture_output=True, timeout=10)
                self.assertEqual((p.returncode,p.stderr),(0,b""))
                row = json.loads(p.stdout)
                self.assertEqual(row["status"],"local_preview_no_request")
                self.assertNotIn("translation",row)
                self.assertEqual(row["request_preview"],{"method":"POST","url":"https://api.sarvam.ai/translate",
                    "content_type":"application/json","json":expected(fmt),
                    "json_sha256":hashlib.sha256(declared_body(fmt)).hexdigest(),"input_characters":len(BODY_TEXT)})
                self.assertEqual(row["manual_token_review"]["reference_token"],"0048")
                self.assertEqual(row["manual_token_review"]["requested_candidate_digits"],alphabet)
                r = self.invoke(["--numerals-format",fmt])
                self.assertEqual((r[0],r[2],r[3],r[4],r[5].requests),(0,"",[],[],[]))
                self.assertEqual(json.loads(r[1]),row)

    def test_real_stdout_failure_and_one_shot_short_write(self):
        message = "Local output unavailable; no automatic retry was made.\n"
        argv = [sys.executable, "-S", "-B", "-E", str(SCRIPT), "--numerals-format", "native"]
        # These are actual child CLI stdout failures, not StringIO exceptions.
        # Close fd 1 before interpreter startup so CPython sets sys.stdout=None.
        absent = subprocess.run(argv, env={}, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                preexec_fn=lambda: os.close(1), timeout=10)
        self.assertEqual((absent.returncode, absent.stdout, absent.stderr), (3, b"", message.encode()))
        reader, writer = os.pipe()
        os.close(reader)
        try:
            broken = subprocess.run(argv, env={}, stdout=writer, stderr=subprocess.PIPE, timeout=10)
        finally:
            os.close(writer)
        self.assertEqual((broken.returncode, broken.stderr), (3, message.encode()))

        # A partial report can follow a completed request. Try one write only;
        # never call the provider again or emit a second copy of the report.
        response = raw_response(bin_json(obj(request_id=None)))
        conn = FakeConnection(response)
        err = io.StringIO()
        with patch.object(t.os, "write", side_effect=lambda fd, data: len(data) - 1) as write:
            code = cli.main(["--numerals-format", "native", "--send"], key_reader=lambda _: MOCK_KEY,
                            connection_factory=lambda *a, **k: conn, out=sys.__stdout__, err=err)
        self.assertEqual((code, err.getvalue(), len(conn.requests), conn.closed, response.isclosed()),
                         (3, message, 1, True, True))
        write.assert_called_once()
        fd, data = write.call_args.args
        self.assertEqual(fd, 1)
        self.assertIsInstance(data, bytes)
        report = json.loads(data)
        self.assertEqual(report["translation"]["translated_text"], obj()["translated_text"])
        self.assertEqual(data, (json.dumps(report, ensure_ascii=True, allow_nan=False, sort_keys=True)
                                + "\n").encode("ascii"))

    def _assert_explicit_result(self, mode, stream, code, error, expected_sha):
        message = "Local output unavailable; no automatic retry was made.\n"
        self.assertEqual((code, error), (0, "") if mode == "open" else (3, message))
        self.assertEqual(stream.writes, 1)
        self.assertEqual(stream.flushes, int(mode in ("open", "flush", "typeerror-flush")))
        self.assertNotIn("INVENTED_OUTPUT_FAILURE", error)
        if mode == "closed":
            self.assertTrue(stream.closed)
            return
        data = stream.getvalue().encode("ascii")
        if mode in ("open", "flush", "typeerror-flush"):
            self.assertEqual(hashlib.sha256(data).hexdigest(), expected_sha)
            report = json.loads(data)
            self.assertEqual(data, (json.dumps(report, ensure_ascii=True, allow_nan=False, sort_keys=True)
                                    + "\n").encode("ascii"))
        elif mode == "short":
            self.assertTrue(data and not data.endswith(b"\n"))
        else:
            self.assertEqual(data, b"")

    def test_explicit_dry_stream_all_or_failure(self):
        # Exact old actual CLI success bytes frozen before the shared emitter
        # integration. Caller-provided streams receive the same complete JSON.
        pins = {"international": "a402905449e3b77ff16fadc72a3f36f8251e85be453bc77241cbfbfab547e20c",
                "native": "4bb2c40ab376cfaff8e72773e5904d44770804d69fd2ea8ee58a51b5e22cb83f"}
        for fmt, digest in pins.items():
            for mode in ("open", "short", "closed", "flush", "typeerror-write", "typeerror-flush"):
                with self.subTest(fmt=fmt, stream=mode):
                    output, err = ExplicitStream(mode), io.StringIO()
                    with patch.object(cli, "read_key", side_effect=AssertionError("credential read")), \
                         patch.object(cli, "post_json", side_effect=AssertionError("transport entered")):
                        code = cli.main(["--numerals-format", fmt], out=output, err=err)
                    self._assert_explicit_result(mode, output, code, err.getvalue(), digest)
        # A broken diagnostic stream cannot turn local output failure into an
        # exception or a second write attempt.
        for mode in ("closed", "typeerror-write", "flush"):
            output, err = ExplicitStream("short"), ExplicitStream(mode)
            with patch.object(cli, "read_key", side_effect=AssertionError("credential read")), \
                 patch.object(cli, "post_json", side_effect=AssertionError("transport entered")):
                code = cli.main(["--numerals-format", "native"], out=output, err=err)
            self.assertEqual((code, output.writes, output.flushes, err.writes), (3, 1, 0, 1))

    def test_explicit_mock_send_one_request_and_guarded_report(self):
        # Independently authored response used in the exact old explicit-stream
        # witness. The normal success bytes must remain identical.
        digest = "a9eac4938c862832b43c62713c3c3f90a44931786b6f51fa5899f99c05575d26"
        text = "पार्सल लॉकर कोड 0048 है।"
        for mode in ("open", "short", "closed", "flush", "typeerror-write", "typeerror-flush"):
            with self.subTest(stream=mode):
                output, err = ExplicitStream(mode), io.StringIO()
                response = raw_response(bin_json(obj(text=text, request_id=None)))
                conn = FakeConnection(response)
                reads, factories = [], []
                def reader(name):
                    reads.append(name)
                    return MOCK_KEY
                def factory(host, **kwargs):
                    factories.append((host, kwargs))
                    return conn
                code = cli.main(["--numerals-format", "international", "--send"],
                                key_reader=reader, connection_factory=factory, out=output, err=err)
                self._assert_explicit_result(mode, output, code, err.getvalue(), digest)
                value = "" if output.closed else output.getvalue()
                self.assert_one((code, value, err.getvalue(), reads, factories, conn),
                                "international", response=response)
                self.assertNotIn(MOCK_KEY, value + err.getvalue())
                if mode == "open":
                    self.assertEqual(len(value.encode("ascii")), 1059)
        # No diagnostic delivery (closed explicit err) changes neither the
        # report failure status nor the completed one-shot transport.
        output, err = ExplicitStream("short"), ExplicitStream("closed")
        response = raw_response(bin_json(obj(text=text, request_id=None)))
        conn = FakeConnection(response)
        reads, factories = [], []
        def reader(name):
            reads.append(name)
            return MOCK_KEY
        def factory(host, **kwargs):
            factories.append((host, kwargs))
            return conn
        code = cli.main(["--numerals-format", "international", "--send"], key_reader=reader,
                        connection_factory=factory, out=output, err=err)
        self.assertEqual((code, output.writes, output.flushes, err.writes), (3, 1, 0, 1))
        self.assert_one((code, output.getvalue(), "", reads, factories, conn),
                        "international", response=response)
        # A fictional credential matching only the serialized fixed report
        # status still refuses with code2 before the caller stream is touched.
        key = "translation_response_manual_review"
        output, err = ExplicitStream("typeerror-write"), io.StringIO()
        response = raw_response(bin_json(obj(text=text, request_id=None)))
        conn = FakeConnection(response)
        reads, factories = [], []
        def reader(name):
            reads.append(name)
            return key
        def factory(host, **kwargs):
            factories.append((host, kwargs))
            return conn
        code = cli.main(["--numerals-format", "international", "--send"], key_reader=reader,
                        connection_factory=factory, out=output, err=err)
        self.assertEqual((code, output.getvalue(), output.writes, output.flushes), (2, "", 0, 0))
        self.assertEqual(err.getvalue(), "Unexpected sensitive text; output withheld.\n")
        self.assert_one((code, "", err.getvalue(), reads, factories, conn),
                        "international", key=key, response=response)

    def test_mock_send_and_independent_token_review(self):
        # Complete hypothetical strings, manually stipulated corresponding
        # token and expected token review. Never parsed or extracted by CLI.
        controls = [
            ("international","ascii","0048",0,"same-digit-sequence"),
            ("international","ascii","48",10,"different-length"),
            ("international","ascii","0049",10,"different-digits"),
            ("international","ascii","०0४8",11,"unresolved-token"),
            ("native","devanagari","००४८",0,"same-digit-sequence"),
            ("native","devanagari","४८",10,"different-length"),
            ("native","devanagari","००४९",10,"different-digits"),
            ("native","devanagari","०0४८",11,"unresolved-token"),
        ]
        for fmt, alphabet, chosen, exit_code, reason in controls:
            with self.subTest(fmt=fmt,case=reason):
                text = "पार्सल लॉकर का पिन "+chosen+" है।"
                response=raw_response(bin_json(obj(text, request_id=None)))
                r=self.invoke(["--numerals-format",fmt,"--send"],response)
                self.assertEqual((r[0],r[2]),(0,""));self.assert_one(r,fmt,response=response)
                report=json.loads(r[1])
                self.assertEqual(report["status"],"translation_response_manual_review")
                self.assertEqual(report["translation"],{"translated_text":text,"source_language_code":"en-IN"})
                self.assertNotIn("request_id",r[1]); self.assertNotIn(MOCK_KEY,r[1]+r[2])
                self.assertNotIn("state",report);self.assertNotIn("candidate_token",report["manual_token_review"])
                p=subprocess.run([sys.executable,"-I","-S","-B",str(TOKEN_CLI),
                                 "--reference-digits","ascii","--candidate-digits",alphabet],
                                 input=("0048\n"+chosen+"\n").encode("utf-8"),capture_output=True,timeout=10)
                self.assertEqual((p.returncode,p.stderr),(exit_code,b""))
                self.assertEqual(json.loads(p.stdout)["reason"],reason)

    def test_exact_main_entry_with_mock_transport(self):
        # Run __main__ with the documented flags. Replace ambient credential
        # reader and HTTPS constructor with locally injected fake versions.
        response=raw_response(bin_json(obj()))
        conn=FakeConnection(response)
        output,error=io.StringIO(),io.StringIO()
        with patch.object(sys,"argv",[str(SCRIPT),"--numerals-format","native","--send"]), \
             patch.object(t,"read_key",return_value=MOCK_KEY) as read, \
             patch("http.client.HTTPSConnection",return_value=conn) as factory, \
             contextlib.redirect_stdout(output),contextlib.redirect_stderr(error),self.assertRaises(SystemExit) as exc:
            runpy.run_path(str(SCRIPT),run_name="__main__")
        self.assertEqual(exc.exception.code,0)
        read.assert_called_once_with(None);factory.assert_called_once()
        run=(0,output.getvalue(),error.getvalue(),[t.KEY_ENV],[(factory.call_args.args[0],factory.call_args.kwargs)],conn)
        self.assert_one(run,"native",response=response)
        self.assertNotIn("FICTIONAL-ID",output.getvalue())
        self.assertEqual(error.getvalue(),"")

    def test_argument_and_fixture_refusal_before_key_or_connection(self):
        denied=[["--send"],["--numerals-format","INVALID_SECRET"],["--num","native","--send"],
                ["--numerals-format","native","--s"],["--numerals-format","native","--send=true"],
                ["--numerals-format","native","--send","--send"],["--numerals-format","native","--numerals-format","international"],
                ["--numerals-format","native","--url=https://invalid.invalid"],["--numerals-format","native","--model","OTHER"],
                ["--numerals-format","native","--input","PERSONAL"],["--numerals-format","native","--fixture","OTHER"]]
        for args in denied:
            with self.subTest(args=args),contextlib.redirect_stderr(io.StringIO()) as err, \
                 patch.object(cli,"read_key",side_effect=AssertionError("credential read")), \
                 patch.object(cli,"post_json",side_effect=AssertionError("transport entered")),self.assertRaises(SystemExit) as exc:
                cli.main(args)
            self.assertEqual(exc.exception.code,2)
            for echo in ("INVALID_SECRET","invalid.invalid","PERSONAL","OTHER"):
                self.assertNotIn(echo,err.getvalue())
        with tempfile.TemporaryDirectory() as tmp:
            changed=Path(tmp)/"catalog.json";changed.write_bytes(fixtures.FIXTURE_PATH.read_bytes()+b" ")
            with patch.object(fixtures,"FIXTURE_PATH",changed):
                r=self.invoke(["--numerals-format","native","--send"])
            self.assertEqual((r[0],r[1],r[3],r[4],r[5].requests),(2,"",[],[],[]))

    def test_tls_debug_and_credential_refusal(self):
        with tempfile.TemporaryDirectory() as tmp:
            log=Path(tmp)/"tls-debug"
            with patch.dict(os.environ,{"SSLKEYLOGFILE":str(log)},clear=True), \
                 patch.object(t.ssl,"create_default_context",side_effect=AssertionError("TLS context entered")):
                dry=self.invoke(["--numerals-format","native"])
                self.assertEqual((dry[0],dry[3],dry[4]),(0,[],[]))
                r=self.invoke(["--numerals-format","native","--send"])
                self.assertEqual((r[0],r[1],r[3],r[4]),(2,"",[],[]))
                self.assertNotIn(str(log),r[2]);self.assertEqual(os.environ["SSLKEYLOGFILE"],str(log))
            self.assertFalse(log.exists())
        for key in (None,"","bad key","bad\nkey",BODY_TEXT,"0048"):
            with self.subTest(key=key):
                r=self.invoke(["--numerals-format","native","--send"],key=key)
                self.assertEqual((r[0],r[1],r[4],r[5].requests),(2,"",[],[]))
                self.assertEqual(r[3],[t.KEY_ENV])

    def test_mock_response_schema_and_echo_rejection(self):
        invalid=[[],{},{"request_id":None,"translated_text":"hi","source_language_code":"auto"},
                 dict(obj(),extra="REMOTE_SECRET"),obj(text=None),obj(text=""),obj(text=" \u200c\u200d"),
                 obj(text="a"*4097),obj(text="a\u0000"),obj(text="\ud800"),
                 obj(request_id=123),obj(request_id="x"*129),obj(text="x"+MOCK_KEY+"y")]
        for value in invalid:
            with self.subTest():
                response=raw_response(bin_json(value))
                r=self.invoke(["--numerals-format","native","--send"],response)
                self.assertEqual((r[0],r[1]),(2,""));self.assert_one(r,"native",response=response)
                self.assertNotIn("REMOTE_SECRET",r[2]);self.assertNotIn(MOCK_KEY,r[2])
        # These printable ASCII key values would be escaped by JSON serialization.
        for key in ('fictional"key','fictional\\key'):
            response=raw_response(bin_json(obj(text="x"+key+"y")))
            r=self.invoke(["--numerals-format","native","--send"],response,key=key)
            self.assertEqual((r[0],r[1]),(2,""));self.assert_one(r,"native",key=key,response=response)
            self.assertNotIn(key,r[2])

    def test_real_parser_framing_cap_and_no_retry(self):
        good=bin_json(obj())
        bad=[
            raw_response(good,status=b"307 Redirect"),raw_response(good,status=b"429 Busy"),
            raw_response(good,head=b"Content-Type: text/plain\r\n"),
            raw_response(good,head=b"Content-Type: application/json\r\nContent-Type: application/json\r\n"),
            raw_response(good,head=b"Content-Type: application/json\r\nContent-Length: 16385\r\n"),
            raw_response(good,head=b"Content-Type: application/json\r\nContent-Length: 1\r\nTransfer-Encoding: chunked\r\n"),
            raw_response(b'{"request_id":null,"request_id":null,"translated_text":"x","source_language_code":"en-IN"}'),
            raw_response(b"\xff"),raw_response(b"\x00"),
            raw_response(b"X"*16385),
        ]
        for response in bad:
            r=self.invoke(["--numerals-format","native","--send"],response)
            self.assertEqual((r[0],r[1]),(2,""));self.assert_one(r,"native",response=response)
        for error in (OSError("REMOTE_SECRET"),http.client.HTTPException("REMOTE_SECRET")):
            r=self.invoke(["--numerals-format","native","--send"],failure=error)
            self.assertEqual((r[0],r[1]),(2,""));self.assert_one(r,"native")
            self.assertIn("no automatic retry",r[2]);self.assertNotIn("REMOTE_SECRET",r[2])
        raw=format(len(good),"x").encode("ascii")+b"\r\n"+good+b"\r\n0\r\n\r\n"
        response=raw_response(raw,head=b"Content-Type: application/json; charset=utf-8\r\nTransfer-Encoding: chunked\r\n")
        r=self.invoke(["--numerals-format","native","--send"],response)
        self.assertEqual((r[0],r[2]),(0,""));self.assert_one(r,"native",response=response)

    def test_transport_scope_preserves_existing_boundaries(self):
        self.assertEqual(t.RESPONSE_CAPS,{"/v2/systemone":65536,"/text-to-speech":1433600,"/translate":16384})
        for path in ("/translate/", "/anything", "https://api.sarvam.ai/translate", "/translate?other"):
            with self.assertRaises(t.FixtureError):
                t.post_json(path,expected("native"),MOCK_KEY,connection_factory=lambda *_a,**_k:self.fail("Unexpected connection"))
        altered = [None, {}, dict(expected("native"), input="PERSONAL"),
                   dict(expected("native"), model="another"),dict(expected("native"), source_language_code="auto"),
                   dict(expected("native"),target_language_code="ta-IN"),dict(expected("native"),mode="code-mixed"),
                   dict(expected("native"),numerals_format=[]),dict(expected("native"),numerals_format="other"),
                   dict(expected("native"),output_script="roman")]
        for payload in altered:
            with patch.object(t.ssl,"create_default_context",side_effect=AssertionError("TLS context entered")),self.assertRaises(t.FixtureError):
                t.post_json("/translate",payload,MOCK_KEY,connection_factory=lambda *_a,**_k:self.fail("Unexpected connection"))


        # A caller's common case-insensitive str equality must not relax
        # the frozen bytes even if the value compares equal to the fixture.
        class CaseFolded(str):
            def __eq__(self, other):
                return isinstance(other, str) and self.casefold() == other.casefold()
            __hash__ = None
        class StringSubclass(str):
            pass
        class DictSubclass(dict):
            pass
        altered_types = [
            dict(expected("native"), input=CaseFolded(BODY_TEXT.lower())),
            dict(expected("native"), model=CaseFolded("MAYURA:V1")),
            dict(expected("native"), input=StringSubclass(BODY_TEXT)),
            dict(expected("native"), numerals_format=StringSubclass("native")),
            {StringSubclass(k):v for k,v in expected("native").items()},
            DictSubclass(expected("native")),
        ]
        for payload in altered_types:
            with patch.object(t.ssl,"create_default_context",side_effect=AssertionError("TLS context entered")),self.assertRaises(t.FixtureError):
                t.post_json("/translate",payload,MOCK_KEY,connection_factory=lambda *_a,**_k:self.fail("Unexpected connection"))
        with patch.object(t.ssl,"create_default_context",side_effect=AssertionError("TLS context entered")),self.assertRaises(t.FixtureError):
            t.post_json(StringSubclass("/translate"),expected("native"),MOCK_KEY,
                        connection_factory=lambda *_a,**_k:self.fail("Unexpected connection"))

        # Inject a deterministic caller-alias edit after validation, before
        # credential/input checks and body encoding. The transport must use
        # the independent frozen map (not a caller reread).
        original_contains = t._contains_key
        caller = expected("native")
        snapshots = []
        def edit_alias(data,key):
            if isinstance(data,dict):
                snapshots.append(data is not caller)
                caller["input"] = BODY_TEXT.lower()
                caller["mode"] = "classic-colloquial"
                self.assertEqual(data, expected("native"))
            return original_contains(data,key)
        response = raw_response(bin_json(obj()))
        conn = FakeConnection(response)
        with patch.object(t,"_contains_key",side_effect=edit_alias):
            result=t.post_json("/translate",caller,MOCK_KEY,connection_factory=lambda *_a,**_k:conn)
        self.assertEqual(snapshots,[True])
        self.assertEqual(caller["input"],BODY_TEXT.lower())
        self.assertEqual(caller["mode"],"classic-colloquial")
        self.assertEqual(result,obj())
        self.assertEqual(len(conn.requests),1)
        self.assertEqual(conn.requests[0][:3],("POST","/translate",declared_body("native")))
        self.assertTrue(conn.closed)
        self.assertTrue(response.isclosed())


if __name__ == "__main__":
    unittest.main()
