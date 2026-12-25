"""Offline structural validation of a future blinded listener worksheet.

No audio files, network, model identities, intended values, scoring or
unblinding. The bundled template is deliberately unfilled.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import unicodedata as ud

MAX_JSON_BYTES=256*1024
MAX_CLIPS=256
MAX_DURATION_MS=120000
CODE=re.compile(r"[A-Z][A-Z0-9_-]{2,39}",re.ASCII)
SHA=re.compile(r"[0-9a-f]{64}",re.ASCII)
MODES=("template","recorded")
FIELDS=("clock","identifier")
STATUSES=("reported","partial","not_heard","skipped")
BASIS=("12h","24h","undetermined")
DAYPARTS=("am","pm","morning","afternoon","evening","night","noon","midnight")
RELATIONS=("at","before","after","by","until","identifier","other","uncertain")
UNCERTAINTY=("unclear_audio","ambiguous_value","ambiguous_relation","ambiguous_daypart",
             "language_mismatch","not_heard","other")
EXPOSURE=("none_known","yes","unsure")
class ValidationError(Exception):
    """Safe structural error; no raw observation, path or identity is printed."""
def require(ok,message):
    if not ok:raise ValidationError(message)
def obj(value,keys,message):
    require(isinstance(value,dict) and set(value)==set(keys),message)
    return value
def integer(value,low,high):
    return type(value) is int and low<=value<=high
def code(value):
    return isinstance(value,str) and bool(CODE.fullmatch(value))
def digest(value):
    return isinstance(value,str) and bool(SHA.fullmatch(value))
def _sha(b):
    return hashlib.sha256(b).hexdigest()
def _identity(st):
    return(st.st_dev,st.st_ino,st.st_mode,st.st_size,st.st_mtime_ns,st.st_ctime_ns)
def read_json_bytes(path):
    """Read only the caller's explicitly selected, bounded regular JSON file."""
    try:
        raw_path=os.fspath(path)
        require(isinstance(raw_path,str) and bool(raw_path),"Choose an explicit JSON file.")
        syntax=raw_path.replace(os.altsep,os.sep) if os.altsep else raw_path
        require(syntax.rsplit(os.sep,1)[-1] not in ("",".",".."),"Choose a JSON file, not directory-indicating path syntax.")
        p=Path(raw_path)
        require(p.suffix.lower()==".json","Only an explicitly selected JSON file is accepted.")
        chosen=os.lstat(p)
        require(stat.S_ISREG(chosen.st_mode) and chosen.st_ino!=0 and 0<chosen.st_size<=MAX_JSON_BYTES,
                "Select a bounded, nonempty regular JSON file, not a symlink or special file.")
        fingerprint=_identity(chosen)
        flags=os.O_RDONLY|getattr(os,"O_NOFOLLOW",0)|getattr(os,"O_NONBLOCK",0)|getattr(os,"O_BINARY",0)|getattr(os,"O_CLOEXEC",0)
        fd=os.open(p,flags)
        try:
            require(_identity(os.fstat(fd))==fingerprint,"Selected JSON file changed before reading.")
            with os.fdopen(fd,"rb",closefd=False)as stream:raw=stream.read(MAX_JSON_BYTES+1)
            require(len(raw)==chosen.st_size and _identity(os.fstat(fd))==fingerprint and
                    _identity(os.lstat(p))==fingerprint,"Selected JSON file changed during reading.")
        finally:os.close(fd)
        return raw
    except (OSError,TypeError,ValueError):
        raise ValidationError("Cannot safely read the selected JSON file.") from None
def _unique(pairs):
    d={}
    for k,v in pairs:
        require(k not in d,"Duplicate JSON keys are not accepted.")
        d[k]=v
    return d
def _invalid_constant(_):
    raise ValueError("Invalid JSON constant")
def parse_json(raw):
    require(isinstance(raw,bytes) and 0<len(raw)<=MAX_JSON_BYTES,"JSON input exceeds the local size limit.")
    try:return json.loads(raw.decode("utf-8","strict"),object_pairs_hook=_unique,parse_constant=_invalid_constant)
    except (ValueError,UnicodeError,RecursionError):
        raise ValidationError("Invalid JSON structure.") from None
