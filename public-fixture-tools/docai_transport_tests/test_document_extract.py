"""Fixed invented document, real local command and fake-only HTTP transport."""
import contextlib
import gzip
import hashlib
import http.client
import io
import json
import os
from pathlib import Path
import ssl
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from email.parser import BytesParser
from email.policy import default

import document_extract as api

SCRIPT = Path(api.__file__).resolve()
JOB = "20270101_11111111-2222-4333-8444-555555555555"
OTHER = "11111111-2222-4333-8444-555555555555"
KEY = 'fake-only"\\marker'


def encoded(obj):
    return json.dumps(obj,ensure_ascii=True,indent=2).encode("ascii") + b"\n"


def valid(op,status="completed"):
    if op == "submit":
        return {"job_id":JOB,"status":"pending","run_id":"synthetic-run-id"}
    if op == "status":
        return {"job_id":JOB,"pipeline":"extract","status":status,
                "usage":{"pages_total":1,"pages_processed":1,"pages_succeeded":1,"pages_failed":0}}
    return {"job_id":JOB,"type":"extract","status":status,"usage":{},
            "result":{"invented":"not a real response"},"annotations":{}}


class Socket:
    def __init__(self,body,status=200,headers=None):
        self.raw = b"HTTP/1.1 "+str(status).encode()+b" Fake\r\n" + (
            headers if headers is not None else
            b"Content-Type: application/json\r\nContent-Length: "+str(len(body)).encode()+b"\r\n"
        ) + b"\r\n" + body
    def makefile(self,mode):
        return io.BytesIO(self.raw)


class Fake:
    def __init__(self,body,status=200,headers=None,error=None):
        self.response = http.client.HTTPResponse(Socket(body,status,headers))
        self.response.begin()
        self.requests=[];self.connections=[];self.keys=0;self.closes=0;self.error=error
    def factory(self,host,**kwargs):
        self.connections.append((host,kwargs));return self
    def request(self,method,path,**kwargs):
        self.requests.append((method,path,kwargs))
        if self.error:raise self.error
    def getresponse(self):
        return self.response
    def close(self):
        self.closes+=1
    def read(self,name):
        if name != api.KEY_ENV:raise AssertionError("incorrect key variable")
        self.keys+=1;return KEY


def args(op, directory=None, job=JOB):
    values=[op]+([] if op=="submit" else ["--job-id",job])
    if directory is not None:
        values+=["--send","--capture-dir",str(directory)]
    return values


def chunked(body):
    return format(len(body),"x").encode()+b"\r\n"+body+b"\r\n0\r\n\r\n"


