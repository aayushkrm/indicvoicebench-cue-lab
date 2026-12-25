"""Invented written pairs and one-shot in-memory HTTP fixtures, never speech."""
import hashlib
import http.client
import io
import itertools
import json
import os
from pathlib import Path
import ssl
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from email.parser import BytesParser
from email.policy import default

import dictate_clip as api
import review_dictate as review
import review_transcript as old

ROOT = Path(__file__).resolve().parents[2]
CLIENT = ROOT / "public-transcription" / "dictate_clip.py"
REVIEW = ROOT / "public-transcription" / "review_dictate.py"
MARKER = "local-test-marker-only"
MODEL = api.MODELS[0]
SHA = "a" * 64
A, R, U = "accept", "reject", "abstain"
CODE = "The exhibit pickup code is "
CLOCK = "The exhibit pickup closes at "
STATES = {
    "identifier": {A: CODE + "0183.", R: CODE + "183.", U: CODE + "zero one eight three."},
    "clock": {A: CLOCK + "7:26 PM.", R: CLOCK + "7:27 PM.", U: CLOCK + "7:26."},
}
CUES = {"identifier": "0183", "clock": "19:26"}


def line(obj):
    return json.dumps(obj, ensure_ascii=True, separators=(",", ":")).encode("ascii") + b"\n"


def make_input(kind="identifier", before=A, after=R, **kw):
    intent = {"schema":old.BOUND_INTENT_SCHEMA, "kind":kind,
              "reference":STATES[kind][A], "stipulatedCue":CUES[kind],
              "expected_wav_sha256":SHA}
    receipt = {"schema":api.RECEIPT_SCHEMA, "wav_sha256":SHA,
               "model":MODEL, "language_code":"en-IN",
               "transcript":STATES[kind][before], "text":STATES[kind][after],
               "degraded":None}
    receipt.update(kw)
    return intent, receipt


def run_review(data, *args):
    return subprocess.run([sys.executable, "-B", str(REVIEW), *args], input=data,
                          env={"PATH":os.environ["PATH"]}, capture_output=True,
                          timeout=15, check=False)


def direct(kind, intent, *texts):
    # Independent old direct comparison; do not generate truth from new code.
    node = old._node_path()
    program = ("const core=require(process.argv[1]);"
               "const x=JSON.parse(require('fs').readFileSync(0,'utf8'));"
               "console.log(JSON.stringify(x.texts.map(t=>core.compare(x.kind,x.ref,t,x.cue))));")
    payload = {"kind":kind, "ref":intent["reference"],
               "cue":intent["stipulatedCue"], "texts":texts}
    return json.loads(subprocess.check_output([node, "-e", program,
                 str(ROOT / "src/cue-check.js")], input=line(payload), env={}, timeout=10))


def wav(sample=0):
    data = struct.pack("<h", sample) * 40
    return (b"RIFF" + struct.pack("<I",36+len(data)) + b"WAVEfmt "
            + struct.pack("<IHHIIHH",16,1,1,16000,32000,2,16)
            + b"data" + struct.pack("<I",len(data)) + data)


def response_obj(**kw):
    result = {"request_id":"synthetic-unused", "model":MODEL,
              "language_code":"en-IN", "transcript":STATES["identifier"][U],
              "text":STATES["identifier"][A], "degraded":None,
              "usage":{"audio_duration_s":.0025,"words":9,
                       "llm_input_tokens":1,"llm_output_tokens":1},
              "corrections":[]}
    result.update(kw)
    return result


class Socket:
    def __init__(self, raw):
        self.raw = raw
    def makefile(self, mode):
        return io.BytesIO(self.raw)


class FakeTransport:
    def __init__(self, data, status=200, headers=None):
        self.requests = []
        self.connections = []
        self.closes = 0
        self.key_reads = 0
        body = line(data) if type(data) is dict else data
        original = headers if headers is not None else (
            b"Content-Type: application/json\r\nContent-Length: "
            + str(len(body)).encode("ascii") + b"\r\n")
        self.raw = b"HTTP/1.1 " + str(status).encode("ascii") + b" Fake\r\n" + original + b"\r\n" + body
    def key(self, name):
        self.key_reads += 1
        self.assert_key_name = name
        return MARKER
    def connect(self, host, **kwargs):
        self.connections.append((host, kwargs))
        return self
    def request(self, method, path, **kwargs):
        self.requests.append((method,path,kwargs))
    def getresponse(self):
        response = http.client.HTTPResponse(Socket(self.raw))
        response.begin()
        return response
    def close(self):
        self.closes += 1


