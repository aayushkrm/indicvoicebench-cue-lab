"""Offline document-source reviewer regression; only constructed provider-like JSON."""
import contextlib
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import review_extract as tool

SCRIPT=Path(__file__).with_name("review_extract.py").resolve()
ROOT=SCRIPT.parent.parent
MOCK_PATH=SCRIPT.parent/"fixture/constructed-mock-extract.json"
VALUES={"pickup_code":"0017","collection_date":"2027-01-08","collection_time":"21:46","service_fee":"INR 42.01","backup_code":None}


def raw(obj):
    return json.dumps(obj,ensure_ascii=True,separators=(",",":"))


def mock():
    return json.loads(MOCK_PATH.read_text())


def envelope(result=None,*,visible=False,threshold="0.90",inner=None,**change):
    obj={"schema":"cue-lab-docai-visible-fields-input/1" if visible else "cue-lab-docai-extract-source-input/1",
         "declared_document_sha256":tool.PDF_SHA,"declared_schema_sha256":tool.SCHEMA_SHA}
    key="visible_fields_json_utf8" if visible else "extract_json_utf8"
    obj[key]=inner if inner is not None else raw(result)
    if not visible:obj.update(declared_regions_sha256=tool.REGIONS_SHA,minimum_confidence=threshold)
    obj.update(change)
    return raw(obj).encode()


def run(data,args=()):
    return subprocess.run([sys.executable,"-I","-S","-B",str(SCRIPT),*args],input=data,
                          capture_output=True,timeout=20,check=False)