def validate_manifest(manifest):
    m=obj(manifest,("schema","mode","session_code","clips"),"Unexpected blinded manifest fields.")
    require(m["schema"]=="cue-lab-listener-manifest/1" and m["mode"] in MODES and code(m["session_code"]),
            "Invalid blinded manifest identity or mode.")
    require(isinstance(m["clips"],list) and 0<len(m["clips"])<=MAX_CLIPS,"Invalid blinded clip count.")
    seen=set();digest_durations={}
    for c in m["clips"]:
        obj(c,("clip_id","field_kind","audio_sha256","duration_ms"),"Unexpected blinded clip fields.")
        require(code(c["clip_id"]) and c["clip_id"] not in seen and c["field_kind"] in FIELDS,
                "Invalid or duplicate blinded clip identifier or field type.")
        seen.add(c["clip_id"])
        if m["mode"]=="template":
            require(c["audio_sha256"] is None and c["duration_ms"] is None,
                    "The fictional template must not contain audio metadata.")
        else:
            require(digest(c["audio_sha256"]) and integer(c["duration_ms"],1,MAX_DURATION_MS),
                    "Recorded-session metadata needs a valid clip digest and bounded duration.")
            prior=digest_durations.setdefault(c["audio_sha256"],c["duration_ms"])
            require(prior==c["duration_ms"],"Repeated declared audio digests have inconsistent durations.")
    return m
def _words(value):
    if value is None:return True
    # Joiners are permitted within perceived text, but whitespace and
    # joiners alone do not constitute a reported detail. Preserve the text.
    return (isinstance(value,str) and 0<len(value)<=240 and
            any(not c.isspace() and c not in "\u200c\u200d" for c in value) and
            all(ud.category(c) not in {"Cc","Cs","Zl","Zp"} and
                (ud.category(c)!="Cf" or c in "\u200c\u200d") for c in value))
def _field(value,field_kind,status):
    """Validate a reported structure without converting notation or guessing."""
    if value is None:
        require(status!="reported","Reported observation requires a typed field.")
        return False
    if field_kind=="identifier":
        q=obj(value,("digits",),"Unexpected literal identifier response fields.")
        v=q["digits"]
        require(v is None or isinstance(v,str) and bool(re.fullmatch(r"[0-9]{1,32}",v,re.ASCII)),
                "The perceived identifier must retain literal ASCII digits.")
        require(status!="reported" or v is not None,"Reported identifier requires digits.")
        return v is not None
    q=obj(value,("hour","minute","basis","daypart"),"Unexpected clock response fields.")
    h,m,b,d=q["hour"],q["minute"],q["basis"],q["daypart"]
    require(b in BASIS and (d is None or d in DAYPARTS),"Invalid reported clock basis/daypart.")
    require(h is None or integer(h,1 if b=="12h" else 0,12 if b=="12h" else 23),"Invalid reported clock hour.")
    require(m is None or integer(m,0,59),"Invalid reported clock minute.")
    if status=="reported":
        require(h is not None and m is not None and b!="undetermined" and
                (b!="12h" or d is not None),"A reported clock needs hour, minute, reported basis and a reported daypart for 12-hour notation; otherwise keep it partial.")
    # Preserve any reported coarse daypart or conflicting surface, without
    # interpretation or 12/24h conversion. The validator cannot adjudicate it.
    return h is not None or m is not None or d is not None
