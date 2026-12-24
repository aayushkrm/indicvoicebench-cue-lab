"""Offline structural/mocked tests. Never access a real service or credential."""
from __future__ import annotations
import contextlib
import io
import http.client
import json
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import transcribe as t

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
        self.reads=0
    def getheader(self,name,default=None):
        if name.lower()=="content-type":return self.ctype
        if name.lower()=="content-length":return self.length
        if name.lower()=="transfer-encoding":return self.transfer
        if name.lower()=="content-encoding":return self.encoding
        return default
    def read(self,n):self.reads+=1;return self.body[:n]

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
    def test_dry_run(self):
        code,out,err,reads,c,connections=self.invoke([str(self.file),"--model",MODEL])
        self.assertEqual(code,0);self.assertIn("No request sent",out);self.assertEqual((reads,connections,c.calls),([],[],[]))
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

if __name__=="__main__":unittest.main()
