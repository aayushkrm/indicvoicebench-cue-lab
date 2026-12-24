"""Synthetic control evaluator. Read an exact hash-bound local JSON file.
No financial, speech, provider, networking or data collection side effects.
"""
from __future__ import annotations
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys
from inr_comparator import compare
from local_io import LocalIOError, ExclusiveJSONOutput, file_path, read_regular

LABELS=("ACCEPT","REJECT","ABSTAIN")
MAX_DATASET_BYTES=1_000_000
MAX_CASES=1000
MAX_TAG_LENGTH=100


def sha(b): return hashlib.sha256(b).hexdigest()


def unique(pairs):
    result={}
    for k,v in pairs:
        if k in result: raise ValueError("duplicate JSON key")
        result[k]=v
    return result


def bad_constant(_): raise ValueError("nonfinite JSON constant")


def strict_json(b):
    return json.loads(b.decode("utf-8"),object_pairs_hook=unique,parse_constant=bad_constant)


def load_exact(path, digest):
    if type(digest) is not str or not re.fullmatch(r"[a-f0-9]{64}", digest):
        raise LocalIOError("Expected SHA-256 must contain 64 lowercase hexadecimal digits.")
    raw = read_regular(path, MAX_DATASET_BYTES)
    if sha(raw) != digest:
        raise LocalIOError("Dataset SHA-256 mismatch.")
    try:
        return strict_json(raw)
    except (ValueError, UnicodeError, RecursionError):
        raise LocalIOError("Dataset JSON is invalid.") from None


def evaluate(rows):
    if type(rows) is not list or not 0<len(rows)<=MAX_CASES:
        raise ValueError("one to 1000 control rows required")
    seen=set()
    results=[]
    matrix={l:{a:0 for a in LABELS} for l in LABELS}
    for row in rows:
        if type(row) is not dict or set(row)!={"id","family","reference","candidate","expected"}:
            raise ValueError("invalid control row fields")
        id_,family,expected=row["id"], row["family"],row["expected"]
        if (type(id_) is not str or not 0<len(id_)<=MAX_TAG_LENGTH or id_ in seen
            or type(family) is not str or not 0<len(family)<=MAX_TAG_LENGTH
            or type(expected) is not str or expected not in LABELS):
            raise ValueError("invalid control identifier/family/label")
        seen.add(id_)
        # Expected labels and family identifiers are not sent to comparator.
        trace=compare(row["reference"],row["candidate"])
        actual=trace["decision"]
        matrix[expected][actual]+=1
        results.append({"id":id_,"family":family,"expected":expected,
                        "decision":actual,"matches":actual==expected,"trace":trace})
    n=len(results)
    agreement=sum(matrix[l][l] for l in LABELS)
    decided=sum(matrix[l][a] for l in LABELS for a in ("ACCEPT","REJECT"))
    unsafe=matrix["ABSTAIN"]["ACCEPT"]+matrix["ABSTAIN"]["REJECT"]+matrix["ACCEPT"]["REJECT"]+matrix["REJECT"]["ACCEPT"]
    determinate_abstentions=matrix["ACCEPT"]["ABSTAIN"]+matrix["REJECT"]["ABSTAIN"]
    assert agreement+unsafe+determinate_abstentions==n
    return {"n":n,"label_agreement_count":agreement,"decisive_count":decided,
            "abstain_count":n-decided,"false_decisive_count":unsafe,
            "determinate_abstentions":determinate_abstentions,
            "matrix_expected_to_actual":matrix,
            "discordant_ids":[r["id"] for r in results if not r["matches"]],
            "rows":results}


class ExactParser(argparse.ArgumentParser):
    def error(self, _message):
        # argparse normally echoes untrusted arguments. Use a fixed diagnostic.
        self.exit(2, "Invalid arguments. Use --help for exact local options.\n")


def main(argv=None):
    p=ExactParser(description="Offline exact-hash synthetic INR control evaluation", allow_abbrev=False)
    # Preserve raw strings until the local file-syntax gate.
    p.add_argument("--dataset",required=True)
    p.add_argument("--expected-sha256",required=True)
    p.add_argument("--out",required=True)
    args=p.parse_args(argv)
    try:
        dataset_path=file_path(args.dataset)
        with ExclusiveJSONOutput(args.out) as output:
            dataset=load_exact(dataset_path,args.expected_sha256)
            if type(dataset) is not dict or "cases" not in dataset:
                raise ValueError("controls object must contain cases")
            result=evaluate(dataset["cases"])
            result.update(schema="ivb-inr-constructed-control-result/1",
                          dataset_sha256=args.expected_sha256,
                          comparator_sha256=sha(Path(__file__).with_name("inr_comparator.py").read_bytes()),
                          scope="Constructed policy-control label agreement only. No empirical speech, human, financial or general-language validation.")
            blob=(json.dumps(result,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)+"\n").encode()
            output.save(blob)
    except LocalIOError as e:
        print("Error: "+str(e),file=sys.stderr)
        return 2
    except (ValueError,TypeError,OSError,UnicodeError,RecursionError):
        print("Error: Invalid dataset or local evaluation failure; report was not completed.", file=sys.stderr)
        return 2
    # Console carries aggregate counts and hashes; row identifiers remain in the selected report.
    print(json.dumps({k:v for k,v in result.items() if k not in ("rows","discordant_ids")},sort_keys=True))
    print("result_sha256",sha(blob),"bytes",len(blob))
    return 0


if __name__=="__main__":raise SystemExit(main())
