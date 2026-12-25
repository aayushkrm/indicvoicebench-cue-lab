"""Purely invented technical record-shape tests; no human labels or audio."""
from __future__ import annotations
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
import hashlib,io,json,os,sys,tempfile,unittest
import validate as v
ROOT=Path(__file__).resolve().parents[1]

def sha(b):return hashlib.sha256(b).hexdigest()
def encode(o):return (json.dumps(o,ensure_ascii=False,indent=2)+"\n").encode("utf-8")
def read_template():
    m=(ROOT/"examples/template-manifest.json").read_bytes()
    r=(ROOT/"examples/template-observations.json").read_bytes()
    return json.loads(m),json.loads(r),sha(m)
def technical_record_shape():
    # These are in-memory artificial schema fixtures only. Repeated fake
    # digests and values are invented, not evidence or listener responses.
    m={"schema":"cue-lab-listener-manifest/1","mode":"recorded","session_code":"TEST_SESSION",
       "clips":[{"clip_id":"CLIP_A","field_kind":"clock","audio_sha256":"1"*64,"duration_ms":5000},
                {"clip_id":"CLIP_B","field_kind":"identifier","audio_sha256":"2"*64,"duration_ms":4500},
                {"clip_id":"CLIP_C","field_kind":"clock","audio_sha256":"1"*64,"duration_ms":5000},
                {"clip_id":"CLIP_D","field_kind":"identifier","audio_sha256":"3"*64,"duration_ms":3000},
                {"clip_id":"CLIP_E","field_kind":"clock","audio_sha256":"4"*64,"duration_ms":5000}]}
    h=sha(encode(m))
    def row(id_,status,value=None,relation=None,uncertainty=None,words=None,interval=None):
        return {"clip_id":id_,"status":status,"perceived_field":value,"relation":relation,
                "uncertainty":uncertainty,"perceived_words":words,"issue_interval_ms":interval}
    r={"schema":"cue-lab-listener-observations/1","mode":"recorded","session_code":"TEST_SESSION",
       "manifest_sha256":h,"listener_code":"TEST_LISTENER","prior_exposure":"unsure","observations":[
         row("CLIP_A","reported",{"hour":11,"minute":5,"basis":"12h","daypart":"pm"},"at",words="invented shape"),
         row("CLIP_B","reported",{"digits":"0042"},"identifier"),
         row("CLIP_C","partial",{"hour":9,"minute":46,"basis":"undetermined","daypart":None},"uncertain","ambiguous_daypart"),
         row("CLIP_D","not_heard",uncertainty="unclear_audio",interval=[100,1500]),
         row("CLIP_E","skipped") ]}
    return m,r,h