class SourceReview(unittest.TestCase):
    def checked(self,data,code,status):
        p=run(data);self.assertEqual((p.returncode,p.stderr),(code,b""))
        report=json.loads(p.stdout);self.assertEqual(report["review_status"],status)
        self.assertEqual([x["field"] for x in report["rows"]],list(VALUES))
        self.assertNotIn(b"constructed-doc",p.stdout);self.assertNotIn(b"constructed-mock-job",p.stdout)
        return report,{x["field"]:x for x in report["rows"]}

    def test_exact_frozen_fixture_and_complete_mock_actual_cli(self):
        for name,digest in ((tool.FILENAME,tool.PDF_SHA),("schema.json",tool.SCHEMA_SHA),("expected-regions.json",tool.REGIONS_SHA)):
            self.assertEqual(hashlib.sha256((SCRIPT.parent/"fixture"/name).read_bytes()).hexdigest(),digest)
        data=MOCK_PATH.read_text();report,rows=self.checked(envelope(inner=data),0,"ALL_WRITTEN_SOURCE_CHECKS_ACCEPTED")
        self.assertEqual(report["schema"],"cue-lab-docai-extract-source-review/1")
        self.assertTrue(report["declared_fixture_digests_match"])
        self.assertEqual(report["extract_json_sha256"],hashlib.sha256(data.encode()).hexdigest())
        self.assertEqual(report["minimum_confidence_policy"],"0.90")
        for field in VALUES:
            self.assertEqual((rows[field]["decision"],rows[field]["literal_match"]),("ACCEPT",True))
        self.assertEqual(rows["pickup_code"]["comparison"]["observed"],"0017")
        self.assertEqual(rows["collection_date"]["comparison"]["candidate"]["ymd"],[2027,1,8])
        self.assertEqual(rows["collection_time"]["comparison"]["observed"],"21:46")
        self.assertEqual(rows["service_fee"]["comparison"]["candidate"]["minor_units"],4201)
        self.assertEqual(rows["backup_code"]["source_check"],"declared_null_no_sources")
        self.assertIsNone(rows["backup_code"]["comparison"])

    def test_actual_original_trace_parity_typed_fields(self):
        report,rows=self.checked(envelope(mock()),0,"ALL_WRITTEN_SOURCE_CHECKS_ACCEPTED")
        sys.path.insert(0,str(ROOT/"public-transcription"))
        try:
            import review_transcript as original
            self.assertEqual(rows["pickup_code"]["comparison"],original._compare("identifier","The pickup code is 0017.","The pickup code is 0017.","0017"))
            self.assertEqual(rows["collection_time"]["comparison"],original._compare("clock","Collection starts at 21:46.","Collection starts at 21:46.","21:46"))
        finally:sys.path.pop(0)
        sys.path.insert(0,str(ROOT/"field-batch"))
        try:
            import typed_batch_v2 as original_batch
            result=original_batch.compare_batch_v2({"schema":"cue-lab-typed-batch-input/2","rows":[
                {"id":"collection_date","route":"civil_date","reference":"Workshop enrollment date [YMD]: 2027-01-08.","candidate":"Workshop enrollment date [YMD]: 2027-01-08.","stipulated_date":[2027,1,8]},
                {"id":"service_fee","route":"inr_numeric","reference":"The booking fee is INR 42.01.","candidate":"The booking fee is INR 42.01."}]})
            for row in result["rows"]:self.assertEqual(rows[row["id"]]["comparison"],row["comparison"])
        finally:sys.path.pop(0)

    def test_high_confidence_correct_location_wrong_written_fields_reject(self):
        for field,value in (("pickup_code","17"),("collection_date","2027-01-09"),("collection_time","21:47"),("service_fee","INR 42.02")):
            obj=mock();obj["result"][field]=value
            # Metadata normalized_value MUST NOT replace the raw result.
            if field=="collection_date":obj["annotations"][field]["normalized_value"]="2027-01-08"
            _,rows=self.checked(envelope(obj),10,"BLOCK_DOCUMENT_FIELD_REJECT")
            self.assertEqual(rows[field]["decision"],"REJECT");self.assertFalse(rows[field]["literal_match"])
            self.assertIsNotNone(rows[field]["comparison"])
        # A decisive literal mismatch must remain blocked even when a
        # different required field lacks eligible source evidence.
        _,happy=self.checked(envelope(mock()),0,"ALL_WRITTEN_SOURCE_CHECKS_ACCEPTED")
        obj=mock();obj["result"]["pickup_code"]="17";obj["annotations"]["collection_date"]["sources"]=[]
        _,rows=self.checked(envelope(obj),10,"BLOCK_DOCUMENT_FIELD_REJECT")
        self.assertEqual([(x["decision"],x["reason"]) for x in rows.values()],[
            ("REJECT","typed_written_check"),("ABSTAIN","single_source_unverified"),
            ("ACCEPT","typed_written_check"),("ACCEPT","typed_written_check"),
            ("ACCEPT","expected_null_value")])
        self.assertEqual(rows["pickup_code"],{
            "field":"pickup_code","decision":"REJECT","reason":"typed_written_check","literal_match":False,
            "source_check":"declared_bbox_within_region_and_covers_center",
            "comparison":{"state":"reject","reason":"different-value","observed":"17",
                          "detail":"A code is a literal sequence, not a numeric quantity."}})
        self.assertEqual(rows["collection_date"],{
            "field":"collection_date","decision":"ABSTAIN","reason":"single_source_unverified",
            "literal_match":True,"source_check":"unverified","comparison":None})
        for field in ("collection_time","service_fee","backup_code"):
            self.assertEqual(rows[field],happy[field])
        obj=mock();obj["result"]["backup_code"]="0017";obj["annotations"]["backup_code"]=obj["annotations"]["pickup_code"]
        _,rows=self.checked(envelope(obj),10,"BLOCK_DOCUMENT_FIELD_REJECT")
        self.assertEqual((rows["backup_code"]["decision"],rows["backup_code"]["reason"]),("REJECT","unexpected_backup_code"))

    def test_exact_value_wrong_source_or_low_confidence_holds_before_comparison(self):
        cases=[
            ("different-region",lambda o:o["annotations"]["pickup_code"]["sources"][0].update(bbox_norm=o["annotations"]["collection_date"]["sources"][0]["bbox_norm"]),"source_bbox_outside_region"),
            ("partial-overlap",lambda o:o["annotations"]["pickup_code"]["sources"][0].update(bbox_norm=[.44,.30,.51,.32]),"source_bbox_outside_region"),
            ("padding-only",lambda o:o["annotations"]["pickup_code"]["sources"][0].update(bbox_norm=[.451,.286,.455,.289]),"source_bbox_misses_value_center"),
            ("boolean-box",lambda o:o["annotations"]["pickup_code"]["sources"][0].update(bbox_norm=[False,.3,.51,.32]),"source_bbox_unverified"),
            ("degenerate",lambda o:o["annotations"]["pickup_code"]["sources"][0].update(bbox_norm=[.5,.3,.5,.32]),"source_bbox_unverified"),
            ("other-page",lambda o:o["annotations"]["pickup_code"]["sources"][0].update(page_num=2),"source_identity_unverified"),
            ("boolean-source-page",lambda o:o["annotations"]["pickup_code"]["sources"][0].update(page_num=True),"source_identity_unverified"),
            ("wrong-id",lambda o:o["annotations"]["pickup_code"]["sources"][0].update(document_id="other"),"source_identity_unverified"),
            ("wrong-filename",lambda o:o["annotations"]["pickup_code"]["sources"][0].update(filename="/private/other.pdf"),"source_identity_unverified"),
            ("multiple",lambda o:o["annotations"]["pickup_code"]["sources"].append(o["annotations"]["pickup_code"]["sources"][0]),"single_source_unverified"),
            ("no-source",lambda o:o["annotations"]["pickup_code"].update(sources=[]),"single_source_unverified"),
            ("region-only",lambda o:o["annotations"]["pickup_code"]["sources"][0].update(region_norm=o["annotations"]["pickup_code"]["sources"][0].pop("bbox_norm")),"source_bbox_unverified"),
            ("low-confidence",lambda o:o["annotations"]["pickup_code"].update(confidence=.89),"confidence_below_policy"),
            ("zero-confidence",lambda o:o["annotations"]["pickup_code"].update(confidence=0),"confidence_below_policy"),
            ("boolean-confidence",lambda o:o["annotations"]["pickup_code"].update(confidence=True),"annotation_invalid"),
            ("null-confidence",lambda o:o["annotations"]["pickup_code"].update(confidence=None),"annotation_invalid"),
            ("string-confidence",lambda o:o["annotations"]["pickup_code"].update(confidence="0.98"),"annotation_invalid"),
            ("missing-confidence",lambda o:o["annotations"]["pickup_code"].pop("confidence"),"annotation_invalid"),
        ]
        for name,change,reason in cases:
            with self.subTest(case=name):
                obj=mock();change(obj)
                report,rows=self.checked(envelope(obj),11,"HOLD_UNRESOLVED_SOURCE_REVIEW")
                x=rows["pickup_code"];self.assertEqual((x["decision"],x["reason"],x["literal_match"],x["comparison"]),("ABSTAIN",reason,True,None))
                self.assertNotIn("/private/other.pdf",raw(report))

    def test_complete_metadata_and_exact_source_map_only(self):
        cases=[
            (lambda o:o.update(status="partially_completed"),"job_not_completed_extract"),
            (lambda o:o.update(error={"code":"FICTIONAL_FAILURE"}),"contradictory_job_error"),
            (lambda o:o["documents"][0].update(error={"code":"FICTIONAL_FAILURE"}),"contradictory_document_error"),
            (lambda o:o.update(type="digitise"),"job_not_completed_extract"),
            (lambda o:o.update(version=0),"missing_result_version"),
            (lambda o:o.pop("job_id"),"missing_result_id"),
            (lambda o:o["usage"].update(pages_failed=1),"page_usage_unverified"),
            (lambda o:o["usage"].update(pages_total=True),"page_usage_unverified"),
            (lambda o:o.update(documents=[]),"single_document_unverified"),
            (lambda o:o["documents"].append(o["documents"][0]),"single_document_unverified"),
            (lambda o:o["documents"][0].update(partial=True),"single_document_unverified"),
            (lambda o:o["documents"][0].update(warnings=["synthetic warning"]),"single_document_unverified"),
            (lambda o:o.pop("source_map"),"source_map_unverified"),
            (lambda o:o["source_map"].update(extra={"document_id":"different","filename":tool.FILENAME}),"source_map_unverified"),
            (lambda o:o.update(source_map={"constructed-doc:2":o["source_map"]["constructed-doc:1"]}),"source_map_unverified"),
            (lambda o:o["documents"][0].update(document_id="other"),"optional_document_metadata_conflict"),
            (lambda o:o["documents"][0].update(id="other"),"optional_document_metadata_conflict"),
            (lambda o:o["documents"][0].update(language="hi-IN"),"optional_document_metadata_conflict"),
            (lambda o:o["source_map"]["constructed-doc:1"].update(page_num=2),"optional_document_metadata_conflict"),
            (lambda o:o["source_map"]["constructed-doc:1"].update(page=True),"optional_document_metadata_conflict"),
            (lambda o:o["result"].pop("pickup_code"),"required_values_unverified"),
            (lambda o:o["result"].update(extra="unused"),"required_values_unverified"),
            (lambda o:o.pop("annotations"),"missing_annotations"),
            (lambda o:o["annotations"].pop("pickup_code"),"missing_annotations"),
        ]
        for change,reason in cases:
            obj=mock();change(obj)
            with patch.object(tool,"_module",side_effect=AssertionError("comparison before global metadata passed")):
                report,code=tool.evaluate(envelope(obj));self.assertEqual(code,11)
            self.assertTrue(all(x["decision"]=="ABSTAIN" and x["reason"]==reason and x["comparison"] is None for x in report["rows"]))
            self.checked(envelope(obj),11,"HOLD_UNRESOLVED_SOURCE_REVIEW")
        # An extra annotation key is also globally ineligible. Check the
        # actual CLI hold before separately asserting no comparator access.
        obj=mock();obj["annotations"]["extra_field"]={"confidence":0,"sources":[]}
        _,rows=self.checked(envelope(obj),11,"HOLD_UNRESOLVED_SOURCE_REVIEW")
        self.assertTrue(all(x["decision"]=="ABSTAIN" and x["reason"]=="missing_annotations"
                            and x["comparison"] is None for x in rows.values()))
        with patch.object(tool,"_module",side_effect=AssertionError("comparison before global metadata passed")):
            report,code=tool.evaluate(envelope(obj));self.assertEqual(code,11)
        self.assertEqual(report["rows"],list(rows.values()))
        # Prose also describes a bare document-id key; only exact bare id is
        # accepted as a separate narrow variant, no prefix/guess.
        obj=mock();obj["source_map"]={"constructed-doc":obj["source_map"]["constructed-doc:1"]}
        self.checked(envelope(obj),0,"ALL_WRITTEN_SOURCE_CHECKS_ACCEPTED")
        obj["documents"][0].update(document_id="constructed-doc",id="constructed-doc")
        obj["source_map"]["constructed-doc"].update(page_num=1,page=1)
        self.checked(envelope(obj),0,"ALL_WRITTEN_SOURCE_CHECKS_ACCEPTED")
        obj["documents"][0].pop("language")
        self.checked(envelope(obj),0,"ALL_WRITTEN_SOURCE_CHECKS_ACCEPTED")
        obj["error"]=None;obj["documents"][0]["error"]=None
        self.checked(envelope(obj),0,"ALL_WRITTEN_SOURCE_CHECKS_ACCEPTED")

    def test_required_null_and_absent_control_without_coercion(self):
        cases=[
            ("pickup_code",None,0,[],"missing_value"),
            ("pickup_code",None,.97,[],"inconsistent_null_annotation"),
            ("pickup_code",None,0,mock()["annotations"]["pickup_code"]["sources"],"inconsistent_null_annotation"),
            ("pickup_code",17,.97,mock()["annotations"]["pickup_code"]["sources"],"unsupported_literal_shape"),
            ("pickup_code","R-712",.97,mock()["annotations"]["pickup_code"]["sources"],"unsupported_literal_shape"),
            ("backup_code",None,.97,[],"inconsistent_null_annotation"),
            ("backup_code",None,0,mock()["annotations"]["pickup_code"]["sources"],"inconsistent_null_annotation"),
            ("backup_code","0017",0,[],"confidence_below_policy"),
            ("backup_code","not-a-code",.97,mock()["annotations"]["pickup_code"]["sources"],"unsupported_backup_value"),
            ("service_fee",42.01,.97,mock()["annotations"]["service_fee"]["sources"],"unsupported_literal_shape"),
        ]
        for field,value,conf,src,why in cases:
            obj=mock();obj["result"][field]=value;obj["annotations"][field]={"confidence":conf,"sources":src}
            _,rows=self.checked(envelope(obj),11,"HOLD_UNRESOLVED_SOURCE_REVIEW")
            self.assertEqual((rows[field]["decision"],rows[field]["reason"]),("ABSTAIN",why))
        # Invalid dates/clock ranges cannot be normalized into supported fields.
        for field,value in (("collection_date","2027-02-29"),("collection_time","24:00")):
            obj=mock();obj["result"][field]=value;_,rows=self.checked(envelope(obj),11,"HOLD_UNRESOLVED_SOURCE_REVIEW")
            self.assertEqual(rows[field]["decision"],"ABSTAIN")
            self.assertIsNotNone(rows[field]["comparison"])

    def test_visible_only_never_passes_source_review(self):
        result,rows=self.checked(envelope(VALUES,visible=True),11,"HOLD_MISSING_ANNOTATIONS")
        self.assertEqual(result["schema"],"cue-lab-docai-visible-fields-review/1")
        self.assertEqual(result["scope"],"caller_visible_written_checks_only")
        self.assertNotIn("minimum_confidence_policy",result);self.assertNotIn("extract_json_sha256",result)
        self.assertNotIn("declared_regions_sha256",result)
        self.assertTrue(all(x["decision"]=="ACCEPT" and x["literal_match"] and x["source_check"]=="annotations_not_supplied" for x in rows.values()))
        changed=dict(VALUES,pickup_code="17");_,rows=self.checked(envelope(changed,visible=True),11,"HOLD_MISSING_ANNOTATIONS")
        self.assertEqual(rows["pickup_code"]["decision"],"REJECT")
        missing={k:v for k,v in VALUES.items() if k!="backup_code"}
        _,rows=self.checked(envelope(missing,visible=True),11,"HOLD_MISSING_ANNOTATIONS")
        self.assertTrue(all(x["comparison"] is None for x in rows.values()))
        p=run(envelope(VALUES,visible=True,minimum_confidence="0.90"))
        self.assertEqual((p.returncode,p.stdout,p.stderr),(2,b"",b"invalid_envelope\n"))

    def test_exact_decimal_bounds_and_invalid_json_numbers(self):
        # Float rounding would turn the first into 1. Exact Decimal must not.
        data=raw(mock()).replace('"confidence":0.97','"confidence":1.00000000000000000001',1)
        _,rows=self.checked(envelope(inner=data),11,"HOLD_UNRESOLVED_SOURCE_REVIEW")
        # The first annotation in the constructed mock is collection_date,
        # so inspect that precise field instead of relying on key ordering.
        modified=json.loads(data)
        affected=[k for k,v in modified["annotations"].items() if v["confidence"]==1.0]
        self.assertEqual(len(affected),1)
        self.assertEqual(rows[affected[0]]["reason"],"annotation_invalid")
        for token in ("NaN","Infinity","-Infinity","1e-10000","1e9999"):
            text=raw(mock()).replace('"confidence":0.97','"confidence":'+token,1)
            p=run(envelope(inner=text));self.assertEqual((p.returncode,p.stdout,p.stderr),(2,b"",b"invalid_json_number\n"))
        for threshold in ("0","0.0","1.000001","0.0000001","1e-1","0.9 ",.9,True,None):
            p=run(envelope(mock(),threshold=threshold));self.assertEqual((p.returncode,p.stdout,p.stderr),(2,b"",b"invalid_confidence_policy\n"))
        self.checked(envelope(mock(),threshold="0.97"),0,"ALL_WRITTEN_SOURCE_CHECKS_ACCEPTED")
        self.checked(envelope(mock(),threshold="0.970001"),11,"HOLD_UNRESOLVED_SOURCE_REVIEW")

    def test_strict_envelope_and_inner_json_refusals(self):
        text=raw(mock()).replace('"pickup_code":"0017"','"pickup_code":"PRIVATE_SENTINEL","pickup_code":"0017"',1)
        for data,why in (
            (envelope(inner=text),"duplicate_json_key"),
            (envelope(inner='{"result":{"pickup_code":"x","pickup_\\u0063ode":"0017"}}'),"duplicate_json_key"),
            (envelope(inner='{"x":"\\ud800"}'),"invalid_json"),
            (envelope(mock(),declared_document_sha256="b"*64),"declared_digest_mismatch"),
            (envelope(mock(),declared_schema_sha256="b"*64),"declared_digest_mismatch"),
            (envelope(mock(),declared_regions_sha256="b"*64),"declared_digest_mismatch"),
            (envelope(inner=" "* (tool.MAX_INNER_BYTES+1)),"input_limit"),
            (b"\xff","invalid_json"),
            (b"x"*(tool.MAX_INPUT_BYTES+1),"input_limit"),
        ):
            p=run(data);self.assertEqual((p.returncode,p.stdout,p.stderr),(2,b"",(why+"\n").encode()))
            self.assertNotIn(b"PRIVATE_SENTINEL",p.stderr)

    def test_pinned_source_refusal_and_local_operational_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);fixture=root/"document-source-review/fixture";fixture.mkdir(parents=True)
            (fixture/tool.FILENAME).write_bytes((SCRIPT.parent/"fixture"/tool.FILENAME).read_bytes()+b"x")
            with patch.object(tool,"ROOT",root),patch.object(tool,"_module",side_effect=AssertionError("comparison before fixture")):
                with self.assertRaises(tool.Refusal) as exc:tool.evaluate(envelope(mock()))
            self.assertEqual((exc.exception.exit_code,exc.exception.reason),(3,"fixed_source_integrity"))
        p=run(b"",("--help",));self.assertEqual((p.returncode,p.stdout,p.stderr),(0,tool.USAGE,b""))
        p=run(b"",("--source","PRIVATE_SENTINEL"));self.assertEqual((p.returncode,p.stdout,p.stderr),(2,b"",b"invalid_arguments\n"))
        with patch.object(tool.os,"isatty",return_value=False),patch.object(tool.os,"read",side_effect=OSError),patch.object(tool.os,"write",return_value=0):
            self.assertEqual(tool.main([]),3)


if __name__=="__main__":
    unittest.main()