class ExtractTransport(unittest.TestCase):
    def setUp(self):
        self.stack=contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.dict(os.environ,{},clear=True))
        for target in ("socket.socket","socket.getaddrinfo","http.client.HTTPSConnection"):
            self.stack.enter_context(patch(target,side_effect=AssertionError("real network forbidden")))

    def invoke(self, op, fake, directory=None, **kw):
        out,err=io.StringIO(),io.StringIO()
        code=api.main(args(op,directory,**kw),key_reader=fake.read,
                      connection_factory=fake.factory,out=out,err=err)
        return code,out.getvalue(),err.getvalue()

    def one(self,f,op):
        self.assertEqual((f.keys,len(f.requests),len(f.connections),f.closes),(1,1,1,1))
        host,kwargs=f.connections[0]
        self.assertEqual((host,kwargs["port"],kwargs["timeout"]),("api.sarvam.ai",443,60))
        self.assertTrue(kwargs["context"].check_hostname)
        self.assertEqual(kwargs["context"].verify_mode,ssl.CERT_REQUIRED)
        self.assertIsNone(kwargs["context"].keylog_filename)
        meth,path,details=f.requests[0]
        self.assertEqual(meth,"POST" if op=="submit" else "GET")
        self.assertEqual(path,"/doc-ai/v1/job/extract" if op=="submit" else
            "/doc-ai/v1/job/"+JOB+"/"+op+("?format=json" if op=="results" else ""))
        self.assertEqual(details["headers"]["api-subscription-key"],KEY)
        self.assertEqual(details["headers"]["Accept-Encoding"],"gzip, identity")
        if op!="submit":
            self.assertIsNone(details["body"])
        self.assertTrue(f.response.isclosed())

    def capture(self,d,report,wire,decoded):
        self.assertEqual(set(x.name for x in d.iterdir()),{"response.wire","response.json"})
        for name,value,field in [("response.wire",wire,"wire"),("response.json",decoded,"json")]:
            p=d/name
            self.assertEqual(p.read_bytes(),value)
            self.assertEqual(p.stat().st_mode & 0o777,0o600)
            self.assertEqual(report[field+"_sha256"],hashlib.sha256(value).hexdigest())
            self.assertEqual(report[field+"_bytes"],len(value))
        self.assertNotIn(KEY,json.dumps(report))
        self.assertNotIn(JOB,json.dumps(report))

    def test_actual_dry_commands_and_fixture_bytes(self):
        pdf,schema=api.load_fixture()
        self.assertEqual((len(pdf),len(schema)),(2449,773))
        self.assertEqual((api.digest(pdf),api.digest(schema)),(api.PDF_SHA,api.SCHEMA_SHA))
        for operation in ("submit","status","results"):
            p=subprocess.run([sys.executable,"-S","-B","-E",str(SCRIPT),*args(operation)],
                             input=b"unused",env={},capture_output=True,timeout=10)
            self.assertEqual((p.returncode,p.stderr),(0,b""))
            report=json.loads(p.stdout)
            self.assertEqual(report["status"],"LOCAL_PREVIEW_NO_REQUEST")
            self.assertNotIn(JOB,p.stdout.decode())
            f=Fake(encoded(valid(operation)))
            code,out,err=self.invoke(operation,f)
            self.assertEqual((code,err,f.keys,len(f.connections)),(0,"",0,0))
            self.assertEqual(json.loads(out),report)

    def test_actual_submit_mock_multipart_and_private_capture(self):
        decoded=encoded(valid("submit"));f=Fake(decoded,201)
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp);code,out,err=self.invoke("submit",f,d)
            self.assertEqual((code,err),(11,""))
            self.one(f,"submit")
            report=json.loads(out)
            self.assertEqual(report["status"],"JOB_CREATED_PENDING")
            self.capture(d,report,decoded,decoded)
            detail=f.requests[0][2]
            self.assertEqual(int(detail["headers"]["Content-Length"]),len(detail["body"]))
            msg=BytesParser(policy=default).parsebytes(
                ("Content-Type: "+detail["headers"]["Content-Type"]+"\r\n\r\n").encode()+detail["body"])
            fields={part.get_param("name",header="Content-Disposition"):part.get_payload(decode=True) for part in msg.iter_parts()}
            pdf,schema=api.load_fixture()
            self.assertEqual(fields,{"file":pdf,"schema":schema,"language":b"en-IN",
                "mode":b"basic","model":b"sarvam-vision-v1","output_format":b"json","auto_orient":b"true"})
            self.assertEqual(len(list(msg.iter_parts())),7)
            self.assertNotIn(KEY.encode(),detail["body"])
            file=next(part for part in msg.iter_parts() if part.get_filename())
            self.assertEqual((file.get_filename(),file.get_content_type()),("synthetic-pickup-order.pdf","application/pdf"))

    def test_status_completed_pending_partial_and_failed(self):
        for state in api.STATES:
            with tempfile.TemporaryDirectory() as tmp:
                decoded=encoded(valid("status",state));f=Fake(decoded)
                code,out,err=self.invoke("status",f,Path(tmp));self.one(f,"status")
                self.assertEqual((code,err),(0 if state=="completed" else 11,""))
                report=json.loads(out)
                self.assertEqual(report["status"],"STATUS_COMPLETED_REPORTED" if state=="completed" else "HOLD_JOB_STATE")
                self.capture(Path(tmp),report,decoded,decoded)

    def test_results_identity_gzip_and_chunked_always_review(self):
        decoded=encoded(valid("results"))
        for encoding,chunk in (("identity",False),("gzip",False),("gzip",True),("identity",True)):
            wire=gzip.compress(decoded,mtime=0) if encoding=="gzip" else decoded
            headers=b"Content-Type: application/json; charset=utf-8\r\nContent-Encoding: "+encoding.encode()+b"\r\n"
            headers+=(b"Transfer-Encoding: chunked\r\n" if chunk else
                      b"Content-Length: "+str(len(wire)).encode()+b"\r\n")
            f=Fake(chunked(wire) if chunk else wire,headers=headers)
            with tempfile.TemporaryDirectory() as tmp:
                code,out,err=self.invoke("results",f,Path(tmp));self.one(f,"results")
                self.assertEqual((code,err),(11,""))
                report=json.loads(out)
                self.assertEqual(report["status"],"RESULT_CAPTURED_REVIEW_REQUIRED")
                self.assertEqual(report["content_encoding"],encoding)
                self.capture(Path(tmp),report,wire,decoded)

    def test_results_not_ready_hold_and_matching_job(self):
        for result in [{"code":"RESULTS_NOT_READY","job_status":"running"},{"code":"RESULTS_NOT_READY"},
                       {"code":"RESULTS_NOT_READY","job_id":JOB,"job_status":"pending"}]:
            decoded=encoded(result);f=Fake(decoded,409)
            with tempfile.TemporaryDirectory() as tmp:
                code,out,err=self.invoke("results",f,Path(tmp));self.one(f,"results")
                self.assertEqual((code,err),(11,""))
                report=json.loads(out);self.assertEqual(report["status"],"HOLD_RESULTS_NOT_READY")
                self.capture(Path(tmp),report,decoded,decoded)

    def test_argument_and_job_path_refusal_before_any_access(self):
        invalid=[[],["submit","--send"],["submit","--capture-dir","/tmp"],["submit","--send","--capture-dir","/tmp","extra"],
                 ["status"],["results","--job-id","../../secret"],["status","--job-id",JOB+"?query"],
                 ["status","--job-id",JOB+"/results"],["status","--job-id",JOB.upper().replace("a","A")+" "],
                 ["status","--job-id",JOB+"%2f"],["results","--job-id","https://invalid.invalid/path"],
                 ["results","--job-id",JOB,"--send","--send"],["status","--job-id",JOB,"--job-id",OTHER]]
        for values in invalid:
            out,err=io.StringIO(),io.StringIO()
            with patch.object(api,"load_fixture",side_effect=AssertionError("file read")), \
                 patch.object(api,"_capture_directory",side_effect=AssertionError("output reserved")):
                code=api.main(values,key_reader=lambda _:self.fail("key read"),out=out,err=err)
            self.assertEqual((code,out.getvalue()),(2,""))
            self.assertNotIn("secret",err.getvalue())
            self.assertNotIn(JOB,err.getvalue())
        p=subprocess.run([sys.executable,"-S","-B","-E",str(SCRIPT),"--help"],
                         env={},capture_output=True,timeout=10)
        self.assertEqual((p.returncode,p.stdout,p.stderr),(0,api.USAGE.encode(),b""))

    def test_fixed_source_tamper_no_send_or_output(self):
        pdf,schema=api.load_fixture()
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp);(d/api.PDF_NAME).write_bytes(pdf+b"x");(d/"schema.json").write_bytes(schema)
            capture=d/"capture";capture.mkdir(mode=0o700)
            f=Fake(encoded(valid("submit")),201)
            with patch.object(api,"FIXTURES",d):
                code,out,err=self.invoke("submit",f,capture)
            self.assertEqual((code,out,f.keys,len(f.connections),list(capture.iterdir())),(2,"",0,0,[]))
            self.assertNotIn(str(d),err)
        with patch.object(api.ssl,"create_default_context",side_effect=AssertionError("context entered")):
            with self.assertRaises(api.FixtureError):
                api.request_once("submit",None,(pdf,schema+b"x"),KEY)

    def test_capture_directory_no_links_no_overwrite_no_source_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);wrong=root/"wrong";wrong.mkdir(mode=0o755)
            # Explicitly create the refused mode even under a restrictive umask.
            wrong.chmod(0o755)
            self.assertEqual(wrong.stat().st_mode & 0o777, 0o755)
            existing=root/"existing";existing.mkdir(mode=0o700);(existing/"response.json").write_bytes(b"untouched")
            real=root/"real";real.mkdir(mode=0o700);alias=root/"alias";alias.symlink_to(real,target_is_directory=True)
            for path in (wrong,existing,alias,api.ROOT,root/"missing"):
                f=Fake(encoded(valid("status")))
                code,out,err=self.invoke("status",f,path)
                self.assertEqual((code,out,f.keys,len(f.connections)),(2,"",0,0))
                self.assertNotIn(str(path),err)
            self.assertEqual((existing/"response.json").read_bytes(),b"untouched")
            self.assertFalse(list(real.iterdir()))

    def test_capture_path_substitution_after_reservation_refuses_completion(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp);f=Fake(encoded(valid("results")))
            response=f.getresponse
            def swap():
                # Controlled local race: never overwrite the new selected file.
                (d/"response.json").rename(d/"moved.json")
                (d/"response.json").write_bytes(b"untouched")
                return response()
            f.getresponse=swap
            code,out,err=self.invoke("results",f,d)
            self.assertEqual((code,out,f.keys,len(f.requests)),(2,"",1,1))
            self.assertEqual((d/"response.json").read_bytes(),b"untouched")
            self.assertNotIn(str(d),err)

    def test_tls_guard_before_capture_and_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);d=root/"out";d.mkdir(mode=0o700)
            log=root/"should-not-exist"
            f=Fake(encoded(valid("submit")),201)
            with patch.dict(os.environ,{"SSLKEYLOGFILE":str(log)},clear=True), \
                 patch.object(api.ssl,"create_default_context",side_effect=AssertionError("context entered")):
                code,out,err=self.invoke("submit",f,d)
            self.assertEqual((code,out,f.keys,len(f.connections),list(d.iterdir())),(2,"",0,0,[]))
            self.assertFalse(log.exists());self.assertNotIn(str(log),err)

    def test_invalid_framing_gzip_and_secret_refuse_no_retry(self):
        decoded=encoded(valid("results"));wire=gzip.compress(decoded,mtime=0)
        gzip_head=b"Content-Type: application/json\r\nContent-Encoding: gzip\r\n"
        bad=[
            Fake(decoded,307),Fake(decoded,429),
            Fake(decoded,headers=b"Content-Type: text/html\r\n"),
            Fake(decoded,headers=b"Content-Type: application/json\r\nContent-Type: application/json\r\n"),
            Fake(decoded,headers=b"Content-Type: application/json\r\nContent-Length: 1\r\nTransfer-Encoding: chunked\r\n"),
            Fake(decoded,headers=b"Content-Type: application/json\r\nContent-Length: 262145\r\n"),
            Fake(wire[:-1],headers=gzip_head),
            Fake(wire+wire,headers=gzip_head),
            Fake(wire+b"x",headers=gzip_head),
            Fake(gzip.compress(b"x"*(api.MAX_JSON+1),mtime=0),headers=gzip_head),
            Fake(decoded,headers=b"Content-Type: application/json\r\nContent-Encoding: br\r\n"),
            Fake(encoded({**valid("results"),"metadata":KEY})),
            Fake(encoded({**valid("results"),"metadata":"\ud800"})),
            Fake(b'{"x":{"dup":1,"d\\u0075p":2}}'),
            Fake(b'{"x":1e99999}'),
            Fake(encoded(valid("results")),error=OSError("synthetic error")),
        ]
        for f in bad:
            with tempfile.TemporaryDirectory() as tmp:
                d=Path(tmp);code,out,err=self.invoke("results",f,d)
                self.assertEqual((code,out,f.keys,len(f.requests),f.closes),(2,"",1,1,1))
                self.assertNotIn(KEY,err);self.assertNotIn("synthetic error",err)
                self.assertEqual((d/"response.wire").stat().st_size,0)
                self.assertEqual((d/"response.json").stat().st_size,0)

    def test_wrong_job_pipeline_status_and_submit_response_refuse(self):
        for op,response,http_status in [
            ("status",{**valid("status"),"job_id":OTHER},200),
            ("status",{**valid("status"),"pipeline":"digitise"},200),
            ("results",{**valid("results"),"job_id":OTHER},200),
            ("results",{**valid("results"),"type":"classify"},200),
            ("results",valid("results","running"),200),
            ("results",{"code":"unknown"},409),
            ("results",{"code":"RESULTS_NOT_READY","job_id":OTHER},409),
            ("submit",{k:v for k,v in valid("submit").items() if k!="run_id"},201),
            ("submit",{**valid("submit"),"status":"completed"},201),
        ]:
            with tempfile.TemporaryDirectory() as tmp:
                f=Fake(encoded(response),http_status)
                code,out,err=self.invoke(op,f,Path(tmp))
                self.assertEqual((code,out,f.keys,len(f.requests),f.closes),(2,"",1,1,1))
                self.assertNotIn(JOB,err);self.assertNotIn(OTHER,err)

    def test_direct_wrong_fixture_and_noncanonical_job_refused_pre_context(self):
        pdf,schema=api.load_fixture()
        for op,job,fixture in [
            ("submit",JOB,(pdf,schema)),("submit",None,(pdf+b"x",schema)),
            ("results","../secret",None),("status",JOB,(pdf,schema)),
            ("https://invalid.invalid",None,None),
        ]:
            with patch.object(api.ssl,"create_default_context",side_effect=AssertionError("context entered")):
                with self.assertRaises(api.FixtureError):
                    api.request_once(op,job,fixture,KEY)


if __name__ == "__main__":
    unittest.main()
