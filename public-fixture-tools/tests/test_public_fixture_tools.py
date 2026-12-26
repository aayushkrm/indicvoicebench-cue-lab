"""Offline structural/mocked controls only; never call a provider or play audio."""
from __future__ import annotations
import base64,contextlib,hashlib,http.client,io,json,os,stat,struct,subprocess,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import advisory as a
import fixtures as f
import synthesize as s
import transport as t
import http_body as framing
MODEL="mock-decision";TTS_MODEL="mock:fixture";VOICE="mock_voice";KEY="MOCK_ONLY_KEY_NOT_A_CREDENTIAL"
class Response:
    def __init__(self,body,status=200,ctype="application/json",length=None,transfer=None,encoding=None):
        self.body=body;self.status=status;self.reads=[];self.closed=False
        self.headers=http.client.HTTPMessage()
        for name,value in (("Content-Type",ctype),("Content-Length",length),("Transfer-Encoding",transfer),("Content-Encoding",encoding)):
            if value is not None:self.headers[name]=value
        self.fp=io.BytesIO(format(len(body),"x").encode()+b"\r\n"+body+b"\r\n0\r\n\r\n") if transfer is not None and transfer.strip().lower()=="chunked" else None
    def getheaders(self):return list(self.headers.items())
    def getheader(self,name):return self.headers.get(name)
    def read(self,n):self.reads.append(n);return self.body[:n]
    def close(self):
        self.closed=True
        if self.fp is not None:self.fp.close()
class Connection:
    def __init__(self,response,error=None,before_response=None):
        self.response=response;self.error=error;self.before_response=before_response;self.requests=[];self.closed=False
    def request(self,method,path,body,headers):
        self.requests.append((method,path,body,headers))
        if self.error:raise self.error
    def getresponse(self):
        if self.before_response:self.before_response()
        return self.response
    def close(self):self.closed=True
def decision_obj(choice="equivalent",probs=None,confidence=None):
    probs=probs if probs is not None else {"equivalent":.92,"different":.05,"unresolved":.03}
    if confidence is None:confidence=(probs[choice]-1/3)/(1-1/3)
    return {"model":MODEL,"answers":{a.QUESTION_ID:{"type":"choice","choice":choice,
            "confidence":confidence,"probabilities":probs}},"usage":{"input_tokens":100,"output_tokens":0}}