def validate_observations(records,manifest,manifest_sha):
    m=validate_manifest(manifest)
    r=obj(records,("schema","mode","session_code","manifest_sha256","listener_code","prior_exposure","observations"),
          "Unexpected observation record fields.")
    require(r["schema"]=="cue-lab-listener-observations/1" and r["mode"]==m["mode"] and
            r["session_code"]==m["session_code"] and digest(manifest_sha) and r["manifest_sha256"]==manifest_sha,
            "Observation record does not bind to the declared blinded manifest.")
    if m["mode"]=="template":
        require(r["listener_code"] is None and r["prior_exposure"] is None,
                "The fictional template must not contain a listener code or exposure claim.")
    else:
        require(code(r["listener_code"]) and r["listener_code"]!=m["session_code"] and r["prior_exposure"] in EXPOSURE,
                "Recorded session needs an opaque listener code and explicit exposure status.")
    require(isinstance(r["observations"],list) and len(r["observations"])==len(m["clips"]),
            "Supply exactly one row per blinded clip, in the manifest order.")
    counts={"unfilled":0,**{s:0 for s in STATUSES}}
    keys=("clip_id","status","perceived_field","relation","uncertainty","perceived_words","issue_interval_ms")
    for clip,row in zip(m["clips"],r["observations"]):
        obj(row,keys,"Unexpected observation row fields.")
        require(row["clip_id"]==clip["clip_id"],"Observation rows do not match the blinded manifest order.")
        status=row["status"];value=row["perceived_field"];relation=row["relation"]
        uncertain=row["uncertainty"];words=row["perceived_words"];interval=row["issue_interval_ms"]
        if m["mode"]=="template":
            require(status=="unfilled" and all(row[k] is None for k in keys[2:]),
                    "The bundled-mode template must remain entirely unfilled.")
        else:
            require(status in STATUSES,"Recorded observation must use a final response or explicit skip.")
            require(relation is None or relation in RELATIONS,"Invalid perceived relation.")
            require(uncertain is None or uncertain in UNCERTAINTY,"Invalid uncertainty category.")
            require(_words(words),"Perceived words need short, single-line text with content beyond whitespace or joiners and no unsupported controls.")
            if interval is not None:
                require(isinstance(interval,list) and len(interval)==2 and
                        integer(interval[0],0,clip["duration_ms"]) and integer(interval[1],0,clip["duration_ms"]) and
                        interval[0]<interval[1],"Invalid reported issue interval for the clip duration.")
            if status=="skipped":
                require(all(row[k] is None for k in keys[2:]),"Skipped row must not contain perceived evidence.")
            elif status=="not_heard":
                require(value is None and relation is None and words is None and uncertain in
                        ("not_heard","unclear_audio","language_mismatch","other"),
                        "Not-heard row needs an uncertainty reason and no invented field.")
            else:
                field_present=_field(value,clip["field_kind"],status)
                if status=="reported":
                    require(relation is not None and relation!="uncertain" and uncertain is None,
                            "Reported row needs a perceived relation and no uncertainty flag.")
                else:
                    require(uncertain in UNCERTAINTY and uncertain!="not_heard" and
                            (field_present or words is not None or relation not in (None,"uncertain")),
                            "Partial row needs an uncertainty reason and some reported detail.")
        counts[status]+=1
    hashes=[c["audio_sha256"]for c in m["clips"]if c["audio_sha256"]is not None]
    return {"mode":m["mode"],"clip_rows":len(m["clips"]),"response_status_counts":counts,
            "unique_declared_audio_digests":len(set(hashes)),"declared_repeated_digest_rows":len(hashes)-len(set(hashes))}
class ExactParser(argparse.ArgumentParser):
    def __init__(self,*args,**kwargs):
        kwargs["allow_abbrev"]=False;super().__init__(*args,**kwargs)
    def error(self,message):
        self.print_usage(sys.stderr);self.exit(2,"Invalid or incomplete arguments. Use --help.\n")
def main(argv=None,*,out=None,err=None):
    out=sys.stdout if out is None else out;err=sys.stderr if err is None else err
    p=ExactParser(description=__doc__)
    p.add_argument("--manifest",required=True,help="Explicit blinded manifest JSON.")
    p.add_argument("--manifest-sha",required=True,help="Previously sealed SHA-256 of that exact manifest.")
    p.add_argument("--observations",required=True,help="Explicit observation record JSON.")
    a=p.parse_args(argv)
    try:
        require(digest(a.manifest_sha),"Provide the previously sealed lowercase manifest SHA-256.")
        mb=read_json_bytes(a.manifest);require(_sha(mb)==a.manifest_sha,"Blinded manifest bytes do not match the declared digest.")
        m=validate_manifest(parse_json(mb))
        rb=read_json_bytes(a.observations)
        summary=validate_observations(parse_json(rb),m,a.manifest_sha)
        completed=summary["mode"]=="recorded"
        result={"status":"completed_record_structure_valid" if completed else "unfilled_template_structure_valid",
                "completed_record_structure":completed,"human_observations_verified":False,
                "manifest_sha256":a.manifest_sha,"observations_sha256":_sha(rb),
                **summary,"scope":"Structure and manifest binding only. Audio digests are declared metadata, not verified audio. No evidence of hearing, identity, blindness, correctness, or speech/model quality."}
        print(json.dumps(result,ensure_ascii=True,sort_keys=True),file=out)
        return 0
    except ValidationError as e:
        print(str(e),file=err);return 2
if __name__=="__main__":raise SystemExit(main())