class ValidateTests(unittest.TestCase):
    def check_rejected(self,m,r,h):
        with self.assertRaises(v.ValidationError):v.validate_observations(r,m,h)
    def test_bundled_template_entirely_unfilled(self):
        m,r,h=read_template()
        s=v.validate_observations(r,m,h)
        self.assertEqual(s["mode"],"template");self.assertEqual(s["clip_rows"],3)
        self.assertEqual(s["response_status_counts"],{"unfilled":3,"reported":0,"partial":0,"not_heard":0,"skipped":0})
        self.assertEqual(s["unique_declared_audio_digests"],0)
        self.assertTrue(all(c["audio_sha256"]is None and c["duration_ms"]is None for c in m["clips"]))
        self.assertIsNone(r["listener_code"]);self.assertIsNone(r["prior_exposure"])
    def test_artificial_complete_shape_and_repeated_digest(self):
        m,r,h=technical_record_shape()
        s=v.validate_observations(r,m,h)
        self.assertEqual(s["response_status_counts"],{"unfilled":0,"reported":2,"partial":1,"not_heard":1,"skipped":1})
        self.assertEqual(s["unique_declared_audio_digests"],4);self.assertEqual(s["declared_repeated_digest_rows"],1)
        self.assertEqual(r["observations"][1]["perceived_field"]["digits"],"0042") # No numeric folding
        self.assertIsNone(r["observations"][2]["perceived_field"]["daypart"])
    def test_repeated_declared_digest_different_duration_rejected(self):
        m,r,h=technical_record_shape()
        m["clips"][2]["duration_ms"]=4999
        self.check_rejected(m,r,h)
    def test_cli_blank_template_distinguished_from_complete_shape(self):
        _,_,h=read_template();out=io.StringIO();err=io.StringIO()
        rc=v.main(["--manifest",str(ROOT/"examples/template-manifest.json"),"--manifest-sha",h,
                   "--observations",str(ROOT/"examples/template-observations.json")],out=out,err=err)
        self.assertEqual(rc,0);self.assertEqual(err.getvalue(),"")
        result=json.loads(out.getvalue())
        self.assertEqual(result["status"],"unfilled_template_structure_valid")
        self.assertFalse(result["completed_record_structure"]);self.assertFalse(result["human_observations_verified"])
        self.assertEqual(result["response_status_counts"]["unfilled"],3)
    def test_no_reference_condition_identity_or_audio_path_fields(self):
        for target,entries in (("manifest",("reference","model","condition","expected_label","listener_name","audio_path")),
                               ("clip",("expected_value","voice","filename","recording_url")),
                               ("records",("listener_name","email","contact","unblinding_key")),
                               ("row",("correct","expected","reference_text","model_id"))):
            for key in entries:
                with self.subTest(target=target,key=key):
                    m,r,h=technical_record_shape()
                    node={"manifest":m,"clip":m["clips"][0],"records":r,"row":r["observations"][0]}[target]
                    node[key]="forbidden"
                    self.check_rejected(m,r,h)
    def test_duplicate_missing_reordered_or_wrong_clip_rows(self):
        for action in ("duplicate-manifest","duplicate-row","missing","reordered","unknown","extra"):
            m,r,h=technical_record_shape()
            if action=="duplicate-manifest":m["clips"][1]["clip_id"]=m["clips"][0]["clip_id"]
            elif action=="duplicate-row":r["observations"][1]=deepcopy(r["observations"][0])
            elif action=="missing":r["observations"].pop()
            elif action=="reordered":r["observations"][0],r["observations"][1]=r["observations"][1],r["observations"][0]
            elif action=="unknown":r["observations"][0]["clip_id"]="UNKNOWN"
            else:r["observations"].append(deepcopy(r["observations"][0]))
            self.check_rejected(m,r,h)
    def test_session_mode_and_manifest_binding(self):
        for key,value in (("mode","template"),("session_code","OTHER_SESSION"),("manifest_sha256","9"*64),("listener_code","TEST_SESSION"),("listener_code","person@example.invalid"),("prior_exposure",None)):
            m,r,h=technical_record_shape();r[key]=value;self.check_rejected(m,r,h)
        m,r,h=technical_record_shape();self.check_rejected(m,r,"0"*64)
    def test_template_cannot_be_filled_or_claim_audio_metadata(self):
        for edit in ("digest","duration","listener","status","field","exposure"):
            m,r,h=read_template()
            if edit=="digest":m["clips"][0]["audio_sha256"]="a"*64
            elif edit=="duration":m["clips"][0]["duration_ms"]=4000
            elif edit=="listener":r["listener_code"]="EXAMPLE_LISTENER"
            elif edit=="status":r["observations"][0]["status"]="reported"
            elif edit=="field":r["observations"][0]["perceived_field"]={"hour":9}
            else:r["prior_exposure"]="none_known"
            self.check_rejected(m,r,h)
    def test_recorded_clip_metadata_bounds_and_no_boolean_durations(self):
        for key,value in (("audio_sha256",None),("audio_sha256","not-a-digest"),("duration_ms",True),("duration_ms",0),("duration_ms",v.MAX_DURATION_MS+1),("field_kind","other")):
            m,r,h=technical_record_shape();m["clips"][0][key]=value;self.check_rejected(m,r,h)
        m,r,h=technical_record_shape();m["clips"]=[]
        self.check_rejected(m,r,h)
        m,r,h=technical_record_shape();m["clips"]*=v.MAX_CLIPS
        self.check_rejected(m,r,h)
    def test_reported_clock_ranges_and_ambiguous_basis(self):
        for key,value in (("hour",0),("hour",13),("hour",True),("minute",60),("minute",None),("basis","undetermined"),("daypart",None),("daypart","guess")):
            m,r,h=technical_record_shape();r["observations"][0]["perceived_field"][key]=value;self.check_rejected(m,r,h)
        # An actual heard conflicting daypart is preserved, not converted
        # or judged by this structural validator.
        m,r,h=technical_record_shape()
        r["observations"][0]["perceived_field"]={"hour":21,"minute":7,"basis":"24h","daypart":"morning"}
        v.validate_observations(r,m,h)
        self.assertEqual(r["observations"][0]["perceived_field"]["daypart"],"morning")
    def test_literal_code_not_number_or_punctuation(self):
        for value in (42,"00.42","０４２","",None,"1"*33):
            m,r,h=technical_record_shape();r["observations"][1]["perceived_field"]["digits"]=value;self.check_rejected(m,r,h)
        m,r,h=technical_record_shape()
        r["observations"][1]["perceived_field"]["digits"]="0000001"
        v.validate_observations(r,m,h)
        self.assertEqual(r["observations"][1]["perceived_field"]["digits"],"0000001")
    def test_explicit_uncertainty_partial_and_skipped_not_invented(self):
        for edit in ("reported-uncertain","reported-relation-null","partial-no-reason","empty-partial","not-heard-field","skipped-words","unfilled"):
            m,r,h=technical_record_shape()
            if edit=="reported-uncertain":r["observations"][0]["uncertainty"]="unclear_audio"
            elif edit=="reported-relation-null":r["observations"][0]["relation"]=None
            elif edit=="partial-no-reason":r["observations"][2]["uncertainty"]=None
            elif edit=="empty-partial":r["observations"][2]["perceived_field"]=None
            elif edit=="not-heard-field":r["observations"][3]["perceived_field"]={"digits":"123"}
            elif edit=="skipped-words":r["observations"][4]["perceived_words"]="invented"
            else:r["observations"][4]["status"]="unfilled"
            self.check_rejected(m,r,h)
    def test_interval_bounds_against_declared_duration(self):
        for interval in ([-1,100],[100,100],[100,99],[0,3001],[True,200],[0],{"start":0,"end":100}):
            m,r,h=technical_record_shape();r["observations"][3]["issue_interval_ms"]=interval
            self.check_rejected(m,r,h)
    def test_preserve_unicode_perceived_words_and_reject_controls(self):
        m,r,h=technical_record_shape();words="नमूना क्\u200dष और e\u0301"
        r["observations"][0]["perceived_words"]=words
        v.validate_observations(r,m,h);self.assertEqual(r["observations"][0]["perceived_words"],words)
        for x in ("", " "*5,"a\nline","a\u2028line","a\u202econtrol","a\x00","\ud800","a"*241):
            m,r,h=technical_record_shape();r["observations"][0]["perceived_words"]=x
            self.check_rejected(m,r,h)
    def test_partial_words_require_content_beyond_joiners(self):
        # Joiners may be necessary inside written Indic text. On their own
        # they cannot satisfy the partial row's requirement for some detail.
        for words in ("\u200d","\u200c"," \u200c\u200d ","\u00a0\u2003\u200d"):
            with self.subTest(words=repr(words)):
                m,r,h=technical_record_shape()
                r["observations"][2].update(perceived_field=None,relation=None,perceived_words=words)
                self.check_rejected(m,r,h)
                with tempfile.TemporaryDirectory()as d:
                    mp=Path(d)/"m.json";rp=Path(d)/"r.json"
                    mp.write_bytes(encode(m));rp.write_bytes(encode(r))
                    out=io.StringIO();err=io.StringIO()
                    rc=v.main(["--manifest",str(mp),"--manifest-sha",h,"--observations",str(rp)],out=out,err=err)
                    self.assertEqual(rc,2);self.assertEqual(out.getvalue(),"")
                    self.assertEqual(err.getvalue(),"Perceived words need short, single-line text with content beyond whitespace or joiners and no unsupported controls.\n")
        for words in ("नमूना क्\u200dष","क्\u200cष","test"):
            m,r,h=technical_record_shape()
            r["observations"][2].update(perceived_field=None,relation=None,perceived_words=words)
            s=v.validate_observations(r,m,h)
            self.assertEqual(s["response_status_counts"]["partial"],1)
            self.assertEqual(r["observations"][2]["perceived_words"],words)

    def test_bound_read_regular_json_only_and_raw_path(self):
        with tempfile.TemporaryDirectory()as d:
            root=Path(d);p=root/"x.json";p.write_bytes(b"{}")
            self.assertEqual(v.read_json_bytes(p),b"{}")
            wave=root/"x.wav";wave.write_bytes(b"technical sentinel")
            invalid=[str(p)+"/",str(p)+"/.",wave]
            symlink=root/"link.json"
            try:symlink.symlink_to(p);invalid.append(symlink)
            except (OSError,NotImplementedError):pass
            if hasattr(os,"mkfifo"):
                fifo=root/"fifo.json";os.mkfifo(fifo);invalid.append(fifo)
            large=root/"big.json";large.write_bytes(b"x"*(v.MAX_JSON_BYTES+1));invalid.append(large)
            for bad in invalid:
                with patch("validate.os.open",side_effect=AssertionError("Invalid file opened")):
                    with self.assertRaises(v.ValidationError):v.read_json_bytes(bad)
    def test_replaced_file_rejected_even_if_same_bytes(self):
        with tempfile.TemporaryDirectory()as d:
            p=Path(d)/"x.json";q=Path(d)/"q.json";p.write_bytes(b"{}");q.write_bytes(b"{}")
            real=os.open
            def replaced(path,flags):os.replace(q,p);return real(path,flags)
            with patch("validate.os.open",side_effect=replaced):
                with self.assertRaises(v.ValidationError):v.read_json_bytes(p)
    def test_json_strict_duplicate_nonfinite_invalid_unicode(self):
        for b in (b'{"a":1,"a":2}',b'{"x":NaN}',b'{"x":Infinity}',b"\xff",b"{",b"x"*(v.MAX_JSON_BYTES+1)):
            with self.assertRaises(v.ValidationError):v.parse_json(b)
    def test_cli_manifest_hash_verified_before_observation_read(self):
        _,_,h=read_template();out=io.StringIO();err=io.StringIO()
        m=ROOT/"examples/template-manifest.json";r=ROOT/"examples/template-observations.json"
        original=v.read_json_bytes;calls=[]
        def read(path):calls.append(Path(path));return original(path)
        with patch("validate.read_json_bytes",side_effect=read):
            rc=v.main(["--manifest",str(m),"--manifest-sha","0"*64,"--observations",str(r)],out=out,err=err)
        self.assertEqual(rc,2);self.assertEqual(calls,[m]);self.assertEqual(out.getvalue(),"")
        self.assertNotIn(str(m),err.getvalue())
    def test_cli_only_structural_counts_not_raw_response(self):
        m,r,h=technical_record_shape()
        with tempfile.TemporaryDirectory()as d:
            mp=Path(d)/"m.json";rp=Path(d)/"r.json";mp.write_bytes(encode(m));rp.write_bytes(encode(r))
            out=io.StringIO();err=io.StringIO()
            rc=v.main(["--manifest",str(mp),"--manifest-sha",h,"--observations",str(rp)],out=out,err=err)
            self.assertEqual(rc,0);self.assertEqual(err.getvalue(),"")
            result=json.loads(out.getvalue())
            self.assertEqual(result["status"],"completed_record_structure_valid");self.assertTrue(result["completed_record_structure"]);self.assertFalse(result["human_observations_verified"]);self.assertEqual(result["observations_sha256"],sha(rp.read_bytes()))
            self.assertNotIn("0042",out.getvalue());self.assertNotIn("TEST_LISTENER",out.getvalue());self.assertNotIn(str(mp),out.getvalue())
            self.assertIn("not verified audio",result["scope"])

if __name__=="__main__":unittest.main()
