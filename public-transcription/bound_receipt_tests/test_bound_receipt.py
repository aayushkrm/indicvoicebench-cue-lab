"""Constructed opt-in local receipt / v2 review tests, no provider or speech."""
import base64
from contextlib import redirect_stderr
from email import policy
from email.parser import BytesParser
import hashlib
import http.client
import io
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import transcribe
import review_transcript as review

MODULE = Path(__file__).absolute().parents[1]
CONTROL = MODULE / "bound-receipt-controls.json"
CONTROL_SHA = "660e65002354f7bbb3685f4ad8de1f17bbdd99490bd3d7fad80fe3ac52309881"
BASE = "The service hatch code is 0016."
I_SCHEMA = "cue-lab-written-intent/2"
B_SCHEMA = "cue-lab-local-transcription-receipt/1"
FAKE = "invented-only-" + str(273)
MODEL = "mock:fixture"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def record(obj, compact=False):
    return (json.dumps(obj, ensure_ascii=True, allow_nan=False,
                       separators=(",", ":") if compact else None) + "\n").encode("ascii")


def pcm(payload):
    # Fresh technical byte structures; not speech and never played.
    return (b"RIFF"+struct.pack("<I",36+len(payload))+b"WAVEfmt "+
            struct.pack("<IHHIIHH",16,1,1,16000,32000,2,16)+
            b"data"+struct.pack("<I",len(payload))+payload)


WAVS={"A":pcm(bytes(194)),"B":pcm(bytes(96)+b"\x03\x00"+bytes(96))}
SHAS={k:sha(v) for k,v in WAVS.items()}


def intent(reference=BASE, cue="0016", wav=SHAS["A"]):
    return record({"schema":I_SCHEMA,"kind":"identifier","reference":reference,
                   "stipulatedCue":cue,"expected_wav_sha256":wav},compact=True)


def receipt(text=BASE, wav=SHAS["A"]):
    return record({"schema":B_SCHEMA,"wav_sha256":wav,"transcript":text,"language_code":"en-IN"})


def raw(case):
    return base64.b64decode(case["raw_base64"],validate=True)


def wire_recipe(name):
    i,r=intent(),receipt()
    def pad(line,n):
        assert len(line)<=n and line.endswith(b"\n")
        return line[:-1]+b" "*(n-len(line))+b"\n"
    recipes={
        "intent-at-cap":lambda:pad(i,review.INTENT_MAX)+r,
        "receipt-at-cap":lambda:i+pad(r,review.RECEIPT_MAX),
        "both-at-cap":lambda:pad(i,review.INTENT_MAX)+pad(r,review.RECEIPT_MAX),
        "intent-over-cap":lambda:pad(i,review.INTENT_MAX+1)+r,
        "receipt-over-cap":lambda:i+pad(r,review.RECEIPT_MAX+1),
        "total-over-cap":lambda:b"x"*(review.INPUT_MAX+1),
        "long-transcript-at-cap":lambda:i+receipt("a"*(review.RECEIPT_MAX-len(receipt("")))),
        "reference-2048-utf16":lambda:intent("🙂"*1024)+r,
        "reference-2049-utf16":lambda:intent("🙂"*1024+"x")+r,
    }
    return recipes[name]()


class Response:
    def __init__(self,body,status):
        self.status=status
        self.stream=io.BytesIO(body)
        self.headers=http.client.HTTPMessage()
        self.headers["Content-Type"]="application/json"
        self.headers["Content-Length"]=str(len(body))
        self.closed=False
    def getheaders(self): return list(self.headers.items())
    def getheader(self,key,default=None):return self.headers.get(key,default)
    def read(self,n):return self.stream.read(n)
    def close(self):
        self.closed=True
        self.stream.close()


class Connection:
    def __init__(self,response):
        self.response=response
        self.calls=[]
        self.closed=False
    def request(self,method,path,body,headers):
        self.calls.append((method,path,body,headers))
    def getresponse(self):return self.response
    def close(self):self.closed=True


class BoundReceiptTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        b=CONTROL.read_bytes()
        if sha(b)!=CONTROL_SHA:raise AssertionError("frozen controls changed")
        cls.data=json.loads(b)
        for k,n in {"legacy_client_cases":18,"bound_client_successes":7,"bound_client_refusals":17,
                    "legacy_reviews":3,"successful":43,"refusals":41,"wire_recipes":9}.items():
            if len(cls.data[k])!=n:raise AssertionError("frozen control count changed")
        if cls.data["technical_wavs"]["sha256"]!=SHAS or len(WAVS["A"])!=238 or len(WAVS["B"])!=238:
            raise AssertionError("technical fixture identity changed")
        cls.legacy={c["id"]:c for c in cls.data["legacy_client_cases"]}
        cls.success={c["id"]:c for c in cls.data["bound_client_successes"]}
        cls.reviews={c["id"]:c for c in cls.data["successful"]}
        cls.refusals={c["id"]:c for c in cls.data["refusals"]}
        cls.command=[sys.executable,"-I","-S","-B",str(MODULE/"review_transcript.py")]
        cls.env={"PATH":os.environ.get("PATH",os.defpath)}

    def cli(self,data):
        return subprocess.run(self.command,input=data,capture_output=True,env=self.env,timeout=20,check=False)

    def expect_review(self,c,data):
        p=self.cli(data)
        self.assertEqual((p.returncode,p.stdout,p.stderr),
                         (c["expected_exit"],c["expected_stdout_ascii"].encode("ascii"),b""))
        self.assertEqual(sha(p.stdout),c["expected_stdout_sha256"])
        if "expected_trace" in c:
            report=json.loads(p.stdout)
            self.assertEqual(report["comparison"],c["expected_trace"])
            self.assertEqual(report["schema"],"cue-lab-written-transcript-review/2")
            self.assertIs(report["local_wav_digest_match"],True)
            self.assertEqual(report["wav_sha256"],c["wav_sha256"])
            self.assertEqual(set(report),{"schema","kind","intent_sha256","receipt_sha256","core_sha256",
                                         "wav_sha256","local_wav_digest_match","comparison"})

    def expect_refusal(self,c,data):
        p=self.cli(data)
        self.assertEqual((p.returncode,p.stdout,p.stderr),
                         (c["expected_exit"],b"",c["expected_stderr_ascii"].encode("ascii")))
        writes=[]
        with patch.object(review,"_read_stdin",return_value=data), \
             patch.object(review,"_load_core",side_effect=AssertionError("source entered")) as core, \
             patch.object(review,"_node_path",side_effect=AssertionError("runtime entered")) as node, \
             patch.object(review.subprocess,"run",side_effect=AssertionError("worker entered")) as worker, \
             patch.object(review.os,"write",side_effect=lambda fd,b:(writes.append((fd,b)),len(b))[1]):
            self.assertEqual(review.main([]),2)
            core.assert_not_called();node.assert_not_called();worker.assert_not_called()
        self.assertEqual(writes,[(2,c["expected_stderr_ascii"].encode("ascii"))])

    def invoke(self,base,flags=(),overrides=None,replace_at_key=False):
        case={**base,**(overrides or {})}
        wav=WAVS[case["wav"]]
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"constructed-only.wav";path.write_bytes(wav)
            args=[str(path),"--model",case.get("model",MODEL)]
            if case.get("language_arg","en-IN") is not None:
                args+=["--language",case.get("language_arg","en-IN")]
            for _ in range(case.get("send_count",0)):args+=["--send"]
            pin=case.get("pin")
            if pin is not None:
                value=SHAS.get(pin,pin)
                args+=(["--expected-wav-sha256="+value] if case.get("pin_equals") else ["--expected-wav-sha256",value])
                if case.get("duplicate_pin"):
                    args+=["--expected-wav-sha256",value]
            args+=list(flags)
            response=case.get("response",{"transcript":BASE,"language_code":"en-IN"})
            body=record(response)[:-1]
            if "raw_response_base64" in case:body=base64.b64decode(case["raw_response_base64"])
            conn=Connection(Response(body,case.get("status",200)))
            counts={"read":0,"key":0,"context":0,"factory":0,"request":0}
            out,err=io.StringIO(),io.StringIO()
            original_read=transcribe.read_owned_wav
            def read(selected):
                counts["read"]+=1
                return original_read(selected)
            def reader(name):
                self.assertEqual(name,transcribe.KEY_ENV);counts["key"]+=1
                if replace_at_key:
                    replacement=path.with_name("replacement.wav")
                    replacement.write_bytes(WAVS["B"])
                    os.replace(replacement,path)
                return FAKE
            def fake_context():counts["context"]+=1;return object()
            def factory(host,port,timeout,context):
                self.assertEqual((host,port,timeout),(transcribe.HOST,443,transcribe.SOCKET_TIMEOUT_SECONDS))
                counts["factory"]+=1;return conn
            env={"SSLKEYLOGFILE":"invented-debug-path"} if case.get("keylog") else {}
            with patch.dict(os.environ,env,clear=True),redirect_stderr(err), \
                 patch.object(transcribe,"read_owned_wav",side_effect=read), \
                 patch.object(transcribe.ssl,"create_default_context",side_effect=fake_context), \
                 patch.object(transcribe.http.client,"HTTPSConnection",side_effect=AssertionError("Network forbidden")), \
                 patch("socket.create_connection",side_effect=AssertionError("Network forbidden")):
                try:
                    status=transcribe.main(args,key_reader=reader,connection_factory=factory,out=out,err=err)
                except SystemExit as exc:
                    status=exc.code
            counts["request"]=len(conn.calls)
            # Verify exact captured bytes in the real helper's mocked multipart
            # file part, including after pathname substitution at fake key read.
            for method,endpoint,request_body,headers in conn.calls:
                self.assertEqual((method,endpoint),("POST",transcribe.ENDPOINT))
                self.assertEqual(int(headers["Content-Length"]),len(request_body))
                mime=("Content-Type: "+headers["Content-Type"]+"\r\nMIME-Version: 1.0\r\n\r\n").encode("ascii")
                message=BytesParser(policy=policy.default).parsebytes(mime+request_body)
                parts=list(message.iter_parts())
                files=[part for part in parts if part.get_param("name",header="content-disposition")=="file"]
                self.assertEqual(len(files),1)
                self.assertEqual(files[0].get_payload(decode=True),wav)
                self.assertEqual(files[0].get_filename(),"clip.wav")
                self.assertNotIn(str(path).encode(),request_body)
                self.assertNotIn(FAKE.encode(),request_body)
            if conn.calls:
                self.assertTrue(conn.closed and conn.response.closed)
            final_path_sha=sha(path.read_bytes())
            stdout=out.getvalue();stderr=err.getvalue()
            for sentinel in (str(path),FAKE,MODEL,"constructed-only"):
                self.assertNotIn(sentinel,stdout+stderr)
            return {"exit":status,"stdout_ascii":stdout,"stderr_ascii":stderr,"counts":counts},final_path_sha

    def assert_client_success(self,c):
        actual,_=self.invoke(self.legacy[c["derived_from_legacy_case"]],["--receipt"])
        self.assertEqual(actual,{"exit":c["expected_exit"],"stdout_ascii":c["expected_receipt_ascii"],
                                 "stderr_ascii":c["expected_stderr_ascii"],"counts":c["expected_counts"]})
        envelope=json.loads(actual["stdout_ascii"])
        self.assertEqual(envelope["schema"],B_SCHEMA)
        self.assertEqual(set(envelope),{"schema","wav_sha256","transcript"}|
                         ({"language_code"} if "language_code" in envelope else set()))
        return actual["stdout_ascii"].encode("ascii")

    def test_legacy_client_and_v1_exact_old_parity(self):
        for c in self.data["legacy_client_cases"]:
            with self.subTest(id=c["id"]):
                actual,_=self.invoke(c)
                self.assertEqual(actual,c["old_expected"])
        for c in self.data["legacy_reviews"]:
            with self.subTest(id=c["id"]):
                self.expect_review(c,raw(c))
                self.assertNotIn("local_wav_digest_match",json.loads(c["expected_stdout_ascii"]))

    def test_bound_client_exact_output_with_language_and_one_send(self):
        for c in self.data["bound_client_successes"]:
            with self.subTest(id=c["id"]):self.assert_client_success(c)

    def test_path_substitution_after_actual_capture_keeps_original_digest_and_mime(self):
        c=self.data["path_mutation"]
        actual,final_sha=self.invoke(self.legacy["legacy-a-pin"],["--receipt"],replace_at_key=True)
        self.assertEqual(actual,{"exit":c["expected_exit"],"stdout_ascii":c["expected_receipt_ascii"],
                                 "stderr_ascii":c["expected_stderr_ascii"],"counts":c["expected_counts"]})
        self.assertEqual(final_sha,c["expected_final_path_sha256"])
        self.assertEqual(json.loads(actual["stdout_ascii"])["wav_sha256"],c["expected_uploaded_sha256"])
        self.assertNotEqual(final_sha,c["expected_uploaded_sha256"])

    def test_opt_in_preflight_and_old_failure_order_no_receipt_or_echo(self):
        for c in self.data["bound_client_refusals"]:
            with self.subTest(id=c["id"]):
                actual,_=self.invoke(self.legacy[c["base_legacy_case"]],c["receipt_flags"],c["overrides"])
                self.assertEqual((actual["exit"],actual["stdout_ascii"],actual["counts"]),
                                 (c["expected_exit"],c["expected_stdout_ascii"],c["expected_counts"]))
                if "expected_stderr_tail" in c:
                    self.assertTrue(actual["stderr_ascii"].endswith(c["expected_stderr_tail"]))
                else:
                    self.assertEqual(actual["stderr_ascii"],c["expected_stderr_ascii"])
                for pin in SHAS.values():
                    self.assertNotIn(pin,actual["stderr_ascii"])

    def test_bound_review_exact_original_core_reports(self):
        for c in self.data["successful"]:
            with self.subTest(id=c["id"]):self.expect_review(c,raw(c))
        a=self.reviews["custom-A"];words=self.reviews["custom-words"]
        self.assertEqual(a["wav_sha256"],words["wav_sha256"])
        self.assertNotEqual(a["expected_trace"]["state"],words["expected_trace"]["state"])

    def test_all41_refusals_before_core_runtime_or_worker(self):
        for c in self.data["refusals"]:
            with self.subTest(id=c["id"]):
                b=raw(c);self.assertEqual(sha(b),c["sha256"])
                self.expect_refusal(c,b)

    def test_composed_actual_mock_receipts_and_stale_both_directions(self):
        a=self.assert_client_success(self.success["bound-a"])
        b=self.assert_client_success(self.success["bound-b"])
        for name,line in (("composed-a",a),("composed-b",b)):
            c=self.reviews[name];i,expected=raw(c).splitlines(keepends=True)
            self.assertEqual(line,expected)
            self.expect_review(c,i+line)
        ia=raw(self.reviews["composed-a"]).splitlines(keepends=True)[0]
        ib=raw(self.reviews["composed-b"]).splitlines(keepends=True)[0]
        for name,data in (("stale-A-for-B",ib+a),("stale-B-for-A",ia+b)):
            c=self.refusals[name];self.assertEqual(raw(c),data);self.expect_refusal(c,data)
        # A matched local digest makes no authenticity promise; original v1
        # unbound stale receipt remains exactly the documented old behavior.
        for c in self.data["legacy_reviews"]:self.expect_review(c,raw(c))

    def test_wire_boundaries_and_exact_single_comparison_on_v2(self):
        for c in self.data["wire_recipes"]:
            with self.subTest(id=c["id"]):
                data=wire_recipe(c["id"])
                self.assertEqual((len(data),sha(data)),(c["input_bytes"],c["raw_sha256"]))
                if "expected_trace" in c:self.expect_review(c,data)
                else:self.expect_refusal(c,data)
        c=self.reviews["custom-A"];data=raw(c);trace=c["expected_trace"];writes=[]
        parsed=review._parse(data)
        self.assertEqual(len(parsed),7)
        self.assertEqual(parsed[-1],SHAS["A"])
        def writer(fd,b):
            writes.append((fd,b))
            return len(b)-1 if fd==1 else len(b)
        with patch.object(review,"_read_stdin",return_value=data), \
             patch.object(review,"_compare",return_value=trace) as compare, \
             patch.object(review.os,"write",side_effect=writer):
            self.assertEqual(review.main([]),3)
            compare.assert_called_once_with("identifier",BASE,BASE,"0016")
        self.assertEqual(writes,[(1,c["expected_stdout_ascii"].encode("ascii")),(2,b"stdout_io\n")])
        # Existing source/runtime failures continue to apply to matched v2.
        with patch.object(review,"_read_stdin",return_value=data), \
             patch.object(review,"_load_core",side_effect=review.Refusal("core_integrity",3)), \
             patch.object(review,"_node_path",side_effect=AssertionError("worker must not start")) as node, \
             patch.object(review.os,"write",return_value=len(b"core_integrity\n")) as output:
            self.assertEqual(review.main([]),3)
            node.assert_not_called();output.assert_called_once_with(2,b"core_integrity\n")


if __name__=="__main__":unittest.main()