def response_json(obj,**kw):return Response(json.dumps(obj,ensure_ascii=True).encode(),**kw)
def structural_pcm(frames=10,rate=16000,channels=1,bits=16):
    # Technical RIFF bytes only (silence); no recorded/synthesized speech.
    n=frames*channels*(bits//8)
    return (b"RIFF"+struct.pack("<I",36+n)+b"WAVEfmt "+
            struct.pack("<IHHIIHH",16,1,channels,rate,rate*channels*(bits//8),channels*(bits//8),bits)
            +b"data"+struct.pack("<I",n)+bytes(n))
def synthesis_response(raw=None):
    return response_json({"audios":[base64.b64encode(raw if raw is not None else structural_pcm()).decode("ascii")],
                          "request_id":"MOCK_ONLY"})

REPORT_ERRORS={
    "decision":"Local output unavailable; no automatic retry was made.\n",
    "tts":"Local output unavailable; inspect the selected WAV directory before any retry; no automatic retry was made.\n",
}
REPORT_HASHES={
    ("tts",False):"8a058a70f3a6c51af40b5ffbb2848c11d5f4d4fec2495bb2043e481b56fd0b52",
    ("decision",False):"781a1c3a24e0b00c0a5f40c495f4a807a18bdf0d3173c804ab2845f75ad277e7",
    ("tts",True):"e1035d03ad9d460d96f79a87dd9c8e9ab360aa9e72ba55eee7b3495857764de4",
    ("decision",True):"d2b42a5db67325601dc269c181de56382a046381e98e81538f4f772ed4ea2e78",
}
REPORT_REQUEST_HASHES={
    "tts":"b368908fa4146d3c2952295ff3d38cf16bb9ffd2d15791f4884cff21e63450c7",
    "decision":"0bde8cd8a964b94a4ca47d9c0636d6109f10f0938680a3d6a0d1a65cbfc46c7f",
}
REPORT_DIR=Path(__file__).resolve().parents[1]

# Use the actual script __main__ with its normal CLI arguments and stdout;
# only the existing synthetic reader/connection are injected in this process.
MOCK_REPORT_CHILD=r"""
import hashlib,http.client,os,runpy,socket,ssl,sys
from pathlib import Path
from unittest.mock import patch
root=Path(sys.argv[1]); operation=sys.argv[2]; script=Path(sys.argv[3])
args=sys.argv[4:]; sys.path.insert(0,str(root))
import transport as t
m=runpy.run_path(str(root/'tests/test_public_fixture_tools.py'))
key=m['KEY']; factory_calls=[]; reader_calls=[]
assert 'SARVAM_API_KEY' not in os.environ and 'SSLKEYLOGFILE' not in os.environ
response=(m['synthesis_response']() if operation=='tts' else m['response_json'](m['decision_obj']()))
conn=m['Connection'](response)
read=t.read_key
def fake_reader(name):
    reader_calls.append(name)
    return key
def fixture_read(reader=None):
    assert reader is None
    return read(fake_reader)
def fake_factory(host,port,timeout,context):
    factory_calls.append((host,port,timeout,context.check_hostname,context.verify_mode))
    return conn
sys.argv=[str(script),*args]
try:
    with patch.object(t,'read_key',side_effect=fixture_read),patch.object(http.client,'HTTPSConnection',side_effect=fake_factory),patch.object(socket.socket,'connect',side_effect=AssertionError('real socket connect forbidden')),patch('socket.create_connection',side_effect=AssertionError('real socket creation forbidden')):
        runpy.run_path(str(script),run_name='__main__')
finally:
    assert reader_calls==[t.KEY_ENV] and factory_calls==[(t.HOST,443,t.SOCKET_TIMEOUT_SECONDS,True,ssl.CERT_REQUIRED)]
    assert len(conn.requests)==len(response.reads)==1 and conn.closed and response.closed
    method,path,body,headers=conn.requests[0]
    endpoint=t.SYNTHESIS_ENDPOINT if operation=='tts' else t.DECISION_ENDPOINT
    assert (method,path)==('POST',endpoint)
    assert headers['api-subscription-key']==key and key.encode() not in body
    assert int(headers['Content-Length'])==len(body)
    assert hashlib.sha256(body).hexdigest()==m['REPORT_REQUEST_HASHES'][operation]
"""

def run_report_child(command,mode):
    options=dict(stdin=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=10,
                 env={"LC_ALL":"C.UTF-8"})
    if mode=="open":
        return subprocess.run(command,stdout=subprocess.PIPE,**options)
    if mode=="absent":
        return subprocess.run(command,stdout=subprocess.PIPE,preexec_fn=lambda:os.close(1),**options)
    reader,writer=os.pipe()
    os.close(reader)
    try:
        return subprocess.run(command,stdout=writer,**options)
    finally:
        os.close(writer)

class Tests(unittest.TestCase):
    def setUp(self):
        self.patch=patch("http.client.HTTPSConnection",side_effect=AssertionError("Real network forbidden in tests"))
        self.patch.start();self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/"new.wav"
    def tearDown(self):self.tmp.cleanup();self.patch.stop()
    def advisory_args(self,*extra,variant="accept"):
        return ["--fixture","clock-a","--variant",variant,"--model",MODEL,*extra]
    def synthesis_args(self,*extra,output=None):
        return ["--fixture","clock-a","--model",TTS_MODEL,"--voice",VOICE,"--language","en-IN","--output",str(output or self.path),*extra]
    def invoke(self,main,args,response=None,error=None,key=KEY,before_response=None):
        conn=Connection(response or response_json(decision_obj()),error,before_response)
        calls=[];reads=[];out=io.StringIO();err=io.StringIO()
        def factory(host,port,timeout,context):calls.append((host,port,timeout,context));return conn
        def reader(name):reads.append(name);return key
        code=main(args,key_reader=reader,connection_factory=factory,out=out,err=err)
        return code,out.getvalue(),err.getvalue(),reads,conn,calls
    def assert_one(self,result,endpoint):
        code,out,err,reads,conn,calls=result
        self.assertEqual(reads,[t.KEY_ENV]);self.assertEqual(len(calls),1)
        self.assertEqual(calls[0][:3],(t.HOST,443,t.SOCKET_TIMEOUT_SECONDS));self.assertTrue(calls[0][3].check_hostname)
        self.assertEqual(len(conn.requests),1);method,path,body,headers=conn.requests[0]
        self.assertEqual((method,path),("POST",endpoint));self.assertEqual(headers["api-subscription-key"],KEY)
        self.assertNotIn(KEY.encode(),body);self.assertEqual(int(headers["Content-Length"]),len(body))
        self.assertTrue(conn.closed);self.assertNotIn(KEY,out+err)
        return json.loads(body)
    def assert_no_key_or_call(self,result):
        code,out,err,reads,conn,calls=result
        self.assertEqual((reads,conn.requests,calls),([],[],[]))
    def test_tls_keylog_cli_refused_before_key_or_context(self):
        log=Path(self.tmp.name)/"mock-debug-output"
        for existing in (False,True):
            if existing:log.write_bytes(b"unchanged marker")
            for main,args in ((a.main,self.advisory_args("--send")),(s.main,self.synthesis_args("--send"))):
                with self.subTest(operation=main.__module__,existing=existing),patch.dict(os.environ,{"SSLKEYLOGFILE":str(log)},clear=True),patch.object(t.ssl,"create_default_context",side_effect=AssertionError("TLS context entered")):
                    r=self.invoke(main,args)
                    self.assertEqual(r[:3],(2,"","Unset SSLKEYLOGFILE before sending.\n"))
                    self.assert_no_key_or_call(r)
                    self.assertEqual(os.environ["SSLKEYLOGFILE"],str(log))
                self.assertEqual(log.exists(),existing);self.assertFalse(self.path.exists())
                if existing:self.assertEqual(log.read_bytes(),b"unchanged marker")

    def test_tls_keylog_direct_refused_before_context(self):
        log=Path(self.tmp.name)/"mock-debug-output"
        for endpoint in (t.DECISION_ENDPOINT,t.SYNTHESIS_ENDPOINT):
            with self.subTest(endpoint=endpoint),patch.dict(os.environ,{"SSLKEYLOGFILE":str(log)},clear=True),patch.object(t.ssl,"create_default_context",side_effect=AssertionError("TLS context entered")):
                with self.assertRaises(t.FixtureError)as err:
                    t.post_json(endpoint,{"model":MODEL},KEY,connection_factory=lambda **kw:self.fail("Factory entered"))
                self.assertEqual(str(err.exception),"Unset SSLKEYLOGFILE before sending.")
                self.assertEqual(os.environ["SSLKEYLOGFILE"],str(log))
            self.assertFalse(log.exists())

    def test_tls_keylog_dry_previews_with_nonempty_setting(self):
        log=Path(self.tmp.name)/"mock-debug-output"
        for main,args in ((a.main,self.advisory_args()),(s.main,self.synthesis_args())):
            with self.subTest(operation=main.__module__),patch.dict(os.environ,{"SSLKEYLOGFILE":str(log)},clear=True),patch.object(t.ssl,"create_default_context",side_effect=AssertionError("TLS context entered")):
                r=self.invoke(main,args)
                self.assertEqual(r[0],0);self.assertEqual(r[2],"");self.assert_no_key_or_call(r)
                self.assertEqual(json.loads(r[1])["status"],"local_preview_no_request")
                self.assertEqual(os.environ["SSLKEYLOGFILE"],str(log))
            self.assertFalse(log.exists());self.assertFalse(self.path.exists())

    def test_tls_keylog_unset_or_empty_keeps_verified_mock_transport(self):
        for env in ({},{"SSLKEYLOGFILE":""}):
            for main,args,endpoint,response in ((a.main,self.advisory_args("--send"),t.DECISION_ENDPOINT,response_json(decision_obj())),
                                                (s.main,self.synthesis_args("--send"),t.SYNTHESIS_ENDPOINT,synthesis_response())):
                with self.subTest(operation=main.__module__,env=env),patch.dict(os.environ,env,clear=True):
                    r=self.invoke(main,args,response=response)
                    self.assertEqual(r[0],0);self.assertEqual(r[2],"");self.assert_one(r,endpoint)
                    ctx=r[5][0][3];self.assertTrue(ctx.check_hostname);self.assertEqual(ctx.verify_mode,t.ssl.CERT_REQUIRED)
                    self.assertIsNone(ctx.keylog_filename);self.assertEqual(dict(os.environ),env)
                if main is s.main:
                    self.assertEqual(self.path.read_bytes(),structural_pcm());self.path.unlink()

    def test_exact_pinned_catalog(self):
        catalog=f.get_catalog();self.assertEqual(len(catalog),6)
        self.assertEqual(hashlib.sha256(f.FIXTURE_PATH.read_bytes()).hexdigest(),f.FIXTURE_SHA256)
        for row in catalog.values():
            for variant in f.LABELS:
                wire=a.build_payload(row["id"],variant,MODEL)
                self.assertEqual(wire["state"]["reference_text"],row["reference"])
                self.assertEqual(wire["state"]["candidate_text"],row["candidates"][variant])
                self.assertEqual(set(wire["state"]),{"field_type","stipulated_reference_field","reference_text","candidate_text"})
                self.assertEqual(set(wire["questions"]),{a.QUESTION_ID})
        for bad in ("unknown","../../secret"):
            with self.assertRaises(t.FixtureError):f.select_fixture(bad)
    def test_changed_local_fixture_refused_before_key(self):
        fake=Path(self.tmp.name)/"catalog.json";fake.write_bytes(f.FIXTURE_PATH.read_bytes()+b" ")
        with patch.object(f,"FIXTURE_PATH",fake):
            for main,args in ((a.main,self.advisory_args("--send")),(s.main,self.synthesis_args("--send"))):
                r=self.invoke(main,args);self.assertEqual(r[0],2);self.assert_no_key_or_call(r)
    def test_advisory_preview_no_key_no_model_echo(self):
        args=self.advisory_args();args[-1]="UnexpectedSecretLookingModelInput"
        r=self.invoke(a.main,args);self.assertEqual(r[0],0);self.assert_no_key_or_call(r)
        obj=json.loads(r[1]);self.assertEqual(obj["status"],"local_preview_no_request");self.assertNotIn(args[-1],r[1]+r[2])
        self.assertEqual(obj["selected_state"]["candidate_text"],f.select_fixture("clock-a")["candidates"]["accept"])
    def test_synthesis_preview_no_key_or_output(self):
        r=self.invoke(s.main,self.synthesis_args());self.assertEqual(r[0],0);self.assert_no_key_or_call(r)
        self.assertFalse(self.path.exists());self.assertEqual(list(self.path.parent.iterdir()),[])
    def test_abbreviated_options_and_arbitrary_url_refused(self):
        for main,args in ((a.main,self.advisory_args()),(s.main,self.synthesis_args())):
            for bad in ("--s","--se","--sen","--send=true","--url=https://invalid.invalid","--mod","--fi"):
                with self.subTest(main=main.__module__,flag=bad),contextlib.redirect_stderr(io.StringIO()) as stderr,self.assertRaises(SystemExit)as e:
                    main(args+[bad],key_reader=lambda _:self.fail("Credential accessed"),connection_factory=lambda *a,**k:self.fail("Network entered"))
                self.assertEqual(e.exception.code,2);self.assertNotIn("invalid.invalid",stderr.getvalue());self.assertNotIn(str(self.path),stderr.getvalue())
    def test_no_model_or_voice_defaults(self):
        for main,args in ((a.main,["--fixture","clock-a","--variant","accept","--send"]),
                          (s.main,["--fixture","clock-a","--model",TTS_MODEL,"--language","en-IN","--output",str(self.path),"--send"])):
            with contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):
                main(args,key_reader=lambda _:self.fail("Credential accessed"))
    def test_invalid_model_or_fixture_before_key(self):
        for main,args in ((a.main,["--fixture","clock-a","--variant","accept","--model","bad\r\n","--send"]),
                          (a.main,["--fixture","not-a-fixture","--variant","accept","--model",MODEL,"--send"]),
                          (s.main,["--fixture","clock-a","--model","unversioned","--voice",VOICE,"--language","en-IN","--output",str(self.path),"--send"])):
            r=self.invoke(main,args);self.assertEqual(r[0],2);self.assert_no_key_or_call(r)
    def test_advisory_mock_wire_contract_and_no_label_leak(self):
        r=self.invoke(a.main,self.advisory_args("--send"));self.assertEqual(r[0],0);wire=self.assert_one(r,t.DECISION_ENDPOINT)
        self.assertEqual(set(wire),{"model","state","questions"});self.assertEqual(wire["model"],MODEL)
        self.assertEqual(wire["questions"][a.QUESTION_ID]["type"],"choice");self.assertEqual(set(wire["questions"][a.QUESTION_ID]["criteria"]),set(a.OPTIONS))
        self.assertNotIn("authored_variant",json.dumps(wire));self.assertNotIn("clock-a",json.dumps(wire));self.assertNotIn("accept",wire["state"])
        obj=json.loads(r[1]);self.assertEqual(obj["review"]["disposition"],"aligned_advisory_only")
        self.assertTrue(obj["review"]["never_overrides_local_result"]);self.assertAlmostEqual(obj["advisory"]["top_probability"],.92)
        self.assertAlmostEqual(obj["advisory"]["rescaled_confidence"],.88)
    def test_review_decision_threshold_and_disagreement(self):
        for choice,probs,v,expected in (
            ("equivalent",{"equivalent":.85,"different":.1,"unresolved":.05},"accept","review_needed"),
            ("different",{"equivalent":.03,"different":.95,"unresolved":.02},"accept","review_needed"),
            ("unresolved",{"equivalent":.02,"different":.01,"unresolved":.97},"abstain","review_needed"),
            ("different",{"equivalent":.06,"different":.91,"unresolved":.03},"reject","aligned_advisory_only")):
            answer=a.parse_advisory(decision_obj(choice,probs),MODEL)
            self.assertEqual(a.review_result(answer,v)["disposition"],expected)
    def test_malformed_decisions_rejected(self):
        def altered(fn):
            x=decision_obj();fn(x);return response_json(x)
        rows=[
            altered(lambda x:x.update({"model":"another-model"})),
            altered(lambda x:x.update({"answers":{}})),
            altered(lambda x:x["answers"].update({"extra":{}})),
            altered(lambda x:x["answers"][a.QUESTION_ID].update({"type":"score"})),
            altered(lambda x:x["answers"][a.QUESTION_ID].update({"choice":"other"})),
            altered(lambda x:x["answers"][a.QUESTION_ID].update({"choice":"different"})),
            altered(lambda x:x["answers"][a.QUESTION_ID]["probabilities"].update({"equivalent":True})),
            altered(lambda x:x["answers"][a.QUESTION_ID]["probabilities"].update({"equivalent":1.03})),
            altered(lambda x:x["answers"][a.QUESTION_ID]["probabilities"].update({"equivalent":.55})),
            altered(lambda x:x["answers"][a.QUESTION_ID]["probabilities"].update({"equivalent":float("nan")})),
            altered(lambda x:x["answers"][a.QUESTION_ID]["probabilities"].pop("different")),
            altered(lambda x:x["answers"][a.QUESTION_ID]["probabilities"].update({"other":0})),
            altered(lambda x:x["answers"][a.QUESTION_ID].update({"confidence":True})),
            altered(lambda x:x["answers"][a.QUESTION_ID].update({"confidence":.92})),
            altered(lambda x:x["usage"].update({"output_tokens":1})),
            altered(lambda x:x["usage"].update({"input_tokens":True})),
            Response(b'{"model":"x","model":"y","answers":{}}'),Response(b'{"not_json":NaN}')]
        for resp in rows:
            r=self.invoke(a.main,self.advisory_args("--send"),response=resp)
            self.assertEqual(r[0],2);self.assertEqual(r[1],"");self.assert_one(r,t.DECISION_ENDPOINT)
    def test_decision_wire_literal_domain_before_float_rounding(self):
        # Fixed authored pair, exact independently frozen old valid report hashes.
        rows=(
            ("ordinary","0.92","0.05","0.03","0.88","bc8dff199abf7a026785dee801b7757bf0d5aaeb6a4256276f557cad73814af6"),
            ("exact-threshold","0.9","0.09","0.01","0.85","87797ea3f8563cdb85ecbd29b91344273194d8b89519fad7714153ceb99b4910"),
            ("exact-endpoints-int","1","0","0","1","d43296a6c856ef41d128530d06168ec1006b4e586b8195f179a972b8448d6450"),
            ("exact-endpoints-negative-zero","1.0","-0.0","0.0","1.0","a61c1d9fc014d1f6e2b929517b48771fc168970910b419d68aecd6a9f0abf664"),
            ("exact-near-one","0.99999999999999999999999","1e-23","0","0.99999999999999999999999","274ee0450e4aa43f156ab7b49b5f20aae2f370273e84f1389391034504777405"),
            ("tiny-valid-positive","0.92","1e-400","0.08","0.88","c4f66a01d520facc6e25a6a2cf10623b865663180825ee7d8a53e2a35ab6de9e"),
            ("negative-underflow","0.92","-1e-400","0.08","0.88",None),
            ("above-one-rounded","1.00000000000000001","0","0","1",None),
            ("negative-confidence","0.3333333333333333","0.3333333333333333","0.3333333333333333","-1e-400",None),
            ("above-one-confidence","1","0","0","1.00000000000000001",None),
            ("extreme-exponent","0.92","1e9999999999999999999999999999999999","0.08","0.88",None),
            ("duplicate-escaped","0.92","0.05","0.03","0.88",None),
            ("ignored-marker","0.92","0.05","0.03","0.88","bc8dff199abf7a026785dee801b7757bf0d5aaeb6a4256276f557cad73814af6"),
        )
        marker='MOCK_ONLY_NONKEY_\\"_RESPONSE_MARKER'
        for tag,p0,p1,p2,confidence,expected in rows:
            with self.subTest(case=tag):
                probabilities='{"equivalent":'+p0+',"different":'+p1+',"unresolved":'+p2
                if tag=="duplicate-escaped":probabilities+=',"\\u0065quivalent":'+p0
                probabilities+='}'
                raw='{"model":'+json.dumps(MODEL)+',"answers":{"field_review":{"type":"choice","choice":"equivalent","confidence":'+confidence+',"probabilities":'+probabilities+'}},"usage":{"input_tokens":100,"output_tokens":0'
                if tag=="ignored-marker":raw+=',"unused":'+json.dumps(marker)
                raw+='}'
                if tag=="ignored-marker":raw+=',"request_id":'+json.dumps(marker)
                body=(raw+'}').encode("ascii");resp=Response(body,length=str(len(body)))
                key=marker if tag=="ignored-marker" else KEY
                r=self.invoke(a.main,self.advisory_args("--send"),response=resp,key=key)
                self.assertTrue(resp.closed)
                if tag!="ignored-marker":self.assert_one(r,t.DECISION_ENDPOINT)
                else:
                    self.assertEqual(len(r[5]),1);self.assertEqual(r[3],[t.KEY_ENV])
                    self.assertEqual(len(r[4].requests),1);self.assertTrue(r[4].closed)
                    method,path,request,headers=r[4].requests[0]
                    self.assertEqual((method,path),("POST",t.DECISION_ENDPOINT));self.assertEqual(headers["api-subscription-key"],marker)
                    self.assertNotIn(marker.encode(),request)
                    self.assertNotIn(marker,r[1]+r[2]);self.assertNotIn(json.dumps(marker)[1:-1],r[1]+r[2])
                if expected is not None:
                    self.assertEqual((r[0],r[2]),(0,""));self.assertEqual(hashlib.sha256(r[1].encode()).hexdigest(),expected)
                    report=json.loads(r[1]);self.assertTrue(report["review"]["never_overrides_local_result"])
                    self.assertEqual(report["review"]["disposition"],"aligned_advisory_only")
                else:
                    message=({"extreme-exponent":"Invalid JSON content.","duplicate-escaped":"Duplicate JSON fields are not accepted."}
                             .get(tag,"The service returned an invalid probability or confidence."))
                    self.assertEqual((r[0],r[1],r[2]),(2,"",message+"\n"))

    def test_decision_wire_decimal_scope_and_direct_compatibility(self):
        from decimal import Decimal, InvalidOperation, localcontext
        import math
        raw=b'{"p":-1e-400,"q":1.00000000000000001,"r":1}'
        default=t.strict_json(raw,1024);wire=t.strict_json(raw,1024,exact_decimals=True)
        self.assertIs(type(default["p"]),float);self.assertIs(type(default["q"]),float)
        self.assertEqual(default["q"],1.0);self.assertEqual(math.copysign(1,default["p"]),-1)
        self.assertEqual(wire,{"p":Decimal("-1e-400"),"q":Decimal("1.00000000000000001"),"r":1})
        self.assertIs(type(wire["r"]),int)
        for v in (0,1,0.9,-0.0):
            self.assertEqual(a._probability(v),float(v));self.assertEqual(math.copysign(1,a._probability(v)),math.copysign(1,float(v)))
        for v in (Decimal("0.9"),True,float("nan"),float("inf")):
            with self.assertRaises(t.FixtureError):a._probability(v)
        for v in (wire["p"],wire["q"],Decimal("NaN"),Decimal("Infinity")):
            with self.assertRaises(t.FixtureError):a._probability(v,_wire_decimals=True)
        self.assertEqual(a._probability(Decimal("0.9"),_wire_decimals=True),0.9)
        self.assertEqual(math.copysign(1,a._probability(Decimal("-0.0"),_wire_decimals=True)),-1)
        self.assertEqual(math.copysign(1,a._probability(Decimal("1e-400"),_wire_decimals=True)),1)
        # The default selected-file/synthesis/catalog JSON decoder is not changed.
        self.assertIs(type(t.strict_json(b'{"n":0.9}',1024)["n"]),float)
        # Unrepresentable finite literals cannot turn into ignored nonfinite
        # Decimals just because a trusted embedding process disabled a trap.
        huge=b'0e999999999999999999999999'
        ordinary=response_json(decision_obj()).body
        selected=ordinary.replace(b'"different": 0.05',b'"different": '+huge,1)
        ignored=ordinary[:-1]+b',"unused": '+huge+b'}'
        finite_ignored=ordinary[:-1]+b',"unused": 1e500}'
        self.assertNotEqual(selected,ordinary)
        with localcontext() as ctx:
            ctx.traps[InvalidOperation]=False
            self.assertEqual(t.strict_json(b'{"n":'+huge+b'}',1024)["n"],0.0)
            with self.assertRaisesRegex(t.FixtureError,"^Invalid JSON content\\.$"):
                t.strict_json(b'{"n":'+huge+b'}',1024,exact_decimals=True)
            for body in (selected,ignored):
                resp=Response(body,length=str(len(body)))
                r=self.invoke(a.main,self.advisory_args("--send"),response=resp)
                self.assertEqual((r[0],r[1],r[2]),(2,"","Invalid JSON content.\n"));self.assert_one(r,t.DECISION_ENDPOINT)
            resp=Response(finite_ignored,length=str(len(finite_ignored)))
            r=self.invoke(a.main,self.advisory_args("--send"),response=resp)
            self.assertEqual((r[0],r[2]),(0,""));self.assert_one(r,t.DECISION_ENDPOINT)
            self.assertEqual(hashlib.sha256(r[1].encode()).hexdigest(),"d2b42a5db67325601dc269c181de56382a046381e98e81538f4f772ed4ea2e78")

    def test_sanitized_status_error_no_body_or_retry(self):
        for endpoint,main,args in ((t.DECISION_ENDPOINT,a.main,self.advisory_args("--send")),(t.SYNTHESIS_ENDPOINT,s.main,self.synthesis_args("--send"))):
            for status in (301,302,307,308,400,402,403,404,422,429,500,503):
                resp=Response(KEY.encode(),status=status);r=self.invoke(main,args,response=resp)
                self.assertEqual(r[0],2);self.assertEqual(r[1],"");self.assert_one(r,endpoint)
                self.assertEqual(resp.reads,[]);self.assertFalse(self.path.exists())
    def test_connection_failure_sanitized(self):
        r=self.invoke(a.main,self.advisory_args("--send"),error=TimeoutError(KEY))
        self.assertEqual(r[0],2);self.assert_one(r,t.DECISION_ENDPOINT);self.assertEqual(r[1],"")
    def test_framing_and_size_caps(self):
        invalid=[Response(b"{}",ctype="text/html"),Response(b"{}",length="bad"),Response(b"{}",length="3"),
                 Response(b"{}",length="2",transfer="chunked"),Response(b"{}",encoding="gzip"),
                 Response(b"{}",transfer="gzip"),Response(b"x"*(t.RESPONSE_CAPS[t.DECISION_ENDPOINT]+1)),
                 Response(b"{}",length=str(t.RESPONSE_CAPS[t.DECISION_ENDPOINT]+1))]
        for resp in invalid:
            r=self.invoke(a.main,self.advisory_args("--send"),response=resp)
            self.assertEqual(r[0],2);self.assert_one(r,t.DECISION_ENDPOINT);self.assertEqual(r[1],"")
        r=self.invoke(a.main,self.advisory_args("--send"),response=response_json(decision_obj(),transfer="chunked",encoding="identity"))
        self.assertEqual(r[0],0);self.assert_one(r,t.DECISION_ENDPOINT)
    def test_key_validation_and_accidental_payload_credential(self):
        for key in (None,"bad\nheader",MODEL):
            r=self.invoke(a.main,self.advisory_args("--send"),key=key)
            self.assertEqual(r[0],2);self.assertEqual(r[3],[t.KEY_ENV]);self.assertFalse(r[5]);self.assertFalse(r[4].requests)
    def test_real_http_response_parser_framing_offline(self):
        # Exercise stdlib header/chunk normalization with an in-memory fake
        # socket, not a connection or external server.
        class MemorySocket:
            def __init__(self,data):self.data=data
            def makefile(self,*args,**kwargs):return io.BytesIO(self.data)
        body=json.dumps(decision_obj()).encode("utf-8")
        def response(headers,payload):
            raw=b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n"+headers+b"\r\n"+payload
            r=http.client.HTTPResponse(MemorySocket(raw));r.begin();return r
        chunk=format(len(body),"x").encode()+b"\r\n"+body+b"\r\n0\r\n\r\n"
        valid=response(b"Transfer-Encoding: chunked\r\n",chunk)
        r=self.invoke(a.main,self.advisory_args("--send"),response=valid)
        self.assertEqual(r[0],0);self.assert_one(r,t.DECISION_ENDPOINT)
        size=str(len(body)).encode()
        headers=[b"Content-Length: "+size+b"\r\nContent-Length: "+size+b"\r\n",
                 b"Transfer-Encoding: chunked\r\nContent-Length: "+size+b"\r\n",
                 b"Content-Length: -1\r\n",
                 b"Transfer-Encoding: gzip\r\n"]
        for h in headers:
            resp=response(h,body);r=self.invoke(a.main,self.advisory_args("--send"),response=resp)
            self.assertEqual(r[0],2);self.assertEqual(r[1],"");self.assert_one(r,t.DECISION_ENDPOINT)
        incomplete=response(b"Transfer-Encoding: chunked\r\n",b"10\r\n{}")
        r=self.invoke(a.main,self.advisory_args("--send"),response=incomplete)
        self.assertEqual(r[0],2);self.assertEqual(r[1],"");self.assert_one(r,t.DECISION_ENDPOINT)

    @staticmethod
    def raw_response(headers,payload):
        class MemorySocket:
            def makefile(self,*args,**kwargs):return io.BytesIO(b"HTTP/1.1 200 OK\r\n"+headers+b"\r\n"+payload)
        r=http.client.HTTPResponse(MemorySocket());r.begin();return r

    def test_strict_chunked_delimiters_sizes_and_completion(self):
        body=json.dumps(decision_obj()).encode();size=format(len(body),"x").encode()
        headers=b"Content-Type: application/json\r\nTransfer-Encoding: chunked\r\n"
        valid=b"5\r\n"+body[:5]+b"\r\n"+format(len(body)-5,"X").encode()+b"\r\n"+body[5:]+b"\r\n00\r\n\r\n"
        resp=self.raw_response(headers,valid);r=self.invoke(a.main,self.advisory_args("--send"),response=resp);self.assertEqual(r[0],0);self.assert_one(r,t.DECISION_ENDPOINT);self.assertTrue(resp.isclosed())
        bad=[size+b"\r\n"+body+b"XY0\r\n\r\n",size+b"\r\n"+body+b"\r\n0\r\n",
             b"+"+size+b"\r\n"+body+b"\r\n0\r\n\r\n",size+b"\n"+body+b"\r\n0\r\n\r\n",
             b"0x"+size+b"\r\n"+body+b"\r\n0\r\n\r\n",size+b";test=1\r\n"+body+b"\r\n0\r\n\r\n",
             size+b"\r\n"+body+b"\r\n0\r\nX-Mock: trailer\r\n\r\n",size+b"\r\n"+body+b"\r\n0\n\r\n"]
        for raw in bad:
            resp=self.raw_response(headers,raw);r=self.invoke(a.main,self.advisory_args("--send"),response=resp)
            self.assertEqual((r[0],r[1]),(2,""));self.assert_one(r,t.DECISION_ENDPOINT);self.assertTrue(resp.isclosed());self.assertNotIn(KEY,r[2])

    def test_raw_header_multiplicity_and_media_type_subset(self):
        body=json.dumps(decision_obj()).encode();base=b"Content-Length: "+str(len(body)).encode()+b"\r\n"
        for content in (b"application/json",b'application/json; charset="UTF-8"',b"APPLICATION/JSON; charset=utf-8"):
            resp=self.raw_response(b"Content-Type: "+content+b"\r\n"+base,body);r=self.invoke(a.main,self.advisory_args("--send"),response=resp);self.assertEqual(r[0],0);self.assertTrue(resp.isclosed())
        for typ in (b"Content-Type: application/json; charset=utf-8\r\nContent-Type: text/plain\r\n",
                    b"Content-Type: application/json\r\nContent-Type: application/json\r\n",
                    b"Content-Type: application/json; charset=utf-8, text/plain\r\n",
                    b"Content-Type: application/json; charset=latin1\r\n",
                    b"Content-Type: application/json; other=mock\r\n",
                    b"Content-Type: application/json;\r\n charset=utf-8\r\n"):
            resp=self.raw_response(typ+base,body);r=self.invoke(a.main,self.advisory_args("--send"),response=resp)
            self.assertEqual((r[0],r[1]),(2,""));self.assert_one(r,t.DECISION_ENDPOINT);self.assertTrue(resp.isclosed())
        raw=format(len(body),"x").encode()+b"\r\n"+body+b"\r\n0\r\n\r\n"
        r=self.invoke(a.main,self.advisory_args("--send"),response=self.raw_response(b"Content-Type: application/json\r\nTransfer-Encoding: chunked \t\r\n",raw));self.assertEqual(r[0],0)

    def test_observed_stdlib_header_defects_refused_before_body(self):
        body=json.dumps(decision_obj()).encode();fields=b"Content-Type: application/json\r\nContent-Length: "+str(len(body)).encode()+b"\r\n"
        valid=self.raw_response(fields,body);self.assertFalse(valid.headers.defects)
        r=self.invoke(a.main,self.advisory_args("--send"),response=valid);self.assertEqual(r[0],0);self.assert_one(r,t.DECISION_ENDPOINT);self.assertTrue(valid.isclosed())
        malformed=(fields+b"Transfer-Encoding : chunked\r\n",fields+b"not-a-header\r\nTransfer-Encoding: chunked\r\n",
                   fields+b": chunked\r\n",b" malformed\r\n"+fields)
        for header in malformed:
            try:resp=self.raw_response(header,body)
            except http.client.HTTPException:continue
            self.assertTrue(resp.headers.defects)
            with patch.object(resp,'read',side_effect=AssertionError("Unexpected body read")):
                r=self.invoke(a.main,self.advisory_args("--send"),response=resp)
            self.assertEqual((r[0],r[1]),(2,""));self.assert_one(r,t.DECISION_ENDPOINT);self.assertTrue(resp.isclosed());self.assertIn("parser defects",r[2]);self.assertNotIn(KEY,r[2])
        # The shared transport must also refuse before a structural synthesis
        # response can publish anything; re-use the existing non-speech mock.
        body=synthesis_response().body;headers=b"Content-Type: application/json\r\nContent-Length: "+str(len(body)).encode()+b"\r\nnot-a-header\r\nTransfer-Encoding: chunked\r\n"
        try:resp=self.raw_response(headers,body)
        except http.client.HTTPException:return
        self.assertTrue(resp.headers.defects)
        with patch.object(resp,'read',side_effect=AssertionError("Unexpected body read")):
            r=self.invoke(s.main,self.synthesis_args("--send"),response=resp)
        self.assertEqual((r[0],r[1]),(2,""));self.assert_one(r,t.SYNTHESIS_ENDPOINT);self.assertTrue(resp.isclosed());self.assertFalse(self.path.exists());self.assertEqual(list(self.path.parent.iterdir()),[])

    def test_missing_parser_defect_metadata_refused_before_body(self):
        resp=response_json(decision_obj());resp.headers=object()
        r=self.invoke(a.main,self.advisory_args("--send"),response=resp)
        self.assertEqual((r[0],r[1],resp.reads),(2,"",[]));self.assert_one(r,t.DECISION_ENDPOINT);self.assertIn("cannot be checked",r[2]);self.assertTrue(resp.closed)

    def test_strict_chunked_allocation_count_and_metadata_caps(self):
        headers=b"Content-Type: application/json\r\nTransfer-Encoding: chunked\r\n"
        class NoChunkAllocation(io.BytesIO):
            def read(self,*args,**kwargs):raise AssertionError("Oversized declaration attempted body allocation")
        guard=Response(b'{}',transfer="chunked")
        guard.fp=NoChunkAllocation(format(t.RESPONSE_CAPS[t.DECISION_ENDPOINT]+1,"x").encode()+b"\r\n")
        with self.assertRaises(framing.ResponseFramingError):framing.read_json_body(guard,t.RESPONSE_CAPS[t.DECISION_ENDPOINT])
        guard.close()
        exact=Response(b'{}',transfer="chunked")
        self.assertEqual(framing.read_json_body(exact,2),b'{}');exact.close()
        for raw,cfg in ((format(t.RESPONSE_CAPS[t.DECISION_ENDPOINT]+1,"x").encode()+b"\r\n",{}),
                        (b"0"*framing.MAX_CHUNK_LINE+b"\r\n",{}),
                        (b"1\r\na\r\n1\r\nb\r\n0\r\n\r\n",{"MAX_CHUNKS":1}),
                        (b"1\r\na\r\n0\r\n\r\n",{"MAX_FRAMING_BYTES":5})):
            with (patch.multiple(framing,**cfg) if cfg else contextlib.nullcontext()):
                resp=self.raw_response(headers,raw);r=self.invoke(a.main,self.advisory_args("--send"),response=resp)
                self.assertEqual((r[0],r[1]),(2,""));self.assert_one(r,t.DECISION_ENDPOINT);self.assertTrue(resp.isclosed())

    def test_malformed_synthesis_framing_never_writes(self):
        # Existing technical structural byte fixture only; no speech generation.
        body=synthesis_response().body;size=format(len(body),"x").encode()
        for headers,raw in ((b"Content-Type: application/json\r\nTransfer-Encoding: chunked\r\n",size+b"\r\n"+body+b"XY0\r\n\r\n"),
                            (b"Content-Type: application/json\r\nTransfer-Encoding: chunked\r\n",size+b"\r\n"+body+b"\r\n0\r\n"),
                            (b"Content-Type: application/json; charset=utf-8\r\nContent-Type: text/plain\r\nContent-Length: "+str(len(body)).encode()+b"\r\n",body)):
            resp=self.raw_response(headers,raw);r=self.invoke(s.main,self.synthesis_args("--send"),response=resp)
            self.assertEqual((r[0],r[1]),(2,""));self.assert_one(r,t.SYNTHESIS_ENDPOINT);self.assertFalse(self.path.exists());self.assertEqual(list(self.path.parent.iterdir()),[]);self.assertTrue(resp.isclosed())
        # A fully framed ordinary chunked response still saves the exact
        # existing technical WAV fixture once, with no generated speech.
        resp=self.raw_response(b"Content-Type: application/json\r\nTransfer-Encoding: chunked\r\n",size+b"\r\n"+body+b"\r\n0\r\n\r\n")
        r=self.invoke(s.main,self.synthesis_args("--send"),response=resp)
        self.assertEqual(r[0],0);self.assert_one(r,t.SYNTHESIS_ENDPOINT);self.assertEqual(self.path.read_bytes(),structural_pcm());self.assertTrue(resp.isclosed())

    def test_endpoint_allowlist(self):
        with self.assertRaises(t.FixtureError):
            t.post_json("https://invalid.invalid",{},KEY,connection_factory=lambda *a,**k:self.fail("Network entered"))
    def test_synthesis_mock_wire_and_exact_exclusive_output(self):
        raw=structural_pcm();r=self.invoke(s.main,self.synthesis_args("--send"),response=synthesis_response(raw))
        self.assertEqual(r[0],0);wire=self.assert_one(r,t.SYNTHESIS_ENDPOINT)
        self.assertEqual(wire,{"text":f.select_fixture("clock-a")["reference"],"model":TTS_MODEL,
                              "speaker":VOICE,"language_code":"en-IN","speech_sample_rate":16000,"output_audio_codec":"wav"})
        self.assertEqual(self.path.read_bytes(),raw);self.assertEqual(self.path.stat().st_mode&0o777,0o600)
        out=json.loads(r[1]);self.assertEqual(out["sha256"],hashlib.sha256(raw).hexdigest())
        self.assertNotIn(str(self.path),r[1]+r[2]);self.assertNotIn("MOCK_ONLY",r[1]);self.assertEqual(list(self.path.parent.iterdir()),[self.path])
    def test_existing_output_refused_before_key(self):
        self.path.write_bytes(b"EXISTING")
        r=self.invoke(s.main,self.synthesis_args("--send"),response=synthesis_response())
        self.assertEqual(r[0],2);self.assert_no_key_or_call(r);self.assertEqual(self.path.read_bytes(),b"EXISTING")
    def test_symlink_target_or_parent_refused_before_key(self):
        target=Path(self.tmp.name)/"target";target.write_bytes(b"sentinel");self.path.symlink_to(target)
        r=self.invoke(s.main,self.synthesis_args("--send"));self.assertEqual(r[0],2);self.assert_no_key_or_call(r)
        link=Path(self.tmp.name)/"dir-link";link.symlink_to(Path(self.tmp.name),target_is_directory=True)
        r=self.invoke(s.main,self.synthesis_args("--send",output=link/"other.wav"));self.assertEqual(r[0],2);self.assert_no_key_or_call(r)
        self.assertEqual(target.read_bytes(),b"sentinel")
    def test_world_writable_or_invalid_path_refused_before_key(self):
        p=Path(self.tmp.name)/"shared";p.mkdir(mode=0o777);p.chmod(0o777)
        for path in (p/"other.wav",self.path.with_suffix(".mp3"),p/"bad\nname.wav"):
            r=self.invoke(s.main,self.synthesis_args("--send",output=path));self.assertEqual(r[0],2);self.assert_no_key_or_call(r)
        p.chmod(0o700)
    def test_target_appearing_during_request_not_overwritten(self):
        r=self.invoke(s.main,self.synthesis_args("--send"),response=synthesis_response(),
                      before_response=lambda:self.path.write_bytes(b"OTHER"))
        self.assertEqual(r[0],2);self.assert_one(r,t.SYNTHESIS_ENDPOINT)
        self.assertEqual(self.path.read_bytes(),b"OTHER");self.assertEqual(list(self.path.parent.iterdir()),[self.path])
    def test_late_link_collision_no_partial_or_overwrite(self):
        real=os.link
        def collide(*args,**kwargs):
            self.path.write_bytes(b"OTHER")
            return real(*args,**kwargs)
        # Keep platform support predicate recognizing the patched operation.
        with patch("synthesize.os.link",side_effect=collide)as link,patch.object(os,"supports_dir_fd",os.supports_dir_fd|{link}),patch.object(os,"supports_follow_symlinks",os.supports_follow_symlinks|{link}):
            r=self.invoke(s.main,self.synthesis_args("--send"),response=synthesis_response())
        self.assertEqual(r[0],2);self.assert_one(r,t.SYNTHESIS_ENDPOINT);self.assertEqual(self.path.read_bytes(),b"OTHER")
        self.assertEqual(list(self.path.parent.iterdir()),[self.path])
    def test_selected_directory_replaced_during_request_refused(self):
        old=Path(self.tmp.name)/"selected";old.mkdir(mode=0o700);new=Path(self.tmp.name)/"moved";path=old/"output.wav"
        def replace():old.rename(new);old.mkdir(mode=0o700)
        r=self.invoke(s.main,self.synthesis_args("--send",output=path),response=synthesis_response(),before_response=replace)
        self.assertEqual(r[0],2);self.assert_one(r,t.SYNTHESIS_ENDPOINT)
        self.assertEqual(list(old.iterdir()),[]);self.assertEqual(list(new.iterdir()),[])
    def test_malformed_synthesis_responses_never_write(self):
        raw=structural_pcm()
        bad=[response_json({"audios":[]}),response_json({"audios":["x","y"]}),response_json({"audios":[17]}),
             response_json({"audios":["not base64!*"]}),response_json({"audios":[base64.b64encode(raw).decode()+"\n"]}),
             synthesis_response(raw[:-1]),synthesis_response(raw+b"\0"),synthesis_response(structural_pcm(rate=8000)),
             synthesis_response(structural_pcm(channels=2)),synthesis_response(structural_pcm(frames=0)),
             synthesis_response(structural_pcm(frames=s.RATE*s.MAX_SECONDS+1)),
             Response(b"x"*(t.RESPONSE_CAPS[t.SYNTHESIS_ENDPOINT]+1))]
        for resp in bad:
            r=self.invoke(s.main,self.synthesis_args("--send"),response=resp)
            self.assertEqual(r[0],2);self.assert_one(r,t.SYNTHESIS_ENDPOINT)
            self.assertFalse(self.path.exists());self.assertEqual(list(self.path.parent.iterdir()),[])
    def test_sensitive_audio_bytes_withheld(self):
        # Technical PCM structure, not speech. Key sentinel must not be saved.
        raw=structural_pcm(frames=100);raw=raw[:44]+KEY.encode()+raw[44+len(KEY):]
        r=self.invoke(s.main,self.synthesis_args("--send"),response=synthesis_response(raw))
        self.assertEqual(r[0],2);self.assert_one(r,t.SYNTHESIS_ENDPOINT)
        self.assertFalse(self.path.exists());self.assertEqual(list(self.path.parent.iterdir()),[])
    def test_output_directory_syntax_refused_before_key(self):
        for suffix in ("/","/.","//.","/.."):
            args=self.synthesis_args("--send")
            args[args.index("--output")+1]=str(self.path)+suffix
            r=self.invoke(s.main,args,response=synthesis_response())
            self.assertEqual(r[0],2);self.assert_no_key_or_call(r)
            self.assertFalse(self.path.exists());self.assertEqual(list(self.path.parent.iterdir()),[])
            self.assertNotIn(str(self.path),r[2])

    def test_unwritable_or_unsearchable_output_preflight(self):
        parent=Path(self.tmp.name)/"restricted"
        parent.mkdir(mode=0o700);out=parent/"new.wav"
        try:
            for mode in (0o500,0o600,0o400):
                parent.chmod(mode)
                for flag in ((),("--send",)):
                    r=self.invoke(s.main,self.synthesis_args(*flag,output=out),response=synthesis_response())
                    self.assertEqual(r[0],2);self.assert_no_key_or_call(r)
                parent.chmod(0o700)
                self.assertEqual(list(parent.iterdir()),[])
        finally:parent.chmod(0o700)

    def test_access_denied_for_writable_metadata_refused_before_key(self):
        # A mode-bit check alone is not enough for a local ACL/read-only access denial.
        real_dir_fd=os.supports_dir_fd
        real_effective=os.supports_effective_ids
        with patch("synthesize.os.access",return_value=False)as access,patch.object(os,"supports_dir_fd",real_dir_fd|{access}),patch.object(os,"supports_effective_ids",real_effective|{access}):
            r=self.invoke(s.main,self.synthesis_args("--send"),response=synthesis_response())
            self.assertEqual(r[0],2);self.assert_no_key_or_call(r);access.assert_called()
        self.assertFalse(self.path.exists())

    def test_output_permissions_changed_during_authorized_mock_request(self):
        parent=Path(self.tmp.name)/"selected";parent.mkdir(mode=0o700);out=parent/"new.wav"
        try:
            r=self.invoke(s.main,self.synthesis_args("--send",output=out),response=synthesis_response(),
                          before_response=lambda:parent.chmod(0o500))
            self.assertEqual(r[0],2);self.assert_one(r,t.SYNTHESIS_ENDPOINT)
        finally:parent.chmod(0o700)
        self.assertEqual(list(parent.iterdir()),[])

    def test_catalog_symlink_and_special_file_refused_before_open_or_key(self):
        copied=Path(self.tmp.name)/"public-copy.json";copied.write_bytes(f.FIXTURE_PATH.read_bytes())
        link=Path(self.tmp.name)/"catalog-link";link.symlink_to(copied)
        fifo=Path(self.tmp.name)/"catalog-fifo";os.mkfifo(fifo)
        for invalid in (link,fifo,Path(self.tmp.name)):
            with patch.object(f,"FIXTURE_PATH",invalid),patch("fixtures.os.open",side_effect=AssertionError("Special file opened")):
                with self.assertRaises(t.FixtureError):f.get_catalog()
                for main,args in ((a.main,self.advisory_args("--send")),(s.main,self.synthesis_args("--send"))):
                    r=self.invoke(main,args)
                    self.assertEqual(r[0],2);self.assert_no_key_or_call(r)
        self.assertEqual(copied.read_bytes(),f.FIXTURE_PATH.read_bytes())

    def test_catalog_file_identity_replacement_detected(self):
        raw=f.FIXTURE_PATH.read_bytes()
        selected=Path(self.tmp.name)/"catalog.json";selected.write_bytes(raw)
        replacement=Path(self.tmp.name)/"replacement.json";replacement.write_bytes(raw)
        real=os.open
        def replace_then_open(path,flags):
            os.replace(replacement,selected)
            return real(path,flags)
        with patch.object(f,"FIXTURE_PATH",selected),patch("fixtures.os.open",side_effect=replace_then_open):
            with self.assertRaisesRegex(t.FixtureError,"changed before validation"):
                f.get_catalog()
        # Replacement had exactly the public bytes, but its selected identity
        # was not the inode opened during validation.
        self.assertEqual(selected.read_bytes(),raw)

    def test_catalog_mutation_after_read_detected(self):
        raw=f.FIXTURE_PATH.read_bytes()
        selected=Path(self.tmp.name)/"catalog.json";selected.write_bytes(raw)
        before=selected.stat();real=os.fstat;calls=0
        def mutate_after_read(fd):
            nonlocal calls
            calls+=1
            if calls==2:
                selected.write_bytes(raw[:-1]+b" ")
                os.utime(selected,ns=(before.st_atime_ns,before.st_mtime_ns))
            return real(fd)
        with patch.object(f,"FIXTURE_PATH",selected),patch("fixtures.os.fstat",side_effect=mutate_after_read):
            with self.assertRaisesRegex(t.FixtureError,"changed during validation"):
                f.get_catalog()


    def _report_args(self,operation,directory,send):
        path=directory/"new.wav"
        flags=("--send",) if send else ()
        if operation=="tts":
            args=self.synthesis_args(*flags,output=path)
            # Root's earlier frozen dry control was code-b; send stays clock-a.
            if not send:args[args.index("--fixture")+1]="code-b"
            return s.main,REPORT_DIR/"synthesize.py",args,path
        variant="accept" if send else "abstain"
        return a.main,REPORT_DIR/"advisory.py",self.advisory_args(*flags,variant=variant),path

    def _report_file(self,path,operation,send):
        if operation=="tts" and send:
            self.assertEqual(list(path.parent.iterdir()),[path])
            self.assertEqual(path.read_bytes(),structural_pcm())
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),"127c8c3c3b1f98d7a6b3975d495c346b1d4ecfd0cd72f7c282a9549dc70aaae6")
            self.assertEqual(s.validate_wav(path.read_bytes()),path.read_bytes())
            self.assertEqual((stat.S_IMODE(path.stat().st_mode),path.stat().st_nlink),(0o600,1))
        else:
            self.assertEqual(list(path.parent.iterdir()),[])

    def test_actual_dry_report_cli_exact_and_fd_failures(self):
        for operation in ("tts","decision"):
            for mode in ("open","absent","broken"):
                with self.subTest(operation=operation,mode=mode):
                    directory=Path(self.tmp.name)/(operation+"-dry-"+mode)
                    directory.mkdir(mode=0o700)
                    _,script,args,path=self._report_args(operation,directory,False)
                    p=run_report_child([sys.executable,"-S","-B","-E",str(script),*args],mode)
                    if mode=="open":
                        self.assertEqual((p.returncode,p.stderr),(0,b""))
                        self.assertEqual(hashlib.sha256(p.stdout).hexdigest(),REPORT_HASHES[(operation,False)])
                    else:
                        self.assertEqual((p.returncode,p.stdout or b"",p.stderr),(3,b"",REPORT_ERRORS["decision"].encode()))
                    self._report_file(path,operation,False)

    def test_actual_mock_send_report_cli_exact_and_fd_failures(self):
        for operation in ("tts","decision"):
            for mode in ("open","absent","broken"):
                with self.subTest(operation=operation,mode=mode):
                    directory=Path(self.tmp.name)/(operation+"-send-"+mode)
                    directory.mkdir(mode=0o700)
                    _,script,args,path=self._report_args(operation,directory,True)
                    command=[sys.executable,"-I","-S","-B","-c",MOCK_REPORT_CHILD,str(REPORT_DIR),operation,str(script),*args]
                    p=run_report_child(command,mode)
                    if mode=="open":
                        self.assertEqual((p.returncode,p.stderr),(0,b""))
                        self.assertEqual(hashlib.sha256(p.stdout).hexdigest(),REPORT_HASHES[(operation,True)])
                    else:
                        self.assertEqual((p.returncode,p.stdout or b"",p.stderr),(3,b"",REPORT_ERRORS[operation].encode()))
                    self.assertNotIn(KEY.encode(),(p.stdout or b"")+p.stderr)
                    self._report_file(path,operation,True)

    def test_short_descriptor_write_after_one_mock_send(self):
        for operation in ("tts","decision"):
            with self.subTest(operation=operation):
                directory=Path(self.tmp.name)/(operation+"-short")
                directory.mkdir(mode=0o700)
                main,_,args,path=self._report_args(operation,directory,True)
                response=synthesis_response() if operation=="tts" else response_json(decision_obj())
                conn=Connection(response);reads=[];factories=[];err=io.StringIO()
                def reader(name):
                    reads.append(name);return KEY
                def factory(*args,**kwargs):
                    factories.append(1);return conn
                with patch.object(t.os,"write",side_effect=lambda fd,data:len(data)-1)as write:
                    code=main(args,key_reader=reader,connection_factory=factory,out=sys.__stdout__,err=err)
                self.assertEqual((code,err.getvalue(),reads,len(factories),len(conn.requests),len(response.reads),conn.closed,response.closed),
                                 (3,REPORT_ERRORS[operation],[t.KEY_ENV],1,1,1,True,True))
                write.assert_called_once()
                fd,data=write.call_args.args
                self.assertEqual((fd,hashlib.sha256(data).hexdigest()),(1,REPORT_HASHES[(operation,True)]))
                self.assertNotIn(KEY.encode(),data)
                self._report_file(path,operation,True)

    def test_explicit_report_stream_failures_no_retry_or_diagnostic_leak(self):
        for operation in ("tts","decision"):
            for fault in ("write","short","flush"):
                with self.subTest(operation=operation,fault=fault):
                    directory=Path(self.tmp.name)/(operation+"-stream-"+fault)
                    directory.mkdir(mode=0o700)
                    main,_,args,path=self._report_args(operation,directory,True)
                    response=synthesis_response() if operation=="tts" else response_json(decision_obj())
                    conn=Connection(response);reads=[];factories=[];err=io.StringIO()
                    class Sink(io.StringIO):
                        def write(self,text):
                            if fault=="write":raise OSError("private output marker")
                            if fault=="short":return len(text)-1
                            return super().write(text)
                        def flush(self):
                            if fault=="flush":raise OSError("private output marker")
                            return super().flush()
                    out=Sink()
                    def reader(name):
                        reads.append(name);return KEY
                    def factory(*args,**kwargs):
                        factories.append(1);return conn
                    code=main(args,key_reader=reader,connection_factory=factory,out=out,err=err)
                    self.assertEqual((code,err.getvalue(),reads,len(factories),len(conn.requests),len(response.reads),conn.closed,response.closed),
                                     (3,REPORT_ERRORS[operation],[t.KEY_ENV],1,1,1,True,True))
                    self.assertNotIn(KEY,out.getvalue()+err.getvalue())
                    self.assertNotIn("private output marker",err.getvalue())
                    self._report_file(path,operation,True)
        # A diagnostic sink may also be unavailable. Do not mask status3.
        closed=io.StringIO();closed.close()
        for operation in ("tts","decision"):
            directory=Path(self.tmp.name)/(operation+"-closed-diagnostic")
            directory.mkdir(mode=0o700)
            main,_,args,path=self._report_args(operation,directory,False)
            self.assertEqual(main(args,key_reader=lambda _:self.fail("Unexpected key read"),
                                  connection_factory=lambda *a,**k:self.fail("Unexpected connection"),
                                  out=closed,err=closed),3)
            self._report_file(path,operation,False)

    def test_report_secret_guard_still_precedes_output_and_tts_save(self):
        # Ordinary syntactically valid synthetic sentinel appears in the
        # report only, not the fixed request. Existing guard must still refuse.
        for operation,key in (("tts","saved_new_wav"),("decision","aligned_advisory_only")):
            directory=Path(self.tmp.name)/(operation+"-secret")
            directory.mkdir(mode=0o700)
            main,_,args,path=self._report_args(operation,directory,True)
            response=synthesis_response() if operation=="tts" else response_json(decision_obj())
            conn=Connection(response);out=io.StringIO();err=io.StringIO();reads=[]
            def reader(name):
                reads.append(name);return key
            code=main(args,key_reader=reader,connection_factory=lambda *a,**k:conn,out=out,err=err)
            self.assertEqual((code,out.getvalue(),reads,len(conn.requests),conn.closed,response.closed),
                             (2,"",[t.KEY_ENV],1,True,True))
            self.assertNotIn(key,err.getvalue())
            self.assertIn("sensitive",err.getvalue())
            self._report_file(path,operation,False)

if __name__=="__main__":unittest.main()
