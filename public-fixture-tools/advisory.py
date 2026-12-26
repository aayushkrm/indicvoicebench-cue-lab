"""Optional public Decisions API advisory on one frozen invented example.

No arbitrary text, hidden data, automated acceptance, credential read or request
unless the exact --send flag is supplied. Does not change or run the local UI.
"""
from __future__ import annotations
from decimal import Decimal
import math
import sys
from fixtures import select_fixture,LABELS
from transport import (FixtureError,require,validate_model,encode_payload,read_key,require_no_tls_keylog,
                       post_json,emit_report,ReportOutputError,report_output_failure,ExactParser,DECISION_ENDPOINT)

QUESTION_ID="field_review"
OPTIONS={
    "equivalent":"The specific typed field has a supported unambiguous value equal to the reference, with the same surrounding relation.",
    "different":"The specific typed field has a supported unambiguous value different from the reference, with the same surrounding relation.",
    "unresolved":"The field is ambiguous, invalid, or unsupported, the surrounding relation differs or is uncertain, or the comparison cannot be resolved from these written texts."
}
EXPECTED={"accept":"equivalent","reject":"different","abstain":"unresolved"}
TOP_PROBABILITY_REVIEW_THRESHOLD=0.9
SUM_TOLERANCE=0.001
RESCALED_CONFIDENCE_TOLERANCE=0.002

def build_payload(fixture,variant,model):
    validate_model(model)
    row=select_fixture(fixture,variant)
    require(variant in LABELS,"Choose a fixed authored variant.")
    # Do not send the authored expected label, fixture ID, candidate variant
    # name, local decision, or any model-output text. The task sees text only.
    return {
        "model":model,
        "state":{"field_type":row["kind"],"stipulated_reference_field":row["cue"],
                 "reference_text":row["reference"],"candidate_text":row["candidates"][variant]},
        "questions":{QUESTION_ID:{"type":"choice",
          "instructions":"Compare only the stipulated clock time or literal digit identifier in these invented written texts. Keep leading zeroes for an identifier. Do not infer missing AM/PM or general sentence/acoustic meaning. Choose one defined option.",
          "criteria":OPTIONS}}
    }

def _probability(value,*,_wire_decimals=False):
    if _wire_decimals and type(value) is Decimal:
        # JSON fractional literals must be inside the mathematical domain
        # before float rounding (e.g. negative underflow or just above one).
        valid=value.is_finite() and 0<=value<=1
    else:
        # Preserve the existing direct Python int/float contract.
        valid=type(value) in (int,float) and 0<=value<=1 and math.isfinite(value)
    require(valid,"The service returned an invalid probability or confidence.")
    return float(value)

def parse_advisory(obj,model,*,_wire_decimals=False):
    require(obj.get("model")==model,"Unexpected decision model in response.")
    answers=obj.get("answers")
    require(isinstance(answers,dict) and set(answers)=={QUESTION_ID},"Unexpected decision answer IDs.")
    a=answers[QUESTION_ID]
    require(isinstance(a,dict) and set(a)=={"type","choice","confidence","probabilities"} and a["type"]=="choice",
            "Unexpected typed decision answer.")
    require(isinstance(a["choice"],str) and a["choice"] in OPTIONS,"Unexpected decision option.")
    raw=a["probabilities"]
    require(isinstance(raw,dict) and set(raw)==set(OPTIONS),"Unexpected decision probability keys.")
    probs={k:_probability(raw[k],_wire_decimals=_wire_decimals) for k in OPTIONS}
    require(abs(sum(probs.values())-1)<=SUM_TOLERANCE,"Decision probabilities do not sum to one.")
    choice=a["choice"]
    top=probs[choice]
    require(top==max(probs.values()),"The returned choice is not a highest-probability option.")
    confidence=_probability(a["confidence"],_wire_decimals=_wire_decimals)
    expected=(top-1/len(OPTIONS))/(1-1/len(OPTIONS))
    # The public decision model reports a rescaled confidence in addition to
    # the top probability. Tolerance accommodates independently rounded data.
    require(abs(confidence-expected)<=RESCALED_CONFIDENCE_TOLERANCE,"Unexpected rescaled decision confidence.")
    usage=obj.get("usage")
    require(isinstance(usage,dict) and type(usage.get("input_tokens")) is int and
            0<=usage["input_tokens"]<=32768 and type(usage.get("output_tokens")) is int and
            usage["output_tokens"]==0,"Unexpected decision token usage.")
    return {"choice":choice,"probabilities":probs,"top_probability":top,
            "rescaled_confidence":confidence,"input_tokens":usage["input_tokens"]}

def review_result(answer,variant):
    matches=answer["choice"]==EXPECTED[variant]
    aligned=(matches and answer["choice"]!="unresolved" and
             answer["top_probability"]>=TOP_PROBABILITY_REVIEW_THRESHOLD)
    return {"authored_label_agreement":matches,
            "disposition":"aligned_advisory_only" if aligned else "review_needed",
            "threshold_on_top_probability":TOP_PROBABILITY_REVIEW_THRESHOLD,
            "never_overrides_local_result":True}

def main(argv=None,*,key_reader=None,connection_factory=None,out=None,err=None):
    out=sys.stdout if out is None else out;err=sys.stderr if err is None else err
    parser=ExactParser(description=__doc__)
    parser.add_argument("--fixture",required=True,help="Fixed catalog ID; list via fixtures.py.")
    parser.add_argument("--variant",required=True,choices=LABELS,help="Authored variant only.")
    parser.add_argument("--model",required=True,help="Explicit public decision model from the linked docs.")
    parser.add_argument("--send",action="store_true",help="Authorize one JSON request for this fixed example.")
    args=parser.parse_args(argv)
    try:
        payload=build_payload(args.fixture,args.variant,args.model)
        encode_payload(payload)
        base={"fixture":args.fixture,"authored_variant":args.variant,
              "scope":"Invented text; authored label is not a measured or re-scored result."}
        if not args.send:
            emit_report({**base,"status":"local_preview_no_request","selected_state":payload["state"],
                        "model_parameter_supplied":True,"question":QUESTION_ID},out)
            return 0
        require_no_tls_keylog()
        key=read_key(key_reader)
        obj=post_json(DECISION_ENDPOINT,payload,key,connection_factory=connection_factory)
        answer=parse_advisory(obj,args.model,_wire_decimals=True)
        emit_report({**base,"status":"advisory_response","advisory":answer,
                    "review":review_result(answer,args.variant),
                    "limits":"No calibration demonstrated on these examples; no deterministic score or audio claim."},out,key)
        return 0
    except FixtureError as e:
        print(str(e),file=err)
        return 2
    except ReportOutputError:
        return report_output_failure(err)

if __name__=="__main__":raise SystemExit(main())