class Dictate(unittest.TestCase):
    def assert_review(self, intent, receipt):
        first, second = line(intent), line(receipt)
        p = run_review(first + second)
        self.assertEqual(p.stderr, b"")
        result = json.loads(p.stdout)
        self.assertEqual(result["intent_sha256"], hashlib.sha256(first).hexdigest())
        self.assertEqual(result["receipt_sha256"], hashlib.sha256(second).hexdigest())
        self.assertEqual(result["core_sha256"], old.CORE_SHA256)
        self.assertEqual(result["wav_sha256"], receipt["wav_sha256"])
        self.assertIs(result["local_wav_digest_match"], True)
        self.assertEqual(result["schema"], review.RESULT_SCHEMA)
        self.assertEqual(result["model"], receipt["model"])
        self.assertEqual(result["degraded"], receipt["degraded"])
        before, after = direct(intent["kind"], intent, receipt["transcript"], receipt["text"])
        self.assertEqual(result["raw_comparison"], before)
        if receipt["degraded"] is not None:
            self.assertEqual(p.returncode, 11)
            self.assertEqual(result["review_status"], "HOLD_DEGRADED")
            self.assertIsNone(result["finished_comparison"])
            self.assertIsNone(result["transition"])
            self.assertIsNone(result["flags"])
        else:
            self.assertEqual(result["finished_comparison"], after)
            a,b = before["state"],after["state"]
            self.assertEqual(result["transition"], {"baseline":a,"proposed":b})
            self.assertEqual(result["flags"], {"lost_accept":a==A and b!=A,
                "newly_rejected":a!=R and b==R,"newly_unresolved":a!=U and b==U})
            if b==A:
                expected_status = ("BOTH_WRITTEN_CHECKS_ACCEPTED" if a==A
                                   else "REVIEW_ACCEPTED_FINISH_UNVERIFIED_RAW")
                expected_exit = 0 if a==A else 11
            else:
                expected_status = {R:"BLOCK_PROPOSED_REJECT",U:"REVIEW_PROPOSED_ABSTAIN"}[b]
                expected_exit = {R:10,U:11}[b]
            self.assertEqual((p.returncode,result["review_status"]), (expected_exit,expected_status))
        self.assertEqual(set(result), {"schema","kind","intent_sha256","receipt_sha256",
            "core_sha256","wav_sha256","local_wav_digest_match","model","degraded",
            "review_status","raw_comparison","finished_comparison","transition","flags"})
        self.assertNotIn(b"The exhibit pickup",p.stdout)
        return result

    def test_all_nine_transitions_both_routes_actual_cli(self):
        for kind,before,after in itertools.product(STATES,(A,R,U),(A,R,U)):
            with self.subTest(kind=kind,before=before,after=after):
                intent, receipt = make_input(kind,before,after)
                result = self.assert_review(intent,receipt)
                self.assertEqual(result["transition"], {"baseline":before,"proposed":after})

    def test_degraded_all_reasons_and_one_raw_call(self):
        for index, reason in enumerate(api.DEGRADED):
            state = (A,R,U)[index%3]
            intent, receipt = make_input("identifier",state,state,degraded=reason)
            self.assert_review(intent,receipt)
            with patch.object(review,"_compare",wraps=review._compare) as compare:
                raw, code = review.report(*review.parse(line(intent)+line(receipt)))
                self.assertEqual(code,11)
                self.assertEqual(compare.call_count,1)
                self.assertEqual(json.loads(raw)["raw_comparison"]["state"],state)

    def test_valid_empty_long_controls_context_and_astral(self):
        for text,reason in [("","invalid-text"),("x"*481,"text-too-long"),
                (CODE+"0183\n","invalid-text"),("Other pickup code is 0183.","context-changed"),
                (CODE+"0183\u200d","invalid-text"),("😀"*241,"text-too-long")]:
            intent, receipt = make_input(text=text,language_code=None)
            result = self.assert_review(intent,receipt)
            self.assertEqual(result["finished_comparison"]["reason"],reason)
        # A non-degraded response can contain unverified/empty raw text and
        # an accepted written finish. It is not a two-surface acceptance.
        intent,receipt=make_input(after=A,transcript="")
        result=self.assert_review(intent,receipt)
        self.assertEqual(result["raw_comparison"]["reason"],"invalid-text")
        self.assertEqual(result["finished_comparison"]["state"],A)
        self.assertEqual(result["review_status"],"REVIEW_ACCEPTED_FINISH_UNVERIFIED_RAW")

    def test_review_bad_metadata_no_core(self):
        i,r = make_input()
        raw = line(i)+line(r)
        bad = [
            (line(i)+line({**r,"wav_sha256":"b"*64}),"wav_digest_mismatch"),
            (line(i)+line({**r,"wav_sha256":"A"*64}),"invalid_receipt_wav_sha256"),
            (line({**i,"expected_wav_sha256":"x"})+line(r),"invalid_expected_wav_sha256"),
            (line({**i,"schema":old.INTENT_SCHEMA})+line(r),"invalid_bound_intent"),
            (line({**i,"kind":"date"})+line(r),"invalid_bound_intent"),
            (line(i)+line({**r,"schema":old.BOUND_RECEIPT_SCHEMA}),"invalid_dictate_receipt"),
            (line(i)+line({**r,"model":"dictate-v1"}),"invalid_dictate_pair"),
            (line(i)+line({**r,"language_code":"hi-IN"}),"invalid_dictate_pair"),
            (line(i)+line({**r,"degraded":"llm_error"}),"invalid_dictate_pair"),
            (line(i)+line({**r,"degraded":"other"}),"invalid_dictate_pair"),
            (line(i)+line({**r,"degraded":True}),"invalid_dictate_pair"),
            (line(i)+line({**r,"text":None}),"invalid_dictate_pair"),
            (line(i)+line({**r,"text":"\ud800"}),"non_scalar_unicode"),
            (line(i)+line({**r,"secret":MARKER}),"invalid_dictate_receipt"),
            (line(i)+line({k:v for k,v in r.items() if k!="degraded"}),"invalid_dictate_receipt"),
            (line(i)+line(r).replace(b'"text":',b'"t\\u0065xt":"duplicate","text":'),"duplicate_key"),
            (line(i)+b"\xef\xbb\xbf"+line(r),"invalid_json_bom"),
            (line(i)+b"\xff\n","invalid_utf8"),
            (line(i)+b'{"text":[] }\n',"json_flat_structure"),
            (line(i)+b'{"text":1}\n',"invalid_json_number"),
            (raw+b"\n","record_framing"),
            (raw[:-1],"record_framing"),
            (raw.replace(b"\n",b"\r\n"),"record_framing"),
        ]
        for data,code in bad:
            with self.subTest(code=code):
                with patch.object(review,"_compare",side_effect=AssertionError("unexpected Core")):
                    with self.assertRaisesRegex(old.Refusal,"^"+code+"$"):
                        review.parse(data)
                p = run_review(data)
                self.assertEqual((p.returncode,p.stdout,p.stderr),(2,b"",code.encode()+b"\n"))

    def test_bound_receipt_not_service_authentication(self):
        intent,receipt = make_input(before=A,after=A)
        first = self.assert_review(intent,receipt)
        changed = self.assert_review(intent,{**receipt,"text":STATES["identifier"][R]})
        self.assertEqual(first["wav_sha256"],changed["wav_sha256"])
        self.assertNotEqual(first["receipt_sha256"],changed["receipt_sha256"])
        self.assertEqual(changed["review_status"],"BLOCK_PROPOSED_REJECT")

    def test_cli_invalid_argv_and_worker_fault(self):
        i,r=make_input()
        p=run_review(line(i)+line(r),"unexpected")
        self.assertEqual((p.returncode,p.stdout,p.stderr),(2,b"",b"invalid_arguments\n"))
        with patch.object(review,"_compare",side_effect=old.Refusal("core_integrity",3)):
            with self.assertRaisesRegex(old.Refusal,"core_integrity"):
                review.report(*review.parse(line(i)+line(r)))

    def call_client(self,path,transport,*,send=True,expected=None,model=MODEL,extra=()):
        args=[str(path),"--model",model,"--expected-wav-sha256",
              expected or hashlib.sha256(wav()).hexdigest(),*extra]
        if send:
            args.append("--send")
        o,e=io.StringIO(),io.StringIO()
        with patch.dict(os.environ,{},clear=True), patch("socket.create_connection",side_effect=AssertionError("no sockets")):
            code=api.main(args,key_reader=transport.key,connection_factory=transport.connect,out=o,err=e)
        return code,o.getvalue(),e.getvalue()

    def test_client_dry_actual_cli_no_output_receipt(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"invented.wav"
            p.write_bytes(wav())
            r=subprocess.run([sys.executable,"-B",str(CLIENT),str(p),"--model",MODEL,
                "--expected-wav-sha256",hashlib.sha256(wav()).hexdigest()],
                env={},capture_output=True,timeout=10)
            self.assertEqual(r.returncode,0)
            self.assertEqual(r.stderr,b"")
            self.assertIn(b"No request sent",r.stdout)
            self.assertNotIn(b"wav_sha256",r.stdout)

    def test_actual_composed_mock_multipart_and_review(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"invented.wav"
            p.write_bytes(wav())
            t=FakeTransport(response_obj())
            code,out,err=self.call_client(p,t)
            self.assertEqual((code,err),(0,""))
            self.assertEqual(t.key_reads,1)
            self.assertEqual(t.assert_key_name,api.KEY_ENV)
            self.assertEqual(len(t.connections),1)
            host,options=t.connections[0]
            self.assertEqual((host,options["port"],options["timeout"]),("api.sarvam.ai",443,30))
            self.assertEqual(options["context"].verify_mode,ssl.CERT_REQUIRED)
            self.assertTrue(options["context"].check_hostname)
            self.assertEqual(len(t.requests),1)
            method,path,kwargs=t.requests[0]
            self.assertEqual((method,path),("POST","/v2/dictate"))
            headers,body=kwargs["headers"],kwargs["body"]
            self.assertEqual(headers[api.KEY_HEADER],MARKER)
            self.assertNotIn(MARKER.encode(),body)
            self.assertEqual(int(headers["Content-Length"]),len(body))
            msg=BytesParser(policy=default).parsebytes(
                ("Content-Type: "+headers["Content-Type"]+"\r\n\r\n").encode()+body)
            fields={part.get_param("name",header="Content-Disposition"):part.get_payload(decode=True) for part in msg.iter_parts()}
            self.assertEqual(fields,{"model":MODEL.encode(),"language_code":b"en-IN",
                "mode":b"transcribe","style":b'{"preset":"clean"}',"file":wav()})
            self.assertEqual(t.closes,1)
            receipt=json.loads(out)
            self.assertEqual(set(receipt),{"schema","wav_sha256","model","language_code","transcript","text","degraded"})
            self.assertEqual(receipt["wav_sha256"],hashlib.sha256(wav()).hexdigest())
            self.assertNotIn("synthetic-unused",out)
            intent,_=make_input()
            intent["expected_wav_sha256"]=receipt["wav_sha256"]
            result=self.assert_review(intent,receipt)
            self.assertEqual(result["transition"],{"baseline":U,"proposed":A})
            self.assertEqual(result["review_status"],"REVIEW_ACCEPTED_FINISH_UNVERIFIED_RAW")

    def test_captured_bytes_after_path_replacement_and_stale_refusal(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"invented.wav"
            p.write_bytes(wav())
            t=FakeTransport(response_obj())
            orig=t.key
            def swap(name):
                p.write_bytes(wav(1))
                return orig(name)
            t.key=swap
            code,out,err=self.call_client(p,t)
            self.assertEqual((code,err),(0,""))
            self.assertIn(wav(),t.requests[0][2]["body"])
            self.assertNotIn(wav(1),t.requests[0][2]["body"])
            stale=FakeTransport(response_obj())
            code,out,err=self.call_client(p,stale)
            self.assertEqual((code,out),(2,""))
            self.assertEqual((stale.key_reads,len(stale.requests)),(0,0))
            self.assertIn("do not match",err)

    def test_bad_input_pin_and_tls_precede_credentials(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"invented.wav"
            p.write_bytes(wav())
            for model,pin,path in [(MODEL,"A"*64,p),("dictate-v1",SHA,p),(MODEL,SHA,p),
                                  (MODEL,None,Path(d)/"no.wav")]:
                t=FakeTransport(response_obj())
                code,out,_=self.call_client(path,t,model=model,expected=pin)
                self.assertEqual((code,out,t.key_reads,len(t.requests)),(2,"",0,0))
            t=FakeTransport(response_obj())
            out,err=io.StringIO(),io.StringIO()
            debug=Path(d)/"tls-debug"
            with patch.dict(os.environ,{"SSLKEYLOGFILE":str(debug)},clear=True):
                code=api.main([str(p),"--model",MODEL,"--expected-wav-sha256",
                    hashlib.sha256(wav()).hexdigest(),"--send"],key_reader=t.key,
                    connection_factory=t.connect,out=out,err=err)
            self.assertEqual((code,out.getvalue(),t.key_reads,len(t.connections)),(2,"",0,0))
            self.assertFalse(debug.exists())
            self.assertNotIn(str(debug),err.getvalue())

    def test_invalid_args_no_file_no_provider(self):
        valid=["invented.wav","--model",MODEL,"--expected-wav-sha256",SHA]
        for extra in [("--model",MODEL),("--expected-wav-sha256",SHA),
                      ("--send","--send"),("--sen",),("--extra",MARKER)]:
            p=subprocess.run([sys.executable,"-B",str(CLIENT),*valid,*extra],
                             env={},capture_output=True,timeout=10)
            self.assertEqual((p.returncode,p.stdout),(2,b""))
            self.assertNotIn(MARKER.encode(),p.stderr)

    def test_http_refusals_no_redirect_retry_or_raw_echo(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"invented.wav"
            p.write_bytes(wav())
            for t in [FakeTransport(response_obj(),307), FakeTransport(response_obj(),429),
                      FakeTransport(response_obj(),headers=b"Content-Type: text/html\r\n"),
                      FakeTransport(response_obj(),headers=b"Content-Type: application/json\r\nContent-Type: application/json\r\n"),
                      FakeTransport(response_obj(),headers=b"Content-Type: application/json\r\nContent-Length: 1\r\n"),
                      FakeTransport(response_obj(text=MARKER)),
                      FakeTransport(response_obj(model=api.MODELS[1])),
                      FakeTransport(response_obj(degraded="llm_timeout")),
                      FakeTransport(line(response_obj()).replace(b'"degraded":',b'"degraded":null,"degraded":')),
                      FakeTransport(b'{"x":1e9999}'),
                      FakeTransport(response_obj(text="\ud800"))]:
                code,out,err=self.call_client(p,t)
                self.assertEqual((code,out,t.key_reads,len(t.requests),t.closes),(2,"",1,1,1))
                self.assertNotIn(MARKER,err)

    def test_empty_and_degraded_valid_receipts_never_finish_success(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"invented.wav"
            p.write_bytes(wav())
            for response in [response_obj(transcript="",text="",language_code=None),
                             response_obj(text=STATES["identifier"][U],degraded="llm_error")]:
                t=FakeTransport(response)
                code,out,err=self.call_client(p,t)
                self.assertEqual((code,err),(0,"")) # receipt obtained, not finishing assertion
                receipt=json.loads(out)
                intent,_=make_input()
                intent["expected_wav_sha256"]=receipt["wav_sha256"]
                result=self.assert_review(intent,receipt)
                expected="HOLD_DEGRADED" if receipt["degraded"] else "REVIEW_PROPOSED_ABSTAIN"
                self.assertEqual(result["review_status"],expected)

    def test_dry_mock_key_is_never_read_and_invalid_pcm(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"invented.wav"
            p.write_bytes(wav())
            t=FakeTransport(response_obj())
            code,out,err=self.call_client(p,t,send=False)
            self.assertEqual((code,err,t.key_reads,len(t.requests)),(0,"",0,0))
            p.write_bytes(wav()[:-1])
            t=FakeTransport(response_obj())
            code,out,err=self.call_client(p,t,expected=hashlib.sha256(wav()[:-1]).hexdigest())
            self.assertEqual((code,out,t.key_reads,len(t.requests)),(2,"",0,0))


    def test_wire_size_and_snapshot_controls(self):
        for body in (b"", b" "*(api.MAX_RESPONSE_BYTES+1),
                     b'{"language_code":null,"model":"dictate-v1-2026-11-04"}',
                     b'{"x":{"dup":1,"dup":2}}', b'{"x":NaN}'):
            with self.assertRaises(api.AdapterError):
                api.parse_response(body,MODEL)
        alternate = response_obj(model=api.MODELS[1], language_code=None)
        self.assertEqual(api.parse_response(line(alternate),api.MODELS[1])["model"],
                         api.MODELS[1])
        i,r=make_input()
        p=run_review(line(i)+line(r)+b" "*(old.INPUT_MAX+1))
        self.assertEqual((p.returncode,p.stdout,p.stderr),(2,b"",b"input_limit\n"))

    def test_direct_transport_tls_and_credential_in_wav_refuse_before_context(self):
        for environ, data in [({"SSLKEYLOGFILE":"unused-test-path"},wav()),
                              ({},wav()[:44]+MARKER.encode()+b"0"*(80-len(MARKER)))]:
            # The second technical fixture preserves the exact PCM container
            # length but contains the harmless marker bytes as a sentinel.
            with patch.dict(os.environ,environ,clear=True), \
                    patch.object(api.ssl,"create_default_context",side_effect=AssertionError("unexpected context")):
                with self.assertRaises(api.AdapterError):
                    api.dictate_once(data,MODEL,MARKER)


    def _review_only_pair(self,kind="identifier",before=A,after=R,**changes):
        # Constructed local pair only: never relabel an actual clip receipt.
        intent,fixture=make_input(kind,before,after)
        record={"schema":"cue-lab-review-only-dictate-pair/1",
                "declared_wav_sha256":intent["expected_wav_sha256"],
                "model":"dictate-v1-2026-11-11","language_code":"en-IN",
                "transcript":fixture["transcript"],"text":fixture["text"],"degraded":None}
        record.update(changes)
        return intent,record

    def _assert_review_only(self,intent,record):
        first,second=line(intent),line(record)
        p=run_review(first+second)
        self.assertEqual(p.stderr,b"")
        result=json.loads(p.stdout)
        self.assertEqual(set(result),{"schema","kind","intent_sha256","pair_sha256","core_sha256",
            "declared_wav_sha256","declared_wav_digest_match","model","degraded","review_status",
            "raw_comparison","finished_comparison","transition","flags"})
        self.assertEqual(result["schema"],"cue-lab-written-dictate-review-only/1")
        self.assertEqual(result["model"],"dictate-v1-2026-11-11")
        self.assertEqual(result["intent_sha256"],hashlib.sha256(first).hexdigest())
        self.assertEqual(result["pair_sha256"],hashlib.sha256(second).hexdigest())
        self.assertEqual(result["declared_wav_sha256"],intent["expected_wav_sha256"])
        self.assertIs(result["declared_wav_digest_match"],True)
        self.assertEqual(result["core_sha256"],old.CORE_SHA256)
        # Compare actual independently invoked original Core traces, not
        # only a label or local report synthesized from the new comparator.
        before,after=direct(intent["kind"],intent,record["transcript"],record["text"])
        self.assertEqual(result["raw_comparison"],before)
        if record["degraded"] is not None:
            self.assertEqual((p.returncode,result["review_status"]),(11,"HOLD_DEGRADED"))
            self.assertIsNone(result["finished_comparison"])
            self.assertIsNone(result["transition"])
            self.assertIsNone(result["flags"])
        else:
            self.assertEqual(result["finished_comparison"],after)
            a,b=before["state"],after["state"]
            self.assertEqual(result["transition"],{"baseline":a,"proposed":b})
            self.assertEqual(result["flags"],{"lost_accept":a==A and b!=A,
                "newly_rejected":a!=R and b==R,"newly_unresolved":a!=U and b==U})
            expect={(A,A):(0,"BOTH_WRITTEN_CHECKS_ACCEPTED"),
                    (R,A):(11,"REVIEW_ACCEPTED_FINISH_UNVERIFIED_RAW"),
                    (U,A):(11,"REVIEW_ACCEPTED_FINISH_UNVERIFIED_RAW")}
            expected=expect[(a,b)] if b==A else {R:(10,"BLOCK_PROPOSED_REJECT"),U:(11,"REVIEW_PROPOSED_ABSTAIN")}[b]
            self.assertEqual((p.returncode,result["review_status"]),expected)
        return result

    def test_exact_review_only_snapshot_all_transitions_distinct_schema(self):
        for kind,before,after in itertools.product(STATES,(A,R,U),(A,R,U)):
            intent,record=self._review_only_pair(kind,before,after)
            result=self._assert_review_only(intent,record)
            self.assertEqual(result["transition"],{"baseline":before,"proposed":after})
            # Same stipulated invented strings under a valid local mock
            # receipt produce the same review traces and decision, but NOT
            # the same provenance metadata or report schema.
            old_intent,old_receipt=make_input(kind,before,after)
            local=self.assert_review(old_intent,old_receipt)
            for k in ("raw_comparison","finished_comparison","transition","flags","review_status"):
                self.assertEqual(result[k],local[k])
            self.assertNotEqual(result["schema"],local["schema"])
            self.assertNotIn("receipt_sha256",result)
            self.assertNotIn("local_wav_digest_match",result)

    def test_review_only_degradation_always_raw_hold(self):
        for index,reason in enumerate(api.DEGRADED):
            state=(A,R,U)[index%3]
            intent,record=self._review_only_pair("identifier",state,state,degraded=reason)
            self._assert_review_only(intent,record)
            with patch.object(review,"_compare",wraps=review._compare) as compare:
                raw,code=review.report(*review.parse(line(intent)+line(record)))
                self.assertEqual(code,11)
                self.assertEqual(compare.call_count,1)
                self.assertEqual(json.loads(raw)["raw_comparison"]["state"],state)

    def test_review_only_exact_model_digest_and_schema_refusals(self):
        i,r=self._review_only_pair()
        _,local=make_input()
        bad=[
            (line(i)+line({**local,"model":"dictate-v1-2026-11-11"}),"invalid_dictate_pair"),
            (line(i)+line({**r,"model":MODEL}),"invalid_review_only_model"),
            (line(i)+line({**r,"model":api.MODELS[1]}),"invalid_review_only_model"),
            (line(i)+line({**r,"model":"dictate-v1"}),"invalid_review_only_model"),
            (line(i)+line({**r,"model":"dictate-v1-2026-11-12"}),"invalid_review_only_model"),
            (line(i)+line({**r,"schema":"unknown"}),"invalid_dictate_receipt"),
            (line(i)+line({**r,"schema":api.RECEIPT_SCHEMA}),"invalid_dictate_receipt"),
            (line(i)+line({**r,"wav_sha256":SHA}),"invalid_dictate_receipt"),
            (line(i)+line({**r,"declared_wav_sha256":"b"*64}),"wav_digest_mismatch"),
            (line(i)+line({**r,"declared_wav_sha256":"A"*64}),"invalid_declared_wav_sha256"),
            (line(i)+line({**r,"text":None}),"invalid_dictate_pair"),
            (line(i)+line({**r,"text":"\ud800"}),"non_scalar_unicode"),
            (line(i)+line({**r,"degraded":"llm_error"}),"invalid_dictate_pair"),
            (line(i)+line({**r,"degraded":"other"}),"invalid_dictate_pair"),
            (line(i)+line({**r,"language_code":"hi-IN"}),"invalid_dictate_pair"),
            (line(i)+line(r).replace(b'"text":',b'"t\\u0065xt":"DUP","text":'),"duplicate_key"),
        ]
        for data,code in bad:
            with patch.object(review,"_compare",side_effect=AssertionError("unexpected Core")):
                with self.assertRaisesRegex(old.Refusal,"^"+code+"$"):
                    review.parse(data)
            p=run_review(data)
            self.assertEqual((p.returncode,p.stdout,p.stderr),(2,b"",code.encode()+b"\n"))

    def test_review_only_snapshot_cannot_enter_pinned_clip_client(self):
        observed="dictate-v1-2026-11-11"
        self.assertEqual(api.MODELS,("dictate-v1-2026-11-04","dictate-v1-2026-11-05"))
        with self.assertRaises(api.AdapterError):
            api.validate_model(observed)
        with self.assertRaises(api.AdapterError):
            api.parse_response(line(response_obj(model=observed)),observed)
        with self.assertRaises(api.AdapterError):
            api.parse_response(line(response_obj(model=observed)),MODEL)
        args=["invented.wav","--model",observed,"--expected-wav-sha256",SHA]
        for extra in ([],["--send"]):
            o,e=io.StringIO(),io.StringIO()
            with patch.object(api,"read_owned_wav",side_effect=AssertionError("file read before model validation")), \
                 patch.object(api.ssl,"create_default_context",side_effect=AssertionError("TLS context entered")):
                code=api.main(args+extra,key_reader=lambda _:self.fail("credential accessed"),connection_factory=lambda *_a,**_k:self.fail("connection entered"),out=o,err=e)
            self.assertEqual((code,o.getvalue()),(2,""))
            self.assertIn("supported dated public Dictate snapshot",e.getvalue())
            p=subprocess.run([sys.executable,"-B",str(CLIENT),*args,*extra],env={},capture_output=True,timeout=10)
            self.assertEqual((p.returncode,p.stdout),(2,b""))
            self.assertIn(b"supported dated public Dictate snapshot",p.stderr)


    def test_serialized_receipt_ascii_escape_marker_is_withheld(self):
        # Invented local printable-ASCII markers, not real provider key syntax.
        # Neither the original UTF-8 bytes nor decoded fields contain these
        # exact markers; JSON ensure_ascii would recreate them on stdout.
        for marker, text in ((r"local_\u2603", "local_☃"),
                             (r"local_\ud83d\ude00", "local_😀")):
            with self.subTest(marker_kind=len(marker)), tempfile.TemporaryDirectory() as d:
                p = Path(d) / "invented.wav"
                p.write_bytes(wav())
                body = json.dumps(response_obj(transcript=text), ensure_ascii=False).encode("utf-8")
                self.assertNotIn(marker.encode("ascii"), body)
                self.assertNotIn(marker, text)
                intended = json.dumps({"schema": api.RECEIPT_SCHEMA,
                    "wav_sha256": hashlib.sha256(wav()).hexdigest(),
                    **{k: json.loads(body)[k] for k in ("model", "language_code", "transcript", "text", "degraded")}},
                    ensure_ascii=True)
                self.assertIn(marker, intended)
                t = FakeTransport(body)
                def key(name):
                    self.assertEqual(name, api.KEY_ENV)
                    t.key_reads += 1
                    return marker
                t.key = key
                code, out, err = self.call_client(p, t)
                self.assertEqual((code, out, err), (2, "", "The service returned unexpected sensitive text; output withheld.\n"))
                self.assertEqual((t.key_reads, len(t.connections), len(t.requests), t.closes), (1, 1, 1, 1))
                self.assertNotIn(marker, out + err)

    def test_serialized_guard_preserves_normal_projection_and_decoded_refusal(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "invented.wav"
            p.write_bytes(wav())
            for response in (response_obj(transcript="local ☃"),
                             response_obj(transcript="local 😀", ignored=MARKER)):
                t = FakeTransport(json.dumps(response, ensure_ascii=False).encode("utf-8"))
                code, out, err = self.call_client(p, t)
                expected = json.dumps({"schema": api.RECEIPT_SCHEMA,
                    "wav_sha256": hashlib.sha256(wav()).hexdigest(),
                    **{k: response[k] for k in ("model", "language_code", "transcript", "text", "degraded")}},
                    ensure_ascii=True) + "\n"
                self.assertEqual((code, out, err), (0, expected, ""))
                self.assertEqual((t.key_reads, len(t.connections), len(t.requests), t.closes), (1, 1, 1, 1))
                self.assertNotIn(MARKER, out + err)
            response = line(response_obj(text=MARKER)).replace(MARKER.encode("ascii"), rb"local-test-\u006darker-only")
            self.assertNotIn(MARKER.encode("ascii"), response)
            self.assertEqual(json.loads(response)["text"], MARKER)
            t = FakeTransport(response)
            code, out, err = self.call_client(p, t)
            self.assertEqual((code, out, err), (2, "", "The service returned unexpected sensitive text; output withheld.\n"))
            self.assertEqual((t.key_reads, len(t.connections), len(t.requests), t.closes), (1, 1, 1, 1))
            self.assertNotIn(MARKER, out + err)


if __name__ == "__main__":
    unittest.main()
