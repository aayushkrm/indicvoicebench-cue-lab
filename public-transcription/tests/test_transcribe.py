"""Offline structural/mocked tests. Never access a real service or credential."""
from __future__ import annotations
import contextlib
import hashlib
import io
import http.client
import json
import os
from pathlib import Path
import socket
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import transcribe as t
import http_body as framing

MODEL="mock:fixture"
KEY="MOCK_KEY_NOT_A_CREDENTIAL"
BOUNDARY="test-boundary-123456789012345"

def pcm(frames=10,rate=8000,channels=1,bits=16):
    # Silent technical byte fixture solely for RIFF validation; no speech.
    n=frames*channels*(bits//8)
    return (b"RIFF"+struct.pack("<I",36+n)+b"WAVEfmt "+
            struct.pack("<IHHIIHH",16,1,channels,rate,rate*channels*(bits//8),channels*(bits//8),bits)
            +b"data"+struct.pack("<I",n)+bytes(n))

class Response:
    def __init__(self,body=b'{"transcript":"","language_code":null}',status=200,ctype="application/json",length=None,transfer=None,encoding=None):
        self.body,self.status,self.ctype,self.length=body,status,ctype,length
        self.transfer,self.encoding=transfer,encoding
        self.reads=0;self.closed=False
        self.headers=http.client.HTTPMessage()
        for name,value in (("Content-Type",ctype),("Content-Length",length),("Transfer-Encoding",transfer),("Content-Encoding",encoding)):
            if value is not None:self.headers[name]=value
        self.fp=io.BytesIO(format(len(body),"x").encode()+b"\r\n"+body+b"\r\n0\r\n\r\n") if transfer is not None and transfer.strip().lower()=="chunked" else None
    def getheaders(self):return list(self.headers.items())
    def getheader(self,name,default=None):return self.headers.get(name,default)
    def read(self,n):self.reads+=1;return self.body[:n]
    def close(self):
        self.closed=True
        if self.fp is not None:self.fp.close()

class MockConnection:
    def __init__(self,response,error=None):
        self.response=response;self.error=error;self.calls=[];self.closed=False
    def request(self,method,path,body,headers):
        self.calls.append((method,path,body,headers))
        if self.error:raise self.error
    def getresponse(self):return self.response
    def close(self):self.closed=True

class Tests(unittest.TestCase):
    def setUp(self):
        self.block=patch("http.client.HTTPSConnection",side_effect=AssertionError("Network forbidden in tests"))
        self.block.start();self.tmp=tempfile.TemporaryDirectory()
        self.file=Path(self.tmp.name)/"user-chosen-test.wav";self.file.write_bytes(pcm())
    def tearDown(self):self.tmp.cleanup();self.block.stop()
    def invoke(self,args=None,response=None,error=None,key=KEY):
        conn=MockConnection(response or Response(),error);calls=[];reads=[];out=io.StringIO();err=io.StringIO()
        def factory(host,port,timeout,context):calls.append((host,port,timeout,context));return conn
        def reader(name):reads.append(name);return key
        code=t.main(args or [str(self.file),"--model",MODEL,"--send"],key_reader=reader,connection_factory=factory,out=out,err=err)
        return code,out.getvalue(),err.getvalue(),reads,conn,calls
    def test_tls_keylog_cli_refused_before_key_or_context(self):
        log=Path(self.tmp.name)/"mock-debug-output"
        for existing in (False,True):
            with self.subTest(existing=existing):
                if existing:log.write_bytes(b"unchanged marker")
                with patch.dict(os.environ,{"SSLKEYLOGFILE":str(log)},clear=True),patch.object(t.ssl,"create_default_context",side_effect=AssertionError("TLS context entered")):
                    code,out,err,reads,conn,calls=self.invoke()
                    self.assertEqual(os.environ["SSLKEYLOGFILE"],str(log))
                self.assertEqual((code,out,err),(2,"","Unset SSLKEYLOGFILE before sending.\n"))
                self.assertEqual((reads,conn.calls,calls),([],[],[]))
                self.assertEqual(log.exists(),existing)
                if existing:self.assertEqual(log.read_bytes(),b"unchanged marker")

    def test_tls_keylog_direct_refused_before_context(self):
        log=Path(self.tmp.name)/"mock-debug-output"
        with patch.dict(os.environ,{"SSLKEYLOGFILE":str(log)},clear=True),patch.object(t.ssl,"create_default_context",side_effect=AssertionError("TLS context entered")):
            with self.assertRaises(t.AdapterError)as err:
                t.transcribe_once(pcm(),MODEL,None,KEY,connection_factory=lambda **kw:self.fail("Factory entered"))
            self.assertEqual(str(err.exception),"Unset SSLKEYLOGFILE before sending.")
            self.assertEqual(os.environ["SSLKEYLOGFILE"],str(log))
        self.assertFalse(log.exists())

    def test_tls_keylog_dry_preview_with_nonempty_setting(self):
        log=Path(self.tmp.name)/"mock-debug-output"
        with patch.dict(os.environ,{"SSLKEYLOGFILE":str(log)},clear=True),patch.object(t.ssl,"create_default_context",side_effect=AssertionError("TLS context entered")):
            code,out,err,reads,conn,calls=self.invoke([str(self.file),"--model",MODEL])
            self.assertEqual(os.environ["SSLKEYLOGFILE"],str(log))
        self.assertEqual(code,0);self.assertIn("No request sent",out);self.assertEqual(err,"")
        self.assertEqual((reads,conn.calls,calls),([],[],[]));self.assertFalse(log.exists())

    def test_tls_keylog_unset_or_empty_keeps_verified_mock_transport(self):
        for env in ({},{"SSLKEYLOGFILE":""}):
            with self.subTest(env=env),patch.dict(os.environ,env,clear=True):
                code,out,err,reads,conn,calls=self.invoke()
                self.assertEqual((code,json.loads(out),err),(0,{"transcript":"","language_code":None},""))
                self.assertEqual(reads,[t.KEY_ENV]);self.assertEqual(len(calls),1);self.assertEqual(len(conn.calls),1)
                ctx=calls[0][3];self.assertTrue(ctx.check_hostname);self.assertEqual(ctx.verify_mode,t.ssl.CERT_REQUIRED)
                self.assertIsNone(ctx.keylog_filename)
                self.assertEqual(dict(os.environ),env)

    def test_dry_run(self):
        code,out,err,reads,c,connections=self.invoke([str(self.file),"--model",MODEL])
        self.assertEqual(code,0);self.assertIn("No request sent",out);self.assertEqual((reads,connections,c.calls),([],[],[]))
    def test_report_stdout_failure_and_one_shot_short_write(self):
        message = "Local output unavailable; no automatic retry was made.\n"
        argv = [sys.executable, "-S", "-B", "-E", str(Path(t.__file__).resolve()),
                str(self.file), "--model", MODEL]
        original = self.file.read_bytes()
        digest = hashlib.sha256(original).hexdigest()
        # Real POSIX child descriptors, with only the local dry CLI.
        for flags in ([], ["--expected-wav-sha256", digest]):
            with self.subTest(dry_pin=bool(flags)):
                absent = subprocess.run(argv + flags, env={}, stdout=subprocess.PIPE,
                                        stderr=subprocess.PIPE, preexec_fn=lambda: os.close(1), timeout=10)
                self.assertEqual((absent.returncode, absent.stdout, absent.stderr),
                                 (3, b"", message.encode("ascii")))
                reader, writer = os.pipe()
                os.close(reader)
                try:
                    broken = subprocess.run(argv + flags, env={}, stdout=writer,
                                            stderr=subprocess.PIPE, timeout=10)
                finally:
                    os.close(writer)
                self.assertEqual((broken.returncode, broken.stderr), (3, message.encode("ascii")))
        self.assertEqual(self.file.read_bytes(), original)

        # A partial line may follow a completed request. Verify the exact
        # default/bound report bytes on the single attempted write and ensure
        # the guarded mocked transport and selected file are untouched after it.
        selected = {"transcript": "Invented structured text. \u2603\U0001f600\n", "language_code": "en-IN"}
        for receipt in (False, True):
            with self.subTest(receipt=receipt):
                response = Response(json.dumps(selected, ensure_ascii=False).encode("utf-8"))
                conn = MockConnection(response)
                err = io.StringIO()
                args = [str(self.file), "--model", MODEL, "--language", "en-IN", "--send"]
                if receipt:
                    args += ["--expected-wav-sha256", digest, "--receipt"]
                def deny(*a, **k):
                    raise AssertionError("Real network forbidden")
                with patch.dict(os.environ, {}, clear=True), \
                     patch.object(socket, "socket", side_effect=deny), \
                     patch.object(socket, "getaddrinfo", side_effect=deny), \
                     patch.object(socket, "create_connection", side_effect=deny), \
                     patch.object(t.ssl, "create_default_context", return_value=object()), \
                     patch.object(t.os, "write", side_effect=lambda fd, data: len(data) - 1) as write:
                    code = t.main(args, key_reader=lambda _: KEY,
                                  connection_factory=lambda *a, **k: conn, out=sys.__stdout__, err=err)
                self.assertEqual((code, err.getvalue(), len(conn.calls), conn.closed, response.closed),
                                 (3, message, 1, True, True))
                desired = ({"schema": "cue-lab-local-transcription-receipt/1", "wav_sha256": digest,
                            **selected} if receipt else selected)
                write.assert_called_once_with(1, (json.dumps(desired, ensure_ascii=True) + "\n").encode("ascii"))
                self.assertEqual(self.file.read_bytes(), original)

    def test_supplied_text_stream_full_write_flush_and_local_failure(self):
        message = "Local output unavailable; no automatic retry was made.\n"
        dry = "Validated locally. No request sent. Use --send only if you authorize this clip upload.\n"
        base = [str(self.file), "--model", MODEL]
        class Stream(io.StringIO):
            def __init__(self, mode):
                super().__init__()
                self.mode, self.attempts, self.flushes = mode, 0, 0
            def write(self, text):
                self.attempts += 1
                return super().write(text[:-1] if self.mode == "short" else text)
            def flush(self):
                self.flushes += 1
                if self.mode == "flush":
                    raise OSError("invented writer failure")
                return super().flush()
        for mode in ("open", "short", "closed", "flush"):
            with self.subTest(dry_stream=mode):
                output, err = Stream(mode), io.StringIO()
                if mode == "closed":
                    output.close()
                code = t.main(base, key_reader=lambda _: self.fail("No credential in preview"),
                              connection_factory=lambda *a, **k: self.fail("No preview request"),
                              out=output, err=err)
                self.assertEqual((code, err.getvalue()), (0, "") if mode == "open" else (3, message))
                self.assertEqual(output.attempts, 1)
                self.assertEqual(output.flushes, 1 if mode in ("open", "flush") else 0)
                if mode != "closed":
                    self.assertEqual(output.getvalue(), dry[:-1] if mode == "short" else dry)
        for receipt in (False, True):
            with self.subTest(receipt=receipt):
                output, err = Stream("flush"), io.StringIO()
                raw = self.file.read_bytes()
                args = [*base, "--send"]
                if receipt:
                    args += ["--expected-wav-sha256", hashlib.sha256(raw).hexdigest(), "--receipt"]
                response = Response(b'{"transcript":"Invented text","language_code":"en-IN"}')
                conn = MockConnection(response)
                with patch.dict(os.environ, {}, clear=True), \
                     patch.object(t.ssl, "create_default_context", return_value=object()):
                    code = t.main(args, key_reader=lambda _: KEY,
                                  connection_factory=lambda *a, **k: conn, out=output, err=err)
                self.assertEqual((code, err.getvalue(), output.attempts, output.flushes,
                                  len(conn.calls), conn.closed, response.closed),
                                 (3, message, 1, 1, 1, True, True))
                desired = {"transcript": "Invented text", "language_code": "en-IN"}
                if receipt:
                    desired = {"schema": "cue-lab-local-transcription-receipt/1",
                               "wav_sha256": hashlib.sha256(raw).hexdigest(), **desired}
                self.assertEqual(output.getvalue(), json.dumps(desired, ensure_ascii=True) + "\n")
                self.assertEqual(self.file.read_bytes(), raw)

    def test_one_explicit_request(self):
        code,out,err,reads,c,connections=self.invoke([str(self.file),"--model",MODEL,"--language","en-IN","--send"])
        self.assertEqual(code,0);self.assertEqual(json.loads(out),{"transcript":"","language_code":None})
        self.assertEqual(reads,[t.KEY_ENV]);self.assertEqual(len(connections),1);self.assertEqual(connections[0][:3],(t.HOST,443,t.SOCKET_TIMEOUT_SECONDS));self.assertTrue(connections[0][3].check_hostname)
        self.assertEqual(len(c.calls),1);method,path,body,headers=c.calls[0]
        self.assertEqual((method,path),("POST",t.ENDPOINT));self.assertEqual(headers[t.KEY_HEADER],KEY)
        self.assertIn(b'name="model"\r\n\r\nmock:fixture',body);self.assertIn(b'name="mode"\r\n\r\ntranscribe',body);self.assertIn(b'name="language_code"\r\n\r\nen-IN',body)
        self.assertIn(b'filename="clip.wav"',body);self.assertIn(self.file.read_bytes(),body);self.assertNotIn(KEY.encode(),body);self.assertNotIn(self.file.name.encode(),body);self.assertNotIn(str(self.file).encode(),body)
        self.assertEqual(int(headers["Content-Length"]),len(body));self.assertTrue(c.closed);self.assertNotIn(KEY,out+err)
    def test_omitted_language(self):
        b,body=t.build_multipart(pcm(),MODEL,None,BOUNDARY)
        self.assertEqual(b,BOUNDARY);self.assertNotIn(b'name="language_code"',body)
    def test_validation_before_key(self):
        for args,key,read_expected in [
            ([str(self.file),"--model","bad\r\nheader","--send"],KEY,False),
            ([str(self.file),"--model","unversioned","--send"],KEY,False),
            ([str(self.file),"--model",MODEL,"--language","bad\r","--send"],KEY,False),
            ([str(self.file),"--model",MODEL,"--send"],"bad\r\nkey",True),
            ([str(self.file),"--model",MODEL,"--send"],None,True),
            ([str(self.file),"--model",MODEL,"--send"],MODEL,True)]:
            code,out,err,reads,c,connections=self.invoke(args,key=key)
            self.assertEqual(code,2);self.assertEqual(bool(reads),read_expected);self.assertFalse(connections)
        self.file.write_bytes(b"bad")
        code,out,err,reads,c,connections=self.invoke()
        self.assertEqual(code,2);self.assertFalse(reads);self.assertFalse(connections)
    def test_pcm_limit_and_integrity(self):
        self.assertEqual(t.validate_pcm_wav(pcm(8000*30)),(8000*30,8000))
        self.assertEqual(t.validate_pcm_wav(pcm(16000*30,16000)),(16000*30,16000))
        for raw in (pcm(8000*30+1),pcm(16000*30+1,16000),pcm(10,44100),pcm(10,8000,2),pcm(0),pcm()[:-1],pcm()+b"a",b"RIFF"+bytes(60)):
            with self.assertRaises(t.AdapterError):t.validate_pcm_wav(raw)
    def test_extra_metadata_refused(self):
        raw=pcm();extra=b"LIST"+struct.pack("<I",4)+b"INFO"
        decorated=raw[:36]+extra+raw[36:];decorated=decorated[:4]+struct.pack("<I",len(decorated)-8)+decorated[8:]
        with self.assertRaises(t.AdapterError):t.validate_pcm_wav(decorated)
    def test_nonfile_or_symlink(self):
        other=Path(self.tmp.name)/"link.wav"
        try:other.symlink_to(self.file)
        except (OSError,NotImplementedError):self.skipTest("Symbolic links unavailable")
        with self.assertRaises(t.AdapterError):t.read_owned_wav(other)
        with self.assertRaises(t.AdapterError):t.read_owned_wav(Path(self.tmp.name))
    def test_no_redirect_or_error_body_or_retry(self):
        for status in (301,302,307,308,400,403,429,500,503):
            response=Response(body=KEY.encode(),status=status);code,out,err,reads,c,connections=self.invoke(response=response)
            self.assertEqual(code,2);self.assertEqual(len(c.calls),1);self.assertEqual(response.reads,0);self.assertTrue(c.closed);self.assertNotIn(KEY,out+err)
    def test_timeout_no_echo(self):
        code,out,err,reads,c,connections=self.invoke(error=TimeoutError(KEY))
        self.assertEqual(code,2);self.assertEqual(len(c.calls),1);self.assertTrue(c.closed);self.assertNotIn(KEY,out+err)
    def test_malformed_response(self):
        invalid=[Response(b"not-json"),Response(b"{}",length="500000"),Response(b'{"transcript":1}'),
                 Response(b'{"transcript":"","transcript":"x"}'),Response(b'{"transcript":"","language_code":17}'),
                 Response(b'{"transcript":""}',ctype="text/html"),Response(b'{"transcript":""}',ctype=None),
                 Response(b'{"transcript":""}',length="100"),Response(b'{"transcript":""}',length="invalid"),
                 Response(b"x"*(t.MAX_RESPONSE_BYTES+1)),Response(b'{"transcript":"","x":NaN}'),
                 Response(b'{"transcript":"\\ud800"}')]
        for res in invalid:
            code,out,err,reads,c,connections=self.invoke(response=res)
            self.assertEqual(code,2);self.assertEqual(out,"");self.assertEqual(len(c.calls),1);self.assertTrue(c.closed)
    def test_reversible_json_without_extra(self):
        # Abstract Unicode/escape sentinels, not natural-language transcript.
        raw=json.dumps({"transcript":"\u2603\n\u001b","request_id":"MOCK_ONLY","language_code":None}).encode()
        code,out,err,reads,c,connections=self.invoke(response=Response(raw))
        self.assertEqual(code,0);self.assertEqual(json.loads(out),{"transcript":"\u2603\n\u001b","language_code":None})
        self.assertNotIn("MOCK_ONLY",out);self.assertNotIn(chr(27),out)
    def test_response_key_never_echoed(self):
        res=Response(json.dumps({"transcript":KEY}).encode())
        code,out,err,reads,c,connections=self.invoke(response=res)
        self.assertEqual(code,2);self.assertEqual(out,"");self.assertNotIn(KEY,err);self.assertEqual(len(c.calls),1)
    def test_boundary_collision_refused(self):
        raw=pcm(100)
        # Deliberately place a technical ASCII boundary marker into a structural
        # byte fixture, not a recording or audible sound sample.
        raw=raw[:44]+BOUNDARY.encode()+raw[44+len(BOUNDARY):]
        with self.assertRaises(t.AdapterError):t.build_multipart(raw,MODEL,None,BOUNDARY)
    def test_no_abbreviated_consent_or_parameters(self):
        for bad in ("--s", "--se", "--sen", "--send=true", "--mod", "--lang"):
            with self.subTest(flag=bad):
                stderr=io.StringIO()
                with contextlib.redirect_stderr(stderr),self.assertRaises(SystemExit) as error:
                    t.main([str(self.file),"--model",MODEL,bad],
                           key_reader=lambda _:self.fail("no credential access"),
                           connection_factory=lambda *a,**k:self.fail("no request"))
                self.assertEqual(error.exception.code,2)
                self.assertNotIn(MODEL,stderr.getvalue())

    def test_file_replacement_before_open_refused(self):
        replacement=Path(self.tmp.name)/"replacement.wav"
        replacement.write_bytes(pcm()[:-2]+b"\x01\x00")
        real_open=os.open
        def replace_then_open(path,flags):
            os.replace(replacement,self.file)
            return real_open(path,flags)
        with patch("transcribe.os.open",side_effect=replace_then_open):
            with self.assertRaisesRegex(t.AdapterError,"changed before validation"):
                t.read_owned_wav(self.file)

    def test_mutation_after_read_refused(self):
        original=self.file.stat()
        real_fstat=os.fstat
        calls=0
        def fstat_with_mutation(fd):
            nonlocal calls
            calls+=1
            if calls==2:
                # Change same-size structural fixture, then restore mtime.
                # ctime or path snapshot must still expose the mutation.
                self.file.write_bytes(pcm()[:-2]+b"\x01\x00")
                os.utime(self.file,ns=(original.st_atime_ns,original.st_mtime_ns))
            return real_fstat(fd)
        with patch("transcribe.os.fstat",side_effect=fstat_with_mutation):
            with self.assertRaisesRegex(t.AdapterError,"changed during validation"):
                t.read_owned_wav(self.file)

    def test_path_replacement_after_read_refused(self):
        replacement=Path(self.tmp.name)/"replacement-after.wav"
        replacement.write_bytes(pcm()[:-2]+b"\x01\x00")
        real_fstat=os.fstat
        calls=0
        def fstat_with_replace(fd):
            nonlocal calls
            calls+=1
            if calls==2:
                os.replace(replacement,self.file)
            return real_fstat(fd)
        with patch("transcribe.os.fstat",side_effect=fstat_with_replace):
            with self.assertRaisesRegex(t.AdapterError,"changed during validation"):
                t.read_owned_wav(self.file)

    def test_real_http_parser_framing_offline(self):
        class MemorySocket:
            def __init__(self,data):self.data=data
            def makefile(self,*args,**kwargs):return io.BytesIO(self.data)
        body=b'{"transcript":"","language_code":null}'
        def response(headers,payload):
            raw=b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n"+headers+b"\r\n"+payload
            r=http.client.HTTPResponse(MemorySocket(raw));r.begin();return r
        valid=response(b"Transfer-Encoding: chunked\r\n",format(len(body),"x").encode()+b"\r\n"+body+b"\r\n0\r\n\r\n")
        code,out,err,reads,c,connections=self.invoke(response=valid)
        self.assertEqual(code,0);self.assertEqual(json.loads(out),{"transcript":"","language_code":None})
        length=str(len(body)).encode()
        for headers,payload in (
            (b"Content-Length: "+length+b"\r\nContent-Length: "+length+b"\r\n",body),
            (b"Transfer-Encoding: chunked\r\nContent-Length: "+length+b"\r\n",body),
            (b"Transfer-Encoding: chunked\r\n",b"10\r\n{}")):
            code,out,err,reads,c,connections=self.invoke(response=response(headers,payload))
            self.assertEqual(code,2);self.assertEqual(out,"");self.assertTrue(c.closed)
            self.assertEqual(len(c.calls),1)
    def test_conflicting_response_framing_or_encoding_refused(self):
        for response in (Response(length="20",transfer="chunked"),
                         Response(transfer="gzip"),Response(encoding="gzip"),
                         Response(length="20, 20"),Response(length="1 0")):
            code,out,err,reads,c,connections=self.invoke(response=response)
            self.assertEqual(code,2);self.assertEqual(response.reads,0)
            self.assertTrue(c.closed);self.assertEqual(len(c.calls),1)
            self.assertEqual(out,"")
        code,out,err,reads,c,connections=self.invoke(response=Response(transfer="chunked"))
        self.assertEqual(code,0);self.assertTrue(c.closed)
        code,out,err,reads,c,connections=self.invoke(response=Response(encoding="identity"))
        self.assertEqual(code,0);self.assertTrue(c.closed)

    @staticmethod
    def raw_response(headers,payload):
        class MemorySocket:
            def makefile(self,*args,**kwargs):return io.BytesIO(b"HTTP/1.1 200 OK\r\n"+headers+b"\r\n"+payload)
        r=http.client.HTTPResponse(MemorySocket());r.begin();return r

    def test_strict_chunked_delimiters_sizes_and_completion(self):
        body=b'{"transcript":"","language_code":null}'
        headers=b"Content-Type: application/json\r\nTransfer-Encoding: chunked\r\n"
        size=format(len(body),"x").encode()
        # All examples are synthetic protocol bytes only, no service data.
        valid=b"5\r\n"+body[:5]+b"\r\n"+format(len(body)-5,"X").encode()+b"\r\n"+body[5:]+b"\r\n00\r\n\r\n"
        r=self.raw_response(headers,valid);code,out,err,reads,conn,calls=self.invoke(response=r)
        self.assertEqual((code,json.loads(out)),(0,{"transcript":"","language_code":None}));self.assertTrue(conn.closed);self.assertTrue(r.isclosed())
        bad=[size+b"\r\n"+body+b"XY0\r\n\r\n",size+b"\r\n"+body+b"\r\n0\r\n",
             b"+"+size+b"\r\n"+body+b"\r\n0\r\n\r\n",size+b"\n"+body+b"\r\n0\r\n\r\n",
             b"0x"+size+b"\r\n"+body+b"\r\n0\r\n\r\n",size+b";test=1\r\n"+body+b"\r\n0\r\n\r\n",
             size+b"\r\n"+body+b"\r\n0\r\nX-Mock: trailer\r\n\r\n",size+b"\r\n"+body+b"\r\n0\n\r\n"]
        for raw in bad:
            with self.subTest(size=len(raw)):
                r=self.raw_response(headers,raw);code,out,err,reads,conn,calls=self.invoke(response=r)
                self.assertEqual((code,out,len(conn.calls)),(2,"",1));self.assertTrue(conn.closed);self.assertTrue(r.isclosed());self.assertNotIn(KEY,err)

    def test_raw_header_multiplicity_and_media_type_subset(self):
        body=b'{"transcript":"","language_code":null}';length=str(len(body)).encode()
        base=b"Content-Length: "+length+b"\r\n"
        for content in (b"application/json",b'application/json; charset="UTF-8"',b"APPLICATION/JSON; charset=utf-8"):
            r=self.raw_response(b"Content-Type: "+content+b"\r\n"+base,body)
            self.assertEqual(self.invoke(response=r)[0],0);self.assertTrue(r.isclosed())
        for typ in (b"Content-Type: application/json; charset=utf-8\r\nContent-Type: text/plain\r\n",
                    b"Content-Type: application/json\r\nContent-Type: application/json\r\n",
                    b"Content-Type: application/json; charset=utf-8, text/plain\r\n",
                    b"Content-Type: application/json; charset=latin1\r\n",
                    b"Content-Type: application/json; other=mock\r\n",
                    b"Content-Type: application/json;\r\n charset=utf-8\r\n"):
            r=self.raw_response(typ+base,body);code,out,err,reads,conn,calls=self.invoke(response=r)
            self.assertEqual((code,out,len(conn.calls)),(2,"",1));self.assertTrue(r.isclosed());self.assertNotIn(KEY,err)
        # HTTP OWS on chunked transfer is handled by the checked body stream,
        # not by guessing the raw parser's normalized chunked flag.
        raw=format(len(body),"x").encode()+b"\r\n"+body+b"\r\n0\r\n\r\n"
        self.assertEqual(self.invoke(response=self.raw_response(b"Content-Type: application/json\r\nTransfer-Encoding: chunked \t\r\n",raw))[0],0)

    def test_observed_stdlib_header_defects_refused_before_body(self):
        body=b'{"transcript":"","language_code":null}'
        fields=b"Content-Type: application/json\r\nContent-Length: "+str(len(body)).encode()+b"\r\n"
        valid=self.raw_response(fields,body);self.assertFalse(valid.headers.defects)
        self.assertEqual(self.invoke(response=valid)[0],0);self.assertTrue(valid.isclosed())
        malformed=(fields+b"Transfer-Encoding : chunked\r\n",fields+b"not-a-header\r\nTransfer-Encoding: chunked\r\n",
                   fields+b": chunked\r\n",b" malformed\r\n"+fields)
        for header in malformed:
            try:response=self.raw_response(header,body)
            except http.client.HTTPException:continue  # a stricter stdlib may reject during begin()
            self.assertTrue(response.headers.defects)
            with patch.object(response,'read',side_effect=AssertionError("Unexpected body read")):
                code,out,err,reads,conn,calls=self.invoke(response=response)
            self.assertEqual((code,out,len(conn.calls)),(2,"",1));self.assertIn("parser defects",err);self.assertNotIn(KEY,err);self.assertTrue(conn.closed);self.assertTrue(response.isclosed())

    def test_missing_parser_defect_metadata_refused_before_body(self):
        response=Response();response.headers=object()
        code,out,err,reads,conn,calls=self.invoke(response=response)
        self.assertEqual((code,out,response.reads,len(conn.calls)),(2,"",0,1));self.assertIn("cannot be checked",err);self.assertTrue(response.closed);self.assertTrue(conn.closed)

    def test_strict_chunked_allocation_count_and_metadata_caps(self):
        headers=b"Content-Type: application/json\r\nTransfer-Encoding: chunked\r\n"
        class NoChunkAllocation(io.BytesIO):
            def read(self,*args,**kwargs):raise AssertionError("Oversized declaration attempted body allocation")
        guard=Response(b'{}',transfer="chunked")
        guard.fp=NoChunkAllocation(format(t.MAX_RESPONSE_BYTES+1,"x").encode()+b"\r\n")
        with self.assertRaises(framing.ResponseFramingError):framing.read_json_body(guard,t.MAX_RESPONSE_BYTES)
        guard.close()
        exact=Response(b'{}',transfer="chunked")
        self.assertEqual(framing.read_json_body(exact,2),b'{}');exact.close()
        for raw,cfg in ((format(t.MAX_RESPONSE_BYTES+1,"x").encode()+b"\r\n",{}),
                        (b"0"*framing.MAX_CHUNK_LINE+b"\r\n",{}),
                        (b"1\r\na\r\n1\r\nb\r\n0\r\n\r\n",{"MAX_CHUNKS":1}),
                        (b"1\r\na\r\n0\r\n\r\n",{"MAX_FRAMING_BYTES":5})):
            with (patch.multiple(framing,**cfg) if cfg else contextlib.nullcontext()):
                r=self.raw_response(headers,raw);code,out,err,reads,conn,calls=self.invoke(response=r)
                self.assertEqual((code,out,len(conn.calls)),(2,"",1));self.assertTrue(r.isclosed())

    def test_artificial_credential_in_selected_pcm_refused_before_connection(self):
        raw=pcm(100);self.file.write_bytes(raw[:44]+KEY.encode("ascii")+raw[44+len(KEY):])
        code,out,err,reads,conn,calls=self.invoke()
        self.assertEqual((code,out,reads,calls,conn.calls),(2,"",[t.KEY_ENV],[],[]))
        self.assertNotIn(KEY,err);self.assertIn("upload withheld",err)

    def test_language_echo_withheld(self):
        # Artificial short credential sentinel only: key substring of a
        # returned language code must not appear in reversible stdout.
        res=Response(b'{"transcript":"","language_code":"xy-ZZ"}')
        code,out,err,reads,c,connections=self.invoke(response=res,key="xy")
        self.assertEqual(code,2);self.assertEqual(out,"");self.assertNotIn("xy",err)

    def test_directory_syntax_refused_before_key(self):
        # argparse must preserve raw syntax rather than silently coerce a
        # directory-indicating suffix to an existing regular file.
        for suffix in ("/","/.","//.","/.."):
            with self.subTest(suffix=suffix):
                code,out,err,reads,c,connections=self.invoke([str(self.file)+suffix,"--model",MODEL,"--send"])
                self.assertEqual(code,2);self.assertEqual(out,"")
                self.assertEqual((reads,connections,c.calls),([],[],[]))
                self.assertNotIn(str(self.file),err)
    def test_no_endpoint_override_or_model_defaults(self):
        for args in ([str(self.file),"--send"],[str(self.file),"--model",MODEL,"--url","https://invalid.invalid","--send"]):
            stderr=io.StringIO()
            with contextlib.redirect_stderr(stderr),self.assertRaises(SystemExit):
                t.main(args,key_reader=lambda _:self.fail("no key access"))
            self.assertNotIn("invalid.invalid",stderr.getvalue())

    def test_final_serialized_output_sensitive_marker_withheld(self):
        # Printable synthetic sentinels only, not service credential syntax.
        # Raw UTF-8 and decoded text can omit a literal escape-like marker
        # that reversible ASCII JSON recreates in the final report.
        import hashlib
        digest = hashlib.sha256(self.file.read_bytes()).hexdigest()
        cases = (
            (r"SYNTHETIC_\u2603", "SYNTHETIC_☃", None, True),
            (r"SYNTHETIC_\ud83d\ude00", "SYNTHETIC_😀", None, True),
            (KEY, "prefix " + KEY, None, True),
            (KEY, "SYNTHETIC_☃😀", "irrelevant", False),
            (KEY, "unrelated safe text", KEY, False),
        )
        for receipt in (False, True):
            for key, text, ignored, refused in cases:
                with self.subTest(receipt=receipt, collision=refused):
                    args = [str(self.file), "--model", MODEL, "--send"]
                    if receipt:
                        args += ["--expected-wav-sha256", digest, "--receipt"]
                    projected = {"transcript": text, "language_code": "en-IN"}
                    response = json.dumps({**projected, "ignored": ignored},
                                          ensure_ascii=False).encode("utf-8")
                    if key.startswith("SYNTHETIC_"):
                        self.assertNotIn(key, text)
                        self.assertNotIn(key.encode("ascii"), response)
                        self.assertIn(key, json.dumps(projected, ensure_ascii=True))
                    fake = Response(response)
                    code, out, err, reads, conn, calls = self.invoke(args, response=fake, key=key)
                    self.assertEqual(reads, [t.KEY_ENV])
                    self.assertEqual((len(calls), len(conn.calls)), (1, 1))
                    self.assertTrue(conn.closed and fake.closed)
                    self.assertNotIn(key, out + err)
                    if refused:
                        self.assertEqual((code, out, err), (2, "",
                            "The service returned unexpected sensitive text; output withheld.\n"))
                    else:
                        if receipt:
                            projected = {"schema": "cue-lab-local-transcription-receipt/1",
                                         "wav_sha256": digest, **projected}
                        self.assertEqual((code, out, err),
                                         (0, json.dumps(projected, ensure_ascii=True) + "\n", ""))
        for options in ([], ["--expected-wav-sha256", digest]):
            code, out, err, reads, conn, calls = self.invoke(
                [str(self.file), "--model", MODEL, *options])
            self.assertEqual((code, out, err), (0,
                "Validated locally. No request sent. Use --send only if you authorize this clip upload.\n", ""))
            self.assertEqual((reads, calls, conn.calls), ([], [], []))

if __name__=="__main__":unittest.main()
