"""Deterministic standalone synthetic demo builder, standard library only."""
from pathlib import Path
import argparse,base64,hashlib,json,re
ROOT=Path(__file__).resolve().parents[1]
def _digest(source):
    return "'sha256-"+base64.b64encode(hashlib.sha256(source.encode("utf-8")).digest()).decode("ascii")+"'"
def build():
    data=json.dumps(json.loads((ROOT/"data/examples.json").read_text(encoding="utf-8")),ensure_ascii=False,separators=(",",":")).replace("<","\\u003c")
    template=(ROOT/"src/index.template.html").read_text(encoding="utf-8")
    css=(ROOT/"src/style.css").read_text(encoding="utf-8")
    policy=(ROOT/"src/cue-check.js").read_text(encoding="utf-8")
    ui=(ROOT/"src/ui.js").read_text(encoding="utf-8")
    if "</script" in policy.lower() or "</script" in ui.lower() or "</style" in css.lower():
        raise ValueError("Unsafe closing tag in inline source")
    parts={"/*__STYLE_HASH__*/":_digest(css),"/*__SCRIPT_HASHES__*/":_digest(policy)+" "+_digest(ui),
           "/*__CSS__*/":css,"/*__DATA__*/":data,"/*__POLICY__*/":policy,"/*__UI__*/":ui}
    markers=re.findall(r"/\*__[A-Z_]+__\*/",template)
    if len(markers)!=len(parts) or set(markers)!=set(parts):
        raise ValueError("Unexpected template marker set")
    # One substitution pass; fixture/source content can never become a marker.
    return re.sub(r"/\*__[A-Z_]+__\*/",lambda m:parts[m.group()],template).encode("utf-8")
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--check",action="store_true");a=p.parse_args();out=ROOT/"index.html";b=build()
    if a.check:
        if out.read_bytes()!=b:raise SystemExit("Build differs from standalone HTML")
        print("Standalone build verified.")
    else:out.write_bytes(b);print("Wrote standalone HTML")
